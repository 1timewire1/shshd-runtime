"""Names, options and the files they're kept in: one damaged entry costs that entry (audit SAVE-5, SAVE-6, SYNC-15, VM-03,
MENU-1, MENU-2; 2026-12-28)."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime.engine import EngineState, MAX_TEXT
from exp_runtime.menu import (MAX_NAMES, MenuState, SHARED_PREFERENCES, accepted_preferences, kept_names, kept_store,
                              kept_tables, preference_defaults)
from exp_runtime.vm import VMError

DESKTOP = importlib.util.find_spec('pygame') is not None


class Files(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.record = dict(id='a' * 64, pack_id=5, episode_id=9, titles=['t'] * 5, name='x.exp')
        self.library = SimpleNamespace(directory=self.root, episodes=[self.record], game_id='shs',
                                       select=lambda selector: self.record, open_episode=None)

    def saved(self):
        state = MenuState(self.library)
        state.names.update({'$USR': 'Johnny', '$ZOE': 'Zelda'})
        state.name_sets['new_rules'] = {'$Emily': 'Emma'}
        state.stores['hss'] = {7: 2, -4: 1}
        state.finished, state.trophies = {'a' * 64}, {'b' * 64}
        state.read_lines = {'a' * 64: {'25001:4'}}
        state.persist()
        return state

    def edited(self, **changes):
        self.saved()
        path = self.root / 'player.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), **changes)), encoding='utf-8')
        return MenuState(self.library)

    def whole(self, state):
        self.assertEqual(state.finished, {'a' * 64})
        self.assertEqual(state.trophies, {'b' * 64})
        self.assertEqual(state.read_lines, {'a' * 64: {'25001:4'}})


class PlayerFileTests(Files):
    def test_one_bad_name_costs_that_name_and_a_copy_is_kept(self):
        state = self.edited(names={'$USR': 'Johnny', '': 'x', '$N': 7, 'k' * 256: 'long', '$V': 'v' * 32768, '$ZOE': 'Zelda'})
        self.assertEqual(state.names, {'$USR': 'Johnny', '$ZOE': 'Zelda'})
        self.assertEqual((state.name_sets['new_rules'], state.stores['hss']), ({'$Emily': 'Emma'}, {7: 2, -4: 1}))
        self.whole(state)
        self.assertIn('4 damaged entries', state.warning)
        self.assertIn('"$N": 7', (self.root / 'player.json.corrupt').read_text())
        state.persist()
        self.assertEqual(MenuState(self.library).warning, '')

    def test_a_record_of_another_kind_is_counted_and_a_copy_is_kept(self):
        for key, bad in (('finished', {}), ('trophies', 5), ('chapter_trophies', []), ('played', 'x'), ('read_lines', [])):
            with self.subTest(key=key):                                 # (audit FXD-2)
                (self.root / 'player.json.corrupt').unlink(missing_ok=True)
                state = self.edited(**{key: bad})
                self.assertIn('1 damaged entry', state.warning)
                self.assertTrue((self.root / 'player.json.corrupt').is_file())
                self.assertEqual(state.names['$USR'], 'Johnny')

    def test_one_bad_number_or_table_costs_only_itself(self):
        state = self.edited(stores={'hss': {'7': 2, '8': 1.5, '99999': 1, '\u00b2': 1, '--1': 1}, 'brew': [1]},
                            name_sets={'new_rules': {'$Emily': 'Emma', '$E': None}, 'x360': 'no'})
        self.assertEqual((state.stores['hss'], state.name_sets['new_rules']), ({7: 2}, {'$Emily': 'Emma'}))
        self.assertEqual(state.names, {'$USR': 'Johnny', '$ZOE': 'Zelda'})
        self.assertIn('7 damaged entries', state.warning)

    def test_any_option_damaged_in_any_way_leaves_the_rest(self):
        path = self.saved().path
        good = json.loads(path.read_text())
        for key in set(good) - {'version', 'names', 'finished', 'trophies', 'read_lines'}:
            for bad in ([], {}, None, -7, 1e9, 'x', [[]], {'a': []}, ['x', 1]):
                with self.subTest(key=key, bad=bad):
                    path.write_text(json.dumps(dict(good, **{key: bad})))
                    state = MenuState(self.library)
                    self.assertEqual(state.names, {'$USR': 'Johnny', '$ZOE': 'Zelda'})
                    self.whole(state)
                    with patch('exp_runtime.menu.os.fsync'):    # (for speed: what was read can be written, and read, again)
                        state.persist()
                    self.assertEqual(MenuState(self.library).warning, '')

    def test_a_newer_versions_file_is_read_as_far_as_known_and_kept(self):
        state = self.edited(version=2, something_new={'a': 1})
        self.assertEqual(state.names, {'$USR': 'Johnny', '$ZOE': 'Zelda'})
        self.whole(state)
        self.assertIn('newer version', state.warning)
        state.persist()
        self.assertEqual(json.loads((self.root / 'player.json.newer').read_text())['something_new'], {'a': 1})

    def test_a_script_may_store_under_an_empty_name_and_nothing_is_lost(self):
        state = self.saved()
        state.names[''] = 'x'                               # (service 46 takes any text as the key)
        state.stores['hss'][40000] = 1
        state.persist()
        again = MenuState(self.library)
        self.assertEqual((again.names, again.stores['hss'], again.warning),
                         ({'$USR': 'Johnny', '$ZOE': 'Zelda'}, {7: 2, -4: 1}, ''))

    def test_what_is_kept_of_a_table(self):
        self.assertEqual(kept_names({'$A': 'a', 3: 'b'}), ({'$A': 'a'}, 1))
        self.assertEqual(kept_names(None), ({}, 1))
        self.assertEqual(len(kept_names({f'${n}': '' for n in range(MAX_NAMES + 5)})[0]), MAX_NAMES)
        self.assertEqual(kept_store({'1': True, '2': 5, 3: 6}), ({2: 5, 3: 6}, 1))
        self.assertEqual(kept_tables({'a': {'$A': 'a', '': 'b'}, 'b': 3}), {'a': {'$A': 'a'}})


class NamesThatGrowTests(unittest.TestCase):
    def test_two_names_made_of_each_other_stop_at_once(self):
        engine = EngineState(strings={'$A': '$B$B', '$B': '$A$A'})
        with self.assertRaises(VMError):
            engine.substitute('Hi $A')
        engine = EngineState(strings={'$A': '$B' * 16000, '$B': 'x' * 32000})      # (never built: it would be 512 MB)
        with self.assertRaises(VMError):
            engine.substitute('$A')

    def test_a_long_page_with_names_still_shows(self):
        engine = EngineState(strings={'$A': 'Alexandria'})
        text = 'A line to $A. ' * 1400
        self.assertLess(len(text) + 1400 * 8, MAX_TEXT)
        self.assertEqual(engine.substitute(text), 'A line to Alexandria. ' * 1400)


@unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
class SettingsFileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'settings.json'

    def test_a_damaged_file_is_kept_and_said(self):
        from exp_runtime.settings import AppSettings
        for damage in ('{"version": 1, "start_in"', '', '[]', '{"version": 0}', '[' * 100000):
            self.path.write_text(damage)
            with self.assertLogs(level='WARNING'):
                settings = AppSettings(self.path)
            self.assertIn('were damaged', settings.warning)
            self.assertFalse(settings.check_for_updates)
            settings.set_start_in('shs')
            self.assertEqual(self.path.with_name('settings.json.corrupt').read_text(), damage)
            self.assertEqual(AppSettings(self.path).warning, '')

    def test_one_damaged_value_leaves_the_rest_and_a_newer_file_is_kept(self):
        from exp_runtime.settings import AppSettings
        self.path.write_text(json.dumps(dict(version=1, check_for_updates='yes', start_in='shs', mini_games=True)))
        with self.assertLogs(level='WARNING'):
            settings = AppSettings(self.path)
        self.assertEqual((settings.check_for_updates, settings.start_in, settings.mini_games), (False, 'shs', True))
        self.path.write_text(json.dumps(dict(version=2, check_for_updates=True, start_in='shs', later=5)))
        settings = AppSettings(self.path)
        self.assertEqual((settings.check_for_updates, settings.start_in), (True, 'shs'))
        self.assertIn('newer version', settings.warning)
        settings.set_start_in('cod')
        self.assertEqual(json.loads(self.path.with_name('settings.json.newer').read_text())['later'], 5)


@unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
class SyncAndRestoreTests(Files):
    PLAYER = dict(names={'$ZOE': 'Kim', '': 'x', '$N': 5}, name_sets={'new_rules': {'': 'y', '$Emily': 'Eve'}},
                  stores={'hss': {'9': 3, 'x': 1, '70000': 2}})

    def check(self, state):
        self.assertEqual(state.names['$ZOE'], 'Kim')
        self.assertEqual((state.name_sets['new_rules']['$Emily'], state.stores['hss'][9]), ('Eve', 3))
        again = MenuState(self.library)
        self.assertEqual((again.warning, again.names['$ZOE']), ('', 'Kim'))
        for table in (again.names, *again.name_sets.values()):
            self.assertNotIn('', table)

    def test_a_syncs_names_are_held_to_the_files_rules(self):
        from exp_runtime.sync_flow import SyncFlow
        state = self.saved()
        SyncFlow.apply(SimpleNamespace(app=SimpleNamespace(state=state)), self.PLAYER, None, state)
        self.check(state)
        self.assertEqual(state.names['$USR'], 'Johnny')

    def test_a_restored_backups_names_are_too(self):
        from exp_runtime.application import Application
        state = self.saved()
        Application.restore_player(state, self.PLAYER)
        self.check(state)


@unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
class OptionsInForceTests(Files):
    """MENU-1: after Reset Settings, a sync or a restore, what Options shows is what the stories use."""

    # state option -> a value that isn't its default, for each the library itself is told
    CHANGED = dict(hires_portraits=False, ms3_characters=False, java_look=True, brew_08_backgrounds=False, hollywood_art=False,
                   dsi_backgrounds=False, dsi_pixels='smooth', ch_portraits=False, sd_portraits='all', sd_tints=True,
                   story_corrections=False, restore_sd_scenes=False, claire_powerups='unlimited', claire_round_style='classic',
                   unlimited_hints=True, ch_dialogue='classic')

    def app(self):
        from exp_runtime.application import Application
        app = Application.__new__(Application)
        app.state, app.library, app.game, app.picker = MenuState(self.library), self.library, None, object()
        app.sync_controller = app.menu_music_changed = lambda *a, **k: None
        return app

    def test_every_option_a_library_takes_as_it_opens_is_given_again(self):
        import inspect
        import re
        from exp_runtime.application import Application
        source = inspect.getsource(Application.open_library)
        taken = {name for names in re.findall(r'^ +((?:library\.\w+, )*library\.\w+) = .*state', source, re.M)
                 for name in re.findall(r'library\.(\w+)', names)}
        self.assertGreater(len(taken), 15)
        taken.remove('hd_art_mode')                         # (`hd_art`, which no row changes)
        app = self.app()
        for name in taken:
            setattr(self.library, name, 'stale')
        app.apply_every_option()
        self.assertEqual({name: getattr(self.library, name) for name in taken}, {name: getattr(app.state, name) for name in taken})

    def test_options_that_came_with_a_sync_or_a_backup_are_in_force(self):
        app = self.app()
        app.apply_options(self.CHANGED)
        self.assertEqual({key: getattr(self.library, key) for key in self.CHANGED}, self.CHANGED)
        self.assertIsNone(app.picker)                       # (On Demand's titles, in the language as it is now)

    def test_reset_settings_puts_the_library_back_too_even_when_it_cannot_be_saved(self):
        app = self.app()
        app.apply_options(self.CHANGED)
        app.reset_game_settings = lambda defaults: [setattr(app.state, key, defaults[key]) for key in self.CHANGED]
        app.data_title = lambda what: 'Surviving High School'
        defaults = preference_defaults()
        with patch.object(app.state, 'persist', side_effect=OSError(28, 'No space left on device')):
            with self.assertRaises(OSError):
                app.reset_settings('both')
        self.assertEqual({key: getattr(self.library, key) for key in self.CHANGED}, {key: defaults[key] for key in self.CHANGED})

    def test_a_story_left_for_the_menu_is_told(self):
        app = self.app()
        app.game = Mock()
        app.apply_options(dict(sd_portraits='all', sd_tints=True))
        app.game.set_sd_portraits.assert_called_with('all')
        app.game.set_sd_tints.assert_called_with(True)


@unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
class OptionsNotSavedTests(Files):
    """MENU-2: a full disk or a read-only folder: the row goes back, and the app says so."""

    def shell(self):
        from exp_runtime.application import Application
        from exp_runtime.application_hd import HdShell
        shell = HdShell.__new__(HdShell)
        app = Mock()
        app.state = MenuState(self.library)
        app.message = ''
        app._attempt = lambda work: Application._attempt(app, work)
        shell.app, shell.drag = app, None
        self.full = patch.object(app.state, 'persist', side_effect=OSError(28, 'No space left on device'))
        return shell, app

    def test_every_option_goes_back_and_says_so(self):
        from exp_runtime.application_hd import HdShell
        shell, app = self.shell()
        other = dict(preferred_language='fr', controller_confirm='east', grid_controls='hold', text_animation='none',
                     text_size='large', menu_text_size='extra_large', autoplay_speed='fast', title_music='cod', ch_dialogue='classic', bonus_scenes='always',
                     skip_ahead='all', show_trophies='off', sd_portraits='all', claire_powerups='off',
                     claire_round_style='classic', title_look='cod', backdrop='off', dsi_backgrounds='off')
        self.assertLessEqual(set(HdShell.CHOSEN), set(other))
        before = {key: getattr(app.state, key) for key in SHARED_PREFERENCES}
        with self.full, self.assertLogs(level='WARNING'):
            for key, value in other.items():
                app.message = ''
                shell.choose(key, value)
                self.assertIn('No space left', app.message, key)
            for key in ('autoplay', 'dark_mode', 'sd_tints', 'music'):
                app.message = ''
                shell.toggle(key)
                self.assertIn('No space left', app.message, key)
            shell.drag = ('slider', 'music')
            shell.set_volume('music', .9)
            self.assertIsNone(shell.drag)
        self.assertEqual({key: getattr(app.state, key) for key in SHARED_PREFERENCES}, before)
        app.apply_sd_portraits.assert_not_called()
        for key, value in other.items():                    # (and with room they're kept, and carried on)
            shell.choose(key, value)
        app.apply_sd_portraits.assert_called_once_with()
        again = MenuState(self.library)
        self.assertEqual({key: getattr(again, key) for key in ('sd_portraits', 'text_size', 'dsi_backgrounds', 'hd_backdrop')},
                         dict(sd_portraits='all', text_size='large', dsi_backgrounds=False, hd_backdrop=False))

    def test_the_sound_question_closes_on_a_full_disk(self):
        shell, app = self.shell()
        with self.full, self.assertLogs(level='WARNING'):
            for number, on in ((0, False), (2, True)):
                shell.perform(number)
                self.assertEqual((app.state.music, app.state.sound), (on, on))      # (it holds until the app closes)

    def test_an_option_changed_in_a_story_does_not_stop_it(self):
        from exp_runtime.application import Application
        app, game = Application.__new__(Application), Mock(music_volume=.5, sound_volume=.5)
        app.state, app.game = Mock(), game
        app.state.persist.side_effect = OSError(28, 'No space left on device')
        app.settings, app.fixed_window = Mock(), False
        with self.assertLogs(level='WARNING'):
            app.save_game_settings()
        game._notice.assert_called_once()


if __name__ == '__main__':
    unittest.main()
