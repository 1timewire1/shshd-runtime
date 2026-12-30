"""shshd-runtime: Endless mini-games (ROADMAP 3.81): one mini-game over and over, each round asking for more, until a round's
target is missed. The app writes a tiny episode in memory and plays it in the ordinary story window, so drawing, sound, touch,
keyboard and controllers are the story's own: a round is a page saying what it asks for, then the game's own service, then the
next script. Each script is written as it's asked for (ArcadeResources.program), from how the run stands.

Nothing here reaches a story's saves, choices, names or trophies (the app checks Session.arcade), and Skip Mini-Games, Skip
Ahead, Undo and the hints don't apply. Best scores and a run left partway are in the library's arcade.json."""
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import struct
import tempfile

from . import mini_games
from .addons import RESOURCE as ADDON_RECORD, requires_bytes
from .arcade_words import SYNONYMS, THEMES
from .brew_services import ANGLED, BREW_CATCH, ORBIT, SIDEWAYS
from .content import EpisodeResources
from .decode.bytecode import decode_program
from .exp import ExpArchive, Metadata, encode_exp
from .games import GAMES as GAMES_TABLE
from .hss_services import HSS_BUBBLES
from .randomness import NativeRandom
from .runtime import Session
from .shs11_services import SHS11_MEMORY, SHS11_REFLEX
from .x360_services import X360_DISS, X360_PUZZLE

FIRST_SCRIPT = 25001
LAST_SCRIPT = 25900             # (script numbers go round before the art's begin)
FILE = 'arcade.json'
LOG = 'arcade-log.jsonl'          # every round's score, for tuning the targets (ArcadeStore.log)
SET_LOCATION, LINE_CHOICE, MESSAGE_PAGE, NEXT_SCRIPT, END_EPISODE, WORD_GRID, MUSIC = 11, 1, 33, 10, 7, 96, 80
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

    def call_library(self, entry, arguments):
        """A game of the linked library (New Rules': VM_SPEC.md 2.3), as the translated stories call one. An argument is a
        word, or ('lib', address) for a word of the library's own data."""
        self.code += [(0x40, arg[1]) if isinstance(arg, tuple) else (0x1a, arg) for arg in arguments]
        self.code += [(0x42, None), (0x29, entry), (0x19, len(arguments))]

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


def climb(knots, step):
    """Each round's target through ((round, points), ...), straight between them and on past the last, in whole `step`s."""
    def target(number):
        for (a, low), (b, high) in zip(knots, knots[1:]):
            if number <= b:
                break
        return round((low + (high - low) * (number - a) / (b - a)) / step) * step
    return target


class ArcadeGame:
    """One Endless game: `key`, its `title`, the round page's words, its rounds' settings and the call that plays one."""
    key = title = ''
    ENGINE = ''                     # the engine's name for it (Session.pending)
    requires = ()                   # add-ons its art and rules are in, ((id, revision), ...)
    needs = ''                      # what the Mini-Games page says of it without them
    shown_without = True            # whether the page lists it without them
    uses = ()                       # add-ons it plays fuller with (its own sounds) where the library has them
    pack = 0
    LOCATIONS = ()                  # the backgrounds its rounds go through
    # Its targets (`climb`): what players of four levels score at rounds 3, 6, 10 and 16, about where each one's run ends
    # (tools/endless_players.py, docs/MINIGAMES.md 8).
    CLIMB, STEP = ((1, 100), (2, 200)), 10

    def target(self, number):
        return climb(self.CLIMB, self.STEP)(number)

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
    """Word Grid: one word on a small board, two of a theme on a big one, each there once, against the clock: a word adds time to the board's own clock, and the round's only runs down."""
    key, title, ENGINE = 'word_grid', 'Word Grid', 'word_grid'
    LOCATIONS = (1054, 1093, 1120, 1114, 1090, 1036)
    SECONDS = 45
    BOARDS = 24                     # a round's boards; past them they come round again
    BIG_ROUND = 5                   # 5 x 5 boards from here
    EVERY_WORD = -1                 # the grid row's count of words to place: each of its words, once (word_grid.py)

    CLIMB, STEP = ((1, 500), (3, 800), (6, 1400), (10, 2200), (16, 3300)), 100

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
            # Every word listed is on the board, once (EVERY_WORD; audit MINI-5: two were listed and two boards in three held one,
            # and a letter that happened to fit made a board worth up to ten times another). Two need a big board's room.
            words = words if side == 5 else words[:1]
            letters = ''.join(sorted(set(''.join(words)))) + ''.join(chr(97 + filler.below(26)) for _ in range(8))
            rows += [side, side, script.text(heading), script.text('\n'.join(word.capitalize() for word in words)),
                     script.text('|'.join(words)), script.text(letters), 1, 0, self.EVERY_WORD, -1]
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
    needs, uses = "Needs SHS HD or the SHS '11 add-on", (('shs11', 2),)

    def ready(self, library):
        # (its '11 look, or SHS HD's word game art: desktop.shs11_renderer)
        return getattr(library, 'hd_ipa', None) is not None or library.addon('shs11') is not None

    CLIMB, STEP = ((1, 90), (3, 130), (6, 210), (10, 290), (16, 350)), 10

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

    CLIMB, STEP = ((1, 100), (3, 180), (6, 340), (10, 560), (16, 900)), 10

    def goal(self, number):
        return f'Score {self.target(number):,} points in 60 seconds!'

    def write(self, script, run):
        script.call(X360_PUZZLE)


class EndlessReflex(ArcadeGame):
    """SHS '11's Reflex: pick the right icon as nine flash up; its rounds are the stories' own, quicker as the run goes on."""
    key, title, ENGINE = 'reflex', 'Reflex', 'shs11_reflex'
    LOCATIONS = EndlessGrid.LOCATIONS
    requires, needs = (('shs11', 2),), "Needs the SHS '11 add-on"
    SECONDS, BONUS, POINTS = 60, 20, 5
    ICONS = ((13, 5), (10, 9), (0, 1), (11, 5), (13, 3), (11, 9))       # '11's sheet: the icon to pick, the one to leave
    SKULL = 8
    # Right icons at least, the gauge, then the odds of one, two and three bars and of a skull (The New Girl's rounds).
    ROUNDS = ((5, 10, 25, 40, 20, 15), (5, 10, 30, 30, 20, 20), (5, 10, 30, 35, 15, 20), (4, 10, 30, 30, 15, 25),
              (4, 15, 35, 25, 15, 25), (4, 15, 30, 25, 15, 30), (4, 15, 30, 20, 15, 35), (3, 20, 25, 25, 10, 40),
              (3, 20, 35, 15, 10, 40), (3, 20, 35, 15, 10, 40))

    CLIMB, STEP = ((1, 335), (3, 380), (6, 465), (10, 565), (16, 650)), 5

    def flash_ms(self, number):
        return max(120, 300 - 20 * (number - 1))

    def hold_ms(self, number):
        return max(900, 2100 - 100 * (number - 1))

    def goal(self, number):
        return f'Score {self.target(number):,} points in {self.SECONDS} seconds!'

    def write(self, script, run):
        number = run.round
        right, wrong = self.ICONS[(number - 1) % len(self.ICONS)]
        rows = []
        for least, gauge, one, two, three, skull in self.ROUNDS:
            more = min(one, 2 * (number - 1))                           # (more skulls, fewer single bars)
            rows += [least, gauge, self.BONUS, self.POINTS, right, wrong, self.SKULL, one - more, two, three, skull + more,
                     self.flash_ms(number), self.hold_ms(number)]
        script.call(SHS11_REFLEX, self.SECONDS, self.target(number), len(self.ROUNDS), script.table(rows), -1)

    def reached(self, game, number):
        return game.result == 2                     # (the game's own win: 98% of its target)


class EndlessDiss(ArcadeGame):
    """The cancelled Xbox 360 game's Diss Practice, whose own pass is 5,000."""
    key, title, ENGINE = 'diss_practice', 'Diss Practice', 'x360_diss'
    requires, pack = EndlessJewels.requires, EndlessJewels.pack
    needs = EndlessJewels.needs
    LOCATIONS = (26111, 26115, 26119)

    CLIMB, STEP = ((1, 500), (3, 1500), (6, 4500), (10, 14000), (16, 32000)), 500

    def goal(self, number):
        return f'Score {self.target(number):,} points in 60 seconds!'

    def write(self, script, run):
        script.call(X360_DISS, 0)


class EndlessCatch(ArcadeGame):
    """The BREW games' catch game, going through its three ways of moving; its settings start at the stories' own."""
    key, title, ENGINE = 'catch', 'Catch', 'brew_catch'
    requires, pack = (('shsbrew', 7),), 31000
    needs = 'Needs the BREW add-on'
    LOCATIONS = EndlessGrid.LOCATIONS
    PLAYER = 149                                    # the runner
    # The pictures to catch and to leave, and what the round's page calls them.
    PAIRS = ((104, 163, 'basketballs', 'toilets'), (133, 165, 'hearts', 'zombies'), (138, 156, 'music', 'snores'),
             (111, 122, 'burgers', 'eggs'), (120, 148, 'footballs', "rivals' helmets"), (136, 140, 'cash', "X's"),
             (119, 279, 'flowers', 'snakes'), (152, 151, 'smiles', 'frowns'), (101, 164, 'apples', 'TVs'))
    MODES = (ORBIT, ANGLED, SIDEWAYS)
    # Each way's speed and the ms between two things, then what a round adds to the one and takes off the other, to a limit.
    # (Orbit's things come from all around: past about 400 nobody gets to them.)
    SPEEDS = {ORBIT: (340, 3, 385), ANGLED: (330, 14, 540), SIDEWAYS: (265, 9, 400)}
    INTERVALS = {ORBIT: (350, 8, 250), ANGLED: (520, 16, 300), SIDEWAYS: (450, 9, 330)}
    GOOD, BAD = 30, 20
    # The add-on's sizes of the pictures above.
    SIZES = {104: (34, 34), 163: (32, 39), 133: (29, 26), 165: (31, 37), 138: (28, 26), 156: (30, 31), 111: (30, 33),
             122: (38, 24), 120: (39, 25), 148: (34, 38), 136: (37, 31), 140: (34, 34), 119: (32, 37), 279: (32, 29),
             152: (30, 30), 151: (30, 30), 101: (30, 31), 164: (27, 33), 149: (42, 37)}

    CLIMB, STEP = ((1, 45), (3, 55), (10, 64), (16, 74)), 1

    def goal(self, number):
        _, _, good, bad = self.PAIRS[(number - 1) % len(self.PAIRS)]
        return f'Catch the {good}, not the {bad}!\n\nScore {self.target(number)} points before they run out!'

    def write(self, script, run):
        number, step = run.round, run.round - 1
        mode = self.MODES[step % len(self.MODES)]
        good, bad, *_ = self.PAIRS[step % len(self.PAIRS)]
        items = [2, 4, good, self.GOOD + step, -2 if number <= 5 else -3, bad, self.BAD + 2 * step]
        sizes = [word for picture in (self.PLAYER, good, bad) for word in (picture, *self.SIZES[picture])]
        speed, faster, fastest = self.SPEEDS[mode]
        interval, sooner, soonest = self.INTERVALS[mode]
        script.call(BREW_CATCH, mode, self.target(number), max(soonest, interval - sooner * step),
                    min(fastest, speed + faster * step), 50 if mode == ORBIT else 0, {ORBIT: 0, ANGLED: 65, SIDEWAYS: 25}[mode],
                    40 if mode == ANGLED else 0, self.PLAYER, script.table(items), script.table(sizes), 3,
                    script.table([1, self.target(number)]))


class EndlessBubbles(ArcadeGame):
    """High School Story's bubble game, with word packs of this fork's own (arcade_words.SYNONYMS)."""
    key, title, ENGINE = 'bubbles', 'Thought Bubbles', 'hss_bubbles'
    requires, pack = (('shshss', 41),), 31650
    needs = 'Needs the High School Story add-on'
    shown_without = False                           # (few have its add-on: no row says so to the rest)
    LOCATIONS = EndlessGrid.LOCATIONS
    PACKS = 10
    BIG_ROUND = 5                                   # three targets from here
    VARIANCE = dict(x=.02, y=.02)
    SPAWNS = (dict(spawn_points=[dict(x=.5, y=.5)], target_points=[dict(x=.5, y=1.), dict(x=1., y=.5)],
                   force_min=3000., force_max=6000.),
              dict(spawn_points=[dict(x=.5, y=.95), dict(x=.4, y=.9), dict(x=.6, y=.9)],
                   target_points=[dict(x=.4, y=0.), dict(x=.5, y=0.), dict(x=.6, y=0.)], force_min=5000., force_max=7500.),
              dict(spawn_points=[dict(x=.2, y=.45)], target_points=[dict(x=.5, y=1.), dict(x=1., y=.5)],
                   force_min=7500., force_max=15000.))

    CLIMB, STEP = ((1, 60), (3, 85), (6, 110), (10, 150), (16, 200)), 5

    def goal(self, number):
        return (f'Match each thought bubble to the target that means the same!\n\nScore {self.target(number)} points in '
                '60 seconds!')

    def packs(self, run):
        order = list(range(len(SYNONYMS)))
        shuffle(order, NativeRandom(run.seed))
        return [SYNONYMS[order[(run.dealt + k) % len(order)]] for k in range(self.PACKS)]

    def write(self, script, run):
        number, step, target = run.round, run.round - 1, self.target(run.round)
        share = 1 / len(self.SPAWNS)
        spec = dict(word_packs=[dict(word=word, synonyms=list(words)) for word, words in self.packs(run)],
                    spawn_configs=[dict(spawn, target_variance=self.VARIANCE, probability=share) for spawn in self.SPAWNS],
                    num_targets=3 if number >= self.BIG_ROUND else 2, duration=60, points_per_bubble=5, target_max_matches=4,
                    bad_match_penalty_time=6, bubble_expiration_time=max(4., 7. - .25 * step),
                    bubble_warning_time=max(3., 5. - .25 * step), wave_duration_initial=max(3., 7. - .5 * step),
                    wave_duration_multiplier=.97, wave_duration_min=max(1.5, 3. - .15 * step),
                    wave_burst_size_initial=min(3., 1.3 + .2 * step), wave_burst_size_multiplier=1.06,
                    wave_burst_size_max=min(6, 3 + step // 2), wave_burst_delay=.6, timer_warning_time=5,
                    bad_match_clear_bubbles=True, bad_match_spawn_delay=1., stars=[target, target + 40, target + 80],
                    max_score=target + 80)
        script.call(HSS_BUBBLES, script.text(json.dumps(spec, separators=(',', ':'))), 0, 0)

    def used(self, game):
        return self.PACKS


class EndlessArena(ArcadeGame):
    """One of New Rules' own games, in its arena: the library's code plays it, and its score is the panel's."""
    ENGINE = 'nr_arena'
    requires, pack = (('shsnr', 3),), 31300
    needs = 'Needs the New Rules add-on'
    LOCATIONS = EndlessGrid.LOCATIONS
    SECONDS = 40
    END_TEXT = "Time's up!"

    def __init__(self, key, title, entry, arguments, intro, grades, first=1):
        self.key, self.title, self.entry, self.arguments, self.intro = key, title, entry, arguments, intro
        self.grades, self.first = grades, first

    def grade(self, number):
        return self.first + number - 1

    def target(self, number):
        """The mark its dial shows: a grade a round from `first` on (audit MINI-4: the page asked for 30 with the dial at 50),
        and past the tenth, the last, as far again each round."""
        grade, last = self.grade(number), len(self.grades)
        return self.grades[min(grade, last) - 1] + max(0, grade - last) * (self.grades[-1] - self.grades[-2])

    def goal(self, number):
        return f'{self.intro}\n\nScore {self.target(number):,} points in {self.SECONDS} seconds!'

    def write(self, script, run):
        # The library marks two grades fewer the first time a game is played in a session, and adds two to the grade it gives
        # back, which nothing here reads.
        grade = min(len(self.grades), self.grade(run.round))
        words = dict(target=grade + (0 if run.played else 2), seconds=self.SECONDS, intro=script.text(self.title),
                     end=script.text(self.END_TEXT))
        script.call_library(self.entry, [words.get(arg, arg) if isinstance(arg, str) else arg for arg in self.arguments])


def _sequence(table):
    return ('target', -1, 0, 3, 'seconds', 'intro', 'end', ('lib', table), ('lib', 32423), 7, ('lib', 32424), 3)


# Each game's own marks for its grades 1 to 10 in 40 s (the library's data at 32094, 32060 and 32003; its dial's steps).
RHYTHM_GRADES = (15, 25, 50, 90, 150, 225, 325, 425, 550, 825)
FEVER_GRADES = (15, 40, 90, 165, 265, 390, 540, 750, 1000, 1300)
SEQUENCE_GRADES = (15, 45, 85, 120, 170, 220, 270, 360, 450, 560)
GAMES = {game.key: game for game in (
    EndlessGrid(), EndlessMemory(), EndlessReflex(), EndlessJewels(), EndlessDiss(),
    EndlessArena('rhythm', 'Rhythm', 31473, ('target', -1, 2, 1, -1, 'seconds', 'intro', 'end'),
                 'Hit the good notes, not the bent ones.', RHYTHM_GRADES),
    EndlessArena('dj_fever', 'DJ Fever', 30244, ('target', -1, 0, 0, 'seconds', 'intro', 'end'), 'Catch the notes, not the rest.',
                 FEVER_GRADES),
    EndlessArena('dance_steps', 'Dance Steps', 28903, _sequence(32426), 'Follow the steps in order.', SEQUENCE_GRADES,
                 first=2),
    EndlessArena('beat_boxing', 'Beat Boxing', 28903, _sequence(32427), 'Follow the beats in order.', SEQUENCE_GRADES,
                 first=2),
    EndlessBubbles(), EndlessCatch())}


ENDED = 20          # how many ended runs are remembered, for a sync with a device that still has one of them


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
    played: int = 0                                 # rounds finished since the run was opened
    new_best: bool = False
    pages: dict = field(default_factory=dict)       # the scripts written so far, by number (asked for twice, the same)

    @classmethod
    def begin(cls, game, store, seed, *, fresh=False):
        kept = None if fresh or store is None else store.run(game.key)
        return cls(game, store, **(kept or dict(seed=seed)))

    def finished(self, game):
        """A round's game has ended: on to the next, or the run is over."""
        self.last = game.score
        self.played += 1
        self.total += game.score
        dealt = self.dealt
        self.dealt += self.game.used(game)
        self.over = not self.game.reached(game, self.round)
        if self.store is not None:
            self.store.log(dict(game=self.game.key, round=self.round, score=game.score, target=self.game.target(self.round),
                                reached=not self.over, seed=self.seed, dealt=dealt, played=self.played))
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
        # The song the stories play under their word grids, quizzes and SHS '11's games, on repeat (owner, 2026-12-26: a run was
        # silent). Asked for by every round; one already playing goes on.
        script.call(MUSIC, GAMES_TABLE['shs'].MINIGAME_MUSIC, 1)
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


def read_games(path):
    """(a scores file's games by key, whether it may be written over). A damaged file is set aside (`.corrupt`) and starts
    afresh. One that can't be read just now, or a newer version's, stays as it is, and nothing is kept meanwhile: the next
    score written over it was every other game's lost (audit MINI-8)."""
    try:
        data = json.loads(path.read_text('utf-8'))
        version, games = data['version'], data['games']
        if type(version) is int and version > 1:
            logging.warning('%s is from a newer version: no mini-game scores are kept', path.name)
            return {}, False
        if version != 1 or not isinstance(games, dict):
            raise ValueError('not a list of games')
        return games, True
    except FileNotFoundError:
        return {}, True
    except OSError as error:
        logging.warning('Could not read %s: %s', path.name, error)
        return {}, False
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        logging.warning('%s is damaged and starts afresh: %s', path.name, error)
        try:
            path.replace(path.with_name(path.name + '.corrupt'))
        except OSError as problem:
            logging.warning('Could not set %s aside: %s', path.name, problem)
        return {}, True


def write_json(path, data):
    """`data` to `path` whole or not at all; a failure is logged (the game plays on). Its folder has to be there: scores
    never make a library's (audit MINI-6: SHS, with a folder but no library, could not be set up)."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, prefix='.arcade-', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    except OSError as error:
        logging.warning('Could not keep the mini-game scores: %s', error)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class ArcadeStore:
    """The library's arcade.json: each game's best run and the one left partway (read_games: a damaged file starts afresh)."""
    writable = True                     # whether `write` may replace the file (read_games)

    def __init__(self, directory):
        self.path = Path(directory) / FILE
        self.read()

    def read(self):
        """As the file has it now: a run on screen writes over what a sync or restore brought in meanwhile otherwise."""
        games, self.writable = read_games(self.path)
        self.games = {key: entry for key, entry in games.items() if key in GAMES and isinstance(entry, dict)}

    @staticmethod
    def _numbers(entry, **least):
        """`entry` where it has each named number, no lower than given."""
        good = isinstance(entry, dict) and all(type(entry.get(k)) is int and v <= entry[k] < 2 ** 31 for k, v in least.items())
        return {k: entry[k] for k in least} if good else None

    def best(self, key):
        return self._numbers(self.games.get(key, {}).get('best'), round=1, total=0)

    def run(self, key):
        return self._numbers(self.games.get(key, {}).get('run'), seed=0, round=2, total=0, dealt=0)

    def ended(self, key):
        """The seeds of the last runs that ended here, or on a device this one synced with."""
        seeds = self.games.get(key, {}).get('ended')
        return [seed for seed in seeds if type(seed) is int] if isinstance(seeds, list) else []

    def keep_best(self, key, number, total):
        """Keep the run as the best if it is: by its total, then its round. Whether it was."""
        self.read()
        best = self.best(key)
        if not self.writable or total <= 0 or (best is not None and (total, number) <= (best['total'], best['round'])):
            return False
        self.games.setdefault(key, {})['best'] = dict(round=number, total=total)
        self.write()
        return True

    def reset(self):
        if self.path.is_file():
            self.games = {}
            self.write()

    def take(self, games, *, merge):
        """A backup's scores in place of these, or with `merge` (a sync's) in with them: the better best of the two, and the
        run left partway with the higher total. A run played to its end on either device, or given up for a new one there, is
        over on both (`ended`; audit MINI-3, 2026-12-28: it came back at every sync)."""
        if not games and (merge or not self.games):
            return
        if not merge:
            self.games = {}
        other = ArcadeStore.__new__(ArcadeStore)
        other.games = {key: entry for key, entry in games.items() if key in GAMES and isinstance(entry, dict)}
        for key in other.games:
            best, mine = other.best(key), self.best(key)
            run, left = other.run(key), self.run(key)
            entry = self.games.setdefault(key, {})
            ended = [*other.ended(key), *self.ended(key)]
            if ended:
                entry['ended'] = list(dict.fromkeys(ended))[-ENDED:]
            if left is not None and left['seed'] in ended:
                left = None
                del entry['run']
            if run is not None and run['seed'] in ended:
                run = None
            if best is not None and (mine is None or (best['total'], best['round']) > (mine['total'], mine['round'])):
                entry['best'] = best
            if run is not None and (left is None or run['total'] > left['total']):
                entry['run'] = run
        self.write()

    def keep_run(self, key, run):
        self.read()
        entry = self.games.setdefault(key, {})
        if run == entry.get('run'):
            return
        kept = self.run(key)
        if kept is not None and (run is None or run['seed'] != kept['seed']):
            entry['ended'] = [*self.ended(key), kept['seed']][-ENDED:]
        if run is None:
            del entry['run']
        else:
            entry['run'] = run
        self.write()

    def log(self, entry):
        """Add a finished round to LOG (owner, 2026-12-28: real scores to tune the targets by; tools/round_scores.py reads and
        clears it). Reset Scores, backups and syncs leave it alone. Only where settings.json asks (mini_games.py). A line
        cut short by the app's death costs that line only: each starts on a new one."""
        if not mini_games.logging_rounds:
            return
        entry = dict(time=datetime.now().isoformat(' ', 'seconds'), **entry, **({'channel': True} if mini_games.channel else {}))
        try:
            with open(self.path.with_name(LOG), 'a', encoding='utf-8', newline='\n') as stream:
                stream.write('\n' + json.dumps(entry))
        except (OSError, ValueError, TypeError) as error:
            logging.warning('Could not log the round: %s', error)

    def write(self):
        if self.writable:
            write_json(self.path, dict(version=1, games=self.games))


class ArcadeResources(EpisodeResources):
    """The one-game episode: no scripts of its own but those its run writes; art and sound from the library and its add-ons."""

    def __init__(self, library, run):
        game = run.game
        resources = {1: Metadata(game.pack, 0, (f'Endless {game.title}',) * 5).to_bytes(), FIRST_SCRIPT: STOP}
        requires = game.requires + tuple(
            (name, revision) for name, revision in game.uses
            if (library.addon(name) or ({'revision': -1},))[0]['revision'] >= revision)
        if requires:
            resources[ADDON_RECORD] = requires_bytes(requires)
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
        self.arcade, self.heard = run, None
        super().__init__(ArcadeResources(library, run), ephemeral=True)

    def advance(self):
        action = super().advance()
        # New Rules' library offers its tutorial and says its intro before every game: a run's first round is enough.
        if self.arcade.round > 1 and self.pending is not None and self.pending.name in ('arena_menu', 'arena_info'):
            options = self.pending.details.get('options')
            return self.answer(None if options is None else options.index('no') if 'no' in options else len(options) - 1)
        return action

    def tick(self, elapsed_ms, **options):
        # New Rules' arena is no one screen to complete: its round is over as the panel closes, before the script goes on.
        arena = self.engine.nr_arena
        if self.pending is not None and self.pending.name == 'arena_exit' and arena is not None and arena is not self.heard:
            self.heard = arena
            self.arcade.finished(arena)
        return super().tick(elapsed_ms, **options)

    def _complete_minigame(self, *, result=None):
        self.arcade.finished(getattr(self.engine, self.pending.name))
        return super()._complete_minigame(result=result)


def missing_addons(library, game):
    """The add-ons `game` needs that `library` lacks, as EpisodeResources.missing_addons."""
    return ArcadeResources(library, ArcadeRun(game)).missing_addons() if game.requires else []


def listing(library):
    """The Mini-Games page's rows: [dict(key, title, needs, best, run)], `needs` '' where `library` can play it."""
    store, rows = ArcadeStore(library.directory), []
    for key, game in GAMES.items():
        ready = game.ready(library)
        if ready or game.shown_without:
            rows.append(dict(key=key, title=game.title, needs='' if ready else game.needs, best=store.best(key), run=store.run(key)))
    return rows


def open_session(library, key, *, seed=None, fresh=False):
    """A session for Endless game `key`: the run left partway, or (`fresh`, or none was) a new one."""
    if seed is None:
        seed = int.from_bytes(os.urandom(4), 'big') & 0x7fffffff
    run = ArcadeRun.begin(GAMES[key], ArcadeStore(library.directory), seed, fresh=fresh)
    session = ArcadeSession(library, run)
    session.resources.check_addons()
    return session
