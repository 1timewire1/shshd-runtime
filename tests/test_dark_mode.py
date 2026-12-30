"""Display's Dark Mode (2026-12-25, ROADMAP 3.76; dark_mode.py, reference/DARK_MODE_PLAN.md): one app-wide switch, off by
default, that gives the two games' own light looks dark faces and light text; a Story UI skin keeps its own colours."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
import importlib.util
from types import SimpleNamespace
import unittest

from exp_runtime.menu import SHARED_PREFERENCES, accepted_preferences, preference_defaults, shared_preference

PYGAME = importlib.util.find_spec('pygame') is not None


def luminance(color):
    parts = [c / 255 for c in color[:3]]
    parts = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in parts]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


class SettingTests(unittest.TestCase):
    def test_a_shared_switch_off_by_default(self):
        self.assertIs(SHARED_PREFERENCES['dark_mode'], bool)
        self.assertIs(preference_defaults()['dark_mode'], False)
        self.assertTrue(shared_preference('dark_mode', True))
        self.assertFalse(shared_preference('dark_mode', 'on'))
        self.assertEqual(accepted_preferences(dict(dark_mode=True)), dict(dark_mode=True))

    @unittest.skipUnless(PYGAME, 'desktop extra is not installed')
    def test_displays_row_and_the_sync_leaves_it_on_its_device(self):
        from exp_runtime.desktop_pause_hd import DARK_MODE_LABEL, HdPauseMenu
        from exp_runtime.sync_flow import DEVICE_OPTIONS
        self.assertIn('dark_mode', DEVICE_OPTIONS)
        rows = HdPauseMenu.option_rows(SimpleNamespace(SWITCH_LABELS=HdPauseMenu.SWITCH_LABELS), 'display',
                                       dict(dark_mode=False, limited_animations=False), {})
        self.assertEqual(rows[0], ('switch', DARK_MODE_LABEL, 'dark_mode'))

    @unittest.skipUnless(PYGAME, 'desktop extra is not installed')
    def test_the_app_follows_the_open_librarys_state_else_its_own_settings(self):
        from exp_runtime import dark_mode
        from exp_runtime.application import Application
        self.addCleanup(dark_mode.set_on, False)
        app = SimpleNamespace(state=None, settings=SimpleNamespace(preferences=dict(dark_mode=True)))
        Application.sync_dark_mode(app)
        self.assertTrue(dark_mode.on())
        app.state = SimpleNamespace(dark_mode=False)
        Application.sync_dark_mode(app)
        self.assertFalse(dark_mode.on())


@unittest.skipUnless(PYGAME, 'desktop extra is not installed')
class ColourTests(unittest.TestCase):
    def setUp(self):
        from exp_runtime import dark_mode
        self.mode = dark_mode
        self.addCleanup(dark_mode.set_on, False)

    def test_a_shade_is_the_games_own_colour_until_the_mode_is_on_and_a_skin_keeps_its_own(self):
        shade = self.mode.shade

        class Card:
            TEXT = shade((1, 2, 3), (200, 201, 202))
        card, skinned = Card(), Card()
        skinned.ui = object()
        self.assertEqual((Card.TEXT, card.TEXT), ((1, 2, 3), (1, 2, 3)))
        with self.mode.dark_mode():
            self.assertEqual((Card.TEXT, card.TEXT), ((200, 201, 202), (200, 201, 202)))
            self.assertEqual(skinned.TEXT, (1, 2, 3))
            card.TEXT = (9, 9, 9)                       # a skin sets its colours on the instance
            self.assertEqual(card.TEXT, (9, 9, 9))
        self.assertEqual(Card().TEXT, (1, 2, 3))

    def test_story_art_and_text_turn_only_inside_a_darkened_block(self):
        self.assertFalse(self.mode.dark())
        with self.mode.darkened():
            self.assertFalse(self.mode.dark())          # (the mode is off)
        with self.mode.dark_mode():
            self.assertFalse(self.mode.dark())
            with self.mode.darkened():
                self.assertTrue(self.mode.dark())
                with self.mode.darkened(False):         # a skinned page
                    self.assertFalse(self.mode.dark())
                self.assertTrue(self.mode.dark())
            self.assertFalse(self.mode.dark())

    def test_the_highlighted_row_stands_out_from_the_rows_in_the_dark(self):
        # Audit UI-2: a dark row at 85% was all but the same colour (1.07:1).
        from exp_runtime.desktop_hd_menu import HdMenuWindows
        from exp_runtime.desktop_pause_hd import FOCUS_SHADE, HdPauseMenu, lit_row
        pause, window = HdPauseMenu.__new__(HdPauseMenu), HdMenuWindows.__new__(HdMenuWindows)
        for rows in (pause.ROW_COLORS, window.ROW_FILLS):
            for row in rows:                            # off: as it always was
                self.assertEqual(lit_row(pause, row), tuple(round(c * FOCUS_SHADE) for c in row))
        with self.mode.dark_mode():
            for rows in (pause.ROW_COLORS, window.ROW_FILLS):
                for row in rows:
                    self.assertGreaterEqual(contrast(lit_row(pause, row), row), 1.5)
            self.assertGreaterEqual(contrast(pause.LABEL_COLOR, lit_row(pause, rows[0])), 4.5)
            pause.ui = object()                         # a skin's own rows
            self.assertEqual(lit_row(pause, (100, 100, 100)), (85, 85, 85))

    def test_a_tone_not_in_the_tables_passes_through(self):
        with self.mode.dark_mode():
            self.assertEqual(self.mode.text_tone((41, 104, 221)), self.mode.TITLE)
            self.assertEqual(self.mode.text_tone((3, 4, 5)), (3, 4, 5))
            self.assertEqual(self.mode.fill_tone((41, 104, 221)), (41, 104, 221))        # a border keeps its blue
        self.assertEqual(self.mode.text_tone((41, 104, 221)), (41, 104, 221))

    def test_every_menu_and_story_text_colour_reads_on_its_face(self):
        from exp_runtime.vector_text import HD_COLORS
        mode = self.mode
        for text in (mode.TITLE, mode.LABEL, mode.WHITE, mode.SOFT, mode.SUB):
            for face in (mode.FACE, mode.HEAD, mode.ROW_A, mode.ROW_B):
                self.assertGreaterEqual(contrast(text, face), 4.5, (text, face))
        for theme, rows in mode.CHOICE_ROWS.items():
            for source in ((0, 0, 0), *HD_COLORS.values()):
                for row in rows[:2]:
                    self.assertGreaterEqual(contrast(mode.ink(source), row), 7, (source, row))
                self.assertGreaterEqual(contrast(mode.ink(source), rows[2]), 3, (source, theme))
        for wash in mode.HINT_WASH.values():
            self.assertGreaterEqual(contrast(mode.ink((41, 104, 221)), wash), 3)

    def test_paper_turns_dark_and_a_border_keeps_its_colour(self):
        self.assertLess(luminance(self.mode.face(255, 255, 255)), .03)
        self.assertLess(luminance(self.mode.face(233, 243, 242)), .05)
        self.assertEqual(self.mode.face(41, 104, 221), (41, 104, 221))

    def test_art_is_recoloured_once_with_its_alpha_kept(self):
        import pygame
        art = pygame.Surface((3, 1), pygame.SRCALPHA)
        art.set_at((0, 0), (255, 255, 255, 243))
        art.set_at((1, 0), (41, 104, 221, 90))
        pygame.display.init()
        pygame.display.set_mode((8, 8))
        self.addCleanup(pygame.display.quit)
        dark = self.mode.night(art)
        self.assertEqual(tuple(dark.get_at((0, 0)))[3], 243)
        self.assertLess(luminance(dark.get_at((0, 0))), .03)
        self.assertEqual(tuple(dark.get_at((1, 0)))[3], 90)
        self.assertEqual(dark.get_at((2, 0))[3], 0)
        self.assertIs(self.mode.night(art), dark)
        self.assertEqual(tuple(art.get_at((0, 0))), (255, 255, 255, 243))       # the game's own piece is untouched
        self.assertIsNone(self.mode.night(None))


if __name__ == '__main__':
    unittest.main()
