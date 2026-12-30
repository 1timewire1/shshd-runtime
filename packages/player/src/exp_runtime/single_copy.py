"""One copy of the desktop app at a time for each data folder (owner, 2026-12-28; audit PLAT-10).

Each copy holds the settings, names, trophies and read lines in memory and writes the whole file when something changes, so
of two open at once the last to write quietly undid the other's. The second shows a message and closes. The copy that runs
holds a lock on a file in its data folder; the system drops the lock however that copy ends, a crash included, so none is
ever left behind. Copies with data folders of their own (the Sync test's two players) don't meet."""
import logging
import os
from pathlib import Path
import time

from .launcher import APP_NAME

LOCK_NAME = 'shshd-runtime.lock'
CLOSING_S = 3           # a copy just closed may still be saving: the new one waits this long for it
MESSAGE = (f'{APP_NAME} is already open. Two copies at once would save over each other, so this one will close.\n\n'
           "If you can't find its window, restart your computer, then open it again.")


class AlreadyOpen(Exception):
    pass


def hold(directory, *, wait_s=CLOSING_S):
    """The open lock file, to keep for as long as the app runs, or None where there's no locking (a folder that can't be
    written, a drive without locks): the app opens all the same. Raises AlreadyOpen when another copy has it."""
    path = Path(directory) / LOCK_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        stream = open(path, 'a+b')
    except OSError as error:
        logging.warning('No lock on the data folder: %s', error)
        return None
    until = time.monotonic() + wait_s
    while True:
        try:
            _lock(stream)
            return stream
        except PermissionError:                     # (Windows: held)
            held = True
        except BlockingIOError:                     # (elsewhere: held)
            held = True
        except OSError as error:                    # (this drive has no locks)
            logging.warning('No lock on the data folder: %s', error)
            held = False
        if not held or time.monotonic() >= until:
            stream.close()
            if held:
                raise AlreadyOpen
            return None
        time.sleep(0.1)


def _lock(stream):
    if os.name == 'nt':
        import msvcrt
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)         # (past the file's end is allowed: it stays empty)
    else:
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def tell():
    """Say so in the system's own message box; there is no window of the app yet. In a run without a screen, only the log."""
    logging.warning(MESSAGE)
    if os.environ.get('SDL_VIDEODRIVER') == 'dummy':
        return
    try:
        if os.name == 'nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, MESSAGE, APP_NAME, 0x10040)      # (information, brought to the front)
        else:
            import pygame
            pygame.display.init()       # (without it, on Windows at least, pygame's box never came up and never returned)
            pygame.display.message_box(APP_NAME, MESSAGE)
    except Exception as error:                      # (no way to show it: it closes all the same)
        logging.warning('Could not show that message: %s', error)
