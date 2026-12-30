"""Write an exported table, or with `--check` only compare it: the release step that shows a table no longer fits the stories
(a rebuilt translation, an episode the last export's library lacked; audit TOOL-5)."""
import sys


def add_check(parser):
    parser.add_argument('--check', action='store_true',
                        help='write nothing: fail if the checked-in table differs from what these libraries give')


def write(output, text, check=False):
    """`text` to `output`, or with `check` a SystemExit naming the first line that differs."""
    if not check:
        output.write_text(text, encoding='utf-8', newline='\n')
        return
    held = output.read_text(encoding='utf-8') if output.exists() else ''
    if held == text:
        print(f'{output.name}: up to date')
        return
    old, new = held.splitlines(), text.splitlines()
    at = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
    for name, lines in (('held', old), ('now', new)):
        print(f'  {name} {at + 1}: {lines[at][:150] if at < len(lines) else "(ends)"}', file=sys.stderr)
    raise SystemExit(f'{output.name} is out of date: run its export again without --check, and look at the difference')
