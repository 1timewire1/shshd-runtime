"""The 4:3 games' menus at 4:3 (owner, 2026-11-28; reference/C25_43_MENUS_PLAN.md): the title look's wide layout and cover
focus, the main menu's button block, the grid's columns, the 3:4 frame in a 4:3 canvas and where taps go."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
from types import SimpleNamespace
import unittest

import pygame

from exp_runtime.desktop_episode_picker import FRAME
from exp_runtime.hd_scale import S
from test_title_look import look, png


class TitleLookTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def scaled(self, surface, factor):
        return pygame.transform.smoothscale(surface, (round(surface.get_width() * factor),
                                                      round(surface.get_height() * factor)))

    def stripes(self):
        """A 400 x 100 picture: red, green, blue, white quarters across."""
        surface = pygame.Surface((400, 100))
        for i, colour in enumerate(((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255))):
            surface.fill(colour, (i * 100, 0, 100, 100))
        from io import BytesIO
        out = BytesIO()
        pygame.image.save(surface, out, 'x.png')
        return out.getvalue()

    def test_a_cover_keeps_its_focus_in_view(self):
        # A frame 100 x 100 points covers the 400 x 100 picture's height: centred it shows the middle (green | blue);
        # a focus at 0.9 shows its right end (white); at 0.1 its left (red), as far as the cover allows.
        for focus, colour in ((None, None), ((0.9, 0.5), (255, 255, 255)), ((0.1, 0.5), (255, 0, 0))):
            spec = {'cover': {'id': 1, 'scale': 1 / S}}
            if focus:
                spec['focus'] = list(focus)
            the_look = look({'background': spec}, {1: self.stripes()})
            surface = the_look.background(100, 100, S, self.scaled)
            middle = surface.get_at((surface.get_width() // 2, surface.get_height() // 2))[:3]
            if colour is None:
                quarter = surface.get_width() // 4
                self.assertEqual((surface.get_at((quarter, 10))[:3], surface.get_at((3 * quarter, 10))[:3]),
                                 ((0, 255, 0), (0, 0, 255)))
            else:
                self.assertEqual(tuple(middle), colour)

    def test_the_wide_layout_takes_its_own_background_and_title_place(self):
        pictures = {1: png((20, 20), (10, 10, 10, 255)), 2: png((40, 20), (200, 0, 0, 255)), 3: self.stripes()}
        plain = look({'background': {'cover': {'id': 1}}, 'title': {'picture': {'id': 2}, 'centre': [100, 100]}}, pictures)
        background, (title, centre) = plain.wide_layers(1365, 1024, S, self.scaled)
        self.assertEqual(background[0].get_size(), (1365 * S, 1024 * S))
        self.assertEqual(centre, (1365 * 0.5, 1024 * 0.37))                # (WIDE_TITLE: centred, above the buttons)
        self.assertEqual(title.get_width(), 40 * S)                         # (the title at its own size)
        own = look({'background': {'cover': {'id': 1}}, 'title': {'picture': {'id': 2}, 'centre': [100, 100]},
                    'wide': {'background': {'cover': {'id': 3, 'scale': 1}}, 'title': {'centre': [300, 200], 'width': 80}}},
                   pictures)
        background, (title, centre) = own.wide_layers(1365, 1024, S, self.scaled)
        self.assertEqual((centre, title.get_width()), ((300, 200), 80 * S))
        self.assertEqual(background[0].get_at((5, 5))[:3], (0, 255, 0))    # (the stripes, covered and centred)


class ButtonBlockTests(unittest.TestCase):
    def menu(self, width=1365, height=1024):
        from exp_runtime.desktop_main_hd import HdMainMenu
        menu = HdMainMenu.__new__(HdMainMenu)
        menu.width, menu.height = width, height
        return menu

    def test_the_buttons_go_two_a_row_about_the_middle(self):
        shown = [('a', ('play',)), ('b', ('airing',)), ('c', ('demand',)), ('d', ('more',))]
        places = self.menu().wide_places(shown)
        (x0, y0, w0, h0), (x1, y1, w1, h1), (x2, y2, _, _), (x3, y3, w3, _) = places
        self.assertEqual((w0, h0, w3), (410, 56, 310))                     # (HD's own sizes; More Games the narrower)
        self.assertEqual((y0, y1), (y0, y0))
        self.assertEqual(y2 - y0, 56 + 16)
        self.assertEqual((x0 + w0 + 20, x1), (x1, 1365 / 2 + 10))
        self.assertEqual(y2 + 56, 1024 - 120)                               # (WIDE_BOTTOM above the bottom)

    def test_a_short_menu_keeps_its_rows_and_centres_a_lone_button(self):
        # User Test (one episode): Play/Resume and More Games in one row; three buttons: the third centred under them
        places = self.menu().wide_places([('a', ('play',)), ('d', ('more',))])
        self.assertEqual(places[0][1], places[1][1])
        places = self.menu().wide_places([('a', ('play',)), ('b', ('demand',)), ('d', ('more',))])
        self.assertEqual(places[2][0] + places[2][2] / 2, 1365 / 2)


class SlideTests(unittest.TestCase):
    """The 4:3 buttons wait and leave wholly outside the frame, each column through its own side (owner, 2026-11-28)."""

    def menu(self, slide):
        from exp_runtime.desktop_main_hd import HdMainMenu
        menu = HdMainMenu.__new__(HdMainMenu)
        menu.width, menu.height = 1365, 1024
        menu.slide = lambda index: slide
        return menu

    def test_each_column_waits_and_leaves_beyond_its_own_edge(self):
        from exp_runtime.desktop_main_hd import SLIDE_FROM, SLIDE_OVERSHOOT
        parked = self.menu(SLIDE_FROM)
        left, right = (262.5, 410), (692.5, 410)
        self.assertLessEqual(left[0] + parked.wide_slide(1, *left) + left[1], -parked.WIDE_SLIDE_MARGIN)
        self.assertGreaterEqual(right[0] + parked.wide_slide(2, *right), 1365 + parked.WIDE_SLIDE_MARGIN)
        rest = self.menu(0.0)
        self.assertEqual((rest.wide_slide(1, *left), rest.wide_slide(2, *right)), (0, 0))
        over = self.menu(SLIDE_OVERSHOOT)       # (the overshoot goes inward for both, as the portrait menu's does)
        self.assertGreater(over.wide_slide(1, *left), 0)
        self.assertLess(over.wide_slide(2, *right), 0)


class FrameTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def test_the_3_4_frame_is_the_middle_of_a_4_3_canvas(self):
        from exp_runtime.application_hd import HdShell
        from exp_runtime.desktop_episode_picker import HdEpisodePicker
        from exp_runtime.frame_shape import WIDE_MENU
        wide = pygame.Surface((WIDE_MENU[0] * S, WIDE_MENU[1] * S))
        for area in (HdShell.frame_area(wide), HdEpisodePicker.frame_area(wide)):
            self.assertEqual(area.get_size(), (FRAME[0] * S, WIDE_MENU[1] * S))
            self.assertEqual(area.get_offset(), ((WIDE_MENU[0] - FRAME[0]) * S // 2, 0))
        narrow = pygame.Surface((FRAME[0] * S, FRAME[1] * S))
        self.assertIs(HdShell.frame_area(narrow), narrow)
        self.assertEqual(WIDE_MENU, (1365, 1024))                           # (4:3 at HD's height)

    def test_a_wide_grid_takes_five_tiles_a_row(self):
        from exp_runtime.game_chooser import wide_columns
        self.assertEqual((wide_columns(768), wide_columns(1365)), (3, 5))

    def test_taps_go_to_the_3_4_frame_while_what_takes_them_is_drawn_there(self):
        from exp_runtime.application import Application
        shell = SimpleNamespace(stack=SimpleNamespace(stack=[]), pause_open=False, stage='main')
        app = SimpleNamespace(frame_points=(1365, 1024), shell=shell, screen='main', message='', update_prompt=None,
                              busy=False, picker=None)
        dx = Application.input_dx.__get__(app)
        self.assertEqual(dx(), 0)                                           # (the main menu's own buttons)
        shell.pause_open = True
        self.assertEqual(dx(), (1365 - 768) / 2)                            # (the Options card)
        shell.pause_open = False
        app.screen, app.picker = 'picker', SimpleNamespace(width=768, popup=None, alert=None)
        self.assertEqual(dx(), (1365 - 768) / 2)                            # (a list's card)
        app.picker = SimpleNamespace(width=1365, popup=None, alert=None)
        self.assertEqual(dx(), 0)                                           # (the wide grid's tiles)
        app.picker.popup = {'id': 'x'}
        self.assertEqual(dx(), (1365 - 768) / 2)                            # (its New Game / Continue)
        app.frame_points = (768, 1024)
        self.assertEqual(dx(), 0)                                           # (any 3:4 screen)


if __name__ == '__main__':
    unittest.main()
