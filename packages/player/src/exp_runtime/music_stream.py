"""The story's music as `SHSSoundManager` plays it in SHS HD and Cause of Death 1.4.7 (docs/ENGINE_ABI.md, "Music").

- **`playMusic`** (SHS HD `00053830`): ignored while Music is off. The playing cue asked again cancels its fade.
  Another cue fades the playing one out over 1000 ms (`stopMusic(-1)`) and waits as the pending cue.
- **`stopMusic(fade, clear)`** (`00053424`): 0 stops at once. Otherwise the music fades over `fade` ms (0xffff:
  1000), unless it is already fading. Service 81 passes the script's fade; the Music switch passes 1000.
- **`tick`** (`000536d8`): a finished fade unloads the cue. With nothing loaded, the pending cue starts while Music is
  on and is otherwise dropped.
- **The pause menu** (`SHSEngine::storeGameAudio` `0001e6e0` / `restoreGameAudio` `0001e688`). Switching Music on there
  plays the menu's song (desktop.Desktop's pause song); Resume fades it out before the restore.
  - On opening, playing music that is not fading has its state saved (`-[SHSSound save:]` keeps `currentTime`). It
    then fades out over 1000 ms and the pending cue is dropped. Music that is already fading finishes first.
  - Resume waits for that fade, then plays the saved cue from the saved position at full volume while Music is on,
    and drops it otherwise (`restartFromLoad` `000535e8`).

Fades are linear in time (`-[SHSSound getFadeLevel]`). The mixer is pygame's music stream. Whatever a host's mixer lacks
is skipped (the iOS host's `music_volume` command sets its volume).

shshd-runtime: a translated pack can make a cue an intro that runs into a loop (`chain`, the game profile's
TRANSLATED_MUSIC_LOOPS: the X360 prototype's `dont_trust_me` and `dont_trust_me_loop`). The intro plays once with the
loop queued behind it, looping (pygame hands over at the end of the intro); its position counts across both, so the
pause menu resumes in the right one. A host mixer that cannot queue plays the intro alone.

shshd-runtime: SDL_mixer moves an MP3 to a position by decoding it from the start, about 13.5 ms a second of the song on
the g54 (2026-12-10: Resume 50 s into a cue held the screen 0.7 s). So once the pause menu's fade has paused pygame's
own stream, a worker thread moves the paused cue back to the saved position (pygame lets go of the interpreter while
SDL_mixer seeks), and Resume only unpauses it: the same place, without the wait. Resume before the move has finished
waits at most SEEK_WAIT_S for it, then tries again the next frame, the music still held. An intro with a loop, and a
host's mixer, keep the plain restart.
"""
import atexit
import hashlib
from io import BytesIO
import logging
from pathlib import Path
import shutil
import tempfile
import threading
import time
import wave

from . import graphics as pygame
from .audio import mp3_length_ms
from .content import ContentError

FADE_MS = 1000
SEEK_WAIT_S = 0.03      # Resume's longest wait in one frame for the held cue's move to its saved position
LOOP_TRIES = 3          # starts in a row that ended at once before a looping cue is left silent
CUE_FOLDER_PREFIX = 'shshd-music-'
STALE_CUE_FOLDER_S = 86400              # a day: another copy of the player may be using a newer one


class CueFiles:
    """Cues on disk for SDL_mixer's stream, in a temporary folder of this run. From a Python file object the mixer would
    read through Python on its audio thread, holding SDL's audio lock while it waits for the interpreter's. pygame's
    `music.pause` waits for that lock holding the interpreter's: a deadlock, and the player hangs (the owner paused
    during an X360 arena game, 2026-11-01; a WAV reads every audio buffer, so a few dozen pauses were enough)."""

    def __init__(self, base=None):
        self.base = Path(base) if base is not None else None
        self.folder = None
        self.recent = []        # the newest cues' names: an intro and its loop stay

    def path(self, data):
        name = hashlib.blake2b(data, digest_size=16).hexdigest() + '.cue'
        if self.folder is None:
            base = self.base if self.base is not None else Path(tempfile.gettempdir())
            self._clear_stale(base)
            self.folder = Path(tempfile.mkdtemp(prefix=CUE_FOLDER_PREFIX, dir=base))
            atexit.register(shutil.rmtree, self.folder, ignore_errors=True)
        path = self.folder / name
        if not path.exists():
            part = path.with_suffix('.part')
            part.write_bytes(data)
            part.replace(path)
        self.recent = [other for other in self.recent if other != name][-1:] + [name]
        self._clear_old()
        return str(path)

    def _clear_old(self):
        for other in self.folder.iterdir():
            if other.name not in self.recent:
                try:
                    other.unlink()
                except OSError:
                    pass                # still the mixer's (Windows): the next cue tries again

    @staticmethod
    def _clear_stale(base):
        """Folders a closed or killed run left behind."""
        try:
            for folder in base.glob(CUE_FOLDER_PREFIX + '*'):
                if folder.is_dir() and time.time() - folder.stat().st_mtime > STALE_CUE_FOLDER_S:
                    shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


_cue_files = CueFiles()


def cue_source(music, data):
    """What to give `music.load` or `queue` for a cue: a file for pygame's own stream (CueFiles), or the bytes as a stream
    for a host's mixer, which takes them whole, or if no file can be written."""
    if getattr(music, '__name__', '') != 'pygame.mixer_music':
        return BytesIO(data)
    try:
        return _cue_files.path(data)
    except OSError as error:
        logging.warning('Music has no temporary file: %s', error)
        return BytesIO(data)


def audio_length_ms(data):
    """A cue's length (ms): an MP3's, or a WAV's from its header; None if neither tells."""
    if data[:4] == b'RIFF' and data[8:12] == b'WAVE':
        try:
            with wave.open(BytesIO(data)) as clip:
                return clip.getnframes() * 1000 / clip.getframerate()
        except (wave.Error, EOFError):
            return None
    return mp3_length_ms(data)


def stop_fade_ms(argument):
    """`stopMusic`'s fade for a script argument: 0 is at once, 0xffff (-1) is 1000 ms."""
    argument &= 0xffff
    return FADE_MS if argument == 0xffff else argument


class MusicStream:
    def __init__(self):
        self.current = None      # the loaded cue: dict(id, flag, start (s), length (s or None), played (ms))
        self.fade = None         # dict(since, ms, store): a running fade-out; `store` is the pause menu's
        self.pending = None      # (id, flag, opener) waiting for the playing cue's fade to end
        self.stored = None       # the saved position (s) of the cue the pause menu holds
        self.volume = 1.0
        self.paused = False      # the stream is paused (the window lost focus, service 83, or a stored cue)
        self.clock = None        # ticks when the played time was last counted
        self.chain = None        # music_id -> the loop's bytes when the cue is an intro, else None (the host's)
        self.seek = None         # dict(position, thread, ok): the held cue being moved to its saved position (_preseek)

    @property
    def loaded(self):
        return self.current is not None

    @property
    def silent(self):
        """Nothing of the story's music sounds: none loaded, or held/paused."""
        return self.current is None or self.paused

    # ------------------------------------------------------------------ native operations

    def play(self, music_id, flag, opener, now, *, held=False, takes_loop=False):
        """`playMusic` with Music on. `opener(music_id)` returns (MP3 bytes, start in s). `held`: the pause menu is
        open and nothing is playing (a saved game resumed under it, as `SHSEngine::onTick` opens it after a load), so
        the cue waits for Resume instead of starting and fading out. `takes_loop`: this player's, for a translated pack
        that asks for a song already playing, now on repeat. `playMusic` keeps the flag it started with, so the song would
        end and leave silence; here it carries on and repeats (SHS '11's games, whose song the line before may have on)."""
        current = self.current
        if held and current is None:
            self.pending = (music_id, flag, opener)
            return
        if self.stored is not None and current is not None and current['id'] != music_id:
            self._drop_stored()             # (scripts do not run under the pause menu; a load or test can ask)
            current = None
        if current is not None and current['id'] == music_id:
            if self.fade is not None and not self.fade['store']:
                self.fade = None
                self._set_volume(self.volume)
            if takes_loop and flag and not current['flag']:
                current.update(flag=True, loops_in_mixer=False)
            return
        if current is not None:
            if self.fade is None:
                self.fade = dict(since=now, ms=FADE_MS, store=False)
            self.pending = (music_id, flag, opener)
            return
        self._start(music_id, flag, opener, now)

    def stop(self, fade_ms, now):
        """`stopMusic(fade, true)`."""
        self.pending = None
        if self.stored is not None:
            self._drop_stored()             # stopped under the pause menu: nothing to resume
            return
        if self.current is None:
            return
        if fade_ms == 0:
            self._unload()
        elif self.fade is None:
            self.fade = dict(since=now, ms=fade_ms, store=False)

    def update(self, now, *, enabled, menu_open, paused, held_back=False):
        """One frame: the fade, a cue that played out, the pending cue, the pause menu's store/restore and the
        immediate pause (`paused`: focus or service 83). `held_back`: something else is still sounding (the menu's
        song the pause menu played), so the restore waits for silence, as `restoreGameAudio` does."""
        self._count(now)
        if self.fade is not None:
            level = 1 - (now - self.fade['since']) / self.fade['ms'] if self.fade['ms'] > 0 else 0
            if level > 0:
                self._set_volume(self.volume * level)
            elif self.fade['store']:
                self.fade = None
                self._pause_stream(True)
                self._preseek()
            else:
                self._unload(stop=not (self.pending is not None and enabled))     # starting the next cue stops it
        if self.current is not None and self.stored is None and not self.paused and self._finished():
            self._unload()
        if (self.current is not None and self.current['flag'] and self.stored is None and not self.paused
                and self.fade is None):
            if self._stopped():
                self._loop_again(now)
            elif 'again' in self.current:
                self.current.update(ended_early=False, tries=0)     # (it plays after all: _worth_starting)
        if self.current is None and self.pending is not None and not menu_open:
            music_id, flag, opener = self.pending
            self.pending = None
            if enabled:
                self._start(music_id, flag, opener, now)
        if menu_open:
            if self.current is not None and self.stored is None and self.fade is None:
                self.stored = self.position()
                self.pending = None
                if not self.paused:
                    self.fade = dict(since=now, ms=FADE_MS, store=True)
                # A paused stream (an episode left for the main menu and resumed under its pause menu) is silent
                # already: it stays held, rather than playing for its fade.
        elif (self.stored is not None and (self.fade is None or not self.fade['store']) and not held_back
              and self._seek_settled()):
            position, self.stored = self.stored, None
            seek, self.seek = self.seek, None
            if not enabled:
                self._unload()
            elif seek is not None and seek['ok'] and seek['position'] == position and self.current.get('loop') is None:
                # Already there, paused (_preseek): full volume, and the hold below lets it go.
                self._set_volume(self.volume)
                self.current.update(start=position, played=0)
                self.clock = now
            else:
                self._replay(position, now)
        holding = paused or (self.stored is not None and (self.fade is None or not self.fade['store']))
        if self.current is not None and holding != self.paused:
            self._pause_stream(holding)

    def disable(self, now):
        """The Music switch turned off: `setMusicEnabled(false)` -> `stopMusic(-1, true)`. A cue the pause menu holds
        stays held; Resume drops it while Music is still off (`restartFromLoad`)."""
        self.pending = None
        if self.stored is None and self.current is not None and self.fade is None:
            self.fade = dict(since=now, ms=FADE_MS, store=False)

    def set_volume(self, volume):
        self.volume = volume
        if self.fade is None and self.current is not None and not self._seeking():
            self._set_volume(volume)        # (while the held cue moves, Resume sets it: SDL_mixer would wait for the move)

    def reset(self):
        """Forget everything (a new session); the stream is stopped."""
        self._unload()
        self.pending = self.stored = None

    # ------------------------------------------------------------------ position

    def position(self):
        """Where the loaded cue is in its file (s): it starts at `start` and a looping cue restarts at 0. An intro with
        a loop counts on into the loop: intro length + the loop's position."""
        current = self.current
        at = current['start'] + current['played'] / 1000
        length = current['length']
        loop = current.get('loop')
        if loop is not None and length and loop['length'] and at >= length:
            return length + (at - length) % loop['length']
        if current['flag'] and length and at >= length:
            at = (at - length) % length
        return at

    def _count(self, now):
        if self.current is not None and self.clock is not None and not self.paused:
            self.current['played'] += max(0, now - self.clock)
        self.clock = now

    # ------------------------------------------------------------------ mixer

    def _start(self, music_id, flag, opener, now):
        try:
            data, start = opener(music_id)
            loop_data = self.chain(music_id) if self.chain is not None else None
            music = pygame.mixer.music
            music.stop()
            length = audio_length_ms(data)
            loop = None
            if loop_data is not None:
                loop_length = audio_length_ms(loop_data)
                loop = dict(data=loop_data, length=None if loop_length is None else loop_length / 1000)
            self._set_volume(self.volume)
            self._play(data, loop, None if length is None else length / 1000, flag, start)
        except (ContentError, pygame.error, OSError, ValueError) as error:     # the cue is skipped
            logging.warning('Music %s cannot be played: %s', music_id, error)
            self.current = None
            return
        self.current = dict(id=music_id, flag=flag or loop is not None, start=start, played=0,
                            length=None if length is None else length / 1000, data=data, loop=loop)
        self.fade, self.paused, self.clock = None, False, now

    @staticmethod
    def _play(data, loop, length, flag, start):
        """Load and play a cue from `start` (s). With a `loop` (an intro's), the intro plays once with the loop
        queued to repeat behind it, or, from a position past the intro, the loop alone from there."""
        music = pygame.mixer.music
        if loop is None:
            music.load(cue_source(music, data))
            music.play(loops=-1 if flag else 0, start=start)
            return
        if length is not None and start >= length:
            music.load(cue_source(music, loop['data']))
            music.play(loops=-1, start=start - length)
            return
        music.load(cue_source(music, data))
        music.play(loops=0, start=start)
        queue = getattr(music, 'queue', None)
        if queue is not None:
            queue(cue_source(music, loop['data']), loops=-1)

    def _replay(self, position, now):
        current = self.current
        try:
            music = pygame.mixer.music
            self._set_volume(self.volume)
            if current.get('loop') is not None:
                self._play(current['data'], current['loop'], current['length'], True, position)
            else:
                music.play(loops=-1 if current['flag'] else 0, start=position)
        except (pygame.error, OSError, ValueError) as error:
            logging.warning('Music %s cannot resume: %s', current['id'], error)
            self._unload()
            return
        current.update(start=position, played=0)
        self._try_afresh()
        self.paused, self.clock = False, now

    def _preseek(self):
        """The pause menu's fade has paused the held cue: on a worker, move pygame's own stream (not a host's) back to
        the saved position, where Resume unpauses it (the module's docstring). Not an intro with a loop, whose saved
        position may be in another file."""
        music = pygame.mixer.music
        if (self.stored is None or self.current is None or self.current.get('loop') is not None
                or getattr(music, '__name__', '') != 'pygame.mixer_music' or not hasattr(music, 'set_pos')):
            return
        job = dict(position=self.stored, ok=False)

        def move():
            try:
                music.set_pos(job['position'])
                job['ok'] = True
            except (pygame.error, OSError, ValueError) as error:        # (a stream that ended: Resume restarts it)
                logging.info('Music %s stays to be restarted: %s', self.current and self.current.get('id'), error)

        job['thread'] = threading.Thread(target=move, name='music-seek', daemon=True)
        self.seek = job
        job['thread'].start()

    def _seeking(self):
        return self.seek is not None and self.seek['thread'].is_alive()

    def _seek_settled(self):
        """No move running, or it ends within SEEK_WAIT_S (else Resume waits for the next frame)."""
        if self.seek is None:
            return True
        self.seek['thread'].join(SEEK_WAIT_S)
        return not self.seek['thread'].is_alive()

    def _drop_stored(self):
        self.stored = None
        self._unload()

    def _unload(self, *, stop=True):
        if self.current is not None and stop:
            try:
                pygame.mixer.music.stop()
            except pygame.error as error:
                logging.warning('Music cannot stop: %s', error)
        self.current = self.fade = self.seek = None
        self.paused = False

    def _pause_stream(self, pause):
        self.paused = pause
        if not pause:
            self._try_afresh()
        try:
            pygame.pause_music(pause)
        except pygame.error as error:
            logging.warning('Music cannot change pause state: %s', error)

    def _set_volume(self, volume):
        set_volume = getattr(pygame.mixer.music, 'set_volume', None)
        if set_volume is not None:
            try:
                set_volume(volume)
            except pygame.error as error:
                logging.warning('Music volume failed: %s', error)

    def _finished(self):
        if self.current['flag']:
            return False
        return self._stopped()

    @staticmethod
    def _stopped():
        """The mixer has nothing playing (False when it cannot say)."""
        get_busy = getattr(pygame.mixer.music, 'get_busy', None)
        if get_busy is None:
            return False
        try:
            return not get_busy()
        except pygame.error:
            return False

    def _try_afresh(self):
        """A looping cue given up may be started again: the player came back to it."""
        for key in ('again', 'tries', 'ended_early') if self.current is not None else ():
            self.current.pop(key, None)

    @staticmethod
    def _worth_starting(current):
        """Whether to start the ended loop now. By the real clock: a host's own can stand still between two tries (audit FXT-1)."""
        now, length = time.monotonic(), (current['loop']['length'] if current.get('loop') is not None else current['length']) or 2
        last = current.get('again')
        if last is not None and now - last < min(1, length / 2):
            current['ended_early'] = True
            return False
        early, current['ended_early'] = current.get('ended_early'), False
        current['tries'] = current.get('tries', 0) + 1 if early else 0
        if current['tries'] >= LOOP_TRIES:
            if current['tries'] == LOOP_TRIES:
                logging.warning('Music %s cannot be kept playing: silent until the next song, or the next return to it', current['id'])
            current['ended_early'] = True               # (so it stays given up)
            return False
        current['again'] = now
        return True

    looped_again = 0        # how many times a looping cue had to be started again (the log names the first)

    def _loop_again(self, now):
        """A looping cue the mixer let end: started again from where its loop starts. Android's SDL_mixer played the
        word grid's 72 s MP3 (8201, `loops=-1`) once and fell silent (the owner's g54, 2026-10-29); the desktop's
        repeats it. An intro's loop starts after the intro; any other cue at 0. One that ends as soon as it is started can't
        be played (a song the iPad doesn't read, a call): tried again a second later, then left silent (`_worth_starting`)."""
        current = self.current
        if not self._worth_starting(current):
            return
        if not self.looped_again and current.get('loops_in_mixer', True):
            logging.warning('Music %s stopped while looping; started again', current['id'])
        self.looped_again += 1
        intro = current['length'] if current.get('loop') is not None else None
        try:
            self._set_volume(self.volume)
            if intro is not None:
                self._play(current['data'], current['loop'], intro, True, intro)
            else:
                pygame.mixer.music.play(loops=-1, start=0)
        except (pygame.error, OSError, ValueError) as error:
            logging.warning('Music %s cannot loop: %s', current['id'], error)
            self._unload()
            return
        current.update(start=intro or 0, played=0)
        self.clock = now
