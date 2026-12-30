"""Where a game may be imported, where the app looks for one, and one game that can't be read (audit FX3-4, WIP-13; 2026-12-30)."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class Places(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        data = patch('exp_runtime.launcher.user_data_directory', return_value=self.root / 'data')
        data.start()
        self.addCleanup(data.stop)

    def test_a_folder_with_a_players_own_files_takes_no_game(self):
        from exp_runtime.application import takes_import
        folder = self.root / 'mine'
        self.assertTrue(takes_import(folder))
        (folder / 'saves').mkdir(parents=True)
        for name in ('player.json', '.DS_Store', 'library.json.corrupt', 'Thumbs.db'):
            (folder / name).touch()
        self.assertTrue(takes_import(folder))                       # (what a library leaves)
        (folder / 'notes.txt').touch()
        self.assertFalse(takes_import(folder))
        own = self.root / 'data' / 'libraries' / 'shs'
        own.mkdir(parents=True)
        (own / 'notes.txt').touch()
        self.assertTrue(takes_import(own))                          # (the app's own place)

    def test_the_start_says_when_the_list_of_games_cannot_be_read(self):
        from exp_runtime import reading
        from exp_runtime.application import LOCATIONS_UNREAD, Application
        path = self.root / 'data' / 'launcher.json'
        path.parent.mkdir()
        path.write_text(json.dumps(dict(version=2, libraries={})), encoding='utf-8')

        def message():
            app = Application(self.root / 'none', audio=False, check_updates=False, settings_path=self.root / 'settings.json')
            app.executor.shutdown()
            return app.message
        self.assertNotIn(LOCATIONS_UNREAD, message())
        real = Path.read_bytes
        with patch.object(Path, 'read_bytes', lambda p: real(p) if p != path else (_ for _ in ()).throw(PermissionError('held'))), \
                patch.object(reading, 'WAIT_S', 0):
            self.assertIn(LOCATIONS_UNREAD, message())


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class OneGameUnread(unittest.TestCase):
    def test_all_episodes_with_every_game_unread_says_why(self):
        from exp_runtime.content import ContentError
        from exp_runtime.desktop_app_hd import AllEpisodesList
        with tempfile.TemporaryDirectory() as root:
            for game in ('shs', 'cod'):
                (Path(root) / game).mkdir()
                (Path(root) / game / 'library.json').write_text('{"profile": "none"}')
            app = SimpleNamespace(library_path=lambda game: Path(root) / game, settings=None, message='')
            with self.assertLogs(level='WARNING'), self.assertRaisesRegex(ContentError, 'Unsupported'):
                AllEpisodesList(app, None)


if __name__ == '__main__':
    unittest.main()
