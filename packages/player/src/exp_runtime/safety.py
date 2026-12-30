"""The app's safety net and its log file.

An error nobody expected used to end the app: each place that turns errors into a message lists the types it knows, and
anything else reached the main loop. The hosts (Application.run, the Android and iOS hosts) now make their three calls
into the app through Application.guarded, which shows a message, or stops the story on its "Playback paused" page, and
keeps the app open. The error itself goes to the log, with where it happened.

The log is one file in the app's data folder (iOS: its Documents, which the Files app shows): warnings and errors only.
It can hold the names of episodes and files, so it stays on the device: only Report a Problem's Send (problem_report.py), pressed
by the player, passes its end on, with the user's folders taken out."""
import logging
from pathlib import Path
import sys
import threading

LOG_NAME = 'shshd-runtime.log'
LOG_LIMIT = 2 * 1024 * 1024

# What the player reads. The error's own words go to the log.
UNEXPECTED = "Something went wrong, and that didn't finish. You can tell us with Report a Problem."
RESCUED = "Something went wrong with that screen, so the app came back here. You can tell us with Report a Problem, in Options."
STORY_STOPPED = "Something went wrong, and the story can't go on from here."
REPORT_IT = 'A report would help us find out why.'
STORY_KEPT = 'Nothing you saved is lost: from the Main Menu, Continue goes back to your last save.'

# A frame's call that fails this many times in a row gives up the screen (Application.rescue), then the app: a window
# that can neither be used nor closed would be worse than one that closes and leaves its reason in the log.
RESCUE_AFTER, CLOSE_AFTER = 3, 6


class LogFile(logging.Handler):
    """Appends each record and closes the file again: warnings are rare, and nothing stays open. Past LOG_LIMIT the file starts
    afresh and the one before is .log.old, so an error that comes back at every frame can't fill the disk, and a run of days
    still logs its last (audit REP-15)."""

    def __init__(self, path):
        super().__init__(logging.WARNING)
        self.path, self.written = path, 0
        self.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))

    def emit(self, record):
        try:
            if self.written > LOG_LIMIT:
                self.written = 0
                self.path.replace(self.path.with_suffix('.log.old'))
            text = self.format(record) + '\n'
            self.written += len(text)
            with open(self.path, 'a', encoding='utf-8', errors='backslashreplace') as stream:
                stream.write(text)
        except (OSError, ValueError, TypeError):
            pass                                        # (a full disk, a folder that can't be written: never the app)


def install_log(directory):
    """The log in `directory`, so a tester can send what went wrong. One file, started afresh once it passes LOG_LIMIT
    (the one before is kept as .log.old). Returns its path."""
    path = Path(directory) / LOG_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() and path.stat().st_size > LOG_LIMIT:
            path.replace(path.with_suffix('.log.old'))
    except OSError:
        pass
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, 'runtime_log', False):          # one log at a time: the newest host's
            root.removeHandler(handler)
    handler = LogFile(path)
    handler.runtime_log = True
    root.addHandler(handler)
    if root.level > logging.WARNING or root.level == logging.NOTSET:
        root.setLevel(logging.WARNING)
    return path


def install_hooks():
    """What still ends the app, or a thread of it, is written to the log first."""
    before, thread_before = sys.excepthook, threading.excepthook

    def ended(kind, error, trace):
        if issubclass(kind, Exception):
            logging.critical('The app stopped', exc_info=(kind, error, trace))
        before(kind, error, trace)

    def thread_ended(args):
        if args.exc_type is not None and issubclass(args.exc_type, Exception):
            logging.error('Thread %s stopped', getattr(args.thread, 'name', '?'),
                          exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
        thread_before(args)

    sys.excepthook, threading.excepthook = ended, thread_ended
