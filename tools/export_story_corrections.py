"""Export Story Corrections' text fixes (packages/engine/src/exp_runtime/story_corrections_data.py) from the approved
proofreading sets (reference/corrections-review/data: all_changes.json and addon_changes.json for SHS and its add-on
games, cod_changes.json for Cause of Death; reference/CORRECTIONS_PLAN.md).

    python tools/export_story_corrections.py --reference DIR --shs-library SHS --cod-library COD

Each approved change names a line by its full script text (`$ZOE` and all) and gives the corrected line. Every line is
looked up in the scripts of the reviewed packs (the original episodes the reads covered), so a change no script has
stops the export, and each fix keeps the episodes it belongs to by their original file names (episode_split.table_name,
as Skip Promos' lists are keyed): a translation or a later pack with the same line isn't touched until its own read.
The module keeps no story text: a line's digest (story_corrections.digest) and its edits as (start, end, replacement)
on the script's text, the replacement being the corrected piece.
"""
import argparse
import difflib
import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for package in ('engine', 'formats'):
    sys.path.insert(0, str(ROOT / f'packages/{package}/src'))

import _table  # noqa: E402
from exp_runtime.content import ContentLibrary  # noqa: E402
from exp_runtime.decode.bytecode import decode_program  # noqa: E402
from exp_runtime.exp import ExpArchive  # noqa: E402
from exp_runtime.story_corrections import apply_edits, digest  # noqa: E402

OUTPUT = ROOT / 'packages/engine/src/exp_runtime/story_corrections_data.py'
# The packs each read covered (reference/corrections-review: the season folders' packs), by game.
SHS_PACKS = frozenset({5, 7, 10, 100, 101, 201, 301, 401, 501, 601, 701, 801, 901, 1000, 1001, 1101, 1201, 1301, 1401,
                       1501, 1601, 1701, 1801, 1901, 2000, 2001, 2002, 2101, 2301, 2401, 3000, 4000, 5000, 9000, 10000,
                       11000, 12000, 23345})
COD_PACKS = frozenset({7, 101, 1001, 1201, 1301, 1501, 20000})
# The add-on games read so far (CORRECTIONS_PLAN.md, "Add-on games"), and the bundled originals the first read missed:
# Football Star (0), Battle of the Schools (300), SHS '08 (BREW: 31000), SHS '07 (BREW: 31100, 31200), New Rules
# (31300), Xbox 360 (31400), SHS '11 (31600), Surviving Hollywood (31700). Their own fixes are in addon_changes.json;
# a line exactly the same as a reviewed original's takes that original's fix here too (owner, 2026-12-16).
SHS_ADDON_PACKS = frozenset({0, 300, 31000, 31100, 31200, 31300, 31400, 31600, 31700})
# CoD's: Claire Hart (31500) and Secret in the Shadows (31900), fixes in addon_cod_changes.json.
COD_ADDON_PACKS = frozenset({31500, 31900})
SOURCES = (('shs', ('all_changes.json', 'addon_changes.json'), SHS_PACKS | SHS_ADDON_PACKS),
           ('cod', ('cod_changes.json', 'addon_cod_changes.json'), COD_PACKS | COD_ADDON_PACKS))


def strings(program):
    """(data word, text) of every NUL-terminated string in a script's data (tools/translate/casing.strings)."""
    data = struct.pack(f'>{len(program.main_words)}H', *program.main_words)
    result, start = [], 0
    while start < len(data):
        end = data.find(b'\0', start)
        if end < 0:
            break
        raw = data[start:end]
        if len(raw) >= 2 and all(32 <= b < 127 or b in (9, 10) for b in raw):
            result.append(raw.decode('latin-1'))
        start = (end + 2) // 2 * 2
    return result


def library_lines(path, packs):
    """{script text: {episode file names}} over the library's episodes in `packs`."""
    from exp_runtime.episode_split import table_name
    lib = ContentLibrary(Path(path))
    where = defaultdict(set)
    for record in json.loads((Path(path) / 'library.json').read_text(encoding='utf-8'))['episodes']:
        try:
            pack = int(record.get('pack_id'))
        except (TypeError, ValueError):
            continue
        if pack not in packs:
            continue
        archive = ExpArchive(lib.episode_bytes(record))
        for entry in archive.entries:
            raw = archive.read(entry)
            if raw[:4] == b'kiwi':
                for text in strings(decode_program(raw)):
                    where[text].add(table_name(record))
    return where


def edits(old, new):
    """`old` -> `new` as (start, end, replacement) on `old`, in order."""
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag != 'equal':
            out.append((i1, i2, new[j1:j2]))
    return tuple(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--reference', type=Path, required=True, help='reference/corrections-review')
    parser.add_argument('--shs-library', type=Path, required=True)
    parser.add_argument('--cod-library', type=Path, required=True)
    _table.add_check(parser)
    args = parser.parse_args()
    names, lines, problems = {}, {}, []
    counts = {}
    for game, sources, packs in SOURCES:
        where = library_lines(args.shs_library if game == 'shs' else args.cod_library, packs)
        changes = [change for source in sources
                   for change in json.loads((args.reference / 'data' / source).read_text(encoding='utf-8'))]
        counts[game] = 0
        for change in changes:
            old, new = (change['line'].replace('\\n', '\n'), change['fixed'].replace('\\n', '\n'))
            # "former": the files whose earlier builds had the line, which players may still hold (a rebuilt story's own fix)
            for name in change.get('former') or ():
                where[old].add(name)
            if old not in where:
                problems.append((game, change['id'], 'no script has the line'))
                continue
            fix = edits(old, new)
            if not fix or apply_edits(old, fix) != new:
                problems.append((game, change['id'], 'edits do not rebuild the corrected line'))
                continue
            key = (game, digest(old))
            scope = sorted(where[old])
            if key in lines and lines[key][0] != fix:
                problems.append((game, change['id'], 'the same line has two different fixes'))
                continue
            index = tuple(names.setdefault((game, name), len(names)) for name in scope)
            lines[key] = (fix, tuple(sorted(set(index) | set(lines.get(key, ((), ()))[1]))))
            counts[game] += 1
    if problems:
        for problem in problems[:40]:
            print('PROBLEM', *problem)
        sys.exit(f'{len(problems)} problems; nothing written')
    table = sorted(names, key=names.get)
    rows = [[game, key, [list(edit) for edit in fix], list(index)] for (game, key), (fix, index) in sorted(lines.items())]
    out = []
    out.append('"""Story Corrections\' text fixes, exported by tools/export_story_corrections.py from the approved '
              'proofreading sets\n(reference/corrections-review). Digests and corrected pieces only, no story text. '
              'Re-export after a review change.\n\nEPISODES: (game, episode file name). LINES: JSON, a list of '
              '[game, line digest, edits, episode indexes],\neach edit [start, end, replacement] on the script\'s text '
              '(one string, which loads far faster than a dict\nliteral where no .pyc is kept)."""\n\n')
    out.append('EPISODES = (\n')
    for game, name in table:
        out.append(f'    ({game!r}, {name!r}),\n')
    out.append(')\n\nLINES = (\n')
    text = json.dumps(rows, separators=(',', ':'), ensure_ascii=True)
    for start in range(0, len(text), 100):
        out.append(f'    {text[start:start + 100]!r}\n')
    out.append(')\n')
    _table.write(OUTPUT, ''.join(out), args.check)
    print(f'{len(lines)} lines ({counts}) in {len(table)} episodes -> {OUTPUT.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
