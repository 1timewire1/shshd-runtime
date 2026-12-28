import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from own_library import LIBRARY
from unittest.mock import patch

from exp_runtime.runtime import Session
from test_runtime import Resources, answer_screen, branching_program, host_call, text_words
from test_vm import program as vm_program


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class FramePresentationTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        import pygame
        pygame.init()
        pygame.display.set_mode((1, 1))
        self.pygame = pygame

    def faded_ui(self, name, game):
        from exp_runtime.desktop import Desktop
        ui = Desktop.__new__(Desktop)
        ui.capture = False
        ui.session = SimpleNamespace(engine=SimpleNamespace(
            football=game if name == 'football' else None, word_grid=game if name == 'word_grid' else None,
            panel=SimpleNamespace(background_id=7)))
        ui.dialogue_renderer = SimpleNamespace(image=lambda asset: 'the scene', background_origin=lambda image, engine: (1, 2))
        return ui, SimpleNamespace(name=name), SimpleNamespace(canvas=self.pygame.Surface((8, 8)))

    def test_hds_minigames_fade_in_and_out_over_the_scene_not_black(self):
        for name, exit_phase in (('football', 26), ('word_grid', 7)):
            with self.subTest(name):
                game = SimpleNamespace(phase=0, phase_ms=0)
                ui, action, renderer = self.faded_ui(name, game)

                def alpha_at(now):
                    ui.panel_alpha = ui.pending_background = ui.pending_background_origin = None
                    with patch('pygame.time.get_ticks', return_value=now):
                        ui._fade_minigame(action, renderer)
                    return ui.panel_alpha

                self.assertEqual(alpha_at(1000), 0)                 # in: 0.8 s from when it first shows
                self.assertEqual(ui.pending_background, 'the scene')
                self.assertEqual(ui.pending_background_origin, (1, 2))
                self.assertAlmostEqual(alpha_at(1400), .5, delta=.01)
                self.assertIsNone(alpha_at(1800))                   # settled: no fade, and no picture drawn under it
                self.assertIsNone(ui.pending_background)
                self.assertIsNone(alpha_at(9000))
                game.phase = exit_phase
                game.phase_ms = 960
                self.assertIsNone(alpha_at(9100))                   # out: 0.8 s of the exit's 960 ms
                game.phase_ms = 560
                self.assertAlmostEqual(alpha_at(9200), .5, delta=.01)
                self.assertEqual(ui.pending_background, 'the scene')
                game.phase_ms = 100
                self.assertEqual(alpha_at(9300), 0)                 # the last 160 ms: only the scene

    def test_a_fade_leaves_no_alpha_on_a_plain_canvas(self):
        from exp_runtime.graphics import faded
        ui, action, renderer = self.faded_ui('football', SimpleNamespace(phase=0, phase_ms=0))
        faded(renderer.canvas, 100)
        with patch('pygame.time.get_ticks', return_value=1000):
            ui._fade_minigame(action, renderer)
        self.assertIsNone(renderer.canvas.get_alpha())      # not even 255, which still blends

    def band_renderer(self):
        from exp_runtime.desktop_loading import HdLoadingRenderer
        band = HdLoadingRenderer.__new__(HdLoadingRenderer)
        band.canvas = self.pygame.Surface((80, 100), self.pygame.SRCALPHA)
        band.canvas.fill((200, 0, 0, 255))
        return band

    def test_the_band_waits_then_opens_about_the_frames_centre(self):
        band = self.band_renderer()
        band.entrance(300)                                      # the 0.4 s delay: nothing yet
        self.assertEqual(band.canvas.get_bounding_rect().height, 0)
        band = self.band_renderer()
        band.entrance(600)                                      # half way: half its height, centred
        shown = band.canvas.get_bounding_rect()
        self.assertEqual((shown.top, shown.bottom), (25, 75))
        band = self.band_renderer()
        band.entrance(800)
        self.assertEqual(band.canvas.get_bounding_rect().height, 100)

    def test_the_band_closes_over_what_follows_it(self):
        from exp_runtime.desktop import Desktop
        ui = Desktop.__new__(Desktop)
        ui.capture = False
        ui.window = self.pygame.Surface((80, 100))
        ui.bg_viewport = self.pygame.Rect(0, 0, 80, 100)
        ui.session = SimpleNamespace(pending=SimpleNamespace(name='loading'))
        ui.loading_handover = dict(layer=self.band_renderer().canvas, since=None)
        ui._draw_loading_handover()                             # still loading: not yet
        self.assertEqual(ui.window.get_at((40, 50))[:3], (0, 0, 0))
        ui.session.pending = SimpleNamespace(name='football')
        with patch('pygame.time.get_ticks', return_value=1000):
            ui._draw_loading_handover()
        self.assertEqual(ui.window.get_at((40, 2))[:3], (200, 0, 0))
        ui.window.fill((0, 0, 0))
        with patch('pygame.time.get_ticks', return_value=1200):
            ui._draw_loading_handover()
        self.assertEqual(ui.window.get_at((40, 50))[:3], (200, 0, 0))
        self.assertEqual(ui.window.get_at((40, 10))[:3], (0, 0, 0))
        with patch('pygame.time.get_ticks', return_value=1400):
            ui._draw_loading_handover()
        self.assertIsNone(ui.loading_handover)

    def test_the_margins_are_what_is_left_of_the_window_around_the_frame(self):
        from exp_runtime.desktop import window_margins
        Rect = self.pygame.Rect
        self.assertEqual(window_margins((768, 1707), Rect(0, 341, 768, 1024)),
                         [Rect(0, 0, 768, 341), Rect(0, 1365, 768, 342)])
        self.assertEqual(window_margins((1600, 1024), Rect(416, 0, 768, 1024)),
                         [Rect(0, 0, 416, 1024), Rect(1184, 0, 416, 1024)])
        self.assertEqual(window_margins((768, 1024), Rect(0, 0, 768, 1024)), [])

    def test_only_a_canvas_as_it_was_cleared_counts_as_empty(self):
        from exp_runtime.desktop import Desktop
        ui = Desktop.__new__(Desktop)
        ui.canvas = self.pygame.Surface((32, 48), self.pygame.SRCALPHA)
        self.assertTrue(ui._canvas_empty())
        ui.canvas.set_at((31, 47), (0, 0, 0, 1))        # the last pixel, barely
        self.assertFalse(ui._canvas_empty())
        ui.canvas.fill((0, 0, 0, 0))
        self.assertTrue(ui._canvas_empty())
        ui.canvas = self.pygame.Surface((64, 96), self.pygame.SRCALPHA)
        self.assertTrue(ui._canvas_empty())             # a new size is compared at its own

    def test_only_an_opaque_whole_frame_layer_hides_the_frame(self):
        from exp_runtime.desktop import Desktop
        ui = Desktop.__new__(Desktop)
        ui.pending_background = None
        ui.story_layer = self.pygame.Surface((768, 1024))
        self.assertTrue(ui._frame_covered(None))
        self.assertTrue(ui._frame_covered(1))
        self.assertFalse(ui._frame_covered(.5))         # fading: the frame shows through
        ui.pending_background = object()
        self.assertFalse(ui._frame_covered(None))       # its crossfade state is kept up
        ui.pending_background = None
        ui.story_layer = self.pygame.Surface((768, 1024), self.pygame.SRCALPHA)
        self.assertFalse(ui._frame_covered(None))
        # A Mac's display gives `convert()`ed canvases an alpha channel without the flag.
        ui.story_layer = self.pygame.Surface((768, 1024), 0, 32, (0xFF0000, 0xFF00, 0xFF, 0xFF000000))
        ui.story_layer.set_alpha(None)
        self.assertFalse(ui._frame_covered(None))
        ui.story_layer = self.pygame.Surface((768, 1152))
        self.assertFalse(ui._frame_covered(None))       # the story's column, not the frame
        ui.story_layer = None
        self.assertFalse(ui._frame_covered(None))


class DesktopTests(unittest.TestCase):
    @unittest.skipUnless((LIBRARY / 'library.json').is_file(), 'user library is not present')
    def test_dialogue_motion_renders_between_states_and_pauses_without_advancing_vm(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.content import ContentLibrary
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with ContentLibrary(LIBRARY) as library:
            resources = library.open_episode('The_New_Girl.exp')
            ui = Desktop(Session(resources), audio=False)
            for _ in range(100):
                if (ui.session.pending.name == 'dialogue'
                        and ui.session.engine.dialogue_animation.portrait is not None):
                    break
                answer_screen(ui.session)
            else:
                self.fail('Expected a portrait in the opening scene')
            session = ui.session
            before_vm = session.vm.snapshot()
            ui.tick(250)
            frames = set()
            for _ in range(19):
                ui.render()
                self.assertIsNone(ui.error)
                frames.add(pygame.image.tobytes(ui.window, 'RGB'))
                ui.tick(16)
            self.assertGreaterEqual(len(frames), 15)
            self.assertEqual(session.vm.snapshot(), before_vm)
            saved = session.snapshot()
            ui.render()
            pixels = pygame.image.tobytes(ui.window, 'RGB')
            self.assertEqual(session.snapshot(), saved)  # Drawing never advances clocks.
            ui.session = Session.from_snapshot(resources, saved)
            ui.render()
            self.assertEqual(pygame.image.tobytes(ui.window, 'RGB'), pixels)
            ui.command(('menu',)); ui.tick(2000)
            self.assertEqual(ui.session.snapshot(), saved)
            ui.command(('resume',)); ui.tick(400)  # Resume's zoom out (PAUSE_OPEN_MS)
            ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST)); ui.tick(2000)
            self.assertEqual(ui.session.snapshot(), saved)
            ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
            ui.render()
            token = ui._screen_token()
            for _ in range(2):
                ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
            self.assertNotEqual(ui._screen_token(), token)
            self.assertEqual(ui.session.vm.snapshot(), before_vm)
            ui.tick(1000)
            ui.render()
            self.assertIsNone(ui.error)
            self.assertNotEqual(pygame.image.tobytes(ui.window, 'RGB'), pixels)
            self.assertTrue(ui.session.engine.dialogue_animation.complete)
            self.assertEqual(ui.session.vm.snapshot(), before_vm)

    def test_the_sessions_own_settings_reach_its_first_screen(self):
        """Smoke test 2026-12-02: Desktop's session setter gave the session the player's class defaults (no Skip Promos,
        mini-games on...) and __init__ played to the first screen before the app handed its settings over, so an
        episode's opening store plug showed with Store Plugs on. The player now starts from the session's own."""
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.promo_lines import chosen
        from test_football import resources as football_resources
        import pygame

        self.addCleanup(pygame.quit)
        session = Session(football_resources(100))
        session.skip_promos = ('store', 'social')
        session.skip_arena, session.nr_arena, session.grids_as_memory = True, False, True
        ui = Desktop(session, audio=False)
        self.assertEqual(tuple(ui.session.skip_promos), tuple(chosen(('store', 'social'))))
        self.assertEqual(set(ui.skip_promos), {'store', 'social'})
        self.assertEqual((ui.session.skip_arena, ui.session.nr_arena, ui.session.grids_as_memory), (True, False, True))

    def test_the_library_keeps_its_story_corrections_switches(self):
        """Story Corrections and Restore SD Scenes as the app set them on the library: a new player hands them back
        unchanged, so a script read before the app sets its switches (The New Girl's second) sees the player's setting,
        not this class's defaults (g54, 2026-12-16: the restored scene played with the switch off)."""
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from test_football import resources as football_resources
        import pygame

        self.addCleanup(pygame.quit)
        resources = football_resources(100)
        resources.library.restore_sd_scenes = resources.library.story_corrections = False
        ui = Desktop(Session(resources), audio=False)
        self.assertEqual((resources.library.restore_sd_scenes, resources.library.story_corrections), (False, False))
        self.assertEqual((ui.restore_sd_scenes, ui.story_corrections), (False, False))

    def test_rendering_one_action_never_probes_the_others_availability(self):
        # render()'s renderer-selection used to be one dict literal built from every action's own value --
        # Python evaluates a dict literal's values eagerly, so selecting 'football' by key still ran
        # `self.word_hd.available()`, `self.message_hd.available()`, `self.title_hd.available()` and the
        # loading renderer's own check too, each of which (before `ContentLibrary`'s own hd_raw_resource cache)
        # cost a fresh zip read and zlib decompression per resource checked. Profiled live: over half the frame
        # cost during football/word-grid gameplay came from exactly this.
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from test_football import resources as football_resources, start_play
        import pygame

        self.addCleanup(pygame.quit)
        session = Session(football_resources(100))
        session.advance()
        start_play(session)
        ui = Desktop(session, audio=False)
        # The synthetic fixture's own Resources stub has no read_asset(), so the standard football renderer's
        # own art loading is beside the point here -- only that render() reaches and uses it without first
        # probing every other renderer's own availability.
        with patch.object(ui.football_renderer, 'draw', return_value=[]) as football_draw, \
             patch.object(ui.word_hd, 'available') as word_available, \
             patch.object(ui.message_hd, 'available') as message_available, \
             patch.object(ui.title_hd, 'available') as title_available, \
             patch.object(ui.loading_hd, 'available') as loading_available, \
             patch.object(ui.picker_hd, 'available') as picker_available:
            ui.render()
            self.assertIsNone(ui.error)
            football_draw.assert_called_once()
            for mock in (word_available, message_available, title_available, loading_available, picker_available):
                mock.assert_not_called()

    @unittest.skipUnless((LIBRARY / 'library.json').is_file(), 'user library is not present')
    def test_minigame_input_pause_and_original_art(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.content import ContentLibrary
        from exp_runtime.desktop import Desktop
        from test_football import resources as football_resources, start_play
        from test_word_grid import resources as grid_resources, play_phase
        from test_minigames import word_resources
        import pygame

        self.addCleanup(pygame.quit)
        with ContentLibrary(LIBRARY) as library:
            r = library.open_episode('The_New_Girl.exp')
            for fixture in (word_resources(), grid_resources(tutorial=True), football_resources(100)):
                r.programs[25001] = fixture.program(25001)
                ui = Desktop(Session(r), audio=False)
                s = ui.session
                if s.engine.word_grid:
                    play_phase(s)
                elif s.engine.football:
                    start_play(s)
                    for _ in range(5): ui.tick(250)
                else:
                    ui.tick(200); ui.tick(200)          # (a longer frame counts as a stall: STALL_MS)
                ui.window = pygame.display.set_mode((800, 600), pygame.RESIZABLE)
                ui.render(); self.assertIsNone(ui.error)
                saved = s.snapshot()
                ui.command(('menu',)); ui.tick(1000)
                self.assertEqual(s.snapshot(), saved)
                ui.command(('resume',)); ui.tick(400)          # Resume's zoom-out (PAUSE_OPEN_MS) ends before input returns
                ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST)); ui.tick(1000)
                self.assertEqual(s.snapshot(), saved)
                ui.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))

                def pointer(kind, point):
                    x, y = point
                    pos = (ui.viewport.x + x * ui.viewport.width / 320,
                           ui.viewport.y + y * ui.viewport.height / 480)
                    ui.handle_event(pygame.event.Event(kind, button=1, pos=pos))

                if s.engine.word_grid:
                    for kind, index in [(pygame.MOUSEBUTTONDOWN, 0), (pygame.MOUSEMOTION, 1),
                                        (pygame.MOUSEMOTION, 2)]:
                        pointer(kind, ui.grid_renderer.cells[index][1].center)
                    self.assertEqual(s.engine.word_grid.score, 100)
                    pointer(pygame.MOUSEBUTTONUP, (0, 0))
                elif s.engine.football:
                    game = s.engine.football
                    self.assertTrue(game.targets[0].visible)
                    pointer(pygame.MOUSEBUTTONDOWN, (60, 200))
                    self.assertEqual(game.phase, 4)
                    self.assertEqual(game.down, 1)
                else:
                    page = ui.choice_renderer.page(s)
                    row = page.rows[s.engine.word_game.weights.index(1)]
                    pointer(pygame.MOUSEBUTTONDOWN, row.rect.center)
                    self.assertEqual(s.engine.word_game.score, 0)
                    pointer(pygame.MOUSEBUTTONUP, row.rect.center)
                    self.assertEqual(s.engine.word_game.score, 1)
                ui.render(); self.assertIsNone(ui.error)

    def test_masked_portraits_blend_on_opaque_cocoa_surface(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Raster
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((4, 1))
        # Transparent white, real black artwork, a translucent edge, and a
        # colored pixel that the portrait mask turns into transparent black.
        pixels = bytes((255, 255, 255, 0, 0, 0, 0, 255,
                        50, 80, 110, 128, 90, 200, 15, 255))
        source = pygame.image.frombytes(pixels, (4, 1), 'RGBA')
        renderer = DialogueRenderer(None, None, lambda _: source)
        renderer.pack = lambda _: SimpleNamespace(images=(Raster(4, 1, b'\0\0\0\xff', 'A'),))
        expected = [(120, 150, 180), (0, 0, 0), (85, 115, 145), (120, 150, 180)]
        for alpha_mask in (0, 0xff000000):
            for flipped in (False, True):
                with self.subTest(alpha_mask=alpha_mask, flipped=flipped):
                    # Cocoa's opaque canvas retains an alpha bitmask with
                    # zero alpha bytes, despite not having the SRCALPHA flag.
                    target = pygame.Surface((4, 1), 0, 32,
                                            (0xff0000, 0xff00, 0xff, alpha_mask))
                    target.fill((120, 150, 180, 0))
                    target.blit(renderer.portrait(1, flipped), (0, 0))
                    self.assertEqual([tuple(target.get_at((x, 0))[:3]) for x in range(4)],
                                     expected[::-1] if flipped else expected)

    def test_oversized_hd_portrait_scales_the_mask_instead_of_raising(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Raster
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((256, 300))
        # A 128x150 reference mask (top half kept, bottom half cleared,
        # matching the real Android resource 268) against a portrait 2x its
        # size in both dimensions, the same shape HD's own per-episode
        # portraits take relative to it (see desktop_dialogue._scaled_mask).
        # With no `resources` able to answer android_asset() (None here),
        # portrait() falls back to the fixed ANDROID_MASK_SIZE constant for
        # its scale target -- see test_portrait_scales_to_its_own_android_
        # asset_size_not_the_fixed_mask_constant below for the normal path,
        # which uses this specific portrait's own Android size instead.
        source = pygame.Surface((256, 300), pygame.SRCALPHA)
        source.fill((10, 20, 30, 255))
        renderer = DialogueRenderer(None, None, lambda _: source)
        renderer.pack = lambda _: SimpleNamespace(
            images=(Raster(128, 150, bytes([0] * (128 * 75) + [255] * (128 * 75)), 'A'),))
        image = renderer.portrait(1, False)
        self.assertEqual(image.get_size(), (128, 150))
        self.assertGreater(image.get_at((0, 0))[3], 0)  # kept region stays visible
        self.assertEqual(image.get_at((0, 149))[3], 0)  # cleared region stays transparent

    def test_hd_portraits_draw_at_their_own_2x_size_whatever_the_android_original(self):
        # Real device confirmed twice (reference/football_star_beth_greeting_hd.webp,
        # reference/IMG_0069.PNG): an HD portrait occupies its own pixel size at
        # 2x density -- 226x256 is 113x128 layout units -- not a fit into the
        # Android original's size. Beth's original (113x122) is close enough
        # that the old fit looked right; the player avatar's (94x123) is a
        # different, smaller drawing and came out ~20% too small.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from io import BytesIO
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Raster
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((226, 256))

        def png_bytes(size):
            surface = pygame.Surface(size, pygame.SRCALPHA)
            buffer = BytesIO()
            pygame.image.save(surface, buffer, 'png')
            return buffer.getvalue()

        def portrait(hd_size, android_size, density=1):
            source = pygame.Surface(hd_size, pygame.SRCALPHA)
            source.fill((10, 20, 30, 255))
            resources = SimpleNamespace(android_asset=lambda asset_id: png_bytes(android_size))
            renderer = DialogueRenderer(resources, None, lambda _: source)
            renderer.pack = lambda _: SimpleNamespace(
                images=(Raster(128, 150, bytes([255] * (128 * 150)), 'A'),))
            return renderer.portrait(1, False, density).get_size()

        self.assertEqual(portrait((226, 256), (113, 122)), (113, 128))   # Beth
        self.assertEqual(portrait((226, 256), (94, 123)), (113, 128))    # the player avatar
        self.assertEqual(portrait((226, 256), (94, 123), density=2), (226, 256))
        # Android-density art is left at its own size.
        self.assertEqual(portrait((113, 122), (113, 122)), (113, 122))

    def test_hd_portrait_is_bottom_anchored_and_clipped_by_the_unmirrored_mask(self):
        # SHSPortraitLayer.drawLayer:inContext: (HD 1.4.38): a 256x320-point layer whose bottom is the housing's;
        # the 256x300 mask clips from y 20; the art is drawn at its own size centred with its bottom at y 318, and
        # mirrored after the clip. 1x art (no Android copy, inside the 128x150 mask) is drawn at 2x.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Raster
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        source = pygame.Surface((50, 60), pygame.SRCALPHA)
        source.fill((10, 20, 30, 255))
        source.fill((200, 0, 0, 255), (0, 0, 10, 60))        # a red left edge, to see the mirror
        renderer = DialogueRenderer(None, None, lambda _: source)
        # Clip the mask's left 40 points; keep the rest.
        renderer.pack = lambda _: SimpleNamespace(
            images=(Raster(256, 300, bytes(([255] * 40 + [0] * 216) * 300), 'A'),))
        layer, lift = renderer.hd_portrait(1, False, 2)
        self.assertEqual(layer.get_size(), (256, 320))
        self.assertEqual(lift, 64)
        # 50x60 at 1x is 100x120 points: x from (256-100)/2 = 78, bottom at 318.
        self.assertEqual(layer.get_at((80, 317))[:3], (200, 0, 0))
        self.assertEqual(layer.get_at((100, 198))[3], 255)
        self.assertEqual(layer.get_at((100, 197))[3], 0)
        self.assertEqual(layer.get_at((100, 318))[3], 0)
        # Mirrored, the red edge moves to the right, but the mask's clipped left columns stay on the left.
        mirrored, _ = renderer.hd_portrait(1, True, 2)
        self.assertEqual(mirrored.get_at((175, 317))[:3], (200, 0, 0))
        self.assertEqual(mirrored.get_at((80, 317))[:3], (10, 20, 30))
        tall = pygame.Surface((256, 300), pygame.SRCALPHA)
        tall.fill((10, 20, 30, 255))
        renderer = DialogueRenderer(None, None, lambda _: tall)
        renderer.pack = lambda _: SimpleNamespace(
            images=(Raster(256, 300, bytes(([255] * 40 + [0] * 216) * 300), 'A'),))
        layer, _ = renderer.hd_portrait(1, False, 2)
        self.assertEqual(layer.get_at((39, 300))[3], 0)       # clipped by the mask
        self.assertEqual(layer.get_at((100, 19))[3], 0)       # above the mask's rectangle
        self.assertEqual(layer.get_at((100, 20))[3], 255)

    def test_portrait_art_anchors_to_the_outer_ring_not_the_inner_themed_one(self):
        # Real device confirmed (reference/football_star_beth_greeting_hd.webp):
        # the portrait's own bottom edge should sit level with the *outer*
        # ring (frame 37, a fixed 128px frame shared by every theme), not
        # the smaller inner themed ring (frame 38/39/40, ~105px) -- anchoring
        # to the inner ring left hair spilling out above the outer ring and
        # a visible gap of backdrop below the chin.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.dialogue_animation import DialoguePortrait
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        def frame(asset_id, index):
            size = 128 if index == 37 else 105
            return pygame.Surface((size, size), pygame.SRCALPHA)

        renderer = DialogueRenderer(None, None, None)
        renderer.frame_native = frame
        renderer.portrait = lambda asset_id, flipped, density=1, crop=False: pygame.Surface(
            (128, 150 - 12 * crop), pygame.SRCALPHA)
        portrait = DialoguePortrait(character_id=1, asset_id=1, mode=2, theme=2)
        layer, (x, y) = renderer.portrait_group(portrait)
        # The native 12-row crop leaves the art 138 tall, aligned to the
        # inner ring's bottom (52): its top sits at 52-138=-86 -- exactly
        # where uncropped art (150 tall) aligned to the outer ring's own
        # half-height (64) would put it. The outer ring's own top is -64,
        # so bounds top is the art's.
        self.assertEqual(y, -86)

    def test_episode_portraits_at_2x_are_treated_as_half_size_android_art(self):
        # Downloadable HD episodes ship 226x256 / 256x256 portraits inside
        # the EXP with no Android copy to compare against; they must come
        # back at half size (113x128 / 128x128), not at the fixed mask size.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Raster

        for size, expected in (((226, 256), (113, 128)), ((256, 256), (128, 128)),
                               ((199, 256), (100, 128)), ((113, 128), (113, 128)),  # 1x art keeps its size
                               ((300, 400), (128, 150))):
            self.assertEqual(DialogueRenderer._episode_portrait_size(Raster(*size, b'')), expected, size)
        # The mask a 2x cutout is clipped with is exactly twice the mask.
        mask = Raster(128, 150, bytes(128 * 150), mode='A')
        self.assertEqual(DialogueRenderer._scaled_mask(mask, 226, 256).width, 256)
        self.assertEqual(DialogueRenderer._scaled_mask(mask, 226, 256).height, 300)

    def test_portrait_rings_and_art_are_separate_layers_sharing_one_bounds(self):
        # HD draws the rings beneath the body text (a third line's top edge
        # crosses the ring's bottom arc) and the art above the relationship
        # icon, so the group is exposed as two same-sized layers.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.dialogue_animation import DialoguePortrait
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        def solid(size, color):
            surface = pygame.Surface(size, pygame.SRCALPHA)
            surface.fill(color)
            return surface

        renderer = DialogueRenderer(None, None, None)
        renderer.frame_native = lambda asset_id, index: solid((128, 128) if index == 37 else (105, 105),
                                                              (255, 255, 255, 255))
        renderer.frame_scaled = lambda asset_id, index, scale: renderer.frame_native(asset_id, index)
        renderer.portrait = lambda asset_id, flipped, density=1, crop=False: solid((100, 116), (200, 0, 0, 255))
        portrait = DialoguePortrait(character_id=1, asset_id=1, mode=1, theme=1)
        rings, art, topleft = renderer.portrait_layers(portrait)
        self.assertEqual(rings.get_size(), art.get_size())
        # Rings hold no art pixels and the art layer no ring pixels.
        self.assertEqual(rings.get_at((rings.get_width() // 2, rings.get_height() // 2))[:3], (255, 255, 255))
        self.assertEqual(art.get_at((art.get_width() // 2, art.get_height() // 2))[:3], (200, 0, 0))
        self.assertEqual(art.get_at((1, 1)).a, 0)
        combined, combined_topleft = renderer.portrait_group(portrait)
        self.assertEqual(combined_topleft, topleft)
        self.assertEqual(combined.get_at((combined.get_width() // 2, combined.get_height() // 2))[:3], (200, 0, 0))
        # Dark Mode (owner, 2026-12-26): a story's ring takes the dark box's face, and is white again with the mode off or in
        # a skin; the Faceplace group's stays white.
        from exp_runtime import dark_mode
        edge = rings.get_width() // 2, rings.get_height() // 2 - 60
        self.assertEqual(rings.get_at(edge)[:3], (255, 255, 255))
        with dark_mode.dark_mode(), dark_mode.darkened():
            self.assertEqual(renderer.portrait_layers(portrait)[0].get_at(edge)[:3], dark_mode.face(252, 252, 252))
            with dark_mode.darkened(False):
                self.assertEqual(renderer.portrait_layers(portrait)[0].get_at(edge)[:3], (255, 255, 255))
            renderer.portrait_group.cache_clear()
            self.assertEqual(renderer.portrait_group(portrait)[0].get_at((1, combined.get_height() // 2))[:3],
                             combined.get_at((1, combined.get_height() // 2))[:3])
        self.assertEqual(renderer.portrait_layers(portrait)[0].get_at(edge)[:3], (255, 255, 255))

    def test_bottom_bar_layer_spans_the_full_view_in_hd_and_the_ui_column_otherwise(self):
        # HD anchors the bar and gear to the edges of its 3:4 view (20 units
        # wider each side than the UI column); Android's bar sits in the column.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        def solid(size, color):
            surface = pygame.Surface(size, pygame.SRCALPHA)
            surface.fill(color)
            return surface

        text = SimpleNamespace(layout=lambda *a, **k: SimpleNamespace(width=10),
                               draw_layout=lambda *a, **k: None)
        renderer = DialogueRenderer(SimpleNamespace(hd_asset=lambda _id: None), text, None, scale=2)
        renderer.frame_scaled = lambda asset, index, scale: solid(
            (round(320 * scale), round(49 * scale)) if index == 47 else (round(74 * scale), round(72 * scale)),
            (0, 200, 0, 255) if index == 47 else (200, 0, 0, 255))
        layer = renderer.bottom_bar_layer('hint')
        self.assertEqual(layer.get_size(), (768, 144))
        self.assertEqual(layer.get_at((10, 100)).a, 0)            # left of the column (32 units): nothing
        self.assertEqual(layer.get_at((300, 130))[:3], (0, 200, 0))  # the bar, in the column (32 units in)
        self.assertEqual(layer.get_at((100, 100))[:3], (200, 0, 0))   # the gear, 32 units in
        renderer = DialogueRenderer(SimpleNamespace(hd_asset=lambda _id: b'hd'), text, None, scale=2)
        renderer.hd_chrome = lambda: True
        packs = []

        def hd_frame(index, scale, pack=155):
            packs.append(pack)
            return solid({55: (64, 49), 56: (64, 24)}[index] if index in (55, 56) else (74, 72),
                         {55: (0, 0, 200, 255), 56: (0, 200, 200, 255)}.get(index, (200, 0, 0, 255)))
        renderer._hd_frame = hd_frame
        renderer._hd_gear = lambda k, pressed=False: solid((68, 66), (200, 0, 0, 255))
        layer = renderer.bottom_bar_layer('hint')
        # The gear's box is at (-3.5, 441) in the frame, one unit under the layer's top and running off its left edge.
        self.assertEqual(layer.get_at((2, 40))[:3], (200, 0, 0))
        self.assertEqual(layer.get_at((2, 1)).a, 0)
        self.assertEqual(layer.get_at((100, 130))[:3], (0, 200, 200))  # the strip runs on across the view
        self.assertEqual(layer.get_at((layer.get_width() - 2, 130))[:3], (0, 200, 200))
        self.assertEqual(set(packs), {155})
        # Cause of Death with the SHS HD art source takes the same edge-to-edge layout from its derived stand-ins.
        renderer = DialogueRenderer(SimpleNamespace(hd_asset=lambda _id: None), text, None, scale=2)
        renderer.cod_hd_common = lambda: object()
        renderer._hd_frame, renderer._hd_gear = hd_frame, lambda k, pressed=False: solid((68, 66), (200, 0, 0, 255))
        packs.clear()
        layer = renderer.bottom_bar_layer('hint')
        self.assertEqual(layer.get_at((layer.get_width() - 2, 130))[:3], (0, 200, 200))
        self.assertEqual(set(packs), {'cod-hd'})

    def test_ios_hint_font_takes_arial_rounded_advances(self):
        # Both iOS builds lay ArialMT out at Arial Rounded MT Bold's advances (initFonts builds the ArialMT advance
        # table from the Rounded face); Android's bitmap hint keeps its own.
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.fonts import BitmapFont, Glyph
        import pygame
        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        fonts = {'ArialMT11': BitmapFont('Arial', 11, 13, 'a.png', {84: Glyph(84, 0, 0, 5, 7, 0, 2, 6)}, {}),
                 'ArialRoundedMTBold11': BitmapFont('Rounded', 11, 13, 'r.png', {84: Glyph(84, 9, 0, 6, 7, 0, 2, 7.5)}, {})}
        text = SimpleNamespace(fonts={name: (font, 'atlas') for name, font in fonts.items()},
                               font=lambda name: fonts[name])
        for game, hd, expected in (('cod', False, 7.5), ('shs', True, 7.5), ('shs', False, 6)):
            with self.subTest(game=game, hd=hd):
                renderer = DialogueRenderer(SimpleNamespace(library=SimpleNamespace(game_id=game),
                                                            hd_asset=lambda _id, hd=hd: b'hd' if hd else None),
                                            text, None, scale=2)
                font, atlas = text.fonts.get(renderer.footer_font(), (fonts['ArialMT11'], 'atlas'))
                self.assertEqual(font.glyphs[84].advance, expected)
                self.assertEqual((font.glyphs[84].x, atlas), (0, 'atlas'))     # the Arial glyph image is kept

    def test_hd_housing_is_a_frame_46_ring_and_a_vector_disc_clipped_against_the_bubble(self):
        # SHSPortraitLayer.drawInContext: frame 46 (a 256px ring), then a
        # CGContextFillEllipseInRect disc 105 units across in the theme's exact
        # color; the ring is clipped against the bubble, the disc is not.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        renderer = DialogueRenderer(SimpleNamespace(), None, None, scale=2)
        renderer.hd_chrome = lambda: True
        renderer._hd_frame = lambda index, scale: pygame.Surface((round(128 * scale), round(128 * scale)), pygame.SRCALPHA)
        # Disc: 105 units -> 210 px, filled with the theme colors read from the binary.
        for theme, color in ((1, (188, 214, 226)), (2, (246, 174, 168)), (3, (142, 155, 156)), (0, (142, 155, 156))):
            disc = renderer.disc_frame(theme, 2)
            self.assertEqual(disc.get_size(), (210, 210))
            self.assertEqual(tuple(disc.get_at((105, 105)))[:3], color)
            self.assertEqual(disc.get_at((0, 0)).a, 0)               # a circle, not a square
        # The clip polygon is the bubble layer's frame (the box grown by its 10-unit border) inset 3 units, the top
        # corners cut 5 units (10 points).
        box = Rect(30, 296, 260, 72)
        polygon = DialogueRenderer.bubble_polygon(box)
        self.assertEqual(polygon[0], (23, 375))
        self.assertIn((28, 289), polygon)
        self.assertIn((292, 289), polygon)
        self.assertIn((23, 294), polygon)
        # The story canvas spans the whole 384-unit frame; its column is a view of it.
        self.assertEqual(renderer.wide.get_size(), ((320 + 64) * 2, 960))
        self.assertEqual(renderer.canvas.get_size(), (640, 960))
        renderer.canvas.fill((9, 9, 9, 255))
        self.assertEqual(renderer.wide.get_at((64, 0))[:3], (9, 9, 9))
        self.assertEqual(renderer.wide.get_at((63, 0)).a, 0)

    def test_footer_hints_come_from_the_string_bank_with_an_english_fallback(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.menu import MenuStrings
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        renderer = DialogueRenderer(None, None, None)
        # (worded for the input in use: owner, 2026-12-17, addon_help.prompt)
        from exp_runtime import graphics
        for kind, text in (('touch', 'Touch the screen to continue'), ('mouse', 'Click to continue'),
                           ('controller', 'Press A to continue')):
            with patch.object(graphics, 'input_kind', return_value=kind):
                self.assertEqual(renderer.footer_hint(36, 'Touch the screen to continue'), text)
        renderer.menu_strings = lambda: MenuStrings(('a',) * 36 + ('Localized',))
        self.assertEqual(renderer.footer_hint(36, 'x'), 'Localized')
        self.assertEqual(renderer.footer_hint(300, 'fallback'), 'fallback')

    def test_continue_button_only_appears_once_text_is_revealed_and_hd_is_available(self):
        # Real HD device confirmed: once dialogue text finishes revealing,
        # HD shows a "Continue" pill (resource 155, see content.HD_ASSET_MAP)
        # instead of this build's own implicit tap-anywhere affordance --
        # but that resource is genuinely HD-only, so it must stay silent
        # (not raise, not fall back to Android art) on Android-only content.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        page = SimpleNamespace(box=Rect(20, 300, 260, 72))
        # Without HD the supplied skin's own tab (draw_continue_tab) expands with continue_scale instead.
        incomplete = SimpleNamespace(engine=SimpleNamespace(
            dialogue_animation=SimpleNamespace(complete=False, continue_scale=0.0)))
        complete = SimpleNamespace(engine=SimpleNamespace(
            dialogue_animation=SimpleNamespace(complete=True, continue_scale=0.0)))

        renderer = DialogueRenderer(SimpleNamespace(hd_asset=lambda _id: None), None, None)
        before = pygame.image.tobytes(renderer.canvas, 'RGBA')
        renderer.draw_continue(incomplete, page, 0)
        self.assertEqual(pygame.image.tobytes(renderer.canvas, 'RGBA'), before)
        renderer.draw_continue(complete, page, 0)  # HD unavailable -- still silent
        self.assertEqual(pygame.image.tobytes(renderer.canvas, 'RGBA'), before)

        def opaque_frame(asset_id, index):
            surface = pygame.Surface((20, 20), pygame.SRCALPHA)
            surface.fill((200, 60, 60, 255))
            return surface

        renderer = DialogueRenderer(SimpleNamespace(hd_asset=lambda _id: b'present'), None, None)
        renderer.frame_native = opaque_frame
        renderer.text = SimpleNamespace(
            layout=lambda *a, **k: SimpleNamespace(ink_bounds=(0, 0, 0, 0)),
            draw_layout=lambda *a, **k: None)
        before = pygame.image.tobytes(renderer.canvas, 'RGBA')
        # The pill expands over 250 ms from when the text settles
        # (GameModel::expandContinue: y scale ~0 -> 1): nothing at first,
        # partial height halfway, the full pill after.
        clock = [1000]
        with patch('pygame.time.get_ticks', lambda: clock[0]):
            renderer.draw_continue(complete, page, 0)
            self.assertEqual(pygame.image.tobytes(renderer.canvas, 'RGBA'), before)
            clock[0] = 1125
            renderer.draw_continue(complete, page, 0)
            half = renderer.canvas.get_bounding_rect()
            renderer.canvas.fill((0, 0, 0, 0))
            clock[0] = 1300
            renderer.draw_continue(complete, page, 0)
            full = renderer.canvas.get_bounding_rect()
        self.assertGreater(half.height, 0)
        self.assertLess(half.height, full.height)
        self.assertNotEqual(pygame.image.tobytes(renderer.canvas, 'RGBA'), before)

    def test_the_continue_pill_never_spills_left_of_a_narrator_box_narrower_than_it(self):
        # A one-word narrator line (dialogue.py's DialoguePage.page(), which sizes a narrator box tightly around
        # its own text) can be narrower than the pill itself; it must still anchor to the box's own left edge
        # rather than overlap past it (found live: "Except...", "SMASH!" in 7_5_WeddingSmashers.exp).
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        # -6 is dialogue.py's own fixed x for every narrator box (DialoguePage.page()'s HD-font branch), not
        # something a short line pushes it to; a short line only shrinks the width.
        box = Rect(-6, 300, 40, 30)
        page = SimpleNamespace(box=box)
        complete = SimpleNamespace(engine=SimpleNamespace(dialogue_animation=SimpleNamespace(complete=True)))
        pill_size = (160, 40)                                         # 80 x 20 logical units: wider than the box

        def opaque_frame(asset_id, index):
            surface = pygame.Surface(pill_size, pygame.SRCALPHA)
            surface.fill((200, 60, 60, 255))
            return surface

        renderer = DialogueRenderer(SimpleNamespace(hd_asset=lambda _id: b'present'), None, None)
        renderer.frame_native = opaque_frame
        renderer.text = SimpleNamespace(
            layout=lambda *a, **k: SimpleNamespace(ink_bounds=(0, 0, 0, 0)),
            draw_layout=lambda *a, **k: None)
        clock = [1000]
        with patch('pygame.time.get_ticks', lambda: clock[0]):
            renderer.draw_continue(complete, page, 0)                # starts the 250 ms expansion clock
            clock[0] = 1300
            renderer.draw_continue(complete, page, 0)                # now past it: the pill is fully shown
        # The pill must never be cut off against `canvas`'s own subsurface edge either -- it must be drawn on
        # `wide`, which (like the box's own background) has real margin to spill into on a negative box.x, not
        # clamped-looking-fine-but-actually-truncated there. Checking `canvas` alone would not have caught this:
        # a subsurface still reports *a* bounding rect for whatever of the pill happens to overlap it.
        self.assertEqual(renderer.wide.get_bounding_rect().width, pill_size[0] // 2)

    def test_a_choice_not_drawn_yet_has_no_cached_details(self):
        # (v1.2.1 smoke test: the test channel's state read them before New Rules' arena test's first choice was drawn)
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        from exp_runtime.desktop_choice import ChoiceRenderer
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        renderer = ChoiceRenderer(None, None, None)
        self.assertIsNone(renderer.cached_details)

    def test_choice_timer_wheel_fills_proportionally_to_elapsed_time(self):
        # Real HD device confirmed: a timed choice shows a filling wheel,
        # not this build's own "Xs" footer text. The exact native per-frame
        # composite (resource 155, frames 12-27) isn't reproduced here (see
        # ChoiceRenderer.draw_timer_wheel's own docstring); this exercises
        # the fallback radial-sweep rendering that stands in for it.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_choice import ChoiceRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        renderer = ChoiceRenderer(None, None, None)
        page = SimpleNamespace(box=Rect(20, 20, 260, 300), theme=0)
        renderer.draw_timer_wheel(page, 10000, 10000)  # just started: no fill
        empty = pygame.image.tobytes(renderer.canvas, 'RGBA')
        renderer.canvas.fill((0, 0, 0, 0))
        renderer.draw_timer_wheel(page, 0, 10000)  # expired: fully filled
        full = pygame.image.tobytes(renderer.canvas, 'RGBA')
        self.assertNotEqual(empty, full)

    def test_choice_canvas_and_wheel_scale_with_density(self):
        # The choice panel draws at STORY_SCALE pixels per logical unit like
        # the dialogue panel, so HD art keeps its own density; its geometry
        # (here the timer wheel's center) must land on the same logical spot.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_choice import ChoiceRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        page = SimpleNamespace(box=Rect(20, 20, 260, 300), theme=0)
        centers = []
        for scale in (1, 2):
            renderer = ChoiceRenderer(None, None, None, scale=scale)
            self.assertEqual(renderer.canvas.get_size(), (320 * scale, 480 * scale))
            renderer.draw_timer_wheel(page, 5000, 10000)
            bounds = renderer.canvas.get_bounding_rect()
            centers.append(((bounds.centerx) / scale, (bounds.centery) / scale))
        self.assertAlmostEqual(centers[0][0], centers[1][0], delta=1)
        self.assertAlmostEqual(centers[0][1], centers[1][1], delta=1)

    def test_word_grid_portrait_scale_matches_the_hd_to_android_size_ratio(self):
        # Real device confirmed: word-grid portraits rendered comically
        # oversized, overlapping most of the screen -- unlike dialogue's own
        # portrait() (see test_oversized_hd_portrait_scales_the_mask_instead_
        # of_raising above), GridRenderer drew a raw, unmasked portrait with
        # no HD-vs-Android scale compensation at all. GridRenderer._hd_scale
        # mirrors DialogueRenderer's own established technique (compare
        # actual size against the Android-sourced original) without
        # reusing portrait() outright, since word-grid draws its own
        # frame/ring decoration around an unmasked cutout.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from io import BytesIO
        from exp_runtime.shs.desktop_grid import GridRenderer
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))

        def png_bytes(size):
            surface = pygame.Surface(size, pygame.SRCALPHA)
            buffer = BytesIO()
            pygame.image.save(surface, buffer, 'png')
            return buffer.getvalue()

        resources = SimpleNamespace(
            android_asset=lambda asset_id: png_bytes((128, 150)),
            read_asset=lambda asset_id: png_bytes((256, 300)))
        renderer = GridRenderer(resources, None, None)
        self.assertEqual(renderer._hd_scale(1), 2.0)

    def test_portrait_housing_rect_carries_the_hd_vertical_correction(self):
        # Real device confirmed: the Android layout bank's own portrait
        # housing rect floats the portrait ring well above where real HD
        # positions it relative to the dialogue box (measured against two
        # real-device photos of named dialogue, reference/IMG_0069.PNG and
        # IMG_0070.PNG -- see DialogueRenderer._portrait_rect). Both of the
        # bank's two housing-rect variants (mode 1 and mode 2) share this
        # correction through a single helper so draw_portrait,
        # draw_relationship and draw_notice all move together.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        seen = []
        def rectangle(layout_id, node_id):
            seen.append((layout_id, node_id))
            base = Rect(-7, 225, 128, 128) if node_id == 0x30 else Rect(199, 225, 128, 128)
            return base
        resources = SimpleNamespace(
            dialogue_layout=lambda: SimpleNamespace(bank=SimpleNamespace(rectangle=rectangle)))
        renderer = DialogueRenderer(resources, None, None)
        offset = DialogueRenderer._HD_PORTRAIT_VERTICAL_OFFSET
        self.assertEqual(renderer._portrait_rect(1), Rect(-7, 225 + offset, 128, 128))
        self.assertEqual(renderer._portrait_rect(2), Rect(199, 225 + offset, 128, 128))
        self.assertEqual(seen, [(17, 0x30), (17, 0x4e)])

    def test_relationship_slots_use_the_housings_own_side_not_always_the_right(self):
        # The layout bank carries two separately authored slot-node sets, not one mirrored at runtime: nodes
        # 54-57 ring the left (mode 1) housing, 0x54-0x57 the right (mode 2) one -- read directly off Battle of
        # the Schools: Girl's layout bank. Using the mode-2 set unconditionally (the bug) put Kelly's own
        # relationship badge (mode 1, her first line) far to the wrong side, clipping off the screen's left edge.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.ui_assets import Rect
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        rects = {
            0x30: Rect(-7, 225, 128, 128), 0x4e: Rect(199, 225, 128, 128),
            54: Rect(106, 273, 22, 22), 55: Rect(99, 254, 22, 22), 56: Rect(90, 236, 22, 22), 57: Rect(74, 223, 22, 22),
            0x54: Rect(192, 273, 22, 22), 0x55: Rect(197, 254, 22, 22), 0x56: Rect(208, 236, 22, 22), 0x57: Rect(224, 223, 22, 22)}
        resources = SimpleNamespace(
            dialogue_layout=lambda: SimpleNamespace(bank=SimpleNamespace(rectangle=lambda layout_id, node: rects[node])))
        renderer = DialogueRenderer(resources, None, None)
        self.assertEqual(renderer.relationship_slots(2), [(-60, -5), (-55, -24), (-44, -42), (-28, -55)])
        self.assertEqual(renderer.relationship_slots(1), [(60, -5), (53, -24), (44, -42), (28, -55)])

    def test_tab_toggles_panels_open_and_progress_animates_both_ways(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            self.assertEqual((ui.panels_open, ui.panels_progress), (False, 0.0))
            width, height = ui.window.get_size()
            engine = ui.session.engine
            engine.dt_view.enabled = engine.faceplace.enabled = True          # (Football Star's services 101 and 114)
            ui.panels_room = lambda: True                                     # (a window wide enough beside the game)
            ui.tick(16)
            self.assertTrue(ui.panels_open)                                   # open on their own (owner, 2026-11-12)
            ui.tick(1000)
            self.assertEqual(ui.panels_progress, 1.0)
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            self.assertFalse(ui.panels_open)                                  # closed for this episode
            ui.tick(1000)
            self.assertEqual(ui.panels_progress, 0.0)
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            ui.tick(1000)
            self.assertEqual((ui.panels_open, ui.panels_progress), (True, 1.0))
            self.assertEqual(ui.window.get_size(), (width, height))          # the window is never widened for them
            # The setting off: no panels in any episode.
            ui.side_panels_enabled = False
            ui.tick(16)
            self.assertFalse(ui.panels_open)
            ui.side_panels_enabled, ui.panels_dismissed = True, False
            # An episode that uses neither panel: none.
            engine.dt_view.enabled = engine.faceplace.enabled = False
            ui.tick(16)
            self.assertFalse(ui.panels_open)
            # Without room: Tab opens them over the whole screen (HD's panel art stood in), the story waits, Tab closes.
            engine.dt_view.enabled = True
            ui.panels_room = lambda: False
            ui.side_panels.available = lambda: True
            ui.tick(16)
            self.assertFalse(ui.panels_open)
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            self.assertTrue(ui.panels_overlay)
            ui.tick(1000)
            self.assertEqual(ui.overlay_progress, 1.0)
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            self.assertFalse(ui.panels_overlay)
            ui.tick(1000)
            self.assertEqual(ui.overlay_progress, 0.0)
            # The Options screen's Side Panels switch is the saved setting (player.json): off, nothing; on, as before.
            ui.panels_room = lambda: True
            ui.tick(16)
            self.assertTrue(ui.panels_open)
            ui.command(('pause_toggle', 'side_panels'))
            self.assertEqual((ui.side_panels_enabled, ui.panels_open), (False, False))
            ui.command(('pause_toggle', 'side_panels'))
            self.assertEqual((ui.side_panels_enabled, ui.panels_open), (True, True))
            ui.command(('pause_toggle', 'side_panels'))
            ui.tick(1000)
            # Tab is swallowed by the pause menu instead of toggling panels.
            ui.command(('menu',))
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            self.assertFalse(ui.panels_open)

    def test_the_panels_over_a_tablets_screen_are_no_bigger_than_a_point_a_point(self):
        # Owner, 2026-11-13 (iPad mini, portrait): half the screen a panel drew everything 1.7 times HD's size. With the
        # host's pixels a point known, the panels keep HD's size, still half the screen each (the wall's posts run on).
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.window = pygame.display.set_mode((1536, 2048), pygame.RESIZABLE)
            self.assertAlmostEqual(ui._overlay_geometry()[0], 1536 / 2 / 224)       # unknown: half the screen each
            ui.pixels_per_point = 2.
            self.assertEqual(ui._overlay_geometry()[0], 2.)
            ui.pixels_per_point = 4.                                              # (more than half a screen: as before)
            self.assertAlmostEqual(ui._overlay_geometry()[0], 1536 / 2 / 224)
            ui.pixels_per_point = 2.
            ui.session.engine.dt_view.enabled = ui.session.engine.faceplace.enabled = True
            ui.panels_room = lambda: False
            ui.side_panels.available = lambda: True
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            ui.tick(1000)
            drawn = {}
            with patch.object(ui.side_panels, 'draw_tree', lambda window, session, alpha, rect: drawn.update(tree=rect)), \
                    patch.object(ui.side_panels, 'draw_wall', lambda window, session, alpha, rect: drawn.update(wall=rect)), \
                    patch.object(ui, 'panels_used', lambda: (True, True)), \
                    patch.object(ui.side_panels, 'frame', lambda index, size, flip=False: pygame.Surface(size)), \
                    patch.object(ui.side_panels, 'centered', lambda *args: None):
                ui._draw_panels_overlay()
            self.assertEqual((drawn['wall'].x, drawn['wall'].width), (768, 768))
            self.assertEqual((drawn['tree'].x, drawn['tree'].width), (0, 768))
            self.assertEqual(ui.side_panels.wall_shape[0], 384)

    def test_arrow_keys_highlight_the_pause_menus_rows_and_enter_taps_them(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            key = lambda code: ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code))
            rect = pygame.Rect(0, 0, 1, 1)
            with patch.object(ui.pause_hd, 'available', return_value=False):
                ui.command(('menu',))
                ui.buttons = [(rect, ('resume',)), (rect, ('main_menu',))]
                key(pygame.K_DOWN)
                key(pygame.K_DOWN)
                key(pygame.K_DOWN)
                self.assertEqual(ui.menu_focus, ('main_menu',))
                self.assertIsNone(ui.choice_focus)                  # the choice under the menu keeps its own
                key(pygame.K_UP)
                key(pygame.K_RETURN)
                ui.tick(400)                                        # Resume's zoom out
                self.assertFalse(ui.menu_open)
                ui.command(('menu',))
                self.assertIsNone(ui.menu_focus)                    # each opening starts without a highlight
            with patch.object(ui.pause_hd, 'available', return_value=True):
                # HD's: Left / Right move a highlighted slider.
                ui.pause_hd.buttons = [(rect, ('pause_slider', 'music', rect)), (rect, ('pause_back',))]
                ui.music_volume = .5
                key(pygame.K_DOWN)
                key(pygame.K_RIGHT)
                self.assertAlmostEqual(ui.music_volume, .6)
                key(pygame.K_DOWN)
                ui.pause_hd.state.screen = 'options'
                key(pygame.K_SPACE)
                self.assertEqual((ui.pause_hd.state.screen, ui.menu_open), ('pause', True))

    def test_opening_the_menu_dismisses_a_showing_faceplace_toast(self):
        # Real device confirmed (see dtview_faceplace.FaceplaceToast): a
        # Faceplace toast has no timer of its own -- pausing with the
        # settings menu is one of its three explicit dismissal triggers.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.dtview_faceplace import FaceplaceMessage, FaceplaceToast
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.session.engine.faceplace_toast = FaceplaceToast(FaceplaceMessage('message', text='hi'))
            ui.command(('menu',))
            self.assertIsNone(ui.session.engine.faceplace_toast)

    def test_opening_the_panels_dismisses_a_showing_faceplace_toast(self):
        # Real device confirmed: opening the side panels also dismisses a
        # showing toast -- that data is visible in the panel already.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.dtview_faceplace import FaceplaceMessage, FaceplaceToast
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.session.engine.faceplace_toast = FaceplaceToast(FaceplaceMessage('message', text='hi'))
            # Without room beside the game: opening them over the screen (Tab, the button or the alert's tap) takes it.
            ui.session.engine.faceplace.enabled = True
            ui.panels_room = lambda: False
            ui.side_panels.available = lambda: True
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB))
            self.assertTrue(ui.panels_overlay)
            self.assertIsNone(ui.session.engine.faceplace_toast)

    def test_panel_margins_start_at_the_wider_background_edge_not_the_narrower_viewport(self):
        # Real device correction: the background layer is deliberately drawn
        # *wider* than self.viewport (bg_viewport, showing more of HD's true
        # 3:4 view beyond the narrower Android-authored UI canvas -- see
        # _draw_background_layer's own docstring). Panel margins used to
        # start at self.viewport's own edge, which is *inside* where that
        # wider background already extends to -- so the panel covered the
        # outermost strip of the background instead of sitting fully beside
        # it, confirmed live ("they cover up part of the background on each
        # side"). Margins must start at bg_viewport's edge instead.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.window = pygame.display.set_mode((1365, 1024), pygame.RESIZABLE)     # room beside the 3:4 frame
            ui.session.engine.dt_view.enabled = ui.session.engine.faceplace.enabled = True
            ui.render()
            ui.tick(1000)
            ui.render()
            self.assertLess(ui.bg_viewport.x, ui.viewport.x)
            self.assertGreater(ui.bg_viewport.right, ui.viewport.right)
            expected_left_margin = ui.bg_viewport.x
            expected_right_margin = ui.window.get_width() - ui.bg_viewport.right
            self.assertGreater(expected_left_margin, 0)
            self.assertGreater(expected_right_margin, 0)

    def test_a_background_window_past_the_arts_edge_keeps_its_scale_and_leaves_the_rest_uncovered(self):
        # Owner report: Cause of Death's apartment looked wider than the photo. A focal point near the art's edge puts
        # part of the 3:4 frame's window outside the 480x720 art; the clipped crop used to be stretched over the whole
        # frame (its clock 26% wider), instead of drawn at its own scale.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.render()
            art = pygame.Surface((480, 720))
            art.fill((200, 40, 40))
            ui.window.fill((0, 0, 0))
            ui.pending_background, ui.pending_background_origin = art, (240, 180)    # the art's left edge at x 0
            ui._background_layer_cache = None
            ui._draw_background_layer(ui.bg_viewport.size, ui.bg_viewport)
            (_, crop, size), scaled = ui._background_layer_cache
            self.assertLess(crop[2], 384)                                               # the window was clipped
            self.assertAlmostEqual(size[0] / crop[2], size[1] / crop[3], delta=.02)     # ... and not stretched
            self.assertEqual(ui.window.get_at((ui.bg_viewport.x + 1, ui.bg_viewport.centery))[:3], (0, 0, 0))
            self.assertEqual(ui.window.get_at((ui.bg_viewport.right - 2, ui.bg_viewport.centery))[:3], (200, 40, 40))

    def test_a_covering_background_fills_the_frame_at_an_even_scale(self):
        # Cause of Death's chapter card: its 480x720 picture is scaled evenly until it covers the 3:4 frame (owner:
        # no dead space, and no stretch).
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.render()
            art = pygame.Surface((480, 720))
            art.fill((40, 200, 40))
            ui.window.fill((0, 0, 0))
            ui.pending_background, ui.pending_background_origin = art, 'cover'
            ui._background_layer_cache = None
            ui._draw_background_layer(ui.bg_viewport.size, ui.bg_viewport)
            (_, crop, size), _ = ui._background_layer_cache
            self.assertEqual(crop[2], 480)                                              # the whole width
            self.assertAlmostEqual(size[0] / crop[2], size[1] / crop[3], delta=.02)     # even scale
            for corner in ((ui.bg_viewport.x, ui.bg_viewport.y),
                           (ui.bg_viewport.right - 1, ui.bg_viewport.bottom - 1)):
                self.assertEqual(ui.window.get_at(corner)[:3], (40, 200, 40))

    def test_the_hires_portraits_switch_shows_in_a_translated_episode_and_swaps_at_once(self):
        # Translated New Rules episodes (shs profile TRANSLATED_PORTRAIT_ART) offer "Hi-Res Portraits" on the pause
        # menu's General page too; flipping it reaches the library and drops every cached portrait, so the story
        # draws the other set on its next frame.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import contextlib
        from unittest import mock
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.desktop_picker import CharacterPickerRenderer, HdCharacterPickerRenderer
        from exp_runtime.shs.profile import TRANSLATED_PORTRAIT_ART
        import pygame

        self.addCleanup(pygame.quit)
        pack_id = 31300                                 # New Rules
        self.assertIn(pack_id, TRANSLATED_PORTRAIT_ART)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            resources.library.hires_portraits = True
            ui = Desktop(Session(resources), audio=False)
            self.assertNotIn('hires_portraits', ui._pause_settings())          # an ordinary episode: no switch
            resources.record = dict(resources.record, pack_id=pack_id)
            self.assertIs(ui._pause_settings()['hires_portraits'], True)
            saved = []
            ui.on_settings = lambda: saved.append(ui.hires_portraits)
            ui.images[26200] = None
            caches = [DialogueRenderer.portrait, DialogueRenderer.hd_portrait, DialogueRenderer._portrait_parts,
                      DialogueRenderer.portrait_group, DialogueRenderer._window_portrait,
                      CharacterPickerRenderer.portrait, HdCharacterPickerRenderer.portrait]
            with contextlib.ExitStack() as stack:
                cleared = [stack.enter_context(mock.patch.object(cache, 'cache_clear')) for cache in caches]
                ui.command(('pause_toggle', 'hires_portraits'))
            self.assertEqual((ui.hires_portraits, resources.library.hires_portraits, saved), (False, False, [False]))
            self.assertEqual(len(ui.images), 0)
            self.assertTrue(all(clear.called for clear in cleared))
            ui.command(('pause_toggle', 'hires_portraits'))
            self.assertEqual((ui.hires_portraits, resources.library.hires_portraits), (True, True))

    def test_the_smartphone_music_switch_shows_in_translated_11_episodes_and_leaves_its_effects_alone(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from unittest.mock import MagicMock
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_pause_hd import SMARTPHONE_MUSIC_LABEL
        from exp_runtime.menu import preference_defaults
        import pygame

        self.addCleanup(pygame.quit)
        resources = Resources(branching_program())
        ui = Desktop(Session(resources), audio=False)
        self.assertNotIn('smartphone_music', ui._pause_settings())              # an ordinary episode
        resources.record = dict(resources.record, pack_id=31600, episode_id=1)
        self.assertIs(ui._pause_settings()['smartphone_music'], True)
        heard = []
        ui._sound = lambda key, read: (heard.append(key), MagicMock())[1]
        ui._play_sounds([26982, 8008])
        saved = []
        ui.on_settings = lambda: saved.append(ui.smartphone_music)
        ui.command(('pause_toggle', 'smartphone_music'))
        self.assertEqual(saved, [False])
        ui._play_sounds([26982, 8008])
        self.assertEqual(heard, [26982, 8008] * 2)                              # '11's own, on and off
        self.assertIs(preference_defaults()['smartphone_music'], True)
        self.assertEqual(SMARTPHONE_MUSIC_LABEL, 'Smartphone Music')

    def test_a_translated_11_episodes_music_is_heard_only_with_the_switch_on(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from unittest.mock import MagicMock
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        resources = Resources(branching_program())
        resources.record = dict(resources.record, pack_id=31600, episode_id=1)
        ui = Desktop(Session(resources), audio=False)
        ui.audio, ui.music_stream = True, MagicMock(volume=ui.music_volume)
        engine = ui.session.engine
        engine.music_id, engine.music_serial = 8201, engine.music_serial + 1
        ui._sync_music()
        self.assertEqual(ui.music_stream.play.call_count, 1)                    # on (the default)
        ui.smartphone_music = False
        ui._sync_music()
        ui.music_stream.disable.assert_called_once()                            # off: as the Music switch goes off
        self.assertIs(ui.music_stream.update.call_args.kwargs['enabled'], False)
        engine.music_id, engine.music_serial = 8217, engine.music_serial + 1
        ui._sync_music()
        self.assertEqual(ui.music_stream.play.call_count, 1)                    # and a new request goes unheard
        ui.smartphone_music = True
        engine.music_id, engine.music_serial = 8201, engine.music_serial + 1
        ui._sync_music()
        self.assertEqual(ui.music_stream.play.call_count, 2)

    def test_the_ms3_characters_switch_shows_in_x360_episodes_and_swaps_at_once(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_pause_hd import MS3_CHARACTERS_LABEL
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            resources.library.ms3_characters = False
            ui = Desktop(Session(resources), audio=False)
            self.assertNotIn('ms3_characters', ui._pause_settings())            # an ordinary episode
            resources.record = dict(resources.record, pack_id=31300)
            self.assertNotIn('ms3_characters', ui._pause_settings())            # New Rules
            for episode in (1, 2, 3, 4):                                        # all four X360 episodes
                resources.record = dict(resources.record, pack_id=31400, episode_id=episode)
                self.assertIs(ui._pause_settings()['ms3_characters'], False)
            saved = []
            ui.on_settings = lambda: saved.append(ui.ms3_characters)
            ui.images[26200] = None
            ui.command(('pause_toggle', 'ms3_characters'))
            self.assertEqual((ui.ms3_characters, resources.library.ms3_characters, saved), (True, True, [True]))
            self.assertEqual(len(ui.images), 0)
        self.assertEqual(MS3_CHARACTERS_LABEL, 'MS3 Characters')

    def test_the_java_look_switch_shows_in_brew_episodes_and_swaps_at_once(self):
        # Hot swappable, as the portrait switches are (owner, 2026-11-06): every picture the look changes is drawn afresh,
        # the frame's backdrop for both box colours and a time badge on screen too.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from unittest import mock
        from exp_runtime import desktop_brew_catch
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_pause_hd import JAVA_LOOK_LABEL
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary, mock.patch.object(desktop_brew_catch, 'library_has_java_look', lambda library: True):
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            resources.library.java_look = False
            ui = Desktop(Session(resources), audio=False)
            self.assertNotIn('java_look', ui._pause_settings())                 # an ordinary episode
            for pack in (31100, 31200):                                         # '07's stories never had it (owner)
                resources.record = dict(resources.record, pack_id=pack)
                self.assertNotIn('java_look', ui._pause_settings())
            resources.record = dict(resources.record, pack_id=31000)            # the '08 Campaign
            self.assertIs(ui._pause_settings()['java_look'], False)
            saved = []
            ui.on_settings = lambda: saved.append(ui.java_look)
            ui.images[26999] = None
            ui._frame_backdrop_cache = ('key', {26991: None, 26999: None})
            ui.badge_hd._tab_cache = ('badge', None)
            ui.command(('pause_toggle', 'java_look'))
            self.assertEqual((ui.java_look, resources.library.java_look, saved), (True, True, [True]))
            self.assertEqual((len(ui.images), ui._frame_backdrop_cache, ui.badge_hd._tab_cache), (0, (None, {}), None))
        self.assertEqual(JAVA_LOOK_LABEL, "Java '08 Look")

    def test_the_x360_episodes_offer_the_minigames_switch_where_they_have_minigames_and_never_hi_res(self):
        # The Hi-Res switch is New Rules' (owner, 2026-11-01); Use Translated Mini-Games goes where there's something to
        # switch: every New Rules episode, and the X360's but Day of Diss.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_pause_hd import ARENA_MINIGAMES_LABEL
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            self.assertNotIn('arena_minigames', ui._pause_settings())            # an ordinary episode
            for pack, episode, hires, minigames in ((31300, 7, True, True), (31400, 1, False, False),
                                                    (31400, 2, False, True), (31400, 3, False, True)):
                with self.subTest(pack=pack, episode=episode):
                    resources.record = dict(resources.record, pack_id=pack, episode_id=episode)
                    settings = ui._pause_settings()
                    self.assertEqual('hires_portraits' in settings, hires)
                    self.assertEqual('arena_minigames' in settings, minigames)
                    self.assertEqual('arena_skin' in settings and pack == 31400, False)  # the arena's look is New Rules'
        self.assertEqual(ARENA_MINIGAMES_LABEL, 'Use Translated Mini-Games')

    def test_a_translated_episode_shows_its_own_backdrop_where_the_art_leaves_the_frame_black(self):
        # Translated New Rules episodes (pack 31300) carry New Rules' UI backdrop (shs/profile.py
        # TRANSLATED_FRAME_BACKDROP); their 3:1 strips leave bands above and below. Other episodes keep black.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.shs.profile import TRANSLATED_FRAME_BACKDROP
        import pygame

        self.addCleanup(pygame.quit)
        pack_id = 31300                                 # New Rules (the X360 translations, 31400, work the same)
        asset_id = TRANSLATED_FRAME_BACKDROP[pack_id]
        with tempfile.TemporaryDirectory() as temporary:
            for translated in (True, False):
                resources = Resources(branching_program())
                resources.library.directory = Path(temporary)
                ui = Desktop(Session(resources), audio=False)
                ui.render()
                backdrop = pygame.Surface((384, 512))
                backdrop.fill((30, 60, 150))
                path = Path(temporary) / 'backdrop.png'
                pygame.image.save(backdrop, str(path))
                resources.record = dict(resources.record, pack_id=pack_id if translated else 1)
                resources.exists = lambda rid: rid == asset_id
                resources.read_asset = lambda rid, data=path.read_bytes(): data
                strip = pygame.Surface((480, 160))
                strip.fill((200, 40, 40))
                ui.window.fill((0, 0, 0))
                ui.pending_background, ui.pending_background_origin = strip, (240, 180)
                ui._background_layer_cache = None
                ui._draw_background_layer(ui.bg_viewport.size, ui.bg_viewport)
                band = (30, 60, 150) if translated else (0, 0, 0)
                for y in (ui.bg_viewport.y + 1, ui.bg_viewport.bottom - 2):
                    self.assertEqual(ui.window.get_at((ui.bg_viewport.centerx, y))[:3], band)
                self.assertEqual(ui.window.get_at(ui.bg_viewport.center)[:3], (200, 40, 40))

    def _location_ui(self, temporary):
        """A Desktop drawing Cause of Death's location layer on its own clock: (ui, clock, draw(art, origin))."""
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        resources = Resources(branching_program())
        resources.library.directory = Path(temporary)
        ui = Desktop(Session(resources), audio=False)
        ui.render()
        ui.dialogue_renderer.game_id = lambda: 'cod'
        clock = [0]
        ticks = patch('pygame.time.get_ticks', lambda: clock[0])
        ticks.start()
        self.addCleanup(ticks.stop)
        ui.location_shown = ui.location_changing = None

        def draw(art, origin):
            ui.pending_background, ui.pending_background_origin, ui.pending_background_alpha = art, origin, 255
            ui._draw_background_layer(ui.bg_viewport.size, ui.bg_viewport)
            return tuple(ui.window.get_at(ui.bg_viewport.center))[:3]
        return ui, clock, draw

    def test_a_new_location_picture_crossfades_in_over_a_quarter_second(self):
        # zazatree's lighttouch recordings: scene pictures crossfade (Core Animation's implicit contents action on the
        # location layer, ~0.25 s, the default ease); ours used to cut in one frame.
        import pygame
        from exp_runtime.location_pan import default_ease
        with tempfile.TemporaryDirectory() as temporary:
            ui, clock, draw = self._location_ui(temporary)
            cabin, dark = pygame.Surface((480, 720)), pygame.Surface((480, 720))
            cabin.fill((200, 200, 200))
            dark.fill((0, 0, 0))
            self.assertEqual(draw(cabin, (160, 180)), (200, 200, 200))
            clock[0] = 1000
            self.assertEqual(draw(dark, (160, 180)), (200, 200, 200))            # starts from the old picture
            clock[0] = 1125
            self.assertAlmostEqual(draw(dark, (160, 180))[0], 200 * (1 - default_ease(.5)), delta=3)
            clock[0] = 1250
            self.assertEqual(draw(dark, (160, 180)), (0, 0, 0))
            clock[0] = 2000
            self.assertEqual(draw(dark, (160, 180)), (0, 0, 0))                  # the same picture: no change

    def test_a_crossfade_whose_new_picture_goes_away_still_fades_the_old_one_where_it_was(self):
        # g54, 2026-12-17: pausing within a quarter second of a CoD scene change (Secret in the Shadows, resumed) left
        # the fade with an outgoing picture but no placement to draw it at, and the app closed (TypeError in _blit_art).
        import pygame
        from exp_runtime.location_pan import default_ease
        with tempfile.TemporaryDirectory() as temporary:
            ui, clock, draw = self._location_ui(temporary)
            cabin, dark = pygame.Surface((480, 720)), pygame.Surface((480, 720))
            cabin.fill((200, 200, 200))
            dark.fill((0, 0, 0))
            draw(cabin, (160, 180))
            clock[0] = 1000
            draw(dark, (160, 180))                                              # the crossfade starts
            clock[0] = 1125
            self.assertAlmostEqual(draw(None, (160, 180))[0], 200 * (1 - default_ease(.5)), delta=3)
            clock[0] = 1250
            self.assertEqual(draw(None, (160, 180)), (0, 0, 0))
            self.assertIsNone(ui.location_changing)

    def test_cod_message_panel_fades_the_picture_to_black_and_the_dialogue_out_over_itself(self):
        import pygame
        from exp_runtime.location_pan import default_ease
        with tempfile.TemporaryDirectory() as temporary:
            ui, clock, draw = self._location_ui(temporary)
            room = pygame.Surface((480, 720))
            room.fill((200, 200, 200))
            dialogue = SimpleNamespace(name='dialogue', details={})
            panel = SimpleNamespace(name='message_panel', details={})
            line = pygame.Surface((10, 10), pygame.SRCALPHA)
            line.fill((255, 0, 0, 255))
            spot = pygame.Rect(ui.bg_viewport.x, ui.bg_viewport.y, 10, 10)
            with patch.object(ui.session, 'pending', dialogue):
                draw(room, (160, 180))
                ui._panel_handover([(line, spot)])
            with patch.object(ui.session, 'pending', panel):
                clock[0] = 1000
                self.assertEqual(draw(None, (160, 240)), (200, 200, 200))    # starts from the picture
                ui._panel_handover([])
                self.assertEqual(tuple(ui.window.get_at(spot.topleft))[:3], (255, 0, 0))
                clock[0] = 1125
                self.assertAlmostEqual(draw(None, (160, 240))[0], 200 * (1 - default_ease(.5)), delta=3)
                ui.window.fill((0, 0, 0), spot)
                ui._panel_handover([])
                self.assertAlmostEqual(ui.window.get_at(spot.topleft)[0], 255 * (1 - default_ease(.5)), delta=3)
                clock[0] = 1250
                self.assertEqual(draw(None, (160, 240)), (0, 0, 0))
                ui.window.fill((0, 0, 0), spot)
                ui._panel_handover([])
                self.assertEqual(tuple(ui.window.get_at(spot.topleft))[:3], (0, 0, 0))
                self.assertIsNone(ui.ui_handover)

    def test_cod_message_panel_clicks_when_continue_is_tapped_after_its_wait(self):
        from exp_runtime.message_panel import MessagePanel
        with tempfile.TemporaryDirectory() as temporary:
            ui, clock, draw = self._location_ui(temporary)
            ui.session.engine.message_panel = MessagePanel('Cause of Death', 'Thanks for playing!', 4000)
            action = SimpleNamespace(name='message_panel', details={})
            with patch.object(ui.session, 'pending', action), patch.object(ui, '_answer') as answer, \
                    patch.object(ui, '_menu_sound') as sound:
                ui.command(('continue',))                 # still "Wait (1)": no click
                sound.assert_not_called()
                ui.session.engine.message_panel.tick(1000)
                ui.command(('continue',))
                sound.assert_called_once_with()
                self.assertEqual(answer.call_count, 2)

    def test_shs_message_panel_keeps_its_background_and_no_handover(self):
        import pygame
        with tempfile.TemporaryDirectory() as temporary:
            ui, clock, draw = self._location_ui(temporary)
            ui.dialogue_renderer.game_id = lambda: 'shs'
            ui.dialogue_renderer.has_hd_bundle = lambda: False
            room = pygame.Surface((480, 720))
            room.fill((200, 200, 200))
            with patch.object(ui.session, 'pending', SimpleNamespace(name='dialogue', details={})):
                ui._panel_handover([(pygame.Surface((10, 10)), pygame.Rect(0, 0, 10, 10))])
            with patch.object(ui.session, 'pending', SimpleNamespace(name='message_panel', details={})):
                clock[0] = 1000
                self.assertEqual(draw(room, (160, 240)), (200, 200, 200))
                ui._panel_handover([])
                self.assertIsNone(ui.ui_handover)

    def test_the_chapter_card_sets_its_picture_without_a_crossfade_and_its_exit_glides(self):
        # SHSUIChapterScreen::animate turns the implicit actions off around its picture; its internalTransitionOff
        # resets the layer's scale and position with them on, so the card's framing glides into the scene's.
        import pygame
        with tempfile.TemporaryDirectory() as temporary:
            ui, clock, draw = self._location_ui(temporary)
            cabin, docks, bar = (pygame.Surface((480, 720)) for _ in range(3))
            cabin.fill((200, 0, 0))
            docks.fill((0, 200, 0))
            bar.fill((0, 0, 200))
            draw(cabin, (160, 180))
            with patch.object(ui.session, 'pending', SimpleNamespace(name='presentation', details={})):
                clock[0] = 1000
                self.assertEqual(draw(docks, 'cover'), (0, 200, 0))             # no crossfade into the card
                card = ui.location_shown[1]
            clock[0] = 5000
            draw(bar, (160, 180))
            scene = ui.location_shown[1]
            self.assertNotEqual(card, scene)
            clock[0] = 5125
            middle = draw(bar, (160, 180))
            self.assertTrue(0 < middle[1] < 200 and 0 < middle[2] < 200)        # both pictures, mid-crossfade
            self.assertEqual(ui._background_placement(bar, ui.bg_viewport.size), scene)
            clock[0] = 5250
            self.assertEqual(draw(bar, (160, 180)), (0, 0, 200))
            self.assertIsNone(ui.location_changing)

    def test_episode_complete_freezes_on_the_last_real_background_not_a_blank_one(self):
        # engine.py's own scene teardown resets panel.background_id to -1 once the episode exits (confirmed in
        # test_episode_exit.py's test_scene_teardown_...); found live: without a fallback, the "Episode complete"
        # screen behind the end-of-episode card -- and, through Desktop.snapshot(), the card's own sepia
        # backdrop -- showed no picture at all there instead of freezing on the last real scene the way pausing
        # mid-scene already does (panel.background_id is still valid then).
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from io import BytesIO
        from exp_runtime.desktop import Desktop
        from exp_runtime.engine import EngineAction, PanelState
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            surface = pygame.Surface((64, 64), pygame.SRCALPHA)
            surface.fill((80, 140, 200, 255))
            stream = BytesIO()
            pygame.image.save(surface, stream, 'x.png')
            picture = stream.getvalue()

            def read_asset(resource_id):
                if resource_id == 42:
                    return picture
                raise OSError(f'no such test asset {resource_id}')

            resources.read_asset = read_asset
            ui = Desktop(Session(resources), audio=False)
            ui.session.engine.panel.background_id = 42
            ui.render()
            self.assertEqual(ui.last_background_id, 42)
            self.assertIsNotNone(ui.pending_background)          # sanity: the normal, still-valid-scene path works
            # Simulate the episode having just exited (engine.py's own teardown, reproduced directly rather than
            # scripting a real exit): the panel resets and pending becomes a plain episode_exit action.
            ui.session.engine.panel = PanelState()
            ui.session.pending = EngineAction('episode_exit', ui.session.pending.request, False)
            self.assertEqual(ui.session.engine.panel.background_id, -1)
            ui.render()
            self.assertIsNotNone(ui.pending_background)
            self.assertEqual(ui.pending_background.get_size(), (64, 64))

    def test_a_brew_card_shows_its_date_as_the_title_but_its_preview_keeps_the_story_name(self):
        # Owner, 2026-11-07: in BREW '07 (TRANSLATED_DATE_FIRST_PACKS) the date matters most, so the card swaps its title and
        # subtitle; a capture (the episode's preview picture) keeps the story's name as the title.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from types import SimpleNamespace
        from exp_runtime.desktop import Desktop, _DateFirstCard
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            card = dict(title='CS Idol', subtitle='Monday, March 1', asset_id=1)
            # (Fall '06, 31200, keeps the title on top: its cards are week cards, `Week 1 of 13` over the dates. So does '08, 31000:
            # one card per story, where the date matters less; owner, 2026-11-11.)
            for pack_id, capture, subtitle, expected in ((31100, False, True, True), (31000, False, True, False), (31200, False, True, False),
                                                         (31100, True, True, False), (1, False, True, False),
                                                         (31100, False, False, False)):
                resources.record = dict(resources.record, pack_id=pack_id)
                ui.capture = capture
                self.assertEqual(ui._date_first(dict(card, subtitle=card['subtitle'] if subtitle else '')), expected,
                                 (pack_id, capture, subtitle))
            ui.session.pending = SimpleNamespace(name='presentation', details=card, request=None)
            seen = _DateFirstCard(ui.session)
            self.assertEqual((seen.pending.details['title'], seen.pending.details['subtitle']), ('Monday, March 1', 'CS Idol'))
            self.assertEqual((seen.pending.name, seen.engine), ('presentation', ui.session.engine))
            self.assertEqual(card['title'], 'CS Idol')              # the session's own card is untouched

    def test_a_translated_episodes_end_card_keeps_its_frame_backdrop_under_the_last_scene(self):
        # The end-of-episode card's sepia backdrop (Desktop.snapshot) stretches an ordinary episode's last scene over
        # the frame; a translated pack's 3:1 strip stays where the episode showed it, over its TRANSLATED_FRAME_BACKDROP
        # (owner: New Rules' end card keeps the frame under the sepia).
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from io import BytesIO
        from exp_runtime.desktop import Desktop
        from exp_runtime.engine import EngineAction, PanelState
        from exp_runtime.shs.profile import TRANSLATED_FRAME_BACKDROP
        import pygame

        self.addCleanup(pygame.quit)
        pack_id = 31300
        backdrop_id = TRANSLATED_FRAME_BACKDROP[pack_id]

        def png(size, color):
            surface = pygame.Surface(size)
            surface.fill(color)
            stream = BytesIO()
            pygame.image.save(surface, stream, 'x.png')
            return stream.getvalue()

        assets = {42: png((480, 160), (200, 40, 40)), backdrop_id: png((384, 512), (30, 60, 150))}

        def read_asset(resource_id):
            if resource_id in assets:
                return assets[resource_id]
            raise OSError(f'no such test asset {resource_id}')

        with tempfile.TemporaryDirectory() as temporary:
            for translated in (True, False):
                resources = Resources(branching_program())
                resources.library.directory = Path(temporary)
                resources.read_asset = read_asset
                ui = Desktop(Session(resources), audio=False)
                resources.record = dict(resources.record, pack_id=pack_id if translated else 1)
                resources.exists = lambda rid: rid in assets
                ui.session.engine.panel.background_id = 42
                ui.render()
                ui.session.engine.panel = PanelState()
                ui.session.pending = EngineAction('episode_exit', ui.session.pending.request, False)
                ui._background_layer_cache = None
                ui.error = None                     # the fixture has no choice skin, which the first render reported
                ui.render()
                self.assertEqual(ui.pending_background_origin is None, not translated)
                band = (30, 60, 150) if translated else (200, 40, 40)
                self.assertEqual(ui.window.get_at((ui.bg_viewport.centerx, ui.bg_viewport.y + 1))[:3], band)
                self.assertEqual(ui.window.get_at(ui.bg_viewport.center)[:3], (200, 40, 40))

    def test_chrome_image_normalizes_an_oversized_hd_icon_back_to_android_size(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from io import BytesIO
        from exp_runtime.desktop_dialogue import DialogueRenderer
        import pygame

        self.addCleanup(pygame.quit)
        pygame.display.init()
        pygame.display.set_mode((256, 300))
        # Relationship icons (3010-3012) were confirmed to silently double
        # in size (22x24 -> 44x48) through the generalized HD-asset
        # fallback -- nothing downstream was scaling them back down. See
        # legacy/findings.md, "Chrome icons render oversized with an HD ipa".
        oversized = pygame.Surface((44, 48), pygame.SRCALPHA)
        oversized.fill((10, 20, 30, 255))
        android_reference = pygame.Surface((22, 24), pygame.SRCALPHA)
        buffer = BytesIO()
        pygame.image.save(android_reference, buffer, 'PNG')
        resources = SimpleNamespace(android_asset=lambda asset_id: buffer.getvalue())
        renderer = DialogueRenderer(resources, None, lambda _: oversized)
        image = renderer.chrome_image(3010)
        self.assertEqual(image.get_size(), (22, 24))
        # A same-size asset (no HD ipa, or a chrome id HD never touches)
        # must not be resampled at all.
        same_size = pygame.Surface((22, 24), pygame.SRCALPHA)
        renderer2 = DialogueRenderer(resources, None, lambda _: same_size)
        self.assertIs(renderer2.chrome_image(3010), same_size)
        self.assertIsNone(renderer.chrome_image(-1))

    def test_hd_gear_touch_area_is_the_icon_including_the_side_margin(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.window = pygame.display.set_mode((768, 1024), pygame.RESIZABLE)
            ui.render()
            ui.dialogue_renderer.hd_chrome = lambda: True
            ui.buttons.append((pygame.Rect(0, 0, 1, 1), ('menu',)))    # the screen offers the gear
            frame, unit = ui.bg_viewport, ui.bg_viewport.width / 384
            # The gear's left third lies in the 32-unit margin outside the UI column. Its touch area is the visible gear
            # (centre (23.5, 486.5), radius 30), not the frame's box or the screens' column rect (-32, 422, 92, 58),
            # which reached far onto the bar (owner, 2026-11-07).
            menu = (pygame.Rect(-48, 633, 138, 87), ('menu',))           # the column rect, in canvas pixels
            for x, y in ((23.5, 486.5), (1, 486), (23.5, 460), (23.5, 511), (50, 486), (42, 505)):
                ui.menu_open = False
                ui.buttons = [menu]
                for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):     # held, then released to open
                    ui.handle_event(pygame.event.Event(kind, button=1, pos=(frame.x + x * unit, frame.y + y * unit)))
                self.assertTrue(ui.menu_open, (x, y))
            ui.menu_open = False
            for x, y in ((66, 477), (75, 477), (33, 447), (0, 445), (60, 455)):
                ui.buttons = [menu]
                for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                    ui.handle_event(pygame.event.Event(kind, button=1, pos=(frame.x + x * unit, frame.y + y * unit)))
                self.assertFalse(ui.menu_open, (x, y))

    def test_a_tap_in_a_lines_first_moments_is_ignored(self):
        # shshd-runtime: CONTINUE_GUARD_MS keeps a double click that advanced one line from also finishing or
        # skipping the next.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import CONTINUE_GUARD_MS, Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            words, (name, first, second) = text_words('Kim', 'The first line.', 'The second line.')
            resources = Resources(vm_program(*host_call(15, name, first), *host_call(15, name, second), 0x33,
                                             words=words))
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.session.tick(5000)                                   # the first line, fully shown
            line = ui.session.pending
            ui.command(('continue',))
            self.assertIsNot(ui.session.pending, line)              # advanced to the second line
            second_line = ui.session.pending
            before = ui.session.snapshot()
            ui.command(('continue',))                               # the double click's second tap
            self.assertEqual(ui.session.snapshot(), before)
            ui.session.tick(CONTINUE_GUARD_MS)
            ui.command(('continue',))                               # a deliberate tap after it
            self.assertTrue(ui.session.engine.dialogue_animation.finish_requested
                            or ui.session.pending is not second_line)

    def test_a_queued_transition_runs_blinds_around_the_answer(self):
        # SHS HD's GameModel (fade_transition.py): the panel stays under the closing blinds with the script held, the
        # script runs once they are shut, and the next panel is revealed with input off throughout.
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        from exp_runtime.fade_transition import FadeTransition
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            words, (title, text) = text_words('Title', 'Body')
            resources = Resources(vm_program(*host_call(16, 2), *host_call(33, title, text, 4000),
                                             *host_call(33, title, text, 4000), 0x33, words=words))
            resources.library.directory = Path(temporary)
            resources.library.hd_app_version = lambda: '1.4.38'          # the HD bundle's own transition model
            ui = Desktop(Session(resources), audio=False)
            ui.window = pygame.display.set_mode((768, 1024), pygame.RESIZABLE)
            transition = ui.session.engine.scene_transition
            self.assertIsInstance(transition, FadeTransition)
            self.assertEqual(ui.session.pending.name, 'message_panel')
            ui.session.engine.scene_value = 2
            ui.session.tick(5000)
            first = ui.session.pending
            ui.command(('continue',))
            self.assertEqual((transition.selector, transition.phase), (2, 4))
            self.assertIs(ui.session.pending, first)                # held: the script has not run yet
            before = ui.session.snapshot()
            ui.command(('continue',))                               # input is off while the blinds run
            ui.command(('menu',))
            self.assertFalse(ui.menu_open)
            self.assertEqual(ui.session.snapshot(), before)
            ui._draw_transition()
            ui.tick(1499)
            self.assertIs(ui.session.pending, first)
            ui.tick(1)                                              # shut: the callback, then the next panel
            self.assertIsNot(ui.session.pending, first)
            self.assertEqual((ui.session.pending.name, transition.phase), ('message_panel', 3))
            ui._draw_transition()
            ui.tick(1800)                                           # 0.3 s wait, then 1.2 s of opening
            self.assertFalse(ui.session.transitioning)

    def test_window_input_save_load_and_resized_mouse_coordinates(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.session.tick(250)
            ui.render()
            saved = ui.session.snapshot()
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
            self.assertEqual(ui.session.snapshot(), saved)  # Enter cannot invent a choice.
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F5))
            self.assertTrue(ui.session.save_path.exists())
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
            self.assertEqual(ui.session.pending.details['text'], 'Went right.')
            ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F9))
            self.assertEqual(ui.session.snapshot(), saved)
            self.assertEqual(ui.fade['phase'], 'in')            # (F6: a load fades in from black, as Undo's does)
            ui.fade = None
            ui.window = pygame.display.set_mode((800, 600), pygame.RESIZABLE)
            ui.render()
            rect = next(rect for rect, command in ui.buttons if command == ('choose', 0))
            x = ui.viewport.x + rect.centerx * ui.viewport.width / 480
            y = ui.viewport.y + rect.centery * ui.viewport.height / 720
            ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x, y)))
            self.assertEqual(ui.session.snapshot(), saved)
            ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(x, y)))
            self.assertEqual(ui.session.pending.details['text'], 'Went left.')
            self.assertIsNone(ui.error)
            self.assertFalse(ui.handle_event(pygame.event.Event(pygame.QUIT)))

    def test_arrow_keys_focus_a_choice_and_enter_picks_it(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.render()
            key = lambda code: ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code))
            key(pygame.K_DOWN)
            self.assertEqual(ui.choice_focus, 0)                # the first press selects the top row
            key(pygame.K_DOWN)
            key(pygame.K_DOWN)
            self.assertEqual(ui.choice_focus, 1)                # and stops at the last one
            ui.render()
            key(pygame.K_UP)
            self.assertEqual(ui.choice_focus, 0)
            ui.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(0, 0), rel=(1, 1), buttons=(0, 0, 0)))
            self.assertIsNone(ui.choice_focus)                  # the mouse takes over
            key(pygame.K_UP)
            self.assertEqual(ui.choice_focus, 1)                # Up first selects the bottom row
            ui.tick(250)                                        # past the menu's 250 ms attachment
            key(pygame.K_RETURN)
            self.assertEqual(ui.session.pending.details['text'], 'Went right.')
            ui.render()
            self.assertIsNone(ui.choice_focus)

    def test_enter_with_nothing_highlighted_shows_the_first_choice(self):
        # (ROADMAP 3.74, 2026-12-17: a controller's confirm did nothing on a choice until the D-pad moved)
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with tempfile.TemporaryDirectory() as temporary:
            resources = Resources(branching_program())
            resources.library.directory = Path(temporary)
            ui = Desktop(Session(resources), audio=False)
            ui.render()
            ui.tick(250)
            key = lambda code: ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code))
            key(pygame.K_RETURN)
            self.assertEqual(ui.choice_focus, 0)                # shown, not picked
            self.assertNotEqual(ui.session.pending.details.get('text'), 'Went left.')
            key(pygame.K_RETURN)
            self.assertEqual(ui.session.pending.details['text'], 'Went left.')

    @unittest.skipUnless((LIBRARY / 'library.json').is_file(), 'user library is not present')
    def test_original_dialogue_fonts_on_opening_and_saved_choice_branches(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.content import ContentLibrary
        from exp_runtime.desktop import Desktop
        import pygame

        self.addCleanup(pygame.quit)
        with ContentLibrary(LIBRARY) as library:
            resources = library.open_episode('The_New_Girl.exp')
            ui = Desktop(Session(resources), audio=False)
            screens = 0
            while ui.session.pending.name in ('presentation', 'dialogue') and screens < 100:
                ui.render()
                self.assertIsNone(ui.error)
                answer_screen(ui.session)
                screens += 1
            self.assertEqual(screens, 35)
            self.assertEqual(ui.session.pending.name, 'choice')
            saved = ui.session.snapshot()
            for choice in (0, 1):
                ui.session = Session.from_snapshot(resources, saved)
                answer_screen(ui.session, choice)          # past the choice's 250 ms attachment
                ui.render()
                self.assertIsNone(ui.error)
                self.assertEqual(ui.session.pending.name, 'dialogue')
            self.assertIn('ArialRoundedMTBold16', ui.story_text.fonts)
            self.assertIn('TrebuchetMS_Italic16', ui.story_text.fonts)
            self.assertTrue(any(name.startswith('PajamaHip') for name in ui.story_text.fonts))

    def test_continue_tab_tracks_box_theme_and_reveal_without_drawing_side_effects(self):
        from unittest.mock import Mock, patch
        from exp_runtime.desktop_dialogue import DialogueRenderer
        from exp_runtime.dialogue_animation import DialogueAnimation
        from exp_runtime.ui_assets import Rect
        import pygame
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        pygame.display.init(); pygame.display.set_mode((320, 480))
        self.addCleanup(pygame.quit)
        text = Mock()
        text.font.return_value = SimpleNamespace(cap_height=10)
        text.layout.return_value = SimpleNamespace(ink_bounds=(0, 0, 50, 10))
        renderer = DialogueRenderer(None, text, None)
        def frame(asset, index):
            self.assertEqual(asset, 126)
            tab = pygame.Surface((99, 17), pygame.SRCALPHA)
            tab.fill((index * 20, 100, 150, 255))
            return tab
        renderer.frame = frame
        motion = DialogueAnimation(10)
        with patch('exp_runtime.desktop_dialogue.MenuStrings.load', return_value={29: 'Continue'}):
            for theme, index in ((1, 5), (2, 3), (3, 6), (-1, 4)):
                for box in (Rect(13, 55, 294, 68), Rect(25, 115, 130, 40)):
                    renderer.canvas.fill((0, 0, 0))
                    renderer.draw_continue_tab(box, theme, motion)
                    self.assertEqual(tuple(renderer.canvas.get_at((box.x + box.width - 50, box.y + box.height))[:3]), (0, 0, 0))
                    motion.settle()
                    renderer.draw_continue_tab(box, theme, motion)
                    self.assertEqual(tuple(renderer.canvas.get_at((box.x + box.width - 50, box.y + box.height + 8))[:3]),
                                     (index * 20, 100, 150))
                    self.assertEqual(tuple(renderer.canvas.get_at((box.x + box.width, box.y + box.height + 8))[:3]), (0, 0, 0))
                    self.assertEqual(motion.continue_ms, 250)
                    motion.next_page(10)
            self.assertEqual(text.draw_layout.call_count, 4)
            self.assertTrue(all(call.args[1] == 'TrebuchetMS_Bold14' for call in text.draw_layout.call_args_list))

    def test_held_choice_cancels_on_drag_and_deal_change(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop import Desktop
        from test_minigames import word_resources
        self.addCleanup(pygame.quit)
        ui = Desktop(Session(word_resources()), audio=False)
        ui.tick(200)
        ui.tick(200)
        # Authored host buttons exercise the production input path without art.
        ui.viewport = pygame.Rect(0, 0, 480, 720)
        ui.buttons = [(pygame.Rect(20, 20, 100, 50), ('choose', 0)),
                      (pygame.Rect(20, 80, 100, 50), ('choose', 1))]
        def pointer(kind, pos=(40, 40)):
            ui.handle_event(pygame.event.Event(kind, button=1, pos=pos))
        before = ui.session.snapshot()
        pointer(pygame.MOUSEBUTTONDOWN)
        self.assertEqual(ui.press.pressed, ('choose', 0))
        self.assertEqual(ui.session.snapshot(), before)
        pointer(pygame.MOUSEMOTION, (40, 100))
        self.assertIsNone(ui.press.pressed)
        pointer(pygame.MOUSEBUTTONUP, (40, 100))
        self.assertEqual(ui.session.snapshot(), before)
        pointer(pygame.MOUSEBUTTONDOWN)
        pointer(pygame.MOUSEMOTION, (-1, -1))
        pointer(pygame.MOUSEMOTION)
        self.assertEqual(ui.press.pressed, ('choose', 0))
        pointer(pygame.MOUSEBUTTONUP)
        self.assertEqual(ui.session.engine.word_game.round, before['engine']['word_game']['round'] + 1)
        pointer(pygame.MOUSEBUTTONDOWN)
        ui.session.answer(0)  # Another input/round invalidates the old finger.
        changed = ui.session.snapshot()
        pointer(pygame.MOUSEBUTTONUP)
        self.assertEqual(ui.session.snapshot(), changed)
        pointer(pygame.MOUSEBUTTONDOWN)
        ui.cancel_pointer()
        pointer(pygame.MOUSEBUTTONUP)
        self.assertEqual(ui.session.snapshot(), changed)

    def test_main_menu_row_hands_the_pause_box_to_the_main_menu(self):
        from unittest.mock import Mock
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        ui = Desktop.__new__(Desktop)
        ui.session, ui.error, ui.menu_open, ui.active, ui.fade = Mock(), None, True, True, None
        ui.press, ui.gear_pointer_down, ui.on_main_menu = Mock(), False, Mock()
        ui._sync_text_input = ui._menu_sound = ui.render = lambda *args, **kwargs: None
        ui.pause_box = lambda: 'box'
        ui.command(('main_menu',))
        ui.on_main_menu.assert_called_once_with(pause_box='box')
        self.assertFalse(ui.menu_open)

    def test_choice_hints_switch_and_preview_time_stays_off_the_story_clock(self):
        from unittest.mock import Mock
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        ui = Desktop.__new__(Desktop)
        ui.session, ui.error, ui.menu_open, ui.active, ui.fade = Mock(), None, False, True, None
        ui.press, ui.gear_pointer_down, ui.on_settings = Mock(), False, Mock()
        ui._sync_text_input = ui._ui_sound = lambda *args, **kwargs: None
        ui.choice_hints = False
        ui.command(('pause_toggle', 'choice_hints'))
        self.assertTrue(ui.choice_hints)
        ui.on_settings.assert_called_once()
        # A 1900 ms preview is charged to the frames after it, not to the story.
        ui._attempt = lambda operation: operation()
        ui.hint_discount_ms = 1900
        ui.tick(1916)
        ui.session.tick.assert_called_once_with(16)
        self.assertEqual(ui.hint_discount_ms, 0)
        ui.hint_discount_ms = 1900
        ui.tick(1000)
        ui.tick(1000)
        self.assertEqual([c.args[0] for c in ui.session.tick.call_args_list[1:]], [0, 100])


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class ChoiceDragTests(unittest.TestCase):
    """A choice whose rows don't all fit scrolls under a dragging finger (owner, 2026-11-08: on the g54 the scroll bar showed
    but touch couldn't move it); a drag picks nothing, and a tap still picks."""

    def test_a_drag_scrolls_the_rows_and_picks_nothing_but_a_tap_still_picks(self):
        from exp_runtime.desktop import Desktop
        from exp_runtime.momentum import Fling
        from exp_runtime.pointer import ButtonPress
        view = SimpleNamespace(max_scroll=90.0, scroll=0.0, menu_open=False, press=ButtonPress(), choice_drag=None,
                               CHOICE_DRAG_START=Desktop.CHOICE_DRAG_START, choice_fling=Fling())
        drag = lambda phase, y: Desktop._choice_drag(view, phase, y)
        row = ('choose', 6)
        self.assertFalse(drag('down', 300)); view.press.update('down', row)
        self.assertFalse(drag('move', 298))                     # (under the threshold: still a press)
        self.assertEqual(view.press.pressed, row)
        self.assertTrue(drag('move', 260))                      # 40 units up: the rows follow the finger
        self.assertEqual((view.scroll, view.press.pressed), (60.0, None))
        self.assertTrue(drag('move', 100))                      # no further than the last row
        self.assertEqual(view.scroll, 90.0)
        self.assertTrue(drag('up', 100))                        # handled: nothing picked
        self.assertIsNone(view.choice_drag)
        self.assertFalse(drag('down', 200)); view.press.update('down', row)
        self.assertFalse(drag('up', 201))                       # a tap goes on to the press, which picks the row
        self.assertEqual(view.press.update('up', row), row)
        view.max_scroll = 0
        self.assertFalse(drag('down', 200)); self.assertFalse(drag('move', 100))    # a choice that fits never scrolls

    def test_a_flick_glides_on_to_the_last_row_and_a_touch_catches_it(self):
        # Owner, 2026-11-09: momentum (touch hosts), as native's table view decelerates.
        from exp_runtime import momentum
        from exp_runtime.desktop import Desktop
        from exp_runtime.pointer import ButtonPress
        view = SimpleNamespace(max_scroll=300.0, scroll=0.0, menu_open=False, press=ButtonPress(), choice_drag=None,
                               CHOICE_DRAG_START=Desktop.CHOICE_DRAG_START, choice_fling=momentum.Fling())
        drag = lambda phase, y: Desktop._choice_drag(view, phase, y)
        coast = lambda: Desktop._coast_choice(view)
        with patch.object(momentum, 'ENABLED', True):
            for ms, y in ((0, 300), (16, 290), (32, 280), (48, 270)):
                momentum.EVENT_TIME = 1000 + ms
                drag('down' if ms == 0 else 'move', y)
            self.addCleanup(setattr, momentum, 'EVENT_TIME', None)
            self.assertTrue(drag('up', 270))
            after_drag = view.scroll
            momentum.EVENT_TIME = 1100; coast()
            self.assertGreater(view.scroll, after_drag)                 # gliding on in the flick's direction
            momentum.EVENT_TIME = 1150
            self.assertTrue(drag('down', 200))                          # a touch catches it: no row is pressed
            held = view.scroll
            momentum.EVENT_TIME = 1300; coast()
            self.assertEqual(view.scroll, held)
            self.assertTrue(drag('up', 200))
            for ms, y in ((0, 300), (16, 200), (32, 100)):                # a hard flick stops at the last row
                momentum.EVENT_TIME = 2000 + ms
                drag('down' if ms == 0 else 'move', y)
            drag('up', 100)
            for ms in range(100, 3000, 100):
                momentum.EVENT_TIME = 2000 + ms; coast()
            self.assertEqual(view.scroll, 300.0)
            self.assertFalse(view.choice_fling.moving)


class PromptPageTests(unittest.TestCase):
    """A skip prompt with more outcomes than its panel shows at once goes in pages of five, each with Next Page and Play
    (owner, 2026-11-07: M.A.S.H.'s catch games go fifteen ways)."""

    def test_fifteen_outcomes_go_in_three_pages_and_each_pick_keeps_its_place(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.desktop import Desktop
        import pygame
        self.addCleanup(pygame.quit)
        ui = Desktop(Session(Resources(branching_program())), audio=False)
        action, picked = ui.session.pending, []
        options = tuple(f'Outcome {n}' for n in range(15)) + ('Play',)
        ui._open_prompt(action, 'Skip this mini-game?', 'Fifteen ways.', options, picked.append)

        def page():
            prompt = ui.host_prompt
            return prompt['session'].pending.details['text'], prompt['options']
        text, shown = page()
        self.assertEqual(text, 'Fifteen ways. Page 1 of 3.')
        self.assertEqual(shown, ('Outcome 0', 'Outcome 1', 'Outcome 2', 'Outcome 3', 'Outcome 4', 'Next Page', 'Play'))
        self.assertGreater(ui.host_prompt['session'].pending.details['panel_limit'], 964)    # room for seven rows
        self.assertEqual(ui.host_prompt['next_row'], 5)                 # (a tap on it turns the page at once)
        self.assertFalse(ui.host_prompt.get('instant'))                 # the first page opens as any prompt does
        ui.host_prompt['resolve'](5)                                    # Next Page
        self.assertEqual(page()[1][:2], ('Outcome 5', 'Outcome 6'))
        self.assertTrue(ui.host_prompt['instant'])                      # no fade-in or fly-on for a turned page
        ui.host_prompt['resolve'](1)                                    # the second on page 2
        self.assertEqual(picked, [6])
        for _ in range(2):
            ui.host_prompt['resolve'](5)
        self.assertEqual(page()[0], 'Fifteen ways. Page 1 of 3.')       # the last page's Next Page goes back to the first
        ui.host_prompt['resolve'](6)                                    # Play: the index after every outcome
        self.assertEqual(picked, [6, 15])
        # Seven rows or fewer stay one page.
        ui._open_prompt(action, 'Skip this mini-game?', 'Six ways.', tuple(f'O{n}' for n in range(6)) + ('Play',), picked.append)
        self.assertEqual(page(), ('Six ways.', ('O0', 'O1', 'O2', 'O3', 'O4', 'O5', 'Play')))

    def test_a_slow_outcome_search_shows_the_loading_band_until_it_is_done(self):
        # The outcomes are worked out on a worker; one taking longer than PROMPT_QUICK_S stands in with the loading band
        # (owner, 2026-11-07: M.A.S.H. 3 and 4's took 2 s on the g54). Undo's restart waits for the real one.
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import threading
        from exp_runtime.desktop import Desktop, PROMPT_SEARCHING
        import pygame
        self.addCleanup(pygame.quit)
        ui = Desktop(Session(Resources(branching_program())), audio=False)
        action, gate = ui.session.pending, threading.Event()

        def slow(session):
            gate.wait(5)
            return [(0, 44), (45, None)]
        self.assertIs(ui._search_outcomes(action, slow), PROMPT_SEARCHING)
        stand_in = ui._loading_prompt(action)
        self.assertTrue(stand_in['loading'])
        self.assertEqual(stand_in['options'], ())
        ui.render()                                                     # drawn as the band, not a choice
        self.assertIs(ui._search_outcomes(action, slow), PROMPT_SEARCHING)
        gate.set()
        self.assertEqual(ui._search_outcomes(action, slow, wait=True), [(0, 44), (45, None)])
        self.assertIsNone(ui.prompt_job)
        quick = ui._search_outcomes(action, lambda session: [(0, None)])   # a quick one: no band
        self.assertEqual(quick, [(0, None)])
