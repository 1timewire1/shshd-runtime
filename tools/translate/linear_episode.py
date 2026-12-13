"""A Creator project from an episode with no choices, as it plays: its lines, faces, backgrounds, music and title cards.

    python tools/translate/linear_episode.py EPISODE.exp OUT.expproj --title TITLE --pack N --episode N [--version N]
        [--drop-messages]

For re-staging an official read-along episode inside a longer Creator story (the novel's Chapters 1-4 from `13_3` and
its Extended patch; NOVEL_BOOK1_PLAN.md, owner 2026-12-12). The episode is played headlessly, as `playthrough.py` does,
and every line is recorded with the panel the player sees: the background, the music, the speaker's art and theme. The
episode's own images (its character art, backgrounds and title cards) are embedded; the game's are referenced.

Neither this tool nor the repository carries an episode's words: the project it writes holds them, and stays with the
player's files. An episode with a choice, a text field or a minigame is refused: only a linear one converts line for line.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import playthrough  # noqa: E402
from exp_runtime.exp import ExpArchive  # noqa: E402

NARRATION, PLAYER, NAMED = 4, 1, 3          # presentation modes: narration, the player's side, a line with no art
EXPRESSIONS = 5
LIMIT = 20000


class NotLinear(ValueError):
    pass


def trace(data, limit=LIMIT):
    """What the episode shows, in order: lines ({kind: 'line', ...} with the panel's state), title cards, messages."""
    s = playthrough.session(data)
    record = []
    action = s.advance()
    for _ in range(limit):
        while s.transitioning:
            action = s.tick(s.engine.scene_transition.duration_ms)
        if action is None or s.pending is None:
            break
        kind, details = action.name, action.details
        engine, panel = s.engine, s.engine.panel
        if kind == 'episode_exit':
            break
        if kind == 'dialogue':
            character = details.get('character_id')
            record.append(dict(kind='line', speaker=details.get('speaker') or '', text=details.get('text') or '',
                               character=character, expression=details.get('expression') or 0,
                               presentation=details.get('presentation_mode'), background=panel.background_id,
                               music=engine.music_id, loop=bool(engine.music_flag),
                               # (narration and a line with no art take no theme: engine.dialogue_presentation)
                               theme=engine.numbers.get(engine.number_key(character, 651), 0)
                               if details.get('presentation_mode') in (1, 2) else 0,
                               base=engine.character_art_bases.get(character), name=engine.character_names.get(character),
                               # (the line's relationship badge: -1 for a character whose badge is hidden, property 629,
                               # and none for character 0, whom the game gives no badge: engine.prepare_relationship)
                               badge=(details.get('relationship') or {}).get('asset_id'),
                               hidden=character == 0 or character is not None and character > 0
                               and engine.numbers.get(engine.number_key(character, 629), 0) == 1))
            if not engine.dialogue_animation.complete:
                s.answer(); s.tick(2000)
            action = s.answer()
        elif kind == 'presentation':
            record.append(dict(kind='title', text=details.get('title') or '', subtitle=details.get('subtitle') or '',
                               asset=details.get('asset_id', -1), flag=details.get('flag', 0),
                               background=panel.background_id, music=engine.music_id, loop=bool(engine.music_flag)))
            action = s.tick(4000)
            if s.pending is not None and s.pending.name == kind:
                action = s.answer()
        elif kind == 'message_panel':
            record.append(dict(kind='message', title=engine.message_panel.title, text=engine.message_panel.text))
            action = s.tick(4000)
            if s.pending is not None and s.pending.name == kind:
                action = s.answer()
        elif kind == 'loading':
            action = s.tick(4000)
        else:
            raise NotLinear(f'the episode shows a {kind}: only an episode with nothing but lines and cards converts')
    else:
        raise NotLinear('the episode never ends')
    return record


class Builder:
    """Nodes, characters and assets for a trace, the episode's own images embedded."""

    def __init__(self, archive, prefix='c'):
        from exp_runtime.creator import Asset, Character, Node
        self.Asset, self.Character, self.Node = Asset, Character, Node
        self.archive, self.prefix = archive, prefix
        self.nodes, self.characters, self.assets = [], {}, {}
        self.player, self.hidden = None, set()
        self.background, self.music = None, None

    def asset(self, resource, name):
        if resource is None or resource < 0 or resource in self.assets:
            return
        local = resource in self.archive.entries
        self.assets[resource] = self.Asset(resource, name, self.archive.read(resource) if local else None)

    def add(self, kind, **fields):
        node = self.Node(f'{self.prefix}{len(self.nodes) + 1}', kind, **fields)
        if self.nodes:
            self.nodes[-1].next = node.id
        self.nodes.append(node)
        return node

    def character(self, line):
        key = f'char{line["character"]}'
        if key not in self.characters:
            base = line['base']
            local = base in self.archive.entries
            # (an episode's own art has an image per face; the game's bank adds the face to the base: engine service 72)
            faces = [base + n for n in range(EXPRESSIONS)]
            if local:
                faces = [face if face in self.archive.entries else base for face in faces]
            for n, face in enumerate(faces):
                self.asset(face, f'{line["name"]} {n}')
            self.characters[key] = self.Character(key, line['name'], base, line['theme'], faces)
        return key

    def stage(self, item):
        """A background or music node for what changed before `item`."""
        if item['background'] != self.background and item['background'] is not None and item['background'] >= 0:
            self.asset(item['background'], f'Background {item["background"]}')
            self.add('background', asset=item['background'], params={'variant': 0})
            self.background = item['background']
        if item['music'] != self.music:
            if item['music'] is None or item['music'] < 0:
                if self.music is not None and self.music >= 0:
                    self.add('stop_audio', params={'channel': 0})
            else:
                self.add('music', params={'resource': item['music'], 'loop': item['loop'], 'then_loop': -1})
            self.music = item['music']

    def line(self, line):
        self.stage(line)
        if line['presentation'] == NARRATION or line['character'] is None or line['character'] < 0 and not line['speaker']:
            return self.add('dialogue', text=line['text'])
        if line['presentation'] == NAMED or line['base'] is None:
            return self.add('dialogue', text=line['text'], speaker=line['speaker'] or line['name'] or '')
        key = self.character(line)
        if line['presentation'] == PLAYER and self.player is None:
            self.player = key
        if line.get('hidden'):
            self.hidden.add(key)
        # (a face past 4 shows as its remainder by 5: engine.dialogue_presentation; 13_3 uses 6 and 8)
        return self.add('dialogue', text=line['text'], character=key, expression=line['expression'] % EXPRESSIONS)

    def title(self, card):
        self.stage(card)
        self.asset(card['asset'], 'Title card')
        return self.add('title', text=card['text'], params={'subtitle': card['subtitle'], 'background': card['asset'],
                                                          'flag': card['flag']})

    def message(self, message):
        return self.add('message', text=message['text'], params={'title': message['title'], 'flag': 0})


def build(data, *, drop_messages=False, prefix='c'):
    """(nodes, characters, assets, player key, keys of the characters whose relationship badge is hidden) for an episode:
    the nodes are linked in order, the last one's `next` empty."""
    archive = ExpArchive(data)
    builder = Builder(archive, prefix)
    for item in trace(data):
        if item['kind'] == 'line':
            builder.line(item)
        elif item['kind'] == 'title':
            builder.title(item)
        elif item['kind'] == 'message' and not drop_messages:
            builder.message(item)
    return (builder.nodes, list(builder.characters.values()), list(builder.assets.values()), builder.player,
            sorted(builder.hidden))


def hide_badges(keys, prefix='badge'):
    """Relationship nodes that hide each character's badge (property 629, as an episode that shows none sets it), changing
    no relationship (add 0)."""
    from exp_runtime.creator import Node
    return [Node(f'{prefix}{n + 1}', 'relationship', label='No badge', character=key,
                 params={'operation': 'add', 'value': 0, 'romantic': False, 'hide': True, 'result': 'relationship'})
            for n, key in enumerate(keys)]


def project_of(data, *, title, pack, episode, version=None, drop_messages=False):
    from exp_runtime.creator import Node, Project
    nodes, characters, assets, player, hidden = build(data, drop_messages=drop_messages)
    head = [Node('start', 'speakers', label='Player', params={'player': player or '', 'narrator': ''})]
    head += hide_badges(hidden)
    for before, after in zip(head, head[1:]):
        before.next = after.id
    tail = [Node('end', 'end', label='The end')]
    head[-1].next = nodes[0].id if nodes else 'end'
    if nodes:
        nodes[-1].next = 'end'
    for i, node in enumerate(head + nodes + tail):
        node.x, node.y = 40 + 280 * (i % 40), 80 + 160 * (i // 40)
    project = Project(title=title, game='shs', pack_id=pack, episode_id=episode, nodes=head + nodes + tail,
                      assets=sorted(assets, key=lambda asset: asset.id), characters=characters)
    project.episode_version = version
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('exp', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--title', required=True)
    parser.add_argument('--pack', type=int, required=True)
    parser.add_argument('--episode', type=int, required=True)
    parser.add_argument('--version', type=int)
    parser.add_argument('--drop-messages', action='store_true', help="leave out message panels (an episode's sign-off)")
    args = parser.parse_args()
    from exp_runtime.creator import save_project
    project = project_of(args.exp.read_bytes(), title=args.title, pack=args.pack, episode=args.episode,
                         version=args.version, drop_messages=args.drop_messages)
    save_project(project, args.out)
    lines = sum(node.kind == 'dialogue' for node in project.nodes)
    print(f'{args.out}: {lines} lines, {len(project.characters)} characters, {len(project.assets)} assets')


if __name__ == '__main__':
    main()
