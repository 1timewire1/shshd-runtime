"""Performance pass 4 (2026-12-10, g54 profiling of the main menu's entrance): the photo's turn crops to the part that
lands in the frame (same pixels, give or take a rounding of its place), and the menu's art is read as the EA flash
begins without moving the flash on. (The menu's song decoded on a worker: test_audio.)"""
import math
import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame

from exp_runtime import desktop_main_hd
from exp_runtime.desktop_main_hd import HdMainMenu, INTRO_PHOTO_START, INTRO_PHOTO_TURN, INTRO_PHOTO_ZOOM, keyframes
from exp_runtime.hd_ui import FRAME, S


def setUpModule():
    pygame.display.init()
    pygame.display.set_mode((1, 1))


def tearDownModule():
    pygame.display.quit()


def photo_like(size, seed):
    import random
    rng = random.Random(seed)
    surface = pygame.Surface(size, pygame.SRCALPHA).convert_alpha()
    surface.fill((200, 180, 150, 255))
    for _ in range(300):
        pygame.draw.circle(surface, (rng.randrange(256), rng.randrange(256), rng.randrange(256), 255),
                           (rng.randrange(size[0]), rng.randrange(size[1])), rng.randrange(4, 50))
    return surface


def turned_whole(menu, layer, cx, cy, t):
    """The whole photo turned (no crop), placed by its middle."""
    zoom = keyframes((0, .882, .941, 1), (10.0, 1.0, 1.1, 1.0), max(0.0, t) / INTRO_PHOTO_ZOOM)
    turn = -30.0 * (1 - min(1.0, max(0.0, t) / INTRO_PHOTO_TURN))
    coarse = desktop_main_hd.PHOTO_TURN_COARSE
    image = pygame.transform.rotozoom(menu._photo_1x[1], turn, zoom)
    placed = image.get_rect(center=(round(cx) // coarse, round(cy) // coarse))
    visible = placed.clip(pygame.Rect(0, 0, FRAME[0] // coarse, menu.height // coarse))
    piece = image.subsurface(visible.move(-placed.x, -placed.y))
    layer.blit(pygame.transform.smoothscale(piece, (visible.width * S * coarse, visible.height * S * coarse)),
               (visible.x * S * coarse, visible.y * S * coarse))


class PhotoTurnTest(unittest.TestCase):
    def test_the_cropped_turn_draws_what_turning_the_whole_photo_does(self):
        for coarse in (1, 2):
            with mock.patch.object(desktop_main_hd, 'PHOTO_TURN_COARSE', coarse):
                for height in (FRAME[1], 1707):
                    photo = photo_like((760 * S, round(1000 * S * height / FRAME[1])), height)
                    centre = (384, height / 2)
                    menu = HdMainMenu.__new__(HdMainMenu)
                    menu.height, menu.intro, menu._photo_1x = height, True, None
                    menu.main_layout = lambda h, photo=photo, centre=centre: [None, (photo, centre)]
                    menu.title_look = lambda: None
                    for t in (0.0, 0.6, 1.2, 1.9):
                        with self.subTest(coarse=coarse, height=height, t=t):
                            menu.age = INTRO_PHOTO_START + t
                            new = pygame.Surface((FRAME[0] * S, height * S), pygame.SRCALPHA)
                            whole = pygame.Surface((FRAME[0] * S, height * S), pygame.SRCALPHA)
                            menu.draw_photo(new)
                            turned_whole(menu, whole, *centre, t)
                            a, b = pygame.image.tobytes(new, 'RGBA')[::29], pygame.image.tobytes(whole, 'RGBA')[::29]
                            self.assertLess(sum(1 for x, y in zip(a, b) if abs(x - y) > 40), len(a) // 1000)


class WarmMainTest(unittest.TestCase):
    def test_the_menus_art_is_read_on_the_flashs_first_frame_and_the_flash_does_not_jump(self):
        from exp_runtime.application_hd import HdShell
        shell = HdShell.__new__(HdShell)
        shell.__class__ = type('Shell', (HdShell,), dict(overlay_active=False))
        shell.stage, shell.flash_age, shell.age = 'flash', 0.0, 9.0
        shell.pause_open = shell.was_covered = False
        shell.fade, shell.stack = None, SimpleNamespace(stack=[])
        shell.main = SimpleNamespace(height=FRAME[1], main_layout=mock.Mock())
        shell.boot = SimpleNamespace(flash_done=lambda seconds: seconds >= 0.6)
        shell.sync_height = mock.Mock()
        shell.enter_main = mock.Mock()
        shell.app = SimpleNamespace(screen='main')
        shell.tick(1 / 60)
        shell.main.main_layout.assert_called_once_with(FRAME[1])
        shell.tick(0.04)                    # (the frame the art was read on)
        self.assertAlmostEqual(shell.flash_age, 2 / 60)
        shell.tick(0.04)
        self.assertAlmostEqual(shell.flash_age, 2 / 60 + 0.04)
        shell.main.main_layout.assert_called_once()
        while not shell.enter_main.called:
            shell.tick(0.04)
        shell.enter_main.assert_called_once_with(intro=True)


if __name__ == '__main__':
    unittest.main()
