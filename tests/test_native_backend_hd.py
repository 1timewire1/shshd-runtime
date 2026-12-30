"""The native drawing backend's pygame features the HD and Cause of Death screens use (platforms/drawing.py): pygame's
subsurfaces, the five blends, Rect's positional attributes, the font module and interface sounds."""
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from exp_runtime.platforms import drawing
from exp_runtime.platforms.drawing import (BLEND_RGB_ADD, BLEND_RGB_MULT, BLEND_RGBA_MAX, BLEND_RGBA_MIN,
                                           BLEND_RGBA_MULT, SRCALPHA, Draw, FRect, Rect, Surface, raster)
from native_host_fonts import FontHost


def pixel(surface, point):
    return raster(surface.snapshot()).getpixel(point)


class SubsurfaceTests(unittest.TestCase):
    def test_a_subsurface_draws_into_its_parent_clipped_to_itself(self):
        # The HD dialogue renderer draws its 320-unit column into the frame-wide layer through one.
        wide = Surface((100, 50), SRCALPHA)
        column = wide.subsurface((20, 0, 60, 50))
        column.fill((255, 0, 0, 255), (0, 0, 10, 10))
        Draw.rect(column, (0, 255, 0, 255), (5, 20, 10, 10))
        column.blit(Surface((70, 5)), (50, 45))
        self.assertEqual(pixel(wide, (20, 0)), (255, 0, 0, 255))
        self.assertEqual(pixel(wide, (19, 0))[3], 0)
        self.assertEqual(pixel(wide, (26, 21)), (0, 255, 0, 255))
        self.assertEqual(pixel(wide, (79, 46)), (0, 0, 0, 255))
        self.assertEqual(pixel(wide, (80, 46))[3], 0)                       # clipped at the column's edge
        copy = column.copy()
        wide.fill((0, 0, 255, 255))
        self.assertEqual(pixel(copy, (0, 0)), (255, 0, 0, 255))             # a copy keeps what it read
        self.assertEqual(pixel(column, (0, 0)), (0, 0, 255, 255))           # the view follows its parent
        self.assertEqual(column.subsurface((10, 10, 5, 5)).copy().get_size(), (5, 5))


class BlendTests(unittest.TestCase):
    def setUp(self):
        self.base = Surface((4, 4), SRCALPHA)
        self.base.fill((200, 100, 50, 128))
        self.top = Surface((2, 2), SRCALPHA)
        self.top.fill((100, 200, 250, 255))

    def test_the_rgba_blends_combine_every_channel_where_the_source_lands(self):
        for flags, expected in ((BLEND_RGBA_MIN, (100, 100, 50, 128)), (BLEND_RGBA_MAX, (200, 200, 250, 255)),
                                (BLEND_RGBA_MULT, (79, 79, 49, 128))):   # SDL: (a * b + 255) >> 8
            with self.subTest(flags=flags):
                surface = self.base.copy()
                surface.blit(self.top, (1, 1), special_flags=flags)
                self.assertEqual(pixel(surface, (2, 2)), expected)
                self.assertEqual(pixel(surface, (0, 0)), (200, 100, 50, 128))

    def test_the_rgb_blends_keep_the_destinations_alpha(self):
        surface = self.base.copy()
        surface.blit(self.top, (0, 0), special_flags=BLEND_RGB_ADD)
        self.assertEqual(pixel(surface, (1, 1)), (255, 255, 255, 128))
        surface = self.base.copy()
        surface.fill((128, 128, 128), special_flags=BLEND_RGB_MULT)
        self.assertEqual(pixel(surface, (3, 3)), (100, 50, 25, 128))

    def test_an_opaque_surfaces_fades_go_to_the_host_as_blended_ops(self):
        # The HD menus darken their whole canvas every frame of a fade: the host's multiply, not Python pixels.
        canvas = Surface((4, 4))
        canvas.fill((200, 100, 50))
        canvas.fill((128, 128, 128), special_flags=BLEND_RGB_MULT)
        art = Surface((4, 4))
        art.fill((10, 20, 30))
        black = Surface((4, 4))
        black.blit(art, (0, 0), special_flags=BLEND_RGB_ADD)
        self.assertEqual([op.get('blend') for op in canvas.snapshot().ops], [None, 'multiply'])
        self.assertEqual(black.snapshot().ops[-1]['blend'], 'add')
        self.assertEqual(pixel(canvas, (0, 0)), (100, 50, 25, 255))         # the reference raster agrees
        self.assertEqual(pixel(black, (0, 0)), (10, 20, 30, 255))


class RectTests(unittest.TestCase):
    def test_positional_attributes_read_and_move(self):
        rect = Rect(10, 20, 30, 40)
        rect.midbottom = (100, 200)
        self.assertEqual(tuple(rect), (85, 160, 30, 40))
        rect.topright = (50, 0)
        self.assertEqual((rect.left, rect.top, rect.bottomleft), (20, 0, (20, 40)))
        rect.size = (6, 8)
        self.assertEqual((rect.w, rect.h, rect.center), (6, 8, (23, 4)))
        self.assertEqual(tuple(rect.move((1, 2))), (21, 2, 6, 8))
        self.assertTrue(Rect(0, 0, 10, 10).contains((2, 2, 3, 3)))
        rect = FRect(0, 0, 3, 3)
        rect.center = (1.5, 1.5)
        self.assertEqual(rect.topleft, (0.0, 0.0))


class FontTests(unittest.TestCase):
    def test_system_faces_by_family_and_supplied_fonts_registered_once(self):
        host = FontHost()
        fonts = drawing.Fonts(host)
        self.assertTrue(fonts.get_init())
        self.assertEqual(fonts.match_font('arialroundedmtbold', bold=True), 'ArialRoundedMTBold')
        self.assertEqual(fonts.match_font('trebuchetms', italic=True), 'TrebuchetMS-Italic')
        self.assertIsNone(fonts.match_font('liberationsans'))
        data = b'authored font bytes'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Authored.ttf'
            path.write_bytes(data)
            first, second = fonts.Font(BytesIO(data), 20), fonts.Font(str(path), 30)
        self.assertEqual((first.face, second.face, host.registered), ('Registered1', 'Registered1', [data]))
        self.assertEqual(fonts.Font('ArialMT', 12).face, 'ArialMT')

    def test_the_pygame_font_calls_the_hd_text_uses(self):
        font = drawing.Fonts(FontHost()).Font('ArialMT', 40)
        minx, maxx, miny, maxy, advance = font.metrics('H')[0]
        self.assertTrue(maxx > minx and maxy > 0 and advance > 0)
        self.assertGreater(font.get_ascent(), 0)
        self.assertEqual(font.get_height(), font.get_ascent() - font.get_descent())
        image = font.render('H', True, (0, 0, 0))
        self.assertEqual(image.get_height(), font.get_height())


class DrawingTests(unittest.TestCase):
    def test_polylines_and_ellipses(self):
        # The side panels' Decision Tree branches and Faceplace badges.
        surface = Surface((20, 20), SRCALPHA)
        Draw.lines(surface, (255, 0, 0), False, [(0, 0), (10, 0), (10, 10)], 1)
        Draw.aalines(surface, (0, 255, 0), True, [(15, 15), (19, 15), (19, 19)])
        Draw.ellipse(surface, (0, 0, 255), (2, 12, 6, 6))
        self.assertEqual(pixel(surface, (5, 0)), (255, 0, 0, 255))
        self.assertEqual(pixel(surface, (10, 5)), (255, 0, 0, 255))
        self.assertEqual(pixel(surface, (17, 17)), (0, 255, 0, 255))     # closed: the last point joins the first
        self.assertEqual(pixel(surface, (5, 15)), (0, 0, 255, 255))
        self.assertEqual(surface.snapshot().ops[-1]['kind'], 'ellipse')

    def test_arcs_scaling_into_a_surface_and_the_arenas_blends(self):
        """What master's screens added (2026-11-12): the chooser's arc, the New Rules arena's scale into a kept canvas
        and its premultiplied sprites, the X360 arena's tinted glyphs (an add on all four channels)."""
        import math
        from exp_runtime.platforms.drawing import BLEND_PREMULTIPLIED, BLEND_RGBA_ADD, Transform
        surface = Surface((40, 40), SRCALPHA)
        Draw.arc(surface, (255, 0, 0), (0, 0, 40, 40), -math.pi / 4, math.pi / 4, 2)
        self.assertEqual(surface.snapshot().ops[-1]['kind'], 'line')
        self.assertEqual(pixel(surface, (39, 20))[:3], (255, 0, 0))          # the right of the ring
        self.assertEqual(pixel(surface, (1, 20))[3], 0)                        # the left isn't in the arc
        source = Surface((2, 2), SRCALPHA)
        source.fill((0, 0, 255, 255))
        canvas = Surface((4, 4), SRCALPHA)
        canvas.fill((255, 0, 0, 255))
        self.assertIs(Transform.scale(source, (4, 4), canvas), canvas)
        self.assertEqual(pixel(canvas, (3, 3)), (0, 0, 255, 255))             # replaced, as pygame's dest_surface
        half = Surface((1, 1), SRCALPHA)
        half.fill((200, 100, 50, 128))
        self.assertEqual(pixel(half.premul_alpha(), (0, 0)), (100, 50, 25, 128))
        under = Surface((1, 1), SRCALPHA)
        under.fill((0, 0, 200, 255))
        under.blit(half.premul_alpha(), (0, 0), special_flags=BLEND_PREMULTIPLIED)
        self.assertEqual(pixel(under, (0, 0)), (100, 50, 25 + 100, 255))      # src + dst * (1 - src alpha)
        glyph = Surface((1, 1), SRCALPHA)
        glyph.fill((10, 20, 30, 40))
        glyph.fill((100, 0, 250, 0), special_flags=BLEND_RGBA_ADD)
        self.assertEqual(pixel(glyph, (0, 0)), (110, 20, 255, 40))

    def test_pygames_surface_queries(self):
        """What master's screens ask of a surface (the iPad's hang after an import, 2026-11-12: a preview's
        get_buffer, then the story layer's get_masks): its alpha, a pixel, a pixel set, whether it is blank."""
        plain, alpha = Surface((4, 4)), Surface((4, 4), SRCALPHA)
        self.assertEqual((plain.get_masks()[3], plain.get_flags() & SRCALPHA), (0, 0))
        self.assertEqual((alpha.get_masks()[3], alpha.get_flags() & SRCALPHA), (0xff000000, SRCALPHA))
        self.assertEqual(alpha.subsurface((1, 1, 2, 2)).get_masks()[3], 0xff000000)
        self.assertTrue(alpha.blank())
        self.assertFalse(plain.blank())                       # an opaque surface starts black
        alpha.set_at((2, 1), (9, 8, 7))
        self.assertFalse(alpha.blank())
        colour = alpha.get_at((2, 1))
        self.assertEqual((tuple(colour), colour.a, colour[3]), ((9, 8, 7, 255), 255, 255))
        self.assertEqual(alpha.get_at((0, 0)).a, 0)
        alpha.set_alpha(100)
        self.assertEqual(alpha.get_alpha(), 100)
        from exp_runtime import graphics
        self.assertIs(graphics.faded(alpha, 50), alpha)      # the host's whole-surface alpha, as before
        self.assertEqual(alpha.get_alpha(), 50)
        import wave
        stream = BytesIO()
        with wave.open(stream, 'wb') as writer:
            writer.setnchannels(1), writer.setsampwidth(2), writer.setframerate(8000)
            writer.writeframes(bytes(8000))                   # half a second
        sound = drawing.Mixer().Sound(file=BytesIO(stream.getvalue()))
        self.assertAlmostEqual(sound.get_length(), 0.5, places=2)
        self.assertAlmostEqual(drawing.Mixer().Sound(file=BytesIO(bytes(32000))).get_length(), 2.0)

    def test_image_save_writes_the_named_format(self):
        surface = Surface((3, 2))
        surface.fill((10, 200, 30))
        api = drawing.ImageAPI(None)
        with tempfile.TemporaryDirectory() as folder:
            jpeg, png = Path(folder) / 'shot.tmp', Path(folder) / 'tile.png'
            api.save(surface, str(jpeg), 'jpg')
            api.save(surface, str(png))
            with Image.open(jpeg) as image:
                self.assertEqual(image.format, 'JPEG')
            with Image.open(png) as image:
                self.assertEqual(image.getpixel((2, 1)), (10, 200, 30, 255))

    def test_a_jpeg_goes_to_the_host_as_the_file_it_is(self):
        # (audit speed I-5: re-encoded as a PNG, a tile took 4.5 ms and ten times the room)
        import base64
        picture = Image.effect_noise((60, 80), 40).convert('RGB')

        def coded(**options):
            stream = BytesIO()
            picture.save(stream, 'JPEG', **options)
            return stream.getvalue()
        plain = coded()
        api = drawing.ImageAPI(None)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'tile.jpg'
            path.write_bytes(plain)
            for source in (path, str(path), BytesIO(plain)):
                loaded = api.load(source)
                self.assertEqual(base64.b64decode(loaded.snapshot().record()['png']), plain)
                self.assertTrue(loaded.opaque)
                self.assertEqual(loaded.get_size(), (60, 80))
        exif = Image.Exif()
        exif[0x0112] = 6
        for odd in (coded(icc_profile=b'a profile'), coded(exif=exif.tobytes()),
                    coded(exif=b'Exif\x00\x00junk', dpi=(72, 72))):       # (the last raised: audit FXF-2)
            # (as Python reads it, not the host)
            sent = base64.b64decode(api.load(BytesIO(odd)).snapshot().record()['png'])
            self.assertTrue(sent.startswith(b'\x89PNG'))
        changed = api.load(BytesIO(plain))
        changed.fill((1, 2, 3), (0, 0, 4, 4))                       # drawn on: no longer the file
        self.assertNotIn('png', changed.snapshot().record())

    def test_system_faces_report_their_cap_height_and_descender(self):
        # vector_text reads these for a face it has no file for (iOS's system fonts).
        font = drawing.Fonts(FontHost()).Font('ArialMT', 100)
        self.assertGreater(font.cap_height(), 0)
        self.assertGreater(font.descender(), 0)


class StrokedTextTests(unittest.TestCase):
    def test_a_system_faces_stroke_is_drawn_by_the_host(self):
        """Cause of Death's emphasis (Trebuchet Italic, `setStroke(0.5, colour)`) on iOS: a system face has no outline
        file for Python, so its fill-and-stroke is the host's CoreText (`stroked`), not a thickened copy of the glyph,
        and a red-edged set's edge is drawn over its fill."""
        from exp_runtime import graphics
        from exp_runtime.vector_text import FaceSource, VectorFont
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        icon = Path(folder.name) / 'icon.png'
        Image.new('RGBA', (2, 2)).save(icon)
        host = FontHost()
        previous = graphics.install(drawing.Backend(host, icon))
        self.addCleanup(graphics.install, previous)
        font = VectorFont('TrebuchetMS-Italic', 16, 20, '', {}, {}, FaceSource(path='TrebuchetMS-Italic'), 16,
                          None, 0, .5 / 16, (254, 53, 53))
        with patch('exp_runtime.vector_text._grow', side_effect=AssertionError('thickened in Python')):
            surface, dx, dy = font.render_glyph(ord('A'), (0, 0, 0), 4)
            font.render_glyph(ord('A'), (0, 0, 0), 4)
        stroked = [request for request in host.requests if request.get('operation') == 'stroked']
        self.assertEqual(len(stroked), 1)                                   # kept: once per glyph
        self.assertEqual([(layer['width'], layer['fill']) for layer in stroked[0]['layers']], [(0, True), (2.0, False)])
        self.assertEqual(tuple(stroked[0]['layers'][1]['color']), (254, 53, 53, 255))
        self.assertEqual(stroked[0]['size'], 64)
        self.assertGreater(surface.get_width(), 0)
        self.assertLess(dy, 0)


class SoundTests(unittest.TestCase):
    def test_interface_sounds_play_on_effect_channels_at_their_volume(self):
        mixer = drawing.Mixer()
        sound = mixer.Sound(file=BytesIO(b'authored wave'))
        sound.set_volume(.5)
        channel = sound.play()
        self.assertIs(channel.get_sound(), sound)
        self.assertEqual((sound.get_num_channels(), mixer.get_num_channels()), (1, 1))
        self.assertIs(mixer.Channel(0), channel)
        kinds = [(command['kind'], command.get('volume')) for command in mixer.commands]
        self.assertEqual(kinds, [('sound_data', None), ('music_load', None), ('music_volume', .5), ('music_play', None)])
        self.assertEqual(mixer.commands[1]['sound'], mixer.commands[0]['id'])
        sound.stop()
        self.assertEqual((sound.get_num_channels(), mixer.get_num_channels()), (0, 0))

    def test_a_sounds_data_goes_to_the_host_once_and_the_oldest_is_let_go(self):
        """The host keeps each sound's data and a play names it: sent with every play, the X360 puzzle's drag sound
        cost the iPad two frames each time (2026-11-18). Past HELD_SOUNDS the least recently played goes."""
        mixer = drawing.Mixer()
        sound = mixer.Sound(file=BytesIO(b'authored wave'))
        sound.play()
        mixer.commands.clear()
        sound.play()
        self.assertEqual([command['kind'] for command in mixer.commands], ['music_load', 'music_volume', 'music_play'])
        with patch.object(drawing.Mixer, 'HELD_SOUNDS', 2):
            others = [mixer.Sound(file=BytesIO(b'other %d' % n)) for n in range(2)]
            mixer.commands.clear()
            for other in others:
                other.play()
            forgotten = [command['id'] for command in mixer.commands if command['kind'] == 'sound_forget']
            self.assertEqual(forgotten, [sound.ident])                  # the least recently played
            mixer.commands.clear()
            sound.play()                                                # sent again
            self.assertEqual(mixer.commands[0], dict(kind='sound_data', id=sound.ident, data=sound.data))

    def test_an_intro_queues_its_loop_for_the_host(self):
        """MusicStream's intro into its loop uses pygame's music.queue; the iOS host swaps the loop in when the intro
        ends (NativeAudio, `music_queue`), where before an intro played alone."""
        import base64
        from exp_runtime.music_stream import MusicStream
        mixer = drawing.Mixer()
        with patch('exp_runtime.music_stream.pygame', SimpleNamespace(mixer=mixer, error=RuntimeError)):
            MusicStream._play(b'intro', dict(data=b'loop', length=4.0), 2.0, True, 0)
        kinds = [command['kind'] for command in mixer.commands]
        self.assertEqual(kinds, ['music_load', 'music_play', 'music_queue'])
        queued = mixer.commands[-1]
        self.assertEqual((base64.b64decode(queued['data']), queued['loops']), (b'loop', -1))
        self.assertEqual(mixer.commands[1]['loops'], 0)


if __name__ == '__main__':
    unittest.main()
