"""HD pause menu layout, navigation and hit rectangles (no bundled art)."""
import importlib.util
import os
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class HdPauseTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        pygame.init()
        pygame.font.init()
        pygame.display.set_mode((16, 16))
        self.addCleanup(pygame.quit)
        from exp_runtime import desktop_pause_hd as module
        self.module = module
        self.menu = module.HdPauseMenu.__new__(module.HdPauseMenu)
        self.menu.state = module.PauseState()
        strings = [''] * 273
        for index, text in {8: 'Pause', 9: 'Main Menu', 10: 'Options', 11: 'Vibration', 12: 'Game Music', 13: 'Music Volume',
                            14: 'Sound FX', 15: 'Sound FX Volume', 16: 'About', 20: 'Resume', 83: 'Episodes On Demand',
                            119: 'Now Airing', 120: 'Help & About', 133: 'Introduction', 134: 'Controls',
                            135: 'Network', 136: 'Welcome. ' * 40, 137: 'Controls text.\n' * 80,
                            0: 'Version: ~276~'}.items():
            strings[index] = text
        art = pygame.Surface((10, 10), pygame.SRCALPHA)
        self.patches = [patch.object(module.HdPauseMenu, 'strings', lambda _self: strings),
                        patch.object(module.HdPauseMenu, 'art', lambda _self, *_: pygame.transform.scale(
                            art, (10 * module.S, 10 * module.S)))]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        self.settings = dict(music=True, sound=False, music_volume=.5, sound_volume=.25, choice_hints=False,
                             skip_minigames=False, **module.promo_settings(()))

    def commands(self, **kw):
        _, buttons = self.menu.layout(self.settings, **kw)
        return buttons

    def test_a_greyed_row_keeps_its_press_and_a_choice_page_its_note(self):
        # Audit SYNC-9 and UI-5: a newer version's backup says why it can't be restored; Text Size says where a game's own
        # look keeps its size.
        self.menu.show_rows('data:restore', 'Restore Progress', [('restore:0', 'Today'), (
            'restore_newer', 'Tomorrow', 'off', 'Made by a newer version of the app')], 'data:progress')
        self.menu.slide = None
        layer, buttons = self.menu.layout(self.settings)
        self.assertEqual([command for _, command in buttons],
                         [('pause_action', 'restore:0'), ('pause_action', 'restore_newer'), ('pause_back',)])
        self.settings['controller_confirm'] = 'A'
        self.menu.state = type(self.menu.state)()
        self.menu.state.screen = 'choice:controller_confirm'
        plain = self.commands()
        self.settings['controller_confirm_note'] = 'Two lines about the button. ' * 3
        noted = self.commands()
        self.assertEqual([command for _, command in noted], [command for _, command in plain])
        self.assertGreater(noted[0][0].y, plain[0][0].y)            # (the note is over the rows)

    def test_an_add_on_games_rows_are_on_its_add_ons_and_title_music_on_look(self):
        # Owner, 2026-11-28 (C2_DECISIONS.md second pass 5): Per-Game Settings is retired. SHS and CoD have no Add-Ons; an
        # add-on game's Options hold its own rows there (`addon_game`), and Title Screen Music is on Extras. A choice page
        # goes back to the page it was opened from.
        self.settings.update(arena_minigames=True, java_look=False, hires_portraits=True, title_music='Default',
                             title_music_names={'default': 'Default', 'brew': "'07 / '08"})
        state = self.menu.state
        state.screen = 'options:addons'
        self.assertEqual([c for _, c in self.commands()], [('pause_back',)])
        self.settings['addon_game'] = True
        self.assertEqual([c for _, c in self.commands()], [('pause_toggle', 'arena_minigames'), ('pause_toggle', 'java_look'),
                                                          ('pause_toggle', 'hires_portraits'), ('pause_back',)])
        self.menu.main_menu = True
        state.screen = 'options:look'
        self.assertIn(('pause_open', 'choice:title_music'), [c for _, c in self.commands()])
        self.menu.open('choice:title_music')
        self.menu.slide = None
        self.assertEqual([c for _, c in self.commands()], [('pause_cycle', 'title_music', key) for key in ('default', 'brew')]
                         + [('pause_back',)])
        self.assertFalse(self.menu.back())
        self.assertEqual(state.screen, 'options:look')

    def test_pause_rows_are_88_high_and_the_card_is_centered(self):
        buttons = self.commands()
        self.assertEqual([c for _, c in buttons], [('resume',), ('pause_open', 'options'),
                                                    ('pause_open', 'help'), ('main_menu',)])
        self.assertEqual([r.height for r, _ in buttons], [88] * 4)
        self.assertEqual(buttons[0][0].y, 349)
        # 112 header + 4 rows + 86 footer, centered on y 512.
        self.assertEqual(buttons[-1][0].bottom + 86, 512 + (112 + 4 * 88 + 86) // 2)

    def test_a_toggled_switch_slides_its_knob_and_keeps_the_card_animating(self):
        menu, SWITCH_MS = self.menu, self.module.SWITCH_MS
        menu.state.screen = 'options:aids'
        self.commands()
        self.assertEqual(menu.switches['choice_hints'], (0., 0., SWITCH_MS))     # first shown at rest
        self.assertFalse(menu.animating())
        self.settings['choice_hints'] = True
        self.commands()
        self.assertTrue(menu.animating())
        menu.advance(SWITCH_MS / 2)
        self.assertAlmostEqual(menu.switch_position('choice_hints', True), .5, places=5)
        self.settings['choice_hints'] = False                              # back again from halfway
        self.commands()
        menu.advance(SWITCH_MS / 2)
        self.assertGreater(menu.switch_position('choice_hints', False), 0.)
        menu.advance(SWITCH_MS)
        self.assertEqual(menu.switch_position('choice_hints', False), 0.)
        self.assertFalse(menu.animating())
        menu.open('options:sound')                                         # a new page's switches start at rest
        self.assertIsNone(menu.switches)

    def test_a_hosts_own_controls_are_placed_not_drawn_and_slide_with_their_page(self):
        """Where the host shows UIKit's controls (iOS, graphics.native_controls), a page records each switch's and
        volume slider's place instead of drawing it (no knob animation of its own; the speaker icons stay art), keeps
        its row's tap, and the controls slide with their page; place_controls hands them over zoomed about the card's
        centre."""
        from exp_runtime import graphics
        menu, module = self.menu, self.module
        with patch.object(graphics, 'native_controls', []):
            menu.state.screen = 'options:aids'
            self.settings['choice_hints'] = True
            buttons = self.commands()
            self.assertIn(('pause_toggle', 'choice_hints'), [c for _, c in buttons])
            self.assertIsNone(menu.switches)                               # nothing drawn, nothing animating
            right = module.PANEL_X + module.PANEL_W - module.CONTROL_RIGHT
            placed = {c['key']: (c['kind'], c['right'], c['on']) for c in menu.placed_controls()}
            self.assertEqual(placed['choice_hints'], ('switch', right, True))
            self.assertEqual(placed['skip_minigames'], ('switch', right, False))
            module.place_controls(menu, (100, 200), .5, alpha=.25)
            first = graphics.native_controls[0]
            self.assertEqual((first['right'], first['scale'], first['alpha'], first['space']),
                             (100 + (right - 384) * .5, .5, .25, 'window'))
            menu.back()                                                    # Extras slides out to the right
            self.commands()
            menu.advance(module.SLIDE_MS / 2)
            self.commands()
            moved = {c['key']: c['right'] for c in menu.placed_controls()}
            self.assertAlmostEqual(moved['choice_hints'], right + module.FRAME[0] / 2, places=3)
            menu.advance(module.SLIDE_MS)
            self.commands()
            self.assertEqual(menu.placed_controls(), [])                   # the categories page has none
            menu.state.screen = 'options:sound'
            self.commands()
            sliders = [c for c in menu.placed_controls() if c['kind'] == 'slider']
            self.assertEqual([(c['key'], c['left'], c['right'], c['value']) for c in sliders],
                             [('music', 143, 603, .5), ('sound', 143, 603, .25)])
            graphics.native_controls.clear()
            module.place_controls(menu, (384, 512), 2.0)
            placed = [c for c in graphics.native_controls if c['kind'] == 'slider'][0]
            self.assertEqual((placed['left'], placed['right']), (384 + (143 - 384) * 2, 384 + (603 - 384) * 2))
        self.commands()                                                    # drawn again without a host

    def test_host_rows_follow_the_real_ones(self):
        buttons = self.commands(host_rows=[('Save', ('save',))])
        self.assertEqual([c for _, c in buttons][-2:], [("main_menu",), ("save",)])

    def test_options_lists_categories_then_each_categorys_switches(self):
        state = self.menu.state
        state.screen = 'options'
        self.assertEqual([c for _, c in self.commands()],
                         [('pause_open', 'options:reading'), ('pause_open', 'options:sound'),
                          ('pause_open', 'options:aids'), ('pause_back',)])        # (ROADMAP 3.70's short pages)
        state.screen = 'options:sound'
        commands = [c for _, c in self.commands()]
        self.assertEqual([c[:2] for c in commands], [('pause_toggle', 'music'), ('pause_slider', 'music'),
                                                     ('pause_toggle', 'sound'), ('pause_slider', 'sound'),
                                                     ('pause_back',)])
        track = self.commands()[1][0]
        self.assertEqual((track.left + 10, track.width - 20), (143, 460))
        state.screen = 'options:reading'
        rows = self.commands()
        self.assertEqual([c[:2] for _, c in rows], [('pause_open', 'choice:skip_promos'), ('pause_back',)])
        # Offered settings add their rows: the side panels in a story, the Backdrop choice where there's one to make (in
        # SHS HD Backdrop's place: one choice each game keeps, third pass 3); both on Display.
        self.settings.update(side_panels=False, backdrop='SHS HD')
        state.screen = 'options:display'
        self.assertEqual([c[1] for _, c in self.commands() if c[0] in ('pause_toggle', 'pause_open')],
                         ['side_panels', 'choice:backdrop'])
        state.screen = 'options:reading'
        del self.settings['backdrop']
        # Hi-Res Portraits, offered with New Rules translations (no game tag before it since the third pass, 2b).
        from unittest.mock import patch
        from exp_runtime import desktop_pause_hd
        self.assertFalse(hasattr(desktop_pause_hd, 'switch_badge'))
        self.settings.update(hires_portraits=True, addon_game=True)        # (a New Rules story: an add-on game's)
        self.assertNotIn('hires_portraits', [c[1] for _, c in self.commands() if c[0] == 'pause_toggle'])
        screen, state.screen = state.screen, 'options'
        self.assertIn(('pause_open', 'options:addons'), [c for _, c in self.commands()])    # now it has a row
        state.screen = 'options:addons'
        with patch.object(type(self.menu), 'badge', autospec=True, return_value=30) as badge:
            self.assertIn('hires_portraits', [c[1] for _, c in self.commands() if c[0] == 'pause_toggle'])
        self.assertEqual(badge.call_args_list, [])                          # (no tag before it)
        state.screen = screen
        del self.settings['hires_portraits'], self.settings['addon_game']
        # Reading: this player's Autoplay Dialogue first, then Skip Promos (ROADMAP 3.70).
        self.settings.update(autoplay=False, disable_choice_timer=True)
        rows = self.menu.option_rows('reading', self.settings, self.menu.strings())
        self.assertEqual([(key, label) for _, label, key in rows][:2],
                         [('autoplay', 'Autoplay Dialogue'), ('skip_promos', 'Skip Promos')])
        # Play Aids: in the owner's order (2026-10-21).
        state.screen = 'options:aids'
        rows = self.commands()
        self.assertEqual([c[:2] for _, c in rows], [('pause_toggle', key) for key in
                                                    ('disable_choice_timer', 'choice_hints', 'skip_minigames')]
                         + [('pause_back',)])
        self.assertGreaterEqual(rows[1][0].top, rows[0][0].bottom)
        state.screen = 'options:display'
        layer, buttons = self.menu.layout(self.settings)
        self.assertLessEqual(max(rect.bottom for rect, _ in buttons), 1024)        # all its rows fit the frame
        for key in ('autoplay', 'disable_choice_timer'):
            del self.settings[key]
        # Back: the category list, then the pause panel.
        self.assertFalse(self.menu.back())
        self.assertEqual(state.screen, 'options')
        self.assertFalse(self.menu.back())
        self.assertEqual(state.screen, 'pause')

    def test_the_simulated_vibration_switch_ends_the_sound_page_when_offered(self):
        self.menu.state.screen = 'options:sound'
        self.settings['vibration'] = False
        rows = self.menu.option_rows('sound', self.settings, self.menu.strings())
        self.assertEqual([key for _, _, key in rows], ['music', 'music', 'sound', 'sound', 'vibration'])
        self.assertEqual(rows[-1][1], 'Simulated Vibration Sound')
        self.assertEqual([c[:2] for _, c in self.commands()][-2], ('pause_toggle', 'vibration'))

    def test_preferred_language_button_and_data_management_on_the_main_menu_only(self):
        state = self.menu.state
        state.screen = 'options'
        self.assertNotIn(('pause_open', 'options:data'), [c for _, c in self.commands()])   # in a story: none
        self.settings.update(preferred_language='English', add_episodes=True, open_library=True)
        self.assertIn(('pause_open', 'options:data'), [c for _, c in self.commands()])
        state.screen = 'options:general'
        rows = self.commands()
        self.assertEqual(rows[-2][1], ('pause_open', 'choice:preferred_language'))         # last row: opens its page
        from exp_runtime.desktop_pause_hd import PANEL_W, PANEL_X
        self.assertEqual((rows[-2][0].x, rows[-2][0].width), (PANEL_X, PANEL_W))       # the whole row
        state.screen = 'options:data'                   # Add Content first, then its pages, those with an offered row
        self.assertEqual([c for _, c in self.commands()], [('pause_action', 'add_episodes'),
                                                           ('pause_open', 'data:library'), ('pause_back',)])
        state.screen = 'data:library'
        self.assertEqual([c for _, c in self.commands()], [('pause_action', 'open_library'), ('pause_back',)])
        self.assertFalse(self.menu.back())
        self.assertEqual(state.screen, 'options:data')                      # back to Data Management

    def test_a_folder_row_shows_its_folder_under_its_name_and_the_whole_row_chooses_another(self):
        # Exports Folder and Backups Folder, as General's choices show theirs (owner, 2026-11-19; it was a value button).
        from exp_runtime.desktop_pause_hd import PANEL_W, PANEL_X
        self.settings.update(mark_read=True, export_folder='Surviving High School')
        self.assertEqual(self.menu.option_rows('data:episodes', self.settings, self.menu.strings()),
                         [('action', 'Mark as Finished', 'mark_read'), ('folder', 'Exports Folder', 'export_folder')])
        self.menu.state.screen = 'data:episodes'
        rect, command = self.commands()[1]
        self.assertEqual(command, ('pause_cycle', 'export_folder'))
        self.assertEqual((rect.x, rect.width), (PANEL_X, PANEL_W))

    def test_an_add_on_games_library_page_offers_delete_game_by_its_title(self):
        # Owner, 2026-12-09 (ROADMAP 3.69): Delete Library is the chooser's; an add-on game has Delete <Game>.
        self.settings.update(library_info=True, delete_game=True, delete_game_label='Delete New Rules')
        self.assertEqual(self.menu.option_rows('data:library', self.settings, self.menu.strings()),
                         [('action', 'Library Info', 'library_info'), ('action', 'Delete New Rules', 'delete_game')])

    def test_aspect_ratio_is_displays_first_choice_and_opens_a_page_of_the_shapes(self):
        from exp_runtime.desktop_pause_hd import ASPECT_LABEL, ASPECT_NAMES
        self.settings.update(aspect_ratio=ASPECT_NAMES['fit'], preferred_language='English')
        rows = self.menu.option_rows('display', self.settings, self.menu.strings())
        # (Skip Promos sits where the two intro switches it replaced were, among the switches; on Reading since 3.70)
        choices = [(label, key) for kind, label, key in rows if kind == 'choice' and key != 'skip_promos']
        self.assertEqual(choices[0], (ASPECT_LABEL, 'aspect_ratio'))
        picks = self.menu.option_rows('choice:aspect_ratio', self.settings, self.menu.strings())
        self.assertEqual([(label, key) for _, label, key in picks],
                         [(name, ('aspect_ratio', value)) for value, name in ASPECT_NAMES.items()])

    def test_start_in_opens_a_page_of_its_choices_and_unlock_warping_is_a_play_aids_action(self):
        """General's Start In and Preferred Language open a menu page of their values (owner, 2026-11-09), the current one
        ticked, each row picking its value; back from it is the option's page. Play Aids' Unlock Warping is an action row,
        offered only while the host says the lock is on."""
        from exp_runtime.desktop_pause_hd import START_IN_NAMES
        state = self.menu.state
        state.screen = 'options:general'
        self.settings.update(preferred_language='English', start_in=START_IN_NAMES['games'])
        rows = self.commands()
        self.assertEqual([c for _, c in rows][-3:], [('pause_open', 'choice:preferred_language'),
                                                     ('pause_open', 'choice:start_in'), ('pause_back',)])
        self.menu.open('choice:start_in')
        self.menu.slide = None
        self.assertEqual([c for _, c in self.commands()], [('pause_cycle', 'start_in', value) for value in START_IN_NAMES]
                         + [('pause_back',)])
        self.assertFalse(self.menu.back())
        self.menu.slide = None
        self.assertEqual(state.screen, 'options:general')
        self.settings['preferred_language_names'] = {'en': 'English', 'fr': 'French'}       # the host's own names
        state.screen = 'choice:preferred_language'
        self.assertEqual([label for _, label, _ in self.menu.option_rows('choice:preferred_language', self.settings,
                                                                         self.menu.strings())], ['English', 'French'])
        state.screen = 'options:sound'
        self.assertNotIn(('pause_toggle', 'skip_sound_prompt'), [c for _, c in self.commands()])   # in a story
        self.settings['skip_sound_prompt'] = False
        self.assertEqual([c for _, c in self.commands()][-2], ('pause_toggle', 'skip_sound_prompt'))
        state.screen = 'options:aids'
        self.assertNotIn(('pause_action', 'unlock_warp'), [c for _, c in self.commands()])
        self.settings['unlock_warp'] = True
        self.assertEqual([c for _, c in self.commands()][-2], ('pause_action', 'unlock_warp'))

    def test_back_steps_out_one_screen_at_a_time(self):
        state = self.menu.state
        state.screen = 'controls'
        self.assertFalse(self.menu.back())
        self.assertEqual(state.screen, 'help')
        self.assertFalse(self.menu.back())
        self.assertEqual(state.screen, 'pause')
        self.assertTrue(self.menu.back())

    def test_a_page_pushes_in_from_the_right_and_back_slides_it_out_again(self):
        import pygame
        from exp_runtime.desktop_pause import ease_in_out
        menu, module = self.menu, self.module
        width = module.FRAME[0] * module.S
        layers = {}

        def screen_layout(settings, host_rows=(), *, message=''):
            layer = pygame.Surface((width, 8), pygame.SRCALPHA)
            layer.fill({'pause': (255, 0, 0, 255), 'options': (0, 0, 255, 255)}[menu.state.screen], (0, 0, 4, 8))
            layers[menu.state.screen] = layer
            return layer, [('rect', ('row',))]
        menu.screen_layout = screen_layout
        self.assertEqual(self.commands(), [('rect', ('row',))])       # at rest: no slide
        menu.open('options')
        menu.advance(module.SLIDE_MS / 2)
        layer, buttons = menu.layout(self.settings)
        self.assertEqual(buttons, [])                                 # no input until it settles
        shift = round(ease_in_out(.5) * width)
        self.assertEqual(layer.get_at((width - shift, 0))[:3], (0, 0, 255))   # the new card enters from the right
        self.assertEqual(layer.get_at((0, 0)).a, 0)                   # the old one has left by the left edge
        menu.advance(module.SLIDE_MS / 2)
        layer, buttons = menu.layout(self.settings)
        self.assertIs(layer, layers['options'])
        self.assertEqual(buttons, [('rect', ('row',))])
        self.assertFalse(menu.back())                                 # back: the reverse
        menu.advance(module.SLIDE_MS / 4)
        layer, _ = menu.layout(self.settings)
        shift = round(ease_in_out(.25) * width)
        self.assertEqual(layer.get_at((shift, 0))[:3], (0, 0, 255))   # the page leaves to the right
        self.assertEqual(layer.get_at((shift - width, 0) if shift > width else (0, 0)).a, 0)
        menu.reset()
        self.assertIsNone(menu.slide)

    def test_text_pages_scroll_within_their_limits_and_show_the_version(self):
        state = self.menu.state
        state.screen, state.scroll = 'controls', 10_000.
        self.commands()
        self.assertGreater(state.max_scroll, 0)
        self.assertEqual(state.scroll, state.max_scroll)
        with patch.object(self.module, 'HELP_TEXT_OVERRIDES', {}):
            self.assertEqual(self.menu.text_lines('about')[1], f'Version: {self.module.VERSION}')
        # The owner's About: the upstream release last merged under the version, and the contributors (2026-10-21).
        about = self.menu.text_lines('about')[1]
        self.assertIn(f'Version: {self.module.VERSION}\nUpstream EXP Runtime: {self.module.UPSTREAM_VERSION}\n', about)
        self.assertIn('zazatree', about)
        # Owner, 2026-11-21: andymenard credited for the Android groundwork, and the notices line last, under the Discord link.
        self.assertIn('andymenard', about)
        self.assertTrue(about.endswith('listed in THIRD_PARTY_NOTICES.txt, which comes with the app.'))
        self.assertLess(about.index('Discord: https://discord.gg/'), about.index('THIRD_PARTY_NOTICES'))

    def test_a_text_page_keeps_clear_of_a_phones_status_and_navigation_bars(self):
        # Owner, g54, 2026-11-19: a tall frame's About and Help pages came close to both bars.
        state, menu = self.menu.state, self.menu
        state.screen = 'controls'

        def page(**pads):
            for key, value in pads.items():
                setattr(menu, key, value)
            buttons = dict((command, rect) for rect, command in self.commands())
            return buttons[('pause_scroll',)], buttons[('pause_back',)]
        menu.frame_height = 1707
        area, back = page()
        self.assertEqual(area.top, self.module.TALL[0] + self.module.HEADER)          # no bars: as before
        bars_area, bars_back = page(top_pad=45, bottom_pad=34)
        self.assertEqual(bars_area.top, 45 + menu.BAR_GAP + self.module.HEADER)
        self.assertEqual(bars_back.bottom - back.bottom, (1707 - 34 - menu.BAR_GAP) - (self.module.TALL[1] + 1707 - 1024))
        self.assertLessEqual(bars_back.bottom, 1707 - 34)
        small, _ = page(top_pad=10, bottom_pad=0)                                     # a bar above the page's top
        self.assertEqual(small.top, area.top)

    def tall_page(self, count=12, kind=None):
        """A host page of `count` rows (actions, or switches with `kind='switch'`), too many for a 1024 frame."""
        rows = [(f'a{i}', f'Row {i}') + ((kind,) if kind else ()) for i in range(count)]
        self.menu.show_rows('many', 'Many', rows, 'options')
        self.menu.slide = None
        return [('pause_toggle' if kind == 'switch' else 'pause_action', f'a{i}') for i in range(count)]

    def test_a_host_row_pages_text_makes_the_windows_header(self):
        # The legal page (owner, 2026-11-22): its header is the game's window's, a two-line title set smaller (44 points
        # from 55 down) and the message under it, 41 points in, 26.6 apart; the first card version lost the message,
        # the second set a big title and a band.
        module = self.module
        self.menu.show_rows('legal', 'Legal', [('a', 'Read A'), ('b', 'Read B')], 'help')
        self.menu.slide = None
        plain = dict((command, rect) for rect, command in self.commands())
        text = 'By purchasing and/or using this application, you agree to the terms of the End User License Agreement.'
        title = 'Privacy Policy/ EULA/ Terms & Conditions'
        header, lines, points, first, message, first_message = self.menu.window_header(title, text)
        self.assertEqual((len(lines), points, first), (2, 44, 55))
        self.assertGreater(len(message), 1)
        self.assertAlmostEqual(first_message, 55 + 43.5 + 78)
        self.assertAlmostEqual(header, first_message + 26.6 * (len(message) - 1) + 24.4)
        self.menu.show_rows('legal', title, [('a', 'Read A'), ('b', 'Read B')], 'help', text=text)
        self.menu.slide = None
        texted = dict((command, rect) for rect, command in self.commands())
        first_row = ('pause_action', 'a')
        # The card grows by the header's extra height, centred: the first row comes down by half of it.
        grown = header - module.HEADER
        self.assertAlmostEqual(texted[first_row].top - plain[first_row].top, grown / 2, delta=1)
        self.assertAlmostEqual(texted[('pause_back',)].bottom - plain[('pause_back',)].bottom, grown / 2, delta=1)
        self.assertEqual(self.menu.window_header('Legal', text)[1:4], (['Legal'], 56, 58))   # (one line: full size)

    def test_a_page_of_rows_too_tall_for_its_frame_scrolls(self):
        # Owner, 2026-11-22: General's ten rows at 3:4 ran the card past the frame, its back button cut off.
        module, state = self.module, self.menu.state
        rows = self.tall_page()
        buttons = self.commands()
        hits = dict((command, rect) for rect, command in buttons)
        area, back = hits[('pause_scroll',)], hits[('pause_back',)]
        self.assertEqual(buttons[0][1], ('pause_scroll',))                  # under the rows: they take a tap first
        self.assertEqual(area.top, module.TALL[0] + module.HEADER)
        self.assertLessEqual(back.bottom, module.TALL[1])
        self.assertEqual(state.max_scroll, 12 * module.ROW - area.height)
        self.assertTrue(area.contains(hits[rows[0]]))
        self.assertEqual(hits[rows[-1]].height, 0)                         # scrolled out: no pointer reaches it
        state.scroll = 10_000.
        hits = dict((command, rect) for rect, command in self.commands())
        self.assertEqual(state.scroll, state.max_scroll)
        self.assertEqual(hits[rows[-1]].bottom, area.bottom)
        self.assertEqual(hits[rows[0]].height, 0)
        self.menu.frame_height = 1707                                       # a phone's frame holds them all
        hits = dict((command, rect) for rect, command in self.commands())
        self.assertNotIn(('pause_scroll',), hits)
        self.assertEqual((state.scroll, state.max_scroll), (0., 0.))
        self.assertTrue(all(hits[row].height == module.ROW for row in rows))

    def test_the_arrow_keys_move_along_a_scrolling_pages_rows_and_bring_them_into_view(self):
        import pygame
        state, menu = self.menu.state, self.menu
        rows = self.tall_page()
        self.commands()
        state.focus = rows[-2]
        menu.key(pygame.K_DOWN)
        self.assertEqual(state.focus, rows[-1])                             # a row, not the page, moves
        hits = dict((command, rect) for rect, command in self.commands())
        self.assertEqual(state.scroll, state.max_scroll)
        self.assertEqual(hits[rows[-1]].height, self.module.ROW)
        menu.key(pygame.K_UP)
        self.assertEqual((state.focus, state.scroll), (rows[-2], state.max_scroll))
        menu.key(pygame.K_PAGEUP)                                           # Page Up / Down still scroll it
        self.assertEqual(state.scroll, max(0., state.max_scroll - 400))

    def test_a_scrolling_page_places_the_hosts_controls_on_whole_rows_only(self):
        from exp_runtime import graphics
        self.settings.update({f'a{i}': True for i in range(12)})
        self.tall_page(kind='switch')
        self.menu.state.scroll = 44.                                        # the first row half out
        with patch.object(graphics, 'native_controls', []):
            hits = dict((command, rect) for rect, command in self.commands())
            placed = [control['key'] for control in self.menu.screen_controls]
        area = hits[('pause_scroll',)]
        self.assertNotIn('a0', placed)
        self.assertIn('a1', placed)
        self.assertTrue(all(area.top <= c['middle'] - 44 and c['middle'] + 44 <= area.bottom
                            for c in self.menu.screen_controls))

    def test_a_press_on_a_scrolling_page_scrolls_only_once_it_moves(self):
        state = self.menu.state
        state.max_scroll, state.scroll = 300., 100.
        drag = ('scroll', 100., 500., False, ('pause_action', 'a3'))
        drag = self.module.drag_scroll(state, drag, 500 - self.module.DRAG_SLOP + 1)
        self.assertEqual((drag[3], state.scroll), (False, 100.))           # a tap's wobble: still a tap
        drag = self.module.drag_scroll(state, drag, 440)
        self.assertEqual((drag[3], state.scroll, drag[4]), (True, 160., ('pause_action', 'a3')))
        self.module.drag_scroll(state, drag, -1000)
        self.assertEqual(state.scroll, 300.)

    def test_long_titles_take_two_lines(self):
        self.assertEqual(self.menu.title_lines('Pause'), ['Pause'])
        self.assertEqual(self.menu.title_lines('Episodes On Demand'), ['Episodes On', 'Demand'])

    def test_an_override_replaces_a_pages_text_a_page_with_none_still_reads_the_original(self):
        overrides = {'airing': ('Now Airing', 'Custom copy, version ~276~.')}
        with patch.object(self.module, 'HELP_TEXT_OVERRIDES', overrides):
            self.assertEqual(self.menu.text_lines('airing'),
                             ('Now Airing', f'Custom copy, version {self.module.VERSION}.'))
            self.assertEqual(self.menu.text_lines('demand'), ('Episodes On Demand', ''))

    def test_the_pause_options_and_help_lists_scroll_once_too_tall_for_the_frame(self):
        # Audit UI-4: from ten rows the card ran off the frame at 3:4, and from eleven its Back button with it.
        import pygame
        module, menu, state = self.module, self.menu, self.menu.state
        self.settings.update(dict.fromkeys(('skip_ahead_row', 'undo_row', 'save_row', 'load_row', 'history_row'), True))
        self.assertNotIn(('pause_scroll',), [c for _, c in self.commands()])                 # nine rows fit whole
        self.assertIsNone(menu.scroll_area)
        self.settings['journal_row'] = True
        with patch.object(module.HdPauseMenu, 'help_order', lambda _self: [f'help:{i}' for i in range(12)]), \
                patch.object(module.HdPauseMenu, 'help_label', lambda _self, page, _strings: page):
            for screen, last, count in (('pause', ('main_menu',), 10), ('help', ('pause_open', 'help:11'), 12)):
                state.screen, state.scroll, state.focus = screen, 0., None
                buttons = self.commands()
                hits = dict((command, rect) for rect, command in buttons)
                area = hits[('pause_scroll',)]
                self.assertEqual((buttons[0][1], area.top), (('pause_scroll',), module.TALL[0] + module.HEADER))
                self.assertLessEqual(area.bottom + module.FOOT, module.TALL[1])
                self.assertEqual(state.max_scroll, count * module.ROW - area.height)
                self.assertEqual(hits[last].height, 0)                      # scrolled out: no pointer reaches it
                if screen == 'help':
                    self.assertLessEqual(hits[('pause_back',)].bottom, module.TALL[1])
                state.focus = last
                hits = dict((command, rect) for rect, command in self.commands())
                self.assertEqual((state.scroll, hits[last].height), (state.max_scroll, module.ROW))
                menu.key(pygame.K_UP)
                self.assertNotIn(state.focus, (last, None))                 # a row, not the page, moves

    def test_the_menus_message_reads_on_the_card_clear_of_the_back_button(self):
        # Audit UI-8: white on the light card, "Progress saved" couldn't be read from eight rows, or on History.
        self.settings.update(dict.fromkeys(('skip_ahead_row', 'undo_row', 'save_row', 'load_row', 'history_row'), True))
        S = self.module.S
        for screen in ('pause', 'controls'):
            self.menu.state.screen = screen
            plain, _ = self.menu.layout(self.settings)
            told, buttons = self.menu.layout(self.settings, message='That choice is too far back to go to.')
            back = next((rect.top for rect, command in buttons if command == ('pause_back',)), 1000)
            changed = [(x, y) for y in range(0, told.get_height(), 2) for x in range(0, told.get_width(), 2)
                       if told.get_at((x, y)) != plain.get_at((x, y))]
            self.assertTrue(changed)
            self.assertLess(max(y for _, y in changed) / S, back)
            left, top = min(x for x, _ in changed), min(y for _, y in changed)
            self.assertLess(max(told.get_at((left + 20 * S, top + 6 * S))[:3]), 60)       # its own dark band
            self.assertTrue(any(min(told.get_at(place)[:3]) > 240 for place in changed))

    def test_the_arrow_keys_pass_a_link_that_wraps_onto_a_second_line(self):
        # Audit UI-3: the walk stayed at the first of a link's two pieces, and the links after it were out of reach.
        import pygame
        body = f'[{"A long answer that wraps " * 5}](rewind:1)\n\n[Second](rewind:2)\n\n[Third](rewind:3)'
        with patch.object(self.module, 'HELP_TEXT_OVERRIDES', {'controls': ('History', body)}):
            self.menu.state.screen = 'controls'
            self.assertGreater([c for _, c in self.commands()].count(('pause_link', 'rewind:1')), 1)
            reached = []
            for _ in range(4):
                self.menu.key(pygame.K_RIGHT)
                reached.append(self.menu.state.focus)
        self.assertEqual(reached, [('pause_back',)] + [('pause_link', f'rewind:{i}') for i in (1, 2, 3)])

    def test_a_url_in_override_text_becomes_a_tappable_pause_link(self):
        overrides = {'controls': ('Controls', 'Join us: https://discord.gg/example and have fun.')}
        with patch.object(self.module, 'HELP_TEXT_OVERRIDES', overrides):
            self.menu.state.screen = 'controls'
            buttons = self.commands()
        links = [(rect, command) for rect, command in buttons if command[0] == 'pause_link']
        self.assertEqual(len(links), 1)
        rect, command = links[0]
        self.assertEqual(command, ('pause_link', 'https://discord.gg/example'))
        self.assertGreater(rect.width, 0)
        self.assertGreater(rect.x, self.module.PANEL_X)

    def test_text_with_no_url_gets_no_pause_link(self):
        self.menu.state.screen = 'controls'          # the fixture's own 'Controls text.' body has no URL
        buttons = self.commands()
        self.assertFalse([c for _, c in buttons if c[0] == 'pause_link'])

    def test_arrow_keys_highlight_rows_and_the_back_button_and_enter_taps_them(self):
        import pygame
        menu, state = self.menu, self.menu.state
        plain, _ = menu.layout(self.settings)
        self.assertIsNone(menu.key(pygame.K_UP))
        self.assertEqual(state.focus, ('main_menu',))                       # the first Up takes the last row
        lit, _ = menu.layout(self.settings)
        self.assertNotEqual(pygame.image.tobytes(lit, 'RGBA'), pygame.image.tobytes(plain, 'RGBA'))
        menu.key(pygame.K_UP)
        menu.key(pygame.K_UP)
        self.assertEqual(menu.key(pygame.K_RETURN), ('pause_open', 'options'))
        state.screen = 'options:sound'
        self.commands()
        self.assertIsNone(menu.key(pygame.K_RETURN))                        # nothing highlighted: it shows the first
        self.assertEqual(state.focus, ('pause_toggle', 'music'))
        self.assertEqual(menu.key(pygame.K_SPACE), ('pause_toggle', 'music'))
        menu.key(pygame.K_DOWN)
        self.assertEqual(state.focus[:2], ('pause_slider', 'music'))
        self.assertEqual(menu.key(pygame.K_RIGHT), ('pause_volume', 'music', self.module.VOLUME_STEP))
        self.assertEqual(menu.key(pygame.K_LEFT), ('pause_volume', 'music', -self.module.VOLUME_STEP))
        self.assertIsNone(menu.key(pygame.K_RETURN))                        # a slider is not tapped
        for _ in range(5):
            menu.key(pygame.K_DOWN)
        self.assertEqual(state.focus, ('pause_back',))                      # the back button, and no further
        self.assertEqual(menu.key(pygame.K_KP_ENTER), ('pause_back',))

    def test_arrow_keys_scroll_a_text_page(self):
        import pygame
        state = self.menu.state
        state.screen = 'controls'
        self.commands()
        self.menu.key(pygame.K_DOWN)
        self.menu.key(pygame.K_PAGEDOWN)
        self.assertEqual((state.scroll, state.focus), (440., None))
        self.menu.key(pygame.K_UP)
        self.assertEqual(state.scroll, 400.)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class CodPauseTests(unittest.TestCase):
    """Cause of Death's Pause / Options / Help & About (desktop_cod_pause.py): SHS HD's layout in CoD's dress, from
    authored strings and art."""

    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from types import SimpleNamespace
        pygame.init()
        pygame.font.init()
        pygame.display.set_mode((16, 16))
        self.addCleanup(pygame.quit)
        from exp_runtime.desktop_cod_pause import CodPauseMenu
        strings = [''] * 257
        for index, text in {8: 'Pause', 9: 'Main Menu', 10: 'Options', 11: 'Vibration', 12: 'Game Music', 13: 'Music Volume',
                            14: 'Sound FX', 15: 'Sound FX Volume', 16: 'About', 20: 'Resume', 83: 'Episodes On Demand',
                            119: 'Now Airing', 120: 'Help & About', 133: 'Introduction', 134: 'Controls',
                            135: 'Network', 136: 'Welcome.'}.items():
            strings[index] = text
        art = SimpleNamespace(game_id=lambda: 'cod',
                              frame_scaled=lambda pack, index, k: pygame.Surface((4 * k, 4 * k), pygame.SRCALPHA))
        library = SimpleNamespace(shs_hd_resource=lambda rid: None)
        self.menu = CodPauseMenu(SimpleNamespace(library=library), art)
        for name, value in (('strings', lambda _self: strings),
                            ('font_path', lambda _self: pygame.font.match_font('arial', bold=True))):
            patcher = patch.object(CodPauseMenu, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.settings = dict(music=True, sound=False, music_volume=.5, sound_volume=.25, side_panels=True,
                             choice_hints=False, skip_minigames=True)

    def buttons(self):
        return self.menu.layout(self.settings)[1]

    def test_pause_is_cod_menu_24_in_shs_hds_layout(self):
        import pygame
        from exp_runtime import desktop_pause_hd as hd
        self.assertTrue(self.menu.available())
        self.assertIsNone(self.menu.raw(17))
        buttons = self.buttons()
        self.assertEqual([c for _, c in buttons],
                         [('resume',), ('pause_open', 'options'), ('pause_open', 'help'), ('main_menu',)])
        # SHS HD's card: 112 + 4 x 88 + 86 points, centred in the 1024-point frame.
        top = (1024 - (hd.HEADER + 4 * hd.ROW + hd.FOOT)) / 2
        self.assertEqual(buttons[0][0], pygame.Rect(hd.PANEL_X, top + hd.HEADER, hd.PANEL_W, hd.ROW))

    def test_options_keeps_choice_hints_and_minigame_skips_but_not_shs_only_switches(self):
        # CoD has no side panels or ad intros; Play My Music is not listed (owner's choices). Its word quizzes take Ask
        # to Skip Mini-Games (owner's choice, 2026-10-21), and the Choice Hints label names the faint answers too.
        self.menu.state.screen = 'options:sound'
        self.assertEqual([c[:2] for _, c in self.buttons()],
                         [('pause_toggle', 'music'), ('pause_slider', 'music'), ('pause_toggle', 'sound'),
                          ('pause_slider', 'sound'), ('pause_back',)])
        self.menu.state.screen = 'options:aids'
        self.assertEqual([c[:2] for _, c in self.buttons()],
                         [('pause_toggle', 'choice_hints'), ('pause_toggle', 'skip_minigames'), ('pause_back',)])
        rows = self.menu.option_rows('aids', self.settings, self.menu.strings())
        self.assertEqual({key: label for _, label, key in rows}['choice_hints'], 'Choice & Answer Hints')

    def test_the_add_ons_page_holds_the_translated_games_switches(self):
        from exp_runtime.desktop_pause_hd import ADDON_KEYS, EXTRAS_KEYS, GENERAL_KEYS, OWN_ADDON_ROWS
        # The episode lists' order of their games, '07 to '11, then CoD's; last the two that need two add-ons, Use SHW Art in
        # Preview and the X360 Arena Skin, each with the other game's name in its colour (owner, 2026-11-19).
        from exp_runtime.desktop_pause_hd import LABEL_TINTS, SWITCH_LABELS, TITLE_LOOK_NAMES, TITLE_MUSIC_NAMES
        self.assertEqual(ADDON_KEYS, ('arena_minigames', 'brew_08_backgrounds', 'java_look', 'hires_portraits', 'ms3_characters',
                                      'smartphone_music', 'word_grid_skin', 'ch_portraits', 'dim_backdrops', 'ch_43',
                                      'cast_couples', 'date_salvage', 'hollywood_art',
                                      'arena_skin', 'unlimited_hints'))
        self.assertEqual((SWITCH_LABELS['hollywood_art'], LABEL_TINTS['hollywood_art']), ('Use SHW Art in Preview', 'SHW'))
        self.assertEqual(list(TITLE_MUSIC_NAMES), ['shs', 'cod', 'brew', 'shw', 'nr', 'x360', 'shs11', 'chc', 'ch2'])
        self.assertEqual(list(TITLE_LOOK_NAMES)[2:], ['brew07', 'shw', 'brew08', 'nr', 'x360', 'shs11', 'chc', 'ch2'])
        # (only SHS's and CoD's own add-on rows are on their pages too: an add-on game's are on its Add-Ons)
        self.assertEqual(set(ADDON_KEYS) & (set(GENERAL_KEYS) | set(EXTRAS_KEYS)), set(OWN_ADDON_ROWS))
        self.assertEqual(self.menu.option_rows('addons', self.settings, self.menu.strings()), [])   # CoD: no such rows
        self.settings.update(ms3_characters=False, arena_minigames=True, addon_game=True)
        rows = self.menu.option_rows('addons', self.settings, self.menu.strings())
        self.assertEqual([(kind, label, key) for kind, label, key in rows],
                         [('switch', 'Use Translated Mini-Games', 'arena_minigames'), ('switch', 'MS3 Characters', 'ms3_characters')])

    def test_story_ui_is_on_look_for_every_game(self):
        # Owner, 2026-11-30: CoD had Story UI in Extras, Claire Hart's games (add-on games) under Add-Ons; it's in Extras
        # for both (Look since ROADMAP 3.70), and an add-on game's Add-Ons keep only their own switches and choices.
        self.settings.update(ch_dialogue='Off', claire_powerups='Once')
        for addon_game in (False, True):
            self.settings['addon_game'] = addon_game
            extras = [key for _, _, key in self.menu.option_rows('look', self.settings, self.menu.strings())]
            addons = [key for _, _, key in self.menu.option_rows('addons', self.settings, self.menu.strings())]
            self.assertIn('ch_dialogue', extras, addon_game)
            self.assertNotIn('ch_dialogue', addons, addon_game)
        self.assertEqual(addons, ['claire_powerups'])

    def test_the_x360_skin_names_the_x360_in_its_colour(self):
        from exp_runtime import desktop_pause_hd
        from exp_runtime.shs.profile import LEGACY_GAMES
        self.assertEqual(desktop_pause_hd.ARENA_SKIN_LABEL, 'Use X360 Arena Skin')
        self.assertEqual(desktop_pause_hd.legacy_tag(desktop_pause_hd.LABEL_TINTS['arena_skin']),
                         ('X360', LEGACY_GAMES['SHSX360']['color']))
        self.assertEqual(desktop_pause_hd.CH_PORTRAITS_LABEL, 'HD Portraits in CoD')

    def test_a_cod_translations_tag_is_claire_harts_dark_green_ch(self):
        from exp_runtime import desktop_pause_hd
        from exp_runtime.cod.profile import LEGACY_GAMES
        self.assertEqual(desktop_pause_hd.legacy_tag('CHC'), ('CH', LEGACY_GAMES['CHC']['color']))
        red, green, blue = LEGACY_GAMES['CHC']['color']
        self.assertTrue(green > red and green > blue and green < 128)

    def test_cods_sound_page_offers_vibration_too(self):
        self.menu.state.screen = 'options:sound'
        self.settings['vibration'] = True
        self.assertEqual([c[:2] for _, c in self.buttons()][-2], ('pause_toggle', 'vibration'))   # last, then back

    def test_cods_style_over_hds_controls(self):
        # CoD's colours and art; the UIKit controls and the slider's track stay SHS HD's.
        from exp_runtime.desktop_pause_hd import HdPauseMenu
        self.assertEqual((self.menu.TITLE_COLOR, self.menu.LABEL_COLOR), ((0, 0, 0), (60, 60, 62)))
        self.assertEqual(self.menu.slider_value(143), 0)
        self.assertEqual(self.menu.slider_value(603), 1)
        from exp_runtime.hd_scale import S
        self.assertEqual(self.menu.art(32, 13).get_size(), (4 * 2 * S, 4 * 2 * S))   # a 4-pixel 1x frame, 2 points a pixel, S layer pixels a point
        self.assertFalse(self.menu.skin_switch())       # (no skin's own switch: HD's UISwitch, HdPauseMenu.switch)
        self.assertIs(type(self.menu).switch_track, HdPauseMenu.switch_track)

    def test_help_lists_cods_pages_and_back_steps_out(self):
        self.menu.state.screen = 'help'
        # (Network is hidden: owner, 2026-12-17, ADDON_HELP_PLAN.md decision 7)
        self.assertEqual([c for _, c in self.buttons()][:6],
                         [('pause_open', page) for page in ('intro', 'controls', 'airing', 'demand', 'player', 'about')])
        self.menu.state.screen = 'intro'
        self.assertIn(('pause_back',), [c for _, c in self.buttons()])
        self.assertEqual(self.menu.text_lines('intro'), ('Introduction', 'Welcome.'))
        self.assertFalse(self.menu.back())
        self.assertEqual(self.menu.state.screen, 'help')

    def test_push_notifications_is_cods_menu_6(self):
        # CoD's own page (IMG_0522): "Push Notifications" (235) and its text (237), not SHS HD's 238 / 240, which in
        # CoD's bank are the iOS permission prompt.
        self.assertEqual(self.menu.PAGES['push'], (235, 237))
        from exp_runtime.desktop_pause_hd import HdPauseMenu
        self.assertEqual(HdPauseMenu.PAGES['push'], (238, 240))

    def test_options_lists_the_backdrop_choice_when_offered(self):
        self.menu.state.screen = 'options:display'
        self.settings.update(backdrop='SHS HD', backdrop_names={'off': 'Off', 'hd': 'SHS HD'})
        self.assertIn(('pause_open', 'choice:backdrop'), [c[:2] for _, c in self.buttons()])
        self.menu.state.screen = 'options:reading'
        # CoD's promos take Skip Promos too; its page leaves Faceplace Ads out (CoD has no wall).
        from exp_runtime.desktop_pause_hd import promo_settings
        self.settings.update(promo_settings(['faceplace', 'store'], shs=False))
        buttons = [c[:2] for _, c in self.buttons()]
        self.assertIn(('pause_open', 'choice:skip_promos'), buttons)
        self.assertEqual(self.settings['skip_promos'], 'Store Plugs')
        self.menu.state.screen = 'choice:skip_promos'
        picks = [c for _, c in self.buttons() if c[0] == 'pause_cycle']
        self.assertEqual([c[2] for c in picks], ['store', 'social', 'other', 'announcements', 'next', 'signoffs', 'surveys'])
        self.settings.update(promo_settings(['faceplace', 'store'], shs=True))
        picks = [c for _, c in self.buttons() if c[0] == 'pause_cycle']
        self.assertEqual(picks[-1][2], 'faceplace')

    def test_cods_own_overrides_and_version_token(self):
        from exp_runtime import desktop_cod_pause, help_text_overrides
        # Now Airing / On Demand describe this player's library, adapted to CoD; About keeps CoD's text, whose version
        # token is ~259~ (SHS HD's ~276~).
        title, body = self.menu.text_lines('airing')
        self.assertEqual(title, 'Now Airing')
        self.assertIn('Cause of Death Facebook page', body)
        self.assertNotIn('SD', self.menu.text_lines('demand')[1].split())
        # The owner's About keeps the disclaimer, credits and a link; without it, CoD's own page is shown.
        about = self.menu.text_lines('about')[1]
        self.assertIn('unofficial fan preservation project', about)
        self.assertIn(f'Version: {desktop_cod_pause.VERSION}\nUpstream EXP Runtime: {desktop_cod_pause.UPSTREAM_VERSION}\n',
                      about)
        self.assertIn('zazatree', about)
        # Owner, 2026-11-21: andymenard credited for the Android groundwork, and the notices line last, under the Discord link.
        self.assertIn('andymenard', about)
        self.assertTrue(about.endswith('listed in THIRD_PARTY_NOTICES.txt, which comes with the app.'))
        self.assertLess(about.index('Discord: https://discord.gg/'), about.index('THIRD_PARTY_NOTICES'))
        self.menu.strings()[0] = 'Version: ~259~'
        overrides = {k: v for k, v in help_text_overrides.COD_HELP_TEXT_OVERRIDES.items() if k != 'about'}
        with patch.dict(help_text_overrides.COD_HELP_TEXT_OVERRIDES, overrides, clear=True):
            self.assertEqual(self.menu.text_lines('about'), ('About', f'Version: {desktop_cod_pause.VERSION}'))
        with patch.dict(help_text_overrides.COD_HELP_TEXT_OVERRIDES, about=('About', 'Credits ~259~ https://x.test')):
            self.assertEqual(self.menu.text_lines('about')[1], f'Credits {desktop_cod_pause.VERSION} https://x.test')
            self.menu.state.screen = 'about'
            self.assertIn(('pause_link', 'https://x.test'), [c for _, c in self.buttons()])

class SepiaFormatTests(unittest.TestCase):
    def test_the_captured_scene_keeps_the_windows_format_and_its_pixels(self):
        """A 24-bit picture under the pause menu cost 9 ms a frame on the g54 (2026-12-25)."""
        from exp_runtime import graphics as pygame
        from exp_runtime.desktop_pause_hd import HdPauseMenu
        window = pygame.Surface((8, 6), depth=32)
        window.fill((120, 200, 40))
        scene = HdPauseMenu.sepia(window, dim=False)
        self.assertEqual((scene.get_bitsize(), scene.get_masks()), (32, window.get_masks()))
        clear = pygame.Surface((8, 6), pygame.SRCALPHA)
        clear.fill((120, 200, 40, 255))
        self.assertEqual(scene.get_at((3, 3))[:3], HdPauseMenu.sepia(clear, dim=False).get_at((3, 3))[:3])


if __name__ == '__main__':
    unittest.main()


class HelpLinkTests(unittest.TestCase):
    """[label](url) and bare URLs in Help & About override text (desktop_pause_hd.link_words)."""

    def test_labelled_and_bare_links_and_double_spaces(self):
        from exp_runtime.desktop_pause_hd import link_words
        words = link_words('Based on the original [exp-runtime](https://example.com/a) by Josh')
        self.assertEqual(words[4], [('exp-runtime', 'https://example.com/a')])
        self.assertEqual(words[5], [('by', None)])
        self.assertEqual(link_words('Join: https://discord.gg/x')[1], [('https://discord.gg/x', 'https://discord.gg/x')])
        self.assertEqual(link_words('Written by  Paul'), [[('Written', None)], [('by', None)], [], [('Paul', None)]])
        self.assertEqual(link_words('[two words](https://e.com/b).')[1], [('words', 'https://e.com/b'), ('.', None)])

    def test_both_about_pages_link_both_projects(self):
        from exp_runtime.help_text_overrides import COD_HELP_TEXT_OVERRIDES, HELP_TEXT_OVERRIDES
        for overrides in (HELP_TEXT_OVERRIDES, COD_HELP_TEXT_OVERRIDES):
            body = overrides['about'][1]
            self.assertIn('[shshd-runtime](https://github.com/1timewire1/shshd-runtime)', body)
            self.assertIn('[exp-runtime](https://github.com/joshrmcdaniel/exp-runtime)', body)
            self.assertNotIn('shs-runtime by', body)
        self.assertIn('[Surviving High School Community Discord](https://discord.gg/reJT83aAeD)',
                      HELP_TEXT_OVERRIDES['about'][1])
        self.assertIn('[Cause of Death Discord](https://discord.gg/NdCru4Vz3q)', COD_HELP_TEXT_OVERRIDES['about'][1])
