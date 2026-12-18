"""High School Story's bubble game with a controller (ROADMAP 3.74 stage 4, reference/CONTROLLER_PLAN.md G3): its asks
take the D-pad and confirm, its slides and goals confirm, and in play a cursor grabs, carries and throws bubbles."""
import os
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame

from exp_runtime import graphics


class Pads:
    connected = True

    def __init__(self):
        self.down, self.triggers, self.direction = set(), set(), (0, 0)

    def steering(self):
        return self.direction

    def holding(self, button):
        return any(held == button for _, held in self.down)


class Renderer:
    def __init__(self):
        self.buttons = []
        self.canvas = pygame.Surface((768, 1024))

    @staticmethod
    def canvas_size():
        return 768, 1024

    @staticmethod
    def to_points(game, x, y):
        return x - 384, 512 - y


class BubblesControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def setUp(self):
        from exp_runtime.desktop import Desktop
        self.moves = []
        self.game = SimpleNamespace(phase='ask', bubble_at=lambda x, y: 7 if abs(x) < 40 and abs(y) < 40 else None)
        ui = self.ui = Desktop.__new__(Desktop)
        ui.hss_bubbles_renderer = self.renderer = Renderer()
        ui.session = SimpleNamespace(pending=SimpleNamespace(name='hss_bubbles'),
                                     engine=SimpleNamespace(hss_bubbles=self.game),
                                     hss_bubbles_move=lambda *move: self.moves.append(move) or True)
        ui.menu_open, ui.error, ui.host_prompt = False, None, None
        ui._attempt = lambda operation: operation()
        self.pads = Pads()
        previous = graphics.install_gamepads(self.pads)
        self.addCleanup(graphics.install_gamepads, previous)

    def press(self, key):
        from exp_runtime.gamepad import key_event
        return self.ui._bubbles_key(key_event(key, 'pad'))

    def test_an_ask_takes_the_d_pad_and_confirm(self):
        self.renderer.buttons = [(pygame.Rect(100, 600, 260, 64), True), (pygame.Rect(400, 600, 260, 64), False)]
        self.assertTrue(self.press(pygame.K_RETURN))            # (nothing highlighted: the first shows)
        self.assertEqual((self.ui.bubble_focus, self.moves), (0, []))
        self.assertTrue(self.press(pygame.K_RIGHT))
        self.assertEqual(self.ui.bubble_focus, 1)
        self.press(pygame.K_RETURN)
        self.assertEqual(self.moves, [('answer', False)])

    def test_slides_and_goals_go_on_with_confirm(self):
        for phase in ('slide', 'goals'):
            self.game.phase = phase
            self.assertTrue(self.press(pygame.K_RETURN))
        self.assertEqual(self.moves, [('tap',), ('tap',)])

    def test_confirm_held_grabs_carries_and_throws(self):
        self.game.phase = 'play'
        clock = iter(range(1000, 2000, 16))                     # (the whole throw on one clock: the grab's time too)
        with mock.patch.object(pygame.time, 'get_ticks', lambda: next(clock)):
            self.press(pygame.K_RETURN)                         # (the cursor starts in the middle, on the bubble)
            self.assertEqual(self.moves, [('grab', 7)])
            self.pads.down = {(0, self.ui_confirm())}
            self.pads.direction = (1, 0)
            for _ in range(6):
                self.ui._bubbles_frame(16)
            drags = [m for m in self.moves if m[0] == 'drag']
            self.assertEqual(len(drags), 6)
            self.assertGreater(sum(m[2] for m in drags), 0)    # (to the right, in points)
            self.pads.down = set()
            self.ui._bubbles_frame(16)
        kind, bubble, vx, vy = self.moves[-1]
        self.assertEqual((kind, bubble, vy), ('release', 7, 0))
        self.assertGreater(vx, 0)
        self.assertIsNone(self.ui.bubble_hold)

    def test_confirm_off_a_bubble_grabs_nothing(self):
        self.game.phase = 'play'
        self.ui.bubble_cursor = (50, 50)
        self.press(pygame.K_RETURN)
        self.assertEqual(self.moves, [])

    def ui_confirm(self):
        return 'confirm'


if __name__ == '__main__':
    unittest.main()
