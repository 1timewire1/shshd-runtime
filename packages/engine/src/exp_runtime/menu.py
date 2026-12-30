"""Main-menu contracts and original APK string/glyph resources.

No game artwork, glyphs, or episode metadata are embedded in the engine.
Native evidence and deliberate desktop adaptations: docs/MAIN_MENU.md.
"""
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

from .content import is_bundled, progress_ids
from .episode_index import section_place
from .languages import PREFERRED_LANGUAGES, TITLE_LANGUAGES, episode_title, language_settings, preferred_from
from .games import GAMES, game_id
from .launcher import default_library, remember_library
from .dialogue_animation import TEXT_ANIMATIONS
from .text_size import SIZES as TEXT_SIZES
from .reading import read_patiently
from .runtime import FileInUse, SaveError, Session, read_packed_save, save_stamp
from .process import RuntimeProcess
from .menu_assets import MenuFont, MenuStrings
from .ui_assets import Rect


# player.json is there and can't be read (MenuState)
IN_USE = ("This game's names, trophies and finished marks can't be read right now, so it wasn't opened, and nothing was changed. "
          'Another program may be using its player.json file, or its drive may be offline. Try again in a moment.')
EPISODE_HEADER_HEIGHT = 24
EPISODE_ROW_HEIGHT = 42
# resume_path's answers kept between launches (MenuState.remember_ended), in the library's folder beside player.json:
# not under saves/, so Back Up, Restore and Sync leave it alone.
ENDED_CACHE = 'ended_saves.json'
ENDED_RULE = 2          # raised when what counts as an ended save grows (2: a one-script story's end, audit SAVE-15)


@dataclass(frozen=True)
class EpisodeSection:
    key: str
    title: str
    episodes: tuple[dict, ...]


def group_episodes(records, catalog, *, mega_label, novel_label, saved_label, saved=()):
    """Native category headers with one consolidated section per category.

    EXP IDs do not determine category names. Keep unidentified loose episodes
    in numeric pack sections until the user supplies their original catalog.
    """
    from .episode_catalog import basename
    groups = {}
    for record in records:
        label = catalog.category(record)
        if label is None and is_bundled(record):
            label = novel_label if basename(record['name']) == 'novel_bonus_content.exp' else mega_label
        key = f'category:{label.casefold()}' if label is not None else f'pack:{record["pack_id"]}'
        label = label if label is not None else f'Pack {record["pack_id"]}'
        if key not in groups:
            groups[key] = (label, [])
        groups[key][1].append(record)
    sections = [EpisodeSection(key, label, tuple(episodes)) for key, (label, episodes) in groups.items()]
    sections.sort(key=lambda section: (
        section.title.casefold() != mega_label.casefold(),
        min((section_place(e), e['episode_id']) for e in section.episodes), section.key))
    resumed = tuple(e for e in records if e['id'] in saved)
    if resumed:
        sections.insert(0, EpisodeSection('saved', saved_label, resumed))
    return sections


# shshd-runtime: Add-Ons' Title Screen Look (owner, 2026-11-16): the main menu's art from a translated game's addon (the
# game profile's TITLE_LOOKS); BREW's two editions are two looks.
TITLE_LOOK_GAMES = ('nr', 'brew07', 'brew08', 'shw', 'shs11', 'x360', 'chc', 'ch2')     # (chc, ch2: CoD's Claire Hart looks)

# shshd-runtime: CoD's Claire Hart Backdrop beside the frame (owner, 2026-11-25; a switch until then, its On Classic's):
# none (SHS HD's collage or the dark fill), Classic's green, or Secret in the Shadows' violet (cod/profile.py SIDE_BACKDROPS).
CH_BACKDROPS = ('off', 'classic', 'shadows')


# shshd-runtime: General's one Backdrop choice (owner, 2026-11-28; C2_DECISIONS.md third pass 3): SHS HD Backdrop's switch
# and CoD's Backdrop together, each game keeping its own (PER_GAME_PREFERENCES). Off, SHS HD's collage ('hd'), or an
# add-on's backdrop (CH_BACKDROPS, a manifest's); kept as the two settings it joins, which the side art reads.
BACKDROP_HD = 'hd'


def backdrop_value(hd_backdrop, ch_backdrop, offered):
    """The Backdrop choice the two settings make, among `offered`: the add-on's when it's offered, else SHS HD's collage
    when that's on and offered, else Off."""
    if ch_backdrop != 'off' and ch_backdrop in offered:
        return ch_backdrop
    return BACKDROP_HD if hd_backdrop and BACKDROP_HD in offered else 'off'


def backdrop_parts(value):
    """(hd_backdrop, ch_backdrop) for a Backdrop choice: an add-on's keeps SHS HD's collage on behind it, as before."""
    if value == 'off':
        return False, 'off'
    if value == BACKDROP_HD:
        return True, 'off'
    return True, value


def ch_backdrop_choice(value):
    """A saved Backdrop as a choice of CH_BACKDROPS (or an add-on's: MANIFEST_CHOICES): the old switch's True / False are
    Classic's and Off."""
    if value is True or value is False:
        return 'classic' if value else 'off'
    return value if value in CH_BACKDROPS or manifest_key(value) else 'classic'


# shshd-runtime (CUSTOM_ADDONS_PLAN.md A1, owner 2026-11-25): the settings that name a game take the games add-ons'
# manifests declare too (addon_features). They're app-wide and read before any library opens, so any key of a manifest's
# shape is kept; one whose add-on this library lacks isn't offered and reads as Default / Off / Auto where it's used.
MANIFEST_CHOICES = ('title_music', 'last_title_game', 'title_look', 'last_title_look', 'ch_dialogue', 'ch_backdrop')


def manifest_key(value):
    from .addon_features import KEY
    return isinstance(value, str) and KEY.fullmatch(value) is not None


MAX_NAMES = 4096               # player.json `names`: far more keys than the whole library writes
MAX_STORE = 4096                # numbers in one game's store (HSS_HU_PLAN.md H2)
# (Short: the message window shows four lines, and the app's own settings may have one to add. The log names the copy kept.)
NEWER_FILE = "This game's names and options come from a newer version. What this one doesn't know was left out."


def _is_bool(value):
    return type(value) is bool


# player.json's options whose damage is counted (the others are checked as they're read, and just left at their defaults)
# ...and its records: one of another kind reads as empty, and the next save writes over it (audit FXD-2)
RECORD_KINDS = dict(finished=list, trophies=list, chapter_trophies=dict, played=dict, read_lines=dict, favorites=dict)
PLAYER_FILE_CHECKS = dict({key: _is_bool for key in (
    'music', 'sound', 'choice_hints', 'skip_minigames', 'skip_ad_intros', 'skip_upsell_intros', 'autoplay',
    'disable_choice_timer', 'vibration')},
    skip_promos=lambda value: isinstance(value, list), selected=lambda value: isinstance(value, (str, type(None))),
    order=lambda value: value in ('episode', 'title'), title_language=lambda value: value in TITLE_LANGUAGES)


def kept_names(table):
    """A names table (player.json's, another device's, a backup's) as this app keeps one, and how many entries it left out:
    what isn't text, an empty or overlong key, an overlong value, and any past MAX_NAMES."""
    if not isinstance(table, dict):
        return {}, 1
    good = {}
    for key, value in table.items():
        if len(good) < MAX_NAMES and isinstance(key, str) and isinstance(value, str) and 0 < len(key) <= 255 \
                and len(value) <= 32767:
            good[key] = value
    return good, len(table) - len(good)


def kept_store(table):
    """The same for a game's store: {key: number}, its keys text in JSON."""
    if not isinstance(table, dict):
        return {}, 1
    good = {}
    for key, value in table.items():
        if len(good) < MAX_STORE and type(value) is int and re.fullmatch('-?[0-9]{1,5}', str(key)) \
                and -32768 <= int(key) <= 32767:
            good[int(key)] = value
    return good, len(table) - len(good)


def kept_tables(tables, keep=kept_names):
    """Every table of a `name_sets` or (kept_store) `stores`, what can't be kept left out."""
    return {key: keep(table)[0] for key, table in tables.items() if isinstance(key, str) and isinstance(table, dict)} \
        if isinstance(tables, dict) else {}

# The preferences both games share (owner, 2026-10-29): Options' switches, sliders and the Preferred Language,
# kept app-wide (the player's settings.AppSettings) as well as in each library's player.json. Game data stays per
# library: the selected episode, the name tables, the warp lock (Football Season's progress) and the HD art mode
# (its twin store is the library's). Each value's check: a type, or the values it may take.
# Extras' Allow Skip Ahead (owner, 2026-11-29; V120_PLAN.md F4): off, every line, or only lines read before (stopping at
# the first unread one). It was a switch: True is 'all', False 'off' (skip_ahead_mode).
SKIP_AHEAD_MODES = ('off', 'all', 'read')


def skip_ahead_mode(value):
    """Allow Skip Ahead's value from any form it was kept in (the old switch's True / False), else None."""
    if type(value) is bool:
        return 'all' if value else 'off'
    return value if value in SKIP_AHEAD_MODES else None


# General's Autoplay Speed (ROADMAP 3.60, 2026-12-09): how long Autoplay Dialogue waits once a line is out
# (desktop.Desktop.AUTOPLAY_PACE)
AUTOPLAY_SPEEDS = ('slow', 'normal', 'fast')

SHARED_PREFERENCES = dict(
    music=bool, sound=bool, vibration=bool, device_vibration=bool, logging_disabled=bool, choice_hints=bool,
    skip_minigames=bool, skip_promos=list, story_corrections=bool, restore_sd_scenes=bool, autoplay=bool, autoplay_speed=AUTOPLAY_SPEEDS, disable_choice_timer=bool,
    side_panels=bool, hd_backdrop=bool, hires_portraits=bool, ms3_characters=bool, java_look=bool, brew_08_backgrounds=bool, hollywood_art=bool, dsi_backgrounds=bool, smartphone_music=bool, word_grid_skin=bool, grids_as_memory=bool, skip_ahead=SKIP_AHEAD_MODES, show_read_lines=bool, show_picked_choices=bool, show_unseen_counts=bool, undo=bool, up_next=bool, ch_portraits=bool, ch_backdrop=CH_BACKDROPS, dim_backdrops=bool, ch_43=bool, cast_couples=bool, date_salvage=bool, ch_dialogue=('auto', 'off', 'classic', 'shadows'), sd_portraits=('off', 'all', 'redesigns'), sd_tints=bool, claire_powerups=('once', 'unlimited', 'off'), claire_round_style=('own', 'classic', 'shadows'), unlimited_hints=bool, arena_minigames=bool, arena_skin=bool, skip_sound_prompt=bool, music_volume=range(101), sound_volume=range(101),
    controller_confirm=('auto', 'south', 'east'), grid_controls=('tap', 'hold'), dsi_pixels=('sharp', 'smooth'),
    show_trophies=('off', 'earned', 'all'), bonus_scenes=('off', 'ask', 'always'),
    text_animation=TEXT_ANIMATIONS, limited_animations=bool, dark_mode=bool, text_size=tuple(TEXT_SIZES),
    menu_text_size=tuple(TEXT_SIZES),
    preferred_language=PREFERRED_LANGUAGES,
    order=('episode', 'title'), title_music=('default', 'auto', 'shs', 'cod', 'brew', 'nr', 'x360', 'shs11', 'shw', 'chc', 'ch2'),
    last_title_game=('default', 'brew', 'nr', 'x360', 'shs11', 'shw', 'chc', 'ch2'),
    title_look=('default', 'auto') + TITLE_LOOK_GAMES, last_title_look=('default',) + TITLE_LOOK_GAMES)


# shshd-runtime (owner, 2026-11-28; reference/C2_DECISIONS.md second pass 5): the settings each game keeps its own value
# of, SHS, CoD and each add-on game alike (AppSettings.per_game, by chooser key). A game opened for the first time takes
# today's shared values; Story UI's Auto is retired (a game with a skin of its own starts on it, the others Off) and
# Title Screen Music's Default is the game's own tune.
PER_GAME_PREFERENCES = ('bonus_scenes', 'arena_minigames', 'dim_backdrops', 'ch_43', 'cast_couples', 'date_salvage', 'claire_powerups', 'claire_round_style',
                        'unlimited_hints', 'ch_dialogue',
                        'title_music', 'hd_backdrop', 'ch_backdrop',
                        # (and two play aids, owner 2026-11-28's settings survey: hints help most in a game you don't know,
                        # and the mini-games differ from game to game)
                        'choice_hints', 'skip_minigames')


def shared_preference(key, value):
    """Whether `value` is one a shared preference `key` may hold."""
    check = SHARED_PREFERENCES.get(key)
    if check is bool:
        return type(value) is bool
    if check is list:                       # Skip Promos' kinds (promo_lines.KINDS), each once
        from .promo_lines import KIND_KEYS
        return (isinstance(value, list) and len(set(value)) == len(value)
                and all(isinstance(kind, str) and kind in KIND_KEYS for kind in value))
    if isinstance(check, range):
        return type(value) is int and value in check
    if key in MANIFEST_CHOICES and manifest_key(value):
        return True
    return check is not None and value in check


def accepted_preferences(values):
    """The shared preferences among `values` (another device's, a backup's, an older player.json's) as this app keeps
    them: an older form carried over (Story UI's Off / Cases / Everywhere: content.skin_choice), then each key this
    app knows with a value it accepts (shared_preference)."""
    out = {}
    from .promo_lines import LEGACY, migrated
    if 'skip_promos' not in values and any(type(values.get(key)) is bool for key in LEGACY):
        out['skip_promos'] = list(migrated(values))         # (the two settings Skip Promos replaced)
    for key, value in values.items():
        if key == 'ch_dialogue' and isinstance(value, str):
            from .content import skin_choice
            value = skin_choice(value)
        if key == 'ch_backdrop':
            value = ch_backdrop_choice(value)
        if key == 'skip_ahead':
            value = skip_ahead_mode(value)          # (the old switch's True / False)
        if shared_preference(key, value):
            out[key] = value
    return out


def preference_defaults():
    """The shared preferences (SHARED_PREFERENCES) at their defaults."""
    defaults = MenuState.__new__(MenuState)
    defaults._preference_defaults()
    return {key: getattr(defaults, key) for key in SHARED_PREFERENCES}


def read_trophies(data):
    """C4: (trophies, chapter_trophies) from player.json-shaped `data` (a library's, a backup's, another device's): a list
    of library ids and {id: [script ids]}; anything else is left out."""
    trophies = {key for key in data.get('trophies', ()) if isinstance(key, str)} \
        if isinstance(data.get('trophies'), list) else set()
    chapters = {}
    if isinstance(data.get('chapter_trophies'), dict):
        for key, scripts in data['chapter_trophies'].items():
            if isinstance(key, str) and isinstance(scripts, list):
                chapters[key] = {s for s in scripts if type(s) is int}
    return trophies, {key: scripts for key, scripts in chapters.items() if scripts}


def read_played(data):
    """F3 (ROADMAP 3.47): {library id: when it was last played (Unix seconds)} from player.json-shaped `data`; anything
    else is left out."""
    played = data.get('played')
    if not isinstance(played, dict):
        return {}
    # (none later than now: one from a clock set ahead stayed first in Recently Played until that day came, on every device it
    # synced with; audit WID-5)
    now = time.time()
    return {key: min(now, float(when)) for key, when in played.items()
            if isinstance(key, str) and type(when) in (int, float) and 0 < when < 1e11}     # (not one no float holds)


def read_favorites(data):
    """ROADMAP 3.84: {library id: when its star was last tapped (Unix seconds), negative where that took it off} from
    player.json-shaped `data`; anything else is left out. The time lets a sync take the later tap of two devices', so a
    star taken off on one goes on the other too."""
    favorites = data.get('favorites')
    if not isinstance(favorites, dict):
        return {}
    return {key: float(when) for key, when in favorites.items()
            if isinstance(key, str) and type(when) in (int, float) and 0 < abs(when) < 1e11}


# shshd-runtime (owner, 2026-12-29; audit NEW-1): the stars' own file, beside player.json. In player.json, a v1.2.2 opened
# once on the same folder wrote them away: it keeps only the keys it knows.
FAVORITES_FILE = 'favorites.json'


def load_favorites(directory, player):
    """The library's stars: FAVORITES_FILE's, with any in `player` (player.json's data: a build before the file). FileInUse
    if the file is there and can't be read just now; a damaged one is set aside, and the stars start afresh."""
    path, kept = Path(directory) / FAVORITES_FILE, read_favorites(player)
    try:
        raw = read_patiently(path)
    except FileNotFoundError:
        return kept
    except OSError as error:
        logging.warning('Could not read %s: %s', path, error)
        raise FileInUse(IN_USE.replace('player.json', FAVORITES_FILE)) from error
    try:
        data = json.loads(raw.decode('utf-8'))
        if not isinstance(data, dict):
            raise ValueError('not a list of favorites')
        merge_favorites(kept, read_favorites(data))
    except (ValueError, RecursionError) as error:
        logging.warning('%s is damaged, and is set aside: %s', path.name, error)
        try:
            path.replace(path.with_name(path.name + '.corrupt'))
        except OSError as failed:
            logging.warning('Could not set it aside: %s', failed)
    return kept


def write_text(path, text, prefix):
    """`text` as the file `path`, whole or not at all, forced to disk."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix=prefix, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def merge_favorites(favorites, other):
    """`other`'s stars into `favorites`, the later tap of the two for an episode both have (a sync)."""
    for key, when in other.items():
        if abs(when) > abs(favorites.get(key, 0)):
            favorites[key] = when


def read_lines(data):
    """F4: {library id: set of line keys} from player.json-shaped `data`, where they're kept as {id: {script: [pcs]}}."""
    lines = data.get('read_lines')
    out = {}
    if isinstance(lines, dict):
        for key, scripts in lines.items():
            if isinstance(key, str) and isinstance(scripts, dict):
                keys = {f'{script}:{pc}' for script, pcs in scripts.items() if isinstance(script, str)
                        and isinstance(pcs, list) for pc in pcs if type(pc) is int}
                if keys:
                    out[key] = keys
    return out


def write_lines(read):
    """F4: the player.json field for the read lines (read_lines' shape: each episode's scripts, each its sorted pcs)."""
    out = {}
    for key, keys in sorted(read.items()):
        scripts = {}
        for line in keys:
            script, _, pc = line.partition(':')
            if pc.lstrip('-').isdigit():
                scripts.setdefault(script, []).append(int(pc))
        if scripts:
            out[key] = {script: sorted(pcs) for script, pcs in sorted(scripts.items())}
    return dict(read_lines=out)


def merge_played(played, other):
    """`other`'s last-played times into `played`, the later of the two for an episode both have (a sync)."""
    for key, when in other.items():
        if when > played.get(key, 0):
            played[key] = when


def write_trophies(trophies, chapter_trophies):
    """C4: the player.json fields for the trophies (read_trophies' shape)."""
    return dict(trophies=sorted(trophies),
                chapter_trophies={key: sorted(scripts) for key, scripts in sorted(chapter_trophies.items()) if scripts})


JOURNAL_KEY = re.compile(r'\{quest (\d+)\.')


def journal_pack(name):
    """The pack whose case journal a names-table key holds (`{quest 31900.10 title 0}`: the Creator compiler's
    journal_forms, named by pack and episode because the table was shared), or None."""
    found = JOURNAL_KEY.match(name)
    return int(found.group(1)) if found else None


def own_name_set(game, pack):
    """The names table key of an add-on game's pack with no TRANSLATED_NAME_SETS entry: the game's own chooser key
    (TITLE_LOOK_PACKS, an add-on manifest's `title_look` too: `x360`, `chc`, `ch2`), so no add-on game shares the
    library's table (owner, 2026-12-09; ROADMAP 3.69). None for the base game's packs and the translated ones'."""
    profile = GAMES.get(game)
    if pack in getattr(profile, 'TRANSLATED_NAME_SETS', {}):
        return None
    from .addon_features import game_table
    return (game_table(game, 'TITLE_LOOK_PACKS', {}) or {}).get(pack)


class MenuState:
    """Per-library preferences and selection; saves remain content-bound.

    Automatic checkpoints have their own file, preserving the player's F5
    slot. Resume uses the newer of those two saves and validates it on load.

    `shared` holds the preferences both games share (an object with a `preferences` dict and
    `set_preferences(values)`: the player's AppSettings): they override player.json's copies, and saving writes both.
    """
    # shshd-runtime: whether the player using this state draws storyboard cutscenes (desktop_cutscene; Session.cutscenes). A
    # headless state doesn't, so a story asking takes its other way.
    cutscenes = False
    # shshd-runtime (ROADMAP 3.67): the episode a cross-game link is opening from the other half's question (its record
    # id; Session.link_arrival), for the next `session` only.
    arriving = None

    @property
    def skip_ad_intros(self):
        """The switch Skip Promos replaced, kept for its readers and the ad's own prompt: since Ad Intros merged into it
        (owner, 2026-12-09), Skip Promos' Surveys & Link Questions."""
        return 'surveys' in self.skip_promos

    @skip_ad_intros.setter
    def skip_ad_intros(self, value):
        from .promo_lines import chosen
        kinds = set(self.skip_promos) | {'surveys'} if value else set(self.skip_promos) - {'surveys'}
        self.skip_promos = list(chosen(kinds))
    def __init__(self, library, *, process=None, shared=None):
        self.library = library
        self.shared = shared
        self.process = process or RuntimeProcess()
        self.path = library.directory / 'player.json'
        # resume_path's answer for a save whose checkpoint is an ending, by (path, mtime, size): checking it opens the
        # whole episode, and the menus ask for every episode each time they refresh (seconds once many are finished).
        self.ended_saves = {}
        self._ended_known = None        # ENDED_CACHE's entries, read when first needed (`_ended_disk`)
        self._ended_dirty = False
        self._preference_defaults()
        self.selected = None
        # The app's name-replacement table (`SHSEntityTable` renames, kept in shs_options.sav): `$USR`, a series lead's
        # `$ZOE` / `$Scott` / `$Travis`, `$DATE`... written by the scripts (services 46, 47, 113) and shown wherever text
        # says `$KEY`. One table for the whole library, shared by every episode's session (Session.share_names) and
        # never cleared, so a name typed once is the one later episodes use instead of their defaults.
        self.names = {}
        # shshd-runtime: a translated game's own table (the game profile's TRANSLATED_NAME_SETS, player.json
        # `name_sets`), so its stories' `$Emily` or `$Date` never meet the smartphone stories' (owner, 2026-10-24).
        self.name_sets = {}
        # shshd-runtime (owner, 2026-12-09; ROADMAP 3.69, DATA_MANAGEMENT_PLAN.md stage 3): every add-on game has its own
        # table (own_name_set); the add-on games that shared the library's (the X360's, Claire Hart's, a user-made
        # add-on's) were given theirs once (split_names), which player.json's `names_split` records.
        self.names_split = False
        # shshd-runtime (HSS_HU_PLAN.md H2): each game's store, the numbers its episodes carry between them (owner
        # STORE_OWNER's properties, EngineState.store), by the same key its names take (names_for): player.json `stores`,
        # {set key, '' for the library's own: {key: value}}. Shared by the game's sessions (Session.share_store).
        self.stores = {}
        self.warning = ''
        try:
            raw = read_patiently(self.path)
        except FileNotFoundError:
            raw = None
        except OSError as error:
            # Not opened at all: it opened as new, and the next save wrote that over every name, mark and trophy (audit WIP-1).
            logging.warning('Could not read %s: %s', self.path, error)
            raise FileInUse(IN_USE) from error
        player = {}
        if raw is not None:
            try:
                data = player = json.loads(raw.decode('utf-8'))
                version = data.get('version') if isinstance(data, dict) else None
                if type(version) is not int or version < 1:
                    raise ValueError('Invalid player preferences')
                newer, left_out = version > 1, 0
                # A damaged option goes back to its default and the rest is read (audit SAVE-5, 2026-12-28: the whole file
                # was refused, its names, trophies and finished marks with it).
                for key, good in PLAYER_FILE_CHECKS.items():
                    if key in data and not good(data[key]):
                        del data[key]
                        left_out += 1
                for key, kind in RECORD_KINDS.items():
                    if key in data and not isinstance(data[key], kind):
                        del data[key]
                        left_out += 1
                self.music, self.sound = data.get('music', self.music), data.get('sound', self.sound)
                self.selected = data.get('selected')
                self.order = data.get('order', 'episode')
                for key in ('music_volume', 'sound_volume'):
                    if type(data.get(key)) is int and 0 <= data[key] <= 100:
                        setattr(self, key, data[key])
                if type(data.get('logging_disabled')) is bool:
                    self.logging_disabled = data['logging_disabled']
                if type(data.get('warp_unlocked')) is bool:
                    self.warp_unlocked = data['warp_unlocked']
                if type(data.get('split_offered')) is bool:
                    self.split_offered = data['split_offered']
                if isinstance(data.get('finished'), list):
                    self.finished = {key for key in data['finished'] if isinstance(key, str)}
                self.trophies, self.chapter_trophies = read_trophies(data)
                self.played = read_played(data)
                self.read_lines = read_lines(data)
                if data.get('show_trophies') in ('off', 'earned', 'all'):
                    self.show_trophies = data['show_trophies']
                if data.get('bonus_scenes') in ('off', 'ask', 'always'):
                    self.bonus_scenes = data['bonus_scenes']
                if type(data.get('vibration')) is bool:
                    self.vibration = data['vibration']
                if type(data.get('device_vibration')) is bool:
                    self.device_vibration = data['device_vibration']
                if type(data.get('side_panels')) is bool:
                    self.side_panels = data['side_panels']
                if type(data.get('hd_backdrop')) is bool:
                    self.hd_backdrop = data['hd_backdrop']
                if type(data.get('hires_portraits')) is bool:
                    self.hires_portraits = data['hires_portraits']
                if isinstance(data.get('episode_sorts'), dict):
                    self.episode_sorts = {game: sort for game, sort in data['episode_sorts'].items()
                                          if isinstance(game, str) and isinstance(sort, str)}
                if type(data.get('ms3_characters')) is bool:
                    self.ms3_characters = data['ms3_characters']
                if type(data.get('java_look')) is bool:
                    self.java_look = data['java_look']
                if type(data.get('brew_08_backgrounds')) is bool:
                    self.brew_08_backgrounds = data['brew_08_backgrounds']
                if type(data.get('hollywood_art')) is bool:
                    self.hollywood_art = data['hollywood_art']
                if type(data.get('dsi_backgrounds')) is bool:
                    self.dsi_backgrounds = data['dsi_backgrounds']
                if data.get('dsi_pixels') in ('sharp', 'smooth'):
                    self.dsi_pixels = data['dsi_pixels']
                if type(data.get('smartphone_music')) is bool:
                    self.smartphone_music = data['smartphone_music']
                if type(data.get('word_grid_skin')) is bool:
                    self.word_grid_skin = data['word_grid_skin']
                if skip_ahead_mode(data.get('skip_ahead')) is not None:
                    self.skip_ahead = skip_ahead_mode(data['skip_ahead'])
                if type(data.get('undo')) is bool:
                    self.undo = data['undo']
                if type(data.get('up_next')) is bool:
                    self.up_next = data['up_next']
                if type(data.get('story_corrections')) is bool:
                    self.story_corrections = data['story_corrections']
                if type(data.get('restore_sd_scenes')) is bool:
                    self.restore_sd_scenes = data['restore_sd_scenes']
                if type(data.get('show_read_lines')) is bool:
                    self.show_read_lines = data['show_read_lines']
                if type(data.get('show_picked_choices')) is bool:
                    self.show_picked_choices = data['show_picked_choices']
                if type(data.get('show_unseen_counts')) is bool:
                    self.show_unseen_counts = data['show_unseen_counts']
                if type(data.get('grids_as_memory')) is bool:
                    self.grids_as_memory = data['grids_as_memory']
                if type(data.get('ch_portraits')) is bool:
                    self.ch_portraits = data['ch_portraits']
                if 'ch_backdrop' in data:
                    self.ch_backdrop = ch_backdrop_choice(data['ch_backdrop'])     # (the switch's On / Off carry over)
                if type(data.get('dim_backdrops')) is bool:
                    self.dim_backdrops = data['dim_backdrops']
                if type(data.get('cast_couples')) is bool:
                    self.cast_couples = data['cast_couples']
                if type(data.get('date_salvage')) is bool:
                    self.date_salvage = data['date_salvage']
                if type(data.get('ch_43')) is bool:
                    self.ch_43 = data['ch_43']
                if isinstance(data.get('ch_dialogue'), str):
                    from .content import skin_choice
                    self.ch_dialogue = skin_choice(data['ch_dialogue'])     # (Off / Cases / Everywhere carry over)
                if data.get('sd_portraits') in ('off', 'all', 'redesigns'):
                    self.sd_portraits = data['sd_portraits']
                if type(data.get('sd_tints')) is bool:
                    self.sd_tints = data['sd_tints']
                if data.get('claire_powerups') in ('once', 'unlimited', 'off'):
                    self.claire_powerups = data['claire_powerups']
                if data.get('claire_round_style') in ('own', 'classic', 'shadows'):
                    self.claire_round_style = data['claire_round_style']
                if type(data.get('unlimited_hints')) is bool:
                    self.unlimited_hints = data['unlimited_hints']
                if type(data.get('arena_minigames')) is bool:
                    self.arena_minigames = data['arena_minigames']
                if type(data.get('arena_skin')) is bool:
                    self.arena_skin = data['arena_skin']
                if type(data.get('skip_sound_prompt')) is bool:
                    self.skip_sound_prompt = data['skip_sound_prompt']
                if data.get('controller_confirm') in SHARED_PREFERENCES['controller_confirm']:
                    self.controller_confirm = data['controller_confirm']
                if data.get('grid_controls') in ('tap', 'hold'):
                    self.grid_controls = data['grid_controls']
                if data.get('text_animation') in TEXT_ANIMATIONS:
                    self.text_animation = data['text_animation']
                if data.get('autoplay_speed') in AUTOPLAY_SPEEDS:
                    self.autoplay_speed = data['autoplay_speed']
                if type(data.get('limited_animations')) is bool:
                    self.limited_animations = data['limited_animations']
                if type(data.get('dark_mode')) is bool:
                    self.dark_mode = data['dark_mode']
                if data.get('text_size') in tuple(TEXT_SIZES):
                    self.text_size = data['text_size']
                if data.get('menu_text_size') in tuple(TEXT_SIZES):
                    self.menu_text_size = data['menu_text_size']
                if data.get('hd_art') in ('off', 'twins', 'fill'):
                    self.hd_art = data['hd_art']
                # (A file from before Preferred Language has the four it replaced: languages.preferred_from.)
                self.preferred_language = (data['preferred_language'] if data.get('preferred_language') in PREFERRED_LANGUAGES
                                           else preferred_from(data))
                self.choice_hints = data.get('choice_hints', False)
                self.skip_minigames = data.get('skip_minigames', False)
                from .promo_lines import migrated
                self.skip_promos = list(migrated(data))     # (a file from before Skip Promos: its two switches)
                self.autoplay = data.get('autoplay', False)
                self.disable_choice_timer = data.get('disable_choice_timer', False)
                # (entry by entry: one bad name used to empty every game's names and stores; audit SAVE-5, 2026-12-28)
                names, bad = kept_names(data.get('names', {}))
                self.names.update(names)
                left_out += bad
                for table, keep, into in ((data.get('name_sets', {}), kept_names, self.name_sets),
                                          (data.get('stores', {}), kept_store, self.stores)):
                    if not isinstance(table, dict):
                        left_out += 1
                        continue
                    for key, entries in table.items():
                        into[key], bad = keep(entries)
                        left_out += bad
                self.names_split = data.get('names_split') is True
                if newer:
                    self.warning = NEWER_FILE
                    self._keep_copy('.newer')
                elif left_out:
                    self.warning = (f'{left_out} damaged entr{"ies" if left_out != 1 else "y"} in the saved names and options '
                                    f'{"were" if left_out != 1 else "was"} left out.')
                    self._keep_copy('.corrupt')
            except (ValueError, RecursionError) as error:
                self.warning = f'Could not read preferences: {error}'
                self._keep_copy('.corrupt')     # (the names, trophies and lines read in it: the next save writes over it)
        self.favorites = load_favorites(library.directory, player if isinstance(player, dict) else {})
        self._favorites_kept = None             # (as FAVORITES_FILE has them: persist)
        try:
            self.split_names()                  # (once per library: each add-on game its own names table)
        except Exception as error:              # (a manifest that can't be read: the tables stay as they were)
            logging.warning('Names tables not split: %s', error)
        if shared is not None:
            if 'preferred_language' not in shared.preferences and any(
                    key in shared.preferences for key in ('title_language', 'dsi_language', 'shs11_language', 'story_language')):
                self.preferred_language = preferred_from(shared.preferences)
            for key, value in accepted_preferences(shared.preferences).items():
                setattr(self, key, value)
        ids = {e['id'] for e in library.episodes}
        if self.selected not in ids:
            saved = [(self.resume_path(e['id']), e['id']) for e in library.episodes]
            saved = [(p.stat().st_mtime_ns, key) for p, key in saved if p]
            preferred = GAMES[game_id(library)].DEFAULT_EPISODE
            default = next((e for e in library.episodes if (e.get('pack_id'), e.get('episode_id')) == preferred),
                           library.episodes[0])
            self.selected = max(saved)[1] if saved else default['id']

    def _keep_copy(self, suffix):
        """The preferences file as it is, kept beside it before the next save writes over it."""
        try:
            logging.warning('Kept a copy of the preferences: %s',
                            shutil.copyfile(self.path, self.path.with_name(self.path.name + suffix)))
        except OSError as error:
            logging.warning('Could not keep a copy of %s: %s', self.path, error)

    def _preference_defaults(self):
        """Every preference at its default (Data Management's Reset Settings takes the shared ones from here:
        preference_defaults)."""
        self.music = self.sound = True
        self.vibration = False         # Sound's Simulated Vibration Sound: service 82's buzz (vibration.py); off by default
        # General's Vibration: service 82 on the device's own vibrator, where the host has one (graphics.set_vibrator:
        # Android's, the iPhone's); off by default, as the buzz.
        self.device_vibration = False
        # HD's option sliders (0-100; `CSEngine::init` starts both at 50) and its usage-sharing switch.
        self.music_volume = self.sound_volume = 50
        self.logging_disabled = False
        # The story tree's warping: the iOS app locks it until Football Season has been completed once; this player
        # starts it unlocked so scenes can be visited (set false in player.json for the app's behavior).
        self.hd_art = 'fill'           # higher-density art for standard episodes: 'off', 'twins' or 'fill' (hd_twins.py);
                                        # 'fill' is the only one reachable without hand-editing player.json
        self.warp_unlocked = False     # `SHSEngine +0x6490a` (a lock) is set at first run and cleared when Football Season ends
        # Split Packs (pack_split.py; owner, 2026-12-05): offered once as a library set up before it opens
        self.split_offered = False
        # Episodes played to their end at least once (owner, 2026-11-19: their play icon goes green in the lists): library
        # ids, kept in player.json, carried by a newer copy (its `carries`), backed up and synced (progress_bundle).
        self.finished = set()
        # shshd-runtime (C4, score_lines.py): the episodes whose best-score trophy was earned (library ids), and a bundle's
        # chapters earned so far ({id: set of scripts}; the bundle's own trophy once all are). Kept like `finished`.
        self.trophies = set()
        self.chapter_trophies = {}
        # F3 (owner, 2026-11-29; ROADMAP 3.47): when each episode was last started or resumed, {library id: Unix seconds},
        # for Recently Played in an add-on game without air dates. Kept like `finished`; Delete All Saves clears it.
        self.played = {}
        # ROADMAP 3.84 (owner, 2026-12-28): the starred episodes, {library id: when tapped, negative once taken off}
        # (read_favorites). Backed up and synced like `finished`; a choice, not progress, so Delete All Saves leaves them.
        self.favorites = {}
        # F4 (owner, 2026-11-29): the lines each episode has shown the player, {library id: set of line keys} (a line's
        # script and pc: Session.line_key), for Skip Ahead's Read Lines Only. Kept like `finished`, cleared with the saves.
        self.read_lines = {}
        # Extras' Show Trophies (owner, 2026-11-28): 'off' hides them (and Mark Trophies; they're still kept), 'earned' shows
        # those earned, 'all' every one an episode can earn, those not earned yet greyed.
        self.show_trophies = 'earned'
        # Extras' Bonus Scenes (C4; owner, 2026-11-28), each game its own: a bonus scene the player's score missed is left
        # ('off'), asked about ('ask') or shown ('always'); it earns no trophy.
        self.bonus_scenes = 'off'
        self.choice_hints = False
        # ask whether to play, win or lose each football game / word grid: this fork's counterpart of exp-runtime
        # v0.6.0's `minigame_skips` (minigame_skip.py), kept under its own key
        self.skip_minigames = False
        # Skip Promos (promo_lines.py, C3): the promo kinds skipped as episodes play; its Ad Intros starts the High School
        # Story ad episodes at their title card (ad_intro.py)
        self.skip_promos = []
        self.autoplay = False          # dialogue advances by itself, without taps (this player's; desktop.Desktop.autoplay)
        self.disable_choice_timer = False   # timed choices wait, with a row that lets the time run out (this player's)
        # shshd-runtime: the story tree and Faceplace wall in an episode that uses them (owner, 2026-11-12: on by default;
        # desktop.Desktop.panels_wanted): beside the game where there's room, else behind a button
        self.side_panels = True
        self.hd_backdrop = True        # CoD: SHS HD's faded collage beside the frame, else a dark fill (this player's)
        self.hires_portraits = True    # translated New Rules episodes: the X1i jar's redrawn portraits (ContentLibrary)
        # Episodes On Demand's sort, each game its own (owner, 2026-12-05; episode_sorting.py): {game id: sort}
        self.episode_sorts = {}
        self.smartphone_music = True   # translated SHS '11 episodes: the smartphone's music, else none
        self.skip_ahead = 'off'        # Skip Ahead in a story: 'off', 'all' or 'read' (skip_ahead.py; SKIP_AHEAD_MODES)
        self.undo = False              # Undo keeps its saves and is offered in a story (undo.py)
        self.up_next = True            # the end-of-episode window offers the next episode (up_next.py; ROADMAP 3.80)
        self.story_corrections = True  # Story Corrections (ROADMAP 3.61): the writers' slips fixed where shown
        self.restore_sd_scenes = True  # ...and Restore SD Scenes: HD episodes' scenes as their standard release drew them
        self.show_read_lines = False   # G2 (owner, 2026-11-29): a line read before drawn softer (Extras' Show Read Lines)
        self.show_picked_choices = False    # (owner, 2026-11-29): a tick on a story choice's answers picked before
        self.show_unseen_counts = False     # (ROADMAP 3.65 (2), owner 2026-12-09): under that tick, the lines unseen past it
        self.grids_as_memory = False   # letter grids play as SHS '11's Memory, with its addon
        self.word_grid_skin = False    # ...their minigames in the HD word game's look
        self.ms3_characters = False    # translated X360 episodes: the April build's looks, else the May build's (ContentLibrary)
        self.java_look = False         # translated BREW episodes: the Java '08 demo's look, else BREW's (ContentLibrary)
        self.brew_08_backgrounds = False   # '07-badged BREW episodes: '08's shared locations, else '07's (decision 7B)
        self.hollywood_art = True      # the BREW Surviving Hollywood Preview with `shshw`: the demo's own art (ContentLibrary)
        # With the DSiWare add-on (`shsdsi`, dsi.py): its backgrounds (off by default; owner, 2026-11-15), enlarged sharp or smooth
        self.dsi_backgrounds = False
        self.dsi_pixels = 'sharp'
        # CoD with the chslim addon: Claire Hart's sharper portraits (ContentLibrary); and a Claire Hart game's backdrop beside
        # the frame (CH_BACKDROPS)
        self.ch_portraits = True
        self.ch_backdrop = 'classic'
        self.dim_backdrops = True      # Claire Hart's translations: their backdrops darkened as the game drew them
        self.ch_43 = True              # Claire Hart's cases in their own 4:3 where the window has room (CLAIRE_HART_43_PLAN.md)
        self.cast_couples = False      # High School Story's cast couples date (hss_services; owner, 2026-12-01)
        self.date_salvage = False      # High School Story's failed date nights may be salvaged (owner, 2026-12-04)
        # Story UI: each game's own skin ('auto'), none ('off'), or one by name everywhere ('classic', 'shadows')
        self.ch_dialogue = 'auto'
        # SD Portraits (Extras; owner, 2026-11-25): SHS's portraits in their standard originals: 'off', 'all' or only the
        # pairs the HD release redesigned ('redesigns') (content.EpisodeResources._sd_original)
        self.sd_portraits = 'off'
        # SD Background Tints (Extras, with the SD add-on): HD episodes' scenes tinted as their standard release showed them
        self.sd_tints = False
        self.claire_powerups = 'once'           # Claire Hart's rounds' power-ups (R2): once each a round, unlimited, off
        # ...and their Round Style (claire_round_style.py): each game's own rules and screen, or Classic's or the sequel's
        # for both (with both rounds add-ons)
        self.claire_round_style = 'own'
        # Unlimited Hints (owner, 2026-12-01; an add-on's manifest hint_setting): its rounds' recharging Hint never waits
        self.unlimited_hints = False
        # translated New Rules episodes: their minigames in New Rules' own arena (desktop_nr_arena.py); off, the timed
        # choices the translations carry for players without it (owner, 2026-10-31: the arena by default)
        self.arena_minigames = True
        # ...in the cancelled X360 prototype's look, where its addon is imported (desktop_nr_arena_x360.py; owner,
        # 2026-10-31: New Rules' look by default)
        self.arena_skin = False
        # Sound's Skip Sound Prompt (owner, 2026-10-29): the launch passes "Play with sound?" and keeps Music / Sound
        # as they are (application_hd.HdShell.tick)
        self.skip_sound_prompt = False
        # Options' Controller page (owner, 2026-10-29): a controller's confirm button, the bottom one ('south') or, for
        # a Nintendo layout, the right one ('east') (gamepad.py)
        self.controller_confirm = 'auto'
        # The word grid with a controller (owner, 2026-10-29): 'hold' (the default), the confirm button held drags, the
        # stick or D-pad steering it (desktop.Desktop._grid_hold); 'tap', confirm adds the highlighted cell
        self.grid_controls = 'hold'
        # General's Text Animation (owner, 2026-11-22): how a dialogue page's text comes out (dialogue_animation.py
        # TEXT_ANIMATIONS): Android's letter by letter (the default, as before), the iOS builds' line wipe, or at once
        self.text_animation = 'letters'
        self.autoplay_speed = 'normal'     # General's Autoplay Speed (AUTOPLAY_SPEEDS)
        # General's Limited Animations (2026-12-04, for a tester's e-ink display; motion.py): each element shown in its
        # final state at once, no in-between frames. Off by default.
        self.limited_animations = False
        self.dark_mode = False
        self.text_size = 'normal'          # Display's Text Size (text_size.py)
        self.menu_text_size = 'normal'     # ...and Menu Text Size (menu_text.py)
        self.order = 'episode'
        # General's Preferred Language (owner, 2026-11-18): the episode titles, the DSi's stories, SHS '11's and the
        # Creator's in it where each has it (the properties below; languages.language_settings)
        self.preferred_language = 'en'
        # Add-Ons' Title Screen Music (owner, 2026-11-09): the main menu's tune, the game's own ('default'), a translated game's
        # from its addon (the profile's TITLE_MUSIC), or 'auto', the game of the episode last played (`last_title_game`)
        self.title_music = 'default'
        self.last_title_game = 'default'
        # ...and Title Screen Look: the main menu's art, the same way (the profile's TITLE_LOOKS; `last_title_look`, which
        # tells BREW's editions apart)
        self.title_look = 'default'
        self.last_title_look = 'default'

    # Preferred Language as each part of the player reads it: Episode Titles' language, and DSi Language, '11 Language and
    # Story Language as they were (HD only: their add-ons' stories in it, 'off' where an add-on doesn't have it).
    title_language = property(lambda self: language_settings(self.preferred_language)['title_language'])
    dsi_language = property(lambda self: language_settings(self.preferred_language)['dsi_language'])
    shs11_language = property(lambda self: language_settings(self.preferred_language)['shs11_language'])
    story_language = property(lambda self: language_settings(self.preferred_language)['story_language'])

    def title(self, record):
        return episode_title(record, self.title_language)

    def save_path(self, episode, *, automatic=False):
        # Never use an arbitrary selector as part of a host path.
        record = self.library.select(episode)
        suffix = '.shs-auto.json' if automatic else '.shs-save.json'
        return self.library.directory / 'saves' / (record['id'] + suffix)

    def shot_path(self, episode):
        """The saved-game screenshot the HD picker shows for an episode."""
        record = self.library.select(episode)
        return self.library.directory / 'saves' / (record['id'] + '.shs-shot.jpg')

    def name_set(self, record, resources=None):
        """The key of the names (and store) an episode's sessions share: its translated game's own (the profile's
        TRANSLATED_NAME_SETS, by pack), the Creator's for an episode made there (presentation `creator`, CREATOR_NAME_SET;
        owner, 2026-11-09), else None for the library's."""
        game = getattr(self.library, 'game_id', None)
        profile = GAMES.get(game)
        sets = getattr(profile, 'TRANSLATED_NAME_SETS', {})
        pack = record.get('pack_id') if isinstance(record, dict) else None
        key = sets.get(pack)
        if key is None and pack is not None:
            key = own_name_set(game, pack)
        if key is None and resources is not None:
            from .content import declared
            if declared(resources, 'creator'):
                key = getattr(profile, 'CREATOR_NAME_SET', None)
        return key

    def split_names(self):
        """Give each add-on game that shared the library's names table (the X360's, Claire Hart's, a user-made add-on's:
        own_name_set) a table of its own, once (owner, 2026-12-09; ROADMAP 3.69): a copy of the library's, so a name it
        used stays (a name two games use is then each game's own), less the case journals of other games. Any time,
        Secret in the Shadows-style journal keys (`{quest PACK.EPISODE ...}`, the Creator's journal_forms) leave the
        library's table for their game's: a sync or an older backup can bring them back. Only games with episodes here
        are split; one added later starts with an empty table. Returns whether anything changed."""
        library = self.library
        game = getattr(library, 'game_id', None)
        held = {record.get('pack_id') for record in getattr(library, 'episodes', None) or ()}
        owners = {}                                                 # own table key -> its packs held here
        for pack in held:
            key = own_name_set(game, pack) if pack is not None else None
            if key is not None:
                owners.setdefault(key, set()).add(pack)
        changed = False
        if not self.names_split:
            for key, packs in owners.items():
                table = self.name_sets.setdefault(key, {})
                if not table:                       # (an empty one too: a live game's, emptied by a restore)
                    table.update({name: value for name, value in self.names.items()
                                  if journal_pack(name) in (None, *packs)})
                    store = self.stores.get('')
                    if store:
                        self.stores.setdefault(key, dict(store))
                    changed = True
            self.names_split = True
        for key, packs in owners.items():
            moved = [name for name in self.names if journal_pack(name) in packs]
            for name in moved:
                self.name_sets.setdefault(key, {}).setdefault(name, self.names[name])
                del self.names[name]
            changed = changed or bool(moved)
        return changed

    def names_for(self, record, resources=None):
        """The name-replacement table an episode's sessions share (name_set's)."""
        key = self.name_set(record, resources)
        return self.names if key is None else self.name_sets.setdefault(key, {})

    def store_for(self, record, resources=None):
        """The game store an episode's sessions share (Session.share_store): its game's, by name_set's key ('' for the
        library's own)."""
        return self.stores.setdefault(self.name_set(record, resources) or '', {})

    def resume_path(self, episode):
        paths = [self.save_path(episode, automatic=auto) for auto in (True, False)]     # (dated alike: the autosave)
        paths = [p for p in paths if p.is_file()]
        stamps = [save_stamp(p) for p in paths] if len(paths) == 2 else []
        if stamps and None not in stamps:
            path = paths[stamps[1] > stamps[0]]
        else:
            path = max(paths, key=lambda p: p.stat().st_mtime_ns, default=None)
        if path is not None:
            try:
                stat = path.stat()
                if stat.st_size > 8 * 1024 * 1024:
                    return path  # Session.load reports the existing size limit.
                key = (path, stat.st_mtime_ns, stat.st_size)
                if key in self.ended_saves:
                    return None if self.ended_saves[key] else path
                known = self._ended_disk().get(path.name)
                # (a "not ended" from before ENDED_RULE is worked out again: a one-script story's end was among them)
                if (isinstance(known, list) and len(known) >= 3 and known[:2] == [stat.st_mtime_ns, stat.st_size]
                        and type(known[2]) is bool and (known[2] or known[3:] == [ENDED_RULE])):
                    ended = known[2]            # (checked at an earlier launch, the file unchanged since)
                else:
                    saved = json.loads(path.read_text(encoding='utf-8'))
                    pending = saved.get('pending') if isinstance(saved, dict) else None
                    ended = False
                    if isinstance(pending, dict) and pending.get('name') in ('episode_exit', 'finished'):
                        # A validated terminal checkpoint masks older progress.
                        # Keep the manual slot available for an explicit load.
                        ended = Session.from_snapshot(self.library.open_episode(episode), saved).episode_ended
                    self._ended_disk()[path.name] = [stat.st_mtime_ns, stat.st_size, ended, ENDED_RULE]
                    self._ended_dirty = True
                self.ended_saves[key] = ended
                if ended:
                    # A save left at the story's end: played to its end (this fills in finishes from before the
                    # marks were kept, while that save is the episode's latest).
                    self.finished.add(self.library.select(episode)['id'])
                    return None
            except (SaveError, OSError, ValueError, AttributeError):
                # Invalid saves remain resumable so loading reports the error;
                # a malformed completion marker must not discard progress.
                pass
        return path

    def _ended_disk(self):
        """ENDED_CACHE's entries: {save file name: [mtime_ns, size, ended, ENDED_RULE]}, {} when it is missing or unreadable."""
        if self._ended_known is None:
            try:
                data = json.loads((self.library.directory / ENDED_CACHE).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                data = None
            self._ended_known = data if isinstance(data, dict) else {}
        return self._ended_known

    def remember_ended(self):
        """Keep what resume_path worked out for the next launch (roadmap 3.16): each save's answer in ENDED_CACHE, by its
        name, time and size. A save left at a story's end was opened in full each launch to check it (0.9 s for this
        fork's test library on a PC; 12-13 s on the iPad, where the chooser's Sync and Data Management pages open a
        library for each game, 2026-11-19). Entries of saves gone are dropped."""
        if not self._ended_dirty:
            return
        self._ended_dirty = False
        folder = self.library.directory / 'saves'
        present = set(os.listdir(folder)) if folder.is_dir() else set()
        known = {name: value for name, value in self._ended_disk().items() if name in present}
        self._ended_known = known
        target = self.library.directory / ENDED_CACHE
        try:
            with tempfile.NamedTemporaryFile('w', dir=self.library.directory, prefix='.ended-', suffix='.json',
                                             delete=False, encoding='utf-8', newline='\n') as stream:
                temporary = Path(stream.name)
                stream.write(json.dumps(known, separators=(',', ':')))
            temporary.replace(target)
        except OSError:
            pass                                # (only a cache: the next launch checks again)

    def persist(self):
        data = dict(version=1, selected=self.selected, music=self.music, sound=self.sound, vibration=self.vibration,
                    device_vibration=self.device_vibration,
                    order=self.order, episode_sorts=dict(sorted(self.episode_sorts.items())),
                    music_volume=self.music_volume, sound_volume=self.sound_volume, logging_disabled=self.logging_disabled,
                    warp_unlocked=self.warp_unlocked, split_offered=self.split_offered, finished=sorted(self.finished),
                    **write_trophies(self.trophies, self.chapter_trophies), played=dict(sorted(self.played.items())),
                    **write_lines(self.read_lines),
                    show_trophies=self.show_trophies,
                    bonus_scenes=self.bonus_scenes,
                    hd_art=self.hd_art,
                    preferred_language=self.preferred_language, choice_hints=self.choice_hints,
                    skip_minigames=self.skip_minigames, skip_promos=list(self.skip_promos), story_corrections=self.story_corrections,
                    restore_sd_scenes=self.restore_sd_scenes,
                    autoplay=self.autoplay, autoplay_speed=self.autoplay_speed,
                    disable_choice_timer=self.disable_choice_timer,
                    side_panels=self.side_panels, hd_backdrop=self.hd_backdrop, hires_portraits=self.hires_portraits,
                    ms3_characters=self.ms3_characters, java_look=self.java_look, brew_08_backgrounds=self.brew_08_backgrounds, hollywood_art=self.hollywood_art, dsi_backgrounds=self.dsi_backgrounds, dsi_pixels=self.dsi_pixels, smartphone_music=self.smartphone_music, word_grid_skin=self.word_grid_skin, grids_as_memory=self.grids_as_memory, skip_ahead=self.skip_ahead, show_read_lines=self.show_read_lines, show_picked_choices=self.show_picked_choices, show_unseen_counts=self.show_unseen_counts, undo=self.undo, up_next=self.up_next, ch_portraits=self.ch_portraits, ch_backdrop=self.ch_backdrop, dim_backdrops=self.dim_backdrops, ch_43=self.ch_43, cast_couples=self.cast_couples, date_salvage=self.date_salvage, ch_dialogue=self.ch_dialogue, sd_portraits=self.sd_portraits, sd_tints=self.sd_tints, claire_powerups=self.claire_powerups, claire_round_style=self.claire_round_style,
                    unlimited_hints=self.unlimited_hints, arena_minigames=self.arena_minigames, arena_skin=self.arena_skin,
                    skip_sound_prompt=self.skip_sound_prompt, controller_confirm=self.controller_confirm,
                    grid_controls=self.grid_controls, text_animation=self.text_animation,
                    limited_animations=self.limited_animations, dark_mode=self.dark_mode, text_size=self.text_size, menu_text_size=self.menu_text_size,
                    # In the order written: replacement walks the table in that order. (As they can be read back: a script
                    # may store under any text, an empty one too.)
                    names=kept_names(self.names)[0], name_sets=kept_tables(self.name_sets), names_split=self.names_split,
                    stores={key: table for key, table in kept_tables(self.stores, kept_store).items() if table})
        # The stars first (FAVORITES_FILE): player.json, written next, no longer holds them.
        starred = dict(sorted(self.favorites.items()))
        path = self.library.directory / FAVORITES_FILE
        if starred != self._favorites_kept and (starred or path.exists()):
            write_text(path, json.dumps(dict(version=1, favorites=starred)), '.player-')
            self._favorites_kept = starred
        write_text(self.path, json.dumps(data), '.player-')     # (dumps encodes in C; dump token by token in Python)
        if self.shared is not None:
            # (a game's own values go to it, and the shared ones stay what a game opened for the first time takes)
            per_game = self.game_key is not None and hasattr(self.shared, 'set_game_preferences')
            self.shared.set_preferences({key: getattr(self, key) for key in SHARED_PREFERENCES
                                         if not (per_game and key in PER_GAME_PREFERENCES)})
            if per_game:
                self.shared.set_game_preferences(self.game_key, {key: getattr(self, key) for key in PER_GAME_PREFERENCES})

    _favorites_kept = None

    game_key = None                 # the game the library is open as (a chooser key), whose own values these are

    def use_game(self, key, own_skin=None, own_backdrop=None, own_tune=None):
        """Open as game `key` (a chooser key): its own values of PER_GAME_PREFERENCES, or for a game opened the first
        time the shared ones (as saved before games kept their own; not the game opened before it), Story UI on the
        game's own skin (`own_skin`) or Off, Title Screen Music on the game's own tune (`own_tune`, 'shs' / 'cod' or an
        add-on's; a kept Default or Auto becomes it), and Backdrop on the game's own add-on's (`own_backdrop`, a
        CH_BACKDROPS or manifest key) when it has one."""
        self.game_key = key
        stored = (getattr(self.shared, 'per_game', None) or {}).get(key) or {}
        shared = getattr(self.shared, 'preferences', None)
        shared = accepted_preferences(shared) if isinstance(shared, dict) else {}
        if not hasattr(self, '_first_values'):
            self._first_values = {name: getattr(self, name, None) for name in PER_GAME_PREFERENCES}
        for name in PER_GAME_PREFERENCES:
            value = stored.get(name)
            if value is not None and shared_preference(name, value):
                if name == 'title_music' and value in ('default', 'auto') and own_tune is not None:
                    value = own_tune
                setattr(self, name, value)
                continue
            value = shared.get(name, self._first_values[name])
            if value is None:
                continue                                # (a state without it: a test's stand-in)
            if name == 'ch_dialogue':
                # (a game with a skin of its own starts on it, whatever the shared one was: Claire Hart Classic opened
                # first after Secret in the Shadows' skin had been chosen took the sequel's; the others Off. Smoke test
                # 2026-12-02: the shared value is the last game's, so Cause of Death opened first after Claire Hart
                # Classic wore Classic's skin unasked)
                value = own_skin or 'off'
            elif name == 'ch_backdrop' and own_backdrop is not None:
                value = own_backdrop
            elif name == 'title_music' and (value in ('default', 'auto') or '/' in key):
                value = own_tune or 'default'
            setattr(self, name, value)

    def spare_session(self, episode):
        """The story from the newest other copy of it that loads, when its latest save doesn't (owner, 2026-12-29; audit
        WIP-9): (the session, what the copy was: SPARE_COPIES' key), or None. Its two save slots, Undo's saves and the
        Decision Tree's of each scene, by when each was written; one at a story's end or that can't be read is passed over.
        Undo's go by their own order, and its latest comes before an earlier point of the same playthrough whatever the
        files' dates say (audit FX3-1)."""
        from .undo import UndoChain, directory
        resources = self.library.open_episode(episode)
        record_id = resources.record['id']
        copies = [('save', self.save_path(record_id, automatic=auto)) for auto in (True, False)]
        chain = UndoChain(directory(self.library.directory, record_id))
        undo = [chain.folder / f'{number}.json.gz' for number in reversed(chain.numbers())]
        try:
            copies += [('scene', path) for path in Session.tree_files(resources)[1].glob('*.json.gz')]
        except (AttributeError, KeyError):
            pass                                # (an episode with no place for a tree)
        dated = []
        for kind, path in copies:
            try:
                dated.append((path.stat().st_mtime_ns, kind, path))
            except OSError:
                continue
        when = []
        for path in undo:
            try:
                when.append(path.stat().st_mtime_ns)
            except OSError:
                continue
        dated = [(max(when, default=0), 'undo', path) for path in undo] + dated
        for _, kind, path in sorted(dated, key=lambda copy: copy[0], reverse=True):     # (a stable sort: Undo's in order)
            try:
                if kind == 'save':
                    session = Session.load(resources, path)
                else:
                    held = read_packed_save(path)
                    session = Session.from_snapshot(resources, held['save'] if kind == 'undo' else held)
                    if kind == 'scene':
                        session.advance()       # (saved before the scene's first screen: Session.warp)
                if session.pending is not None and not session.episode_ended:
                    later = None
                    if kind != 'undo':
                        try:
                            later = chain.further_on(session)
                            later = later and Session.from_snapshot(resources, later)
                        except Exception as error:      # noqa: BLE001 -- the copy found is good
                            logging.warning("Undo's latest save of the story cannot be loaded: %s", error)
                            later = None
                    if later is not None and later.pending is not None and not later.episode_ended:
                        return later, 'undo'
                    return session, kind
            except Exception as error:          # noqa: BLE001 -- the next one down may do
                logging.warning('Another copy of the story, %s, cannot be loaded: %s', path.name, error)
        return None

    def session(self, episode, *, resume=True, loaded=None):
        """The episode's session, from its latest save or (without `resume`) from the start; `loaded`: spare_session's."""
        resources = loaded.resources if loaded is not None else self.library.open_episode(episode)
        if hasattr(resources, 'check_addons'):
            resources.check_addons()            # shshd-runtime: a clear message, not missing art, without its addon
        path = self.resume_path(episode) if resume and loaded is None else None
        if path is None and loaded is None:
            from .undo import clear
            clear(self.library.directory, resources.record['id'])     # a fresh start: the last playthrough's undo chain goes
        session = loaded if loaded is not None else Session.load(resources, path) if path else Session(resources)
        # Shared before the intro skips below run the opening script: a name it sets there ("$matt" back to "you" in
        # Hector's Guide) must reach the table, not lose to the last playthrough's value when the window shares it.
        session.share_names(self.names_for(resources.record, resources))
        session.share_store(self.store_for(resources.record, resources))
        # The player's answers to what a story may ask before its first screen (service 70's queries), set before the intro
        # skips below run the opening: they did, with these unset, and Day of Diss on the g54 (Skip Upsell Intros on) took
        # its no-cutscene branch for good (owner, 2026-11-11). The player sets them again as it takes the session.
        session.cutscenes = self.cutscenes
        session.nr_arena = self.arena_minigames
        session.cast_couples = self.cast_couples
        session.date_salvage = self.date_salvage
        session.grids_as_memory = self.grids_as_memory
        session.skip_arena = self.skip_minigames
        session.skip_promos = tuple(self.skip_promos)        # (the line-level skip: Session.advance)
        session.story_corrections = self.story_corrections
        if getattr(resources, 'library', None) is not None:
            resources.library.restore_sd_scenes = self.restore_sd_scenes   # (content.EpisodeResources._sd_scene)
            resources.library.story_corrections = self.story_corrections   # (its flipped portraits: ._facing)
        # (ROADMAP 3.67: opened from the other half's link question, Session.link_arrival; this start only)
        session.link_arrival, self.arriving = self.arriving == resources.record['id'], None
        # (C4: a bundle's chapter menu marks the chapters with their trophy, as Extras' Show Trophies says)
        session.show_trophies = self.show_trophies
        session.bonus_scenes = self.bonus_scenes
        self.adopt_carried(resources.record)
        session.earned_chapters = frozenset(self.chapter_trophies.get(resources.record['id'], ()))
        # (High School Story's ad opening: Skip Promos' Surveys & Link Questions passes it as the episode plays.)
        self.process.attach(session, restored=path is not None or loaded is not None)
        self.selected = resources.record['id']
        try:
            self.persist()
        except OSError as error:
            # (Playing needs no room: with a full disk no story could be opened. A failed autosave tells the player. WIP-7)
            logging.warning('Could not keep the last story opened: %s', error)
        return session

    def adopt_carried(self, record):
        """An updated copy whose scripts are the old one's (content.move_episode_files; its `carries`, the old copies'
        ids) takes over what is kept here under those ids and read by the episode's own id: the lines read (F4) and a
        bundle's chapters earned (C4). Finished, trophies and last played look through `carries` instead. Owner,
        2026-12-02: an update left them behind. So does a newer version with other scripts, for the copies it replaced
        (its `follows`; owner, 2026-12-08): lines read are kept by text as well as place (unread.py), so the % read
        still counts them. Returns whether anything moved."""
        new, moved = record['id'], False
        for old in progress_ids(record):
            for table in (self.read_lines, self.chapter_trophies):
                if old != new and old in table:
                    table.setdefault(new, set()).update(table.pop(old))
                    moved = True
        return moved

    def adopt_older(self):
        """adopt_carried for every episode: after a sync or a restored backup, whose lines may be an older build's."""
        for record in getattr(self.library, 'episodes', ()):
            self.adopt_carried(record)

    def adopt_split(self, progress):
        """Packs split into episodes (pack_split.apply; owner, 2026-12-05: progress moves): each (old record, new record,
        scripts, role) of `progress` hands the new one what the player earned in the old. Another copy of the same story
        (`scripts` None) hands over all of it. A pack's story (`scripts`, its scripts in the pack) hands over a bundle's
        chapter trophy earned in those scripts, the lines read in them, and when it was last played; a side-story pack's
        own story (role 'main') also its finished mark and its trophy. Returns whether anything changed."""
        changed = False

        def add(table, key):
            nonlocal changed
            if key not in table:
                table.add(key)
                changed = True
        for old, new, scripts, role in progress:
            o, n = old['id'], new['id']
            if o == n:
                continue
            if scripts is None or role == 'main':
                if o in self.finished:
                    add(self.finished, n)
                if o in self.trophies:
                    add(self.trophies, n)
            # (a starred pack: each of its stories is starred; ROADMAP 3.84)
            if o in self.favorites and abs(self.favorites[o]) > abs(self.favorites.get(n, 0)):
                self.favorites[n] = self.favorites[o]
                changed = True
            if scripts is None:
                continue
            names = {str(s) for s in scripts}
            if self.chapter_trophies.get(o, set()) & set(scripts):
                add(self.trophies, n)
            lines = {key for key in self.read_lines.get(o, ()) if key.split(':', 1)[0] in names}
            if lines - self.read_lines.get(n, set()):
                self.read_lines.setdefault(n, set()).update(lines)
                changed = True
            if o in self.played and self.played[o] > self.played.get(n, 0):
                self.played[n] = self.played[o]
                changed = True
        return changed

    def keep_trophies(self, session):
        """C4: the trophies `session` has earned, added to the player's (score_lines.merge). Returns whether any were new;
        the caller persists (checkpoint does). A mini-game of its own (Session.arcade) earns none."""
        if getattr(session, 'arcade', None) is not None:
            return False
        if hasattr(session, 'note_case_trophy'):
            session.note_case_trophy()          # (I1: a Claire Hart case's rounds trophy, at its end)
        if not getattr(session, 'trophies', None):
            return False
        from .score_lines import merge
        record = session.resources.record
        from .episode_split import table_name
        return merge(self.trophies, self.chapter_trophies, record['id'], table_name(record), session.trophies)

    def settle_trophies(self):
        """C4: a bundle whose chapters are all earned (merged from Sync or a backup) has its own trophy."""
        from .score_lines import complete
        for record_id, chapters in self.chapter_trophies.items():
            if record_id in self.trophies:
                continue
            try:
                name = self.library.select(record_id).get('name', '')
            except (KeyError, ValueError, AttributeError):
                continue                        # (an episode no longer in the library: kept for when it's back)
            if complete(name, chapters):
                self.trophies.add(record_id)

    save_refused = None     # what to tell the player of the last checkpoint, when its save was one that wouldn't load again

    def checkpoint(self, session, *, check=True):
        """Write the episode's autosave. With `check` (leaving a story or the app, and a computer's save each minute; a
        phone's goes without: about 10 ms on a PC, several times that there), a save that this build could not load again
        never takes the place of the one before, which stays the one to continue; the new one is kept beside it as
        `.corrupt`, and `save_refused` says so."""
        if getattr(session, 'arcade', None) is not None:
            return None             # (an Endless mini-game keeps its own run: arcade.py)
        if getattr(session, 'broken', False) is True or session.pending is None:
            return None             # (stopped halfway through a step by an error: its last save stays)
        self.keep_trophies(session)
        path = self.save_path(session.resources.record['id'], automatic=True)
        self.save_refused = None
        fault = session.save_fault() if check and path.is_file() and isinstance(session, Session) else None
        if fault is not None:
            logging.error('The new save cannot be loaded again, so the one before is kept: %s', fault)
            session.save(path.with_name(path.name + '.corrupt'))
            self.save_refused = refused_text(path.stat().st_mtime if Session.loads(session.resources, path) else None)
        else:
            session.save(path)
            keep_newest(path, self.save_path(session.resources.record['id'], automatic=False))
        self.selected = session.resources.record['id']
        self.persist()
        return path


# What the player is told of the copy a damaged save's story was opened from (MenuState.spare_session)
SPARE_COPIES = {
    'save': "This story's latest save is damaged, so it was opened from your other saved game.",
    'undo': "This story's latest save is damaged, so it was opened from a point shortly before it.",
    'scene': "This story's latest save is damaged, so it was opened from the last scene in its Decision Tree."}


def ago(seconds):
    """How long ago something was, in words: "less than a minute ago", "5 minutes ago", "3 days ago"."""
    for size, unit in ((86400, 'day'), (3600, 'hour'), (60, 'minute')):
        if seconds >= size:
            count = int(seconds // size)
            return f'{count} {unit}{"s" if count != 1 else ""} ago'
    return 'less than a minute ago'


def refused_text(kept):
    """What the player is told when a story's save would not load again (owner, 2026-12-29; audit FXD-1). `kept`: when the
    save that stays was made (Unix seconds), None if there is no good one. (Until the app closes, the story itself waits.)"""
    text = "This point in the story can't be saved."
    if kept is None:
        return text + ' Continue past it before you close the app, or you may lose your place.'
    return (f'{text} Continue past it before you close the app, or the story will go back to your last good save, made '
            f'{ago(max(0, time.time() - kept))}.')


def keep_newest(path, other):
    """The save just written to `path` dated after `other`, whatever the clock says: Continue opens the later of the two. With
    the clock set back since Save Progress was used, it opened that older slot, and the next autosave took the place of the
    game further on (audit WIP-10)."""
    try:
        after = other.stat().st_mtime_ns
        if path.stat().st_mtime_ns <= after:
            # (2 ms: past what a file system rounds a date to, but for FAT's 2 s, where a tie is the autosave's)
            os.utime(path, ns=(after + 2_000_000, after + 2_000_000))
    except FileNotFoundError:
        pass
    except OSError as error:
        logging.warning('Could not date %s: %s', path.name, error)


def main_button_x(bank, index, progress, *, exiting=False):
    """000df488/000df270: MoveBy distances in the retained parent space."""
    group, button = bank.rectangle(74, 0), bank.rectangle(75, 0)
    width = 155 if index == 3 else button.width
    travel = int(button.width * 2.6) - 20 * index
    child_x = -width + (-50, -5, 2, -35)[index] + travel
    if exiting:
        child_x -= int(group.width // 2 + child_x) * progress
    else:
        child_x -= travel * (1 - progress)
    return round(-group.width / 2 + child_x - width / 2)


def main_button_rects(bank):
    """000df488 + 00147df8: native four-item vertical menu, 5px gaps.

    The background is layout 74; live buttons are layout 75 (184x28),
    independently positioned over it. The fourth uses the paid/ad-free width.
    """
    group = bank.rectangle(74, 0)
    button = bank.rectangle(75, 0)
    widths = (button.width, button.width, button.width, 155)
    total_height = button.height * 4 + 15
    top = 480 - (group.height // 2 + 5) - total_height / 2
    return tuple(Rect(main_button_x(bank, i, 1),
                      round(top + i * (button.height + 5)), w, button.height)
                 for i, w in enumerate(widths))
