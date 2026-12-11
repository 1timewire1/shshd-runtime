"""shshd-runtime: pack a folder into an add-on (CUSTOM_ADDONS_PLAN.md A3; docs/ADDONS.md "Writing your own").

    python tools/addon_pack.py FOLDER OUT.exp        build the add-on
    python tools/addon_pack.py FOLDER --check        check the folder, write nothing

The folder holds:

- `addon.json`: {"id": "ust", "title": "User Test", "revision": 1} and optionally "pack" (its metadata's pack number; by
  default the manifest's) and "supersedes" ({"old-id": revision}: add-ons this one stands in for).
- `features.json` (optional): the manifest (addon_features; resource 26948), checked as the player checks it.
- `speaker_types.json` (optional): its people's types for SHS HD's look over Cause of Death, packed as the add-on's
  speaker key (resource 26949): {"looks": {look name: "blue" | "pink" | "gray"}, "pictures": {resource: type},
  "names": {speaker name: type or "person"}}.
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
from pathlib import Path
import sys

try:
    from exp_runtime.addon_pack import *            # noqa: F401,F403  (the packer: packages/engine)
    from exp_runtime.addon_pack import PackError, pack
except ImportError:                                 # (run from a checkout without the packages installed)
    root = Path(__file__).resolve().parents[1] / 'packages'
    sys.path[:0] = [str(root / part / 'src') for part in ('formats', 'engine')]
    from exp_runtime.addon_pack import *            # noqa: F401,F403
    from exp_runtime.addon_pack import PackError, pack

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
    speakers = args.folder / 'speaker_types.json'
    if speakers.is_file():
        import json
        spec = json.loads(speakers.read_text(encoding='utf-8'))
        for part in ('looks', 'pictures', 'names'):
            for kind in ('blue', 'pink', 'gray', 'person'):
                who = sorted(str(k) for k, v in (spec.get(part) or {}).items() if v == kind)
                if who:
                    print(f'  speakers, {part} {kind} ({len(who)}): {", ".join(who)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
