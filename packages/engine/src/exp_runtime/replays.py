"""shshd-runtime: mini-game replays (ROADMAP 3.81 stage 5; Episode Rounds since 2026-12-30): a story's quiz, match or round
played again on its own, from the Mini-Games page or its episode's info card. Endless (arcade.py) makes up its rounds; these
are the stories' own.

Most stories build a game's settings as they run, so a round starts from the whole game as Undo keeps it (Session.snapshot),
where the story opens it. For an episode in rounds.py's table the app plays the story there unseen, so every round is open from
the start (`reach`). Any other's games are kept as its story opens them (ReplayKeeper), in the library's `replays`. A replay is
that save with the game's own service answered again: the same quiz, match or round dealt afresh. Where the story would go on,
a page shows the score. As with Endless, nothing reaches the story's saves, names or trophies (Session.arcade; the session is
ephemeral)."""
import gzip
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time

from . import mini_games, rounds
from .arcade import END_EPISODE, FIRST_SCRIPT, LINE_CHOICE, Script, read_games, write_json
from .games import GAMES
from .nr_arena import TEXT
from .randomness import NativeRandom, Random48
from .runtime import SaveError, Session, read_packed_save
from .vm import KiwiVM

FOLDER, FILE = 'replays', 'index.json'
SUFFIX = '.json.gz'
PLAIN_TITLE = 'make your choice'                    # most quizzes' banner: their question tells them apart
# New Rules' arena games, which share a screen: words round the ring, a sequence to repeat, and those to catch or dodge.
RHYME, SEQUENCES, RHYTHM = ARENA = 'rhyme', 'sequences', 'rhythm'
# The games, in the page's order: what a story's screen is called (Session.pending), or one of ARENA; the page's title.
KINDS = {'word_game': 'Word Quizzes', 'word_grid': 'Word Grid', 'shs11_memory': 'Memory', 'shs11_reflex': 'Reflex',
         'brew_catch': 'Catch', RHYTHM: 'Rhythm and DJ Fever', SEQUENCES: 'Dance Steps and Beat Boxing',
         RHYME: 'Rhymes and Word Match', 'football': 'Football', 'claire_round': "Claire Hart's Rounds",
         'hss_bubbles': 'Thought Bubbles', 'x360_diss': 'Diss Practice', 'x360_battle': 'Diss Battle',
         'x360_puzzle': 'Jewel Puzzle', 'x360_slot': 'Slot Machine', 'x360_leash': 'Leash'}
SLOW = 2.                       # seconds: a round that took longer to reach keeps its save for the next time


def _plural(count, word):
    return f'{count:,} {word}' if count == 1 else f'{count:,} {word}s'


def outcome(kind, game):
    """How a finished game went: (what a better one beats, how it reads)."""
    if kind == 'football':
        return game.home - game.away, f'{game.home}\u2013{game.away}'
    if kind == 'claire_round':
        summary = game.summary()
        stars = summary['half_stars'] / 2
        return summary['total'], f"{summary['total']:,} points, {stars:g} {'star' if stars == 1 else 'stars'}"
    if kind == 'x360_slot':
        return game.result, f'{game.result} of 5'
    if kind == 'x360_leash':
        return int(bool(game.result)), 'Won' if game.result else 'Lost'
    if kind == 'word_grid' and game.target > 1:
        return game.score, f'{game.score:,} of {game.target:,} points'
    if kind == 'brew_catch':
        return game.result, f'{game.result} of {game.target}'
    return game.score, _plural(game.score, 'point')


def _name(kind, session):
    """What tells a story's game from its others of the kind on the page, or ''."""
    if kind == 'word_game':
        details = session.pending.details
        title, text = (' '.join(session.engine.substitute(details[key]).split()) for key in ('title', 'text'))
        return text if text and (not title or title.lower().startswith(PLAIN_TITLE)) else title
    if kind == 'claire_round':
        return ' '.join((session.engine.claire_round.title or '').split())
    return ''


def arena_game(arena, said):
    """(Which of ARENA a New Rules game is once its ring is dealt, its own first words), from what its screens `said`."""
    kind = RHYME if arena.item_kind == TEXT else SEQUENCES if any('sequences' in text for text in said) else RHYTHM
    return kind, next((text for text in said if not text.startswith('welcome to')), '')


def key_of(record, place):
    return hashlib.sha256(f'{record} {place}'.encode('ascii')).hexdigest()[:20]


def mark(entry):
    """Which episode's which game an entry is, the same on every device (its key may not be: `move`)."""
    return hashlib.sha256(f'{entry["record"]} {entry["place"]}'.encode('utf-8')).hexdigest()[:20]


class ReplayStore:
    """A library's kept games: `replays/index.json` (what the page lists, and the bests) and a save each."""

    def __init__(self, directory):
        self.folder = Path(directory) / FOLDER
        self.read()

    def read(self):
        # (`writable`: whether the list may be written over, as ArcadeStore's)
        games, self.writable = read_games(self.folder / FILE)
        self.games = {key: entry for key, entry in games.items() if self.good(key, entry)}

    @staticmethod
    def good(key, entry):
        if not (isinstance(entry, dict) and key.isalnum() and isinstance(entry.get('kind'), str) and entry['kind'] in KINDS
                and all(type(entry.get(k)) is str for k in ('record', 'place', 'name'))):
            return False
        best = entry.get('best')
        if best is not None and not (isinstance(best, dict) and type(best.get('value')) is int and type(best.get('text')) is str):
            entry['best'] = None
        return True

    def playable(self, key):
        return self.path(key).is_file()

    def path(self, key):
        return self.folder / (key + SUFFIX)

    def write(self):
        if self.writable:
            self.folder.mkdir(parents=True, exist_ok=True)
            write_json(self.folder / FILE, dict(version=1, games=self.games))

    def marks(self):
        return [mark(entry) for key, entry in self.games.items() if entry.get('way') or self.playable(key)]

    def has(self, record, place):
        return any(entry['record'] == record and entry['place'] == place for entry in self.games.values())

    def keep(self, record, place, state, *, kind, name='', way=False):
        """Keep a game: its save, then its line in the list. `way`: one rounds.py's table has, whose save only spares the
        time to get to it."""
        if not self.writable:
            return
        key = key_of(record, place)
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.folder, prefix='.replay-', delete=False) as raw:
                temporary = Path(raw.name)
                with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=5) as stream:
                    stream.write(json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
            temporary.replace(self.path(key))
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        best = self.games[key]['best'] if key in self.games else None
        self.games[key] = dict(kind=kind, record=record, place=place, name=name, best=best, **({'way': True} if way else {}))
        self.write()

    def state(self, key):
        return read_packed_save(self.path(key))

    def keep_best(self, key, value, text, tabled=None):
        """Keep a play as the game's best if it is. Whether it was. `tabled`: the line of one of the table's rounds, which
        joins the list with its first best."""
        self.read()                     # (a sync or restore may have changed it since the game opened)
        entry = self.games.get(key)
        if entry is None and tabled is not None and self.writable:
            entry = self.games[key] = dict(tabled, best=None)
        if entry is None or (entry['best'] is not None and value <= entry['best']['value']):
            return False
        entry['best'] = dict(value=value, text=text)
        self.write()
        return True

    def take(self, games, read):
        """Add another library's games (a backup's or a sync's; read(key), a game's save, but for one of the table's rounds,
        which has none): one held already only gets the better best of the two."""
        if not self.writable:
            return
        held = {(entry['record'], entry['place']): entry for entry in self.games.values()}
        for key, entry in games.items():
            mine = held.get((entry['record'], entry['place']))
            if mine is None:
                save = None if entry.get('way') else read(key)
                while key in self.games:        # (one moved to a newer build of its episode keeps its old build's key)
                    key += 'a'
                self.games[key] = {name: entry.get(name) for name in ('kind', 'record', 'place', 'name', 'best')}
                if save is None:
                    self.games[key]['way'] = True
                else:
                    self.folder.mkdir(parents=True, exist_ok=True)
                    self.path(key).write_bytes(save)
            elif entry.get('best') and (mine['best'] is None or entry['best']['value'] > mine['best']['value']):
                mine['best'] = entry['best']
        if games:
            self.write()

    def reset_bests(self):
        if any(entry['best'] for entry in self.games.values()):
            for entry in self.games.values():
                entry['best'] = None
            self.write()

    def forget(self, *records):
        """An episode's games go with it."""
        gone = [key for key, entry in self.games.items() if entry['record'] in records]
        for key in gone:
            self.path(key).unlink(missing_ok=True)
            del self.games[key]
        if gone:
            self.write()

    def move(self, old, new, keep=False):
        """The games of an episode another build replaces, its scripts the same, are that build's (as its saves are). With
        `keep` (moves.finish) those kept since from the new build stay, in place of the old one's of the same game."""
        if not keep:
            self.forget(new)
        moved = [entry for entry in self.games.values()
                 if entry['record'] == old and not (keep and self.has(new, entry['place']))]
        for entry in moved:
            entry['record'] = new
        if moved:
            self.write()


def place_of(kind, session, pc=None):
    """Which of its episode's games this is, the same each time it's played: where the script opens it (`pc`, or the
    service it waits on), and a quiz's words (a story's loop asks several at one place)."""
    game = session.engine.word_game if kind == 'word_game' else None
    if pc is None:
        pc = session.vm.pending.pc if session.vm.pending else session.vm.pc
    where = [kind, session.scene, pc,
             [scene for scene, _ in session.nest_stack], [sorted(game.good), sorted(game.bad)] if game else None]
    return hashlib.sha256(json.dumps(where).encode('utf-8')).hexdigest()[:20]


class ReplayKeeper:
    """What keeps a story's games as it opens them, but for those rounds.py's table has; the player looks each frame (Desktop)."""

    def __init__(self):
        self.seen, self.arena, self.said = None, None, []

    def look(self, session):
        """Keep the game on screen if it has just come up and isn't kept yet. True if it was."""
        action = session.pending
        if action is self.seen or action is None or session.transitioning:
            return False
        self.seen = action
        if not mini_games.offered() or getattr(session, 'ephemeral', False) or getattr(session, 'arcade', None) is not None:
            return False
        if action.name == 'arena_entrance':             # New Rules' arena: which game it is shows once it plays
            # (by where the story asked for it, which the table knows it by: the library that plays them opens every one here)
            place = place_of('arena_skip', session, getattr(session.engine, 'nr_arena_at', None))
            self.arena, self.said = None if self._tabled(session, place) else (place, session.snapshot()), []
            return False
        if action.name.startswith('arena_'):
            arena = session.engine.nr_arena
            if self.arena is None or arena is None:
                return False
            details = getattr(action, 'details', None) or {}
            for text in (details.get('title') or details.get('text'), *arena.labels):
                text = ' '.join(str(text or '').split())
                if text and text not in self.said:
                    self.said.append(text)
            if action.name != 'arena_frame' or all(item == -1 for item in arena.slots):
                return False                            # (its ring isn't dealt yet)
            (place, state), self.arena = self.arena, None
            kind, text = arena_game(arena, self.said)
            return self._keep(session, kind, place, state, rounds.first_words(text))
        # (a quiz or a match is dealt again from what the script asked for, so one resumed partway will do)
        if action.name not in KINDS or not (action.name in ('word_game', 'football') or session.minigame_unstarted):
            return False
        if getattr(getattr(session.engine, action.name, None), 'grid', False):
            return False                                # (Memory in a word grid's place, a setting: the grid is the round)
        return self._keep(session, action.name, place_of(action.name, session))

    @staticmethod
    def _tabled(session, place):
        story = rounds.story_of(getattr(session.resources, 'record', None) or {})
        # (a New Rules game a save opened inside of doesn't say where the story asked for it)
        return story is not None and (place in story.places or session.pending.name == 'arena_entrance'
                                      and getattr(session.engine, 'nr_arena_at', None) is None)

    def _keep(self, session, kind, place, state=None, name=None):
        if self._tabled(session, place):
            return False
        try:
            return self._write(session, kind, place, state, name)
        except (SaveError, OSError, ValueError) as error:       # (the story plays on)
            logging.warning('Could not keep a mini-game to play again: %s', error)
            return False

    @staticmethod
    def _write(session, kind, place, state, name):
        library = getattr(session.resources, 'library', None)
        record = getattr(session.resources, 'record', None) or {}
        if getattr(library, 'directory', None) is None or not record.get('id'):
            return False
        store = ReplayStore(library.directory)          # (read each time: the menus may have changed it)
        if not store.writable or store.has(record['id'], place):
            return False
        store.keep(record['id'], place, state or session.snapshot(), kind=kind,
                   name=_name(kind, session) if name is None else name)
        return True


class Replay:
    """A replay under way (Session.arcade): which game, and how it went. `tabled`: its line, for one of the table's rounds.
    `title`: its episode's, for the score's page to give (one picked at random)."""

    def __init__(self, store, key, state, tabled=None, title=''):
        self.store, self.key, self.state, self.tabled, self.title = store, key, state, tabled, title
        self.kind = (tabled or store.games[key])['kind']
        self.value, self.text, self.new_best = None, '', False

    @property
    def over(self):
        return self.value is not None

    def finished(self, game):
        self.value, self.text = outcome(self.kind, game)
        self.new_best = self.store.keep_best(self.key, self.value, self.text, self.tabled)

    def end_page(self):
        best = self.store.games[self.key]['best'] if self.key in self.store.games else None
        lines = [self.title, self.text]
        if self.kind != 'x360_leash':
            # (a first try that scored nothing is no news)
            lines.append(('A new best!' if self.value > 0 else '') if self.new_best else f"Best: {best['text']}" if best else '')
        script = Script()
        script.call(LINE_CHOICE, script.text('Game Over'), script.text('Play Again|Done'),
                    script.text('\n\n'.join(filter(None, lines)).replace('\u2013', '-').replace('\u2019', "'")
                                .encode('latin-1', 'replace').decode('latin-1')), 0, 0, -1, -1, 0)
        script.call(END_EPISODE)
        script.code.append((0x33, None))
        return script.program()


class ReplaySession(Session):
    """A kept game's session, which ends with its score's page instead of going on with the story. `again` once Play Again
    is picked: the player opens another (`reopened`)."""
    again = False
    at_end = False
    known = False                       # a play after the first: New Rules' tutorial offer and intro go by
    grids_as_memory = property(lambda self: False, lambda self, value: None)
    skip_arena = property(lambda self: False, lambda self, value: None)

    @classmethod
    def opened(cls, resources, replay, known=False):
        session = cls.from_snapshot(resources, replay.state)
        session.known = known
        session.arcade, session.ephemeral, session.nr_arena = replay, True, True
        session.history = []
        session.engine.dt_view.enabled = session.engine.faceplace.enabled = False       # (no story to warp about in)
        session.engine.faceplace_toast = session.engine.scene_badge = None      # (its story's last alert isn't about the game)
        seed = int.from_bytes(os.urandom(6), 'big')
        session.engine.random, session.engine.random48 = NativeRandom(seed & 0xffffffff), Random48(seed)
        # The game's service answered again: dealt afresh, with today's settings (a round's style and power-ups).
        name = session.pending.name
        cls._music(session.engine)
        session._engine_options()
        session.engine.grid_tutorials_seen |= known
        if name == 'arena_skip':                            # (asked before the story opens it: play it)
            session.answer(-1)
            return session
        action = session.engine.dispatch(session.vm, resource_exists=resources.exists)
        if action.name != name:
            raise SaveError(f'Cannot play it again: {action.details.get("reason") or action.name}')
        session.pending = action
        return session

    @staticmethod
    def _music(engine):
        """The story's own song goes on under its game; with none on repeat, the one other stories play under theirs
        (owner, 2026-12-26)."""
        if engine.music_id < 0 or not engine.music_flag:
            engine.music_id, engine.music_flag = GAMES[engine.game_key].MINIGAME_MUSIC, True
            engine.music_playback, engine.music_stop_ms = None, 0
            engine.music_serial += 1

    def reopened(self):
        replay = Replay(self.arcade.store, self.arcade.key, self.arcade.state, self.arcade.tabled, self.arcade.title)
        return type(self).opened(self.resources, replay, known=True)

    def advance(self, **options):
        if self.pending is None and self.arcade.over and not self.at_end:
            # The story stops here: its place in the script goes, and the score's page is a script of its own.
            self.at_end = True
            self.vm, self.nest_stack, self.scene = KiwiVM(self.arcade.end_page()), [], FIRST_SCRIPT
            self.engine.scheduled_scripts.clear()
            self.engine.nr_arena = None
        action = super().advance(**options)
        if self.known and self.pending is not None and self.pending.name in ('arena_menu', 'arena_info'):
            choices = self.pending.details.get('options')
            return self.answer(None if choices is None else choices.index('no') if 'no' in choices else len(choices) - 1)
        return action

    def tick(self, elapsed_ms, **options):
        # (New Rules' arena is no one screen to complete: over as its panel closes)
        if (self.pending is not None and self.pending.name == 'arena_exit' and self.engine.nr_arena is not None
                and not self.arcade.over):
            self.arcade.finished(self.engine.nr_arena)
        return super().tick(elapsed_ms, **options)

    def _complete_minigame(self, *, result=None):
        kind = self.pending.name
        self.arcade.finished(getattr(self.engine, kind))
        setattr(self.engine, kind, None)
        self.pending = None
        return self.advance()

    def _complete_choice(self, result):
        if self.at_end and result == 0:
            self.again = True               # (the page stays up until the player opens the next play)
            return False
        return super()._complete_choice(result)


def listing(library, record=None):
    """A library's rounds (or one episode's, its `record`) by episode, as it lists them: [dict(key, kind, record, place, name, best, screens)], the table's in
    the order the story comes to them (`name` '' for those: rounds.names), then those kept as the story opened them. A kept
    one whose episode the library lacks waits for it, as saved games do (a backup restored before its episodes are added)."""
    store, rows = ReplayStore(library.directory), []
    kept = {}
    for key, entry in store.games.items():
        kept.setdefault(entry['record'], {})[entry['place']] = key
    for record in library.episodes if record is None else (record,):
        mine, story = kept.get(record['id'], {}), rounds.story_of(record)
        for entry in story.rounds if story is not None else ():
            key = mine.pop(entry.place, None)
            rows.append(dict(key=key or key_of(record['id'], entry.place), kind=entry.kind, record=record['id'], place=entry.place,
                             name='', best=store.games[key]['best'] if key else None, screens=entry.screens))
        rows += [dict(kind=store.games[key]['kind'], record=record['id'], place=place, name=store.games[key]['name'],
                      best=store.games[key]['best'], key=key, screens=0)
                 for place, key in mine.items() if store.playable(key) and not (story is not None and place in story.places)]
    return rows


def _round(library, key):
    """(The store, the library's record of round `key`'s episode, the table's Round or None.) SaveError where it's gone."""
    store = ReplayStore(library.directory)
    entry = store.games.get(key)
    for record in library.episodes:
        if entry is not None and entry['record'] != record['id']:
            continue
        story = rounds.story_of(record)
        for found in story.rounds if story is not None else ():
            if found.place == entry['place'] if entry is not None else key_of(record['id'], found.place) == key:
                return store, record, found
        if entry is not None:
            return store, record, None
    raise SaveError("That game isn't kept any more." if entry is None else "That game's episode isn't here any more.")


def waits(library, key):
    """Whether opening round `key` means getting to it first (`reach`)."""
    store, _record, found = _round(library, key)
    return found is not None and not store.playable(key)


def reach(library, key, stop=None):
    """Play round `key`'s story up to it, unseen: the save it opens from. `stop(screens, of)`, called now and then: True to
    give up (rounds.LostWay). One that takes a while to get to is kept for the next time."""
    began = time.monotonic()
    store, record, found = _round(library, key)
    resources = library.open_episode(record['id'])
    resources.check_addons()
    session = rounds.follow(resources, found.seed, found.picks, rounds.story_of(record).typed,
                            stop and (lambda screens: stop(screens, found.screens)))
    if place_of(session.pending.name, session) != found.place:
        raise rounds.LostWay('Another game is there')
    state = session.snapshot()
    if time.monotonic() - began > SLOW:
        try:
            store.keep(record['id'], found.place, state, kind=found.kind, way=True)
        except OSError as error:                            # (a full disk: it's reached again the next time)
            logging.warning('Could not keep the way to a mini-game: %s', error)
    return state


def open_session(library, key, state=None, title=''):
    """A session for round `key`, from `state` (reach's) or its kept save. Raises SaveError when it can't be played (its
    episode has gone, say). `title`: its episode's, for the score's page to give."""
    store, record, found = _round(library, key)
    resources = library.open_episode(record['id'])
    resources.check_addons()
    if state is None:
        state = store.state(key) if found is None or store.playable(key) else reach(library, key)
    tabled = None if found is None else dict(kind=found.kind, record=record['id'], place=found.place, name='', way=True)
    return ReplaySession.opened(resources, Replay(store, key, state, tabled, title))
