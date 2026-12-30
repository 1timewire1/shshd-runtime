import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame

from exp_runtime.desktop_message_hd import CodMessageRenderer, HdMessageRenderer
from exp_runtime.message_panel import MessagePanel

MIN_HEIGHT, SHORT_HEADER = HdMessageRenderer.MIN_HEIGHT, HdMessageRenderer.SHORT_HEADER


class FakeRenderer(HdMessageRenderer):
    """Geometry only: fixed line counts and pitches instead of fonts."""
    def __init__(self, lines, title_lines=1):
        self._lines, self._title = lines, title_lines

    def wrap(self, text, points, width):
        return [''] * (self._title if points == self.TITLE_POINTS else self._lines)

    def pitch(self, points):
        return (46 if points == self.TITLE_POINTS else 32.5) * self.SHORT_HEADER / 94


class FakeCodRenderer(FakeRenderer, CodMessageRenderer):
    pass


class HdMessageGeometryTests(unittest.TestCase):
    def test_short_text_keeps_the_authored_size_and_matches_the_instructions_photo(self):
        header, height, total, top, center = FakeRenderer(5).geometry('Instructions', '')
        self.assertEqual((header, height, total, top, center), (SHORT_HEADER, MIN_HEIGHT, 384, 414, 528))
        # The bubble (total tall around `center`) spans 336-720; photo IMG_0240: 338-717.
        self.assertEqual((center - total / 2, center + total / 2), (336, 720))

    def test_long_text_grows_the_body_like_the_end_photo(self):
        header, height, total, top, center = FakeRenderer(16).geometry('The End', '')
        self.assertEqual(height, 60 + 522)
        self.assertEqual(total, 94 + 582 + 33 + 1)      # IMG_0242's box is about 705 tall

    def test_a_wrapped_title_takes_the_tall_header(self):
        self.assertEqual(FakeRenderer(5, title_lines=2).geometry('x', '')[0], 156)


class CodMessageGeometryTests(unittest.TestCase):
    """Cause of Death's form: the same SHSUIForm on its own bank, whose layouts are HD's at half size."""

    def test_the_cod_form_is_hds_at_half_size(self):
        hd, cod = HdMessageRenderer, CodMessageRenderer
        for name in ('WIDTH', 'MIN_HEIGHT', 'SHORT_HEADER', 'TALL_HEADER', 'FOOTER', 'BODY_INSET', 'BUBBLE_EDGE',
                     'PILL_INSET', 'PILL_DROP', 'TITLE_DROP', 'TITLE_POINTS', 'BODY_POINTS', 'LABEL_POINTS'):
            self.assertEqual(getattr(cod, name) * 2, getattr(hd, name), name)
        self.assertEqual(tuple(v * 2 for v in cod.BODY), hd.BODY)
        self.assertEqual(tuple(v * 2 for v in cod.SHORT_TITLE), hd.SHORT_TITLE)
        self.assertEqual(tuple(v * 2 for v in cod.TALL_TITLE), hd.TALL_TITLE)

    def test_thanks_for_playing_sits_on_the_cod_screen_like_the_photo(self):
        renderer = FakeCodRenderer(1)
        header, height, total, top, center = renderer.geometry('Cause of Death', 'Thanks for playing!')
        self.assertEqual((header, height, total), (47, 128, 192))
        # The owner's photo (1.05 x 2 px per point) measures about 38 and 23 points for these two bands.
        self.assertEqual(top - (center - total / 2), 39)                # box top to the first body row
        self.assertEqual((center + total / 2) - (top + height), 25)     # last body row to the box's bottom
        # The column's middle (y 240) on the HD frame: 53 + 2 * 240.
        self.assertEqual(renderer.frame_point(160, 240), (384, 533))

    def test_the_cod_form_writes_black_and_stands_on_black(self):
        self.assertEqual(CodMessageRenderer.INK, (0, 0, 0))
        self.assertIsNone(CodMessageRenderer.background(object.__new__(CodMessageRenderer), None))
        self.assertTrue(CodMessageRenderer.TITLE_FADE and not HdMessageRenderer.TITLE_FADE)


class HdMessageDrawingTests(unittest.TestCase):
    def test_a_settled_page_is_drawn_again_on_the_new_canvas_after_the_main_menu(self):
        # (audit FX3-3, 2026-12-30: Main Menu and Continue left it blank)
        from exp_runtime.on_first_use import let_go, on_first_use
        pygame.init()
        for owner in (HdMessageRenderer, CodMessageRenderer):
            with self.subTest(owner.__name__):
                kind = type('Small', (owner,), {'canvas': on_first_use(lambda self: pygame.Surface((64, 64), pygame.SRCALPHA))})
                renderer = object.__new__(kind)
                renderer.art = SimpleNamespace(box_alpha=lambda: 243)
                renderer.strings = lambda: {n: str(n) for n in owner.LABELS}
                renderer.geometry = lambda title, text: (94, 256, 384, 100, 200)
                renderer.wrap = lambda text, *_: [text]
                renderer.body_points = lambda title, text: 28
                renderer.draw_widget = renderer.text_block = renderer.draw_pill = lambda *a, **k: None
                renderer.background = lambda session: None
                renderer.draw_bubble = lambda layer, *_: layer.fill('white', (8, 8, 30, 30))
                panel = MessagePanel('The End', 'Thanks for playing!', 0, 100)
                panel.elapsed_ms = 1000
                session = SimpleNamespace(engine=SimpleNamespace(message_panel=panel), text_scale=1)
                for _ in range(2):
                    renderer.draw_own(None, session)
                    self.assertEqual(renderer.canvas.get_at((20, 20)).a, 255)
                    let_go(renderer)

    def test_the_character_pickers_still_page_is_let_go_with_its_canvas(self):
        # (audit TEST-20: it remembers what it drew under another name than the message pages)
        from exp_runtime.desktop_picker import HdCharacterPickerRenderer
        from exp_runtime.on_first_use import let_go, on_first_use
        kind = type('Small', (HdCharacterPickerRenderer,), {'canvas': on_first_use(lambda self: pygame.Surface((4, 4)))})
        renderer = object.__new__(kind)
        self.assertEqual(renderer.canvas.get_size(), (4, 4))
        renderer._rest_drawn = ('a still page',)
        let_go(renderer)
        self.assertNotIn('canvas', vars(renderer))
        self.assertIsNone(vars(renderer).get('_rest_drawn'))

    def test_a_settled_panel_is_drawn_once_and_again_when_something_on_it_changes(self):
        """(It redrew its art and text every frame, 9 ms of the g54's 16: 2026-12-26.)"""
        pygame.init()
        renderer = object.__new__(CodMessageRenderer)
        renderer.canvas = pygame.Surface((64, 64), pygame.SRCALPHA)
        renderer.art = SimpleNamespace(box_alpha=lambda: 243)
        renderer.strings = lambda: {n: str(n) for n in renderer.LABELS}
        renderer.geometry = lambda title, text: (94, 256, 384, 100, 200)
        renderer.wrap = lambda text, *_: [text]
        renderer.body_points = lambda title, text: 28
        drawn = []
        for name in ('draw_bubble', 'draw_widget', 'text_block'):
            setattr(renderer, name, lambda *a, **k: None)
        renderer.draw_pill = lambda layer, label, center, grow: drawn.append((label, grow))
        panel = MessagePanel('The End', 'Thanks for playing!', 0, 100)
        session = SimpleNamespace(engine=SimpleNamespace(message_panel=panel), text_scale=1)
        renderer.draw_own(None, session)
        panel.elapsed_ms = 125                                  # (the pill still growing: every frame)
        renderer.draw_own(None, session)
        self.assertEqual(len(drawn), 2)
        panel.elapsed_ms = 1000
        first = renderer.draw_own(None, session)
        self.assertEqual((renderer.draw_own(None, session), len(drawn), renderer.footer_text), (first, 3, str(renderer.LABELS[2])))
        session.text_scale = 1.4                                # (Display's Text Size changed under it)
        renderer.draw_own(None, session)
        panel.text = 'Season One'
        renderer.draw_own(None, session)
        self.assertEqual(len(drawn), 5)
        # The hint names the input in use, as the dialogue's does (v1.2.3 smoke test: it kept "Touch the screen" on the PC).
        from exp_runtime import graphics
        renderer.strings = lambda: {label: 'Touch the screen to continue' for label in renderer.LABELS}
        for kind, text in (('touch', 'Touch the screen to continue'), ('mouse', 'Click to continue'),
                           ('controller', 'Press A to continue')):
            with patch.object(graphics, 'input_kind', return_value=kind):
                renderer.draw_own(None, session)
                self.assertEqual(renderer.footer_text, text)


if __name__ == '__main__':
    unittest.main()
