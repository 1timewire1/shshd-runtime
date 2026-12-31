"""shshd-runtime: Episode Rounds (ROADMAP 3.81; owner, 2026-12-30): every story's mini-games, open from the start.

A story builds a game's settings as it runs, so a round can only be opened by getting to it. The app plays the story there
unseen: rounds_data.py holds, for each episode the project has, its rounds and the way to each, as the picks to give (found
and checked by tools/export_rounds.py). The way is the same every time: a set random seed, the story's own names and none
of the player's settings. What it ends on is the game as the story opens it, which replays.py plays on its own.

An episode the table doesn't have (one made in the Creator, say) adds its games as its story comes to them (ReplayKeeper).

A way is [seed, picks]: one character of `picks` a decision, in the order the story asks them:
- a choice: the answer's place among the choice's; TIMED_OUT, its clock running out;
- a character picker: the character's place;
- a typed answer: 0 for FILLER_NAME, n for the episode's n-th kept answer, by where its script has it ([script, address]);
- a bonus the play missed (Bonus Scenes): 0 leaves it out, 1 shows it;
- a mini-game on the way: 0 wins it, 1 loses it, n for a result of n - 2.
The other screens (lines, title cards, waits) are passed as a tap would. No story text: numbers only."""
import json
import re

from .engine import POLL_WAIT_MS
from .minigames import MINIGAMES
from .randomness import NativeRandom, Random48
from .runtime import SaveError, Session, claire_round_source

CODES = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
TIMED_OUT = '~'
WON, LOST, RESULT = 0, 1, 2
FILLER_NAME = 'Alex'
MOST_SCREENS = 40000                    # past this a story goes round and round (the longest way is far under it)
STOP_EVERY = 16                         # screens between asks whether to give up
DECISIONS = frozenset(('choice', 'character_picker', 'text_input', 'bonus_prompt', 'arena_skip')) | MINIGAMES


class LostWay(SaveError):
    """The story didn't go the way the table has."""


class Unseen(Session):
    """A story nobody watches: its text is never laid out, and nothing of it is noted. The script runs as ever. Its save is
    an ordinary one, which a Session opens."""
    bitmap_history = None
    _options_set = False

    def _engine_options(self):
        if not self._options_set:           # (nobody changes them on the way)
            self._options_set = True
            super()._engine_options()

    def _prepare_dialogue(self, *, new_name=False, update_text=False):
        details = self.pending.details
        details['page_start'], details['page_end'] = 0, len(details['text'])

    def pass_line(self):
        """The line on screen read, whatever its animation."""
        self.answered += 1
        if self._complete_panel():
            self.advance()

    def _note_line(self, action):
        pass

    _note_history = _note_trophy = _note_line


class Drive:
    """A story played headlessly, one decision at a time."""

    def __init__(self, resources, seed=1):
        self.resources = resources
        session = self.session = Unseen(resources, ephemeral=True)
        session.durable = False
        session.engine.random, session.engine.random48 = NativeRandom(seed), Random48(seed)
        session.nr_arena = session.skip_arena = session.story_corrections = True
        session.bonus_scenes = 'ask'
        session.shs11_seen_this_run = set()
        self.screens = 0
        session.advance()

    def decision(self, stop=None):
        """Pass the screens up to the story's next decision: its name, or None at the story's end. `stop(screens)`: True to give up."""
        session = self.session
        while not session.episode_ended:
            action = session.pending
            name = action.name
            if name == 'finished':
                return None
            if session.transitioning:
                session.tick(session.engine.scene_transition.duration_ms)
            elif name in DECISIONS:
                if name != 'choice' or session.choice_ready:
                    return name
                session.tick(250 - session.engine.choice_ms)
            elif name == 'dialogue':
                session.pass_line()
            elif name in ('message_panel', 'survey_confirmation'):
                session.tick(5000)
                session.answer()
            elif name == 'presentation':
                session.tick(4000)
                session.answer()
            elif name == 'loading':
                session.tick(3001)
            elif name == 'download_poll':
                session.tick(POLL_WAIT_MS)
            elif name == 'vm_pause':
                session.answer()
            elif name == 'cutscene':
                session.tick(8000)
                if session.pending is action:
                    session.answer()
            else:
                raise LostWay(f'The story stopped at {name}')
            self.screens += 1
            if self.screens > MOST_SCREENS:
                raise LostWay('The story goes round and round')
            if stop is not None and self.screens % STOP_EVERY == 0 and stop(self.screens):
                raise LostWay('Given up')
        return None

    def take(self, code, typed=()):
        """Answer the decision on screen with one character of a way."""
        session = self.session
        name = session.pending.name
        if name == 'choice' and code == TIMED_OUT:
            if session.remaining_ms is None:
                raise LostWay('That choice has no clock')
            return session.expire_choice()
        number = CODES.find(code)
        if number < 0:                      # (a choice's clock run out, at a decision that has none)
            raise LostWay('No such answer there')
        try:
            if name in ('choice', 'bonus_prompt'):
                session.answer(number)
            elif name == 'character_picker':
                session.answer(number)
                session.answer(None)
            elif name == 'text_input':
                self.type(self.kept_answer(*typed[number - 1]) if number else FILLER_NAME)
            elif name == 'arena_skip':
                session.answer(max(0, number - RESULT) if number >= RESULT else (10 if number == WON else 0))
            elif number < RESULT or name in ('claire_round', 'word_grid', 'football', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle'):
                session.skip_minigame(number == WON)
            else:
                dict(word_game=session.skip_word_game, brew_catch=session.skip_brew_catch, x360_slot=session.skip_x360_slot,
                     shs11_memory=session.skip_shs11, shs11_reflex=session.skip_shs11,
                     hss_bubbles=session.skip_hss_bubbles)[name](number - RESULT)
        except (ValueError, IndexError) as error:
            raise LostWay(str(error)) from error

    def type(self, text):
        try:
            self.session.answer(text)
        except ValueError:                  # (too long for its field)
            self.session.answer('Al')

    def kept_answer(self, scene, address):
        return text_at(self.resources, scene, address)


def text_at(resources, scene, address):
    """A script's own string."""
    program, chars = resources.program(scene), bytearray()
    words = [*program.main_words, *[None] * program.gap_count, *program.extra_words]        # (as KiwiVM lays them out)
    for word in words[address:address + 512]:
        for byte in ((word or 0) >> 8 & 0xFF, (word or 0) & 0xFF):
            if not byte:
                return chars.decode('latin-1')
            chars.append(byte)
    raise LostWay('No such text')


def follow(resources, seed, picks, typed=(), stop=None):
    """The story at the decision after `picks`, as a Session."""
    drive = Drive(resources, seed)
    for code in picks:
        if drive.decision(stop) is None:
            raise LostWay('The story ended on the way')
        drive.take(code, typed)
    if drive.decision(stop) is None:
        raise LostWay('The story ended on the way')
    return drive.session


def episode_key(record):
    """What the table knows an episode by: its file, or the pack a split episode was made from and its number."""
    split = record.get('split')
    if isinstance(split, dict) and isinstance(split.get('sha256'), str):
        return f"{split['sha256'][:16]}:{record.get('pack_id')}:{record.get('episode_id')}"
    return str(record.get('sha256') or '')[:16]


class Round:
    """A round of the table: which mini-game (`kind`, replays.KINDS), which of its episode's (`place`, replays.place_of's;
    `also`, those of the same round where the script opens it elsewhere), where its name is, and the way to it."""
    __slots__ = 'kind', 'place', 'name', 'seed', 'picks', 'screens', 'also'

    def __init__(self, kind, place, name, seed, picks, screens, also=()):
        self.kind, self.place, self.name, self.seed, self.picks, self.screens = kind, place, name, seed, picks, screens
        self.also = tuple(also)


class Story:
    """An episode's rounds, in the order its story comes to them, and its typed answers."""

    def __init__(self, line):
        self.typed, rounds = json.loads(line)
        self.rounds = [Round(*entry) for entry in rounds]
        self.places = {place: entry for entry in self.rounds for place in (entry.place, *entry.also)}


_lines, _stories = None, {}


def story_of(record):
    """The Story of an episode the table has, else None."""
    global _lines
    if _lines is None:
        from .rounds_data import STORIES
        _lines = {}
        for line in STORIES.splitlines():
            keys, _tab, rest = line.partition('\t')
            _lines.update(dict.fromkeys(keys.split(' '), rest))
    line = _lines.get(episode_key(record))
    if line is None:
        return None
    if line not in _stories:
        _stories[line] = Story(line)
    return _stories[line]


def first_words(text):
    """What a New Rules game is called: the first sentence of its first words."""
    return re.split(r'(?<=[.!?])\s', ' '.join(text.replace('`', '').split()))[0]


def names(library, record, names=None):
    """{place: what tells a tabled round from its episode's others of the kind} (or no entry), as replays._name has them:
    read from the episode, with the player's `names` in them."""
    from .claire_round_style import round_data
    from .engine import signed16
    story, found = story_of(record), {}
    if story is None or not any(entry.name is not None for entry in story.rounds):
        return found
    resources = library.open_episode(record['id'])
    rounds = claire_round_source(resources)
    for entry in story.rounds:
        if entry.name is None:
            continue
        try:
            if entry.kind == 'claire_round':
                data = rounds(signed16(entry.name)) if rounds is not None else None
                text = '' if data is None else round_data(data).title
            else:
                text = text_at(resources, *entry.name)
        except (LostWay, ValueError, KeyError, OSError):
            continue
        for key, value in sorted((names or {}).items(), key=lambda item: -len(item[0])):
            text = text.replace(key, value)
        text = ' '.join(text.split())
        if entry.kind in ('rhyme', 'rhythm', 'sequences'):
            text = first_words(text)
        if text:
            found[entry.place] = text
    return found
