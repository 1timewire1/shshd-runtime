"""High School Story's quest chains as SHS episodes (reference/Other Games/docs/HSS_HU_PLAN.md; Hollywood U later).

One quest chain is one episode (decision D2). Its quests play in the chain's order: the quest giver's request (the quest's
quote, its how-to-play note in brackets left out), then the quest's intro scene, then its outro scene. The scenes are
Lua 5.1 (lua_subset), walked into creator graph nodes as x360.py walks the Xbox 360 prototype's; the chain's quests come
from config.protobin (hss_proto), read with the schema the game's libHSS.so embeds.

Stage H1 (the proof of concept, 2026-11-30): SHS's own look over one placeholder background, busts cropped from the store
renders (one face for all five expressions) and no portrait for anyone without a render, quest characters named from the
game's own name lists. What the chain's scripts use beyond that (timed choices, cross-chain flags, gender, dating) stops
the build with a TranslateError naming it, for H3.

    python tools/translate/hss.py report CHAIN --apk "<High School Story - extracted>/apk"
    python tools/translate/hss.py build CHAIN --apk ... --out EPISODE.exp [--project EPISODE.expproj]
"""
import argparse
from dataclasses import dataclass, field
import gzip
import io
from pathlib import Path
import re
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hss_proto  # noqa: E402
import lua_subset  # noqa: E402

PACK_ID = 31650                         # High School Story's pack (presentation.TRANSLATION_PACKS; Hollywood U 31750)
EPISODE_VERSION = 1
NAME_KEY = '$HSS_YOU'                   # the player's name in HSS, its own (decision D5), carried between its episodes
NAME_PROMPT = "What's your name?"
PLACEHOLDER_BACKGROUND = 1132           # the shared bank's school building by day, until the keyword table (H5)
PORTRAIT_BASE, HIRES_OFFSET = 26200, 1000
BUST_CROP = (160, 181)                  # a 160 x 400 HD render's head and torso, scaled to SHS HD's bust
HD_BUST, SD_BUST = (226, 256), (113, 128)
# hss.lua's animations -> SHS's expression slots (0 neutral, 1 angry, 2 happy, 3 sad, 4 surprised).
EXPRESSION = {0: 0, 1: 2, 2: 3, 3: 1, 4: 4, 5: 2, 6: 2, 7: 2, 8: 2, 9: 2, 10: 0, 11: 0}
# hss.lua's speaker constants.
CONSTANTS = {'D1': '{DATE_CHAR_1}', 'D2': '{DATE_CHAR_2}', 'HJ': 'HEARST_JULIAN', 'A': 'AUTUMN', 'J': 'JULIAN', 'U': 'YOU',
             'Q1': '{QUEST_CHAR_1}', 'Q2': '{QUEST_CHAR_2}', 'Q3': '{QUEST_CHAR_3}', 'P': 'PAYTON', 'N': 'NISHAN',
             'HM': 'HEARST_MIA', 'S': 'SAKURA', 'B': 'BRIGETTE', 'K': 'KATHERINE', 'L': 'LACEY'}
# Whose look and name a reference stands for (Julian and Mia while they were still at Hearst High).
ALIASES = {'HEARST_JULIAN': 'JULIAN', 'HEARST_MIA': 'MIA'}
QUEST_CHAR = re.compile(r'\{QUEST_CHAR_([123])\}')
QUEST_CHAR_NAME = re.compile(r'\{QUEST_CHAR_([123])_NAME\}')
# Calls that only drive the game around the story: requirements, checkpoints, telemetry, tutorials, debugging.
IGNORED = {'hss.checkEnvironment', 'hss.emitPrimaryCheckpoint', 'hss.notifyTelemetryEvent',
           'hss.markQuestScriptRequirementFinished', 'hss.runOpt', 'hss.runScene', 'require'}
IGNORED_PREFIXES = ('hss.tutorial', 'hss.debug', 'hss.emit')
# Narration that tells the player how to play the builder (tap a sign, buy from the Store) rather than the story.
INSTRUCTION = re.compile(r'\b(tap|click)\b|\bStore\b|\bFor Sale sign', re.IGNORECASE)
LATIN = str.maketrans({'‘': "'", '’': "'", '“': '"', '”': '"', '…': '...', '–': '-',
                       '—': '--', ' ': ' '})


class TranslateError(ValueError):
    pass


# -- the game's files -------------------------------------------------------------------------------------------------
@dataclass
class Game:
    """A High School Story (or Hollywood U) APK's extracted folder: its config's chains and cast, its scripts and renders."""
    apk: Path
    config: dict = field(default_factory=dict)

    @classmethod
    def open(cls, apk):
        apk = Path(apk)
        lib = next((p for p in (apk / 'lib/armeabi-v7a/libHSS.so', apk / 'lib/armeabi/libHSS.so') if p.exists()), None)
        if lib is None:
            raise TranslateError(f'no libHSS.so under {apk}/lib')
        _, messages, enums = hss_proto.load_schema(str(lib))
        config = hss_proto.decode((apk / 'assets' / 'config.protobin').read_bytes(), '.HSS.Proto.Config', messages, enums)
        return cls(apk, config)

    @staticmethod
    def _list(value):
        if isinstance(value, dict):
            return next((v for v in value.values() if isinstance(v, list)), [])
        return value or []

    def chain(self, chain_id):
        chain = next((c for c in self._list(self.config.get('quest_chain_list')) if c.get('id') == chain_id), None)
        if chain is None:
            raise TranslateError(f'no chain {chain_id!r} in the config')
        return chain

    def quests(self, chain):
        return self._list(chain.get('quest_list'))

    def cast(self):
        """{reference name: the config's named character (name, gender, type, look parts)}."""
        return {c.get('reference_name'): c for c in self._list(self.config.get('game_maker_character_list'))
                if isinstance(c, dict)}

    def names(self, gender):
        return self.config.get('character', {}).get(f'{gender}_starting_names') or []

    def script(self, name):
        """A script's Lua source: its downloaded `v####_` copy (gzip) if the config's name is one, else the plain file."""
        path = self.apk / 'assets' / name
        if not path.exists():
            raise TranslateError(f'no script {name}')
        data = path.read_bytes()
        if data[:2] == b'\x1f\x8b':
            data = gzip.decompress(data)
        return data.decode('utf-8')

    def render(self, reference):
        path = self.apk / 'assets' / f'{reference}-full-hd.png'
        return path.read_bytes() if path.exists() else None


def scene_name(invocation, quest_id, kind):
    """The scene a quest's ScriptInvocation runs: its scene_name, its `scene` argument, or the auto-named one."""
    if not invocation:
        return None
    if invocation.get('scene_name'):
        return invocation['scene_name']
    for argument in Game._list(invocation.get('arguments')):
        if isinstance(argument, dict) and argument.get('key') == 'scene':
            return argument.get('value')
    if invocation.get('quest_autoname'):
        return f'{kind}_{quest_id}'
    return None


def request_text(quote):
    """A quest's quote as its giver says it: the how-to-play note in brackets left out."""
    text = re.sub(r'\s*\([^)]*\)\s*', ' ', quote or '').strip()
    return re.sub(r' {2,}', ' ', text)


# -- text --------------------------------------------------------------------------------------------------------------
def story_text(value, quest_names=None):
    """HSS text as SHS shows it: `~emphasis~` as SHS's own emphasis (backticks), {YOU} as the player's name key, a quest
    character's name as its default pick's; Latin-1, as the creator compiles story text."""
    quest_names = quest_names or {}
    value = value.translate(LATIN).replace('\r', '').replace('\n', ' ').replace('~', '`')
    value = value.replace('{YOU}', NAME_KEY)

    def named(match):
        slot = int(match.group(1))
        if slot not in quest_names:
            raise TranslateError(f'{match.group(0)} with no pick for quest character {slot}')
        return quest_names[slot]
    value = QUEST_CHAR_NAME.sub(named, value)
    left = re.findall(r'\{[A-Z_0-9]+\}', value)
    if left:
        raise TranslateError(f'token {left[0]} (H3)')
    value = re.sub(r' {2,}', ' ', value).strip()
    try:
        value.encode('latin-1')
    except UnicodeEncodeError as error:
        raise TranslateError(f'text outside Latin-1: {value!r}') from error
    return value


def quest_pick(quest_id, slot, names_female, names_male):
    """A quest character's default pick (decision D6, where nothing branches on who): a classmate named from the game's
    starting-name lists, the same every build (by the quest and slot)."""
    pool = names_male if slot % 2 else names_female
    if not pool:
        return f'Classmate {slot}'
    return pool[zlib.crc32(f'{quest_id}/{slot}'.encode()) % len(pool)]


# -- Lua -> graph -------------------------------------------------------------------------------------------------------
class Builder:
    """Walks a chain's scenes in order, appending creator nodes. `pending` holds the open exits, (node id, slot): 'next',
    'otherwise' or ('option', i); the next node takes them all."""

    def __init__(self, speaker_id):
        from exp_runtime.creator.model import Node
        self.Node = Node
        self.speaker_id = speaker_id    # reference name -> (character id, or '' for a named line without a portrait; name)
        self.nodes, self.pending, self.count = [], [], 0
        self.quest_names = {}           # slot -> the current quest's default pick
        self.title = ''
        self.dropped = []               # narration left out as how-to-play instructions

    def add(self, kind, **fields):
        self.count += 1
        node = self.Node(f'n{self.count}', kind, **fields)
        self.nodes.append(node)
        by_id = {n.id: n for n in self.nodes}
        for node_id, slot in self.pending:
            source = by_id[node_id]
            if slot == 'next':
                source.next = node.id
            elif slot == 'otherwise':
                source.otherwise = node.id
            else:
                source.options[slot[1]].target = node.id
        self.pending = [] if kind in ('end', 'choice', 'branch', 'text_branch') else [(node.id, 'next')]
        return node

    # statements
    def block(self, statements):
        for statement in statements:
            self.statement(statement)

    def statement(self, s):
        kind = s[0]
        if kind == 'call':
            self.call(s[1])
        elif kind == 'local':
            for name, value in zip(s[1], s[2]):
                self.assign(name, value)
        elif kind == 'assign':
            for target, value in zip(s[1], s[2]):
                if target[0] != 'name':
                    raise TranslateError(f'assignment to {target}')
                self.assign(target[1], value)
        elif kind == 'if':
            self.branch(s[1], s[2])
        elif kind == 'do':
            self.block(s[1])
        elif kind == 'return' and not s[1]:
            pass
        else:
            raise TranslateError(f'statement {kind} (H3)')

    def assign(self, name, value):
        if value[0] == 'callx' and lua_subset.dotted(value[1]) == 'hss.showTextMenu':
            self.text_menu(value[2], name)
            return
        self.add('set', variable=variable(name), params={'expression': expression(value)})

    def branch(self, arms, otherwise):
        (cond, body), rest = arms[0], arms[1:]
        node = self.add('branch', params={'expression': expression(cond)})
        self.pending = [(node.id, 'next')]
        self.block(body)
        ends = self.pending
        self.pending = [(node.id, 'otherwise')]
        if rest:
            self.branch(rest, otherwise)
        elif otherwise:
            self.block(otherwise)
        self.pending = ends + self.pending

    def call(self, expr):
        name = lua_subset.dotted(expr[1]) if expr[0] == 'callx' else None
        args = expr[2] if expr[0] == 'callx' else []
        if name in IGNORED or (name or '').startswith(IGNORED_PREFIXES):
            return
        if name in ('hss.dlg', 'hss.dlgA'):
            animation = args[3] if name == 'hss.dlgA' and len(args) > 3 else (args[5] if len(args) > 5 else None)
            self.line(args[1], args[2], animation)
        elif name == 'hss.evt':
            text = self.text(args[1])
            if INSTRUCTION.search(text):
                self.dropped.append(text)
                return
            self.add('dialogue', text=text)
        elif name == 'hss.showQuestComplete':
            self.add('notice', text=f'{self.title}: complete!' if self.title else 'Quest complete!')
        elif name == 'hss.showTextMenu':
            self.text_menu(args, None)
        elif name == 'hss.setQuestProperty':
            self.add('set', variable=variable(string(args[0])), params={'expression': expression(args[1])})
        else:
            raise TranslateError(f'call {name or expr} (H3)')

    def text(self, arg):
        return story_text(string(arg), self.quest_names)

    def speaker(self, arg):
        if arg[0] == 'field' and lua_subset.dotted(arg) and lua_subset.dotted(arg).startswith('hss.'):
            reference = CONSTANTS.get(arg[2])
            if reference is None:
                raise TranslateError(f'speaker constant {arg[2]}')
        elif arg[0] == 'str':
            reference = arg[1]
        else:
            raise TranslateError(f'speaker {arg}')
        m = QUEST_CHAR.fullmatch(reference)
        if m:
            slot = int(m.group(1))
            if slot not in self.quest_names:
                raise TranslateError(f'{reference} speaks with no pick')
            return '', self.quest_names[slot]
        if reference.startswith('{'):
            raise TranslateError(f'speaker {reference} (H3)')
        return self.speaker_id(reference)

    def line(self, who, text, animation):
        expression_slot = 0
        if animation is not None:
            if animation[0] != 'num':
                raise TranslateError(f'animation {animation}')
            expression_slot = EXPRESSION.get(int(animation[1]), 0)
        character, name = self.speaker(who)
        if character:
            self.add('dialogue', text=self.text(text), character=character, expression=expression_slot)
        else:
            # (no portrait: a named line, as the creator writes one; a portrait-less character would lose its name)
            self.add('dialogue', text=self.text(text), speaker=name)

    def text_menu(self, args, result):
        """A menu: a choice whose answers each set the result (0-based, as hss.showTextMenu returns) and go on."""
        if len(args) > 4 and args[4][0] != 'nil':
            raise TranslateError('timed menu (H3)')
        if len(args) > 3 and args[3] == ('bool', True):
            raise TranslateError('randomized menu (H3)')
        from exp_runtime.creator.model import Choice
        title = self.text(args[1])
        answers = [story_text(a, self.quest_names) for a in string(args[2]).split('|')]
        node = self.add('choice', text=title, options=[Choice(a) for a in answers])
        exits = []
        for i in range(len(answers)):
            self.pending = [(node.id, ('option', i))]
            if result is not None:
                self.add('set', variable=variable(result), params={'expression': str(i)})
            exits += self.pending
        self.pending = exits


def string(arg):
    if arg[0] != 'str':
        raise TranslateError(f'not a string: {arg}')
    return arg[1]


def variable(name):
    name = re.sub(r'\W', '_', name).lower()
    if not re.fullmatch(r'[a-z_][a-z0-9_]*', name):
        raise TranslateError(f'variable {name!r}')
    return name


def expression(expr):
    """A Lua expression over the scene's locals and quest properties -> creator expression syntax."""
    kind = expr[0]
    if kind == 'num':
        if expr[1] != int(expr[1]):
            raise TranslateError(f'not an integer: {expr[1]}')
        return str(int(expr[1]))
    if kind == 'bool':
        return '1' if expr[1] else '0'
    if kind == 'name':
        return variable(expr[1])
    if kind == 'unop' and expr[1] in ('not', '-'):
        return f'{"not " if expr[1] == "not" else "-"}({expression(expr[2])})'
    if kind == 'binop':
        op = {'~=': '!='}.get(expr[1], expr[1])
        if op not in ('or', 'and', '<', '>', '<=', '>=', '!=', '==', '+', '-', '*', '%'):
            raise TranslateError(f'operator {expr[1]}')
        return f'({expression(expr[2])} {op} {expression(expr[3])})'
    if kind == 'callx' and lua_subset.dotted(expr[1]) == 'hss.getQuestProperty':
        return variable(string(expr[2][0]))
    raise TranslateError(f'expression {expr} (H3)')


# -- art -----------------------------------------------------------------------------------------------------------------
def bust(render_png):
    """A store render (160 x 400 HD) cropped to its head and torso, as SHS HD's and SD's busts (H1's quick crop: H4
    composites real ones from the rig with each expression's face)."""
    from PIL import Image
    image = Image.open(io.BytesIO(render_png)).convert('RGBA')
    crop = image.crop((0, 0) + BUST_CROP)
    hd = crop.resize(HD_BUST, Image.LANCZOS)
    sd = crop.resize(SD_BUST, Image.LANCZOS)
    return png(sd), png(hd)


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


# -- a chain as a Project ------------------------------------------------------------------------------------------------
def chain_title(quests):
    """The chain's title: its first quest's, its ", Part N" left out ("Footbrawl")."""
    title = (quests[0].get('title') or '') if quests else ''
    return re.sub(r',?\s*Part \d+$', '', title).strip() or 'High School Story'


def translate(game: Game, chain_id, episode_id=1):
    from exp_runtime.creator.model import Asset, Character, Project
    chain = game.chain(chain_id)
    quests = game.quests(chain)
    scenes = {}
    for script in dict.fromkeys(s for q in quests for inv in (q.get('start_script'), q.get('end_script')) if inv
                                for s in [inv.get('script_name')] if s):
        for statement in lua_subset.parse(game.script(script)):
            if statement[0] == 'function' and statement[1][0] == 'name':
                scenes[statement[1][1]] = statement[3]
    cast = game.cast()
    characters, assets = {}, []
    project = Project(title=chain_title(quests), game='shs', pack_id=PACK_ID, episode_id=episode_id,
                      episode_version=EPISODE_VERSION, nodes=[])

    def speaker_id(reference):
        if reference == 'YOU':
            return '', NAME_KEY                 # (decision D4's preset looks come with H4: no portrait until then)
        look = ALIASES.get(reference, reference)
        key = look.lower()
        if key not in characters:
            entry = cast.get(reference) or cast.get(look) or {}
            name = entry.get('name') or look.replace('_', ' ').title()
            render = game.render(look)
            base = None
            if render is not None:
                base = PORTRAIT_BASE + 5 * sum(1 for c in characters.values() if c.portrait is not None)
                sd, hd = bust(render)
                for i in range(5):              # (H1: one face for every expression)
                    assets.append(Asset(base + i, f'{name} {i}', sd))
                    assets.append(Asset(base + HIRES_OFFSET + i, f'{name} HD {i}', hd))
            characters[key] = Character(key, name, base, 2, [base + i for i in range(5)] if base is not None else [])
        character = characters[key]
        return (key if character.portrait is not None else ''), character.name

    builder = Builder(speaker_id)
    builder.add('background', asset=PLACEHOLDER_BACKGROUND, params={'variant': 0})
    ask = builder.add('text_branch', params={'variable': NAME_KEY, 'equals': ''})
    builder.pending = [(ask.id, 'next')]
    builder.add('input', params={'prompt': NAME_PROMPT, 'default': '', 'result': NAME_KEY})
    builder.pending.append((ask.id, 'otherwise'))
    builder.add('title', text=project.title, params={'subtitle': 'High School Story', 'background': PLACEHOLDER_BACKGROUND,
                                                     'flag': 0})
    female, male = game.names('female'), game.names('male')
    missing = []
    for quest in quests:
        quest_id = quest.get('id', '')
        builder.title = quest.get('title') or ''
        builder.quest_names = {slot: quest_pick(quest_id, slot, female, male) for slot in (1, 2, 3)}
        request = request_text(quest.get('quote'))
        giver = quest.get('quest_giver_reference_name')
        if request:
            character, name = speaker_id(giver) if giver else ('', '')
            builder.add('dialogue', text=story_text(request, builder.quest_names), character=character,
                        speaker='' if character else name)
        for invocation, kind in ((quest.get('start_script'), 'intro'), (quest.get('end_script'), 'outro')):
            name = scene_name(invocation, quest_id, kind)
            if name is None:
                continue
            if name not in scenes:
                missing.append(name)
                continue
            builder.block(scenes[name])
    builder.add('end')
    # Characters only named in a quest no line speaks in are left out.
    used = {n.character for n in builder.nodes if n.character}
    project.characters = [c for key, c in characters.items() if key in used]
    # (the placeholder background: no data, a reference into SHS's shared bank, which HD replaces with its own copy)
    project.assets = [Asset(PLACEHOLDER_BACKGROUND, 'school building (placeholder)', None)] + assets
    # No SHS relationship badges (owner, 2026-11-30): HSS has no meter that story choices move (its scripts only ask
    # who is dating whom), so each portrait's badge is hidden as the X360's and Surviving Hollywood's are: property
    # 629 = 1, the relationship (407) left as it is. Named lines without a portrait show none anyway.
    from exp_runtime.creator.model import Node
    hidden = [Node(f'badge_{c.id}', 'relationship', character=c.id,
                   params={'operation': 'add', 'value': 0, 'romantic': False, 'hide': True, 'result': f'badge_{c.id}'})
              for c in project.characters]
    for node, after in zip(hidden, hidden[1:] + builder.nodes[:1]):
        node.next = after.id
    project.nodes = hidden + builder.nodes
    project.start = project.nodes[0].id
    for i, node in enumerate(project.nodes):
        node.x, node.y = 40 + 320 * (i % 12), 80 + 140 * (i // 12)
    return project, dict(quests=len(quests), scenes=len(scenes), missing=missing, dropped=builder.dropped,
                         nodes=len(builder.nodes), characters=len(project.characters))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('command', choices=('report', 'build'))
    parser.add_argument('chain')
    parser.add_argument('--apk', required=True, help='the extracted APK folder (assets/, lib/)')
    parser.add_argument('--out', help='build: the episode (.exp)')
    parser.add_argument('--project', help='build: also the creator project (.expproj)')
    parser.add_argument('--episode', type=int, default=1)
    args = parser.parse_args(argv)
    game = Game.open(args.apk)
    project, report = translate(game, args.chain, args.episode)
    print(f'{args.chain}: "{project.title}", {report}')
    if args.command == 'build':
        from exp_runtime.creator import compile_project, save_project
        if not args.out:
            parser.error('build needs --out')
        data = compile_project(project)
        Path(args.out).write_bytes(data)
        print(f'wrote {args.out} ({len(data):,} bytes)')
        if args.project:
            save_project(project, args.project)
            print(f'wrote {args.project}')


if __name__ == '__main__':
    main()
