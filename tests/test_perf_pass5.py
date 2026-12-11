"""Performance pass 5 (2026-12-10, g54 profiling of the word grid, the word game and '11's Memory for Word Grid): the
haze turns at most every HAZE_QUICK_MS and stands still under Limited Animations; the HD choice's overlay (its timer,
running man and score rise) is cleared and composited only where it was drawn; a clear story canvas isn't cleared again."""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame

from exp_runtime import desktop_word_hd
from exp_runtime.desktop_word_hd import HdWordRenderer, HAZE_QUICK_MS


def setUpModule():
    pygame.display.init()
    pygame.display.set_mode((1, 1))


def tearDownModule():
    pygame.display.quit()


class HazeTurnTest(unittest.TestCase):
    def test_the_haze_turns_every_haze_quick_ms_and_once_when_it_stands_still(self):
        renderer = HdWordRenderer.__new__(HdWordRenderer)
        turns = []

        def turned(game, size=None):
            turns.append(game.visual_ms)
            return pygame.Surface((192, 427), pygame.SRCALPHA)
        renderer.turned_haze = turned
        game = SimpleNamespace(visual_ms=0)
        with mock.patch.object(desktop_word_hd, 'QUICK_DRAWING', True):
            for ms in range(0, 200, 10):               # a frame every 10 ms
                game.visual_ms = ms
                renderer.tall_haze(game, (384, 854))
            self.assertEqual(turns, list(range(0, 200, HAZE_QUICK_MS)))
            turns.clear()
            with mock.patch.object(desktop_word_hd, 'deco_ms', lambda game: 0):      # (Limited Animations)
                for ms in range(1000, 2000, 50):
                    game.visual_ms = ms
                    renderer.tall_haze(game, (384, 854))
            self.assertEqual(turns, [1000])


class TallHazeCoverTest(unittest.TestCase):
    def test_a_tall_canvas_never_shows_the_turning_hazes_corners(self):
        # (owner, 2026-12-10, the g54's 768 x 1707) The haze is 1456 points square: a canvas whose diagonal is longer
        # takes a smaller middle of it, so at any turn its corners stay off the screen; HD's frame is as it was.
        renderer = HdWordRenderer.__new__(HdWordRenderer)
        solid = pygame.Surface((364, 364), pygame.SRCALPHA)
        solid.fill((200, 200, 200, 255))
        renderer.haze = lambda: solid
        for size in ((768, 1024), (768, 1365), (768, 1707)):
            for degrees in range(0, 91, 5):
                game = SimpleNamespace(visual_ms=0)
                with mock.patch.object(desktop_word_hd, 'deco_ms', lambda game, d=degrees: d * 1000 / 20):
                    part = renderer.turned_haze(game, size)
                    whole = pygame.transform.smoothscale(part, size)
                for corner in ((0, 0), (size[0] - 1, 0), (0, size[1] - 1), (size[0] - 1, size[1] - 1)):
                    self.assertEqual(whole.get_at(corner).a, 255, (size, degrees, corner))
        game = SimpleNamespace(visual_ms=0)
        self.assertEqual(renderer.turned_haze(game, (768, 1024)).get_size(), (192, 256))


class OverlayAreaTest(unittest.TestCase):
    def test_the_overlay_is_cleared_and_shown_only_where_it_was_drawn(self):
        from exp_runtime.desktop_choice import ChoiceRenderer
        renderer = ChoiceRenderer.__new__(ChoiceRenderer)
        renderer.overlay = pygame.Surface((200, 300), pygame.SRCALPHA)
        renderer.overlay.fill((9, 9, 9, 9))            # (a new overlay: its area unknown, cleared whole)
        renderer.overlay_area = None
        renderer._overlay_clear()
        self.assertEqual(renderer.overlay.get_bounding_rect().size, (0, 0))
        dot = pygame.Surface((10, 10), pygame.SRCALPHA)
        dot.fill((255, 0, 0, 255))
        renderer._overlay_blit(dot, (5, 5))
        renderer._overlay_blit(dot, (50, 100))
        self.assertEqual(renderer.overlay_area, pygame.Rect(5, 5, 55, 105))
        self.assertEqual(renderer.overlay.get_bounding_rect(), pygame.Rect(5, 5, 55, 105))
        renderer._overlay_clear()
        self.assertEqual(renderer.overlay.get_bounding_rect().size, (0, 0))
        self.assertEqual(renderer.overlay_area.size, (0, 0))
        renderer.overlay_area = None                   # (something drew where it can't say: the whole is shown and cleared)
        renderer._overlay_blit(dot, (0, 0))
        self.assertIsNone(renderer.overlay_area)


if __name__ == '__main__':
    unittest.main()
