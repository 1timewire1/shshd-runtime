"""shshd-runtime: pack a folder into an add-on (CUSTOM_ADDONS_PLAN.md A3; docs/ADDONS.md "Writing your own").

    python tools/addon_pack.py FOLDER OUT.exp        build the add-on
    python tools/addon_pack.py FOLDER --check        check the folder, write nothing

The folder holds:

- `addon.json`: {"id": "ust", "title": "User Test", "revision": 1} and optionally "pack" (its metadata's pack number; by
  default the manifest's) and "supersedes" ({"old-id": revision}: add-ons this one stands in for).
- `features.json` (optional): the manifest (addon_features; resource 26948), checked as the player checks it.
- every other file is a resource, named by its number: `26999.png`, `26000-rounds.json`, `29100 skin.json`. A name
  starting with `_` or `.`, and README files, are left out (notes beside the art).

Checks before anything is written:
- resource numbers are 10 to 65535 (below 10 are the archive's own records) and used once;
- the manifest names only resources the folder has;
- its rounds spec's keys are in its declared range and name scenes that exist;
- a picker icon spec (26950) is well formed;
- JSON files parse and pictures open.

The archive is then read back as the player will read it (its record, its manifest). Nothing here is User Test's or any game's:
an add-on's art and data are its maker's.
"""
import argparse
import io
import json
from pathlib import Path
import re
import sys

from exp_runtime.addon_features import FEATURES, ManifestError, parse
from exp_runtime.addons import RESOURCE as ADDON_RECORD, addon_record, provides_bytes
from exp_runtime.exp import ExpArchive, Metadata, encode_exp

FIRST_RESOURCE = 10
ICON_SPEC = 26950
NUMBERED = re.compile(r'(\d+)(?:[ ._-].*)?')
PICTURES = ('.png', '.jpg', '.jpeg')
DEFAULT_PACK = 32200                 # a metadata pack for an add-on with no manifest pack (it has no episodes)


class PackError(ValueError):
    pass


def _resource_files(folder):
    """{resource: path} of the folder's numbered files (in subfolders too)."""
    found = {}
    for path in sorted(folder.rglob('*')):
        if not path.is_file() or path.name in ('addon.json', 'features.json'):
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


def _check_file(number, path, data):
    suffix = path.suffix.lower()
    if suffix == '.json':
        try:
            json.loads(data)
        except ValueError as error:
            raise PackError(f'{path.name}: not JSON: {error}') from error
    elif suffix in PICTURES:
        try:
            from PIL import Image
        except ImportError:
            return                                          # (pictures are checked where Pillow is installed)
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception as error:
            raise PackError(f'{path.name}: not a picture: {error}') from error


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
    if generic.get('powerups', 'hint') != 'hint':
        raise PackError('rules.powerups may only be "hint" (one refilling Hint; leave it out for the sequel\'s)')
    refill = generic.get('hint_refill_s', 45)
    if type(refill) not in (int, float) or not 1 <= refill <= 600:
        raise PackError('rules.hint_refill_s must be 1 to 600 seconds')


def pack(folder, *, write_to=None):
    """The add-on's bytes from `folder`, checked (PackError says what is wrong); written to `write_to` when given."""
    folder = Path(folder)
    try:
        about = json.loads((folder / 'addon.json').read_text(encoding='utf-8'))
    except FileNotFoundError as error:
        raise PackError('the folder needs addon.json: {"id": ..., "title": ..., "revision": ...}') from error
    except ValueError as error:
        raise PackError(f'addon.json: not JSON: {error}') from error
    supersedes = sorted((about.get('supersedes') or {}).items())
    try:
        record = provides_bytes(about.get('id'), about.get('title'), about.get('revision'), supersedes)    # (checked)
    except (ValueError, TypeError) as error:
        raise PackError(f'addon.json: {error}') from error
    files = _resource_files(folder)
    resources = {}
    for number, path in files.items():
        data = path.read_bytes()
        _check_file(number, path, data)
        resources[number] = data
    manifest = None
    if (folder / 'features.json').is_file():
        data = (folder / 'features.json').read_bytes()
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
        resources[FEATURES] = json.dumps(manifest, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if ICON_SPEC in resources:
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'translate'))
        from addon_icons import read_spec
        try:
            for game in read_spec(resources[ICON_SPEC]):
                if game['icon'] not in resources:
                    raise PackError(f'the picker icon spec names resource {game["icon"]}, which the folder lacks')
        except ValueError as error:
            raise PackError(f'{files[ICON_SPEC].name}: {error}') from error
    pack_id = about.get('pack', (manifest or {}).get('pack', DEFAULT_PACK))
    title = about['title']
    resources[1] = Metadata(pack_id, 0, (f'{title} (addon)',) * 5).to_bytes()
    resources[ADDON_RECORD] = record
    data = encode_exp(resources)
    archive = ExpArchive(data)                              # (read back as the player reads it)
    kind, provides = addon_record(archive)
    if kind != 'provides' or provides['id'] != about['id']:
        raise PackError('the archive did not read back as this add-on')
    if manifest is not None:
        parse(archive.read(FEATURES), manifest['game'])
    if write_to is not None:
        Path(write_to).write_bytes(data)
    return data, manifest, sorted(files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder', type=Path)
    parser.add_argument('out', type=Path, nargs='?')
    parser.add_argument('--check', action='store_true', help='check the folder and write nothing')
    args = parser.parse_args(argv)
    if args.out is None and not args.check:
        parser.error('give OUT.exp, or --check')
    try:
        data, manifest, numbers = pack(args.folder, write_to=None if args.check else args.out)
    except PackError as error:
        print(f'error: {error}', file=sys.stderr)
        return 1
    parts = ', '.join(key for key in (manifest or {}) if key not in ('version', 'game', 'pack')) or 'no manifest'
    where = 'checked' if args.check else f'-> {args.out}'
    print(f'{len(numbers)} resources, {len(data) // 1024} KB; declares: {parts}; {where}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
