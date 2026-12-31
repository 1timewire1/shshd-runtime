"""Shared application lifecycle: import, menu, episode sessions and shutdown.

The executable starts here with no game data. A host supplies graphics/input
primitives; imports run on a worker and publish a validated library atomically.
"""
import argparse
import errno
import functools
import json
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import logging
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import threading
import time
import tempfile

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
from .graphics import faded
from . import graphics as pygame

from .app_icon import icon_surface, set_window_icon
from .app_info import PROJECT_URL
from .content import (ContentError, ContentLibrary, ReplaceAddons, ReplaceSavedEpisodes, file_digest, has_library, import_game,
                      is_bundled, progress_ids)
from .desktop import Desktop, SIZE, DEFAULT_WINDOW_SIZE
from .application_hd import WARP_UNLOCKED_MENU, HdShell
from .desktop_app_hd import BROWSER_ROW, AppScreens
from .desktop_episode_list_hd import HdEpisodeList
from .desktop_episode_picker import FRAME as PICKER_FRAME, HdEpisodePicker
from .hd_scale import S
from . import addon_help
from .animation_curves import ease_in_out
from .desktop_pause import PAUSE_OPEN_MS, pause_scale
from .desktop_pause_hd import HdPauseMenu
from .desktop_menu import MenuRenderer
from .episode_picker import PickerModel, PREVIEWS_KEPT
from . import episode_thumbnails, frame_log
from .languages import TITLE_LANGUAGES
from .launcher import APP_NAME, locations_unread
from .games import GAMES, game_id, has_translated_minigames
from .ui_sound import UiSounds
from .music_stream import FADE_MS
from .menu import (EPISODE_HEADER_HEIGHT, EPISODE_ROW_HEIGHT, SPARE_COPIES, MenuState, kept_names, kept_store, kept_tables,
                   SHARED_PREFERENCES, accepted_preferences, default_library, group_episodes, preference_defaults,
                   remember_library, shared_preference)
from .minigames import MINIGAMES
from .rounds import LostWay
from .runtime import FileInUse, NewerSaveError, SaveError, Session
from .settings import AppSettings
from . import frame_shape
from . import dark_mode
from . import mini_games, moves, problem_report, replays, safety
from . import menu_text
from . import text_size
from . import motion as ui_motion
from .frame_shape import CHOICES as ASPECT_RATIOS
from .game_chooser import RECENTLY_PLAYED, wide_scene_packs
from .game_links import web_page
from .updates import UPDATE_TITLE, UpdateCheck, opens_page, update_offer
from .pointer import ButtonPress
from .staged_import import (ARCHIVE_SUFFIXES, FONT_SUFFIXES, copy_fonts as copy_staged_fonts, discover as discover_staged_import,
                            add_content_text, import_bulk, import_staged, not_fonts_text, staged_archive, staged_import_directory)
from .vm import VMError
from .addon_features import game_table


def copy_fonts(library, fonts):
    """Add Content's fonts copied into the library's `fonts/`, as Bulk Import copies them (vector_text finds a font
    there by its file name); (how many are there now, the names of those left out as no fonts)."""
    refused = copy_staged_fonts(list(fonts), library.directory)
    return sum((library.directory / 'fonts' / font.name).is_file() for font in fonts if font.name not in refused), refused


ERRORS = (ContentError, SaveError, VMError, OSError, ValueError, pygame.error)
# (A game's own menus show four lines of about 43 letters.)
SAVES_WAITING = ("Another program is using a story's saved game: close it, then open this game again before you play that "
                 'story.')
SAVE_BACK = "This story's saved game was in use by another program. It's back now: open the story again to continue it."
STORY_IN_USE = ("This story's save can't be read right now. It's kept as it is: another program may be using it, or its drive may be "
                'offline. Try again in a moment.')
LOCATIONS_UNREAD = ("The list of where your games are can't be read right now. If a game is missing, close the app and open it "
                    "again in a moment. Your saved games are safe.")
AUTOSAVE_MS = 60000     # SHSEngine::onTick saves the game every 60 s of play
# ...but not while a minigame plays (owner, 2026-11-16): a save is a stalled frame (109 ms on the g54 in the X360 Diss
# Battle), so one that falls due mid-game waits until the game is over, when the story has the screen again.
AUTOSAVE_HELD = MINIGAMES | {'arena_entrance', 'arena_frame', 'arena_menu', 'arena_info', 'arena_exit'}
# This fork: the HD launch waits at most this long past its loading screen for the update check (it usually finishes
# during loading), so an offer comes before "Play with sound?"; a later answer waits for the idle main menu.
UPDATE_WAIT = 2.5


def folder_lines(path, width=34):
    """A folder's path as lines of at most about `width` characters, broken after its separators (a text page wraps
    at spaces only, and a path has none)."""
    parts = [part for part in str(path).replace('\\', '/').split('/')]
    lines, line = [], ''
    for index, part in enumerate(parts):
        piece = part + (os.sep if index < len(parts) - 1 else '')
        if line and len(line) + len(piece) > width:
            lines.append(line)
            line = ''
        line += piece
    return lines + [line] if line else lines


# Storage's parts of a library folder: (label, its names in the folder); `content/` is split by its files' kind.
STORAGE_PARTS = (('Episodes', ('library.json',)), ('Saved games', ('saves', 'player.json', 'favorites.json', 'replays', 'arcade.json', 'arcade-log.jsonl')), ('Decision Tree', ('dtsaves', 'dtview', 'dtview_tree.json')),
                 ('Previews', ('thumbs',)), ('HD art', ('hd_twins',)), ('Fonts', ('fonts',)))
# Verify Library's names for the manifest's own files (not episodes).
APP_FILES = (('apk', 'The Android app'), ('ipa', 'The iOS app'), ('hd_ipa', 'The SHS HD app'),
             ('music_apk', 'The music APK'), ('shs_hd_art', 'The SHS HD art app'), ('store', 'The store listing'),
             ('descriptions', 'The episode descriptions'))


# Data Management's episode lists: (the list's title, its verb button, the notice when no episode fits, the busy
# card's title while its work runs).
EPISODE_CHOICES = {
    'delete_episodes': ('Delete Episodes', 'Delete', ('No Episodes', 'Every episode is built in or being played.'),
                        'Deleting episodes'),
    'export_episodes': ('Export Episodes', 'Export', ('No Episodes', 'The library has no episodes.'),
                        'Exporting episodes'),
    'reset_trees': ('Reset Decision Tree', 'Reset', ('No Trees', 'No episode has a Decision Tree yet.'),
                    'Resetting trees'),
    # Owner, 2026-11-21: Mark as Finished sets the finished mark (the lists' green play icon); the finished ones start ticked.
    'mark_read': ('Mark as Finished', 'Save', ('No Episodes', 'The library has no episodes.'), 'Saving'),
    # Owner, 2026-11-28 (C4): Mark Trophies sets the best-score trophy by hand; a ticked one is finished too, an unticked
    # one loses its trophy (and its chapters'). Only episodes that can earn one are listed.
    'mark_trophies': ('Mark Trophies', 'Save', ('No Episodes', 'No episode here has a best-score trophy.'), 'Saving'),
}


# shshd-runtime (owner, 2026-12-09; ROADMAP 3.69, DATA_MANAGEMENT_PLAN.md): the Data Management actions that act on the
# open game alone (data_scope.game_scope), each added as its stage scopes it; the rest still act on the whole library.
SCOPED_ACTIONS = frozenset({'delete_saves', 'reset_names', 'mark_read', 'mark_trophies', 'delete_episodes',
                            'export_episodes', 'reset_trees', 'reset_settings', 'back_up', 'restore',
                            'sync_send', 'sync_receive', 'library_info', 'storage', 'verify_library',
                            'rebuild_previews', 'manage_addons', 'delete_game', 'edit_names'})
RESTORE_ROWS = 8                # Restore Progress lists this many of the newest backups
# Backups / Exports Folder (a computer's, owner 2026-10-30): settings key -> (the file browser's kind, its Data page).
FOLDER_ROWS = {'backup_folder': ('backups', 'data:progress'), 'export_folder': ('exports', 'data:episodes')}
FOLDER_LABEL = 22               # the rows' value: a longer folder name is shortened to this many characters


# A library's own parts (Delete Library removes these and nothing else its folder holds): library.json first, so a
# delete cut short never leaves a library the app would try to open; and the folders a job stages in (`.sync-...`).
# shshd-runtime: also DSi Backgrounds' record of the episodes that show them (dsi.COVERAGE_FILE; it kept the folder after a
# delete on the g54, 2026-11-19).
# Also the imports' checks (ContentLibrary.CONTENT_CHECKS) and the ended saves' cache (menu.ENDED_CACHE), and their
# half-written copies: left behind, they kept a deleted library's folder, and Bulk Import took it for a library ("...
# already has a library. Nothing was imported.", the iPad, 2026-11-22).
LIBRARY_PARTS = ('library.json', 'content', 'saves', 'dtsaves', 'dtview', 'dtview_tree.json', 'player.json', 'thumbs',
                 'hd_twins', 'sd_portraits', 'fonts', 'derived', 'dsi_backgrounds.json', 'content_checks.json', 'ended_saves.json',
                 'player.json.corrupt', 'player.json.newer', 'favorites.json', 'favorites.json.corrupt', 'library_id.json', 'arcade.json', 'arcade.json.corrupt', 'arcade-log.jsonl', 'replays',
                 'split-pending.json', 'set_aside', 'library.json.bak', 'library.json.corrupt')      # (Mini-Games: Endless' scores, the games kept to play again)
LIBRARY_STAGES = ('.sync-', '.sync-send-', '.restore-', '.merge-', '.exp-import-', '.player-', '.library-', '.checks-',
                  '.ended-', '.arcade-', '.dtview-')

# What an import unpacks beside the libraries, for its length (staged_import.import_bulk, content.import_game, sort_content).
SHARED_STAGES = ('.exp-bulk-', '.exp-import-', '.add-content-')
STAGE_AGE_S = 3600


def stale_stages(directories, age_s=STAGE_AGE_S):
    """The working files an import, a sync or a restore left in or beside the libraries at `directories` when the app was
    ended in the middle (audit IMP-11, PLAT-03): nothing removed them, and a bulk import's are as large as its archive. Only
    those untouched for `age_s`: another program (the command line's importer) may be at work in the folder."""
    found, before = [], time.time() - age_s
    folders = {Path(directory): LIBRARY_STAGES for directory in directories}
    for directory in list(folders):
        folders.setdefault(directory.parent, SHARED_STAGES)
    for folder, prefixes in folders.items():
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            try:
                if (entry.name.startswith(prefixes) and not entry.is_symlink()
                        and entry.stat(follow_symlinks=False).st_mtime <= before):
                    found.append(Path(entry.path))
            except OSError:
                pass
    return found


def remove_stages(paths):
    import shutil
    for path in paths:
        try:
            shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
            logging.warning('Removed what an unfinished job left: %s', path.name)
        except OSError as error:
            logging.warning('Could not remove %s: %s', path.name, error)


FOLDER_TAKEN = 'The folder {} has other files in it. Open the app with an empty folder, or without one.'


def takes_import(directory):
    """Whether a game may be imported into this folder as it is: one of the app's own places, or one with nothing in it but
    what a library leaves. A folder of the player's own (the command line's) with other things in it isn't: the game's
    files would go in among them, and Delete Library then takes the parts it knows by name (audit FX3-4)."""
    from .launcher import user_data_directory
    directory = Path(directory)
    if not directory.is_dir():
        return True
    if directory.resolve().is_relative_to((user_data_directory() / 'libraries').resolve()):
        return True
    return all(path.name in LIBRARY_PARTS or path.name.startswith(('.', *LIBRARY_STAGES))
               or path.name.lower() in ('desktop.ini', 'thumbs.db') for path in directory.iterdir())


def remove_library(directory):
    """Delete a library's own parts, then its folder if nothing else is left in it. Returns how many files could not be
    removed (in use)."""
    import shutil
    directory = Path(directory)
    left = []
    for name in LIBRARY_PARTS:
        path = directory / name
        if path.is_dir():
            # onexc is Python 3.12's; onerror, the same call, every version this supports (3.10 on).
            note = (lambda function, failed, error: left.append(failed))
            shutil.rmtree(path, **({'onexc': note} if sys.version_info >= (3, 12) else {'onerror': note}))
        elif path.exists():
            try:
                path.unlink()
            except OSError:
                left.append(path)
    for path in directory.iterdir() if directory.is_dir() else ():
        if path.name.startswith(LIBRARY_STAGES):
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
    try:
        directory.rmdir()
    except OSError:
        pass                                            # something of the player's own is there: it stays
    return len(left)


def kept_text(count):
    """What the chooser's Add Content adds to its notice for older copies kept for their saved games."""
    return f' {count} older cop{"ies" if count != 1 else "y"} with a saved game kept beside the new.' if count else ''


def disk_size(path):
    """Bytes a file, or a folder with everything in it, takes (0 for one that is gone)."""
    try:
        if path.is_file():
            return path.stat().st_size
        return sum(item.stat().st_size for item in path.rglob('*') if item.is_file())
    except OSError:
        return 0


def size_text(size):
    if not size:
        return 'None'
    for unit, scale in (('GB', 1e9), ('MB', 1e6), ('KB', 1e3)):
        if size >= scale:
            return f'{size / scale:.1f} {unit}'
    return f'{size} bytes'


def progress_answer(app, name, library, kept, work):
    """A question about every episode's progress (which are finished, when each was played), its answer kept while the
    library's episodes and `kept`, the set or dict it is asked of, stay the same: a list sorted by one asks each frame.
    The caller gets a copy of its own."""
    if not hasattr(library, 'episodes_key') or not hasattr(app, '__dict__'):
        return work()
    answers = app.__dict__.setdefault('_progress_answers', {})
    key = library.episodes_key()
    held = answers.get((name, id(library)))
    if held is None or held[0] != key or held[1] != kept:
        if len(answers) > 24:                       # (libraries let go since)
            answers.clear()
        held = answers[name, id(library)] = key, kept.copy(), work()
    return held[2].copy()


def library_answer(method):
    """An Application question about the library alone, kept until its episodes, addons or HD app change: Options asks a
    dozen of them every frame, and each scanned the library (g54, 2026-11-09: about 12 ms a frame)."""
    from functools import wraps
    name = method.__name__

    @wraps(method)
    def answer(self):
        library = getattr(self, 'library', None)
        if not library:
            return method(self)
        key = (id(library), library.episodes_key() if hasattr(library, 'episodes_key') else None,
               getattr(library, 'hd_ipa', None) is not None)
        store = self.__dict__.get('_library_answers')
        if store is None or store[0] != key:
            store = self.__dict__['_library_answers'] = (key, {})
        if name not in store[1]:
            store[1][name] = method(self)
        return store[1][name]
    return answer



def flip_frame():
    """shshd-runtime: present the frame (pygame.display.flip), Choice Hints' worker free to run while it waits."""
    from .desktop_choice import frame_gap
    with frame_gap():
        pygame.display.flip()


def frame_work(method):
    """shshd-runtime: a part of a frame's work (Application.render, tick): Choice Hints' worker waits while it runs
    (desktop_choice.frame_begin), so a preview only takes the time a frame leaves."""
    from functools import wraps

    @wraps(method)
    def run(self, *args, **kwargs):
        from .desktop_choice import frame_begin, frame_end
        frame_begin()
        try:
            return method(self, *args, **kwargs)
        finally:
            frame_end()
    return run



def stores_data(stores):
    """The game stores (MenuState.stores) as player.json writes them: {set: {"key": value}} (HSS_HU_PLAN.md H2)."""
    return {key: {str(k): v for k, v in table.items()} for key, table in stores.items() if table}


# A story's pause menu whose option can't be written: it holds until the app closes.
NOT_SAVED = "That option couldn't be saved, so it won't be kept."


# The automatic save, each minute of play, failed more than once in a row.
AUTOSAVE_FAILED = "Automatic saves aren't working. This device may be out of space."


def plays_arcade(game):
    """Whether `game` (the story window, or None) has a mini-game of its own open (arcade.py's Endless, replays.py), which the app keeps nothing of."""
    return getattr(getattr(game, 'session', None), 'arcade', None) is not None


class Application:
    shell = None            # the HD launch flow / main menu, when an HD bundle is imported
    menu_sound = None       # the main menu's music (a Sound, so a paused episode keeps its own stream)
    menu_fade = None        # ticks when the Music switch started fading it out (music_stream.FADE_MS)
    menu_music_thread = True    # the menu's song decoded on a worker (play_menu_music); tests may decode at once
    _menu_job = None        # the song being decoded: dict(done, sound, error), until _collect_menu_music takes it
    ui_sounds = None        # the selected game's interface sounds (ui_sound.py), loaded on first use
    end_record = None
    report = None           # Report a Problem's page (desktop_report.ReportPage) while it is open, over whatever was
    report_draft = ''       # a comment typed there and not sent
    report_transport = None # a host's own way to send one (iOS: a call as problem_report.post's), else that
    crash_watch = None      # how the last run ended, and this one's mark (crash_watch.CrashWatch), where the host keeps one
    reports_due = False     # whether the reports kept from another time are still to go out (tick)
    file_picker = None      # a phone's own file picker: file_picker(kind)
    copy_out = None         # a phone's way to put a backup somewhere outside the app: copy_out(path) (owner, 2026-12-29)
    data_folder = None      # the app's data folder where a host has its own, else launcher.user_data_directory's
    from_pad = False        # whether the last press was a controller's

    def __init__(self, directory=None, *, audio=True, game_key=None, file_picker=None,
                 library_root=None, url_opener=None, settings_path=None,
                 update_fetcher=None, check_updates=True, game_libraries=None, can_quit=True, update_page=False):
        if game_key is not None and game_key not in GAMES:
            GAMES[game_key]  # Explain which optional game component is missing.
        if not GAMES:
            raise ContentError('No game adapters are installed. Install the shshd-runtime-shs or shshd-runtime-cod package '
                               'from the release (docs/SDK.md).')
        default_game = next(iter(GAMES))
        pygame.display.init()
        pygame.font.init()
        set_window_icon()       # before the window opens, so it never shows pygame's default icon
        # Wider than the 2:3 menu/UI layout so an HD episode's background can
        # show real extra content around it once one is opened (see Desktop).
        self.window = pygame.display.set_mode(DEFAULT_WINDOW_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption('Surviving High School')
        self.remember_location = directory is None and library_root is None
        # One RuntimeProcess per game and package kind (exp-runtime v0.6.0): the native app keeps its random
        # generators and fonts across episodes, so reopening a library continues them (process.py).
        self.processes = {}
        self.file_picker = file_picker
        self.url_opener = url_opener
        self.settings = AppSettings(settings_path)
        mini_games.offer(self.settings.mini_games)
        self.shape_window()             # a picked shape opens the window at it (General's Aspect Ratio)
        # shshd-runtime: a script's way in (test_channel.py), only when SHSHD_TEST_CHANNEL names a port, or on a phone or
        # an iPad the hidden settings key does; on Android, debug builds alone (channel_gate.py).
        from .launcher import user_data_directory
        from . import test_channel
        self.test_channel = test_channel.from_environment(user_data_directory() / 'test-shots', self.settings.test_channel)
        if self.settings.hint_worker is not None:
            from . import desktop_choice
            desktop_choice.WORKER_MODE = self.settings.hint_worker      # (hidden: settings.json's hint_worker)
        self.updates = UpdateCheck(update_fetcher)
        self.check_updates = check_updates  # Diagnostics can remain entirely offline.
        self.update_prompt = None
        # Whether the app may close itself: Yes on the update offer opens the release page and quits (desktop). The iOS
        # host passes False (an iOS app cannot quit or update itself), so the offer only informs, with an OK.
        self.can_quit = can_quit
        self.update_page = update_page      # (Android: Yes opens the release page and the app stays open)
        self.quit_requested = False
        located = (default_library if library_root is None else
                   lambda key: Path(library_root) / key)
        # This fork: per-game libraries given on the command line (--game-library), used for Switch Game and never
        # remembered, so a test setup leaves the player's own launcher.json alone.
        given = {key: Path(path) for key, path in (game_libraries or {}).items()}
        self.library_path = lambda key: given[key] if key in given else located(key)
        self.seed_shared_preferences()
        if directory is None and game_key is None:
            # General's Start In (settings.AppSettings.start_in): a game, or the one last played, when it has a library.
            game_key = self.settings.boot_game(lambda key: key in GAMES
                                               and (self.library_path(key) / 'library.json').is_file())
        # (an add-on game's chooser key, `shs/nr`: its base game's library, opened as that game below; game_chooser.py)
        from .game_chooser import split
        boot_view = None
        if game_key is not None and split(game_key) is not None:
            game_key, boot_view = split(game_key)
        self.selected_game = game_key
        self.directory = Path(directory) if directory is not None else self.library_path(game_key or default_game)
        self.library = self.state = self.game = None
        self.renderer = MenuRenderer()
        self.screen = 'games' if directory is None and game_key is None else 'setup'
        self.history = []
        self.message = ''
        self.scope = 'all'
        self.selected = None
        self.saved = set()
        self.finished = set()           # library ids whose list rows show the finished (green) icon: finished_ids
        self.trophies = set()           # C4: library ids whose best-score trophy was earned (trophy_ids)
        self.favorites = set()          # ROADMAP 3.84: the starred ones (favorite_ids)
        self.query = ''
        self.scroll = 0
        self.episode_scroll = 0
        self.expanded_groups = set()
        self.focus = None
        self.press = ButtonPress()
        self.focus_index = 0
        self.active = True
        self.intro = True
        self.menu_age = 0
        self.transition_age = 200
        self.transition_from = None
        # exp-runtime v0.6.0's native submenu transitions for the Android / iPhone menus (no HD shell): the outgoing
        # and incoming layers, their direction, and the main rows' 2050 ms departure (`main_exit_ms`).
        self.transition_layer = None
        self.transition_direction = 1
        self.transition_zoom = False
        self.transition_source = None
        self.main_exit_ms = None
        self.buttons = []
        self.viewport = pygame.Rect(0, 0, *SIZE)
        self.browser_kind = None
        self.folder = Path.cwd()
        self.path_text = str(self.folder)
        self.files = []
        self.dropped_files = []
        self.dropping = False
        self.audio = False
        self.menu_music = pygame.create_menu_music()
        self.menu_music_token = None
        self.menu_music_loaded = self.menu_music_paused = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='exp-content')
        # (found before this start's own jobs make any, and removed before the first of them runs; on a phone the app alone
        # uses its folders, so however new)
        left = stale_stages([self.library_path(key) for key in GAMES], 0 if file_picker is not None else STAGE_AGE_S)
        if left:
            self.executor.submit(remove_stages, left)
        self.job = None
        self.job_kind = None
        self.job_title = ''                 # a Data Management job's busy card title (start_data_job)
        self.progress_text = ''
        self.picker = None
        self.picker_style = None
        self.picker_sorted = True       # (the list open takes On Demand's sort: ensure_picker)
        self.shell = None
        self.end_record = None
        self.shot_cache = {}
        if audio:
            try:
                pygame.mixer.init()
                self.audio = True
            except pygame.error as error:
                logging.warning('Audio unavailable: %s', error)
        if self.screen != 'games' and has_library(self.directory):
            try:
                self.open_library(self.directory)
                if boot_view is not None:
                    self.set_game_view(boot_view)
                self.use_game_preferences()
                self.mark_played()
            except FileInUse as error:
                self.show_game_chooser()
                self.message = str(error)
            except ERRORS as error:
                self.message = str(error)
        elif self.screen != 'games':
            start = game_key or default_game
            try:
                folder = staged_import_directory()
                staged = discover_staged_import(folder)
                archive = staged_archive(folder) if staged is None else None
                if ((staged is not None or archive is not None) and not has_library(self.directory)
                        and not takes_import(self.directory)):
                    raise ContentError(FOLDER_TAKEN.format(self.directory))         # (audit FXE-2)
            except ERRORS as error:
                self.message = str(error)
            else:
                if staged is not None:
                    # Every game the folder holds whose library does not exist yet (this fork: both at once).
                    targets = {game: path for game, path in self.library_targets(start).items()
                               if game in staged.games and not has_library(path)}
                    if targets:
                        self.job_kind = 'staged'
                        self.job = self.executor.submit(import_staged, staged, targets, self.report_progress)
                elif archive is not None:
                    self.start_bulk(archive, start)     # the same, from one .zip/.rar in the folder
            if self.job is None and directory is None:
                # This fork: with nothing to import, a player with no library lands on Bulk Import, and one whose
                # only library is the other game's opens that game.
                other = next((key for key in GAMES if key != start
                              and (self.library_path(key) / 'library.json').is_file()), None)
                if other is not None:
                    self.choose_game(other)
                else:
                    self.screen = 'bulk'
        if self.screen == 'setup' and self.selected_game is None:
            self.selected_game = default_game
        if self.library is None and not self.message and self.data_folder is None and locations_unread():
            self.message = LOCATIONS_UNREAD
        self.message = ' '.join(filter(None, (self.settings.warning, self.message)))
        if self.check_updates and self.settings.check_for_updates:
            self.updates.start()
        self.reports_due = self.check_updates

    @functools.cached_property
    def outbox(self):
        """The problem reports on their way out (problem_report.Outbox)."""
        address = self.settings.report_address
        return problem_report.Outbox(self.report_folder() / 'reports',
                                     problem_report.REPORT_ADDRESS if address is None else address, self.report_transport)

    def report_folder(self):
        from .launcher import user_data_directory
        return Path(self.data_folder or user_data_directory())

    def open_report(self):
        """Report a Problem (ROADMAP 3.82): its page over what is open, which is as it was once it closes."""
        if self.report is not None or self.busy:
            return
        from .desktop_report import ReportPage
        page = ReportPage(self, self.outbox, self.report_folder(), pad=self.from_pad)
        self.cancel_pointer()
        self.report = page

    def offer_stopped_report(self):
        """After a crash or a freeze, its report is offered once the app is open and nothing else asks (crash_watch.py)."""
        stopped = self.crash_watch.stopped
        if (stopped is None or self.report is not None or not self.active or self.busy or self.message
                or self.update_prompt is not None or self.screen not in ('games', 'setup', 'bulk', 'main')
                or vars(self).get('split_offer_pending') or not self.shell_idle()):
            return
        from .desktop_report import ReportPage
        self.cancel_pointer()
        self.report = ReportPage(self, self.outbox, self.report_folder(), pad=self.from_pad, stopped=stopped)

    def render_report(self):
        if self.app_screens is None:
            self.app_screens = AppScreens(self)
        self.present_frame(self.report.draw(), side_art=False)
        self.channel_note()
        with frame_log.section('flip'):
            flip_frame()

    shell_prompt = ()
    prompt_focus = None             # the update prompt's button the arrows highlighted (its command)

    # -- Data Management (owner, 2026-10-29) ------------------------------------------------------------------------

    def library_info(self, library=None, state=None):
        """Library Info's page: what this game's library (or `library`, with its `state`) was built from and holds."""
        library, state = library or self.library, state or self.state
        manifest = library.manifest
        kind = {'apk': 'its Android app (APK)', 'ipa': 'its iOS app (IPA)'}.get(library.kind, library.kind)
        version = library.profile.rsplit('-', 1)[-1]
        scope = self.scope_of(library, 'library_info')
        if self.narrowed(library, scope):
            return self.game_info(library, state, scope, kind, version)
        sources = [f'{library.game_title}, from {kind}, version {version}.']
        if manifest.get('hd_ipa'):
            sources.append('With the SHS HD app (IPA): its menus, art and music.')
        saves = self.saved_episodes(library)
        trees = len(list((library.directory / 'dtsaves').rglob('*.json.gz'))) if (library.directory / 'dtsaves').is_dir() else 0
        from .split_art import PART_OF_GAME
        addons = getattr(library, 'addons', ())
        listed = [addon for addon in addons if addon.get('addon') not in PART_OF_GAME]
        shared = len(listed) != len(addons)          # (Split Packs Art: part of the game, not an add-on to the player)
        lines = sources + [
            '',
            f'Episodes: {len(library.episodes)}.',
            *([f'Add-Ons: {len(listed)}.'] + [f'- {addon["title"]}, revision {addon["revision"]}' for addon in listed]
              if listed else []),
            *(['Split episodes share their art, held once as part of the game.'] if shared else []),
            f'Saved games: {len(saves)}.',
            f'Decision Tree scenes saved: {trees}.',
            f'Names remembered: {len(state.names) + sum(len(table) for table in state.name_sets.values())}.',
            *([f'Story choices remembered: {sum(len(table) for table in state.stores.values())}.']
              if any(getattr(state, 'stores', {}).values()) else []),
            '',
            'Folder:',
            *folder_lines(library.directory),
        ]
        return '\n'.join(lines)

    @staticmethod
    def narrowed(library, scope):
        """Whether the Library page's rows show `scope`'s game apart from its library (ROADMAP 3.69): an add-on game's,
        or SHS's or CoD's own when the library holds add-on games beside them (game_chooser.library_games); else the
        game is the whole library, shown as before."""
        if scope.whole:
            return False
        from .game_chooser import library_games
        return not scope.base or bool(library_games(library))

    def game_info(self, library, state, scope, kind, version):
        """Library Info in a game (owner, 2026-12-09; ROADMAP 3.69): that game's episodes, add-ons, saves, trees and names;
        the folder is the library's, which its other games share."""
        from .data_scope import scope_addons
        addons = scope_addons(library, scope)
        saves = {key for key in self.saved_episodes(library) if scope.owns_id(key)}
        dtsaves = library.directory / 'dtsaves'
        trees = sum(1 for path in (dtsaves.rglob('*.json.gz') if dtsaves.is_dir() else ())
                    if scope.owns(path.relative_to(library.directory).as_posix()))
        keys = scope.name_keys(state)
        names = sum(len(state.names if key is None else state.name_sets.get(key, {})) for key in keys)
        stores = sum(len(table) for key, table in getattr(state, 'stores', {}).items() if key in scope.store_keys(state))
        lines = [f'{scope.title}, in the {library.game_title} library (from {kind}, version {version}).', '',
                 f'Episodes: {len(scope.records)}.',
                 *([f'Add-Ons: {len(addons)}.'] + [f'- {addon["title"]}, revision {addon["revision"]}' for addon in addons]
                   if addons else []),
                 f'Saved games: {len(saves)}.',
                 f'Decision Tree scenes saved: {trees}.',
                 f'Names remembered: {names}.',
                 *([f'Story choices remembered: {stores}.'] if stores else []),
                 '',
                 f'Folder (the {library.game_title} library\'s, shared with its other games):',
                 *folder_lines(library.directory)]
        return '\n'.join(lines)

    def games_with_libraries(self):
        """The games that have a library (the chooser's Data Management acts on each), SHS first (CoD's HD art is
        taken from SHS's)."""
        return [key for key in GAMES if (self.library_path(key) / 'library.json').is_file()]

    def neighbour_addons(self, game):
        """The add-ons of every other game's library, read only (neighbour_addons.NeighbourAddons; owner, 2026-12-09,
        CROSS_GAME_SKINS_PLAN.md S1): Story UI may dress `game` in a skin the other game's library holds."""
        from .neighbour_addons import NeighbourAddons
        return tuple(NeighbourAddons(self.library_path(key)) for key in self.games_with_libraries() if key != game)

    def opened_library(self, game):
        """A game's library and its menu state, opened for a job of the chooser's Data Management (no library is open
        there): use as `with app.opened_library(game) as (library, state):`; the library closes after."""
        from contextlib import contextmanager

        @contextmanager
        def opened():
            library = ContentLibrary(self.library_path(game), remember_checks=True)
            try:
                state = MenuState(library, shared=self.settings)
                try:
                    moves.finish(library, state)
                except ERRORS as error:
                    logging.warning('Unfinished moves: %s', error)
                yield library, state
            finally:
                library.close()
        return opened()

    def title_of(self, library, action=None):
        """A library's game's title: the open one's own (with `action`, a Data Management action's: data_title), another's
        from its game."""
        if library is None or library is self.library:
            return self.game_title if action is None else self.data_title(action)
        return GAMES[library.game_id].TITLE

    def saved_episodes(self, library=None):
        """The ids of the episodes with a saved game (an automatic checkpoint or the manual slot)."""
        folder = (library or self.library).directory / 'saves'
        if not folder.is_dir():
            return set()
        return {path.name.split('.', 1)[0] for path in folder.iterdir()
                if path.name.endswith(('.shs-auto.json', '.shs-save.json'))}

    def reset_names(self, state=None):
        """Reset Names & Choices: the name tables and game stores emptied (saved games keep the names and values they
        were saved with: a save's own join the tables again when it is loaded, Session.share_names and share_store;
        owner, 2026-11-30, HSS_HU_PLAN.md H2). In a game, that game's alone (its scope's name_keys / store_keys; owner,
        2026-12-09, ROADMAP 3.69); `state`: another library's, all of them (the chooser's Data Management)."""
        scope = self.scope_of(state.library if state is not None else None, 'reset_names')
        state = state or self.state
        for key in scope.name_keys(state):
            table = state.names if key is None else state.name_sets.get(key)
            if table is not None:
                table.clear()           # (emptied in place: a live session shares its game's table and store)
        stores = getattr(state, 'stores', {})
        for key in scope.store_keys(state):
            if key in stores:
                stores[key].clear()
        state.persist()
        return 'Names Reset', f'{scope.title} will ask for the names and choices again.'

    def delete_all_saves(self, library=None, state=None):
        """Delete All Saves: every saved game of the library (the automatic checkpoints, the manual slot and their
        screenshots) and every Decision Tree's scenes and tree. `library` / `state`: another library's (the chooser's
        Data Management), else the open one's, whose menus follow."""
        import shutil
        scope = self.scope_of(library, 'delete_saves')
        library, state = library or self.library, state or self.state
        directory = library.directory
        count = len({episode for episode in self.saved_episodes(library) if scope.owns_id(episode)})
        if scope.whole:
            for path in (directory / 'saves', directory / 'dtsaves', directory / 'dtview'):
                if path.is_dir():
                    shutil.rmtree(path)
            (directory / 'dtview_tree.json').unlink(missing_ok=True)
        else:
            # In a game, that game's alone (owner, 2026-12-09; ROADMAP 3.69): each file by whose it is.
            for path in self.progress_entries(library):
                if scope.owns_id(self.progress_owner(library, path)):
                    shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
        owned = scope.owns_id
        from .replays import ReplayStore                    # (saved games too: the mini-games kept to play again)
        rounds = ReplayStore(directory)
        rounds.forget(*{entry['record'] for entry in rounds.games.values() if owned(entry['record'])})
        for key in [key for key in state.ended_saves if owned(Path(key[0]).name.split('.', 1)[0])]:
            del state.ended_saves[key]
        # The finished marks go with them (owner, 2026-11-19), the trophies (2026-11-28), Recently Played's times and
        # the lines read (2026-11-29: F4; a paused episode's own set stays the record's, so each is emptied in place).
        state.finished -= {key for key in state.finished if owned(key)}
        if hasattr(state, 'trophies'):
            state.trophies -= {key for key in state.trophies if owned(key)}
            for key in [key for key in state.chapter_trophies if owned(key)]:
                del state.chapter_trophies[key]
        if hasattr(state, 'played'):
            for key in [key for key in state.played if owned(key)]:
                del state.played[key]
        if hasattr(state, 'read_lines'):
            for key, lines in state.read_lines.items():
                if owned(key):
                    lines.clear()
        self._attempt(state.persist)
        if library is self.library:
            self.drop_game()                                    # (a game left for the main menu: see delete_save)
            self.shot_cache.clear()
            self.refresh_saves()
            self.picker = None                                  # the picker's saved-game marks and pictures
        return 'Saves Deleted', f'{count} saved game{"s" if count != 1 else ""} of {scope.title} deleted.'

    @staticmethod
    def progress_entries(library):
        """The library's progress on disk, each episode's apart: saves/'s files and undo chains, dtsaves/'s episode
        folders and Football Star's scenes, dtview/'s trees and Football Star's tree file."""
        directory = Path(library.directory)
        entries = [directory / 'dtview_tree.json'] if (directory / 'dtview_tree.json').exists() else []
        for name in ('saves', 'dtsaves', 'dtview'):
            if (directory / name).is_dir():
                entries += sorted((directory / name).iterdir())
        return entries

    @staticmethod
    def progress_owner(library, path):
        """Whose progress_entries' entry is: an episode id, or progress_bundle.SHARED_TREE (Football Star's)."""
        from .progress_bundle import SHARED_TREE
        folder = Path(path).parent.name if Path(path).parent != Path(library.directory) else ''
        if folder == 'dtsaves':
            return Path(path).name if Path(path).is_dir() else SHARED_TREE
        if folder in ('saves', 'dtview'):
            return Path(path).name.split('.', 1)[0]
        return SHARED_TREE                                  # dtview_tree.json

    def scope_of(self, library, action):
        """What a Data Management action acts on: the open library's, data_scope's (the open game once the action is
        scoped); another library's (the chooser's), the whole of it."""
        if library is None or library is self.library:
            return self.data_scope(action)
        from .data_scope import whole_scope
        return whole_scope(library)

    delete_saves = delete_all_saves

    def delete_save(self, episode):
        """Delete Save: one episode's saved games (the automatic checkpoint, the manual slot) and its screenshot; its
        Decision Tree stays (Reset Decision Tree is its own row)."""
        record = self.library.select(episode)
        for suffix in ('.shs-auto.json', '.shs-save.json', '.shs-shot.jpg'):
            (self.library.directory / 'saves' / (record['id'] + suffix)).unlink(missing_ok=True)
        from .undo import clear
        clear(self.library.directory, record['id'])                 # its undo chain goes with it
        # A game left for the main menu stays alive behind it, and counts as saved (refresh_saves): Continue would resume
        # it as if nothing was deleted, and its next autosave would bring the save back.
        if self.game is not None and self.game.session.resources.record['id'] == record['id']:
            self.drop_game()
        self.state.ended_saves.clear()
        self.shot_cache.pop(record['id'], None)
        self.refresh_saves()

    # Reset Settings in a game (owner, 2026-12-09; ROADMAP 3.69): what it puts back, and its page's rows.
    RESET_PARTS = (('game', "This Game's Settings"), ('shared', 'Shared Settings'), ('both', 'Both'))

    def reset_settings(self, part='both'):
        """Reset Settings in a game (owner, 2026-12-09; ROADMAP 3.69): `part` 'game' puts the open game's own settings
        (menu.PER_GAME_PREFERENCES: its Story UI, Backdrop, Title Screen Music, Choice Hints...) back to its defaults,
        'shared' the options every game shares (menu.preference_defaults less those), 'both' both. Other games' own
        settings, Start In, the aspect ratio, the chosen folders and Check for Updates stay: the game chooser's Reset
        Settings (AppOptions.reset) puts back everything. Saves, names and each game's own data stay."""
        from .menu import PER_GAME_PREFERENCES
        defaults = preference_defaults()
        if part in ('shared', 'both'):
            for key, value in defaults.items():
                if key not in PER_GAME_PREFERENCES:
                    setattr(self.state, key, value)
        if part in ('game', 'both'):
            self.reset_game_settings(defaults)
        self.apply_every_option()
        self.state.persist()
        from .data_scope import possessive
        own = possessive(self.data_title('reset_settings'))
        return 'Settings Reset', {'game': f'{own} own settings are back to their defaults.',
                                  'shared': 'The options every game shares are back to their defaults.'}.get(
            part, f'{own} own settings and the options every game shares are back to their defaults.')

    def reset_game_settings(self, defaults):
        """The open game's own settings at its defaults: as a game opened the first time takes them (MenuState.use_game),
        from the defaults rather than the shared values: Story UI on its own skin (else Off), Backdrop on its own
        add-on's, Title Screen Music on its own tune."""
        from .game_chooser import own_backdrop, own_skin
        from .menu import PER_GAME_PREFERENCES
        values = {name: defaults[name] for name in PER_GAME_PREFERENCES if name in defaults}
        values['title_music'] = 'default'
        skin = backdrop = None
        if self.game_view is not None:
            skin = own_skin(self.library.game_id, self.game_view['packs'])
            backdrop = own_backdrop(self.library.game_id, self.game_view['sub'])
        values['ch_dialogue'] = skin or 'off'
        if backdrop is not None:
            values['ch_backdrop'] = backdrop
        settings = getattr(self, 'settings', None)
        if settings is not None and hasattr(settings, 'set_game_preferences'):
            self._attempt(lambda: settings.set_game_preferences(self.chooser_key, values))
        for name, value in values.items():
            setattr(self.state, name, value)
        self.use_game_preferences()

    def report_progress(self, text):
        """How far an import has got, from the worker: the busy card's line."""
        self.progress_text = text[:44]

    def start_data_job(self, title, work, done):
        """A Data Management row's work, `work(library)` off the UI thread under the busy card titled `title` (its
        progress below it); `done(result)` gets the result back on the UI thread (tick)."""
        if self.busy:
            return
        self.job_kind, self.job_title, self.job_done = 'data', title, done
        self.job_held_save = self.held_save()
        self.progress_text = 'Starting...'
        self.job = self.executor.submit(work, self.library)

    job_held_save = None            # held_save as the running Data Management job started

    def held_save(self):
        """What the save on disk of the story left for the main menu is now (its time and size), or None."""
        if self.game is None or self.state is None:
            return None
        try:
            found = self.state.save_path(self.game.session.resources.record['id'], automatic=True).stat()
        except (OSError, ContentError):
            return None
        return found.st_mtime_ns, found.st_size

    def job_failed(self):
        """A job that stopped with an error may have done part of its work (deleted some of the episodes, say), and what
        follows a finished one never ran: the lists are built again from what is there now, and a story left for the main
        menu goes if its save on disk was replaced or removed, as its next save would write over that (audit MENU-4)."""
        held, self.job_held_save = self.job_held_save, None
        if self.library is None or self.state is None:
            self._chooser_games = None          # (the chooser's icons follow what came or went)
            return
        self.picker = None
        self.shot_cache.clear()
        try:
            if self.game is not None and self.held_save() != held:
                self.drop_game()
            self.refresh_saves()
        except ERRORS as error:
            logging.warning('after a failed job: %s', error)

    def keeps_awake(self):
        """Whether a phone or iPad must not lock itself now: a job runs, a Sync looks, waits or sends (its own pages, before
        any job: g54, 2026-12-30), or Autoplay turns the pages."""
        return bool(self.busy or self.sync is not None and self.sync.active or self.game is not None and self.game.reads_itself())

    def can_cancel_job(self):
        """Whether the busy card has a Cancel button: a sync's, until it changes this device's library; and a mini-game's,
        while its story is played up to it."""
        return self.reaching_round() or bool(self.busy and self.sync is not None and self.sync.cancellable())

    round_stop = None               # start_replay's threading.Event, set to give up

    def reaching_round(self):
        return bool(self.round_stop is not None and self.busy and self.job_kind == 'data' and not self.round_stop.is_set())

    round_shown = 0.                # when its busy card comes up (time.monotonic)

    def busy_shown(self):
        """Whether the running job has its busy card up."""
        return self.busy and not (self.reaching_round() and time.monotonic() < self.round_shown)

    def busy_event(self, event):
        """Input under the busy card: Cancel's button, and Escape (Android's Back, a controller's B) for it."""
        if not self.can_cancel_job():
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.command(('cancel_job',))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            point = self.picker_point(event.pos)
            buttons = self.shell_prompt if self.screen in ('main', 'picker') and self.shell is not None else self.buttons
            if any(rect.collidepoint(point) and command == ('cancel_job',) for rect, command in buttons):
                self._click_sound()
                self.command(('cancel_job',))

    def storage_text(self, library):
        """Storage's page: what each part of the library takes on disk, and what its drive has free."""
        self.progress_text = 'Measuring...'
        directory = library.directory
        scope = self.scope_of(library, 'storage')
        if self.narrowed(library, scope):
            return self.game_storage_text(library, scope)
        sizes = dict.fromkeys(('Episodes', 'Add-Ons', 'Game apps') + tuple(label for label, _ in STORAGE_PARTS) + ('Other',), 0)
        from .split_art import PART_OF_GAME
        # (Split Packs Art counts with the episodes: part of the game, not an add-on to the player)
        addon_files = {Path(addon['file']).name for addon in getattr(library, 'addons', ())
                       if addon.get('addon') not in PART_OF_GAME}
        parts = {name: label for label, names in STORAGE_PARTS for name in names}
        for path in directory.iterdir():
            if path.name == 'content' and path.is_dir():
                for item in path.iterdir():
                    sizes['Add-Ons' if item.name in addon_files
                          else 'Episodes' if item.suffix in ('.exp', '.json') else 'Game apps'] += disk_size(item)
            else:
                sizes[parts.get(path.name, 'Other')] += disk_size(path)
        import shutil
        lines = [f'{label}: {size_text(size)}' for label, size in sizes.items() if size or label not in ('Other', 'Add-Ons')]
        return '\n'.join(lines + ['', f'Total: {size_text(sum(sizes.values()))}',
                                  f'Free on this drive: {size_text(shutil.disk_usage(directory).free)}'])

    def game_storage_text(self, library, scope):
        """Storage in a game (owner, 2026-12-09; ROADMAP 3.69): what the game's own parts take, then the library's parts
        its games share, and the library's total."""
        import shutil
        from .data_scope import scope_addons
        directory = library.directory
        own = dict.fromkeys(('Episodes', 'Add-Ons', 'Saved games', 'Decision Tree', 'Previews'), 0)
        for record in scope.records:
            if 'file' in record:
                own['Episodes'] += disk_size(directory / record['file'])
            for suffix in ('.jpg', '.none'):
                own['Previews'] += disk_size(episode_thumbnails.thumbnail_path(library, record).with_suffix(suffix))
        own['Add-Ons'] = sum(disk_size(directory / addon['file']) for addon in scope_addons(library, scope))
        for path in self.progress_entries(library):
            if scope.owns_id(self.progress_owner(library, path)):
                own['Decision Tree' if path.parent.name in ('dtsaves', 'dtview') or path.name == 'dtview_tree.json'
                    else 'Saved games'] += disk_size(path)
        apps = {Path(record['file']).name for key, _ in APP_FILES
                for record in (library.manifest.get(key),) if isinstance(record, dict) and 'file' in record}
        shared = dict.fromkeys(('Game apps', 'HD art', 'Fonts'), 0)
        for name in apps:
            shared['Game apps'] += disk_size(directory / 'content' / name)
        shared['HD art'], shared['Fonts'] = disk_size(directory / 'hd_twins'), disk_size(directory / 'fonts')
        lines = [f'{label}: {size_text(size)}' for label, size in own.items() if size or label != 'Add-Ons']
        lines += ['', f'{scope.title} in all: {size_text(sum(own.values()))}', '',
                  f'Shared with the {library.game_title} library\'s other games:']
        lines += [f'{label}: {size_text(size)}' for label, size in shared.items() if size]
        return '\n'.join(lines + ['', f'The whole library: {size_text(disk_size(directory))}',
                                  f'Free on this drive: {size_text(shutil.disk_usage(directory).free)}'])

    def library_files(self, library):
        """Every file the library's manifest names, with its checksum: (name, path in the folder, sha256, episode
        record or None)."""
        from .split_art import PART_OF_GAME
        files = [(label, record['file'], record['sha256'], None) for key, label in APP_FILES
                 for record in (library.manifest.get(key),) if isinstance(record, dict) and 'file' in record]
        episodes, addons = library.episodes, getattr(library, 'addons', ())
        scope = self.scope_of(library, 'verify_library')
        if self.narrowed(library, scope):
            # In a game, its episodes and add-ons, with the app files it needs (owner, 2026-12-09; ROADMAP 3.69); the
            # base game's split art too, which its split episodes need.
            from .data_scope import scope_addons
            listed = scope_addons(library, scope)
            episodes = scope.records
            addons = [addon for addon in addons if addon in listed or (scope.base and addon.get('addon') in PART_OF_GAME)]
        return (files + [((record.get('titles') or [record['name']])[0], record['file'], record['sha256'], record)
                         for record in episodes if 'file' in record]
                + [(f'{addon["title"]} ({"shared art" if addon.get("addon") in PART_OF_GAME else "add-on"})', addon['file'],
                    addon['sha256'], addon) for addon in addons])

    def verify_library(self, library):
        """Verify Library: every file checked against its checksum. A damaged episode's or addon's file is removed (it cannot
        play): a built-in episode is then written again from the game's app here, and any other comes back when Add
        Episodes is given it again (ContentLibrary._install_episodes). Returns (checked, missing, damaged, restored),
        the middle two as names."""
        files = self.library_files(library)
        missing, damaged = [], []
        for index, (name, file, sha256, record) in enumerate(files):
            self.progress_text = f'{index + 1} of {len(files)}: {name}'[:44]
            path = library.directory / file
            if not path.is_file():
                missing.append((name, record))
            elif file_digest(path) != sha256:
                damaged.append((name, record))
                if record is not None:
                    path.unlink()
        restored = library.restore_builtin_episodes() if any(record for _, record in missing + damaged) else 0
        back = {name for name, record in missing + damaged
                if record is not None and (library.directory / record['file']).is_file()}
        return (len(files), [name for name, _ in missing if name not in back],
                [name for name, _ in damaged if name not in back], restored)

    def verify_report(self, result):
        """Verify Library's answer: a notice when every file is intact, else a page naming the others."""
        checked, missing, damaged, restored = result
        again = f' {restored} built-in episode{"s were" if restored != 1 else " was"} restored from the game\'s app.' \
            if restored else ''
        if not missing and not damaged:
            self.shell.notify('Library Verified', f'All {checked} files of {self.data_title("verify_library")} are '
                                                  f'intact.{again}')
            return
        apps = {label for _, label in APP_FILES}
        lines = [f'{checked} files checked.{again}', '']
        lines += [f'Missing: {name}' for name in missing] + [f'Damaged: {name}' for name in damaged]
        lines.append('')
        if any(name not in apps for name in missing + damaged):
            lines.append('Add Content restores an episode when it is given the episode\'s file again (a damaged '
                         'file was removed).')
        if any(name in apps for name in missing + damaged):
            lines.append('A missing or damaged app comes back only by importing the game again.')
        self.picker = None
        self.shell.pause.show_text('data:verify', 'Verify Library', '\n'.join(lines), 'data:library')

    def rebuild_previews(self, library):
        """Rebuild Previews: every drawn episode preview (and its "no title card" mark) thrown away and drawn again."""
        import shutil
        scope = self.scope_of(library, 'rebuild_previews')
        narrowed = self.narrowed(library, scope)
        if not narrowed:
            shutil.rmtree(library.directory / 'thumbs', ignore_errors=True)
        else:
            # In a game, its episodes' previews alone (owner, 2026-12-09; ROADMAP 3.69).
            for record in scope.records:
                for suffix in ('.jpg', '.none'):
                    episode_thumbnails.thumbnail_path(library, record).with_suffix(suffix).unlink(missing_ok=True)
        episode_thumbnails.forget_failures(library)        # (and this run's failed renders tried again)
        model = PickerModel(library)
        if narrowed:
            return episode_thumbnails.ensure(library, [record for record in model.records if scope.owns_id(record['id'])],
                                             lambda done, total, title: setattr(
                                                 self, 'progress_text', f'{done + 1} of {total}: {title}'[:44]))

        def progress(done, total, title):
            self.progress_text = f'{done + 1} of {total}: {title}'[:44]
        return episode_thumbnails.ensure(library, model.records, progress)

    def hd_art_offered(self, library=None):
        """Whether Rebuild HD Art has something to build: a CoD library (its HD backgrounds), or an SHS one with HD
        episodes."""
        library = library or self.library
        if self.cod_twin_map(library) is not None:
            return True
        return self.twin_map(library) is not None and any(r.get('variant') == 'hd' for r in library.episodes)

    def rebuild_hd_art(self, library):
        """Rebuild HD Art: the twin store thrown away and built again from the shipped map and the player's files.
        Returns how many pictures it holds."""
        import shutil
        store = library.twin_store()
        if store.directory.exists():
            shutil.rmtree(store.directory)
        library._twins = None
        if hasattr(library, 'sd_portraits_store'):       # SD Portraits' originals too (hd_twins.SdPortraits)
            sd_directory = library.sd_portraits_store().pictures.directory
            if sd_directory.exists():
                shutil.rmtree(sd_directory)
            library._sd_portraits = None
        if self.cod_twin_map(library) is not None:
            self._build_cod_twins(library)
        else:
            from .hd_twins import build_from_map

            def found(done, total, stage=None):
                self.progress_text = (self.hd_art_progress(done, total, 'update', stage) if stage
                                      else f'Episode {done + 1} of {total}. This can take a few minutes on a phone.')
            build_from_map(library, self.twin_map(library), found)
        return len(library.twin_store())

    def previews_rebuilt(self, made):
        self.picker = None
        self.shell.notify('Previews Rebuilt', f'{made} episode preview{"s were" if made != 1 else " was"} drawn again.')

    def hd_art_rebuilt(self, count):
        self.picker = None                                      # its SD marks follow the new coverage
        self.shell.notify('HD Art Rebuilt', f'The store holds {count} HD picture{"s" if count != 1 else ""}.')

    # -- Split Packs (owner, 2026-12-05; pack_split.py, reference/PACK_SPLITTING_PLAN.md) ------------------------------

    def split_packs_offered(self):
        """Whether Data Management lists Split Packs: an SHS or CoD library holding a pack to split or a set to remove
        (pack_split.tables), opened as SHS or CoD itself: their packs are the base game's (owner, 2026-12-09; ROADMAP
        3.69). Kept per manifest (it reads each pack's menu script)."""
        library = self.library
        if library is None or self.game_view is not None or not self.splits_packs(library.game_id):
            return False
        cached = vars(self).get('_split_offer')
        if cached is None or cached[0] is not library.manifest:
            from .pack_split import offered
            try:
                value = offered(library)
            except (OSError, ContentError):
                value = False
            self._split_offer = cached = (library.manifest, value)
        return cached[1]

    @staticmethod
    def splits_packs(game):
        """Whether the game has packs Split Packs splits (SHS's and CoD's: pack_split.tables)."""
        from .pack_split import tables
        packs, sets = tables(game)
        return bool(packs or sets)

    def split_elsewhere(self, game):
        """What the other games' libraries hold of the stories this game's packs share with them ({game: keys}; CoD's
        Christmas Curse stays with an SHS library that holds it: pack_split.plan)."""
        from .pack_split import held_keys, tables
        others = {story.shared_with for pack in tables(game)[0].values() for story in pack.stories if story.shared_with}
        return {other: held_keys(self.library_path(other), other) for other in others}

    def open_split_packs(self, replace=False):
        """Split Packs: what splitting would do is read on the worker, then shown as a page (show_split_packs)."""
        from .pack_split import plan
        self.split_replace = replace
        elsewhere = self.split_elsewhere(self.library.game_id)
        self.start_data_job('Reading packs', lambda library: plan(library, replace=replace, elsewhere=elsewhere),
                            self.show_split_packs)

    def show_split_packs(self, plan=None):
        """The Split Packs page: whether held copies are kept or replaced, then each story with the copy it keeps (a tap
        changes it); Split beside the back button. A library with nothing to split gets a notice."""
        if plan is not None:
            if not plan.rows and not plan.removable:
                self.shell.notify('Nothing to Split', f'{self.game_title} has no packs to split: their stories are '
                                  'already episodes of their own.')
                return
            self.split_plan, self.split_picks = plan, {row.key: row.pick for row in plan.rows}
        plan = self.split_plan
        mode = 'Replace All' if self.split_replace else 'Keep Only Missing'
        rows = [('split:mode', f'Copies: {mode}')]
        # (titles as the episode lists show them: an underscore left in a title, "The Dance_Dilemma", read as a space)
        rows += [(f'split:row:{index}', f"{row.title.replace('_', ' ')} - "
                  f'{self.split_copy_label(row, row.copies[self.split_picks[row.key]])}')
                 for index, row in enumerate(plan.rows)]
        packs = len(plan.packs)
        text = (f'{packs} pack{"s" if packs != 1 else ""} become{"s" if packs == 1 else ""} '
                f'{len(plan.rows)} episodes, one per story. '
                + addon_help.fill('{Tap} a story to choose which copy stays.', pygame.input_kind()))
        if plan.removable:
            text += (f' {len(plan.removable)} set{"s are" if len(plan.removable) != 1 else " is"} already here '
                     'episode by episode and will be removed.')
        shell = self.shell
        if not shell.pause_open:
            # (from the main menu's offer: Data Management's Episodes page opens under it, as Options opens its card)
            if shell.stage == 'main':
                shell.main.leave()
            shell.pause.reset()
            shell.pause.state.screen, shell.pause_open, shell.pause_ms = 'data:episodes', True, 0
        shell.pause.show_rows('data:split', 'Split Packs', rows, 'data:episodes', text=text, action=('split:go', 'Split'))

    @staticmethod
    def split_copy_label(row, copy):
        """A story's copy as its row names it: the player's own, or the one split out of a pack."""
        variant = {'hd': 'HD', 'standard': 'Standard'}.get(copy.variant, 'Standard')
        if copy.held:
            return f'Keep Yours ({variant})'
        if len(row.copies) == 1 and copy.story.role == 'main':
            return 'Without Its Side Story'                 # (a side-story pack's own story, its pack's identity)
        pack = (copy.record.get('titles') or [copy.record['name']])[0]
        return f'{"New" if len(row.copies) == 1 else variant}, from {pack.replace("_", " ")}'

    def split_command(self, key):
        """A Split Packs row: the copies' mode, a story's copy (the next one), or Split Packs (asked first)."""
        from .pack_split import preselect
        plan = vars(self).get('split_plan')
        if plan is None:
            return
        if key == 'split:mode':
            self.split_replace = not self.split_replace
            self.split_picks = {row.key: preselect(row.copies, self.split_replace) for row in plan.rows}
            self.show_split_packs()
        elif key.startswith('split:row:'):
            row = plan.rows[int(key.rsplit(':', 1)[1])]
            self.split_picks[row.key] = (self.split_picks[row.key] + 1) % len(row.copies)
            self.show_split_packs()
        elif key == 'split:go':
            self.confirm_split()

    def confirm_split(self):
        """Split Packs? names what goes and any game in progress that would be lost, then splits on the worker."""
        from .pack_split import apply
        plan, picks = self.split_plan, dict(self.split_picks)
        chosen = {row.key: row.copies[picks[row.key]] for row in plan.rows}
        added = sum(1 for copy in chosen.values() if not copy.held)
        replaced = {copy.record['id'] for row in plan.rows for copy in row.copies
                    if copy.held and not chosen[row.key].held}
        lost = [copy for row in plan.rows for copy in row.copies if copy.saved and copy is not chosen[row.key]]
        lost += [record for record in plan.removable if self.library.has_saved_game(record)]
        packs = len(plan.packs) + len(plan.removable)
        text = (f'{added} episode{"s" if added != 1 else ""} will be added, and {"the " + str(packs) + " packs" if packs != 1 else "the pack"} '
                'removed')
        text += f', with {len(replaced)} cop{"ies" if len(replaced) != 1 else "y"} of yours they replace.' if replaced else '.'
        text += (' A game in progress in a pack carries on in its story; finished marks and trophies follow.')
        if lost:
            text += (f' {len(lost)} game{"s" if len(lost) != 1 else ""} in progress in a copy that goes will be lost.')
        self.shell.confirm('Split Packs?', text, 'Split', lambda: self.start_data_job(
            'Splitting packs', lambda library: apply(library, plan, picks), self.split_done))

    def split_done(self, result):
        """The packs are split: the player's marks follow (MenuState.adopt_split), the lists are drawn again."""
        state = self.state
        changed = state.adopt_split(result.progress)
        self.finish_moves()                             # (it takes away the note Split Packs left for a start)
        gone = {record['id'] for record in result.removed}
        if state.selected in gone:
            moved = {old['id']: new['id'] for old, new in result.moved}
            state.selected = moved.get(state.selected) or (result.added[0]['id'] if result.added else state.selected)
            changed = True
        if changed:
            self._attempt(state.persist)
        self.split_plan = None
        self._split_offer = None
        self.refresh_saves()
        self.picker = None
        self.shot_cache.clear()
        text = (f'{len(result.added)} episode{"s were" if len(result.added) != 1 else " was"} added and '
                f'{len(result.removed)} pack{"s" if len(result.removed) != 1 else ""} or cop'
                f'{"ies" if len(result.removed) != 1 else "y"} removed.')
        if result.moved:
            text += f' {len(result.moved)} game{"s" if len(result.moved) != 1 else ""} in progress carr{"y" if len(result.moved) != 1 else "ies"} on in {"their" if len(result.moved) != 1 else "its"} story.'
        if result.lost:
            text += f' {len(result.lost)} game{"s" if len(result.lost) != 1 else ""} in progress could not be kept.'
        if self.saves_waiting:
            text += ' ' + SAVES_WAITING
        shell = self.shell
        if shell.pause_open and shell.pause.state.screen == 'data:split':
            shell.pause.back()                          # (its rows were the plan just made)
        shell.notify('Packs Split', text)
        self.prepare_previews()

    def share_art_due(self):
        """Whether the split episodes made with whole copies of their pack's art may be made again with it shared now
        (pack_split.share_art; owner, 2026-12-05): once a library opens, on the main menu, after the Split Packs offer."""
        if (not vars(self).get('art_share_pending') or self.busy or not self.active or self.message
                or self.update_prompt is not None or vars(self).get('split_offer_pending')
                or vars(self).get('split_after_launch')):
            return False
        return self.main_menu_idle() if self.shell is not None else self.screen == 'main' and self.ready

    def share_split_art(self):
        """The library's split episodes that still hold a whole copy of art their game now shares are made again with
        it in Split Packs Art (pack_split.share_art), on the worker under a busy card; nothing shows when none do."""
        from .pack_split import share_art, unshared
        self.art_share_pending = False
        try:
            records = unshared(self.library)
        except (OSError, ContentError) as error:
            logging.warning('Shared art: %s', error)
            return
        if not records:
            return

        def work(library):
            self.progress_text = f'{len(records)} split episode{"s" if len(records) != 1 else ""}...'
            before = disk_size(library.directory / 'content')
            carried = share_art(library, records)
            return carried, before - disk_size(library.directory / 'content')
        self.start_data_job('Sharing Art', work, self.art_shared)

    def art_shared(self, result):
        """Split episodes now share their art: the player's marks and the selection follow each new copy
        (MenuState.adopt_carried, as an update's), and the lists are drawn again."""
        carried, freed = result
        state, changed = self.state, False
        for old, new in carried:
            changed = state.adopt_carried(new) or changed
            if state.selected == old['id']:
                state.selected, changed = new['id'], True
        if changed:
            self._attempt(state.persist)
        self._split_offer = None
        self.refresh_saves()
        self.picker = None
        if carried:
            count = len(carried)
            text = (f'{count} split episode{"s" if count != 1 else ""} now share{"" if count != 1 else "s"} their pack\'s '
                    f'pictures and sounds, held once in the library{f", freeing {size_text(freed)}" if freed > 0 else ""}. '
                    'Games in progress and marks carry on.')
            if self.shell is not None:
                self.shell.notify('Split Episodes Share Art', text)
            else:
                self.message = text
        self.prepare_previews()

    def split_offer_due(self):
        """Whether the once-only Split Packs offer of a library set up before it may show now: on the launch's EA screen,
        before "Play with sound?" and the flash (owner, 2026-12-05; the launch holds for it: split_holds_launch), else
        with the HD main menu idle (a library opened past its launch)."""
        shell = self.shell
        if not (vars(self).get('split_offer_pending') and shell is not None and self.active and not self.busy
                and not self.message and self.update_prompt is None and self.screen == 'main'):
            return False
        return (shell.loaded and not shell.overlay_active) or self.main_menu_idle()

    def main_menu_idle(self):
        """The HD main menu showing, ready, with no window, pause card or fade over it."""
        shell = self.shell
        return (shell is not None and self.screen == 'main' and self.ready and shell.stage == 'main'
                and not shell.overlay_active and not shell.pause_open and not shell.fading)

    SPLIT_WAIT = 10.0                   # seconds the launch waits on its EA screen for the Split Packs offer at most

    def split_holds_launch(self, waited):
        """Whether the HD launch holds on its EA screen for Split Packs: its window is up, or its offer is still to come
        there: while the app is busy (a first boot after an update prepares its episodes first) or the update offer is
        up, then for at most SPLIT_WAIT seconds (the packs are read first)."""
        shell = self.shell
        if shell is None or shell.stage != 'loading':
            return False
        if shell.overlay_active:
            return True
        if not vars(self).get('split_offer_pending'):
            return False
        if self.busy or self.update_prompt is not None:
            self._split_free_since = None
            return True
        since = vars(self).get('_split_free_since')
        if since is None:
            since = self._split_free_since = time.monotonic()
        return time.monotonic() - since < self.SPLIT_WAIT and self.split_packs_offered()

    def split_chosen(self):
        """The offer's Split: its page now on the main menu, or once the launch gets there (split_after_launch)."""
        if self.shell is not None and self.shell.stage == 'main':
            self.open_split_packs()
        else:
            self.split_after_launch = True

    def offer_split(self, text=None):
        """Split Packs offered (after an import that brought a pack, or once as an older library opens): Split opens its
        page, at once on the main menu, or once the launch has reached it when offered on the EA screen. Marks the
        library as offered."""
        self.split_offer_pending = False
        if not self.state.split_offered:
            self.state.split_offered = True
            self._attempt(self.state.persist)
        if self.shell is None or not self.split_packs_offered():
            return False
        if self.library.game_id == 'cod':
            packs = ('Volume sets and story collections such as Love and Bullets can become an episode per chapter or '
                     'story.')
        else:
            packs = ('Packs such as Troublemakers 3 or 4: The Last Straw can become an episode per story, and a set '
                     'whose episodes are all here can go.')
        self.shell.confirm('Split Packs?', (text + ' ' if text else '') + packs + ' Data Management\'s Split Packs does '
                           'it later too.', 'Split', self.split_chosen, decline='Not Now')
        return True

    def brought_pack(self):
        """Whether the last import added a pack Split Packs splits or a set it removes."""
        from .pack_split import tables
        packs, sets = tables(self.library.game_id)
        before = vars(self).get('split_before') or set()
        return any(record.get('name') in packs or record.get('name') in sets for record in self.library.episodes
                   if record['id'] not in before and not record.get('split'))

    # -- Data Management's episode lists (step 3) -------------------------------------------------------------------

    def tree_files(self, record, library=None):
        """An episode's Decision Tree: (its tree file, its scenes' saved games), as Session.tree_files places them.
        Football Star's scenes are the top level of `dtsaves/`, which other episodes' folders sit in."""
        resources = SimpleNamespace(library=library or self.library, record=record,
                                    identity={'episode_sha256': record['sha256']})
        tree, scenes = Session.tree_files(resources)
        shared = Session.original_tree(resources)
        files = [tree] + (list(scenes.glob('*.json.gz')) if scenes.is_dir() else [])
        return [path for path in files if path.is_file()], None if shared else scenes

    def has_tree(self, record, library=None):
        files, folder = self.tree_files(record, library)
        return bool(files) or (folder is not None and folder.is_dir())

    def choice_allowed(self, kind, library=None):
        """The episodes an episode list offers: Delete, the imported ones but the one being played (a built-in one
        would be extracted again); Export, all; Reset Decision Tree, those with a tree. The open library's are the open
        game's (owner, 2026-12-09; ROADMAP 3.69); another library's (the chooser's) all of its."""
        scope = self.scope_of(library, kind)
        library = library or self.library
        episodes = scope.records
        if kind == 'delete_episodes':
            playing = (self.game.session.resources.record['id'] if self.game is not None and library is self.library
                       else None)
            return {r['id'] for r in episodes if 'file' in r and not r.get('builtin') and r['id'] != playing}
        if kind in ('export_episodes', 'mark_read'):
            return {r['id'] for r in episodes}
        if kind == 'mark_trophies':
            from .score_lines import case_trophy_eligible, listed
            from .score_lines_data import TROPHY
            addons = [a.get('addon') for a in getattr(library, 'addons', None) or ()]
            return ({r['id'] for r in episodes if listed(r, TROPHY) or case_trophy_eligible(r, addons)}
                    | {i for i in Application.trophy_ids(self, library) if scope.owns_id(i)})
        return {r['id'] for r in episodes if self.has_tree(r, library)}

    def open_choice(self, kind):
        """An episode list of Data Management's Episodes page, in place of its card; Back returns to the page."""
        from .desktop_episode_list_hd import EpisodeChoice
        allowed = self.choice_allowed(kind)
        if not allowed:
            self.shell.notify(*EPISODE_CHOICES[kind][2])
            return
        title, verb = EPISODE_CHOICES[kind][:2]
        self.shell.pause_open = False
        self.picker = None
        self.open_picker(restore=False, style='list', sorted_list=False, single=False)    # (by category: no sort button)
        if kind == 'mark_read':
            self.picker.choosing = EpisodeChoice(title, verb, allowed, chosen=self.finished_ids() & allowed,
                                                 act_when_empty=True, kind=kind)
        elif kind == 'mark_trophies':
            self.picker.choosing = EpisodeChoice(title, verb, allowed, chosen=Application.trophy_ids(self) & allowed,
                                                 act_when_empty=True, kind=kind)
        else:
            self.picker.choosing = EpisodeChoice(title, verb, allowed, kind=kind)

    @property
    def choice_kind(self):
        """Which of Data Management's episode lists the picker is (EPISODE_CHOICES' key), or None. The list itself says,
        so it goes with it: a file dropped on the window ended the list and left this behind (audit MENU-5)."""
        return getattr(getattr(self.picker, 'choosing', None), 'kind', None)

    def leave_choice(self):
        """Back from an episode list: the list goes (the next one is built afresh) and the Episodes page comes back."""
        self.picker = None
        self.show('main', remember=False)
        self.shell.activate(('options',))
        self.shell.pause.open('data:episodes')

    def choice_command(self):
        """The list's verb button: Delete and Reset ask first; each runs off the UI thread, then the page comes back
        with a notice."""
        kind, chosen = self.choice_kind, set(self.picker.choosing.chosen)
        count = f'{len(chosen)} episode{"s" if len(chosen) != 1 else ""}'

        def run():
            # The work runs under the busy card over the Episodes page (the picker screen has none).
            work = getattr(self, kind)
            self.leave_choice()
            if kind == 'export_episodes':
                self.start_data_job(EPISODE_CHOICES[kind][3],
                                    lambda library: (work(library, chosen), self.addons_needed(library, chosen)), self.exported)
                return
            self.start_data_job(EPISODE_CHOICES[kind][3], lambda library: work(library, chosen),
                                lambda result: self.choice_done_for(kind, chosen, result))
        if kind == 'delete_episodes':
            self.shell.confirm('Delete Episodes?', f'{count} will be deleted from {self.data_title(kind)}, with their saved '
                               'games and Decision Trees. Add Content brings one back from its file.', 'Delete', run)
        elif kind == 'reset_trees':
            self.shell.confirm('Reset Decision Tree?', f'The Decision Tree of {count} will be cleared, with its saved '
                               'scenes. Saved games stay.', 'Reset', run)
        else:
            run()

    def added_text(self, count):
        """What Add Content brought, with add-ons and fonts named apart, and what newer versions replaced (episode_version.py)."""
        library = self.library
        addons = getattr(library, 'last_addons_added', 0)
        episodes = count - addons
        fonts = vars(self).get('fonts_added', 0)       # (set by add_episode_files; none before the first)
        parts = ([f'{episodes} episode{"s" if episodes != 1 else ""}'] if episodes else []) + (
            [f'{addons} add-on{"s" if addons != 1 else ""}'] if addons else []) + (
            [f'{fonts} font{"s" if fonts != 1 else ""}'] if fonts else [])
        if getattr(library, 'last_store_added', False):
            parts.append('episode descriptions')
        text = f'Added {" and ".join(parts)}.' if parts else 'No new episodes were added.'
        if fonts:
            text += f' The font{"s are" if fonts != 1 else " is"} used once the game is reopened.'
        replaced, kept, older = (len(getattr(library, name, ())) for name in ('last_replaced', 'last_kept', 'last_older'))
        carried = len(getattr(library, 'last_carried', ()))
        if carried:
            text += (f' {carried} older cop{"ies were" if carried != 1 else "y was"} updated; '
                     f'{"their" if carried != 1 else "its"} saved games carry on.')
        if replaced:
            text += f' {replaced} older cop{"ies were" if replaced != 1 else "y was"} replaced.'
        if kept:
            text += f' {kept} older cop{"ies" if kept != 1 else "y"} with a saved game {"were" if kept != 1 else "was"} kept.'
        if older:
            text += f' {older} older version{"s were" if older != 1 else " was"} left out: a newer one is here.'
        gone = [record['title'] for record in getattr(library, 'last_addons_replaced', ())]
        if gone:
            text += f' Replaced: {", ".join(gone)}.'
        left = getattr(library, 'last_addons_left', ())
        if left:
            text += f' Left out: {", ".join(left)}, which would replace another add-on.'
        if vars(self).get('saves_waiting'):
            text += ' ' + SAVES_WAITING
        return text

    def add_episode_files(self, paths, replace_saved=None, replace_addons=None):
        """Add Content on the worker: episodes and add-ons, and fonts (owner, 2026-11-21), which are copied into the
        library's fonts as Bulk Import copies them. A newer version replacing a copy with a saved game asks first (owner,
        2026-11-06): the library stops before writing anything, and `ask_replace_saved` runs it again with the answer.
        The episode being played is never replaced. An add-on that would replace one it doesn't look like an update of asks
        the same way (`ask_replace_addons`); its answer goes along if saved episodes are asked about next."""
        playing = self.game.session.resources.record['id'] if self.game is not None else None
        fonts = [Path(p) for p in paths if Path(p).suffix.lower() in FONT_SUFFIXES]
        paths = [p for p in paths if Path(p).suffix.lower() not in FONT_SUFFIXES]
        if fonts:
            self.fonts_added, self.fonts_refused = copy_fonts(self.library, fonts)
        elif replace_saved is None and replace_addons is None:      # (a re-run after a question keeps the count)
            self.fonts_added, self.fonts_refused = 0, []
        self.import_paths_pending = list(paths)
        self.job_kind = 'episodes'
        self.addons_answer = replace_addons
        self.split_before = {record['id'] for record in self.library.episodes}
        if not paths:                                   # fonts alone: nothing for the library to read
            self.job = self.executor.submit(lambda: 0)
            return
        self.job = self.executor.submit(self.library.add_episodes, paths, self.report_progress,
                                        replace_saved=replace_saved, keep=(playing,) if playing else (),
                                        **({} if replace_addons is None else dict(replace_addons=replace_addons)))

    def ask_replace_saved(self, error):
        """Newer versions would replace episodes that have games in progress: Replace drops them with their saves; No
        keeps those copies beside the new ones. A menu without a confirmation window keeps them."""
        paths, answer = self.import_paths_pending, vars(self).get('addons_answer')
        more = {} if answer is None else dict(replace_addons=answer)
        names = list(dict.fromkeys((record.get('titles') or [record['name']])[0] for record in error.records))
        count = len(names)                  # (an episode with two saved copies is named once)
        shown = ', '.join(names[:4]) + (f' and {count - 4} more' if count > 4 else '')
        if self.shell is None:
            self.add_episode_files(paths, replace_saved=False, **more)
            return

        def keep():
            self.add_episode_files(paths, replace_saved=False, **more)
        Application.show_import_question(self, keep)
        self.shell.confirm('Replace Saved Episodes?',
                           f'Newer versions replace {shown}, which ha{"ve" if count != 1 else "s"} a game in progress. '
                           'Replacing deletes those saved games and Decision Trees; a saved game only loads in the '
                           'version it was made in. No keeps the old cop'
                           f'{"ies" if count != 1 else "y"} beside the new.', 'Replace',
                           lambda: self.add_episode_files(paths, replace_saved=True, **more),
                           cancel=keep)

    def ask_replace_addons(self, error):
        """Add-ons in the import would replace held ones they don't look like updates of (audit IMP-4): Replace takes them; No
        leaves them out and adds the rest, as a menu without a confirmation window does."""
        paths = self.import_paths_pending

        def keep():
            self.add_episode_files(paths, replace_addons=False)
        if self.shell is None:
            keep()
            return
        Application.show_import_question(self, keep)
        shown = [f'"{old["title"]}" with ' + (f'"{new["title"]}"' if new['title'].casefold() != old['title'].casefold()
                                              else 'a much smaller file') for old, new in error.pairs]
        shown = ', '.join(shown[:3]) + (f' and {len(shown) - 3} more' if len(shown) > 3 else '')
        self.shell.confirm('Replace Add-On?', f'This would replace {shown}. It doesn\'t look like an update, and stories that '
                           'use the add-on may lose pictures and music. Replace it only if you trust the file.', 'Replace',
                           lambda: self.add_episode_files(paths, replace_addons=True), cancel=keep)

    def show_import_question(self, no):
        """The menu a question of the import's is about to open over; `no` is what its No does."""
        self.import_question = no
        if vars(self).get('screen') == 'browser':
            # (the window is the menu's: behind the app's own file browser it couldn't be seen, and the import seemed to
            # have done nothing; found 2026-12-28)
            self.history = ['main']
            self.show('main', remember=False)

    import_question = None      # what the import's last question does on No: that window's mark

    @property
    def import_asked(self):
        """Whether an import's question ("Replace Saved Episodes?", "Replace Add-On?") is still up. Either answer reads the picked files again, so a phone's host
        keeps its copies of them until then (they went as the question opened, and both answers failed)."""
        shell = self.shell
        return (shell is not None and self.import_question is not None and shell.CONFIRM_MENU in shell.stack.stack
                and shell.declined is self.import_question)

    def exported(self, result):
        """Export Episodes is done: its notice, or the offer of the addons those episodes need."""
        from .desktop_addons import export_offer
        self.refresh_saves()
        self.picker = None
        export_offer(self, self.addon_host(), result, self.start_data_job)

    def addon_host(self):
        """What desktop_addons needs of this game's menu."""
        shell = self.shell
        return SimpleNamespace(rows=shell.pause.show_rows, text=shell.pause.show_text, notice=shell.notify, confirm=shell.confirm,
                               job=self.start_data_job, deleted=self.addon_deleted, leave=shell.pause.open)

    def addon_pages(self):
        """The Add-Ons page of the open game's menu. Each game has its own shell and pause menu, and this app outlives them: a page
        kept from another game would go on drawing into that game's menu."""
        from .desktop_addons import AddonPages
        shell, pages = self.__dict__.get('_addon_pages', (None, None))
        if shell is not self.shell:
            pages = AddonPages(self, self.addon_host())
            self._addon_pages = self.shell, pages
        return pages

    def listed_addons_of(self, library):
        """Manage Add-Ons' list: the open game's add-ons in a game, the whole library's on the chooser (data_scope.scope_addons)."""
        from .data_scope import scope_addons
        return scope_addons(library, self.scope_of(library, 'manage_addons'))

    def addon_deleted(self):
        """An addon went: the game left for the main menu may be drawing from it, and the menus' backdrop too."""
        self.game = None
        episode_thumbnails.release_game_caches()
        self.refresh_saves()
        self.picker = None

    def choice_done_for(self, kind, chosen, result):
        if kind == 'reset_trees' and self.game is not None and self.game.session.resources.record['id'] in chosen:
            self.drop_game()        # (a story left for Resume holds the old tree, and would write it back: audit SAVE-9)
        self.choice_done(result)

    def choice_done(self, result):
        self.refresh_saves()
        self.picker = None
        self.shell.notify(*result)

    def mark_read(self, library, ids):
        """Mark as Finished (owner, 2026-11-21): the ticked episodes are finished, the others not; an unticked episode's
        older copies' marks (`carries`, `follows`) go with it. Kept at once."""
        state = self.state
        episodes = self.scope_of(library, 'mark_read').records          # (the open game's: ROADMAP 3.69)
        unticked = {e['id'] for e in episodes} - set(ids)
        carried = {old for e in episodes if e['id'] in unticked for old in progress_ids(e)}
        before = set(state.finished)
        state.finished = (state.finished - unticked - carried) | set(ids)
        if hasattr(state, 'trophies'):
            # An episode no longer finished loses its trophy (owner, 2026-11-28).
            gone = unticked | carried
            state.trophies -= gone
            for key in gone:
                state.chapter_trophies.pop(key, None)
        state.persist()
        changed = len(before ^ state.finished)
        return ('Episodes Marked', f'{len(ids)} episode{"s are" if len(ids) != 1 else " is"} marked as finished.'
                if changed else 'Nothing changed.')

    def mark_trophies(self, library, ids):
        """Mark Trophies (owner, 2026-11-28; C4): the ticked episodes have their best-score trophy (a bundle's chapters
        all with it) and are finished too; the others listed lose theirs, with their chapters' and their older copies'
        (`carries`). Kept at once."""
        from .score_lines_data import CHAPTERS
        state = self.state
        listed = Application.choice_allowed(self, 'mark_trophies', library)
        ids = set(ids) & listed
        unticked = listed - ids
        carried = {old for e in library.episodes if e['id'] in unticked for old in progress_ids(e)}
        before = (set(state.trophies), set(state.finished))
        state.trophies = (state.trophies - unticked - carried) | ids
        for key in unticked | carried:
            state.chapter_trophies.pop(key, None)
        for record in library.episodes:
            if record['id'] in ids and record.get('name') in CHAPTERS:
                state.chapter_trophies[record['id']] = set(CHAPTERS[record['name']])
        state.finished |= ids
        state.persist()
        changed = before != (state.trophies, state.finished)
        return ('Trophies Marked', f'{len(ids)} episode{"s have" if len(ids) != 1 else " has"} a trophy.'
                if changed else 'Nothing changed.')

    def delete_episodes(self, library, ids):
        """Delete Episodes: the episodes, their saved games, screenshots, previews and Decision Trees. HD art already
        built from an HD episode stays in the twin store."""
        for record_id in ids:
            library.forget_episode_files(library.select(record_id))
        count = library.remove_episodes(ids)
        place = self.title_of(library, 'delete_episodes')      # (outside the f-string: Python 3.10 reads its quotes)
        return ('Episodes Deleted', f'{count} episode{"s were" if count != 1 else " was"} deleted from {place}.')

    # Where a phone's backups and exports go: the host's own folder for files a player can reach (Android: the app's
    # external files folder), else the player's Downloads (else their home folder).
    USER_FOLDER_ROOT = None
    # USER_FOLDER_ROOT as the device's own file app names it, for notices (iOS: "On My iPad / SHSHD Runtime"); None: by
    # its folders.
    USER_FOLDER_SHOWN = None

    @classmethod
    def user_folder(cls, name):
        """A folder of this app's for files the player keeps: `<APP_NAME> <name>`."""
        if cls.USER_FOLDER_ROOT is not None:
            return Path(cls.USER_FOLDER_ROOT) / f'{APP_NAME} {name}'
        home = Path.home()
        base = home / 'Downloads' if (home / 'Downloads').is_dir() else home
        return base / f'{APP_NAME} {name}'

    @classmethod
    def folder_text(cls, folder):
        """A folder for a notice, named folder by folder ("Downloads / SHSHD Runtime Backups"): a notice wraps at
        spaces, and a path has none. One in USER_FOLDER_ROOT starts from USER_FOLDER_SHOWN where a host names it (iOS:
        the Files app's "On My iPad / SHSHD Runtime", not the app container's id; iPad smoke test, 2026-12-03)."""
        folder = Path(folder)
        if cls.USER_FOLDER_ROOT is not None and cls.USER_FOLDER_SHOWN:
            try:
                inner = folder.relative_to(cls.USER_FOLDER_ROOT)
            except ValueError:
                inner = None
            if inner is not None:
                return ' / '.join((cls.USER_FOLDER_SHOWN, *inner.parts))
        parts = [part for part in (folder.parent.parent, folder.parent, folder) if part.name]
        return ' / '.join(part.name for part in parts[-3:]) or str(folder)

    def chosen_folder(self, key):
        """The folder the player chose for `key` (settings.FOLDERS; a computer's Backups / Exports Folder), or None."""
        chosen = getattr(getattr(self, 'settings', None), key, None)
        return Path(chosen) if chosen else None

    def export_folder(self, library=None):
        """Where Export Episodes puts its copies: the chosen folder, else a folder per game in the default one."""
        return self.chosen_folder('export_folder') or self.user_folder('Episodes') / self.title_of(library)

    def folder_label(self, key):
        """The Backups / Exports Folder row's value: the folder's own name, shortened to fit the row."""
        chosen = self.chosen_folder(key)
        name = (chosen.name or str(chosen) if chosen is not None
                else self.user_folder('Backups' if key == 'backup_folder' else 'Episodes').name)
        return name if len(name) <= FOLDER_LABEL else name[:FOLDER_LABEL - 1] + '…'

    def choose_folder(self, key):
        """The Backups / Exports Folder row (a computer's; file_picker is a phone's): the file browser, opened in the
        folder now used (or its nearest existing parent), where Use This Folder chooses another."""
        folder = self.backup_folder() if key == 'backup_folder' else self.export_folder()
        while not folder.is_dir() and folder.parent != folder:
            folder = folder.parent
        self.folder = folder
        self.browse(FOLDER_ROWS[key][0])

    def use_folder(self, folder):
        """Use This Folder (or Use Default: None) in a folder browser: the setting, then the Data page it came from,
        with a notice."""
        key = next(key for key, (kind, _) in FOLDER_ROWS.items() if kind == self.browser_kind)
        self.settings.set_folder(key, folder)
        what = 'Backups' if key == 'backup_folder' else 'Exported episodes'
        where = self.backup_folder() if key == 'backup_folder' else self.export_folder()
        message = f'{what} will be saved in {self.folder_text(where)}.'
        if self.library is None and self.app_screens is not None:
            # From the chooser's Options: back to its Data Management, with the notice there.
            options = self.app_screens.options
            options.next_screen = FOLDER_ROWS[key][1]
            options.next_ask = ('Folder Chosen', message, ('OK',), (None,))
            self.history = ['games']
            self.show('options', remember=False)
            return
        self.history = []
        self.show('main', remember=False)
        self.shell.activate(('options',))
        self.shell.pause.open(FOLDER_ROWS[key][1])
        self.shell.notify('Folder Chosen', message)

    def export_episodes(self, library, ids):
        """Export Episodes: each chosen episode's EXP file, as imported and under its own name, into export_folder."""
        from .data_scope import export_name
        folder = self.export_folder(library)
        folder.mkdir(parents=True, exist_ok=True)
        records, left, stopped = [record for record in library.episodes if record['id'] in ids], [], None
        for index, record in enumerate(records):
            self.progress_text = f'{index + 1} of {len(records)}: {record["titles"][0]}'[:44]
            name = export_name(record.get('name') or record['id'] + '.exp')
            data = library.episode_bytes(record)
            target, number = folder / name, 2
            try:
                while target.exists() and target.read_bytes() != data:
                    target, number = folder / f'{Path(name).stem} ({number}).exp', number + 1
                target.write_bytes(data)
            except OSError as error:
                if error.errno == errno.ENOSPC:
                    raise
                logging.warning('Could not export %s: %s', name, error)     # (the rest still go: audit WID-1)
                left.append(record['titles'][0])
                stopped = error
        if records and len(left) == len(records):
            raise stopped
        count = len(records) - len(left)
        missed = f' {len(left)} couldn\'t be written: {", ".join(left[:3])}{" and more" if len(left) > 3 else ""}.' if left else ''
        return ('Episodes Exported', f'{count} episode{"s were" if count != 1 else " was"} copied to '
                f'{self.folder_text(folder)}.{missed}')

    def addons_needed(self, library, ids):
        """[(record id, title)] of the addons the library holds that these episodes declare, each once: Export Episodes offers
        them (desktop_addons.export_offer)."""
        needed = {}
        for record in library.episodes:
            if record['id'] in ids:
                for name, _ in library.episode_requires(record):
                    found = library.addon(name)
                    if found is not None:
                        needed[found[0]['id']] = found[0]['title']
        return list(needed.items())

    def export_addons(self, library, ids):
        """An addon's EXP file, as imported and under its own name, into export_folder (as export_episodes)."""
        import shutil
        from .data_scope import export_name
        folder = self.export_folder(library)
        folder.mkdir(parents=True, exist_ok=True)
        records = [addon for addon in library.addons if addon['id'] in ids]
        for record in records:
            self.progress_text = record['title'][:44]
            source = library.directory / record['file']
            name = export_name(record.get('name') or record['id'] + '.exp')
            target, number = folder / name, 2
            while target.exists() and file_digest(target) != record['sha256']:
                target, number = folder / f'{Path(name).stem} ({number}).exp', number + 1
            if not target.exists():
                shutil.copyfile(source, target)
        return ('Add-Ons Exported', f'{len(records)} add-on{"s were" if len(records) != 1 else " was"} copied to '
                f'{self.folder_text(folder)}.')

    def reset_trees(self, library, ids):
        """Reset Decision Tree: each chosen episode's tree and its scenes' saved games."""
        import shutil
        count = 0
        for record in (r for r in library.episodes if r['id'] in ids):
            files, folder = self.tree_files(record, library)
            for path in files:
                path.unlink(missing_ok=True)
            if folder is not None and folder.is_dir():
                shutil.rmtree(folder)
            count += 1
        return 'Trees Reset', f'The Decision Tree of {count} episode{"s" if count != 1 else ""} was cleared.'

    # -- Back Up / Restore Progress (step 4; progress_bundle.py) ------------------------------------------------------

    backup_choices = {}             # Restore Progress's rows: key -> backup file

    def backup_folder(self):
        """Where Back Up Progress writes: the chosen folder, else the default."""
        return self.chosen_folder('backup_folder') or self.user_folder('Backups')

    def player_data(self, state=None, scope=None):
        """The library's own player.json data a backup carries (taken on the UI thread, before a job starts); with a
        game's `scope` (data_scope.DataScope), that game's part alone: its names tables and stores, its episodes' marks,
        and Football Star's warp lock for SHS itself (owner, 2026-12-09; ROADMAP 3.69)."""
        state = state or self.state
        from .menu import write_lines, write_trophies
        trophies, chapters = getattr(state, 'trophies', set()), getattr(state, 'chapter_trophies', {})
        played, lines = dict(getattr(state, 'played', {})), getattr(state, 'read_lines', {})
        favorites = dict(getattr(state, 'favorites', {}))
        if scope is None or scope.whole:
            # (the trophies too: C4 said they were backed up, but this left them out; and F3's last-played times)
            return dict(names=dict(state.names), name_sets={key: dict(table) for key, table in state.name_sets.items()},
                        names_split=getattr(state, 'names_split', False), stores=stores_data(getattr(state, 'stores', {})),
                        warp_unlocked=state.warp_unlocked, finished=sorted(state.finished),
                        **write_trophies(trophies, chapters), played=played, favorites=favorites, **write_lines(lines))
        owned, keys = scope.owns_id, scope.name_keys(state)
        stores = {key: table for key, table in getattr(state, 'stores', {}).items() if key in scope.store_keys(state)}
        data = dict(names=dict(state.names) if None in keys else {},
                    name_sets={key: dict(table) for key, table in state.name_sets.items() if key in keys},
                    names_split=True, stores=stores_data(stores),
                    finished=sorted(key for key in state.finished if owned(key)),
                    **write_trophies({key for key in trophies if owned(key)},
                                     {key: value for key, value in chapters.items() if owned(key)}),
                    played={key: value for key, value in played.items() if owned(key)},
                    favorites={key: value for key, value in favorites.items() if owned(key)},
                    **write_lines({key: value for key, value in lines.items() if owned(key)}))
        if scope.base:
            data['warp_unlocked'] = state.warp_unlocked
        return data

    def back_up_progress(self, library, player, note='', scope=None, restoring=None, **bundle):
        """Back Up Progress: the library's saved games, Decision Trees and names into a new file in backup_folder.
        `bundle` passes write_bundle's keep / options (a sync's backup of what it overwrites). With a game's `scope`
        (Back Up Progress in a game; owner, 2026-12-09, ROADMAP 3.69), that game's files alone, named after it, a
        version 2 bundle (`player`: player_data's part of it). One made before a sync or a restore (`note`) takes the place
        of the oldest of those kept (progress_bundle.drop_old_backups), never of `restoring`, the backup about to be put
        back. Returns (its file, its manifest)."""
        from datetime import datetime
        from .data_scope import file_title
        from .progress_bundle import drop_old_backups, library_id, write_bundle
        self.progress_text = 'Packing saved games...'
        stamp = datetime.now().strftime('%Y-%m-%d %H%M%S')
        own = scope is not None and not scope.whole
        name = scope.file_title if own else file_title(self.title_of(library))
        target = self.backup_folder() / f'{name} {stamp}{f" ({note})" if note else ""}.zip'
        titles = {record['id']: record['titles'][0] for record in library.episodes}
        if own:
            keep = bundle.get('keep')               # (a "before sync" backup's: what the sync replaces of the game's)
            if keep is None:
                bundle['mini_games'] = scope.owns_mini_game
            bundle.update(keep=scope.owns if keep is None else (lambda name: keep(name) and scope.owns(name)),
                          scope=dict(key=scope.key, title=scope.title, packs=scope.packs))
        manifest = write_bundle(library.directory, library.game_id, player, titles, target, note=note,
                                library=library_id(library.directory), **bundle)
        if note:
            drop_old_backups(target, manifest, restoring)
        return target, manifest

    def start_back_up(self):
        scope = self.data_scope('back_up')
        player = self.player_data(scope=scope)
        self.start_data_job('Backing up progress', lambda library: self.back_up_progress(library, player, scope=scope),
                            self.backed_up)

    def backed_up(self, result):
        path, manifest = result
        count = len(manifest['saved'])
        # (The Decision Trees go too, as Restore's question says: roadmap 9.11, owner 2026-11-19.)
        trees = ', the Decision Trees' if manifest.get('trees') else ''
        trees += ', the mini-game scores' if manifest.get('mini_games') else ''
        text = (f'{count} saved game{"s" if count != 1 else ""} of {manifest.get("title") or self.title_of(None)}{trees} and '
                f'the names went to {self.folder_text(path.parent)}, as "{path.stem}".{self.goes_with_the_app(path)}')
        if self.can_copy_out(path):
            self.shell.confirm('Progress Backed Up', text, 'Save a Copy', lambda: self.copy_out(path), decline='OK')
        else:
            self.shell.notify('Progress Backed Up', text)

    def can_copy_out(self, path):
        """Whether Back Up Progress offers Save a Copy: the host has a way to, and the backup goes with the app (owner,
        2026-12-29)."""
        return self.copy_out is not None and bool(self.goes_with_the_app(path))

    BACKUP = 'backup'               # import_target: a file picked with Restore Progress's Choose File

    def choose_backup(self):
        """Restore Progress's Choose File, on a phone: a copy saved outside the app comes back in."""
        self.browse(self.BACKUP, self.BACKUP)

    def take_backup(self, path, asked):
        """A picked .zip that is a backup goes into the backups folder, where Restore Progress lists it; False for any other
        file. `asked`: picked there (choose_backup), whose page opens again with it."""
        import shutil
        from .progress_bundle import BundleError, NewerBundle, read_backup
        try:
            read_backup(path)
        except NewerBundle:
            pass                                        # (listed too, greyed, with why)
        except BundleError:
            return False
        folder = self.backup_folder()
        folder.mkdir(parents=True, exist_ok=True)
        digest, target, number = file_digest(path), folder / path.name, 2
        while target.exists() and file_digest(target) != digest:
            target, number = folder / f'{path.stem} ({number}).zip', number + 1
        if not target.exists():
            part = target.with_name(f'.{target.name}.part')
            try:
                shutil.copyfile(path, part)
                part.replace(target)
            finally:
                part.unlink(missing_ok=True)
        page = self if self.library is not None else self.app_screens.options if self.app_screens is not None else None
        if asked and page is not None:
            page.show_backups(target)
            if any(target == held for found in page.find_backups() for held, _manifest in found):
                return True
            self.message = 'That backup is of another game. It\'s in Restore Progress there.'
        else:
            self.message = 'That file is a progress backup. Restore Progress lists it now, in Options\' Data Management.'
        return True

    @classmethod
    def goes_with_the_app(cls, path):
        """What a backup's notice adds on a phone or tablet, where the folder is the app's own and is deleted with it: "back
        up, then reinstall" lost the backup with the saves (audit W2, M1, 2026-12-29)."""
        if cls.USER_FOLDER_ROOT is None or not Path(path).is_relative_to(cls.USER_FOLDER_ROOT):
            return ''
        return ' Removing the app deletes this folder too, so keep a copy somewhere else.'

    def backups(self):
        """This game's backups in backup_folder (and the default one, when another was chosen), newest first:
        [(file, manifest)]: its own (a manifest `scope` of the open game) and the library's whole ones, whose part of
        this game Restore takes (owner, 2026-12-09; ROADMAP 3.69)."""
        return self.find_backups()[0]

    def backup_folders(self):
        """Where Restore Progress looks: backup_folder, and the default one when another was chosen."""
        chosen = self.chosen_folder('backup_folder') is not None
        return [self.backup_folder()] + ([self.user_folder('Backups')] if chosen else [])

    def find_backups(self):
        """(`backups`, and those of this game a newer version of the app made): progress_bundle.find_backups."""
        from .progress_bundle import find_backups, read_manifest
        key = self.data_scope('restore').key
        return find_backups(self.backup_folders(), read_manifest, lambda manifest: (
            manifest.get('game') == self.library.game_id and manifest.get('scope') in (None, key)))

    @classmethod
    def newer_backup_rows(cls, newer):
        """Restore Progress's rows for backups a newer version made: greyed, with why (audit SYNC-9); a press says it whole."""
        return [('restore_newer', cls.backup_when(manifest, short=True), 'off', 'Made by a newer version of the app')
                for _path, manifest in newer]

    NEWER_BACKUP = ('Newer Backup', 'A newer version of the app made this backup. Update the app on this device to restore it.')

    @staticmethod
    def backup_when(manifest, *, short=False):
        """When a backup was made, as "Oct 30, 2026, 2:05 PM" (`short`: without this year's year, for a row)."""
        from datetime import datetime
        try:
            made = datetime.fromisoformat(manifest.get('created', ''))
        except (TypeError, ValueError):
            return 'an unknown date'
        hour = made.hour % 12 or 12
        year = '' if short and made.year == datetime.now().year else f'{made:%Y}, '
        return f'{made:%b} {made.day}, {year}{hour}:{made:%M} {"AM" if made.hour < 12 else "PM"}'

    @classmethod
    def backup_label(cls, manifest, whole_marked=False):
        """A backup's row: when it was made, and how many saved games it holds (or that Restore made it). With
        `whole_marked` (a game's Restore list), a library's whole backup says so."""
        when = cls.backup_when(manifest, short=True)
        if whole_marked and not manifest.get('scope'):
            return f'{when}: whole library' + (f' ({manifest["note"]})' if manifest.get('note') else '')
        if manifest.get('note'):
            return f'{when} ({manifest["note"]})'
        count = len(manifest.get('saved', ()))
        return f'{when}: {count} save{"s" if count != 1 else ""}'

    @staticmethod
    def newest_backups(found, picked=None):
        """The rows Restore Progress has for `found`: the newest, and among them the one just `picked` with Choose File, whatever
        its age (it was in the folder, not on the page, and nothing said so: audit FXE-5)."""
        rows = found[:RESTORE_ROWS]
        older = [item for item in found[RESTORE_ROWS:] if item[0] == picked]
        return rows[:RESTORE_ROWS - 1] + older if older else rows

    def show_backups(self, picked=None):
        """Restore Progress: a page of this game's newest backups (RESTORE_ROWS), one row each."""
        backups, newer = (self.newest_backups(found, picked) for found in self.find_backups())
        if not backups and not newer and self.file_picker is None:
            self.shell.notify('No Backups', f'Back Up Progress makes one, in {self.folder_text(self.backup_folder())}.')
            return
        self.backup_choices = {f'restore:{index}': path for index, (path, _) in enumerate(backups)}
        rows = [(f'restore:{index}', self.backup_label(manifest, whole_marked=True))
                for index, (_, manifest) in enumerate(backups)] + self.newer_backup_rows(newer)
        self.shell.pause.show_rows('data:restore', 'Restore Progress', rows, 'data:progress', **self.restore_page(rows))

    CHOOSE_BACKUP = 'restore_file', 'Choose File'

    def restore_page(self, rows):
        """What Restore Progress's page has besides its rows, on a phone: Choose File, and a line where there are none."""
        if self.file_picker is None:
            return {}
        return dict(action=self.CHOOSE_BACKUP, text=None if rows else 'There are no backups here yet. Choose File brings in one '
                                                                      'you saved somewhere else.')

    def restore_progress(self, key):
        """A backup's row: asks, backs up the current progress, then restores the backup's."""
        from .progress_bundle import partial, read_manifest
        path = self.backup_choices[key]
        manifest = read_manifest(path)
        when = self.backup_when(manifest)
        scope = self.data_scope('restore')          # (the open game's part alone: owner, 2026-12-09; ROADMAP 3.69)
        title = scope.title
        part = '' if manifest.get('scope') else f' (its part of {title}; the other games\' stay as they are)'

        def run():
            player = self.player_data(scope=scope)
            self.start_data_job('Restoring progress', lambda library: self._restore(library, path, player, None, scope),
                                self.progress_restored)
        if partial(manifest):
            # A sync's backup holds only what the sync replaced: those episodes go back, the others stay (owner).
            text = (f'The episodes of {title} in the backup from {when} get their saved games and Decision Trees back, '
                    f'and {title}\'s names go back to the backup\'s. Every other episode keeps its progress, '
                    f'and trophies and finished marks stay. Your current progress of {title} is backed up first.')
        else:
            scores = ', mini-game scores' if manifest.get('mini_games') else ''
            text = (f'The saved games, Decision Trees{scores} and names of {title} will be replaced by the backup\'s from '
                    f'{when}{part}. Your current progress of {title} is backed up first.')
        self.shell.confirm('Restore Progress?', text, 'Restore', run)

    def _restore(self, library, path, player, options=None, scope=None):
        """Restore's work: the current progress backed up (with the options, when the backup brings options back: a
        sync's "before sync" one), then the backup's put in place. With a game's `scope` (Restore in a game), that game's
        progress alone, backed up as its own and restored from the backup's part of it (progress_bundle.restore_part);
        the options, every game's, stay. Returns (manifest, player data, its options, the scope)."""
        from .progress_bundle import bundle_options, check_bundle, newer_copies, restore_bundle, restore_part
        check_bundle(path, library.game_id)             # (a damaged one: said, before anything is written)
        into = newer_copies(library.episodes)
        if scope is not None and not scope.whole:
            self.back_up_progress(library, player, note='before restore', scope=scope, restoring=path)
            self.progress_text = 'Restoring...'
            return (*restore_part(library.directory, path, library.game_id, scope.owns, scope.owns_mini_game,
                                  into=into), None, scope)
        restored = bundle_options(path)
        self.back_up_progress(library, player, note='before restore', restoring=path,
                              options={key: options[key] for key in restored if key in options}
                              if restored and options else None)
        self.progress_text = 'Restoring...'
        return (*restore_bundle(library.directory, path, library.game_id, into), restored, None)

    # -- Delete Library (step 5) -------------------------------------------------------------------------------------

    def delete_game_text(self):
        """What Delete <Game>'s page says goes (owner, 2026-12-09; ROADMAP 3.69)."""
        scope = self.data_scope('delete_game')
        count = len(scope.records)
        return (f'{scope.title}\'s {count} episode{"s" if count != 1 else ""}, its saved games, Decision Trees, finished '
                f'marks and trophies will be deleted, with the add-ons no other game uses. Choose whether its names and '
                f'own settings go too. {self.library.game_title} and its other games stay. Importing {scope.title} again '
                f'brings it back.')

    def delete_game(self, names):
        """Delete <Game> (an add-on game; owner, 2026-12-09, ROADMAP 3.69): its progress (delete_all_saves, the
        game's), with `names` its names tables, stores and own settings, on this thread; then its episodes and the add-ons
        only it uses, as a job; then back to the base game's menu."""
        scope = self.data_scope('delete_game')
        if scope.base or scope.whole:
            return
        self.game = None                                # (a story left for the main menu may be one of its)
        self.delete_all_saves()
        if names:
            state = self.state
            for key in scope.name_keys(state) - {None}:
                state.name_sets.pop(key, None)
            for key in scope.store_keys(state) - {''}:
                getattr(state, 'stores', {}).pop(key, None)
            state.persist()
            settings = getattr(self, 'settings', None)
            if settings is not None and hasattr(settings, 'clear_game_preferences'):
                self._attempt(lambda: settings.clear_game_preferences(scope.key))

        def work(library):
            from .data_scope import deleted_addons
            self.progress_text = 'Deleting episodes...'
            addons = [addon['id'] for addon in deleted_addons(library, scope)]
            for record in scope.records:
                if 'file' in record:
                    library.forget_episode_files(record)
            count = library.remove_episodes([record['id'] for record in scope.records if 'file' in record])
            return count, library.remove_addons(addons) if addons else 0
        self.start_data_job(f'Deleting {scope.title}'[:40], work, lambda result: self.game_deleted(scope, result))

    def game_deleted(self, scope, result):
        """Delete <Game> done: back to the base game's menu, which says what went."""
        count, addons = result
        self.addon_deleted()
        text = (f'{scope.title} was deleted: {count} episode{"s" if count != 1 else ""}'
                f'{f" and {addons} add-on{chr(115) if addons != 1 else str()}" if addons else ""}. Importing it again '
                f'brings it back.')
        base = self.selected_game

        def arrived():
            self._switch_to(base)
            # (shown once the base game's menu is idle: a notice queued during its arrival flash was lost; g54, 2026-12-09)
            self.notice_pending = ('Game Deleted', text)
        if self.shell is not None and self.screen == 'main' and not self.shell.fading:
            self.shell.leave(arrived)
        else:
            arrived()

    def confirm_delete_library(self):
        """Delete Library's two questions (a library takes long to import again: minutes on a computer, more on a
        phone): what goes, then that it cannot be undone."""
        title = self.game_title
        other = next((key for key in GAMES if key != self.selected_game), None)
        kept = (f' {GAMES[other].TITLE} keeps the HD backgrounds it already took from it.'
                if self.selected_game == 'shs' and other and (self.library_path(other) / 'library.json').is_file()
                else '')
        self.shell.confirm('Delete Library?', f'Everything {title} keeps in this app will be deleted: its episodes, '
                           f'saved games, Decision Trees, names, previews and HD art. The files you imported from stay '
                           f'where they are. Back Up Progress first to keep your saves.{kept}', 'Delete',
                           lambda: self.shell.confirm('Delete Everything?', f'This cannot be undone. To play {title} '
                                                      f'again, import its files again.', 'Delete', self.delete_library))

    def delete_library(self):
        """Delete Library: the menu fades out, the library is let go and its own parts deleted (LIBRARY_PARTS: never
        anything else its folder may hold), then the game chooser, with a message saying what went."""
        def go():
            title, directory = self.game_title, Path(self.library.directory)
            if self.sync is not None:
                self.sync.stop()
            self.release_library()
            self.picker = None
            import gc
            gc.collect()                                # the let-go library's menus and their open files
            left = remove_library(directory)
            self.show_game_chooser()                    # whether or not the other game has a library (owner)
            self.message = (f'The library of {title} was deleted.' if not left else
                            f'The library of {title} was deleted, but {left} of its files were in use and stay in its '
                            f'folder.')
        if self.shell is not None and not self.shell.fading:
            self.shell.leave(go)
        else:
            go()

    def option_values(self):
        """The shared options as they are (menu.SHARED_PREFERENCES)."""
        return {key: getattr(self.state, key) for key in SHARED_PREFERENCES}

    def apply_options(self, options):
        """Shared options from a sync or a backup: each this app knows, with a value it accepts
        (menu.shared_preference); the rest are left. Persisted, and the options with effects of their own applied. From
        before Preferred Language, its four languages give it (languages.with_preferred)."""
        from .languages import with_preferred
        for key, value in accepted_preferences(with_preferred(options)).items():
            setattr(self.state, key, value)
        self.apply_every_option()
        self.state.persist()

    # The options with a method of their own (`apply_...`), which carries one to the open library and to a story left for the
    # main menu. A story's other options are copied to it as it's entered again (start).
    APPLIED = ('hires_portraits', 'ms3_characters', 'java_look', 'brew_08_backgrounds', 'hollywood_art', 'dsi', 'ch_portraits',
               'sd_portraits', 'sd_tints', 'story_corrections', 'restore_sd_scenes', 'claire_powerups', 'claire_round_style',
               'unlimited_hints', 'ch_dialogue')

    def apply_every_option(self):
        """Every option as the menu state now has it, in force at once: after Reset Settings, a sync or a restored backup
        (audit MENU-1, 2026-12-28: SD Portraits and the tints stayed as they were in the stories until the game was opened
        again, and On Demand kept its titles in the old Preferred Language)."""
        for name in self.APPLIED:
            getattr(self, 'apply_' + name)()
        self.sync_controller()
        self.menu_music_changed()
        self.picker = None

    sync = None                     # LAN sync's flow (sync_flow.SyncFlow), once Sync Devices is used

    def sync_flow(self):
        if self.sync is None:
            from .sync_flow import SyncFlow
            self.sync = SyncFlow(self)
        return self.sync

    @staticmethod
    def restore_player(state, player):
        """A restored backup's player.json data (its name tables, replacing the library's, its warp lock and its finished
        episodes) into a library's menu state, persisted."""
        names, name_sets = player.get('names'), player.get('name_sets')
        if isinstance(names, dict):
            state.names.clear()
            state.names.update(kept_names(names)[0])        # (what the app can read back: audit SYNC-15, 2026-12-28)
        if isinstance(name_sets, dict):
            restored = kept_tables(name_sets)
            for table in state.name_sets.values():      # (in place: a live session shares its game's table)
                table.clear()
            for key, table in restored.items():
                state.name_sets.setdefault(key, {}).clear()
                state.name_sets[key].update(table)
        if isinstance(player.get('stores'), dict) and hasattr(state, 'stores'):
            for table in state.stores.values():
                table.clear()
            for key, table in kept_tables(player['stores'], kept_store).items():
                state.stores.setdefault(key, {}).update(table)
        if hasattr(state, 'split_names'):
            # A backup from before each add-on game had its own names table is split as the library was (ROADMAP 3.69).
            state.names_split = player.get('names_split') is True
            state.split_names()
        if 'warp_unlocked' in player:
            state.warp_unlocked = bool(player['warp_unlocked'])
        if isinstance(player.get('finished'), list):
            state.finished = {key for key in player['finished'] if isinstance(key, str)}
        if 'trophies' in player or 'chapter_trophies' in player:
            from .menu import read_trophies
            state.trophies, state.chapter_trophies = read_trophies(player)
            state.settle_trophies()
        if 'played' in player:
            from .menu import read_played
            state.played = read_played(player)
        if 'favorites' in player:                       # (3.84; what an older backup says nothing of stays)
            from .menu import read_favorites
            state.favorites = read_favorites(player)
        if 'read_lines' in player and hasattr(state, 'read_lines'):
            from .menu import read_lines
            restored = read_lines(player)
            for key in set(state.read_lines) | set(restored):  # (in place: a paused episode keeps its own set)
                lines = state.read_lines.setdefault(key, set())
                lines.clear()
                lines.update(restored.get(key, ()))
        if hasattr(state, 'adopt_older'):
            state.adopt_older()             # (an older build's, for the copy here that took its place)
        state.persist()

    @staticmethod
    def restore_player_part(state, player, scope):
        """A game's part of a restored backup's player.json data into the library's menu state, persisted (Restore in a
        game; owner, 2026-12-09, ROADMAP 3.69): its names tables and stores replaced (in place: a live game shares
        them), its episodes' marks, played times and lines read replaced, Football Star's warp lock for SHS itself;
        every other game's stay. A backup from before each add-on game had its own names is split first, as the
        library was (MenuState.split_names). What a backup says nothing of stays, as in restore_player: one from before
        v1.2.0 took the game's trophies and lines read away (audit SYNC-17)."""
        from types import SimpleNamespace
        from .menu import MenuState, read_favorites, read_lines, read_played, read_trophies
        backup = SimpleNamespace(library=state.library, names=kept_names(player.get('names'))[0],
                                 name_sets=kept_tables(player.get('name_sets')),
                                 stores=kept_tables(player.get('stores'), kept_store),
                                 names_split=player.get('names_split') is True)
        MenuState.split_names(backup)
        for key in scope.name_keys(state):
            if ('names' if key is None else 'name_sets') not in player and key not in backup.name_sets:
                continue
            table = state.names if key is None else state.name_sets.setdefault(key, {})
            table.clear()
            table.update(backup.names if key is None else backup.name_sets.get(key, {}))
        if hasattr(state, 'stores'):
            for key in scope.store_keys(state):
                if 'stores' not in player and key not in backup.stores:
                    continue
                table = state.stores.setdefault(key, {})
                table.clear()
                table.update(backup.stores.get(key, {}))
        owned = scope.owns_id
        if isinstance(player.get('finished'), list):
            finished = {key for key in player['finished'] if isinstance(key, str)}
            state.finished = {key for key in state.finished if not owned(key)} | {key for key in finished if owned(key)}
        if hasattr(state, 'trophies') and ('trophies' in player or 'chapter_trophies' in player):
            trophies, chapters = read_trophies(player)
            state.trophies = {key for key in state.trophies if not owned(key)} | {key for key in trophies if owned(key)}
            state.chapter_trophies = dict({key: value for key, value in state.chapter_trophies.items() if not owned(key)},
                                          **{key: value for key, value in chapters.items() if owned(key)})
            state.settle_trophies()
        if hasattr(state, 'played') and 'played' in player:
            restored = read_played(player)
            state.played = dict({key: value for key, value in state.played.items() if not owned(key)},
                                **{key: value for key, value in restored.items() if owned(key)})
        if hasattr(state, 'favorites') and 'favorites' in player:
            restored = read_favorites(player)
            state.favorites = dict({key: value for key, value in state.favorites.items() if not owned(key)},
                                   **{key: value for key, value in restored.items() if owned(key)})
        if hasattr(state, 'read_lines') and 'read_lines' in player:
            restored = read_lines(player)
            for key in {key for key in set(state.read_lines) | set(restored) if owned(key)}:
                lines = state.read_lines.setdefault(key, set())     # (in place: a paused episode keeps its own set)
                lines.clear()
                lines.update(restored.get(key, ()))
        if scope.base and 'warp_unlocked' in player:
            state.warp_unlocked = bool(player['warp_unlocked'])
        if hasattr(state, 'adopt_older'):
            state.adopt_older()
        state.persist()

    def progress_restored(self, result):
        from .progress_bundle import newer_copies, restored_player
        manifest, player, options, scope = result if len(result) == 4 else (*result, None)
        player = restored_player(manifest, player)      # (a sync's backup: the names, not the marks)
        if options:
            self.apply_options(options)
        state = self.state
        if scope is not None and not scope.whole:
            self.restore_player_part(state, player, scope)
        else:
            self.restore_player(state, player)
        state.ended_saves.clear()
        self.shot_cache.clear()
        self.drop_game()                # (a game left for the main menu would hide what came back: see delete_save)
        self.refresh_saves()
        self.picker = None
        here = {record['id'] for record in self.library.episodes} | set(newer_copies(self.library.episodes))
        saved = [entry.get('id') for entry in manifest.get('saved', ())]
        if scope is not None and not scope.whole:
            saved, here = [key for key in saved if scope.owns_id(key)], here & scope.ids
        restored = sum(1 for key in saved if key in here)
        waiting = len(saved) - restored
        self.shell.notify('Progress Restored', f'{restored} saved game{"s" if restored != 1 else ""} restored.'
                          + (f' {waiting} more wait for episodes this library does not have.' if waiting else ''))

    def sync_controller(self):
        """The controllers' confirm button (gamepad.Gamepads.confirm) as the shared preference has it: the open
        library's, else the app's settings (the game chooser)."""
        pads = pygame.gamepads()
        if pads is None:
            return
        confirm = (self.state.controller_confirm if self.state is not None
                   else self.settings.preferences.get('controller_confirm'))
        pads.choose(confirm if shared_preference('controller_confirm', confirm) else 'auto')

    def seed_shared_preferences(self):
        """The shared preferences (menu.SHARED_PREFERENCES) start as the most recently saved game's player.json had them:
        before both games shared them, each library kept its own."""
        if self.settings.preferences:
            return
        newest = None
        for key in GAMES:
            path = self.library_path(key) / 'player.json'
            try:
                found = (path.stat().st_mtime_ns, path)
            except OSError:
                continue
            newest = max(newest, found) if newest is not None else found
        if newest is None:
            return
        try:
            data = json.loads(newest[1].read_text(encoding='utf-8'))
            values = accepted_preferences(data)
            if values:
                self.settings.set_preferences(values)
        except (OSError, ValueError, AttributeError) as error:
            logging.warning('Could not share the preferences in %s: %s', newest[1], error)

    def shell_idle(self):
        """Where the update prompt may appear with the HD menus showing: at the end of the launch's loading screen
        (before "Play with sound?"), or on the main menu with no window, pause card or fade over it."""
        shell = self.shell
        return (shell is None or self.screen != 'main' or shell.loaded
                or (shell.stage == 'main' and not shell.overlay_active and not shell.pause_open and not shell.fading))

    def update_holds_launch(self, waited):
        """Whether the HD launch holds before "Play with sound?": the update offer is up, or the launch's check is
        still out, or its answer is still to be shown, for less than UPDATE_WAIT seconds past the loading screen."""
        if self.update_prompt is not None:
            return True
        return (self.updates.future is not None or self.updates.available is not None) and waited < UPDATE_WAIT

    @library_answer
    def hires_portraits_offered(self):
        """Whether the library has an episode with a second, hi-res portrait set to choose (the game profile's
        HIRES_SWITCH_PACKS: translated New Rules episodes), so the "Hi-Res Portraits" switch changes something."""
        packs = getattr(GAMES.get(self.library.game_id), 'HIRES_SWITCH_PACKS', ()) if self.library else ()
        return bool(packs) and bool(set(packs) & self.library.feature_packs())

    @library_answer
    def ms3_characters_offered(self):
        """Whether the library has an episode the "MS3 Characters" switch changes (MS3_CHARACTER_ART: translated X360
        episodes)."""
        packs = getattr(GAMES.get(self.library.game_id), 'MS3_CHARACTER_ART', ()) if self.library else ()
        return bool(packs) and bool(set(packs) & self.library.feature_packs())

    @library_answer
    def java_look_offered(self):
        """Whether the library has an episode the "Java '08 Look" switch changes (JAVA_LOOK_ART: translated BREW episodes) and
        the BREW addon carries that look (built with the Java '08 demo's jar)."""
        packs = getattr(GAMES.get(self.library.game_id), 'JAVA_LOOK_ART', ()) if self.library else ()
        if not packs or not set(packs) & self.library.feature_packs():
            return False
        from .desktop_brew_catch import library_has_java_look
        return library_has_java_look(self.library)

    @library_answer
    def brew_08_backgrounds_offered(self):
        """Whether the library has an episode the "'08 Backgrounds" switch changes (BREW_08_BACKGROUNDS: '07-badged BREW
        episodes)."""
        packs = getattr(GAMES.get(self.library.game_id), 'BREW_08_BACKGROUNDS', ()) if self.library else ()
        return bool(packs) and bool(set(packs) & self.library.feature_packs())

    @library_answer
    def hollywood_art_offered(self):
        """Whether the library holds the add-on behind the "Hollywood Art" switch (`shshw`; the profile's OPTIONAL_ART), whose
        pictures the BREW Surviving Hollywood Preview draws."""
        from .content import library_has_optional_art
        return library_has_optional_art(self.library, 'hollywood_art')

    @library_answer
    def dsi_offered(self):
        """Whether the library holds the DSiWare add-on (`shsdsi`, dsi.py), whose backgrounds the "DSi Backgrounds" switch
        shows in the episodes the DSi drew every background of."""
        from .dsi import ADDON
        return hasattr(self.library, 'addon') and self.library.addon(ADDON) is not None

    @library_answer
    def dsi_language_offered(self):
        """Whether Preferred Language reaches the DSi's stories (HdShell.preferred_language_offered): the DSiWare add-on with
        its translations, and the HD bundle (the translations show in the HD presentation only)."""
        from .dsi import text_table
        return getattr(self.library, 'hd_ipa', None) is not None and text_table(self.library) is not None

    @library_answer
    def shs11_language_offered(self):
        """Whether Preferred Language reaches SHS '11's stories: an episode carrying translations that answer to
        `shs11_language` (its languages record, kept in library.json at import), and the HD bundle (HD presentation only)."""
        return getattr(self.library, 'hd_ipa', None) is not None and any(
            (record.get('languages') or {}).get('setting') == 'shs11_language' for record in self.library.episodes)

    @library_answer
    def story_language_offered(self):
        """Whether Preferred Language reaches Creator episodes: one carrying other languages (its record answers to
        `story_language`, kept in library.json at import), and the HD bundle."""
        return getattr(self.library, 'hd_ipa', None) is not None and any(
            (record.get('languages') or {}).get('setting') == 'story_language' for record in self.library.episodes)

    @library_answer
    def smartphone_music_offered(self):
        """Whether the library has an episode the "Smartphone Music" switch changes (SMARTPHONE_MUSIC_PACKS: translated
        SHS '11 episodes)."""
        packs = getattr(GAMES.get(self.library.game_id), 'SMARTPHONE_MUSIC_PACKS', ()) if self.library else ()
        return any(record.get('pack_id') in packs for record in self.library.episodes) if packs else False

    @library_answer
    def dim_backdrops_offered(self):
        """Whether the library has an episode whose backdrops the "Dim Backdrops" switch darkens (the game profile's
        TRANSLATED_BACKDROP_DIM: Claire Hart's translations)."""
        packs = game_table(self.library.game_id, 'TRANSLATED_BACKDROP_DIM', {}) if self.library else {}
        return bool(packs) and bool(set(packs) & self.library.feature_packs())

    @library_answer
    def cast_couples_offered(self):
        """Whether the library has an episode whose cast couples the "Cast Couples" switch lets date (the game
        profile's TRANSLATED_CAST_COUPLES: High School Story's translations)."""
        packs = game_table(self.library.game_id, 'TRANSLATED_CAST_COUPLES', {}) if self.library else {}
        return bool(packs) and bool(set(packs) & self.library.feature_packs())

    @library_answer
    def date_salvage_offered(self):
        """Whether the library has an episode whose failed date nights the "Date Salvage" switch lets the player
        salvage (the game profile's TRANSLATED_DATE_SALVAGE: High School Story's translations)."""
        packs = game_table(self.library.game_id, 'TRANSLATED_DATE_SALVAGE', {}) if self.library else {}
        return bool(packs) and bool(set(packs) & self.library.feature_packs())

    @library_answer
    def ch_43_offered(self):
        """Whether the library has an episode whose 4:3 scenes the "4:3 Layout" switch shows whole (the game profile's
        BACKDROP_SLICES: Claire Hart's translations; CLAIRE_HART_43_PLAN.md)."""
        packs = wide_scene_packs(self.library.game_id) if self.library else set()
        return bool(packs) and bool(packs & self.library.feature_packs())

    @library_answer
    def ch_dialogue_offered(self):
        """Whether a translated game's add-on in the library carries its UI skin (the game profile's DIALOGUE_SKINS, with the
        add-ons' manifests)."""
        return len(self.ch_dialogue_choices()) > 1

    @library_answer
    def ch_dialogue_choices(self):
        """Story UI's choices here: Off, and each skin whose add-on the library holds with its art (Auto retired, owner
        2026-11-28: each game keeps its own value), the other game's library's after this game's (owner, 2026-12-09)."""
        from .addon_features import held_skins, story_ui_skins
        from .game_look import offered_looks
        if not self.library:
            return ['off']
        # (the other game's own look first after the divider, then its skins: Cause of Death, then Claire Hart's in SHS;
        # game_look.py, owner 2026-12-09)
        held, skins = held_skins(self.library), story_ui_skins(self.library.game_id)
        own = [key for key in held if len(skins.get(key, ())) <= 4]
        return ['off'] + own + offered_looks(self.library) + [key for key in held if key not in own]

    @library_answer
    def claire_powerups_offered(self):
        """Whether the library holds Claire Hart's rounds (chcrounds or ch2rounds), whose power-ups the Power-Ups setting
        rules."""
        return self.library is not None and any(a.get('addon') in ('chcrounds', 'ch2rounds')
                                                for a in getattr(self.library, 'addons', ()))

    @library_answer
    def claire_round_style_offered(self):
        """Whether the library holds both games' rounds (chcrounds and ch2rounds): Round Style plays either under the
        other's rules (plan S2: beside Power-Ups, only with both)."""
        held = {a.get('addon') for a in getattr(self.library, 'addons', ())} if self.library is not None else set()
        return {'chcrounds', 'ch2rounds'} <= held

    @library_answer
    def unlimited_hints_offered(self):
        """Whether the library has an episode whose add-on offers Unlimited Hints (manifest hint_setting: UNLIMITED_HINTS)."""
        if not self.library:
            return False
        from .content import game_table
        packs = frozenset(game_table(self.library.game_id, 'UNLIMITED_HINTS', {}) or {})
        return bool(packs) and any(record.get('pack_id') in packs for record in self.library.episodes)

    def apply_unlimited_hints(self):
        """Unlimited Hints reaches the library (a round opened next) and a paused episode (its round now)."""
        if self.library is not None:
            self.library.unlimited_hints = self.state.unlimited_hints
        if self.game:
            self.game.unlimited_hints = self.state.unlimited_hints

    def apply_claire_powerups(self):
        """The Power-Ups setting reaches the library (a round opened next) and a paused episode (its round now)."""
        if self.library is not None:
            self.library.claire_powerups = self.state.claire_powerups
        if self.game:
            self.game.claire_powerups = self.state.claire_powerups

    def apply_claire_round_style(self):
        """Round Style reaches the library and a paused episode: the next round opened plays by it (one being played
        keeps its own rules)."""
        if self.library is not None:
            self.library.claire_round_style = self.state.claire_round_style
        if self.game:
            self.game.claire_round_style = self.state.claire_round_style

    def apply_ch_dialogue(self):
        """Claire Hart Dialogue reaches the library (content.EpisodeResources.dialogue_skin) and a paused episode."""
        if self.library is not None:
            self.library.ch_dialogue = self.state.ch_dialogue
        if self.game:
            self.game.ch_dialogue = self.state.ch_dialogue

    @library_answer
    def sd_tints_offered(self):
        """Whether SD Background Tints concerns this library: SHS with the SD Portraits add-on imported (it carries the
        standard pictures the tints are fitted from)."""
        from .hd_twins import SD_ADDON
        return (self.library is not None and self.library.game_id == 'shs'
                and hasattr(self.library, 'addon') and self.library.addon(SD_ADDON) is not None)

    def apply_sd_tints(self):
        """SD Background Tints reaches the library (content.EpisodeResources._sd_tint) and a paused episode, which draws
        its background again."""
        if self.library is not None:
            self.library.sd_tints = self.state.sd_tints
        if self.game:
            self.game.set_sd_tints(self.state.sd_tints)

    @library_answer
    def sd_portraits_offered(self):
        """Whether SD Portraits concerns this library: SHS, with the shipped twin map's SD tables."""
        return self.library is not None and self.library.game_id == 'shs' and hasattr(self.twin_map(), 'SD_OF')

    def bonus_scenes_offered(self):
        """C4: whether the open game has a bonus scene its score opens (score_lines_data.GATES): no '07 or Surviving
        Hollywood row. Kept while the library and the game opened stay the same."""
        library = self.library
        if library is None:
            return False
        view = getattr(self, 'game_view', None)
        key = (id(library), len(library.episodes), view.get('key') if view else None)
        cached = getattr(self, '_bonus_offered', None)
        if cached is None or cached[0] != key:
            from .episode_split import table_name
            from .score_lines import listed
            from .score_lines_data import GATES
            wanted = self.episode_filter()
            cached = (key, any(listed(e, GATES, table_name(e)) and wanted(e) for e in library.episodes))
            self._bonus_offered = cached
        return cached[1]

    def apply_bonus_scenes(self):
        """C4: Extras' Bonus Scenes reaches a paused story at once (its next bonus test)."""
        if self.game:
            self.game.bonus_scenes = self.state.bonus_scenes

    def apply_show_trophies(self):
        """C4: Extras' Show Trophies reaches a paused story's chapter menus; the lists read it as they draw."""
        if self.game:
            self.game.show_trophies = self.state.show_trophies

    def apply_sd_portraits(self):
        """SD Portraits reaches the library (content.EpisodeResources._sd_original) and a paused episode, whose portraits
        are drawn again at once."""
        if self.library is not None:
            self.library.sd_portraits = self.state.sd_portraits
        if self.game:
            self.game.set_sd_portraits(self.state.sd_portraits)

    @library_answer
    def portrait_addon_offered(self):
        """Whether the library has the game's optional portrait addon (the profile's PORTRAIT_ADDON), so its switches
        change something."""
        addon = getattr(GAMES.get(self.library.game_id), 'PORTRAIT_ADDON', None) if self.library else None
        return addon is not None and self.library.addon(addon[0]) is not None

    @library_answer
    def ch_backdrops_offered(self):
        """The Backdrop choices this library has art for (desktop_cod_main.ch_backdrops_offered), [] for none."""
        if not self.library:
            return []
        from .desktop_cod_main import ch_backdrops_offered
        return ch_backdrops_offered(self.library)

    @library_answer
    def minigames_offered(self):
        """Whether the library has an episode the "Use Translated Mini-Games" switch changes (TRANSLATED_MINIGAMES)."""
        if not self.library:
            return False
        profile = GAMES.get(self.library.game_id)
        return any(has_translated_minigames(profile, record, self.library.episode_presentation(record))
                   for record in self.library.episodes)

    @library_answer
    def word_grid_skin_offered(self):
        """Whether the "Use Word Grid Skin" switch changes something: translated SHS '11 episodes (their minigames) and the
        HD bundle's word game art are both in the library."""
        return (self.smartphone_music_offered() and self.minigames_offered()
                and all(self.library.hd_raw_resource(i) is not None for i in (512, 569, 571, 583)))

    @library_answer
    def arena_skin_offered(self):
        """Whether the "X360 Arena Skin" switch changes something: translated New Rules episodes (their arena) and the X360
        addon's arena skin (desktop_nr_arena_x360; owner, 2026-10-31) are both in the library."""
        from .desktop_nr_arena_x360 import library_has_skin
        return self.hires_portraits_offered() and library_has_skin(self.library)

    def apply_hires_portraits(self):
        """The "Hi-Res Portraits" switch reaches the library; a paused episode loads its portraits afresh."""
        self.library.hires_portraits = self.state.hires_portraits
        if self.game:
            self.game.set_hires_portraits(self.state.hires_portraits)

    def apply_ms3_characters(self):
        """The "MS3 Characters" switch reaches the library; a paused episode loads its portraits afresh."""
        self.library.ms3_characters = self.state.ms3_characters
        if self.game:
            self.game.set_ms3_characters(self.state.ms3_characters)

    def apply_java_look(self):
        """The "Java '08 Look" switch reaches the library; a paused episode draws its pictures afresh."""
        self.library.java_look = self.state.java_look
        if self.game:
            self.game.set_java_look(self.state.java_look)

    def apply_brew_08_backgrounds(self):
        """The "'08 Backgrounds" switch reaches the library; a paused episode draws its pictures afresh."""
        self.library.brew_08_backgrounds = self.state.brew_08_backgrounds
        if self.game:
            self.game.set_brew_08_backgrounds(self.state.brew_08_backgrounds)

    def apply_hollywood_art(self):
        """The "Hollywood Art" switch reaches the library; a paused episode draws its pictures afresh."""
        self.library.hollywood_art = self.state.hollywood_art
        if self.game:
            self.game.set_hollywood_art(self.state.hollywood_art)

    def apply_dsi(self):
        """"DSi Backgrounds" and "DSi Pixels" reach the library and a paused episode."""
        self.library.dsi_backgrounds = self.state.dsi_backgrounds
        self.library.dsi_pixels = self.state.dsi_pixels
        self.library.dsi_language = self.state.dsi_language
        self.library.shs11_language = self.state.shs11_language
        self.library.story_language = self.state.story_language
        if self.game:
            self.game.set_dsi_backgrounds(self.state.dsi_backgrounds)
            self.game.set_dsi_pixels(self.state.dsi_pixels)
            self.game.set_preferred_language(self.state.preferred_language)

    apply_dsi_backgrounds = apply_dsi      # (the test channel's `set dsi_backgrounds`)

    def apply_smartphone_music(self):
        """The "Smartphone Music" switch reaches a paused episode."""
        if self.game:
            self.game.smartphone_music = self.state.smartphone_music

    @library_answer
    def grids_as_memory_offered(self):
        """Whether the "Use '11's Memory for Word Grid" switch can draw its game: in SHS, with the HD word game's art or SHS '11's addon."""
        from .desktop_shs11_memory import memory_spec
        if self.library.game_id != 'shs':
            return False
        if all(self.library.hd_raw_resource(i) is not None for i in (512, 569, 571, 583)):
            return True
        try:
            return memory_spec(SimpleNamespace(library=self.library)) is not None
        except (ContentError, OSError, ValueError):
            return False

    def apply_skip_ahead(self):
        """The Allow Skip Ahead switch reaches a paused episode."""
        if self.game:
            self.game.skip_ahead = self.state.skip_ahead

    def apply_story_corrections(self):
        """Story Corrections reaches a paused episode (from its next line; its flipped portraits at once) and the library: the
        episode first, which drops its portraits only where the library's own value changes with it (audit MNU-3)."""
        if self.game:
            self.game.story_corrections = getattr(self.state, 'story_corrections', True)
        if self.library is not None:
            self.library.story_corrections = getattr(self.state, 'story_corrections', True)

    @library_answer
    def restore_sd_scenes_offered(self):
        """Whether Restore SD Scenes concerns this library: SHS with the SD Portraits add-on at the revision that carries
        every scene (story_corrections.SD_SCENES_REVISION; owner, 2026-12-16)."""
        from .story_corrections import sd_scenes_ready
        return self.library is not None and self.library.game_id == 'shs' and sd_scenes_ready(self.library)

    def apply_restore_sd_scenes(self):
        """Restore SD Scenes reaches the library (content.EpisodeResources._sd_scene) and a paused episode, which draws
        its pictures again."""
        if self.library is not None:
            self.library.restore_sd_scenes = getattr(self.state, 'restore_sd_scenes', True)
        if self.game:
            self.game.restore_sd_scenes = getattr(self.state, 'restore_sd_scenes', True)

    def apply_show_read_lines(self):
        """G2: Show Read Lines reaches a paused episode."""
        if self.game:
            self.game.show_read_lines = self.state.show_read_lines

    def apply_show_picked_choices(self):
        """Show Picked Choices reaches a paused episode."""
        if self.game:
            self.game.show_picked_choices = self.state.show_picked_choices
            self.game.show_unseen_counts = self.state.show_unseen_counts

    def sync_motion(self):
        """General's Limited Animations (motion.py) as the app has it: the open library's state, else (the chooser, before
        any library) the app's shared preferences. Run once a frame, so every way the value changes (Options' switch in
        any host, Reset Settings, a restore or a sync, the test channel) reaches the drawing at once."""
        state = getattr(self, 'state', None)
        if state is not None:
            on = getattr(state, 'limited_animations', False)
        else:
            settings = getattr(self, 'settings', None)
            on = getattr(settings, 'preferences', {}).get('limited_animations', False) if settings is not None else False
        ui_motion.set_reduced(on is True)
        Application.sync_dark_mode(self)

    def sync_dark_mode(self):
        """Display's Dark Mode (dark_mode.py), followed the same way."""
        state, settings = getattr(self, 'state', None), getattr(self, 'settings', None)
        if state is not None:
            on = getattr(state, 'dark_mode', False)
        else:
            on = getattr(settings, 'preferences', {}).get('dark_mode', False) if settings is not None else False
        dark_mode.set_on(on is True)
        Application.sync_text_size(self)

    def sync_text_size(self):
        """Display's Text Size (text_size.py) and Menu Text Size (menu_text.py), followed the same way."""
        state, settings = getattr(self, 'state', None), getattr(self, 'settings', None)
        for key, sizes in (('text_size', text_size), ('menu_text_size', menu_text)):
            if state is not None:
                size = getattr(state, key, 'normal')
            else:
                size = getattr(settings, 'preferences', {}).get(key, 'normal') if settings is not None else 'normal'
            sizes.set_size(size if isinstance(size, str) else 'normal')

    def apply_limited_animations(self):
        """The Limited Animations switch reaches the drawing (and a paused episode) at once."""
        self.sync_motion()

    def apply_undo(self):
        """The Allow Undo switch reaches a paused episode."""
        if self.game:
            self.game.undo = self.state.undo

    def apply_grids_as_memory(self):
        """The "Use '11's Memory for Word Grid" switch reaches a paused episode: it's asked as each grid opens."""
        if self.game:
            self.game.grids_as_memory = self.state.grids_as_memory

    def apply_word_grid_skin(self):
        """The "Use Word Grid Skin" switch reaches a paused episode."""
        if self.game:
            self.game.word_grid_skin = self.state.word_grid_skin

    def apply_ch_portraits(self):
        """The CH "HD Portraits in CoD" switch reaches the library; a paused episode loads its portraits afresh."""
        self.library.ch_portraits = self.state.ch_portraits
        if self.game:
            self.game.set_ch_portraits(self.state.ch_portraits)

    def set_aspect_ratio(self, choice):
        """General's Aspect Ratio (frame_shape.CHOICES, or None for this device's default), kept in settings.json and
        given to the open game at once."""
        self.settings.set_aspect_ratio(choice)
        if self.game is not None:
            self.game.aspect_ratio = self.settings.aspect(self.fixed_window)
        self.shape_window()

    def shape_window(self):
        """A computer's window takes a picked shape (3:4, 2:3, 9:16) at its own height, so the frame fills it; Fit
        Screen leaves the window as it is and the frame follows it (frame_shape). A window wider than 3:4 (the side
        panels' 4:3, one turned landscape) or full screen is left too: the frame fits its height. A phone's window is
        its screen."""
        window = getattr(self, 'window', None)
        if getattr(self, 'fixed_window', False) or window is None or not hasattr(self, 'settings'):
            return
        ratio = frame_shape.RATIOS.get(self.settings.aspect(False))
        is_fullscreen = getattr(pygame.display, 'is_fullscreen', None)
        if ratio is None or (is_fullscreen is not None and is_fullscreen()):
            return
        width, height = window.get_size()
        wanted = max(1, round(height * ratio))
        if width > round(height * frame_shape.RATIOS['3:4']) + 1 or abs(width - wanted) <= 1:
            return
        self.window = pygame.display.set_mode((wanted, height), pygame.RESIZABLE)
        if getattr(self, 'game', None) is not None:
            self.game.window = self.window

    @staticmethod
    def is_fullscreen_key(event):
        """Alt+Enter (either Enter, either Alt) or F11: the desktop's borderless full screen on and off."""
        if event.type != pygame.KEYDOWN:
            return False
        if event.key == pygame.K_F11:
            return True
        return event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and bool(getattr(event, 'mod', 0) & pygame.KMOD_ALT)

    def toggle_fullscreen(self):
        """A computer's window to borderless full screen and back (owner, 2026-11-22): SDL's desktop full screen, which
        fills the display the window is on (not the main one) at that display's own resolution without changing it,
        and returns to the window's size and place. The frame fits the screen as it fits any window (Fit Screen's
        rules; a picked shape is letterboxed, shape_window leaving a full-screen window alone). Not on a phone, whose
        window is its screen, nor where the backend has no window to set (iOS). Returns whether it changed."""
        if getattr(self, 'fixed_window', False):
            return False
        window_type = getattr(pygame, 'Window', None)
        if window_type is None or pygame.display.get_surface() is None:
            return False
        try:
            import warnings
            with warnings.catch_warnings():
                # (pygame-ce 2.5 marks from_display_module deprecated in favour of a Window made without the display
                # module; this app's window is the display module's, and this is how to reach it.)
                warnings.simplefilter('ignore', DeprecationWarning)
                window = window_type.from_display_module()
            if pygame.display.is_fullscreen():
                window.set_windowed()
            else:
                window.set_fullscreen(desktop=True)
        except pygame.error as error:
            logging.warning('Full screen could not be changed: %s', error)
            return False
        self.window = pygame.display.get_surface()
        if getattr(self, 'game', None) is not None:
            self.game.window = self.window
        return True

    def next_aspect_ratio(self):
        """The shape after the current one, for a button that steps through them."""
        current = self.settings.aspect(self.fixed_window)
        return ASPECT_RATIOS[(ASPECT_RATIOS.index(current) + 1) % len(ASPECT_RATIOS)]

    def set_update_check(self, enabled):
        """The launch update check on or off (settings.json), from the SD Options or the HD General page."""
        self.settings.set_update_check(enabled)
        if not enabled:
            self.updates.cancel()
            self.dismiss_update()
        elif self.check_updates:
            self.updates.start()

    # What a frame's events may still press or type on a screen they weren't meant for. The rest are always delivered: a key or
    # button let go, the window's own (closed, no longer in front).
    PRESSES = frozenset(('KEYDOWN', 'TEXTINPUT', 'TEXTEDITING', 'MOUSEBUTTONDOWN', 'MOUSEMOTION', 'MOUSEWHEEL', 'FINGERDOWN',
                         'FINGERMOTION'))

    def deliver(self, events, handle, token, *, quiet=frozenset()):
        """One frame's events to `handle` (the computers' loop and Android's); False to stop running. One input a frame: once
        one has changed the screen since `token` (input_token), a queued click or key is not passed on to the new one.
        `quiet`: the types that never count as that input, and always arrive."""
        presses = {getattr(pygame, name, None) for name in self.PRESSES} - quiet
        closed = False
        for event in events:
            if closed and event.type in presses:
                continue
            if not self.guarded('events', handle, event, default=True) or self.quit_requested:
                return False
            if event.type not in quiet and (self.input_token() != token or (
                    self.screen == 'game' and getattr(self, 'report', None) is None     # (its page: the story under it stands still)
                    and self.game.screen_token != self.game._screen_token())):
                closed = True
        return True

    def input_token(self):
        return self.screen, self.message, self.update_prompt, self.report is None

    @property
    def game_title(self):
        return GAMES[self.selected_game].TITLE if self.selected_game else APP_NAME

    @property
    def pressed(self):
        return self.press.pressed

    def cancel_pointer(self):
        self.press.cancel()
        if self.game:
            self.game.cancel_pointer()

    @property
    def paused_menu(self):
        return bool(self.game and self.game.menu_open and 'game' in self.history)

    @property
    def saves_on_leaving(self):
        """Whether a phone's host saves the story as the app is left: not one left for the main menu (saved then) while
        a Restore, a Sync or another job may be replacing its saves (audit SAVE-10)."""
        return self.game is not None and (self.screen == 'game' or self.paused_menu
                                          or not self.busy and self.sync is None)

    def choose_game(self, key, *, played=True):
        """Open a game: SHS or CoD (`shs`, `cod`), or an add-on game its library holds (`shs/nr`: game_chooser.py),
        its library opened as that game (set_game_view)."""
        from .game_chooser import split
        parts = split(key)
        if parts is None or parts[0] not in GAMES:
            raise ContentError(f'Unknown game: {key}')
        key, view = parts
        self.release_library()
        self.game_view = None                           # (the last game's view goes with its library)
        self.selected_game, self.directory = key, self.library_path(key)
        self.renderer = MenuRenderer()
        self.screen, self.history, self.message = 'setup', [], ''
        pygame.display.set_caption(self.game_title)
        try:
            if has_library(self.directory):
                self.open_library(self.directory)
                if view is not None:
                    self.set_game_view(view)
                self.use_game_preferences()
                if played:
                    self.mark_played()
        except FileInUse:
            self.show_game_chooser()                    # (the setup page would ask for the game's files)
            raise
        finally:
            if self.library is None:
                set_window_icon()

    def use_game_preferences(self):
        """The menu state takes the open game's own values of the per-game settings (menu.PER_GAME_PREFERENCES; owner,
        2026-11-28), and the library its Story UI."""
        from .game_chooser import own_backdrop, own_skin
        if self.state is None or not hasattr(self.state, 'use_game') or self.selected_game not in GAMES:
            return
        skin = backdrop = None
        if self.game_view is not None:
            skin = own_skin(self.library.game_id, self.game_view['packs'])
            backdrop = own_backdrop(self.library.game_id, self.game_view['sub'])
        self.state.use_game(self.chooser_key, skin, backdrop, self.own_title_tune())
        self.apply_ch_dialogue()

    def addon_rows(self):
        """The add-on rows the main menu's Options may show for the game open (game_chooser.addon_rows)."""
        from .game_chooser import addon_rows
        game = getattr(self.library, 'game_id', None)
        creator = self.game_view is None and self.library is not None and self.creator_minigames()
        return addon_rows(game, self.game_view['sub'] if self.game_view is not None else None, creator)

    @library_answer
    def creator_minigames(self):
        """Whether the game's own episodes (not its add-on games') hold a Creator story's translated minigames: kept per
        library (Options asks every frame; g54, 2026-12-10: 9.7 ms a frame, a check of every episode)."""
        from .game_chooser import is_addon_episode, addon_packs
        from .games import has_translated_minigames
        game = getattr(self.library, 'game_id', None)
        packs = addon_packs(game)
        return any(has_translated_minigames(GAMES[game], record, self.library.episode_presentation(record))
                   for record in self.library.episodes if not is_addon_episode(record, packs))

    def mark_played(self):
        """Opening a game counts as playing it (owner, 2026-11-28): Start In's Last Played reopens it as it was opened,
        and it comes first in the chooser's order (settings.AppSettings.played)."""
        settings = getattr(self, 'settings', None)
        if settings is not None and self.library is not None and self.selected_game in GAMES:
            self._attempt(lambda: settings.set_last_game(self.chooser_key))

    # shshd-runtime (owner, 2026-11-28; reference/C2_DECISIONS.md P3): the add-on game the library is open as, from the
    # chooser or Start In (game_chooser.library_games' entry), or None for the whole library. Its main menu wears its
    # Title Screen Look and Music, and the episode lists hold its episodes alone; Options and Data Management stay whole.
    game_view = None
    _chooser_games = None               # base game -> (its library.json's stamp, game_chooser.library_games)

    def set_game_view(self, sub):
        """Open the library as its add-on game `sub` (`nr`), or as itself when None or the game isn't there any more."""
        from .game_chooser import library_games
        self.game_view = (next((game for game in library_games(self.library) if game['sub'] == sub), None)
                          if sub is not None and self.library is not None else None)
        self.picker = None                              # (the lists are built again, for the game)
        self._title_look = (None, None)                 # (and the main menu's look follows it)
        if self.shell is not None and getattr(self.shell, 'main', None) is not None:
            self.shell.main.show_airing = self.airing_shown()
            self.shell.main.airing_label = self.airing_name()
            self.shell.main.show_lists = self.single_episode() is None
        if self.library is not None:
            # (open_library looked for missing previews among the base game's own episodes, before this view: an add-on
            # game's were never drawn when the base game had all of its own; smoke test 2026-12-02, Claire Hart's tiles)
            self.prepare_previews()

    @property
    def chooser_key(self):
        """The game as it was opened: `shs`, `cod`, or an add-on game's `shs/nr`."""
        return self.game_view['key'] if self.game_view is not None else self.selected_game

    def chooser_games(self, base):
        """game_chooser.library_games of `base`'s library (SHS's or CoD's), [] before it is imported: read from the
        library open now when it is that game's (a second copy would take its add-ons' manifests from it), else from a
        copy opened for it; kept until its library.json changes."""
        from .game_chooser import library_games
        path = self.library_path(base) / 'library.json'
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            return []
        if self._chooser_games is None:
            self._chooser_games = {}
        cached = self._chooser_games.get(base)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        games = []
        try:
            if self.library is not None and getattr(self.library, 'game_id', None) == base:
                games = library_games(self.library, pictures=True)
            else:
                with ContentLibrary(path.parent) as library:
                    games = library_games(library, pictures=True)
        except Exception as error:                      # an unreadable library still lists its base game
            logging.warning('Could not read the add-on games of %s: %s', base, error)
        self._chooser_games[base] = (stamp, games)
        return games

    def start_in_names(self):
        """General's Start In: {choice: name}, Last Played, Choose a Game, SHS, CoD, then each add-on game the libraries
        hold (owner, 2026-11-28); a chosen game no longer there keeps its key's name, so the row still says it."""
        from .desktop_pause_hd import START_IN_NAMES
        names = dict(START_IN_NAMES)
        for base in GAMES:
            for game in self.chooser_games(base):
                names[game['key']] = game['short']
        names.setdefault(self.settings.start_in, self.settings.start_in)
        return names

    def episode_game(self, record):
        """The chooser key of the add-on game an episode belongs to (by its pack), or None."""
        pack = (record or {}).get('pack_id')
        if self.selected_game not in GAMES:
            return None
        return next((game['key'] for game in self.chooser_games(self.selected_game) if pack in game['packs']), None)

    def stop_previews(self):
        """A previews job still drawing is told to stop after the episode it is on, and waited for: its library is about
        to close (episode_thumbnails.STOP). Its result needs nothing (the rest are drawn the next time the library
        opens), so it is let go here rather than in tick."""
        job = self.job
        if job is None or self.job_kind != 'previews' or job.done():
            return
        episode_thumbnails.STOP.set()
        try:
            job.result()
        except Exception as error:                  # (a render's own error is ensure's to log; this is anything else)
            logging.warning('previews job: %s', error)
        finally:
            episode_thumbnails.STOP.clear()
        self.job = self.job_kind = None
        self.progress_text = ''

    def release_library(self, *, checkpoint=True):
        # Do not discard a live session if its checkpoint cannot be written.
        self.stop_previews()                        # (the job draws from the library closed below)
        if checkpoint and self.game:
            self.state.checkpoint(self.game.session)
        if self.audio:
            self.menu_music.stop()
            self.menu_music_token = None
            self.menu_music_loaded = self.menu_music_paused = False
            pygame.mixer.music.stop()
            pygame.mixer.stop()
        if self.library:
            self.library.close()
            episode_thumbnails.release_game_caches()        # the game's menus and art go with its library
        self.library = self.state = self.game = None
        self.saved = set()
        self.finished = set()
        self.trophies = set()
        self.favorites = set()
        self.selected = None
        self.ui_sounds = None

    def switch_games(self):
        """The main menu's Switch Game: back to the game chooser (owner, 2026-11-28; C2_DECISIONS.md P5), where SHS, CoD
        and their add-on games are; the HD menu fades to black first."""
        if self.shell is not None and self.screen == 'main':
            if not self.shell.fading:
                self.shell.leave(lambda: self.show_game_chooser(fade_in=True))   # (and the chooser fades in from black)
            return
        self.show_game_chooser()

    def reopen_game(self):
        """Close this game's library and open it again, as Switch Game does (a story in progress is saved first): what
        Add Content's fonts need to be used (owner, 2026-11-21; every platform, so no process restart)."""
        key = self.selected_game
        if key is None:
            return
        if self.shell is not None and self.screen == 'main':
            if not self.shell.fading:
                self.shell.leave(lambda: self._switch_to(key))
            return
        self._switch_to(key)

    def _switch_to(self, other):
        self.choose_game(other)
        if self.shell is not None and self.screen == 'main':
            self.shell.arrive()         # a switch is not a launch: no loading screen or sound question

    def linked_game(self, link, source=None):
        """Cross-game links (ROADMAP 3.67; owner, 2026-12-09): what a story's or Faceplace's store `link` (from episode
        `source`, its file name) opens here -- dict(key, title, episode, episode_title), the episode None for the game's
        main menu -- or None to keep the store page: a game this runtime doesn't play, one not set up here (its library,
        or an add-on game's add-on, missing), or the game already open with no episode to start."""
        from .game_chooser import split
        from .game_links import target
        found = target(link, source)
        parts = split(found[0]) if found is not None else None
        if parts is None or parts[0] not in GAMES:
            return None
        (key, names), (base, sub) = found, parts
        try:
            data = json.loads((self.library_path(base) / 'library.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        title = GAMES[base].TITLE
        if sub is not None:
            game = next((game for game in self.chooser_games(base) if game.get('sub') == sub), None)
            if game is None:
                return None
            title = game['title']
        episodes = {record.get('name'): record for record in data.get('episodes') or () if isinstance(record, dict)}
        record = next((episodes[name] for name in names if name in episodes), None)
        if record is None and key == self.chooser_key:
            return None
        state = getattr(self, 'state', None)
        shown = None if record is None else state.title(record) if state is not None else record['titles'][0]
        return dict(key=key, title=title, episode=record and record.get('name'), episode_title=shown)

    def open_linked_game(self, found):
        """A cross-game link's Open (linked_game): the story is saved, as Main Menu does, then the other game opens as
        Switch Game opens it, and its plugged episode (if any) starts as the picker starts one."""
        if self.game is not None and self.game.active:
            self.return_to_menu()
        if self.shell is not None and self.screen == 'main':
            if not self.shell.fading:
                self.shell.leave(lambda: self._attempt(lambda: self._open_linked(found)))
            return
        self._attempt(lambda: self._open_linked(found))

    def _open_linked(self, found):
        if self.chooser_key != found['key']:
            self.choose_game(found['key'])
        name = found.get('episode')
        record = next((record for record in getattr(self.library, 'episodes', None) or () if name
                       and record.get('name') == name), None)
        if record is None:
            if self.shell is not None and self.screen == 'main':
                self.shell.arrive()
            return
        self.selected = self.state.selected = record['id']
        self.state.arriving = record['id']          # (its opening hand-off passes: Session.link_arrival)
        self.enter_episode(resume=True)

    def open_from_all_episodes(self, game, record_id):
        """A tap on the chooser's All Episodes list (ROADMAP 3.68; owner, 2026-12-09: as the game's own picker): the
        game opens (`game`, a chooser key), then an episode with no save starts, and a saved one opens its game's list on
        its New Game / Continue popup."""
        try:
            self.choose_game(game)
        except (ContentError, OSError) as error:
            self.show_game_chooser()
            self.message = str(error)
            return
        if self.library is None or not any(record['id'] == record_id for record in self.library.episodes):
            return
        self.selected = self.state.selected = record_id
        self.refresh_saves()
        if record_id in self.saved and self.app_screens is not None:
            self.open_picker(restore=False, style='list')
            if self.picker is not None and record_id in self.picker.model.by_id:
                self.picker_command(('tile', record_id))
            return
        self.enter_episode(resume=False)

    def minigame_rows(self):
        """The Mini-Games page's rows (arcade.listing), from SHS's library: its add-ons hold every game's art. [] before
        it's set up."""
        from .arcade import listing
        directory = self.library_path('shs')
        if not (directory / 'library.json').is_file():
            return []
        try:
            with ContentLibrary(directory) as library:
                return listing(library)
        except (*ERRORS, ValueError) as error:
            self.message = str(error)
            return []

    def replay_rows(self):
        """Episode Rounds: the stories' mini-games (episode_rounds.round_rows), SHS's then CoD's."""
        from .episode_rounds import round_rows
        rows = []
        for game in GAMES:
            directory = self.library_path(game)
            if not (directory / 'library.json').is_file():
                continue
            try:
                with ContentLibrary(directory) as library:
                    rows += round_rows(library, game, MenuState(library, shared=self.settings).title_language)
            except (*ERRORS, ValueError) as error:
                self.message = str(error)
        return rows

    def rounds_card(self, library, state, game, record, under, card):
        """An info card's Mini-Games (desktop_rounds_card.RoundsCard): `record`'s rounds, over `under`, the info card."""
        from .desktop_rounds_card import RoundsCard
        from .episode_rounds import episode_page
        title, rows = episode_page(library, game, record, state.names_for(record))
        return RoundsCard(card, title, under.title, rows, under)

    def open_episode_rounds(self, record_id):
        """The open list's info card's Mini-Games: the episode's rounds on a card over the list, in the game (owner,
        2026-12-30: it left for the chooser's page, and Back then opened the game from its EA logo again)."""
        picker = self.picker
        record = picker.model.by_id[record_id]
        under = picker.alert if getattr(picker.alert, 'rounds', None) else picker.model.info(record)
        self.rounds_open = record_id
        picker.alert = self.rounds_card(self.library, self.state, self.library.game_id, record, under, self.shell.pause)

    rounds_open = None              # the episode whose rounds that card has (its library id)
    # The list the round being played was picked from: dict(key: the chooser key of its game, or None for All Episodes; game: the
    # episode's; record: its id; restore: whether the list has the Restore button), or None for the Mini-Games page
    rounds_from = None

    def leave_round(self, message=''):
        """A mini-game left, or one that couldn't start: back on the Mini-Games page, or the card it was picked from."""
        origin, self.rounds_from = self.rounds_from, None
        if origin is None:
            self.show_minigames(message)
            return
        if origin['key'] is None:
            self.show_game_chooser()
            self.app_screens.open_all_episodes()
            choice = self.app_screens.choice
            if choice is not None and origin['record'] in choice.model.by_id:
                choice.picker.enter(origin['record'])
                self._attempt(lambda: self.app_screens.open_rounds(origin['record']))
        else:
            self.history = []
            self.show('main', remember=False)
            self.shell.main.away()
            self.refresh_saves()
            picker = self.ensure_picker(self.picker_style)
            picker.show_restore = origin['restore']
            if origin['record'] in picker.model.by_id:
                old = picker.alert                      # (the card it was picked from, unless the list was built again)
                if getattr(old, 'list', None) is None:
                    picker.enter(origin['record'])
                self._attempt(lambda: self.open_episode_rounds(origin['record']))
                picker.show_whole(old)
            self.show('picker')
            self.picker_zoom = 0
            self.picker_back_ms, self.picker_back_layer, self.picker_under_window = PAUSE_OPEN_MS, None, False
            self.play_menu_music()
            pygame.display.set_caption(self.game_title)
        self.message = message or self.message

    def round_names(self, game, record_id):
        """{place: name} of an episode's rounds in the table (rounds.names), with the player's names; {} where it can't be read."""
        from .rounds import names
        try:
            with ContentLibrary(self.library_path(game)) as library:
                record = next(record for record in library.episodes if record['id'] == record_id)
                state = MenuState(library, shared=self.settings)
                return names(library, record, state.names_for(record))
        except (StopIteration, *ERRORS, ValueError) as error:
            logging.warning('the rounds of %s: %s', record_id, error)
            return {}

    def reset_minigames(self):
        """The page's Reset Scores: Endless' bests and runs left partway forgotten (arcade.ArcadeStore), or Episode Rounds'
        bests, by the list it's on."""
        from .arcade import ArcadeStore
        from .replays import FOLDER, ReplayStore
        if self.app_screens.minigame_view == (self.app_screens.ENDLESS,):
            ArcadeStore(self.library_path('shs')).reset()
        else:
            for game in GAMES:
                if (self.library_path(game) / FOLDER).is_dir():
                    ReplayStore(self.library_path(game)).reset_bests()
        self.app_screens.read_minigames(self)

    def start_minigame(self, key, *, fresh=False):
        """An Endless mini-game from the Mini-Games page (arcade.py), its run left partway or a `fresh` one. SHS's library
        opens for it, without counting as SHS played; leaving comes back to the page (return_to_menu)."""
        self._start_arcade('shs', key, resume=not fresh)

    last_random = None              # the round Random picked last: (game, key)

    def start_random_round(self, kind):
        """A kind's Random: any round of any episode, whose title its score's page gives."""
        from .episode_rounds import random_round
        rows = [row for row in self.app_screens.rounds_read() if row['kind'] == kind]
        if rows and not self.busy:
            row = random_round(rows, self.last_random)
            self.last_random = row['game'], row['key']
            self.start_replay(row['game'], row['key'], row['episode'])

    def start_replay(self, game, key, title='', origin=None):
        """A story's mini-game (replays.py), from `game`'s library: at once where its save is kept, else once the app has
        played the story up to it, unseen, off the UI thread under a card with a Cancel button. `title`: its episode's, for the
        score's page (a random one). `origin`: the list whose card it was picked from (rounds_from)."""
        if self.busy:
            return
        directory, stop = self.library_path(game), threading.Event()

        def work(_library):
            with ContentLibrary(directory) as library:
                if not replays.waits(library, key):
                    return None

                def going(screens, of):
                    self.report_progress(f'Playing up to it: {min(99, 100 * screens // max(1, of))}%')
                    return stop.is_set()
                try:
                    return replays.reach(library, key, going)
                except LostWay:
                    if stop.is_set():
                        return False                        # (cancelled)
                    raise ContentError("This mini-game's place in its episode wasn't found. You can still play it in the story.")

        def done(state):
            if state is not False:
                self._start_arcade(game, ('replay', key, state, title), origin)
        self.start_data_job('Opening the Mini-Game', work, done)
        self.round_stop, self.progress_text = stop, 'Playing up to it...'
        self.round_shown = time.monotonic() + .4                # (most open in a moment: no card flashes by)

    def _start_arcade(self, game, arcade, origin=None, **options):
        self.rounds_from = origin
        if origin is None or origin['key'] is None:     # (else its game is open: its list's card has it)
            choice = getattr(self.app_screens, 'choice', None)
            if origin is not None and choice is not None:
                self.app_screens.choice = None
                choice.close()
            try:
                self.choose_game(game if origin is None else origin['game'], played=False)
            except (ContentError, OSError) as error:
                self.leave_round(str(error))
                return
            if self.library is None:
                self.leave_round(self.message)
                return
        self.enter_episode(arcade=arcade, **options)

    def show_minigames(self, message=''):
        """The chooser's Mini-Games page, from a game: Back leads to the chooser."""
        self.show_game_chooser()
        if self.app_screens is not None:
            self.app_screens.last = None                # (the page anew: its bests read again, and no slide)
        self.show('minigames')
        self.message = message

    def other_game_title(self):
        """The HD main menu's fourth button: More Games, as the smartphone game's "More EA Games" button reads, which
        leads to the game chooser (owner, 2026-11-28)."""
        return 'More Games'

    chooser_fade = None             # when the chooser's fade in from black began (time.monotonic), after More Games

    def show_game_chooser(self, *, fade_in=False):
        self.release_library()
        self.selected_game = None
        self.game_view = None
        self.chooser_fade = __import__('time').monotonic() if fade_in else None
        self.renderer = MenuRenderer()
        self.screen, self.history, self.message = 'games', [], ''
        self.focus = None
        self.cancel_pointer()
        self.transition_from = None
        self.transition_age = 200
        pygame.key.stop_text_input()
        pygame.display.set_caption(APP_NAME)
        set_window_icon()

    @property
    def busy(self):
        return self.job is not None

    # An episode picker opened from the HD main menu zooms in over it (`setAppMode` -> `animateView(20)`, 0.4 s, as
    # the menus do: docs/MAIN_MENU.md, "Menu entrances") while the menu's buttons slide out; ms into that, or done.
    picker_zoom = PAUSE_OPEN_MS
    picker_under_window = False     # "Delete Saved Game?" is open over the picker (render_picker)
    # Its "No": ms into the window sliding back out to the right while the picker slides in from the left, or done;
    # and the window's picture for that slide.
    picker_back_ms = PAUSE_OPEN_MS
    picker_back_layer = None

    def picker_over_menu(self):
        """Whether the picker is drawn over the live HD main menu: while it zooms in and until the menu's buttons have
        slid out. Only the picker's own layer (its dim, tiles and buttons) zooms; the menu shows through it."""
        if self.shell is None or self.screen != 'picker':
            return False
        main = getattr(self.shell, 'main', None)
        leaving = main is not None and main.leaving is not None and not main.left
        return self.picker_zoom < PAUSE_OPEN_MS or leaving

    @property
    def ready(self):
        if self.shell is not None and self.screen == 'main':
            return not self.busy
        if self.screen == 'picker' and min(self.picker_zoom, self.picker_back_ms) < PAUSE_OPEN_MS:
            return False
        return (not self.busy
                and (self.transition_from is None or self.transition_age >= self.transition_duration)
                and (self.screen != 'main' or self.menu_age >= (3000 if self.intro else 500)))

    def main_rows_leaving(self):
        """Whether the classic main menu's rows are still sliding out, when a tap waits. Never with a message up: `tick`
        stops the clocks under one, so its OK did nothing for good (2026-12-31: content added from that menu, no HD app)."""
        return bool(self.main_exit_ms is not None and self.transition_source == 'main'
                    and self.transition_age < self.transition_duration and not getattr(self, 'message', ''))

    @property
    def transition_duration(self):
        if getattr(self.library, 'kind', 'apk') == 'ipa':
            return 400
        if self.library and self.transition_source == 'main':
            return 300 if self.screen == 'options' else 400
        if self.library and self.screen == 'main':
            return 400
        return 200

    def open_library(self, directory, *, remember=False):
        library = ContentLibrary(directory, remember_checks=True)
        try:
            if self.selected_game and library.game_id != self.selected_game:
                raise ContentError(f'This library belongs to {library.game_title}. '
                                   f'Select {library.game_title} in the game chooser to open it.')
            library.ensure_builtin_episodes()
            library.neighbours = self.neighbour_addons(library.game_id)
            process_key = (library.game_id, library.kind)
            state = MenuState(library, process=self.processes.get(process_key), shared=self.settings)
            state.cutscenes = True                  # this player draws them (desktop_cutscene)
            renderer = MenuRenderer(library)
            if self.game:
                self.state.checkpoint(self.game.session)
            if remember and self.remember_location:
                remember_library(directory, library.game_id)
        except Exception:
            library.close()
            raise
        self.release_library(checkpoint=False)
        self.directory, self.library = Path(directory), library
        self.selected_game = library.game_id
        set_window_icon(library)
        self.state, self.renderer, self.game = state, renderer, None
        self.sync_controller()
        self.processes[process_key] = state.process
        if 'SHS_HD_ART' not in os.environ:
            library.hd_art_mode = state.hd_art          # the player's choice (player.json), unless the environment sets it
        library.hires_portraits = state.hires_portraits
        library.ms3_characters = state.ms3_characters
        library.ch_dialogue = getattr(state, 'ch_dialogue', 'auto')
        library.sd_portraits = getattr(state, 'sd_portraits', 'off')
        library.sd_tints = getattr(state, 'sd_tints', False)
        library.restore_sd_scenes = getattr(state, 'restore_sd_scenes', True)
        library.story_corrections = getattr(state, 'story_corrections', True)    # (its flipped portraits)
        library.claire_powerups = getattr(state, 'claire_powerups', 'once')
        library.unlimited_hints = getattr(state, 'unlimited_hints', False)
        library.claire_round_style = getattr(state, 'claire_round_style', 'own')
        library.java_look = state.java_look
        library.brew_08_backgrounds = state.brew_08_backgrounds
        library.hollywood_art = state.hollywood_art
        library.dsi_backgrounds, library.dsi_pixels = state.dsi_backgrounds, state.dsi_pixels
        library.dsi_language = state.dsi_language
        library.shs11_language = state.shs11_language
        library.story_language = state.story_language
        library.ch_portraits = state.ch_portraits
        self.expanded_groups = {'saved'}
        self.episode_scroll = 0
        self.picker, self.shot_cache = None, {}
        # CoD's front end is SHS HD's shell on CoD's own menus (application_cod.py); SHS's needs its HD bundle.
        from .application_cod import CodShell
        self.shell = (CodShell(self) if CodShell.available(library) else HdShell(self) if HdShell.available(library)
                      else None)
        self.ui_sounds = None
        self.screen, self.history, self.selected = 'main', [], state.selected
        self.menu_age, self.intro = 0, True
        # Split Packs (owner, 2026-12-05): offered once as a library set up before it opens (offer_split)
        self.split_offer_pending = (self.splits_packs(library.game_id) and self.shell is not None
                                    and not state.split_offered)
        # ...and split episodes made before their game shared their art are made again with it shared (share_split_art)
        from .split_art import table as split_art_table
        self.art_share_pending = split_art_table(library.game_id) is not None
        self.main_exit_ms = None
        self.message = ' '.join(filter(None, (library.repaired, state.warning))) or state.warning
        pygame.display.set_caption(self.game_title)
        self.refresh_saves()
        if self.shell is not None:
            self.shell.set_switch_title(self.other_game_title())
            self.shell.begin()
            self.shell.main.show_airing = True
            self.shell.main.airing_label = None
            self.shell.main.show_lists = True
        self.prepare_previews()

    def library_targets(self, start=None):
        """Where each game's new library goes: `start`'s at this app's own directory, the others' at their own."""
        return {key: self.directory if key == start else self.library_path(key) for key in GAMES}

    def start_bulk(self, archive, start=None):
        """Import every game a bulk .zip/.rar holds (staged_import.import_bulk), on the worker."""
        self.job_kind = 'bulk'
        self.job = self.executor.submit(import_bulk, Path(archive), self.library_targets(start), self.report_progress)
        self.focus = None
        self.cancel_pointer()
        pygame.key.stop_text_input()

    def show_bulk(self):
        """The Bulk Import page (first boot, or the game chooser's Bulk Import): no game is open there."""
        if self.library is not None:
            self.release_library()
        self.selected_game = None
        self.import_target = None                       # (a phone's picker left unanswered: this is a bulk import)
        self.renderer = MenuRenderer()
        pygame.display.set_caption(APP_NAME)
        set_window_icon()
        self.show('bulk')

    def _open_staged(self, result):
        """A staged import's libraries (staged_import.import_staged): each remembered, the starting game's opened
        (else the other's), and any game that failed reported."""
        imported, errors = result
        if self.remember_location:
            for game, path in imported.items():
                remember_library(path, game)
        if not imported:
            raise errors[0]
        game = self.selected_game if self.selected_game in imported else next(iter(imported))
        self.selected_game, self.directory = game, imported[game]
        self.open_library(self.directory)
        if errors:
            self.message = ' '.join(str(error) for error in errors)

    saves_waiting = frozenset()     # episodes whose saved game another program holds under the copy they replaced (moves.finish)

    def finish_moves(self):
        """What an import, an update or Split Packs cut short left undone in the open library (moves.py), with no job at work
        in it. Whether anything still waits."""
        library, state = getattr(self, 'library', None), getattr(self, 'state', None)
        if isinstance(library, ContentLibrary) and isinstance(state, MenuState) and not getattr(self, 'busy', False):
            try:
                self.saves_waiting = moves.finish(library, state)
            except ERRORS as error:
                logging.warning('Unfinished moves: %s', error)
        return bool(getattr(self, 'saves_waiting', ()))

    def refresh_saves(self, only=None):
        """Which episodes have a save to resume. With `only` (an episode id), just that one is looked at again, the
        others kept as they were: an autosave changes its own episode's save alone. A whole library's check is two file
        lookups per episode on the app's thread; while a Choice hints preview runs on its worker, every lookup waits for
        the interpreter lock back (the g54, 2026-11-28: 2.5-3.1 s frozen frames at the 60 s autosave)."""
        if only is None:
            Application.finish_moves(self)
        state, known = self.state, len(self.state.finished)
        if only is not None and isinstance(getattr(self, 'saved', None), set):
            saved = set(self.saved)
            saved.discard(only)
            if state.resume_path(only):
                saved.add(only)
            self.saved = saved
        else:
            # One listing of the saves folder, then a closer look only at the episodes with a save file in it: two file
            # lookups for every episode each time a list opened were its first frame's 160-255 ms on the g54
            # (2026-11-30). State.resume_path still decides for those (a save left at a story's end, its size).
            ids = [e['id'] for e in self.library.episodes]
            try:
                present = {entry.name for entry in os.scandir(state.library.directory / 'saves')}
            except FileNotFoundError:
                present = set()                 # (nothing played yet: no folder)
            except (OSError, AttributeError):
                present = None
            if present is not None:
                ids = [i for i in ids if i + '.shs-auto.json' in present or i + '.shs-save.json' in present]
            self.saved = {i for i in ids if state.resume_path(i)}
        if self.game and not self.game.session.episode_ended and not plays_arcade(self.game):
            self.saved.add(self.game.session.resources.record['id'])
        if len(state.finished) != known:
            self._attempt(state.persist)        # (a save left at a story's end, found: State.resume_path)
        state.remember_ended()                  # (what the saves were found to be, for the next launch: roadmap 3.16)
        self.finished = self.finished_ids()
        self.trophies = Application.trophy_ids(self)
        self.favorites = Application.favorite_ids(self)

    def finished_ids(self, library=None, state=None):
        """The library's episodes played to their end once (State.finished), a newer copy by the copies it replaced
        (`carries`, `follows`: content.progress_ids): the lists show their play icon green (owner, 2026-11-19)."""
        library, state = library or self.library, state or self.state
        done = state.finished
        return progress_answer(self, 'finished', library, done, lambda: {
            e['id'] for e in library.episodes if e['id'] in done or done.intersection(progress_ids(e))})

    def trophy_ids(self, library=None, state=None):
        """C4: the library's episodes whose best-score trophy was earned (State.trophies), a newer copy by the copies it
        replaced (`carries`), as finished_ids."""
        library, state = library or self.library, state or self.state
        done = getattr(state, 'trophies', set())
        return progress_answer(self, 'trophies', library, done, lambda: {
            e['id'] for e in library.episodes if e['id'] in done or done.intersection(progress_ids(e))})

    def favorite_ids(self, library=None, state=None):
        """The library's starred episodes (State.favorites; ROADMAP 3.84), a newer copy by the last tap on it or a copy
        it replaced (`carries`, `follows`), as finished_ids."""
        library, state = library or self.library, state or self.state
        taps = getattr(state, 'favorites', None) or {}

        def starred():
            out = set()
            for record in library.episodes:
                found = [taps[key] for key in (record['id'], *progress_ids(record)) if key in taps]
                if found and max(found, key=abs) > 0:
                    out.add(record['id'])
            return out
        return progress_answer(self, 'favorites', library, taps, starred)

    @staticmethod
    def star(state, record_id, on):
        """An episode's star put on or taken off now, in a library's menu state."""
        import time
        # (after any tap it holds, even one from a device whose clock is ahead)
        when = max(time.time(), max((abs(tap) for tap in state.favorites.values()), default=0) + .001)
        state.favorites[record_id] = when if on else -when

    def trophy_eligible(self, library=None):
        """C4: the library's episodes that can earn a best-score trophy (score_lines_data.TROPHY, by file name), for Show
        All's greyed trophies; kept while the library's episodes stay the same."""
        library = library or self.library
        if library is None:
            return frozenset()
        key = (id(library), len(library.episodes))
        cached = getattr(self, '_trophy_eligible', None)
        if cached is None or cached[0] != key:
            from .score_lines import case_trophy_eligible
            from .score_lines_data import TROPHY
            addons = [a.get('addon') for a in getattr(library, 'addons', None) or ()]
            from .score_lines import listed, split_trophy_eligible
            cached = (key, frozenset(e['id'] for e in library.episodes
                                     if listed(e, TROPHY) or split_trophy_eligible(e)
                                     or case_trophy_eligible(e, addons)))   # (I1: cases)
            self._trophy_eligible = cached
        return cached[1]

    def trophy_summary(self):
        """G5 (owner, 2026-11-29): the open game's episodes that can earn a best-score trophy, as (earned, still to earn)
        titles, sorted: one per episode file, so an older copy beside a newer one counts once (earned if either has it)."""
        if self.library is None or self.state is None:
            return [], []
        language = getattr(self.state, 'title_language', 'en')
        # Kept until the library, the trophies earned, the titles' language or the game open change: Options asks every
        # frame for its count (g54, 2026-12-10: 7 ms a frame).
        library = self.library
        key = (id(library), library.episodes_key() if hasattr(library, 'episodes_key') else None, id(self.state),
               frozenset(getattr(self.state, 'trophies', ())), language,
               (getattr(self, 'game_view', None) or {}).get('key'))
        cached = self.__dict__.get('_trophy_summary')
        if cached is None or cached[0] != key:
            cached = self._trophy_summary = (key, Application._trophy_summary_now(self, language))
        earned, left = cached[1]
        return list(earned), list(left)

    def _trophy_summary_now(self, language):
        from .episode_index import episode_label
        keep, eligible, earned_ids = self.episode_filter(), self.trophy_eligible(), Application.trophy_ids(self)
        by_name = {}
        for record in self.library.episodes:
            if record['id'] in eligible and keep(record):
                # (the title as the lists show it, without its "N: " numbering, so the list sorts by name)
                entry = by_name.setdefault(record.get('name') or record['id'], [episode_label(record, language), False])
                entry[1] = entry[1] or record['id'] in earned_ids
        earned = sorted((title for title, got in by_name.values() if got), key=str.casefold)
        left = sorted((title for title, got in by_name.values() if not got), key=str.casefold)
        return earned, left

    def my_stats_text(self):
        """My Stats' page for the open game (my_stats.py; ROADMAP 3.84). It has the stories with lines read counted that weren't
        yet, as the lists have their rows' (after an update none is: its totals only came right as the lists were scrolled,
        audit FXP-3), and is written again as they are (`refresh_my_stats`)."""
        from . import my_stats, unread
        model, state = self.category_model(), self.state
        library = self.library
        numbers = my_stats.tally(
            model.rows, finished=Application.finished_ids(self), started=self.saved,
            trophies=tuple(len(titles) for titles in self.trophy_summary()), favorites=Application.favorite_ids(self),
            lines=my_stats.read_lines_of(state, model.records), played=Application.played_times(self),
            count=model.count)
        self.stats_counted = unread.made(library), time.monotonic() if numbers['uncounted'] else None
        return my_stats.page_text(numbers, model.label, show_trophies=getattr(state, 'show_trophies', 'earned') != 'off')

    stats_counted = 0, None         # My Stats as last written: the counts made by then, and when, or None once it was whole

    def refresh_my_stats(self):
        """My Stats, open while stories are being counted, once a second as more are."""
        from . import unread
        made, when = self.stats_counted
        if when is None or self.library is None or time.monotonic() - when < 1:
            return
        pause = getattr(self.shell, 'pause', None)
        if pause is None or not self.shell.pause_open or pause.state.screen != 'extras:stats':
            self.stats_counted = 0, None
        elif unread.made(self.library) != made:
            title, _, parent = pause.text_pages['extras:stats']
            pause.text_pages = dict(pause.text_pages, **{'extras:stats': (title, self.my_stats_text(), parent)})

    def category_model(self):
        """The open game's Episodes On Demand by category, whatever its list is sorted by (episode_picker.PickerModel),
        without Skip Promos' hidden promos."""
        keep, grid = self.episode_filter(), None
        if self.game_view is not None:
            from .game_chooser import episode_groups, game_list_rows, promo_episodes
            sub, groups = self.game_view['sub'], episode_groups(self.library.game_id, self.game_view['packs'])
            hidden = (promo_episodes(groups) if 'other' in tuple(getattr(self.state, 'skip_promos', None) or ())
                      else frozenset())
            own = keep
            keep = lambda record: own(record) and (record.get('pack_id'), record.get('episode_id')) not in hidden
            grid = lambda rows: game_list_rows(rows, sub, groups=groups)
        if getattr(self.library, 'game_id', None) == 'cod':
            return PickerModel(self.library, keep=keep, grid=grid)
        strings = self.renderer.strings
        return PickerModel(self.library, mega_label=strings[82], novel_label=strings[302], keep=keep, grid=grid,
                           title_language=self.state.title_language)

    def trophy_list_text(self):
        """G5: the Trophies page's text: those still to earn, then those earned."""
        earned, left = self.trophy_summary()
        parts = [f'Still to earn ({len(left)}):', *left, '', f'Earned ({len(earned)}):', *(earned or ['None yet.'])]
        return '\n'.join(parts)

    def keep_trophies(self):
        """C4: a trophy line the live game has shown is kept at once (State.keep_trophies), so an Undo, a crash or a
        closed app can't lose it. Cheap while nothing new was earned: a play has a few trophy lines at most."""
        session = getattr(self.game, 'session', None) if getattr(self, 'game', None) else None
        if plays_arcade(getattr(self, 'game', None)):
            # (a Claire Hart round played again, its save the story's, ends as the case does: it gave the whole case's
            # trophy; audit MINI-1)
            return
        if hasattr(session, 'note_case_trophy'):
            # (I1: a Claire Hart case's rounds trophy is noted at its end, before the check below; State.keep_trophies
            # noted it only once something else was earned, so a case never got it. Smoke test 2026-12-02)
            session.note_case_trophy()
        earned = getattr(session, 'trophies', None)
        state = getattr(self, 'state', None)
        if not isinstance(earned, set) or not earned or state is None or not hasattr(state, 'keep_trophies'):
            return
        if state.keep_trophies(session):
            self._attempt(state.persist)
            self.trophies = Application.trophy_ids(self)

    def mark_finished(self):
        """A story played to its end: its episode is finished for good (State.finished), kept at once."""
        Application.keep_trophies(self)
        session = self.game.session
        if session.episode_ended and self.state is not None:
            record_id = session.resources.record['id']
            if record_id not in self.state.finished:
                self.state.finished.add(record_id)
                self._attempt(self.state.persist)

    def can_resume(self, episode=None):
        return (episode or self.state.selected) in self.saved

    def visible_episodes(self):
        records = self.library.episodes
        if self.scope == 'weekly':
            records = [e for e in records if not is_bundled(e)]
        if self.query:
            query = self.query.casefold()
            matching_groups = {e['id'] for section in self._episode_sections(records)
                               if query in section.title.casefold() for e in section.episodes}
            records = [e for e in records if any(query in title.casefold() for title in e['titles'])
                       or query in e['name'].casefold()
                       or any(query in alias.casefold() for alias in e.get('aliases', []))
                       or e['id'] in matching_groups]
        def key(record):
            title = self.state.title(record).casefold()
            identity = record['pack_id'], record['episode_id']
            # Distinct versions retain their content identity; bundle first
            # when their numeric IDs and titles coincide.
            tie = not is_bundled(record), record['name'].casefold(), record['id']
            return (title, *identity, *tie) if self.state.order == 'title' else (*identity, title, *tie)
        return sorted(records, key=key)

    def episode_sections(self):
        return self._episode_sections(self.visible_episodes())

    def _episode_sections(self, records):
        return group_episodes(records, self.library.catalog,
                             mega_label=self.renderer.strings[82], novel_label=self.renderer.strings[302],
                             saved_label=self.renderer.strings[238],
                             saved=self.saved if self.scope == 'play' else ())

    def episode_rows(self):
        rows, y = [], 0
        for section in self.episode_sections():
            rows.append((y, EPISODE_HEADER_HEIGHT, section, None))
            y += EPISODE_HEADER_HEIGHT
            if self.query or section.key in self.expanded_groups:
                for record in section.episodes:
                    rows.append((y, EPISODE_ROW_HEIGHT, section, record))
                    y += EPISODE_ROW_HEIGHT
        return rows, y

    def picker_classes(self, library=None):
        """The tile grid and list screens for this library's game (or `library`'s): SHS HD's, or the same in CoD's
        dress. SHS HD's take an add-on game's Story UI skin where it wears one (High School Story's; owner, 2026-12-05):
        desktop_skin_lists."""
        if getattr(library or self.library, 'game_id', None) == 'cod':
            from .desktop_cod_episodes import CodEpisodeList, CodEpisodePicker
            return CodEpisodePicker, CodEpisodeList
        from .desktop_skin_lists import shs_classes
        return shs_classes()

    @library_answer
    def picker_available(self):
        return bool(self.library) and self.picker_classes()[0].available(self.library)

    def airing_shown(self):
        """Whether Now Airing's button is offered: always. An add-on game without air dates had it hidden (owner,
        2026-11-28); since F3 (owner, 2026-11-29) it is Recently Played there (recently_played)."""
        return True

    def episode_sort(self):
        """Episodes On Demand's sort for the open game (episode_sorting.SORTS; owner, 2026-12-05), or None where it has
        none (an add-on game's lists)."""
        from .episode_sorting import CATEGORIES, SORTED_GAMES
        if self.library is None or (self.game_view is None and game_id(self.library) not in SORTED_GAMES):
            return None
        sort = (getattr(self.state, 'episode_sorts', None) or {}).get(Application.episode_sort_key(self))
        return sort if sort in Application.episode_sorts_offered(self) else CATEGORIES

    def episode_sort_key(self):
        """Where the open game's sort is remembered (MenuState.episode_sorts): `shs`, `cod`, or an add-on game's own
        (`shs/nr`), so each keeps its own."""
        return self.game_view['key'] if self.game_view is not None else game_id(self.library)

    def episode_sorts_offered(self):
        """The sorts the menu offers: all of them, but Trophies only while Extras' Show Trophies is on (owner,
        2026-12-05; ROADMAP 3.65). A remembered Trophies sort falls back to Categories while it's off. An add-on game's
        list (owner, 2026-12-06) leaves out what doesn't suit it: Reading Order (SHS's and CoD's own); Recently Played
        where its Now Airing already is that; Trophies where none of its episodes has one; Unread where none is counted
        (the translated stories: ROADMAP 3.66)."""
        from .episode_sorting import READING, RECENT, SORTS, TROPHIES, UNREAD
        left_out = set()
        if getattr(self.state, 'show_trophies', 'earned') == 'off':
            left_out.add(TROPHIES)
        if self.game_view is not None and self.library is not None:
            left_out.add(READING)
            if self.airing_name() == RECENTLY_PLAYED:
                left_out.add(RECENT)
            keep = self.episode_filter()
            records = [record for record in self.library.episodes if keep(record)]
            eligible = self.trophy_eligible()
            if not any(record['id'] in eligible for record in records):
                left_out.add(TROPHIES)
            from . import unread
            if not any(unread.counted(record) for record in records):
                left_out.add(UNREAD)
        return tuple(sort for sort in SORTS if sort not in left_out)

    def set_episode_sort(self, sort):
        """Episodes On Demand in another sort: remembered for the game, and the list built again in it, scrolled to the
        episode it had selected (Favorites: to its top, unless that one is starred)."""
        if sort not in Application.episode_sorts_offered(self) or self.episode_sort() is None:
            return
        self.state.episode_sorts[Application.episode_sort_key(self)] = sort
        self._attempt(self.state.persist)
        if self.picker is not None:
            self.picker.alert = None
            if self.picker_style == 'list':
                self.ensure_picker('list')

    _picker = None

    @property
    def picker(self):
        """The episode list or grid a game has open or opened last, or None."""
        return self._picker

    @picker.setter
    def picker(self, picker):
        """One that gives way to another (a sort, the grid after a list, an episode played since) lets its pictures go at
        once: the menus' caches may hold the list itself a while longer (audit SPD-1)."""
        old, self._picker = self._picker, picker
        if old is not None and old is not picker:
            release = getattr(old, 'release_pictures', None)
            if release is not None:
                release()

    def sets_key(self):
        """The open game's name among the episode sets (episode_sets.SETS): the chooser's."""
        return self.game_view['key'] if self.game_view is not None else getattr(self.library, 'game_id', None)

    missing_from = None             # the picker Restore was tapped in, under the list of missing episodes; None from Data Management

    def open_missing(self, *, restore=True):
        """The open game's missing episodes (owner, 2026-12-31; ROADMAP 3.90, episode_sets.py), in a list of their own; none, the
        original Restore's answer. From an episode list's Restore, or (`restore` off) Data Management's Missing Episodes."""
        from .episode_sets import NONE_TEXT, NONE_TITLE, MissingModel, missing
        groups = missing(self.library.episodes, self.sets_key())
        if not groups:
            if restore:
                self.picker.alert = self.picker.restore_alert()
            else:
                self.shell.notify(NONE_TITLE, NONE_TEXT)
            return
        found = self.picker_classes()[1](self.library, MissingModel([('', groups)], self.library), self.saved_shot)
        found.card = self.shell.pause if self.shell is not None else None
        found.show_missing()
        self.missing_from = (self.picker, self.picker_style) if restore else None
        self.picker, self.picker_style = found, 'missing'
        if not restore:
            self.shell.pause_open = False
            self.show('picker')
            self.picker_back_ms, self.picker_back_layer, self.picker_under_window = PAUSE_OPEN_MS, None, False
        self.picker_zoom = 0

    def leave_missing(self):
        """Back from the missing episodes: the list Restore was tapped in, or Data Management's Episodes page."""
        if self.missing_from is None:
            self.leave_choice()
            return
        self.picker, self.picker_style = self.missing_from
        self.missing_from = None

    def ensure_picker(self, style='tile', sorted_list=None):
        """The HD picker, as a tile grid, a scrollable text list grouped by category (`style='list'`), or the
        same list grouped by release year instead (`style='airing'`) -- kept for whichever style was last
        opened, and rebuilt if another one is asked for. `sorted_list`: whether a list by category takes On Demand's
        sort (episode_sort; Data Management's tick lists don't), or None for as the picker open was."""
        if style == 'missing':
            if self.picker is not None and self.picker_style == 'missing':
                return self.picker
            style = 'list'                              # (it went with what was imported: the episodes there are now)
        self.missing_from = None
        if style == 'airing' and not self.airing_shown():
            style = 'list'
        if sorted_list is None:
            sorted_list = self.picker_sorted
        sort = self.episode_sort() if style == 'list' and sorted_list else None
        # A 4:3 game's grid at 4:3 is as wide as its menu, its rows taking more tiles (owner, 2026-11-28; C25 plan);
        # turning the phone builds it again, what it had open kept.
        wide = style == 'tile' and self.menu_wide()
        old = self.picker if self.picker is not None and self.picker_style == style else None
        if old is not None and (getattr(old, 'width', PICKER_FRAME[0]) > PICKER_FRAME[0]) != wide:
            self.picker = None
        if old is not None and getattr(old.model, 'sort', None) != sort:
            self.picker = None                          # (On Demand's sort changed)
        from .episode_sorting import FAVORITES, TROPHIES, UNREAD
        trophies = (frozenset(Application.trophy_ids(self)), self.trophy_eligible()) if sort == TROPHIES else None
        if old is not None and trophies is not None and getattr(old.model, 'trophy_sets', None) != trophies:
            self.picker = None                          # (Trophies, built before a trophy was won since)
        reading = Application.unread_reading(self) if sort == UNREAD else None
        if old is not None and reading is not None and (getattr(old.model, 'reading_signature', None) != reading[2]
                                                        or old.model.unread_due()):
            self.picker = None                          # (Unread, built before more was read, or before the last count was in)
        favorites = frozenset(Application.favorite_ids(self)) if sort == FAVORITES else None
        if (old is not None and favorites is not None and self.screen != 'picker'
                and getattr(old.model, 'starred', None) != favorites):
            self.picker = None                          # (Favorites, opened again since a star was tapped: regrouped)
        recent = getattr(getattr(old, 'model', None), 'recent', None)
        if recent is not None and recent != self.played_times():
            self.picker = None                          # (F3: Recently Played, built before an episode was played since)
        skip_other = 'other' in tuple(getattr(self.state, 'skip_promos', None) or ())
        if getattr(getattr(old, 'model', None), 'promos_hidden', skip_other) != skip_other:
            self.picker = None                          # (Skip Promos' Other Games changed: the promos come or go)
        if self.picker is None or self.picker_style != style:
            keep = self.episode_filter()
            grid = airdates = None
            if self.game_view is not None:
                # An add-on game's own rows (game_chooser): its grid wraps, three a row; On Demand is one flat list and
                # Now Airing its years, with no categories; SHS '08 keeps a row per chapter in the other two.
                from .game_chooser import (air_dates, airing_rows, episode_groups, game_grid_rows, game_list_rows,
                                           story_order_name, story_order_rows, wide_columns)
                sub = self.game_view['sub']
                airdates = air_dates(self.library.game_id, self.game_view['packs'], self.library.episodes)
                columns = wide_columns(frame_shape.WIDE_MENU[0]) if wide else None
                # its lists by kind, where its add-on gives them (High School Story's; owner, 2026-12-05)
                groups = episode_groups(self.library.game_id, self.game_view['packs'])
                story = story_order_name(groups) if not airdates else None
                # its promos of other games left out while Skip Promos' Other Games is on (owner, 2026-12-05)
                from .game_chooser import promo_episodes
                hidden = promo_episodes(groups) if skip_other else frozenset()
                if hidden:
                    shown = keep
                    keep = lambda record: (shown(record)
                                           and (record.get('pack_id'), record.get('episode_id')) not in hidden)
                if style == 'airing' and not airdates and not story:
                    # F3 (owner, 2026-11-29): no air dates, so Recently Played: the played first, then Not Played Yet
                    from .game_chooser import recently_played_rows
                    played = self.played_times()
                if story:
                    # ...or, where the lists by kind have a story order, Story Order: all of them in one list
                    # (owner, 2026-12-05; ROADMAP 4.5b)
                    airing = lambda rows: story_order_rows(rows, groups)
                elif style == 'airing' and not airdates:
                    airing = lambda rows: recently_played_rows(rows, played)
                else:
                    airing = lambda rows: airing_rows(rows, airdates)
                grid = {'tile': lambda rows: game_grid_rows(rows, sub, groups=groups,
                                                            **({'width': columns} if columns else {})),
                        'list': lambda rows: game_list_rows(rows, sub, groups=groups),
                        'airing': airing}[style]
            from .episode_sorting import RECENT
            if getattr(self.library, 'game_id', None) == 'cod':
                model = PickerModel(self.library, chronological=style == 'airing', keep=keep, grid=grid,
                                    airdates=airdates, sort=sort,
                                    played=self.played_times() if sort == RECENT else None, trophies=trophies,
                                    reading=reading[:2] if reading else None, grid_sorts=grid is not None,
                                    favorites=favorites)
            else:
                strings = self.renderer.strings
                model = PickerModel(self.library, mega_label=strings[82], novel_label=strings[302],
                                    chronological=style == 'airing', title_language=self.state.title_language,
                                    keep=keep, grid=grid, airdates=airdates, sort=sort,
                                    played=self.played_times() if sort == RECENT else None, trophies=trophies,
                                    reading=reading[:2] if reading else None, grid_sorts=grid is not None,
                                    favorites=favorites)
            if style == 'airing' and self.game_view is not None and not airdates and story:
                from .game_chooser import story_labels
                model.story_order = story               # (the list's title, and each row says which list it is in)
                model.story_labels = story_labels(self.library.episodes, groups)
            elif style == 'airing' and self.game_view is not None and not airdates:
                model.recent = played                   # (F3: the list's title and each row's last-played date)
            model.played_times = self.played_times      # (G4: the info card's Last played, asked as it opens)
            model.read_lines = lambda: getattr(self.state, 'read_lines', None) or {}     # (3.59: its Lines seen)
            model.reading_signature = reading[2] if reading else None
            model.promos_hidden = skip_other
            cls = self.picker_classes()[0 if style == 'tile' else 1]
            self.picker = cls(self.library, model, self.saved_shot)
            if wide:
                self.picker.width = frame_shape.WIDE_MENU[0]
            if old is not None:
                for name in ('selected', 'keyboard', 'popup', 'popup_focus', 'alert', 'bare', 'show_restore', 'search'):
                    if hasattr(old, name):
                        setattr(self.picker, name, getattr(old, name))
                if favorites is not None and old.selected not in favorites:
                    self.picker.selected = None         # (Favorites opens on the starred, at its top)
                elif old.selected is not None:
                    self.picker.reveal(old.selected)
            if style != 'tile' and self.shell is not None:
                self.picker.card = self.shell.pause       # the lists wear the game's menu card (HD / CoD)
            if style == 'list' and sorted_list:
                from .episode_sets import table
                self.picker.checks = table(self.sets_key()) is not None
            self.picker_style = style
        self.picker_sorted = sorted_list
        return self.picker

    def unread_reading(self, library=None, state=None):
        """Unread's input (owner, 2026-12-06; ROADMAP 3.65): (the read lines, {library id: keys}; the ids played, by
        Recently Played's times, finished or with a resume save; a signature that changes as more is read or played, to
        build it again)."""
        library, state = library or self.library, state or self.state
        lines = getattr(state, 'read_lines', None)
        lines = lines if isinstance(lines, dict) else {}
        played = frozenset(Application.played_times(self, library, state)) | frozenset(
            Application.finished_ids(self, library, state)) | frozenset(getattr(self, 'saved', None) or ())
        return lines, played, (len(lines), sum(len(keys) for keys in lines.values()), len(played))

    def note_played(self, record_id):
        """F3 (ROADMAP 3.47): the episode was started or resumed now, for Recently Played."""
        import time
        played = getattr(self.state, 'played', None)
        if not isinstance(played, dict):
            return
        played[record_id] = time.time()
        self._attempt(self.state.persist)

    def release_memory(self):
        """Let go of what is only kept to be quick (the device is short of memory): the lists' pictures, the episode
        classes' and packages' reads, the line counts' sets. All of it is made again when it's asked for."""
        release = getattr(self.picker, 'release_pictures', None)
        if release is not None:
            release()
        self.shot_cache.clear()
        library = self.library
        if library is not None:
            reads = getattr(library, '_package_reads', None)
            if reads is not None:
                reads.clear()
            from .unread import release_counts
            release_counts(library)
        episode_thumbnails.release_episode_caches()         # (ends with a collection)

    def played_times(self, library=None, state=None):
        """F3: {library id: last played} of the library's episodes, a newer copy by the latest of the copies it replaced
        (`carries`, `follows`), as trophy_ids."""
        library, state = library or self.library, state or self.state
        played = getattr(state, 'played', {}) or {}

        def times():
            out = {}
            for record in library.episodes:
                found = [played[key] for key in (record['id'], *progress_ids(record)) if key in played]
                if found:
                    out[record['id']] = max(found)
            return out
        return progress_answer(self, 'played', library, played, times)

    def airing_name(self):
        """The name of Now Airing's button: an add-on game's Story Order where its lists by kind have one (owner,
        2026-12-05), else Recently Played where it has no air dates (F3), else Now Airing's own (None)."""
        if self.game_view is None or self.library is None:
            return None
        from .game_chooser import air_dates, episode_groups, story_order_name
        if air_dates(self.library.game_id, self.game_view['packs'], self.library.episodes):
            return None
        return story_order_name(episode_groups(self.library.game_id, self.game_view['packs'])) or RECENTLY_PLAYED

    def recently_played(self):
        """F3 (owner, 2026-11-29): whether the Now Airing button is Recently Played: an add-on game opened from the chooser
        with no air dates (New Rules, '07, the X360...)."""
        if self.game_view is None or self.library is None:
            return False
        from .game_chooser import air_dates
        return not air_dates(self.library.game_id, self.game_view['packs'], self.library.episodes)

    def data_scope(self, action=None):
        """What Data Management acts on (data_scope.py): the game the library is open as (an add-on game, or SHS's or
        CoD's own episodes), or for an `action` not yet in SCOPED_ACTIONS the whole library."""
        from .data_scope import game_scope, whole_scope
        if action is not None and action not in SCOPED_ACTIONS:
            return whole_scope(self.library)
        return game_scope(self.library, self.game_view)

    def data_title(self, action=None):
        """The title Data Management's texts name for `action` (its scope's: "High School Story" inside it)."""
        return self.data_scope(action).title if self.library is not None else self.game_title

    def episode_filter(self):
        """Which of the library's episodes its lists hold, Data Management's too (owner, 2026-11-28; C2_DECISIONS.md,
        second pass 2 and 2b): opened as an add-on game, its episodes alone; else SHS's or CoD's own, without the add-on
        games' (game_chooser.is_addon_episode)."""
        from .game_chooser import addon_packs, is_addon_episode
        if self.game_view is not None:
            packs = self.game_view['packs']
            return lambda record: record.get('pack_id') in packs
        packs = addon_packs(getattr(self.library, 'game_id', None))
        return lambda record: not is_addon_episode(record, packs)

    def saved_shot(self, record):
        """A saved game's screenshot (432 x 580), or None."""
        try:
            path = self.state.shot_path(record['id'])
            stamp = path.stat().st_mtime_ns
        except (OSError, ContentError):
            return None
        cached = self.shot_cache.get(record['id'])
        if cached is None or cached[0] != stamp:
            try:
                image = pygame.image.load(str(path)).convert()
            except (pygame.error, OSError):
                return None
            cached = self.shot_cache[record['id']] = (stamp, image)
            while len(self.shot_cache) > PREVIEWS_KEPT:
                self.shot_cache.pop(next(iter(self.shot_cache)))
        return cached[1]

    def save_screenshot(self):
        """Photograph the running game for the picker's "Continue" half (its last frame, clean)."""
        if plays_arcade(self.game):
            return
        try:
            record = self.game.session.resources.record
            path = self.state.shot_path(record['id'])
            if self.game.session.episode_ended:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                pygame.image.save(self.game.snapshot(), str(path), 'jpg')
            self.shot_cache.pop(record['id'], None)
        except (ContentError, OSError, pygame.error, ValueError) as error:
            logging.warning('Could not save a screenshot: %s', error)

    closing = False             # the window was closed while a job ran (finish_job)
    job_heading = None          # the previews job's card while it builds HD art ('Updating HD Art': _prepare_previews)

    def busy_title(self):
        """The busy card's title: a Data Management job's own, the previews job's (HD art while it builds it), or an
        import's."""
        if self.closing:
            return 'Finishing Before Closing'
        if self.job_kind == 'data':
            return self.job_title
        if self.job_kind == 'previews':
            return self.job_heading or 'Preparing episodes'
        return 'Importing content'

    @staticmethod
    def hd_art_progress(done, total, kind, stage=None):
        """The busy card's line while HD art is built (owner, 2026-11-25: say why the wait, and that it is once): after
        an update ('update'), for episodes added since ('new'), or for SD Portraits' originals ('sd': its add-on added
        or removed). Then build_from_map's later stages, which had no line (the g54 showed "Episode 2 of 2" for minutes):
        the library read for an effect's other half ('search') and the effect pictures made ('pictures')."""
        if stage == 'search':
            return f'Episode {done + 1} of {total}: finding the HD pictures to recreate.'
        if stage == 'pictures':
            return f'Picture {done + 1} of {total}: recreating HD art to match the standard release.'
        if stage == 'coverage':
            return f'Episode {done + 1} of {total}: counting which episodes now play fully in HD.'
        if kind == 'new':
            return f'Episode {done + 1} of {total}: finding the HD art your new episodes add.'
        if kind == 'sd':
            return f'Episode {done + 1} of {total}: gathering the portraits SD Portraits shows.'
        return (f'Episode {done + 1} of {total}. This happens once after an update and can take a few minutes on a '
                f'phone. Keep the app open.')

    def prepare_previews(self):
        """First-time setup for the HD picker: index episodes, build the HD twin store from the shipped twin map when
        it is due (this fork), and render the missing previews, off the UI thread."""
        if self.busy or not self.picker_available():
            return
        if (not self.library.unindexed() and not self.hd_art_due()
                and not episode_thumbnails.missing_records(self.library, self.ensure_picker().model.records)):
            return
        self.job_kind = 'previews'
        self.progress_text = 'Starting...'
        self.job = self.executor.submit(self._prepare_previews, self.library)

    def twin_map(self, library=None):
        """The library's game's shipped HD twin map (SHS's), or None."""
        library = library or self.library
        loader = getattr(GAMES.get(library.game_id), 'twin_map', None) if library else None
        return loader() if loader else None

    def cod_twin_map(self, library=None):
        """Cause of Death's shipped map of backgrounds that are SHS HD pictures, or None (not a CoD library)."""
        library = library or self.library
        loader = getattr(GAMES.get(library.game_id), 'background_twin_map', None) if library else None
        return loader() if loader else None

    def shs_library_path(self):
        """The SHS library a CoD library takes its HD backgrounds from (the one Switch Game leads to), or None."""
        path = self.library_path('shs')
        return path if path is not None and (Path(path) / 'library.json').is_file() else None

    def hd_art_due(self):
        """Whether the library's twin store still has to be built (or rebuilt) from the shipped twin map: an SHS
        library with HD episodes whose store did not come from this map version. A v1.0.0 library (no store) gets
        it on its next open; no re-import is needed (the HD episodes it holds are the source). Cause of Death's
        (cod/hd_twins.py): a new map, a build that missed pictures while the SHS library has changed since, or CoD episodes added."""
        cod_map = self.cod_twin_map()
        if cod_map is not None:
            from .cod.hd_twins import due, shs_hd_episodes_listed
            shs = self.shs_library_path()
            return due(self.library, shs_hd_episodes_listed(shs) if shs is not None else 0, cod_map)
        twin_map = self.twin_map()
        if twin_map is None or not any(r.get('variant') == 'hd' for r in self.library.episodes):
            return False
        from .hd_twins import new_episodes, sd_portraits_due
        # SD Portraits' store too: a new map, or the SD add-on imported or replaced since (hd_twins.SdPortraits); and a
        # standard or HD episode imported since the build (searched alone: hd_twins.new_episodes).
        return (self.library.twin_store().source().get('map') != twin_map.VERSION
                or sd_portraits_due(self.library, twin_map) or bool(new_episodes(self.library, twin_map)))

    def _prepare_previews(self, library):
        library.index_missing()
        if self.hd_art_due() and self.cod_twin_map() is not None:
            self._build_cod_twins(library)
        elif self.hd_art_due():
            from .hd_twins import build_from_map, sd_portraits_due
            twin_map = self.twin_map()
            # The whole library after an update (a new map), SD Portraits' originals again (its add-on added or removed),
            # or only the episodes imported since the build.
            kind = ('update' if library.twin_store().source().get('map') != twin_map.VERSION
                    else 'sd' if sd_portraits_due(library, twin_map) else 'new')
            self.job_heading = 'Updating HD Art'

            def found(done, total, stage=None):
                self.progress_text = self.hd_art_progress(done, total, kind, stage)
            try:
                build_from_map(library, twin_map, found)
            finally:
                self.job_heading = None
        model = PickerModel(library)

        def progress(done, total, title):
            self.progress_text = f'{done + 1} of {total}: {title}'[:44]
        return episode_thumbnails.ensure(library, model.records, progress)

    def _build_cod_twins(self, library):
        """Cause of Death's HD backgrounds from the player's own SHS HD files (cod/hd_twins.py): the paired SHS
        library's HD episodes, read here without becoming the app's library, and the linked SHS HD bundle."""
        from .cod.hd_twins import build

        def found(done, total):
            self.progress_text = f'HD backgrounds: {done + 1} of {total}'[:44]
        shs_path, shs = self.shs_library_path(), None
        try:
            if shs_path is not None:
                try:
                    shs = ContentLibrary(shs_path)
                except (ContentError, OSError) as error:
                    logging.warning('CoD HD art: the SHS library could not be read: %s', error)
            build(library, shs, self.cod_twin_map(library), found)
        finally:
            if shs is not None:
                shs.close()

    # -- the HD shell's hooks ------------------------------------------------------------------------------
    def external_music(self):
        """Whether music from another app is playing (the iOS app then asks "Continue playing your music?")."""
        return False

    def play_asset(self, asset_id):
        if self.audio and self.library and self.state.sound:
            try:
                sound = pygame.mixer.Sound(file=BytesIO(self.library.read_asset(asset_id)))
                sound.set_volume(self.state.sound_volume / 100)
                sound.play()
            except (ContentError, pygame.error) as error:
                logging.debug('Sound %s unavailable: %s', asset_id, error)

    def play_menu_music(self):
        """The music the app plays out of an episode (`doSoundManagerTransition`: playMusic once, no loop; SHS HD's
        0x2017, CoD's 0x2011 at 00025c60; the game profile's MENU_MUSIC). It is a separate Sound, not the music
        stream, so an episode left with the pause menu still resumes its own cue where it stopped."""
        self.stop_menu_music()
        if not (self.audio and self.library and self.state.music):
            return
        try:
            data = self.title_music()
            if data is None:
                data = self.library.read_asset(GAMES[self.library.game_id].MENU_MUSIC)
            if not (self.menu_music_thread and getattr(pygame.mixer, '__name__', '') == 'pygame.mixer'):
                self._start_menu_sound(pygame.mixer.Sound(file=BytesIO(data)))
                return
        except (ContentError, pygame.error) as error:
            logging.debug('Menu music unavailable: %s', error)
            self.menu_sound = None
            return
        # Decoding the whole song held the main menu's entrance for one frame of about 0.4 s on the g54 (2026-12-10);
        # pygame lets go of the GIL while it decodes, so a worker does it and the next frame after it plays it
        # (_collect_menu_music). Only pygame's own mixer: a host's (iOS) decodes as it likes.
        job = self._menu_job = dict(done=False, sound=None, error=None)

        def decode():
            try:
                job['sound'] = pygame.mixer.Sound(file=BytesIO(data))
            except (pygame.error, OSError, ValueError) as error:
                job['error'] = error
            job['done'] = True
        threading.Thread(target=decode, name='menu-music', daemon=True).start()

    def _start_menu_sound(self, sound):
        self.menu_sound = sound
        self.menu_sound.set_volume(self.state.music_volume / 100)
        self.menu_sound.play()

    def _collect_menu_music(self):
        """Each frame: the menu's song once its worker has decoded it, played as play_menu_music did (unless the Music
        switch went off meanwhile; anything that stopped the menu's music dropped the job)."""
        job = self._menu_job
        if job is None or not job['done']:
            return
        self._menu_job = None
        if job['sound'] is None:
            logging.debug('Menu music unavailable: %s', job['error'])
        elif self.state is not None and self.state.music:
            # (No state: the game was left for the chooser before its song was ready, which closed the app on the g54,
            # 2026-12-26. The song is dropped.)
            self._start_menu_sound(job['sound'])

    def own_title_tune(self):
        """The tune a game opens on (owner, 2026-11-28; C2_DECISIONS.md third pass 5b): an add-on game's own (its packs'
        TITLE_MUSIC_PACKS), else its library's base game's ('shs' / 'cod': its MENU_MUSIC)."""
        game = getattr(self.library, 'game_id', None)
        if getattr(self, 'game_view', None) is not None:
            packs = game_table(game, 'TITLE_MUSIC_PACKS', {}) or {}
            own = next((packs[pack] for pack in sorted(self.game_view['packs']) if pack in packs), None)
            if own is not None:
                return own
        return game

    def title_music_choice(self):
        """Title Screen Music's tune for the game open: its own for the retired Default (and Auto), else the one chosen."""
        choice = getattr(self.state, 'title_music', None)
        return self.own_title_tune() if choice in (None, 'default', 'auto') else choice

    _base_tunes = None                  # base game -> (its library.json's stamp, its MENU_MUSIC bytes or None)

    def base_title_tune(self, base):
        """The bytes of base game `base`'s own title tune (its MENU_MUSIC) read from its library, the other game's too
        (owner, third pass 5a), or None before that library is imported; kept until its library.json changes."""
        if self.library is not None and getattr(self.library, 'game_id', None) == base:
            return self.library.read_asset(GAMES[base].MENU_MUSIC)
        path = self.library_path(base) / 'library.json'
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            return None
        if self._base_tunes is None:
            self._base_tunes = {}
        cached = self._base_tunes.get(base)
        if cached is None or cached[0] != stamp:
            data = None
            try:
                with ContentLibrary(path.parent) as library:
                    data = library.read_asset(GAMES[base].MENU_MUSIC)
            except Exception as error:                  # (its tune unavailable: the game's own plays instead)
                logging.warning('Could not read the title tune of %s: %s', base, error)
            cached = self._base_tunes[base] = (stamp, data)
        return cached[1]

    def title_music(self):
        """The bytes of the title tune Title Screen Music chose (each game its own; owner, 2026-11-28): the other base
        game's (base_title_tune), or an add-on's (the profile's TITLE_MUSIC, from its addon), or None for the game's own
        MENU_MUSIC: this library's base tune, or a tune it can't read. Played once, as the game's own is."""
        table = game_table(self.library.game_id, 'TITLE_MUSIC', {}) if self.library else {}
        choice = self.title_music_choice()
        if choice == getattr(self.library, 'game_id', None):
            return None
        if choice in GAMES:
            return self.base_title_tune(choice)
        entry = table.get(choice)
        data = self.library.addon_resource(entry[0], entry[1]) if entry is not None and hasattr(self.library, 'addon_resource') else None
        if data is None:
            return None
        from .audio import mp3_from
        return mp3_from(data, entry[2] if len(entry) > 2 else 0)

    @library_answer
    def title_music_offered(self):
        """Title Screen Music's choices here (Extras, each game its own; owner, 2026-11-28, third pass 5a): Surviving High
        School's and Cause of Death's own tunes (the other's once its library is imported), then each translated game's
        whose addon this library holds."""
        table = game_table(self.library.game_id, 'TITLE_MUSIC', {}) if self.library else {}
        own = getattr(self.library, 'game_id', None)
        offered = [base for base in GAMES if base == own or (self.library_path(base) / 'library.json').is_file()]
        for game, (addon, resource, *_) in table.items():
            if hasattr(self.library, 'addon_has') and self.library.addon_has(addon, resource):
                offered.append(game)
        return offered

    def remember_title_game(self, resources):
        """Title Screen Music's Auto: the game of the episode just started (the profile's TITLE_MUSIC_PACKS, by its pack, or by
        its primary add-on's for an episode made in the Creator); the smartphone's, 'default', for any other. Title Screen
        Look's Auto the same way (TITLE_LOOK_PACKS, which tells BREW's editions apart)."""
        from .content import feature_pack
        changed = False
        for attribute, table in (('last_title_game', 'TITLE_MUSIC_PACKS'), ('last_title_look', 'TITLE_LOOK_PACKS')):
            packs = game_table(getattr(self.library, 'game_id', None), table, None)
            if packs is None or not hasattr(self.state, attribute):
                continue
            game = packs.get(feature_pack(resources), 'default')
            if game != getattr(self.state, attribute):
                setattr(self.state, attribute, game)
                changed = True
        if changed:
            self._attempt(self.state.persist)

    _title_look = (None, None)          # (what it was read for, the TitleLook or None)

    def title_look(self):
        """The Title Screen Look chosen (Add-Ons; Auto, the game last played) as a title_look.TitleLook, or None for the
        smartphone's own art: Default, a game whose addon the library lacks, or an addon too old to carry one. Read once
        for each choice and addon file."""
        library = self.library
        table = game_table(getattr(library, 'game_id', None), 'TITLE_LOOKS', {}) if library else {}
        # (Title Screen Look is retired, owner 2026-11-28: an add-on game wears its own look, SHS and CoD theirs)
        view = getattr(self, 'game_view', None)
        choice = view['sub'] if view is not None else 'default'
        entry = table.get(choice)
        if entry is None:
            return None
        record = next((a for a in getattr(library, 'addons', ()) if a.get('addon') == entry[0]), None)
        if record is None:
            return None
        key = (id(library), choice, record['id'])
        if self._title_look[0] != key:
            from .title_look import TitleLook
            self._title_look = key, TitleLook.load(library, *entry)
        return self._title_look[1]

    @library_answer
    def title_look_offered(self):
        """Title Screen Look's choices here: Default, Auto, and each game whose addon carries its look."""
        table = game_table(self.library.game_id, 'TITLE_LOOKS', {}) if self.library else {}
        offered = ['default', 'auto']
        for game, (addon, spec) in table.items():
            if hasattr(self.library, 'addon_has') and self.library.addon_has(addon, spec):
                offered.append(game)
        return offered

    @staticmethod
    def _stop_sounds_but(*kept):
        """Stop every effect channel except those playing one of `kept`."""
        try:
            for index in range(pygame.mixer.get_num_channels()):
                channel = pygame.mixer.Channel(index)
                if not any(channel.get_sound() is sound for sound in kept):
                    channel.stop()
        except (AttributeError, pygame.error):
            pass

    def stop_menu_music(self):
        self.menu_fade = None
        self._menu_job = None               # (a song still decoding is dropped when it is done)
        if self.menu_sound is not None:
            self.menu_sound.stop()
            self.menu_sound = None

    def menu_music_changed(self, *, switched=False):
        """The Music switch (`switched`) or volume changed while the main menu shows. As `setMusicEnabled` /
        `doSoundManagerTransition` do: off fades the menu's music out over 1000 ms; on plays it again from the start,
        unless it is still fading, when the fade is cancelled and it plays on (playMusic of the same cue)."""
        if not self.state.music:
            if self.menu_sound is not None and self.menu_fade is None:
                self.menu_fade = pygame.time.get_ticks()
            return
        if self.menu_fade is not None:
            self.menu_fade = None
        elif switched:
            if self.shell is not None and self.screen == 'main':
                self.play_menu_music()
            return
        if self.menu_sound is not None:
            self.menu_sound.set_volume(self.state.music_volume / 100)

    def _fade_menu_music(self):
        """One frame of the Music switch's fade-out (linear, as `-[SHSSound getFadeLevel]`)."""
        if self.menu_fade is None or self.menu_sound is None:
            return
        level = 1 - (pygame.time.get_ticks() - self.menu_fade) / FADE_MS
        if level <= 0:
            self.stop_menu_music()
        else:
            self.menu_sound.set_volume(self.state.music_volume / 100 * level)

    def single_episode(self):
        """The one episode of an add-on game that has only one (User Test; owner, 2026-11-28), else None: its main menu has
        Play/Resume alone, which starts it, or with a save asks New Game or Continue (play_single)."""
        if self.game_view is None or self.library is None:
            return None
        keep = self.episode_filter()
        found = [record for record in self.library.episodes if keep(record)]
        return found[0] if len(found) == 1 else None

    def play_single(self, record):
        """Play/Resume in a one-episode game: the episode at once, or with a save the New Game / Continue popup alone
        (the picker drawn bare: no grid, no buttons); closing it goes back to the main menu."""
        self.refresh_saves()
        self.selected = self.state.selected = record['id']
        if record['id'] not in self.saved:
            self.enter_episode(resume=False)
            return
        picker = self.ensure_picker('tile')
        picker.enter(record['id'])
        picker.show_restore, picker.bare = False, True
        picker.selected, picker.popup = record['id'], record
        picker.forget_manual_save()                         # (F6: asked afresh: a game saved since it last opened)
        picker.popup_focus = ('continue', record['id']) if picker.keyboard else None
        zoom = self.shell is not None and self.screen == 'main' and self.shell.stage == 'main'
        self.show('picker')
        self.picker_zoom = 0 if zoom else PAUSE_OPEN_MS
        self.picker_back_ms, self.picker_back_layer, self.picker_under_window = PAUSE_OPEN_MS, None, False

    def open_picker(self, *, restore=True, style='tile', sorted_list=True, single=True):
        """The episode picker. `single`: a one-episode game's Play/Resume opens that episode alone (play_single); Data
        Management's tick lists pass False, as they list the episode to tick (v1.2.2 stress test: a one-episode game's Mark as Finished
        opened its New Game / Continue popup, and without a save would have started it)."""
        single = self.single_episode() if single else None
        if single is not None:
            self.play_single(single)                    # (a one-episode game has no lists)
            return
        self.refresh_saves()
        self.ensure_picker(style, sorted_list).enter(self.state.selected)
        self.picker.show_restore = restore
        zoom = self.shell is not None and self.screen == 'main' and self.shell.stage == 'main'
        self.show('picker')
        self.picker_zoom = 0 if zoom else PAUSE_OPEN_MS
        self.picker_back_ms, self.picker_back_layer, self.picker_under_window = PAUSE_OPEN_MS, None, False

    def end_menu_backdrop(self):
        # When an episode has ended: (the last frame dimmed sepia, whether it was Football Season), else None.
        if self.shell is None or not self.game.session.episode_ended:
            return None
        record = self.game.session.resources.record
        self.end_record = record['id']
        try:
            frame = self.game.snapshot(PICKER_FRAME, shaped=True)
        except (pygame.error, ValueError):
            return None
        dim = dark_mode.on() and self.game._story_skin() is None
        return HdPauseMenu.sepia(frame, dim=dim), record.get('builtin') == 'football-star'

    def offer_up_next(self):
        """The end menu's Up Next row (ROADMAP 3.80, up_next.py): the episode after the one that ended, unless the switch is
        off or there is none."""
        from .episode_picker import list_title
        from .up_next import UpNext, next_episode
        if not getattr(self.state, 'up_next', True):
            return
        try:
            ended = next((r for r in self.library.episodes if r['id'] == self.end_record), None)
            record = None if ended is None else next_episode(self.library, ended, self.episode_filter(), view=self.game_view,
                                                             finished=self.finished_ids())
            if record is not None:
                title = list_title(self.library, record, getattr(self.state, 'title_language', 'en'))
                self.shell.windows.up_next = UpNext(self.library, record, title, record['id'] in self.saved)
        except Exception:                           # (the window has its own rows: a list that can't be made costs only this one)
            logging.exception('Up Next could not be worked out')

    def leave_end_menu(self, *, picker=False, replay=False, style='tile', up_next=None):
        """The end-of-episode menu is done: back to the main menu, the picker, the same episode again, or the next one
        (`up_next`: from its saved game where it has one, paused as the picker's Continue is)."""
        if up_next is not None:
            self.game = None
            self.selected = up_next.record['id']
            self.enter_episode(resume=up_next.saved, paused=up_next.saved)
            return
        if replay and self.end_record:
            self.game = None
            self.selected = self.end_record
            self.enter_episode(resume=False)
        elif picker and self.picker_available() and self.single_episode() is None:
            self.show('main', remember=False)
            self.shell.main.away()
            self.open_picker(style=style)
        else:
            self.show('main', remember=False)

    app_screens = None              # this player's own screens in HD (desktop_app_hd.AppScreens), once drawn

    def app_options_open(self):
        """Whether the chooser's Options (desktop_app_hd.AppOptions) are on the screen."""
        return self.screen == 'options' and self.library is None and self.app_screens is not None
    buttons_in_frame = False        # `buttons` are in frame points (an HD app screen's), not the SD screens' 320 x 480

    def render_app(self):
        """An HD app screen (desktop_app_hd: the chooser, its Options, Bulk Import, Setup) and its card."""
        if self.app_screens is None:
            self.app_screens = AppScreens(self)
        canvas = self.app_screens.draw(self)
        self.present_frame(canvas, side_art=False)
        self.channel_note()
        self.buttons = (self.app_screens.buttons if self.ready or self.message or self.update_prompt
                        or self.can_cancel_job() and self.busy_shown() else [])
        self.buttons_in_frame = True
        with frame_log.section('flip'):
            flip_frame()

    def menu_wide(self):
        """Whether the menus are 4:3 (4:3 Layout; owner, 2026-11-28, reference/C25_43_MENUS_PLAN.md): a 4:3 game (an add-on
        game whose packs have 4:3 scene slices, BACKDROP_SLICES: Claire Hart's, User Test) opened from the chooser, its 4:3
        Layout on, and a window with room for a 4:3 frame at its full height, as its stories turn 4:3 (Desktop.wide_frame).
        Asked as each frame is drawn, so turning a phone or resizing the window switches it."""
        view = getattr(self, 'game_view', None)
        if view is None or self.shell is None or self.library is None or not getattr(self.state, 'ch_43', False):
            return False
        if not view['packs'] & frozenset(wide_scene_packs(self.library.game_id)):
            return False
        width, height = self.window.get_size()
        return frame_shape.has_wide_room((width, max(1, round(height * (1 - self.bottom_inset)))))

    def menu_frame(self):
        """shshd-runtime (General's Aspect Ratio): a menu's frame in points, 768 across and the frame's shape for the
        aspect ratio in this window (frame_shape.ratio), never shorter than HD's 1024. A screen drawn at this size
        fills the frame; one still drawn at 768 x 1024 is shown centred in it, as before (present_frame). A 4:3 game
        with room has the 4:3 frame (frame_shape.WIDE_MENU, menu_wide)."""
        if self.menu_wide():
            return frame_shape.WIDE_MENU
        shape = frame_shape.ratio(self.settings.aspect(self.fixed_window), self.window.get_size(), self.fixed_window)
        return PICKER_FRAME[0], max(PICKER_FRAME[1], round(PICKER_FRAME[0] / shape))

    frame_points = PICKER_FRAME     # the last canvas presented, in points (picker_point maps taps into it)
    top_inset = 0.                  # the share of the window's height a phone's status bar covers (platforms/android.py)

    def menu_top_pad(self, height):
        """Points at the top of a menu frame `height` points tall that a phone's status bar covers (none where the
        frame starts below it, and on a computer)."""
        width, window_h = self.window.get_size()
        if window_h <= 0 or width <= 0:
            return 0
        factor = min(width / self.frame_points[0], window_h / height)
        top = (window_h - height * factor) / 2
        return max(0, round((self.top_inset * window_h - top) / factor))

    bottom_inset = 0.               # ...and its navigation or gesture bar, at the bottom

    def menu_bottom_pad(self, height):
        """Points at the bottom of a menu frame `height` points tall that a phone's navigation or gesture bar covers (as
        menu_top_pad): the tile picker's buttons keep above them. The other menus have nothing that low."""
        width, window_h = self.window.get_size()
        if window_h <= 0 or width <= 0:
            return 0
        factor = min(width / self.frame_points[0], window_h / height)
        below = (window_h - height * factor) / 2
        return max(0, round((self.bottom_inset * window_h - below) / factor))

    def present_frame(self, canvas, *, side_art=True):
        """Show a canvas 768 points across (HD's 768 x 1024, or a taller one: menu_frame), fitted to the window (with
        the collage HD shows beside its frame: not beside an app screen, whose shell, if one is left, is a let-go
        library's)."""
        width, height = self.window.get_size()
        points = (PICKER_FRAME[0], round(PICKER_FRAME[0] * canvas.get_height() / canvas.get_width()))
        if canvas.get_width() > PICKER_FRAME[0] * S:
            points = (round(canvas.get_width() / S), round(canvas.get_height() / S))   # (a 4:3 menu: menu_wide)
        self.frame_points = points
        factor = min(width / points[0], height / points[1])
        size = max(1, round(points[0] * factor)), max(1, round(points[1] * factor))
        self.viewport = pygame.Rect((width - size[0]) // 2, (height - size[1]) // 2, *size)
        self.buttons = []
        with frame_log.section('backdrop'):
            # Only beside the frame (or above and below it): the canvas covers the rest, and on a phone the whole
            # window is several megapixels a frame.
            art = (self.shell.main.side_art((width, height))
                   if side_art and size != (width, height) and self.shell is not None else None)
            for strip in self._backdrop_strips(width, height):
                if art is not None:
                    self.window.blit(art, strip, strip)
                else:
                    self.window.fill((8, 12, 20), strip)
        with frame_log.section('present'):
            # Already the frame's size (Android draws at the HD frame's own resolution): no pass over its pixels.
            fitted = canvas if canvas.get_size() == size else pygame.transform.smoothscale(canvas, size)
            self.window.blit(fitted, self.viewport)

    test_channel = None
    _channel_note = None            # (the window's size, the drawing backend's Surface) -> channel_note's picture

    def channel_note(self):
        """While the test channel is on, every menu says so in its corner (audit TC-4; owner, 2026-12-28): a setting left on
        by mistake lets other programs on the device drive the app. Not in a story, whose screen is the story's."""
        if self.test_channel is None:
            return
        key = self.window.get_size(), pygame.Surface
        if self._channel_note is None or self._channel_note[0] != key:
            size = max(12, round(min(key[0]) / 40))
            text = pygame.font.Font(pygame.font.match_font('arial', bold=True), size).render('Test channel on', True, (255, 255, 255))
            note = pygame.Surface((text.get_width() + size, text.get_height() + size // 2), pygame.SRCALPHA)
            note.fill((176, 32, 32, 215))
            note.blit(text, (size // 2, size // 4))
            self._channel_note = key, note
        self.window.blit(self._channel_note[1], (0, 0))

    def _backdrop_strips(self, width, height):
        """The window's parts outside the frame's viewport (present_frame's): left and right of it, or above and below."""
        v = self.viewport
        strips = (pygame.Rect(0, 0, v.left, height), pygame.Rect(v.right, 0, width - v.right, height),
                  pygame.Rect(v.left, 0, v.width, v.top), pygame.Rect(v.left, v.bottom, v.width, height - v.bottom))
        return [strip for strip in strips if strip.width > 0 and strip.height > 0]

    def render_shell(self):
        canvas = self.shell.render()
        if self.can_cancel_job():
            rects = self.shell.windows.draw_prompt(HdShell.frame_area(canvas), self.busy_title(), self.progress_text, ('Cancel',))
            self.shell_prompt = [(rects[0], ('cancel_job',))]
        elif self.busy:
            # Only a Data Management job has a title of its own; the others (the first run's episode previews, an
            # import) are named here.
            self.shell.main.draw_busy(HdShell.frame_area(canvas), self.busy_title(),
                                      self.progress_text or 'Checking and copying your files. '
                                      'This can take a while: keep the app open.')
        elif self.message:
            # The prompt's card with an OK button: on a phone or an iPad there is no Escape or Enter to dismiss it
            # (the owner's g54 was left on "Added 53 episodes." with no way out).
            rects = self.shell.windows.draw_prompt(HdShell.frame_area(canvas), self.game_title, self.message, ('OK',))
            self.shell_prompt = [(rects[0], ('dismiss',))]
        elif self.update_prompt is not None:
            # Drawn by the shell's window renderer, which has each game's own footer buttons.
            text, labels, commands = update_offer(self)
            rects = self.shell.windows.draw_prompt(HdShell.frame_area(canvas), UPDATE_TITLE, text, labels)
            self.shell_prompt = list(zip(rects, commands))
            focused = next((rect for rect, command in self.shell_prompt if command == self.prompt_focus), None)
            if focused is not None:
                # (the keys' highlight, as the chooser's windows draw it)
                area = HdShell.frame_area(canvas)
                ring = pygame.Rect(focused).inflate(8, 8)
                pygame.draw.rect(area, (255, 214, 102), (ring.x * S, ring.y * S, ring.w * S, ring.h * S), 3 * S,
                                 border_radius=12 * S)
        self.present_frame(canvas)
        self.channel_note()
        with frame_log.section('flip'):
            flip_frame()

    def open_list(self):
        """The episode list on screen (a game's, or the chooser's), or None."""
        if self.screen == 'picker':
            return self.picker
        choice = getattr(getattr(self, 'app_screens', None), 'choice', None) if self.screen == 'choice' else None
        return None if choice is None else choice.picker

    def search_tick(self):
        """An episode list's search (desktop_episode_search): text input on while its field takes it, off under a message, a
        window or a job."""
        picker = Application.open_list(self)
        kept = vars(self).get('search_input')
        if kept is None:
            if getattr(picker, 'search', None) is None:
                return
            from .desktop_episode_search import SearchInput
            kept = self.search_input = SearchInput()
        shell = self.shell
        kept.tick(picker, bool(self.message or self.busy or self.update_prompt is not None
                               or (shell is not None and shell.overlay_active)))

    def search_command(self, command):
        """The open list's search button, field, x or on-screen key."""
        picker = Application.open_list(self)
        picker.search_command(command)
        if command == ('search',) and vars(self).get('search_input') is not None:
            self.search_input.again()

    def place_text_input(self, pages=None):
        """While a menu's field is up, where SDL is told its text is, as a story tells it (Desktop._sync_text_input): left at the
        window's corner, under a phone's status bar, Android moves the whole app down by the bar's height to show it (g54,
        2026-12-28); left where a story's box was, it could move it up under the keyboard."""
        area = getattr(self, 'viewport', None)
        if area is not None and (getattr(pages, 'entry', None) is not None
                                 or getattr(Application.open_list(self), 'search', None) is not None):
            pygame.key.set_text_input_rect(pygame.Rect(area.x + area.width // 10, area.y + area.height // 5,
                                                       area.width * 4 // 5, max(1, area.height // 20)))

    def open_name_pages(self):
        """Edit Names' pages (desktop_names.NamePages) once this game's menu has opened them, else None."""
        return getattr(getattr(self, 'shell', None), '__dict__', {}).get('_name_pages')

    def shell_event(self, event):
        shell = self.shell
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            shell.focus = shell.pause.state.focus = None         # the pointer takes over from the arrow keys
        pages = self.open_name_pages()
        if pages is not None and pages.event(event):
            return True                                          # (Edit Names' field)
        if event.type == pygame.KEYDOWN:
            command = shell.key(event.key)
            if command is not None and command[0] != 'pause_toggle':      # as a tap's (below)
                self._click_sound()
        elif event.type == pygame.MOUSEWHEEL:
            shell.wheel(event.y)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            shell.pointer_down(self.picker_point(event.pos))
        elif event.type == pygame.MOUSEMOTION and event.buttons[0]:
            shell.pointer_move(self.picker_point(event.pos))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            pressed = shell.pressed
            shell.pointer_up(self.picker_point(event.pos))
            # Switches and sliders do not click (`SHSWidgetMenu::buttonPressed` tags 10-12, `sliderChanged`).
            if pressed is not None and pressed[0] not in ('pause_slider', 'pause_scroll', 'pause_toggle'):
                self._click_sound()
        return True

    def show(self, screen, *, remember=True):
        if self.screen == 'episodes':
            self.episode_scroll = self.scroll
        self.transition_from = self.renderer.canvas.copy()
        self.transition_layer = self.renderer.layer.copy() if getattr(self.renderer, 'layer', None) is not None else None
        if self.screen == 'game' and self.game and self.game.pause_renderer is not None:
            self.transition_layer = self.game.pause_renderer.canvas.copy()
        self.transition_direction = 1 if remember else -1
        self.transition_zoom = self.screen in ('main', 'game') or screen == 'main'
        self.transition_source = self.screen
        if (self.screen == 'main' and screen != 'main' and self.shell is None
                and getattr(self.library, 'kind', 'apk') == 'apk'):
            self.main_exit_ms = 0
        elif screen == 'main':
            self.main_exit_ms = None
        if remember and screen != self.screen:
            self.history.append(self.screen)
        self.screen = screen
        self.scroll = self.episode_scroll if screen == 'episodes' else 0
        self.focus_index = 0
        self.focus = self.focus_command = None
        self.cancel_pointer()
        pygame.key.stop_text_input()
        self.transition_age = 0
        if screen == 'main':
            self.menu_age, self.intro = 0, False
            if self.shell is not None and self.shell.stage not in ('loading', 'sound', 'flash', 'episode'):
                self.shell.enter_main()
        self.buttons = []

    def picker_covered(self):
        """Whether the list on screen has a card over it: its info card, sort menu or New Game / Continue."""
        picker = Application.open_list(self)
        return bool(picker.alert or picker.popup)

    def back(self):
        if self.message:
            self.message = ''
        elif self.screen == 'main' and self.shell is not None:
            self.shell.back()
        elif self.screen == 'picker' and self.shell is not None and self.shell.overlay_active:
            self.shell.close_window()
        elif getattr(Application.open_list(self), 'search', None) is not None and not self.picker_covered():
            Application.open_list(self).close_search()  # (the search first, then the list)
        elif self.screen == 'picker' and self.choice_kind is not None:
            self.leave_choice()
        elif self.screen == 'picker' and getattr(self.picker, 'absent', False):
            self.leave_missing()
        elif self.app_options_open() and self.app_screens.options.step_back():
            pass                                        # a page, or a window, of the chooser's Options
        elif (self.screen == 'choice' and self.app_screens is not None and self.app_screens.choice is not None
                and (self.app_screens.choice.picker.alert is not None or self.app_screens.choice.picker.popup)):
            # An info card or the sort menu over the list: Escape (a controller's B) closes it first, as Enter does
            # (ROADMAP 3.74, 2026-12-17: B left the whole list)
            picker = self.app_screens.choice.picker
            picker.popup = None
            picker.close_alert()
        elif self.screen == 'choice' and self.app_screens is not None and self.app_screens.choice is not None:
            self.app_screens.leave_choice()
        elif self.screen == 'minigames' and self.app_screens is not None and self.app_screens.minigame_ask is not None:
            self.app_screens.minigame_ask = None        # (the question first, then the page)
        elif self.screen == 'minigames' and self.app_screens is not None and self.app_screens.minigame_view:
            self.app_screens.leave_minigames()          # (a list's page, then the one it's from)
        elif self.screen == 'browser' and self.browser_return is not None:
            self.leave_browser()
        elif self.history:
            screen = self.history.pop()
            self.show(screen, remember=False)
        elif self.library and self.screen != 'main':
            self.show('main', remember=False)
        elif self.screen in ('setup', 'bulk'):
            self.show_game_chooser()

    def _attempt(self, operation):
        try:
            return operation()
        except ERRORS as error:
            self.message = str(error)
            logging.warning('%s', error)

    # -- the safety net (safety.py) ----------------------------------------------------------------------------------

    raise_errors = False        # (the iOS self-test: an error there is the test's failure, not the player's message)
    caught = 0                  # errors the net has caught since the app started (the test channel's `state`)

    def guarded(self, where, work, *args, default=None):
        """A host's call into the app, `work(*args)`, which no error ends: it becomes a message, or stops the story on its
        "Playback paused" page. Returns `default` then. A frame's call that keeps failing gives up its screen for the
        game chooser, and at last the app (safety.RESCUE_AFTER, CLOSE_AFTER). `where` 'events' is one input, which the
        player may repeat at will: it never counts."""
        failing = self.__dict__.setdefault('_failing', {})
        try:
            result = work(*args)
        except Exception as error:
            if self.raise_errors:
                raise
            count = failing[where] = 1 if where == 'events' or self.busy else failing.get(where, 0) + 1
            if count > safety.CLOSE_AFTER:
                raise
            self._caught(where, error, count)
            return default
        failing.pop(where, None)
        return result

    def _caught(self, where, error, count):
        self.caught += 1
        # (the same error at each frame is one report, not sixty a second)
        report = (where, type(error).__name__, str(error))
        if report != self.__dict__.get('_reported'):
            self._reported = report
            logging.error('Caught in %s (%s): %s: %s', where, self.screen, *report[1:], exc_info=error)
        known = isinstance(error, ERRORS) and str(error)
        if count == safety.RESCUE_AFTER:
            self.rescue()
        elif self.screen == 'game' and self.game is not None:
            # (a picture that can't be drawn leaves the story itself whole: it can still be saved where it is)
            self.game.stop(str(error) if known else '', broken=not known and where != 'render')
        elif count < safety.RESCUE_AFTER:
            self.message = str(error) if known else safety.UNEXPECTED

    def rescue(self):
        """The screen can't be drawn, or its clock run: back to the game chooser, which needs no game's content."""
        logging.error('Giving up the %s screen', self.screen)
        if self.sync is not None:
            self.sync.stop()
            self.sync = None
        try:
            self.show_game_chooser()
        except Exception:                               # the library itself can't be let go of: without it, then
            logging.exception('The library could not be closed')
            self.game = self.library = self.shell = self.selected_game = self.game_view = None
            self.renderer = MenuRenderer()
            self.screen, self.history, self.transition_from = 'games', [], None
        self.message = safety.RESCUED

    def _click_sound(self):
        self.ui_sound('CLICK_SOUND')

    def play_buzz(self):
        """The vibration stand-in's buzz (vibration.py) at the Sound FX volume, while Sound is on (Sound's Simulated
        Vibration Sound; a device's own vibrator is General's Vibration)."""
        if not (self.audio and self.state.sound):
            return
        from .vibration import buzz_wav
        try:
            sound = pygame.mixer.Sound(file=BytesIO(buzz_wav()))
            sound.set_volume(self.state.sound_volume / 100)
            sound.play()
        except pygame.error as error:
            logging.warning('Vibration buzz cannot be played: %s', error)

    def ui_sound(self, name, *, volume=None, stop_others=False, when_idle=False):
        """Play the selected game's interface sound `name` (a profile attribute) from its base bank: at the Sound FX
        volume and only with Sound on, unless a `volume` of its own is given (the Music slider's preview)."""
        if not (self.audio and self.library and self.selected_game) or (volume is None and not self.state.sound):
            return
        if self.ui_sounds is None:
            self.ui_sounds = UiSounds()
        self.ui_sounds.play(self.library, getattr(GAMES[self.selected_game], name),
                            self.state.sound_volume / 100 if volume is None else volume,
                            stop_others=stop_others, when_idle=when_idle)

    def _sync_menu_music(self):
        if not self.audio:
            return
        enabled = bool(self.library and self.shell is None and self.state.music and self.screen != 'game'
                       and not self.paused_menu)
        token = (id(self.library), enabled)
        if token != self.menu_music_token:
            self.menu_music_token = token
            self.menu_music_loaded = self.menu_music_paused = False
            self.menu_music.stop()
            if enabled:
                try:
                    resource = GAMES[self.selected_game].MENU_MUSIC
                    self.menu_music.load(BytesIO(self.library.read_asset(resource)))
                    self.menu_music.play()
                    self.menu_music_loaded = True
                except (ContentError, pygame.error, OSError, ValueError) as error:
                    logging.warning('Menu music cannot be played: %s', error)
        paused = not self.active
        if self.menu_music_loaded and paused != self.menu_music_paused:
            self.menu_music_paused = paused
            if paused:
                self.menu_music.pause()
            else:
                self.menu_music.unpause()

    def start(self, *, resume=True, load_path=None, paused=False, arcade=None):
        """`paused`: the episode resumes under its pause menu (the picker's Continue), opened before its first music sync
        so the episode's cue waits for Resume. `arcade`: an Endless mini-game (arcade.GAMES' key) in place of the episode,
        `resume` its run left partway; or ('replay', key, state, title), a story's mini-game (replays.open_session)."""
        self.main_exit_ms = None
        self.picker_under_window = False                # "Delete Saved Game?" -> Yes: no slide back to the picker
        episode = self.selected
        if self.game and resume and not load_path and not arcade and self.game.session.resources.record['id'] == episode:
            self.game.menu_open = False
        else:
            if arcade:
                from . import arcade as endless
                if self.game is not None:
                    self.state.checkpoint(self.game.session)        # (a story left for Resume)
                if isinstance(arcade, tuple):
                    session = replays.open_session(self.library, *arcade[1:])
                    session.engine.strings.update(self.state.names_for(session.resources.record, session.resources))
                else:
                    session = endless.open_session(self.library, arcade, fresh=not resume)
            elif load_path:
                resources = self.library.open_episode(episode)
                resources.check_addons()
                session = Session.load(resources, load_path)
                self.state.adopt_carried(resources.record)
                session.earned_chapters = frozenset(self.state.chapter_trophies.get(resources.record['id'], ()))
                self.state.process.attach(session, restored=True)
                self.state.selected = episode
                self.state.persist()
            else:
                if episode in self.saves_waiting:
                    # (its saved game is still under the copy it replaced: begun again now, that would be set aside)
                    self.refresh_saves()
                    self.message = STORY_IN_USE if episode in self.saves_waiting else SAVE_BACK
                    return
                path, spare = self.state.resume_path(episode) if resume else None, None
                try:
                    session = self.state.session(episode, resume=resume)
                except NewerSaveError:
                    # A newer build's save (v1.1.1 check, 2026-11-22: it was set aside as corrupt): kept where it is, for
                    # that build, and said so; New Game is still there.
                    self.message = ('This saved game was made by a newer version of SHSHD Runtime. Update to continue '
                                    'it; the save is kept.')
                    return
                except FileInUse as error:
                    # Not damaged (it was set aside as corrupt, and Continue was gone; audit WIP-2).
                    logging.warning('%s', error)
                    self.message = STORY_IN_USE
                    return
                except SaveError:
                    if path is None:
                        raise
                    self.discard_unloadable_save(path)
                    # (another copy of the story opens in its place, and says so; owner, 2026-12-29: audit WIP-9)
                    found = self.state.spare_session(episode)
                    if found is None:
                        return
                    session, spare = self.state.session(episode, loaded=found[0]), SPARE_COPIES[found[1]]
                    self.message = ''
                    self._attempt(lambda: self.state.checkpoint(session))       # (a save of its own again, from now)
            # A fresh renderer per episode prevents local image IDs from
            # accidentally reusing the previous episode's cached artwork; the last episode's view and art leave the
            # renderers' method caches with it (episode_thumbnails.release_episode_caches).
            episode_thumbnails.release_episode_caches()
            if self.game is not None:
                # shshd-runtime: the left episode's game art goes now, and the player with it, at once: it sits in
                # reference cycles (its callbacks), which only a full collection frees, and held Josh's dance and the
                # leash cast meanwhile (the g54 at about 1 GB; owner, 2026-11-18).
                self.game.release_art()
                self.game = None
                import gc
                gc.collect()
            settings = getattr(self, 'settings', None)
            if settings is not None and self.selected_game in GAMES and not arcade:
                self._attempt(lambda: settings.set_last_game(self.chooser_key))       # Start In's Last Played
            if not arcade:
                self.note_played(session.resources.record['id'])                      # Recently Played (F3)
                self.remember_title_game(session.resources)                            # Title Screen Music's Auto
            self.game = Desktop(session, audio=self.audio, window=self.window, on_main_menu=self.return_to_menu,
                                names=None if arcade else self.state.names_for(session.resources.record, session.resources),
                                store=None if arcade else self.state.store_for(session.resources.record, session.resources),
                                vibration_enabled=self.state.vibration,
                                device_vibration_enabled=self.state.device_vibration,
                                episode_title=(session.resources.record['titles'][0] if isinstance(arcade, str)
                                               else self.state.title(session.resources.record)), on_menu_page=self.show)
            if not arcade and not load_path and spare:
                self.game.tell('Earlier Save', spare)
        arcade = plays_arcade(self.game)
        self.stop_menu_music()
        read = getattr(self.state, 'read_lines', None)
        if isinstance(read, dict) and not arcade and hasattr(self.game, 'use_read_lines'):
            # F4: the lines it shows are kept as read (Skip Ahead's Read Lines Only)
            self.game.use_read_lines(read.setdefault(self.game.session.resources.record['id'], set()))
        if not arcade:
            self.game.episode_title = self.state.title(self.game.session.resources.record)
        pygame.display.set_caption(self.game_title + ' — ' + self.game.episode_title)
        self.game.music_enabled, self.game.sound_enabled = self.state.music, self.state.sound
        self.game.vibration_enabled = self.state.vibration
        self.game.device_vibration_enabled = self.state.device_vibration
        self.game.url_opener = self.url_opener
        self.game.link_target, self.game.on_open_game = self.linked_game, self.open_linked_game      # (ROADMAP 3.67)
        self.game.fixed_window = self.fixed_window
        self.game.top_inset = getattr(self, 'top_inset', 0.)     # a phone's status bar over the frame's top (Host)
        self.game.bottom_inset = getattr(self, 'bottom_inset', 0.)   # ...and its navigation / gesture bar at the bottom
        self.game.pixels_per_point = getattr(self, 'pixels_per_point', None)    # the screen's (Host; None: unknown)
        if getattr(self, 'settings', None) is not None:         # (an Application a test built without __init__)
            self.game.aspect_ratio = self.settings.aspect(self.fixed_window)
        self.game.music_volume, self.game.sound_volume = self.state.music_volume / 100, self.state.sound_volume / 100
        self.game.choice_hints = self.state.choice_hints
        self.game.skip_minigames = self.state.skip_minigames
        self.game.skip_promos = self.state.skip_promos
        self.game.autoplay = self.state.autoplay
        self.game.autoplay_speed = getattr(self.state, 'autoplay_speed', 'normal')
        self.game.disable_choice_timer = self.state.disable_choice_timer
        self.game.controller_confirm = self.state.controller_confirm
        self.game.grid_controls = self.state.grid_controls
        self.game.text_animation = self.state.text_animation
        self.game.hd_backdrop = self.state.hd_backdrop
        self.game.side_panels_enabled = self.state.side_panels
        self.game.hires_portraits = self.state.hires_portraits
        self.game.ms3_characters = self.state.ms3_characters
        self.game.java_look = self.state.java_look
        self.game.brew_08_backgrounds = self.state.brew_08_backgrounds
        self.game.hollywood_art = self.state.hollywood_art
        self.game.dsi_backgrounds, self.game.dsi_pixels = self.state.dsi_backgrounds, self.state.dsi_pixels
        self.game.preferred_language = self.state.preferred_language
        self.game.dsi_language = self.state.dsi_language
        self.game.shs11_language = self.state.shs11_language
        self.game.story_language = self.state.story_language
        self.game.smartphone_music = self.state.smartphone_music
        self.game.word_grid_skin = self.state.word_grid_skin
        self.game.grids_as_memory = self.state.grids_as_memory
        self.game.skip_ahead = self.state.skip_ahead
        self.game.undo = self.state.undo
        self.game.show_read_lines = getattr(self.state, 'show_read_lines', False)      # (G2)
        self.game.story_corrections = getattr(self.state, 'story_corrections', True)  # (ROADMAP 3.61)
        self.game.restore_sd_scenes = getattr(self.state, 'restore_sd_scenes', True)
        self.game.show_picked_choices = getattr(self.state, 'show_picked_choices', False)
        self.game.show_unseen_counts = getattr(self.state, 'show_unseen_counts', False)       # (3.65 (2))
        self.game.shs11_seen_this_run = self.__dict__.setdefault('shs11_seen_this_run', set())     # (for as long as the app runs)
        self.game.ch_portraits, self.game.ch_backdrop = self.state.ch_portraits, self.state.ch_backdrop
        self.game.dim_backdrops = self.state.dim_backdrops
        self.game.ch_43 = getattr(self.state, 'ch_43', True)
        self.game.cast_couples = getattr(self.state, 'cast_couples', False)
        self.game.date_salvage = getattr(self.state, 'date_salvage', False)
        self.game.ch_dialogue = self.state.ch_dialogue
        self.game.sd_portraits = getattr(self.state, 'sd_portraits', 'off')
        self.game.show_trophies = getattr(self.state, 'show_trophies', 'earned')
        self.game.bonus_scenes = getattr(self.state, 'bonus_scenes', 'off')
        self.game.sd_tints = getattr(self.state, 'sd_tints', False)
        self.game.claire_powerups = getattr(self.state, 'claire_powerups', 'once')
        self.game.claire_round_style = getattr(self.state, 'claire_round_style', 'own')
        self.game.unlimited_hints = getattr(self.state, 'unlimited_hints', False)
        self.game.arena_minigames = self.state.arena_minigames
        self.game.arena_skin = self.state.arena_skin
        # The app's lock (string 271: "complete Football Season") is Football Star's; another episode's own tree is never locked.
        self.game.warp_unlocked = (self.state.warp_unlocked
                                   or self.game.session.resources.record.get('builtin') != 'football-star')
        self.game.on_settings = self.save_game_settings
        self.game.on_report = self.open_report
        self.game.active = self.active
        self.screen, self.history, self.focus = 'game', [], None
        self.autosave_age, self.unsaved_entry = 0, True                      # setAppMode(playing)
        self.game.screen_token = None
        pygame.key.stop_text_input()
        if self.game.session.episode_ended:
            self.return_to_menu()
            return
        self._sync_menu_music()
        if paused:
            self.resume_paused()
        self.game._sync_music()
        self.refresh_saves()

    def enter_episode(self, **options):
        """Start the selected episode from the HD menus behind the episode loading screen (HdShell.load_episode), or
        at once without them. `options` are start()'s. The picker, if it is showing, zooms out over the loading
        screen, and the menu's music fades out (over FADE_MS, as the Music switch's) rather than stopping."""
        if self.shell is None:
            self.start(**options)
            return
        picture = self.picker.draw(backdrop=False).copy() if self.screen == 'picker' and self.picker else None
        if self.menu_sound is not None and self.menu_fade is None:
            self.menu_fade = pygame.time.get_ticks()
        self._menu_job = None               # (a song not decoded yet never starts over the loading screen)
        self.shell.load_episode(lambda: self._enter_loaded(options), picture=picture)
        self.show('main', remember=False)

    def _enter_loaded(self, options):
        self._attempt(lambda: self.start(**options))
        if self.screen == 'main':
            if options.get('arcade'):
                self.leave_round(self.message)
                return
            self.shell.enter_main()     # it did not start (an unloadable save): the menu, with the message

    def resume_paused(self):
        """The original game resumes paused. The pause menu zooms open without gear sound."""
        self.game.open_pause(sound=False)
        self.skip_elapsed = True

    url_opener = None           # the host's own link opener (a mobile host's), or None for webbrowser
    fixed_window = False        # the host's window is its screen (a mobile host's): side panels never widen it
    skip_elapsed = False        # the next frame's time is not counted (see picker_command's Continue)
    autosaves_failed = 0        # automatic saves that failed since one last went in
    autosave_age = 0            # ms of play since the game was last saved (`SHSEngine +0x649d0`)
    unsaved_entry = False       # the game has not been saved since it was entered (`SHSEngine +0x649ce`)

    def autosave(self, *, screenshot=False, only_if_unsaved=False):
        """The app's own saving: every 60 s of play (`onTick`), and once when the app is left (`onExit`, from
        `applicationWillResignActive:` and `applicationWillTerminate:`, only while `+0x649ce` is set, which entering the game sets
        and this clears). Returns the saved path or None; a failure is logged, and the second in a row shown."""
        if only_if_unsaved:
            if not self.unsaved_entry:
                return None             # (nothing saved: the minute runs on. It started over at each switch of windows)
            self.unsaved_entry = False
        self.autosave_age = 0
        session = self.game.session if self.game else None
        if (session is None or session.episode_ended or session.pending is None or plays_arcade(self.game)
                or getattr(session, 'broken', False) is True):
            return None
        try:
            # (as the app is left; each minute's on a computer too: about 10 ms, which a phone would show)
            path = self.state.checkpoint(session, check=screenshot or not self.fixed_window)
            if screenshot:
                if isinstance(self.state.save_refused, str):
                    self.game.tell('Not Saved', self.state.save_refused)
                self.save_screenshot()
            self.refresh_saves(only=session.resources.record['id'])     # (its own save alone changed)
            self.autosaves_failed = 0
            return path
        except ERRORS as error:
            logging.warning('Automatic save failed: %s', error)
        except Exception:                               # (the story itself goes on: the next minute tries again)
            logging.exception('Automatic save failed')
        # One failure may pass (a virus scanner holding the file); from the second in a row, each minute, the player is told.
        self.autosaves_failed += 1
        if self.autosaves_failed > 1:
            self.game._notice(AUTOSAVE_FAILED)
        return None

    def minigame_playing(self):
        """Whether the story is in a minigame (AUTOSAVE_HELD), whose frames a save would stall."""
        session = self.game.session if self.game else None
        pending = session.pending if session is not None else None
        return pending is not None and pending.name in AUTOSAVE_HELD

    def discard_unloadable_save(self, path):
        """`SHSEngine::onTick`, a load that fails (`loadGame` result 1): the save file is deleted and the error dialog "Save file was
        corrupt. Save file could not be loaded. Deleting save file." (string 228) is shown at the episode menu. The file is kept
        beside as `.corrupt` here rather than deleted, so a fault in this loader cannot cost a player their game."""
        try:
            path.replace(path.with_name(path.name + '.corrupt'))
        except OSError as error:
            logging.warning('Could not set aside the unloadable save %s: %s', path, error)
        try:
            from .menu import MenuStrings
            self.message = MenuStrings.parse(self.library.hd_raw_resource(15))[228]
        except (AttributeError, ContentError, ValueError, IndexError, TypeError):
            self.message = 'Save file was corrupt. Save file could not be loaded. Deleting save file.'
        self.refresh_saves()

    def save_game_settings(self):
        """The in-game pause menu's music / sound switches are the same host options as the main menu's."""
        self.state.music, self.state.sound = self.game.music_enabled, self.game.sound_enabled
        self.state.controller_confirm = self.game.controller_confirm
        self.state.grid_controls = self.game.grid_controls
        self.state.text_animation = getattr(self.game, 'text_animation', getattr(self.state, 'text_animation', 'letters'))
        self.state.vibration = self.game.vibration_enabled
        self.state.device_vibration = self.game.device_vibration_enabled
        self.state.choice_hints = self.game.choice_hints
        self.state.skip_minigames = self.game.skip_minigames
        self.state.skip_promos = getattr(self.game, 'skip_promos', getattr(self.state, 'skip_promos', []))
        self.state.autoplay = self.game.autoplay
        self.state.autoplay_speed = getattr(self.game, 'autoplay_speed', getattr(self.state, 'autoplay_speed', 'normal'))
        self.state.limited_animations = ui_motion.reduced()    # (the pause menu's switch sets it: desktop.Desktop)
        self.state.dark_mode = dark_mode.on()                   # (the same)
        self.state.text_size = text_size.size()
        self.state.menu_text_size = menu_text.size()
        self.state.disable_choice_timer = self.game.disable_choice_timer
        self.state.hd_backdrop = self.game.hd_backdrop
        self.state.side_panels = getattr(self.game, 'side_panels_enabled', getattr(self.state, 'side_panels', True))
        self.state.hires_portraits = self.game.hires_portraits
        self.state.ms3_characters = self.game.ms3_characters
        self.state.java_look = self.game.java_look
        self.state.brew_08_backgrounds = self.game.brew_08_backgrounds
        self.state.hollywood_art = self.game.hollywood_art
        self.state.dsi_backgrounds, self.state.dsi_pixels = self.game.dsi_backgrounds, self.game.dsi_pixels
        if hasattr(self.game, 'preferred_language'):
            self.state.preferred_language = self.game.preferred_language
        self.state.smartphone_music = self.game.smartphone_music
        self.state.word_grid_skin = self.game.word_grid_skin
        self.state.grids_as_memory = self.game.grids_as_memory
        self.state.skip_ahead = self.game.skip_ahead
        self.state.undo = self.game.undo
        self.state.show_read_lines = getattr(self.game, 'show_read_lines', False)
        self.state.story_corrections = getattr(self.game, 'story_corrections', True)
        self.state.restore_sd_scenes = getattr(self.game, 'restore_sd_scenes', True)
        self.state.show_picked_choices = getattr(self.game, 'show_picked_choices', False)
        self.state.show_unseen_counts = getattr(self.game, 'show_unseen_counts', False)
        self.state.ch_portraits, self.state.ch_backdrop = self.game.ch_portraits, self.game.ch_backdrop
        self.state.dim_backdrops = self.game.dim_backdrops
        self.state.ch_43 = getattr(self.game, 'ch_43', True)
        self.state.cast_couples = getattr(self.game, 'cast_couples', False)
        self.state.date_salvage = getattr(self.game, 'date_salvage', False)
        self.state.ch_dialogue = self.game.ch_dialogue
        self.state.sd_portraits = getattr(self.game, 'sd_portraits', 'off')
        self.state.show_trophies = getattr(self.game, 'show_trophies', 'earned')
        self.state.bonus_scenes = getattr(self.game, 'bonus_scenes', 'off')
        self.state.sd_tints = getattr(self.game, 'sd_tints', False)
        self.state.claire_powerups = getattr(self.game, 'claire_powerups', 'once')
        self.state.claire_round_style = getattr(self.game, 'claire_round_style', 'own')
        self.state.unlimited_hints = getattr(self.game, 'unlimited_hints', False)
        self.state.arena_minigames = self.game.arena_minigames
        self.state.arena_skin = self.game.arena_skin
        self.state.music_volume = round(self.game.music_volume * 100)
        self.state.sound_volume = round(self.game.sound_volume * 100)
        try:
            self.state.persist()
            if self.game.aspect_ratio != self.settings.aspect(self.fixed_window):
                self.settings.set_aspect_ratio(self.game.aspect_ratio)     # the pause menu's General: this device's own
                self.shape_window()
        except OSError as error:            # (a full disk stopped the story: the option holds until the app closes)
            logging.warning('Could not save the options: %s', error)
            self.game._notice(NOT_SAVED)

    def unlock_warp_if_football_finished(self):
        """`SHSEngine::invokeEndOfGameMenu`: at the end of the episode with id 0 (Football Season) the tree's lock (+0x6490a) is cleared,
        for good (it is one of the saved options), and the notice saying so is due (+0x6490b: `setAppMode` shows menu 29
        when the main menu next comes up, show_warp_notice)."""
        record = self.game.session.resources.record
        if (self.game.session.episode_exited and record.get('builtin') == 'football-star' and not self.state.warp_unlocked):
            self.state.warp_unlocked = True
            self._attempt(self.state.persist)
            self.warp_notice_due = True

    warp_notice_due = False         # Football Season unlocked warping: its notice waits for the main menu

    def warp_lock_offered(self):
        """Whether the main menu's Extras offers Unlock Warping (not a story's: owner, 2026-10-29): SHS's library (it has
        Football Season) with warping still locked."""
        return (self.state is not None and not self.state.warp_unlocked and self.library is not None
                and any(record.get('builtin') == 'football-star' for record in self.library.episodes))

    def unlock_warp(self):
        """Extras' Unlock Warping: the lock Football Season clears, cleared now (the caller shows menu 29). False when
        there was none."""
        if not self.warp_lock_offered():
            return False
        self.state.warp_unlocked = True
        self._attempt(self.state.persist)
        self.warp_notice_due = False
        return True

    save_notice_due = None          # what to say of a story's save that would not load again, once the main menu is up

    def show_save_notice(self):
        """The notice a story left without a save of its place is due (MenuState.save_refused)."""
        shell = self.shell
        if (self.save_notice_due and self.screen == 'main' and shell is not None and shell.stage == 'main'
                and not shell.overlay_active and not shell.pause_open and not shell.fading):
            text, self.save_notice_due = self.save_notice_due, None
            shell.notify('Not Saved', text)

    def show_warp_notice(self):
        """The notice Football Season's unlock left due, once the main menu is up with nothing over it."""
        shell = self.shell
        if (self.warp_notice_due and self.screen == 'main' and shell is not None and shell.stage == 'main'
                and not shell.overlay_active and not shell.pause_open and not shell.fading):
            self.warp_notice_due = False
            shell.open_window(WARP_UNLOCKED_MENU)

    def drop_game(self):
        """Let go of the story left for the main menu (ended, or its save deleted or replaced). Its view and art leave
        the story classes' method caches with it (episode_thumbnails.release_episode_caches): a cached call keeps its
        renderer, and each renderer its Desktop, so they otherwise stayed until the next episode started (the g54,
        2026-11-29: ~450 MB resident after User Test ended, the libc heap's 372 MB of it)."""
        if self.game is None:
            return
        self.game = None
        episode_thumbnails.release_episode_caches()

    def _leave_stopped(self):
        """Main Menu from a story an error stopped: it is let go, not kept for Resume, so Continue opens its last save
        afresh and not the same stopped page. Nothing is drawn or photographed on the way: that may be what failed."""
        arcade = plays_arcade(self.game)
        if self.audio:
            pygame.mixer.music.stop()
            pygame.mixer.stop()
        self.game.active = False
        try:
            self.game.release_art()
        except Exception:
            logging.exception('The stopped story could not let go of its art')
        self.drop_game()
        if arcade:
            self.leave_round()
            return
        self.history = []
        self.show('main', remember=False)
        if self.shell is not None and self.shell.stage != 'flash':
            self.play_menu_music()
        self.refresh_saves()
        pygame.display.set_caption(self.game_title)

    def return_to_menu(self, pause_box=None):
        if isinstance(getattr(self.game, 'error', None), str):
            session = self.game.session
            whole = (getattr(session, 'broken', False) is not True and session.pending is not None
                     and not session.episode_ended and not plays_arcade(self.game))
            if not whole or self._attempt(lambda: self.state.checkpoint(session)) is not None:
                self._leave_stopped()
                return                          # (else the save failed, a full disk: the live story is kept, as below)
        # The menu's song the pause menu was playing carries on in the main menu (Desktop.take_pause_song). It is taken
        # first: anything that renders the game now (the screenshot, the music sync) would start fading it, since the
        # pause menu has closed.
        kept = self.game.take_pause_song() if self.audio and not self.game.session.episode_ended else None
        arcade = plays_arcade(self.game)
        if not arcade:
            self.unlock_warp_if_football_finished()
            self.mark_finished()
        # Keep the live session even if a filesystem error prevents a checkpoint.
        if self.game.session.engine.word_grid:
            self.game.session.grid_pointer('cancel')
        end = None if arcade else self.end_menu_backdrop()
        checkpoint = None if arcade else self._attempt(lambda: self.state.checkpoint(self.game.session))
        refused = self.state.save_refused if checkpoint is not None else None
        self.save_screenshot()
        # A live session retains its mixer stream and playhead through menu
        # navigation. A fresh Desktop or explicit save load selects a new cue.
        self.game.active = False
        self.game.release_art()                 # (a game left for Resume draws them again if it's resumed)
        if not self.game.session.episode_ended:
            self.game._sync_music()
        if self.audio:
            sounds = self.game.ui_sounds
            clicks = ([channel.get_sound() for channel in sounds.channels]
                      if self.game.session.episode_ended and sounds.playing() else [])
            if kept is not None:
                self._stop_sounds_but(kept)
            elif clicks:
                # The tap that ended the episode (CoD's message panel Continue) keeps its click; the story's own
                # effects stop.
                self._stop_sounds_but(*clicks)
            else:
                pygame.mixer.stop()
        self.game.menu_open = False
        if self.game.session.episode_ended:
            # Completed sessions cannot resume. The terminal automatic save
            # masks older progress without deleting the player's manual slot.
            if self.audio:
                pygame.mixer.music.stop()
            if checkpoint is not None:
                self.drop_game()
        if arcade:
            if self.audio:
                pygame.mixer.music.stop()
            self.drop_game()                    # (nothing to resume in place: the run is kept at its round's start)
            self.leave_round()
            return
        self.history = []
        self.show('main', remember=False)
        if self.game is not None:
            self.game.release_pictures()
        if end is not None:
            self.shell.show_end_menu(*end)
        elif pause_box is not None and self.shell is not None:
            self.shell.zoom_out(pause_box)
        if isinstance(refused, str) and end is None:
            self.save_notice_due = refused
            if self.shell is None:
                self.message, self.save_notice_due = refused, None
        if kept is not None and self.shell is not None:
            self.stop_menu_music()
            self.menu_sound = kept
        elif self.shell is not None and self.shell.stage != 'flash':
            self.play_menu_music()
        self.refresh_saves()
        if end is not None:
            self.offer_up_next()
        pygame.display.set_caption(self.game_title)

    def browse(self, kind, target=None):
        """Choose files: on a phone with its own picker, else the player's file browser. `target`: where Add Content from the
        chooser puts them (import_target). Each request names its own: a phone's picker says nothing when it is
        cancelled, and the next import went where the cancelled one was meant to (audit MENU-7)."""
        self.import_target = target
        if self.file_picker is not None:
            pygame.key.stop_text_input()
            self.file_picker(kind)
            return
        self.browser_kind = kind
        if self.screen != 'browser':
            self.browser_return = (self.screen, self.open_page())
        self.show('browser')
        self.read_folder(self.folder)

    browser_return = None           # (screen, its open Options page or None) the file browser was opened from

    def open_page(self):
        """The Options page open on this screen (the HD menu's options card, the chooser's Options), or None."""
        if self.screen == 'main' and self.shell is not None and self.shell.pause_open:
            return self.shell.pause.state.screen
        if self.app_options_open():
            return self.app_screens.options.menu.state.screen
        return None

    def leave_browser(self):
        """Back from the file browser: to the screen it was opened from, on the Options page that was open there (Data
        Management's Episodes for Add Episodes, owner 2026-10-30), not the bare main menu."""
        screen, page = self.browser_return
        self.browser_return = None
        self.import_target = None                       # (a pick left unmade: the next import goes where it always did)
        if self.history and self.history[-1] == screen:
            self.history.pop()
        if screen == 'options' and page is not None and self.library is None and self.app_screens is not None:
            self.app_screens.options.next_screen = page
        self.show(screen, remember=False)
        if screen == 'main' and page is not None and self.shell is not None:
            self.shell.activate(('options',))           # the main menu's entry closed the card: open it on the page
            self.shell.pause.open(page)

    def read_folder(self, folder):
        folder = Path(folder).expanduser().resolve()
        extensions = ({'.apk', '.ipa'} if self.browser_kind == 'apk' else {'.apk'}
                      if self.browser_kind == 'music_apk' else {'.exp', '.zip', '.rar', *FONT_SUFFIXES} if self.browser_kind == 'episodes'
                      else set(ARCHIVE_SUFFIXES) if self.browser_kind == 'bulk' else set())
        if self.browser_kind == 'episodes' and self.library is None and self.import_target == self.SORT_CONTENT:
            extensions -= set(FONT_SUFFIXES)            # (the chooser's Add Content: fonts are each game's own)
        catalog_name = GAMES[self.selected_game].CATALOG_FILENAME if self.selected_game else None
        # The game's catalog, and its store listing (CoD's mtxprods, SHS's descriptions), which Add Content takes
        # (content._store_listing); from the chooser, either game's.
        sidecars = {catalog_name, getattr(GAMES[self.selected_game], 'STORE_FILENAME', None)} - {None} \
            if self.selected_game else {getattr(game, 'STORE_FILENAME', None) for game in GAMES.values()} - {None}
        files = [p for p in folder.iterdir() if not p.name.startswith('.')
                 and (p.is_dir() or p.suffix.lower() in extensions
                      or (self.browser_kind == 'episodes' and p.name.lower() in sidecars))]
        # Existing hidden content libraries are useful in the library picker.
        if self.browser_kind == 'library':
            files.extend(p for p in folder.iterdir() if p.name.startswith('.')
                         and p.is_dir() and (p / 'library.json').is_file())
        self.files = sorted(files, key=lambda p: (not p.is_dir(), p.name.casefold()))
        self.folder, self.path_text, self.scroll = folder, str(folder), 0
        keys = self.focus == 'buttons'
        self.focus = None
        pygame.key.stop_text_input()
        if keys:                        # (a folder opened with the keys or a controller: the highlight on its first row)
            self.focus = 'buttons'
            self.focus_command = ('file', self.files[0]) if self.files else ('up',)

    import_target = None            # a game whose library Add Content imports into from the chooser (a missing game's list)
    SORT_CONTENT = 'sort'           # ...or the chooser's Data Management Add Content: each file to its game (sort_content)

    def sort_content(self, paths):
        """The game chooser's Add Content (owner, 2026-11-28; C2_DECISIONS.md third pass 4): each .exp among `paths`
        (ZIPs and RARs too) sorted to SHS's or CoD's library on a job (content_routing), the player asked which game any
        it can't place is for, then each game's added to its library; a game with no library yet is skipped and the
        notice says so."""
        import shutil
        import tempfile
        from .content_routing import held_addons, sort_content
        games = self.games_with_libraries()
        if not games:
            raise ContentError('Import Surviving High School or Cause of Death first.')
        held = held_addons({game: self.library_path(game) for game in games})
        parent = self.library_path(games[0]).parent
        for old in parent.glob('.add-content-*'):         # (one left by a question closed with Back, or a crash)
            shutil.rmtree(old, ignore_errors=True)
        stage = Path(tempfile.mkdtemp(prefix='.add-content-', dir=parent))

        def job(_):
            try:
                return sort_content(paths, stage, held, self.report_progress)
            except BaseException:
                shutil.rmtree(stage, ignore_errors=True)
                raise

        if self.screen == 'browser' and self.browser_return is not None:
            self.leave_browser()
        choice = getattr(self.app_screens, 'choice', None)
        if choice is not None and choice.kind == 'missing':
            self.app_screens.leave_choice()             # (Missing Episodes' Add Content: its list is of before; ROADMAP 3.90)
        self.start_data_job('Sorting Content', job, lambda found: self.place_content(stage, found))

    def place_content(self, stage, found):
        """After sort_content's job: ask which game the files it couldn't place are for (only games with a library;
        or Skip), then add each game's."""
        unknown = found.pop(None, [])
        options = getattr(getattr(self, 'app_screens', None), 'options', None)
        games = self.games_with_libraries()
        if not unknown or options is None or not games:
            self.add_sorted_content(stage, found, skipped=len(unknown))
            return
        names = [path.name for path in unknown]
        listed = ', '.join(names[:3]) + (f' and {len(names) - 3} more' if len(names) > 3 else '')
        text = (f'{listed} {"isn’t" if len(names) == 1 else "aren’t"} from a game this app recognises (a Creator story, '
                f'say). Which game {"is it" if len(names) == 1 else "are they"} for?')

        def into(game):
            return lambda: self.add_sorted_content(stage, dict(found, **{game: found.get(game, []) + unknown}))
        options.ask = ('Which Game?', text, ('Skip',) + tuple(GAMES[game].TITLE for game in games),
                       (lambda: self.add_sorted_content(stage, found, skipped=len(unknown)),)
                       + tuple(into(game) for game in games))

    def add_sorted_content(self, stage, found, skipped=0):
        """Each game's sorted files added to its library on a job, the staging folder removed after; the notice says what
        went where, and what was skipped (no library for its game, or left unplaced)."""
        import shutil
        games = self.games_with_libraries()
        missing = {game: paths for game, paths in found.items() if paths and game not in games}

        def job(_):
            added, kept, listings = {}, 0, []
            try:
                for game in games:
                    paths = found.get(game)
                    if not paths:
                        continue
                    with self.opened_library(game) as (library, _state):
                        # (an older copy with a saved game stays beside the new one: each game's own Add Content asks)
                        added[game] = library.add_episodes(paths, replace_saved=False)
                        kept += len(getattr(library, 'last_kept', ()))
                        if getattr(library, 'last_store_added', False):
                            listings.append(game)
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            return {game: count for game, count in added.items() if count or game not in listings}, kept, listings

        def done(result):
            added, kept, listings = result
            parts = [f'Added {count} file{"s" if count != 1 else ""} to {GAMES[game].TITLE}.' if count
                     else f'Nothing new for {GAMES[game].TITLE}: it has them already.' for game, count in added.items()]
            parts += [f'Added episode descriptions to {GAMES[game].TITLE}.' for game in listings]
            if not (parts or missing or skipped):
                parts.append('Nothing new to add.')
            for game, paths in missing.items():
                parts.append(f'Skipped {len(paths)} for {GAMES[game].TITLE}: import that game first.')
            if skipped:
                parts.append(f'Skipped {skipped} not placed.')
            self._chooser_games = None              # (the chooser's icons follow what came)
            self.message = ' '.join(parts) + kept_text(kept)
        self.start_data_job('Adding Content', job, done)

    def import_paths(self, paths):
        if self.busy:
            return
        paths = [Path(p).expanduser() for p in paths]
        target, self.import_target = self.import_target, None
        if target == self.BACKUP or len(paths) == 1 and paths[0].suffix.lower() == '.zip':
            if len(paths) == 1 and self.take_backup(paths[0], target == self.BACKUP):
                return
            if target == self.BACKUP:
                raise ContentError('Choose one progress backup (a .zip that Back Up Progress made).')
        if self.library is None and target == self.SORT_CONTENT:
            self.sort_content(paths)
            return
        if self.library is None and target in GAMES:
            # The chooser's Add Content, from a game whose add-on is missing (owner, 2026-11-28): into that game's
            # library as a job, then back to the chooser, where the game now has its icon.
            def job(_):
                with self.opened_library(target) as (library, state):
                    # (an older copy with a saved game stays beside the new one, as sort_content's do: nothing here can
                    # ask, and the question ended the import; audit REL-8)
                    return library.add_episodes(paths, replace_saved=False), len(getattr(library, 'last_kept', ()))

            def done(result):
                added, kept = result
                if self.app_screens is not None and self.app_screens.choice is not None:
                    self.app_screens.leave_choice()
                self.message = f'Added {added} file{"s" if added != 1 else ""} to {GAMES[target].TITLE}.{kept_text(kept)}'
            if self.screen == 'browser' and self.browser_return is not None:
                self.leave_browser()
            self.start_data_job('Adding Content', job, done)
            return
        # One .zip/.rar while no library is open is a bulk import (both games); with a library open, archives are
        # that library's episodes as before.
        if self.library is None and len(paths) == 1 and paths[0].suffix.lower() in ARCHIVE_SUFFIXES:
            self.start_bulk(paths[0], self.selected_game)
            return
        if self.library is None and paths and all(path.suffix.lower() == '.exp' for path in paths):
            raise ContentError(add_content_text(paths[0].name if len(paths) == 1 else f'This choice of {len(paths)} files',
                                                bool(self.games_with_libraries())))
        if getattr(self, 'screen', None) == 'bulk':
            raise ContentError('Choose the one .zip or .rar file that holds your games.')
        if self.selected_game is None:
            raise ContentError('Choose SHS or Cause of Death before importing that game’s files.')
        paths = [Path(p).expanduser() for p in paths]
        if not self.library:
            ipas = [p for p in paths if p.suffix.lower() == '.ipa']
            apks = [p for p in paths if p.suffix.lower() == '.apk']
            if len(ipas) > 1 or len(apks) > 1 or not (ipas or apks):
                raise ContentError('Choose one APK or IPA. An IPA can also include one APK for missing music.')
            if not takes_import(self.directory):
                raise ContentError(FOLDER_TAKEN.format(self.directory))
            source = ipas[0] if ipas else apks[0]
            music_apk = apks[0] if ipas and apks else None
            episodes = [p for p in paths if p not in ipas + apks]
            self.job_kind = 'library'
            self.job = self.executor.submit(import_game, source, episodes, self.directory,
                                            music_apk=music_apk, game=self.selected_game, progress=self.report_progress,
                                            leftovers=True)     # (of a library deleted here: audit WIP-12)
        elif any(p.suffix.lower() == '.apk' for p in paths):
            if len(paths) != 1:
                raise ContentError('Add one music APK at a time; add episode files separately.')
            self.job_kind = 'music'
            self.job = self.executor.submit(self.library.add_music_apk, paths[0])
        else:
            self.add_episode_files(paths)
        self.focus = None
        self.cancel_pointer()
        pygame.key.stop_text_input()

    def flush_drops(self):
        if self.dropped_files and not self.busy and not self.dropping:
            paths, self.dropped_files = self.dropped_files, []
            self._attempt(lambda: self.import_paths(paths))

    def command(self, command):
        kind = command[0]
        self.cancel_pointer()
        if kind == 'cancel_job':
            if self.reaching_round():
                self.round_stop.set()
            elif self.can_cancel_job():
                self.sync.cancel()
            return
        if self.busy or Application.main_rows_leaving(self):
            return
        if self.update_prompt is not None and kind not in ('update_yes', 'update_no', 'back'):
            return
        if kind == 'dismiss':
            self.message = ''
            return
        self._click_sound()
        def perform():
            if kind == 'back':
                if self.update_prompt is not None:
                    self.dismiss_update()
                else:
                    self.back()
            elif kind in ('update_yes', 'update_no'):
                release = self.update_prompt
                self.dismiss_update()
                if release is not None and kind == 'update_yes' and opens_page(self):
                    # Yes: the release page in the browser, then the game closes as it would from the window's close
                    # button (run() ends and close() checkpoints as usual). Android's app stays open behind the page.
                    # With no browser to open, the message with the address stays up instead (audit MENU-6).
                    if self.open_url(release.url):
                        self.quit_requested = self.quit_requested or self.can_quit
            elif kind == 'choose_game':
                self.choose_game(command[1])
            elif kind == 'bulk':
                self.show_bulk()
            elif kind == 'switch_games':
                self.switch_games()
            elif kind == 'all_games':
                self.show('allgames')                   # the chooser's All Games (owner, 2026-11-28)
            elif kind == 'all_episodes' and self.app_screens is not None:
                self.app_screens.open_all_episodes()    # the chooser's All Episodes (ROADMAP 3.68)
            elif kind == 'mini_games' and mini_games.offered():
                if self.app_screens is not None:
                    self.app_screens.minigame_view, self.app_screens.minigame_scrolls = (), {}
                self.show('minigames')                  # the chooser's Mini-Games (ROADMAP 3.81)
            elif kind == 'mini_page' and self.app_screens is not None:
                self.app_screens.open_minigames(*command[1:])
            elif kind == 'play_replay':
                self.start_replay(*command[1:])
            elif kind == 'random_round' and self.app_screens is not None:
                self.start_random_round(command[1])
            elif kind == 'mini_game' and self.app_screens is not None:
                self.app_screens.press_minigame(command[1])
            elif kind == 'reset_mini_games' and self.app_screens is not None:
                if len(command) > 1:
                    self.reset_minigames()
                else:
                    self.app_screens.ask_minigame('reset')
            elif kind == 'play_mini_game':
                self.start_minigame(command[1], fresh=command[2])
            elif kind == 'missing_game' and self.app_screens is not None:
                self.app_screens.open_missing(command[1])
            elif kind == 'episodes':
                self.scope, self.query = command[1], ''
                self.episode_scroll = self.scroll = 0
                self.refresh_saves()
                if self.picker_available():
                    self.ensure_picker().enter(self.state.selected)
                    self.show('picker')
                else:
                    self.show('episodes')
            elif kind == 'episode':
                self.selected = command[1]
                self.show('episode')
            elif kind in ('options', 'help', 'library', 'restart', 'title_languages', 'cheats', 'skip_promos'):
                self.show(kind)
            elif kind == 'promo':
                # SD's Skip Promos page: a kind switched (promo_lines.KINDS), kept as the other preferences are.
                from .promo_lines import KIND_KEYS, toggled
                if command[1] not in KIND_KEYS:
                    raise ValueError('Unknown promo kind')
                previous = self.state.skip_promos
                self.state.skip_promos = toggled(previous, command[1])
                try:
                    self.state.persist()
                except OSError:
                    self.state.skip_promos = previous
                    raise
                if self.game:
                    self.game.skip_promos = self.state.skip_promos
            elif kind == 'title_language':
                language = command[1]
                if language not in TITLE_LANGUAGES:
                    raise ValueError('Unsupported episode title language')
                previous = self.state.preferred_language
                self.state.preferred_language = language     # (SD: Preferred Language, its titles alone)
                try:
                    self.state.persist()
                except OSError:
                    self.state.preferred_language = previous
                    raise
                self.episode_scroll = self.scroll = 0
            elif kind == 'start':
                self.start(resume=command[1])
            elif kind == 'project':
                self.open_url(PROJECT_URL)
            elif kind == 'toggle_updates':
                self.set_update_check(not self.settings.check_for_updates)
            elif kind == 'toggle':
                key = command[1]
                if key not in ('music', 'sound', 'vibration', 'device_vibration', 'choice_hints', 'skip_minigames',
                               'skip_ad_intros', 'autoplay', 'limited_animations', 'dark_mode', 'disable_choice_timer',
                               'hires_portraits', 'ms3_characters', 'java_look', 'smartphone_music', 'word_grid_skin', 'grids_as_memory', 'skip_ahead', 'show_read_lines', 'story_corrections', 'restore_sd_scenes', 'show_picked_choices', 'show_unseen_counts', 'undo', 'ch_portraits', 'sd_tints',
                               'dim_backdrops', 'ch_43', 'cast_couples', 'date_salvage', 'arena_minigames', 'brew_08_backgrounds', 'hollywood_art', 'dsi_backgrounds',
                               'arena_skin', 'unlimited_hints'):
                    raise ValueError('Unknown preference')
                previous = getattr(self.state, key)
                setattr(self.state, key, ('all' if previous == 'off' else 'off') if key == 'skip_ahead' else not previous)
                try:
                    self.state.persist()
                except OSError:
                    setattr(self.state, key, previous)
                    raise
                if key == 'hires_portraits':
                    self.apply_hires_portraits()
                if key == 'ms3_characters':
                    self.apply_ms3_characters()
                if key == 'java_look':
                    self.apply_java_look()
                if key == 'brew_08_backgrounds':
                    self.apply_brew_08_backgrounds()
                if key == 'hollywood_art':
                    self.apply_hollywood_art()
                if key == 'dsi_backgrounds':
                    self.apply_dsi()
                if key == 'smartphone_music':
                    self.apply_smartphone_music()
                if key == 'word_grid_skin':
                    self.apply_word_grid_skin()
                if key == 'grids_as_memory':
                    self.apply_grids_as_memory()
                if key == 'sd_tints':
                    self.apply_sd_tints()
                if key == 'skip_ahead':
                    self.apply_skip_ahead()
                if key == 'undo':
                    self.apply_undo()
                if key in ('limited_animations', 'dark_mode'):
                    self.apply_limited_animations()
                if key == 'show_read_lines':
                    self.apply_show_read_lines()
                if key == 'story_corrections':
                    self.apply_story_corrections()
                if key == 'restore_sd_scenes':
                    self.apply_restore_sd_scenes()
                if key in ('show_picked_choices', 'show_unseen_counts'):
                    self.apply_show_picked_choices()
                if key == 'ch_portraits':
                    self.apply_ch_portraits()
                if self.game:
                    self.game.music_enabled, self.game.sound_enabled = self.state.music, self.state.sound
                    self.game.vibration_enabled = self.state.vibration
                    self.game.device_vibration_enabled = self.state.device_vibration
                    self.game.choice_hints = self.state.choice_hints
                    self.game.skip_minigames = self.state.skip_minigames
                    self.game.skip_promos = self.state.skip_promos
                    self.game.autoplay = self.state.autoplay
                    self.game.disable_choice_timer = self.state.disable_choice_timer
                    self.game.arena_minigames = self.state.arena_minigames
                    self.game.arena_skin = self.state.arena_skin
                    self.apply_unlimited_hints()
                    self.game.ch_43 = getattr(self.state, 'ch_43', True)
                    self.game.cast_couples = getattr(self.state, 'cast_couples', False)
                    self.game.date_salvage = getattr(self.state, 'date_salvage', False)
                    self.game._sync_music()
            elif kind in ('save', 'load') and self.paused_menu:
                self.game.command((kind,))
                if kind == 'load' and not self.game.menu_open:
                    self.screen, self.history = 'game', []
                    self.game._sync_music()
                else:
                    self.message = self.game.message
            elif kind == 'order':
                self.state.order = 'title' if self.state.order == 'episode' else 'episode'
                self.state.persist()
                self.scroll = 0
            elif kind == 'episode_group':
                key = command[1]
                self.expanded_groups.symmetric_difference_update({key})
                self._scroll(0)
            elif kind == 'episode_groups':
                keys = {section.key for section in self.episode_sections()}
                if keys <= self.expanded_groups:
                    self.expanded_groups.difference_update(keys)
                else:
                    self.expanded_groups.update(keys)
                self.scroll = 0
            elif kind == 'clear_search':
                self.query, self.scroll, self.focus = '', 0, None
                pygame.key.stop_text_input()
            elif kind == 'browse':
                self.browse(*command[1:])
            elif kind == 'up':
                self.read_folder(self.folder.parent)
            elif kind == 'file':
                if command[1].is_dir():
                    self.read_folder(command[1])
                else:
                    self.import_paths([command[1]])
            elif kind == 'default_folder' and self.browser_kind in ('backups', 'exports'):
                self.use_folder(None)
            elif kind == 'folder':
                if self.browser_kind in ('backups', 'exports'):
                    self.use_folder(self.folder)
                elif self.browser_kind == 'library':
                    had_library = self.library is not None
                    self.open_library(self.folder, remember=True)
                    if had_library and self.shell is not None and self.screen == 'main':
                        self.shell.arrive()
                else:
                    self.import_paths([self.folder])
            elif kind in ('search', 'path'):
                self.focus = kind
                if kind == 'path':
                    self.path_text = ''
                pygame.key.start_text_input()
        self._attempt(perform)

    def open_url(self, url):
        """A menu's or help page's link (an add-on writes its own help), for web pages only (game_links.web_page).
        Whether it opened; if not, a message has the address."""
        page = web_page(url)
        if not page:
            logging.warning("not a web page, so not opened: '%s'", url)
            return False
        try:
            opened = self.url_opener(page) is not False if self.url_opener is not None else webbrowser.open(page)
        except webbrowser.Error:
            opened = False
        if not opened:
            self.message = f'Open this page in your browser: {page}'
        return bool(opened)

    def dismiss_update(self):
        self.update_prompt = None
        self.updates.dismiss()
        self.cancel_pointer()
        self.focus, self.focus_index, self.focus_command = None, 0, None
        self.buttons = []

    @frame_work
    def tick(self, elapsed):
        Application.sync_motion(self)       # (the class's, so stand-in shells in the tests run it too)
        if getattr(self, 'crash_watch', None) is not None:
            self.crash_watch.beat(self)
            Application.offer_stopped_report(self)
        if getattr(self, 'warp_notice_due', False):
            self.show_warp_notice()
        if getattr(self, 'save_notice_due', None):
            self.show_save_notice()
        if getattr(self, 'sync', None) is not None:
            self.sync.tick()                # in a game's menus or the chooser's Options
        pages = Application.open_name_pages(self)
        Application.place_text_input(self, pages)
        if pages is not None:
            pages.tick()                    # Edit Names' field: text input on while it takes it
        Application.search_tick(self)       # an episode list's search field: the same
        if getattr(self, 'reports_due', False):
            self.reports_due = False
            self.outbox.start()             # (written offline: they go out now)
        if 'outbox' in vars(self):
            self.outbox.tick()
        if getattr(self, 'report', None) is not None:
            self.report.tick(elapsed)
        if getattr(self, 'stats_counted', (0, None))[1] is not None:
            self.refresh_my_stats()
        if self.job and self.job.done():
            job, kind = self.job, self.job_kind
            self.job = self.job_kind = self.round_stop = None
            self.progress_text = ''
            try:
                result = job.result()
                if kind == 'library':
                    self.open_library(self.directory, remember=True)
                elif kind in ('staged', 'bulk'):
                    self._open_staged(result)
                elif kind == 'previews':
                    self.picker, self.transition_age = None, 200
                elif kind == 'data':
                    self.job_done(result)
                elif kind == 'music':
                    # Retry the current cue on Resume if its earlier load failed.
                    # Keep the live story and all existing checkpoints intact.
                    if self.game and result and not self.game.music_loaded:
                        self.game.music_token = None
                    self.history = ['main']
                    self.show('library', remember=False)
                    self.message = (f'Added {result} missing music tracks.' if result
                                    else 'No missing music tracks to add.')
                else:
                    for old, new in (*getattr(self.library, 'last_carried', ()), *getattr(self.library, 'last_followed', ())):
                        # shshd-runtime: an updated copy kept its saves (move_episode_files); the selection, its read
                        # lines and a bundle's chapter trophies follow it (MenuState.adopt_carried), as they follow a
                        # newer version with other scripts (its `follows`, owner 2026-12-08), whose saves went
                        moved = hasattr(self.state, 'adopt_carried') and self.state.adopt_carried(new)
                        if self.state.selected == old['id']:
                            self.state.selected = new['id']
                            moved = True
                        if moved:
                            self._attempt(self.state.persist)
                    self.refresh_saves()
                    self.scope, self.query, self.history = 'all', '', ['main']
                    self.episode_scroll = self.scroll = 0
                    self.picker = None
                    self.show('main' if self.shell is not None else 'episodes', remember=False)
                    self.message = (self.added_text(result) if result or getattr(self.library, 'last_older', None)
                                    or getattr(self.library, 'last_addons_left', None)
                                    or getattr(self.library, 'last_store_added', False)
                                    or vars(self).get('fonts_added') else 'Library updated. No new episodes were added.')
                    if vars(self).get('fonts_refused'):
                        self.message += ' ' + not_fonts_text(self.fonts_refused)
                    if vars(self).get('fonts_added') and self.shell is not None:
                        # Owner, 2026-11-21: a new font is only read as the game opens, so the notice offers Reopen.
                        self.shell.confirm('Content Added', self.message, 'Reopen', self.reopen_game, decline='OK')
                        self.message = ''
                    elif self.shell is not None and self.brought_pack():
                        # Split Packs (owner, 2026-12-05): an import that brought a pack offers to split it
                        if self.offer_split(self.message):
                            self.message = ''
                    self.prepare_previews()
            except (ReplaceAddons, ReplaceSavedEpisodes) as error:
                if kind == 'episodes':
                    (self.ask_replace_addons if isinstance(error, ReplaceAddons) else self.ask_replace_saved)(error)
                else:
                    self.message = str(error)
            except ERRORS as error:
                self.message = str(error)
                if kind == 'data':
                    self.message = f'{self.job_title} didn\'t finish: {error}'
                logging.warning('%s job: %s', kind, error)
                if kind in ('data', 'episodes'):
                    self.job_failed()
            except Exception as error:                      # (nobody expected it: VM-02 of the 2026-12 audit)
                if self.raise_errors:
                    raise
                self.caught += 1
                self.message = safety.UNEXPECTED
                logging.error('%s job: %s: %s', kind, type(error).__name__, error, exc_info=error)
                if kind in ('data', 'episodes'):
                    self.job_failed()
        self.flush_drops()
        if vars(self).get('split_offer_pending') and self.split_offer_due():
            self.offer_split()
        if vars(self).get('split_after_launch') and self.main_menu_idle():
            self.split_after_launch = False
            self.open_split_packs()
        if vars(self).get('art_share_pending') and self.share_art_due():
            self.share_split_art()
        if vars(self).get('notice_pending') and self.main_menu_idle():
            notice, self.notice_pending = self.notice_pending, None
            self.shell.notify(*notice)
        if self.settings.check_for_updates:
            available = self.updates.poll()
            if (available is not None and self.update_prompt is None and self.active
                    and not self.busy and not self.message and self.ready
                    and self.screen in ('games', 'setup', 'bulk', 'main') and self.shell_idle()):
                self.update_prompt = available
                self.cancel_pointer()
                self.focus, self.focus_index, self.focus_command = None, 0, None
                self.buttons = []
                pygame.key.stop_text_input()
        if not self.active or self.busy or self.message or self.update_prompt is not None:
            return
        if self.screen == 'game':
            self.game.tick(elapsed)
            Application.keep_trophies(self)
            self.autosave_age += elapsed
            if self.autosave_age > AUTOSAVE_MS and not self.minigame_playing():     # SHSEngine::onTick, playing
                self.autosave()
            if self.game.session.episode_ended:
                self.return_to_menu()
        else:
            if ui_motion.reduced():
                # Limited Animations: none of these is drawn, so no tap waits for one either (audit SCR-8)
                self.main_exit_ms = self.picker_back_layer = None
                self.transition_age, self.menu_age = self.transition_duration, self.menu_age + 3000
                self.picker_back_ms = PAUSE_OPEN_MS
                if self.screen == 'picker':
                    self.picker_zoom = PAUSE_OPEN_MS
            if self.main_exit_ms is not None:
                self.main_exit_ms += elapsed
                if self.main_exit_ms >= 2050:
                    self.main_exit_ms = None
            # Android recreates the main rows in the submenu's 400 ms exit
            # callback. Its entry clock starts only after that callback.
            delay = (max(0, self.transition_duration - self.transition_age)
                     if self.screen == 'main' and self.shell is None and self.transition_from is not None
                     and getattr(self.library, 'kind', 'apk') == 'apk' else 0)
            self.menu_age += max(0, elapsed - delay)
            self.transition_age = min(self.transition_duration, self.transition_age + elapsed)
            if self.shell is not None and self.screen == 'main':
                self.shell.tick(elapsed / 1000)
            elif self.picker_over_menu():
                self.picker_zoom = min(PAUSE_OPEN_MS, self.picker_zoom + elapsed)
                self.shell.tick(elapsed / 1000)                # the buttons sliding out behind it
            elif self.screen == 'picker' and self.shell is not None and self.shell.overlay_active:
                self.shell.tick_window(elapsed / 1000)         # "Delete Saved Game?" sliding in
            if self.screen == 'picker' and self.shell is not None and not self.follow_delete_prompt():
                if self.picker_back_ms < PAUSE_OPEN_MS:
                    self.picker_back_ms = min(PAUSE_OPEN_MS, self.picker_back_ms + elapsed)
                    if self.picker_back_ms >= PAUSE_OPEN_MS:
                        self.picker_back_layer = None

    def follow_delete_prompt(self):
        """Notice "Delete Saved Game?" closing over the picker (from the frame's tick or its render, whichever comes
        first). Its "No" slides the window back out to the right while the picker, its New Game / Continue popup still
        open, slides in from the left (owner, on the iPad, 2026-10-21); "Yes" starts the episode. Returns whether that
        slide has just begun."""
        under = self.shell.overlay_active and self.shell.window_slides()
        closed = self.picker_under_window and not under and not self.shell.overlay_active
        if closed:
            self.picker_back_ms, self.picker_back_layer = 0, None
        self.picker_under_window = under
        return closed

    def render_picker(self):
        picker = self.ensure_picker(self.picker_style)
        if getattr(picker, 'grows', False):
            picker.height = self.menu_frame()[1]        # (General's Aspect Ratio: more rows in a taller frame)
            # The tile grid's rows and buttons, and the list's card (card_layout), keep clear of a phone's bars.
            picker.top_pad = self.menu_top_pad(picker.height)
            picker.bottom_pad = self.menu_bottom_pad(picker.height)
        picker.saved = self.saved
        picker.manual_save = self.manual_save                # (F6: the popup's Load Save)
        picker.finished = self.finished
        picker.trophies, picker.eligible = self.trophies, self.trophy_eligible()
        picker.favorites = self.favorites
        picker.show_trophies = getattr(self.state, 'show_trophies', 'earned')
        picker.read_lines = getattr(self.state, 'read_lines', None)     # (ROADMAP 3.65: the rows' percentage read)
        pending = picker.alert
        if self.message:
            picker.alert = (self.game_title, self.message)
        # "Delete Saved Game?" slides in while the picker zooms out over the main menu (HdShell.window_slides), and
        # after its "No" slides out as the picker slides back in.
        if self.shell is not None:
            self.follow_delete_prompt()
        under = self.shell is not None and self.shell.overlay_active and self.shell.window_slides()
        back = (self.shell is not None and not under and self.picker_back_ms < PAUSE_OPEN_MS
                and not ui_motion.reduced())            # (Limited Animations: no slide back)
        # (a 4:3 game's menus at 4:3: the picker is always over the live 4:3 main menu, which shows beside a list's card)
        live = self.picker_over_menu() or under or back or self.menu_wide()
        canvas = picker.draw(backdrop=not live)
        picker.alert = pending
        if self.shell is not None and self.shell.overlay_active and not under:
            self.shell.draw_overlay(canvas)
        if live:
            # Once the main menu's buttons have slid out they stay out behind the picker (it slides back after "No").
            menu = self.shell.render(overlay=not under, buttons=not getattr(self.shell.main, 'left', False)).copy()
            if menu.get_size() != canvas.get_size() and menu.get_width() == canvas.get_width():
                menu = pygame.transform.smoothscale(menu, canvas.get_size())
            # On a display with an alpha channel (macOS) the menu's canvas can carry alpha 0, and what the lists' card
            # left uncovered while it zoomed in came out black (zazatree's report).
            pygame.opaque(menu)
            if back:
                if self.picker_back_layer is None:
                    self.picker_back_layer = self.shell.window_layer(self.shell.DELETE_MENU, menu.get_size())
                offset = round(menu.get_width() * ease_in_out(self.picker_back_ms / PAUSE_OPEN_MS))
                menu.blit(canvas, (offset - menu.get_width() + (menu.get_width() - canvas.get_width()) // 2, 0))
                menu.blit(self.picker_back_layer, (offset, 0))
            else:
                scale = pause_scale(PAUSE_OPEN_MS - self.shell.window_ms) if under else pause_scale(self.picker_zoom)
                if scale < 1:
                    size = tuple(max(1, round(length * scale)) for length in canvas.get_size())
                    canvas = pygame.transform.smoothscale(canvas, size)
                menu.blit(canvas, canvas.get_rect(center=menu.get_rect().center))
            canvas = menu
        if under:
            self.shell.draw_overlay(canvas)
        self.shell_prompt = []
        if self.busy_shown():                           # (a mini-game's story being played up to it: start_replay)
            area = HdShell.frame_area(canvas)
            if self.can_cancel_job():
                rects = self.shell.windows.draw_prompt(area, self.busy_title(), self.progress_text, ('Cancel',))
                self.shell_prompt = [(rects[0], ('cancel_job',))]
            else:
                self.shell.main.draw_busy(area, self.busy_title(), self.progress_text)
        self.present_frame(canvas)
        self.channel_note()
        with frame_log.section('flip'):
            flip_frame()

    @frame_work
    def render(self):
        self._sync_menu_music()
        self._collect_menu_music()
        self._fade_menu_music()
        if self.app_screens is not None and not AppScreens.handles(self):
            self.app_screens.let_go()                   # drawn elsewhere: an app screen comes back afresh
        if self.report is not None:
            self.render_report()
            return
        if self.screen == 'game':
            if self.game.session.episode_ended:
                self.return_to_menu()
            else:
                self.game.render()
                return
        if self.screen == 'picker' and (not self.busy or self.round_stop is not None):
            self.render_picker()
            return
        if self.screen == 'main' and self.shell is not None:
            self.render_shell()
            return
        if AppScreens.handles(self):
            self.render_app()
            return
        self.buttons_in_frame = False
        canvas = self.renderer.draw(self)
        if (self.transition_from is not None and self.transition_age < self.transition_duration
                and not ui_motion.reduced()             # (Limited Animations: the new screen at once)
                and not self.message and not self.busy and self.update_prompt is None):
            if (self.library and self.transition_layer is not None
                    and getattr(self.renderer, 'layer', None) is not None):
                canvas = self._menu_transition()
            else:
                layer = canvas.copy()
                layer = faded(layer, round(255 * self.transition_age / self.transition_duration))
                canvas = self.transition_from.copy()
                canvas.blit(layer, (0, 0))
        self.buttons = self.renderer.buttons if self.ready or self.message or self.update_prompt else []
        self.keep_focus(self.buttons)
        if self.buttons and self.focus == 'buttons':
            rect, _ = self.buttons[self.focus_index % len(self.buttons)]
            pygame.draw.rect(canvas, (255, 255, 255), rect.inflate(4, 4), 1, border_radius=4)
        width, height = self.window.get_size()
        factor = min(width / 320, height / 480)
        size = max(1, round(320 * factor)), max(1, round(480 * factor))
        self.viewport = pygame.Rect((width - size[0]) // 2, (height - size[1]) // 2, *size)
        with frame_log.section('present'):
            self.window.fill((8, 12, 20))
            self.window.blit(pygame.transform.smoothscale(canvas, size), self.viewport)
        self.channel_note()
        with frame_log.section('flip'):
            flip_frame()

    def _menu_transition(self):
        """exp-runtime v0.6.0's recovered submenu transitions: iOS zooms or slides (UIKit ease, 400 ms); Android's
        submenus zoom from or slide over the departing main rows."""
        canvas = self.renderer.background.copy()
        incoming, outgoing = self.renderer.layer, self.transition_layer
        if getattr(self.library, 'kind', 'apk') == 'ipa':
            progress = ease_in_out(self.transition_age / 400)
            if self.transition_zoom:
                for layer, scale in ((outgoing, 1 - .99999 * progress), (incoming, .001 + .999 * progress)):
                    size = (max(1, round(320 * scale)), max(1, round(480 * scale)))
                    image = pygame.transform.smoothscale(layer, size)
                    canvas.blit(image, image.get_rect(center=(160, 240)))
            else:
                offset = round(320 * progress) * self.transition_direction
                canvas.blit(outgoing, (-offset, 0))
                canvas.blit(incoming, (320 * self.transition_direction - offset, 0))
        else:
            progress = self.transition_age / self.transition_duration
            if self.transition_source == 'main' or self.screen == 'main':
                # Android 00090818, 00077e00, 0006eb7c and 0007aaa8:
                # zero-size CCNode parents at GL (160,464), linear scale.
                if self.transition_source == 'main':
                    start = .1 if self.screen == 'help' else .2
                    scale, layer = start + (1 - start) * progress, incoming
                elif self.transition_source == 'episodes':
                    scale, layer = 1 - .9 * progress, outgoing
                else:
                    # Help/Options remove themselves in a delayed callback;
                    # unlike Play/Resume they do not scale on this path.
                    scale, layer = 1, outgoing
                size = max(1, round(320 * scale)), max(1, round(480 * scale))
                image = pygame.transform.smoothscale(layer, size)
                canvas.blit(image, (round(160 * (1 - scale)), round(16 * (1 - scale))))
            else:
                offset = round(320 * progress) * self.transition_direction
                canvas.blit(outgoing, (-offset, 0))
                canvas.blit(incoming, (320 * self.transition_direction - offset, 0))
        return canvas

    # The highlight keeps to what it is on (a file's row, a button), not to its place in the list of buttons, which the
    # next frame builds again from what shows: scrolling or paging no longer moves it onto another row. In the file
    # browser it walks the whole folder, scrolling the list to keep its row in view (ROADMAP 3.74 stage 6, G9).
    focus_command = None

    def keep_focus(self, buttons):
        """After a frame laid out `buttons`: the highlight back on its command, or (a file row scrolled away) on the
        file row nearest it."""
        if self.focus != 'buttons' or not buttons or self.focus_command is None:
            return
        found = next((i for i, (_, command) in enumerate(buttons) if command == self.focus_command), None)
        if found is None and self.focus_command[0] == 'file':
            files = list(self.files)
            rows = [(i, files.index(c[1])) for i, (_, c) in enumerate(buttons) if c[0] == 'file' and c[1] in files]
            if rows and self.focus_command[1] in files:
                at = files.index(self.focus_command[1])
                found = min(rows, key=lambda row: abs(row[1] - at))[0]
                self.focus_command = buttons[found][1]
        if found is not None:
            self.focus_index = found

    def _focus_step(self, step):
        """Up / Down (Tab): the next button, or in the file browser the next file of the folder, scrolled into view."""
        buttons = self.buttons
        if not buttons:
            return
        current = buttons[self.focus_index % len(buttons)][1]
        files = list(self.files) if self.screen == 'browser' else []
        if current[0] == 'file' and current[1] in files:
            at = files.index(current[1]) + step
            if 0 <= at < len(files):
                self.focus_command = ('file', files[at])
                self._reveal_file(at)           # (the next frame lays out its row and puts the highlight on it)
                return
            # (past the folder's last file or above its first: on to the button after or before the rows)
            rows = [i for i, (_, c) in enumerate(buttons) if c[0] == 'file']
            self.focus_index = (rows[-1] if step > 0 else rows[0]) if rows else self.focus_index
        self.focus_index = (self.focus_index + step) % len(buttons)
        self.focus_command = buttons[self.focus_index][1]
        if self.focus_command[0] == 'file' and self.focus_command[1] in files:
            self._reveal_file(files.index(self.focus_command[1]))

    def _reveal_file(self, index):
        """The file browser's list scrolled so row `index` shows whole."""
        if self.buttons_in_frame and self.app_screens is not None:
            self.app_screens.reveal_browser_row(index)
            return
        top, height = index * 35, 210                   # (the SD screen's rows)
        self.scroll = min(self.scroll, top) if top < self.scroll else max(self.scroll, top + 35 - height)

    def _scroll(self, delta):
        self.press.cancel()
        if self.screen == 'browser' and self.buttons_in_frame:
            self.app_screens.scroll_browser(delta * BROWSER_ROW / 35)     # the HD list's rows (SD's were 35 high)
            return
        total, height = (len(self.files) * 35, 210) if self.screen == 'browser' else (self.episode_rows()[1], 252)
        self.scroll = max(0, min(max(0, total - height), self.scroll + delta))

    def handle_event(self, event):
        from .desktop_choice import note_input
        note_input(event)               # (Choice Hints' worker gives way to the frames while the player is at it)
        if event.type == pygame.QUIT:
            return False
        if Application.is_fullscreen_key(event) and self.toggle_fullscreen():
            return True                     # (the Enter goes no further: it neither continues a line nor presses a row)
        if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWFOCUSGAINED):
            self.active = event.type == pygame.WINDOWFOCUSGAINED
            self.cancel_pointer()
            if event.type == pygame.WINDOWFOCUSLOST and (self.screen == 'game' or self.paused_menu):
                self.autosave(screenshot=self.screen == 'game', only_if_unsaved=True)      # applicationWillResignActive: -> SHSEngine::onExit
            self._sync_menu_music()
        elif getattr(self, 'report', None) is not None:
            return self.report.event(event)
        if event.type == pygame.KEYDOWN:
            self.from_pad = getattr(event, 'controller', None) is not None
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.from_pad = False
        if self.screen != 'game' and Application.main_rows_leaving(self):
            return True                     # the Android main rows are still leaving (exp-runtime v0.6.0)
        if self.screen == 'game':
            return self.game.handle_event(event)
        if self.update_prompt is not None:
            if self.screen == 'main' and self.shell is not None:
                # The HD menus' prompt (render_shell): its two buttons, in frame points. Escape means No; the arrows (a
                # controller's D-pad) highlight a button and Enter presses it, with nothing highlighted Enter means No,
                # as the SD prompt's initial Enter does (docs/MAIN_MENU.md; ROADMAP 3.74, 2026-12-17: keys could
                # never say Yes).
                commands = [command for _, command in self.shell_prompt]
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.command(('update_no',))
                elif event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    self.command(self.prompt_focus if self.prompt_focus in commands else ('update_no',))
                elif event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP,
                                                                    pygame.K_DOWN, pygame.K_TAB) and commands:
                    from .pointer import step_focus
                    self.prompt_focus = step_focus(commands, self.prompt_focus,
                                                   -1 if event.key in (pygame.K_LEFT, pygame.K_UP) else 1)
                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    point = self.picker_point(event.pos)
                    hit = next((command for rect, command in self.shell_prompt if rect.collidepoint(point)), None)
                    if hit is not None:
                        self.command(hit)
                return True
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.command(('update_no',))
                elif event.key in (pygame.K_TAB, pygame.K_UP, pygame.K_DOWN):
                    self.focus, self.focus_index = 'buttons', 1 - self.focus_index % 2
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and self.buttons:
                    self.command(self.buttons[self.focus_index % len(self.buttons)][1])
            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
                self._pointer_event(event)
            return True
        if event.type == pygame.DROPBEGIN:
            self.dropping = True
        if event.type == pygame.DROPFILE:
            self.dropped_files.append(Path(event.file))
            return True
        if event.type == pygame.DROPCOMPLETE:
            self.dropping = False
            self.flush_drops()
        if self.busy:
            self.busy_event(event)
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.screen == 'picker' and self.picker and (self.picker.popup or self.picker.alert) and not self.message:
                self.picker.popup = None
                self.picker.close_alert()
            else:
                self.back()
            return True
        if self.message:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.command(('dismiss',))
            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
                if self.screen == 'picker' and self.picker is not None:
                    self._picker_message_pointer(event)
                elif self.screen == 'main' and self.shell is not None:
                    # The HD menus' message card (render_shell): its OK button, in frame points.
                    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                        point = self.picker_point(event.pos)
                        hit = next((command for rect, command in self.shell_prompt if rect.collidepoint(point)), None)
                        if hit is not None:
                            self._click_sound()
                            self.command(hit)
                else:
                    self._pointer_event(event)
            return True
        if not self.ready:
            return True
        if self.screen == 'picker':
            return self.picker_event(event)
        if self.screen == 'main' and self.shell is not None:
            return self.shell_event(event)
        if self.screen == 'choice' and self.app_screens is not None and self.app_screens.choice is not None:
            return self.app_screens.choice_event(event)
        if self.app_options_open():
            # The chooser's Options take their own input, as the HD pause menu does (desktop_app_hd.AppOptions).
            return self.app_screens.options.event(event, self.picker_point(event.pos) if hasattr(event, 'pos') else None)
        if event.type == pygame.TEXTINPUT and self.focus in ('search', 'path'):
            value = ''.join(c for c in event.text if c.isprintable())
            if self.focus == 'search':
                self.query = (self.query + value)[:100]
                self.scroll = 0
            else:
                self.path_text = (self.path_text + value)[:4096]
        elif event.type == pygame.KEYDOWN:
            if self.focus == 'path' and event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_TAB, pygame.K_ESCAPE):
                # The arrows (and Escape) leave a path being typed, as it was: a controller that pressed confirm on the
                # path row isn't stuck in it (ROADMAP 3.74 stage 6, CONTROLLER_PLAN.md G9).
                self.focus, self.path_text = 'buttons', str(self.folder)
                pygame.key.stop_text_input()
                self.focus_index = next((i for i, (_, c) in enumerate(self.buttons) if c == ('path',)), 0)
                self.focus_command = ('path',)
                if event.key != pygame.K_ESCAPE:
                    self._focus_step(1 if event.key != pygame.K_UP else -1)
            elif self.focus in ('search', 'path'):
                if event.key == pygame.K_BACKSPACE:
                    if self.focus == 'search':
                        self.query = self.query[:-1]
                        self.scroll = 0
                    else:
                        self.path_text = self.path_text[:-1]
                elif event.key == pygame.K_RETURN:
                    if self.focus == 'path':
                        self._attempt(lambda: self.read_folder(self.path_text))
                    else:
                        self.focus = None
                        pygame.key.stop_text_input()
            elif event.key in (pygame.K_TAB, pygame.K_UP, pygame.K_DOWN):
                if self.focus == 'buttons':
                    self._focus_step(-1 if event.key == pygame.K_UP else 1)
                else:
                    self.focus = 'buttons'
                    self.focus_command = self.buttons[self.focus_index % len(self.buttons)][1] if self.buttons else None
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and self.buttons:
                command = self.buttons[self.focus_index % len(self.buttons)][1]
                if command == ('path',) and getattr(event, 'controller', None) is not None:
                    return True                 # (a controller can't type a path: confirm there does nothing)
                self.command(command)
            elif event.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN) and self.screen in ('browser', 'episodes'):
                self._scroll(-210 if event.key == pygame.K_PAGEUP else 210)
        elif event.type == pygame.MOUSEWHEEL and self.screen in ('browser', 'episodes'):
            self._scroll(-event.y * 35)
        elif event.type == pygame.MOUSEWHEEL and self.screen == 'games' and self.app_screens is not None:
            self.app_screens.row_wheel(event.x, event.y, self.picker_point(pygame.mouse.get_pos()))
        elif event.type == pygame.MOUSEWHEEL and self.screen == 'minigames' and self.app_screens is not None:
            if self.app_screens.minigame_list is not None and self.app_screens.minigame_ask is None:
                self.app_screens.minigame_list.wheel(event.y)
        elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            self._pointer_event(event)
        return True

    def picker_point(self, position):
        """A window position in the presented frame's points; on a 4:3 menu, in HD's 3:4 frame in its middle while what
        takes input is drawn there (input_dx)."""
        points = self.frame_points
        return ((position[0] - self.viewport.x) * points[0] / self.viewport.width - self.input_dx(),
                (position[1] - self.viewport.y) * points[1] / self.viewport.height)

    def input_dx(self):
        """How far HD's 3:4 frame sits in from a 4:3 menu's left edge (menu_wide), while what takes input is drawn in it: a
        list, the pause card's Options, a window or notice over the main menu, the grid's New Game / Continue; 0 for the
        main menu's and the grid's own taps, and on any 3:4 screen."""
        dx = (self.frame_points[0] - PICKER_FRAME[0]) / 2
        if dx <= 0:
            return 0
        shell = self.shell
        covered = shell is not None and (shell.stack.stack or (shell.pause_open and shell.stage == 'main'))
        if self.screen == 'picker' and self.picker is not None:
            wide = getattr(self.picker, 'width', PICKER_FRAME[0]) > PICKER_FRAME[0]
            return dx if covered or not wide or self.picker.popup or self.picker.alert or self.message else 0
        if self.screen == 'main':
            return dx if covered or self.message or self.update_prompt is not None or self.busy else 0
        return 0

    def picker_event(self, event):
        picker = self.ensure_picker(self.picker_style)
        command = None
        if self.shell is not None and self.shell.overlay_active:
            return self.shell_event(event)
        if hasattr(picker, 'search_event') and picker.search_event(event):
            return True
        if event.type == pygame.KEYDOWN:
            command = picker.key(event.key)
        elif event.type == pygame.MOUSEWHEEL:
            picker.wheel(event.x, event.y, self.picker_point(pygame.mouse.get_pos()))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            picker.pointer_down(self.picker_point(event.pos))
        elif event.type == pygame.MOUSEMOTION and event.buttons[0]:
            picker.pointer_move(self.picker_point(event.pos))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            command = picker.pointer_up(self.picker_point(event.pos))
        if command is not None:
            self._click_sound()
            self._attempt(lambda: self.picker_command(command))
        return True

    def _picker_message_pointer(self, event):
        """The picker draws the app's message as its own alert (render_picker), whose dimmed layer leaves only its OK
        to hit: that closes the message."""
        picker = self.picker
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            picker.pointer_down(self.picker_point(event.pos))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if picker.pointer_up(self.picker_point(event.pos)) == ('dismiss',):
                self._click_sound()
                self.command(('dismiss',))

    def manual_save(self, record_id):
        """F6 (owner, 2026-11-29): the episode's game saved by Save Progress (its own slot, beside the autosave), or None."""
        try:
            path = self.state.save_path(record_id)
        except (ContentError, KeyError, ValueError, AttributeError):
            return None
        return path if path.is_file() else None

    def picker_command(self, command):
        picker, kind = self.picker, command[0]
        if kind == 'back':
            self.back()
        elif kind in ('search', 'search_close', 'search_key'):
            Application.search_command(self, command)
        elif kind == 'act' and self.choice_kind is not None and picker.choosing.can_act():
            self.choice_command()
        elif kind == 'restore':
            self.open_missing()
        elif getattr(picker, 'absent', False) and kind in ('locked', 'act'):
            if kind == 'act':
                self.command(('browse', 'episodes'))    # Add Content
            else:
                self.message = picker.locked.get(command[1], '')
        elif kind == 'sort_menu' and getattr(picker.model, 'sort', None) is not None:
            from .desktop_episode_list_hd import SortMenu
            picker.alert = SortMenu(picker.model.sort, self.episode_sorts_offered())   # (owner, 2026-12-05)
        elif kind == 'sort':
            self.set_episode_sort(command[1])
        elif kind == 'dismiss':
            picker.close_alert()
        elif kind == 'info':
            # The episode info card (this fork; an imported CoD store listing).
            info = picker.model.info(picker.model.by_id[command[1]])
            if info is not None:
                picker.alert, picker.alert_focus = info, None
        elif kind == 'episode_rounds':
            self.open_episode_rounds(command[1])
        elif kind == 'play_replay':
            self.start_replay(*command[1:], origin=dict(key=self.chooser_key, game=self.chooser_key, record=self.rounds_open,
                                                        restore=picker.show_restore))
        elif kind == 'star':
            # A star tapped (ROADMAP 3.84): kept at once
            Application.star(self.state, command[1], command[1] not in self.favorites)
            self.favorites = Application.favorite_ids(self)
            self._attempt(self.state.persist)
        elif kind == 'close':
            picker.popup = None
            if picker.bare:
                self.back()                             # (a one-episode game's popup alone: back to its main menu)
        elif kind == 'tile':
            picker.selected = command[1]
            record = picker.model.by_id[command[1]]
            if command[1] in self.saved:
                picker.popup = record
                picker.forget_manual_save()                 # (F6: asked afresh each time it opens)
                # Opened from the keyboard: Continue starts highlighted (the popup's own keys move it).
                picker.popup_focus = ('continue', command[1]) if picker.keyboard else None
            else:
                self.selected = command[1]
                self.enter_episode(resume=False)
        elif kind == 'delete_save' and self.shell is not None and command[1] in self.saved:
            # Delete Save: asked in a window of this player's own (HD's "Delete Saved Game?" asks to overwrite, New
            # Game's question); Delete deletes it and closes the popup.
            record = picker.model.by_id[command[1]]

            def delete():
                self.delete_save(command[1])
                picker.popup = None
            self.shell.confirm('Delete Saved Game?', f'The saved game of {picker.model.label(record)} will be deleted.',
                               'Delete', delete)
        elif kind == 'new' and self.shell is not None and command[1] in self.saved:
            record = picker.model.by_id[command[1]]
            self.selected = command[1]

            # The New Game / Continue popup stays open under the prompt: the picker zooms out with it, and "No" brings
            # it back.
            def start_over():
                picker.popup = None
                self.enter_episode(resume=False)
            self.shell.confirm_new_game(picker.model.label(record), start_over)
        elif kind == 'load_save':
            # F6: the game Save Progress kept, even where the autosave is newer (Continue takes the newer of the two),
            # asked first as the pause menu's Load Progress is: the autosave's progress goes (G3; owner, 2026-11-29)
            path = self.manual_save(command[1])
            if path is not None:
                def load():
                    picker.popup = None
                    self.selected = command[1]
                    self.enter_episode(load_path=path)
                if self.shell is not None:
                    from .desktop import LOAD_WARNING
                    self.shell.confirm('Load Saved Game?', LOAD_WARNING, 'Load', load)
                else:
                    load()
        elif kind in ('new', 'continue'):
            picker.popup = None
            self.selected = command[1]
            self.enter_episode(resume=kind == 'continue', paused=kind == 'continue')

    def _pointer_event(self, event):
        if event.type != pygame.MOUSEMOTION and event.button != 1:
            return
        point = (self.picker_point(event.pos) if self.buttons_in_frame else
                 ((event.pos[0] - self.viewport.x) * 320 / self.viewport.width,
                  (event.pos[1] - self.viewport.y) * 480 / self.viewport.height))
        hit = (next((command for rect, command in self.buttons if rect.collidepoint(point)), None)
               if self.viewport.collidepoint(event.pos) else None)
        phase = {pygame.MOUSEBUTTONDOWN: 'down', pygame.MOUSEBUTTONUP: 'up',
                 pygame.MOUSEMOTION: 'move'}[event.type]
        if self._chooser_row(phase, point):
            self.press.cancel()                         # (the row slid, or a glide was caught: not a tap)
            return
        command = self.press.update(phase, hit, self.input_token())
        if command is not None:
            self.command(command)

    def _chooser_row(self, phase, point):
        """The game chooser's row of games slides sideways under a drag (owner, 2026-11-30; desktop_app_hd.draw_games).
        True when the pointer went to the row rather than to a tap."""
        screens = self.app_screens
        if self.screen == 'minigames' and getattr(screens, 'minigame_list', None) is not None:
            # (the Mini-Games page's rows scroll up and down)
            rows = screens.minigame_list
            if self.busy or self.message or self.update_prompt is not None or screens.minigame_ask is not None:
                return False
            return rows.down(point) if phase == 'down' else rows.move(point) if phase == 'move' else rows.up()
        if (self.screen != 'games' or screens is None or not hasattr(screens, 'row_down') or self.busy or self.message
                or self.update_prompt is not None):
            return False
        if phase == 'down':
            return screens.row_down(point)
        if phase == 'move':
            return screens.row_move(point)
        return screens.row_up()

    def finish_job(self):
        """The window was closed while an import or another job runs: it finishes what it writes first, and until then the busy
        card says so, where the window stood frozen (audit PLAT-9). Previews stop by themselves (stop_previews)."""
        if self.sync is not None:
            self.sync.stop()
        job = self.job
        if job is None or job.done() or self.job_kind == 'previews':
            return
        self.closing = True
        clock = pygame.time.Clock()
        while not job.done():
            self.guarded('render', self.render)
            pygame.event.get()                          # (nothing can be pressed now, but the window answers the system)
            clock.tick(20)

    def close(self):
        self.updates.cancel()
        if self.sync is not None:
            self.sync.stop()
        # Worker must finish its atomic publication before its ZIP is closed (previews: the one being drawn only).
        self.stop_previews()
        self.executor.shutdown(wait=True)
        if self.sync is not None:
            self.sync.settle()                  # (a sync that was being applied: its names and marks go in as well)
        if self.game and (self.screen == 'game' or self.paused_menu):   # (the classic pause menu's pages are screens)
            try:
                self.state.checkpoint(self.game.session)
                if self.screen == 'game':
                    self.save_screenshot()
            except Exception as error:                      # (closing goes on whatever it was)
                logging.error('Automatic checkpoint failed: %s', error, exc_info=not isinstance(error, ERRORS))
        if self.library:
            self.library.close()
        pygame.quit()

    def run(self):
        from .gamepad import Gamepads
        clock = pygame.time.Clock()
        running = True
        gamepads = Gamepads.start()
        self.sync_controller()
        try:
            while running:
                # (few frames while a story is played up to a round: Python runs one thread at a time, and at 60 the drawing
                # took half of it)
                elapsed = clock.tick(12 if self.reaching_round() else 60)
                if self.skip_elapsed:
                    elapsed, self.skip_elapsed = 0, False
                with frame_log.section('render'):
                    self.guarded('render', self.render)
                token = self.input_token()
                with frame_log.section('events'):
                    running = self.deliver(gamepads.events() if gamepads else pygame.event.get(), self.handle_event, token)
                if running:
                    with frame_log.section('tick'):
                        self.guarded('tick', self.tick,
                                     elapsed if self.test_channel is None else self.test_channel.elapsed(elapsed))
                    if self.test_channel is not None:
                        self.test_channel.poll(self)
                        running = not self.quit_requested       # (the channel's `quit`)
                if frame_log.LOG is not None:
                    frame_log.LOG.frame(elapsed, *self._frame_log_place())
            self.finish_job()
        finally:
            if gamepads:
                gamepads.stop()
            if frame_log.LOG is not None:
                frame_log.LOG.close()
            self.close()

    def _frame_log_place(self):
        """(screen, menu stage, pending story action) for the frame-time log."""
        stage = getattr(self.shell, 'stage', '') if self.shell is not None else ''
        pending = ''
        if self.screen == 'game' and self.game is not None and self.game.session.pending is not None:
            pending = self.game.session.pending.name
            if self.game.menu_open:
                pending += '+pause'
        return self.screen, stage, pending


def main(argv=None):
    parser = argparse.ArgumentParser(description=f'{APP_NAME} — play SHS or Cause of Death with your own assets')
    parser.add_argument('--library', type=Path, help='Local content library (default: per-user application data)')
    parser.add_argument('--game', choices=GAMES,
                        help="The game to open (default: General's Start In, the game last played)")
    parser.add_argument('--game-library', nargs=2, action='append', default=[], metavar=('GAME', 'PATH'),
                        help="A game's library for Switch Game, not remembered (repeatable; this fork's option)")
    parser.add_argument('--no-audio', action='store_true')
    parser.add_argument('--smoke-test', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    from .launcher import install_dev_modules
    install_dev_modules()           # (the test channel's dev-modules: only with its hidden settings key set)
    if args.smoke_test:
        from .app_info import runtime_version
        from .rar import library
        library()  # Frozen downloads must include a usable RAR4/RAR5 decoder.
        if runtime_version() == 'development':
            raise RuntimeError('Packaged runtime version is missing')
        # A packaged-build check must never open or alter the player's library, nor read or write the player's
        # settings (Start In would open a game; the shared preferences would be seeded from a library).
        with tempfile.TemporaryDirectory(prefix='exp-setup-test-') as temporary:
            app = Application(audio=False, check_updates=False, library_root=Path(temporary) / 'libraries',
                              settings_path=Path(temporary) / 'settings.json')
            try:
                if app.screen != 'games' or app.library is not None:
                    raise RuntimeError('Expected game chooser without game content')
                app.render()
                # Exercise both setup screens without opening any real library.
                app.directory = Path(temporary) / 'library'
                for key in GAMES:
                    app.selected_game, app.screen = key, 'setup'
                    app.render()
                app.screen = 'help'
                app.render()
            finally:
                app.close()
        return
    unknown = [key for key, _ in args.game_library if key not in GAMES]
    if unknown:
        parser.error(f'unknown game for --game-library: {unknown[0]}')
    from .launcher import user_data_directory
    safety.install_log(user_data_directory())
    safety.install_hooks()
    from . import single_copy
    try:
        lock = single_copy.hold(user_data_directory())
    except single_copy.AlreadyOpen:
        single_copy.tell()
        return
    from .crash_watch import CrashWatch
    watch = CrashWatch(user_data_directory())
    try:
        app = Application(args.library, audio=not args.no_audio, game_key=args.game, game_libraries=dict(args.game_library))
        app.crash_watch = watch
        app.run()
    except Exception as error:
        watch.failed(error)
        raise
    except BaseException:                       # (Ctrl+C, an exit asked for)
        watch.end()
        raise
    else:
        watch.end()
    finally:
        if lock is not None:
            lock.close()


if __name__ == '__main__':
    main()
