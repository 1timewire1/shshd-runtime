"""shshd-runtime: High School Story's vocabulary bubble game, Extra Credit's rounds (reference/Other Games/docs/
HSS_BUBBLE_DECOMPILE.md, from libHSS.so's HSS::Flow::BubbleGameState; owner, 2026-12-05: a faithful port, fitted to the
portrait screen).

Thought bubbles holding words are launched in waves from a round's spawn points toward its target points; two targets in
the top corners (a third, lower right, in a Boss round once the score reaches its `additional_target_score`) each show a
headword. A bubble dropped on (or drifting into) the target its word is a synonym of scores 5; a touched one dropped on the
wrong target costs 6 s, clears the screen and holds the next wave 1 s. A target takes `target_max_matches` matches, then
closes (its pack's bubbles still on screen are drawn into it, unscored) and reopens with the next pack and colour. A bubble
left alone expires after `bubble_expiration_time`, shaking and turning its answer's colour from `bubble_warning_time` on.

The physics is HSS's Box2D world, cut down to what its bodies do: no gravity, fixed-rotation boxes that never touch one
another, static walls just outside the screen's edges (restitution 0.8, the bubbles' friction 0.3 against the walls' 0.2)
and the targets as sensors, a contact beginning on first overlap while the bubble is awake. A held bubble is asleep, so it
matches only once it's let go (the drag's SetTransform doesn't wake it), and a still one falls asleep after 0.5 s. Forces
act for one step. The world steps at a fixed 60 Hz, as on HSS's devices, so the force a spawn or a throw gives a bubble is
what it was there.

Portrait fit (owner): the world is the portrait screen (FRAME_W x FRAME_H points, a point 0.1 m, origin at its centre, y
up) at HSS's device scale 1, so bubbles and targets keep their sizes and the spawn and target points their places on the
screen; the targets sit in its corners.

Everything here is the state a save keeps; how it's drawn is the player's (desktop_hss_bubbles.py).
"""
from dataclasses import dataclass, field
import math

from .hss_services import HSS_BUBBLES  # noqa: F401

FRAME_W, FRAME_H = 384, 512             # the portrait screen, in points (the HD frame's units)
PTM = 10.0                              # points a metre (HSS's PTM_RATIO)
STEPS_A_SECOND = 60
STEP = 1.0 / STEPS_A_SECOND
BUBBLE_W, BUBBLE_H = 85, 48             # bubble_game_bubble.ccb's root: its body's box
HIT_W, HIT_H = 88, 48                   # its CCEllipseGestureNode
TARGET_W, TARGET_H = 128, 62            # bubble_game_target.ccb's root
TARGET_BOX_W, TARGET_BOX_H = 112, 44    # its physicsBoxNode, centred on the target
WALL_GAP = 0.1                          # a wall's inner face this far (m) outside the screen's edge
WALL_FRICTION = 0.2                     # Box2D's default, the walls' own
VELOCITY_THRESHOLD = 1.0                # b2_velocityThreshold: slower than this, a bounce doesn't bounce
MAX_TRANSLATION = 2.0                   # b2_maxTranslation, a step
SLEEP_SPEED = 0.01                      # b2_linearSleepTolerance
TIME_TO_SLEEP = 0.5                     # b2_timeToSleep
CORNERS = ((-1, 1), (1, 1), (1, -1))    # upper left, upper right, lower right (the lower left is the player's)
OPEN_TIME, OPEN_PER_MATCH = 0.75, 0.25  # runOpenAnimation's delay + 0.75 + 0.25 a match
CLOSE_DELAY, CLOSE_TIME = 0.5, 1.0      # closeTarget(t, 0.5) returns 0.5 + 1.0
MATCH_TIME = 0.5                        # runMatchAnimation
POP_TIME, FADE_TIME = 0.8, 1.0          # runExplosionAnimation; fizzle and the pull into a closing target
INTRO_TIME = 3.0                        # 3, 2, 1, GO: 0.75 s each
TIME_UP_TIME = 1.25                     # "Time's up!": 0.75 s in, 0.5 s held
PENALTY_TIME = 1.0                      # runPenaltyAnimation: 0.5 + 0.25 + 0.25
SLIDES = 5                              # the tutorial's slides (the sixth is passed over, as HSS's handler does)

# Phases: the tutorial's question, its slides, "Are you ready to play?", the round's goals, 3-2-1-GO, play, time's up, over.
ASK, SLIDE, READY, GOALS, INTRO, PLAY, TIME_UP, OVER = ('ask', 'slide', 'ready', 'goals', 'intro', 'play', 'time_up',
                                                        'over')
PHASES = (ASK, SLIDE, READY, GOALS, INTRO, PLAY, TIME_UP, OVER)
# The effects the player draws for a while (`time` s), each a dict with `kind` and `left`: a match's pop, a fizzle (a bad
# match, an expiry, the screen cleared), a bubble drawn into its closing target, a target's pip going, a target closing,
# and the clock's penalty.
POP, FIZZLE, PULL, PIP, CLOSE, PENALTY = 'pop', 'fizzle', 'pull', 'pip', 'close', 'penalty'
GOOD_SOUND, BAD_SOUND = 'good', 'bad'   # good_1.ogg, bad_2.ogg

TEXT = dict(
    tutorial='Tutorial',
    ask='Welcome to the Extra Credits Minigame! Would you like to learn how to play?',
    ask_yes='Yes, please!', ask_no='Just throw me in!',
    ready='Are you ready to play?',
    goals='Goals',
    slides=("Ok! Here's how you play...",
            'Thought bubbles will appear with words in them. You need to match them to the targets in the corners that '
            'best fit the definition!',
            'Hold your finger down on a bubble to select it...',
            'Then drag it to the target that matches it!',
            "If you don't know the word, just wait! The color will change to match the right target."),
    next='NEXT',
    demo=('FURIOUS', 'JOYOUS', 'ANGRY'),        # the tutorial's two targets and its bubble
    time_up="Time's up!")
COLOURS = ((0, 255, 255), (228, 0, 255), (255, 216, 0), (153, 255, 0))     # bubble_game_config.target_colors
BAD_TINT = (166, 166, 166)
STROKE = (59, 147, 208)
TIMER_COLOUR, TIMER_WARNING_COLOUR = (255, 255, 255), (165, 26, 15)
BACKGROUNDS = 3                         # bubble_minigame_01-03

# A round's numbers, as the story gives them (HSS's minigame_config's names), and what each must be.
NUMBERS = dict(num_targets=int, duration=int, points_per_bubble=int, target_max_matches=int, bad_match_penalty_time=int,
               bubble_expiration_time=float, bubble_warning_time=float, wave_duration_initial=float,
               wave_duration_multiplier=float, wave_duration_min=float, wave_burst_size_initial=float,
               wave_burst_size_multiplier=float, wave_burst_size_max=int, wave_burst_delay=float, timer_warning_time=int)
OPTIONAL = dict(bad_match_spawn_delay=float, additional_target_score=int, additional_wave_burst_size=int)


def unit(random):
    """DKMath::randNormal(): dkrand() / 0xffffffff, uniform on [0, 1] (despite its name)."""
    return random.below(1_000_001) / 1_000_000


def check_round(spec):
    """A round as the story gives it (the translator's hss_bubble_round): raises ValueError if it can't be played."""
    if not isinstance(spec, dict):
        raise ValueError('A bubble round is a table')
    for key, kind in NUMBERS.items():
        value = spec.get(key)
        if type(value) not in ((int,) if kind is int else (int, float)) or value < 0:
            raise ValueError(f'A bubble round needs {key}')
    for key, kind in OPTIONAL.items():
        value = spec.get(key)
        if value is not None and (type(value) not in ((int,) if kind is int else (int, float)) or value < 0):
            raise ValueError(f"A bubble round's {key} is a number")
    if not 1 <= spec['num_targets'] <= len(CORNERS) or spec['duration'] < 1 or not 1 <= spec['target_max_matches'] <= 4:
        raise ValueError("A bubble round's targets, time or matches are out of range")
    if spec['wave_duration_min'] <= 0 or spec['wave_burst_delay'] < 0:
        raise ValueError("A bubble round's waves need a length")
    packs = spec.get('word_packs')
    if (not isinstance(packs, list) or len(packs) < spec['num_targets'] + (spec.get('additional_target_score') is not None)
            or any(not isinstance(p, dict) or not isinstance(p.get('word'), str) or not isinstance(p.get('synonyms'), list)
                   or not p['synonyms'] or any(not isinstance(w, str) or not w for w in p['synonyms']) for p in packs)):
        raise ValueError("A bubble round needs a word pack for each target, each with its synonyms")
    spawns = spec.get('spawn_configs')
    if not isinstance(spawns, list) or not spawns:
        raise ValueError('A bubble round needs somewhere to launch bubbles from')
    for c in spawns:
        if (not isinstance(c, dict) or not c.get('spawn_points') or not c.get('target_points')
                or any(not _point(p) for p in c['spawn_points'] + c['target_points'])
                or type(c.get('force_min')) not in (int, float) or type(c.get('force_max')) not in (int, float)
                or type(c.get('probability', 0)) not in (int, float)
                or (c.get('target_variance') is not None and not _point(c['target_variance']))):
            raise ValueError("A bubble round's launch is malformed")
    stars = spec.get('stars')
    if (not isinstance(stars, list) or len(stars) != 3 or any(type(s) is not int or s < 0 for s in stars)
            or type(spec.get('max_score')) is not int):
        raise ValueError('A bubble round needs its three star scores and its most')


def _point(p):
    return isinstance(p, dict) and all(type(p.get(k, 0)) in (int, float) for k in ('x', 'y'))


@dataclass
class BubbleGame:
    spec: dict                          # the round (check_round)
    high_score: int = 0                 # the player's best so far, marked on the score bar
    tutorial: bool = False              # HSS's EducationData.seen_tutorial not yet set
    phase: str = GOALS
    slide: int = 0                      # the tutorial's slide shown (1-SLIDES)
    phase_time: float = 0.0             # seconds in this phase
    background: int = 0                 # bubble_minigame_01-03
    started: bool = False               # the story's game was opened by the player (runtime's minigame_started)
    clock_ms: int = 0                   # ms ticked in all
    steps: int = 0                      # 60 Hz steps taken
    elapsed: float = 0.0                # the round's clock (0xa8)
    wave_timer: float = 0.0
    burst_timer: float = 0.0
    burst_left: int = 0
    wave_duration: float = 0.0
    burst_size: float = 0.0
    boss_added: bool = False
    hold_after_bad: bool = False
    words: list[str] = field(default_factory=list)          # wordSet, sorted (a std::set)
    packs_left: list[int] = field(default_factory=list)     # availablePacks, sorted
    colours: list[int] = field(default_factory=list)        # the colour FIFO
    targets: list[dict] = field(default_factory=list)       # corner, pack (-1 closed), matches, timer, colour, opened
    bubbles: list[dict] = field(default_factory=list)       # the live ones, oldest first
    effects: list[dict] = field(default_factory=list)
    next_id: int = 1
    score: int = 0
    sounds: list[str] = field(default_factory=list)         # to play, taken by the runtime
    quit: bool = False                  # left by the back arrow

    KIND = 'hss_bubbles'

    # -- the world's size, in metres ------------------------------------------------------------------------------------
    W = FRAME_W / PTM
    H = FRAME_H / PTM
    HALF_W, HALF_H = BUBBLE_W / PTM / 2, BUBBLE_H / PTM / 2
    MASS = (BUBBLE_W / PTM) * (BUBBLE_H / PTM) * 1.0        # bubble_density 1
    RESTITUTION, FRICTION = 0.8, math.sqrt(0.3 * WALL_FRICTION)

    @classmethod
    def opened(cls, spec, random, *, high_score=0, tutorial=False):
        check_round(spec)
        game = cls(spec=spec, high_score=high_score, tutorial=tutorial, phase=ASK if tutorial else GOALS,
                   background=random.below(BACKGROUNDS), colours=list(range(len(COLOURS))))
        game.wave_duration = float(spec['wave_duration_initial'])
        game.burst_size = float(spec['wave_burst_size_initial'])
        game.targets = [game._target(i) for i in range(spec['num_targets'])]
        return game

    @staticmethod
    def _target(corner):
        return dict(corner=corner, pack=-1, matches=0, timer=0.0, colour=-1, opened=0.0, delay=0.0, shown=False)

    # -- what the player draws ------------------------------------------------------------------------------------------
    @property
    def over(self):
        return self.phase == OVER

    @property
    def result(self):
        return self.score

    @property
    def stars(self):
        """EducationLogic::getNumStarsAchieved."""
        return sum(self.score >= s for s in self.spec['stars'])

    @property
    def time_shown(self):
        return max(0, self.spec['duration'] - int(self.elapsed))

    @property
    def time_warning(self):
        return self.time_shown <= self.spec['timer_warning_time']

    def target_place(self, corner):
        """A target's centre, in points from the screen's centre (y up): flush in its corner."""
        sx, sy = CORNERS[corner]
        return sx * (FRAME_W - TARGET_W) / 2, sy * (FRAME_H - TARGET_H) / 2

    def pack_of(self, target):
        return self.spec['word_packs'][target['pack']] if target['pack'] >= 0 else None

    def target_open(self, target):
        """How far (s) into its open animation a target is, or None before it starts (closed, or closing)."""
        if target['pack'] < 0:
            return None
        since = target['opened'] - target['timer'] - target['delay']
        return since if since >= 0 else None

    def bubble_at(self, x, y):
        """The bubble a touch at (x, y) points takes: the newest whose ellipse holds it (newer bubbles get touches first)."""
        for bubble in reversed(self.bubbles):
            if bubble.get('gone'):
                continue
            dx, dy = (x - bubble['x'] * PTM) / (HIT_W / 2), (y - bubble['y'] * PTM) / (HIT_H / 2)
            if dx * dx + dy * dy <= 1:
                return bubble['id']
        return None

    # -- the player's moves -----------------------------------------------------------------------------------------------
    def answer(self, yes):
        """The tutorial's questions: "Would you like to learn how to play?" and "Are you ready to play?"."""
        if self.phase == ASK:
            if yes:
                self._phase(SLIDE)
                self.slide = 1
            else:
                self._seen()
        elif self.phase == READY:
            if yes:
                self._seen()
            else:
                self._phase(SLIDE)
                self.slide = 1
        else:
            raise ValueError('There is no question to answer')

    def tap(self):
        """A tap on a tutorial slide or the goals: the next."""
        if self.phase == SLIDE:
            if self.slide < SLIDES:
                self.slide += 1
            else:
                self.slide = 0
                self._phase(READY)
        elif self.phase == GOALS:
            self._phase(INTRO)
        else:
            raise ValueError('Nothing is waiting for a tap')

    def leave(self):
        """The back arrow (phase 14 from anywhere it's shown): the round ends with the score so far."""
        if self.phase not in (INTRO, PLAY, TIME_UP):
            raise ValueError('The round has no way out now')
        self.quit = True
        self._phase(OVER)

    def _bubble(self, bubble_id):
        for bubble in self.bubbles:
            if bubble['id'] == bubble_id and not bubble.get('gone'):
                return bubble
        return None

    def grab(self, bubble_id):
        """A touch comes down on a bubble (its tap recogniser's began): it stops, asleep, and is marked touched."""
        bubble = self._bubble(bubble_id) if self.phase == PLAY else None
        if bubble is None:
            return False
        bubble.update(vx=0.0, vy=0.0, fx=0.0, fy=0.0, awake=False, held=True, touched=True, still=0.0)
        return True

    def drag(self, bubble_id, dx, dy):
        """The pan's translation (points, y up) since the last: the bubble moves with it, kept on the screen."""
        bubble = self._bubble(bubble_id) if self.phase == PLAY else None
        if bubble is None or not bubble['held']:
            return False
        reach_x, reach_y = (self.W - BUBBLE_W / PTM) / 2, (self.H - BUBBLE_H / PTM) / 2
        bubble['x'] = min(reach_x, max(-reach_x, bubble['x'] + dx / PTM))
        bubble['y'] = min(reach_y, max(-reach_y, bubble['y'] + dy / PTM))
        return True

    def release(self, bubble_id, vx=None, vy=None):
        """The touch lifts: the bubble wakes, thrown by the pan's velocity (points a second, y up) if it was panned."""
        bubble = self._bubble(bubble_id)
        if bubble is None or not bubble['held']:
            return False
        bubble.update(held=False, awake=True, still=0.0)
        if vx is not None and self.phase == PLAY:
            multiplier = 500.0 / PTM                        # velocity_force_multiplier, the deviceScale 1
            bubble['fx'] += vx * multiplier
            bubble['fy'] += vy * multiplier
        return True

    # -- time ----------------------------------------------------------------------------------------------------------------
    def tick(self, elapsed_ms, random):
        """Run `elapsed_ms` on, in 60 Hz steps; returns whether the round is over."""
        if elapsed_ms < 0:
            raise ValueError('Time runs forward')
        self.clock_ms += elapsed_ms
        self._rng = random              # (the engine's stream, for this tick: not kept, so not a field)
        while self.steps < self.clock_ms * STEPS_A_SECOND // 1000 and not self.over:
            self.steps += 1
            self._step(random)
        return self.over

    def _phase(self, phase):
        self.phase, self.phase_time = phase, 0.0
        if phase == PLAY:
            for target in self.targets:
                self._open(target, 0.0)

    def _seen(self):
        self.tutorial = False
        self._phase(GOALS)

    def _step(self, random):
        self.phase_time += STEP
        self._age_effects()
        if self.phase == INTRO and self.phase_time >= INTRO_TIME - 1e-9:
            self._phase(PLAY)
        elif self.phase == TIME_UP and self.phase_time >= TIME_UP_TIME - 1e-9:
            self._phase(OVER)
        elif self.phase == PLAY:
            self._update(STEP, random)

    def _age_effects(self):
        for effect in self.effects:
            effect['left'] -= STEP
        self.effects = [e for e in self.effects if e['left'] > 1e-9]
        for bubble in self.bubbles:
            bubble['shown'] = bubble.get('shown', 0.0) + STEP       # (for its pop-in)

    def _update(self, dt, random):
        """BubbleGameState::update(dt)."""
        spec = self.spec
        self.elapsed += dt
        self.wave_timer += dt
        self.burst_timer += dt
        if self.elapsed > spec['duration']:
            self._phase(TIME_UP)            # (the rest of this frame still runs, as it did there)
        active = False
        for target in self.targets:
            if target['timer'] > 0:
                target['timer'] -= dt
                if target['timer'] <= 0:
                    self._add_words(self.pack_of(target)['synonyms'])
                else:
                    self._untouch(target['corner'])
            if target['timer'] <= 0 and target['pack'] >= 0:
                active = True
        self._world_step(dt)
        boss = spec.get('additional_target_score')
        if not self.boss_added and boss is not None and self.score >= boss and len(self.targets) < len(CORNERS):
            target = self._target(len(self.targets))
            self.targets.append(target)
            self._open(target, 0.0)
            self.boss_added = True
        if active and (self.wave_timer >= self.wave_duration - 1e-9 or (not self._live() and not self.hold_after_bad)):
            self.wave_timer = 0.0
            self.wave_duration = max(self.wave_duration * spec['wave_duration_multiplier'], spec['wave_duration_min'])
            self.burst_timer = spec['wave_burst_delay']
            self.burst_left = int(math.floor(self.burst_size + 0.5))           # (roundf)
            self.burst_size = min(self.burst_size * spec['wave_burst_size_multiplier'], float(spec['wave_burst_size_max']))
            if self.boss_added and spec.get('additional_wave_burst_size') is not None:
                self.burst_left += spec['additional_wave_burst_size']
            self.hold_after_bad = False
        if spec['wave_burst_delay'] <= self.burst_timer + 1e-9 and self.burst_left and self.words:
            self.burst_timer = 0.0
            self.burst_left -= 1
            self._spawn(random)
        for bubble in self._live():
            bubble['age'] += dt
            if bubble['age'] >= spec['bubble_expiration_time'] - 1e-9:
                self._fizzle(bubble)
                self._recycle()
            elif bubble['age'] >= spec['bubble_warning_time'] - 1e-9 and not bubble['warned']:
                bubble['warned'] = True
                answer = self._answer(bubble['word'])
                bubble['hint'] = answer['colour'] if answer is not None else -1
        self.bubbles = [b for b in self.bubbles if not b.get('gone')]

    def _live(self):
        return [b for b in self.bubbles if not b.get('gone')]

    def _add_words(self, words):
        self.words = sorted(set(self.words) | set(words))

    def _untouch(self, corner):
        """A target turned inactive: its contacts go (Box2D destroys an inactive body's contacts)."""
        for bubble in self.bubbles:
            if corner in bubble['touching']:
                bubble['touching'].remove(corner)

    def _answer(self, word):
        """The open target whose pack holds `word` (the first, should two)."""
        for target in self.targets:
            pack = self.pack_of(target)
            if pack is not None and word in pack['synonyms']:
                return target
        return None

    # -- targets -------------------------------------------------------------------------------------------------------------
    def _open(self, target, delay):
        """BubbleGameState::openTarget(t, delay)."""
        if not self.packs_left:
            showing = {t['pack'] for t in self.targets if t['pack'] >= 0}
            self.packs_left = [i for i in range(len(self.spec['word_packs'])) if i not in showing]
        index = self.packs_left.pop(self._rng.below(len(self.packs_left)))
        target.update(pack=index, matches=self.spec['target_max_matches'], colour=self.colours.pop(0), delay=delay,
                      shown=True)
        target['timer'] = target['opened'] = delay + OPEN_TIME + OPEN_PER_MATCH * self.spec['target_max_matches']
        self._untouch(target['corner'])

    def _close(self, target, delay):
        """BubbleGameState::closeTarget(t, delay); returns when it has closed."""
        pack = self.pack_of(target)
        x, y = self.target_place(target['corner'])
        for bubble in self._live():
            if bubble['word'] in pack['synonyms']:
                self._gone(bubble, PULL, FADE_TIME, to=[x, y], colour=target['colour'])
        self.words = [w for w in self.words if w not in pack['synonyms']]
        self.colours.append(target['colour'])
        target['pack'] = -1
        self.effects.append(dict(kind=CLOSE, corner=target['corner'], left=delay + CLOSE_TIME, delay=delay,
                                 colour=target['colour'], word=pack['word']))
        self._untouch(target['corner'])
        return delay + CLOSE_TIME

    def _recycle(self):
        """recycleTargetsIfNecessary(): an open pack whose words have all been dealt deals them again, but those on screen."""
        on_screen = {b['word'] for b in self._live()}
        for target in self.targets:
            pack = self.pack_of(target)
            if pack is None or target['timer'] > 0:
                continue
            if not any(w in self.words for w in pack['synonyms']):
                self._add_words([w for w in pack['synonyms'] if w not in on_screen])

    # -- bubbles -------------------------------------------------------------------------------------------------------------
    def _spawn(self, random):
        """spawnBubble(), inlined in update."""
        spec = self.spec
        word = self.words.pop(random.below(len(self.words)))
        r = unit(random)
        chosen = spec['spawn_configs'][0]
        for config in spec['spawn_configs']:
            if config.get('probability', 0) > r:
                chosen = config
                break
            r -= config.get('probability', 0)
        start = chosen['spawn_points'][random.below(len(chosen['spawn_points']))]
        px, py = (start.get('x', 0) - 0.5) * self.W, (start.get('y', 0) - 0.5) * self.H
        aim = chosen['target_points'][random.below(len(chosen['target_points']))]
        variance = chosen.get('target_variance') or {}
        tx = aim.get('x', 0) + variance.get('x', 0) * (2 * unit(random) - 1)
        ty = aim.get('y', 0) + variance.get('y', 0) * (2 * unit(random) - 1)
        tx = -0.5 if tx < 0 else 0.5 if tx > 1 else tx - 0.5
        ty = -0.5 if ty < 0 else 0.5 if ty > 1 else ty - 0.5
        dx, dy = tx * self.W - px, ty * self.H - py
        distance = math.hypot(dx, dy)
        if distance >= 1.1920929e-07:
            dx, dy = dx / distance, dy / distance
        force = (chosen['force_min'] + unit(random) * (chosen['force_max'] - chosen['force_min'])) * (
            distance / math.hypot(self.W, self.H))
        self.bubbles.append(dict(id=self.next_id, word=word, x=px, y=py, vx=0.0, vy=0.0, fx=force * dx, fy=force * dy,
                                 age=0.0, warned=False, hint=-1, touched=False, held=False, awake=True, still=0.0,
                                 touching=[], shown=0.0))
        self.next_id += 1

    def _gone(self, bubble, kind, time, **extra):
        bubble['gone'] = True
        self.effects.append(dict(kind=kind, left=time, word=bubble['word'], x=bubble['x'] * PTM, y=bubble['y'] * PTM,
                                 hint=bubble['hint'], **extra))

    def _fizzle(self, bubble):
        """FUN_003b9748: shrinks away greyed and shaking, over 1 s."""
        self._gone(bubble, FIZZLE, FADE_TIME)

    def _world_step(self, dt):
        """b2World::Step: contacts first (from where the bodies are), then the awake bodies move."""
        self._contacts()
        half_w, half_h = self.HALF_W, self.HALF_H
        wall_x, wall_y = self.W / 2 + WALL_GAP, self.H / 2 + WALL_GAP
        for bubble in self._live():
            if not bubble['awake'] or bubble['held']:
                bubble['fx'] = bubble['fy'] = 0.0
                continue
            vx = bubble['vx'] + dt * bubble['fx'] / self.MASS
            vy = bubble['vy'] + dt * bubble['fy'] / self.MASS
            bubble['fx'] = bubble['fy'] = 0.0
            for axis, half, wall in (('x', half_w, wall_x), ('y', half_h, wall_y)):
                v = vx if axis == 'x' else vy
                at = bubble[axis]
                if (at + half >= wall and v > 0) or (at - half <= -wall and v < 0):
                    normal = abs(v)
                    bounced = self.RESTITUTION * normal if normal > VELOCITY_THRESHOLD else 0.0
                    push = normal + bounced
                    v = -math.copysign(bounced, v)
                    # (the wall's friction on the other way, as far as the bounce's push allows)
                    if axis == 'x':
                        vy -= math.copysign(min(abs(vy), self.FRICTION * push), vy)
                    else:
                        vx -= math.copysign(min(abs(vx), self.FRICTION * push), vx)
                if axis == 'x':
                    vx = v
                else:
                    vy = v
            step = math.hypot(vx, vy) * dt
            if step > MAX_TRANSLATION:
                vx, vy = vx * MAX_TRANSLATION / step, vy * MAX_TRANSLATION / step
            bubble['vx'], bubble['vy'] = vx, vy
            bubble['x'] = min(wall_x - half_w, max(-wall_x + half_w, bubble['x'] + vx * dt))
            bubble['y'] = min(wall_y - half_h, max(-wall_y + half_h, bubble['y'] + vy * dt))
            if vx * vx + vy * vy > SLEEP_SPEED * SLEEP_SPEED:
                bubble['still'] = 0.0
            else:
                bubble['still'] += dt
                if bubble['still'] >= TIME_TO_SLEEP:
                    bubble.update(awake=False, vx=0.0, vy=0.0)

    def _overlaps(self, bubble, target):
        x, y = self.target_place(target['corner'])
        return (abs(bubble['x'] - x / PTM) < self.HALF_W + TARGET_BOX_W / PTM / 2
                and abs(bubble['y'] - y / PTM) < self.HALF_H + TARGET_BOX_H / PTM / 2)

    def _contacts(self):
        """b2ContactManager::Collide over the bubbles and the active targets: BeginContact where one starts to touch. An
        asleep (held or still) bubble's contacts aren't looked at."""
        for bubble in self._live():
            if not bubble['awake'] or bubble['held']:
                continue
            for target in self.targets:
                if target['pack'] < 0 or target['timer'] > 0:
                    continue
                corner = target['corner']
                if not self._overlaps(bubble, target):
                    if corner in bubble['touching']:
                        bubble['touching'].remove(corner)
                    continue
                if corner in bubble['touching']:
                    continue
                bubble['touching'].append(corner)
                self._begin_contact(bubble, target)
                if bubble.get('gone'):
                    break

    def _begin_contact(self, bubble, target):
        """BubbleGameState::BeginContact: the match."""
        spec = self.spec
        pack = self.pack_of(target)
        if bubble['word'] in pack['synonyms']:
            self.score += spec['points_per_bubble']
            self._gone(bubble, POP, POP_TIME, colour=target['colour'])
            self.sounds.append(GOOD_SOUND)
            target['matches'] -= 1
            self.effects.append(dict(kind=PIP, corner=target['corner'], index=target['matches'], left=MATCH_TIME))
            if target['matches'] == 0:
                self._open(target, self._close(target, CLOSE_DELAY))
            return
        self._fizzle(bubble)
        if bubble['touched']:
            self.sounds.append(BAD_SOUND)
            self.elapsed = min(self.elapsed + spec['bad_match_penalty_time'], float(spec['duration']))
            self.effects.append(dict(kind=PENALTY, seconds=spec['bad_match_penalty_time'], left=PENALTY_TIME))
            if spec.get('bad_match_clear_bubbles', True):
                for other in self._live():
                    self._fizzle(other)
            delay = spec.get('bad_match_spawn_delay')
            if delay is not None:
                self.wave_timer = self.burst_timer = 0.0
                self.burst_left = 0
                self.wave_duration = float(delay)
                self.hold_after_bad = True
        self._recycle()

    def validate(self):
        check_round(self.spec)
        if self.phase not in PHASES or not 0 <= self.slide <= SLIDES or not 0 <= self.background < BACKGROUNDS:
            raise ValueError('Invalid bubble game phase')
        if type(self.score) is not int or self.score < 0 or self.clock_ms < 0 or self.steps < 0:
            raise ValueError('Invalid bubble game score or clock')
        if len(self.targets) > len(CORNERS) or any(
                not isinstance(t, dict) or not -1 <= t.get('pack', -2) < len(self.spec['word_packs'])
                or t.get('corner') not in range(len(CORNERS)) for t in self.targets):
            raise ValueError('Invalid bubble game targets')
        if any(not isinstance(b, dict) or not isinstance(b.get('word'), str) or type(b.get('id')) is not int
               for b in self.bubbles):
            raise ValueError('Invalid bubble game bubbles')
        if any(c not in range(len(COLOURS)) for c in self.colours):
            raise ValueError('Invalid bubble game colours')
