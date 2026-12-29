"""Reading the player's own files, where a file that can't be read just now is not a damaged one.

Another program may hold a file for a moment, a cloud folder's may not be on this device, a drive may drop: until 2026-12-29 the
names, trophies and marks, the settings, a save and a story's tree were each taken for damaged then, or for new, and written over
(audit WIP-1 to WIP-4)."""
from pathlib import Path
import time

TRIES, WAIT_S = 4, .15


def read_patiently(path):
    """A file's bytes, tried again for about half a second. FileNotFoundError at once if there's none, else the last OSError."""
    return patiently(lambda: Path(path).read_bytes())


def patiently(act):
    """What `act` returns, tried as `read_patiently` does: a file read, moved or deleted while another program holds it."""
    for left in range(TRIES - 1, -1, -1):
        try:
            return act()
        except FileNotFoundError:
            raise
        except OSError:
            if not left:
                raise
            time.sleep(WAIT_S)
