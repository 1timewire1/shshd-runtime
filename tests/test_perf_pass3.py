"""Performance pass 3 (2026-12-10, g54 profiling of the mini-games): the word grid's tall haze drawn into kept surfaces,
and the HSS bubble game's canvas opaque over an opaque background. Each keeps the pixels it drew before."""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame

from exp_runtime import desktop_word_hd
from exp_runtime.desktop_hss_bubbles import HssBubblesRenderer
from exp_runtime.desktop_word_hd import HdWordRenderer


def setUpModule():
    pygame.display.init()
    pygame.display.set_mode((1, 1))


def tearDownModule():
    pygame.display.quit()


def speckled(size, seed, opaque=False):
    """A picture of scattered colours (and alphas, unless `opaque`)."""
    import random
    rng = random.Random(seed)
    surface = pygame.Surface(size, pygame.SRCALPHA).convert_alpha()
    surface.fill((40, 80, 120, 255 if opaque else 0))
    for _ in range(size[0] * size[1] // 20):
        surface.set_at((rng.randrange(size[0]), rng.randrange(size[1])),
                       (rng.randrange(256), rng.randrange(256), rng.randrange(256), 255 if opaque else rng.randrange(256)))
    return surface


class TallHazeTest(unittest.TestCase):
    def test_the_phone_haze_is_drawn_into_the_same_surface_with_the_same_pixels(self):
        renderer = HdWordRenderer.__new__(HdWordRenderer)
        turns = iter([speckled((192, 427), 1), speckled((192, 427), 2)])
        shown = {}
        renderer.turned_haze = lambda game, size: shown.setdefault(game.visual_ms, next(turns))
        game = SimpleNamespace(visual_ms=0)
        size = (384, 854)
        with mock.patch.object(desktop_word_hd, 'QUICK_DRAWING', True):
            first = renderer.tall_haze(game, size)
            expected = pygame.transform.scale(pygame.transform.smoothscale(shown[0], (192, 427)), size)
            self.assertEqual(pygame.image.tobytes(first, 'RGBA'), pygame.image.tobytes(expected, 'RGBA'))
            game.visual_ms = 1000                       # (past HAZE_QUICK_MS: turned again)
            second = renderer.tall_haze(game, size)
            self.assertIs(second, first)                # (the kept surface, not a new one a turn)
            expected = pygame.transform.scale(pygame.transform.smoothscale(shown[1000], (192, 427)), size)
            self.assertEqual(pygame.image.tobytes(second, 'RGBA'), pygame.image.tobytes(expected, 'RGBA'))


class BubbleCanvasTest(unittest.TestCase):
    def renderer(self, picture):
        renderer = HssBubblesRenderer(SimpleNamespace())
        renderer.size = (768, 1024)
        renderer.picture = lambda resource: picture
        return renderer

    def test_an_opaque_background_makes_an_opaque_cover_of_the_same_pixels(self):
        picture = speckled((800, 1100), 3, opaque=True)
        renderer = self.renderer(picture)
        cover = renderer.cover(SimpleNamespace(background=1))
        self.assertTrue(renderer._cover[3])
        self.assertFalse(cover.get_masks()[3])          # (copied, not blended, onto an opaque canvas)
        scaled = pygame.transform.smoothscale(picture, (768, 1056)).subsurface((0, 16, 768, 1024))
        self.assertEqual(pygame.image.tobytes(cover, 'RGB'), pygame.image.tobytes(scaled, 'RGB'))

    def test_a_see_through_background_keeps_its_alpha(self):
        renderer = self.renderer(speckled((768, 1024), 4))
        cover = renderer.cover(SimpleNamespace(background=2))
        self.assertFalse(renderer._cover[3])
        self.assertTrue(cover.get_masks()[3])


if __name__ == '__main__':
    unittest.main()
