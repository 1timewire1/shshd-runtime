"""shshd-runtime: the game chooser's Add Content (owner, 2026-11-28; reference/C2_DECISIONS.md third pass 4): which game's
library each .exp a player picks goes to, SHS's or CoD's.

An add-on goes by its id (the built-in ones', those the libraries hold, or its manifest's `game`); an episode by the add-ons
it requires, then its pack (a translated game's), then its title (each game's own release dates). Split Packs Art, which
both games make under one id, goes by the pieces it holds, and a split episode by the pack it was split from. Anything else (a Creator
story, say) is unknown, and the chooser asks which game it is for. A store listing (CoD's `mtxprods`, SHS's `shs_mtxprods`)
goes by its name. Fonts and catalogs stay in each game's own Add Content.
"""
import json
from pathlib import Path
import shutil

from . import split_art
from .addons import addon_record
from .episode_split import split_record
from .exp import ContentError, ExpArchive, LazyExpArchive, MAX_PAYLOAD
from .games import GAMES

# The built-in add-ons by game: the translations' (SHS) and Claire Hart's (CoD), with their rounds' add-ons.
ADDON_GAMES = {'shsnr': 'shs', 'shsbrew': 'shs', 'shsx360': 'shs', 'shsx360anim': 'shs', 'shs11': 'shs', 'shshw': 'shs',
               'shsdsi': 'shs', 'shshss': 'shs', 'chslim': 'cod', 'chc': 'cod', 'chcrounds': 'cod', 'ch2': 'cod',
               'ch2rounds': 'cod'}
# The profile tables whose keys are a translated game's packs.
PACK_TABLES = ('TITLE_LOOK_PACKS', 'TITLE_MUSIC_PACKS', 'TRANSLATED_AIR_DATES')


def held_addons(directories):
    """{add-on id: game} of the add-ons each game's library holds (`directories`: {game: its folder}), read from its
    library.json; an add-on it stands in for (supersedes) counts as its game's too."""
    held = {}
    for game, directory in directories.items():
        try:
            manifest = json.loads((Path(directory) / 'library.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for addon in manifest.get('addons', ()):
            if isinstance(addon, dict) and isinstance(addon.get('addon'), str) and addon['addon'] != split_art.ADDON:
                held[addon['addon']] = game
                for superseded in addon.get('supersedes') or {}:
                    held.setdefault(superseded, game)
    return held


def _release_titles(game):
    """The titles a game's own release dates name (episode_dates for SHS, cod/episodes for CoD); empty without it."""
    try:
        if game == 'shs':
            from .episode_dates import RELEASE_DATES
        elif game == 'cod':
            from .cod.episodes import RELEASE_DATES
        else:
            return frozenset()
    except ImportError:                             # (a game package not installed)
        return frozenset()
    return frozenset(RELEASE_DATES)


def _split_game(archive):
    """The game of the pack a split episode names (episode_split.py), or None."""
    from .pack_split import tables
    try:
        record = split_record(archive)
    except ContentError:
        return None
    if record is None:
        return None
    name = record['pack']['name']
    found = [game for game in GAMES if name in tables(game)[0] or name in (split_art.table(game) or ({},))[0]]
    return found[0] if len(found) == 1 else None


def archive_game(archive, held=None):
    """'shs', 'cod' or None (unknown) for an open EXP archive. `held`: held_addons' {add-on id: game}."""
    from .addon_features import FEATURES, game_table
    known = dict(ADDON_GAMES, **(held or {}))
    record = addon_record(archive)
    if record is not None and record[0] == 'provides':
        provides = record[1]
        if provides['id'] == split_art.ADDON:
            return split_art.store_game(archive)
        for addon_id in (provides['id'], *(name for name, _revision in provides.get('supersedes') or ())):
            if addon_id in known:
                return known[addon_id]
        if FEATURES in archive.entries:
            try:
                game = json.loads(archive.read(FEATURES)).get('game')
            except (ValueError, UnicodeError, AttributeError, RecursionError):
                game = None
            if isinstance(game, str) and game in GAMES:
                return game
        return None
    if record is not None and record[0] == 'requires':
        for addon_id, _revision in record[1]:
            if addon_id in known:
                return known[addon_id]
    game = _split_game(archive)
    if game is not None:
        return game
    meta = archive.metadata()
    from .episode_index import NOVEL_PACK
    if meta.pack_id == NOVEL_PACK and 'shs' in GAMES:
        # (the SHS novel's Extended adaptation: no add-on and no table names its pack; smoke test 2026-12-03, the chooser's
        # Add Content asked which game it was for)
        return 'shs'
    for game in GAMES:
        if any(meta.pack_id in (game_table(game, table, {}) or {}) for table in PACK_TABLES):
            return game
    title = meta.titles[0] if meta.titles else None
    found = [game for game in GAMES if title in _release_titles(game)]
    return found[0] if len(found) == 1 else None


def sort_content(paths, stage, held=None, progress=None):
    """Each .exp among `paths` (files, folders, ZIPs and RARs) copied into `stage`/<game> ('shs', 'cod') or
    `stage`/unknown by archive_game. Returns {game or None: [staged paths]}. Raises ContentError with no .exp.

    An episode that requires an add-on of the same import goes where that add-on goes (v1.2.2 stress test: a fresh
    device's library holds no High School Story add-on yet, and its 428 episodes were asked about)."""
    from .content import _episode_inputs, _input_open, _input_size
    stage = Path(stage)
    listings = {game.STORE_FILENAME: key for key, game in GAMES.items() if getattr(game, 'STORE_FILENAME', None)}
    found, others = {}, []
    for path in map(Path, paths):
        game = listings.get(path.name.lower()) if path.is_file() else None
        if game is None:
            others.append(path)
        else:
            found[game] = [*found.get(game, []), path]
    if found and not others:
        return found
    batch, waiting = {}, []                             # {add-on id: game} of this import; [(staged path, required ids)]
    with _episode_inputs(others, game=next(iter(GAMES))) as (candidates, _catalog):
        candidates = list(candidates)
        if not candidates:
            raise ContentError('No EXP episodes or add-ons found in the selected files, ZIPs, RARs or folders')
        for index, item in enumerate(candidates):
            if progress:
                progress(f'File {index + 1} of {len(candidates)}')
            name = Path(str(item.name)).name                # (a ZIP member's name without its folders)
            target = stage / f'{index:04d}' / name          # (a folder each: two files may share a name)
            target.parent.mkdir(parents=True)
            with _input_open(item) as source, target.open('wb') as out:
                shutil.copyfileobj(source, out)
            try:
                archive = (LazyExpArchive(target) if _input_size(item) > MAX_PAYLOAD
                           else ExpArchive(target.read_bytes()))
                game = archive_game(archive, held)
                record = addon_record(archive)
            except ContentError as error:
                raise ContentError(f'{name}: {error}') from error
            if record is not None and record[0] == 'provides' and game is not None and record[1]['id'] != split_art.ADDON:
                batch[record[1]['id']] = game
            if game is None and record is not None and record[0] == 'requires':
                waiting.append((target, [addon_id for addon_id, _revision in record[1]]))
            found.setdefault(game, []).append(target)
    for target, required in waiting:
        game = next((batch[addon_id] for addon_id in required if addon_id in batch), None)
        if game is not None:
            found[None].remove(target)
            found.setdefault(game, []).append(target)
    if not found.get(None, True):
        del found[None]
    return found
