"""shshd-runtime: Endless mini-games (ROADMAP 3.81): one mini-game over and over, each round asking for more, until a round's
target is missed. The app writes a tiny episode in memory and plays it in the ordinary story window, so drawing, sound, touch,
keyboard and controllers are the story's own: a round is a page saying what it asks for, then the game's own service, then the
next script. Each script is written as it's asked for (ArcadeResources.program), from how the run stands.

Nothing here reaches a story's saves, choices, names or trophies (the app checks Session.arcade), and Skip Mini-Games, Skip
Ahead, Undo and the hints don't apply. Best scores and a run left partway are in the library's arcade.json."""
from dataclasses import dataclass, field
import hashlib
import json
import logging
import os
from pathlib import Path
import struct
import tempfile

from .addons import RESOURCE as ADDON_RECORD, requires_bytes
from .arcade_words import THEMES
from .content import EpisodeResources
from .decode.bytecode import decode_program
from .exp import ExpArchive, Metadata, encode_exp
from .randomness import NativeRandom
from .runtime import Session
from .shs11_services import SHS11_MEMORY
from .x360_services import X360_PUZZLE

FIRST_SCRIPT = 25001
LAST_SCRIPT = 25900             # (script numbers go round before the art's begin)
FILE = 'arcade.json'
SET_LOCATION, LINE_CHOICE, MESSAGE_PAGE, NEXT_SCRIPT, END_EPISODE, WORD_GRID = 11, 1, 33, 10, 7, 96
STOP = b'kiwi\x02\x00\x00' + struct.pack('>4H', 0, 0, 0, 1) + b'\x33'       # a script that only ends


class Script:
    """A script being written: strings, tables and service calls, as the Creator's compiler lays them out."""

    def __init__(self):
        self.words, self.code, self.strings = bytearray(), [], {}

    def text(self, value):
        if value not in self.strings:
            data = value.encode('latin-1') + b'\0'
            self.strings[value] = len(self.words) // 2
            self.words.extend(data + b'\0' * (len(data) % 2))
        return self.strings[value]

    def table(self, values):
        at = len(self.words) // 2
        self.words.extend(struct.pack(f'>{len(values)}H', *(value & 0xffff for value in values)))
        return at

    def call(self, service, *args):
        self.code += [(0x1a, arg) for arg in args] + [(0x1f, service << 8 | len(args))]

    def go_to(self, number):
        """On to script `number`: the last thing a script does."""
        self.call(NEXT_SCRIPT, number, 0)
        self.code.append((0x33, None))

    def program(self):
        code = b''.join(bytes([op]) + (b'' if arg is None else struct.pack('>H', arg & 0xffff)) for op, arg in self.code)
        return decode_program(b'kiwi\x02\x00\x00' + struct.pack('>4H', len(self.words) // 2, 0, 0, len(self.code))
                              + bytes(self.words) + code)


def deal(seed, themes=THEMES, *, usable=None, size=1):
    """Every usable word once, `size` at a time from one theme: [(heading, words)...], in an order of `seed`'s own. A theme's
    odd words out are left for another order. No group holds a word inside another (tracing CAR would finish it in CARD)."""
    random, groups = NativeRandom(seed), []
    for heading, words in themes:
        words = [word for word in words if usable is None or usable(word)]
        shuffle(words, random)
        while len(words) >= size:
            group = [words.pop()]
            while len(group) < size:
                other = next((w for w in words if not any(w in g or g in w for g in group)), None)
                if other is None:
                    break
                words.remove(other)
                group.append(other)
            if len(group) == size:
                groups.append((heading, tuple(group)))
    shuffle(groups, random)
    return groups


def shuffle(items, random):
    for i in range(len(items) - 1, 0, -1):
        j = random.below(i + 1)
        items[i], items[j] = items[j], items[i]


class ArcadeGame:
    """One Endless game: `key`, its `title`, the round page's words, its rounds' settings and the call that plays one."""
    key = title = ''
    ENGINE = ''                     # the engine's name for it (Session.pending)
    requires = ()                   # add-ons its art and rules are in, ((id, revision), ...)
    needs = ''                      # what the Mini-Games page says of it without them
    pack = 0
    LOCATIONS = ()                  # the backgrounds its rounds go through

    def target(self, number):
        raise NotImplementedError

    def goal(self, number):
        raise NotImplementedError

    def write(self, script, run):
        raise NotImplementedError

    def reached(self, game, number):
        return game.score >= self.target(number)

    def ready(self, library):
        """Whether `library` has what it's drawn with."""
        return not missing_addons(library, self)

    def used(self, game):
        """How many of the run's dealt words this round got through."""
        return 0

    def location(self, number):
        return self.LOCATIONS[(number - 1) % len(self.LOCATIONS)] if self.LOCATIONS else -1


class EndlessGrid(ArcadeGame):
    """Word Grid: two words of a theme on a board, against the clock; a word adds time, so a round lasts while it goes well."""
    key, title, ENGINE = 'word_grid', 'Word Grid', 'word_grid'
    LOCATIONS = (1054, 1093, 1120, 1114, 1090, 1036)
    SECONDS = 45
    BOARDS = 24                     # a round's boards; past them they come round again
    BIG_ROUND = 5                   # 5 x 5 boards from here

    def target(self, number):
        return 800 + 200 * (number - 1)

    def board_ms(self, number):
        return max(6000, 10000 - 500 * max(0, number - 5))

    def bonus_ms(self, number):
        return max(2000, 5000 - 300 * (number - 1))

    def goal(self, number):
        return f'Score {self.target(number):,} points before time runs out!'

    def write(self, script, run):
        number, side = run.round, 5 if run.round >= self.BIG_ROUND else 4
        groups = deal(run.seed, size=2)
        filler = NativeRandom(run.seed + number)
        rows = []
        for k in range(self.BOARDS):
            heading, words = groups[(run.dealt + k) % len(groups)]
            letters = ''.join(sorted(set(''.join(words)))) + ''.join(chr(97 + filler.below(26)) for _ in range(3))
            rows += [side, side, script.text(heading), script.text('\n'.join(word.capitalize() for word in words)),
                     script.text('|'.join(words)), script.text(letters), 1, 0, 1, -1]
        script.call(WORD_GRID, self.SECONDS, self.target(number), self.board_ms(number), self.bonus_ms(number), 0,
                    self.location(number), -1, -1, -1, -1, 0, self.BOARDS, script.table(rows), 1,
                    script.text('Next round'), script.text("Time's up!"), 0, 0, 0, 0)

    def used(self, game):
        return max(1, game.round)


class EndlessMemory(ArcadeGame):
    """SHS '11's Memory: letters dealt onto nine boxes, then found again in the word's order."""
    key, title, ENGINE = 'memory', 'Memory', 'shs11_memory'
    LOCATIONS = EndlessGrid.LOCATIONS
    SECONDS, BONUS, POINTS = 60, 20, 10
    WORDS = 24
    needs = "Needs SHS HD or the SHS '11 add-on"

    def ready(self, library):
        # (its '11 look, or SHS HD's word game art: desktop.shs11_renderer)
        return getattr(library, 'hd_ipa', None) is not None or library.addon('shs11') is not None

    def target(self, number):
        return 150 + 25 * (number - 1)

    def letter_ms(self, number):
        return max(250, 570 - 30 * (number - 1))

    def longest(self, number):
        return min(8, 5 + (number - 1) // 2)

    def goal(self, number):
        return f'Score {self.target(number):,} points in {self.SECONDS} seconds!'

    def write(self, script, run):
        number = run.round
        shortest = max(3, self.longest(number) - 3)
        # (an X among a word's letters would read as one of the board's wrong boxes)
        words = deal(run.seed, usable=lambda w: 'x' not in w)
        fit = [entry for entry in words[run.dealt % len(words):] + words[:run.dealt % len(words)]
               if shortest <= len(entry[1][0]) <= self.longest(number)]
        rows = []
        for heading, (word,) in fit[:self.WORDS]:
            rows += [script.text(' '.join(heading.split())), script.text(word.upper()), self.BONUS, self.POINTS,
                     self.letter_ms(number), max(4250, 700 * len(word))]
        script.call(SHS11_MEMORY, self.SECONDS, self.target(number), len(rows) // 6, script.table(rows), -1)

    def reached(self, game, number):
        return game.result == game.best_result      # (the game's own win: 98% of its target)

    def used(self, game):
        return max(1, game.round + 1) * 3           # (about one word in three is a length the round deals)


class EndlessJewels(ArcadeGame):
    """The cancelled Xbox 360 game's jewel puzzle: no story asks it for a score, so its targets are this fork's own."""
    key, title, ENGINE = 'jewels', 'Jewel Puzzle', 'x360_puzzle'
    requires, pack = (('shsx360', 20),), 31400
    needs = 'Needs the X360 add-on'
    LOCATIONS = (26107,)

    def target(self, number):
        return 60 + 25 * (number - 1) + 25 * max(0, number - 10)

    def goal(self, number):
        return f'Score {self.target(number):,} points in 60 seconds!'

    def write(self, script, run):
        script.call(X360_PUZZLE)


GAMES = {game.key: game for game in (EndlessGrid(), EndlessMemory(), EndlessJewels())}


@dataclass
class ArcadeRun:
    """How a run stands: its round, the total of the rounds before it, its deal and how far through it the rounds have got."""
    game: ArcadeGame
    store: 'ArcadeStore' = None
    seed: int = 1
    round: int = 1
    total: int = 0
    dealt: int = 0
    over: bool = False
    last: int = 0                                   # the finished round's score
    new_best: bool = False
    pages: dict = field(default_factory=dict)       # the scripts written so far, by number (asked for twice, the same)

    @classmethod
    def begin(cls, game, store, seed, *, fresh=False):
        kept = None if fresh or store is None else store.run(game.key)
        return cls(game, store, **(kept or dict(seed=seed)))

    def finished(self, game):
        """A round's game has ended: on to the next, or the run is over."""
        self.last = game.score
        self.total += game.score
        self.dealt += self.game.used(game)
        self.over = not self.game.reached(game, self.round)
        if self.over:
            self.new_best = bool(self.store is not None and self.store.keep_best(self.game.key, self.round, self.total))
        else:
            self.round += 1
        self.keep()

    def keep(self):
        """The run as it stands at the start of its round, for the next time; a run that's over isn't kept."""
        if self.store is not None:
            self.store.keep_run(self.game.key, None if self.over or self.round == 1 else
                                dict(seed=self.seed, round=self.round, total=self.total, dealt=self.dealt))

    def program(self, number):
        if number not in self.pages:
            self.pages = {number: self.write(number)}
        return self.pages[number]

    def write(self, number):
        script = Script()
        onward = FIRST_SCRIPT if number >= LAST_SCRIPT else number + 1
        if self.over:
            self.write_end(script, onward)
            # Play Again's script is asked for next; the same page asked for again is in `pages`.
            self.round, self.total, self.over, self.seed = 1, 0, False, (self.seed * 69069 + 1) & 0x7fffffff
            self.dealt = 0
            return script.program()
        location = self.game.location(self.round)
        if location >= 0:
            script.call(SET_LOCATION, 0, location)
        lines = [self.game.goal(self.round)]
        if self.round > 1:
            lines.append(f'Total so far: {self.total:,}')
        script.call(MESSAGE_PAGE, script.text(f'Round {self.round}'), script.text('\n\n'.join(lines)), 0)
        self.game.write(script, self)
        script.go_to(onward)
        return script.program()

    def write_end(self, script, onward):
        best = self.store.best(self.game.key) if self.store is not None else None
        text = f'Round {self.round}: {self.last:,} of {self.game.target(self.round):,} points\n\nTotal: {self.total:,}'
        if self.new_best:
            text += '\nA new best!'
        elif best is not None:
            text += f"\nBest: {best['total']:,} (round {best['round']})"
        script.call(LINE_CHOICE, script.text('Run Over'), script.text('Play Again|Done'), script.text(text), 0, 0, -1, -1, 0)
        script.code += [(0x21, None), (0x2b, 3)]        # (0, Play Again: past the end)
        script.call(END_EPISODE)
        script.code.append((0x33, None))
        script.go_to(onward)


class ArcadeStore:
    """The library's arcade.json: each game's best run and the one left partway. A damaged file starts afresh."""

    def __init__(self, directory):
        self.path = Path(directory) / FILE
        self.games = {}
        try:
            data = json.loads(self.path.read_text('utf-8'))
            games = data['games'] if data['version'] == 1 else {}
            self.games = {key: entry for key, entry in games.items() if key in GAMES and isinstance(entry, dict)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            logging.warning('Could not read the mini-game scores: %s', error)

    @staticmethod
    def _numbers(entry, **least):
        """`entry` where it has each named number, no lower than given."""
        good = isinstance(entry, dict) and all(type(entry.get(k)) is int and v <= entry[k] < 2 ** 31 for k, v in least.items())
        return {k: entry[k] for k in least} if good else None

    def best(self, key):
        return self._numbers(self.games.get(key, {}).get('best'), round=1, total=0)

    def run(self, key):
        return self._numbers(self.games.get(key, {}).get('run'), seed=0, round=2, total=0, dealt=0)

    def keep_best(self, key, number, total):
        """Keep the run as the best if it is: by its total, then its round. Whether it was."""
        best = self.best(key)
        if total <= 0 or (best is not None and (total, number) <= (best['total'], best['round'])):
            return False
        self.games.setdefault(key, {})['best'] = dict(round=number, total=total)
        self.write()
        return True

    def keep_run(self, key, run):
        entry = self.games.setdefault(key, {})
        if run == entry.get('run'):
            return
        if run is None:
            del entry['run']
        else:
            entry['run'] = run
        self.write()

    def write(self):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=self.path.parent, prefix='.arcade-',
                                             delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(dict(version=1, games=self.games), stream)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.path)
        except OSError as error:
            logging.warning('Could not keep the mini-game scores: %s', error)       # (the run plays on)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


class ArcadeResources(EpisodeResources):
    """The one-game episode: no scripts of its own but those its run writes; art and sound from the library and its add-ons."""

    def __init__(self, library, run):
        game = run.game
        resources = {1: Metadata(game.pack, 0, (f'Endless {game.title}',) * 5).to_bytes(), FIRST_SCRIPT: STOP}
        if game.requires:
            resources[ADDON_RECORD] = requires_bytes(game.requires)
        data = encode_exp(resources)
        identity = hashlib.sha256(data).hexdigest()
        super().__init__(library, dict(id=identity, sha256=identity, name=f'Endless {game.title}.exp',
                                       titles=[f'Endless {game.title}'] * 5, pack_id=game.pack, episode_id=0), ExpArchive(data))
        self.run = run

    def program(self, resource_id):
        return self.run.program(resource_id)


class ArcadeSession(Session):
    """A run's session: `arcade` is the run. It hears each round's game open and end, and takes no switch that would skip a
    game or put another in its place."""
    grids_as_memory = property(lambda self: False, lambda self, value: None)
    skip_arena = property(lambda self: False, lambda self, value: None)

    def __init__(self, library, run):
        self.arcade = run
        super().__init__(ArcadeResources(library, run), ephemeral=True)

    def _complete_minigame(self, *, result=None):
        self.arcade.finished(getattr(self.engine, self.pending.name))
        return super()._complete_minigame(result=result)


def missing_addons(library, game):
    """The add-ons `game` needs that `library` lacks, as EpisodeResources.missing_addons."""
    return ArcadeResources(library, ArcadeRun(game)).missing_addons() if game.requires else []


def listing(library):
    """The Mini-Games page's rows: [dict(key, title, needs, best, run)], `needs` '' where `library` can play it."""
    store = ArcadeStore(library.directory)
    return [dict(key=key, title=game.title, needs='' if game.ready(library) else game.needs, best=store.best(key),
                 run=store.run(key)) for key, game in GAMES.items()]


def open_session(library, key, *, seed=None, fresh=False):
    """A session for Endless game `key`: the run left partway, or (`fresh`, or none was) a new one."""
    if seed is None:
        seed = int.from_bytes(os.urandom(4), 'big') & 0x7fffffff
    run = ArcadeRun.begin(GAMES[key], ArcadeStore(library.directory), seed, fresh=fresh)
    session = ArcadeSession(library, run)
    session.resources.check_addons()
    return session
