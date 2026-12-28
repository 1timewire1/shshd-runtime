"""Menus after something went wrong or was cut short (the 2026-12 audit's menu findings)."""
from concurrent.futures import Future
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class Held(SimpleNamespace):
    """A story left for the main menu, episode `a`."""

    def __init__(self):
        super().__init__(session=SimpleNamespace(resources=SimpleNamespace(record={'id': 'a'})))


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class FailedJobTests(unittest.TestCase):
    """MENU-4: a job that stopped part of the way left the menus as they were before it."""

    def setUp(self):
        import tempfile
        from exp_runtime.application import Application
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        app = self.app = Application(audio=False, library_root=self.root / 'libraries', settings_path=self.root / 'settings.json')
        self.addCleanup(app.close)
        self.save = self.root / 'a.shs-auto.json'
        self.save.write_text('the story as it was left')
        app.library = SimpleNamespace(episodes=[{'id': 'a'}, {'id': 'b'}], directory=self.root, close=lambda: None)
        app.state = SimpleNamespace(save_path=lambda episode, automatic: self.save)
        app.refresh_saves, app.drop_game = Mock(), Mock(side_effect=lambda: setattr(app, 'game', None))
        self.addCleanup(lambda: vars(app).update(library=None, state=None, game=None))
        app.game = self.held = Held()
        app.picker, app.shot_cache = object(), {'a': object()}

    def run_job(self, work, title='Deleting episodes'):
        app, done = self.app, Mock()
        app.executor = SimpleNamespace(submit=self.submit, shutdown=lambda *a, **k: None)
        app.start_data_job(title, work, done)
        with self.assertLogs(level='WARNING'):
            app.tick(0)
        return done

    @staticmethod
    def submit(work, library):
        future = Future()
        try:
            future.set_result(work(library))
        except Exception as error:
            future.set_exception(error)
        return future

    def test_the_lists_are_built_again_and_the_message_names_the_job(self):
        def work(library):
            del library.episodes[1]
            raise OSError('The file is in use')
        done = self.run_job(work)
        done.assert_not_called()
        self.assertEqual(self.app.message, "Deleting episodes didn't finish: The file is in use")
        self.assertIsNone(self.app.picker)
        self.assertEqual(self.app.shot_cache, {})
        self.app.refresh_saves.assert_called_once_with()
        self.assertIs(self.app.game, self.held)                     # (its save wasn't touched: Resume stays)

    def test_a_held_story_goes_when_its_save_was_replaced_or_removed(self):
        def replaced(library):
            self.save.write_text('the one from the backup')
            raise OSError('The disk is full')

        def removed(library):
            self.save.unlink()
            raise OSError('The disk is full')
        for work in (replaced, removed):
            with self.subTest(work.__name__):
                self.save.write_text('the story as it was left')
                self.app.game = Held()
                self.run_job(work, 'Restoring progress')
                self.assertIsNone(self.app.game)

    def test_an_error_nobody_expected_does_the_same(self):
        def work(library):
            self.save.unlink()
            raise KeyError('x')
        self.run_job(work)
        self.assertIsNone(self.app.picker)
        self.assertIsNone(self.app.game)

    def test_with_no_game_open_the_choosers_icons_are_read_again(self):
        app = self.app
        app.library = app.state = app.game = None
        app._chooser_games = {'shs': ('stamp', [])}

        def work(library):
            raise OSError('The disk is full')
        self.run_job(work, 'Adding Content')
        self.assertIsNone(app._chooser_games)
        self.assertEqual(app.message, "Adding Content didn't finish: The disk is full")


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class TickListTests(unittest.TestCase):
    """MENU-5: an episode file dropped on a tick list of Data Management's left Back going to that list's page."""

    def test_the_lists_kind_goes_with_the_list(self):
        from exp_runtime.application import Application
        from exp_runtime.desktop_episode_list_hd import EpisodeChoice
        left = []

        class Menus:
            choice_kind, back = Application.choice_kind, Application.back
            message, screen, history, library = '', 'picker', [], object()
            shell = SimpleNamespace(overlay_active=False)
            app_screens = None
            app_options_open = staticmethod(lambda: False)

            def leave_choice(self):
                left.append('page')

            def show(self, screen, remember=True):
                left.append(screen)
        app = Menus()
        app.picker = SimpleNamespace(choosing=EpisodeChoice('Delete Episodes', 'Delete', {'a'}, kind='delete_episodes'))
        self.assertEqual(app.choice_kind, 'delete_episodes')
        app.back()
        app.picker = None                                   # (the import's end)
        self.assertIsNone(app.choice_kind)
        app.picker = SimpleNamespace(choosing=None)         # (Episodes On Demand)
        app.back()
        self.assertEqual(left, ['page', 'main'])


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class UpdateWithoutABrowserTests(unittest.TestCase):
    """MENU-6: Yes to an update closed the app over the message that gives the address."""

    def test_the_app_closes_only_once_a_browser_opened(self):
        from exp_runtime.application import Application
        for opened in (True, False):
            with self.subTest(opened=opened):
                app = SimpleNamespace(url_opener=None, message='')
                with patch('exp_runtime.application.webbrowser.open', return_value=opened):
                    self.assertIs(Application.open_url(app, 'https://example.com/release'), opened)
                self.assertEqual(app.message, '' if opened else 'Open this page in your browser: https://example.com/release')
        self.assertIs(Application.open_url(SimpleNamespace(url_opener=None, message=''), 'file:///c'), False)

    def test_a_long_address_or_path_stays_on_its_card(self):
        from exp_runtime.hd_ui import long_words_broken
        address = 'https://github.com/owner/repository/releases/tag/v0.5.0'
        broken = long_words_broken(f'Open this page in your browser: {address}', lambda words: len(words) <= 30)
        self.assertEqual(broken, 'Open this page in your browser: https://github.com/owner/\nrepository/releases/tag/v0.5.0')
        path = 'C:' + '\\folder' * 9
        broken = long_words_broken(f"In use: '{path}'\nTry again.", lambda words: len(words) <= 30)
        self.assertTrue(all(len(word) <= 30 for word in broken.replace('\n', ' ').split(' ')))
        self.assertEqual(broken.replace('\n', ''), f"In use: '{path}'Try again.")
        self.assertEqual(long_words_broken('A short\nmessage', lambda words: len(words) <= 30), 'A short\nmessage')
        self.assertEqual(long_words_broken('abc', lambda words: False), 'a\nb\nc\n')          # (no room at all: it ends)


if __name__ == '__main__':
    unittest.main()
