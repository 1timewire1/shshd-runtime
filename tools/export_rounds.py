"""Find the way to every story's mini-games (Episode Rounds, rounds.py) and write the table the app ships
(packages/engine/src/exp_runtime/rounds_data.py).

    python tools/export_rounds.py find LIBRARY OUT.jsonl [--shard K/N] [--seconds S] [--match RE]
    python tools/export_rounds.py shorten LIBRARY OUT.jsonl FILE.jsonl [FILE.jsonl ...] [--shard K/N] [--seconds S]
    python tools/export_rounds.py write FILE.jsonl [FILE.jsonl ...] [--same FILE.json] [--check]
    python tools/export_rounds.py verify LIBRARY [--shard K/N] [--match RE]

`find` plays each episode headlessly (ephemeral sessions: nothing is written to the library), picking what it picked least,
until every place its scripts open a mini-game is found or its time is up, and prints the places it didn't get to. Each
round keeps the shortest way there. Every way is then followed again from the start before it's written.
`shorten` leaves out of the longest ways what they don't need. `verify` follows the
checked-in table's ways in a library. Give it libraries without High School Story and private add-on games: their games are
kept as their stories come to them.

Numbers only: how to answer, and where a script has a round's name."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import random
import re
import sys
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
for package in ('formats', 'engine', 'player', 'shs', 'cod'):
    sys.path.insert(0, str(ROOT / 'packages' / package / 'src'))

import _table  # noqa: E402
from exp_runtime import input_hints, unread  # noqa: E402
from exp_runtime.choice_hints import skip_prompt  # noqa: E402
from exp_runtime.content import ContentLibrary  # noqa: E402
from exp_runtime.minigames import MINIGAMES  # noqa: E402
from exp_runtime.replays import arena_game, place_of  # noqa: E402
from exp_runtime.rounds import CODES, Drive, FILLER_NAME, LostWay, RESULT, TIMED_OUT, episode_key, follow  # noqa: E402

OUTPUT = ROOT / 'packages/engine/src/exp_runtime/rounds_data.py'
MOST_TYPED = 6
LONG = 2500                             # screens: a way this long is looked for again, as long as there's time
GAMES = MINIGAMES | {'arena_skip'}


def services():
    """{service number: the screen it opens} of the services that open a mini-game."""
    from exp_runtime import brew_services, claire_round_style, engine, x360_games
    numbers = {71: 'word_game', 94: 'football', 96: 'word_grid', 213: 'arena_skip', brew_services.BREW_CATCH: 'brew_catch'}
    for name in ('X360_SLOT', 'X360_LEASH', 'X360_PUZZLE', 'X360_DISS', 'X360_BATTLE', 'SHS11_MEMORY', 'SHS11_REFLEX',
                 'CLAIRE_ROUND', 'HSS_BUBBLES'):
        numbers[getattr(engine, name)] = name.lower()
    return numbers


def sites(resources):
    """{(script, pc): screen} of every place the scripts can open a mini-game."""
    found, numbers = {}, services()
    kept = (resources.record.get('split') or {}).get('scripts')
    for scene, program in resources.programs.items():
        if not kept or scene in kept:
            found.update({(scene, pc): numbers[service] for pc, service in _games(program, numbers)})
    return found


def _games(program, numbers):
    """A script's mini-game calls, by the first pass that sees any: a calendar game's need the second (Fall '06's first pass
    ends without an error and misses them all, so its rounds stayed out of the table until 2026-12-31)."""
    for sim in (False, True):
        script = unread._Script(program, sim=sim)
        try:
            script.scan()
        except Exception:
            continue
        if found := [(pc, service) for pc, service, _args in script.yields if service in numbers]:
            return found
    return []


def options(session, name, typed_of):
    """The codes the decision on screen takes."""
    details = session.pending.details or {}
    if name == 'choice':
        codes = [CODES[i] for i, enabled in enumerate(details['enabled']) if enabled and i < len(CODES)]
        return codes + ([TIMED_OUT] if details.get('timeout_ms') else [])
    if name == 'bonus_prompt':
        return ['0', '1']
    if name == 'character_picker':
        return [CODES[i] for i in range(len(session.engine.character_picker.characters))]
    if name == 'text_input':
        return ['0'] + [CODES[n] for n in typed_of(session)]
    if name in ('claire_round', 'x360_puzzle'):
        return ['1']
    codes = ['0', '1']
    if name in ('arena_skip', 'word_game', 'brew_catch', 'x360_slot', 'shs11_memory', 'shs11_reflex'):
        prompt = skip_prompt(session) or ()
        codes += [CODES[RESULT + value] for _label, value in prompt[1:-2] if type(value) is int and RESULT + value < len(CODES)]
    return codes


def plain(text):
    return ' '.join(str(text or '').split())


class Finder:
    def __init__(self, resources, seconds):
        self.resources, self.seconds = resources, seconds
        self.random = random.Random(1)
        self.typed, self.asked = [], {}
        self.taken = defaultdict(Counter)
        self.menus = {}
        self.found = {}                 # place -> dict(kind, screens, seed, picks, name, site)
        self.errors, self.texts = Counter(), None

    def typed_of(self, session):
        """The kept answers (1 up) a typed prompt may want: what the script compares it with."""
        at = session.scene, session.pending.request.pc
        if at not in self.asked:
            words = []
            try:
                words.append(input_hints.preview_answer(session))
                more = input_hints._trace(session, 'ExpHintA', 12000, 96, 32)
                words += more.candidates if more else []
            except Exception as error:
                self.errors[f'typed: {error!r}'[:80]] += 1
            codes = []
            for word in dict.fromkeys(filter(None, words)):
                where = self.where(word)
                if where is not None and len(codes) < MOST_TYPED:
                    if where not in self.typed:
                        self.typed.append(where)
                    codes.append(self.typed.index(where) + 1)
            self.asked[at] = codes
        return self.asked[at]

    def where(self, text, scene=None):
        """[script, address] of a text in the scripts (`scene`'s first), its spaces folded, or None."""
        if self.texts is None:
            self.texts = {}
            for number, program in self.resources.programs.items():
                data = b''.join((word or 0).to_bytes(2, 'big') for word in
                                [*program.main_words, *[None] * program.gap_count, *program.extra_words])
                for match in re.finditer(rb'[^\0]{2,900}', data):
                    if match.start() % 2 == 0:
                        self.texts.setdefault(plain(match.group().decode('latin-1')), {})[number] = match.start() // 2
        found = self.texts.get(plain(text))
        if not found:
            return None
        number = scene if scene in found else min(found)
        return [number, found[number]]

    def play(self, seed, until):
        drive, picks, going = Drive(self.resources, seed), [], Counter()
        while (name := drive.decision(lambda _screens: time.time() > until)) is not None:
            session = drive.session
            at = session.scene, session.pending.request.pc, name
            if name in GAMES:
                self.note(name, drive, seed, picks)
            if name == 'choice':
                at += (tuple(session.pending.details.get('native_options') or session.pending.details['options']),)
            menu = self.menus.get(at) if name != 'choice' and self.random.random() < .9 else None
            if menu is None:
                menu = self.menus[at] = options(session, name, self.typed_of)
            if not menu:
                raise LostWay('no answer can be picked')
            going[at] += 1
            if going[at] > 400:
                raise LostWay('round and round')
            counts = self.taken[at]
            least = min(counts[code] for code in menu)
            code = self.random.choice(menu if self.random.random() < .12 or going[at] > 8 else
                                      [code for code in menu if counts[code] == least])
            counts[code] += 1
            picks.append(code)
            drive.take(code, self.typed)

    def note(self, name, drive, seed, picks):
        session = drive.session
        place = place_of(name, session)
        held = self.found.get(place)
        if held is not None and held['screens'] <= drive.screens:
            return
        entry = dict(screens=drive.screens, seed=seed, picks=''.join(picks), site=[session.scene, session.pending.request.pc])
        entry.update({key: held[key] for key in ('kind', 'name', 'args', 'shown', 'deal')} if held else self.describe(name, session))
        self.found[place] = entry

    def describe(self, name, session):
        """What a round is: its kind on the page, and where its name is ([script, address], or a Claire Hart round's key)."""
        request, details = session.pending.request, session.pending.details or {}
        kind, where, shown = name, None, ''
        if name == 'word_game':
            title, text = (' '.join(str(details[key]).split()) for key in ('title', 'text'))
            index = 1 if text and (not title or title.lower().startswith('make your choice')) else 0
            shown = text if index else title
            where = self.address(session, request.args[index])
        elif name == 'claire_round':
            where, shown = request.args[0], session.engine.claire_round.title
        elif name == 'arena_skip':
            kind, where, shown = self.arena(session)
        elif name == 'word_grid':
            shown = details.get('title') or ''
        game = getattr(session.engine, name, None)
        deal = zlib.crc32(repr((sorted(game.good), sorted(game.bad))).encode('utf-8')) if name == 'word_game' else 0
        return dict(kind=kind, name=where, shown=shown, args=repr(request.args)[:200], deal=deal)

    def address(self, session, reference):
        reference = reference - 65536 if reference >= 32768 else reference
        if 0 <= reference < session.vm.stack_base:
            return [session.scene, reference]
        return None

    def arena(self, session):
        """A New Rules game: (kind, None, what its first screens say)."""
        copy = deepcopy(session, {id(session.resources): session.resources, id(session.vm.program): session.vm.program})
        copy.ephemeral, copy.skip_arena, said = True, False, []
        copy.answer(-1)

        def heard(text):
            if plain(text) and plain(text) not in said:
                said.append(plain(text))
        for step in range(1500):
            action, arena = copy.pending, copy.engine.nr_arena
            details = action.details or {}
            if action.name in ('arena_menu', 'arena_info'):
                heard(details.get('title') or details.get('text'))
                copy.answer(len(details['options']) - 1 if action.name == 'arena_menu' else None)      # ("View tutorial?" No)
                continue
            if arena is None or not action.name.startswith('arena_'):
                break
            for label in arena.labels:
                heard(label)
            if action.name == 'arena_frame' and any(item != -1 for item in arena.slots):
                kind, intro = arena_game(arena, said)
                return kind, self.where(intro, session.scene) or self.where(intro.partition(' Click the items on')[0], session.scene), intro
            if step % 8 == 7 and action.name == 'arena_frame':
                copy.arena_press(-5)
            copy.tick(33)
        self.errors['an arena game did not open'] += 1
        return 'rhythm', None, repr([action.name, said])

    def search(self):
        began, wanted = time.time(), sites(self.resources)
        if 'arena_skip' in wanted.values():     # (its word games are for apps without the arena: rounds are played with it)
            wanted = {at: name for at, name in wanted.items() if name != 'word_game'}
        until, plays, quiet = began + (self.seconds if wanted else 1.5), 0, 0
        while time.time() < until:
            plays += 1
            before = len(self.found)
            try:
                self.play(1 + (plays - 1) % 3, until)
            except LostWay as error:
                self.errors[str(error)] += 1
            except Exception as error:
                self.errors[repr(error)[:120]] += 1
            quiet = 0 if len(self.found) > before else quiet + 1
            left = set(wanted) - {tuple(entry['site']) for entry in self.found.values()}
            # (a site nobody comes to: the game an app without this one's features plays there)
            long = any(entry['screens'] > LONG for entry in self.found.values()) and plays < 60
            if plays >= 4 and quiet >= 3 and not left and not long or quiet >= 60 or not wanted:
                break
        return wanted, plays


def check(resources, entry, typed):
    """Whether the way leads there from a fresh start, and how long it takes."""
    began = time.time()
    try:
        session = follow(resources, entry['seed'], entry['picks'], typed)
        name = session.pending.name
        return place_of(name, session) == entry['place'], time.time() - began
    except Exception as error:
        return repr(error), time.time() - began


def episodes(library, args):
    shard, count = map(int, args.shard.split('/'))
    for index, record in enumerate(library.episodes):
        packs = int(record.get('pack_id') or 0) // 100
        if (index % count == shard and (not args.match or re.search(args.match, record['titles'][0], re.I))
                and (not args.packs or str(packs) in args.packs.split(','))):
            yield record


def scripts_digest(programs):
    """What tells an episode's scripts: builds with other pictures, and a pack's split stories, play the same."""
    return hashlib.sha256(b''.join(number.to_bytes(4, 'big') + hashlib.sha256(program.to_bytes()).digest()
                                   for number, program in sorted(programs.items()))).hexdigest()[:16]


def find(args):
    library = ContentLibrary(args.library)
    done = set()
    if Path(args.out).exists():
        done = {json.loads(line)['id'] for line in Path(args.out).read_text(encoding='utf-8').splitlines()}
    with open(args.out, 'a', encoding='utf-8') as out:
        for record in episodes(library, args):
            if record['id'] in done:
                continue
            began = time.time()
            resources = library.open_episode(record['id'])
            finder = Finder(resources, args.seconds)
            wanted, plays = finder.search()
            rounds = []
            for place, entry in sorted(finder.found.items(), key=lambda item: item[1]['screens']):
                good, took = check(resources, dict(entry, place=place), finder.typed)
                if good is not True:
                    finder.errors[f'not found again: {good}'] += 1
                    continue
                rounds.append(dict(entry, place=place, ms=round(took * 1000)))
            missing = sorted(set(wanted) - {tuple(entry['site']) for entry in finder.found.values()})
            row = dict(id=record['id'], scripts=scripts_digest(resources.programs), key=episode_key(record), game=library.game_id, title=record['titles'][0],
                       pack=record.get('pack_id'), typed=finder.typed, rounds=rounds, plays=plays,
                       missing=[[*at, wanted[at]] for at in missing], errors=dict(finder.errors),
                       seconds=round(time.time() - began, 1))
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
            out.flush()
            print(f"{row['title'][:44]:44} {len(rounds):3} rounds, {len(missing)} not reached, {plays} plays, {row['seconds']} s"
                  + (f"  {row['errors']}" if row['errors'] else ''), flush=True)


def shorten(args):
    """The found ways again, those past LONG with what they can do without left out: a story that goes round in a hub is
    wandered through. Every place a trial passes keeps its shortest way."""
    library = ContentLibrary(args.library)
    records, done = {episode_key(record): record for record in library.episodes}, set()
    if Path(args.out).exists():
        done = {row['key'] for row in rows_of([args.out])}
    with open(args.out, 'a', encoding='utf-8') as out:
        for index, row in enumerate(row for row in rows_of(args.files) if row['key'] in records
                                    and any(entry['screens'] > args.over for entry in row['rounds'])):
            if index % int(args.shard.split('/')[1]) != int(args.shard.split('/')[0]) or row['key'] in done:
                continue
            resources, until = library.open_episode(records[row['key']]['id']), time.time() + args.seconds
            best = {entry['place']: entry for entry in row['rounds']}
            before = sum(entry['screens'] for entry in best.values())

            def trial(seed, picks, target):
                """Whether `picks` still lead to `target`, sooner."""
                drive, least = Drive(resources, seed), best[target]['screens']
                try:
                    for at in range(len(picks) + 1):
                        name = drive.decision(lambda screens: screens >= least)
                        if name is None or drive.screens >= least:
                            return False
                        if name in GAMES:
                            place = place_of(name, drive.session)
                            held = best.get(place)
                            if held is not None and drive.screens < held['screens']:
                                best[place] = dict(held, screens=drive.screens, seed=seed, picks=picks[:at])
                                if place == target:
                                    return True
                        if at < len(picks):
                            drive.take(picks[at], row['typed'])
                except LostWay:
                    pass
                return False
            for target in sorted(best, key=lambda place: -best[place]['screens']):
                size = len(best[target]['picks']) // 2
                while size and best[target]['screens'] > args.over and time.time() < until:
                    at = 0
                    while at < len(best[target]['picks']) and time.time() < until:
                        entry = best[target]
                        if not trial(entry['seed'], entry['picks'][:at] + entry['picks'][at + size:], target):
                            at += size
                    size //= 2
            rounds = [entry for entry in sorted(best.values(), key=lambda entry: entry['screens'])
                      if check(resources, entry, row['typed'])[0] is True]
            out.write(json.dumps(dict(row, rounds=rounds), ensure_ascii=False) + '\n')
            out.flush()
            print(f"{row['title'][:44]:44} {len(rounds)} of {len(row['rounds'])} rounds, {before:,} screens to "
                  f"{sum(entry['screens'] for entry in rounds):,}, longest {rounds[-1]['screens']:,}", flush=True)


def merged(rounds):
    """A story's rounds for the table, in the order it comes to them: one the script opens at several places (the answers
    before it led to each) is one round, by the shortest way."""
    groups = {}
    for entry in sorted(rounds, key=lambda entry: (entry['screens'], entry['place'])):
        same = (entry['kind'], json.dumps(entry['name']), entry['deal'], entry['site'][0],
                entry['args'] if entry['args'] != '()' else entry['site'][1])
        groups.setdefault(same, []).append(entry)
    return [[first['kind'], first['place'], first['name'], first['seed'], first['picks'], first['screens'],
             *([sorted(entry['place'] for entry in others)] if others else [])] for first, *others in groups.values()]


def rows_of(paths, leave_out=None):
    for path in paths:
        for line in Path(path).read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if not (leave_out and re.search(leave_out, row['title'])):
                yield row


def write(args):
    """The table: a line a story, `keys<tab>[typed, [round, ...]]`, stories whose scripts are the same on one line."""
    stories = {}
    for row in rows_of(args.files, args.leave_out):
        if row['rounds']:
            keys, best = stories.setdefault(row['scripts'], (set(), row))
            keys.add(row['key'])
            better = (len(row['rounds']), -sum(entry['screens'] for entry in row['rounds']))
            if better > (len(best['rounds']), -sum(entry['screens'] for entry in best['rounds'])):
                stories[row['scripts']] = keys, row
    same = defaultdict(set)
    if args.same:
        known = json.loads(Path(args.same).read_text(encoding='utf-8'))
        digests = {sha[:16]: digest for sha, digest in known['have'].items()}
        for sha, other in known['other'].items():
            same[other['dig']].add(sha[:16])
        same = {key: same[digest] for key, digest in digests.items()}
    lines, count = [], 0
    for keys, row in stories.values():
        keys = keys | {other for key in keys for other in same.get(key, ())}
        rounds = merged(row['rounds'])
        prompts = any(code != '0' for entry in rounds for code in entry[4])
        typed = row['typed'] if prompts else []
        count += len(rounds)
        lines.append(' '.join(sorted(keys)) + '\t' + json.dumps([typed, rounds], separators=(',', ':')))
    text = HEAD + '\n'.join(sorted(lines)) + "\n'''\n"
    _table.write(OUTPUT, text, args.check)
    print(f'{count:,} rounds in {len(lines)} stories, {len(text) / 1024:.0f} KB')


HEAD = '''"""Every story's mini-games and the way to each (Episode Rounds: rounds.py), found and checked by tools/export_rounds.py.
Numbers and digests only, no story text. Find and write them again when a translated story changes.

STORIES: a line a story: its episodes' keys (rounds.episode_key), a tab, then JSON: [typed answers' [script, address], rounds],
a round being [kind, place, name, seed, picks, screens, other places it opens at (left out: none)]."""

STORIES = r\'\'\''''


def verify(args):
    """Follow the checked-in table's ways in a library: a mark for each that doesn't lead to its round any more."""
    from exp_runtime.rounds import story_of
    library, bad, count, slow = ContentLibrary(args.library), 0, 0, []
    for record in episodes(library, args):
        story = story_of(record)
        if story is None:
            continue
        resources = library.open_episode(record['id'])
        for entry in story.rounds:
            good, took = check(resources, dict(seed=entry.seed, picks=entry.picks, place=entry.place), story.typed)
            count += 1
            slow.append((round(took, 2), entry.screens, record['titles'][0], entry.kind))
            if good is not True:
                bad += 1
                print(f"{record['titles'][0]}: {entry.kind} {entry.place}: {good}", flush=True)
    print(f'{count} ways followed, {bad} lost; the slowest: {sorted(slow, reverse=True)[:5]}')
    if bad:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('find')
    command.add_argument('library')
    command.add_argument('out')
    command.add_argument('--shard', default='0/1')
    command.add_argument('--match')
    command.add_argument('--packs', help='only these pack hundreds (310,311)')
    command.add_argument('--seconds', type=float, default=20)
    command = commands.add_parser('shorten')
    command.add_argument('library')
    command.add_argument('out')
    command.add_argument('files', nargs='+')
    command.add_argument('--shard', default='0/1')
    command.add_argument('--over', type=int, default=1200, help='screens: shorten ways longer than this')
    command.add_argument('--seconds', type=float, default=60)
    command = commands.add_parser('write')
    command.add_argument('files', nargs='+')
    command.add_argument('--leave-out', help='episodes whose title this matches stay out (a private add-on game)')
    command.add_argument('--same', help='JSON {have: {sha256: digest}, other: {sha256: {dig}}}: other files of the same scripts')
    _table.add_check(command)
    command = commands.add_parser('verify')
    command.add_argument('library')
    command.add_argument('--shard', default='0/1')
    command.add_argument('--match')
    command.add_argument('--packs')
    args = parser.parse_args()
    dict(find=find, shorten=shorten, write=write, verify=verify)[args.command](args)


if __name__ == '__main__':
    main()
