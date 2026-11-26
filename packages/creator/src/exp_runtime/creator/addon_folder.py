"""shshd-runtime: an add-on being made in the Creator (CREATOR_ADDON_MAKER_PLAN.md, stage 1; docs/ADDONS.md "Writing your
own"). The add-on project is the packer's own folder:

- `addon.json`: id, title, revision (and the game it's for, which the manifest also says);
- `features.json`: the manifest (addon_features), which this module keeps from what the folder holds and the maker sets;
- numbered files, each a resource: `26000 Beach.jpg`;
- `_creator.json`: the maker's names and kinds for the files (the packer leaves `_` files out).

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

ADDON_JSON, FEATURES_JSON, CREATOR_JSON = 'addon.json', 'features.json', '_creator.json'
FEATURES = 26948                     # the manifest's own resource (addon_features.FEATURES): never a file's
LOOKS_SPEC = 26998                   # looks and 4:3 slices (look_banks / backdrop_slices), written from the folder
TITLE_SPEC = 26960                   # the Title Screen Look's spec, written from the folder
ICON_SPEC = 26950                    # the picker icon spec (tools/translate/addon_icons.py), written from the folder
SKIN_SPEC = 29100                    # the Story UI skin's spec (addon_skin.py), written from the folder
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
}
GENERATED = {FEATURES, LOOKS_SPEC, TITLE_SPEC, ICON_SPEC, SKIN_SPEC}
NUMBERED = re.compile(r'(\d+)(?:[ ._-](.*))?')
ID = re.compile(r'[a-z][a-z0-9_]{1,23}')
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

    # -- making and opening --------------------------------------------------------------------------------------------
    @classmethod
    def create(cls, path, addon_id, title, game, *, revision=1, pack=None):
        """A new, empty add-on folder at `path` (made; it must be empty or new)."""
        path = Path(path)
        if not ID.fullmatch(addon_id or ''):
            raise AddonFolderError('an add-on id is 2-24 lower case letters, digits and _, starting with a letter')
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
        for file in sorted(path.iterdir()):
            match = NUMBERED.fullmatch(file.name) if file.is_file() else None
            if match is None or file.name.startswith(('_', '.')):
                continue
            number = int(match.group(1))
            if number in GENERATED:
                continue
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
                except ValueError:
                    return None
        return None

    # -- what it is ----------------------------------------------------------------------------------------------------
    @property
    def addon_id(self):
        return self.about.get('id')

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
        """A backdrop's 4:3 slice (4:3 Scenes), centred at `centre_x` of its own pixels (None: none)."""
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
            look['name'] = clean_name(name)
        if faces is not None:
            if len(faces) != 5:
                raise AddonFolderError('a look has five faces: ' + ', '.join(FACES))
            look['faces'] = [self._of(face, 'portrait') for face in faces]
        self.save()

    def remove_look(self, index):
        """Take a look out (the later looks' numbers move down one)."""
        del self.looks[index]
        self.save()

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
        """addon.json, features.json, _creator.json and the written specs."""
        about = dict(self.about, game=self.game)
        (self.path / ADDON_JSON).write_text(json.dumps(about, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        (self.path / FEATURES_JSON).write_text(json.dumps(self.full_manifest(), ensure_ascii=False, indent=1) + '\n',
                                               encoding='utf-8')
        entries = {str(n): {'kind': e.kind, 'name': e.name} for n, e in sorted(self.entries.items())}
        (self.path / CREATOR_JSON).write_text(json.dumps({'version': 1, 'entries': entries}, ensure_ascii=False,
                                                         indent=1) + '\n', encoding='utf-8')
        specs = self.specs()
        for number, name in ((LOOKS_SPEC, 'looks.json'), (TITLE_SPEC, 'title.json'), (ICON_SPEC, 'icons.json'),
                             (SKIN_SPEC, 'skin.json')):
            for old in self.path.glob(f'{number}*'):
                if NUMBERED.fullmatch(old.name) and int(NUMBERED.fullmatch(old.name).group(1)) == number:
                    old.unlink()
            if number in specs:
                (self.path / f'{number} {name}').write_bytes(specs[number])

    # -- checking, packing, installing ---------------------------------------------------------------------------------
    def resources(self):
        """{resource: (file name, bytes)} as the packer takes them: the files and the written specs."""
        out = {number: (entry.file, (self.path / entry.file).read_bytes()) for number, entry in self.entries.items()}
        out.update({number: (f'{number}.json', data) for number, data in self.specs().items()})
        return out

    def pack(self, write_to=None):
        """The add-on's bytes, checked by the packer (its PackError says what's wrong); written to `write_to` if given.
        Returns (bytes, manifest, resource numbers)."""
        from exp_runtime.addon_pack import pack_resources
        manifest = self.full_manifest()
        declares = [key for key in manifest if key not in ('version', 'game', 'pack')]
        about = dict(self.about, game=self.game)
        data, checked, numbers = pack_resources(json.dumps(about).encode('utf-8'), self.resources(),
                                                json.dumps(manifest).encode('utf-8') if declares else None)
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
        if self.skin:
            from .addon_skin import problems as skin_problems
            problems.extend(skin_problems(self.skin, set(self.entries), self.full_manifest()['skin'].get('font_prefix')))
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
            library.add_episodes([out])
        return out
