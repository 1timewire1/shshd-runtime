"""The small story and menu faults of the 2026-12-30 audit (WLK-2, WLK-4, SCR-2 to 5, MNU-1, 2, NEW-3, 4, WID-1, 5, FXP-5,
FXT-3), and the tests it asked for beside them (TEST-18, 19)."""
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
import pygame

from exp_runtime import motion, scene_fade
from exp_runtime.data_scope import export_name
from exp_runtime.runtime import SaveError, Session, cut_of
from exp_runtime.shs.word_grid import EVERY_WORD, GridProblem
import test_gamepad
import test_save_fixes
from test_choice import timed_resources
from test_minigames import word_resources
from test_runtime import Resources, branching_program


class CutLineTests(unittest.TestCase):
    def test_the_part_a_setting_leaves_of_a_line_is_that_line(self):
        script = 'You win! Here is your bonus scene.'
        for shown in (script, 'You win!', 'Here is your bonus scene.'):
            self.assertTrue(cut_of(shown, script), shown)
        self.assertTrue(cut_of('(Here is it.)', '(You win! Here is it.)'))      # (_cut_verdict keeps the parenthesis)
        for shown in ('', '(', 'win!', 'Something else.', script + ' More.'):
            self.assertFalse(cut_of(shown, script), shown)


class StoryScreenTests(unittest.TestCase):
    def ui(self, resources):
        from exp_runtime.desktop import Desktop
        self.addCleanup(pygame.quit)
        self.addCleanup(motion.set_reduced, False)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        resources.library.directory = Path(temporary.name)
        ui = Desktop(Session(resources), audio=False)
        ui.active = True
        return ui

    def jumped(self, ui, ago=0):
        ui.fade = dict(kind=6, phase='in', since=pygame.time.get_ticks() - ago, frozen=None)

    def test_limited_animations_takes_taps_at_once_after_a_jump(self):
        ui = self.ui(timed_resources(1, timeout=2000, selection=1))
        remaining = ui.session.remaining_ms
        motion.set_reduced(True)
        self.jumped(ui)
        ui.tick(16)
        self.assertIsNone(ui.fade)                                  # nothing holds a tap back
        self.assertEqual(ui.session.remaining_ms, remaining)        # and the clock still waits, as with the fade
        ui.clock_waits_until = 0
        ui.tick(16)
        self.assertEqual(ui.session.remaining_ms, remaining - 16)

    def test_a_timed_choices_answers_take_a_tap_while_its_clock_waits(self):
        # audit FXF-1: the clock's wait held the answers' quarter second too, so they were dead for 1.7 seconds.
        ui = self.ui(timed_resources(1, timeout=2000, selection=1))
        ui.session.engine.choice_ms, remaining = 0, ui.session.remaining_ms
        motion.set_reduced(True)
        self.jumped(ui)
        for _ in range(10):
            ui.tick(30)
        self.assertEqual(ui.session.remaining_ms, remaining)
        self.assertTrue(ui.session.choice_ready)
        # With the fade there is a cover, and behind it neither runs.
        motion.set_reduced(False)
        ui.session.engine.choice_ms = 0
        self.jumped(ui)
        ui.tick(16)
        self.assertEqual(ui.session.engine.choice_ms, 0)

    def test_the_wait_without_a_fade_is_as_long_as_with_one(self):
        from exp_runtime.desktop import Desktop
        self.assertLessEqual(scene_fade.coverage(6, 'in', Desktop.WARP_CLOCK_MS), 1 - Desktop.WARP_SHOWN + 1e-9)
        self.assertGreater(scene_fade.coverage(6, 'in', Desktop.WARP_CLOCK_MS - 20), 1 - Desktop.WARP_SHOWN)

    def test_a_mini_game_waits_behind_a_jumps_black(self):
        ui = self.ui(word_resources())
        ui.skip_minigames = False
        if ui._host_prompt() is not None:
            ui.host_prompt['resolve'](len(ui.host_prompt['options']) - 1)
        self.assertEqual(ui.session.pending.name, 'word_game')
        action, game = ui.session.pending, ui.session.engine.word_game
        before = game.remaining_ms
        self.jumped(ui)
        ui.tick(16)
        self.assertEqual(game.remaining_ms, before)
        ui.command = Mock()
        for event in (pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(100, 100), button=1),
                      pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(100, 100), button=1)):
            self.assertTrue(ui.handle_event(event))
        with patch.object(ui, '_grid_key') as key, patch.object(ui, '_leash_key') as other:
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT, mod=0, unicode=''))
        key.assert_not_called()
        other.assert_not_called()                                   # (nor a key, nor the leash game's stick)
        with patch.object(ui, '_leash_ready', return_value=True), patch('exp_runtime.desktop.pygame.gamepads') as pads:
            ui._leash_stick()
        pads.assert_not_called()
        ui.command.assert_not_called()
        self.assertIs(ui.session.pending, action)
        self.jumped(ui, ago=scene_fade.in_ms(6) + 50)
        ui.tick(16)
        self.assertLess(game.remaining_ms, before)

    def test_the_arena_waits_behind_a_jumps_black_too(self):
        # audit SCR-7: its names aren't among MINIGAMES, so its entrance played there unseen.
        from exp_runtime.desktop import ARENA_ACTIONS
        for name in ARENA_ACTIONS:
            ui = self.ui(word_resources())
            ui._host_prompt = lambda: None
            ui.session.pending = SimpleNamespace(name=name, details={})
            ui.session.tick, ui.handle_story = Mock(), None
            self.jumped(ui)
            ui.tick(16)
            ui.session.tick.assert_called_once_with(0)
            self.assertTrue(ui._game_covered())
            self.jumped(ui, ago=scene_fade.in_ms(6) + 50)
            ui.tick(16)
            ui.session.tick.assert_called_with(16)

    def test_story_corrections_from_the_main_menu_redraws_a_waiting_storys_portraits(self):
        # audit MNU-3: the library had the new value before the story was told, so it saw no change.
        from exp_runtime.application import Application
        ui = self.ui(Resources(branching_program()))
        app = Application.__new__(Application)
        app.library, app.game, app.state = ui.session.resources.library, ui, SimpleNamespace(story_corrections=True)
        app.apply_story_corrections()
        ui._drop_portraits = Mock()
        app.state.story_corrections = False
        app.apply_story_corrections()
        ui._drop_portraits.assert_called_once_with()
        self.assertIs(app.library.story_corrections, False)
        app.apply_story_corrections()
        ui._drop_portraits.assert_called_once_with()                # (nothing changed: nothing dropped)

    def test_the_mouse_ends_a_held_word(self):
        game = SimpleNamespace(problem=SimpleNamespace(width=3), board=list('ABCDEFGHI'), selection=[])
        for cursor in (None, 9):
            ui = test_gamepad.ControllerScreenTests.desktop(self, 'word_grid', word_grid=game)
            ui.grid_controls, ui.active, ui.grid_drag, ui.grid_cursor = 'hold', True, True, cursor
            pads = SimpleNamespace(holding=lambda button: True, steering=lambda: (1, 0))
            with patch('exp_runtime.desktop.pygame.gamepads', lambda: pads):
                ui._grid_hold(16)
            self.assertFalse(ui.grid_drag)
            ui.session.grid_pointer.assert_called_once_with('up')

    def test_two_prompts_are_never_taken_for_one(self):
        ui = self.ui(Resources(branching_program()))
        serials = [ui._open_prompt(ui.session.pending, 'A', 'B', ('Yes', 'No'), lambda index: None)['session'].serial
                   for _ in range(3)]
        self.assertEqual(len(set(serials)), 3)

    def test_loading_with_nothing_kept_says_so_in_plain_words(self):
        ui = self.ui(Resources(branching_program()))
        ui.session.tick(250)
        before = ui.session
        ui.command(('load',))
        self.assertEqual(ui.message, 'This episode has no saved progress to load.')
        self.assertIs(ui.session, before)
        with self.assertRaisesRegex(SaveError, '^There is no saved game to load.$'):
            Session.load(before.resources, Path(ui.session.save_path))

    def test_the_menus_save_row_clicks_once(self):
        ui = self.ui(Resources(branching_program()))
        ui.session.tick(250)
        ui._menu_sound, ui._ask, ui.menu_open = Mock(), Mock(), True
        ui.command(('save',))
        self.assertEqual(ui._menu_sound.call_count, 1)
        ui.menu_open = True
        ui.command(('load',))
        self.assertEqual(ui._menu_sound.call_count, 2)


class LeftForTheMenuTests(test_save_fixes.InALibrary):
    # (its own tests run in test_save_fixes)
    locals().update({name: None for name in dir(test_save_fixes.InALibrary) if name.startswith('test_')})

    def test_a_story_left_lets_its_pictures_go(self):
        """TEST-18: about 90 MB stood at the main menu until the next story. (Drawn again on Resume: test_message_hd.)"""
        app = self.app(self.forks())
        ui = app.game
        drawers = [renderer for renderer in vars(ui).values()
                   if hasattr(type(getattr(type(renderer), 'canvas', None)), '__set_name__')]
        self.assertGreater(len(drawers), 5)
        for renderer in drawers:
            vars(renderer)['canvas'] = pygame.Surface((4, 4))
        ui.images[1] = pygame.Surface((4, 4))
        ui._dsi_screens, ui._pause_card, ui._background_layer_cache = {}, object(), (1, 2)
        ui._frame_backdrop_cache = (1, {2: 3})
        for arena in (ui.nr_arena_renderer, ui.x360_arena_renderer):
            arena._frame_scaled = arena._layer_scaled = object()
        ui.pause_hd.shown = ui.pause_hd.drawn = object()
        with patch('exp_runtime.episode_thumbnails.release_episode_caches') as caches:
            app.return_to_menu()
        self.assertIs(app.game, ui)                                             # (kept for Resume)
        caches.assert_called()
        self.assertEqual((dict(ui.images), ui._pause_card, ui._background_layer_cache, ui._frame_backdrop_cache),
                         ({}, None, None, (None, {})))
        self.assertNotIn('_dsi_screens', vars(ui))
        self.assertEqual([type(r).__name__ for r in drawers if 'canvas' in vars(r)], [])
        for arena in (ui.nr_arena_renderer, ui.x360_arena_renderer):
            self.assertEqual((arena._frame_scaled, arena._layer_scaled), (None, None))
        self.assertEqual((ui.pause_hd.shown, ui.pause_hd.drawn), (None, None))
        app.library = None                                                      # (closed by the test)
        app.close()


class LibraryTests(unittest.TestCase):
    def test_a_story_named_elsewhere_gets_a_name_windows_takes(self):
        self.assertEqual(export_name('My Story.exp'), 'My Story.exp')
        self.assertEqual(export_name('45_Snow.Day.EXP'), '45_Snow.Day.EXP')
        self.assertEqual(export_name('Who? Me: Part 1.exp'), 'Who Me - Part 1.exp')
        self.assertEqual(export_name('..\\..\\evil.exp'), 'evil.exp')
        self.assertEqual(export_name('dots....exp'), 'dots.exp')
        self.assertEqual(export_name('???.exp'), 'Game.exp')
        self.assertEqual(export_name('no suffix'), 'no suffix.exp')

    def exporter(self, folder, records):
        from exp_runtime.application import Application
        app = SimpleNamespace(progress_text='', export_folder=lambda library: folder, folder_text=str)
        library = SimpleNamespace(episodes=records, episode_bytes=lambda record: record['id'].encode())
        return lambda: Application.export_episodes(app, library, {r['id'] for r in records})

    def test_one_episode_that_cannot_be_written_does_not_stop_the_rest(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            records = [dict(id=c, titles=[f'Story {c}'], name=f'{c}.exp') for c in 'abc']
            native = Path.write_bytes

            def write(path, data):
                if path.name == 'b.exp':
                    raise OSError(22, 'Invalid argument')
                return native(path, data)
            with patch.object(Path, 'write_bytes', write), self.assertLogs(level='WARNING'):
                title, message = self.exporter(folder, records)()
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['a.exp', 'c.exp'])
            self.assertIn('2 episodes were copied', message)
            self.assertIn("1 couldn't be written: Story b.", message)
            with patch.object(Path, 'write_bytes', side_effect=OSError(28, 'No space left')), self.assertRaises(OSError):
                self.exporter(folder, records)()                    # (a full drive still ends it)

    def test_a_time_from_a_clock_set_ahead_is_now(self):
        from exp_runtime.menu import read_played
        from exp_runtime.settings import AppSettings
        now = time.time()
        self.assertLessEqual(read_played(dict(played=dict(a=now + 9e6, b=5)))['a'], time.time())
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'settings.json'
            path.write_text('{"version": 1, "played": {"shs/nr": %f, "shs/hss": 5}}' % (now + 9e6), encoding='utf-8')
            played = AppSettings(path).played
            self.assertLessEqual(played['shs/nr'], time.time())
            self.assertEqual(played['shs/hss'], 5)

    def test_endless_never_looks_for_a_board_that_cannot_be(self):
        def problem(*words):
            return GridProblem(3, 3, '', '', list(words), 'abc', True, False, EVERY_WORD, 1001)
        problem('cab', 'bad').validate()
        for words in (('cab', 'cab'), ('noon', 'cab')):
            with self.subTest(words), self.assertRaises(ValueError):
                problem(*words).validate()

    def test_apple_devices_try_the_copy_where_the_figure_is_short(self):
        import exp_runtime.content as content
        with tempfile.TemporaryDirectory() as temporary:
            source, stage = Path(temporary) / 'a.exp', Path(temporary) / 'stage'
            source.write_bytes(b'x' * 100)
            stage.mkdir()
            item = content._LargeInput(source, 100)
            with patch.object(content.shutil, 'disk_usage', return_value=SimpleNamespace(free=10)):
                with patch.object(content.sys, 'platform', 'linux'), self.assertRaisesRegex(content.ContentError, 'free'):
                    item.stage(stage)
                for name in ('ios', 'darwin'):
                    with patch.object(content.sys, 'platform', name):
                        self.assertEqual(item.stage(stage)[0].read_bytes(), b'x' * 100)


class WordingTests(unittest.TestCase):
    def test_messages_name_the_input_in_use(self):
        from exp_runtime import addon_help, desktop_report, hss_bubbles
        for text in (desktop_report.LEFT_OUT, desktop_report.LEAVE_OUT, hss_bubbles.TEXT['slides'][2]):
            told = [addon_help.fill(text, kind) for kind in addon_help.INPUTS]
            self.assertEqual(len(set(told)), 3, told)
            self.assertFalse(any('{' in line for line in told))
        self.assertEqual(addon_help.fill(hss_bubbles.TEXT['slides'][2], 'touch'),
                         'Hold your finger down on a bubble to select it...')
        self.assertEqual(addon_help.fill('{Tapping|Clicking|Pressing} Too Fast', 'touch'), 'Tapping Too Fast')


if __name__ == '__main__':
    unittest.main()
