"""shshd-runtime: an add-on being made in the Creator (CREATOR_ADDON_MAKER_PLAN.md, stage 1; docs/ADDONS.md "Writing your
own"). The add-on project is the packer's own folder:

- `addon.json`: id, title, revision (and the game it's for, which the manifest also says);
- `features.json`: the manifest (addon_features), which this module keeps from what the folder holds and the maker sets;
- numbered files, each a resource: `26000 Beach.jpg`;
- `_creator.json`: the maker's names and kinds for the files (the packer leaves `_` files out).
- `26947 help.json`: its game's Help pages (addon_help; ADDON_HELP_PLAN.md stage 6), written from the folder.

Files go in by kind, each kind with its own numbers (KINDS), so the maker never picks a number. Two specs are written
from the folder rather than edited: 26998 (the portraits' looks and the backdrops' 4:3 slices, in the format User Test's
and Claire Hart's add-ons use) and 26960 (the Title Screen Look). Checking and packing are the packer's
(`exp_runtime.addon_pack`), in memory, so what's checked is what's packed.

Nothing here needs Qt: the Creator's add-on window and its MCP tools both work through `AddonFolder`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import zlib

from .model import atomic_write

ADDON_JSON, FEATURES_JSON, CREATOR_JSON = 'addon.json', 'features.json', '_creator.json'
SPEAKERS_JSON = 'speaker_types.json'      # its people's types (addon_pack.speaker_key; GENDER_KEY_PLAN.md G2)
SPEAKER_PARTS = ('looks', 'pictures', 'names')
SPEAKER_TYPES = ('blue', 'pink', 'gray')     # a look's or picture's; a name may also be 'person' (SHS's yellow box)
FEATURES = 26948                     # the manifest's own resource (addon_features.FEATURES): never a file's
LOOKS_SPEC = 26998                   # looks and 4:3 slices (look_banks / backdrop_slices), written from the folder
TITLE_SPEC = 26960                   # the Title Screen Look's spec, written from the folder
ICON_SPEC = 26950                    # the picker icon spec (tools/translate/addon_icons.py), written from the folder
SKIN_SPEC = 29100                    # the Story UI skin's spec (addon_skin.py), written from the folder
HELP_SPEC = 26947                    # the Help record (addon_help.HELP), written from the folder
LOOK_BASE = 30000                    # a look's number: LOOK_BASE + 5 n (assets.addon_looks)
PICTURES = ('.png', '.jpg', '.jpeg')
AUDIO = ('.mp3', '.wav', '.ogg')
FONTS = ('.ttf', '.otf', '.txt')     # (a font's licence beside it)
# Each kind's numbers (spans, in order of use), what it takes, and its name in the window.
KINDS = {
    'backdrop': (((26000, 26799),), PICTURES, 'Backdrops'),
    'music': (((26800, 26899),), AUDIO, 'Music'),
    'sound': (((26900, 26947), (29900, 29999)), AUDIO, 'Sounds'),
    'portrait': (((28000, 28999),), PICTURES, 'Portraits'),
    'picture': (((29200, 29899),), PICTURES, 'Pictures'),
    'font': (((29190, 29199),), FONTS, 'Fonts'),
    'round': (((27100, 27999),), PICTURES, 'Round pictures'),        # (scenes and their objects: addon_rounds.py)
}
ROUND_NUMBERS = range(27000, 27100)  # the round spec and its scenes' sprite packs, written when packing (addon_rounds.py)
GENERATED = {FEATURES, LOOKS_SPEC, TITLE_SPEC, ICON_SPEC, SKIN_SPEC, HELP_SPEC}
NUMBERED = re.compile(r'(\d+)(?:[ ._-](.*))?')
ID = re.compile(r'[a-z][a-z0-9-]{1,23}')          # (within the packer's addons.IDENTIFIER: no _)
FACES = ('Normal', 'Angry', 'Happy', 'Sad', 'Surprised')   # a look's five faces, CoD's expressions in order
GAMES = ('cod', 'shs')


class AddonFolderError(ValueError):
    pass


@dataclass
class Entry:
    """A numbered file: its number, kind (KINDS, or 'file' for one kept as it is: a skin, rounds, a spec), name, file."""
    number: int
    kind: str
    name: str
    file: str


def default_pack(addon_id):
    """A pack number for the add-on's settings (the manifest's `pack`): 32300-32699 by its id, clear of the built-in
    games' and translations' packs and the packer's own default (32200). The maker may change it."""
    return 32300 + zlib.crc32(addon_id.encode('utf-8')) % 400


def kind_of(number, suffix):
    """The kind a file's number and suffix make it, or 'file'."""
    for kind, (spans, suffixes, _) in KINDS.items():
        if suffix.lower() in suffixes and any(low <= number <= high for low, high in spans):
            return kind
    return 'file'


def clean_name(name):
    """A name fit for a file name: no path separators or reserved characters, at most 60 characters."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str(name)).strip(' .') or 'untitled'
    return name[:60]


@dataclass
class AddonFolder:
    path: Path
    about: dict = field(default_factory=dict)          # addon.json
    manifest: dict = field(default_factory=dict)       # features.json (version, game, and what's declared)
    entries: dict = field(default_factory=dict)        # number -> Entry
    looks: list = field(default_factory=list)          # [{name, faces: [5 portrait numbers]}]
    slices: dict = field(default_factory=dict)         # backdrop number -> its 4:3 slice's centre x (its pixels)
    title_look: dict = field(default_factory=dict)     # {background, logo, centre [x, y], scale}: the Title Screen Look
    icon: dict = field(default_factory=dict)           # {picture, smooth}: its picker icon (26950, addon_icons.py)
    skin: dict = field(default_factory=dict)           # its Story UI skin's spec (29100, addon_skin.py), {} for none
    rounds: dict = field(default_factory=dict)         # its rounds as made here (_rounds.json, addon_rounds.py), {} for none
    speakers: dict = field(default_factory=dict)       # who its people are (speaker_types.json): {looks, pictures, names}
    help: list = field(default_factory=list)           # its game's Help pages, [{title, body}] (26947, addon_help)
    other_help: dict = field(default_factory=dict)     # pages a script wrote for other game keys, kept as they are
    help_phone: bool = False                           # its Help record's `phone_original`: made here, not from a phone

    # -- making and opening --------------------------------------------------------------------------------------------
    @classmethod
    def create(cls, path, addon_id, title, game, *, revision=1, pack=None):
        """A new, empty add-on folder at `path` (made; it must be empty or new)."""
        path = Path(path)
        if not ID.fullmatch(addon_id or ''):
            raise AddonFolderError('an add-on id is 2-24 lower case letters, digits and -, starting with a letter')
        if game not in GAMES:
            raise AddonFolderError(f'the game is one of {", ".join(GAMES)}')
        if not isinstance(title, str) or not title.strip():
            raise AddonFolderError('an add-on needs a title')
        if path.exists() and any(path.iterdir()):
            raise AddonFolderError(f'{path} is not empty: make an add-on in a new folder')
        path.mkdir(parents=True, exist_ok=True)
        folder = cls(path, {'id': addon_id, 'title': title.strip(), 'revision': int(revision)},
                     {'version': 1, 'game': game, 'pack': pack or default_pack(addon_id)})
        folder.save()
        return folder

    @classmethod
    def open(cls, path):
        """An add-on folder: one made here, or any folder the packer takes (User Test's: its files' kinds are inferred)."""
        path = Path(path)
        try:
            about = json.loads((path / ADDON_JSON).read_text(encoding='utf-8'))
        except FileNotFoundError as error:
            raise AddonFolderError(f'{path} has no {ADDON_JSON}: not an add-on folder') from error
        except ValueError as error:
            raise AddonFolderError(f'{ADDON_JSON}: not JSON: {error}') from error
        manifest = {}
        if (path / FEATURES_JSON).is_file():
            try:
                manifest = json.loads((path / FEATURES_JSON).read_text(encoding='utf-8'))
            except ValueError as error:
                raise AddonFolderError(f'{FEATURES_JSON}: not JSON: {error}') from error
        if not manifest.get('game'):
            manifest = dict(manifest, version=1, game=about.get('game', 'cod'))
        made = {}
        if (path / CREATOR_JSON).is_file():
            try:
                made = json.loads((path / CREATOR_JSON).read_text(encoding='utf-8'))
            except ValueError:
                made = {}
        named = {int(k): v for k, v in (made.get('entries') or {}).items() if str(k).isdigit() and isinstance(v, dict)}
        folder = cls(path, about, manifest)
        from .addon_rounds import ROUNDS_JSON
        if (path / ROUNDS_JSON).is_file():
            try:
                folder.rounds = json.loads((path / ROUNDS_JSON).read_text(encoding='utf-8'))
            except ValueError as error:
                raise AddonFolderError(f'{ROUNDS_JSON}: not JSON: {error}') from error
        if (path / SPEAKERS_JSON).is_file():
            try:
                speakers = json.loads((path / SPEAKERS_JSON).read_text(encoding='utf-8'))
            except ValueError as error:
                raise AddonFolderError(f'{SPEAKERS_JSON}: not JSON: {error}') from error
            if isinstance(speakers, dict):
                folder.speakers = {part: dict(speakers.get(part) or {}) for part in SPEAKER_PARTS
                                   if isinstance(speakers.get(part), dict) and speakers.get(part)}
        for file in sorted(path.iterdir()):
            match = NUMBERED.fullmatch(file.name) if file.is_file() else None
            if match is None or file.name.startswith(('_', '.')):
                continue
            number = int(match.group(1))
            if number in GENERATED or folder.rounds and number in ROUND_NUMBERS:
                continue                                    # (written from the folder, not edited)
            mine = named.get(number, {})
            stem = Path(match.group(2) or '').stem or file.stem
            folder.entries[number] = Entry(number, mine.get('kind') or kind_of(number, file.suffix),
                                           mine.get('name') or stem, file.name)
        folder._read_specs()
        return folder

    def _read_specs(self):
        """The looks, slices and title look from the folder's 26998 and 26960 (made here or by a script)."""
        spec = self._read_json(LOOKS_SPEC)
        if isinstance(spec, dict):
            names = spec.get('look_names') if isinstance(spec.get('look_names'), list) else []
            self.looks = [{'name': names[n] if n < len(names) else f'Look {n + 1}', 'faces': list(faces)}
                          for n, faces in enumerate(spec.get('looks') or []) if isinstance(faces, list) and len(faces) == 5]
            for name, entry in (spec.get('scenes') or {}).items():
                if isinstance(entry, list) and len(entry) == 2 and all(type(v) is int for v in entry):
                    self.slices[entry[0]] = entry[1]
                    if entry[0] in self.entries and self.entries[entry[0]].name in ('', str(entry[0])):
                        self.entries[entry[0]].name = name
        spec = self._read_json(SKIN_SPEC)
        if isinstance(spec, dict):
            self.skin = spec
        spec = self._read_json(ICON_SPEC)
        if isinstance(spec, dict) and isinstance(spec.get('games'), list) and spec['games']:
            game = spec['games'][0]
            if isinstance(game, dict) and type(game.get('icon')) is int:
                self.icon = {'picture': game['icon'], 'smooth': game.get('smooth', True) is not False}
        spec = self._read_json(HELP_SPEC)
        if isinstance(spec, dict) and isinstance(spec.get('games'), dict):
            self.help_phone = spec.get('phone_original', True) is not False
            for key, pages in spec['games'].items():
                if key == self.game_key and isinstance(pages, list):
                    self.help = [{'title': str(page.get('title', '')), 'body': str(page.get('body', ''))}
                                 for page in pages if isinstance(page, dict)]
                else:
                    self.other_help[key] = pages
        spec = self._read_json(TITLE_SPEC)
        if isinstance(spec, dict):
            try:
                self.title_look = {'background': spec['background']['cover']['id'], 'logo': spec['title']['picture']['id'],
                                   'centre': list(spec['title']['centre']), 'scale': spec['title']['picture']['scale']}
            except (KeyError, TypeError):
                self.title_look = {}

    def _read_json(self, number):
        for file in self.path.glob(f'{number}*'):
            if NUMBERED.fullmatch(file.name) and int(NUMBERED.fullmatch(file.name).group(1)) == number:
                try:
                    return json.loads(file.read_text(encoding='utf-8'))
                except ValueError as error:
                    # (read as none, the next change deleted it, and the looks or Help pages with it: audit CRE-8)
                    raise AddonFolderError(f'{file.name}: not JSON: {error}') from error
        return None

    # -- what it is ----------------------------------------------------------------------------------------------------
    @property
    def addon_id(self):
        return self.about.get('id')

    @property
    def game_key(self):
        """Its add-on game's key, which its Help is filed under: its Title Screen Look's (the add-on id for one made here;
        a script's may differ, User Test's `usertest`), else its picker icon's, else the add-on id."""
        key = (self.manifest.get('title_look') or {}).get('key')
        if not key:
            spec = self._read_json(ICON_SPEC)
            games = spec.get('games') if isinstance(spec, dict) else None
            key = games[0].get('key') if isinstance(games, list) and games and isinstance(games[0], dict) else None
        return key or self.addon_id

    @property
    def game(self):
        return self.manifest.get('game')

    def of_kind(self, kind):
        return [entry for number, entry in sorted(self.entries.items()) if entry.kind == kind]

    def entry(self, number):
        found = self.entries.get(int(number))
        if found is None:
            raise AddonFolderError(f'the add-on has no resource {number}')
        return found

    # -- files -----------------------------------------------------------------------------------------------------------
    def next_number(self, kind, avoid=(), block=1):
        """The first free number of `kind`'s, not in `avoid` (an episode's own numbers, when moving its files in). `block`
        5: one starting a free run of five (an episode's portrait, whose expressions the game looks for after it)."""
        if kind not in KINDS:
            raise AddonFolderError(f'a kind is one of {", ".join(KINDS)}')
        taken = set(self.entries) | GENERATED | set(avoid)
        for low, high in KINDS[kind][0]:
            for number in range(low, high + 1, block):
                if not taken.intersection(range(number, number + block)) and number + block - 1 <= high:
                    return number
        raise AddonFolderError(f'the add-on has no room for more {KINDS[kind][2].lower()}')

    def add(self, kind, data, suffix, name, *, number=None):
        """Put a file of `kind` in: `data` its bytes, `suffix` its type ('.png'), `name` the maker's. Returns its number.
        `number` places it by hand: a file kept as it is (kind 'file') needs one; any other may keep the number it had (an
        episode's file moved in)."""
        suffix = suffix.lower() if suffix.startswith('.') else '.' + suffix.lower()
        if kind != 'file':
            if kind not in KINDS:
                raise AddonFolderError(f'a kind is one of {", ".join(KINDS)}, or file')
            if suffix not in KINDS[kind][1]:
                raise AddonFolderError(f'{KINDS[kind][2]} take {", ".join(KINDS[kind][1])}')
        if number is not None or kind == 'file':
            if number is None or not 10 <= int(number) <= 65535 or int(number) in GENERATED:
                raise AddonFolderError('a file placed by hand needs its own number (10-65535, not 26948, 26950, 26960, 26998 '
                                       'or 29100)')
            number = int(number)
            if number in self.entries:
                raise AddonFolderError(f'resource {number} is taken by {self.entries[number].file}')
        else:
            number = self.next_number(kind)
        name = clean_name(name)
        file = f'{number} {name}{suffix}'
        (self.path / file).write_bytes(data)
        self.entries[number] = Entry(number, kind, name, file)
        self.save()
        return number

    def replace(self, number, data, suffix=None):
        """New bytes for a file (the same kind; a picture may change between PNG and JPEG)."""
        entry = self.entry(number)
        old = self.path / entry.file
        if suffix is not None:
            suffix = suffix.lower() if suffix.startswith('.') else '.' + suffix.lower()
            if entry.kind in KINDS and suffix not in KINDS[entry.kind][1]:
                raise AddonFolderError(f'{KINDS[entry.kind][2]} take {", ".join(KINDS[entry.kind][1])}')
            entry.file = f'{number} {entry.name}{suffix}'
        if old.name != entry.file and old.exists():
            old.unlink()
        (self.path / entry.file).write_bytes(data)
        self.save()

    def rename(self, number, name):
        entry = self.entry(number)
        name = clean_name(name)
        new = f'{number} {name}{Path(entry.file).suffix}'
        (self.path / entry.file).rename(self.path / new)
        entry.name, entry.file = name, new
        self.save()

    def remove(self, number):
        """Take a file out, and whatever the add-on said about it (a slice, ambience, a look's face, a setting)."""
        entry = self.entry(number)
        (self.path / entry.file).unlink(missing_ok=True)
        del self.entries[entry.number]
        self.slices.pop(entry.number, None)
        loops = (self.manifest.get('ambience') or {}).get('loops') or {}
        for backdrop in [b for b, loop in loops.items() if int(b) == entry.number or loop[0] == entry.number]:
            del loops[backdrop]
        if 'ambience' in self.manifest and not loops:
            del self.manifest['ambience']
        for look in self.looks:
            look['faces'] = [None if face == entry.number else face for face in look['faces']]
        self.speakers.get('pictures', {}).pop(str(entry.number), None)
        self._tidy_speakers()
        for part, key in (('side_backdrop', 'resource'), ('title_music', 'resource')):
            if (self.manifest.get(part) or {}).get(key) == entry.number:
                del self.manifest[part]
        if self.manifest.get('frame_backdrop') == entry.number:
            del self.manifest['frame_backdrop']
        if entry.number in (self.title_look.get('background'), self.title_look.get('logo')):
            self.title_look = {}
        if self.icon.get('picture') == entry.number:
            self.icon = {}
        self.save()

    def read(self, number):
        return (self.path / self.entry(number).file).read_bytes()

    # -- what it declares ----------------------------------------------------------------------------------------------
    def choice(self):
        """A choice's key and name for the settings this add-on adds (Backdrop, Title Screen Look and Music, Story UI)."""
        return {'key': self.addon_id, 'name': self.about.get('title', self.addon_id)[:40]}

    def set_identity(self, *, title=None, revision=None, pack=None):
        if title is not None:
            if not title.strip():
                raise AddonFolderError('an add-on needs a title')
            self.about['title'] = title.strip()
        if revision is not None:
            if type(revision) is not int or revision < 1:
                raise AddonFolderError('the revision is a whole number from 1')
            self.about['revision'] = revision
        if pack is not None:
            if type(pack) is not int or not 1 <= pack <= 65535:
                raise AddonFolderError('the pack is a whole number from 1 to 65535')
            self.manifest['pack'] = pack
        self.save()

    def set_tag(self, code=None, *, badge=None, colour=None, category=None):
        """The episodes' tag (" (UST)", their list badge and category), or none (code None)."""
        if code is None:
            self.manifest.pop('tag', None)
        else:
            self.manifest['tag'] = {'code': code, 'badge': badge or code[:4], 'colour': list(colour or (52, 120, 40)),
                                    'category': category or self.about.get('title', code)}
        self.save()

    def set_flag(self, name, on):
        """A yes/no part: primary, narration_portraits, story_photo, case_titles."""
        if name not in ('primary', 'narration_portraits', 'story_photo', 'case_titles'):
            raise AddonFolderError(f'{name} is not a yes/no part')
        if on:
            self.manifest[name] = True
        else:
            self.manifest.pop(name, None)
        self.save()

    def _of(self, number, *kinds):
        entry = self.entry(number)
        if entry.kind not in kinds:
            raise AddonFolderError(f'{entry.file} is not one of the add-on\'s {" or ".join(KINDS[k][2].lower() for k in kinds)}')
        return entry.number

    def set_frame_backdrop(self, number):
        """The picture behind the frame (None: none)."""
        if number is None:
            self.manifest.pop('frame_backdrop', None)
        else:
            self.manifest['frame_backdrop'] = self._of(number, 'backdrop', 'picture')
        self.save()

    def set_side_backdrop(self, number):
        """A choice for the Backdrop setting (None: none)."""
        if number is None:
            self.manifest.pop('side_backdrop', None)
        else:
            self.manifest['side_backdrop'] = dict(self.choice(), resource=self._of(number, 'backdrop', 'picture'))
        self.save()

    def set_title_music(self, number):
        """A choice for Title Screen Music (None: none)."""
        if number is None:
            self.manifest.pop('title_music', None)
        else:
            self.manifest['title_music'] = dict(self.choice(), resource=self._of(number, 'music'))
        self.save()

    def set_title_look(self, background=None, logo=None, *, centre=(384, 300), scale=1.0):
        """The Title Screen Look: a background picture (cover), and optionally a logo at `centre` (in its 768 x 1024
        portrait frame) and `scale`. background None: no look."""
        if background is None:
            self.title_look = {}
            self.manifest.pop('title_look', None)
        else:
            self.title_look = {'background': self._of(background, 'backdrop', 'picture'),
                               'logo': self._of(logo, 'picture', 'backdrop') if logo is not None else None,
                               'centre': [int(centre[0]), int(centre[1])], 'scale': float(scale)}
            self.manifest['title_look'] = dict(self.choice(), spec=TITLE_SPEC)
        self.save()

    def set_ambience(self, backdrop, sound, share=0.5):
        """While `backdrop` shows, `sound` loops under the music at `share` of Sound's volume (sound None: no loop)."""
        backdrop = self._of(backdrop, 'backdrop')
        loops = self.manifest.setdefault('ambience', {}).setdefault('loops', {})
        if sound is None:
            loops.pop(str(backdrop), None)
        else:
            if not 0 < share <= 1:
                raise AddonFolderError('a loop\'s share of the volume is above 0, at most 1')
            loops[str(backdrop)] = [self._of(sound, 'sound'), round(float(share), 3)]
        if not loops:
            self.manifest.pop('ambience', None)
        self.save()

    def set_slice(self, backdrop, centre_x):
        """A backdrop's 4:3 slice (4:3 Layout), centred at `centre_x` of its own pixels (None: none)."""
        backdrop = self._of(backdrop, 'backdrop')
        if centre_x is None:
            self.slices.pop(backdrop, None)
        else:
            self.slices[backdrop] = int(centre_x)
        self.save()

    def set_icon(self, number, smooth=True):
        """Its picker icon: a square picture (`smooth` False for pixel art, scaled nearest). None: none."""
        self.icon = {} if number is None else {'picture': self._of(number, 'picture', 'portrait'), 'smooth': bool(smooth)}
        self.save()

    def new_skin(self, box=(246, 240, 226), border=(70, 52, 36), accent=(94, 140, 60), text=(40, 32, 24)):
        """A Story UI skin to start from: plain pieces drawn in these colours (pictures of the add-on, to replace with the
        maker's own art) and a spec over them on CoD's own fonts."""
        from .addon_skin import starter_pieces, starter_spec
        if self.skin:
            raise AddonFolderError('the add-on has a skin; edit it, or remove it first')
        numbers = {}
        for piece, data in starter_pieces(box, border, accent).items():
            numbers[piece] = self.add('picture', data, '.png', f'skin {piece.replace("_", " ")}')
        self.skin = starter_spec(numbers, text=text)
        self.save()
        return numbers

    def set_skin(self, spec):
        """The skin's spec, whole (an edited copy of `skin`, or one made elsewhere); {} or None: no skin (its pictures
        stay)."""
        if spec and (not isinstance(spec, dict) or spec.get('version') != 1):
            raise AddonFolderError('a skin spec is a JSON object with "version": 1')
        self.skin = dict(spec or {})
        self.save()

    def set_font_prefix(self, prefix):
        """The skin's font prefix (its own fonts: font_names like PREFIX15, PREFIXItalic15), None for none."""
        if prefix is not None and not re.fullmatch(r'[A-Za-z][A-Za-z0-9]{1,15}', prefix):
            raise AddonFolderError('a font prefix is 2-16 letters and digits, starting with a letter')
        skin = dict(self.manifest.get('skin') or {})
        if prefix:
            skin['font_prefix'] = prefix
        else:
            skin.pop('font_prefix', None)
        self.manifest['skin'] = skin
        self.save()

    # -- rounds (addon_rounds.py) ---------------------------------------------------------------------------------------
    def start_rounds(self):
        """Rounds made here (their spec written when packing). Refused where the folder holds rounds made elsewhere."""
        from .addon_rounds import empty
        if self.rounds:
            return
        if any(n in ROUND_NUMBERS for n in self.entries):
            raise AddonFolderError('the add-on holds rounds made elsewhere (resources 27000-27099): keep them as files')
        self.rounds = empty(self.addon_id)
        self.save()

    def _scene(self, name):
        scene = self.rounds.get('scenes', {}).get(name)
        if scene is None:
            raise AddonFolderError(f'the add-on has no scene {name!r}')
        return scene

    def add_scene(self, name, data, suffix):
        """A scene: its picture without its objects (a round picture)."""
        self.start_rounds()
        name = clean_name(name)
        if name in self.rounds['scenes']:
            raise AddonFolderError(f'the add-on has a scene {name!r}')
        number = self.add('round', data, suffix, f'{name} scene')
        self.rounds['scenes'][name] = {'base': number, 'objects': [], 'groups': []}
        self.save()
        return name

    def add_object(self, scene, data, suffix, name, at=None):
        """An object of `scene`: a transparent picture, placed at `at` (its top left, in the scene's pixels; by default in
        the middle). Returns its place in the scene's objects."""
        held = self._scene(scene)
        number = self.add('round', data, suffix, f'{scene} {name}')
        if at is None:
            from .addon_rounds import _size
            sw, sh = _size(self.read(held['base']))
            w, h = _size(data)
            at = [(sw - w) // 2, (sh - h) // 2]
        held['objects'].append({'name': clean_name(name), 'picture': number, 'at': [int(at[0]), int(at[1])]})
        self.save()
        return len(held['objects']) - 1

    def set_object(self, scene, index, *, name=None, at=None, list_picture=False):
        """An object's name, place (top left) or list picture (a silhouette shown in the list; None: its name)."""
        obj = self._scene(scene)['objects'][index]
        if name is not None:
            obj['name'] = clean_name(name)
        if at is not None:
            obj['at'] = [int(at[0]), int(at[1])]
        if list_picture is not False:
            if list_picture is None:
                obj.pop('list_picture', None)
            else:
                obj['list_picture'] = self._of(list_picture, 'round', 'picture')
        self.save()

    def remove_object(self, scene, index):
        """Take an object out (its picture stays a round picture; groups and rounds that named it follow)."""
        held = self._scene(scene)
        del held['objects'][index]
        shift = lambda i: i - 1 if i > index else i
        for group in held['groups']:
            group['members'] = [shift(m) for m in group['members'] if m != index]
        held['groups'] = [g for g in held['groups'] if len(g['members']) >= 2]
        for entry in self.rounds['rounds']:
            if entry['scene'] == scene:
                entry['always'] = [shift(i) for i in entry.get('always', []) if i != index]
        self.save()

    def group_objects(self, scene, name, members):
        """Count objects together ("Bird x3": found in any order); members leave any group they were in."""
        held = self._scene(scene)
        members = sorted(set(int(m) for m in members))
        if len(members) < 2 or any(not 0 <= m < len(held['objects']) for m in members):
            raise AddonFolderError('a group counts two or more of the scene\'s objects')
        for group in held['groups']:
            group['members'] = [m for m in group['members'] if m not in members]
        held['groups'] = [g for g in held['groups'] if len(g['members']) >= 2]
        held['groups'].append({'name': clean_name(name), 'members': members})
        self.save()

    def ungroup(self, scene, index):
        del self._scene(scene)['groups'][index]
        self.save()

    def set_scene(self, scene, *, list_size=False, to_find=False, rename=None):
        """A scene's own names-at-once and finds (None: the rules'), or its new name."""
        held = self._scene(scene)
        for key, value in (('list_size', list_size), ('to_find', to_find)):
            if value is not False:
                if value is None:
                    held.pop(key, None)
                elif type(value) is not int or not 1 <= value <= (9 if key == 'list_size' else 18):
                    raise AddonFolderError(f'{key} is 1 to {9 if key == "list_size" else 18}')
                else:
                    held[key] = value
        if rename and rename != scene:
            rename = clean_name(rename)
            if rename in self.rounds['scenes']:
                raise AddonFolderError(f'the add-on has a scene {rename!r}')
            self.rounds['scenes'] = {rename if k == scene else k: v for k, v in self.rounds['scenes'].items()}
            for entry in self.rounds['rounds']:
                if entry['scene'] == scene:
                    entry['scene'] = rename
        self.save()

    def remove_scene(self, scene):
        """Take a scene out, and its rounds (its pictures stay)."""
        self._scene(scene)
        del self.rounds['scenes'][scene]
        self.rounds['rounds'] = [r for r in self.rounds['rounds'] if r['scene'] != scene]
        self.save()

    def add_round(self, scene, title='', always=(), spotlight=False):
        """A round of `scene` (its title on the round's screen, its objects always listed). Returns its key, what an
        episode's hidden-object round names."""
        from .addon_rounds import round_key
        held = self._scene(scene)
        if any(not 0 <= i < len(held['objects']) for i in always):
            raise AddonFolderError('an object always listed must be one of the scene\'s')
        if len(self.rounds['rounds']) >= 99:
            raise AddonFolderError('at most 99 rounds')
        self.rounds['rounds'].append({'scene': scene, 'title': title or scene, 'always': sorted(set(always)),
                                      'spotlight': bool(spotlight)})
        self.save()
        return round_key(self.rounds, len(self.rounds['rounds']) - 1)

    def set_round(self, index, **changes):
        entry = self.rounds['rounds'][index]
        for key, value in changes.items():
            if key not in ('title', 'always', 'spotlight', 'scene'):
                raise AddonFolderError(f'a round has no {key}')
            if key == 'scene':
                self._scene(value)
            entry[key] = sorted(set(value)) if key == 'always' else value
        self.save()

    def remove_round(self, index):
        """Take a round out (later rounds' keys move down one)."""
        del self.rounds['rounds'][index]
        self.save()

    def set_rules(self, **rules):
        """The rounds' rules: list_size (1-9), to_find (1-18), scoring, powerups ('sequel' or 'hint'), hint_refill_s,
        spam; key_base moves their keys."""
        record = self.rounds
        for key, value in rules.items():
            if key == 'key_base':
                record['key_base'] = int(value)
            elif key in ('list_size', 'to_find', 'hint_refill_s'):
                record['rules'][key] = int(value)
            elif key in ('scoring', 'spam'):
                record['rules'][key] = bool(value)
            elif key == 'powerups':
                if value not in ('sequel', 'hint'):
                    raise AddonFolderError('power-ups are the sequel\'s, or hint (one refilling Hint)')
                record['rules'][key] = value
            else:
                raise AddonFolderError(f'the rounds have no rule {key}')
        self.save()

    def round_resources(self):
        """{resource: bytes}: the round spec and the scenes' sprite packs, built from the rounds made here."""
        from .addon_rounds import build
        if not self.rounds or not self.rounds.get('scenes'):
            return {}
        return build(self.rounds, self.read)

    def mirror(self, number):
        """Flip a picture left to right (a portrait facing the wrong way: CoD's face left, the player mirrors them for
        the right side)."""
        import io
        from PIL import Image
        entry = self.entry(number)
        with Image.open(io.BytesIO(self.read(number))) as picture:
            flipped = picture.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            out = io.BytesIO()
            flipped.save(out, 'JPEG' if Path(entry.file).suffix.lower() in ('.jpg', '.jpeg') else 'PNG', quality=92)
        self.replace(number, out.getvalue())

    def add_look(self, name, faces):
        """A portrait look: its name and five portrait numbers, Normal to Surprised (a face may repeat). Returns its look
        number (what a character's portrait is set to)."""
        faces = [self._of(face, 'portrait') for face in faces]
        if len(faces) != 5:
            raise AddonFolderError('a look has five faces: ' + ', '.join(FACES))
        self.looks.append({'name': clean_name(name), 'faces': faces})
        self.save()
        return LOOK_BASE + 5 * (len(self.looks) - 1)

    def set_look(self, index, *, name=None, faces=None):
        look = self.looks[index]
        if name is not None:
            new = clean_name(name)
            typed = self.speakers.get('looks', {})
            if look['name'] in typed and new != look['name']:      # (its speaker type goes with it)
                typed[new] = typed.pop(look['name'])
            look['name'] = new
        if faces is not None:
            if len(faces) != 5:
                raise AddonFolderError('a look has five faces: ' + ', '.join(FACES))
            look['faces'] = [self._of(face, 'portrait') for face in faces]
        self.save()

    def remove_look(self, index):
        """Take a look out (the later looks' numbers move down one)."""
        name = self.looks.pop(index)['name']
        if not any(look['name'] == name for look in self.looks):
            self.speakers.get('looks', {}).pop(name, None)
            self._tidy_speakers()
        self.save()

    # -- who its people are (GENDER_KEY_PLAN.md G3) --------------------------------------------------------------------
    def look_type(self, index):
        """A look's speaker type ('blue', 'pink', 'gray') or None (gray in SHS HD's look over Cause of Death)."""
        return self.speakers.get('looks', {}).get(self.looks[index]['name'])

    def set_speaker_type(self, value, *, look=None, picture=None, name=None):
        """Who someone is, for SHS HD's look over Cause of Death (the packer's speaker key, ADDONS.md "Speaker types"): a
        look by index, a picture by number, or a portrait-less speaker's name; `value` 'blue', 'pink' or 'gray' ('person'
        too for a name: SHS's yellow box), None to clear."""
        if sum(part is not None for part in (look, picture, name)) != 1:
            raise AddonFolderError('give one of a look, a picture or a name')
        allowed = SPEAKER_TYPES + (('person',) if name is not None else ())
        if value is not None and value not in allowed:
            raise AddonFolderError(f'a speaker type is one of {", ".join(allowed)} (or none)')
        if look is not None:
            if not 0 <= look < len(self.looks):
                raise AddonFolderError(f'there is no look {look}')
            part, key = 'looks', self.looks[look]['name']
        elif picture is not None:
            self._of(picture, 'portrait', 'picture')
            part, key = 'pictures', str(picture)
        else:
            key = ' '.join(str(name).split())
            if not key:
                raise AddonFolderError('a speaker\'s name is empty')
            part = 'names'
        table = self.speakers.setdefault(part, {})
        if value is None:
            table.pop(key, None)
        else:
            table[key] = value
        self._tidy_speakers()
        self.save()

    def speaker_data(self):
        """speaker_types.json's bytes as the packer takes them, or None: the types of the looks that are packed (a look
        missing a face is left out of the looks spec until it has one, and so is its type)."""
        if not self.speakers:
            return None
        packed = {look['name'] for look in self.looks if all(type(face) is int for face in look['faces'])}
        out = dict(self.speakers, looks={k: v for k, v in self.speakers.get('looks', {}).items() if k in packed})
        out = {part: table for part, table in out.items() if table}
        return json.dumps(out, ensure_ascii=False).encode('utf-8') if out else None

    def _tidy_speakers(self):
        self.speakers = {part: table for part, table in self.speakers.items() if table}

    # -- Help pages (ADDON_HELP_PLAN.md stage 6) -------------------------------------------------------------------------
    def _help_index(self, index):
        if type(index) is not int or not 0 <= index < len(self.help):
            raise AddonFolderError(f'there is no Help page {index} (pages are 0 to {len(self.help) - 1})')
        return index

    def add_help_page(self, title='New page', body='', at=None):
        """A Help page, at the end or at `at`; its index."""
        if not isinstance(title, str) or not title.strip():
            raise AddonFolderError('a Help page needs a title')
        at = len(self.help) if at is None else max(0, min(int(at), len(self.help)))
        self.help.insert(at, {'title': title.strip(), 'body': body or ''})
        self.save()
        return at

    def set_help_page(self, index, *, title=None, body=None):
        index = self._help_index(index)
        if title is not None:
            if not title.strip():
                raise AddonFolderError('a Help page needs a title')
            self.help[index]['title'] = title.strip()
        if body is not None:
            self.help[index]['body'] = body
        self.save()

    def move_help_page(self, index, to):
        index = self._help_index(index)
        page = self.help.pop(index)
        self.help.insert(max(0, min(int(to), len(self.help))), page)
        self.save()

    def remove_help_page(self, index):
        self.help.pop(self._help_index(index))
        self.save()

    def starter_help(self):
        """Adds the usual pages, as drafts to edit (owner, 2026-12-17): How to Play, Rounds when it has rounds, Controls
        and About. Their indexes."""
        from .addon_help_starter import starter_pages
        first = len(self.help)
        rules = (self.rounds or {}).get('rules') or {}
        self.help.extend(starter_pages(self.game, bool((self.rounds or {}).get('rounds')), rules.get('powerups') == 'hint'))
        self.save()
        return list(range(first, len(self.help)))

    # -- writing -------------------------------------------------------------------------------------------------------
    def specs(self):
        """{resource: bytes} of the specs written from the folder (26998, 26960), and the manifest's parts they back."""
        out = {}
        looks = [look for look in self.looks if all(type(face) is int for face in look['faces'])]
        scenes = {self.entries[n].name if n in self.entries else str(n): [n, x] for n, x in sorted(self.slices.items())}
        if looks or scenes:
            spec = {'version': 1}
            if looks:
                spec.update(looks=[look['faces'] for look in looks], look_names=[look['name'] for look in looks])
            if scenes:
                spec['scenes'] = scenes
            out[LOOKS_SPEC] = json.dumps(spec, ensure_ascii=False, indent=1).encode('utf-8')
        if self.skin:
            out[SKIN_SPEC] = json.dumps(self.skin, ensure_ascii=False, indent=1).encode('utf-8')
        if self.icon:
            out[ICON_SPEC] = json.dumps({'version': 1, 'games': [{'key': self.addon_id, 'title': self.about.get('title', ''),
                                                                   'icon': self.icon['picture'],
                                                                   'smooth': self.icon['smooth']}]}).encode('utf-8')
        if self.help or self.other_help:
            games = dict(self.other_help)
            if self.help:
                games[self.game_key] = [dict(page) for page in self.help]
            record = {'version': 1, 'games': games}
            if not self.help_phone:
                record['phone_original'] = False        # (made here: this player's page says nothing of a phone original)
            out[HELP_SPEC] = json.dumps(record, ensure_ascii=False, indent=1).encode('utf-8')
        if self.title_look:
            spec = {'version': 1, 'background': {'cover': {'id': self.title_look['background'], 'scale': 1}}}
            if self.title_look.get('logo') is not None:
                spec['title'] = {'picture': {'id': self.title_look['logo'], 'scale': self.title_look.get('scale', 1)},
                                 'centre': self.title_look.get('centre', [384, 300])}
            out[TITLE_SPEC] = json.dumps(spec).encode('utf-8')
        return out

    def full_manifest(self):
        """The manifest with the parts the written specs back (look_banks, backdrop_slices)."""
        manifest = json.loads(json.dumps(self.manifest))
        specs = self.specs()
        spec = json.loads(specs[LOOKS_SPEC]) if LOOKS_SPEC in specs else {}
        for part, wanted in (('look_banks', 'looks'), ('backdrop_slices', 'scenes')):
            if wanted in spec:
                manifest[part] = {'spec': LOOKS_SPEC, 'base': LOOK_BASE} if part == 'look_banks' else {'spec': LOOKS_SPEC}
            elif (manifest.get(part) or {}).get('spec') == LOOKS_SPEC:
                manifest.pop(part)
        if 'title_look' in manifest and TITLE_SPEC not in specs and manifest['title_look'].get('spec') == TITLE_SPEC:
            manifest.pop('title_look')
        from .addon_rounds import ROUNDS_SPEC, manifest_part
        if self.rounds and self.rounds.get('rounds'):
            manifest['rounds'] = manifest_part(self.rounds)
            # (one recharging Hint: its game offers Unlimited Hints, off by default; owner, 2026-12-01)
            if (self.rounds.get('rules') or {}).get('powerups') == 'hint':
                manifest['hint_setting'] = True
            else:
                manifest.pop('hint_setting', None)
        elif self.rounds and (manifest.get('rounds') or {}).get('spec') == ROUNDS_SPEC:
            manifest.pop('rounds')
            manifest.pop('hint_setting', None)
        held = manifest.get('skin') or {}
        if self.skin:
            # (the manifest needs a font prefix: the add-on's id unless the maker names one for fonts of its own)
            skin = dict(self.choice(), font_prefix=re.sub(r'[^A-Za-z0-9]', '', self.addon_id.upper())[:16])
            skin.update({k: v for k, v in held.items() if k in ('key', 'name', 'font_prefix')}, spec=SKIN_SPEC)
            manifest['skin'] = skin
        elif held.get('spec', SKIN_SPEC) == SKIN_SPEC:
            manifest.pop('skin', None)
        return manifest

    def save(self):
        """addon.json, features.json, _creator.json and the written specs. Each file is replaced whole, and only when it
        changed: a save cut short (a full disk, a power cut) keeps the one before it (audit CRE-8)."""
        from .addon_rounds import ROUNDS_JSON
        text = lambda value: (json.dumps(value, ensure_ascii=False, indent=1) + '\n').encode('utf-8')
        self._replace(ADDON_JSON, text(dict(self.about, game=self.game)))
        self._replace(FEATURES_JSON, text(self.full_manifest()))
        if self.speakers:
            self._replace(SPEAKERS_JSON, text(self.speakers))
        elif (self.path / SPEAKERS_JSON).is_file():
            (self.path / SPEAKERS_JSON).unlink()
        if self.rounds:
            self._replace(ROUNDS_JSON, text(self.rounds))
        entries = {str(n): {'kind': e.kind, 'name': e.name} for n, e in sorted(self.entries.items())}
        self._replace(CREATOR_JSON, text({'version': 1, 'entries': entries}))
        specs = self.specs()
        for number, name in ((LOOKS_SPEC, 'looks.json'), (TITLE_SPEC, 'title.json'), (ICON_SPEC, 'icons.json'),
                             (SKIN_SPEC, 'skin.json'), (HELP_SPEC, 'help.json')):
            name = f'{number} {name}'
            if number in specs:
                self._replace(name, specs[number])
            for old in list(self.path.glob(f'{number}*')):      # (one a script wrote under another name)
                match = NUMBERED.fullmatch(old.name)
                if match and int(match.group(1)) == number and (number not in specs or old.name.lower() != name.lower()):
                    old.unlink()

    def _replace(self, name, data):
        path = self.path / name
        if not path.is_file() or path.read_bytes() != data:
            atomic_write(path, data)

    # -- checking, packing, installing ---------------------------------------------------------------------------------
    def resources(self):
        """{resource: (file name, bytes)} as the packer takes them: the files and the written specs."""
        out = {number: (entry.file, (self.path / entry.file).read_bytes()) for number, entry in self.entries.items()}
        out.update({number: (f'{number}.json', data) for number, data in self.specs().items()})
        out.update({number: (f'{number}.json' if number == 27000 else f'{number}.pack', data)
                    for number, data in self.round_resources().items()})
        return out

    def pack(self, write_to=None):
        """The add-on's bytes, checked by the packer (its PackError says what's wrong); written to `write_to` if given.
        Returns (bytes, manifest, resource numbers)."""
        from exp_runtime.addon_pack import pack_resources
        manifest = self.full_manifest()
        declares = [key for key in manifest if key not in ('version', 'game', 'pack')]
        about = dict(self.about, game=self.game)
        data, checked, numbers = pack_resources(json.dumps(about).encode('utf-8'), self.resources(),
                                                json.dumps(manifest).encode('utf-8') if declares else None,
                                                self.speaker_data())
        if write_to is not None:
            Path(write_to).write_bytes(data)
        return data, checked, numbers

    def check(self):
        """[] when the add-on packs, else what's wrong (the packer's message), and what's worth saying (a look missing
        a face, a slice beyond its backdrop)."""
        problems = []
        for n, look in enumerate(self.looks):
            if not all(type(face) is int for face in look['faces']):
                missing = [FACES[k] for k, face in enumerate(look['faces']) if type(face) is not int]
                problems.append(f'look {look["name"]} has no {", ".join(missing)} face (it is left out until it has)')
        if self.rounds:
            from .addon_rounds import problems as round_problems
            problems.extend(round_problems(self.rounds, set(self.entries)))
            if self.rounds.get('scenes') and not self.rounds.get('rounds'):
                problems.append('the scenes have no rounds yet: an episode plays a round')
        if self.skin:
            from .addon_skin import problems as skin_problems
            problems.extend(skin_problems(self.skin, set(self.entries), self.full_manifest()['skin'].get('font_prefix')))
        typed = self.speakers.get('looks', {})
        if self.game == 'cod' and typed and self.looks:
            unset = [look['name'] for look in self.looks if look['name'] not in typed]
            if unset:
                problems.append(f'no speaker type for {", ".join(unset)}: gray in SHS HD\'s look')
        if self.help and not (self.icon and (self.title_look or self.manifest.get('title_look'))):
            problems.append('its Help pages show only in an add-on game of its own: give it a picker icon and a Title '
                            'Screen Look (Settings)')
        for backdrop, centre in sorted(self.slices.items()):
            size = self.picture_size(backdrop)
            if size and not 0 <= centre <= size[0]:
                problems.append(f'{self.entries[backdrop].name}: its 4:3 slice is centred outside the picture')
        try:
            self.pack()
        except ValueError as error:
            problems.insert(0, str(error))
        return problems

    def picture_size(self, number):
        try:
            from PIL import Image
            import io
            with Image.open(io.BytesIO(self.read(number))) as picture:
                return picture.size
        except Exception:
            return None

    def install(self, library_root, out=None):
        """Pack the add-on and import it into the player library at `library_root` as the player imports one (a newer
        revision replaces the older). Returns the written .exp's path."""
        from exp_runtime.content import ContentLibrary
        out = Path(out) if out is not None else self.path.parent / f'{self.addon_id}.exp'
        self.pack(write_to=out)
        with ContentLibrary(Path(library_root)) as library:
            library.add_episodes([out], replace_addons=True)      # (the maker's own, renamed maybe)
        return out
