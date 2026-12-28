"""shshd-runtime: Claire Hart Dialogue on CoD's other screens (CLAIRE_HART_SKIN_PLAN.md; owner, 2026-11-21): the shared
pieces (desktop_ch_ui.ChUi: Classic's panel with its title tab, rows, pills, the timer bar, the popup), only with chc revision
2's `ui` (revision 1 keeps CoD's look), and the message panel drawn in them."""
import io
from copy import deepcopy
import json
import os
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame


def png(size, colour):
    surface = pygame.Surface(size, pygame.SRCALPHA)
    surface.fill(colour)
    out = io.BytesIO()
    pygame.image.save(surface, out, 'piece.png')
    return out.getvalue()


def a_chc(ui=True):
    """A chc's skin resources: its spec (with or without `ui`), the pieces at Classic's sizes, Romic as the default font."""
    path = pygame.font.get_default_font()
    with open(path if os.path.exists(path) else os.path.join(os.path.dirname(pygame.__file__), path), 'rb') as file:
        font = file.read()
    spec = {'version': 1, 'fonts': {'body': 28004, 'bold': 28005}, 'pill': [29106, 29107]}
    resources = {28004: font, 28005: font, 29106: png((209, 57), (0, 160, 0, 255)), 29107: png((209, 57), (0, 90, 0, 255))}
    if ui:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools', 'translate'))
        from ch_dialogue_skin import UI_SOURCES, ui_spec
        spec['ui'] = ui_spec()
        sizes = {29109: (718, 498), 29110: (328, 244), 29111: (541, 76), 29112: (225, 82), 29113: (494, 37),
                 29114: (625, 70), 29115: (624, 74), 29116: (45, 45), 29117: (45, 45), 29118: (209, 57)}
        for resource in UI_SOURCES:
            resources[resource] = png(sizes[resource], (20 + resource % 7 * 30, 90, 80, 255))
    resources[29100] = json.dumps(spec).encode()
    library = SimpleNamespace(addon_resource=lambda addon, resource: resources.get(resource) if addon == 'chc' else None)
    return SimpleNamespace(library=library, dialogue_skin=lambda: spec), spec


class ChUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def test_only_chc_revision_2_gives_the_pieces(self):
        from exp_runtime.desktop_ch_ui import ChUi
        self.assertIsNone(ChUi.of(a_chc(ui=False)[0]))                  # (revision 1: CoD's own look stays)
        self.assertIsNone(ChUi.of(SimpleNamespace(library=None, dialogue_skin=lambda: None)))     # (the switch off)
        resources, _ = a_chc()
        self.assertIs(ChUi.of(resources), ChUi.of(resources))            # (kept for the spec)

    def test_a_freed_specs_pieces_are_not_another_skins(self):
        # (owner, 2026-11-27: a skin switched in Story UI frees the other's spec; a new one may take its id)
        from exp_runtime.desktop_ch_ui import ChUi
        resources, spec = a_chc()
        stale = object()
        resources.library._ch_ui = {(spec.get('addon'), id(spec)): ({'addon': 'ch2'}, stale)}
        found = ChUi.of(resources)
        self.assertIsNot(found, stale)
        self.assertIs(ChUi.of(resources), found)

    def test_episodes_reading_their_own_copy_of_the_spec_share_one_set_of_pieces(self):
        # (2026-12-20: each episode's copy made another ChUi on the library, never freed)
        from exp_runtime.desktop_ch_ui import ChUi
        resources, spec = a_chc()
        first = ChUi.of(resources)
        for _ in range(5):
            copy = deepcopy(spec)
            self.assertIs(ChUi.of(SimpleNamespace(library=resources.library, dialogue_skin=lambda c=copy: c)), first)
        self.assertEqual(len(resources.library._ch_ui), 1)
        changed = dict(deepcopy(spec), fonts={'body': 28005, 'bold': 28005})
        other = ChUi.of(SimpleNamespace(library=resources.library, dialogue_skin=lambda: changed))
        self.assertIsNot(other, first)                                       # (a changed spec: made again)
        self.assertEqual(len(resources.library._ch_ui), 1)

    def test_pieces_of_many_sizes_stay_within_the_budget_and_the_last_drawn_are_kept(self):
        # (2026-12-20: every panel height High School Story's choices drew was kept, and the iPad ran out of memory)
        from exp_runtime.desktop_ch_ui import ChUi, Made
        ui = ChUi.of(a_chc()[0])
        ui._made = Made(budget=4_000_000)
        for height in range(300, 900, 10):
            ui.panel((1000, height), 1.0)
        self.assertLessEqual(ui._made.pixels, 4_000_000)
        self.assertEqual(ui._made.pixels, sum(v.get_width() * v.get_height() for v in ui._made.values()))
        last = ui.panel((1000, 890), 1.0)
        self.assertIs(ui.panel((1000, 890), 1.0), last)                     # (the latest still kept: the same picture)
        first = ui.panel((1000, 300), 1.0)
        self.assertEqual(first.get_size(), (1000, 300))                      # (an old one dropped is made again)

    def test_the_panel_keeps_its_header_and_its_tab_grows_with_a_long_title(self):
        from exp_runtime.desktop_ch_ui import ChUi
        ui = ChUi.of(a_chc()[0])
        panel = ui.panel((1120, 600), 1.2)
        self.assertEqual(panel.get_size(), (1120, 600))
        self.assertAlmostEqual(ui.header_height(1.2), 102 * 1.2)
        short, long = ui.panel((1120, 600), 1.2, 50), ui.panel((1120, 600), 1.2, 900)
        self.assertIsNot(short, long)                                    # (a title wider than the tab widens it)
        self.assertEqual(ui.row((900, 120), 1.0, lit=True).get_size(), (900, 120))
        self.assertEqual(ui.pill((400, 80), 1.4).get_size(), (400, 80))
        full, half = ui.timer((600, 40), 0.5, 1.0), ui.timer((600, 40), 0.5, 0.5)
        self.assertNotEqual(full.get_at((500, 20)), half.get_at((500, 20)))   # (the fill cut at its fraction)
        self.assertGreater(ui.pitch(40), ui.font(40).get_linesize() - 1)

    def test_a_light_skin_gives_its_rows_pills_and_popup_dark_text(self):
        """User Test's skin (owner, 2026-11-26): pale tags as rows, green pills and a paper popup take dark text, by the spec's
        `colours` (row_text, row_lit_text, pill_text, popup_title, popup_text), and dark text has no drop shadow. A skin
        without them keeps its text, lit and gold colours there, as Classic's."""
        from exp_runtime.desktop_ch_ui import ChUi
        classic = ChUi.of(a_chc()[0])
        self.assertEqual((classic.ROW_TEXT, classic.ROW_LIT_TEXT, classic.PILL_TEXT, classic.POPUP_TITLE_COLOUR,
                          classic.POPUP_TEXT_COLOUR), (classic.TEXT, classic.LIT, classic.TEXT, classic.GOLD, classic.TEXT))
        resources, spec = a_chc()
        spec['ui'] = dict(spec['ui'], colours=dict(spec['ui']['colours'], row_text=[40, 48, 30], row_lit_text=[22, 44, 8],
                                                   pill_text=[48, 56, 40], popup_title=[56, 26, 2],
                                                   popup_text=[56, 26, 2]))
        light = ChUi(resources.library, spec)
        self.assertEqual((light.ROW_TEXT, light.PILL_TEXT, light.POPUP_TEXT_COLOUR), ((40, 48, 30), (48, 56, 40), (56, 26, 2)))
        for colour, shaded in (((56, 26, 2), False), ((239, 235, 226), True)):
            target = pygame.Surface((200, 80), pygame.SRCALPHA)
            target.fill((0, 0, 0, 0))
            light.text(target, 'W', 60, colour, (100, 40))
            bare = light.font(60).render('W', True, colour)
            inked = sum(1 for x in range(200) for y in range(80) if target.get_at((x, y))[3])
            alone = sum(1 for x in range(bare.get_width()) for y in range(bare.get_height()) if bare.get_at((x, y))[3])
            self.assertEqual(inked > alone, shaded, colour)             # (a shadow inks more than the letter alone)

    def test_a_skin_keeps_titles_off_its_tab_ends_and_controls_off_its_row_ends(self):
        """User Test's (owner, 2026-11-26): its plate's bolts keep a title off the tab's ends (`tab_clear`, so the plate's
        middle grows instead), and its rows' arrow tips keep the controls in (`end`). Classic's keep their own."""
        from exp_runtime.desktop_ch_ui import ChUi
        from exp_runtime.desktop_cod_pause import CodPauseMenu
        from exp_runtime.desktop_pause_hd import CONTROL_RIGHT
        classic = ChUi.of(a_chc()[0])
        resources, spec = a_chc()
        t0, t1, t2, t3 = spec['ui']['panel']['tab']
        spec['ui'] = dict(spec['ui'], panel=dict(spec['ui']['panel'], tab_clear=t1 - t0),
                          row=dict(spec['ui']['row'], end=40))
        usertest = ChUi(resources.library, spec)
        self.assertEqual((classic.tab_clear, classic.row_end()), (ChUi.TAB_CLEAR, 0))
        self.assertLess(usertest.title_room(1000, 1.0), classic.title_room(1000, 1.0))
        middle, _ = usertest.tab_bounds(1000, 1.0, title_width=(t2 - t1) + 10)
        self.assertEqual(middle, (t2 - t1) + 10)                        # (the whole title in the middle)
        menu = SimpleNamespace(ui=usertest, SKIN_ART=.9)
        self.assertEqual(CodPauseMenu.control_right(menu), CONTROL_RIGHT + 36)
        self.assertEqual(CodPauseMenu.control_right(SimpleNamespace(ui=None, SKIN_ART=.9)), CONTROL_RIGHT)

    def test_a_skin_may_bring_its_own_switch(self):
        """User Test's switch (owner, 2026-11-26): its two pictures, a label drawn on each; drawn by the skinned menu in place
        of CoD's, and the host's native switch not placed over it. A skin without one keeps CoD's."""
        from exp_runtime.desktop_ch_ui import ChUi
        from exp_runtime.desktop_cod_pause import CodPauseMenu
        resources, spec = a_chc()
        self.assertIsNone(ChUi(resources.library, spec).switch(48, True))
        held = {29119: png((79, 48), (60, 200, 30, 255)), 29120: png((79, 48), (30, 50, 30, 255))}
        library = SimpleNamespace(addon_resource=lambda addon, resource: held.get(resource) or
                                  resources.library.addon_resource(addon, resource))
        spec['ui'] = dict(spec['ui'], switch={'on': 29119, 'off': 29120, 'size': [79, 48], 'on_label': ['On', 24, 23],
                                              'off_label': ['Off', 53, 23], 'height': 66})
        ui = ChUi(library, spec)
        on, off = ui.switch(66, True), ui.switch(66, False)
        self.assertEqual(on.get_height(), 66)
        self.assertEqual(round(on.get_width()), round(79 * 66 / 48))
        self.assertNotEqual(on.get_at((60, 10)), off.get_at((60, 10)))
        self.assertTrue(CodPauseMenu.skin_switch(SimpleNamespace(ui=ui)))
        self.assertFalse(CodPauseMenu.skin_switch(SimpleNamespace(ui=None)))

    def test_a_shrinking_timer_keeps_its_rounded_end(self):
        """Owner, 2026-11-24 (the sequel's skin): a timer cut square had a flat end; with `shrink` its fill is drawn as
        long as the time left, its own rounded end there. Classic's is cut, as before."""
        from PIL import Image
        from exp_runtime.desktop_ch_ui import ChUi
        resources, spec = a_chc()
        rounded = Image.new('RGBA', (624, 74), (200, 40, 40, 255))
        rounded.paste((0, 0, 0, 0), (604, 0, 624, 12))                   # (its end's top corner: see-through)
        out = io.BytesIO()
        rounded.save(out, 'PNG')
        data = {29115: out.getvalue()}
        library = SimpleNamespace(addon_resource=lambda addon, r: data.get(r) or resources.library.addon_resource(addon, r))
        corner = (299, 1)                                               # (the half-full fill's end, at its top)
        cut = ChUi(library, dict(spec)).timer((600, 40), 1.0, 0.5).get_at(corner)
        shrunk_spec = dict(spec, ui=dict(spec['ui'], timer=dict(spec['ui']['timer'], shrink=True)))
        shrunk = ChUi(library, shrunk_spec).timer((600, 40), 1.0, 0.5).get_at(corner)
        near = lambda colour: max(abs(a - b) for a, b in zip(tuple(colour)[:3], (200, 40, 40))) < 12     # noqa: E731
        self.assertTrue(near(cut))                                       # (cut: the fill's middle there)
        self.assertFalse(near(shrunk))                                   # (shrunk: its rounded end, the back showing)

    def test_the_message_panel_draws_in_classics_panel_when_the_skin_is_on(self):
        from exp_runtime.desktop_message_hd import CodMessageRenderer
        from exp_runtime.message_panel import MessagePanel
        strings = {29: 'Continue', 30: 'Wait', 36: 'Tap to go on', 39: 'Please wait'}
        session = SimpleNamespace(engine=SimpleNamespace(message_panel=MessagePanel('Objectives', 'Find the phone.', 0, 1000),
                                                         panel=SimpleNamespace(background_id=-1)))
        for ui in (True, False):
            resources, _ = a_chc(ui=ui)
            renderer = CodMessageRenderer(resources, SimpleNamespace())
            with mock.patch.object(CodMessageRenderer, 'strings', lambda self: strings), \
                    mock.patch('exp_runtime.desktop_message_hd.HdMessageRenderer.draw_own', return_value='CoD') as plain:
                buttons = renderer.draw(None, session)
            if ui:
                plain.assert_not_called()
                self.assertEqual(buttons[-1][1], ('continue',))           # (the same taps as CoD's panel)
                self.assertEqual(renderer.footer_text, 'Tap to go on')
                middle = renderer.canvas.get_at((renderer.canvas.get_width() // 2, renderer.canvas.get_height() // 2))
                self.assertGreater(middle.a, 200)                        # (the panel drawn mid-frame)
                from exp_runtime.desktop_ch_ui import ChUi
                with mock.patch.object(ChUi, 'wrap', autospec=True, side_effect=ChUi.wrap) as wrapped, \
                        mock.patch.object(CodMessageRenderer, 'strings', lambda self: strings):
                    renderer.draw(None, SimpleNamespace(engine=session.engine, text_scale=1.4))
                self.assertEqual(round(wrapped.call_args.args[2] / (renderer.SKIN_BODY * renderer.SKIN_POINT), 3),
                                 round(1.4 * wrapped.call_args.args[3] / (renderer.WIDTH * renderer.K - 4 * renderer.SKIN_PAD), 3))
            else:
                self.assertEqual(buttons, 'CoD')                          # (revision 1: CoD's own panel)


class ShsHdScreenTests(unittest.TestCase):
    """SHS HD's own screens in an SHS add-on's skin (High School Story's; owner, 2026-11-30): the message panel and the
    in-story pause menu take the skin as CoD's do."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def test_shs_hds_message_panel_draws_in_the_skin(self):
        from exp_runtime.desktop_message_hd import HdMessageRenderer
        from exp_runtime.message_panel import MessagePanel
        strings = {26: 'Continue', 27: 'Wait', 33: 'Tap to go on', 36: 'Please wait'}
        session = SimpleNamespace(engine=SimpleNamespace(message_panel=MessagePanel('Hearst High', 'Welcome!', 0, 1000),
                                                         panel=SimpleNamespace(background_id=-1)))
        for ui in (True, False):
            resources, _ = a_chc(ui=ui)
            art = SimpleNamespace(image=lambda resource: None)
            renderer = HdMessageRenderer(resources, art)
            with mock.patch.object(HdMessageRenderer, 'strings', lambda self: strings), \
                    mock.patch.object(HdMessageRenderer, 'draw_own', return_value='SHS') as own:
                buttons = renderer.draw(None, session)
            if ui:
                own.assert_not_called()
                self.assertEqual((buttons[-1][1], renderer.footer_text), (('continue',), 'Tap to go on'))
                middle = renderer.canvas.get_at((renderer.canvas.get_width() // 2, renderer.canvas.get_height() // 2))
                self.assertGreater(middle.a, 200)
            else:
                self.assertEqual(buttons, 'SHS')

    def test_shs_hds_pause_menu_takes_the_skin_and_its_page_colours(self):
        from exp_runtime.desktop_pause_skin import SkinnedPauseMenu
        from exp_runtime.desktop_cod_pause import CodPauseMenu
        resources, spec = a_chc()
        spec['ui']['colours'] = dict(spec['ui']['colours'], page=[247, 243, 226], rule=[200, 191, 157])
        menu = SkinnedPauseMenu(resources)
        ui = menu.skin()
        self.assertIsNotNone(ui)
        self.assertEqual((menu.PAGE_BACKGROUND, menu.SEPARATOR_COLOR), ((247, 243, 226), (200, 191, 157)))
        self.assertEqual(menu.see_through((255, 255, 255)), (247, 243, 226, 255))     # (a light page: the skin's)
        plain = SkinnedPauseMenu(a_chc(ui=False)[0])
        self.assertIsNone(plain.skin())                                  # (no `ui`: SHS HD's own menu)
        self.assertIn('StorySkinPause', [c.__name__ for c in CodPauseMenu.__mro__])  # (CoD's shares it)


class SkinOptionTests(unittest.TestCase):
    """The `ui` options High School Story's skin brought (docs/ADDONS.md "Skins"; owner, 2026-11-30): a title face of its
    own with a white edge, text in a face the player supplies, no drop shadow, and a stopwatch for a timer."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def skin(self, **ui):
        from exp_runtime.desktop_ch_ui import ChUi
        resources, spec = a_chc()
        spec['ui'].update(ui)
        return ChUi(resources.library, spec), spec

    def test_a_title_face_with_a_white_edge(self):
        ui, spec = self.skin(colours={'title': [122, 26, 34], 'title_edge': [255, 255, 255]})
        spec['ui']['panel']['title_face'] = 'bold'
        plain = ui.font(20).render('TITLE', True, (0, 0, 0))
        edged = ui.titled('TITLE', 20, ui.TITLE)
        self.assertGreater(edged.get_width(), plain.get_width())                # (the edge round it)
        colours = {edged.get_at((x, y))[:3] for x in range(edged.get_width()) for y in range(edged.get_height())
                   if edged.get_at((x, y))[3] == 255}
        self.assertIn((255, 255, 255), colours)
        self.assertIn((122, 26, 34), colours)

    def test_a_face_by_role_and_no_shadow(self):
        ui, spec = self.skin(text_shadow=False)
        spec['fonts']['ui'] = 'arial-rounded'
        with mock.patch('exp_runtime.vector_text.system_font_path', return_value=None) as found:
            self.assertIsNotNone(ui.font(18))
        found.assert_called_once_with('arial-rounded', ui.library)
        target = pygame.Surface((200, 60), pygame.SRCALPHA)
        ui.text(target, 'Hi', 18, (255, 255, 255), (100, 30))
        self.assertFalse(any(target.get_at((x, y))[:3] == (0, 0, 0) and target.get_at((x, y))[3]
                             for x in range(200) for y in range(60)))             # (white only: no shadow)

    def test_a_stopwatch_hand_turns_as_the_time_runs_out(self):
        from exp_runtime.desktop_ch_ui import ChUi
        resources, spec = a_chc()
        held = resources.library.addon_resource
        dial = png((174, 214), (230, 230, 230, 255))
        hand = pygame.Surface((174, 214), pygame.SRCALPHA)
        pygame.draw.line(hand, (200, 0, 0, 255), (85, 123), (85, 60), 6)      # (up from the pivot)
        out = io.BytesIO()
        pygame.image.save(hand, out, 'hand.png')
        pieces = {40001: dial, 40002: out.getvalue()}
        library = SimpleNamespace(addon_resource=lambda addon, resource: pieces.get(resource) or held(addon, resource))
        spec['ui']['clock'] = {'dial': 40001, 'hand': 40002, 'size': [174, 214], 'pivot': [85, 123]}
        ui = ChUi(library, spec)
        full, half = ui.clock(214, 1), ui.clock(214, .5)
        red = lambda s, x, y: s.get_at((x, y))[0] > 150 and s.get_at((x, y))[1] < 80     # noqa: E731
        self.assertTrue(red(full, 85, 75))                                     # at the top while it's all left
        self.assertTrue(red(half, 85, 170))                                    # half gone: pointing down
        self.assertIsNone(self.skin()[0].clock(100, 1))                        # (Classic's: its bar)

    def test_the_screens_may_have_plain_pills_of_their_own(self):
        # (High School Story's Continue has NEXT in its art: its popups and windows take `ui.pill`'s plain buttons)
        ui, spec = self.skin(pill=[29118, 29118])
        held = ui.source.addon_resource
        picked = []
        ui.source = SimpleNamespace(addon_resource=lambda addon, resource: (picked.append(resource), held(addon, resource))[1])
        ui.pill((120, 40), .5)
        self.assertEqual(picked, [29118])


class ChWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def windows(self, ui=True):
        from exp_runtime.desktop_cod_menu import CodMenuWindows
        resources, _ = a_chc(ui=ui)
        windows = CodMenuWindows.__new__(CodMenuWindows)
        no, yes = SimpleNamespace(id=25, label='No'), SimpleNamespace(id=24, label='Yes')
        menus = {16: SimpleNamespace(id=16, style=2, title='Exit Game?', message='Leave and open your browser?'),
                 38: SimpleNamespace(id=38, style=0xff, title='Connection Error', message='Unable to connect.')}
        windows.data = SimpleNamespace(menu=menus.get, items=lambda menu: [no, yes] if menu == 16 else [no])
        windows.art = SimpleNamespace(resources=resources)
        windows.library = resources.library
        windows.items = windows.data.items
        windows.text_for = lambda value, variables=None: value
        windows.item_label = lambda action, variables: action.label
        windows.strings = lambda: {154: 'OK'}
        return windows, (no, yes)

    def test_an_alert_and_a_notice_take_classics_popup_and_their_taps_follow_the_pills(self):
        from exp_runtime.hd_ui import FRAME, S
        windows, (no, yes) = self.windows()
        layer = pygame.Surface((FRAME[0] * S, FRAME[1] * S), pygame.SRCALPHA)
        g = windows.draw(layer, 16, pressed=('item', 24))
        self.assertEqual(g['kind'], 'alert')
        self.assertEqual([command for _, command in windows.hits], [('item', 25), ('item', 24)])
        left, right = (rect for rect, _ in windows.hits)
        self.assertLess(left.right, FRAME[0] / 2)
        self.assertGreater(right.left, FRAME[0] / 2)                     # (No left of the middle, Yes right)
        self.assertGreater(layer.get_at((left.centerx * S, left.centery * S)).a, 200)    # (a pill drawn under each tap)
        windows.draw(layer, 38)
        self.assertEqual([command for _, command in windows.hits], [('item', 25)])     # (the notice's one OK)

    def test_a_list_takes_the_skins_panel_and_rows_and_keeps_a_tap_per_row(self):
        """Owner, 2026-12-01 (V120_PLAN.md H3, mock-up B): "Miss An Episode?" in the skin's panel with a row per item, the
        held one lit; a footer button becomes the pill. Without the pieces the list keeps CoD's card."""
        from exp_runtime.desktop_hd_menu import HdMenuWindows
        from exp_runtime.desktop_pause_hd import PANEL_W, PANEL_X
        from exp_runtime.hd_ui import FRAME, S
        from exp_runtime.menu_engine import NO_STRING
        windows, _ = self.windows()
        rows = [SimpleNamespace(id=i, label=label) for i, label in ((29, 'Episodes On Demand'), (32, 'Replay'), (31, 'Main Menu'))]
        back = SimpleNamespace(id=40, label='', is_footer_button=True)
        menus = {23: SimpleNamespace(id=23, style=1, title='Miss An Episode?', message=NO_STRING),
                 15: SimpleNamespace(id=15, style=1, title='Legal', message=NO_STRING),
                 9: SimpleNamespace(id=9, style=1, title='Legal', message='A list with a message')}
        windows.data = SimpleNamespace(menu=menus.get, items=lambda menu: rows + ([back] if menu == 15 else []))
        windows.items = windows.data.items
        layer = pygame.Surface((FRAME[0] * S, FRAME[1] * S), pygame.SRCALPHA)
        g = windows.draw(layer, 23, pressed=('item', 32))
        self.assertEqual(g['kind'], 'list')
        self.assertEqual([command for _, command in windows.hits], [('item', 29), ('item', 32), ('item', 31)])
        boxes = [rect for rect, _ in windows.hits]
        self.assertTrue(all(box.x == PANEL_X and box.width == PANEL_W for box in boxes))
        self.assertEqual([b.top for b in boxes[1:]], [a.bottom for a in boxes[:-1]])     # (one under another)
        self.assertGreater(layer.get_at((boxes[1].centerx * S, boxes[1].centery * S)).a, 200)
        self.assertIsNot(windows.list_menu().ui, None)
        windows.draw(layer, 15)
        self.assertEqual(windows.hits[-1][1], ('item', 40))                  # (the footer's pill, below the rows)
        self.assertGreater(windows.hits[-1][0].top, boxes[-1].bottom - 40)
        with mock.patch.object(HdMenuWindows, 'draw', return_value='CoD card') as plain:
            self.assertEqual(windows.draw(layer, 9), 'CoD card')            # (a list with a message keeps CoD's card)
            plain.assert_called_once()
            plain.reset_mock()
            plain_windows, _ = self.windows(ui=False)
            plain_windows.data, plain_windows.items = windows.data, windows.items
            self.assertEqual(plain_windows.draw(layer, 23), 'CoD card')
            plain.assert_called_once()

    def test_without_the_pieces_the_windows_keep_cods_card(self):
        from exp_runtime.desktop_hd_menu import HdMenuWindows
        windows, _ = self.windows(ui=False)
        with mock.patch.object(HdMenuWindows, 'draw', return_value='CoD card') as plain:
            self.assertEqual(windows.draw(None, 16), 'CoD card')
        plain.assert_called_once()


class ChChoiceTests(unittest.TestCase):
    """The choice (and the skip prompt, the quiz) in the skin: CoD's rows and taps, Classic's art."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def page(self, timed=False, scored=False):
        from exp_runtime.hd_choice import COD_GEOMETRY, HdChoicePage, HdRow
        from exp_runtime.ui_assets import Rect
        rows = tuple(HdRow(i, i, Rect(23, 150 + 44 * i, 274, 44), None, (35, 160 + 44 * i)) for i in range(3))
        footer = 150 + 44 * 3
        return HdChoicePage(theme=0, top=90, header_widget=7, header_height=30, tall_title=False, description_height=30,
                            rows_top=150, rows_height=132, footer_widget=3, footer_top=footer,
                            footer_height=60 if timed or scored else 20, title_font='', title=None, title_origin=(0, 0),
                            description=None, description_origin=(30, 125), description_font='', rows=rows,
                            portrait=None, portrait_clip=None, max_scroll=0, table=Rect(23, 150, 274, 132),
                            timer_center=(161, footer + 30) if timed or scored else None, row_colors=((0,) * 4,) * 3,
                            scored=scored, geometry=COD_GEOMETRY)

    def renderer(self, page, details):
        from exp_runtime.desktop_choice import ChoiceRenderer
        resources, _ = a_chc()
        art = SimpleNamespace(game_id=lambda: 'cod', image=lambda background: None,
                              background_origin=lambda background, engine: (160, 180))
        renderer = ChoiceRenderer(resources, SimpleNamespace(), art, scale=2)
        renderer.cached_page, renderer.cached_details, renderer.age_ms = page, details, 5000
        return renderer

    def session(self, details, remaining=None, game=None):
        return SimpleNamespace(pending=SimpleNamespace(details=details), remaining_ms=remaining,
                               engine=SimpleNamespace(word_game=game, panel=SimpleNamespace(background_id=-1)))

    def test_a_choice_keeps_cods_rows_and_taps_and_lights_the_focused_row(self):
        details = dict(title='What do you say?', text='Where were you?', options=['Home', 'Out', 'No comment'],
                       details=['', 'Open till 5', ''], timeout_ms=0)
        page = self.page()
        renderer = self.renderer(page, details)
        _, buttons = renderer.draw_hd(None, self.session(details), page, 0, None, None, False, focus=1)
        self.assertEqual([command for _, command in buttons], [('choose', 0), ('choose', 1), ('choose', 2), ('menu',)])
        self.assertEqual([(r.x, r.y, r.w, r.h) for r, _ in buttons[:3]], [(23, 150 + 44 * i, 274, 44) for i in range(3)])
        self.assertIn(('ch', 'Out', (540, 80), True, 'Open till 5', 1), renderer._labels)   # (lit, with its detail line)
        self.assertIn(('ch', 'Home', (540, 80), False, None, 1), renderer._labels)
        self.assertGreater(renderer.canvas.get_at((320, 120 * 2)).a, 200)       # (the panel under the description)
        self.assertEqual(renderer.overlay.get_at((320, (282 + 30) * 2)).a, 0)   # (no timer on an untimed choice)

    def test_text_size_sets_the_answers_and_the_question(self):
        # Owner, 2026-12-28: an add-on's look takes Text Size; a quiz keeps its own.
        from exp_runtime.desktop_ch_ui import ChUi
        details = dict(title='Pick', text='Which?', options=['A', 'B', 'C'], timeout_ms=0)
        page, asked = self.page(), []
        renderer = self.renderer(page, details)
        session = self.session(details)
        session.text_scale = 1.4
        self.assertEqual([renderer.scale_for(session, details, game) for game in (None, object())], [1.4, 1])
        self.assertEqual(renderer.scale_for(session, dict(details, panel_limit=300), None), 1)
        fit = ChUi.fit

        def noted(self, words, px, *room):
            asked.append(px)
            return fit(self, words, px, *room)
        with mock.patch.object(ChUi, 'fit', noted):
            for scale in (1, 1.4):
                renderer.text_scale = scale
                renderer.draw_hd(None, session, page, 0, None, None, False)
        self.assertEqual([round(px, 3) for px in asked], [28] * 4 + [39.2] * 4)       # (the question and three answers)

    def test_an_answer_keeps_off_a_rows_rim(self):
        # High School Story's rows have a white rim and a shadow under it: an answer of two lines ran over its foot.
        from exp_runtime.desktop_ch_ui import ChUi
        resources, _ = a_chc()
        ui = ChUi.of(resources)
        self.assertEqual(ui.row_edges(80, .6), (0, 0))                          # (a plain band)
        art = pygame.Surface((100, 100), pygame.SRCALPHA)
        art.fill((255, 255, 255, 255), (0, 0, 100, 90))
        art.fill((40, 60, 140, 255), (0, 10, 100, 70))
        rimmed = ChUi(resources.library, dict(ui.spec, ui=dict(ui.ui, row={'picture': 1, 'slice': [9, 0, 9, 0]})))
        rimmed._pictures[1] = art
        self.assertEqual(rimmed.row_edges(50, .6), (5, 10))
        sliced = ChUi(resources.library, dict(ui.spec, ui=dict(ui.ui, row={'picture': 1, 'slice': [9, 20, 9, 20]})))
        sliced._pictures[1] = art
        self.assertEqual(sliced.row_edges(50, .6), (6, 12))

    def test_choice_hints_read_on_the_dark_rows(self):
        # Owner, g54, 2026-11-22: CoD's pastel hints washed out to one grey-green on the skin. Each kind takes its own
        # stronger tint and a tab of its colour; off, the rows are the skin's own.
        from exp_runtime.desktop_choice import SKIN_HINT_COLORS
        details = dict(title='Pick', text='Which?', options=['Good', 'Bad', 'Both'], timeout_ms=0)
        page = self.page()
        renderer = self.renderer(page, details)
        renderer.hints = [SimpleNamespace(kind=kind) for kind in ('gain', 'loss', 'mixed')]
        renderer.hint_key = renderer.cached_key = 'k'
        renderer.draw_hd(None, self.session(details), page, 0, None, None, True)
        k, gap = renderer.scale, max(1, round(renderer.SKIN_ROW_GAP * renderer.scale))
        edges = [tuple(renderer.canvas.get_at((23 * k + gap, (150 + 44 * i + 8) * k)))[:3] for i in range(3)]
        self.assertEqual(edges, [SKIN_HINT_COLORS[kind] for kind in ('gain', 'loss', 'mixed')])
        spots = [((23 + 30) * k, (150 + 44 * i + 12) * k) for i in range(3)]
        hinted = [tuple(renderer.canvas.get_at(spot))[:3] for spot in spots]
        renderer.draw_hd(None, self.session(details), page, 0, None, None, False)
        plain = [tuple(renderer.canvas.get_at(spot))[:3] for spot in spots]
        self.assertNotIn(tuple(renderer.canvas.get_at((23 * k + gap, (150 + 22) * k)))[:3], SKIN_HINT_COLORS.values())
        (gr, gg, _), (lr, lg, _) = ([a - b for a, b in zip(hinted[i], plain[i])] for i in (0, 1))
        self.assertGreater(gg, gr)                                              # (a gain's tint leans green)
        self.assertGreater(lr, lg)                                              # (a loss's red)

    def test_a_timed_choice_runs_the_combo_bar_and_the_quiz_scores_on_the_capsule(self):
        details = dict(title='Quick!', text='Now.', options=['A', 'B', 'C'], timeout_ms=10000)
        page = self.page(timed=True)
        renderer = self.renderer(page, details)
        renderer.draw_hd(None, self.session(details, remaining=5000), page, 0, None, None, False)
        bar, _ = renderer.skin_footer(renderer.ch_ui(page), page, False)
        self.assertGreater(renderer.overlay.get_at(bar.center).a, 200)         # (the bar, outside the menu's fades)
        game = SimpleNamespace(options=['A', 'B', 'C'], duration_ms=20000, remaining_ms=4000, selected=-1, fly_off_ms=0,
                               fly_off_row=-1, shown_ms=5000, score=7, effect_ms=500, last_delta=1, HD_EFFECT_MS=1000,
                               HD_FLY_OFF_MS=500)
        page = self.page(scored=True)
        renderer = self.renderer(page, dict(details, timeout_ms=20000))
        renderer.draw_hd(None, self.session(details, game=game), page, 0, None, None, False)
        bar, capsule = renderer.skin_footer(renderer.ch_ui(page), page, True)
        self.assertLess(bar.right, capsule.left)                                # (the bar shortened for the capsule)
        self.assertGreater(renderer.canvas.get_at(capsule.center).a, 200)


class ChScreenTests(unittest.TestCase):
    """The pause menu, text entry and the portrait picker in the skin: their places and taps CoD's."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def test_the_tab_moves_beside_a_portrait_and_stays_centred_without_one(self):
        from exp_runtime.desktop_ch_ui import ChUi
        ui = ChUi.of(a_chc()[0])
        middle, before = ui.tab_bounds(560, .6)
        _, after = ui.tab_bounds(560, .6, tab_centre=560 - (60 * .6 + before + (270 - 180) * .6 + middle / 2))
        self.assertGreater(before, 0)
        _, right = ui.tab_bounds(560, .6, tab_centre=420)
        self.assertGreater(right, before)                              # (moved right, away from a left portrait)
        self.assertIsNot(ui.panel((560, 400), .6), ui.panel((560, 400), .6, tab_centre=420))

    def test_a_title_too_long_for_the_tab_is_set_smaller_so_the_tab_stays_inside_the_frame(self):
        """Owner 2026-11-22: the legal page's long title ran the tab over the panel's right edge."""
        from exp_runtime.desktop_ch_ui import ChUi
        ui = ChUi.of(a_chc()[0])
        p = ui.ui['panel']
        (left, right), (t0, t1, t2, t3) = p['caps'], p['tab']
        width, s, title = 560, .6, 'Privacy Policy/ EULA/ Terms & Conditions'
        room = ui.title_room(width, s)
        middle, before = ui.tab_bounds(width, s, room)
        tab = (t1 - t0 + t3 - t2) * s + middle
        self.assertLessEqual(before + tab, width - (left + right) * s)  # (the widest title's tab clears both caps)
        self.assertGreater(ui.font(40).size(title)[0], room)            # (this title at 40 would not fit)
        drawn = []
        real = ui.font
        with mock.patch.object(ChUi, 'font', lambda self, px, face='ui': (drawn.append(px), real(px, face))[1]):
            ui.draw_panel(pygame.Surface((width, 400), pygame.SRCALPHA), pygame.Rect(0, 0, width, 400), s, title, 40)
        self.assertLess(drawn[-1], 40)
        self.assertLessEqual(real(drawn[-1]).size(title)[0], room)
        drawn.clear()
        with mock.patch.object(ChUi, 'font', lambda self, px, face='ui': (drawn.append(px), real(px, face))[1]):
            ui.draw_panel(pygame.Surface((width, 400), pygame.SRCALPHA), pygame.Rect(0, 0, width, 400), s, 'Help', 40)
        self.assertEqual(set(drawn), {40})                               # (a short title keeps its size)

    def test_the_pause_menu_takes_classics_dress_and_keeps_its_taps(self):
        from exp_runtime.desktop_cod_pause import CodPauseMenu
        from exp_runtime.desktop_pause_hd import PANEL_X, ROW
        strings = [f's{i}' for i in range(300)]
        with mock.patch.object(CodPauseMenu, 'strings', lambda self: strings):
            menu = CodPauseMenu(a_chc()[0], SimpleNamespace(game_id=lambda: 'cod'))
            layer, buttons = menu.layout({})
            self.assertIsNotNone(menu.ui)
            self.assertEqual(menu.LABEL_COLOR, menu.ui.TEXT)
            self.assertEqual([command for _, command in buttons][:2], [('resume',), ('pause_open', 'options')])
            self.assertEqual(buttons[1][0].height, ROW)
            menu.state.screen = 'options:display'
            layer, buttons = menu.layout({'autoplay': True, 'aspect_ratio': '3:4 (HD)'})
            back = next(rect for rect, command in buttons if command == ('pause_back',))
            self.assertEqual((back.x, back.w, back.h), (PANEL_X + 14, 156, 58))
            self.assertIn(('pause_open', 'choice:aspect_ratio'), [command for _, command in buttons])
            # A switch's OFF is the control's grey, not the skin's off-white page text (g54, 2026-11-22: it vanished).
            track = menu.switch_track(0.0)
            w, h = track.get_size()
            darkest = min(sum(track.get_at((x, y))[:3]) / 3 for x in range(w // 2, w) for y in range(h // 3, 2 * h // 3)
                          if track.get_at((x, y)).a == 255)
            self.assertLess(darkest, 170)                       # (128 now; the off-white label was ~228)
            # The switch off: CoD's own colours come back.
            menu.resources = SimpleNamespace(library=None, dialogue_skin=lambda: None)
            self.assertIsNone(menu.skin())
            self.assertNotIn('LABEL_COLOR', menu.__dict__)

    def test_a_larger_question_raises_the_name_panel(self):
        from exp_runtime.desktop_ch_ui import ChUi
        from exp_runtime.desktop_input import InputRenderer
        resources, _ = a_chc()
        renderer = InputRenderer.__new__(InputRenderer)
        renderer.scale, ui = 2, ChUi.of(resources)

        def asked(prompt, scale, title='Your Name'):
            return renderer.skin_prompt(ui, SimpleNamespace(
                pending=SimpleNamespace(details=dict(title=title, prompt=prompt)), text_scale=scale), 260)
        self.assertEqual(asked('Who?', 1), (28, ['Who?'], 0))
        px, lines, raised = asked('Who?', 1.4)
        self.assertEqual((round(px, 3), lines), (39.2, ['Who?']))
        self.assertEqual(raised, (ui.pitch(px) - ui.pitch(28)) / 2)
        px, lines, raised = asked('a question of many words ' * 12, 1.4)        # (no taller than its room, or the skin's own)
        self.assertLess(px, 39)
        self.assertGreaterEqual(px, 28)
        titled = ChUi(resources.library, dict(ui.spec, ui=dict(ui.ui, panel=dict(ui.ui['panel'], text_as_title=True))))
        ui = titled
        self.assertEqual(asked('Who?', 1.4, title='')[0], 28)                    # (asked in the title: the title's size)

    def test_text_entry_keeps_its_field_and_the_refused_name_takes_the_popup(self):
        from exp_runtime.desktop_input import ALERT_RECT, InputRenderer
        from exp_runtime.ui_assets import Rect
        resources, _ = a_chc()
        places = {23: (10, 40, 260, 20), 34: (10, 80, 260, 40), 44: (20, 85, 240, 30)}

        class Layouts:
            def __init__(self, bank):
                pass

            def rectangle(self, layout, node, origin):
                x, y, w, h = places[node]
                return (origin[0] + x, origin[1] + y, w, h)
        resources.dialogue_layout = lambda: SimpleNamespace(bank=SimpleNamespace(rectangle=lambda layout, node: Rect(0, 0, 260, 20)))
        renderer = InputRenderer.__new__(InputRenderer)
        renderer.resources, renderer.scale, renderer.answer = resources, 2, None
        renderer.canvas = pygame.Surface((640, 960), pygame.SRCALPHA)
        renderer.art = SimpleNamespace(game_id=lambda: 'cod', cod_hd_common=lambda: object(), image=lambda b: None,
                                       background_origin=lambda *a: (160, 180))
        renderer.answer_hint = lambda session, enabled, prefilled=False: None
        session = SimpleNamespace(pending=SimpleNamespace(details=dict(title='Your Name', prompt='Who are you?', default='',
                                                                       draft='Claire')),
                                  engine=SimpleNamespace(panel=SimpleNamespace(background_id=-1)))
        with mock.patch('exp_runtime.hd_layout.BankLayouts', Layouts), \
                mock.patch.object(InputRenderer, 'strings', lambda self: {258: 'Alert', 260: 'A-Z and 0-9 only.', 164: 'OK'}):
            buttons = renderer.draw(None, session)
            (field, command), = buttons
            self.assertEqual(command, ('input_focus',))
            ox = (320 - 280) / 2
            self.assertEqual((field.x, field.w, field.h), (round(ox + 10), 260, 40))
            self.assertGreater(renderer.canvas.get_at((field.centerx * 2, field.centery * 2)).a, 200)    # (the capsule)
            self.assertEqual(renderer.draw(None, session, error='refused'), [(pygame.Rect(ALERT_RECT), ('input_dismiss',))])

    def test_the_portrait_picker_takes_the_panel_and_the_pill_over_cods_check(self):
        from exp_runtime.desktop_picker import CodCharacterPickerRenderer
        resources, _ = a_chc()

        def solid(colour, size):
            image = pygame.Surface(size, pygame.SRCALPHA)
            image.fill(colour)
            return image
        boxes = []
        art = SimpleNamespace(game_id=lambda: 'cod', cod_hd_common=lambda: object(), image=lambda asset: None,
                              background_origin=lambda *_: (160, 180), DISC_UNITS=105,
                              box=lambda *a, **k: boxes.append(a),
                              frame_scaled=lambda pack, frame, k: solid((frame, 0, 0, 255), (64 * k, 64 * k)),
                              hd_portrait=lambda asset, flag, k: (solid((0, 0, 255, 255), (20 * k, 20 * k)), 0))
        renderer = CodCharacterPickerRenderer(resources, SimpleNamespace(), art)
        renderer.hint = 'Select portrait then confirm'
        portraits = [SimpleNamespace(pose=(160, 275, 1.), opacity=255), SimpleNamespace(pose=(52, 241, .6), opacity=92)]
        session = SimpleNamespace(
            pending=SimpleNamespace(details={'text': 'Choose your look!'}),
            engine=SimpleNamespace(character_picker=SimpleNamespace(characters=[1, 2], portraits=portraits),
                                   character_art_variants={1: [5], 2: [6]}, numbers={}, number_key=lambda c, v: (c, v),
                                   panel=SimpleNamespace(background_id=-1)))
        with mock.patch('exp_runtime.desktop_picker.panel_theme', return_value=0):
            buttons = renderer.draw(None, session)
        U = renderer.U
        self.assertEqual(boxes, [])                                      # (Classic's panel, not CoD's box)
        self.assertEqual(buttons, [(pygame.Rect(-32, 422, 92, 58), ('menu',))])
        self.assertNotEqual(renderer.canvas.get_at((210 * U, 352 * U))[:3], (41, 0, 0))   # (no frame 41: the pill)
        self.assertTrue(CodCharacterPickerRenderer.confirm_hit((240, 366)))          # (the pill over CoD's tap)
        self.assertGreater(renderer.canvas.get_at((240 * U, 366 * U)).a, 200)


class ChMenuTests(unittest.TestCase):
    """Claire Hart UI's Everywhere (owner, 2026-11-22): the main menu's screens find the skin through the library."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def library(self, choice='classic', ui=True):
        from exp_runtime.content import ContentLibrary
        resources, spec = a_chc(ui=ui)
        library = ContentLibrary.__new__(ContentLibrary)
        library.game_id, library.ch_dialogue = 'cod', choice
        library.addon_json = lambda addon, rid: spec if (addon, rid) == ('chc', 29100) else None
        library.addon_resource = resources.library.addon_resource
        return library

    def test_only_a_skin_by_name_gives_the_menus_the_skin(self):
        """Owner, 2026-11-24: a game's skin by name dresses the menus too; Auto and Off leave them CoD's. A saved
        Everywhere is Claire Hart Classic, Cases Auto."""
        from exp_runtime.desktop_ch_ui import ChUi
        from exp_runtime.desktop_pause_hd import CH_DIALOGUE_LABEL, CH_DIALOGUE_NAMES
        self.assertEqual((CH_DIALOGUE_LABEL, CH_DIALOGUE_NAMES['classic']), ('Story UI', 'Claire Hart Classic'))
        library = self.library()
        self.assertIs(library.menu_skin(), library.menu_skin())         # (the same dict: what is kept for it stays)
        self.assertEqual(library.menu_skin()['addon'], 'chc')
        self.assertIsNotNone(ChUi.of(library))                          # (the main menu's art: the library itself)
        self.assertIsNotNone(ChUi.of(SimpleNamespace(library=library)))     # (the main menu's pause card)
        for choice in ('auto', 'off', 'cases'):
            self.assertIsNone(self.library(choice).menu_skin())
        self.assertEqual(self.library('all').menu_skin()['addon'], 'chc')
        self.assertIsNone(self.library('shadows').menu_skin())          # (no ch2 in this library: CoD's menus)
        self.assertIsNone(ChUi.of(self.library(ui=False)))              # (chc revision 1: CoD's menus)

    def test_the_window_lays_out_its_pills_and_returns_their_taps(self):
        from exp_runtime.desktop_ch_ui import ChUi
        from exp_runtime.hd_ui import FRAME, S
        ui = ChUi.of(self.library())
        layer = pygame.Surface((FRAME[0] * S, FRAME[1] * S), pygame.SRCALPHA)
        rects, top, height, lines = ui.window(layer, S, FRAME[0], 'Update Available', 'A new version.', ('No', 'Yes'),
                                              dense=True)
        self.assertEqual(len(rects), 2)
        self.assertLess(rects[0].right, FRAME[0] / 2)
        self.assertGreater(rects[1].left, FRAME[0] / 2)
        self.assertTrue(top < rects[0].top < top + height)
        self.assertEqual(ui.window(layer, S, FRAME[0], 'Busy', 'Reading.', (), spinner=1.0)[0], [])

    def test_the_title_screens_buttons_become_pills_with_romic_labels(self):
        from exp_runtime.desktop_cod_main import CodMainMenu
        from exp_runtime.hd_ui import S
        menu = CodMainMenu.__new__(CodMainMenu)
        menu.library = self.library()
        (pill, place), = menu.piece((100, 30))
        self.assertEqual(place, (0, 0, 200, 60))
        self.assertEqual(pill.get_size(), (200 * S, 60 * S))
        self.assertGreater(menu.label('Now Airing', 0).get_width(), 0)
        menu.library = self.library('cases')
        with mock.patch('exp_runtime.desktop_main_hd.HdMainMenu.piece', return_value='CoD') as plain:
            self.assertEqual(menu.piece((100, 30)), 'CoD')
        plain.assert_called_once()

    def test_the_grid_keeps_its_tiles_but_its_buttons_and_cards_take_the_skin(self):
        # Owner, 2026-11-22: the grid's back and Restore buttons and its New Game / Continue card were CoD's.
        from exp_runtime.desktop_cod_episodes import CodEpisodePicker
        grid = CodEpisodePicker.__new__(CodEpisodePicker)
        grid.library = self.library()
        ui = grid.skin()
        self.assertIsNotNone(ui)
        with mock.patch.object(type(ui), 'pill', wraps=ui.pill) as pill:
            grid.draw_button(pygame.Surface((400, 200), pygame.SRCALPHA), 10, 10, orange=True, label='Restore')
        pill.assert_called_once()
        with mock.patch('exp_runtime.desktop_episode_picker.HdEpisodePicker.font', return_value='CoD') as plain:
            self.assertEqual(grid.font(28), 'CoD')                          # the grid's own text: CoD's
            seen = []
            with mock.patch('exp_runtime.desktop_episode_picker.HdEpisodePicker.draw_overlay_card',
                            lambda self, layer, strings: seen.append((self.font(28), self.TEXT_COLOR))):
                grid.draw_overlay_card(None, {})
        self.assertIsNot(seen[0][0], 'CoD')                                  # the card's: the skin's Romic
        self.assertEqual(seen[0][1], ui.TEXT)
        self.assertNotIn('TEXT_COLOR', grid.__dict__)                       # (given back after the card)
        grid.library = self.library('cases')
        self.assertIsNone(grid.skin())

    def test_the_episode_list_takes_the_skins_colours_and_romics_pitch_and_gives_them_back(self):
        from exp_runtime.desktop_cod_episodes import CodEpisodeList
        listing = CodEpisodeList.__new__(CodEpisodeList)
        listing.library, listing.card = self.library(), None
        ui = listing.skin()
        self.assertIsNotNone(ui)
        self.assertEqual(listing.TEXT_ROW_COLOR, ui.TEXT)
        self.assertEqual(listing.ICON_RING_COLOR, ui.GOLD)
        self.assertGreaterEqual(listing.line_height(28), listing.font(28).get_linesize() / 2 - 1)
        # A row's tag is Options' badge (g54, 2026-11-22): gold, at its size, not Claire Hart's dark green.
        from exp_runtime.desktop_pause_hd import BADGE_HEIGHT
        from exp_runtime.hd_scale import S
        layer = pygame.Surface((200 * S, 60 * S), pygame.SRCALPHA)
        listing.draw_standard_mark(layer, 10, 20, 'CH', (14, 80, 40))
        top = next(y for y in range(layer.get_height()) if any(layer.get_at((x, y)).a for x in range(layer.get_width())))
        bottom = max(y for y in range(layer.get_height()) if any(layer.get_at((x, y)).a for x in range(layer.get_width())))
        self.assertEqual(bottom - top + 1, BADGE_HEIGHT * S)
        border = next(layer.get_at((x, (top + bottom) // 2)) for x in range(layer.get_width())
                      if layer.get_at((x, (top + bottom) // 2)).a > 150)
        self.assertEqual(tuple(border)[:3], ui.GOLD)
        self.assertGreater(listing.mark_width('CH'), 32)
        listing.library = self.library('off')
        self.assertIsNone(listing.skin())
        self.assertNotIn('TEXT_ROW_COLOR', listing.__dict__)
        self.assertEqual(listing.TEXT_ROW_COLOR, (0, 0, 0))             # (CoD's black again)

    def test_the_list_keeps_light_text_when_the_skins_rows_are_pale(self):
        """g54, 2026-11-27: User Test's `row_text` is dark, for its pale tags; the list's rows are dark whatever the skin, so
        its text is the panel's `text` and `lit` (dark on dark, the titles were unreadable)."""
        from exp_runtime.desktop_cod_episodes import CodEpisodeList
        library = self.library()
        spec = library.addon_json('chc', 29100)
        spec['ui'] = dict(spec['ui'], colours=dict(spec['ui'].get('colours', {}), row_text=[40, 48, 30],
                                                    row_lit_text=[22, 44, 8]))
        listing = CodEpisodeList.__new__(CodEpisodeList)
        listing.library, listing.card = library, None
        ui = listing.skin()
        self.assertEqual(ui.ROW_TEXT, (40, 48, 30))
        self.assertEqual(listing.TEXT_ROW_COLOR, ui.TEXT)
        self.assertEqual(listing.FOCUS_TEXT_COLOR, ui.LIT)

    def test_an_untitled_panel_drops_its_tab_only_when_the_skin_says(self):
        """g54, 2026-11-27: User Test's empty gold plate over a choice with no title. `untitled_tab: false` stretches the
        header's plain run across instead; without it the empty tab shows, as Classic's."""
        from exp_runtime.desktop_ch_ui import ChUi
        resources, spec = a_chc()
        ui = ChUi.of(resources)
        p = spec['ui']['panel']
        size, s = (600, 400), 1.0
        t0, t1, t2, t3 = p['tab']
        art = pygame.Surface(p['size'], pygame.SRCALPHA)
        art.fill((20, 60, 120, 255))
        art.fill((230, 40, 40, 255), (t0, 0, t3 - t0, p['rows'][0]))     # (the tab red, the header round it blue)
        ui._pictures[p['picture']] = art
        middle, before = ui.tab_bounds(size[0], s, 0)
        tab_x = round(p['caps'][0] * s + before + (t1 - t0) * s + middle / 2)
        y = round(self._header_row(p) * s)
        with_tab = ui.panel(size, s, 0).get_at((tab_x, y))
        p['untitled_tab'] = False
        plain = ui.panel(size, s, 0)
        self.assertNotEqual(plain.get_at((tab_x, y)), with_tab)
        self.assertEqual(plain.get_at((tab_x, y)), plain.get_at((round(p['caps'][0] * s) + 2, y)))
        titled = ui.panel(size, s, 80)
        self.assertEqual(titled.get_at((tab_x, y)), with_tab)                # (a title keeps its tab)

    @staticmethod
    def _header_row(p):
        return (p.get('title', (6, 74))[0] + p.get('title', (6, 74))[1]) / 2


if __name__ == '__main__':
    unittest.main()
