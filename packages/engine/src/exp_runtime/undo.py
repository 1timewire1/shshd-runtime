"""Undo (shshd-runtime; owner, 2026-11-06): Skip Ahead's inverse. Reference: reference/Other Games/docs/UNDO_PLAN.md.

While the player has "Allow Undo" on, the game keeps a save each time the story reaches a point Skip Ahead stops at (a
choice, name entry, the look picker, a quiz, a mini-game or its skip prompt, a title card), taken as it comes up, before
any answer. They form a chain, one file each, beside the episode's autosave. Undo loads the latest: the choice just
answered, the game just lost. Pressed while sitting at that very point, it deletes it and loads the one before (owner).
Either way the chain then ends where it lands, so a new path never meets saves made on the old one. In a mini-game
under way (not at its skip prompt), Undo restarts that game from its own save instead (owner, 2026-11-06: `restart`). The chain is kept
until the episode ends or is started over (as a story opens, `settle` drops the saves that aren't from its own past), and
isn't synced or backed up.

A save is the whole game (Session.snapshot), randomness included, so a random pick comes out as it did; the story tree
isn't part of it (as with every save), so scenes already seen stay seen.
"""
from dataclasses import dataclass, field
import gzip
import json
import logging
from pathlib import Path
import shutil
import tempfile
import zlib

from .runtime import HISTORY_SIZE, FileInUse, SaveError, Session, read_packed_save
from .skip_ahead import ENDS, PASSES

SUFFIX = '.shs-undo'
NOT_STOPS = frozenset(('unhandled_yield',))     # an error stop, not a point in the story
# New Rules' arena is one game, saved as it opens (arena_entrance, or its skip prompt); its frames, info boxes, menus and
# exit are its own play. Each frame's wait (service 208) is a new screen at a new point, so the chain took a save on every
# frame: 13 ms a frame on the iPad, the arena down to 13-17 fps with Allow Undo on (2026-11-17).
ARENA_INSIDE = frozenset(('arena_frame', 'arena_info', 'arena_menu', 'arena_exit'))
MOST_SAVES = 400                                # one episode never has this many stops; past it the oldest go


def is_stop(action):
    """Whether `action` is a point Skip Ahead would stop at (a title card included): one worth a save."""
    return action is not None and action.name not in PASSES and action.name not in ENDS and action.name not in NOT_STOPS


def directory(library_directory, record_id):
    """Where an episode's chain lives: beside its autosave, in the library's `saves`."""
    return Path(library_directory) / 'saves' / (record_id + SUFFIX)


def chain_for(session):
    """The chain of the episode `session` plays, or None for one with no library (a preview, a test's resources)."""
    library = getattr(session.resources, 'library', None)
    record = getattr(session.resources, 'record', None) or {}
    if library is None or getattr(library, 'directory', None) is None or not record.get('id'):
        return None
    return UndoChain(directory(library.directory, record['id']))


def clear(library_directory, record_id):
    """Forget an episode's chain (it ended, or starts over)."""
    shutil.rmtree(directory(library_directory, record_id), ignore_errors=True)


def point(session):
    """What tells one stop from another: the scene, the screen, and where the script is."""
    return [session.scene, session.pending.name if session.pending else None, session.vm.pc, session.vm.steps_executed]


def leads_to(before, now):
    """Whether a story whose History was `before` could have gone on to one whose History is `now`: `now` starts with it.
    History keeps its latest entries only (HISTORY_SIZE), so once it's full `now` may start partway through `before`."""
    if now[:len(before)] == before:
        return True
    return len(now) >= HISTORY_SIZE and any(before[cut:] == now[:len(before) - cut] for cut in range(1, len(before)))


def out_of_sight(now):
    """Whether the last stop of a story whose History is `now` may be further back than History goes: it's full and has no
    answer in it (one would have a save, whose own History would lead to it: up to the line before its question, so an
    answer among the two oldest entries says nothing). A long read, not another playthrough."""
    return len(now) >= HISTORY_SIZE and not any(entry[0] == 'answer' for entry in now[2:])


def progress(scene_loads, steps):
    """How far a playthrough has got, to compare two points of one: the scenes loaded, then the steps run by each script
    waiting on another (outermost first) and by the one running."""
    return [scene_loads, *steps]


@dataclass
class UndoChain:
    folder: Path
    _known: tuple | None = field(default=None, compare=False, repr=False)    # (numbers, the latest's point), as last read
    _points: dict | None = field(default=None, compare=False, repr=False)    # number -> its point, as last read

    def _state(self):
        """The chain's numbers and its latest save's point, read once and kept until the chain changes (the pause menu
        asks every frame)."""
        if self._known is None:
            try:
                numbers = sorted(int(path.name[:-8]) for path in self.folder.glob('*.json.gz')
                                 if path.name[:-8].isdecimal())         # (not a player's own "copy of 3.json.gz")
            except OSError:
                numbers = []
            latest = None
            if numbers:
                try:
                    latest = self._read(numbers[-1]).get('point')
                except SaveError:
                    latest = None
            self._known = (numbers, latest)
        return self._known

    def numbers(self):
        return list(self._state()[0])

    def _path(self, number):
        return self.folder / f'{number}.json.gz'

    def _read(self, number):
        return read_packed_save(self._path(number))

    def _latest_point(self):
        return self._state()[1]

    def _point_of(self, number):
        """A save's point, read from the head of its file alone (it's written first), so a long chain is quick."""
        with gzip.open(self._path(number), 'rt', encoding='utf-8') as stream:
            head = stream.read(256)
        start = head.index('"point":') + len('"point":')
        return json.loads(head[start:head.index(']', start) + 1])

    def points(self):
        """Each save's point: {number: point} (Rewind from History: which answers can be gone back to)."""
        numbers = self.numbers()
        known = self._points if self._points is not None else {}
        points = {}
        for number in numbers:
            if number in known:
                points[number] = known[number]
                continue
            try:
                points[number] = self._point_of(number)
            except (OSError, ValueError, EOFError, zlib.error):
                continue
        self._points = points
        return dict(points)

    def rewind(self, session, where):
        """Rewind from History (owner, 2026-11-29): the story back at the latest save taken at point `where` (an answered
        choice), or None. As with Undo, the saves after it go and it stays, as the chain's end."""
        target = next((number for number, here in sorted(self.points().items(), reverse=True) if here == list(where)),
                      None)
        if target is None:
            return None
        restored = self._load(session, target)
        for number in [n for n in self.numbers() if n > target]:
            self._path(number).unlink(missing_ok=True)
        self._known = self._points = None
        return restored

    def record(self, session, force=False):
        """Keep a save of `session` if it's at a stop the chain doesn't already end on. True if one was written. With
        `force`, anywhere the story waits (a line too: where Allow Undo was switched on)."""
        if (session.episode_exited or session.pending is None or not (force or is_stop(session.pending))
                or session.pending.name in ARENA_INSIDE or session.pending.name in ENDS
                or session.pending.name in NOT_STOPS or getattr(session, 'ephemeral', False)):
            return False
        here = point(session)
        if self._latest_point() == here:
            return False
        numbers = self.numbers()
        number = numbers[-1] + 1 if numbers else 1
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.folder, prefix='.undo-', delete=False) as raw:
                temporary = Path(raw.name)
                with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=5) as stream:
                    stream.write(json.dumps(dict(point=here, save=session.snapshot()), ensure_ascii=False,
                                            separators=(',', ':')).encode('utf-8'))
            temporary.replace(self._path(number))
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        dropped = numbers[:max(0, len(numbers) + 1 - MOST_SAVES)]
        for old in dropped:
            self._path(old).unlink(missing_ok=True)
        self._known = ([n for n in numbers if n not in dropped] + [number], here)
        if self._points is not None:
            self._points = {n: p for n, p in self._points.items() if n not in dropped}
            self._points[number] = here
        return True

    def settle(self, session):
        """As a story opens: the saves that aren't from its own past go (2026-12-27: with Allow Undo off, or after a Sync,
        Load Save or a crash before the next autosave, the story opened could be another playthrough's or an earlier
        point of this one, and Undo went *forward* to where the chain was). The last save no later than the story as
        opened is searched for by halves, and stays with all before it if its History leads to the session's, or if it's
        too far back for History to say (`out_of_sight`). Otherwise the story is another playthrough's: only what the two
        share stays, unless that's just the episode's very first stop and the story is long past it. With a save that can't
        be read just now, none goes (audit WIP-13: it was taken for another playthrough's)."""
        try:
            self._settle(session)
        except FileInUse as error:
            logging.warning('Undo: %s', error)

    def _settle(self, session):
        numbers = self.numbers()
        keep = self._past_of(session, numbers)[0]
        if keep == len(numbers):
            return
        for number in numbers[keep:]:
            self._path(number).unlink(missing_ok=True)
        self._known = self._points = None

    def further_on(self, session):
        """The latest save here that loads, if it's further on in the playthrough `session` is an earlier point of; else
        None. For a story whose own save is damaged (MenuState.spare_session): the files' dates can mislead, as after a
        clock set back or a copy that didn't keep them (audit FX3-1), and `settle` would then drop the later saves."""
        numbers = self.numbers()
        keep, kept, reached, now = self._past_of(session, numbers)
        latest = next((number for number in reversed(numbers[keep:]) if kept(number) is not None), None)
        if latest is None or kept(latest)[0] <= reached:
            return None
        # (one playthrough: this story leads to that save, or a save past the episode's first stop led to this story)
        if leads_to(now, kept(latest)[1]) or (keep and kept(numbers[keep - 1])[1]):
            return self._read(latest)['save']
        return None

    def _past_of(self, session, numbers):
        """(how many of the saves `numbers` are from `session`'s own past, by `settle`'s rule; what reads one's (progress,
        History); the session's own)."""
        now = [list(entry) for entry in getattr(session, 'history', ())]
        reached = progress(session.scene_loads, [vm.steps_executed for _scene, vm in session.nest_stack]
                           + [session.vm.steps_executed])
        read = {}

        def kept(number):
            """A save's (progress, History), or None for one that can't be read."""
            if number not in read:
                try:
                    save = self._read(number)['save']
                    read[number] = (progress(save.get('scene_loads', 0),
                                             [entry['vm']['steps_executed'] for entry in save.get('nested') or ()]
                                             + [save['vm']['steps_executed']]),
                                    [list(entry) for entry in save.get('history', [])])
                except FileInUse:
                    raise
                except (SaveError, KeyError, IndexError, TypeError, AttributeError):
                    read[number] = None
            return read[number]

        def past(number):
            return kept(number) is not None and kept(number)[0] <= reached

        def belongs(number):
            return past(number) and leads_to(kept(number)[1], now)

        def first_not(test, high):
            """How many of the first `high` saves pass `test`, which the earlier ones do and the later ones don't."""
            low = 0
            while low < high:
                middle = (low + high) // 2
                if test(numbers[middle]):
                    low = middle + 1
                else:
                    high = middle
            return low
        if not numbers:
            return 0, kept, reached, now
        keep = len(numbers) if past(numbers[-1]) else first_not(past, len(numbers) - 1)
        if keep and not belongs(numbers[keep - 1]) and not out_of_sight(now):
            keep = first_not(belongs, keep - 1)
            if keep and len(now) >= HISTORY_SIZE and not kept(numbers[keep - 1])[1]:
                keep = 0        # (only the episode's first stop is left, far behind: Undo would throw the story back to it)
        return keep, kept, reached, now

    def at_latest(self, session):
        """Whether the story sits on the chain's latest save now (its point: a game under way is still on it)."""
        return (bool(self.numbers()) and session is not None and session.pending is not None
                and self._latest_point() == point(session))

    def _load(self, session, number):
        try:
            return Session.from_snapshot(session.resources, self._read(number)['save'])
        except KeyError as error:
            raise SaveError(f'Cannot undo: {error}') from error

    def restart(self, session):
        """The story back at the latest save, which stays (a mini-game under way starts over), or None if it isn't
        sitting on it."""
        if not self.at_latest(session):
            return None
        return self._load(session, self.numbers()[-1])

    def _target(self, session):
        """The save Undo would load, and the ones it deletes first: the latest, unless the story sits on it now."""
        numbers = self.numbers()
        if self.at_latest(session):
            return (numbers[-2] if len(numbers) > 1 else None), numbers[-1:]
        return (numbers[-1] if numbers else None), []

    def can_undo(self, session):
        return self._target(session)[0] is not None

    def undo(self, session):
        """The session Undo goes to, or None. The save it leaves stays, as the chain's end."""
        target, dropped = self._target(session)
        if target is None:
            return None
        restored = None
        for target in [n for n in reversed(self.numbers()) if n <= target]:
            try:
                restored = self._load(session, target)
                break
            except FileInUse:
                raise
            except SaveError as error:      # (a damaged one: the one before it, or every Undo stopped here; audit FXD-4)
                fault = error
                logging.warning('Undo: a save could not be read, so the one before it is next: %s', error)
        if restored is None:
            raise fault
        for number in dropped + [n for n in self.numbers() if n > target]:
            self._path(number).unlink(missing_ok=True)
        self._known = self._points = None
        return restored

    def clear(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        self._known = self._points = None
