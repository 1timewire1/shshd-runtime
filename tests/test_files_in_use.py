"""A player's file that can't be read just now is neither damaged nor missing: nothing is written over it (audit WIP-1 to WIP-4)."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from exp_runtime import reading
from exp_runtime.menu import MenuState
from exp_runtime.runtime import FileInUse, SaveError, Session
from exp_runtime.settings import AppSettings
from test_save_fixes import InALibrary

DESKTOP = importlib.util.find_spec('pygame')


@contextlib.contextmanager
def held(*names, times=None):
    """The files called `names` can't be read: for good, or the first `times` times."""
    read, left = Path.read_bytes, [times]

    def refused(path):
        if path.name in names and left[0] != 0:
            if left[0] is not None:
                left[0] -= 1
            raise PermissionError(13, 'Permission denied', str(path))
        return read(path)
    with patch.object(Path, 'read_bytes', refused), patch.object(reading, 'WAIT_S', 0):
        yield


class FilesInUse(unittest.TestCase):
    make, forks, app = InALibrary.make, InALibrary.forks, InALibrary.app

    def played(self):
        library = self.forks(tree=True)
        state = MenuState(library)
        state.names['$USR'] = 'Johnny'
        state.finished, state.trophies = {'a' * 64}, {'b' * 64}
        session = state.session(state.selected)
        session.advance()
        path = state.checkpoint(session)
        return library, state, path

    def test_names_and_marks_that_cannot_be_read_are_never_written_over(self):
        library, _, _ = self.played()
        path = library.directory / 'player.json'
        good = path.read_bytes()
        with held('player.json'), self.assertLogs(level='WARNING'), self.assertRaises(FileInUse) as refused:
            MenuState(library)
        self.assertIsInstance(refused.exception, SaveError)
        self.assertIsInstance(refused.exception, OSError)           # (what every caller shows as a message)
        self.assertIn('nothing was changed', str(refused.exception))
        self.assertEqual(path.read_bytes(), good)
        self.assertFalse(path.with_name('player.json.corrupt').exists())
        with held('player.json', times=reading.TRIES - 1):          # (a moment's lock is waited out)
            state = MenuState(library)
        self.assertEqual((state.names['$USR'], state.finished, state.warning), ('Johnny', {'a' * 64}, ''))

    @unittest.skipUnless(sys.platform == 'win32', 'a lock only Windows has')
    def test_a_file_another_program_holds(self):
        import ctypes
        library, _, _ = self.played()
        path = library.directory / 'player.json'
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)      # (read, shared with nobody)
        try:
            with patch.object(reading, 'WAIT_S', 0), self.assertLogs(level='WARNING'), self.assertRaises(FileInUse):
                MenuState(library)
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
        self.assertEqual(MenuState(library).names['$USR'], 'Johnny')

    def test_a_tree_that_cannot_be_read_is_not_begun_again(self):
        library, state, _ = self.played()
        path = Session.tree_files(library.open_episode(state.selected))[0]
        good = path.read_bytes()
        for resume in (True, False):
            with held(path.name), self.assertRaises(FileInUse):
                state.session(state.selected, resume=resume)
        self.assertEqual(path.read_bytes(), good)
        with held(path.name):                                       # (a session that writes nothing goes without it)
            self.assertIsNone(Session(library.open_episode(state.selected), ephemeral=True).engine.dt_view.root)

    def test_settings_that_cannot_be_read_are_not_written_over(self):
        self.make((0x33,))                                          # (its folder)
        path = self.root / 'settings.json'
        AppSettings(path).set_start_in('shs')
        good = path.read_bytes()
        with held('settings.json'), self.assertLogs(level='WARNING'):
            settings = AppSettings(path)
        self.assertIn("can't be read right now", settings.warning)
        self.assertFalse(settings.check_for_updates)                # (it may have been off)
        settings.set_start_in('cod')
        settings.set_preferences(dict(music=False))
        self.assertEqual((settings.start_in, settings.preferences), ('cod', dict(music=False)))      # (in force until it closes)
        self.assertEqual((path.read_bytes(), path.with_name('settings.json.corrupt').exists()), (good, False))
        self.assertEqual(AppSettings(path).start_in, 'shs')

    def test_a_full_disk_does_not_keep_a_story_from_opening(self):
        library, state, _ = self.played()                           # (audit WIP-7)
        with patch.object(state, 'persist', side_effect=OSError(28, 'No space left on device')), \
                self.assertLogs(level='WARNING'):
            for resume in (True, False):
                self.assertIsNotNone(state.session(state.selected, resume=resume))

    def test_a_number_no_float_holds_does_not_stop_the_start(self):
        self.make((0x33,))                                          # (audit FXD-3)
        path = self.root / 'settings.json'
        path.write_text('{"version": 1, "played": {"shs": 1%s, "cod": 1700000000}}' % ('0' * 400), encoding='utf-8')
        self.assertEqual(AppSettings(path).played, {'cod': 1700000000.})

    @unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
    def test_continue_keeps_a_save_it_cannot_read(self):
        library, _, path = self.played()
        app = self.app(library)
        self.addCleanup(setattr, app, 'library', None)
        app.game = None
        good = path.read_bytes()
        with held(path.name), self.assertLogs(level='WARNING'):
            app.start(resume=True)
        self.assertIsNone(app.game)
        self.assertIn("can't be read right now", app.message)
        self.assertEqual((path.read_bytes(), path.with_name(path.name + '.corrupt').exists()), (good, False))
        app.start(resume=True)
        self.assertIsNotNone(app.game)
        path.write_text('{"cut')                                    # (a damaged one is still set aside)
        app.game = None
        app.start(resume=True)
        self.assertTrue(path.with_name(path.name + '.corrupt').exists())

    @unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
    def test_all_episodes_does_not_open_as_new(self):
        # (It keeps a menu state of its own for each game, and a star tapped there saves the whole file: audit NEW-5.)
        from exp_runtime.desktop_app_hd import AllEpisodesList
        library, _, _ = self.played()
        app = SimpleNamespace(library_path=lambda game: library.directory if game == 'shs' else self.root / 'none',
                              settings=AppSettings(self.root / 'settings.json'))
        with held('player.json'), self.assertLogs(level='WARNING'), self.assertRaises(FileInUse):
            AllEpisodesList(app, None)

    @unittest.skipUnless(DESKTOP, 'desktop extra is not installed')
    def test_the_app_goes_to_the_game_chooser_and_says_why(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.application import Application
        library, _, _ = self.played()
        self.addCleanup(pygame.quit)
        good = (library.directory / 'player.json').read_bytes()
        with held('player.json'), self.assertLogs(level='WARNING'):
            app = Application(library.directory, audio=False, check_updates=False, settings_path=self.root / 'settings.json')
            self.addCleanup(app.close)
            self.assertEqual((app.screen, app.library), ('games', None))
            self.assertIn('nothing was changed', app.message)
            with patch.object(app, 'library_path', return_value=library.directory):
                app._attempt(lambda: app.choose_game('shs'))
                self.assertEqual((app.screen, app.library), ('games', None))
                self.assertIn('nothing was changed', app.message)
        self.assertEqual((library.directory / 'player.json').read_bytes(), good)
        self.assertEqual(MenuState(library).names['$USR'], 'Johnny')


del InALibrary                  # (or its own tests would run here too)

if __name__ == '__main__':
    unittest.main()
