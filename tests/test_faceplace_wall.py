"""The faceplace wall's input (scrolling, tapping a link) and the alert's sound, on a desktop with authored content."""
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from exp_runtime.desktop_hd_menu import HdMenuWindows
from exp_runtime.dtview_faceplace import FaceplaceMessage, FaceplaceToast
from exp_runtime.menu_engine import BACK, ENGINE, MenuEngineData, MenuStack
from exp_runtime.runtime import Session
from test_hd_menus import NO, FakeLibrary, engine_data
from test_tree_warp import dialogue_story


def _build_wall_ui(testcase):
    """A `Desktop` on authored test content with the wall open and a known link target -- shared by
    `WallInputTests` (no HD resources: a tap opens directly) and `WallConfirmTests` (HD's "Exit Game?"
    confirmation wired in by hand)."""
    os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
    import pygame
    testcase.pygame = pygame
    testcase.addCleanup(pygame.quit)
    testcase.temporary = tempfile.TemporaryDirectory()
    testcase.addCleanup(testcase.temporary.cleanup)
    from exp_runtime.desktop import Desktop
    session = Session(dialogue_story(testcase.temporary.name))
    session.advance()
    testcase.ui = Desktop(session, audio=False)
    testcase.ui.panels_room = lambda: True      # beside the game (render() can't place the frame without app art)
    testcase.ui.session.engine.dt_view.enabled = testcase.ui.session.engine.faceplace.enabled = True   # (as Football Star's 101 / 114)
    testcase.ui.tick(1000)
    panels = testcase.ui.side_panels
    # Where the drawn wall would be, and the link it would leave (the art comes from the imported app).
    panels.wall_rect, panels.wall_scale, panels.wall_scroll = pygame.Rect(1000, 0, 448, 1536), 2.0, 100.0
    panels.wall_targets = [(pygame.Rect(1100, 400, 300, 40), 'http://example.invalid/pogo')]


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class WallInputTests(unittest.TestCase):
    def setUp(self):
        _build_wall_ui(self)

    def event(self, kind, **fields):
        return self.pygame.event.Event(kind, **fields)

    def test_the_wheel_over_the_wall_scrolls_it_and_only_there(self):
        panels, pygame = self.ui.side_panels, self.pygame
        with patch.object(pygame.mouse, 'get_pos', return_value=(1200, 300)):
            self.assertTrue(self.ui.handle_event(self.event(pygame.MOUSEWHEEL, x=0, y=-1)))
        self.assertEqual(panels.wall_scroll, 120.0)                     # 40 pixels a notch, 2 pixels a point: 20 points
        with patch.object(pygame.mouse, 'get_pos', return_value=(300, 300)):
            self.ui.handle_event(self.event(pygame.MOUSEWHEEL, x=0, y=-1))
        self.assertEqual(panels.wall_scroll, 120.0)

    def test_dragging_scrolls_and_a_tap_on_a_link_opens_it(self):
        panels, pygame = self.ui.side_panels, self.pygame
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
            self.ui.handle_event(self.event(pygame.MOUSEMOTION, pos=(1200, 480), rel=(0, 60), buttons=(1, 0, 0)))
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONUP, pos=(1200, 480), button=1))
            self.assertEqual(panels.wall_scroll, 70.0)                  # 60 pixels at 2 pixels a point, dragged down
            opened.assert_not_called()                                  # a touch that moved is not a tap
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
            opened.assert_called_once_with('http://example.invalid/pogo')
            opened.reset_mock()
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONDOWN, pos=(1200, 900), button=1))
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONUP, pos=(1200, 900), button=1))
            opened.assert_not_called()                                  # a tap beside the link

    def test_a_link_that_cannot_be_opened_is_logged_not_fatal(self):
        pygame = self.pygame
        with patch('exp_runtime.desktop.webbrowser.open', return_value=False), self.assertLogs(level='WARNING') as logged:
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
            self.ui.handle_event(self.event(pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
        self.assertIn('failed to open URL', logged.output[0])


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class WallConfirmTests(unittest.TestCase):
    """With an HD bundle's resource 17 available, a wall link tap goes through the app's own "Exit Game?"
    confirmation first (`Desktop._wall_perform`/`_notice_pointer`), the same window number
    (`LEAVE_MENU = 17` in `application_hd.py`) the main menu's own EULA/Privacy/Terms rows already use --
    synthesized here with `test_hd_menus.py`'s own `engine_data()` helper rather than a real HD ipa import,
    since only the dispatch logic is under test, not `HdMenuWindows`/`MenuEngineData` themselves (covered in
    `test_hd_menus.py`)."""

    def setUp(self):
        _build_wall_ui(self)
        # bg_viewport is normally set by render(); this fixture's minimal content can't actually render a
        # dialogue frame (no imported APK fonts/layout), and render() failing would set self.error, disabling
        # all input -- so it's set directly here instead, purely for _pause_point's coordinate math below.
        self.ui.bg_viewport = self.pygame.Rect(0, 0, 768, 1024)
        # Menu 17 mirrors the real "Exit Game?" alert's shape: title 93, message 94, two items (No, Yes).
        menus = [(1, NO, 2, ())] * 17 + [(93, 94, 2, (0, 1))]
        actions = [(25, (0xff, 0xff), [(BACK, 0xffff)]), (24, (0xff, 0xff), [(ENGINE, 18)])]
        data = MenuEngineData(engine_data(menus, actions))
        self.ui.notice_data = data
        self.ui.notice_windows = HdMenuWindows(FakeLibrary(), data, None)
        self.ui.notice_stack = MenuStack(data, self.ui._wall_perform)
        # Known frame-point rects for the two buttons, as if draw() had just populated them.
        self.no_rect, self.yes_rect = self.pygame.Rect(100, 900, 200, 60), self.pygame.Rect(450, 900, 200, 60)
        self.ui.notice_windows.hits = [(self.no_rect, ('item', 0)), (self.yes_rect, ('item', 1))]

    def event(self, kind, **fields):
        return self.pygame.event.Event(kind, **fields)

    def _frame_pos(self, point):
        """A window pixel position that maps back to `point` (frame points) through `Desktop._pause_point`."""
        frame = self.ui.bg_viewport
        return (point[0] * frame.width / 768 + frame.x, point[1] * frame.height / 1024 + frame.y)

    def _tap(self, rect):
        pos = self._frame_pos(rect.center)
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=pos, button=1))

    def test_a_wall_link_tap_opens_the_confirmation_before_the_browser(self):
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
            self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
            opened.assert_not_called()
        self.assertEqual(self.ui.notice_stack.stack, [self.ui.exit_menu])
        self.assertEqual(self.ui.wall_link, 'http://example.invalid/pogo')

    def test_a_wall_link_that_is_no_web_page_opens_nothing(self):
        # (security, audit CRE-6: a story from someone else could have a tap run a program on a Windows PC)
        self.ui.connection_menu = self.ui.exit_menu         # (this fixture's data has no Connection Error window)
        for link in ('C:\\Windows\\System32\\calc.exe', '\\\\server\\share\\x.exe', 'file:///C:/x.exe', 'ms-settings:', 'x.bat',
                     'https:///C:/x.exe', 'http://a\nfile:///C:/x.exe', ''):
            for direct in (False, True):
                with self.subTest(link=link, direct=direct), \
                        patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened, \
                        patch.object(self.ui, 'notice_stack', None if direct else self.ui.notice_stack):
                    self.ui._wall_link(link)
                    if not direct:
                        self.assertEqual((self.ui.notice_stack.stack, self.ui.wall_link), ([self.ui.connection_menu], ''))
                        self.ui._wall_perform(self.ui.exit_action)          # (Yes, had it been "Exit Game?")
                        self.ui.notice_stack.clear()
                    else:
                        self.assertEqual(self.ui.message, 'Connection Error')
                    with self.assertLogs(level='WARNING'):
                        self.ui._open_link(link)                            # (nor by any other way to the opener)
                    opened.assert_not_called()

    def test_a_store_link_on_the_wall_opens_its_web_page(self):
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui._wall_link('itms://itunes.apple.com/us/app/id42')
            self.ui._wall_perform(self.ui.exit_action)
        opened.assert_called_once_with('https://apps.apple.com/us/app/id42')

    def test_a_phone_with_nothing_to_open_a_link_only_logs_it(self):
        self.ui.url_opener = lambda url: False
        with self.assertLogs(level='WARNING') as log:
            self.ui._open_link('https://example.invalid/')
        self.assertIn('failed to open URL', log.output[0])

    def test_switching_away_behind_an_open_window_still_pauses_the_music(self):
        """Audit PLAT-05: the window took the focus events too, and the story's music played on."""
        self.ui.notice_stack.queue(self.ui.exit_menu)
        with patch.object(self.ui, '_sync_music') as music:
            self.ui.handle_event(self.event(self.pygame.WINDOWFOCUSLOST))
            self.assertFalse(self.ui.active)
            self.ui.handle_event(self.event(self.pygame.WINDOWFOCUSGAINED))
        self.assertTrue(self.ui.active)
        self.assertEqual(music.call_count, 2)
        self.assertEqual(self.ui.notice_stack.stack, [self.ui.exit_menu])

    def test_over_the_screen_the_window_takes_the_taps_ahead_of_the_panels(self):
        # (v1.1.1 check, 2026-11-22: with the panels over the screen, as on a phone, the window they raised was drawn
        # under them and could not be tapped until they closed.)
        self.ui.notice_stack.queue(self.ui.exit_menu)
        self.assertEqual(self.ui.notice_stack.stack, [self.ui.exit_menu])
        self.ui.panels_overlay, self.ui.overlay_progress = True, 1.0
        self._tap(self.no_rect)
        self.assertEqual(self.ui.notice_stack.stack, [])
        self.assertTrue(self.ui.panels_overlay)                         # (the panels stay; the story waits on them)

    def test_a_touch_that_stops_the_gliding_wall_is_not_a_link_tap(self):
        fling = self.ui.wall_fling
        fling.velocity, fling.left, fling.time = (1.0,), (self.ui.side_panels.wall_scroll,), 0
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
        self.assertFalse(fling.moving)
        self.assertEqual(self.ui.notice_stack.stack, [])

    def test_a_help_page_link_in_the_pause_menu_asks_first(self):
        # An About page's link, tapped in a story's pause menu, goes through the same "Exit Game?" prompt.
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui.command(('pause_link', 'https://example.invalid/about'))
            opened.assert_not_called()
        self.assertEqual(self.ui.notice_stack.stack, [self.ui.exit_menu])
        self.assertEqual(self.ui.wall_link, 'https://example.invalid/about')

    def test_yes_opens_the_link_and_closes_the_dialog(self):
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self._tap(self.yes_rect)
            opened.assert_called_once_with('http://example.invalid/pogo')
        self.assertEqual(self.ui.notice_stack.stack, [])

    def _choice_link(self, finished):
        """`_answer` on a choice whose answer opens a link (`_link_probe` stands in for the episode's script)."""
        answered = []
        self.probe = patch.object(self.ui, '_link_probe', return_value=('https://example.invalid/book', finished))
        self.probe.start()
        self.addCleanup(self.probe.stop)
        patcher = patch.object(self.ui.session, 'answer', side_effect=lambda *value: answered.append(value))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ui._answer(0)
        self.assertEqual(self.ui.notice_stack.stack, [self.ui.exit_menu])
        self.assertEqual(self.ui.wall_link, 'https://example.invalid/book')
        self.ui.tick(1000)
        self.assertEqual(answered, [])                      # the choice waits behind the prompt
        return answered

    def test_a_choice_link_asks_first_then_the_story_goes_on(self):
        # The novels' "Yes, please!": service 100 opens the book's page, then the script goes on to the survey.
        answered = self._choice_link(finished=False)
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self._tap(self.yes_rect)
            opened.assert_called_once_with('https://example.invalid/book')
        self.probe.stop()
        self.ui.tick(16)
        self.assertEqual(answered, [(0,)])
        self.ui.tick(16)
        self.assertEqual(answered, [(0,)])

    def test_no_to_a_choice_link_still_goes_on(self):
        answered = self._choice_link(finished=False)
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self._tap(self.no_rect)
            opened.assert_not_called()
        self.ui.tick(16)
        self.assertEqual(answered, [(0,)])

    def test_a_choice_link_that_ends_the_script_stays_on_the_choice(self):
        # The High School Story ad's "Go to the High School Story app!" ends its script: the choice stays up.
        answered = self._choice_link(finished=True)
        self._tap(self.no_rect)
        self.ui.tick(16)
        self.assertEqual(answered, [])

    def test_a_link_only_another_app_opens_shows_connection_error_and_keeps_the_choice(self):
        # CoD's Halloween special: "Unlock my Maskmaker ghost" calls service 100 with ghostharvest://crosspromotion.
        answered = []
        self.ui.connection_menu = self.ui.exit_menu         # (this fixture's data has no Connection Error window)
        with patch.object(self.ui, '_link_probe', return_value=('ghostharvest://crosspromotion', False)),                 patch.object(self.ui.session, 'answer', side_effect=lambda *value: answered.append(value)),                 patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui._answer(1)
            self.assertEqual((self.ui.notice_stack.stack, self.ui.wall_link), ([self.ui.connection_menu], ''))
            self.ui.tick(1000)
            self.ui.handle_event(self.event(self.pygame.KEYDOWN, key=self.pygame.K_ESCAPE))
            self.ui.tick(16)
            opened.assert_not_called()
        self.assertEqual(answered, [])

    def test_the_choice_stays_faded_out_behind_the_prompt_and_comes_back_as_a_new_menu(self):
        self.ui.connection_menu = self.ui.exit_menu         # (this fixture's data has no Connection Error window)
        pending = self.ui.session.pending
        with patch.object(self.ui, '_link_probe', return_value=('ghostharvest://crosspromotion', True)),                 patch.object(self.ui, '_hd_choice_drawn', return_value=True):
            self.ui._answer(1)
        self.assertEqual((self.ui.choice_held['action'], self.ui.choice_held['index']), (pending, 1))
        self.assertTrue(self.ui._choice_busy(pending))
        self.ui.tick(1000)                                  # the prompt is up: the choice stays faded out
        self.assertIsNotNone(self.ui.choice_held)
        self.ui.session.engine.choice_ms = 5000
        self.ui.handle_event(self.event(self.pygame.KEYDOWN, key=self.pygame.K_ESCAPE))
        self.ui.tick(16)
        self.assertIsNone(self.ui.choice_held)              # OK: it fades in again as a new menu
        self.assertLessEqual(self.ui.session.engine.choice_ms, 16)
        self.assertLessEqual(self.ui.choice_renderer.age_ms, 16)

    def test_no_closes_without_opening(self):
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self._tap(self.no_rect)
            opened.assert_not_called()
        self.assertEqual(self.ui.notice_stack.stack, [])

    def test_escape_closes_without_opening(self):
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
        self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui.handle_event(self.event(self.pygame.KEYDOWN, key=self.pygame.K_ESCAPE))
            opened.assert_not_called()
        self.assertEqual(self.ui.notice_stack.stack, [])


class CodWallConfirmTests(WallConfirmTests):
    """The same flow on Cause of Death's own menu engine: its "Exit Game?" is menu 16, whose Yes runs engine action
    24 (`doMenuEngineAction` case 0x18 -> `exitAndShowURL`)."""

    def setUp(self):
        super().setUp()
        menus = [(1, NO, 2, ())] * 16 + [(93, 94, 2, (0, 1))]
        actions = [(25, (0xff, 0xff), [(BACK, 0xffff)]), (24, (0xff, 0xff), [(ENGINE, 24)])]
        data = MenuEngineData(engine_data(menus, actions))
        self.ui.notice_data = data
        self.ui.notice_stack = MenuStack(data, self.ui._wall_perform)
        self.ui.exit_menu, self.ui.exit_action = 16, 24

    def test_without_hd_resources_a_tap_opens_directly_as_before(self):
        self.ui.notice_data = self.ui.notice_windows = self.ui.notice_stack = None
        with patch('exp_runtime.desktop.webbrowser.open', return_value=True) as opened:
            self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONDOWN, pos=(1200, 420), button=1))
            self.ui.handle_event(self.event(self.pygame.MOUSEBUTTONUP, pos=(1200, 420), button=1))
            opened.assert_called_once_with('http://example.invalid/pogo')


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class AlertSoundTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.pygame = pygame
        self.addCleanup(pygame.quit)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        from exp_runtime.desktop import Desktop
        session = Session(dialogue_story(self.temporary.name))
        session.advance()
        session.resources.read_asset = Mock(return_value=b'authored sound bytes')
        self.ui = Desktop(session, audio=False)
        self.ui.audio = True

    def alert(self):
        toast = FaceplaceToast(FaceplaceMessage('message', text='hello', from_id=-1, expression=0))
        self.ui.session.engine.faceplace_toast = toast
        return toast

    def test_the_alert_plays_sound_0x1f52_once_when_it_has_slid_on(self):
        toast = self.alert()
        with patch.object(self.pygame.mixer, 'Sound') as sound:
            sound.return_value.get_length.return_value = 1
            self.ui._sync_audio()
            sound.assert_not_called()                                   # still sliding
            toast.tick(200)
            self.ui._sync_audio()
            self.ui._sync_audio()
            self.ui.session.resources.read_asset.assert_called_with(0x1f52)
            self.assertEqual(sound.return_value.play.call_count, 1)
            self.alert().tick(200)                                      # the next alert sounds again
            self.ui._sync_audio()
            self.assertEqual(sound.return_value.play.call_count, 2)

    def test_there_is_no_alert_sound_with_the_panels_open(self):
        toast = self.alert()
        toast.tick(200)
        self.ui.panels_open = True
        with patch.object(self.pygame.mixer, 'Sound') as sound:
            self.ui._sync_audio()
            sound.assert_not_called()


if __name__ == '__main__':
    unittest.main()
