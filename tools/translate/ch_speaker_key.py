"""shshd-runtime: the Claire Hart add-ons' speaker keys (CROSS_GAME_SKINS_PLAN.md S4; owner, 2026-12-10).

    python tools/translate/ch_speaker_key.py chc BUILT.exp OUT.exp      chc revision 3 -> 4, the key added
    python tools/translate/ch_speaker_key.py ch2 BUILT.exp OUT.exp      ch2 revision 5 -> 6, the key added
    python tools/translate/ch_speaker_key.py chc BUILT.exp --check      the key it would add, nothing written

SHS HD's look in Cause of Death colours a speaker by type (1 blue, 2 pink, 3 gray), and Cause of Death gives everyone one
type, so each add-on carries a key (game_look.SPEAKER_TYPES, resource 26949): {"version": 1, "faces": {fingerprint: type},
"names": {}}. A fingerprint is game_look's (hd_twins.fingerprint of the picture's bytes, as the episode reads them).

The types are the owner's review (reference/SPEAKER_TYPES_REVIEW.md), per portrait folder: `ch_speaker_types.json`. A
folder's pictures are the add-on's spec (26998) `pictures`, keyed by their path under references/characters/FOLDER/.
Classic's add-on holds every portrait of the game, used or not; the review covered the 72 folders its cases use, and the
rest stay out of the key (gray in the look, where no case shows them). Every Claire Hart speaker has a portrait, so the
names table is empty.

The add-on is rewritten with the key and its record's revision one higher (supersedes kept), the rest streamed as it is
(claire_rounds_addon.add_tutorial's way), so the long builds needn't run again. A library on the older revision keeps
working: its speakers show gray in that look until the new one is imported (owner's decision).
"""
import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)] + [str(HERE.parents[1] / 'packages' / part / 'src') for part in ('formats', 'engine')]

from claire_rounds_addon import _Limited, archive_index, read_resource, write_exp     # noqa: E402

SPEC = 26998
KEY_RESOURCE = 26949                    # (game_look.SPEAKER_TYPES)
TYPES = {'blue': 1, 'pink': 2, 'gray': 3}
FOLDER = re.compile(r'references/characters/([^/]+)/')


def folder_types(game):
    """{portrait folder: type} for `game` ('chc', 'ch2'): the owner's review."""
    table = json.loads((HERE / 'ch_speaker_types.json').read_text(encoding='utf-8'))[game]
    return {folder: TYPES[kind] for kind, folders in table.items() for folder in folders}


def speaker_key(spec, read, game):
    """The key (dict) for an add-on whose spec is `spec`; `read(id)` gives a picture's bytes."""
    from exp_runtime.hd_twins import fingerprint
    types = folder_types(game)
    faces, seen = {}, set()
    for path, place in spec['pictures'].items():
        match = FOLDER.match(path)
        folder = match.group(1) if match else None
        ident = place[-1]
        if folder not in types or ident in seen:
            continue
        seen.add(ident)
        mark = fingerprint(read(ident))
        if faces.get(mark, types[folder]) != types[folder]:
            raise SystemExit(f'{game}: picture {ident} ({folder}) has another folder\'s pixels with the other type')
        faces[mark] = types[folder]
    missing = set(types) - {FOLDER.match(path).group(1) for path in spec['pictures'] if FOLDER.match(path)}
    if missing:
        raise SystemExit(f'{game}: reviewed folders not in the add-on: {sorted(missing)}')
    return {'version': 1, 'faces': dict(sorted(faces.items())), 'names': {}}


def key_bytes(key):
    return json.dumps(key, separators=(',', ':'), sort_keys=True).encode('utf-8')


def patch(game, built, out, progress=print):
    """`built` (an .exp) rewritten to `out` with the key and the next revision; returns the key."""
    from exp_runtime.addons import MAGIC, RESOURCE as ADDON_RECORD, provides_bytes
    index = archive_index(built)
    spec = json.loads(read_resource(built, index, SPEC))
    key = speaker_key(spec, lambda ident: read_resource(built, index, ident), game)
    record = json.loads(read_resource(built, index, ADDON_RECORD)[len(MAGIC):])
    provides = record['provides']
    revision = provides['revision'] + 1
    supersedes = [(item['id'], item['revision']) for item in provides.get('supersedes', ())]
    out = Path(out)
    work = Path(tempfile.mkdtemp(prefix=f'.{game}-key-', dir=out.parent))
    try:
        parts = {KEY_RESOURCE: work / f'{KEY_RESOURCE}.bin'}
        parts[KEY_RESOURCE].write_bytes(key_bytes(key))
        for resource, (offset, size) in index.items():
            if resource == KEY_RESOURCE:
                continue
            path = parts[resource] = work / f'{resource}.bin'
            if resource == ADDON_RECORD:
                path.write_bytes(provides_bytes(provides['id'], provides['title'], revision, supersedes=supersedes))
            else:
                with open(built, 'rb') as source, open(path, 'wb') as target:
                    source.seek(offset)
                    shutil.copyfileobj(_Limited(source, size), target, 1 << 20)
        write_exp(out, parts)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    counts = {kind: sum(1 for value in key['faces'].values() if value == number) for kind, number in TYPES.items()}
    progress(f"{game}: revision {provides['revision']} -> {revision}; key {len(key['faces'])} pictures {counts}")
    return key


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('game', choices=('chc', 'ch2'))
    parser.add_argument('built', type=Path)
    parser.add_argument('out', type=Path, nargs='?')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    if args.check:
        index = archive_index(args.built)
        spec = json.loads(read_resource(args.built, index, SPEC))
        key = speaker_key(spec, lambda ident: read_resource(args.built, index, ident), args.game)
        counts = {kind: sum(1 for value in key['faces'].values() if value == number) for kind, number in TYPES.items()}
        print(f'{args.game}: {len(key["faces"])} pictures {counts}; already keyed: {KEY_RESOURCE in index}')
        return 0
    if args.out is None:
        parser.error('give OUT.exp, or --check')
    patch(args.game, args.built, args.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
