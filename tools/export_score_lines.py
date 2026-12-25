"""Export the best-score trophy's and the bonus setting's lists (packages/engine/src/exp_runtime/score_lines_data.py)
from the owner's review (reference/C4_REVIEW_BATCHES.md), the audit (reference/C4_SCORE_AUDIT.csv) and the 3.52 list
(reference/TROPHIES_352_LINES.tsv).

    python tools/export_score_lines.py --reference DIR --shs-library SHS --cod-library COD

- **TROPHY** {episode: digests}: the lines that say an episode reached its best (Batch A's Trophy rows, in every episode
  whose scripts have them, and Batch B's line for its own episode). An episode or bundle chapter earns its trophy when
  one is shown.
- **CHAPTERS** {bundle: script ids}: a bundle's chapters, each script that holds a trophy line. The bundle's trophy needs
  all of them.
- **GATES** {episode: ((script, jump pc, test, bonus when true), ...)}: the bonus tests from the appendix. Each is
  checked against the script: a conditional jump at that pc after that test, or the export stops. The last field is
  False where the bonus is the test's false side (64: The Kim-Provised First Date tests `!= 12`). Rows marked "not a
  bonus test" (ROADMAP 5.16: arena combos and mid-story branches the scan had taken for one) are left out.
- **HINTS** {episode: ((script, jump pc, test), ...)}: rows marked "hint after a miss": a later test that passes on a
  missed bonus, whose true side says what to improve. A bonus the setting opened leaves it out ('08's 7.7 Graduation ends
  there, so Show It showed no bonus).
- **VERDICTS** {episode: {digest: start}}: Batch C's lines in the episodes with a gate. Skip is -1; Show only keeps the
  line from character `start` (a line in parentheses keeps its opening one).
- ROADMAP 3.52 (owner, 2026-12-19; `TROPHIES_352_REVIEW.md`): `TROPHIES_352_LINES.tsv`'s rows (file, kind, count, check,
  text) add trophy lines for episodes without a perfect line. Kind `any`: one of the episode's lines earns it (TROPHY);
  `all`: every `all` line shown `count` times in one play (ALL_LINES, its lines also in TROPHY). Check `script`: the text
  must be one of the file's script strings; `play`: a line the game puts together (a score with its number), checked
  by a play instead.

Digests only (promo_lines.digest), no story text. A row whose line no script has stops the export.
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packages/engine/src'))
sys.path.insert(0, str(ROOT / 'packages/formats/src'))

from exp_runtime.exp import ExpArchive  # noqa: E402
from exp_runtime.promo_lines import digest  # noqa: E402

OUTPUT = ROOT / 'packages/engine/src/exp_runtime/score_lines_data.py'
PIPE = '│'
BUNDLE = re.compile(r'(Set_|Volume_|A_New_Start_S|Troublemakers_Season|SHS_Season|seriesfinale)')
JUMPS = {0x2B: 'jz', 0x2D: 'jzk'}
# The opcodes a test's expression is written with in the sheet (scratchpad c4/kdis.py's names).
NAMES = {0x01: 'lda', 0x03: 'popa', 0x04: 'popb', 0x05: 'topa', 0x07: 'pusha', 0x08: 'pushb', 0x0A: '==', 0x0B: '!=',
         0x0C: '>', 0x0D: '>=', 0x0E: '<', 0x0F: '<=', 0x11: '||', 0x12: '&&', 0x50: '+', 0x51: '-', 0x52: '*',
         0x53: '/', 0x54: '%', 0x13: '!', 0x19: 'drop', 0x1A: 'push', 0x1B: 'push2b', 0x1C: 'dup', 0x1E: 'yield*',
         0x1F: 'call', 0x20: 'ldr', 0x21: 'pushr', 0x22: 'leave', 0x23: 'lea', 0x24: 'neg', 0x25: 'inc', 0x26: 'dec',
         0x28: 'jmp', 0x29: 'goto', 0x2A: 'jnz', 0x2B: 'jz', 0x2C: 'jnzk', 0x2D: 'jzk', 0x2E: 'jeqa', 0x32: 'pause',
         0x33: 'halt', 0x3E: 'store', 0x3F: 'load', 0x40: 'ldg', 0x41: 'ldl', 0x42: 'pushpc', 0x43: 'ret', 0x46: 'setsp',
         0x48: 'pushfp', 0x4A: 'enter', 0x5A: 'push0', 0x5B: 'push1', 0x5C: 'casea'}
STOPS = {0x29, 0x15, 0x43, 0x22, 0x28, 0x32}            # goto, drop, ret, leave, jmp, pause: a statement's start


def strings(program):
    out, chars = [], bytearray()
    for word in program.main_words:
        for byte in ((word >> 8) & 0xFF, word & 0xFF):
            if byte == 0:
                if chars:
                    out.append(chars.decode('latin-1'))
                chars = bytearray()
            else:
                chars.append(byte)
    return out


def expression(program, jump):
    """The test before the conditional jump at `jump`, as the sheet writes it (scratchpad c4/candidates.py `guard`)."""
    tokens, k = [], jump - 1
    instructions = program.instructions
    while k >= 0 and jump - k < 24:
        op, arg = instructions[k].opcode, instructions[k].operand
        if op in STOPS or (op == 0x1F and (arg >> 8) not in (45, 53, 55)):
            break
        if op == 0x1F:
            tokens.append(f'num{arg >> 8}')
        elif op in (0x1A, 0x40, 0x41):
            tokens.append(f'{NAMES[op]}:{arg}')
        elif op != 0x21:
            tokens.append(NAMES.get(op, f'op{op:02x}'))
        k -= 1
    return ' '.join(reversed(tokens))


def scan(libraries):
    """{record name: {script id: program}} for every episode of the libraries."""
    found = {}
    for library in libraries.values():
        for record in json.loads((library / 'library.json').read_text(encoding='utf-8'))['episodes']:
            if 'file' not in record:
                continue
            try:
                programs = ExpArchive((library / record['file']).read_bytes()).programs()
            except Exception as error:
                print('skipped', record.get('name'), error, file=sys.stderr)
                continue
            found[record['name']] = programs
    return found


def tables(text, heading):
    """The rows (cells) of the table under `heading`."""
    part = text.split(heading, 1)[1].split('\n## ', 1)[0]
    header = None
    for row in part.splitlines():
        if not row.startswith('| ') or row.startswith('| ---'):
            continue
        cells = [c.strip().replace(PIPE, '|') for c in row.replace('\\|', PIPE).strip()[1:-1].split('|')]
        if header is None:
            header = cells
            continue
        yield dict(zip(header, cells))


BREW_EPISODE = re.compile(r'_SHS0[78]\.exp$')     # the '07/'08 phone stories (tools/translate/brew.py)


def shown_last(name, text):
    """The screen a line ends on: the '07/'08 translations show a long line as several (brew.py's shown_parts and
    split_long, as unread.py repeats them), so its trophy is earned when its last piece shows. Others show it whole."""
    if not BREW_EPISODE.search(name):
        return text
    from exp_runtime.unread import shown_parts, split_long
    bare = text[1:-1] if text.startswith('(') and text.endswith(')') else text
    pieces = [piece for part in shown_parts(bare) for piece in split_long(part)]
    return pieces[-1] if len(pieces) > 1 else text


def export(reference, libraries):
    programs = scan(libraries)
    lines = {name: {pid: strings(p) for pid, p in progs.items()} for name, progs in programs.items()}
    where = defaultdict(set)
    for name, scripts in lines.items():
        for pid, texts in scripts.items():
            for text in texts:
                where[text].add((name, pid))
    audit = list(csv.DictReader((reference / 'C4_SCORE_AUDIT.csv').open(encoding='utf-8')))
    by_title = {(row['episode'], row['game']): row['file'] for row in audit}
    sheet = (reference / 'C4_REVIEW_BATCHES.md').read_text(encoding='utf-8')
    problems = []
    trophy, chapters, gates, verdicts = defaultdict(set), defaultdict(set), defaultdict(list), defaultdict(dict)
    hints = defaultdict(list)

    def episode_of(cell):
        m = re.match(r'^(.*) \(([^()]+)\)$', cell)
        name = by_title.get((m[1], m[2])) if m else None
        if name is None:
            problems.append(f'no episode for {cell!r}')
        return name

    for row in tables(sheet, '## Batch A'):
        if row['Proposal'] != 'Trophy':
            continue
        text = row['Line']
        if text not in where:
            problems.append(f'A: not in any script: {text[:70]!r}')
        for name, pid in where.get(text, ()):
            trophy[name].add(digest(shown_last(name, text)))
            if BUNDLE.match(name):
                chapters[name].add(pid)
    for row in tables(sheet, '## Batch B'):
        if row['Proposal'] != 'Trophy':
            continue
        name, text = episode_of(row['Episode']), row['First line of the branch']
        if name is None:
            continue
        found = [pid for n, pid in where.get(text, ()) if n == name]
        count = sum(texts.count(text) for texts in lines[name].values())
        if not found:
            problems.append(f'B: not in {name}: {text[:70]!r}')
        elif count > 1:
            problems.append(f'B: shown more than once in {name} ({count}): {text[:70]!r}')
        else:
            trophy[name].add(digest(shown_last(name, text)))
    appendix = sheet.split('## Appendix', 1)[1]
    for row in tables('## Appendix' + appendix, '## Appendix'):
        if not row.get('Script'):
            continue
        name = episode_of(f"{row['Episode']} ({row['Game']})")
        if name is None or row.get('Bonus when') == 'not a bonus test':
            continue
        script, jump, test = int(row['Script']), int(row['Jump']), row['Test'].strip('`')
        program = programs[name].get(script)
        if program is None or not 0 <= jump < len(program.instructions) or program.instructions[jump].opcode not in JUMPS:
            problems.append(f'gate: no conditional jump at {name} {script} {jump}')
        elif expression(program, jump) != test:
            problems.append(f'gate: {name} {script} {jump} tests {expression(program, jump)!r}, the sheet {test!r}')
        elif row.get('Bonus when') == 'hint after a miss':
            hints[name].append((script, jump, test))
        else:
            gates[name].append((script, jump, test, row.get('Bonus when') != 'test false'))
    # Every chapter of a bundle is scored alike: one whose script has a listed chapter's test but no row was left out
    # (ROADMAP 5.16: the audit had kept three tests per episode).
    for name, scripts in chapters.items():
        listed, tests = {gate[0] for gate in gates[name]}, {gate[2] for gate in gates[name]}
        for pid in sorted(scripts - listed):
            program = programs[name][pid]
            for pc, instruction in enumerate(program.instructions):
                if instruction.opcode in JUMPS and expression(program, pc) in tests:
                    problems.append(f'gate: {name} {pid} {pc} has the bonus test of a listed chapter, but no row')
    for row in tables(sheet, '## Batch C'):
        text, proposal = row['Line'], row['Proposal']
        if proposal == 'Keep':
            continue
        if proposal == 'Skip':
            start = -1
        else:
            kept = re.match(r'^Show only: "(.*)"$', proposal)
            inner = kept[1].removeprefix('(').removesuffix(')') if kept else ''
            start = text.rfind(inner) if inner else -1
            if start <= 0:
                problems.append(f'C: unreadable proposal {proposal!r} for {text[:60]!r}')
                continue
        hits = [name for name, _ in where.get(text, ()) if name in gates]
        if not hits:
            problems.append(f'C: in no episode with a gate: {text[:70]!r}')
        for name in hits:
            verdicts[name][digest(text)] = start
    all_lines = defaultdict(list)
    extra = reference / 'TROPHIES_352_LINES.tsv'
    for row in csv.DictReader(extra.open(encoding='utf-8'), delimiter='\t') if extra.exists() else ():
        name, text = row['file'], row['text']
        if name not in lines:
            problems.append(f'3.52: no episode {name}')
            continue
        if row['check'] == 'script' and not any(text in texts for texts in lines[name].values()):
            problems.append(f'3.52: not in {name}: {text[:70]!r}')
            continue
        shown = shown_last(name, text)
        trophy[name].add(digest(shown))
        if row['kind'] == 'all':
            all_lines[name].append((digest(shown), int(row['count'])))
    if problems:
        sys.exit('\n'.join(problems))
    write(trophy, chapters, gates, hints, verdicts, all_lines)
    print(len(trophy), 'episodes with trophy lines,', len(chapters), 'bundles,', len(gates), 'with bonus tests,',
          sum(map(len, verdicts.values())), 'verdict entries')


def write(trophy, chapters, gates, hints, verdicts, all_lines=None):
    out = ['"""The best-score trophy\'s and the bonus setting\'s lists, exported by tools/export_score_lines.py from the',
           "owner's reviews (reference/C4_REVIEW_BATCHES.md, 2026-11-28; TROPHIES_352_LINES.tsv, 2026-12-19). Digests only",
           '(promo_lines.digest), no story text.',
           'Re-export after a review change."""', '',
           '# The lines that say an episode (or a bundle chapter) reached its best.',
           'TROPHY = {']
    for name in sorted(trophy):
        out.append(f'    {name!r}: frozenset({tuple(sorted(trophy[name]))!r}),')
    out += ['}', '', "# A bundle's chapters: the scripts that hold its trophy lines.", 'CHAPTERS = {']
    for name in sorted(chapters):
        out.append(f'    {name!r}: {tuple(sorted(chapters[name]))!r},')
    out += ['}', '', '# The bonus tests: (script, the conditional jump\'s pc, the test before it).', 'GATES = {']
    for name in sorted(gates):
        out.append(f'    {name!r}: {tuple(gates[name])!r},')
    out += ['}', '', '# Later tests that pass on a missed bonus and hint at it (true side): left out after one the setting '
            'opened.', 'HINTS = {']
    for name in sorted(hints):
        out.append(f'    {name!r}: {tuple(hints[name])!r},')
    out += ['}', '', '# In a bonus the setting opened: -1 skips the line, another value keeps it from that character.',
            'VERDICTS = {']
    for name in sorted(verdicts):
        out.append(f'    {name!r}: {dict(sorted(verdicts[name].items()))!r},')
    out += ['}', '', '# 3.52: a trophy that needs every listed line shown its times in one play: ((digest, times), ...).',
            'ALL_LINES = {']
    for name in sorted(all_lines or {}):
        out.append(f'    {name!r}: {tuple(all_lines[name])!r},')
    out += ['}', '']
    OUTPUT.write_text('\n'.join(out), encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--shs-library', type=Path, required=True)
    parser.add_argument('--cod-library', type=Path, required=True)
    args = parser.parse_args()
    export(args.reference, {'shs': args.shs_library, 'cod': args.cod_library})


if __name__ == '__main__':
    main()
