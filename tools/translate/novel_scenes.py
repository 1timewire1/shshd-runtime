"""Add scenes written for a novel to a Creator project, taking the book's words from the player's own EPUB.

    python tools/translate/novel_scenes.py BOOK.json [--exp OUT.exp] [--project OUT.expproj]

BOOK.json lives with the player's reference files, never in this repository, as do the scene files it names: they hold
chapter-and-paragraph references into the EPUB and narration written for the adaptation. The book's words are read
from the EPUB here (novel_patch.py's reader and house style), so neither this tool nor its tests carry them.

BOOK.json: {"epub": PATH, "chapter_offset": N, "renames": {old: new}, "base": PROJECT.expproj, "title": ..., "pack_id": N,
"episode_id": N, "version": N, "card": {"title": TEXT, "asset": ID}, "cast": {NAME: {"base": ID, "theme": 1-3}},
"looks": {NAME: {"character": NAME, "files": [PNG x5]}}, "opening": [SCENE.txt, ...], "scenes": [SCENE.txt, ...],
"corrections": FIXES.json}. Paths are relative to BOOK.json. FIXES.json, {text as written: corrected}, is the book's
Story Corrections: the episode keeps each line as written and carries its fix (resource 11), shown while the player's
Story Corrections switch is on (owner, 2026-12-17). The scenes are added after the base project's last node; the opening scenes, if any, play
before its first title card in place of what it shows there (Book.opening). The whole is cut into scene groups at
its title cards. A prologue in the EPUB is chapter 0 (@0.2...).

A scene file, one step a line (blank lines and lines starting with # are skipped):

    title Chapter Five          a title card (the book's card title and art from "card")
    bg 1033                     a background (a game or project picture number)
    music 8207 | music stop     a music track, looped, or silence
    look Emily pink | look Emily    a character's art set to one of "looks", or back to the art they started with
    > Words of our own.         narration
    > @5.12 s0-2                narration from the book (a reference, below)
    Kimi: Words of our own.     a line: a cast name (face 0), or "Kimi 3:" for face 3; a name with no art speaks
    Emily 2: @5.12 q0,1 s1-3    without a portrait

A reference is @CHAPTER.PARAGRAPH (paragraphs count from the top, the heading included), optionally q (which quotations,
from 0; all if omitted), s (sentences FIRST-END, end excluded) and j="..." (the joiner between quotations, a space added after it: j=",").
In narration, one with no q is the paragraph's own words. t takes a chat or text message's words (after "Sender: "); i, a
thought: the paragraph's italic passages (i0,2 for some), in parentheses; k keeps a lowercase word after "..."
(the sentence carries on: "ask your... um... brother"; Story Corrections rule 1). Parts may
be chained with " + ". Long text becomes several lines at sentence ends, as the episode's own long speeches are.
"""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from novel_patch import SENTENCE_END, PatchError, house_style, read_paragraphs, reference, split_long  # noqa: E402

EXPRESSIONS = 5
LOOK_BASE = 26100                       # the first picture number for "looks" (above the converted episode's own)
STAGING = ('background', 'music', 'stop_audio', 'character_art')


class SceneError(ValueError):
    pass


@dataclass
class Step:
    kind: str                           # 'title', 'bg', 'music', 'look', 'say'
    where: str                          # FILE:LINE, for errors
    speaker: str = ''                   # '' narration
    expression: int = 0
    text: str = ''
    value: str = ''
    extra: dict = field(default_factory=dict)


LINE = re.compile(r'^(?P<name>[^:>#@][^:]*?)(?:\s+(?P<face>[0-4]))?:\s*(?P<text>.+)$')
PART = re.compile(r'^@(?P<ch>\d+)\.(?P<p>\d+)(?P<rest>(?:\s+(?:[qs]\S+|i[\d,]*|[tk]|j="[^"]*"))*)$')
OPTION = re.compile(r'([qsi])([\d,-]*)|j="([^"]*)"|\b([tk])\b')
ITALICS = re.compile(r'\*([^*]+)\*')


def parse(text, name='scene'):
    """The steps of a scene file."""
    steps = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        where = f'{name}:{number}'
        if not line or line.startswith('#'):
            continue
        word, _, rest = line.partition(' ')
        if word == 'title':
            steps.append(Step('title', where, text=rest.strip()))
        elif word == 'bg':
            if not rest.strip().isdigit():
                raise SceneError(f'{where}: bg takes a picture number')
            steps.append(Step('bg', where, value=rest.strip()))
        elif word == 'music':
            if rest.strip() != 'stop' and not rest.strip().isdigit():
                raise SceneError(f'{where}: music takes a track number or "stop"')
            steps.append(Step('music', where, value=rest.strip()))
        elif word == 'look':
            who, _, look = rest.strip().partition(' ')
            steps.append(Step('look', where, speaker=who, value=f'{who} {look}'.strip() if look else ''))
        elif line.startswith('>'):
            steps.append(Step('say', where, text=line[1:].strip()))
        else:
            found = LINE.match(line)
            if not found:
                raise SceneError(f'{where}: not a step: {line[:40]!r}')
            steps.append(Step('say', where, speaker=found['name'].strip(), expression=int(found['face'] or 0),
                              text=found['text'].strip()))
    return steps


def resolve(text, chapters, renames, where='scene', narration=False):
    """A step's text with its references read from the book. In narration, a reference with no q is the paragraph's own
    words (the book's narration), else its quotations."""
    parts = []
    for part in text.split(' + '):
        part = part.strip()
        if not part.startswith('@'):
            parts.append(part)
            continue
        found = PART.match(part)
        if not found:
            raise SceneError(f'{where}: not a reference: {part!r}')
        item = {'ch': int(found['ch']), 'p': int(found['p'])}
        for key, value, joiner, typed in OPTION.findall(found['rest']):
            if typed == 't':
                item['typed'] = True
            elif typed == 'k':
                item['keep_case'] = True
            elif key == 'i':
                item['italics'] = [int(n) for n in value.split(',')] if value else None
            elif key == 'q':
                item['q'] = [int(n) for n in value.split(',')]
            elif key == 's':
                first, _, end = value.partition('-')
                item['s'] = [int(first), int(end) if end else int(first) + 1]
            else:
                item['join'] = joiner
        try:
            if 'italics' in item:
                parts.append(thought(item, chapters, renames))
                continue
            if item.get('typed') or narration and 'q' not in item:
                words = paragraph(item, chapters)
                if item.get('typed'):
                    words = words.partition(': ')[2] or words      # (a chat or text message: its words, not the sender)
                words = house_style(words, renames, capital=not item.get('keep_case'))
                if 's' in item:
                    words = ' '.join(re.split(SENTENCE_END, words)[item['s'][0]:item['s'][1]])
                parts.append(words)
            else:
                parts.append(reference(item, chapters, renames))
        except PatchError as error:
            raise SceneError(f'{where}: {error}') from None
    return re.sub(r'\.\.\.\.+', '...', ' '.join(parts))      # (a sentence's period before the book's ellipsis)


def paragraph(item, chapters):
    try:
        return chapters[item['ch']][item['p']]
    except (KeyError, IndexError):
        raise PatchError(f'no paragraph {item}') from None


def thought(item, chapters, renames):
    """A paragraph's italic passages (a character's thoughts: *Fine*, she thought. *Keep going.*) as a thought line,
    "(Fine. Keep going.)": the chosen passages, a period between two where the next starts a new sentence."""
    found = ITALICS.findall(paragraph(item, chapters))
    chosen = [found[i] for i in item['italics']] if item['italics'] else found
    if not chosen:
        raise PatchError(f'no italics in {item}')
    joined = ''
    for part in (part.strip() for part in chosen):
        if joined and part[:1].isupper() and joined[-1] not in '.!?':
            joined += '.'
        joined = f'{joined} {part}'.strip()
    joined = house_style(joined, renames, capital=not item.get('keep_case'))
    return f'({joined if joined[-1:] in ".!?" else joined + "."})'


class Book:
    """The base project with the scenes added."""

    def __init__(self, project, *, card, cast=None, looks=None, chapters=None, renames=None):
        from exp_runtime.creator import Asset, Character, Node
        self.Asset, self.Character, self.Node = Asset, Character, Node
        self.project, self.card = project, card
        self.chapters, self.renames = chapters or {}, renames or {}
        self.by_name = {character.name: character for character in project.characters}
        self.original_art = {character.id: character.portrait for character in project.characters}
        assets = {asset.id for asset in project.assets}
        drawn = {}                      # (cast members with faces of their own: added after the looks, below)
        for name, spec in (cast or {}).items():
            if name in self.by_name:
                continue
            if 'files' in spec:
                drawn[name] = spec
                continue
            base = spec['base']
            faces = [base + n for n in range(EXPRESSIONS)]
            for n, face in enumerate(faces):
                if face not in assets:
                    project.assets.append(Asset(face, f'{name} {n}', None)); assets.add(face)
            character = Character(f'cast{len(project.characters)}', name, base, spec.get('theme', 2), faces)
            project.characters.append(character)
            self.by_name[name] = character
        self.looks = {}
        next_id = max([LOOK_BASE - EXPRESSIONS] + [a for a in assets if a >= LOOK_BASE]) + EXPRESSIONS
        for name, spec in (looks or {}).items():
            if spec['character'] not in self.by_name:
                raise SceneError(f'look {name!r}: no character {spec["character"]!r}')
            if len(spec['files']) != EXPRESSIONS:
                raise SceneError(f'look {name!r}: needs {EXPRESSIONS} pictures, one a face')
            for n, data in enumerate(spec['files']):
                project.assets.append(Asset(next_id + n, f'{name} {n}', data))
            self.looks[name] = next_id
            next_id += EXPRESSIONS
        for name, spec in drawn.items():
            if len(spec['files']) != EXPRESSIONS:
                raise SceneError(f'cast {name!r}: needs {EXPRESSIONS} pictures, one a face')
            faces = list(range(next_id, next_id + EXPRESSIONS))
            for n, data in enumerate(spec['files']):
                project.assets.append(Asset(next_id + n, f'{name} {n}', data))
            character = Character(f'cast{len(project.characters)}', name, next_id, spec.get('theme', 2), faces)
            project.characters.append(character)
            self.by_name[name] = character
            self.original_art[character.id] = next_id
            next_id += EXPRESSIONS
        project.assets.sort(key=lambda asset: asset.id)
        self.end = next(node for node in project.nodes if node.kind == 'end')
        self.last = next(node for node in project.nodes if node.next == self.end.id)
        self.target, self.made = self.end.id, 0             # (where an added node leads; nodes made, for their ids)
        self.added, self.titles, self.opened, self.first_title = [], [], [], None
        # An episode that hides its characters' relationship badges (linear_episode.hide_badges) hides the badges of the
        # characters the book adds, or the base defines but never showed, too.
        hidden = {node.character for node in project.nodes if node.kind == 'relationship' and node.params.get('hide')}
        if hidden:
            for character in project.characters:
                if character.id not in hidden:
                    self.add('relationship', label='No badge', character=character.id, params={
                        'operation': 'add', 'value': 0, 'romantic': False, 'hide': True, 'result': 'relationship'})

    def add(self, kind, **fields):
        self.made += 1
        node = self.Node(f's{self.made}', kind, **fields)
        self.last.next, node.next = node.id, self.target
        self.last = node
        self.added.append(node)
        return node

    def opening(self, steps):
        """Play `steps` before the base episode's first title card, in place of what the base shows ahead of it (EA's
        promotional lines before Chapter One); the base's speakers and badge set-up stay first."""
        by_id = {node.id: node for node in self.project.nodes}
        chain, node = [], self.project.nodes[0]
        while node.kind != 'title':
            chain.append(node)
            node = by_id[node.next]
        kept = 0
        while kept < len(chain) and chain[kept].kind in ('speakers', 'relationship'):
            kept += 1
        if not kept:
            raise SceneError('opening: the base has no set-up before its first title card')
        dropped = {n.id for n in chain[kept:]}
        self.project.nodes = [n for n in self.project.nodes if n.id not in dropped]
        self.first_title = node
        resume, start = (self.last, self.target), len(self.added)
        self.last, self.target = chain[kept - 1], node.id
        self.last.next = node.id
        for step in steps:
            self.step(step)
        self.opened = self.added[start:]
        del self.added[start:]
        self.last, self.target = resume

    def step(self, step):
        if step.kind == 'title':
            self.titles.append(self.add('title', text=self.card['title'], params={
                'subtitle': step.text, 'background': self.card.get('asset', -1), 'flag': self.card.get('flag', -1)}))
        elif step.kind == 'bg':
            picture = int(step.value)
            if all(asset.id != picture for asset in self.project.assets):     # (the game's, by reference)
                self.project.assets.append(self.Asset(picture, f'Background {picture}', None))
                self.project.assets.sort(key=lambda asset: asset.id)
            self.add('background', asset=picture, params={'variant': 0})
        elif step.kind == 'music':
            if step.value == 'stop':
                self.add('stop_audio', params={'channel': 0})
            else:
                self.add('music', params={'resource': int(step.value), 'loop': True, 'then_loop': -1})
        elif step.kind == 'look':
            character = self.by_name.get(step.speaker)
            if character is None:
                raise SceneError(f'{step.where}: no character {step.speaker!r}')
            if step.value and step.value not in self.looks:
                raise SceneError(f'{step.where}: no look {step.value!r}')
            base = self.looks[step.value] if step.value else self.original_art[character.id]
            self.add('character_art', character=character.id, asset=base)
        else:
            text = resolve(step.text, self.chapters, self.renames, step.where, narration=not step.speaker)
            character = self.by_name.get(step.speaker)
            for piece in split_long(text):
                if not step.speaker:
                    self.add('dialogue', text=piece)
                elif character is None:
                    self.add('dialogue', text=piece, speaker=step.speaker)
                else:
                    self.add('dialogue', text=piece, character=character.id, expression=step.expression)

    def finish(self):
        """The project with the added nodes in story order before its end, laid out, and cut into scene groups at the
        title cards (each cut before the staging that leads into its card, so a card's background and music load with it)."""
        nodes = [node for node in self.project.nodes if node is not self.end]
        if self.opened:                                     # (before the first card, in story order)
            at = nodes.index(self.first_title)
            nodes[at:at] = self.opened
        nodes += self.added + [self.end]
        laid = set(map(id, self.opened + self.added + [self.end]))
        for i, node in enumerate(nodes):
            if id(node) in laid:
                node.x, node.y = 40 + 280 * (i % 40), 80 + 160 * (i // 40)
        self.project.nodes = nodes
        cuts = []
        for index, node in enumerate(nodes):
            if node.kind != 'title':
                continue
            first = index
            while first > 0 and nodes[first - 1].kind in STAGING:
                first -= 1
            cuts.append(nodes[first].id)
        import scene_groups
        return scene_groups.assign(self.project, cuts)


def build(config_path):
    """(project, scene groups) for BOOK.json."""
    from exp_runtime.creator import load_project
    config_path = Path(config_path)
    folder = config_path.parent
    config = json.loads(config_path.read_text(encoding='utf-8'))
    project = load_project(folder / config['base'])
    for key, name in (('title', 'title'), ('pack_id', 'pack_id'), ('episode_id', 'episode_id')):
        if key in config:
            setattr(project, name, config[key])
    if 'version' in config:
        project.episode_version = config['version']
    looks = {name: {'character': spec['character'], 'files': [(folder / f).read_bytes() for f in spec['files']]}
             for name, spec in config.get('looks', {}).items()}
    chapters = read_paragraphs(folder / config['epub'], config.get('chapter_offset', 0))
    cast = {name: dict(spec, files=[(folder / f).read_bytes() for f in spec['files']]) if 'files' in spec else spec
            for name, spec in config.get('cast', {}).items()}
    book = Book(project, card=config['card'], cast=cast, looks=looks, chapters=chapters,
                renames=config.get('renames', {}))
    if 'opening' in config:                             # (in place of the base's lines before its first card)
        steps = []
        for scene in config['opening']:
            path = folder / scene
            steps += parse(path.read_text(encoding='utf-8'), path.name)
        book.opening(steps)
    for scene in config.get('scenes', []):
        path = folder / scene
        for step in parse(path.read_text(encoding='utf-8'), path.name):
            book.step(step)
    groups = book.finish()
    if 'corrections' in config:
        from exp_runtime.creator.features import correct_texts
        fixes = json.loads((folder / config['corrections']).read_text(encoding='utf-8'))
        unused = correct_texts(project, fixes)
        if unused:
            print(f'{len(unused)} of {len(fixes)} corrections match no line', file=sys.stderr)
    return project, groups


def episode_bytes(project):
    """The compiled episode without the Creator's authoring record (resource 2): the book stands in for an EA episode,
    so the library files it under its pack's season like the episode it replaces, not under User-Created Episodes
    (content.authored_fields). Nothing that plays an episode reads that record; only the Creator's own opener does."""
    from exp_runtime.authored import RESOURCE
    from exp_runtime.creator import compile_project
    from exp_runtime.exp import ExpArchive, encode_exp
    archive = ExpArchive(compile_project(project))
    return encode_exp({rid: archive.read(rid) for rid in archive.entries if rid != RESOURCE})


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('book', type=Path)
    parser.add_argument('--exp', type=Path)
    parser.add_argument('--project', type=Path)
    args = parser.parse_args()
    from exp_runtime.creator import save_project
    project, groups = build(args.book)
    lines = sum(node.kind == 'dialogue' for node in project.nodes)
    if args.project:
        save_project(project, args.project)
    if args.exp:
        args.exp.write_bytes(episode_bytes(project))
    print(f'{lines} lines, {groups} scene group(s), {len(project.characters)} characters')


if __name__ == '__main__':
    main()
