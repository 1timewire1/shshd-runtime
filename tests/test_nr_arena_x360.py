"""shshd-runtime: New Rules' arena in the X360 prototype's look (desktop_nr_arena_x360.py), drawn from an authored
stand-in for the X360 addon's skin over the New Rules stand-in skin (test_nr_arena_render): the fallback without the
addon, the record carrying the ring, the clicks kept, the HUD, and the player's switch and sound swap."""
import importlib.util
import io
import json
import os
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_nr_arena_render import skin_files

PICTURES = ('note', 'note_broken', 'remix', 'beamed', 'cross', 'stamp_pow', 'stamp_yeah', 'stamp_ooops', 'power_bar',
            'power_fill_green', 'power_fill_yellow', 'power_fill_blue', 'bubble', 'info_box', 'sticker', 'tutorial_1',
            'tutorial_2', 'tutorial_3', 'particles', 'big_particles', 'flames', 'smoke', 'deck_texture', 'note_double',
            'note_fire', 'fx_spark_0', 'fx_puff_0')
FONTS = ('casual', 'casual_white', 'badaboom', 'badaboom_white', 'turntablz')


def x360_skin(pygame, title=True, parts=False):
    """{resource: bytes} of a small X360 skin in the addon's format (tools/translate/x360_arena_art.py)."""
    def png(colour, size=(16, 16)):
        surface = pygame.Surface(size, pygame.SRCALPHA)
        surface.fill(colour)
        out = io.BytesIO()
        pygame.image.save(surface, out, 'x.png')
        return out.getvalue()
    resources, spec, next_id = {}, dict(format='shshd-arena-skin-x360', version=1, pictures={}, items={}, fonts={},
                                        sounds={'whoosh_1': 26380, 'fail': 26381, 'swap': 26382},
                                        sound_tracks={'13': [26380], '1': [26381], '11': [26382]},
                                        music_track={'14': 26390}), 26301
    for name in PICTURES:
        resources[next_id] = png((40, 200, 40, 255))
        spec['pictures'][name] = next_id
        next_id += 1
    spec['items'] = {str(i): spec['pictures']['note'] for i in range(29)}
    page = 26360
    resources[page] = png((0, 0, 0, 255), (64, 64))
    chars = {str(ord(ch)): [0, 0, 8, 10, 0, 0, 9, 0] for ch in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!:+- .'}
    for name in FONTS:
        spec['fonts'][name] = dict(line_height=12, base=10, chars=chars, kerning={}, pages=[page])
    for i, resource in enumerate((26380, 26381, 26382, 26390)):
        resources[resource] = b'RIFF' + bytes([i])
    # The booth: the deck 1100 wide, the record 670 x 280 on it, every digit slot one 10 x 16 cell.
    resources[26400] = resources[26401] = resources[26402] = png((90, 100, 120, 255), (110, 40))
    atlas = 26403
    resources[atlas] = png((220, 30, 20, 255), (100, 128))
    slots = [[dict(rect=[n * 10, i * 16, 10, 16], box=[900 + 90 * i, 180, 990 + 90 * i, 330]) for n in range(10)]
             for i in range(8)]
    for n in range(10):
        slots[6][n]['box'] = [1180, 680, 1260, 900]
        slots[7][n]['box'] = [1320, 680, 1400, 900]
    for k, name in enumerate(('school_front_diss_002', 'school_hallway_b_diss_001', 'josh_house_in_diss_001',
                              'school_front_diss_001', 'school_hallway_b_diss_002')):
        resources[26404 + k] = png((150, 150, 140, 255), (64, 36))
    spec['booth'] = dict(frame=[1848, 1040], camera='cameras/diss_002', places={
        'school_front_diss_002': 26404}, pieces=dict(deck=dict(id=26400, box=[370, 570, 1470, 970]),
                                                     table=dict(id=26401, box=[370, 570, 1470, 970]),
                                                     record=dict(id=26402, box=[520, 570, 1190, 862])),
        digits=dict(atlas=atlas, slots=slots, score=list(range(6)), time=[6, 7]))
    if parts:
        # The deck split: a blue body, a green record, a white seam from the hole to the right, a yellow spindle, and
        # three arm frames: magenta boxes side by side (the atlas's rows) whose boxes step along the deck's front.
        resources[26414] = png((0, 0, 200, 255), (110, 40))
        resources[26415] = png((0, 120, 0, 255), (67, 28))
        seam = pygame.Surface((64, 64), pygame.SRCALPHA)
        seam.fill((255, 255, 255, 255), (32, 30, 32, 4))
        out = io.BytesIO()
        pygame.image.save(seam, out, 'x.png')
        resources[26416] = out.getvalue()
        resources[26417] = png((255, 255, 0, 255), (4, 8))
        resources[26418] = png((255, 0, 255, 255), (20, 30))
        spec['booth']['parts'] = dict(
            body=dict(id=26414, box=[370, 570, 1470, 970]), record=dict(id=26415, box=[520, 570, 1190, 862]),
            seams=dict(id=26416, centre=[855, 700], radius=180, squash=2.5),
            spindle=dict(id=26417, box=[840, 650, 870, 700]),
            arm=dict(atlas=26418, push=[[0, 0], [100, -10], [400, 20], [1000, 0]], frames=[
                dict(angle=-10, rect=[0, 0, 20, 10], box=[1000, 900, 1100, 950], tip=[1000, 950]),
                dict(angle=0, rect=[0, 10, 20, 10], box=[800, 900, 900, 950], tip=[800, 900]),
                dict(angle=20, rect=[0, 20, 20, 10], box=[600, 800, 700, 850], tip=[600, 800])]))
    if title:
        # The title backdrop: a red sky, clouds clear but for a white band (source x 24-28 of 32), two green glints
        # (the whole screen, then its right fifth) and a front black along the bottom quarter.
        resources[26410] = png((200, 0, 0, 255), (64, 36))
        clouds = pygame.Surface((32, 16), pygame.SRCALPHA)
        clouds.fill((255, 255, 255, 255), (24, 0, 4, 16))
        resources[26412] = png((0, 255, 0, 255), (16, 8))
        front = pygame.Surface((64, 36), pygame.SRCALPHA)
        front.fill((0, 0, 0, 255), (0, 27, 64, 9))
        for resource, surface in ((26411, clouds), (26413, front)):
            out = io.BytesIO()
            pygame.image.save(surface, out, 'x.png')
            resources[resource] = out.getvalue()
        spec['title'] = dict(sky=26410, clouds=dict(id=26411, opacity=0.5, speed=0.01), front=26413,
                             rays=dict(atlas=26412, ms=50, every=3000,
                                       frames=[dict(rect=[0, 0, 8, 8], box=[0, 0, 1, 1]),
                                               dict(rect=[8, 0, 8, 8], box=[0.8, 0, 1, 1])]))
    resources[26300] = json.dumps(spec).encode()
    return resources


def library(resources):
    archive = SimpleNamespace(entries=resources, read=resources.__getitem__)
    return SimpleNamespace(addon=lambda addon_id: ({'addon': addon_id}, archive) if addon_id == 'shsx360' else None)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class X360ArenaTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        pygame.init()
        pygame.display.set_mode((1, 1))
        from exp_runtime import desktop_nr_arena, desktop_nr_arena_x360
        self.pygame, self.nr, self.module = pygame, desktop_nr_arena, desktop_nr_arena_x360
        files = skin_files(pygame, frame=(10, 20, 30))
        names = {**desktop_nr_arena.SKIN, 'frame.png': desktop_nr_arena.FRAME_PICTURE}
        self.nr_files = {resource: files[name] for name, resource in names.items()}

    def resources(self, with_addon=True):
        by_id = self.nr_files
        return SimpleNamespace(raw_asset=by_id.__getitem__, exists=by_id.__contains__,
                               library=library(x360_skin(self.pygame)) if with_addon else SimpleNamespace(
                                   addon=lambda addon_id: None))

    def session(self, arena):
        from exp_runtime.nr_arena import ENTRANCE_MS
        arena.entrance_ms = ENTRANCE_MS
        return SimpleNamespace(engine=SimpleNamespace(nr_arena=arena, resolve_text=lambda vm, i: None), vm=None,
                               pending=SimpleNamespace(name='arena_frame', details={}))

    def arena(self):
        from exp_runtime.nr_arena import NRArena
        arena = NRArena.opened(False, True)
        arena.set(-10, 729, 6)
        arena.item_kind = 2
        for slot in range(6):
            arena.set_item(slot, 8018 + slot)
        arena.timer_ms = arena.timer_total_ms = 25000
        arena.timer_shown = True
        arena.score = 3580
        return arena

    def test_on_ios_the_arena_canvas_stays_composited_with_the_meters_markers(self):
        # The iOS host composites a big layer on the GPU only when its ops are blits, scales and opaque fills or boxes;
        # the meter's marker triangles, drawn straight onto the canvas as polygons, sent the whole 1536 x 2048 canvas to
        # the CPU every frame (the X360 skin at 13-17 fps on the iPad, 2026-11-17).
        from exp_runtime import graphics
        from exp_runtime.platforms import drawing
        from native_host_fonts import FontHost
        previous = graphics.install(drawing.Backend(FontHost(), ''))
        try:
            renderer = self.module.X360ArenaRenderer(self.resources())
            renderer.target_height = 2048
            arena = self.arena()
            arena.meter, arena.target_marker, arena.second_marker = 4, 6, 3
            renderer.draw(None, self.session(arena), now_ms=1234)
            frame = drawing.FrameEncoder().encode(renderer.canvas)
            canvas = [node for node in frame['nodes']
                      if 'ops' in node and tuple(node['size']) == tuple(renderer.canvas.get_size())]
            self.assertTrue(canvas)
            for node in canvas:
                self.assertLessEqual(len(node['ops']), 64)
                self.assertEqual({op['kind'] for op in node['ops']} - {'fill', 'blit', 'scale', 'rect'}, set())
                self.assertEqual([op for op in node['ops'] if op.get('blend') is not None], [])
        finally:
            graphics.install(previous)

    def test_without_the_x360_addon_it_isnt_available(self):
        renderer = self.module.X360ArenaRenderer(self.resources(with_addon=False))
        self.assertFalse(renderer.available())
        self.assertFalse(self.module.library_has_skin(self.resources(with_addon=False).library))
        self.assertTrue(self.module.library_has_skin(self.resources().library))

    def test_it_draws_smoothly_at_the_frames_size_and_keeps_new_rules_clicks(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        self.assertTrue(renderer.available())
        renderer.target_height = 1500
        renderer.draw(None, self.session(self.arena()), now_ms=1234)
        # Not a whole-number scale-up: the frame's own height in the window, at 3:4.
        self.assertEqual(renderer.canvas.get_height(), 1500)
        self.assertAlmostEqual(renderer.canvas.get_width() * 4 / renderer.canvas.get_height(), 3, places=2)
        # The same clicks as New Rules' look: its OK button stays a target (the needle is OK in this look too).
        nr = self.nr.NRArenaRenderer(SimpleNamespace(raw_asset=self.nr_files.__getitem__,
                                                     exists=self.nr_files.__contains__))
        nr.draw(None, self.session(self.arena()), now_ms=1234)
        self.assertEqual(renderer.hit((379, 655)), nr.hit((379, 655)))
        self.assertEqual(renderer.hit((379, 655)), ('arena_key', -5))

    def test_the_ring_follows_the_record_and_the_deck_keeps_its_size_through_a_new_ring_size(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        arena = self.arena()
        renderer.draw(None, self.session(arena), now_ms=0)
        ring = renderer._field(arena)
        u, cx, cy, rx, ry, _, _ = renderer._deck()
        self.assertAlmostEqual(ring.centerx, cx, delta=1)
        self.assertAlmostEqual(ring.centery, cy, delta=1)
        self.assertAlmostEqual(ring.width / ring.height, 670 / 280, delta=0.2)       # the record's own ellipse
        # A game setting a smaller ring (Fever, Sequences) moves the items, not the deck; a shake (a size each frame)
        # does move it.
        arena.ring_size = 60
        for now in range(0, 1000, 33):
            renderer._paint_x360(renderer.canvas, arena, self.session(arena), now, 0, 0, False)
        self.assertEqual(renderer._sizes[-1][1], 60)
        self.assertEqual(sorted(s for _, s in renderer._sizes)[len(renderer._sizes) // 2], 60)

    def test_the_score_shows_six_digits_and_right_and_wrong_flash_as_stamps(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        arena = self.arena()
        arena.set_label(694, 'wrong!')                     # box 1's flash label (693-695)
        drawn = []
        real = renderer.blit
        renderer.blit = lambda surface, image, *a, **k: drawn.append(image) or real(surface, image, *a, **k)
        renderer.draw(None, self.session(arena), now_ms=0)
        self.assertIn(renderer.picture('stamp_ooops'), drawn)
        self.assertEqual(self.module.plain_runs('`rap` rhymes~ with;'), [('rap', True), (' rhymes', False),
                                                                          (' with', False)])

    def test_the_canvas_is_exactly_3_by_4_so_the_player_lays_it_over_the_whole_frame(self):
        # Desktop._present lays a layer over the whole frame only at exactly 3:4; a pixel off, it took the canvas for
        # the story's 320 x 480 column and the backdrop showed inside the frame's window (owner, 2026-10-31).
        renderer = self.module.X360ArenaRenderer(self.resources())
        for height in (1024, 1057, 1081, 1500):
            renderer.target_height = height
            renderer.draw(None, self.session(self.arena()), now_ms=0)
            w, h = renderer.canvas.get_size()
            self.assertEqual(w * 512, h * 384, (height, w, h))

    def test_long_bubble_text_wraps_and_an_emphasised_word_keeps_its_edge(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        renderer.draw(None, self.session(self.arena()), now_ms=0)
        lines = renderer.wrapped('casual', 'AAAA BBBB CCCC DDDD\nEE', 12, 85)
        self.assertEqual(len(lines), 3)                 # 9 a letter: two words a line, then its own break
        self.assertTrue(all(line.get_width() / renderer.k <= 85 + 12 for line in lines))
        self.assertIs(renderer.wrapped('casual', 'AAAA BBBB CCCC DDDD\nEE', 12, 85), lines)     # worked out once
        # Two-tone (white fill, black edge) text keeps its black edge when a word takes the emphasis colour.
        face = renderer.bmfont('casual_white')
        glyph = face.render([('A', (255, 214, 64))])
        colours = {glyph.get_at((x, y))[:3] for x in range(glyph.get_width()) for y in range(glyph.get_height())
                   if glyph.get_at((x, y))[3] > 0}
        self.assertEqual(colours, {(0, 0, 0)})          # the stand-in page is all black: it stays black

    def test_bubbles_sit_on_the_slot_machines_panel_or_a_speech_bubble_with_an_older_addon(self):
        def drawn(renderer):
            renderer.draw(None, self.session(self.arena()), now_ms=0)
            renderer._nine = Mock()
            renderer._bubble_x360(renderer.canvas, self.arena(), None, 'HI', -1, 0, 0)
            return renderer._nine.call_args.args
        renderer = self.module.X360ArenaRenderer(self.resources())
        renderer.draw(None, self.session(self.arena()), now_ms=0)
        self.assertIsNone(renderer.panel_art())                 # (an addon of revision 1)
        self.assertIs(drawn(renderer)[1], renderer.bubble_art()[0])
        renderer = self.module.X360ArenaRenderer(self.resources())
        spec = renderer.x360()[0]
        spec['slot'] = dict(panel=spec['pictures']['info_box'])
        args = drawn(renderer)
        art, edges, _, _, narrowest = renderer.panel_art()
        self.assertIs(args[1], art)
        self.assertEqual(args[6], edges)
        self.assertGreaterEqual(args[4], narrowest)             # a short line keeps both flourishes whole

    def on_panel(self, renderer=None):
        """A renderer whose skin has the slot machine's pictures."""
        renderer = renderer or self.module.X360ArenaRenderer(self.resources())
        spec = renderer.x360()[0]
        art = spec['pictures']['info_box']
        spec['slot'] = dict(panel=art, window=art, clock=art)
        return renderer

    def test_the_slot_panel_shows_while_the_number_keys_do(self):
        renderer = self.on_panel()
        renderer._deck_piece, renderer._time_x360 = Mock(), Mock()
        arena = self.arena()
        session = self.session(arena)
        renderer.draw(None, session, now_ms=0)
        self.assertEqual(renderer._deck_piece.call_count, 1)        # a game with no number keys keeps the deck
        renderer._time_x360.assert_called()
        renderer._deck_piece.reset_mock(), renderer._time_x360.reset_mock()
        arena.keypad = True
        renderer.draw(None, session, now_ms=10000)                  # the slide between them starts
        renderer._deck_piece.reset_mock(), renderer._time_x360.reset_mock()
        renderer.draw(None, session, now_ms=20000)
        renderer._deck_piece.assert_not_called()
        renderer._time_x360.assert_not_called()                     # the slot machine's clock instead
        arena.keypad = False
        renderer.draw(None, session, now_ms=30000)
        renderer._deck_piece.assert_not_called()                    # the panel slides off first
        renderer.draw(None, session, now_ms=40000)
        self.assertEqual(renderer._deck_piece.call_count, 1)

    def test_a_sequences_tutorial_has_the_deck_for_the_spinning_games_part_and_slides_to_the_panel(self):
        from exp_runtime.nr_arena import NUMBER_KEYS_PROPERTY
        renderer = self.on_panel()
        code = [SimpleNamespace(opcode=0x1a, operand=NUMBER_KEYS_PROPERTY)] * 2
        arena = self.arena()
        session = self.session(arena)
        session.vm = SimpleNamespace(pc=0, instruction_at=code.__getitem__)
        arena.entrance_ms = 0                                       # opening: read ahead
        self.assertTrue(renderer._panel_look(arena, session))
        arena.entrance_ms, arena.motion = 2000, 0                   # "view tutorial?": still the panel
        self.assertTrue(renderer._panel_look(arena, session))
        arena.motion = 1                                            # "yes": the library turns the ring, keys off
        self.assertFalse(renderer._panel_look(arena, session))
        arena.motion = -1                                           # its practice turns the other way: no going back
        self.assertFalse(renderer._panel_look(arena, session))
        renderer._look_x360, renderer._hud_x360 = Mock(), Mock()
        renderer.draw(None, session, now_ms=1000)
        renderer._look_x360.reset_mock()
        arena.keypad, arena.motion = True, -1                       # its own rules: the keys on
        looks = []
        renderer._look_x360.side_effect = lambda s, a, b, dy, n: looks.append((renderer._panel_on, round(dy)))
        for now, want in ((1000, (False, 0)), (1150, (False, 105)), (1300, (True, 420)), (1600, (True, 0))):
            renderer.draw(None, session, now_ms=now)
            self.assertEqual(looks[-1], want)
        self.assertEqual(renderer._panel_switch, 1000)

    def test_declining_the_tutorial_goes_straight_to_the_keys_and_the_panel_stays_as_it_leaves(self):
        renderer = self.on_panel()
        arena = self.arena()
        arena.keypad = True
        session = self.session(arena)
        self.assertTrue(renderer._panel_look(arena, session))
        arena.keypad = False
        arena.exit_ms = 1000
        self.assertTrue(renderer._panel_look(arena, session))

    def test_an_addon_without_the_slot_machine_keeps_the_deck(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        renderer._deck_piece = Mock()
        arena = self.arena()
        arena.keypad = True
        renderer.draw(None, self.session(arena), now_ms=0)
        self.assertEqual(renderer._deck_piece.call_count, 1)

    def test_the_panel_is_there_from_the_entrance_when_the_code_ahead_shows_the_number_keys(self):
        from exp_runtime.nr_arena import NUMBER_KEYS_PROPERTY
        code = [SimpleNamespace(opcode=0x1a, operand=NUMBER_KEYS_PROPERTY)] * 2
        vm = SimpleNamespace(pc=0, instruction_at=code.__getitem__)
        arena = self.arena()
        arena.entrance_ms = 0
        self.assertTrue(arena.entering)
        self.assertTrue(self.on_panel()._panel_look(arena, SimpleNamespace(vm=vm)))
        self.assertFalse(self.on_panel()._panel_look(arena, SimpleNamespace(vm=None)))
        # And not read again on a later frame, past the entrance, where the VM has gone on.
        arena.entrance_ms = 2000
        self.assertFalse(self.on_panel()._panel_look(arena, SimpleNamespace(vm=vm)))

    def test_on_the_panel_items_keep_to_their_windows_and_a_window_takes_its_key(self):
        renderer = self.on_panel()
        arena = self.arena()
        arena.keypad = True
        session = self.session(arena)
        renderer.draw(None, session, now_ms=0)
        ring = renderer._field(arena)
        cell = renderer._panel_cell(arena, ring, 0)
        place = renderer._slot_point(arena, ring, 0)
        self.assertEqual(place, (cell.centerx, cell.centery + self.module.PANEL_CELL_LIFT))
        drawn = renderer._item_x360 = Mock(return_value=None)
        arena.ring_size = 50                                        # the library easing the ring in
        renderer.draw(None, session, now_ms=33)
        self.assertEqual(renderer._slot_point(arena, ring, 0), place)
        self.assertEqual(renderer._panel_cell(arena, ring, 0), cell)
        self.assertEqual(drawn.call_args.kwargs['height'], self.module.PANEL_NOTE_HEIGHT / 2)
        centres = {call.args[4:6] for call in drawn.call_args_list}
        self.assertIn((cell.centerx, cell.centery + self.module.PANEL_NOTE_HEIGHT / 4), centres)   # grown from the middle
        drawn.reset_mock()
        arena.ring_size = 3                                         # where it rests between sequences
        renderer.draw(None, session, now_ms=66)
        drawn.assert_not_called()
        frame = (cell.centerx * 768 / 489, cell.centery * 1024 / 652)
        self.assertEqual(renderer.hit(frame), ('arena_key', 48 + int(self.nr.KEYPAD[0])))

    def test_beat_boxes_two_right_notes_differ_on_the_panel_and_rhythms_tiers_stay(self):
        renderer, _ = self.split_deck()
        self.with_notes(renderer)
        self.assertEqual(renderer._note_of(17)[0], renderer._note_of(19)[0])       # the deck: tiers of one note
        renderer._panel_on = True
        notes = [renderer._note_of(item) for item in (17, 19, 20)]
        self.assertEqual(len(set(notes)), 3)
        self.assertNotEqual(notes[0][0], notes[1][0])               # different shapes, not only different effects
        self.assertIn('flames', notes[1][1])

    def test_the_deck_ignores_a_ring_easing_in_and_follows_a_shake(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        arena = self.arena()
        session = self.session(arena)
        drawn = []
        real = renderer.blit
        deck = renderer.image(renderer.x360()[0]['booth']['pieces']['deck']['id'])

        def blit(surface, image, x, y, w=None, h=None, **k):
            if image is deck:
                drawn.append(w)
            return real(surface, image, x, y, w, h, **k)
        renderer.blit = blit
        for now, size in enumerate(range(40, 100, 4)):          # easing in: one way only
            arena.ring_size = size
            renderer._paint_x360(renderer.canvas, arena, session, now * 33, 0, 0, False)
        self.assertEqual(len(set(round(w, 3) for w in drawn)), 1)
        drawn.clear()
        for now, size in enumerate((100, 112, 90, 110, 92, 108)):      # a shake: back and forth
            arena.ring_size = size
            renderer._paint_x360(renderer.canvas, arena, session, 2000 + now * 33, 0, 0, False)
        self.assertGreater(len(set(round(w, 3) for w in drawn)), 1)
        # Its sizes go by steps, so a shake's pictures are kept for the next rather than scaled again each frame.
        drawn.clear()
        for now in range(300):
            arena.ring_size = 100 + (1 if now % 2 else -1) * (now * 7 % 15)
            renderer._paint_x360(renderer.canvas, arena, session, 5000 + now * 33, 0, 0, False)
        self.assertLessEqual(len(set(round(w, 3) for w in drawn)), 17)

    def split_deck(self):
        resources = self.resources()
        resources.library = library(x360_skin(self.pygame, parts=True))
        renderer = self.module.X360ArenaRenderer(resources)
        renderer.k = 1
        return renderer, renderer.x360()[0]['booth']['parts']

    def arm(self, motion=1):
        """A split deck's renderer, a turning arena, and `frame(now)`: a frame of drawing, giving the arm's angle."""
        renderer, parts = self.split_deck()
        arena = self.arena()
        arena.motion = motion
        from exp_runtime.desktop_x360_deck import ARM_SPEED

        def frame(now):                                     # `now` on PUSH's own clock, which plays ARM_SPEED times as fast
            renderer._arm_press(arena, now / ARM_SPEED)
            return renderer._arm_frame(parts['arm'], now / ARM_SPEED)['angle']
        frame(0)                                            # the frame before any press
        return renderer, arena, frame

    def test_the_tone_arm_plays_push_at_the_x360s_speed(self):
        renderer, parts = self.split_deck()
        renderer._arm_start = 1000
        self.assertEqual(renderer._arm_frame(parts['arm'], 1100)['angle'], 20)    # PUSH's 400 ms in, 100 ms on

    def with_notes(self, renderer):
        from test_x360_diss import NOTE_CAMERA
        spec = renderer.x360()[0]
        red = self.pygame.Surface((20, 40), self.pygame.SRCALPHA)
        red.fill((255, 0, 0, 255))
        renderer._images[26790] = red
        spec['booth']['parts']['camera'] = NOTE_CAMERA
        spec['booth']['frame'] = [1848, 1040]
        spec['booth']['notes'] = dict(frame=[2560, 1440], height=.25, wheel=[-.1447, 1.0085, -7.8384], out=1.19, kinds={
            kind: dict(id=26790, anchor=[10, 40], depth=3.5) for kind in ('note', 'bad', 'swap', 'double')})

    def test_the_notes_are_the_booths_as_large_as_their_place_on_the_record(self):
        renderer, _ = self.split_deck()
        arena = self.arena()
        self.assertIsNone(renderer._note_of(20))                    # an addon without them keeps the flat pictures
        self.with_notes(renderer)
        ring = renderer._field(arena)
        surface = self.pygame.Surface(self.module.FRAME, self.pygame.SRCALPHA)
        near = renderer._item_x360(surface, arena, 20, 2, ring.centerx, ring.bottom, -1)
        far = renderer._item_x360(surface, arena, 20, 2, ring.centerx, ring.top, -1)
        self.assertGreater(near.height, far.height)
        self.assertAlmostEqual(near.bottom, ring.bottom * renderer.k, delta=1)    # standing where it's put
        for item in (20, 17, 19, 18, 28):
            self.assertIsNotNone(renderer._note_of(item))
        self.assertIsNone(renderer._note_of(21))                    # a cross isn't a note

    def test_the_tone_arm_swings_through_push_from_a_press_in_play_and_rests_otherwise(self):
        _, arena, frame = self.arm()
        self.assertEqual(frame(1), 0)
        arena.button_ms[0] = 250                            # the press, the key taken
        self.assertEqual(frame(1000), 0)                    # PUSH's first key
        arena.button_ms[0] = 200
        self.assertEqual(frame(1100), -10)                  # back, away from the record
        arena.button_ms[0] = 100
        self.assertEqual(frame(1400), 20)                   # then in, over it
        arena.button_ms[0] = -1
        self.assertEqual(frame(1800), 0)                    # easing back; the 250 ms highlight is long over
        self.assertEqual(frame(2000), 0)
        arena.button_ms[0] = 250                            # another press in the swing starts it again
        self.assertEqual(frame(3000), 0)
        self.assertEqual(frame(3400), 20)
        arena.button_ms[0] = 240
        self.assertEqual(frame(3400), 20)
        arena.button_ms[0] = 250
        self.assertEqual(frame(3500), 0)
        self.assertEqual(frame(3900), 20)

    def assert_no_swing(self, arena, frame):
        arena.button_ms[0] = 250
        for now in (1000, 1100, 1400):
            self.assertEqual(frame(now), 0)

    def test_closing_a_prompt_doesnt_swing_the_arm_though_the_bubble_is_gone_by_the_next_frame(self):
        for text in ('press ok to start', "Time's up!", 'your score: 57', 'press ok to finish tutorial.'):
            with self.subTest(text):
                _, arena, frame = self.arm()
                arena.bubbles[0] = [text, 0, 0]
                frame(1)                                    # the prompt drawn
                arena.bubbles[0] = None                     # the press closes it, before the next frame
                self.assert_no_swing(arena, frame)

    def test_the_arm_stays_still_once_time_is_up_and_before_a_game_and_in_the_number_keys_game(self):
        for name, change in (('time up', dict(timer_ms=0)), ('held', dict(time_up=1)), ('still', dict(motion=2)),
                             ('before the ring is set', dict(motion=0, timer_ms=-1)), ('keypad', dict(keypad=True))):
            with self.subTest(name):
                _, arena, frame = self.arm()
                for key, value in change.items():
                    setattr(arena, key, value)
                frame(1)
                self.assert_no_swing(arena, frame)

    def test_a_tutorials_practice_with_the_turntable_swings_the_arm_but_a_gap_between_its_bubbles_doesnt(self):
        _, arena, frame = self.arm()
        arena.timer_ms = -1                                 # no timer yet: "press ok when the green item..."
        frame(1)
        arena.button_ms[0] = 250
        self.assertEqual(frame(1000), 0)
        arena.button_ms[0] = 200
        self.assertEqual(frame(1100), -10)
        _, arena, frame = self.arm()
        arena.keys.append(16)                               # the library isn't reading keys here
        frame(1)
        self.assert_no_swing(arena, frame)

    def test_a_press_waits_for_the_library_to_take_it_and_feedback_is_play_whatever_came_before(self):
        _, arena, frame = self.arm()
        frame(1)
        arena.keys.append(16)
        arena.button_ms[0] = 250
        self.assertEqual(frame(1000), 0)
        arena.keys.clear()                                  # taken 100 ms on: PUSH starts then
        arena.button_ms[0] = 150
        self.assertEqual(frame(1100), 0)
        self.assertEqual(frame(1200), -10)
        _, arena, frame = self.arm(motion=2)
        frame(1)
        arena.button_ms[0] = 250
        arena.feedback = 1
        self.assertEqual(frame(1000), 0)
        self.assertEqual(frame(1100), -10)

    def test_the_records_seams_turn_with_the_panels_angle_about_the_hole_and_the_rest_stays(self):
        import pygame
        renderer, parts = self.split_deck()
        arena = self.arena()
        surface = pygame.Surface((700, 900))

        def bright(angle):
            surface.fill((0, 0, 0))
            arena.angle = angle
            renderer._record_seams(surface, arena, parts['seams'], 1, 0)
            return {(x, y) for x in range(700) for y in range(900) if surface.get_at((x, y))[0] > 100}
        at_0 = bright(0)
        u, _, _, _, _, _, _ = renderer._deck()
        hx, hy, _, _ = renderer._to_native([855, 700, 855, 700])
        reach = 180 * u
        self.assertTrue(at_0)
        self.assertGreater(max(x for x, _ in at_0), hx + reach * 0.8)   # to the right, from the hole
        self.assertLess(max(abs(y - hy) for _, y in at_0), reach / 2.5 * 0.2)
        at_90 = bright(90)                                  # clockwise on screen, as the ring's angles run: down
        self.assertGreater(max(y for _, y in at_90), hy + reach / 2.5 * 0.8)
        self.assertLess(max(abs(x - hx) for x, _ in at_90), reach * 0.2)
        self.assertEqual(at_0, bright(1))                   # a step of SEAM_STEP degrees, kept

    def test_a_split_deck_is_drawn_in_order_and_follows_the_shake_and_the_rise(self):
        renderer, parts = self.split_deck()
        arena = self.arena()
        session = self.session(arena)
        drawn = []
        real = renderer.blit

        def blit(surface, image, x, y, w=None, h=None, **k):
            drawn.append((image, x, y, w))
            return real(surface, image, x, y, w, h, **k)
        renderer.blit = blit
        renderer._paint_x360(renderer.canvas, arena, session, 0, 0, 0, False)
        order = [renderer.image(parts[name]['id']) for name in ('body', 'record', 'spindle')]
        seen = [row for row in drawn if row[0] in order or row[0] is renderer._arm_cell(parts['arm'], parts['arm']['frames'][1])]
        self.assertEqual([row[0] for row in seen[:3]], order)
        self.assertIs(seen[3][0], renderer._arm_cell(parts['arm'], parts['arm']['frames'][1]))    # at rest
        rested = {id(row[0]): row for row in seen}
        drawn.clear()
        renderer._paint_x360(renderer.canvas, arena, session, 40, 0, 100, True)
        for row in drawn:
            if id(row[0]) in rested and row[0] in order:
                self.assertAlmostEqual(row[2], rested[id(row[0])][2] + 100)

    def test_a_press_glows_at_the_needle_only_with_feedback_on_a_split_deck(self):
        import pygame
        renderer, parts = self.split_deck()
        arena = self.arena()
        ring = pygame.Rect(0, 0, 300, 120)
        surface = pygame.Surface((800, 900))
        arena.button_ms[0] = 250
        arena.feedback = 0
        renderer._needle(surface, arena, ring)
        self.assertEqual(surface.get_at((400, 400))[:3], (0, 0, 0))
        self.assertEqual(max(surface.get_at((x, y))[1] for x in range(0, 800, 4) for y in range(0, 900, 4)), 0)
        arena.feedback = 1
        renderer._now = 0
        renderer._needle(surface, arena, ring)
        x, y, _, _ = renderer._to_native([800, 900, 800, 900])       # the resting frame's tip
        self.assertGreater(surface.get_at((round(x), round(y)))[1], 100)

    def test_a_sequences_item_takes_clicks_over_its_whole_drawn_picture(self):
        # The X360 pictures stand taller than New Rules' item cell (61 x 31): a click on the top of a note missed
        # (owner, 2026-11-01). The target is the picture as drawn.
        import pygame
        renderer = self.module.X360ArenaRenderer(self.resources())
        arena = self.arena()
        arena.keypad = True
        tall = {}

        def picture(surface, item, x, bottom, height, alpha=255):
            rect = pygame.Rect(round((x - 20) * renderer.k), round((bottom - 80) * renderer.k), round(40 * renderer.k),
                               round(80 * renderer.k))
            tall[item] = (x, bottom)
            return rect
        renderer._item_picture = picture
        renderer.draw(None, self.session(arena), now_ms=0)
        x, bottom = tall[arena.slots[0]]
        frame = (x * 768 / 489, (bottom - 75) * 1024 / 652)            # near the top of the drawn picture
        self.assertEqual(renderer.hit(frame), ('arena_key', 48 + int(self.nr.KEYPAD[0])))

    def test_hits_burst_sparks_when_right_and_smoke_when_wrong_once_a_press(self):
        from exp_runtime.nr_arena import POPUP_TEXT, Popup
        renderer = self.module.X360ArenaRenderer(self.resources())
        arena = self.arena()
        session = self.session(arena)
        renderer.draw(None, session, now_ms=0)
        self.assertEqual(renderer.effects, [])
        arena.button_ms[0], arena.feedback = 250, 1                 # OK pressed on a good note
        renderer.draw(None, session, now_ms=33)
        arena.button_ms[0] = 217                                    # the same press, still lit
        renderer.draw(None, session, now_ms=66)
        self.assertEqual([e[0] for e in renderer.effects], ['good'])
        arena.button_ms[0], arena.feedback = 250, 2                 # pressed again before the light went out: wrong
        renderer.draw(None, session, now_ms=99)
        self.assertEqual([e[0] for e in renderer.effects], ['good', 'bad'])
        renderer.draw(None, session, now_ms=5000)                   # both over
        self.assertEqual(renderer.effects, [])
        # Sequences: no OK feedback; the key's flash and its "-3" popup say a wrong pick, at that item.
        arena.button_ms[0], arena.feedback = -1, 0
        arena.keypad, arena.keypad_flash, arena.keypad_flash_ms = True, 2, 500
        arena.popups.append(Popup(POPUP_TEXT, arena.text_index('-3'), 2, -5, duration_ms=500))
        renderer.draw(None, session, now_ms=6000)
        self.assertEqual([e[0] for e in renderer.effects], ['bad'])

    def test_the_backdrop_is_the_title_screen_with_drifting_clouds_and_a_glint_every_3_s(self):
        pygame = self.pygame
        renderer = self.module.X360ArenaRenderer(self.resources())
        surface = pygame.Surface((48, 64)).convert()
        # 64 high: the title's 16:9 screen is 114 wide, the frame its right 48 (TITLE_X 1). The clouds' band (114 *
        # 24/32 = 85.5 to 99.75 across the screen) shows at 19.5-33.75 in the frame, half white over the red sky.
        renderer._backdrop(surface, 1, 200)
        self.assertEqual(surface.get_at((5, 5))[:3], (200, 0, 0))
        self.assertEqual(surface.get_at((26, 5))[:3], (228, 128, 128))
        self.assertEqual(surface.get_at((24, 60))[:3], (0, 0, 0))                 # the front's city over all
        # Ten seconds on the clouds have slid left a tenth of the screen (11 pixels), wrapping.
        renderer._backdrop(surface, 1, 10200)
        self.assertEqual(surface.get_at((15, 5))[:3], (228, 128, 128))
        self.assertEqual(surface.get_at((30, 5))[:3], (200, 0, 0))
        # The glints sweep over the first 50 ms of every 3 s, one at a time.
        renderer._backdrop(surface, 1, 3010)
        self.assertEqual(surface.get_at((5, 5))[:3], (0, 255, 0))
        renderer._backdrop(surface, 1, 3060)
        self.assertEqual(surface.get_at((5, 5))[:3], (200, 0, 0))                  # the second: the right fifth only
        self.assertEqual(surface.get_at((40, 5))[:3], (0, 255, 0))
        # Fading in with the arena: the whole backdrop at the given alpha over what's there.
        surface.fill((0, 0, 0))
        renderer._backdrop(surface, 0.5, 200)
        self.assertEqual(surface.get_at((5, 5))[:3], (100, 0, 0))

    def test_the_backdrop_drawn_by_its_parts_is_its_whole_layers(self):
        # Clouds in the upper part only, a glint down past them, a see-through front: drawn only where each has something
        # (a phone's frame blended four times over, 2026-12-25), it's the picture of the four laid whole.
        pygame = self.pygame
        skin = x360_skin(pygame)

        def png(size, *fills):
            surface = pygame.Surface(size, pygame.SRCALPHA)
            for colour, area in fills:
                surface.fill(colour, area)
            out = io.BytesIO()
            pygame.image.save(surface, out, 'x.png')
            return out.getvalue()
        skin[26411] = png((64, 36), ((255, 255, 255, 255), (4, 6, 40, 5)), ((255, 255, 255, 120), (30, 9, 30, 6)))
        skin[26412] = png((16, 8), ((0, 255, 0, 160), (2, 1, 5, 7)), ((0, 255, 0, 255), (12, 0, 2, 8)))
        skin[26413] = png((64, 36), ((0, 0, 0, 255), (0, 27, 64, 9)), ((60, 60, 90, 140), (34, 12, 24, 15)))
        resources = self.resources()
        resources.library = library(skin)
        renderer = self.module.X360ArenaRenderer(resources)
        size = (120, 160)
        title = renderer.x360()[0]['title']
        layers = renderer._title_layers(title, size)
        self.assertTrue(0 < layers['under'] < size[1] * 3 // 4)
        surface, whole = pygame.Surface(size).convert(), pygame.Surface(size).convert()
        for now in (0, 25, 60, 200, 1000, 3010, 3070, 40060, 71000):
            surface.fill((1, 2, 3))
            renderer._backdrop(surface, 1, now)
            whole.blit(layers['sky'], (0, 0))
            x = -layers['left'] - round(now / 1000 * title['clouds']['speed'] * layers['width']) % layers['width']
            while x < size[0]:
                whole.blit(layers['clouds'], (x, 0))
                x += layers['width']
            k = now % 3000 // 50
            if k < 2 and renderer._title_ray(title, size, k)[0] is not None:
                whole.blit(*renderer._title_ray(title, size, k))
            whole.blit(layers['front'], (0, 0))
            self.assertEqual(pygame.image.tobytes(surface, 'RGB'), pygame.image.tobytes(whole, 'RGB'), now)

    def test_a_phones_kept_sky_is_the_backdrop_with_its_bands_drawn_in_turn(self):
        pygame = self.pygame
        renderer = self.module.X360ArenaRenderer(self.resources())
        size = (120, 160)
        surface, whole = pygame.Surface(size).convert(), pygame.Surface(size).convert()

        def bands():
            return list(renderer._title['drawn'])
        with patch.object(self.module, 'KEEP_SKY', True):
            renderer._backdrop(surface, 1, 20000)
            with patch.object(self.module, 'KEEP_SKY', False):
                renderer._backdrop(whole, 1, 20000)
            self.assertEqual(pygame.image.tobytes(surface, 'RGB'), pygame.image.tobytes(whole, 'RGB'))
            # From then on a band a frame at 60 frames a second, none missed for longer than three frames.
            for frame in range(1, 60):
                before, now = bands(), 20000 + round(frame * 1000 / 60)
                renderer._backdrop(surface, 1, now)
                self.assertLessEqual(sum(a != b for a, b in zip(before, bands())), 1)
                self.assertLessEqual(max(now - drawn for drawn in bands()), 60)
            # A slow phone's clouds still move with every frame.
            for now in (21100, 21160, 21220):
                before = bands()
                renderer._backdrop(surface, 1, now)
                self.assertTrue(all(a != b for a, b in zip(before, bands())))
            # A glint is drawn with the whole, under the front.
            renderer._backdrop(surface, 1, 24010)
            self.assertEqual(surface.get_at((5, 5))[:3], (0, 255, 0))

    def test_nothing_is_drawn_under_the_titles_backdrop(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        renderer.draw(None, self.session(self.arena()), now_ms=200)
        self.assertIsNone(renderer._frame_scaled)
        resources = self.resources()
        resources.library = library(x360_skin(self.pygame, title=False))
        renderer = self.module.X360ArenaRenderer(resources)
        renderer.draw(None, self.session(self.arena()), now_ms=200)
        self.assertIsNotNone(renderer._frame_scaled)

    def test_on_ios_each_frame_starts_the_canvas_afresh(self):
        # A frame's first drawing covers the canvas, so the last frame's isn't kept under it (HSS's bubble game drew every
        # frame so far, 3 fps on the iPad, 2026-12-12): with the sky, and with a wrong answer's smoke over the deck.
        from exp_runtime import graphics
        from exp_runtime.platforms import drawing
        from native_host_fonts import FontHost
        previous = graphics.install(drawing.Backend(FontHost(), ''))
        try:
            renderer = self.module.X360ArenaRenderer(self.resources())
            renderer.target_height = 1024
            session, counts = self.session(self.arena()), []
            for now in (200, 233, 266, 299):
                renderer.draw(None, session, now_ms=now)
                counts.append(len(renderer.canvas._ops))
            self.assertLessEqual(max(counts), min(counts) + 2)
            self.assertLess(max(counts), 64)
        finally:
            graphics.install(previous)

    def test_smoke_is_drawn_small_and_laid_on_once(self):
        from exp_runtime import desktop_x360_deck as deck
        pygame = self.pygame
        renderer = self.module.X360ArenaRenderer(self.resources())
        renderer.k = 2.2                                    # a phone's frame, where the puffs grow past a thousand pixels
        art = pygame.Surface((64, 64), pygame.SRCALPHA)     # a soft puff: brightest at its middle
        for y in range(64):
            for x in range(64):
                art.set_at((x, y), (255, 255, 255, max(0, 200 - round(6.5 * ((x - 31.5) ** 2 + (y - 31.5) ** 2) ** .5))))
        renderer.picture = lambda name: art
        renderer._spawn('bad', 240, 200, 1000)
        effect, life = renderer.effects[0], deck.FX['bad']['life']

        def plain(surface, now):
            '''The puffs one by one at their own size, as they were drawn first.'''
            _, x0, y0, start, particles = effect
            spec, t, seconds = deck.FX['bad'], (now - start) / life, (now - start) / 1000
            colour = tuple(round(a + (b - a) * t) for a, b in zip(*spec['colours']))
            for vx, vy, size, name, spin, turn in particles:
                x = x0 + vx * seconds
                y = y0 + vy * seconds + .5 * spec['gravity'] * deck.FX_SPEED * seconds * seconds
                side = deck.fx_side(size * deck.FX_SIZE * (1 + (spec['grow'] - 1) * t) * renderer.k)
                image = pygame.transform.rotate(renderer._tinted(name, colour, side), turn + spin * seconds)
                image.set_alpha(round(255 * (1 - t)))
                surface.blit(image, image.get_rect(center=(round(x * renderer.k), round(y * renderer.k))))
        for part in (.05, .3, .6, .9):
            now = 1000 + round(life * part)
            drawn, whole = (pygame.Surface((1056, 900)).convert() for _ in range(2))
            for surface in (drawn, whole):
                surface.fill((90, 40, 60))
            renderer._fx = {}
            renderer._draw_effect(drawn, effect, now)
            kept = [v.get_width() for v in renderer._fx.values() if isinstance(v, pygame.Surface)]
            self.assertLessEqual(max(kept), deck.FX_SOFT_SIDE * 1.3)
            plain(whole, now)
            apart = [abs(a - b) for x in range(0, 1056, 12) for y in range(0, 900, 12)
                     for a, b in zip(drawn.get_at((x, y))[:3], whole.get_at((x, y))[:3])]
            self.assertLess(max(apart), 24, part)
            self.assertLess(sum(apart) / len(apart), 1, part)

    def test_a_skin_without_the_title_keeps_diss_practices_place(self):
        resources = self.resources()
        resources.library = library(x360_skin(self.pygame, title=False))
        renderer = self.module.X360ArenaRenderer(resources)
        surface = self.pygame.Surface((48, 64)).convert()
        renderer._backdrop(surface, 1, 200)
        self.assertEqual(surface.get_at((24, 5))[:3], (150, 150, 140))

    def with_josh(self):
        """A renderer whose library has the animations add-on: Josh orange standing, then blue and purple a second each,
        all well above the deck; MS3's, one white frame throughout."""
        def png(*colours):
            surface = self.pygame.Surface((30, 40), self.pygame.SRCALPHA)
            for i, colour in enumerate(colours):
                surface.fill(colour, (i * 10, 0, 10, 40))
            out = io.BytesIO()
            self.pygame.image.save(surface, out, 'x.png')
            return out.getvalue()
        box = [560, 200, 660, 400]
        cells = [dict(rect=[x, 0, 10, 40], box=box) for x in (0, 10, 20)]
        files = {26794: png((250, 120, 10), (0, 0, 255), (120, 0, 120)), 26795: png(*[(255, 255, 255)] * 3),
                 26300: json.dumps(dict(format='shshd-x360-animations', version=1,
                                        dance=dict(atlas=26794, period_ms=2000, stand=cells[0], frames=cells[1:]),
                                        dance_ms3=dict(atlas=26795, period_ms=2000, stand=cells[0],
                                                       frames=cells[1:]))).encode()}
        resources = self.resources()
        skin = resources.library.addon
        archive = SimpleNamespace(entries=files, read=files.__getitem__)
        resources.library.addon = lambda addon_id: (({'addon': addon_id}, archive) if addon_id == 'shsx360anim'
                                                    else skin(addon_id))
        renderer = self.module.X360ArenaRenderer(resources)
        x, y, _, _ = renderer._to_native(box)                # (the middle of the 10 x 40 there)
        self.josh_at = [round((x + self.module.JOSH_SHIFT[0]) * renderer.k) + 5,
                        round((y + self.module.JOSH_SHIFT[1]) * renderer.k) + 20]
        return renderer

    def josh(self, renderer, arena, now, faded_in=True):
        """What shows where he stands, his frames decoded and he faded in: his colour, or something else (None)."""
        session = self.session(arena)
        renderer.draw(None, session, now_ms=now)
        if renderer._josh_job is not None:
            for thread in threading.enumerate():
                if thread.name == 'arena-dance':
                    thread.join(10)
            renderer.draw(None, session, now_ms=now)
            if faded_in and renderer._josh_shown is not None:
                renderer._josh_shown = now - self.module.JOSH_FADE_MS
                renderer.draw(None, session, now_ms=now)
        return {(250, 120, 10): 'stands', (0, 0, 255): 'first', (120, 0, 120): 'second',
                (255, 255, 255): 'ms3'}.get(tuple(renderer.canvas.get_at(self.josh_at))[:3])

    def notes(self, *items):
        arena = self.arena()
        for slot in range(6):
            arena.set_item(slot, items[slot % len(items)])
        return arena

    def test_josh_dances_behind_the_deck_in_the_musical_games_only(self):
        renderer = self.with_josh()
        arena = self.notes(20, 18, 28)
        self.assertEqual(self.josh(renderer, arena, 0), 'stands')           # the clock whole: under the instructions
        arena.timer_ms -= 33
        self.assertEqual(self.josh(renderer, arena, 1000), 'first')
        self.assertEqual(self.josh(renderer, arena, 2500), 'second')
        self.assertEqual(self.josh(renderer, arena, 3100), 'first')         # round again
        arena.timer_ms = 0
        self.assertEqual(self.josh(renderer, arena, 4100), 'second')        # and to the panel's end
        self.assertIsNone(self.josh(renderer, self.notes(27, 1, 28), 5000))        # cars
        self.assertIsNone(self.josh(renderer, self.notes(18, 28), 5000))           # only bent notes and swaps

    def test_josh_isnt_on_the_slot_machines_panel_or_there_without_the_animations_addon(self):
        renderer = self.with_josh()
        arena = self.notes(20)
        renderer._panel_look = lambda *a: True
        renderer.draw(None, self.session(arena), now_ms=0)
        self.assertFalse(renderer.holds_dance)
        renderer = self.module.X360ArenaRenderer(self.resources())
        renderer.draw(None, self.session(arena), now_ms=0)
        self.assertFalse(renderer.holds_dance)

    def test_josh_stands_still_with_limited_animations_and_wears_ms3s_look(self):
        from exp_runtime import motion
        renderer = self.with_josh()
        arena = self.notes(20)
        arena.timer_ms -= 33
        with patch.object(motion, 'reduced', lambda: True):
            self.assertEqual(self.josh(renderer, arena, 0), 'stands')
            self.assertEqual(self.josh(renderer, arena, 2500), 'stands')
        renderer.resources.library.ms3_characters = True
        self.assertEqual(self.josh(renderer, arena, 2600), 'ms3')
        self.assertEqual(renderer._josh_atlas, 26795)

    def test_josh_fades_in_when_his_frames_are_ready_only_once_the_deck_is_up(self):
        renderer = self.with_josh()
        arena = self.notes(20)
        self.assertIsNone(self.josh(renderer, arena, 1000, faded_in=False))
        self.assertIsNone(self.josh(renderer, arena, 1000 + self.module.JOSH_FADE_MS // 2, faded_in=False))
        self.assertEqual(self.josh(renderer, arena, 1000 + self.module.JOSH_FADE_MS, faded_in=False), 'stands')

    def test_joshs_frames_are_let_go_with_the_game(self):
        renderer = self.with_josh()
        self.josh(renderer, self.notes(20), 0)
        self.assertTrue(renderer.holds_dance)
        self.assertNotIn(26794, renderer._images)           # each frame cut as it's due, not all at once
        renderer.drop_dance()
        self.assertFalse(renderer.holds_dance)
        self.assertIsNone(renderer._josh_job)

    def test_the_countdown_runs_once_press_ok_to_start_closes(self):
        renderer = self.module.X360ArenaRenderer(self.resources())
        arena = self.arena()
        arena.bubbles[0] = ('press ok to start', 0, -4)
        renderer.draw(None, self.session(arena), now_ms=1000)
        self.assertIsNone(renderer.countdown)
        arena.bubbles[0] = None                            # OK pressed: the game runs, the 3-2-1 plays over it
        renderer.draw(None, self.session(arena), now_ms=1100)
        self.assertEqual(renderer.countdown, 1100)
        renderer.draw(None, self.session(arena), now_ms=1100 + 2300)     # 0.5 + 0.75 + 1 s later: gone
        self.assertIsNone(renderer.countdown)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class X360SwitchTests(unittest.TestCase):
    def desktop(self, with_addon=True, arena=True):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        pygame.init()
        pygame.display.set_mode((1, 1))
        from exp_runtime.desktop import Desktop
        from exp_runtime.desktop_nr_arena import NRArenaRenderer
        from exp_runtime.desktop_nr_arena_x360 import X360ArenaRenderer
        resources = SimpleNamespace(library=library(x360_skin(pygame)) if with_addon
                                    else SimpleNamespace(addon=lambda addon_id: None))
        ui = Desktop.__new__(Desktop)
        ui.session = SimpleNamespace(resources=resources, engine=SimpleNamespace(nr_arena=object() if arena else None))
        ui.nr_arena_renderer = NRArenaRenderer(resources)
        ui.x360_arena_renderer = X360ArenaRenderer(resources)
        ui.x360_arena_renderer.available = lambda: ui.x360_arena_renderer.x360() is not None   # no New Rules skin here
        ui._x360_arena = None
        ui.hires_switch = Mock(return_value=True)
        return ui

    def test_the_switch_needs_the_addon_and_picks_the_renderer(self):
        ui = self.desktop()
        self.assertTrue(ui.x360_arena_switch())
        self.assertIs(ui._arena_renderer(), ui.nr_arena_renderer)          # New Rules' look by default
        ui.arena_skin = True
        self.assertIs(ui._arena_renderer(), ui.x360_arena_renderer)
        ui.arena_minigames = False                                          # no arena, no look to choose
        ui._arena_minigames = False
        self.assertFalse(ui.x360_arena_switch())
        self.assertIs(ui._arena_renderer(), ui.nr_arena_renderer)
        ui = self.desktop(with_addon=False)
        ui.x360_arena_renderer.available = lambda: False
        ui.arena_skin = True
        self.assertFalse(ui.x360_arena_switch())
        self.assertIs(ui._arena_renderer(), ui.nr_arena_renderer)

    def test_the_x360_sounds_and_music_stand_in_only_while_the_arena_shows_in_its_look(self):
        ui = self.desktop()
        self.assertIsNone(ui._x360_swaps())                                 # the switch is off
        ui.arena_skin = True
        sounds, music, archive = ui._x360_swaps()
        self.assertEqual(sounds, {26993: [26380], 26981: [26381], 26991: [26382]})
        self.assertEqual(music, {26994: 26390})
        self.assertEqual(archive.read(26390), b'RIFF\x03')
        ui = self.desktop(arena=False)
        ui.arena_skin = True
        self.assertIsNone(ui._x360_swaps())                                 # a word game's jingles stay New Rules'

    def test_the_x360_music_fades_out_at_times_up_and_new_rules_music_is_left_alone(self):
        from exp_runtime.nr_arena import NRArena
        ui = self.desktop()
        ui.arena_skin = True
        self.assertTrue(ui.x360_arena_switch())
        arena = NRArena.opened(False, True)
        engine = SimpleNamespace(nr_arena=arena)
        stream = SimpleNamespace(current=dict(id=26390), fade=None, stop=Mock())
        ui._end_x360_music(stream, engine, 100)
        stream.stop.assert_not_called()                     # the game is on
        arena.bubbles[0] = ['Get ready!', 0, 0]              # another bubble: still playing
        ui._end_x360_music(stream, engine, 150)
        stream.stop.assert_not_called()
        arena.timer_ms, arena.timer_total_ms, arena.time_up = 0, 40000, 0
        arena.set(-10, 762, 0, text="Time's up!")            # the timer out, its bubble shows: time_up
        self.assertEqual(arena.time_up, 1)
        ui._end_x360_music(stream, engine, 200)
        stream.stop.assert_called_once()
        stream = SimpleNamespace(current=dict(id=26994), fade=None, stop=Mock())       # New Rules' own track
        ui._end_x360_music(stream, SimpleNamespace(nr_arena=None), 300)
        stream.stop.assert_not_called()
        stream = SimpleNamespace(current=dict(id=26390), fade=None, stop=Mock())       # the arena already gone
        ui._end_x360_music(stream, SimpleNamespace(nr_arena=None), 300)
        stream.stop.assert_called_once()

    def tutorial(self, title='welcome to the `rhyming` game.  view tutorial?', skin=True):
        from exp_runtime.nr_arena import NRArena
        ui = self.desktop()
        ui.arena_skin = skin
        action = SimpleNamespace(details=dict(title=title, options=['yes', 'no']))
        ui.session.pending = action
        ui.session.answer = Mock()
        ui.session.engine = SimpleNamespace(nr_arena=NRArena.opened(False, True), music_serial=4)
        ui._attempt = lambda work: work()
        ui.x360_arena_renderer.x360()[0]['tutorial_music'] = 26391
        ui.x360_arena_renderer.x360()[1].read = Mock(return_value=b'mp3')
        ui.music_enabled, ui.menu_open = True, False
        return ui, action

    def test_a_yes_to_view_tutorial_starts_the_tutorial_until_the_games_music_request(self):
        ui, action = self.tutorial()
        ui._resolve_arena_menu(action, 0)
        ui.session.answer.assert_called_once_with(0)
        self.assertTrue(ui._in_x360_tutorial())
        ui.session.engine.music_serial = 5                  # the game's own track
        self.assertFalse(ui._in_x360_tutorial())
        self.assertIsNone(ui.x360_tutorial)

    def test_no_tutorial_comes_from_a_no_or_another_menu_or_new_rules_own_look(self):
        ui, action = self.tutorial()
        ui._resolve_arena_menu(action, 1)
        self.assertFalse(ui._in_x360_tutorial())
        ui, action = self.tutorial(title='play again?')
        ui._resolve_arena_menu(action, 0)
        self.assertFalse(ui._in_x360_tutorial())
        ui, action = self.tutorial(skin=False)
        ui._resolve_arena_menu(action, 0)
        self.assertFalse(ui._in_x360_tutorial())

    def test_a_tutorial_loops_its_own_music_and_the_games_track_or_its_end_takes_over(self):
        ui, action = self.tutorial()
        stream = SimpleNamespace(current=None, fade=None, play=Mock(), stop=Mock())
        ui._x360_tutorial_music(stream, 100)
        stream.play.assert_not_called()                     # not before the yes
        ui._resolve_arena_menu(action, 0)
        ui._x360_tutorial_music(stream, 100)
        args = stream.play.call_args
        self.assertEqual(args.args[:2], (26391, True))
        self.assertEqual(args.args[2](26391), (b'mp3', 0))
        ui.music_enabled = False
        stream.play.reset_mock()
        ui._x360_tutorial_music(stream, 110)
        stream.play.assert_not_called()                     # Music off stays off
        stream.current = dict(id=26391)
        ui.session.engine.nr_arena = None                   # the arena gone before its game: nothing else stops it
        ui._end_x360_music(stream, ui.session.engine, 120)
        stream.stop.assert_called_once()

    def test_a_tutorials_hits_play_the_games_sounds_but_the_games_own_are_left_to_it(self):
        ui, action = self.tutorial()
        ui._play_sounds = Mock()
        ui.x360_arena_renderer.hits = ['good']
        ui._x360_tutorial_sounds()
        ui._play_sounds.assert_not_called()                 # the game's: its own script plays them
        ui._resolve_arena_menu(action, 0)
        self.assertEqual(ui.x360_arena_renderer.hits, [])   # (and they don't carry over)
        ui.x360_arena_renderer.hits = ['good', 'bad']
        ui._x360_tutorial_sounds()
        ui._play_sounds.assert_called_once_with([26980 + 13, 26980 + 1])
        self.assertEqual(ui.x360_arena_renderer.hits, [])

    def test_the_look_is_new_rules_by_default_and_kept(self):
        from exp_runtime.menu import preference_defaults
        self.assertIs(preference_defaults()['arena_skin'], False)


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class AnimationSourceTests(unittest.TestCase):
    """Josh's dance and the leash game's cast: from the animations add-on (owner, 2026-11-18), or else the X360 add-on's own
    copy, which it held up to its revision 21 (desktop_nr_arena_x360.animation_source)."""

    def setUp(self):
        from exp_runtime import desktop_nr_arena_x360
        self.module = desktop_nr_arena_x360

    @staticmethod
    def archive(spec):
        files = {26300: json.dumps(spec).encode()}
        return SimpleNamespace(entries=files, read=files.__getitem__)

    def resources(self, addons):
        return SimpleNamespace(library=SimpleNamespace(addon=lambda addon_id: ({'addon': addon_id}, addons[addon_id])
                                                       if addon_id in addons else None))

    def test_the_animations_addon_comes_first_and_the_x360_addons_own_copy_after_it(self):
        module = self.module
        old_skin = ({'booth': {'dance': {'atlas': 1}}, 'leash': {'cast': {'shot': [1, 1]}}}, 'x360 archive')
        anim = self.archive(dict(format=module.ANIMATIONS_FORMAT, version=module.ANIMATIONS_VERSION,
                                 dance={'atlas': 2}, leash_cast={'shot': [2, 2]}))
        spec, archive = module.animation_source(self.resources({module.ANIMATIONS_ADDON: anim}), old_skin)
        self.assertEqual((spec['dance'], spec['leash_cast'], archive), ({'atlas': 2}, {'shot': [2, 2]}, anim))
        spec, archive = module.animation_source(self.resources({}), old_skin)          # an X360 add-on up to revision 21
        self.assertEqual((spec, archive), ({'dance': {'atlas': 1}, 'leash_cast': {'shot': [1, 1]}}, 'x360 archive'))
        other = self.archive(dict(format='something else', version=1, dance={'atlas': 3}))
        self.assertEqual(module.animation_source(self.resources({module.ANIMATIONS_ADDON: other}), old_skin)[1],
                         'x360 archive')                                                 # a format it doesn't know
        spec, _ = module.animation_source(self.resources({}), ({'booth': {}, 'leash': {}}, 'x360 archive'))
        self.assertEqual(spec, {})                                                       # revision 22 alone: no animations
        self.assertIsNone(module.animation_source(self.resources({}), None))
