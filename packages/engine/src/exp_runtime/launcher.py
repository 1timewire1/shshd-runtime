"""Per-game library locations.

This fork (shshd-runtime) keeps its data under its own name, `APP_NAME`, never the original's "EXP Runtime" (or its
older "SHS Runtime"), and does not look in the original's folders: the two are distinct apps that never open, write
or remember each other's libraries, saves or settings (owner, 2026-10-14)."""
import json
import logging
import os
from pathlib import Path
import sys
import tempfile

from .games import GAMES
from .reading import read_patiently

APP_NAME = 'SHSHD Runtime'


def user_data_directory() -> Path:
    if sys.platform == 'ios':
        return Path.home() / 'Documents' / APP_NAME
    if sys.platform == 'darwin':
        root = Path.home() / 'Library' / 'Application Support'
    elif sys.platform == 'win32':
        root = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local'))
    else:
        root = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local' / 'share'))
    return root / APP_NAME


DEV_MODULES = 'dev-modules'


def install_dev_modules():
    """shshd-runtime: with the test channel switched on by the hidden settings key (`test_channel`), the data folder's
    `dev-modules` (laid out as `exp_runtime/NAME.py`) goes first on the module path, so a module copied there by the
    channel's `put` is loaded in place of the app's own: a change tried on a device without a new build (owner,
    2026-11-12, for iOS). Called by a host before it imports the app; True when installed. Nothing happens without the
    key or the folder."""
    import json
    folder = user_data_directory() / DEV_MODULES
    try:
        settings = json.loads((user_data_directory() / 'settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    from .channel_gate import channel_key_port
    if not folder.is_dir() or channel_key_port(settings.get('test_channel') if isinstance(settings, dict) else None) is None:
        return False
    logging.warning('Test channel: modules load from %s first', DEV_MODULES)
    # A copy that doesn't compile would stop the app before its window draws (on the iPad: a black screen and no
    # channel to fix it with, 2026-11-12): it is set aside as NAME.py.broken, and the app's own module loads.
    for path in folder.rglob('*.py'):
        try:
            compile(path.read_bytes(), str(path), 'exec')
        except (SyntaxError, ValueError, OSError) as error:
            logging.warning('dev-modules: %s set aside: %s', path.name, error)
            try:
                path.replace(path.with_name(path.name + '.broken'))
            except OSError:
                pass
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    # A regular package already loaded (exp_runtime.platforms, when its iOS host calls this) finds its modules only on its
    # own __path__: dev-modules' copy of the package's folder goes first there too.
    for name, module in list(sys.modules.items()):
        if name.startswith('exp_runtime.') and isinstance(getattr(module, '__path__', None), list):
            overlay = folder.joinpath(*name.split('.'))
            if overlay.is_dir() and str(overlay) not in module.__path__:
                module.__path__.insert(0, str(overlay))
    # A module the app imported before this ran (games.py imports each game's profile.py when the launcher loads, 2026-11-15:
    # the iPad kept its own SHS profile, so Surviving Hollywood lost its frame and its catch art) is loaded again from its
    # copy, in the order the app first imported them. This module itself can't be: it is the one running.
    import importlib
    for name, module in list(sys.modules.items()):
        if not name.startswith('exp_runtime.') or name == __name__ or getattr(module, '__path__', None) is not None:
            continue
        copy = folder.joinpath(*name.split('.')).with_suffix('.py')
        if copy.is_file() and Path(getattr(module, '__file__', None) or '') != copy:
            try:
                importlib.reload(module)
            except Exception as error:      # (its own copy stays loaded: as before this step)
                logging.warning('dev-modules: %s not reloaded: %s', name, error)
    return True


def library_locations():
    root = user_data_directory()
    locations = {}
    for directory in (root,):
        try:
            data = json.loads(read_patiently(directory / 'launcher.json').decode('utf-8'))
            if not isinstance(data, dict):
                continue
            if data.get('version') == 1:
                entries = {'shs': data.get('library')}
            elif data.get('version') == 2 and isinstance(data.get('libraries'), dict):
                entries = data['libraries']
            else:
                continue
            for game, path in entries.items():
                if game not in GAMES or not isinstance(path, str):
                    continue
                candidate = Path(path)
                if sys.platform == 'ios':
                    if candidate.is_absolute() or '..' in candidate.parts:
                        continue
                    candidate = root / candidate
                if candidate.is_absolute():
                    locations[game] = candidate
        except (OSError, ValueError):
            continue
    return locations


def locations_unread():
    """Whether launcher.json is there but can't be read just now: a library kept in a folder of its own isn't found then."""
    try:
        read_patiently(user_data_directory() / 'launcher.json')
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return False


def default_library(game='shs') -> Path:
    if game not in GAMES:
        raise ValueError(f'Unknown game: {game}')
    root = user_data_directory()
    kept = library_locations().get(game)
    if kept is not None and ((kept / 'library.json').is_file() or not (root / 'libraries' / game / 'library.json').is_file()):
        return kept
    # (A data folder moved to another computer or account names its libraries by their old path: the one at the usual place in
    # it is the player's. The entry stays, for a library on a drive that is away. Audit WIP-14.)
    if kept is not None:
        return root / 'libraries' / game
    if game == 'shs' and sys.platform != 'ios':
        # Preserve both source-checkout and installed-app libraries in place.
        if not getattr(sys, 'frozen', False) and Path('.shs-library/library.json').is_file():
            return Path('.shs-library').resolve()
        for candidate in (root / 'library',):
            if (candidate / 'library.json').is_file():
                return candidate
    return root / 'libraries' / game


def remember_library(directory, game='shs'):
    if game not in GAMES:
        raise ValueError(f'Unknown game: {game}')
    root = user_data_directory()
    root.mkdir(parents=True, exist_ok=True)
    try:
        read_patiently(root / 'launcher.json')
    except FileNotFoundError:
        pass
    except OSError as error:
        # (written anew, it forgot where the other game's library is: audit WIP-13)
        logging.warning('launcher.json could not be read, so it stays as it is: %s', error)
        return
    locations = library_locations()
    locations[game] = Path(directory).resolve()
    if sys.platform == 'ios':
        # Documents move with the app container. Store paths relative to the
        # shared library root, never the current installation's UUID.
        locations = {key: path.resolve().relative_to(root.resolve()).as_posix() for key, path in locations.items()}
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root,
                                         prefix='.launcher-', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(dict(version=2, libraries={key: str(path) for key, path in locations.items()}), stream)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(root / 'launcher.json')
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
