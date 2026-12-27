"""Scripted players for the Endless mini-games (ROADMAP 3.81), to tune each round's target.

They play as a person does: each reads only what's on the screen (exp_runtime.minigame_board), some time after it's there,
and its hand is late, off or wrong as often as its LEVELS row says. The same players run a session of their own (quick, for
the tables) or the app over its test channel with its clock held (`--port`), where the whole game is drawn and played.

    python tools/endless_players.py LIBRARY GAME LEVEL [--runs N] [--rounds 1,3,5] [--port PORT] [--seed N]

`--rounds`: each of those rounds once a run, its target out of reach, for how much a player scores there; without it, whole
runs. Prints a JSON line a round (or run)."""
import argparse
import json
import math
from pathlib import Path
import random
import sys

FRAME_MS = 33
LEVEL_NAMES = ('casual', 'regular', 'good', 'expert')
# Seconds, or odds, for the four levels. `see`: how old what's on the screen is by the time it's acted on.
LEVELS = dict(
    word_grid=dict(find=(3.8, 2.3, 1.5, 1.0), letter=(.20, .16, .12, .09), slip=(.12, .07, .04, .02)),
    memory=dict(span=(5.0, 6.2, 7.2, 8.5), pick=(1.0, .72, .5, .36)),
    reflex=dict(pick=(.85, .62, .46, .35), slip=(.10, .05, .025, .01), greed=(.5, .7, .85, .95)),
    jewels=dict(find=(4.0, 2.7, 1.8, 1.2), looks=(8, 20, 45, 90)),
    diss_practice=dict(aim=(.065, .045, .030, .020), take=(.45, .65, .82, .93), slip=(.08, .04, .02, .01)),
    ring=dict(aim=(.110, .075, .050, .032), take=(.62, .78, .9, .97), slip=(.10, .05, .025, .01)),
    strip=dict(pick=(.95, .66, .46, .33), slip=(.08, .045, .025, .012)),
    catch=dict(think=(.75, .5, .34, .24), see=(.35, .28, .23, .19), slip=(.18, .10, .05, .02)),
    bubbles=dict(find=(2.6, 1.8, 1.25, .9), drag=(.55, .45, .36, .3), know=(.82, .90, .96, .99), slip=(.06, .035, .02, .01)))


def spread(rng, middle, wide=.35):
    """A time around `middle`, never short of a third of it: long ones are commoner than short, as people's are."""
    return max(middle / 3, middle * math.exp(rng.gauss(0, wide)))


class Player:
    """`act(board, now)` is called every frame with what the screen shows; it gives the move to make now, or None."""

    def __init__(self, level, seed):
        n = LEVEL_NAMES.index(level)
        self.skill = {key: values[n] for key, values in LEVELS[self.LEVEL].items()}
        self.rng = random.Random(seed)
        self.due, self.plan, self.key = None, [], None

    def wait(self, now, seconds):
        self.due = now + seconds * 1000

    def slips(self):
        return self.rng.random() < self.skill['slip']


class GridPlayer(Player):
    LEVEL = 'word_grid'

    def act(self, b, now):
        if self.plan:
            if now >= self.due:
                self.wait(now, spread(self.rng, self.skill['letter'], .2))
                return self.plan.pop(0)
            return None
        if not b['ready'] or b['tutorial']:
            self.due = self.key = None
            return None
        key = (tuple(b['rows']), b['score'])
        if key != self.key:                             # (a bigger board, or one with nothing lit, takes longer to search)
            self.key = key
            size = sum(map(len, b['rows']))
            self.wait(now, spread(self.rng, self.skill['find'] * (size / 16) ** .7))
            return None
        if now < self.due:
            return None
        words = [w.strip().upper() for w in b['hint'].replace('|', '\n').split('\n') if w.strip()]
        paths = [p for w in words for p in [trace(b['rows'], w, b['lit'])] if p]
        if not paths:
            self.wait(now, .5)
            return None
        path = self.rng.choice(paths)
        if self.slips():
            path = path[:max(2, len(path) - 1)]         # (let go too soon)
            self.key = None
        self.plan = [('over', c) for c in path[1:]] + [('up',)]
        self.wait(now, spread(self.rng, self.skill['letter'], .2))
        return ('down', path[0])


def trace(rows, word, starts):
    width = len(rows[0]) if rows else 0
    letters = ''.join(rows)

    def on(path):
        if len(path) == len(word):
            return path
        x, y = path[-1] % width, path[-1] // width
        for ny in range(max(0, y - 1), min(len(rows), y + 2)):
            for nx in range(max(0, x - 1), min(width, x + 2)):
                cell = ny * width + nx
                if cell not in path and letters[cell] == word[len(path)]:
                    found = on(path + [cell])
                    if found:
                        return found
        return None
    return next((p for c in (starts or range(len(letters))) if letters[c] == word[0] for p in [on([c])] if p), None)


class MemoryPlayer(Player):
    LEVEL = 'memory'

    def act(self, b, now):
        if b['tutorial']:
            return ('press',) if b['phase'] not in ('cue', 'deal') else None
        if b['phase'] == 'deal':
            if self.key != 'deal':
                self.key, self.seen, self.first = 'deal', [], {}
            for cell, letter in enumerate(b['cells']):
                if letter not in '.?' and cell not in self.first:
                    self.first[cell] = now
                    self.seen.append(cell)
            return None
        if not b['ready']:
            self.due = None
            return None
        if self.key == 'deal':                          # what's kept of it: more of a short word, and of a slow deal
            self.key = 'play'
            times = sorted(self.first.values())
            gap = (times[-1] - times[0]) / max(1, len(times) - 1) if len(times) > 1 else 300
            span = self.skill['span'] * min(1.1, .55 + gap / 550)
            sure = 1 / (1 + math.exp((len(self.seen) - span) * 1.4))
            self.kept = [c if self.rng.random() < .55 + .45 * sure else None for c in self.seen]
        if self.due is None:
            self.wait(now, spread(self.rng, self.skill['pick']))
            return None
        if now < self.due or not self.kept:
            return None
        self.wait(now, spread(self.rng, self.skill['pick']))
        cell = self.kept.pop(0)
        hidden = [c for c, show in enumerate(b['cells']) if show == '?']
        if cell in hidden:
            return ('press', cell)
        guesses = [c for c in hidden if c not in self.kept]
        self.wait(now, spread(self.rng, self.skill['pick'] * 1.8))
        return ('press', self.rng.choice(guesses)) if guesses else None


class ReflexPlayer(Player):
    LEVEL = 'reflex'

    def act(self, b, now):
        if b['tutorial']:
            return ('press',)
        up = {c: icon for c, icon in enumerate(b['cells']) if icon}
        right = {c: icon for c, icon in up.items() if icon[0] == 'right'}
        if not b['ready'] or not right:
            self.due = None
            return None
        if self.due is None:
            self.wait(now, spread(self.rng, self.skill['pick'], .25))
            self.sight = dict(right)                    # (it goes for one it saw as it began to choose)
            return None
        if now < self.due:
            if now < self.due - 150:
                self.sight = dict(right)
            return None
        self.due = None
        if self.slips():
            others = [c for c in up if c not in right]
            if others:
                return ('press', self.rng.choice(others))
        still = [c for c in self.sight if c in right]
        if not still:
            return None
        return ('press', max(still, key=lambda c: right[c][1]) if self.rng.random() < self.skill['greed'] else self.rng.choice(still))


class JewelPlayer(Player):
    LEVEL = 'jewels'

    def act(self, b, now):
        if b['phase'] in ('ready', 'score'):
            return ('press',)
        if self.plan:
            if now >= self.due:
                self.wait(now, .12 + .09 * self.plan[0][-1] if self.plan[0][0] == 'to' else .1)
                step = self.plan.pop(0)
                return ('to', *step[1:3]) if step[0] == 'to' else step[:1]
            return None
        if not b['ready']:
            return None
        if self.due is None or self.key != 'look':
            self.key = 'look'
            self.wait(now, spread(self.rng, self.skill['find']))
            return None
        if now < self.due:
            return None
        self.key = None
        rows = [[int(c) if c in '12345' else 0 for c in row] for row in b['rows']]
        moves = [(line, by, row) for line in range(8) for by in (1, 2, 3, -1, -2, -3) for row in (True, False)]
        best = max(self.rng.sample(moves, min(len(moves), self.skill['looks'])), key=lambda m: self.gain(rows, *m))
        line, by, row = best
        start = 0 if by > 0 else 7
        i, j = (line, start) if row else (start, line)
        i2, j2 = (line, start + by) if row else (start + by, line)
        self.plan = [('to', i2 + 1, j2 + 1, abs(by)), ('let_go', 0)]
        self.wait(now, .15)
        return ('grab', i + 1, j + 1)

    @staticmethod
    def gain(rows, line, by, row):
        if any((rows[line][q] if row else rows[q][line]) == 0 for q in range(8)):
            return -1                                   # (going already, or falling)
        after = [r[:] for r in rows]
        if row:
            after[line] = after[line][-by:] + after[line][:-by]
        else:
            column = [after[i][line] for i in range(8)]
            for i, kind in enumerate(column[-by:] + column[:-by]):
                after[i][line] = kind
        return groups(after) - groups(rows)


def groups(rows):
    seen, total = set(), 0
    for i in range(8):
        for j in range(8):
            if (i, j) in seen or rows[i][j] < 1:
                continue
            stack, size = [(i, j)], 0
            seen.add((i, j))
            while stack:
                y, x = stack.pop()
                size += 1
                for a, c in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    if 0 <= a < 8 and 0 <= c < 8 and (a, c) not in seen and rows[a][c] == rows[i][j]:
                        seen.add((a, c))
                        stack.append((a, c))
            total += size if size >= 4 else 0
    return total


class DissPlayer(Player):
    """It watches the record turn and swings the arm for a note it means to take, off by its aim."""
    LEVEL = 'diss_practice'

    def act(self, b, now):
        if b['phase'] in ('ready', 'tutorial', 'ended'):
            return ('press',)
        if not b['ready'] or not b['arm_out']:
            return None
        if self.due is not None:
            if now < self.due:
                return None
            self.due = None
            self.rest = now + 260                       # (the arm is back before the next)
            return ('press',)
        if now < getattr(self, 'rest', 0) or not b['notes']:
            return None
        kinds = [n[0] for n in b['notes']]
        swap = kinds.count('bad') > kinds.count('good')
        aims = self.aims(b)
        want = [t for what, t in aims if what == 'good' or what == 'swap' and swap]
        if self.slips():
            want = [t for _, t in aims]
        if not want:
            self.rest = now + 60
            return None
        if self.rng.random() > self.skill['take']:
            self.rest = now + want[0] + 120             # (let this one by)
            return None
        self.due = now + max(0, want[0] + self.rng.gauss(0, self.skill['aim']) * 1000)
        return None

    @staticmethod
    def aims(b):
        """(what, ms from now to press for its middle) for each note the arm could take within a second."""
        from exp_runtime.x360_diss import REACH_ACROSS, REACH_ALONG, arm_angle, head
        found, last = [], None
        for wait in range(0, 1000, 20):
            what = None
            for ms in range(0, 130, 16):
                (hx, hz), (ux, uz) = head(arm_angle(ms))
                turn = math.radians(b['turning'] * (wait + ms) / 1000)
                for note, x0, z0 in b['notes']:
                    x, z = x0 * math.cos(turn) + z0 * math.sin(turn), -x0 * math.sin(turn) + z0 * math.cos(turn)
                    dx, dz = x - hx, z - hz
                    if abs(dx * ux + dz * uz) < REACH_ALONG and abs(dz * ux - dx * uz) < REACH_ACROSS:
                        what = (note, x0, z0)
                        break
                if what:
                    break
            if what and what == last:
                found[-1][2] = wait
            elif what:
                found.append([what[0], wait, wait])
            last = what
        return [(what, (a + z) / 2) for what, a, z in found if a > 0 or z > 60]


class RingPlayer(Player):
    """New Rules' ring (Rhythm, DJ Fever): OK as a good note comes to the front, off by its aim."""
    LEVEL = 'ring'

    def act(self, b, now):
        if b['screen'] == 'arena_menu':
            return ('press', b['options'].index('no') if 'no' in (b['options'] or ()) else 0)
        if b['screen'] == 'arena_info' or b['said']:
            if now < getattr(self, 'rest', 0):
                return None
            self.rest = now + 700
            return ('press', -5) if b['screen'] == 'arena_frame' else ('press',)
        if not b['ready'] or not b['turning']:
            return None
        if self.due is not None:
            if now < self.due:
                return None
            self.due = None
            return ('press', -5)
        count = len(b['ring'])
        step = 360 / count
        turn = b['angle'] * b['turning'] % step                # degrees since a slot was right at the front
        left = (step - turn) * b['period_ms'] / 360             # ms till the next is
        slot = (-(b['angle'] + 1) // step if b['turning'] > 0 else -((b['angle'] - 1) // step)) % count
        if left > 450 or slot == self.key:
            return None
        self.key = slot
        item = b['ring'][int(slot)]
        bad, good = b['ring'].count('bad'), b['ring'].count('good')
        wanted = item in ('good', 'boost') or item == 'swap' and bad > good
        take = self.rng.random() < self.skill['take'] if wanted else self.slips() and item != ''
        if take:
            self.due = now + max(0, left + self.rng.gauss(0, self.skill['aim']) * 1000)
        return None


class StripPlayer(RingPlayer):
    """New Rules' sequences (Dance Steps, Beat Boxing): each step of the strip, by its number key."""
    LEVEL = 'strip'
    KEYS = '541236'                                     # each place on the ring's key
    HIDDEN, NOTES = 24, (15, 17, 19, 20)                # the strip's "?", and the pictures it may stand for

    def act(self, b, now):
        if b['screen'] != 'arena_frame' or b['said']:
            return super().act(b, now)
        if not b['ready'] or not b['strip']:
            self.key = None
            return None
        key = tuple(b['strip'])
        if key != self.key:
            first = self.key is None or len(key) > len(self.key)        # (a new strip takes a look first)
            self.key, self.tried = key, set()
            self.wait(now, spread(self.rng, self.skill['pick'] * (1.5 if first else 1), .25))
            return None
        if now < self.due:
            return None
        self.wait(now, spread(self.rng, self.skill['pick'] * 1.4, .25))
        ring = b['raw_ring']
        if key[0] == self.HIDDEN:                       # (a guess at one of the notes it hasn't tried yet)
            kinds = [k for k in dict.fromkeys(ring) if k in self.NOTES and k not in self.tried]
            guess = self.rng.choice(kinds or [k for k in ring if k >= 0] or [ring[0]])
            self.tried.add(guess)
            places = [ring.index(guess)]
        else:
            places = [i for i, item in enumerate(ring) if item == key[0]]
        place = self.rng.randrange(len(ring)) if self.slips() or not places else places[0]
        return ('press', 48 + int(self.KEYS[place]))


class CatchPlayer(Player):
    """The BREW catch: now and then it looks where things are going, and turns back if that's better."""
    LEVEL = 'catch'

    def act(self, b, now):
        self.past = [p for p in getattr(self, 'past', []) if now - p[0] <= 700] + [(now, b)]
        if self.due is None:
            self.wait(now, spread(self.rng, self.skill['think']))
            return None
        if now < self.due or not b['ready']:
            return None
        self.wait(now, spread(self.rng, self.skill['think']))
        old = [p for p in self.past if now - p[0] >= self.skill['see'] * 1000]
        if len(old) < 5:
            return None
        (t0, then), (t1, seen) = old[-5], old[-1]
        stay, turn = self.score(then, seen, t1 - t0, now - t1, False), self.score(then, seen, t1 - t0, now - t1, True)
        if self.slips():
            return ('press',) if self.rng.random() < .5 else None
        return ('press',) if turn > stay + .3 else None

    def score(self, then, seen, gap, late, turned):
        """What it would run into over the next 0.9 s, going on or turning now."""
        items = []
        for what, x, y, w, h in seen['items']:
            old = min((i for i in then['items'] if i[0] == what), key=lambda i: abs(i[1] - x) + abs(i[2] - y), default=None)
            if old is not None and abs(old[1] - x) + abs(old[2] - y) < 90:
                items.append((what, x, y, (x - old[1]) / gap, (y - old[2]) / gap, w, h))
        path = self.path(then['runner'], seen['runner'], seen['way'], late, turned)
        got, total = set(), 0.0
        for ms, (rx, ry) in path:
            for n, (what, x, y, vx, vy, w, h) in enumerate(items):
                ix, iy = x + vx * (late + ms), y + vy * (late + ms)
                if n not in got and rx < ix + w and ix < rx + seen['runner'][2] and ry < iy + h and iy < ry + seen['runner'][3]:
                    got.add(n)
                    total += (1 if what == 'good' else -1.2) * (1 - ms / 2500)
        return total

    @staticmethod
    def path(old, runner, way, late, turned):
        x, y, w, h = runner
        out = []
        if way == 'round':                              # a lap takes 2 s
            cx, cy = 114 - w / 2, 140 - h / 2
            rx, ry = max(1, cx), max(1, cy)
            angle = math.atan2((y - cy) / ry, (x - cx) / rx)
            before = math.atan2((old[1] - cy) / ry, (old[0] - cx) / rx)
            sign = 1 if math.sin(angle - before) >= 0 else -1
            angle += sign * math.pi * late / 1000
            sign = -sign if turned else sign
            for ms in range(0, 900, 60):
                a = angle + sign * math.pi * ms / 1000
                out.append((ms, (cx + rx * math.cos(a), cy + ry * math.sin(a))))
            return out
        across = way == 'across'
        length, size, at, was = (228, w, x, old[0]) if across else (280, h, y, old[1])
        speed = length * .0005 * (1 if at >= was else -1)

        def on(at, speed, ms):
            for _ in range(ms // 20):
                at += speed * 20
                if at + size >= length or at <= 0:
                    speed = -speed
                    at = min(max(at, 1), length - size - 1)
            return at, speed
        at, speed = on(at, speed, int(late))
        speed = -speed if turned else speed
        for ms in range(0, 900, 60):
            place, _ = on(at, speed, ms)
            out.append((ms, (place, y) if across else (x, place)))
        return out


class BubblePlayer(Player):
    """Thought Bubbles: reads one, knows its word or waits for its colour, and drags it over."""
    LEVEL = 'bubbles'

    def __init__(self, level, seed):
        super().__init__(level, seed)
        from exp_runtime.arcade_words import SYNONYMS
        self.means, self.unknown, self.known = {}, set(), set()
        for word, others in SYNONYMS:
            for other in others:
                self.means.setdefault(other.lower(), set()).add(word.lower())

    def act(self, b, now):
        if b['phase'] in ('ask', 'ready', 'slide', 'goals'):
            return ('press',)
        if not b['ready']:
            return None
        if self.plan:
            if now < self.due:
                return None
            bubble, corner = self.plan.pop()
            self.due = None
            return ('drop', bubble, corner) if any(x['id'] == bubble for x in b['bubbles']) else None
        if self.due is None:
            self.wait(now, spread(self.rng, self.skill['find']))
            return None
        if now < self.due:
            return None
        for bubble in b['bubbles']:
            word = bubble['word'].lower()
            if word not in self.known | self.unknown:
                (self.known if self.rng.random() < self.skill['know'] else self.unknown).add(word)
            fits = [t for t in b['targets'] if t['open'] and (word in self.known and t['word'].lower() in self.means.get(word, ())
                                                              or bubble['colour'] >= 0 and t['colour'] == bubble['colour'])]
            if fits:
                target = self.rng.choice([t for t in b['targets'] if t['open']]) if self.slips() else fits[0]
                self.plan = [(bubble['id'], target['corner'])]
                self.wait(now, spread(self.rng, self.skill['drag'], .2))
                return None
        self.wait(now, .2)
        return None


PLAYERS = dict(word_grid=GridPlayer, memory=MemoryPlayer, reflex=ReflexPlayer, jewels=JewelPlayer, diss_practice=DissPlayer,
               rhythm=RingPlayer, dj_fever=RingPlayer, dance_steps=StripPlayer, beat_boxing=StripPlayer, catch=CatchPlayer,
               bubbles=BubblePlayer)


def deal(session, seed):
    """The game's own random numbers from `seed` (they come from the machine's clock otherwise), so a run can be had again."""
    from exp_runtime.randomness import NativeRandom, Random48
    session.engine.random, session.engine.random48 = NativeRandom(seed * 7919 & 0xffffffff), Random48(seed * 104729)


class Direct:
    """The game in a session of its own, with no window."""

    def __init__(self, library, key, seed):
        from exp_runtime import arcade
        self.run = arcade.ArcadeRun.begin(arcade.GAMES[key], None, seed)
        self.session = arcade.ArcadeSession(library, self.run)
        self.session.shs11_seen_this_run = {'memory', 'reflex'}
        deal(self.session, seed)
        self.session.advance()

    def board(self):
        from exp_runtime.minigame_board import board
        seen = board(self.session)
        action = self.session.pending
        return seen or dict(kind=action.name if action is not None else None)

    def move(self, *move):
        from exp_runtime.minigame_board import move as make
        make(self.session, *move)

    def step(self, ms):
        self.session.tick(ms)

    def standing(self):
        return dict(round=self.run.round, total=self.run.total, last=self.run.last, played=self.run.played, over=self.run.over)


class Channel:
    """The app itself, over its test channel, its clock held between moves."""

    def __init__(self, port, key):
        import socket
        self.file = socket.create_connection(('127.0.0.1', port), 60).makefile('rw', encoding='utf-8', newline='\n')
        self.ask(f'endless {key} new')
        self.ask('hold on')
        self.seen = self.ask('board')

    def ask(self, line):
        self.file.write(line + '\n')
        self.file.flush()
        reply = json.loads(self.file.readline())
        if not reply.get('ok', True):
            raise SystemExit(f'{line}: {reply}')
        return reply

    def board(self):
        return self.seen['board'] or dict(kind=self.seen['pending'])

    def move(self, *move):
        self.seen = self.ask('move ' + ' '.join(map(str, move)))

    def step(self, ms):
        self.seen = self.ask(f'step {ms}')

    def standing(self):
        return self.seen['run']


PLAYED = ('word_grid', 'shs11_memory', 'shs11_reflex', 'x360_puzzle', 'x360_diss', 'brew_catch', 'hss_bubbles', 'nr_arena')


def play(game, key, level, seed, rounds=30):
    """Whole rounds till the run ends or `rounds` are done: [(round, score, seconds)...]."""
    out, now, began, player = [], 0, 0, None
    idle = 0
    while True:
        standing = game.standing()
        if standing['played'] > len(out):
            out.append((standing['played'], standing['last'], round((now - began) / 1000)))
            player = None
            if len(out) >= rounds:
                return out
        seen = game.board()
        if seen['kind'] == 'choice':                    # (Run Over: Play Again or Done)
            return out
        if seen['kind'] not in PLAYED:                  # (a page, or a screen on its way in or out)
            if seen['kind'] == 'message_panel':
                game.move('press')
            game.step(FRAME_MS)
            now += FRAME_MS
            if player is None:
                began = now
            idle += 1
            if idle > 2000:
                raise SystemExit(f'stuck at {seen}')
            continue
        idle = 0
        if player is None:
            player = PLAYERS[key](level, seed * 1009 + len(out))
        move = player.act(seen, now)
        if move is not None:
            try:
                game.move(*move)
            except ValueError:
                pass                                    # (it went as the hand got there)
        game.step(FRAME_MS)
        now += FRAME_MS


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('library')
    parser.add_argument('game', choices=PLAYERS)
    parser.add_argument('level', choices=LEVEL_NAMES)
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--rounds', default='')
    parser.add_argument('--port', type=int)
    parser.add_argument('--seed', type=int, default=1000)
    args = parser.parse_args()
    from exp_runtime import arcade
    if args.port:
        for n in range(args.runs):
            print(json.dumps(dict(game=args.game, level=args.level, run=play(Channel(args.port, args.game), args.game, args.level,
                                                                             args.seed + n))), flush=True)
        return
    from exp_runtime.content import ContentLibrary
    library = ContentLibrary(Path(args.library))
    for n in range(args.runs):
        if not args.rounds:
            run = play(Direct(library, args.game, args.seed + n), args.game, args.level, args.seed + n)
            print(json.dumps(dict(game=args.game, level=args.level, run=run)), flush=True)
            continue
        for number in (int(r) for r in args.rounds.split(',')):
            game = arcade.GAMES[args.game]
            game.reached = lambda *a: True
            one = Direct.__new__(Direct)
            one.run = arcade.ArcadeRun(game, None, seed=args.seed + n, round=number, dealt=7 * number)
            real, game.target = game.target, (lambda r: 30000) if args.game == 'catch' else game.target
            try:
                one.session = arcade.ArcadeSession(library, one.run)
                one.session.shs11_seen_this_run = {'memory', 'reflex'}
                deal(one.session, args.seed + n * 7 + number)
                one.session.advance()
                (_, score, seconds), = play(one, args.game, args.level, args.seed * 31 + n * 7 + number, 1)
            finally:
                game.target = real
            print(json.dumps(dict(game=args.game, level=args.level, round=number, score=score, seconds=seconds,
                                  target=game.target(number))), flush=True)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'packages'
    parts = ('engine', 'formats', 'shs', 'player', 'cod')
    sys.path[:0] = [str(root / part / 'src') for part in parts]
    import exp_runtime
    exp_runtime.__path__ = [str(root / part / 'src' / 'exp_runtime') for part in parts]
    main()
