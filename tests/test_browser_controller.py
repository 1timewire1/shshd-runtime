"""The file browser with a controller or the keys (ROADMAP 3.74 stage 6, reference/CONTROLLER_PLAN.md G9): the highlight
walks the whole folder, scrolling the list; paging keeps it on a row; the path row can't trap a controller."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
import pygame

from scratch_settings import scratch_settings


class BrowserKeysTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()          # (macOS: /var is /private/var, as the browser shows it)
        self.files = self.root / 'files'
        self.files.mkdir()
        for i in range(30):
            (self.files / f'story{i:02}.zip').write_bytes(b'x')
        preferences = patch('exp_runtime.launcher.user_data_directory', return_value=self.root / 'SHSHD Runtime')
        preferences.start()
        self.addCleanup(preferences.stop)
        from exp_runtime.application import Application
        self.app = Application(audio=False, check_updates=False, settings_path=scratch_settings(self))
        self.addCleanup(self.app.close)
        self.app.folder = self.files
        self.app.browse('bulk')
        self.app.transition_from = None                 # (the screen's slide in done: its buttons take input)
        self.app.render()
        self.assertTrue(self.app.buttons, (self.app.screen, self.app.busy))

    def key(self, key, pad=None):
        from exp_runtime.gamepad import key_event
        self.app.handle_event(key_event(key, pad) if pad else pygame.event.Event(pygame.KEYDOWN, key=key))
        self.app.render()

    def focused(self):
        app = self.app
        return app.buttons[app.focus_index % len(app.buttons)][1]

    def walk_to_first_file(self):
        self.key(pygame.K_DOWN)
        for _ in range(6):
            if self.focused()[0] == 'file':
                return
            self.key(pygame.K_DOWN)
        self.fail(f'no file row reached: {self.focused()}')

    def test_down_walks_the_folder_and_scrolls_the_list(self):
        self.assertEqual(self.app.screen, 'browser')
        self.walk_to_first_file()
        self.assertEqual(self.focused(), ('file', self.files / 'story00.zip'))
        for _ in range(20):
            self.key(pygame.K_DOWN)
        self.assertEqual(self.focused(), ('file', self.files / 'story20.zip'))
        self.assertGreater(self.app.app_screens.browser_scroll, 0)          # (row 20 is far below the first screen)
        for _ in range(9):
            self.key(pygame.K_DOWN)
        self.key(pygame.K_DOWN)                                             # (past the last file: on to Back)
        self.assertEqual(self.focused(), ('back',))

    def test_paging_keeps_the_highlight_on_a_file_row(self):
        self.walk_to_first_file()
        self.key(pygame.K_PAGEDOWN)
        self.assertEqual(self.focused()[0], 'file')
        self.assertNotEqual(self.focused(), ('file', self.files / 'story00.zip'))  # (scrolled away: the nearest shown)

    def test_the_path_row_lets_a_controller_go(self):
        self.key(pygame.K_DOWN)
        self.assertEqual(self.focused(), ('path',))
        self.key(pygame.K_RETURN, 'south')                                  # (a controller: nothing to type with)
        self.assertNotEqual(self.app.focus, 'path')
        self.key(pygame.K_RETURN)                                           # (the keyboard types a path, as before)
        self.assertEqual(self.app.focus, 'path')
        self.key(pygame.K_DOWN)                                             # (the arrows leave it)
        self.assertEqual((self.app.focus, self.app.path_text), ('buttons', str(self.files)))
        self.assertNotEqual(self.focused(), ('path',))


if __name__ == '__main__':
    unittest.main()
