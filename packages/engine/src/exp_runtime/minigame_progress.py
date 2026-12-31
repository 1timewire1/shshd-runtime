"""shshd-runtime: the Mini-Games page's scores and games in a progress bundle (ROADMAP 3.81 stage 6; progress_bundle.py):
Endless' bests and runs (arcade.py) and the stories' games kept to play again (replays.py).

A bundle holds them as DATA (`endless`, arcade.json's games; `replays`, the replay list's) and each kept game's save at
`replays/<key>.json.gz`. A restore puts them back as they were; a sync adds what the device lacks and keeps the better of
two bests, so neither side loses a score.

`owner` tests say whose go: an episode id, or ENDLESS (SHS's own, whichever game's art a mini-game uses)."""
import json
from lzma import LZMAError
import re
from zipfile import BadZipFile
import zlib

from .arcade import ArcadeStore
from .mini_games import offered
from .replays import FOLDER, SUFFIX, ReplayStore, mark

# What a damaged member of a ZIP raises as it's read (RuntimeError: one with a password, or packed some other way).
DAMAGED = (BadZipFile, zlib.error, LZMAError, EOFError, RuntimeError)
DATA = 'mini_games.json'
ENDLESS = '*endless'
MEMBER = re.compile(re.escape(FOLDER) + r'/([a-z0-9]+)' + re.escape(SUFFIX))


def everyone(owner_id):
    return True


def collect(directory, owner=everyone, held=()):
    """What a bundle carries: (DATA's contents, [(name in the bundle, file)]), or (None, []) with nothing to carry, or while
    Mini-Games isn't offered (mini_games.py). A game the receiver holds (`held`, ReplayStore.marks) goes without its save, for
    its best alone (audit MINI-7: every sync sent every save again)."""
    if not offered():
        return None, []
    store = ReplayStore(directory)
    replays = {key: entry for key, entry in store.games.items()
               if owner(entry['record']) and (entry.get('way') or store.playable(key))}
    endless = ArcadeStore(directory).games if owner(ENDLESS) else {}
    if not replays and not endless:
        return None, []
    return dict(endless=endless, replays=replays), [
        (f'{FOLDER}/{key}{SUFFIX}', store.path(key)) for key, entry in replays.items()
        if not entry.get('way') and mark(entry) not in held]      # (`way`: one the app can get to by itself)


def is_member(name):
    return name == DATA or MEMBER.fullmatch(name) is not None


def read(bundle):
    """A bundle's DATA, or None for one without (or an older app's)."""
    try:
        data = json.loads(bundle.read(DATA))
    except KeyError:
        return None
    except DAMAGED as error:            # (RecursionError, a RuntimeError, among them: nested too deep)
        raise ValueError('The mini-game scores are damaged') from error
    if not isinstance(data, dict) or not all(isinstance(data.get(key), dict) for key in ('endless', 'replays')):
        raise ValueError('The mini-game scores are damaged')
    return data


def check(bundle):
    """Raise ValueError if a bundle's scores or kept games are damaged: before anything of the library changes."""
    read(bundle)
    for name in filter(MEMBER.fullmatch, bundle.namelist()):
        try:
            bundle.read(name)
        except (*DAMAGED, OSError) as error:
            raise ValueError(f'{name} is damaged') from error


def take(directory, bundle, *, merge, owner=everyone):
    """Put a bundle's (an open ZipFile's) scores and kept games into the library: in place of `owner`'s own, or with
    `merge` in with them. A bundle without any changes nothing."""
    data = read(bundle)
    if data is None:
        return
    if owner(ENDLESS):
        ArcadeStore(directory).take(data['endless'], merge=merge)
    sent = {match[1] for match in map(MEMBER.fullmatch, bundle.namelist()) if match}
    store = ReplayStore(directory)
    if not merge:
        store.forget(*{entry['record'] for entry in store.games.values() if owner(entry['record'])})
    held = set(store.marks())           # (one held here may come without its save: only its best matters)
    store.take({key: entry for key, entry in data['replays'].items()
                if store.good(key, entry) and (key in sent or entry.get('way') or mark(entry) in held) and owner(entry['record'])},
               lambda key: bundle.read(f'{FOLDER}/{key}{SUFFIX}'))
