"""Progress bundles (Data Management, owner 2026-10-30): a library's saved games, Decision Trees and names in one zip.

An episode's id is its file's SHA-256, the same in every library imported from that file, and every saved game and
tree is named by it; so a bundle restores into any library of the same game, and progress for an episode the library
lacks waits there until the episode is added. Back Up / Restore Progress write and read bundles; LAN sync sends one
and merges it (`merge_bundle`: each episode it holds replaces that episode's saves and tree, the rest stay).

A bundle holds `manifest.json` (what it is and what it holds), `player.json` (the library's name tables, its warp
lock and its finished episodes, PLAYER_KEYS) and the library's own progress files (FOLDERS and FILES), at their paths
in the library. Options (shared by both games, in the app's settings.json) are in `options.json` only when a sync put
them there: its backup of what it would overwrite, or what it sends. The Mini-Games page's scores and the games kept
to play again go as minigame_progress.py's own members.
"""
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import uuid
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from . import minigame_progress
from .minigame_progress import DAMAGED

FORMAT, VERSION = 'shshd-progress', 1
# shshd-runtime (owner, 2026-12-09; ROADMAP 3.69): a game's own backup (Back Up Progress in a game: its `scope`, the
# chooser key, in the manifest) is version 2, so an app from before them refuses it ("made by a newer version") rather
# than restoring it as a whole library's, every other game's names cleared. A library's whole backup stays version 1.
GAME_VERSION = 2
# One with mini-games (minigame_progress.py; 2026-12-25) is version 3, whole or a game's: an app from before them refuses
# files it doesn't know, and says it's from a newer version rather than that it's damaged.
MINI_GAMES_VERSION = 3
VERSIONS = (VERSION, GAME_VERSION, MINI_GAMES_VERSION)
MANIFEST, PLAYER, OPTIONS = 'manifest.json', 'player.json', 'options.json'
FOLDERS = ('saves', 'dtsaves', 'dtview')
FILES = ('dtview_tree.json',)
PLAYER_KEYS = ('names', 'name_sets', 'names_split', 'stores', 'warp_unlocked', 'finished', 'trophies', 'chapter_trophies', 'played', 'read_lines',
               'favorites')
# A progress file's path in the library: a file of FOLDERS (Decision Tree scenes one folder deeper), or FILES.
MEMBER = re.compile(r'(?:saves|dtsaves|dtview)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?|dtview_tree\.json')
SAVE_SUFFIXES = ('.shs-auto.json', '.shs-save.json')
SHARED_TREE = '*tree'     # member_episode's name for Football Star's tree (not one episode id's)
MAX_DATA = 1 << 24          # a bundle's own lists (its manifest, names, options, mini-game scores): far past any real one
MAX_FILE = 1 << 26          # one saved game or tree file (a save past 8 MB is refused when it's opened)
NAMES = ('names', 'name_sets', 'names_split', 'stores')     # PLAYER_KEYS' names and choices; the rest are marks


class BundleError(ValueError):
    pass


class NewerBundle(BundleError):
    """A backup of a version this one doesn't read; `manifest`: what it says of itself, unchecked."""
    def __init__(self, path, manifest):
        super().__init__(f'{Path(path).name} was made by a newer version of this app')
        self.manifest = manifest


def _read(bundle, name, limit):
    """A member's bytes, checked; KeyError without it, BundleError when it's damaged or past `limit` (audit SYNC-7 and SYNC-8,
    2026-12-28: a damaged one closed the app)."""
    info = bundle.getinfo(name) if isinstance(name, str) else name
    if info.file_size > limit:
        raise BundleError(f'The backup holds a file too large to be its own: {info.filename}')
    try:
        return bundle.read(info)
    except DAMAGED as error:
        raise BundleError('The backup is damaged') from error


def _data(bundle, name):
    """A member's JSON; KeyError without it, ValueError when it isn't JSON."""
    try:
        return json.loads(_read(bundle, name, MAX_DATA))
    except RecursionError as error:
        raise ValueError(f'{name} is nested too deep') from error


def _well_formed(manifest):
    """Whether what the app shows and sorts by in a bundle's manifest is of the right kind."""
    def texts(entry, *keys):
        return all(isinstance(entry.get(key, ''), str) for key in keys)
    saved = manifest.get('saved', [])
    return (texts(manifest, 'created', 'note', 'title', 'scope') and isinstance(saved, list)
            and all(isinstance(entry, dict) and texts(entry, 'id', 'title') for entry in saved))


def _remove(path):
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def progress_files(directory):
    """The library's progress files: [(path in the library, file)]."""
    directory = Path(directory)
    files = [(name, directory / name) for name in FILES if (directory / name).is_file()]
    for name in FOLDERS:
        if (directory / name).is_dir():
            files += [(path.relative_to(directory).as_posix(), path) for path in sorted((directory / name).rglob('*'))
                      if path.is_file()]
    # An episode's undo chain (undo.py, saves/<id>.shs-undo/) is this device's working state: never synced or backed up.
    return [(name, path) for name, path in files if MEMBER.fullmatch(name) and '.shs-undo/' not in name]


def _unpack(bundle, members, stage, mtimes=None):
    """Write a bundle's progress files ({ZipInfo: path in the library}) under `stage`, each with its own date. Continue
    opens the newer of an episode's autosave and Save Progress slot by their dates: all dated as written, the slot always
    looked newer, and the next autosave replaced the game further on (2026-12-27). Written oldest first, for storage that
    won't take a date."""
    if sum(info.file_size for info in members) > shutil.disk_usage(stage).free:
        raise BundleError('There is not enough free space for the saved games')
    dates = _dates(members, mtimes)
    for info in sorted(members, key=lambda info: (dates[info], not info.filename.endswith(SAVE_SUFFIXES[1]))):
        target = stage / members[info]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_read(bundle, info, MAX_FILE))
        try:
            os.utime(target, ns=(dates[info], dates[info]))
        except (OSError, OverflowError):
            pass


OLDEST = 315532800 * 10 ** 9        # (1980: a member without a date, which must not look like the newest)


def _dates(members, mtimes=None):
    """{ZipInfo: when it was written, in nanoseconds}: the manifest's `mtimes`, else (a bundle from before 2026-12-28) the
    ZIP's own date, which is local time to two seconds: the night the clocks go back it had two saves in the wrong order.
    None is past now, and those that were (the other device's clock is ahead) keep their order (audit REL-7)."""
    mtimes = mtimes if isinstance(mtimes, dict) else {}
    dates = {}
    for info in members:
        when = mtimes.get(info.filename)
        if type(when) is not int or not 0 < when < 1 << 62:
            try:
                when = int(datetime(*info.date_time).timestamp()) * 10 ** 9
            except (OSError, OverflowError, ValueError):
                when = OLDEST           # (a date no calendar has, or one this system can't count)
        dates[info] = when
    limit, kept = time.time_ns(), {}
    for when in sorted(set(dates.values()), reverse=True):
        kept[when] = min(when, limit)
        if when > limit:
            limit -= 10 ** 7
    return {info: kept[when] for info, when in dates.items()}


def newer_copies(episodes):
    """{an older build's id: the id of the copy that carries it} of a library's episode records: the older build's saves
    play on in that copy (its `carries`), so a bundle's progress for the one is put where the other looks for it."""
    held = {record['id'] for record in episodes}
    return {old: record['id'] for record in episodes for old in record.get('carries') or () if old not in held}


def _places(members, into):
    """{ZipInfo: its path in the library}: its own, or for an older build's (`into`: newer_copies) the newer copy's, unless
    the bundle has that copy's own as well. Of two older builds' the later saved."""
    dates = _dates(members)
    places = {info: info.filename for info in members}
    def kind(info):
        return info.filename.startswith('saves/')
    taken = {(kind(info), member_episode(info.filename)): None for info in members}
    for info in sorted(members, key=dates.get, reverse=True):
        old = member_episode(info.filename)
        new = (into or {}).get(old)
        if new is not None and taken.setdefault((kind(info), new), old) == old:
            folder, name = info.filename.split('/', 1)
            places[info] = f'{folder}/{new}{name[len(old):]}'
    return places


def _swap_in(directory, stage, names, gone):
    """Put the unpacked files `names` in place from `stage` and take out the library's that `gone` tests. The new go in over
    the old first, so an app ended half way leaves every episode a save; an error puts the old back (audit SYNC-14,
    2026-12-28: the old went first, and a full disk left neither)."""
    old = stage / '.old'
    before = {name: file for name, file in progress_files(directory) if name in names or gone(name)}
    for name in before:
        (old / name).parent.mkdir(parents=True, exist_ok=True)
        if name in names:
            shutil.copyfile(before[name], old / name)
            try:
                shutil.copystat(before[name], old / name)
            except OSError:
                pass                                                   # a storage that takes no date still takes the save
    done = []
    try:
        for name in names:
            target = directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            (stage / name).replace(target)
            done.append(name)
        for name, file in before.items():
            if name not in names:
                file.replace(old / name)
                done.append(name)
    except BaseException:
        for name in done:
            if name in before:
                (old / name).replace(directory / name)
            else:
                (directory / name).unlink(missing_ok=True)
        raise


def _take_mini_games(directory, bundle, **how):
    """The mini-game scores, once the saves are in: one that can't be written doesn't undo them."""
    try:
        minigame_progress.take(directory, bundle, **how)
    except (*DAMAGED, OSError, ValueError) as error:
        logging.warning('Could not take the mini-game scores: %s', error)


def _tidy_trees(directory):
    for folder in (directory / 'dtsaves').glob('*') if (directory / 'dtsaves').is_dir() else ():
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def saved_ids(names):
    """The episodes with a saved game, from progress file paths."""
    return sorted({name.split('/', 1)[1].split('.', 1)[0] for name in names
                   if name.startswith('saves/') and name.endswith(SAVE_SUFFIXES)})


def member_episode(name):
    """Whose progress a progress file is: an episode id, SHARED_TREE (Football Star's tree: the library's top-level
    tree file and scenes), or None."""
    parts = name.split('/')
    if name == 'dtview_tree.json' or (parts[0] == 'dtsaves' and len(parts) == 2):
        return SHARED_TREE
    if parts[0] == 'saves' or (parts[0] == 'dtview' and len(parts) == 2):
        return parts[1].split('.', 1)[0]
    if parts[0] == 'dtsaves':
        return parts[1]
    return None



# shshd-runtime (audit FX3-2, 2026-12-30): what tells one library's backups from another's of the same game, in the one
# Backups folder. The library's own, never synced or restored: {id, folder}, the folder it was in when it was given it.
LIBRARY_ID = 'library_id.json'


def library_id(directory):
    """The library's own id, made the first time it's asked for; None if it can't be read or kept. A copy of a library's
    folder gets one of its own, and so does one moved, which can't be told from a copy of a folder since gone (audit FX3-7): the
    backups it made before then stay. An iPad's folder has another path after each update, and keeps its."""
    directory = Path(directory).resolve()

    def read(folder):
        try:
            held = json.loads((folder / LIBRARY_ID).read_text(encoding='utf-8'))
        except (FileNotFoundError, NotADirectoryError, ValueError):
            return {}
        return held if isinstance(held, dict) and all(isinstance(held.get(key), str) for key in ('id', 'folder')) else {}
    try:
        held = read(directory)
        if held and held['folder'] == str(directory):
            return held['id']
        if sys.platform != 'ios':
            held = {}
        made = dict(id=held.get('id') or uuid.uuid4().hex, folder=str(directory))
        temporary = directory / f'.library-id-{uuid.uuid4().hex}'
        try:
            temporary.write_text(json.dumps(made, ensure_ascii=False), encoding='utf-8')
            temporary.replace(directory / LIBRARY_ID)
        finally:
            temporary.unlink(missing_ok=True)
        return made['id']
    except OSError as error:
        logging.warning('The library has no id of its own: %s', error)
        return None


def write_bundle(directory, game, player, titles, target, *, note='', keep=None, options=None, scope=None,
                 mini_games=None, held=(), library=None):
    """Write the library's progress to `target` (a .zip, replaced whole); returns its manifest. `player` is the
    library's player.json data (PLAYER_KEYS are kept), `titles` {episode id: title} names the saved episodes. `keep`
    (a test of a progress file's path) leaves the others out; `options` (the shared options) go in `options.json`.
    `scope`: dict(key, title, packs) of the game the bundle is the own backup of (ROADMAP 3.69), with `keep` its files:
    a version 2 bundle, restored to that game alone (restore_part). `mini_games` (minigame_progress' owner test) says whose
    mini-game scores and replays go; without it, a whole library's backup has them all and any other none. `held`: the
    marks of the replays a sync's receiver holds, whose saves stay out (ReplayStore.marks). `library`: its library_id, in
    a backup made here (drop_old_backups)."""
    if mini_games is None and keep is None and scope is None:
        mini_games = minigame_progress.everyone
    mini, mini_files = minigame_progress.collect(directory, mini_games, held) if mini_games is not None else (None, [])
    files = [(name, path) for name, path in progress_files(directory) if keep is None or keep(name)]
    names = [name for name, _ in files]
    saved = saved_ids(names)
    # (`created` to the microsecond: two backups in one second, a restore's "(before restore)" one among them, listed
    # newest first by it; to the second they tied, and so did Windows' file times. v1.1.1, 2026-11-22.)
    manifest = dict(format=FORMAT, version=VERSION, game=game, created=datetime.now().isoformat(timespec='microseconds'),
                    note=note, saved=[dict(id=key, title=titles.get(key, '')) for key in saved],
                    trees=sum(1 for name in names if name.endswith('.json.gz')),
                    names=len(player.get('names', {})) + sum(len(table) for table in player.get('name_sets', {}).values()),
                    mtimes={name: path.stat().st_mtime_ns for name, path in files if name.endswith(SAVE_SUFFIXES)})
    if scope is not None:
        manifest.update(version=GAME_VERSION, scope=scope['key'], title=scope['title'], packs=sorted(scope['packs']))
    elif keep is not None:
        manifest['partial'] = True      # some of the library's progress only (a sync's backup): restored by merging
    if library is not None:
        manifest['library'] = library
    if mini is not None:
        manifest.update(version=MINI_GAMES_VERSION, mini_games=len(mini['endless']) + len(mini['replays']))
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.progress-', suffix='.zip', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        # A file dated before 1980 is written as of 1980 (ZIP can't say earlier): a g54's restored saves were dated 1970, and
        # Back Up Progress and every sync from it failed (2026-11-24).
        with ZipFile(temporary, 'w', ZIP_DEFLATED, strict_timestamps=False) as bundle:
            bundle.writestr(MANIFEST, json.dumps(manifest, indent=2, ensure_ascii=False))
            bundle.writestr(PLAYER, json.dumps({key: player[key] for key in PLAYER_KEYS if key in player},
                                               ensure_ascii=False))
            if options is not None:
                bundle.writestr(OPTIONS, json.dumps(options, ensure_ascii=False))
            if mini is not None:
                bundle.writestr(minigame_progress.DATA, json.dumps(mini, ensure_ascii=False))
            for name, path in files + mini_files:
                bundle.write(path, name)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return manifest


def find_backups(folders, read, wanted):
    """The backups in `folders`, newest first: ([(file, manifest)] of those `read` (read_manifest, read_backup) reads and
    `wanted(manifest)` takes, the same of those a newer version of the app made). Any other file there is passed over."""
    found, newer, seen = [], [], set()
    for folder in folders:
        for path in sorted(folder.glob('*.zip')) if folder.is_dir() else ():
            if path.resolve() in seen:
                continue
            seen.add(path.resolve())
            try:
                manifest, into = read(path), found
            except NewerBundle as error:
                manifest, into = error.manifest, newer
            except BundleError:
                continue
            if wanted(manifest):
                into.append((path, manifest))

    def when(item):
        created = item[1].get('created')
        return created if isinstance(created, str) else '', item[0].stat().st_mtime_ns
    return sorted(found, key=when, reverse=True), sorted(newer, key=when, reverse=True)


# shshd-runtime (owner, 2026-12-29): the backups the app makes by itself, before a sync or a restore, of which the newest of
# each library's games' are kept. By their own file name, so that one a player renamed to keep is theirs.
AUTOMATIC = re.compile(r'.+ \d{4}-\d\d-\d\d \d{6} \((before sync|before restore)\)\.zip')
AUTOMATIC_KEPT = 10


def drop_old_backups(made, manifest, restoring=None):
    """Delete the oldest of the automatic backups of `made`'s library and game (a game's own, or the library's whole ones)
    beside it, past AUTOMATIC_KEPT; never `made`, nor `restoring`, a backup about to be put back. A backup the player made
    stays, another library's, one that doesn't say whose it is (made before library_id), and one that can't be read or
    deleted."""
    if not manifest.get('library'):
        return
    whose = lambda other: (other.get('library'), other.get('game'), other.get('scope'))
    spared = {Path(path).resolve() for path in (made, restoring) if path is not None}
    kept = []
    for path in Path(made).parent.glob('*.zip'):
        try:
            if AUTOMATIC.fullmatch(path.name) and path.resolve() != Path(made).resolve():
                other = read_manifest(path)
                if other.get('note') in ('before sync', 'before restore') and whose(other) == whose(manifest):
                    kept.append((str(other.get('created')), path))
        except (OSError, BundleError):
            continue
    for _, path in sorted(kept, key=lambda item: item[0], reverse=True)[AUTOMATIC_KEPT - 1:]:
        if path.resolve() in spared:
            continue
        try:
            path.unlink()
        except OSError as error:
            logging.warning('Could not delete the old backup %s: %s', path.name, error)


def read_manifest(path):
    """A bundle's manifest, checked; BundleError if it is not a progress bundle this version reads."""
    try:
        with ZipFile(path) as bundle:
            manifest = _data(bundle, MANIFEST)
    except (OSError, KeyError, BadZipFile, ValueError) as error:
        raise BundleError(f'Not a progress backup: {Path(path).name}') from error
    if not isinstance(manifest, dict) or manifest.get('format') != FORMAT:
        raise BundleError(f'Not a progress backup: {Path(path).name}')
    if manifest.get('version') not in VERSIONS:
        raise NewerBundle(path, manifest)
    if not _well_formed(manifest):
        raise BundleError(f'{Path(path).name} is damaged')
    return manifest


def _checked(bundle, game):
    """A bundle's manifest, its progress files (ZipInfo) and its player.json data, every path checked first."""
    try:
        manifest = _data(bundle, MANIFEST)
    except (KeyError, ValueError) as error:
        raise BundleError('Not a progress backup') from error
    if not isinstance(manifest, dict) or manifest.get('format') != FORMAT or manifest.get('version') not in VERSIONS:
        raise BundleError('Not a progress backup this version reads')
    if not _well_formed(manifest):
        raise BundleError('The backup is damaged')
    if manifest.get('game') != game:
        raise BundleError('That backup is of the other game')
    members = [info for info in bundle.infolist() if not info.is_dir()
               and info.filename not in (MANIFEST, PLAYER, OPTIONS) and not minigame_progress.is_member(info.filename)]
    for info in members:
        if not MEMBER.fullmatch(info.filename) or any(part in ('.', '..') for part in info.filename.split('/')):
            raise BundleError(f'The backup holds an unexpected file: {info.filename}')
    try:
        player = _data(bundle, PLAYER)
    except (KeyError, ValueError) as error:
        raise BundleError('The backup has no names') from error
    if not isinstance(player, dict):
        raise BundleError('The backup has no names')
    try:
        minigame_progress.check(bundle)
    except ValueError as error:
        raise BundleError('The backup\'s mini-game scores are damaged') from error
    return manifest, members, {key: player[key] for key in PLAYER_KEYS if key in player}


def bundle_options(path):
    """The options a bundle carries (a dict), or None."""
    with ZipFile(path) as bundle:
        try:
            options = _data(bundle, OPTIONS)
        except KeyError:
            return None
        except ValueError as error:
            raise BundleError('The backup\'s options are damaged') from error
    return options if isinstance(options, dict) else None


def replaced_by(names):
    """A test of a library's progress file: whether merging a bundle of progress files `names` replaces it. An episode's
    saved games go when the bundle has saved games of it; its tree files when the bundle has tree files of it."""
    saves = {member_episode(name) for name in names if name.startswith('saves/')}
    trees = {member_episode(name) for name in names if not name.startswith('saves/')}
    return lambda name: member_episode(name) in (saves if name.startswith('saves/') else trees)


def overwritten(path, into=None):
    """A `keep` test for write_bundle: the progress files that merging the bundle at `path` would replace (`into`:
    newer_copies)."""
    with ZipFile(path) as bundle:
        return replaced_by(_places([info for info in bundle.infolist() if MEMBER.fullmatch(info.filename)], into).values())


def check_bundle(path, game):
    """Read a bundle through, writing nothing: BundleError if any of it can't be restored into `game`'s library."""
    with ZipFile(path) as bundle:
        _, members, _ = _checked(bundle, game)
        for info in members:
            _read(bundle, info, MAX_FILE)


def restored_player(manifest, player):
    """The part of a restored bundle's player.json data that goes back: all of it, or from a sync's backup the names alone.
    A sync only ever adds marks (finished, trophies, last played, lines read), so undoing one takes none away, nor those
    earned since (owner, 2026-12-28; audit SYNC-16)."""
    return {key: value for key, value in player.items() if key in NAMES} if partial(manifest) else player


def bundle_owners(path):
    """The ids whose progress a bundle holds: its saves' and trees' episodes (member_episode), its kept mini-games'."""
    with ZipFile(path) as bundle:
        owners = {member_episode(name) for name in bundle.namelist() if MEMBER.fullmatch(name)}
        try:
            mini = minigame_progress.read(bundle)
        except ValueError:
            mini = None                 # (damaged: _checked refuses the bundle, with a message)
    records = [entry.get('record') for entry in (mini or {}).get('replays', {}).values() if isinstance(entry, dict)]
    return sorted({owner for owner in (*owners, *records) if isinstance(owner, str)})


def bundle_saved_games(path):
    """The ids a bundle holds a game in progress of (ContentLibrary.has_saved_game: not one saved at its episode's end)."""
    from .content import finished_save
    with ZipFile(path) as bundle:
        return {member_episode(name) for name in bundle.namelist()
                if name.endswith(('.shs-auto.json', '.shs-save.json')) and MEMBER.fullmatch(name)
                and not finished_save(_read(bundle, name, MAX_FILE).decode('utf-8', 'replace'))}


def merge_bundle(directory, path, game, into=None):
    """Merge a bundle (LAN sync): for each episode it holds progress for, the library's saved games of that episode are
    replaced by the bundle's (all of them: the automatic checkpoint, the manual slot, the picture), and likewise its
    Decision Tree; every other episode's progress stays. `into` (newer_copies): an older build's goes to the copy here that
    carries it. Returns (manifest, its player.json data)."""
    directory = Path(directory)
    with ZipFile(path) as bundle:
        manifest, members, player = _checked(bundle, game)
        places = _places(members, into)
        names = set(places.values())
        stage = Path(tempfile.mkdtemp(prefix='.merge-', dir=directory))
        try:
            _unpack(bundle, places, stage, manifest.get('mtimes'))
            _swap_in(directory, stage, names, replaced_by(names))
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        _take_mini_games(directory, bundle, merge=True)
    _tidy_trees(directory)
    return manifest, player


def partial(manifest):
    """Whether a bundle holds only some of a library's progress: a sync's "before sync" backup of what it replaced
    (marked since 2026-11-19; older ones are known by their note)."""
    return bool(manifest.get('partial')) or manifest.get('note') == 'before sync'


def restore_bundle(directory, path, game, into=None):
    """Replace the library's progress files with the bundle's; returns (manifest, its player.json data). The bundle is
    checked whole before anything changes, then unpacked beside the library and swapped in. A partial bundle (a sync's
    backup) is merged instead (owner, 2026-11-19): the episodes it holds get their progress back, every other episode's
    stays."""
    directory = Path(directory)
    with ZipFile(path) as bundle:
        manifest, members, player = _checked(bundle, game)
    if manifest.get('scope'):
        # (a game's own backup holds that game's progress alone: swapped in whole, it would take every other game's)
        raise BundleError(f'That backup is {manifest.get("title") or "one game"}\'s own: restore it from that game')
    if partial(manifest):
        return merge_bundle(directory, path, game, into)
    with ZipFile(path) as bundle:
        stage = Path(tempfile.mkdtemp(prefix='.restore-', dir=directory))
        try:
            _unpack(bundle, _places(members, into), stage, manifest.get('mtimes'))
            # (the new in before the old go: ended in between, the library had neither; audit WIP-8. The undo chains, which
            # no bundle has, are of the games replaced.)
            _swap_in(directory, stage, {name for name, _ in progress_files(stage)}, lambda name: True)
            for chain in (directory / 'saves').glob('*.shs-undo'):
                shutil.rmtree(chain, ignore_errors=True)
            for name in FOLDERS:                    # (nor a folder that holds nothing now)
                for folder in [*(p for p in (directory / name).glob('*') if p.is_dir()), directory / name]:
                    if folder.is_dir() and not any(folder.iterdir()):
                        folder.rmdir()
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        _take_mini_games(directory, bundle, merge=False)
    return manifest, player


def restore_part(directory, path, game, owns, mini_games=lambda owner_id: False, *, merge=False, into=None):
    """Restore one game's part of a bundle (Restore Progress in a game; owner, 2026-12-09, ROADMAP 3.69): `owns` tests a
    progress file's path (data_scope.DataScope.owns). The bundle's files the game owns replace the game's own: those the
    bundle lacks go too (a save made since), with the game's undo chains; a partial bundle (a sync's backup) replaces
    only the episodes it holds, as merge_bundle does, and so does any with `merge` (a sync: the device, not the bundle, says
    so; audit SYNC-19). Every other game's progress stays. `into` as merge_bundle's. `mini_games` tests whose mini-game
    scores and replays are the game's (DataScope.owns_mini_game). Returns (manifest, its
    player.json data: all of it, for the caller to take the game's part of)."""
    directory = Path(directory)
    with ZipFile(path) as bundle:
        manifest, members, player = _checked(bundle, game)
        places = {info: name for info, name in _places(members, into).items() if owns(name)}
        merging, names = merge or partial(manifest), set(places.values())
        replaced = replaced_by(names) if merging else (lambda name: True)
        stage = Path(tempfile.mkdtemp(prefix='.restore-', dir=directory))
        try:
            _unpack(bundle, places, stage, manifest.get('mtimes'))
            _swap_in(directory, stage, names, lambda name: owns(name) and replaced(name))
            if not merging and (directory / 'saves').is_dir():
                for chain in (directory / 'saves').glob('*.shs-undo'):
                    if chain.is_dir() and owns(f'saves/{chain.name}'):
                        shutil.rmtree(chain, ignore_errors=True)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        _take_mini_games(directory, bundle, merge=merging, owner=mini_games)
    _tidy_trees(directory)
    return manifest, player


# -- both games in one file (the chooser's Back Up Progress, owner 2026-10-30) -----------------------------------------
# A set holds each game's ordinary bundle as `<game>.zip`, beside a manifest of its own; Restore Progress treats each
# as it would a single game's backup.
SET_FORMAT = 'shshd-progress-set'


def write_set(target, bundles, *, note=''):
    """Write a set of bundles ({game: its bundle's file}) to `target`, replaced whole; returns its manifest."""
    games = sorted(bundles)
    held = {game: read_manifest(bundles[game]) for game in games}
    manifest = dict(format=SET_FORMAT, created=datetime.now().isoformat(timespec='microseconds'),
                    note=note, games=games, version=max(entry['version'] for entry in held.values()),
                    mini_games=sum(entry.get('mini_games', 0) for entry in held.values()),
                    saved={game: len(entry.get('saved', ())) for game, entry in held.items()})
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.progress-', suffix='.zip', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with ZipFile(temporary, 'w', strict_timestamps=False) as bundle:     # the games' bundles are compressed already
            bundle.writestr(MANIFEST, json.dumps(manifest, indent=2))
            for game in games:
                bundle.write(bundles[game], f'{game}.zip')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return manifest


def read_backup(path):
    """Any backup's manifest, a game's or a set's, with `games` (the games it holds) and `saved` ({game: how many
    saved games}) either way; BundleError if it is neither."""
    try:
        with ZipFile(path) as bundle:
            manifest = _data(bundle, MANIFEST)
    except (OSError, KeyError, BadZipFile, ValueError) as error:
        raise BundleError(f'Not a progress backup: {Path(path).name}') from error
    if isinstance(manifest, dict) and manifest.get('format') == SET_FORMAT:
        if manifest.get('version') not in VERSIONS:
            raise NewerBundle(path, manifest)
        games, saved = manifest.get('games'), manifest.get('saved')
        if (not isinstance(games, list) or not all(isinstance(game, str) for game in games) or not isinstance(saved, dict)
                or not all(type(count) is int for count in saved.values()) or not _well_formed(dict(manifest, saved=[]))):
            raise BundleError(f'Not a progress backup: {Path(path).name}')
        return manifest
    manifest = read_manifest(path)
    return dict(manifest, games=[manifest.get('game')], saved={manifest.get('game'): len(manifest.get('saved', ()))})


def set_member(path, game, folder):
    """A set's bundle for `game`, unpacked into `folder`; returns its file (a game's own backup: the file itself)."""
    if read_backup(path).get('format') != SET_FORMAT:
        return Path(path)
    if not re.fullmatch('[a-z]+', game):
        raise BundleError(f'Not a game: {game}')
    target = Path(folder) / f'{game}.zip'
    with ZipFile(path) as bundle:
        try:
            with bundle.open(f'{game}.zip') as source, target.open('wb') as stream:
                shutil.copyfileobj(source, stream)
        except KeyError as error:
            raise BundleError(f'The backup has no {game} progress') from error
        except DAMAGED as error:
            raise BundleError('The backup is damaged') from error
    return target
