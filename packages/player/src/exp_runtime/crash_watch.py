"""shshd-runtime: how the app closed last time (ROADMAP 3.82; owner, 2026-12-28), so that after a crash or a freeze its next start
can offer a problem report.

While the app runs, `last-run.json` in its data folder says so, with where the player is. It goes when the app closes in the usual
way. On a phone or an iPad it says "away" while another app is in front, as the system may close an app there at any time. So a
file that still says "running" at the next start is an app that ended by itself, or was closed because it stood still.

`last-crash.txt` beside it is Python's own crash record (faulthandler): where every thread was as the process died, or once the
app hadn't drawn a frame for STILL_S. A C thread writes that one, so it works while the whole of Python is stuck.

No question after the computer restarted or the player signed out (the system closed it then), after an update of the app, or when
Android says the player or an update closed it, unless it stood still. What is asked about waits in `stopped.json` until it is
answered; "No Thanks" drops it, and nothing is asked for QUIET_S."""
import faulthandler
import json
import logging
import os
from pathlib import Path
import sys
import time

RUN_NAME, DUMP_NAME, STOPPED_NAME = 'last-run.json', 'last-crash.txt', 'stopped.json'
RUNNING, AWAY, FAILED = 'running', 'away', 'failed'
CRASHED, FROZE, ENDED = 'crashed', 'froze', 'closed by itself'
STILL_S = 10                        # no frame for this long: the crash record says where the app stands
BEAT_S = 2                          # how often a frame says the app is alive, and where the player is if that changed
QUIET_S = 24 * 3600                 # after "No Thanks"
KEEP_S = 14 * 24 * 3600             # an old one isn't asked about any more
BOOT_SLACK_S = 120                  # two readings of one start of the device can differ by a clock set right in between
DUMP_MOST = 12_000                  # characters of the crash record in a report
STOOD_MOST = 3                      # how often a run logs that it stood still and went on

# Android's ApplicationExitInfo (API 30): why it says a process ended.
EXITS = {1: 'exit', 2: 'signal', 3: 'low memory', 4: 'Java crash', 5: 'native crash', 6: 'not responding', 7: 'failed to start',
         8: 'permission change', 9: 'too much memory or power used', 10: 'closed by the user', 11: 'user stopped',
         12: 'a process it needs died', 13: 'other', 14: 'frozen by the system', 15: 'package changed', 16: 'app updated'}
NOT_OURS = {8, 10, 11, 12, 15, 16}


def boot_time():
    """When the device started, in seconds since 1970; None where it can't be told."""
    try:
        if sys.platform == 'win32':
            import ctypes
            ticks = ctypes.windll.kernel32.GetTickCount64
            ticks.restype = ctypes.c_uint64
            return time.time() - ticks() / 1000
        return time.time() - time.clock_gettime(getattr(time, 'CLOCK_BOOTTIME', time.CLOCK_MONOTONIC))
    except (AttributeError, OSError, ValueError):
        return None


def sign_in():
    """Windows' number for this sign-in, or None elsewhere. (Shut Down keeps the kernel, and so its clock, for a faster start.)"""
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        from ctypes import wintypes
        kernel, security = ctypes.windll.kernel32, ctypes.windll.advapi32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        security.OpenProcessToken.argtypes = wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)
        security.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.POINTER(wintypes.DWORD))
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        token, size, data = wintypes.HANDLE(), wintypes.DWORD(), (ctypes.c_uint64 * 16)()
        if not security.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):       # TOKEN_QUERY
            return None
        try:
            if not security.GetTokenInformation(token, 10, data, ctypes.sizeof(data), ctypes.byref(size)):  # TokenStatistics
                return None
        finally:
            kernel.CloseHandle(token)
        return data[1]                                              # (AuthenticationId, after TokenId)
    except (AttributeError, OSError, ImportError):
        return None


def android_exit(pid):
    """(number, words) of why Android says the process `pid` ended, or None: it is told from Android 11 on."""
    from jnius import autoclass
    if autoclass('android.os.Build$VERSION').SDK_INT < 30:
        return None
    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    manager = activity.getSystemService(autoclass('android.content.Context').ACTIVITY_SERVICE)
    told = manager.getHistoricalProcessExitReasons(None, 0, 5)
    for index in range(told.size()):
        info = told.get(index)
        if info.getPid() == pid:
            number = info.getReason()
            return number, f'{EXITS.get(number, number)}: {info.getDescription() or ""}'.strip(': ')
    return None


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def how_it_ended(run, dump, *, boot, sign, version, exit_reason=None):
    """CRASHED, FROZE or ENDED for the run left behind, or None where nothing went wrong that the player should be asked about."""
    if run.get('state') not in (RUNNING, FAILED):
        return None
    if run['state'] == FAILED:
        return CRASHED
    stood = 'Timeout (' in dump
    if run.get('version') != version or run.get('sign_in') != sign:
        return None
    if boot is not None and isinstance(run.get('boot'), (int, float)) and boot - run['boot'] > BOOT_SLACK_S:
        return None
    if stood:
        return FROZE
    if exit_reason is not None and exit_reason[0] in NOT_OURS:
        return None
    if 'Fatal Python error' in dump or 'Windows fatal exception' in dump or exit_reason is not None and exit_reason[0] in (4, 5):
        return CRASHED
    return ENDED


class CrashWatch:
    """One run's. The host makes it as the app starts, calls `beat` once a frame (Application.tick), `away` and `back` where an app
    can be in the background, and `end` once the app closed in the usual way."""

    def __init__(self, folder, *, why=None):
        from .app_info import runtime_version
        self.folder, self.stopped = Path(folder), None
        self.path, self.dump_path = self.folder / RUN_NAME, self.folder / DUMP_NAME
        self.run = dict(state=RUNNING, version=runtime_version(), pid=os.getpid(), boot=boot_time(), sign_in=sign_in(),
                        began=time.time())
        self.stream, self.beaten, self.stood = None, 0, 0
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._look_back(why)
        except Exception as error:                          # (never what keeps the app from opening)
            logging.warning('How the app closed last time could not be read: %s', error)
        self._write()
        try:
            self.stream = open(self.dump_path, 'wb', buffering=0)
            faulthandler.enable(self.stream)
        except (OSError, ValueError, RuntimeError) as error:
            logging.warning('No crash record this time: %s', error)
        self._arm()

    # -- the run before -----------------------------------------------------------------------------------------------

    def _look_back(self, why):
        run, path = read_json(self.path), self.folder / STOPPED_NAME
        waiting = read_json(path) or {}
        if run is not None:
            try:
                dump = self.dump_path.read_bytes().decode('utf-8', 'replace')
            except OSError:
                dump = ''
            reason = None
            if why is not None and run.get('state') == RUNNING:
                try:
                    reason = why(run.get('pid'))
                except Exception as error:
                    logging.warning('Why the app closed is not told: %s', error)
            ended = how_it_ended(run, dump, boot=self.run['boot'], sign=self.run['sign_in'], version=self.run['version'],
                                 exit_reason=reason)
            if ended is not None:
                logging.warning('The app did not close in the usual way last time: %s%s', ended, f' ({reason[1]})' if reason else '')
                waiting = dict(run, ended=ended, reason=reason and reason[1], dump=dump[-DUMP_MOST:], noted=time.time(),
                               declined=waiting.get('declined'))
                path.write_text(json.dumps(waiting), encoding='utf-8')
        now, declined = time.time(), waiting.get('declined')
        if waiting.get('ended') and now - waiting.get('noted', 0) < KEEP_S and not (declined and 0 <= now - declined < QUIET_S):
            self.stopped = waiting

    def answered(self, *, declined=False):
        """The question about the last run is dealt with: nothing of it is kept but when the player said "No Thanks"."""
        self.stopped = None
        path = self.folder / STOPPED_NAME
        try:
            if declined:
                path.write_text(json.dumps(dict(declined=time.time())), encoding='utf-8')
            else:
                path.unlink(missing_ok=True)
        except OSError as error:
            logging.warning('The answer about the last crash could not be kept: %s', error)

    # -- this run -----------------------------------------------------------------------------------------------------

    def _write(self):
        temporary = self.path.with_suffix('.tmp')
        try:
            temporary.write_text(json.dumps(self.run), encoding='utf-8')
            temporary.replace(self.path)
        except (OSError, TypeError, ValueError):
            pass                                            # (a full disk: no question next time)

    def _arm(self):
        if self.stream is not None:
            try:
                faulthandler.dump_traceback_later(STILL_S, file=self.stream)
            except (OSError, ValueError, RuntimeError):
                pass

    def _disarm(self):
        faulthandler.cancel_dump_traceback_later()

    def _went_on(self):
        """The crash record empty again where the app wrote one and is still here: it stood still for a while, or Windows told of
        an error something else dealt with."""
        if self.stream is None:
            return
        try:
            if not os.fstat(self.stream.fileno()).st_size:
                return
            text = self.dump_path.read_bytes().decode('utf-8', 'replace')
            self.stream.seek(0)
            self.stream.truncate()
        except OSError:
            return
        self.stood += 1
        if 'Timeout (' in text and self.stood <= STOOD_MOST:
            logging.warning('The app drew nothing for over %d s, and went on. It was here:\n%s', STILL_S, text[-2000:])

    def beat(self, app):
        now = time.monotonic()
        if self.run['state'] != RUNNING or now - self.beaten < BEAT_S:
            return
        self.beaten = now
        self._went_on()
        self._arm()
        try:
            place = self.place(app)
        except Exception as error:
            place = dict(screen=f'unknown ({type(error).__name__})')
        if place != self.run.get('place'):
            self.run['place'] = place
            self._write()

    def place(self, app):
        """Where the player is, as a report tells it, and where that story's saves are. Never a name."""
        out = dict(screen=str(getattr(app, 'screen', '')), stage=str(getattr(getattr(app, 'shell', None), 'stage', '') or ''),
                   game=str(getattr(app, 'game_title', '') or ''))
        game, library = getattr(app, 'game', None), getattr(app, 'library', None)
        out['game_id'] = getattr(library, 'game_id', None)
        if library is not None:
            out['library'] = str(library.directory)
        if game is not None:
            record = getattr(game.session.resources, 'record', None) or {}
            out.update(episode=(record.get('titles') or [''])[0], record=record.get('id'), pack=record.get('pack_id'),
                       number=record.get('episode_id'), revision=record.get('revision'), scene=getattr(game.session, 'scene', None),
                       step=getattr(getattr(game.session, 'pending', None), 'name', None))
        return out

    def away(self):
        """Another app is in front, or the screen is off: the system may close the app now, and frames stop."""
        if self.run['state'] == RUNNING:
            self._disarm()
            self._went_on()
            self.run['state'] = AWAY
            self._write()

    def back(self):
        if self.run['state'] == AWAY:
            self.run['state'], self.beaten = RUNNING, 0
            self._write()
            self._arm()

    def failed(self, error):
        """The app is about to end on an error of its own."""
        self.run.update(state=FAILED, error=type(error).__name__)
        self._write()
        self._disarm()

    def end(self):
        """The app closed in the usual way."""
        self._disarm()
        try:
            faulthandler.disable()
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            for path in (self.path, self.dump_path):
                path.unlink(missing_ok=True)
        except OSError as error:
            logging.warning('The mark of a running app could not be taken away: %s', error)


def facts(stopped):
    """What a report says of the run that ended (problem_report.build): its story's facts."""
    from .problem_report import scrubbed
    place = stopped.get('place') if isinstance(stopped.get('place'), dict) else {}
    lasted = round((stopped.get('noted', 0) - stopped.get('began', 0)) / 60)
    out = dict(error=f'The app {stopped["ended"]}{" (" + scrubbed(str(stopped["error"])) + ")" if stopped.get("error") else ""}',
               system_says=scrubbed(str(stopped.get('reason') or '')), last_version=stopped.get('version'),
               episode=place.get('episode'), id=str(place.get('record') or '')[:16], pack=place.get('pack'),
               number=place.get('number'), version=place.get('revision'), scene=place.get('scene'), screen=place.get('step'),
               where=' '.join(filter(None, (place.get('screen'), place.get('stage')))), minutes_since_it_opened=lasted)
    return {key: value for key, value in out.items() if value not in (None, '')}
