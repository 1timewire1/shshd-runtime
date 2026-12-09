"""Export the All Episodes list's joint reading order of SHS and Cause of Death (ROADMAP 3.68; owner, 2026-12-09) from the
owner's "SHS CoD Reading Order" spreadsheet to packages/engine/src/exp_runtime/joint_reading_order.py.

The sheet reads SHS alone first (its "SHS" tab, columns A then C), then SHS and CoD side by side: on its "SHS CoD 1" and
"SHS CoD 2" tabs, the column pairs A/B, D/E and G/H, each row an SHS episode beside the CoD episode read with it. Each
game's own order (episode_reading_order.READING_ORDER, cod/reading_order.READING_ORDER) already lists that game's cells
in this order, with titles the sheet doesn't name (a Volume set's own title, a pack beside its split stories) in their
places. This lines each game's cells up with its table: SHS's by the cell docs/EPISODE_READING_ORDER.md gives each
title, CoD's by matching the cell's name forward through its table. Then every title of both tables takes its cell's
place in the sheet (a title without a cell goes just before the next one that has one), and the two are read together.

usage: python tools/export_joint_order.py SHEET.xlsx [--check]
--check: print the CoD cells that matched nothing and the merged order's game runs, write nothing."""
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packages' / name / 'src') for name in ('engine', 'cod')]
from exp_runtime.cod.reading_order import READING_ORDER as COD_ORDER  # noqa: E402
from exp_runtime.episode_reading_order import READING_ORDER as SHS_ORDER  # noqa: E402

OUT = ROOT / 'packages' / 'engine' / 'src' / 'exp_runtime' / 'joint_reading_order.py'
DOC = ROOT / 'docs' / 'EPISODE_READING_ORDER.md'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
PAIRS = (('A', 'B'), ('D', 'E'), ('G', 'H'))
NUMBERS = {word: index for index, word in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split())}


def sheet_cells(path):
    """{tab name: {(column, row): text}}."""
    book = zipfile.ZipFile(path)
    shared = [''.join(t.text or '' for t in si.iter('{%s}t' % NS['m']))
              for si in ET.fromstring(book.read('xl/sharedStrings.xml')).findall('m:si', NS)]
    names = [s.get('name') for s in ET.fromstring(book.read('xl/workbook.xml')).find('m:sheets', NS)]
    tabs = {}
    for index, name in enumerate(names, 1):
        cells = {}
        for row in ET.fromstring(book.read(f'xl/worksheets/sheet{index}.xml')).find('m:sheetData', NS).findall('m:row', NS):
            for cell in row.findall('m:c', NS):
                value = cell.find('m:v', NS)
                if value is None:
                    continue
                column, number = re.fullmatch(r'([A-Z]+)(\d+)', cell.get('r')).groups()
                text = shared[int(value.text)] if cell.get('t') == 's' else value.text
                if text and text.strip():
                    cells[(column, int(number))] = text.strip()
        tabs[name] = cells
    return tabs


def positions(tabs):
    """The sheet's reading places: {(tab, column, row): its place}, SHS alone first, then the pairs row by row."""
    places, order = {}, 0

    def add(tab, column, row):
        nonlocal order
        places[(tab, column, row)] = order
        order += 1
    for column in ('A', 'C'):
        for row in sorted(r for c, r in tabs['SHS'] if c == column and r > 1):
            add('SHS', column, row)
    for tab in ('SHS CoD 1', 'SHS CoD 2'):
        for left, right in PAIRS:
            rows = sorted({r for c, r in tabs[tab] if c in (left, right) and r > 1})
            for row in rows:
                for column in (left, right):
                    if (column, row) in tabs[tab]:
                        add(tab, column, row)
    return places


def shs_cells():
    """{SHS library title: (tab, column, row)} from the doc's table."""
    found = {}
    for line in DOC.read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'\| \d+ \| (.+?) \| (SHS(?: CoD [12])?)!([A-Z]+)(\d+) \| .*\|', line)
        if match:
            found.setdefault(match.group(1), (match.group(2), match.group(3), int(match.group(4))))
    return found


def words(text):
    return [w for w in re.sub(r'[^a-z0-9 ]+', ' ', text.casefold().replace("'", '')).split()]


def cod_key(text):
    """A cell's or a title's (kind, number, name words): a Volume, a chapter of one, an interlude, or a name."""
    text = text.strip()
    match = re.fullmatch(r'V(\d+)C(\d+):\s*(.*)', text)
    if match:
        return 'chapter', int(match.group(2)), words(match.group(3))
    match = re.fullmatch(r'V(\d+):\s*(.*)', text)
    if match:
        return 'volume', int(match.group(1)), []
    match = re.fullmatch(r'V(\d+) Interlude', text)
    if match:
        return 'interlude', int(match.group(1)), []
    return 'name', None, words(text)


def title_matches(cell, title):
    kind, number, name = cod_key(cell)
    title_words = words(title)
    if kind == 'volume':
        return (title_words[:1] == ['volume'] and len(title_words) > 1
                and (NUMBERS.get(title_words[1]) == number or title_words[1] == str(number)))
    if kind == 'interlude':
        return title_words == ['volume', str(number), 'interlude']
    if kind == 'chapter':
        if not title_words or title_words[0] != 'chapter' or NUMBERS.get(title_words[1:2][0] if title_words[1:] else '') != number:
            return False
        rest = title_words[2:]
        return bool(name) and sum(w in rest for w in name) >= max(1, len(name) - 1)
    wanted = [w for w in name if w not in ('side', 'stories', 'part', 'special', 'the', 'a', 'and', 'of')]
    numbers = [w for w in name if w.isdigit()]
    if not wanted:
        return False
    hits = sum(w in title_words for w in wanted)
    if hits < max(1, (len(wanted) + 1) // 2):
        return False
    # ("Side Stories 1: X" is X, Part 1)
    return not numbers or name[:2] != ['side', 'stories'] or numbers[0] in title_words


INTERLUDES = {13: 'Interlude: Perfect Getaway', 14: 'Interlude: Madness In Orbit', 15: 'Interlude: The Days We Remember',
              16: 'Interlude: Promises and Compromises'}
BY_HAND = {'Retreats and Advances': 'Short Story: Retreats and Advances'}


def cod_cells(tabs):
    """[((tab, column, row), COD_ORDER index or None)] in reading order, each cell matched forward."""
    cells = [((tab, column, row), tabs[tab][(column, row)])
             for tab in ('SHS CoD 1', 'SHS CoD 2') for _, column in PAIRS
             for row in sorted(r for c, r in tabs[tab] if c == column and r > 1)]
    cursor, found = 0, []
    for place, text in cells:
        match = re.fullmatch(r'V(\d+) Interlude', text)
        wanted = BY_HAND.get(text) or (INTERLUDES.get(int(match.group(1))) if match else None)
        hit = None
        for index in range(cursor, min(cursor + 12, len(COD_ORDER))):
            if (COD_ORDER[index] == wanted) if wanted else title_matches(text, COD_ORDER[index]):
                hit = index
                break
        if hit is not None:
            cursor = hit + 1
        found.append((place, text, hit))
    return found


def merged(tabs):
    places = positions(tabs)
    end = len(places) + 1
    entries = []
    # SHS: each title at its cell's place
    shs = shs_cells()
    anchors = [places.get(shs[title]) if title in shs else None for title in SHS_ORDER]
    entries += placed('shs', SHS_ORDER, anchors, end)
    cod = cod_cells(tabs)
    anchors = [None] * len(COD_ORDER)
    for place, _, hit in cod:
        if hit is not None:
            anchors[hit] = places[place]
    entries += placed('cod', COD_ORDER, anchors, end)
    entries.sort(key=lambda entry: entry[0])
    return [(game, title) for _, game, title in entries], cod


def placed(game, order, anchors, end):
    """Each title's sort key: its cell's place, or (no cell) just before the next title that has one, in table order."""
    keys, following = [None] * len(order), end
    for index in range(len(order) - 1, -1, -1):
        if anchors[index] is not None:
            following = anchors[index]
        keys[index] = ((following, 0 if anchors[index] is None else 1, index), game, order[index])
    return keys


def main():
    tabs = sheet_cells(sys.argv[1])
    joint, cod = merged(tabs)
    if '--check' in sys.argv:
        for place, text, hit in cod:
            print('UNMATCHED' if hit is None else '         ', place, repr(text), '->', COD_ORDER[hit] if hit is not None else '')
        runs, last = [], None
        for game, title in joint:
            if game != last:
                runs.append([game, 0, title])
                last = game
            runs[-1][1] += 1
        print(len(joint), 'titles;', len(runs), 'runs')
        for game, count, first in runs[:60]:
            print(f'  {game} x{count} from {first!r}')
        return
    lines = ['"""The All Episodes list\'s joint reading order of SHS and Cause of Death (ROADMAP 3.68; owner, 2026-12-09), exported',
             'by tools/export_joint_order.py from the owner\'s "SHS CoD Reading Order" spreadsheet: its SHS CoD tabs read the two',
             'side by side, an SHS episode beside the CoD episode read with it. Every title of both games\' Reading Order tables',
             '(episode_reading_order.READING_ORDER, cod/reading_order.READING_ORDER) once, as (game, library title), in the order',
             'the sheet reads them. Re-export after either table changes."""', '', 'JOINT = (']
    lines += [f'    ({game!r}, {title!r}),' for game, title in joint]
    lines += [')', '']
    OUT.write_text('\n'.join(lines), encoding='utf-8', newline='\n')
    print(f'wrote {OUT} ({len(joint)} titles)')


if __name__ == '__main__':
    main()
