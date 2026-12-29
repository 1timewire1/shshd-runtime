"""shshd-runtime: mini-game replays (ROADMAP 3.81 stage 5): a story's quiz, match or round played again on its own, from the
Mini-Games page. Endless covers the games that make a new board each time (arcade.py); these are the ones that can't go on.

Most stories build a game's settings as they run, so the app keeps the whole game as Undo does (Session.snapshot) the first
time a story opens one, in the library's `replays`. A replay is that save with the game's own service answered again: the
same quiz, match or round dealt afresh. Where the story would go on, a page shows the score. As with Endless, nothing
reaches the story's saves, names or trophies (Session.arcade; the session is ephemeral)."""
import gzip
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile

from . import mini_games
from .arcade import END_EPISODE, FIRST_SCRIPT, LINE_CHOICE, Script, read_games, write_json
from .games import GAMES
from .nr_arena import TEXT
from .randomness import NativeRandom, Random48
from .runtime import SaveError, Session, read_packed_save
from .vm import KiwiVM

FOLDER, FILE = 'replays', 'index.json'
SUFFIX = '.json.gz'
PLAIN_TITLE = 'make your choice'                    # most quizzes' banner: their question tells them apart
RHYME = 'rhyme'
# The games kept, in the page's order: what a story's screen is called (Session.pending), the page's title.
KINDS = {'word_game': 'Word Quizzes', 'football': 'Football', 'claire_round': "Claire Hart's Rounds", RHYME: 'Rhymes and Word Match',
         'x360_battle': 'Diss Battle', 'x360_slot': 'Slot Machine', 'x360_leash': 'Leash'}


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

    def path(self, key):
        return self.folder / (key + SUFFIX)

    def write(self):
        if self.writable:
            write_json(self.folder / FILE, dict(version=1, games=self.games))

    def marks(self):
        return [mark(entry) for key, entry in self.games.items() if self.path(key).is_file()]

    def has(self, record, place):
        return any(entry['record'] == record and entry['place'] == place for entry in self.games.values())

    def keep(self, record, place, state, *, kind, name=''):
        """Keep a game: its save, then its line in the list."""
        if not self.writable:
            return
        key = hashlib.sha256(f'{record} {place}'.encode('ascii')).hexdigest()[:20]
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
        self.games[key] = dict(kind=kind, record=record, place=place, name=name, best=None)
        self.write()

    def state(self, key):
        return read_packed_save(self.path(key))

    def keep_best(self, key, value, text):
        """Keep a play as the game's best if it is. Whether it was."""
        self.read()                     # (a sync or restore may have changed it since the game opened)
        entry = self.games.get(key)
        if entry is None or (entry['best'] is not None and value <= entry['best']['value']):
            return False
        entry['best'] = dict(value=value, text=text)
        self.write()
        return True

    def take(self, games, read):
        """Add another library's games (a backup's or a sync's; read(key), a game's save): one held already only gets the
        better best of the two."""
        if not self.writable:
            return
        held = {(entry['record'], entry['place']): entry for entry in self.games.values()}
        for key, entry in games.items():
            mine = held.get((entry['record'], entry['place']))
            if mine is None:
                save = read(key)
                while key in self.games:        # (one moved to a newer build of its episode keeps its old build's key)
                    key += 'a'
                self.folder.mkdir(parents=True, exist_ok=True)
                self.path(key).write_bytes(save)
                self.games[key] = {name: entry.get(name) for name in ('kind', 'record', 'place', 'name', 'best')}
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


def place_of(kind, session):
    """Which of its episode's games this is, the same each time it's played: where the script opens it, and a quiz's words
    (a story's loop asks several at one place)."""
    game = session.engine.word_game if kind == 'word_game' else None
    where = [kind, session.scene, session.vm.pending.pc if session.vm.pending else session.vm.pc,
             [scene for scene, _ in session.nest_stack], [sorted(game.good), sorted(game.bad)] if game else None]
    return hashlib.sha256(json.dumps(where).encode('utf-8')).hexdigest()[:20]


class ReplayKeeper:
    """What keeps a story's games as it opens them; the player looks each frame (Desktop)."""

    def __init__(self):
        self.seen, self.arena = None, None

    def look(self, session):
        """Keep the game on screen if it has just come up and isn't kept yet. True if it was."""
        action = session.pending
        if action is self.seen or action is None or session.transitioning:
            return False
        self.seen = action
        if not mini_games.offered() or getattr(session, 'ephemeral', False) or getattr(session, 'arcade', None) is not None:
            return False
        if action.name == 'arena_entrance':             # New Rules' arena: which game it is shows once it plays
            self.arena = (place_of(RHYME, session), session.snapshot())
            return False
        if action.name == 'arena_frame':
            arena = session.engine.nr_arena
            if self.arena is None or arena is None or all(item == -1 for item in arena.slots):
                return False                            # (its ring isn't dealt yet)
            kept, self.arena = self.arena, None
            # (words round the ring are Rhyme's; every other game's items are pictures or portraits)
            return arena.item_kind == TEXT and self._keep(session, RHYME, *kept)
        # (a quiz or a match is dealt again from what the script asked for, so one resumed partway will do)
        if action.name not in KINDS or not (action.name in ('word_game', 'football') or session.minigame_unstarted):
            return False
        return self._keep(session, action.name, place_of(action.name, session))

    def _keep(self, session, kind, place, state=None):
        try:
            return self._write(session, kind, place, state)
        except (SaveError, OSError, ValueError) as error:       # (the story plays on)
            logging.warning('Could not keep a mini-game to play again: %s', error)
            return False

    @staticmethod
    def _write(session, kind, place, state):
        library = getattr(session.resources, 'library', None)
        record = getattr(session.resources, 'record', None) or {}
        if getattr(library, 'directory', None) is None or not record.get('id'):
            return False
        store = ReplayStore(library.directory)          # (read each time: the menus may have changed it)
        if not store.writable or store.has(record['id'], place):
            return False
        store.keep(record['id'], place, state or session.snapshot(), kind=kind, name=_name(kind, session))
        return True


class Replay:
    """A replay under way (Session.arcade): which game, and how it went."""

    def __init__(self, store, key, state):
        self.store, self.key, self.state = store, key, state
        self.kind = store.games[key]['kind']
        self.value, self.text, self.new_best = None, '', False

    @property
    def over(self):
        return self.value is not None

    def finished(self, game):
        self.value, self.text = outcome(self.kind, game)
        self.new_best = self.store.keep_best(self.key, self.value, self.text)

    def end_page(self):
        best = self.store.games[self.key]['best'] if self.key in self.store.games else None
        lines = [self.text]
        if self.kind != 'x360_leash':
            lines.append('A new best!' if self.new_best else f"Best: {best['text']}" if best else '')
        script = Script()
        script.call(LINE_CHOICE, script.text('Game Over'), script.text('Play Again|Done'),
                    script.text('\n\n'.join(filter(None, lines)).replace('\u2013', '-')), 0, 0, -1, -1, 0)
        script.call(END_EPISODE)
        script.code.append((0x33, None))
        return script.program()


class ReplaySession(Session):
    """A kept game's session, which ends with its score's page instead of going on with the story. `again` once Play Again
    is picked: the player opens another (`reopened`)."""
    again = False
    at_end = False
    skip_arena = property(lambda self: False, lambda self, value: None)

    @classmethod
    def opened(cls, resources, replay):
        session = cls.from_snapshot(resources, replay.state)
        session.arcade, session.ephemeral, session.nr_arena = replay, True, True
        session.history = []
        session.engine.dt_view.enabled = session.engine.faceplace.enabled = False       # (no story to warp about in)
        seed = int.from_bytes(os.urandom(6), 'big')
        session.engine.random, session.engine.random48 = NativeRandom(seed & 0xffffffff), Random48(seed)
        # The game's service answered again: dealt afresh, with today's settings (a round's style and power-ups).
        name = session.pending.name
        cls._music(session.engine)
        session._engine_options()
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
        replay = Replay(self.arcade.store, self.arcade.key, self.arcade.state)
        return type(self).opened(self.resources, replay)

    def advance(self, **options):
        if self.pending is None and self.arcade.over and not self.at_end:
            # The story stops here: its place in the script goes, and the score's page is a script of its own.
            self.at_end = True
            self.vm, self.nest_stack, self.scene = KiwiVM(self.arcade.end_page()), [], FIRST_SCRIPT
            self.engine.scheduled_scripts.clear()
            self.engine.nr_arena = None
        return super().advance(**options)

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


def listing(library):
    """A library's kept games by episode, as it lists them: [dict(key, kind, record, name, best)]. Those of an episode it
    lacks wait for it, as saved games do (a backup restored before its episodes are added)."""
    order = {record['id']: index for index, record in enumerate(library.episodes)}
    games = ReplayStore(library.directory).games
    return sorted((dict(entry, key=key) for key, entry in games.items() if entry['record'] in order),
                  key=lambda entry: order[entry['record']])


def open_session(library, key):
    """A session for kept game `key`. Raises SaveError when it can't be played (its episode has gone, say)."""
    store = ReplayStore(library.directory)
    if key not in store.games:
        raise SaveError("That game isn't kept any more.")
    record = store.games[key]['record']
    if not any(episode['id'] == record for episode in library.episodes):
        raise SaveError("That game's episode isn't here any more.")
    resources = library.open_episode(record)
    resources.check_addons()
    return ReplaySession.opened(resources, Replay(store, key, store.state(key)))
