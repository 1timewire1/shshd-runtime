"""Authored backend contracts: geometry, masks, immutable frames and imports."""
from io import BytesIO
import json
import os
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
if importlib.util.find_spec('pygame'):
    import pygame
from PIL import Image

from exp_runtime.platforms import drawing as d


class NativeDrawingTests(unittest.TestCase):
    def test_perspective_projection_preserves_corners_clipping_alpha_and_cache(self):
        from types import SimpleNamespace
        from exp_runtime import graphics
        from exp_runtime.projection import draw_quad, inverse_quad
        previous = graphics.install(SimpleNamespace(draw=d.Draw))
        self.addCleanup(graphics.install, previous)
        points = ((2, 5), (27, 1), (30, 28), (4, 24))
        a, b, c, e, f, g, h, i = inverse_quad(points)
        for (x, y), (u, v) in zip(points, ((0, 0), (1, 0), (1, 1), (0, 1))):
            self.assertAlmostEqual((a*x + b*y + c) / (h*x + i*y + 1), u)
            self.assertAlmostEqual((e*x + f*y + g) / (h*x + i*y + 1), v)
        self.assertIsNone(inverse_quad(((0, 0), (0, 0), (1, 1), (1, 1))))
        source = d.Surface.from_pixels(Image.new('RGBA', (4, 6), (240, 10, 20, 255)))
        source.fill((10, 230, 20), (0, 0, 4, 2))
        source.fill((20, 10, 220), (2, 4, 2, 2))
        source.set_alpha(128)
        encoder = d.FrameEncoder()
        for _ in range(2):
            target = d.Surface((32, 32)); target.fill((0, 0, 0))
            target.set_clip((4, 4, 25, 25))
            draw_quad(target, source, points)
            pixels = d.raster(target.snapshot())
            self.assertEqual(pixels.getpixel((3, 6)), (0, 0, 0, 255))
            self.assertEqual(pixels.getpixel((8, 6)), (5, 115, 10, 255))
            self.assertEqual(pixels.getpixel((9, 20)), (120, 5, 10, 255))
            self.assertEqual(pixels.getpixel((25, 24)), (10, 5, 110, 255))
            packet = encoder.encode(target)
            self.assertEqual(sum('png' in node for node in packet['nodes']), int(_ == 0))

    def test_batched_projection_preserves_scanlines_clipping_alpha_and_source_cache(self):
        from types import SimpleNamespace
        from exp_runtime import graphics
        previous = graphics.install(SimpleNamespace(draw=d.Draw, transform=d.Transform))
        self.addCleanup(graphics.install, previous)
        source = d.Surface.from_pixels(Image.new('RGBA', (8, 6), (240, 10, 20, 128)))
        source.fill((20, 200, 100, 255), (0, 0, 4, 2))
        encoder = d.FrameEncoder()
        for frame in range(20):
            points = ((-2.5, 3.5), (17.5, 3.5), (23.5 + frame, 18.5), (4.5, 18.5))
            fast, reference = d.Surface((32, 32)), d.Surface((32, 32))
            for target in (fast, reference):
                target.fill((10, 20, 30))
                target.set_clip((2, 2, 25, 26))
            graphics.project_quad(fast, source, points)
            with patch.object(d.Draw, 'textured_rows', None):
                graphics.project_quad(reference, source, points)
            self.assertEqual(d.raster(fast.snapshot()).tobytes(), d.raster(reference.snapshot()).tobytes())
            packet = encoder.encode(fast)
            self.assertLessEqual(len(packet['nodes']), 2 if frame else 3)
            if frame:
                self.assertFalse(any('png' in node for node in packet['nodes']))

    def test_shared_text_preserves_one_baseline_at_half_pixel_origins(self):
        from types import SimpleNamespace
        from exp_runtime.desktop_text import BitmapTextRenderer
        from exp_runtime.fonts import BitmapFont, Glyph, TextStyle, layout_text
        font = BitmapFont('Authored', 10, 10, 'none', {
            ord('A'): Glyph(ord('A'), 0, 0, 1, 6, 0, 0, 3),
            ord('i'): Glyph(ord('i'), 0, 0, 1, 7, 0, -1, 3)}, {})
        renderer = BitmapTextRenderer.__new__(BitmapTextRenderer)
        renderer.font = lambda _: font
        renderer._glyph = lambda name, glyph, scale: (chr(glyph.glyph.code), 0, 0)
        placed = []
        surface = SimpleNamespace(blit=lambda image, point: placed.append((image, point)))
        text = layout_text(font, 'AiAi', 100, TextStyle(10))
        for origin in (-2.5, 0, 3.5, 4.5, 12.5):
            placed.clear()
            renderer.draw_layout(surface, 'Authored', text, origin, origin)
            self.assertEqual(len({y + font.glyph(char).height for char, (x, y) in placed}), 1)
            self.assertEqual([x - placed[0][1][0] for _, (x, y) in placed], [0, 3, 6, 9])

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_integer_geometry_matches_desktop_hit_regions(self):
        for values in ((0, 0, 320, 480), (-12.6, 9.8, 71.1, 33.9), (1, 5, 6, 7)):
            rect, native = pygame.Rect(values), d.Rect(values)
            for method, args in (('move', (-2.9, 1.7)), ('inflate', (-7, 5)), ('clip', ((10, 9, 20, 11),)),
                                 ('unionall', ([(10, -30, 10, 20), (-2, 10, 30, 50)],)), ('copy', ())):
                with self.subTest(values=values, method=method):
                    self.assertEqual(tuple(getattr(native, method)(*args)), tuple(getattr(rect, method)(*args)))
            self.assertEqual(native.center, rect.center)
            for point in ((0, 0), (1, 5), (319, 479), (320, 480)):
                self.assertEqual(native.collidepoint(point), rect.collidepoint(point))
        for x in (-2.5, -.5, .5, 1.5, 2.5):
            pg = pygame.Surface((7, 11)).get_rect(center=(x, x))
            own = d.Surface((7, 11)).get_rect(center=(x, x))
            self.assertEqual(tuple(own), tuple(pg), x)

    def test_copies_and_blits_capture_the_image_before_subsequent_writes(self):
        source = d.Surface((2, 2), d.SRCALPHA)
        source.fill((255, 0, 0, 255))
        saved = source.copy()
        target = d.Surface((4, 2))
        target.blit(source, (0, 0))
        source.fill((0, 255, 0, 255))
        target.blit(source, (2, 0))
        image = d.raster(target.snapshot())
        self.assertEqual(image.getpixel((0, 0)), (255, 0, 0, 255))
        self.assertEqual(image.getpixel((3, 1)), (0, 255, 0, 255))
        self.assertEqual(d.raster(saved.snapshot()).getpixel((0, 0)), (255, 0, 0, 255))

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_alpha_modulation_and_timer_mask_match_desktop_bytes(self):
        pixels = bytes(range(256)) * 4
        desktop = pygame.image.frombytes(pixels, (16, 16), 'RGBA')
        mobile = d.ImageAPI.frombytes(pixels, (16, 16), 'RGBA')
        for color in ((255, 255, 255, 255), (50, 128, 201, 3)):
            pg, own = desktop.copy(), mobile.copy()
            pg.fill(color, special_flags=pygame.BLEND_RGBA_MULT)
            own.fill(color, special_flags=d.BLEND_RGBA_MULT)
            self.assertEqual(d.ImageAPI.tobytes(own, 'RGBA'), pygame.image.tobytes(pg, 'RGBA'))
        mask = d.Surface((16, 16), d.SRCALPHA)
        d.Draw.polygon(mask, (255, 255, 255), ((8, 8), (8, 0), (15, 0), (15, 8)))
        mobile.blit(mask, (0, 0), special_flags=d.BLEND_RGBA_MULT)
        self.assertEqual(d.raster(mobile.snapshot()).getpixel((0, 15)), (0, 0, 0, 0))

    def test_whole_surface_fade_is_a_host_alpha_blit(self):
        """graphics.faded's multiply by white over a whole surface: the host's alpha on a blit, not a Python raster
        (every glyph and button of an HD fade, every frame), within SDL's rounding of pygame's bytes."""
        pixels = bytes(range(256)) * 4
        desktop = pygame.image.frombytes(pixels, (16, 16), 'RGBA')
        mobile = d.ImageAPI.frombytes(pixels, (16, 16), 'RGBA')
        pg, own = desktop.copy(), mobile.copy()
        pg.fill((255, 255, 255, 128), special_flags=pygame.BLEND_RGBA_MULT)
        with patch.object(d.Surface, '_blend_into', side_effect=AssertionError('rasterised in Python')):
            own.fill((255, 255, 255, 128), special_flags=d.BLEND_RGBA_MULT)
        self.assertEqual([(op['kind'], op['alpha']) for op in own.snapshot().ops], [('blit', 128)])
        self.assertEqual(d.ImageAPI.tobytes(mobile, 'RGBA'), pixels)          # the source keeps its pixels
        got, want = d.ImageAPI.tobytes(own, 'RGBA'), pygame.image.tobytes(pg, 'RGBA')
        for index in range(0, len(got), 4):
            self.assertLessEqual(abs(got[index + 3] - want[index + 3]), 1)
            if got[index + 3] and want[index + 3]:
                self.assertEqual(got[index:index + 3], want[index:index + 3])

    def test_a_window_covered_in_pieces_each_frame_keeps_only_that_frames_drawing(self):
        """present_frame draws the art beside the frame in strips, then the frame: no one fill covers the window, but
        together they do. Without dropping what they hide, the window kept every frame's drawing and the host drew it
        all each frame (the owner's iPad: slower each frame until iOS stopped the app at its memory limit)."""
        art = d.Surface((768, 992)); art.fill((30, 40, 50))
        frame = d.Surface((744, 992)); frame.fill((200, 10, 10))
        window = d.Surface((768, 992))
        encoder = d.FrameEncoder()
        for _ in range(50):
            for strip in (d.Rect(0, 0, 12, 992), d.Rect(756, 0, 12, 992)):
                window.blit(art, strip, strip)                  # a subsurface of an opaque surface is opaque
            window.blit(frame, (12, 0))
            encoder.encode(window)
        self.assertEqual(len(window._ops), 3)
        window.blit(d.Surface((10, 10), d.SRCALPHA), (0, 0))   # see-through: kept on top, nothing dropped
        window.fill((0, 0, 0), (0, 0, 768, 500))                # half: the window is not covered by it alone
        self.assertEqual(len(window._ops), 4)                   # (the see-through blit under it goes)
        pixels = d.raster(window.snapshot())
        self.assertEqual(pixels.getpixel((5, 600)), (30, 40, 50, 255))
        self.assertEqual(pixels.getpixel((400, 600)), (200, 10, 10, 255))
        self.assertEqual(pixels.getpixel((400, 100)), (0, 0, 0, 255))

    def test_the_ios_backend_names_every_constant_the_shared_code_reads(self):
        """The shared code reads pygame's names through graphics; the iOS backend must define each (F11's full screen,
        added for computers, stopped the iPad's name entry: 'Backend' object has no attribute 'K_F11', 2026-12-02)."""
        import re
        root = Path(__file__).resolve().parents[1] / 'packages'
        used = {}
        for path in list((root / 'player' / 'src' / 'exp_runtime').rglob('*.py')) + list((root / 'shs' / 'src').rglob('*.py')) \
                + list((root / 'cod' / 'src').rglob('*.py')):
            if path.name in ('android.py', 'sdl_audio.py', 'drawing.py') or 'creator' in path.parts:
                continue
            text = path.read_text(encoding='utf-8')
            if 'graphics as pygame' in text:
                for name in re.findall(r'\bpygame\.([A-Z][A-Z0-9_]+)\b', text):
                    used.setdefault(name, path.name)
        self.assertIn('K_F11', used)
        self.assertEqual({name: where for name, where in used.items() if not hasattr(d.Backend, name)}, {})

    def test_convert_makes_a_see_through_picture_opaque_so_its_view_covers_a_canvas(self):
        """pygame's convert() drops per-pixel alpha; here it returned the picture as it was. A Claire Hart round composes
        its scene (art with see-through pixels) and converts it, then blits a scaled view over its canvas each frame and
        its HUD on top: the view never counted as a cover, so the canvas kept every frame's HUD (the iPad, 2026-12-02:
        over a second a frame within half a minute)."""
        pixels = Image.new('RGBA', (100, 80), (10, 20, 30, 255))
        pixels.paste((0, 0, 0, 0), (0, 0, 5, 5))                                 # (a few see-through pixels)
        scene = d.Surface.from_pixels(pixels)                                     # (as a loaded picture)
        self.assertFalse(scene.opaque)
        composed = scene.convert()
        self.assertTrue(composed.opaque)
        self.assertEqual(d.raster(composed.snapshot()).getpixel((1, 1)), (0, 0, 0, 255))      # (black, as SDL's)
        self.assertEqual(d.raster(composed.snapshot()).getpixel((50, 50)), (10, 20, 30, 255))
        canvas = d.Surface((60, 40))
        hud = d.Surface((7, 15), d.SRCALPHA); hud.fill((255, 255, 255, 255))
        for _ in range(100):
            canvas.blit(d.Transform.smoothscale(composed, (120, 96)), (-30, -20))
            canvas.blit(hud, (3, 3))
        self.assertEqual(len(canvas._ops), 2)

    def test_subsurface_reads_of_an_image_reuse_one_node(self):
        """A font sheet's glyph read through a subsurface every frame is one node (one PNG for the host)."""
        sheet = d.Surface.from_pixels(Image.new('RGBA', (8, 8), (1, 2, 3, 255)))
        glyph = sheet.subsurface((2, 2, 3, 3)).snapshot()
        self.assertIs(sheet.subsurface((2, 2, 3, 3)).snapshot(), glyph)
        self.assertIsNot(sheet.subsurface((2, 2, 3, 4)).snapshot(), glyph)
        encoder, canvas = d.FrameEncoder(), d.Surface((16, 16))
        sent = []
        for _ in range(3):
            canvas.fill((0, 0, 0))
            canvas.blit(sheet.subsurface((2, 2, 3, 3)), (4, 4))
            sent.append([node for node in encoder.encode(canvas)['nodes'] if 'png' in node])
        self.assertEqual([len(nodes) for nodes in sent], [1, 0, 0])

    def test_a_layer_drawn_the_same_again_is_not_sent_again(self):
        """The shared app redraws every layer each frame: a layer with last frame's ops over the same sources is sent as
        last frame's node, so the host rasters only what changed (an idle menu: nothing)."""
        encoder, image = d.FrameEncoder(), d.Surface.from_pixels(Image.new('RGBA', (4, 4), (9, 8, 7, 255)))

        def draw(x):
            layer = d.Surface((32, 32), d.SRCALPHA)
            layer.blit(image, (x, 0))
            canvas = d.Surface((64, 64))
            canvas.blit(d.Transform.smoothscale(layer, (64, 64)), (0, 0))
            return encoder.encode(canvas)

        first, again, moved = draw(1), draw(1), draw(2)
        self.assertEqual(len(first['nodes']), 4)                            # the image, the layer, its scale, the canvas
        self.assertEqual((again['nodes'], again['release'], again['root']), ([], [], first['root']))
        self.assertEqual(len(moved['nodes']), 3)                            # the image stays
        self.assertNotEqual(moved['root'], first['root'])
        self.assertEqual(len(moved['release']), 3)

    def test_an_atlas_frame_read_each_frame_is_one_image(self):
        """`image.frombytes` of the same bytes (an atlas frame the side panels cut every frame) is one node."""
        pixels = bytes(range(64))
        first, second = d.ImageAPI.frombytes(pixels, (4, 4), 'RGBA'), d.ImageAPI.frombytes(pixels, (4, 4), 'RGBA')
        self.assertIs(first.snapshot(), second.snapshot())
        second.fill((0, 0, 0, 255))
        self.assertEqual(d.ImageAPI.tobytes(first, 'RGBA'), pixels)        # a copy each: drawing on one leaves the rest
        other = bytes(bytearray(pixels))                                    # equal bytes, another object
        self.assertIsNot(d.ImageAPI.frombytes(other, (4, 4), 'RGBA').snapshot(), first.snapshot())

    def test_two_threads_share_the_kept_pictures(self):
        """Audit PLAT-06: the previews' worker and the frame change these caches at once; a clash stopped the app."""
        import sys
        from threading import Thread
        saved = dict(d.ImageAPI._from_bytes), d.ImageAPI._from_bytes_held
        d.ImageAPI._from_bytes.clear()
        d.ImageAPI._from_bytes_held = 0
        interval, errors = sys.getswitchinterval(), []
        shared = [bytes(bytearray([number] * 16)) for number in range(12)]
        sheet = d.ImageAPI.frombytes(bytes(40 * 40 * 4), (40, 40), 'RGBA')

        def work(offset):
            try:
                for turn in range(1500):
                    d.ImageAPI.frombytes(shared[(turn + offset) % 12], (2, 2), 'RGBA')
                    d.ImageAPI.frombytes(bytes(bytearray(16)), (2, 2), 'RGBA')
                    x, y = divmod((turn + offset) % 1200, 38)
                    sheet.subsurface((x, y, 2, 2)).snapshot()
            except (KeyError, RuntimeError) as error:
                errors.append(error)
        try:
            sys.setswitchinterval(1e-5)
            with patch.object(d.ImageAPI, 'FROM_BYTES_ENTRIES', 8):
                threads = [Thread(target=work, args=(offset,)) for offset in (0, 7)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
            self.assertEqual(errors, [])
            self.assertEqual(d.ImageAPI._from_bytes_held, sum(len(data) for data, _ in d.ImageAPI._from_bytes.values()))
        finally:
            sys.setswitchinterval(interval)
            d.ImageAPI._from_bytes.clear()
            d.ImageAPI._from_bytes.update(saved[0])
            d.ImageAPI._from_bytes_held = saved[1]

    def test_a_rendered_text_dimmed_by_one_caller_is_whole_for_the_next(self):
        """Audit PLAT-16: every caller got the one kept surface, so a name typed over its own hint stayed as faint."""
        from native_host_fonts import FontHost
        font = d.PlatformFont(FontHost(), None, 20)
        hint = font.render('Zoe', True, (0, 0, 0))
        hint.set_alpha(110)
        typed = font.render('Zoe', True, (0, 0, 0))
        self.assertIsNot(typed, hint)
        self.assertEqual(typed.get_alpha(), 255)
        self.assertIs(typed.snapshot(), font.render('Zoe', True, (0, 0, 0)).snapshot())      # (one picture all the same)

    def test_pixels_made_fresh_each_time_do_not_pile_up(self):
        """A title card's atlases come as new bytes for each preview: the kept surfaces stay within FROM_BYTES_HELD
        (a first-time grid held ~1 GB on the iPad), and the frame read every frame is still one image."""
        saved = dict(d.ImageAPI._from_bytes), d.ImageAPI._from_bytes_held
        d.ImageAPI._from_bytes.clear()
        d.ImageAPI._from_bytes_held = 0
        try:
            bar = bytes(64)
            for _ in range(40):
                d.ImageAPI.frombytes(bytes(1024 * 1024 * 4), (1024, 1024), 'RGBA')        # 4 MB, never asked again
                d.ImageAPI.frombytes(bar, (4, 4), 'RGBA')
            held = sum(len(data) for data, _surface in d.ImageAPI._from_bytes.values())
            self.assertEqual(held, d.ImageAPI._from_bytes_held)
            self.assertLessEqual(held, d.ImageAPI.FROM_BYTES_HELD)
            first, second = d.ImageAPI.frombytes(bar, (4, 4), 'RGBA'), d.ImageAPI.frombytes(bar, (4, 4), 'RGBA')
            self.assertIs(first.snapshot(), second.snapshot())
        finally:
            d.ImageAPI._from_bytes.clear()
            d.ImageAPI._from_bytes.update(saved[0])
            d.ImageAPI._from_bytes_held = saved[1]

    def test_the_pause_sepia_is_the_hosts_matrix_with_pillows_rounding(self):
        """The HD pause overlay's 12-value sepia goes to the host's color_matrix (offsets, rounded as Pillow's convert),
        not a Python pass over the whole frame when the menu opens."""
        from exp_runtime.desktop_pause_hd import SEPIA
        source = Image.frombytes('RGB', (16, 16), bytes(range(256)) * 3)
        frame = d.Surface.from_pixels(source)
        tinted = d.Transform.color_matrix(frame, SEPIA)
        op = tinted.snapshot().ops[0]
        self.assertEqual((op['kind'], len(op['matrix']), len(op['offset'])), ('color_matrix', 3, 3))
        self.assertTrue(tinted.opaque)
        self.assertEqual(d.ImageAPI.tobytes(tinted, 'RGB'), source.convert('RGB', SEPIA).tobytes())

    def test_frame_graph_releases_transients_and_reuses_cached_images(self):
        encoder = d.FrameEncoder()
        canvas = d.Surface((320, 480))
        image = d.Surface.from_pixels(Image.new('RGBA', (2, 2), (100, 120, 140, 255)))
        cached = image.snapshot().identifier
        for i in range(100):
            canvas.fill((0, 0, 0))
            canvas.blit(image, (i, 0))
            packet = json.loads(json.dumps(encoder.encode(canvas)))
            self.assertEqual(len(encoder.previous), 2)
            if i:
                self.assertEqual(len(packet['release']), 1)
                self.assertNotIn(cached, [n['id'] for n in packet['nodes']])
        canvas.blit(d.Transform.scale(image, (320, 480)), (0, 0))
        encoder.encode(canvas)
        self.assertLessEqual(len(encoder.previous), 3)

    def test_a_piece_of_a_faded_surface_is_drawn_faded(self):
        """SDL draws `area` of a surface with that surface's whole-surface alpha: the dialogue's name plate, hidden
        (alpha 0) while the speaker changes, showed the next name at once on iOS."""
        plate = d.Surface.from_pixels(Image.new('RGBA', (20, 10), (200, 50, 50, 255)))
        canvas = d.Surface((30, 20))
        canvas.fill((0, 0, 255))
        plate.set_alpha(0)
        canvas.blit(plate, (5, 5), (0, 0, 10, 10))
        self.assertEqual(d.raster(canvas.snapshot()).getpixel((8, 8)), (0, 0, 255, 255))
        plate.set_alpha(128)
        canvas.blit(plate, (5, 5), (0, 0, 10, 10))
        red, _, blue, _ = d.raster(canvas.snapshot()).getpixel((8, 8))
        self.assertTrue(90 <= red <= 110 and blue < 200)        # half of it, over the blue

    def test_how_see_through_a_surface_is_comes_from_what_it_is_made_of(self):
        """desktop.opaque_enough asked this of the story's background each frame of a location change or pan: a stretch
        or a piece of a picture is told without drawing it; anything else is drawn once."""
        art = d.Surface.from_pixels(Image.new('RGBA', (40, 30), (10, 20, 30, 252)))
        piece = art.subsurface((5, 5, 20, 10))
        with patch.object(d, 'raster', side_effect=AssertionError('drawn')):
            self.assertEqual(d.Transform.smoothscale(art, (80, 60)).min_alpha(250), 252)
            self.assertEqual(d.Transform.smoothscale(piece, (80, 60)).min_alpha(250), 252)
        faint = d.Surface((10, 10), d.SRCALPHA)
        faint.fill((0, 0, 0, 0))
        faint.fill((1, 2, 3, 200), (0, 0, 10, 5))
        self.assertEqual(faint.min_alpha(250), 0)                 # the clear half
        self.assertEqual(d.Surface((4, 4)).min_alpha(), 255)

    def test_an_unchanged_layer_is_not_gone_through_again(self):
        """A layer left as it was (the same node) is passed over: building its key each frame cost the choice screen
        30 ms on a PC. What it draws from stays held, a changed layer is sent, and another encoder sends it all."""
        glyph = d.Surface.from_pixels(Image.new('RGBA', (3, 3), (9, 9, 9, 255)))
        text = d.Surface((40, 20), d.SRCALPHA)
        for x in range(0, 36, 4):
            text.blit(glyph, (x, 2))
        window = d.Surface((64, 64))
        encoder = d.FrameEncoder()
        def frame(y):
            window.fill((0, 0, 0))
            window.blit(text, (4, y))
            return encoder.encode(window)
        first = frame(10)
        self.assertEqual({n['id'] for n in first['nodes'] if 'png' in n}, {glyph.snapshot().identifier})
        calls = []
        real_repr = repr
        with patch('builtins.repr', side_effect=lambda value: calls.append(1) or real_repr(value)):
            second = frame(30)
        self.assertEqual(len(calls), 1)                         # the window only: the text layer was passed over
        self.assertEqual([n['id'] for n in second['nodes']], [second['root']])
        self.assertFalse({glyph.snapshot().identifier, text.snapshot().identifier} & set(second['release']))
        text.blit(glyph, (36, 2))                               # changed: a new node, sent
        third = frame(30)
        self.assertIn(text.snapshot().identifier, {n['id'] for n in third['nodes']} | {third['root']})
        fresh = d.FrameEncoder().encode(window)                 # another host knows nothing
        self.assertIn(glyph.snapshot().identifier, {n['id'] for n in fresh['nodes'] if 'png' in n})

    def test_an_additive_effect_blends_its_region_only_and_matches_the_whole(self):
        """The X360 puzzle adds sparks and a sheen into a see-through canvas (the host's add would turn its clear
        pixels black): the blend is worked out for the effect's region alone and put back as ops, not by drawing the
        whole canvas into a new picture each time, and comes out the same."""
        def scene(canvas):
            canvas.fill((0, 0, 0, 0))
            canvas.fill((40, 60, 200), (10, 10, 60, 40))
            jewel = d.Surface.from_pixels(Image.new('RGBA', (8, 8), (200, 30, 30, 200)))
            for x in range(10, 70, 9):
                canvas.blit(jewel, (x, 20))
            canvas.set_clip((0, 0, 50, 64))
            canvas.blit(jewel, (44, 40))
            canvas.set_clip(None)
        spark = d.Surface((10, 10))
        d.Draw.circle(spark, (90, 80, 70), (5, 5), 4)
        sheen = d.Surface((12, 64))
        sheen.fill((30, 30, 30))
        canvas = d.Surface((80, 64), d.SRCALPHA)
        scene(canvas)
        whole = d.raster(canvas.snapshot()).convert('RGBA')
        canvas.blit(spark, (14, 16), special_flags=d.BLEND_RGB_ADD)
        canvas.blit(spark, (60, 40), special_flags=d.BLEND_RGB_ADD)       # over clear pixels: they stay clear
        canvas.blit(sheen, (30, 0), special_flags=d.BLEND_RGB_ADD)
        self.assertIsNone(canvas._node)                                  # still ops, not one new picture
        for picture, at in ((spark, (14, 16)), (spark, (60, 40)), (sheen, (30, 0))):
            box = (*at, at[0] + picture.get_width(), at[1] + picture.get_height())
            whole.paste(d.blend(whole.crop(box), d.raster(picture.snapshot()).convert('RGBA'), d.BLEND_RGB_ADD), box)
        def visible(image):         # (SDL's add colours clear pixels it leaves clear: unseen, so not compared)
            return [pixel if pixel[3] else (0, 0, 0, 0) for pixel in image.getdata()]
        self.assertEqual(visible(d.raster(canvas.snapshot()).convert('RGBA')), visible(whole))

    def test_a_canvas_redrawn_in_parts_keeps_only_whats_on_it(self):
        """The BREW catch game keeps one canvas and each frame puts back its header (a see-through fill, then the
        frame's picture there) and its field (an opaque fill), then draws the sprites: what each fill covers goes, so
        the canvas holds a frame's worth of ops, not every frame's (2,800 after a few seconds, each drawn by the host
        every frame)."""
        backdrop = d.Surface.from_pixels(Image.new('RGBA', (60, 80), (10, 20, 30, 255)))
        sprite = d.Surface.from_pixels(Image.new('RGBA', (4, 4), (250, 200, 0, 255)))
        canvas = backdrop.copy()
        header, field = d.Rect(0, 0, 60, 20), d.Rect(5, 20, 50, 50)
        for frame in range(200):
            canvas.fill((0, 0, 0, 0), header)
            canvas.blit(backdrop, header, header)
            canvas.fill((40, 90, 40), field)
            canvas.blit(sprite, (6 + frame % 40, 30))
            canvas.blit(sprite, (10, 2))                               # the header's score
        self.assertLess(len(canvas._ops), 12)
        pixels = d.raster(canvas.snapshot())
        self.assertEqual(pixels.getpixel((6 + 199 % 40, 30)), (250, 200, 0, 255))     # this frame's sprite
        self.assertEqual(pixels.getpixel((6 + 198 % 40, 30)), (40, 90, 40, 255))      # not last frame's
        self.assertEqual(pixels.getpixel((10, 2)), (250, 200, 0, 255))
        self.assertEqual(pixels.getpixel((30, 10)), (10, 20, 30, 255))
        self.assertEqual(pixels.getpixel((2, 75)), (10, 20, 30, 255))                  # outside both parts

    def test_a_copied_piece_of_an_opaque_picture_still_covers_a_canvas(self):
        """HSS's bubble game cuts its background from an opaque picture (subsurface, copy) and blits it over its canvas
        each frame. The copy lost `opaque`, so the blit never covered the canvas and every frame's bubbles stayed under
        it: 3 fps on the iPad. A copy of a see-through picture's piece stays see-through."""
        picture = d.Surface.from_pixels(Image.new('RGBA', (50, 70), (10, 120, 200, 255))).convert()
        cover = picture.subsurface((5, 5, 40, 60)).copy()
        self.assertTrue(cover.opaque)
        see_through = d.Surface.from_pixels(Image.new('RGBA', (50, 70), (10, 120, 200, 128)))
        self.assertFalse(see_through.subsurface((0, 0, 10, 10)).copy().opaque)
        canvas = d.Surface((40, 60)).convert()
        sprite = d.Surface.from_pixels(Image.new('RGBA', (4, 4), (255, 0, 0, 128)))
        for frame in range(50):
            canvas.blit(cover, (0, 0))
            for i in range(5):
                canvas.blit(sprite, (i * 8, frame % 30))
        self.assertEqual(len(canvas._ops), 6)

    def test_an_animations_frames_are_sent_once_and_old_pictures_go_past_the_budget(self):
        """The X360 puzzle's gems cycle through their frames: a picture a frame stops showing stays on the host, so
        its PNG isn't sent (and decoded on the iPad) again when it comes round; past KEEP_PIXELS the least recently
        shown go."""
        encoder, canvas = d.FrameEncoder(), d.Surface((64, 64))
        frames = [d.Surface.from_pixels(Image.new('RGBA', (10, 10), (k * 40, 0, 0, 255))) for k in range(4)]
        sent = []
        for step in range(12):
            canvas.fill((0, 0, 0))
            canvas.blit(frames[step % 4], (5, 5))
            packet = json.loads(json.dumps(encoder.encode(canvas)))
            sent += [node['id'] for node in packet['nodes'] if 'png' in node]
            self.assertFalse({frame.snapshot().identifier for frame in frames} & set(packet['release']))
        self.assertEqual(sorted(sent), sorted(frame.snapshot().identifier for frame in frames))     # once each
        with patch.object(d.FrameEncoder, "KEEP_PIXELS", 250):     # room for two unshown 10 x 10 pictures
            canvas.fill((0, 0, 0))
            canvas.blit(frames[0], (5, 5))
            packet = encoder.encode(canvas)
            gone = {frames[k].snapshot().identifier for k in (1, 2, 3)} & set(packet['release'])
            self.assertEqual(len(gone), 1)                              # the least recently shown of the three
            self.assertIn(frames[1].snapshot().identifier, gone)
            self.assertNotIn(frames[0].snapshot().identifier, packet['release'])

    def test_animated_sprite_scaling_sends_commands_and_reuses_source_pixels(self):
        encoder = d.FrameEncoder()
        image = d.Surface.from_pixels(Image.new('RGBA', (80, 120), (70, 130, 190, 255)))
        canvas = d.Surface((320, 480))
        for frame in range(30):
            canvas.fill((0, 0, 0))
            scaled = d.Transform.smoothscale(image, (90 + frame, 130 + frame))
            canvas.blit(scaled, (10, 10))
            packet = encoder.encode(canvas)
            pngs = [node for node in packet['nodes'] if 'png' in node]
            self.assertEqual(len(pngs), 0 if frame else 1)
            self.assertEqual(d.raster(canvas.snapshot()).getpixel((20, 20)), (70, 130, 190, 255))
            self.assertLessEqual(len(encoder.previous), 3)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_rotation_bounds_preserve_desktop_sprite_centers(self):
        for size in ((61, 60), (10, 7), (128, 128)):
            pg, own = pygame.Surface(size), d.Surface(size)
            for angle in (0, 10, 45, 90, -167):
                for scale in (.5, 1, 1.3):
                    with self.subTest(size=size, angle=angle, scale=scale):
                        self.assertEqual(d.Transform.rotozoom(own, angle, scale).get_size(),
                                         pygame.transform.rotozoom(pg, angle, scale).get_size())
                self.assertEqual(d.Transform.rotate(own, angle).get_size(), pygame.transform.rotate(pg, angle).get_size())

    def test_ios_launcher_remembers_relative_locations_after_relocation(self):
        from exp_runtime import launcher
        with tempfile.TemporaryDirectory() as temporary, patch.object(launcher.sys, 'platform', 'ios'), \
                patch.object(launcher.Path, 'home', return_value=Path(temporary)):
            root = launcher.user_data_directory()
            library = root / 'libraries/imported/authored'
            launcher.remember_library(library, 'cod')
            record = json.loads((root / 'launcher.json').read_text())
            self.assertEqual(record['libraries']['cod'], 'libraries/imported/authored')
            self.assertEqual(launcher.default_library('cod'), library)
            self.assertEqual(launcher.default_library('shs'), root / 'libraries/shs')


if __name__ == '__main__':
    unittest.main()
