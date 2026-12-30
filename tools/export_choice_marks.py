"""Export the original episodes' authored answer marks (packages/engine/src/exp_runtime/choice_marks_data.py; ROADMAP 3.77,
reference/ORIGINAL_MARKS_PLAN.md) from the approved marks (reference/original-marks/marks.json, written from the review
sheet reference/ORIGINAL_MARKS_REVIEW.md once the owner approved it).

    python tools/export_choice_marks.py [--reference DIR]

A row of marks.json is one place a question is asked: {"game", "episode" (original file name), "hd", "script", "pc",
"answers": {answer as shown: mark}, "also": {the script's own words where Story Corrections changed them: mark}}. The
module keeps no story text: each answer as a digest (choice_marks.digest) with its mark's letter.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for package in ('engine', 'formats'):
    sys.path.insert(0, str(ROOT / f'packages/{package}/src'))

import _table  # noqa: E402
from exp_runtime.choice_marks import KINDS, digest  # noqa: E402

OUTPUT = ROOT / 'packages/engine/src/exp_runtime/choice_marks_data.py'
REFERENCE = ROOT.parent / 'reference' / 'original-marks'
LETTERS = {mark: letter for letter, mark in KINDS.items()}
HEADER = '''"""The original episodes' authored answer marks (ROADMAP 3.77), exported by tools/export_choice_marks.py from the approved
marks (reference/original-marks). Digests only, no story text. Re-export after a review change.

MARKS: JSON, a list of [game, episode file name, HD (0/1), script, pc, [[answer digest, mark letter], ...]], the letters
r right, w wrong, b better, x worse, n no colour (choice_marks.KINDS)."""

MARKS = '''


def rows(reference):
    out = []
    for row in json.loads((Path(reference) / 'marks.json').read_text(encoding='utf-8')):
        answers = {}
        for text, mark in list(row['answers'].items()) + list((row.get('also') or {}).items()):
            key = digest(text)
            if answers.get(key, LETTERS[mark]) != LETTERS[mark]:
                raise SystemExit(f"{row['episode']} {row['script']}:{row['pc']}: two marks for one answer ({text!r})")
            answers[key] = LETTERS[mark]
        out.append([row['game'], row['episode'], int(bool(row['hd'])), row['script'], row['pc'], sorted(answers.items())])
    return sorted(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--reference', type=Path, default=REFERENCE)
    _table.add_check(parser)
    args = parser.parse_args(argv)
    data = rows(args.reference)
    text = json.dumps(data, separators=(',', ':'))
    lines = [text[i:i + 110] for i in range(0, len(text), 110)]
    _table.write(OUTPUT, HEADER + '(\n' + '\n'.join(f'    {line!r}' for line in lines) + '\n)\n', args.check)
    print(f'{len(data)} places, {sum(len(r[5]) for r in data)} answers -> {OUTPUT.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
