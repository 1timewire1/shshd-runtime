"""The app's own saving (`SHSEngine::onTick` every 60 s, `onExit` when the app is left), on a stand-in application shell."""
import importlib.util
import os
from types import SimpleNamespace
import unittest
import unittest.mock
from unittest.mock import Mock


class StoryTreeTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from exp_runtime.runtime import Session
        from test_runtime import Resources, branching_program
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        resources = Resources(branching_program())
        resources.library.directory, resources.record = self.root, dict(resources.record, id='x')
        self.session = Session(resources)
        self.session.advance()

    def test_a_story_tree_that_cannot_be_written_does_not_stop_the_story(self):
        with unittest.mock.patch('pathlib.Path.replace', side_effect=PermissionError('in use')), self.assertLogs() as logs:
            self.session._save_dt_view()
        self.assertIn('Could not save the story tree', logs.output[0])
        self.assertEqual([path.name for path in self.root.rglob('*') if path.is_file()], [])


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class AutosaveTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime import application
        self.pygame, self.module = pygame, application
        self.addCleanup(pygame.quit)
        session = SimpleNamespace(episode_exited=False, episode_ended=False, pending=SimpleNamespace(name='dialogue'),
                                  resources=SimpleNamespace(record={'id': 'episode'}))
        game = SimpleNamespace(session=session, handle_event=Mock(return_value=True), tick=Mock())
        self.app = SimpleNamespace(
            game=game, screen='game', active=True, pressed=None, busy=False, message='', job=None, autosave_age=0, autosaves_failed=0,
            unsaved_entry=True, state=SimpleNamespace(checkpoint=Mock(return_value='path'), save_refused=None),
            fixed_window=False, save_screenshot=Mock(),
            refresh_saves=Mock(), flush_drops=Mock(), return_to_menu=Mock(), cancel_pointer=Mock(),
            _sync_menu_music=Mock(), settings=SimpleNamespace(check_for_updates=False), update_prompt=None)
        self.app.autosave = lambda **kwargs: self.module.Application.autosave(self.app, **kwargs)
        self.app.minigame_playing = lambda: self.module.Application.minigame_playing(self.app)

    def tick(self, elapsed):
        self.module.Application.tick(self.app, elapsed)

    def test_the_game_is_saved_every_sixty_seconds_of_play(self):
        self.tick(59000)
        self.app.state.checkpoint.assert_not_called()
        self.tick(1500)
        self.app.state.checkpoint.assert_called_once_with(self.app.game.session, check=True)
        self.assertEqual(self.app.autosave_age, 0)
        self.app.save_screenshot.assert_not_called()                 # only leaving the app photographs the game
        self.tick(30000)
        self.app.state.checkpoint.assert_called_once()

    def test_a_phones_save_each_minute_is_not_read_back_and_leaving_says_when_it_was_refused(self):
        self.app.fixed_window, self.app.game.tell = True, Mock()
        self.tick(61000)
        self.app.state.checkpoint.assert_called_once_with(self.app.game.session, check=False)
        self.app.state.save_refused = 'why'
        self.app.autosave()
        self.app.game.tell.assert_not_called()
        self.app.autosave(screenshot=True)
        self.app.game.tell.assert_called_once_with('Not Saved', 'why')

    def test_a_save_due_in_a_minigame_waits_for_its_end(self):
        """Not native (owner, 2026-11-16): a save is a stalled frame, 109 ms on the g54 in the Diss Battle."""
        for name in ('x360_battle', 'word_game', 'arena_frame'):
            self.app.game.session.pending = SimpleNamespace(name=name)
            self.app.autosave_age = 0
            self.tick(59000)
            self.tick(30000)                                          # due, and held
            self.app.state.checkpoint.assert_not_called()
            self.app.game.session.pending = SimpleNamespace(name='dialogue')
            self.tick(16)                                             # the game over: saved at once
            self.app.state.checkpoint.assert_called_once_with(self.app.game.session, check=True)
            self.assertEqual(self.app.autosave_age, 0)
            self.app.state.checkpoint.reset_mock()

    def test_switching_windows_does_not_put_the_next_save_off(self):
        lost = self.pygame.event.Event(self.pygame.WINDOWFOCUSLOST)
        self.module.Application.handle_event(self.app, lost)            # the one save for this entry
        self.app.state.checkpoint.reset_mock()
        for _ in range(3):                                              # (2026-12-27: each switch started the minute again)
            self.module.Application.handle_event(self.app, self.pygame.event.Event(self.pygame.WINDOWFOCUSGAINED))
            self.tick(25000)
            self.module.Application.handle_event(self.app, lost)
        self.app.state.checkpoint.assert_called_once()

    def test_leaving_the_app_saves_once_until_the_game_is_entered_again(self):
        lost = self.pygame.event.Event(self.pygame.WINDOWFOCUSLOST)
        self.module.Application.handle_event(self.app, lost)
        self.app.state.checkpoint.assert_called_once()
        self.app.save_screenshot.assert_called_once()
        self.assertFalse(self.app.unsaved_entry)
        self.module.Application.handle_event(self.app, lost)          # +0x649ce was cleared by the first
        self.app.state.checkpoint.assert_called_once()

    def test_nothing_is_saved_without_a_screen_or_after_the_episode_ends(self):
        self.app.game.session.pending = None
        self.assertIsNone(self.module.Application.autosave(self.app))
        self.app.game.session.pending = SimpleNamespace(name='dialogue')
        self.app.game.session.episode_exited = self.app.game.session.episode_ended = True
        self.assertIsNone(self.module.Application.autosave(self.app))
        self.app.state.checkpoint.assert_not_called()

    def test_a_failed_save_is_logged_and_the_game_carries_on(self):
        self.app.state.checkpoint.side_effect = OSError('disk full')
        with self.assertLogs(level='WARNING'):
            self.assertIsNone(self.module.Application.autosave(self.app))
        self.assertEqual(self.app.message, '')

    def test_closing_during_an_import_draws_until_it_is_done(self):
        # Audit PLAT-9: the window stood frozen while the import finished.
        app = self.app
        left, drawn = [3], []

        def done():
            left[0] -= 1
            return left[0] < 0
        app.sync, app.closing, app.job_kind, app.job = Mock(), False, 'episodes', SimpleNamespace(done=done)
        import pygame
        pygame.display.init()
        app.guarded = lambda where, call: call()
        app.render = lambda: drawn.append(self.module.Application.busy_title.__get__(app)())
        self.module.Application.finish_job(app)
        app.sync.stop.assert_called_once()
        self.assertEqual(set(drawn), {'Finishing Before Closing'})
        drawn.clear()
        app.closing = False
        app.job_kind, left[0] = 'previews', 3                                # (stop_previews ends those)
        self.module.Application.finish_job(app)
        app.job = None
        self.module.Application.finish_job(app)
        self.assertEqual((drawn, app.closing), ([], False))

    def test_from_the_second_failed_save_in_a_row_the_story_says_so(self):
        # Audit improvement, 2026-12-28: a full disk's failures were only logged.
        app, notice = self.app, Mock()
        app.game._notice = notice
        app.state.checkpoint.side_effect = OSError('disk full')
        with self.assertLogs(level='WARNING'):
            self.module.Application.autosave(app)
            notice.assert_not_called()                      # (one may pass: a virus scanner holding the file)
            self.module.Application.autosave(app)
            notice.assert_called_once_with(self.module.AUTOSAVE_FAILED)
            app.state.checkpoint.side_effect = None
            self.module.Application.autosave(app)
            app.state.checkpoint.side_effect = OSError('disk full')
            self.module.Application.autosave(app)           # (one went in meanwhile: counted from there)
        notice.assert_called_once()

    def test_finishing_football_season_unlocks_warping_for_good(self):
        app = self.app
        app.state.warp_unlocked = False
        app.state.persist = Mock()
        app._attempt = lambda operation: operation()
        app.game.session.resources = SimpleNamespace(record={'builtin': 'football-star'})
        unlock = lambda: self.module.Application.unlock_warp_if_football_finished(app)
        unlock()
        self.assertFalse(app.state.warp_unlocked)                     # still playing
        app.game.session.episode_exited = app.game.session.episode_ended = True
        unlock()
        self.assertTrue(app.state.warp_unlocked)
        app.state.persist.assert_called_once()
        app.state.warp_unlocked = False
        app.game.session.resources = SimpleNamespace(record={'id': 'some downloaded episode'})
        unlock()
        self.assertFalse(app.state.warp_unlocked)                     # another episode's end does not


if __name__ == '__main__':
    unittest.main()
