"""shshd-runtime: pack an add-on (CUSTOM_ADDONS_PLAN.md A3; docs/ADDONS.md "Writing your own"): a folder, or its
files in memory (`pack_resources`: the Creator's add-on folders, CREATOR_ADDON_MAKER_PLAN.md). The command line is
`tools/addon_pack.py`.

The folder holds:

- `addon.json`: {"id": "ust", "title": "User Test", "revision": 1} and optionally "pack" (its metadata's pack number; by
  default the manifest's) and "supersedes" ({"old-id": revision}: add-ons this one stands in for).
- `features.json` (optional): the manifest (addon_features; resource 26948), checked as the player checks it.
- `speaker_types.json` (optional): who its people are, for a look that colours speakers by type (SHS HD's over Cause of
  Death; owner 2026-12-10, GENDER_KEY_PLAN.md G2): {"looks": {look name: "blue" | "pink" | "gray"}, "pictures":
  {resource: type}, "names": {speaker name: type or "person"}}. Packed as the add-on's speaker key (resource 26949,
  game_look.SPEAKER_TYPES): each look's five pictures (the looks spec, 26998) and each named picture fingerprinted from
  the folder's own bytes, names as they are ("person": SHS's yellow named-line box).
- every other file is a resource, named by its number: `26999.png`, `26000-rounds.json`, `29100 skin.json`. A name
  starting with `_` or `.`, and README files, are left out (notes beside the art).

Checks before anything is written:
- resource numbers are 10 to 65535 (below 10 are the archive's own records) and used once;
- the manifest names only resources the folder has;
- its rounds spec's keys are in its declared range and name scenes that exist;
- a picker icon spec (26950) is well formed;
- the speaker types name looks and pictures the folder has, in types there are;
- JSON files parse and pictures open.

The archive is then read back as the player will read it (its record, its manifest). Nothing here is User Test's or any game's:
an add-on's art and data are its maker's.
"""
import io
import json
from pathlib import Path
import re

from .addon_features import FEATURES, ManifestError, parse
from .addons import RESOURCE as ADDON_RECORD, addon_record, provides_bytes
from .exp import ExpArchive, Metadata, encode_exp

FIRST_RESOURCE = 10
ICON_SPEC, ICON_SPEC_VERSION = 26950, 1
LOOKS_SPEC = 26998                   # the looks and 4:3 slices ({"looks": [[five pictures]...], "look_names": [...]})
SPEAKER_KEY = 26949                  # the add-on's speaker key (game_look.SPEAKER_TYPES), made from speaker_types.json
SPEAKERS_JSON = 'speaker_types.json'
TYPES = {'blue': 1, 'pink': 2, 'gray': 3}
NAME_TYPES = dict(TYPES, person=0)
NUMBERED = re.compile(r'(\d+)(?:[ ._-].*)?')
PICTURES = ('.png', '.jpg', '.jpeg')
DEFAULT_PACK = 32200                 # a metadata pack for an add-on with no manifest pack (it has no episodes)


class PackError(ValueError):
    pass


def _resource_files(folder):
    """{resource: path} of the folder's numbered files (in subfolders too)."""
    found = {}
    for path in sorted(folder.rglob('*')):
        if not path.is_file() or path.name in ('addon.json', 'features.json', SPEAKERS_JSON):
            continue
        if path.name.startswith(('_', '.')) or path.stem.upper().startswith('README'):
            continue
        match = NUMBERED.fullmatch(path.name)
        if match is None:
            raise PackError(f'{path.relative_to(folder)}: name it by its resource number (26999.png, 26000-rounds.json)')
        number = int(match.group(1))
        if not FIRST_RESOURCE <= number <= 65535:
            raise PackError(f'{path.relative_to(folder)}: resource numbers are {FIRST_RESOURCE} to 65535')
        if number == FEATURES:
            raise PackError(f'{path.relative_to(folder)}: the manifest goes in features.json')
        if number in found:
            raise PackError(f'resource {number} is given twice: {found[number].relative_to(folder)} and '
                            f'{path.relative_to(folder)}')
        found[number] = path
    return found


def _check_file(number, name, data):
    """A resource file's own check by its name's suffix: JSON parses, a picture opens."""
    suffix = Path(name).suffix.lower()
    if suffix == '.json':
        try:
            json.loads(data)
        except ValueError as error:
            raise PackError(f'{name}: not JSON: {error}') from error
    elif suffix in PICTURES:
        try:
            from PIL import Image
        except ImportError:
            return                                          # (pictures are checked where Pillow is installed)
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception as error:
            raise PackError(f'{name}: not a picture: {error}') from error


def read_icon_spec(data):
    """A picker icon spec's games (26950: tools/translate/addon_icons.py), checked: [{key, title, icon, smooth,
    edition?}, ...]. Raises ValueError."""
    spec = json.loads(data)
    if spec.get('version') != ICON_SPEC_VERSION or not isinstance(spec.get('games'), list) or not spec['games']:
        raise ValueError('not an add-on icon spec')
    for game in spec['games']:
        if not isinstance(game.get('key'), str) or not isinstance(game.get('icon'), int):
            raise ValueError('an icon entry needs a key and an icon resource')
    return spec['games']


def _named_resources(manifest):
    """[(where in the manifest, resource)] of the add-on's own resources the manifest names."""
    named = []
    for part, field in (('look_banks', 'spec'), ('backdrop_slices', 'spec'), ('side_backdrop', 'resource'),
                        ('title_look', 'spec'), ('title_music', 'resource'), ('skin', 'spec'), ('rounds', 'spec')):
        if part in manifest:
            named.append((f'{part}.{field}', manifest[part][field]))
    if 'frame_backdrop' in manifest:
        named.append(('frame_backdrop', manifest['frame_backdrop']))
    for backdrop, entry in manifest.get('ambience', {}).get('loops', {}).items():
        named.append((f'ambience.loops.{backdrop}', entry[0]))
    return named


def _check_rounds(manifest, resources):
    """An add-on's rounds spec (the sequel's format, docs/ENGINE_ABI.md 5.6c): its keys in the declared range, each naming
    a scene it has; counted objects with parts; list pictures and options well formed."""
    rounds = manifest['rounds']
    try:
        spec = json.loads(resources[rounds['spec']])
    except ValueError as error:
        raise PackError(f'rounds.spec {rounds["spec"]}: not JSON: {error}') from error
    scenes, keys = spec.get('scenes'), spec.get('rounds')
    if not isinstance(scenes, dict) or not isinstance(keys, dict) or not keys:
        raise PackError('the rounds spec needs "scenes" and "rounds"')
    low, high = rounds['key_base'], rounds['key_base'] + rounds['key_count']
    for key, entry in keys.items():
        if not key.isdigit() or not low <= int(key) < high:
            raise PackError(f'round {key}: outside the declared range {low}-{high - 1}')
        if not isinstance(entry, list) or len(entry) != 4 or entry[0] not in scenes:
            raise PackError(f'round {key}: [scene, story objects, location, spotlight], its scene one of "scenes"')
    for name, scene in scenes.items():
        objects = scene.get('objects')
        if not isinstance(objects, list) or not objects:
            raise PackError(f'scene {name}: it needs its objects')
        parts = scene.get('parts', {})
        for whole in scene.get('counted', ()):
            if str(whole) not in parts:
                raise PackError(f'scene {name}: counted object {whole} has no parts')
        pack = resources.get(scene.get('sprites')) if isinstance(scene.get('sprites'), int) else None
        if pack is not None and pack[:4] == b'CHSP':     # (every sprite an object or the close-up names is in the pack)
            count = int.from_bytes(pack[4:8], 'big')
            entries = [e for o in objects if isinstance(o, list) for e in o[2:4] if isinstance(e, list)]
            entries += [e for e in (scene.get('close_up') or {}).values() if isinstance(e, list)]
            for entry in entries:
                if not entry or type(entry[0]) is not int or not 0 <= entry[0] < count:
                    raise PackError(f'scene {name}: sprite {entry[0] if entry else None} is not in its pack '
                                    f'{scene["sprites"]} ({count} sprites)')
        for obj, picture in (scene.get('list_pictures') or {}).items():
            if not obj.isdigit() or int(obj) >= len(objects):
                raise PackError(f'scene {name}: list picture for object {obj}, which it lacks')
            if isinstance(picture, int) and picture not in resources:
                raise PackError(f'scene {name}: list picture {picture} is not in the folder')
    for where, generic in [('rules', spec.get('rules') or {})] + [(f'scene {n}', s) for n, s in scenes.items()]:
        if 'list_size' in generic and (type(generic['list_size']) is not int or not 1 <= generic['list_size'] <= 9):
            raise PackError(f'{where}: list_size must be 1 to 9')
        if 'to_find' in generic and (type(generic['to_find']) is not int or not 1 <= generic['to_find'] <= 18):
            raise PackError(f'{where}: to_find must be 1 to 18')
    generic = spec.get('rules') or {}
    if 'scoring' in generic and type(generic['scoring']) is not bool:
        raise PackError('rules.scoring must be true or false')
    if 'spam' in generic and type(generic['spam']) is not bool:
        raise PackError('rules.spam must be true or false')
    if 'scene_between_bars' in generic and type(generic['scene_between_bars']) is not bool:
        raise PackError('rules.scene_between_bars must be true or false')
    if generic.get('powerups', 'hint') != 'hint':
        raise PackError('rules.powerups may only be "hint" (one refilling Hint; leave it out for the sequel\'s)')
    refill = generic.get('hint_refill_s', 45)
    if type(refill) not in (int, float) or not 1 <= refill <= 600:
        raise PackError('rules.hint_refill_s must be 1 to 600 seconds')


def read_about(data):
    """addon.json's fields, checked: (about, its add-on record bytes)."""
    try:
        about = json.loads(data)
    except ValueError as error:
        raise PackError(f'addon.json: not JSON: {error}') from error
    if not isinstance(about, dict):
        raise PackError('addon.json: {"id": ..., "title": ..., "revision": ...}')
    supersedes = sorted((about.get('supersedes') or {}).items())
    try:
        record = provides_bytes(about.get('id'), about.get('title'), about.get('revision'), supersedes)    # (checked)
    except (ValueError, TypeError) as error:
        raise PackError(f'addon.json: {error}') from error
    return about, record


def read_manifest(data, resources):
    """features.json's manifest, checked as the player checks it and against the add-on's `resources`."""
    try:
        manifest = parse(data)
        parse(data, manifest['game'])
    except ManifestError as error:
        raise PackError(f'features.json: {error}') from error
    for where, number in _named_resources(manifest):
        if number not in resources:
            raise PackError(f'features.json: {where} names resource {number}, which the folder lacks')
    if 'rounds' in manifest:
        _check_rounds(manifest, resources)
    return manifest


def speaker_key(data, resources):
    """The speaker key (resource 26949's JSON, as dict) from speaker_types.json's bytes and the add-on's `resources`:
    {"version": 1, "faces": {fingerprint: type}, "names": {name: type}}. Raises PackError."""
    from .hd_twins import fingerprint
    try:
        spec = json.loads(data)
    except ValueError as error:
        raise PackError(f'{SPEAKERS_JSON}: not JSON: {error}') from error
    if not isinstance(spec, dict) or not set(spec) <= {'looks', 'pictures', 'names'} \
            or not all(isinstance(spec.get(part, {}), dict) for part in ('looks', 'pictures', 'names')):
        raise PackError(f'{SPEAKERS_JSON}: {{"looks": {{name: type}}, "pictures": {{resource: type}}, "names": {{name: type}}}}')

    def kind(where, value, table=TYPES):
        if value not in table:
            raise PackError(f'{SPEAKERS_JSON}: {where} is {value!r}: give one of {", ".join(table)}')
        return table[value]

    looks = {}
    if spec.get('looks'):
        try:
            looked = json.loads(resources[LOOKS_SPEC]) if LOOKS_SPEC in resources else {}
        except ValueError:
            looked = {}
        faces, names = looked.get('looks') or [], looked.get('look_names') or []
        for n, pictures in enumerate(faces):         # a character's several looks share its name: all take the type
            looks.setdefault(names[n] if n < len(names) else f'Look {n + 1}', []).extend(pictures)
    pictures = {}                                           # {resource: (type, where)}

    def typed(number, value, where):
        if pictures.get(number, (value,))[0] != value:
            raise PackError(f'{SPEAKERS_JSON}: {where} and {pictures[number][1]} share a picture but not a type')
        pictures[number] = (value, where)

    for name, value in spec.get('looks', {}).items():
        if name not in looks:
            raise PackError(f'{SPEAKERS_JSON}: looks names "{name}", which the add-on\'s looks ({LOOKS_SPEC}) lack')
        for number in looks[name]:
            typed(number, kind(f'look "{name}"', value), f'look "{name}"')
    for number, value in spec.get('pictures', {}).items():
        if not str(number).isdigit() or int(number) not in resources:
            raise PackError(f'{SPEAKERS_JSON}: pictures names {number}, which the folder lacks')
        typed(int(number), kind(f'picture {number}', value), f'picture {number}')
    faces, seen = {}, {}
    for number, (value, where) in sorted(pictures.items()):
        if number not in resources:
            raise PackError(f'{SPEAKERS_JSON}: {where} names picture {number}, which the folder lacks')
        mark = fingerprint(resources[number])
        if faces.get(mark, value) != value:
            raise PackError(f'{SPEAKERS_JSON}: {where} and {seen[mark]} share a picture but not a type')
        faces[mark], seen[mark] = value, where
    names = {str(name).strip(): kind(f'name "{name}"', value, NAME_TYPES) for name, value in spec.get('names', {}).items()}
    if '' in names:
        raise PackError(f'{SPEAKERS_JSON}: a name is empty')
    return {'version': 1, 'faces': faces, 'names': names}


def pack_resources(about_data, files, manifest_data=None, speakers_data=None):
    """The add-on's bytes from addon.json's bytes, its files ({resource: (file name, bytes)}), features.json's bytes
    (None: no manifest) and speaker_types.json's (None: no speaker key), checked (PackError says what is wrong). Returns
    (bytes, manifest or None, resource numbers). The Creator's add-on folders and this module's `pack` both come here."""
    about, record = read_about(about_data)
    resources = {}
    for number, (name, data) in sorted(files.items()):
        if not FIRST_RESOURCE <= number <= 65535:
            raise PackError(f'{name}: resource numbers are {FIRST_RESOURCE} to 65535')
        if number == FEATURES:
            raise PackError(f'{name}: the manifest goes in features.json')
        if number == SPEAKER_KEY and speakers_data is not None:
            raise PackError(f'{name}: the speaker key is made from {SPEAKERS_JSON}; give one or the other')
        _check_file(number, name, data)
        resources[number] = data
    if speakers_data is not None:
        resources[SPEAKER_KEY] = json.dumps(speaker_key(speakers_data, resources), ensure_ascii=False,
                                            separators=(',', ':'), sort_keys=True).encode('utf-8')
    manifest = None
    if manifest_data is not None:
        manifest = read_manifest(manifest_data, resources)
        resources[FEATURES] = json.dumps(manifest, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if ICON_SPEC in resources:
        try:
            for game in read_icon_spec(resources[ICON_SPEC]):
                if game['icon'] not in resources:
                    raise PackError(f'the picker icon spec names resource {game["icon"]}, which the folder lacks')
        except ValueError as error:
            raise PackError(f'{files[ICON_SPEC][0]}: {error}') from error
    from .addon_help import HELP, problems as help_problems
    if HELP in resources:                                   # (its Help pages: addon_help, ADDON_HELP_PLAN.md stage 6)
        wrong = help_problems(resources[HELP])
        if wrong:
            raise PackError(f'{files[HELP][0] if HELP in files else HELP}: {wrong[0]}')
    pack_id = about.get('pack', (manifest or {}).get('pack', DEFAULT_PACK))
    resources[1] = Metadata(pack_id, 0, (f'{about["title"]} (addon)',) * 5).to_bytes()
    resources[ADDON_RECORD] = record
    data = encode_exp(resources)
    archive = ExpArchive(data)                              # (read back as the player reads it)
    kind, provides = addon_record(archive)
    if kind != 'provides' or provides['id'] != about['id']:
        raise PackError('the archive did not read back as this add-on')
    if manifest is not None:
        parse(archive.read(FEATURES), manifest['game'])
    return data, manifest, sorted(files)


def pack(folder, *, write_to=None):
    """The add-on's bytes from `folder`, checked (PackError says what is wrong); written to `write_to` when given."""
    folder = Path(folder)
    try:
        about_data = (folder / 'addon.json').read_bytes()
    except FileNotFoundError as error:
        raise PackError('the folder needs addon.json: {"id": ..., "title": ..., "revision": ...}') from error
    files = {number: (path.name, path.read_bytes()) for number, path in _resource_files(folder).items()}
    manifest_path, speakers_path = folder / 'features.json', folder / SPEAKERS_JSON
    data, manifest, numbers = pack_resources(about_data, files,
                                             manifest_path.read_bytes() if manifest_path.is_file() else None,
                                             speakers_path.read_bytes() if speakers_path.is_file() else None)
    if write_to is not None:
        Path(write_to).write_bytes(data)
    return data, manifest, numbers
