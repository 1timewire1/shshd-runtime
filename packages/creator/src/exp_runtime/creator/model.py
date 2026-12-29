"""Portable, versioned authoring documents, separate from executable EXP files."""
from dataclasses import asdict, dataclass, field, fields
import base64
import binascii
import io
import json
import math
import os
from pathlib import Path
import secrets
import tempfile
import wave

from exp_runtime.creator_series import MOST as SERIES_NAME_MOST, SHARED_PACKS
from exp_runtime.exp import ContentError

FORMAT = 'exp-runtime-project'
VERSION = 3
# shshd-runtime: the emoticons a dialogue line can show over its speaker (params.emoticon, emoticon_effects), in effect
# order; the project picks an image for each (Project.emoticons).
EMOTICONS = ('Lightning', 'Sweat', 'Anger', 'Heart', 'Exclamation', 'Question')
MAX_PROJECT_BYTES = 96 * 1024 * 1024
MAX_ASSET_BYTES = 64 * 1024 * 1024
KINDS = ('dialogue', 'choice', 'background', 'set', 'branch', 'music', 'sound', 'stop_audio',
         'relationship', 'score', 'input', 'text_branch', 'title', 'message', 'notice',
         'emphasis', 'scene_label', 'pan', 'transition', 'close_dialogue', 'random',
         'word_game', 'football', 'grid', 'scene', 'flag', 'speakers', 'set_text', 'text_default',
         'expression_default', 'character_art', 'character_name', 'picker', 'vibrate', 'faceplace',
         'faceplace_post', 'faceplace_link', 'tree', 'tree_node', 'tree_result', 'append_text', 'loading',
         'open_url', 'survey', 'quest', 'journal_updated', 'start_calendar', 'calendar_back', 'schedule_event', 'cancel_event', 'set_clock', 'skip_ahead', 'run_due', 'call_scene', 'return_scene', 'nr_arena', 'minigames_available', 'cutscene_available', 'cutscene', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle', 'shs11_memory', 'shs11_reflex', 'brew_catch', 'claire_round', 'hss_bubbles', 'story_object', 'end', 'native')
OPERATORS = ('==', '!=', '<', '<=', '>', '>=')


class ProjectError(ContentError):
    pass


class ScriptTooLong(ProjectError):
    """A scene group's script is over the native limit (compiler `finish`): what more scene groups cure. The translators cut on it."""


def is_image(data: bytes) -> bool:
    return data.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8'))


def is_mp3(data: bytes) -> bool:
    return data.startswith(b'ID3') or len(data) > 1 and data[0] == 0xff and data[1] & 0xe0 == 0xe0


def damaged_wav(data: bytes) -> bool:
    """Whether a WAV has no sound to read: cut short in its header, or with no sample rate. One of a kind Python doesn't
    read (compressed, or with a longer header) isn't."""
    try:
        with wave.open(io.BytesIO(data)) as sound:
            return sound.getframerate() <= 0
    except wave.Error as error:
        return 'unknown format' not in str(error)
    except EOFError:
        return True


def is_audio(data: bytes) -> bool:
    return is_mp3(data) or data[:4] == b'RIFF' and data[8:12] == b'WAVE'


@dataclass
class Choice:
    text: str = 'Choice'
    target: str = ''
    condition: str = ''
    # shshd-runtime: a line of detail under the answer's label (engine.OPTION_DETAIL; Where to?'s opening hours), '' for none.
    detail: str = ''
    # shshd-runtime: what Choice Hints show for this answer (CHOICE_HINTS_PLAN.md W9): '' (worked out from the story, as
    # ever), 'right', 'wrong', 'better' or 'worse'. Compiled to a silent mark the hints' previews read (compiler.HINT_MARKS).
    hint: str = ''


HINTS = ('', 'right', 'wrong', 'better', 'worse')


@dataclass
class Node:
    id: str
    kind: str = 'dialogue'
    label: str = ''
    x: float = 0
    y: float = 0
    text: str = ''
    speaker: str = ''
    portrait: int | None = None
    theme: int = 2
    next: str = ''
    options: list[Choice] = field(default_factory=list)
    timeout_ms: int = 0
    timeout_option: int = 0
    asset: int | None = None
    variable: str = ''
    value: int = 0
    operator: str = '=='
    otherwise: str = ''
    scene: int = 25001
    character: str = ''
    expression: int = 0
    params: dict = field(default_factory=dict)

    def links(self):
        if self.kind == 'native':
            from exp_runtime.decode.bytecode import BytecodeInstruction
            rows = self.params.get('instructions', [])
            if not rows: return []
            try:
                pc = self.params['pc'] + len(rows) - 1
                ins = BytecodeInstruction(pc, 0, *rows[-1])
                targets = []
                if ins.branch_target() is not None: targets.append(ins.branch_target())
                if ins.opcode not in (0x29, 0x33, 0x43): targets.append(pc + 1)
                return [('Native', f'{self.params["script"]}:{target}') for target in dict.fromkeys(targets)]
            except (KeyError, TypeError, ValueError):
                return []
        if self.kind in ('end', 'start_calendar', 'calendar_back', 'return_scene'):   # (calendar_driver.ENDS)
            return []
        if self.kind == 'choice':
            return [(option.text, option.target) for option in self.options]
        if self.kind in ('branch', 'text_branch'):
            return [('Yes', self.next), ('No', self.otherwise)]
        return [('Next', self.next)]


@dataclass
class Asset:
    id: int
    name: str
    # None is an exact reference into the selected game's original base bank.
    # Embedded assets are owned by this document, never by an external path.
    data: bytes | None = None
    # shshd-runtime: with no data, the addon (Project.addons) that holds this ID (creator/addons.py).
    addon: str = ''


MAX_CORRECTIONS = 50000   # (Project.corrections)
SPEAKER_TYPES = ('blue', 'pink', 'gray')   # (Character.speaker_type; speaker_names adds 'person')


@dataclass
class Character:
    id: str
    name: str = 'Character'
    portrait: int | None = None
    theme: int = 2
    expressions: list[int | None] = field(default_factory=list)
    # shshd-runtime: who they are for Story UI's Surviving High School look over a Cause of Death story ('blue', 'pink',
    # 'gray'; None: not set, drawn gray), written to the episode's speaker key (GENDER_KEY_PLAN.md G4; owner, 2026-12-10).
    speaker_type: str | None = None


# shshd-runtime: the pack numbers new projects get, one each (owner, 2026-12-28): two episodes with the same pack and episode
# number are versions of one another (episode_version.py), so when every new story was pack 30000, episode 1, one with a
# version number replaced another writer's in the library. Clear of the games' packs (up to 12000 in whole thousands, 20000
# and 23345), the Creator's own test episodes (30998, 30999), the translations (31000-31999) and the novel (32000). A
# project already made keeps its number, and a writer can give the episodes of a series one pack.
NEW_PACKS = tuple(pack for pack in (*range(13000, 20000), *range(24000, 30000)) if pack % 100)


def new_project(**fields):
    """A Project not made before: with a pack number of its own, unless `fields` names one."""
    if fields.get('pack_id') is None:
        fields['pack_id'] = secrets.choice(NEW_PACKS)
    return Project(**fields)


def continue_series(project, earlier):
    """`project` made the part after `earlier` (another project, or an export read back): its pack number, the next episode
    number, and its series' name where it has one."""
    if earlier.game != project.game:
        raise ProjectError('Both episodes of a series are for the same game, and that one is for the other')
    if earlier.pack_id in SHARED_PACKS:
        raise ProjectError(f'"{earlier.title}" still has pack {earlier.pack_id}, which every project had before v1.2.3. '
                           'Give it a pack number of its own, export it again, then continue it')
    if earlier.episode_id >= 32767:
        raise ProjectError('That episode has the last episode number there is')
    project.pack_id, project.episode_id = earlier.pack_id, earlier.episode_id + 1
    project.series = earlier.series or project.series


@dataclass
class Project:
    title: str = 'Untitled episode'
    game: str = 'shs'
    pack_id: int = 30000
    episode_id: int = 1
    start: str = 'start'
    nodes: list[Node] = field(default_factory=lambda: [
        Node('start', label='Opening', text='Your story begins here.', next='end', x=40, y=80),
        Node('end', 'end', label='The end', x=360, y=80),
    ])
    assets: list[Asset] = field(default_factory=list)
    library: str = ''
    characters: list[Character] = field(default_factory=list)
    locales: dict[str, dict[str, str]] = field(default_factory=dict)
    language: str = 'en'
    native: dict = field(default_factory=dict)
    # shshd-runtime: the image of each emoticon (EMOTICONS), None for one the project doesn't use (version 3).
    emoticons: list[int | None] = field(default_factory=lambda: [None] * len(EMOTICONS))
    # shshd-runtime: the addons the export declares, {id, revision} each (version 3; docs/ADDONS.md). One may be the primary
    # ({..., primary: true, edition}: its settings come with it, and it's listed first; owner, 2026-11-09), the others extras.
    addons: list[dict] = field(default_factory=list)
    # shshd-runtime: the translated games' settings that need no add-on, each on or off (FREE_SETTINGS; owner, 2026-11-09).
    options: dict = field(default_factory=dict)
    # shshd-runtime: the episode's version (episode_version.py), 1-65535, or None for none: a newer export replaces an
    # older copy when imported (owner, 2026-11-06).
    episode_version: int | None = None
    # shshd-runtime: the episode's description for the info card (episode_info.py, resource 8), '' for none; its other
    # languages are the Translations' `description` field (owner, 2026-11-29).
    description: str = ''
    # shshd-runtime: what the episode cost where it was first sold, as its info card shows it ('' for none: resource 8).
    price: str = ''
    # shshd-runtime: the name of the series the episode is a part of ('' for none: ROADMAP 3.87). A series is the episodes that
    # share `pack_id`, in `episode_id` order (exp_runtime.creator_series): the player lists them under this name and offers
    # each part after the one before it.
    series: str = ''
    # shshd-runtime: the stats the quest journal shows above its quests (presentation `journal`), each {label, key, prefix}:
    # a property of owner 0 (a Score / property node keeps it), `$` before Money (owner, 2026-11-17).
    journal: list[dict] = field(default_factory=list)
    # shshd-runtime: pictures an optional add-on draws in place of the project's own while its switch is on (presentation
    # `optional_art`): {add-on: {"own picture": add-on resource}}. Surviving Hollywood's art (Hollywood Art) by number; a DSi
    # location (DSi Backgrounds) by its left screen. The add-on stays optional: players without it show the project's own.
    optional_art: dict = field(default_factory=dict)
    # shshd-runtime: the story's calendars (calendar.py; CREATOR_CALENDAR_DESIGN.md), BREW's school days and events.
    calendars: list[dict] = field(default_factory=list)
    # shshd-runtime: the types of speakers who aren't characters, by the name a line shows ('blue', 'pink', 'gray', or
    # 'person' for SHS's yellow box): a radio, an announcer, a one-off portrait speaker (GENDER_KEY_PLAN.md G4).
    speaker_names: dict = field(default_factory=dict)
    # shshd-runtime: fixes to lines already written, {field key: [the text as written, the text as corrected]}, by the
    # Translations' keys (features.text_fields): the episode keeps the written text and carries the fixes (resource 11,
    # episode_corrections), which the player shows while Story Corrections is on (owner, 2026-12-17). A fix whose text
    # as written no longer matches the field is kept but not exported (diagnostics: stale_correction).
    corrections: dict = field(default_factory=dict)

    def node(self, node_id):
        return next(node for node in self.nodes if node.id == node_id)

    def add_audio(self, name: str, data: bytes) -> Asset:
        """Embed an MP3 (music or a sound effect) or WAV (a sound effect), as the original episodes do from 26000."""
        if not is_audio(data):
            raise ProjectError('Choose an MP3 or WAV file')
        if len(data) > MAX_ASSET_BYTES:
            raise ProjectError('Audio exceeds the EXP resource size limit')
        if data[:4] == b'RIFF' and damaged_wav(data):
            raise ProjectError('This WAV file is damaged. Export it again from the program it came from.')
        used = {asset.id for asset in self.assets}
        resource = next((i for i in range(26000, 32768) if i not in used), None)
        if resource is None:
            raise ProjectError('No free episode resource IDs remain')
        asset = Asset(resource, name, data)
        self.assets.append(asset)
        return asset

    def add_cutscene(self, name: str, data: bytes) -> Asset:
        """Embed a storyboard cutscene's spec (exp_runtime.cutscene_spec) at the next free episode ID."""
        from exp_runtime.cutscene_spec import read_spec
        try:
            read_spec(data)
        except ValueError as error:
            raise ProjectError(str(error)) from error
        used = {asset.id for asset in self.assets}
        resource = next((i for i in range(26000, 32768) if i not in used), None)
        if resource is None:
            raise ProjectError('No free episode resource IDs remain')
        asset = Asset(resource, name, data)
        self.assets.append(asset)
        return asset

    def add_image(self, name: str, data: bytes) -> Asset:
        if not is_image(data):
            raise ProjectError('Choose a PNG or JPEG image')
        if len(data) > MAX_ASSET_BYTES:
            raise ProjectError('Image exceeds the EXP resource size limit')
        # Reserve five IDs per imported image. Service 72 probes base+1..4
        # for expressions; unrelated images must not become expressions.
        used = {asset.id for asset in self.assets}
        resource = next((i for i in range(26000, 32763, 5)
                         if not used.intersection(range(i, i + 5))), None)
        if resource is None:
            raise ProjectError('No free episode image IDs remain')
        asset = Asset(resource, name, data)
        self.assets.append(asset)
        return asset


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ProjectError(f'{label} must be an integer between {low} and {high}')


def _string(value, label, limit=60000):
    if not isinstance(value, str) or len(value) > limit or '\0' in value:
        raise ProjectError(f'Invalid {label}')
    try:
        value.encode('utf-8')
    except UnicodeError as error:
        raise ProjectError(f'Invalid Unicode in {label}') from error


# The translated games' settings that need no add-on (presentation.py), which a project turns on one by one: name -> label.
FREE_SETTINGS = {'word_forms': '"a(n)" and "word(s)" picked by the word or number (BREW)',
                 'date_first': 'Title cards show the date first (BREW)',
                 'three_word_games': 'Word games of three words (BREW)',
                 'big_pickers': 'Portrait pickers of up to ten photos (BREW)',
                 'narration_portrait': "Narration shows the narrator's portrait (set the narrator with a Player / narrator node)"}
# ...and the game each is for (the Add-Ons dialog offers a project its own): the BREW ones SHS's; the narrator's portrait CoD's,
# as Claire Hart's translations show it (owner, 2026-11-19).
FREE_SETTING_GAMES = {'word_forms': 'shs', 'date_first': 'shs', 'three_word_games': 'shs', 'big_pickers': 'shs',
                      'narration_portrait': 'cod'}
# A primary add-on's editions, where it serves more than one game: BREW's '07 and '08 stories have different switches.
ADDON_EDITIONS = {'shsbrew': ('08', '07')}
JOURNAL_STATS = 8                       # the most stats a quest journal shows
# The optional add-ons whose pictures a project can show in place of its own (presentation `optional_art`), with the switch that
# turns each on: Surviving Hollywood's (the profile's OPTIONAL_ART) and the DSi backgrounds (exp_runtime.dsi).
OPTIONAL_ART_ADDONS = {'shshw': 'Use SHW Art in Preview', 'shsdsi': 'DSi Backgrounds'}     # each add-on's player option


def primary_addon(project):
    """The project's primary add-on entry, or None."""
    return next((entry for entry in project.addons if entry.get('primary')), None)


def _validate_addons(project):
    from exp_runtime.addons import requires_bytes
    if not isinstance(project.addons, list):
        raise ProjectError('Invalid add-on list')
    if not isinstance(project.options, dict) or any(key not in FREE_SETTINGS or type(value) is not bool
                                                    for key, value in project.options.items()):
        raise ProjectError('Invalid episode options')
    if not project.addons:
        return
    if not all(isinstance(entry, dict) for entry in project.addons):
        raise ProjectError('Invalid add-on entry')
    primaries = [entry for entry in project.addons if entry.get('primary')]
    if len(primaries) > 1:
        raise ProjectError('Only one add-on can be the primary')
    for entry in project.addons:
        if set(entry) - {'id', 'revision', 'primary', 'edition'}:
            raise ProjectError(f'Invalid add-on entry: {sorted(entry)}')
        editions = ADDON_EDITIONS.get(entry.get('id'), ('',))
        if entry.get('primary') and entry.get('edition', '') not in editions:
            raise ProjectError(f'The {entry.get("id")} add-on\'s edition must be one of {", ".join(repr(e) for e in editions)}')
    if primaries and project.addons[0] is not primaries[0]:
        raise ProjectError('The primary add-on must be listed first')
    try:
        requires_bytes([(entry['id'], entry['revision']) for entry in project.addons])
    except (KeyError, TypeError, ValueError) as error:
        raise ProjectError(f'Invalid add-on: {error}') from error


def validate_structure(project: Project):
    _validate_addons(project)
    """Check data types and sizes, while allowing unfinished stories to save."""
    if not isinstance(project.corrections, dict) or len(project.corrections) > MAX_CORRECTIONS:
        raise ProjectError(f'A project holds at most {MAX_CORRECTIONS} corrections')
    for key, pair in project.corrections.items():
        _string(key, 'correction key', 300)
        if not isinstance(pair, list) or len(pair) != 2:
            raise ProjectError(f'{key}: a correction is [the text as written, the text as corrected]')
        _string(pair[0], 'corrected line'); _string(pair[1], 'corrected line')
        if pair[0] == pair[1]:
            raise ProjectError(f'{key}: a correction changes the text')
    if not isinstance(project.speaker_names, dict) or len(project.speaker_names) > 500:
        raise ProjectError('Speaker names are at most 500 names, each with its type')
    for name, kind in project.speaker_names.items():
        _string(name, 'speaker name', 200)
        if not name.strip() or name != ' '.join(name.split()):
            raise ProjectError(f'Speaker name {name!r}: give it as a line shows it, without extra spaces')
        if kind not in (*SPEAKER_TYPES, 'person'):
            raise ProjectError(f'Speaker name {name}: its type is one of {", ".join(SPEAKER_TYPES)} or person')
    _string(project.title, 'episode title', 1000)
    _string(project.start, 'start node ID', 100)
    _string(project.library, 'library location', 4096)
    if project.game not in ('shs', 'cod'):
        raise ProjectError('Choose the SHS or CoD game profile')
    _integer(project.pack_id, 0, 32767, 'Pack ID')
    _integer(project.episode_id, 1, 32767, 'Episode ID')
    if project.episode_version is not None:
        _integer(project.episode_version, 1, 65535, 'Episode version')
    _string(project.description, 'episode description', 2000)
    _string(project.price, 'episode price', 40)
    if '\n' in project.price:
        raise ProjectError('Invalid episode price')
    _string(project.series, 'series name', SERIES_NAME_MOST)
    if '\n' in project.series:
        raise ProjectError('Invalid series name')
    if not isinstance(project.nodes, list) or not 1 <= len(project.nodes) <= 20000:
        raise ProjectError('A project needs between 1 and 20000 nodes')
    ids = set()
    for node in project.nodes:
        if not isinstance(node, Node) or node.kind not in KINDS:
            raise ProjectError('Unknown node type')
        for name in ('id', 'label', 'speaker', 'next', 'otherwise', 'variable', 'character'):
            _string(getattr(node, name), name, 200)
        _string(node.text, 'node text')
        if not node.id or node.id in ids:
            raise ProjectError(f'Duplicate or empty node ID: {node.id}')
        ids.add(node.id)
        for coord in (node.x, node.y):
            if type(coord) not in (float, int) or not math.isfinite(coord) or abs(coord) > 100000:
                raise ProjectError('Invalid node position')
        for resource in (node.portrait, node.asset):
            if resource is not None:
                _integer(resource, 0, 32767, 'Image resource ID')
        _integer(node.theme, 0, 3, 'Portrait theme')
        _integer(node.timeout_ms, 0, 32767, 'Choice timer (milliseconds)')
        _integer(node.timeout_option, 0, 7, 'Timeout option')
        _integer(node.value, -32768, 32767, 'Variable value')
        _integer(node.scene, 25001, 25999, 'Scene script ID')
        _integer(node.expression, -1, 4, 'Expression slot (-1 uses the character default)')
        if not isinstance(node.params, dict):
            raise ProjectError('Node parameters must be an object')
        try:
            if len(json.dumps(node.params, allow_nan=False)) > MAX_PROJECT_BYTES:
                raise ValueError('Parameters exceed the project size limit')
        except (TypeError, ValueError, RecursionError) as error:
            raise ProjectError(f'Invalid node parameters: {error}') from error
        if node.operator not in OPERATORS:
            raise ProjectError('Unknown comparison operator')
        if not isinstance(node.options, list) or len(node.options) > 8:
            raise ProjectError('A choice can have at most eight answers')
        for option in node.options:
            if not isinstance(option, Choice):
                raise ProjectError('Invalid choice option')
            _string(option.text, 'option text', 2000)
            _string(option.target, 'option target', 200)
            _string(option.condition, 'option condition', 2000)
            _string(option.detail, 'option detail', 200)
            if option.hint not in HINTS:
                raise ProjectError("An answer's hint is right, wrong, better, worse or none")
            if any(ord(c) < 32 for c in option.detail) or any(ord(c) < 32 and c != '\n' for c in option.text):
                raise ProjectError('An answer and its detail are plain text')
    if not isinstance(project.characters, list) or len(project.characters) > 199:
        raise ProjectError('At most 199 reusable characters are supported')
    character_ids = set()
    for character in project.characters:
        if not isinstance(character, Character):
            raise ProjectError('Invalid character definition')
        _string(character.id, 'character ID', 100)
        _string(character.name, 'character name', 200)
        if not character.id or character.id in character_ids:
            raise ProjectError('Character IDs must be nonempty and unique')
        character_ids.add(character.id)
        _integer(character.theme, 0, 3, 'Character color')
        if character.speaker_type not in (None, *SPEAKER_TYPES):
            raise ProjectError(f'{character.name}: a speaker type is one of {", ".join(SPEAKER_TYPES)} (or none)')
        if not isinstance(character.expressions, list) or len(character.expressions) not in (0, 5):
            raise ProjectError('Character expressions need exactly five slots')
        for resource in (character.portrait, *character.expressions):
            if resource is not None:
                _integer(resource, 0, 32767, 'Character image')
    if project.language not in ('en', 'fr', 'it', 'de', 'es'):
        raise ProjectError('Choose en, fr, it, de or es as the export language')
    if not isinstance(project.locales, dict) or set(project.locales) - {'en', 'fr', 'it', 'de', 'es'}:
        raise ProjectError('Invalid translation languages')
    for language, translations in project.locales.items():
        if not isinstance(translations, dict):
            raise ProjectError('Translations must map field keys to text')
        for key, value in translations.items():
            _string(key, 'translation key', 300)
            _string(value, 'translated text')
    if not isinstance(project.native, dict):
        raise ProjectError('Invalid native archive data')
    if not isinstance(project.journal, list) or len(project.journal) > JOURNAL_STATS:
        raise ProjectError(f'The quest journal shows at most {JOURNAL_STATS} stats')
    for stat in project.journal:
        if not isinstance(stat, dict) or set(stat) != {'label', 'key', 'prefix'}:
            raise ProjectError('A journal stat is {label, key, prefix}')
        _string(stat['label'], 'journal stat label', 40)
        if not stat['label'].strip():
            raise ProjectError('A journal stat needs a label')
        _integer(stat['key'], 0, 32767, 'Journal stat key')
        _string(stat['prefix'], 'journal stat prefix', 4)
    from .calendar import validate_calendars
    validate_calendars(project.calendars)
    if not isinstance(project.optional_art, dict) or set(project.optional_art) - set(OPTIONAL_ART_ADDONS):
        raise ProjectError('Optional art comes from ' + ' or '.join(OPTIONAL_ART_ADDONS))
    for table in project.optional_art.values():
        if not isinstance(table, dict) or len(table) > 2000:
            raise ProjectError('Optional art maps the project\'s pictures to the add-on\'s')
        for own, target in table.items():
            if not isinstance(own, str) or not own.isdigit():
                raise ProjectError('Optional art names a project picture by its number')
            _integer(int(own), 26000, 32767, 'An optional-art picture')
            _integer(target, 0, 32767, "An add-on's picture")
    if not isinstance(project.emoticons, list) or len(project.emoticons) != len(EMOTICONS):
        raise ProjectError(f'Emoticon images need exactly {len(EMOTICONS)} slots')
    for resource in project.emoticons:
        if resource is not None:
            _integer(resource, 0, 32767, 'Emoticon image')
    if not isinstance(project.assets, list) or len(project.assets) > 2000:
        raise ProjectError('Too many image assets')
    ids, size = set(), 0
    for asset in project.assets:
        if not isinstance(asset, Asset):
            raise ProjectError('Invalid asset')
        _integer(asset.id, 0, 32767, 'Asset ID')
        _string(asset.name, 'asset name', 1000)
        if asset.id in ids:
            raise ProjectError(f'Duplicate asset ID: {asset.id}')
        ids.add(asset.id)
        if asset.addon:
            if asset.data is not None or asset.id < 26000:
                raise ProjectError(f'{asset.name}: an add-on\'s asset holds no data of its own and an episode ID')
            if asset.addon not in {entry['id'] for entry in project.addons}:
                raise ProjectError(f'{asset.name}: the project doesn\'t declare the {asset.addon} add-on')
        elif asset.data is None:
            if asset.id >= 25000:
                raise ProjectError('Only base-bank images may be external references')
        else:
            if (asset.id < 26000 and not project.native) or not isinstance(asset.data, bytes):
                raise ProjectError('Embedded images must use episode IDs starting at 26000')
            size += len(asset.data)
            if len(asset.data) > MAX_ASSET_BYTES or size > MAX_ASSET_BYTES:
                raise ProjectError('Embedded images exceed 64 MiB')


def atomic_write(path: Path, data: bytes):
    """Replace only after the complete file has reached disk."""
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name,
                                         suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def project_record(project: Project):
    validate_structure(project)
    data = asdict(project)
    for asset, record in zip(project.assets, data['assets']):
        record['data'] = base64.b64encode(asset.data).decode('ascii') if asset.data is not None else None
    return dict(format=FORMAT, version=VERSION, **data)


def project_bytes(project: Project, path: Path) -> bytes:
    data = project_record(project)
    if project.library:
        try:
            data['library'] = Path(os.path.relpath(Path(project.library).resolve(), Path(path).resolve().parent)).as_posix()
        except ValueError:  # Separate Windows volumes.
            data['library'] = str(Path(project.library).resolve())
    encoded = (json.dumps(data, indent=2,
                          ensure_ascii=False) + '\n').encode('utf-8')
    if len(encoded) > MAX_PROJECT_BYTES:
        raise ProjectError('Project file exceeds 96 MiB')
    return encoded


def save_project(project: Project, path: Path):
    atomic_write(path, project_bytes(project, path))


def _construct(kind, data):
    if not isinstance(data, dict) or set(data) != {f.name for f in fields(kind)}:
        raise ProjectError(f'Invalid {kind.__name__} fields')
    return kind(**data)


def _upgrade_episode_links(nodes):
    """Retire the unreleased link extension, preserving its optional message."""
    ids = {node.id for node in nodes}
    endings = []
    for node in nodes:
        if node.kind != 'episode_link': continue
        if not isinstance(node.params, dict): raise ProjectError('Node parameters must be an object')
        title = node.params.get('title', 'Next episode')
        node.kind, node.params = 'end', {}
        if node.text:
            base = node.id[:180] + '_end'
            target, suffix = base, 1
            while target in ids:
                target, suffix = f'{base}_{suffix}', suffix + 1
            ids.add(target)
            endings.append(Node(target, 'end', label='End episode', scene=node.scene,
                                x=min(100000, node.x + 320), y=node.y))
            node.kind, node.params, node.next = 'message', {'title': title}, target
    nodes.extend(endings)


def project_from_record(data):
    from copy import deepcopy
    data = deepcopy(data)
    try:
        if (not isinstance(data, dict) or data.pop('format', None) != FORMAT
                or type(data.get('version')) is not int or data['version'] not in (1, 2, VERSION)):
            raise ProjectError('Unsupported episode project format or version')
        version = data.pop('version')
        if version == 1:
            data.update(characters=[], locales={}, language='en', native={})
            for node in data['nodes']:
                node.update(scene=25001, character='', expression=0, params={})
                for option in node['options']:
                    option['condition'] = ''
        if version < 3:
            data['emoticons'] = [None] * len(EMOTICONS)
        # shshd-runtime: added within version 3, which hasn't been in a release: a project saved before them has neither.
        data.setdefault('addons', [])
        data.setdefault('options', {})
        data.setdefault('episode_version', None)
        data.setdefault('description', '')
        data.setdefault('price', '')
        data.setdefault('series', '')
        data.setdefault('journal', [])
        data.setdefault('optional_art', {})
        data.setdefault('calendars', [])
        data.setdefault('speaker_names', {})
        data.setdefault('corrections', {})
        for character in data.get('characters') or ():
            if isinstance(character, dict):
                character.setdefault('speaker_type', None)
        for node in data['nodes']:
            for option in node.get('options', ()):
                if isinstance(option, dict):
                    option.setdefault('detail', '')
                    option.setdefault('hint', '')
        for asset in data['assets']:
            asset.setdefault('addon', '')
        nodes = []
        for record in data['nodes']:
            node = _construct(Node, record)
            node.options = [_construct(Choice, option) for option in node.options]
            nodes.append(node)
        _upgrade_episode_links(nodes)
        data['nodes'] = nodes
        data['characters'] = [_construct(Character, c) for c in data['characters']]
        assets = []
        for record in data['assets']:
            asset = _construct(Asset, record)
            if asset.data is not None:
                asset.data = base64.b64decode(asset.data, validate=True)
            assets.append(asset)
        data['assets'] = assets
        project = _construct(Project, data)
        validate_structure(project)
        return project
    except (KeyError, TypeError, ValueError, UnicodeError, binascii.Error, RecursionError, AttributeError) as error:
        raise ProjectError(f'Cannot read episode project: {error}') from error


def project_from_bytes(data: bytes, path: Path) -> Project:
    path = Path(path)
    if len(data) > MAX_PROJECT_BYTES:
        raise ProjectError('Project file exceeds 96 MiB')
    try:
        project = project_from_record(json.loads(data.decode('utf-8')))
        if project.library:
            project.library = str((path.resolve().parent / project.library).resolve())
        return project
    except (KeyError, TypeError, ValueError, UnicodeError, binascii.Error, RecursionError) as error:
        raise ProjectError(f'Cannot read episode project: {error}') from error


def load_project(path: Path) -> Project:
    path = Path(path)
    if path.stat().st_size > MAX_PROJECT_BYTES:
        raise ProjectError('Project file exceeds 96 MiB')
    return project_from_bytes(path.read_bytes(), path)
