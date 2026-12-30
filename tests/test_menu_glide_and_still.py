"""Owner, 2026-11-30 (the g54 round): the pause and Options menus' scrolling pages glide on after a flick, as the other
lists do; and the main menu stops rebuilding its still backdrop and its button pieces every frame."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
import unittest
from unittest.mock import patch

from exp_runtime import graphics as pygame
from exp_runtime import momentum
from exp_runtime.desktop_pause_hd import PauseState, drag_scroll, glide_scroll, scroll_press, scroll_release
from test_hd_menus import FakeLibrary


class MenuPageGlide(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.object(momentum, 'ENABLED', True), patch.object(momentum, 'EVENT_TIME', 0)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.state = PauseState()
        self.state.max_scroll = 2000.

    def flick(self):
        drag = scroll_press(self.state, 500)
        for ms, y in ((0, 480), (20, 460), (40, 440)):
            momentum.EVENT_TIME = ms
            drag = drag_scroll(self.state, drag, y)
        scroll_release(self.state, drag)
        return drag

    def test_a_flicked_page_glides_on_and_stops_at_its_end(self):
        self.flick()
        self.assertEqual(self.state.scroll, 60)
        momentum.EVENT_TIME = 140
        glide_scroll(self.state)
        self.assertGreater(self.state.scroll, 100)
        self.state.max_scroll = self.state.scroll + 5           # (its end just ahead)
        momentum.EVENT_TIME = 300
        glide_scroll(self.state)
        self.assertEqual(self.state.scroll, self.state.max_scroll)

    def test_a_press_catches_the_glide_and_taps_nothing(self):
        self.flick()
        momentum.EVENT_TIME = 100
        glide_scroll(self.state)
        drag = scroll_press(self.state, 300, ('pause_open', 'help'))
        self.assertTrue(drag[3])                                 # (moved: lifting taps nothing)
        stopped = self.state.scroll
        momentum.EVENT_TIME = 400
        glide_scroll(self.state)
        self.assertEqual(self.state.scroll, stopped)

    def test_a_tap_neither_scrolls_nor_glides(self):
        drag = scroll_press(self.state, 500, ('pause_open', 'help'))
        drag = drag_scroll(self.state, drag, 502)
        scroll_release(self.state, drag)
        self.assertFalse(drag[3])
        self.assertEqual(self.state.scroll, 0)
        self.assertFalse(self.state.fling.moving)


class MainMenuStill(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        from exp_runtime.desktop_main_hd import HdMainMenu
        self.menu = HdMainMenu(FakeLibrary())

    def test_a_piece_is_scaled_once(self):
        image = pygame.Surface((10, 10))
        first = self.menu.scaled_piece(image, (20, 20))
        self.assertIs(self.menu.scaled_piece(image, (20, 20)), first)
        self.assertIsNot(self.menu.scaled_piece(image, (30, 30)), first)

    def test_the_backdrop_is_still_once_the_opening_is_over(self):
        self.menu.start(intro=False)
        self.assertTrue(self.menu.backdrop_still())
        self.menu.start(intro=True)
        self.assertFalse(self.menu.backdrop_still())
        self.menu.tick(30)
        self.assertTrue(self.menu.backdrop_still())


if __name__ == '__main__':
    unittest.main()
