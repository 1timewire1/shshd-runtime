"""App-wide preferences, independent of either game's imported library.

Besides the update check: the preferences both games share (menu.SHARED_PREFERENCES: the switches and volumes of
Options, owner 2026-10-29), which game the app opens in (`start_in`, General's Start In), the game an episode was
last started in (`last_game`, what Start In's Last Played opens) and the display's shape (`aspect_ratio`, General's Aspect
Ratio: this device's, so never synced or backed up; None for its default, frame_shape.default).
"""
import json
import logging
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

from .frame_shape import CHOICES as ASPECT_RATIOS, default as default_aspect
from .launcher import user_data_directory
from .reading import read_patiently

# General's Start In: the game an episode was last played in (the default: the game chooser until there is one; owner,
# 2026-10-29), the game chooser, or one game. And (owner, 2026-11-28; game_chooser.py) an add-on game, `shs/nr`, which
# `valid_start` accepts beside these; the choices the menus offer are the games the libraries hold (start_in_choices).
START_IN = ('auto', 'games', 'shs', 'cod')
PLAYED_MAX = 64                         # add-on games whose last play `played` keeps


def valid_start(choice):
    """Whether `choice` is a Start In value: one of START_IN or an add-on game's chooser key."""
    from .game_chooser import split
    return choice in START_IN or split(choice) is not None
# Data Management's folders a player may choose on a computer (owner, 2026-10-30): where Back Up Progress and Export
# Episodes write. None is the default, a folder of this app's in Downloads.
FOLDERS = ('backup_folder', 'export_folder')
UNREADABLE = ("The app's settings can't be read right now, so it uses the defaults and won't keep changes to them. Close the app and "
              'open it again.')
REPORT_NAME_MOST = 40                   # characters of the name a problem report can carry


class AppSettings:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else user_data_directory() / 'settings.json'
        self.warning = ''               # what the app tells the player about this file, once it's open
        self.check_for_updates = True
        self.preferences = {}           # shared game preferences (MenuState checks each value as it reads it)
        self.start_in = 'auto'
        self.last_game = None
        self.played = {}                # chooser key -> when an episode of it was last started (the chooser's order)
        # Each game's own values of the settings kept per game (owner, 2026-11-28; menu.PER_GAME_PREFERENCES): chooser
        # key -> {setting: value}
        self.per_game = {}
        self.aspect_ratio = None
        self.backup_folder = self.export_folder = None
        # Hidden (no menu row; owner, 2026-11-12): the test channel's port (test_channel.py). On iOS, where an app gets
        # no environment from its launch, this is how the channel is switched on: the file is in the app's Documents,
        # which a computer writes over the cable, and the Files app shows. A computer's app doesn't take it, nor an
        # Android release build (channel_gate.channel_key_port).
        self.test_channel = None
        # Hidden (2026-11-27, for timing on the g54): how Choice Hints' worker shares the frames (desktop_choice.WORKER_MODES):
        # "touch" (the default) or "frames" (frames first all the time, the worker running only between them).
        self.hint_worker = None
        # Hidden: the chooser's Mini-Games (mini_games.py): None is on, False off, True on with every round logged
        self.mini_games = None
        # Hidden (2026-12-28, for tests): where Report a Problem sends, in place of problem_report.REPORT_ADDRESS; '' nowhere
        self.report_address = None
        self.report_name = ''           # the name Report a Problem last went out with, where the player gave one (this device's alone)
        # The chooser's All Episodes list's sort (ROADMAP 3.68; episode_sorting.ALL_EPISODES_SORTS), None for By Game (0462cfc4)
        self.all_episodes_sort = None
        self.unreadable = False         # the file is there and couldn't be read: nothing is written over it (_write)
        try:
            data = json.loads(read_patiently(self.path).decode('utf-8'))
            version = data.get('version') if isinstance(data, dict) else None
            if type(version) is not int or version < 1:
                raise ValueError('Invalid application settings')
        except FileNotFoundError:
            return
        except (OSError, ValueError, RecursionError) as error:
            # A damaged/unreadable preference must not silently re-enable
            # networking the player may have disabled.
            self.check_for_updates = False
            logging.warning('Could not read application settings: %s', error)
            if isinstance(error, OSError):
                # (Not damaged: the next change wrote the defaults over it; audit WIP-4.)
                self.unreadable = True
                self.warning = UNREADABLE
                return
            # (Until 2026-12-28 nothing was said, and the next change wrote the defaults over the only copy; audit SAVE-6.)
            self.warning = "The app's settings were damaged and are back to their defaults. Check for Updates is off."
            self._keep_copy('.corrupt')
            return
        if type(data.get('check_for_updates')) is bool:
            self.check_for_updates = data['check_for_updates']
        else:
            self.check_for_updates = False              # (the same: never on again by damage; the rest is read)
            logging.warning('Damaged update preference in the application settings')
            self.warning = "Part of the app's settings was damaged, so Check for Updates is off."
            self._keep_copy('.corrupt')
        if version > 1:
            self.warning = "The app's settings come from a newer version. What this one doesn't know was left out."
            self._keep_copy('.newer')
        # The rest is optional (older files have only the update check); a damaged value is left at its default.
        if isinstance(data.get('preferences'), dict):
            # (Skip Promos' value is a list of its kinds' names: menu.shared_preference checks it as it is read)
            self.preferences = {key: value for key, value in data['preferences'].items()
                                if isinstance(key, str) and (isinstance(value, (bool, int, str))
                                                             or isinstance(value, list)
                                                             and all(isinstance(item, str) for item in value))}
        if isinstance(data.get('start_in'), str) and valid_start(data['start_in']):
            self.start_in = data['start_in']
        if isinstance(data.get('last_game'), str) and valid_start(data['last_game']) and data['last_game'] not in START_IN[:2]:
            self.last_game = data['last_game']
        if isinstance(data.get('per_game'), dict):
            self.per_game = {key: {name: value for name, value in values.items()
                                   if isinstance(name, str) and isinstance(value, (bool, int, str))}
                             for key, values in data['per_game'].items()
                             if valid_start(key) and key not in START_IN[:2] and isinstance(values, dict)}
        if isinstance(data.get('played'), dict):
            self.played = {key: min(time.time(), float(value)) for key, value in data['played'].items()
                           if valid_start(key) and key not in START_IN[:2] and type(value) in (int, float)
                           and 0 < value < 1e11}       # (not one no float holds: menu.read_played)
        if data.get('aspect_ratio') in ASPECT_RATIOS:
            self.aspect_ratio = data['aspect_ratio']
        for key in FOLDERS:
            if isinstance(data.get(key), str) and data[key]:
                setattr(self, key, data[key])
        if type(data.get('test_channel')) is int and 1024 <= data['test_channel'] <= 65535:
            self.test_channel = data['test_channel']
        if type(data.get('mini_games')) is bool:
            self.mini_games = data['mini_games']
        address = data.get('report_address')
        if isinstance(address, str) and re.fullmatch(r'(?:http://127\.0\.0\.1(?::\d{1,5})?/?)?', address):     # (this computer's: REP-14)
            self.report_address = address
        if isinstance(data.get('report_name'), str):
            self.report_name = data['report_name'][:REPORT_NAME_MOST]
        if data.get('hint_worker') in ('touch', 'frames'):
            self.hint_worker = data['hint_worker']
        from .episode_sorting import ALL_EPISODES_SORTS
        if data.get('all_episodes_sort') in ALL_EPISODES_SORTS:
            self.all_episodes_sort = data['all_episodes_sort']

    def _keep_copy(self, suffix):
        """The file as it is, kept beside it before the next change writes over it."""
        try:
            logging.warning('Kept a copy of the settings: %s',
                            shutil.copyfile(self.path, self.path.with_name(self.path.name + suffix)))
        except OSError as error:
            logging.warning('Could not keep a copy of %s: %s', self.path, error)

    def set_all_episodes_sort(self, sort):
        """The All Episodes list's sort, remembered (ROADMAP 3.68)."""
        from .episode_sorting import ALL_EPISODES_SORTS
        if sort not in ALL_EPISODES_SORTS:
            raise ValueError('Unknown sort')
        if sort != self.all_episodes_sort:
            self._write(all_episodes_sort=sort)

    def set_update_check(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('Update preference must be a boolean')
        self._write(check_for_updates=enabled)

    def set_preferences(self, values):
        """The shared preferences as they now are (MenuState.persist); written only when one changed."""
        values = dict(self.preferences, **values)
        if values != self.preferences:
            self._write(preferences=values)

    def clear_per_game(self):
        """Every game's own settings forgotten (the game chooser's Reset Settings)."""
        if self.per_game:
            self._write(per_game={})

    def clear_game_preferences(self, game):
        """One game's own settings forgotten (Delete <Game>, its names and settings too; ROADMAP 3.69)."""
        if game in self.per_game:
            self._write(per_game={key: values for key, values in self.per_game.items() if key != game})

    def set_game_preferences(self, game, values):
        """A game's own values of the per-game settings (`game`: a chooser key); written only when one changed."""
        if not isinstance(game, str) or not valid_start(game) or game in START_IN[:2]:
            raise ValueError('Unknown game')
        merged = dict(self.per_game.get(game, {}), **values)
        if merged != self.per_game.get(game):
            self._write(per_game=dict(self.per_game, **{game: merged}))

    def set_start_in(self, choice):
        if not isinstance(choice, str) or not valid_start(choice):
            raise ValueError('Unknown start-up choice')
        self._write(start_in=choice)

    def set_report_name(self, name):
        """The name the next problem report starts with; '' for none."""
        name = name.strip()[:REPORT_NAME_MOST]
        if name != self.report_name:
            self._write(report_name=name)

    def set_aspect_ratio(self, choice):
        """General's Aspect Ratio (frame_shape.CHOICES), or None for this device's default."""
        if choice is not None and choice not in ASPECT_RATIOS:
            raise ValueError('Unknown aspect ratio')
        if choice != self.aspect_ratio:
            self._write(aspect_ratio=choice)

    def aspect(self, fixed_window):
        """The shape in use: the one chosen, else the device's default (Fit Screen on a phone, 3:4 on a computer)."""
        return self.aspect_ratio or default_aspect(fixed_window)

    def set_last_game(self, game, also=(), when=None):
        """An episode started in `game` (a chooser key: `shs`, or an add-on game's `shs/nr`, as it was opened): Last
        Played; and the chooser's order (`played`) for it and `also`, the add-on game the episode belongs to."""
        keys = (game, *also)
        if any(not isinstance(key, str) or not valid_start(key) or key in START_IN[:2] for key in keys):
            raise ValueError('Unknown game')
        now = time.time() if when is None else when
        played = dict(self.played, **{key: now for key in keys})
        if len(played) > PLAYED_MAX:
            played = dict(sorted(played.items(), key=lambda item: -item[1])[:PLAYED_MAX])
        self._write(last_game=game, played=played)

    def set_folder(self, key, folder):
        """Backups' or exports' folder (FOLDERS), or None for the default."""
        if key not in FOLDERS:
            raise ValueError('Unknown folder setting')
        self._write(**{key: None if folder is None else str(folder)})

    def boot_game(self, has_library):
        """The game the app opens in when it is not told one (`has_library(game)`: whether its base game has a library),
        or None for the game chooser: a chooser key, `shs/nr` for an add-on game (Application checks that it is still
        there, else opens its base game)."""
        from .game_chooser import split
        game = self.last_game if self.start_in == 'auto' else self.start_in
        parts = split(game) if isinstance(game, str) else None
        return game if parts is not None and has_library(parts[0]) else None

    def forget_test_channel(self):
        """The chooser's Reset Settings: the test channel stays off from the next start."""
        if self.test_channel is not None:
            self.test_channel = None
            self._write()

    def _write(self, **changes):
        values = dict(check_for_updates=self.check_for_updates, preferences=self.preferences,
                      start_in=self.start_in, last_game=self.last_game, played=self.played, per_game=self.per_game,
                      aspect_ratio=self.aspect_ratio,
                      **{key: getattr(self, key) for key in FOLDERS})
        if self.test_channel is not None:
            values['test_channel'] = self.test_channel      # (hidden: kept as it was)
        if self.hint_worker is not None:
            values['hint_worker'] = self.hint_worker        # (hidden: kept as it was)
        if self.mini_games is not None:
            values['mini_games'] = self.mini_games          # (hidden: kept as it was)
        if self.report_name:
            values['report_name'] = self.report_name
        if self.report_address is not None:
            values['report_address'] = self.report_address  # (hidden: kept as it was)
        if self.all_episodes_sort is not None:
            values['all_episodes_sort'] = self.all_episodes_sort
        values.update(changes)
        named = values.pop('report_name', '')
        if self.unreadable:
            for key, value in dict(values, report_name=named).items():
                setattr(self, key, value)                   # (in force until the app closes, and the file stays as it is)
            return
        if named:
            values['report_name'] = named                   # (none: no key)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent,
                                             prefix='.settings-', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(json.dumps(dict(version=1, **values)))      # (in C: dump encodes in Python)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.path)
            for key, value in dict(values, report_name=named).items():
                setattr(self, key, value)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
