"""The scores of the Endless mini-games' rounds, as someone really played them, to tune the targets by (ROADMAP 3.81; owner,
2026-12-28). While Mini-Games is on, the app adds a line a finished round to the library's arcade-log.jsonl (arcade.ArcadeStore.log)
and keeps them all until this clears them.

    python tools/round_scores.py [--adb SERIAL] [FILE_OR_LIBRARY ...]      what was scored, a game at a time
        --clear DIRECTORY   then empty each log, once a dated copy is in DIRECTORY
        --channel           count the rounds played with the test channel on too (scripted ones, most likely)

For each game: how many rounds, the score three in four of them reach, the middle one and the one a quarter reach; then a line a
round number, with its target now (another at the time in brackets) and every score in order, a miss marked `x`."""
import argparse
import collections
from datetime import datetime
import json
from pathlib import Path
import statistics
import subprocess
import sys

NAME = 'arcade-log.jsonl'
PACKAGE = 'org.shshd.runtime'
ON_PHONE = f'files/SHSHD Runtime/libraries/shs/{NAME}'


class File:
    def __init__(self, path):
        path = Path(path)
        self.path = path / NAME if path.is_dir() else path
        self.name = str(self.path)

    def text(self):
        return self.path.read_text('utf-8') if self.path.is_file() else ''

    def empty(self):
        self.path.unlink(missing_ok=True)


class Phone:
    """An Android device's, over adb: the app can stay open."""

    def __init__(self, serial):
        self.serial, self.name = serial, 'phone'

    def shell(self, command):
        done = subprocess.run(['adb', '-s', self.serial, 'exec-out', f"run-as {PACKAGE} sh -c '{command}'"],
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        if done.returncode:
            raise SystemExit('adb: ' + (done.stderr or done.stdout).decode('utf-8', 'replace').strip())
        return done.stdout.decode('utf-8', 'replace')

    def text(self):
        return self.shell(f'test ! -f "{ON_PHONE}" || cat "{ON_PHONE}"')

    def empty(self):
        self.shell(f'rm -f "{ON_PHONE}"')


def read(text):
    """The rounds a log holds; a line cut short is left out."""
    rounds = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and type(entry.get('score')) is int:
            rounds.append(entry)
    return rounds


def report(rounds, targets):
    """The lines to print; `targets(game, round)` is what a round asks for now."""
    lines, games = [], collections.defaultdict(list)
    for entry in rounds:
        games[entry['game']].append(entry)
    for game, played in games.items():
        scores = sorted(entry['score'] for entry in played)
        low, middle, high = statistics.quantiles(scores, n=4, method='inclusive') if len(scores) > 1 else scores * 3
        lines.append(f'{game}: {len(scores)} rounds; three in four reach {low:,.0f}, half {middle:,.0f}, one in four {high:,.0f}')
        by_round = collections.defaultdict(list)
        for entry in played:
            by_round[entry['round']].append(entry)
        for number, found in sorted(by_round.items()):
            now, then = targets(game, number), sorted({entry['target'] for entry in found})
            was = '' if then == [now] else f' (then {", ".join(map(str, then))})'
            lines.append(f'  round {number:>2}, target {now}{was}: '
                         + ' '.join(f'{entry["score"]}{"" if entry["reached"] else "x"}' for entry in found))
    return lines or ['No rounds logged.']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('places', nargs='*', help='a log, or the library it is in')
    parser.add_argument('--adb', metavar='SERIAL')
    parser.add_argument('--clear', type=Path, metavar='DIRECTORY')
    parser.add_argument('--channel', action='store_true')
    args = parser.parse_args(argv)
    from exp_runtime.arcade import GAMES
    places = [File(place) for place in args.places] + ([Phone(args.adb)] if args.adb else [])
    texts = [(place, place.text()) for place in places]
    rounds = [entry for _place, text in texts for entry in read(text)]
    marked = [entry for entry in rounds if entry.get('channel')]
    if marked and not args.channel:
        rounds = [entry for entry in rounds if not entry.get('channel')]
        print(f'({len(marked)} rounds with the test channel on left out: --channel counts them)')
    print('\n'.join(report(rounds, lambda game, number: GAMES[game].target(number) if game in GAMES else '?')))
    if args.clear:
        args.clear.mkdir(parents=True, exist_ok=True)
        for number, (place, text) in enumerate(texts):
            if text:
                copy = args.clear / f'round-scores {datetime.now():%Y-%m-%d %H-%M-%S} {number}.jsonl'
                copy.write_text(text, encoding='utf-8', newline='\n')
                place.empty()
                print(f'{place.name}: cleared, copy in {copy}')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'packages'
    sys.path[:0] = [str(root / part / 'src') for part in ('engine', 'formats', 'shs', 'player', 'cod')]
    main()
