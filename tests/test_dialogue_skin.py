"""Claire Hart Dialogue (Claire Hart plan Stage 0; owner, 2026-11-19): CoD's dialogue in Claire Hart's speech bubbles and Romic,
with CoD's attached ring; Off, Claire Hart Cases (pack 31500) or Everywhere (Claire Hart UI)."""
import json
from types import SimpleNamespace
import unittest

from exp_runtime.content import EpisodeResources
from exp_runtime.dialogue import SKIN_BODY, SKIN_NAME, SKIN_NARRATION, DialogueLayout
from exp_runtime.ui_assets import Rect

SPEC = {'version': 1, 'density': 4, 'text': [112, 45, 25], 'emphasis': [166, 132, 22], 'fonts': {'body': 28004, 'bold': 28005},
        'speaker': {'picture': 29101, 'slice': [80, 67, 80, 57], 'outset': [10, 10, 10, 10]},
        'narrator': {'picture': 29103, 'slice': [63, 63, 63, 63], 'outset': [10, 10, 10, 10]},
        'tab': {'picture': 29102, 'size': [663, 143], 'caps': [93, 93], 'base': 104, 'name': [7, 104], 'inset': 50},
        'ring': 29104, 'disc': 29105, 'pill': [29106, 29107], 'slot': 29108}


def episode(pack, choice='cases', spec=True):
    held = {29100: json.dumps(SPEC).encode()} if spec else {}
    library = SimpleNamespace(game_id='cod', ch_dialogue=choice,
                              addon_resource=lambda addon, resource: held.get(resource) if addon == 'chc' else None)
    resources = object.__new__(EpisodeResources)
    resources.library, resources.record = library, dict(pack_id=pack, name='test')
    resources._presentation = {}
    return resources


class SkinChoiceTests(unittest.TestCase):
    def test_off_claire_hart_cases_or_all_episodes(self):
        from exp_runtime.addon_features import game_table
        self.assertEqual(game_table('cod', 'DIALOGUE_SKINS')['classic'], ('chc', 29100, (31500,), 'CHRomic'))
        self.assertEqual(episode(31500).dialogue_skin()['addon'], 'chc')
        self.assertIsNone(episode(30000).dialogue_skin())                    # CoD's own: only with Everywhere
        self.assertEqual(episode(30000, 'all').dialogue_skin()['tab']['base'], 104)
        self.assertIsNone(episode(31500, 'off').dialogue_skin())
        self.assertIsNone(episode(31500, spec=False).dialogue_skin())        # an older chc: CoD's own look

    def test_each_choice_picks_its_skin(self):
        """Owner, 2026-11-24: Auto gives each game's cases its own skin and CoD's episodes and menus none; a game by name is
        everyone's; Off is no one's. The old Off / Cases / Everywhere carry over as Off / Auto / Claire Hart Classic."""
        from exp_runtime.content import skin_choice, skin_entry
        addon = lambda choice, pack: (skin_entry('cod', choice, pack) or (None,))[0]     # noqa: E731
        self.assertEqual([addon('auto', pack) for pack in (31500, 31900, 1, None)], ['chc', 'ch2', None, None])
        self.assertEqual([addon('classic', pack) for pack in (31500, 31900, 1, None)], ['chc'] * 4)
        self.assertEqual([addon('shadows', pack) for pack in (31500, 31900, 1, None)], ['ch2'] * 4)
        self.assertEqual([addon('off', pack) for pack in (31500, 31900)], [None, None])
        self.assertEqual([skin_choice(v) for v in ('off', 'cases', 'all', 'shadows', 'Not a key!', 'usertest')],
                         ['off', 'auto', 'classic', 'shadows', 'auto', 'usertest'])     # (an add-on's: CUSTOM_ADDONS_PLAN A1)
        self.assertEqual(skin_entry('cod', 'usertest', 31900), skin_entry('cod', 'auto', 31900))   # ...read as Auto without it
        self.assertIsNone(skin_entry('shs', 'classic', 31500))          # (SHS has no Claire Hart skin)

    def test_the_setting_is_kept_and_named(self):
        from exp_runtime.desktop_pause_hd import ADDON_CHOICES, CH_DIALOGUE_NAMES
        from exp_runtime.menu import SHARED_PREFERENCES
        self.assertEqual(SHARED_PREFERENCES['ch_dialogue'], ('auto', 'off', 'classic', 'shadows'))
        self.assertEqual(list(CH_DIALOGUE_NAMES.values()), ['Off', 'Claire Hart Classic', 'Secret in the Shadows'])  # (no Auto)
        self.assertIn('ch_dialogue', ADDON_CHOICES)


class SkinTabTests(unittest.TestCase):
    def name(self, width):
        return SimpleNamespace(width=width, ink_bounds=(0, 2, width, 14))

    def test_the_tab_sits_beside_the_ring_on_the_speakers_side(self):
        box, ring = Rect(30, 300, 260, 70), Rect(0, 230, 128, 128)
        tab, origin, scale = DialogueLayout.skin_tab(SPEC, box, ring, 1, self.name(80))
        self.assertEqual(scale, 1)
        self.assertEqual((tab.x, tab.y), (ring.x + ring.width - 6, box.y - 10 - 104 / 4))
        self.assertEqual(tab.width, 80 + 2 * 50 / 4)
        self.assertAlmostEqual(origin[0], tab.x + (tab.width - 80) / 2)
        right_ring = Rect(200, 230, 128, 128)
        tab, _, _ = DialogueLayout.skin_tab(SPEC, box, right_ring, 2, self.name(80))
        self.assertEqual(tab.x + tab.width, right_ring.x + 6)
        tab, _, _ = DialogueLayout.skin_tab(SPEC, box, None, 3, self.name(80))      # no portrait: at the bubble's left
        self.assertEqual(tab.x, box.x - 10 + 12)

    def test_a_narrators_box_holds_a_skins_taller_lines(self):
        """Owner, 2026-12-03 (HSS's narration): the box grew 20.9 a line under text stepping 24.9, so a long page's last line
        met the button, and one past six lines lost its last line to the next page."""
        from exp_runtime.dialogue import HD_NARRATOR_GAP, narrator_height
        from exp_runtime.fonts import TextStyle
        plain, skinned = TextStyle(10, HD_NARRATOR_GAP), TextStyle(14, HD_NARRATOR_GAP)
        self.assertEqual([narrator_height(n, plain) for n in (1, 3, 7)], [30, 71, 155])          # HD's own, unchanged
        hss = dict(SPEC, narrator=dict(SPEC['narrator'], outset=[10, 10, 10, 24]))        # (High School Story's frame)
        self.assertEqual([narrator_height(n, skinned, hss) for n in (1, 2)], [30, 50])           # (as they were)
        step = skinned.height + skinned.gap
        for lines in range(3, 10):
            height = narrator_height(lines, skinned, hss)
            self.assertEqual(int((height + skinned.gap) / step), lines)                          # every line on one page
            self.assertLess(abs(height - step * lines + 2), 1)                                   # the same room below them

    def test_a_narrators_last_line_clears_a_thin_frame(self):
        """Owner, 2026-12-09 (Claire Hart Classic in an SHS story): its frame reaches 10 below the box, not High School
        Story's 24, so the box grows until the last line clears the frame as High School Story's does."""
        from exp_runtime.dialogue import (HD_NARRATOR_BOX_TOP, HD_NARRATOR_GAP, HD_NARRATOR_TOP, SKIN_NARRATION_CLEAR,
                                          narrator_height)
        from exp_runtime.fonts import TextStyle
        skinned = TextStyle(14, HD_NARRATOR_GAP)
        step = skinned.height + skinned.gap
        for lines in range(1, 8):
            last = HD_NARRATOR_TOP + step * lines - skinned.gap              # (the last line's foot)
            frame = HD_NARRATOR_BOX_TOP + narrator_height(lines, skinned, SPEC) + 10
            self.assertGreaterEqual(frame - last, SKIN_NARRATION_CLEAR - .5, lines)

    def test_a_long_name_is_set_smaller_beside_the_ring(self):
        """Owner, 2026-11-24: a long name ("ALEXIS VAN DER WALT") ran its tab over a right speaker's ring; it's set smaller
        to fit the room beside the ring, on either side."""
        box = Rect(30, 300, 260, 70)
        ring = Rect(0, 230, 128, 128)
        tab, _, scale = DialogueLayout.skin_tab(SPEC, box, ring, 1, self.name(240))
        self.assertLess(scale, 1)
        self.assertLessEqual(tab.x + tab.width, box.x + box.width + 10 - 4)
        right_ring = Rect(200, 230, 128, 128)
        tab, origin, scale = DialogueLayout.skin_tab(SPEC, box, right_ring, 2, self.name(240))
        self.assertLess(scale, 1)
        self.assertLessEqual(tab.x + tab.width, right_ring.x + 6 + 1e-9)            # (off the ring)
        self.assertGreaterEqual(tab.x, box.x - 10 + 4 - 1e-9)                        # (on the bubble)
        self.assertGreaterEqual(origin[0], tab.x)

    def test_the_tab_comes_in_ahead_of_its_name(self):
        """Owner, 2026-11-20: a new speaker's name showed over the backdrop before its tab, which waited for the box to
        finish growing. The tab comes in from when the box's strip is in place, faster than the name fades in."""
        try:
            from exp_runtime.desktop_dialogue import DialogueRenderer
        except ImportError as error:                    # (the player's pygame)
            self.skipTest(str(error))
        from exp_runtime.dialogue_animation import DialogueAnimation, DialoguePortrait
        motion = DialogueAnimation(20, portrait=DialoguePortrait(1, 2, 1, 0), changed=True, box_grow=True)
        start = motion.name_delay_ms
        for elapsed in range(start - 50, start + 400, 10):
            motion.elapsed_ms = elapsed
            self.assertGreaterEqual(DialogueRenderer.skin_tab_alpha(motion), motion.name_alpha)
        motion.elapsed_ms = start + DialogueRenderer.SKIN_TAB_FADE_MS
        self.assertEqual(DialogueRenderer.skin_tab_alpha(motion), 255)
        box = motion.box_rect(Rect(30, 300, 260, 70), Rect(0, 230, 128, 128))
        self.assertEqual((box.y, box.width), (300, 260))                # its top edge is in place from then on
        self.assertLess(box.height, 70)

    def test_text_wraps_around_the_ring_on_either_side(self):
        """Owner, 2026-11-20: the skin's ring is whole over the box, so each line clears its circle (a third line ran
        under it with CoD's two fixed insets); a narrator's ring is smaller (SKIN_NARRATION_RING) and its text with it."""
        import math
        from exp_runtime import dialogue
        from exp_runtime.fonts import TextStyle
        style, rect = TextStyle(11, 10), Rect(37, 304, 246, 80)
        x0, y0 = 37 - dialogue.COD_TYPING_PAD, 304 - dialogue.COD_TYPING_PAD + dialogue.COD_BASELINE_DROP
        for mode, portrait in ((1, Rect(-7, 225, 128, 128)), (2, Rect(199, 225, 128, 128))):
            insets = dialogue.skin_ring_insets(portrait, mode, rect, style, True)
            cx, cy = portrait.x + 64, portrait.y + 64
            for row, inset in enumerate(insets[:4]):
                top, bottom = y0 + 21 * row, y0 + 21 * row + 11
                # the line's end on the ring's side, against the circle at that row
                edge = x0 + inset if mode == 1 else x0 + rect.width + inset
                dy = 0 if top <= cy <= bottom else min(abs(top - cy), abs(bottom - cy))
                reach = math.sqrt(max(0, 64 ** 2 - dy ** 2))
                self.assertGreaterEqual(abs(edge - cx), reach if reach else 0, (mode, row))
            self.assertNotEqual(insets[2], 0)                       # the third line clears the ring too
            self.assertEqual(insets[4], 0)                          # below it, full width
            narration = dialogue.skin_ring_insets(portrait, mode, rect, style, True, 64 * dialogue.SKIN_NARRATION_RING)
            self.assertLess(abs(narration[2]), abs(insets[2]))
            # A square frame (`portrait_window`, User Test's): every line beside it clears the whole square, its lower corners
            # included, where a circle lets the line in; below it, full width as before.
            square = dialogue.skin_ring_insets(portrait, mode, rect, style, True, square=True)
            for row, inset in enumerate(square[:4]):
                edge = x0 + inset if mode == 1 else x0 + rect.width + inset
                if inset:
                    self.assertGreaterEqual(abs(edge - cx), 64, (mode, row))
            self.assertGreater(abs(square[2]), abs(insets[2]))       # the row by its lower part: in further
            self.assertEqual([bool(n) for n in square], [bool(n) for n in insets])

    def test_the_faces_are_romic_bold_and_narration_slanted(self):
        self.assertEqual((SKIN_BODY, SKIN_NAME, SKIN_NARRATION), ('CHRomicBold16', 'CHRomicBold18', 'CHRomicBoldItalic16'))


class SkinTextSizeTests(unittest.TestCase):
    """Owner, 2026-12-28: Text Size changes an add-on's look too."""

    def layout(self):
        from dataclasses import replace
        from exp_runtime import text_size
        from test_label_layout import authored_dialogue
        layout = authored_dialogue(outline=True)
        plain, layout.skin = layout.font, lambda: SPEC

        def font(name):
            own, scale = text_size.split_name(name)
            face = plain(own)
            return face if scale == 1 else replace(face, glyphs={
                code: replace(g, width=g.width * scale, height=g.height * scale, advance=g.advance * scale)
                for code, g in face.glyphs.items()})
        layout.font = font
        layout.sized = lambda name, scale: (text_size.sized_name(name, scale), scale)
        return layout

    def pages(self, layout, scale, mode):
        details = dict(text='a line of speech that goes on for a while ' * 6, speaker='' if mode == 4 else 'Claire',
                       presentation_mode=mode, theme=1, emphasis_theme=1)
        found, at = [], 0
        while at < len(details['text'].rstrip()):
            found.append(layout.page(details, at, text_scale=scale))
            self.assertGreater(found[-1].end, at)
            at = found[-1].end
        return found

    def test_a_skins_lines_are_drawn_at_the_size_clear_of_its_ring(self):
        from unittest.mock import patch
        with patch('exp_runtime.vector_text.cap_height', lambda font: getattr(font, 'cap_height', None)):
            layout, first = self.layout(), {}
            for mode in (1, 2, 3, 4):
                for scale in (.85, 1, 1.2, 1.4):
                    page = first[mode, scale] = self.pages(layout, scale, mode)[0]
                    self.assertEqual(page.text_scale, scale)
                    self.assertTrue(page.body_font.startswith(SKIN_NARRATION if mode == 4 else SKIN_BODY))
                    self.assertEqual(page.body_font.endswith(f'*{scale}'), scale != 1)
                    if page.portrait is None:
                        continue
                    cx, cy = page.portrait.x + page.portrait.width / 2, page.portrait.y + page.portrait.height / 2
                    for g in page.body.glyphs:
                        x, y = page.body_origin[0] + g.x, page.body_origin[1] + g.y
                        near = min(max(cx, x), x + g.glyph.width), min(max(cy, y), y + g.glyph.height)
                        self.assertGreater((near[0] - cx) ** 2 + (near[1] - cy) ** 2, 62 ** 2, (mode, scale))
            for mode in (1, 2, 3):                              # (larger text: a taller bubble, growing upward)
                self.assertLess(first[mode, 1.4].box.y, first[mode, 1].box.y)

    def test_a_larger_narration_keeps_its_frame_off_the_bottom_bar(self):
        from exp_runtime.dialogue import NARRATOR_BOTTOM, skin_foot
        from unittest.mock import patch
        self.assertEqual([skin_foot(None), skin_foot({}), skin_foot(SPEC)], [0, 0, 10])
        with patch('exp_runtime.vector_text.cap_height', lambda font: getattr(font, 'cap_height', None)):
            layout = self.layout()
            layout.resources.library.game_id = 'cod'
            for page in self.pages(layout, 1.4, 4):
                self.assertLessEqual(page.box.y + page.box.height + 10, NARRATOR_BOTTOM)


class SkinOptionTests(unittest.TestCase):
    """Optional spec parts (docs/ADDONS.md "Skins"; High School Story's skin, owner 2026-11-30): `tab.align: start` puts the
    name at the box's left (past a left ring); `outlines` gives a face its own fill and a white edge."""

    def test_a_start_aligned_tab_sits_at_the_box_left(self):
        spec = dict(SPEC, tab=dict(SPEC['tab'], align='start'))
        box = Rect(30, 300, 260, 70)
        name = SimpleNamespace(width=80, ink_bounds=(0, 2, 80, 14))
        for mode, ring in ((2, Rect(200, 230, 128, 128)), (3, None)):
            tab, _, scale = DialogueLayout.skin_tab(spec, box, ring, mode, name)
            self.assertEqual((tab.x, scale), (box.x - 10 + 12, 1), mode)
        # (a left ring, High School Story's player, would cover the box's left end: the tab sits past it; owner,
        # 2026-12-01, on the g54)
        tab, _, scale = DialogueLayout.skin_tab(spec, box, Rect(0, 230, 128, 128), 1, name)
        self.assertEqual((tab.x, scale), (128 - 6, 1))
        long = SimpleNamespace(width=200, ink_bounds=(0, 2, 200, 14))
        tab, _, scale = DialogueLayout.skin_tab(spec, box, Rect(200, 230, 128, 128), 2, long)
        self.assertLess(scale, 1)
        self.assertLessEqual(tab.x + tab.width, 206 + 1e-9)                  # (kept off the ring)

    def test_an_outlined_face_takes_its_fill_and_edge(self):
        try:
            from exp_runtime import vector_text
        except ImportError as error:                    # (the player's pygame)
            self.skipTest(str(error))
        from exp_runtime import addon_features as features
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        spec = dict(SPEC, fonts={'bold': 29190}, outlines={'bold': {'fill': [122, 26, 34], 'stroke': 0.16}})
        manifest = {'version': 1, 'game': 'shs', 'pack': 31650,
                    'skin': {'key': 'made', 'name': 'Made', 'spec': 29100, 'font_prefix': 'MADE'}}
        held = {features.FEATURES: json.dumps(manifest).encode(), 29100: json.dumps(spec).encode(), 29190: b'a face'}
        class Library:                                  # (the registry holds a library weakly)
            game_id, kind, addons = 'shs', 'apk', [dict(addon='made')]

            def addon_resource(self, addon, resource):
                return held.get(resource)
        library = Library()
        features.activate(library)
        from unittest.mock import patch
        with patch.object(vector_text, 'load_font', return_value='base'), \
                patch.object(vector_text, 'vector_font', return_value='face') as made:
            self.assertEqual(vector_text.skin_font(library, 'MADEBold18'), 'face')
            vector_text.skin_font(library, 'MADE16')                       # (a face without an outline: plain)
        self.assertEqual([(c.kwargs['fill'], c.kwargs['stroke']) for c in made.call_args_list],
                         [((122, 26, 34), 0.16)])                          # (no body face: the base font as it is)


class SlantTests(unittest.TestCase):
    def test_a_slanted_glyph_leans_right_above_its_baseline(self):
        import pygame
        from exp_runtime.vector_text import _slanted
        pygame.init()
        glyph = pygame.Surface((4, 10), pygame.SRCALPHA)
        glyph.fill((0, 0, 0, 0))
        glyph.fill((255, 0, 0, 255), (0, 0, 1, 10))                     # a vertical stroke at x 0
        out, shift = _slanted(glyph, 0.5, 8)                              # baseline at row 8
        lit = lambda y: next(x for x in range(out.get_width()) if out.get_at((x, y))[3])   # noqa: E731
        self.assertEqual(lit(0) - lit(8), 4)                              # 8 rows above: 4 pixels right
        self.assertLess(shift, 0)                                         # the rows below lean left of the pen
        self.assertEqual(out.get_height(), 10)


class CoveredGlyphTests(unittest.TestCase):
    def test_the_cmap_reader_knows_what_a_face_maps(self):
        import pygame
        from pathlib import Path
        from exp_runtime.vector_text import ttf_covered
        path = Path(pygame.__file__).parent / pygame.font.get_default_font()
        covered = ttf_covered(path.read_bytes())
        self.assertTrue({ord('A'), ord('/'), ord('&')} <= covered)
        self.assertIsNone(ttf_covered(b'not a font'))



class SequelSkinTests(unittest.TestCase):
    def test_the_sequels_spec_has_what_the_renderer_reads(self):
        """Secret in the Shadows UI (owner, 2026-11-24; tools/translate/ch2_dialogue_skin.py): the pieces Classic's skin
        has, its Roboto under its own prefix, the name in capitals in teal, its purple CONTINUE."""
        import importlib.util
        import sys
        from pathlib import Path
        if importlib.util.find_spec('PIL') is None:
            self.skipTest('Pillow is needed')
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
        import ch2_dialogue_skin as skin
        from exp_runtime.addon_features import game_table
        from exp_runtime.vector_text import SKIN_FONTS
        DIALOGUE_SKINS = game_table('cod', 'DIALOGUE_SKINS')
        spec = skin.spec()
        for key in ('speaker', 'narrator', 'tab', 'ring', 'disc', 'pill', 'slot', 'fonts', 'text', 'density', 'ui'):
            self.assertIn(key, spec)
        prefix = DIALOGUE_SKINS['shadows'][3]
        self.assertIn(prefix, SKIN_FONTS)
        self.assertTrue(all(name.startswith(prefix) for name in spec['font_names'].values()))
        self.assertEqual((spec['name_upper'], spec['name_colour'], spec['pill_label']), (True, [27, 245, 208], 'CONTINUE'))
        for key in ('panel', 'popup', 'row', 'row_lit', 'capsule', 'timer', 'close', 'colours'):
            self.assertIn(key, spec['ui'])
        box = skin.box_picture()
        self.assertEqual(box.width, skin.px(2 * skin.CAP + 2))           # (its caps, and a little middle to stretch)
        self.assertGreater(box.getpixel((box.width // 2, box.height // 2))[0], 200)     # (the cream paper in the middle)



class PortraitWindowTests(unittest.TestCase):
    """A skin whose frame is square (`portrait_window`, User Test's photo frame): the portrait fills that window, in it."""

    def setUp(self):
        import os
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop_dialogue import DialogueRenderer
        pygame.init()
        self.addCleanup(pygame.quit)
        self.pygame = pygame
        art = pygame.Surface((110, 240), pygame.SRCALPHA)
        art.fill((200, 0, 0, 255), (0, 0, 55, 240))              # left half red, right half clear: its facing shows
        renderer = object.__new__(DialogueRenderer)
        renderer.portrait_source = lambda asset: (art, (55, 120)) if asset == 30000 else None
        self.renderer = renderer

    def test_the_art_fills_the_windows_width_from_its_top_cut_to_a_square(self):
        window = self.renderer.window_portrait(30000, False, 256, {'portrait_window': 96})
        self.assertEqual(window.get_size(), (192, 192))           # 96 of the ring's 128 units, 256 pixels across
        self.assertEqual(tuple(window.get_at((10, 5)))[:3], (200, 0, 0))
        self.assertEqual(window.get_at((180, 5))[3], 0)
        flipped = self.renderer.window_portrait(30000, True, 256, {'portrait_window': 96})
        self.assertEqual(tuple(flipped.get_at((180, 5)))[:3], (200, 0, 0))

    def test_other_skins_and_missing_art_keep_cods_ring(self):
        for skin in (None, {}, {'portrait_window': 0}, {'portrait_window': 200}, {'portrait_window': 'big'}):
            self.assertIsNone(self.renderer.window_portrait(30000, False, 256, skin), skin)
        self.assertIsNone(self.renderer.window_portrait(30001, False, 256, {'portrait_window': 96}))


class SkinSwitchTests(unittest.TestCase):
    """Story UI switched while a line is up (owner, 2026-11-27, Shadows -> Classic: "Parameter 'height' is invalid"): the
    skins' pictures share numbers, so the renderer's kept art is the skin's it was cut for."""

    def test_kept_art_is_sized_on_a_host_whose_surfaces_have_no_pitch(self):
        """The iOS host's surfaces have no get_pitch: keeping a box stopped every skinned frame on the iPad (2026-12-02).
        Its size is then 4 bytes a pixel, and the budget still drops the oldest."""
        from types import SimpleNamespace
        from exp_runtime.desktop_dialogue import DialogueRenderer
        renderer = object.__new__(DialogueRenderer)
        renderer._skin_art = {}
        box = lambda w, h: SimpleNamespace(get_width=lambda: w, get_height=lambda: h)        # noqa: E731
        renderer.keep_skin_art((29101, None), box(100, 100))                 # (a picture itself: always kept)
        renderer.keep_skin_art((29101, 1), box(2048, 2048))
        renderer.keep_skin_art((29101, 2), box(2048, 2048))                  # 16 MB each: over 24 MB, the older goes
        self.assertEqual(list(renderer._skin_art), [(29101, None), (29101, 2)])

    def test_a_switched_skin_drops_the_others_kept_art(self):
        from exp_runtime.desktop_dialogue import DialogueRenderer
        renderer = object.__new__(DialogueRenderer)
        renderer._skin_art = {}
        renderer.take_skin(dict(SPEC, addon='ch2'))
        renderer._skin_art[29101, None] = 'the sequel\'s box'
        renderer.take_skin(None)                                  # (a page with no skin keeps it)
        renderer.take_skin(dict(SPEC, addon='ch2'))
        self.assertIn((29101, None), renderer._skin_art)
        renderer.take_skin(dict(SPEC, addon='chc'))
        self.assertEqual(renderer._skin_art, {})
        self.assertEqual(renderer.skin['addon'], 'chc')

    def test_kept_boxes_stay_within_the_budget_and_the_pictures_stay(self):
        # (g54, 2026-11-27: a box kept at every size and fade it grew through, 88 MB by User Test's tenth round)
        import pygame
        from exp_runtime.desktop_dialogue import DialogueRenderer
        renderer = object.__new__(DialogueRenderer)
        renderer._skin_art = {}
        renderer.keep_skin_art((29101, None), pygame.Surface((400, 300), pygame.SRCALPHA))
        for height in range(100, 400):
            renderer.keep_skin_art(('box', 29101, 1000, height, 255, 1), pygame.Surface((1000, height), pygame.SRCALPHA))
        held = sum(s.get_pitch() * s.get_height() for s in renderer._skin_art.values())
        self.assertLessEqual(held, DialogueRenderer.SKIN_ART_BUDGET)
        self.assertIn((29101, None), renderer._skin_art)                    # (the picture boxes are cut from)
        self.assertIn(('box', 29101, 1000, 399, 255, 1), renderer._skin_art)   # (the newest)
        self.assertNotIn(('box', 29101, 1000, 100, 255, 1), renderer._skin_art)

if __name__ == '__main__':
    unittest.main()
