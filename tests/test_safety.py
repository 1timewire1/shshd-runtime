"""The safety net (safety.py, Application.guarded): an error nobody expected becomes a message or a stopped story, never a
closed app; the log keeps it; and a story stopped halfway through a step is never saved over its last save."""
from concurrent.futures import Future
import importlib.util
import logging
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime import safety
from scratch_settings import scratch_settings
from test_runtime import Resources, branching_program


def fail(error):
    def work(*_):
        raise error
    return work


class LogTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        root = logging.getLogger()
        level, handlers = root.level, list(root.handlers)

        def restore():
            root.handlers[:] = handlers
            root.setLevel(level)
        self.addCleanup(restore)

    def test_the_log_keeps_an_errors_traceback_and_one_handler(self):
        safety.install_log(self.root / 'one')
        path = safety.install_log(self.root / 'two')
        try:
            {}['missing']
        except KeyError as error:
            logging.error('Caught: %s', error, exc_info=error)
        text = path.read_text(encoding='utf-8')
        self.assertIn('Caught', text)
        self.assertIn("{}['missing']", text)
        self.assertFalse((self.root / 'one' / safety.LOG_NAME).exists())

    def test_a_log_that_cannot_be_written_stops_nothing(self):
        blocked = self.root / 'file'
        blocked.write_text('x')
        safety.install_log(blocked)                     # (a file where the folder should be)
        logging.error('nowhere to go')

    def test_a_long_log_starts_afresh_and_keeps_the_one_before(self):
        path = self.root / safety.LOG_NAME
        with patch.object(safety, 'LOG_LIMIT', 200):
            path.write_text('x' * 300)
            safety.install_log(self.root)
            self.assertEqual(path.with_suffix('.log.old').read_text(), 'x' * 300)
            for _ in range(50):
                logging.error('again and again and again')
            logging.error('the last')                   # (audit REP-15: a run of days logged nothing any more)
        self.assertLess(path.stat().st_size, 400)
        self.assertLess(path.with_suffix('.log.old').stat().st_size, 400)
        self.assertIn('the last', path.read_text())

    def test_what_ends_the_app_or_a_thread_is_logged_first(self):
        before = Mock()
        hooks = sys.excepthook, safety.threading.excepthook
        self.addCleanup(lambda: (setattr(sys, 'excepthook', hooks[0]), setattr(safety.threading, 'excepthook', hooks[1])))
        sys.excepthook = safety.threading.excepthook = before
        safety.install_hooks()
        error = KeyError('gone')
        with self.assertLogs(level='ERROR') as logs:
            sys.excepthook(KeyError, error, None)
            safety.threading.excepthook(SimpleNamespace(exc_type=KeyError, exc_value=error, exc_traceback=None,
                                                        thread=SimpleNamespace(name='worker')))
        self.assertEqual([record.levelname for record in logs.records], ['CRITICAL', 'ERROR'])
        self.assertEqual(before.call_count, 2)          # (whatever was there still runs)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class NetTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.application import Application
        self.pygame = pygame
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(pygame.quit)
        self.root = Path(temporary.name)
        self.app = Application(audio=False, check_updates=False, library_root=self.root, settings_path=scratch_settings(self))
        self.addCleanup(lambda: self.app.executor.shutdown(wait=True))

    def story(self):
        """The app with a story open, without a library: (its Desktop, its Session)."""
        from exp_runtime.desktop import Desktop
        from exp_runtime.runtime import Session
        resources = Resources(branching_program())
        resources.library.directory, resources.record = self.root, dict(resources.record, id='x')
        self.app.game = Desktop(Session(resources), audio=False, on_main_menu=self.app.return_to_menu)
        self.app.screen = 'game'
        return self.app.game, self.app.game.session

    def test_an_unexpected_error_becomes_a_message(self):
        with self.assertLogs(level='ERROR') as logs:
            self.assertTrue(self.app.guarded('events', fail(KeyError('row')), default=True))
        self.assertEqual(self.app.message, safety.UNEXPECTED)
        self.assertIn('KeyError', logs.output[0])
        self.assertIn('Traceback', logs.output[0])

    def test_an_error_with_words_for_the_player_shows_them(self):
        from exp_runtime.exp import ContentError
        with self.assertLogs(level='ERROR'):
            self.app.guarded('events', fail(ContentError('Import its latest build')))
        self.assertEqual(self.app.message, 'Import its latest build')

    def test_a_screen_that_keeps_failing_gives_way_to_the_chooser(self):
        self.app.screen = 'help'
        with self.assertLogs(level='ERROR') as logs:
            for _ in range(safety.RESCUE_AFTER):
                self.app.guarded('render', fail(TypeError('art')))
        self.assertEqual((self.app.screen, self.app.message), ('games', safety.RESCUED))
        self.assertEqual(sum('Caught' in line for line in logs.output), 1)      # (one report of the same error)
        self.app.guarded('render', self.app.render)                             # the chooser draws
        self.assertEqual(self.app._failing, {})

    def test_an_app_that_cannot_recover_closes(self):
        with self.assertLogs(level='ERROR'):
            for _ in range(safety.CLOSE_AFTER):
                self.app.guarded('render', fail(TypeError('art')))
            with self.assertRaises(TypeError):
                self.app.guarded('render', fail(TypeError('art')))

    def test_a_row_tapped_again_and_again_never_leaves_the_screen(self):
        self.app.screen = 'help'
        with self.assertLogs(level='ERROR'):
            for _ in range(safety.CLOSE_AFTER * 2):
                self.app.guarded('events', fail(KeyError('row')), default=True)
        self.assertEqual(self.app.screen, 'help')

    def test_the_self_test_still_fails_on_an_error(self):
        self.app.raise_errors = True
        with self.assertRaises(KeyError):
            self.app.guarded('render', fail(KeyError('row')))

    def test_a_job_that_fails_in_a_way_nobody_expected_says_so(self):
        job = Future()
        job.set_exception(TypeError('bad entry'))
        self.app.job, self.app.job_kind = job, 'episodes'
        with self.assertLogs(level='ERROR'):
            self.app.tick(16)
        self.assertEqual(self.app.message, safety.UNEXPECTED)
        self.assertFalse(self.app.busy)

    def test_a_stopped_story_shows_its_page_and_is_not_saved(self):
        from exp_runtime.menu import MenuState
        game, session = self.story()
        self.assertIsNotNone(session.pending)
        with patch.object(session, 'tick', side_effect=KeyError('step')), self.assertLogs(level='ERROR'):
            self.app.guarded('tick', self.app.tick, 16)
        self.assertEqual((self.app.screen, game.error, session.broken), ('game', safety.STORY_STOPPED, True))
        self.assertEqual(self.app.message, '')
        with patch.object(session, 'save') as save:
            self.assertIsNone(MenuState.checkpoint(SimpleNamespace(), session))
            self.app.autosave()
        save.assert_not_called()

    def test_a_story_stopped_by_words_of_its_own_can_still_be_saved(self):
        from exp_runtime.exp import ContentError
        game, session = self.story()
        with patch.object(game, 'render', side_effect=ContentError('No picture 7')), self.assertLogs(level='ERROR'):
            self.app.guarded('render', self.app.render)
        self.assertEqual(game.error, 'No picture 7')
        self.assertFalse(getattr(session, 'broken', False))

    def test_the_stopped_page_can_be_left_with_a_finger_whatever_was_open(self):
        pygame = self.pygame
        game, session = self.story()
        game.menu_open, game.panels_open, game.overlay_progress = True, True, 1.0
        game.fade = dict(kind=6, phase='in', since=0, frozen=None)
        with self.assertLogs(level='ERROR'):
            self.app.guarded('render', fail(KeyError('step')))
        self.app.guarded('render', self.app.render)
        self.assertEqual(self.app.caught, 1)            # (its page draws without another error)
        rect = next(rect for rect, command in game.buttons if command == ('main_menu',))
        left = []
        game.on_main_menu = lambda **box: left.append(box)
        point = (game.viewport.x + rect.centerx * game.viewport.width / 480,
                 game.viewport.y + rect.centery * game.viewport.height / 720)
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            game.handle_event(pygame.event.Event(kind, button=1, pos=point))
        self.assertEqual(len(left), 1)
        self.assertNotIn(('save',), [command for _, command in game.buttons])

    def test_the_computers_loop_goes_through_the_safety_net(self):
        # Audit TEST-9: the net had its tests, and none that the loop and the events' delivery use it.
        called, app = [], self.app

        def guarded(name, work, *args, default=None):
            called.append((name, work))
            return default if len(called) < 5 else False
        with patch.object(app, 'guarded', guarded), patch('exp_runtime.gamepad.Gamepads.start', return_value=None), \
                patch.object(self.pygame.event, 'get', return_value=[self.pygame.event.Event(self.pygame.USEREVENT)]):
            app.run()
        self.assertEqual(called, [('render', app.render), ('events', app.handle_event), ('tick', app.tick), ('render', app.render),
                                  ('events', app.handle_event)])

    def test_the_test_channel_can_stop_a_story(self):
        from exp_runtime.test_channel import Commands
        game, session = self.story()
        self.assertTrue(Commands(None, self.app).do_poke('stop')['ok'])
        with self.assertLogs(level='ERROR'):
            self.app.guarded('tick', self.app.tick, 16)
        self.assertEqual((game.error, session.broken), (safety.STORY_STOPPED, True))
        self.assertNotIn('tick', vars(session))

    def test_a_stopped_story_offers_a_report_until_one_is_made(self):
        from exp_runtime.desktop_report import REPORTED, ReportPage
        from exp_runtime.problem_report import SENT
        pygame = self.pygame
        game, session = self.story()
        opened = []
        game.on_report = lambda: opened.append(1)
        game.render()
        self.assertNotIn(('report',), [command for _, command in game.buttons])     # (a story that goes on)
        game.stop(broken=True)
        game.render()
        self.assertEqual([command for _, command in game.buttons].count(('report',)), 1)
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode=''))
        self.assertEqual(opened, [1])
        ReportPage.noted(SimpleNamespace(app=SimpleNamespace(game=game)), SENT)
        self.assertEqual(game.reported, (safety.STORY_STOPPED, REPORTED))
        game.render()
        self.assertNotIn(('report',), [command for _, command in game.buttons])
        game.error = None
        pending, session.pending = session.pending, SimpleNamespace(
            name='unhandled_yield', details={}, request=SimpleNamespace(yield_id=999, pc=5))
        game.render()                                   # (a step this build can't play: the story can't go on either)
        self.assertLessEqual({('report',), ('main_menu',), ('save',)}, {command for _, command in game.buttons})
        session.pending, game.error = pending, 'Another'
        game.render()
        self.assertIn(('report',), [command for _, command in game.buttons])

    def test_the_menu_over_a_stopped_story_takes_taps(self):
        pygame = self.pygame
        game, session = self.story()
        game.error = 'stopped'
        game.render()
        game.menu_open, sent = True, []
        with patch.object(game.pause_hd, 'available', return_value=True), patch.object(game, 'command', sent.append):
            game.buttons = [(pygame.Rect(0, 0, 480, 720), ('main_menu',))]
            for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                game.handle_event(pygame.event.Event(kind, button=1, pos=game.viewport.center))
        self.assertEqual(sent, [('main_menu',)])

    def test_leaving_a_stopped_story_lets_it_go(self):
        game, session = self.story()
        game.stop(broken=True)
        self.app.show, self.app.refresh_saves = Mock(), Mock()
        self.app.state = Mock()
        game.command(('main_menu',))
        self.assertIsNone(self.app.game)                # (Continue opens the last save, not this page again)
        self.app.state.checkpoint.assert_not_called()
        self.app.show.assert_called_once_with('main', remember=False)

    def test_a_menus_link_opens_web_pages_only(self):
        with patch('exp_runtime.application.webbrowser.open', return_value=True) as opened:
            with self.assertLogs(level='WARNING'):
                self.app.open_url('C:\\Windows\\System32\\calc.exe')
            opened.assert_not_called()
            self.app.open_url('https://example.invalid/')
        opened.assert_called_once_with('https://example.invalid/')

    def test_a_story_whose_drawing_failed_is_saved_where_it_is(self):
        game, session = self.story()
        self.app.show, self.app.refresh_saves, self.app.state = Mock(), Mock(), Mock()
        with patch.object(game, 'render', side_effect=KeyError('art')), self.assertLogs(level='ERROR'):
            self.app.guarded('render', self.app.render)
        self.assertEqual((game.error, getattr(session, 'broken', False)), (safety.STORY_STOPPED, False))
        with patch.object(game, 'snapshot', side_effect=KeyError('art')):
            game.command(('main_menu',))
        self.app.state.checkpoint.assert_called_once_with(session)
        self.assertIsNone(self.app.game)

    def test_a_stopped_story_a_full_disk_could_not_save_stays_open(self):
        game, session = self.story()
        self.app.show, self.app.refresh_saves, self.app.state = Mock(), Mock(), Mock()
        self.app.state.checkpoint.side_effect = OSError('No space left')
        game.error = 'No picture 7'
        with patch.object(self.app, 'save_screenshot'):
            game.command(('main_menu',))
        self.assertIs(self.app.game, game)
        self.assertEqual(self.app.message, 'No space left')


if __name__ == '__main__':
    unittest.main()
