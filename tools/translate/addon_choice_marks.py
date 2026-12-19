"""shshd-runtime: each translated game's authored answer marks, packed in its add-on (ROADMAP 3.44, AUTHORED_MARKS_PLAN.md
stage 3; owner-approved 2026-12-18).

The marks name a question's right/wrong (better/worse) answers by the answers' own words, so they're the game's text and
never part of this project: they're kept as one add-on manifest per add-on in the owner's reference folder
(`reference/authored-marks/<add-on id>.json`: {"version": 1, "game": "shs", "pack": ..., "choice_marks": {...}}, the
format in addon_features), and this tool packs that manifest into the add-on (resource 26948, addon_features.FEATURES).

Usage:
    addon_choice_marks.py check [--marks FOLDER]                      check every add-on's manifest and count its marks
    addon_choice_marks.py patch IN.exp OUT.exp ADDON [--marks FOLDER] put ADDON's manifest in a built add-on, its revision
                                                    [--same-revision] raised by one (or kept: one never given to players)
Builders call `marks_resources_here(addon)` to put the same record in a fresh build.
"""
import argparse
import json
import sys
from pathlib import Path

MANIFEST_ID = 26948
MARKS = Path(__file__).resolve().parents[3] / 'reference' / 'authored-marks'


def _parse(data):
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / 'packages' / sub / 'src') for sub in ('formats', 'engine')]
    from exp_runtime.addon_features import parse
    return parse(data, 'shs')


def marks_record(addon, folder=MARKS):
    """The manifest's bytes for add-on `addon`, checked as the player checks it."""
    data = (Path(folder) / f'{addon}.json').read_bytes()
    _parse(data)
    return data


def marks_resources_here(addon, folder=MARKS):
    """A builder's manifest record for `addon` ({resource: bytes}), or {} where the owner's reference folder isn't here (a
    build elsewhere then lacks the marks, and says so)."""
    if not (Path(folder) / f'{addon}.json').exists():
        print(f'Answer marks: {addon} not found in {folder}, so this build has none')
        return {}
    return {MANIFEST_ID: marks_record(addon, folder)}


def count(manifest):
    return sum(len(entries) for entries in manifest['choice_marks'].values())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    checking = commands.add_parser('check')
    checking.add_argument('--marks', type=Path, default=MARKS)
    patching = commands.add_parser('patch')
    patching.add_argument('source', type=Path)
    patching.add_argument('target', type=Path)
    patching.add_argument('addon')
    patching.add_argument('--marks', type=Path, default=MARKS)
    patching.add_argument('--same-revision', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'check':
        for path in sorted(Path(args.marks).glob('*.json')):
            manifest = _parse(path.read_bytes())
            print(f'{path.stem}: {count(manifest)} questions in {len(manifest["choice_marks"])} episodes')
        return 0
    from addon_help_pages import patch
    data = marks_record(args.addon, args.marks)
    addon, old, new = patch(args.source, args.target, [], replace={MANIFEST_ID: data}, same_revision=args.same_revision)
    if addon != args.addon:
        raise SystemExit(f'{args.source} is add-on {addon}, not {args.addon}')
    print(f'{addon}: revision {old} -> {new}, {count(json.loads(data))} marked questions')
    return 0


if __name__ == '__main__':
    sys.exit(main())
