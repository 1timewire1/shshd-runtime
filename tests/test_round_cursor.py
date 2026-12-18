"""The controller's cursor on a hidden-object round (ROADMAP 3.74 stage 3, reference/CONTROLLER_PLAN.md G2): it moves
with the D-pad or the stick, taps with confirm, pans at the edge and with LB / RB, zooms with the triggers; Y is the
Hint, X takes it to the next power-up, B closes a close-up."""
import os
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame

from exp_runtime import claire_rounds as cr
from exp_runtime import graphics
from exp_runtime.randomness import Random48
from test_claire_round_renderer import an_addon


class Pads:
    connected = True

    def __init__(self):
        self.down, self.triggers, self.direction = set(), set(), (0, 0)

    def steering(self):
        return self.direction


class RoundCursorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def setUp(self):
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_claire_round import ClaireRoundRenderer
        archives, names = an_addon()
        library = SimpleNamespace(addon_resource=lambda addon, resource: archives[addon].get(resource))
        self.renderer = ClaireRoundRenderer(SimpleNamespace(library=library))
        self.game = cr.ClaireRound.opened('Office', names, [], Random48(1))
        self.renderer.draw_game(self.game)
        self.used, self.taps = [], []
        ui = self.ui = Desktop.__new__(Desktop)
        ui.classic_round_renderer, ui.shadows_round_renderer = self.renderer, object()
        ui.session = SimpleNamespace(pending=SimpleNamespace(name='claire_round'),
                                     engine=SimpleNamespace(claire_round=self.game),
                                     claire_tap=self.taps.append, claire_use=self.used.append)
        ui.menu_open, ui.error, ui.host_prompt = False, None, None
        ui._attempt = lambda operation: operation()
        self.pads = Pads()
        previous = graphics.install_gamepads(self.pads)
        self.addCleanup(graphics.install_gamepads, previous)

    def press(self, key):
        from exp_runtime.gamepad import key_event
        return self.ui._claire_key(key_event(key, 'pad'))

    def test_the_cursor_starts_in_the_middle_and_follows_the_d_pad(self):
        width, height = self.renderer.canvas.get_size()
        self.pads.direction = (1, 0)
        self.ui._round_cursor_frame(500)
        x, y = self.ui.round_cursor
        self.assertTrue(self.ui.round_cursor_shown)
        self.assertEqual(y, height / 2)
        self.assertGreater(x, width / 2 + width * .1)
        self.pads.direction = (0, 0)
        self.ui._round_cursor_frame(500)
        self.assertEqual(self.ui.round_cursor, (x, y))

    def test_confirm_taps_what_is_under_the_cursor(self):
        r = self.renderer
        r.view.centre_on(310, 310)
        r.draw_game(self.game)
        self.ui.round_cursor = r.view.to_canvas(310, 310)                  # object 2's sprite
        self.assertTrue(self.press(pygame.K_RETURN))
        self.assertEqual(self.taps, [[2]])

    def test_y_is_the_hint_and_x_steps_through_the_power_ups(self):
        self.assertTrue(self.press(pygame.K_i))
        self.assertEqual(self.used, ['hint'])
        segments = list(self.renderer.segment_rects().values())
        self.press(pygame.K_BACKSPACE)
        self.assertEqual(self.ui.round_cursor, tuple(map(float, segments[0].center)))
        self.press(pygame.K_BACKSPACE)
        self.assertEqual(self.ui.round_cursor, tuple(map(float, segments[1].center)))
        self.press(pygame.K_RETURN)                                         # confirm uses the one it is on
        self.assertEqual(self.used[-1], list(self.renderer.segment_rects())[1])

    def test_the_edge_pans_and_the_triggers_zoom(self):
        view = self.renderer.view
        before = view.cx
        self.pads.direction = (1, 0)
        for _ in range(60):
            self.ui._round_cursor_frame(50)
        self.assertEqual(self.ui.round_cursor[0], self.renderer.canvas.get_width() - 1)
        self.assertGreater(view.cx, before)                                 # (more of the right shows)
        self.pads.direction = (0, 0)
        self.pads.triggers = {(0, 'rt')}
        for _ in range(20):
            self.ui._round_cursor_frame(5)                                  # (short frames add up)
        self.assertAlmostEqual(view.zoom, 1.1, places=2)

    def test_the_shoulders_pan_while_held_and_a_mouse_hides_the_cursor(self):
        self.pads.down = {(0, 'rb')}
        self.ui._round_cursor_frame(16)
        self.assertEqual(self.renderer.held, 1)
        self.pads.down = set()
        self.ui._round_cursor_frame(16)
        self.assertEqual(self.renderer.held, 0)
        self.ui.bg_viewport = pygame.Rect(0, 0, *self.renderer.canvas.get_size())
        self.ui._claire_pointer(pygame.event.Event(pygame.MOUSEMOTION, pos=(5, 5), buttons=(0, 0, 0)))
        self.assertFalse(self.ui.round_cursor_shown)


if __name__ == '__main__':
    unittest.main()
