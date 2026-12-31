"""This player's own screens in HD (owner, 2026-10-30): the game chooser, Bulk Import and each game's Setup, and the
message / update / busy cards over them, in the HD frame (768 x 1024 points) instead of the SD renderer's 320 x 480.

No HD art exists before a library (it comes from the player's own SHS HD app; none ships), so these are drawn in
the HD pause menu's card (desktop_pause_hd.HdPauseMenu: its measurements, colours, rows and Arial Bold) with
`AppCard` drawing the parts that card takes from the art -- the blue back button and the orange buttons -- as
shapes. They look the same on a first launch as later, on a computer and a phone. SHS HD's blue dress throughout
(the app's own look), on a dark gradient, with the kiwi above the card; the chooser shows each imported game's own
app icon (from the player's APK / IPA).

Commands are the SD screens' (`Application.command`): this only draws, and lists its buttons in frame points.
"""
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import logging
import time

from . import graphics as pygame
from . import dark_mode
from . import mini_games
from . import menu_text
from . import text_size
from . import motion as ui_motion

from .app_icon import game_icon_surface, icon_surface
from .desktop_pause import ease_in_out
from .desktop_pause_hd import (BACK, BLUE, BORDER, CYCLE_POINTS, FOOT, HEADER, LABEL_BLUE, PANEL_W, PANEL_X, ROW, ROW_PX,
                               ROW_BACKGROUND, SEPARATOR, HdPauseMenu, LANGUAGE_NAMES, drag_scroll, scroll_press,
                               focus_step, scroll_release)
from .games import GAMES
from .hd_scale import S
from .hd_ui import long_words_broken

FRAME = (768, 1024)
APP_SCREENS = ('games', 'allgames', 'minigames', 'bulk', 'setup')     # drawn here (the rest of the SD screens follow: docs/MAIN_MENU.md)
BACKDROP = ((28, 42, 72), (8, 12, 20))          # the dark gradient behind the cards, top to bottom
GRAY = (104, 112, 128)                          # body text and status lines
ORANGE = ((246, 168, 76), (226, 128, 40), (200, 100, 24))    # HD's orange button, top / middle / bottom
BUTTON_BLUE = ((96, 156, 246), (54, 116, 226), (34, 88, 196))
BUTTON_SIZE = (156, 58)
KIWI, KIWI_Y = 96, 28                           # the app's icon above the card
TEXT_PT, TEXT_PITCH, HEADING_PT = 26, 33, 34
GAME_ROW, GAME_ICON = 132, 84
# The chooser's grid of games (owner, 2026-11-28; reference/C2_DECISIONS.md P2): SHS and CoD, then the add-on games their
# libraries hold (game_chooser.py), four a row; Choose a Game shows one row, All Games all of them.
GRID_COLUMNS, TILE_H, TILE_ICON, TILE_POINTS, TILE_PITCH = 4, 172, 100, 18, 23
ROW_DRAG_THRESHOLD = 10                 # points a press moves before it slides the chooser's row (the picker's)
TILE_PRESSED = (212, 226, 248)                  # a tile held down: a light blue behind it
CHOOSER_FADE_MS = 400                           # the chooser's fade in from black after More Games
SLIDE_MS = 400                                  # a page change slides, as the HD pause pages do
FOCUS = (255, 214, 102)                          # the keyboard / controller highlight
WINDOW_TOP = 260
WINDOW_GAP = 30                                 # what a window made taller by Menu Text Size keeps over and under it
LEAST_ROW = 60                                  # the chooser's lowest row, on a 3:4 screen at Extra Large
PAGE_GAP = 20                                   # ...and at least this under a page made taller by Menu Text Size
SHORT_FOOT = 26                                 # a card's footer with nothing in it: a closing band
BROWSER_ROW = 72                                # a file browser row
# The busy card's note (owner, 2026-10-30): an import takes minutes, longer on a phone.
IMPORT_NOTE = ('Importing can take a while: a few minutes on a computer, longer on a phone. Keep SHSHD Runtime open '
               'until it finishes.')


def start_in_names(app):
    """Start In's choices and their names (Application.start_in_names: with the add-on games), else the built-in ones."""
    from .desktop_pause_hd import START_IN_NAMES
    names = app.start_in_names() if hasattr(app, 'start_in_names') else dict(START_IN_NAMES)
    names.setdefault(app.settings.start_in, app.settings.start_in)
    return names


class AppCard(HdPauseMenu):
    """HD's card without HD's art: what HdPauseMenu takes from the SHS HD app (resource 32's buttons) drawn as
    shapes, its fonts the system's Arial Bold (else pygame's own)."""

    def __init__(self):
        super().__init__(None)
        self.pressed = None

    def raw(self, resource_id):
        return None

    def available(self):
        return True

    @lru_cache(maxsize=16)
    def font(self, points):
        return pygame.font.Font(pygame.font.match_font('arial', bold=True), round(points * self.scale))

    def gradient_box(self, box, stops, radius):
        """A rounded box whose colour runs down through `stops` (evenly spaced), at the layer's density: made once per
        size, colours and corner, then kept (iPad, 2026-12-11: All Episodes drew its back button's 126 strips anew each
        frame, each one a drawing step iOS's backend blends in Python: ~15 ms a frame, 49 fps scrolling)."""
        x, y, w, h = box
        # (keyed by the drawing backend's Surface too: a picture made for iOS's drawing backend can't be drawn by
        # pygame's, and a test run switches between them)
        return _gradient_box(pygame.Surface, round(w * S), round(h * S), tuple(map(tuple, stops)), round(radius * S))
    def button(self, layer, box, label=None, *, orange=True, lit=False, arrow=False):
        """A footer button (HD's are 156 x 58): orange, or blue with the back arrow; darker while held or lit."""
        x, y, w, h = box
        stops = ORANGE if orange else BUTTON_BLUE
        if lit:
            stops = tuple(tuple(round(c * .8) for c in color) for color in stops)
        layer.blit(self.gradient_box(box, stops, 10), (round(x * S), round(y * S)))
        self.rect(layer, tuple(round(c * .75) for c in stops[-1]), box, 10, 2)
        if arrow:
            cx, cy = x + w / 2, y + h / 2
            points = [(cx - 22, cy), (cx - 4, cy - 17), (cx - 4, cy - 7), (cx + 22, cy - 7), (cx + 22, cy + 7),
                      (cx - 4, cy + 7), (cx - 4, cy + 17)]
            pygame.draw.polygon(layer, (255, 255, 255), [(round(px * S), round(py * S)) for px, py in points])
        if label:
            points = 26
            while points > 16 and self.font(points).size(label)[0] / S > w - 20:
                points -= 2
            lines = [label]
            words = label.split()
            if self.font(points).size(label)[0] / S > w - 20 and len(words) > 1:
                # (a game's name on a "Which Game?" answer, smoke test 2026-12-02: "Surviving High School" ran past its
                # button at 16 points) two lines, split where they're most even, as large as both fit
                cut = min(range(1, len(words)), key=lambda n: abs(len(' '.join(words[:n])) - len(' '.join(words[n:]))))
                lines = [' '.join(words[:cut]), ' '.join(words[cut:])]
                points = 22
                while points > 14 and max(self.font(points).size(line)[0] for line in lines) / S > w - 16:
                    points -= 2
            step = self.font(points).get_linesize() * 0.9
            for n, line in enumerate(lines):
                surface = self.font(points).render(line, True, (255, 255, 255))
                middle = (y + h / 2 - 1) * S + (n - (len(lines) - 1) / 2) * step
                layer.blit(surface, surface.get_rect(center=(round((x + w / 2) * S), round(middle))))
        return pygame.Rect(box)

    def cycle_button(self, layer, box, label, *, pressed=False, points=None):
        """A value button (Start In, the browser's Up...): HD's orange, a rounded box as the back button is (owner,
        2026-10-30), its label in white."""
        x, y, w, h = box
        stops = ORANGE if not pressed else tuple(tuple(round(c * .8) for c in color) for color in ORANGE)
        layer.blit(self.gradient_box(box, stops, 10), (round(x * S), round(y * S)))
        self.rect(layer, tuple(round(c * .75) for c in stops[-1]), box, 10, 2)
        text = self.font(points or CYCLE_POINTS).render(label, True, (255, 255, 255))
        layer.blit(text, text.get_rect(center=(round((x + w / 2) * S), round((y + h / 2 - 1) * S))))

    def speaker(self, layer, x, middle, waves):
        """A slider's speaker (HD's are art, resource 155): a body and cone, and `waves` sound arcs."""
        body = [(x, middle - 5), (x + 6, middle - 5), (x + 14, middle - 12), (x + 14, middle + 12), (x + 6, middle + 5),
                (x, middle + 5)]
        gray = dark_mode.text_tone(GRAY)
        pygame.draw.polygon(layer, gray, [(round(px * S), round(py * S)) for px, py in body])
        for wave in range(waves):
            r = 7 + wave * 6
            rect = pygame.Rect(round((x + 12 - r) * S), round((middle - r) * S), round(2 * r * S), round(2 * r * S))
            pygame.draw.arc(layer, gray, rect, -0.8, 0.8, max(1, round(2 * S)))

    def slider(self, layer, top, value, key=None, *, place=True):
        """A volume row's control line, as HdPauseMenu.slider draws it with shape speakers; where the host shows its own
        (iOS: a UISlider, graphics.native_controls), the speakers are drawn and the track is placed for it instead
        (`place` False: not placed, a row scrolled partly out). (The page passes `key` since the iOS host's UISliders;
        without it here the chooser's Sound page stopped the app on every platform: reported on iOS 2026-11-22. Keep
        this signature HdPauseMenu.slider's.)"""
        middle = top + 86
        self.speaker(layer, 112, middle, 0)
        self.speaker(layer, 618, middle, 2)
        left, right = 143, 603
        if pygame.native_controls is not None and key is not None:
            if place:
                self.screen_controls.append(dict(kind='slider', key=key, left=left, right=right, middle=middle,
                                                 value=float(value)))
            return pygame.Rect(left - 10, middle - 22, right - left + 20, 44)
        self.rect(layer, (74, 132, 213), (left, middle - 3, right - left, 6), 3)
        self.rect(layer, (150, 185, 235), (left, middle - 3, right - left, 2), 1)
        knob = round((left + (right - left) * value) * S)
        pygame.draw.circle(layer, (214, 214, 214), (knob, round(middle * S)), round(10.5 * S))
        pygame.draw.circle(layer, (160, 160, 160), (knob, round(middle * S)), round(10.5 * S), S)
        pygame.draw.circle(layer, (245, 245, 245), (knob, round((middle - 2) * S)), round(6 * S))
        return pygame.Rect(left - 10, middle - 22, right - left + 20, 44)

    def back_button(self, layer, bottom, *, lit=False):
        lit = lit or self.pressed in (('back',), ('pause_back',))
        left, top = PANEL_X + BACK[0], bottom - BACK[1] - BUTTON_SIZE[1]
        return self.button(layer, (left, top, *BUTTON_SIZE), orange=False, lit=lit, arrow=True)

    def wrap(self, text, points, width):
        """`text` as lines of at most `width` points, broken at spaces; kept (the chooser asks for the same few each frame)."""
        font, lines = self.font(points), []
        kept, key = self.__dict__.setdefault('_wrapped', {}), (text, width, id(font))
        if key in kept:
            return list(kept[key][1])
        for paragraph in text.split('\n'):
            line = ''
            for word in paragraph.split(' '):
                trial = f'{line} {word}' if line else word
                if line and font.size(trial)[0] / S > width:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        if len(kept) >= 200:
            kept.clear()
        kept[key] = font, tuple(lines)
        return lines


# The HD menu strings the pause menu's layout reads (SHS HD's own words, its resource 15), for a card drawn with no
# SHS HD app at hand.
OPTION_STRINGS = {8: 'Pause', 9: 'Main Menu', 10: 'Options', 12: 'Game Music', 13: 'Music Volume', 14: 'Sound FX',
                  15: 'Sound FX Volume', 20: 'Resume', 120: 'Help & About'}
# The chooser's Library page rows that act on each game's library in turn (AppOptions' methods of these names).
BOTH_GAMES_ACTIONS = ('library_info', 'storage', 'verify_library', 'rebuild_previews', 'rebuild_hd_art', 'back_up',
                      'reset_names', 'delete_saves')
# The Episodes page's lists (application.EPISODE_CHOICES): from the chooser, the game is picked first.
EPISODE_LISTS = ('delete_episodes', 'export_episodes', 'reset_trees')
SHORT_TITLES = {'shs': 'SHS', 'cod': 'CoD'}     # a backup's row names its game short
SLIDER = (143, 460)                     # a volume slider's track: its left and width in points (HdShell's)
# Options only one game offers are not listed before a game is chosen (owner, 2026-10-30; Skip Promos is both games', its
# Ad Intros SHS's alone: CoD's own Options leave that one out), its New Rules Hi-Res Portraits (HIRES_SWITCH_PACKS), MS3
# Characters (MS3_CHARACTER_ART), Use
# Translated Minigames (TRANSLATED_MINIGAMES) and translated Episode Titles (no CoD episode has one). Each game's own Options still has
# them.
ONE_GAME_OPTIONS = ('choice_hints', 'skip_minigames',       # (each game's own since 2026-11-28: menu.PER_GAME_PREFERENCES)
                    'hires_portraits', 'ms3_characters', 'java_look', 'brew_08_backgrounds',
                    'hollywood_art', 'dsi_backgrounds', 'dsi_pixels', 'smartphone_music', 'word_grid_skin',
                    'grids_as_memory',
                    'ch_portraits',
                    'hd_backdrop', 'ch_backdrop', 'dim_backdrops', 'ch_43', 'arena_minigames', 'arena_skin',
                    'cast_couples', 'date_salvage', 'preferred_language')


class AppOptionsMenu(AppCard):
    """The pause menu's Options pages on the app's card."""
    main_menu = True

    def strings(self):
        return [OPTION_STRINGS.get(index, '') for index in range(273)]


class AppOptions:
    """The chooser's Options (owner, 2026-10-30): the shared Options (both games share them, menu.SHARED_PREFERENCES)
    as the HD main menu shows them, from the app's settings.json, since no library is open here. The next game opened
    takes them: the shared copy wins over its player.json. Input as HdShell's pause menu takes it: taps, a slider's
    drag, the wheel, keys and a controller (focus); a question or a notice is a window over it (`ask`)."""

    def __init__(self, app):
        self.app = app
        self.menu = AppOptionsMenu()
        self.pressed = self.drag = None
        self.buttons = []
        self.ask = None                 # (title, text, labels, actions): a window over the page
        self.ask_focus = (None, None)   # (the window, the index of its button the arrows highlighted)
        self.next_screen = None         # the page to open on entering (a folder chosen from Data Management)
        self.next_ask = None            # and the window to show there
        self.clock = None

    def enter(self):
        """Options appears: on its list, or on the page (and with the notice) asked for (`next_screen`, `next_ask`)."""
        self.menu.reset()
        self.menu.state.screen = self.next_screen or 'options'
        self.pressed = self.drag = None
        self.ask, self.next_screen, self.next_ask = self.next_ask, None, None

    def values(self):
        from .menu import accepted_preferences, preference_defaults
        from .languages import preferred_from
        preferences = self.app.settings.preferences
        saved = accepted_preferences(preferences)
        if 'preferred_language' not in saved:           # (settings from before Preferred Language: its four)
            saved['preferred_language'] = preferred_from(preferences)
        return dict(preference_defaults(), **saved)

    def settings(self):
        """What the pages offer, as HdShell.settings has it for the main menu (less a library's own rows)."""
        from . import graphics
        from .desktop_pause_hd import (ASPECT_NAMES, AUTOPLAY_SPEED_NAMES, CONFIRM_NAMES, CONFIRM_NOTE, GRID_CONTROLS_NAMES, SKIP_AHEAD_NAMES,
                                       TEXT_ANIMATION_NAMES)
        v, app = self.values(), self.app
        settings = {key: v[key] for key in ('vibration', 'music', 'sound', 'side_panels', 'choice_hints', 'skip_minigames',
                                            'autoplay', 'limited_animations', 'dark_mode', 'disable_choice_timer',
                                            'hd_backdrop', 'hires_portraits', 'ms3_characters', 'java_look', 'brew_08_backgrounds',
                                            'hollywood_art', 'smartphone_music', 'word_grid_skin',
                                            'grids_as_memory', 'show_read_lines', 'story_corrections', 'show_picked_choices', 'show_unseen_counts', 'undo',
                                            'ch_portraits', 'dim_backdrops', 'ch_43',
                                            'arena_minigames', 'arena_skin',
                                            'skip_sound_prompt', 'up_next')}
        settings.update(music_volume=v['music_volume'] / 100, sound_volume=v['sound_volume'] / 100,
                        preferred_language=LANGUAGE_NAMES.get(v['preferred_language'], v['preferred_language']),
                        check_updates=app.settings.check_for_updates,
                        start_in=start_in_names(app)[app.settings.start_in], start_in_names=start_in_names(app),
                        reset_settings=True,
                        aspect_ratio=ASPECT_NAMES[app.settings.aspect(app.fixed_window)],
                        text_size=text_size.NAMES.get(v.get('text_size'), 'Normal'),
                        menu_text_size=text_size.NAMES.get(v.get('menu_text_size'), 'Normal'),
                        text_animation=TEXT_ANIMATION_NAMES.get(v.get('text_animation'), TEXT_ANIMATION_NAMES['letters']),
                        autoplay_speed=AUTOPLAY_SPEED_NAMES.get(v.get('autoplay_speed'), AUTOPLAY_SPEED_NAMES['normal']),
                        skip_ahead=SKIP_AHEAD_NAMES.get(v.get('skip_ahead'), SKIP_AHEAD_NAMES['off']))     # (a choice: F4)
        from .desktop_pause_hd import promo_settings
        settings.update(promo_settings(v['skip_promos']))
        if graphics.supports_vibration():
            settings['device_vibration'] = v['device_vibration']
        if graphics.controller_connected():
            settings['controller_confirm'] = CONFIRM_NAMES[v['controller_confirm']]
            settings['controller_confirm_note'] = CONFIRM_NOTE
            settings['grid_controls'] = GRID_CONTROLS_NAMES[v['grid_controls']]
            settings['controller_vibration'] = graphics.vibration_source() == 'controller'
        if getattr(app, 'file_picker', None) is None:
            for key in ('backup_folder', 'export_folder'):
                settings[key] = app.folder_label(key)
        # Data Management for both games (owner, 2026-10-30): what has a library to act on.
        games = app.games_with_libraries()
        if games:
            for key in BOTH_GAMES_ACTIONS + ('restore', 'manage_addons') + EPISODE_LISTS:
                settings[key] = True
            settings['missing_episodes'] = True         # every game's (ROADMAP 3.90)
            settings['add_episodes'] = True             # Add Content: each file to its game (Application.sort_content)
            for game in games:
                settings[f'delete_library_{game}'] = True
            if len(games) > 1:
                settings['delete_libraries'] = True
            settings['sync_send'] = True
        settings['report_options'] = True
        # Receiving needs no library: a game the sender has comes whole (owner, 2026-10-30).
        settings['sync_receive'] = True
        if getattr(app, 'sync', None) is not None:
            settings.update(app.sync.switches())        # Sync's send page
        return {key: value for key, value in settings.items() if key not in ONE_GAME_OPTIONS}

    def draw(self, layer):
        now = time.monotonic() * 1000
        if self.clock is not None:
            self.menu.advance(now - self.clock)
        self.clock = now
        self.menu.pressed = self.pressed
        settings, menu = self.settings(), self.menu
        key = None if menu.animating() else self.page_key(settings)
        if key is not None and self._page is not None and self._page[0] == key:
            page, self.buttons = self._page[1], list(self._page[2])
        else:
            page, self.buttons = menu.layout(settings)
            self._page = (key, page, list(self.buttons)) if key is not None else None
        layer.blit(page, (0, 0))

    _page = None                    # (page_key, the page laid out, its buttons): the last page, while nothing changes

    def page_key(self, settings):
        """What the menu's page is drawn from: while it is the same and nothing slides or moves, the page laid out last
        is drawn again. Laid out every frame, the chooser's Options cost 28 ms a frame on a PC and 38 on the iPad
        sitting still (2026-11-19)."""
        menu, state = self.menu, self.menu.state
        return (repr(sorted(settings.items())), dark_mode.on(), state.screen, state.scroll, state.drag, state.focus, menu.pressed,
                menu.frame_height, getattr(menu, 'top_pad', 0), getattr(menu, 'bottom_pad', 0),
                repr(menu.row_pages), repr(menu.row_texts), repr(menu.text_pages))

    # -- what a row does ---------------------------------------------------------------------------------------

    def set(self, key, value):
        self.app.settings.set_preferences({key: value})
        if key == 'limited_animations':
            from . import motion
            motion.set_reduced(value)       # (the chooser has no library's state to follow: Application.sync_motion)
        if key == 'dark_mode':
            dark_mode.set_on(value)
        if key == 'menu_text_size':
            menu_text.set_size(value)

    def activate(self, command):
        from .languages import TITLE_LANGUAGES
        kind, app, v = command[0], self.app, self.values()
        if kind == 'pause_open':
            self.menu.open(command[1])
        elif kind == 'pause_back':
            if self.menu.back():
                app.back()                              # past Options: back to the chooser
        elif kind == 'report':
            app.open_report()
        elif kind == 'pause_toggle' and command[1].startswith('sync_'):
            app.sync_flow().toggle(command[1])          # Sync's send page: what goes (not a saved option)
        elif kind == 'pause_toggle':
            key = command[1]
            if key == 'check_updates':
                app.set_update_check(not app.settings.check_for_updates)
            else:
                self.set(key, not v[key])
                if key == 'device_vibration' and not v[key]:
                    from . import graphics
                    graphics.vibrate()
        elif kind == 'pause_cycle' and len(command) > 2 and command[1] == 'skip_promos':
            # Skip Promos' page: the kind picked switches, and the page stays (desktop_pause_hd.MULTI_CHOICES).
            from .promo_lines import toggled
            self.set('skip_promos', toggled(v['skip_promos'], command[2]))
        elif kind == 'pause_cycle' and len(command) > 2:
            # A value picked on an option's choice page (desktop_pause_hd.CHOICE_NAMES), then back to the option's page.
            key, value = command[1], command[2]
            if key == 'start_in':
                app.settings.set_start_in(value)
            elif key == 'aspect_ratio':
                app.settings.set_aspect_ratio(value)
                getattr(app, 'shape_window', lambda: None)()        # a picked shape reshapes the window
            else:
                self.set(key, value)
                if key == 'controller_confirm':
                    app.sync_controller()
            self.menu.back()
        elif kind == 'pause_cycle':
            key = command[1]
            if key == 'start_in':
                choices = list(start_in_names(app))
                app.settings.set_start_in(choices[(choices.index(app.settings.start_in) + 1) % len(choices)])
            elif key == 'aspect_ratio':
                from .frame_shape import CHOICES
                current = app.settings.aspect(app.fixed_window)
                app.settings.set_aspect_ratio(CHOICES[(CHOICES.index(current) + 1) % len(CHOICES)])
                getattr(app, 'shape_window', lambda: None)()
            elif key == 'preferred_language':
                self.set(key, TITLE_LANGUAGES[(TITLE_LANGUAGES.index(v[key]) + 1) % len(TITLE_LANGUAGES)])
            elif key == 'controller_confirm':
                from .desktop_pause_hd import CONFIRM_NAMES
                values = list(CONFIRM_NAMES)
                self.set(key, values[(values.index(v[key]) + 1) % len(values)])
                app.sync_controller()
            elif key == 'grid_controls':
                self.set(key, 'hold' if v[key] == 'tap' else 'tap')
            elif key == 'skip_ahead':
                from .menu import SKIP_AHEAD_MODES
                current = v.get(key) if v.get(key) in SKIP_AHEAD_MODES else 'off'
                self.set(key, SKIP_AHEAD_MODES[(SKIP_AHEAD_MODES.index(current) + 1) % len(SKIP_AHEAD_MODES)])
            elif key == 'autoplay_speed':
                from .menu import AUTOPLAY_SPEEDS
                current = v.get(key) if v.get(key) in AUTOPLAY_SPEEDS else 'normal'
                self.set(key, AUTOPLAY_SPEEDS[(AUTOPLAY_SPEEDS.index(current) + 1) % len(AUTOPLAY_SPEEDS)])
            elif key in ('text_size', 'menu_text_size'):
                self.set(key, menu_text.next_size(v.get(key)))
            elif key == 'text_animation':
                from .dialogue_animation import TEXT_ANIMATIONS
                current = v.get(key) if v.get(key) in TEXT_ANIMATIONS else 'letters'
                self.set(key, TEXT_ANIMATIONS[(TEXT_ANIMATIONS.index(current) + 1) % len(TEXT_ANIMATIONS)])
            elif key in ('backup_folder', 'export_folder'):
                app.choose_folder(key)
            elif key == 'sync_games':
                app.sync_flow().cycle_games()
        elif kind == 'pause_action' and command[1] in BOTH_GAMES_ACTIONS:
            getattr(self, command[1])()
        elif kind == 'pause_action' and command[1] in EPISODE_LISTS:
            self.pick_game(command[1])
        elif kind == 'pause_action' and command[1] == 'missing_episodes':
            app.app_screens.open_absent()
        elif kind == 'pause_action' and command[1] == 'add_episodes':
            app.command(('browse', 'episodes', app.SORT_CONTENT))   # (episodes, add-ons, ZIP/RAR: sorted to SHS's or CoD's)
        elif kind == 'pause_action' and command[1] == 'manage_addons':
            self.pick_addons()
        elif kind == 'pause_action' and command[1].startswith('pick_addons:'):
            self.open_addons(command[1].split(':')[1])
        elif kind == 'pause_action' and command[1].startswith('pick:'):
            _, action, game = command[1].split(':')
            app.app_screens.open_choice(action, game)
        elif kind == 'pause_action' and command[1].startswith('addon'):
            self.addon_pages.command(command[1])
        elif kind == 'pause_action' and command[1] == 'restore':
            self.show_backups()
        elif kind == 'pause_action' and command[1] == 'restore_file':
            app.choose_backup()
        elif kind == 'pause_action' and command[1] == 'restore_newer':
            self.notice(*app.NEWER_BACKUP)
        elif kind == 'pause_action' and command[1].startswith('restore:'):
            self.restore_backup(command[1])
        elif kind == 'pause_action' and command[1] == 'delete_libraries':
            self.confirm_delete(app.games_with_libraries())
        elif kind == 'pause_action' and command[1].startswith('delete_library_'):
            self.confirm_delete([command[1][len('delete_library_'):]])
        elif kind == 'pause_action' and command[1] == 'sync_send':
            app.sync_flow().show_send_page()
        elif kind == 'pause_action' and command[1] == 'sync_receive':
            app.sync_flow().receive()
        elif kind == 'pause_action' and command[1] == 'sync_find':
            app.sync_flow().find()
        elif kind == 'pause_action' and command[1].startswith('sync_device:'):
            app.sync_flow().choose(command[1])
        elif kind == 'pause_action' and command[1] == 'reset_settings':
            self.ask = ('Reset Settings?', 'Every option goes back to its default: the ones every game shares, each '
                        "game's own, Start In, Check for Updates and the chosen folders too. Saves and names stay.",
                        ('No', 'Reset'), (None, self.reset))

    def reset(self):
        """Reset Settings on the game chooser, the complete reset: the shared options at their defaults, every game's
        own settings forgotten (each takes the defaults when it opens next), Start In, the chosen folders and Check for
        Updates too (owner, 2026-12-09; ROADMAP 3.69: a game's Reset Settings asks what of its own to put back)."""
        from .menu import preference_defaults
        from .settings import FOLDERS
        app = self.app
        app.settings.set_preferences(preference_defaults())
        app.settings.clear_per_game()
        app.settings.forget_test_channel()
        app.settings.set_report_name('')
        app.settings.set_start_in('auto')
        app.settings.set_aspect_ratio(None)
        getattr(app, 'shape_window', lambda: None)()
        for key in FOLDERS:
            if getattr(app.settings, key, None) is not None:
                app.settings.set_folder(key, None)
        if not app.settings.check_for_updates:
            app.set_update_check(True)
        app.sync_controller()
        self.notice('Settings Reset', 'Every option is back to its default.')

    def notice(self, title, text):
        self.ask = (title, text, ('OK',), (None,))

    def confirm(self, title, text, verb, action):
        self.ask = (title, text, ('No', verb), (None, action))

    # -- Data Management for both games (owner, 2026-10-30) ---------------------------------------------------

    def each(self, title, work, done):
        """`work(library, state)` for each game that has a library, opened for it, off the UI thread under the busy
        card; then `done([(game, result)])` on the UI thread."""
        app = self.app

        def job(_):
            results = []
            for game in app.games_with_libraries():
                app.progress_text = GAMES[game].TITLE
                with app.opened_library(game) as (library, state):
                    results.append((game, work(library, state)))
            return results
        app.start_data_job(title, job, done)

    def page(self, screen, title, text):
        """A text page under Library (the pause menu's own, scrolled as Help's are)."""
        self.menu.show_text(screen, title, text, 'data:library')

    def library_info(self):
        self.each('Reading libraries', lambda library, state: self.app.library_info(library, state),
                  lambda results: self.page('data:info', 'Library Info',
                                            '\n\n\n'.join(text for _, text in results)))

    def storage(self):
        from .application import disk_size, size_text

        def measure(library, state):
            text = self.app.storage_text(library).split('\n')
            return [line for line in text if line and not line.startswith(('Total', 'Free'))], disk_size(library.directory)

        def done(results):
            import shutil
            folder = self.app.library_path(results[0][0]).parent if results else None
            lines = []
            for game, (rows, total) in results:
                lines += [GAMES[game].TITLE, *rows, f'Total: {size_text(total)}', '']
            if len(results) > 1:
                lines.append(f'Both games: {size_text(sum(total for _, (_, total) in results))}')
            if folder is not None:
                lines.append(f'Free on this drive: {size_text(shutil.disk_usage(folder).free)}')
            self.page('data:storage', 'Storage', '\n'.join(lines))
        self.each('Measuring storage', measure, done)

    def verify_library(self):
        def done(results):
            problems = [(game, result) for game, result in results if result[1] or result[2]]
            restored = sum(result[3] for _, result in results)
            again = f' {restored} built-in episode{"s were" if restored != 1 else " was"} restored.' if restored else ''
            if not problems:
                counts = ' and '.join(f'{result[0]} of {GAMES[game].TITLE}' for game, result in results)
                self.notice('Libraries Verified', f'All {counts} files are intact.{again}')
                return
            lines = []
            for game, (checked, missing, damaged, _) in results:
                lines += [GAMES[game].TITLE, f'{checked} files checked.']
                lines += [f'Missing: {name}' for name in missing] + [f'Damaged: {name}' for name in damaged] + ['']
            lines.append('Add Content (in that game) restores an episode when given its file again; a damaged file '
                         'was removed. A missing or damaged app comes back only by importing the game again.' + again)
            self.page('data:verify', 'Verify Library', '\n'.join(lines))
        self.confirm('Verify Libraries?', 'Every file of both games is checked against its checksum, which can take a '
                     'few minutes. A damaged episode\'s file is removed: adding the episode again restores it.', 'Verify',
                     lambda: self.each('Verifying libraries', lambda library, state: self.app.verify_library(library),
                                       done))

    def rebuild_previews(self):
        def done(results):
            self.notice('Previews Rebuilt', ' '.join(
                f'{GAMES[game].TITLE}: {made} drawn again.' for game, made in results))
        self.confirm('Rebuild Previews?', 'Every episode preview of both games is drawn again from its title card, which '
                     'can take a few minutes.', 'Rebuild',
                     lambda: self.each('Drawing previews', lambda library, state: self.app.rebuild_previews(library),
                                       done))

    def rebuild_hd_art(self):
        app = self.app

        def work(library, state):
            return app.rebuild_hd_art(library) if app.hd_art_offered(library) else None

        def done(results):
            built = [f'{GAMES[game].TITLE}: {count} HD pictures.' for game, count in results if count is not None]
            self.notice('HD Art Rebuilt', ' '.join(built) or 'Neither library has HD art to build.')
        self.confirm('Rebuild HD Art?', 'The HD pictures both games show in standard episodes are found again in your HD '
                     'files (Surviving High School first: Cause of Death takes its own from it), which can take a few '
                     'minutes.', 'Rebuild', lambda: self.each('Building HD art', work, done))

    # -- Episodes -----------------------------------------------------------------------------------------------

    def pick_game(self, action):
        """Delete / Export Episodes and Reset Decision Tree from the chooser (owner, 2026-10-30): the game first (one
        list per game, not one long list of both), then its own episode list."""
        games = self.app.games_with_libraries()
        if len(games) == 1:
            self.app.app_screens.open_choice(action, games[0])
            return
        titles = {'delete_episodes': 'Delete Episodes', 'export_episodes': 'Export Episodes',
                  'reset_trees': 'Reset Decision Tree'}
        self.menu.show_rows('data:pick', titles[action], [(f'pick:{action}:{game}', GAMES[game].TITLE)
                                                          for game in games], 'data:episodes')

    # -- Add-Ons (desktop_addons) -------------------------------------------------------------------------------

    addon_pages = None

    def pick_addons(self):
        """Add-Ons from the chooser: the game first, as its episode lists do, when both have a library."""
        games = self.app.games_with_libraries()
        if len(games) == 1:
            self.open_addons(games[0])
            return
        self.menu.show_rows('data:pick', 'Add-Ons', [(f'pick_addons:{game}', GAMES[game].TITLE) for game in games], 'options:data')

    def open_addons(self, game):
        from .desktop_addons import AddonPages
        app = self.app

        def job(title, work, done):
            def run(_):
                with app.opened_library(game) as (library, _state):
                    return work(library)
            app.start_data_job(title, run, done)
        host = SimpleNamespace(rows=self.menu.show_rows, text=self.menu.show_text, notice=self.notice, confirm=self.confirm,
                               job=job, deleted=lambda: None, leave=self.menu.open)
        self.addon_pages = AddonPages(app, host)
        self.addon_pages.open()

    # -- Progress -----------------------------------------------------------------------------------------------

    def titles(self):
        """The games that have a library, as a sentence names them ("Surviving High School and Cause of Death")."""
        return ' and '.join(GAMES[game].TITLE for game in self.app.games_with_libraries())

    def back_up(self):
        """Back Up Progress: one file for both games (the first button), or a file for each."""
        scores = ', mini-game scores' if mini_games.offered() else ''
        self.ask = ('Back Up Progress', f'The saved games, Decision Trees{scores} and names of {self.titles()}: in one file, '
                    'or a file for each game?', ('Combined', 'Separate'),
                    (lambda: self.start_back_up(True), lambda: self.start_back_up(False)))

    def start_back_up(self, combined):
        import shutil
        import tempfile
        from datetime import datetime
        from .launcher import APP_NAME
        from .progress_bundle import write_bundle, write_set
        app = self.app

        def job(_):
            made, parts = [], {}
            folder = Path(tempfile.mkdtemp(prefix='shshd-backup-'))
            try:
                for game in app.games_with_libraries():
                    app.progress_text = GAMES[game].TITLE
                    with app.opened_library(game) as (library, state):
                        player = app.player_data(state)
                        if combined:
                            titles = {record['id']: record['titles'][0] for record in library.episodes}
                            parts[game] = folder / f'{game}.zip'
                            write_bundle(library.directory, game, player, titles, parts[game])
                        else:
                            made.append(app.back_up_progress(library, player)[0])
                if combined:
                    stamp = datetime.now().strftime('%Y-%m-%d %H%M%S')
                    target = app.backup_folder() / f'{APP_NAME} {stamp} (both games).zip'
                    write_set(target, parts)
                    made.append(target)
            finally:
                shutil.rmtree(folder, ignore_errors=True)
            return made

        def done(made):
            text = (f'Saved to {app.folder_text(made[0].parent)}, as ' + ' and '.join(f'"{path.stem}"' for path in made) + '.'
                    + app.goes_with_the_app(made[0]))
            if len(made) == 1 and app.can_copy_out(made[0]):
                self.ask = ('Progress Backed Up', text, ('OK', 'Save a Copy'), (None, lambda: app.copy_out(made[0])))
            else:
                self.notice('Progress Backed Up', text)
        app.start_data_job('Backing up progress', job, done)

    def backups(self):
        """Every backup in the backups folder (and the default one, when another was chosen), a game's or both
        games', newest first: [(file, manifest)]."""
        return self.find_backups()[0]

    def find_backups(self):
        """(`backups`, and those a newer version of the app made): progress_bundle.find_backups."""
        from .progress_bundle import find_backups, read_backup
        # (a game's own backup is restored in that game: ROADMAP 3.69)
        return find_backups(self.app.backup_folders(), read_backup, lambda manifest: not manifest.get('scope'))

    def backup_label(self, manifest):
        when = self.app.backup_when(manifest, short=True)
        games = manifest['games']
        if manifest.get('note'):
            return f'{when} ({manifest["note"]})'
        what = 'Both' if len(games) > 1 else SHORT_TITLES.get(games[0], games[0])   # (short: the row is one line)
        count = sum(manifest.get('saved', {}).values())
        return f'{when}: {what}, {count} save{"s" if count != 1 else ""}'

    restore_choices = {}

    def show_backups(self, picked=None):
        backups, newer = (self.app.newest_backups(found, picked) for found in self.find_backups())
        if not backups and not newer and self.app.file_picker is None:
            self.notice('No Backups', f'Back Up Progress makes one, in {self.app.folder_text(self.app.backup_folder())}.')
            return
        self.restore_choices = {f'restore:{index}': item for index, item in enumerate(backups)}
        rows = [(key, self.backup_label(manifest)) for key, (_, manifest) in self.restore_choices.items()]
        rows += self.app.newer_backup_rows(newer)
        self.menu.show_rows('data:restore', 'Restore Progress', rows, 'data:progress', **self.app.restore_page(rows))

    def restore_backup(self, key):
        """A backup's row: each game it holds that has a library here is backed up as it is now, then restored."""
        import shutil
        import tempfile
        from .application import ERRORS
        from .progress_bundle import bundle_options, check_bundle, newer_copies, restore_bundle, restored_player, set_member
        app = self.app
        path, manifest = self.restore_choices[key]
        have = app.games_with_libraries()
        held = [game for game in GAMES if game in manifest['games']]       # in the games' own order, SHS first
        games = [game for game in held if game in have]
        missing = [GAMES[game].TITLE for game in held if game not in have]
        if not games:
            self.notice('Nothing to Restore', f'This backup holds {" and ".join(missing)}, which has no library here. '
                        'Import the game first.')
            return
        titles = ' and '.join(GAMES[game].TITLE for game in games)
        current = self.values()

        def job(_):
            folder = Path(tempfile.mkdtemp(prefix='shshd-restore-'))
            results, options, failed = [], {}, None
            try:
                app.progress_text = 'Checking the backup...'
                bundles = {game: set_member(path, game, folder) for game in games}
                for game, bundle in bundles.items():
                    check_bundle(bundle, game)          # (every game's, before the first one's library changes: SYNC-18)
                for game, bundle in bundles.items():
                    app.progress_text = GAMES[game].TITLE
                    restored_options = bundle_options(bundle) or {}
                    with app.opened_library(game) as (library, state):
                        kept = {key: current[key] for key in restored_options if key in current}
                        app.back_up_progress(library, app.player_data(state), note='before restore', restoring=path,
                                             options=kept or None)
                        into = newer_copies(library.episodes)
                        restored, player = restore_bundle(library.directory, bundle, game, into)
                        app.restore_player(state, restored_player(restored, player))
                        here = {record['id'] for record in library.episodes} | set(into)
                    saved = [entry.get('id') for entry in restored.get('saved', ())]
                    results.append((game, sum(1 for key in saved if key in here), sum(1 for key in saved if key not in here)))
                    options.update(restored_options)
            except ERRORS as error:
                if not results:
                    raise
                logging.warning('Restore stopped at %s: %s', game, error)
                failed = f'{GAMES[game].TITLE} was not restored: {error}'
            finally:
                shutil.rmtree(folder, ignore_errors=True)
            return results, options, failed

        def done(result):
            from .menu import accepted_preferences
            results, options, failed = result
            accepted = accepted_preferences(options)
            if accepted:
                app.settings.set_preferences(accepted)
            lines = [f'{GAMES[game].TITLE}: {restored} saved game{"s" if restored != 1 else ""} restored'
                     + (f', {waiting} more for episodes it lacks' if waiting else '') + '.'
                     for game, restored, waiting in results]
            if missing:
                lines.append(f'{" and ".join(missing)} has no library here and was skipped.')
            if failed:
                lines.append(failed)
            self.notice('Restore Not Finished' if failed else 'Progress Restored', ' '.join(lines))

        when = app.backup_when(manifest)
        skipped = f' {" and ".join(missing)} has no library here and is skipped.' if missing else ''
        from .progress_bundle import partial
        if partial(manifest):
            # A sync's backup (one game's) holds only what the sync replaced: those episodes go back, the others stay.
            count = sum(manifest.get('saved', {}).values())
            text = (f'The {count} episode{"s" if count != 1 else ""} in the backup from {when} get their saved games and '
                    f'Decision Trees back, and {titles}\'s names go back to the backup\'s. Every other episode keeps its '
                    f'progress, and trophies and finished marks stay. The current progress is backed up first.{skipped}')
        else:
            scores = ', mini-game scores' if manifest.get('mini_games') else ''
            text = (f'The saved games, Decision Trees{scores} and names of {titles} will be replaced by the backup\'s from '
                    f'{when}. The current progress is backed up first.{skipped}')
        self.confirm('Restore Progress?', text, 'Restore', lambda: app.start_data_job('Restoring progress', job, done))

    def reset_names(self):
        def done(results):
            self.notice('Names Reset', f'{self.titles()} will ask for the names and choices again.')
        self.confirm('Reset Names & Choices?', f'The names you typed in {self.titles()}, and the choices a translated '
                     'game remembers between its episodes (its setup answers, earlier decisions), will be forgotten: new '
                     'games ask for them again (or take their defaults). Saved games keep what they were saved with.',
                     'Reset',
                     lambda: self.each('Resetting names', lambda library, state: self.app.reset_names(state), done))

    def delete_saves(self):
        def done(results):
            self.notice('Saves Deleted', ' '.join(message for _, (_, message) in results))
        self.confirm('Delete All Saves?', f'Every saved game of {self.titles()} will be deleted, with the Decision '
                     'Trees\' saved scenes, the finished marks, the trophies and the lines read. Episodes, names, '
                     'favorites and settings stay.', 'Delete',
                     lambda: self.each('Deleting saves', lambda library, state: self.app.delete_all_saves(library, state),
                                       done))

    def confirm_delete(self, games):
        """Delete a library (or both): asked twice, as each game's own Delete Library is."""
        from .application import remove_library
        titles = ' and '.join(GAMES[game].TITLE for game in games)
        which = 'both libraries' if len(games) > 1 else 'its library'

        def delete():
            # What earlier jobs left cached of these libraries (a preview's fonts from a library's fonts/ folder stay
            # open while cached) goes first, as letting a library go does.
            import gc
            from . import episode_thumbnails
            episode_thumbnails.release_game_caches()
            gc.collect()
            left = sum(remove_library(self.app.library_path(game)) for game in games)
            self.notice('Libraries Deleted' if len(games) > 1 else 'Library Deleted',
                        f'The {"libraries" if len(games) > 1 else "library"} of {titles} '
                        f'{"were" if len(games) > 1 else "was"} deleted.'
                        + (f' {left} files were in use and stay in their folder.' if left else ''))

        self.confirm('Delete Both Libraries?' if len(games) > 1 else 'Delete Library?',
                     f'Everything {titles} keep{"" if len(games) > 1 else "s"} in this app will be deleted: episodes, '
                     f'saved games, Decision Trees, names, previews and HD art. The files you imported from stay where '
                     f'they are. Back Up Progress first to keep your saves.', 'Delete',
                     lambda: self.confirm('Delete Everything?', f'This cannot be undone. To play {titles} again, import '
                                          f'{"their" if len(games) > 1 else "its"} files again.', 'Delete', delete))

    def step_back(self):
        """Escape / Back: close the window (pressing its first button when that one only declines: "Which Game?"'s Skip
        still adds the rest), else go up a page; False once past the list (Options is left)."""
        if self.ask is not None:
            self.ask_escape()
            return True
        return not self.menu.back()

    def set_volume(self, which, value):
        self.set('music_volume' if which == 'music' else 'sound_volume', round(min(1., max(0., value)) * 100))

    # -- input -------------------------------------------------------------------------------------------------

    def event(self, event, point):
        """A window event (`point`: the pointer in frame points, or None)."""
        if self.ask is not None:
            return self.ask_event(event, point)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.menu.state.focus = None                # the pointer takes over from the keys
            self.pressed = next((command for rect, command in reversed(self.buttons) if rect.collidepoint(point)), None)
            area = self.menu.scroll_area
            if self.pressed is not None and self.pressed[0] == 'pause_slider':
                self.drag = ('slider', self.pressed[1])
                self.set_volume(self.pressed[1], (point[0] - SLIDER[0]) / SLIDER[1])
            elif area is not None and area.collidepoint(point):
                # A scrolling page (a text page, or rows too many for the frame): the press scrolls once it moves,
                # else it is a tap on what it began on.
                self.drag = scroll_press(self.menu.state, point[1])[:4]
                if self.drag[3]:
                    self.pressed = None             # (a press that caught a glide taps nothing)
        elif event.type == pygame.MOUSEMOTION and self.drag is not None:
            if self.drag[0] == 'slider':
                self.set_volume(self.drag[1], (point[0] - SLIDER[0]) / SLIDER[1])
            else:
                self.drag = drag_scroll(self.menu.state, self.drag, point[1])
                if self.drag[3]:
                    self.pressed = None             # (a scroll: nothing it began on is pressed)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            pressed, drag, self.pressed, self.drag = self.pressed, self.drag, None, None
            scroll_release(self.menu.state, drag)
            tapped = drag is None or (drag[0] == 'scroll' and not drag[3])
            if (pressed is not None and tapped and pressed[0] != 'pause_scroll'
                    and any(rect.collidepoint(point) and command == pressed for rect, command in self.buttons)):
                self.app._click_sound()
                self.activate(pressed)
        elif event.type == pygame.MOUSEWHEEL:
            state = self.menu.state
            state.scroll = min(state.max_scroll, max(0., state.scroll - event.y * 40))
        elif event.type == pygame.KEYDOWN:
            command = self.menu.key(event.key)
            if command is not None and command[0] == 'pause_volume':
                self.set_volume(command[1], self.settings()[command[1] + '_volume'] + command[2])
            elif command is not None:
                self.activate(command)
        return True

    # A window's first button when it only declines: what Escape (a controller's B) presses.
    DECLINES = ('No', 'OK', 'Skip', 'Cancel')

    def ask_escape(self):
        """Escape on a window: closed, its first button pressed when that one only declines."""
        title, text, labels, actions = self.ask
        self.ask = None
        if labels and labels[0] in self.DECLINES and actions[0] is not None:
            self.app._click_sound()
            actions[0]()

    def ask_focused(self):
        """The window button the arrow keys have highlighted (an index), or None."""
        ask, index = self.ask_focus
        return index if ask is self.ask and self.ask is not None else None

    def ask_event(self, event, point):
        """The window's buttons. The arrows (a controller's D-pad) move a highlight between them and Enter (confirm)
        presses it; with nothing highlighted Enter highlights the first, or presses a window's only button
        (ROADMAP 3.74: Enter pressed the first, so a key could never press the second; 2026-12-17). Escape closes it
        and presses the first only when that one just declines (No, OK, Skip)."""
        title, text, labels, actions = self.ask
        chosen, focus = None, self.ask_focused()
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if focus is not None:
                chosen = focus
            elif len(labels) == 1:
                chosen = 0
            else:
                self.ask_focus = (self.ask, 0)
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.ask_escape()
            return True
        elif event.type == pygame.KEYDOWN and focus_step(event.key) is not None and labels:
            step = focus_step(event.key)
            self.ask_focus = (self.ask, (0 if step > 0 else len(labels) - 1) if focus is None
                              else max(0, min(len(labels) - 1, focus + step)))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.pressed = next((command for rect, command in self.buttons if rect.collidepoint(point)), None)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            pressed, self.pressed = self.pressed, None
            hit = next((command for rect, command in self.buttons if rect.collidepoint(point)), None)
            if hit is not None and hit == pressed:
                chosen = hit[1]
        if chosen is not None:
            self.ask = None
            self.app._click_sound()
            if actions[chosen] is not None:
                actions[chosen]()
        return True


class ChooserList:
    """An episode list of the chooser's Episodes page (owner, 2026-10-30): one game's own list (desktop_episode_list_hd,
    its rows and tick boxes) on the app's card over the kiwi, its library opened for it; no game menu opens."""

    def __init__(self, app, kind, game, card, *, missing=None):
        """`missing`: instead of a Data Management list, the chooser's list of an add-on game whose add-on is missing
        (game_chooser.missing_games' entry): its episodes, each locked (owner, 2026-11-28)."""
        from .application import EPISODE_CHOICES
        from .content import ContentLibrary
        from .desktop_episode_list_hd import EpisodeChoice
        from .episode_picker import PickerModel
        from .menu import MenuState
        self.app, self.kind, self.game, self.missing = app, kind, game, missing
        self.library = ContentLibrary(app.library_path(game), remember_checks=True)
        # (Story UI reaches this copy too: its list takes the skin with Everywhere, as the open library's menus do)
        self.library.ch_dialogue = getattr(getattr(app, 'state', None), 'ch_dialogue', 'auto')
        try:
            state = MenuState(self.library, shared=app.settings)
            ids = set(missing['records']) if missing is not None else None
            keep = (lambda record: record['id'] in ids) if ids is not None else None
            self.allowed = ids if ids is not None else app.choice_allowed(kind, self.library)
            if game == 'cod':
                model = PickerModel(self.library, keep=keep)
            else:                                       # as Application.ensure_picker builds SHS's
                from .desktop_menu import MenuRenderer
                strings = MenuRenderer(self.library).strings
                model = PickerModel(self.library, mega_label=strings[82], novel_label=strings[302],
                                    title_language=state.title_language, keep=keep)
            self.picker = app.picker_classes(self.library)[1](self.library, model, lambda record: None)
            self.picker.card = card
            self.picker.show_restore = False
            self.picker.enter(None)
            if missing is not None:
                self.picker.locked = {record['id']: self.needs(record) for record in model.records}
                self.picker.locked_title = missing['short']
            else:
                title, verb = EPISODE_CHOICES[kind][:2]
                self.picker.choosing = EpisodeChoice(title, verb, self.allowed)
        except Exception:
            self.library.close()
            raise

    def needs(self, record):
        """What a locked episode says when tapped: the add-on it needs, by id and revision."""
        try:
            needed = ', '.join(f'"{addon}" (revision {revision})' for addon, revision in
                               self.library.episode_requires(record)) or 'its add-on'
        except Exception:
            needed = 'its add-on'
        return (f'{self.missing["title"]} needs {needed}, which isn\'t in this library. Add it with Add Content, '
                'below, to play this game.')

    def close(self):
        from . import episode_thumbnails
        self.library.close()
        episode_thumbnails.release_game_caches()        # its menus' art and fonts go with it


class MissingList:
    """Data Management's Missing Episodes in the chooser (owner, 2026-12-31; ROADMAP 3.90, episode_sets.py): every game's, SHS's
    and CoD's own and those of each add-on game the chooser has, each set named with its game. `picker` is None with none
    missing. Back returns to the Episodes page."""

    missing, kind, picker = None, 'missing', None

    def __init__(self, app, card):
        from .content import ContentLibrary
        from .episode_sets import MissingModel, missing
        from .game_chooser import library_games
        self.libraries, found = [], []
        try:
            for base in app.games_with_libraries():
                library = ContentLibrary(app.library_path(base), remember_checks=True)
                self.libraries.append(library)
                library.ch_dialogue = getattr(getattr(app, 'state', None), 'ch_dialogue', 'auto')
                games = [(base, SHORT_TITLES[base])] + [(game['key'], game['short']) for game in library_games(library)
                                                        if game['count'] and not game.get('missing')]
                found += [(short, groups) for key, short in games if (groups := missing(library.episodes, key))]
            if found:
                first = self.libraries[0]
                self.picker = app.picker_classes(first)[1](first, MissingModel(found, first), lambda record: None)
                self.picker.card = card
                self.picker.show_missing()
        except Exception:
            self.close()
            raise

    def close(self):
        from . import episode_thumbnails
        for library in self.libraries:
            library.close()
        episode_thumbnails.release_game_caches()


class AllEpisodesList:
    """The chooser's All Episodes (ROADMAP 3.68; owner, 2026-12-09; all_episodes.py): every game's episodes in one list on
    the app's card, SHS's and CoD's libraries opened for it as ChooserList opens one. Its sort button offers Reading Order,
    Release Date, By Game, A-Z and Favorites (remembered: AppSettings.all_episodes_sort); a tap opens the episode in its game as that
    game's picker would (Application.open_from_all_episodes). Back returns to the chooser."""

    missing = None                      # (ChooserList's: never a missing game's list)
    kind = 'all'

    def __init__(self, app, card):
        from .all_episodes import SHORT, AllEpisodesModel, Source, own_dates, own_reading
        from .content import MANIFEST_LOST, ContentError, ContentLibrary
        from .episode_picker import PickerModel
        from .episode_sorting import BY_GAME
        from .game_chooser import addon_packs, air_dates, episode_groups, game_list_rows, is_addon_episode, library_games
        from .menu import MenuState
        self.app = app
        self.libraries, self.states, sources, unread, repaired = {}, {}, [], [], []
        try:
            for base in ('shs', 'cod'):
                path = app.library_path(base)
                if not (path / 'library.json').is_file():
                    continue
                try:
                    library = self.libraries[base] = ContentLibrary(path, remember_checks=True)
                    state = self.states[base] = MenuState(library, shared=app.settings)
                except (ContentError, OSError, ValueError) as error:
                    # (one game that can't be opened just now: the other's episodes are listed all the same)
                    logging.warning('All Episodes: %s not listed: %s', base, error)
                    if base in self.libraries:
                        self.libraries.pop(base).close()
                    unread.append((GAMES[base].TITLE, error))
                    continue
                if library.repaired:
                    repaired.append(f'{GAMES[base].TITLE}: {library.repaired}')
                library.ch_dialogue = getattr(getattr(app, 'state', None), 'ch_dialogue', 'auto')
                packs = addon_packs(base)
                own = (lambda packs: lambda record: not is_addon_episode(record, packs))(packs)
                if base == 'cod':
                    model = PickerModel(library, keep=own)
                else:                                   # (as Application.ensure_picker builds SHS's)
                    from .desktop_menu import MenuRenderer
                    strings = MenuRenderer(library).strings
                    model = PickerModel(library, mega_label=strings[82], novel_label=strings[302],
                                        title_language=state.title_language, keep=own)
                sources.append(Source(base, GAMES[base].TITLE, SHORT[base], model, own_dates(base, model.records),
                                      own_reading(base, model.records, model.mega_label)))
            for base, library in self.libraries.items():
                for game in library_games(library):
                    packs, sub = game['packs'], game['sub']
                    groups = episode_groups(base, packs)
                    keep = (lambda packs: lambda record: record.get('pack_id') in packs)(packs)
                    grid = (lambda sub, groups: lambda rows: game_list_rows(rows, sub, groups=groups))(sub, groups)
                    model = PickerModel(library, keep=keep, grid=grid, airdates=air_dates(base, packs, library.episodes),
                                        title_language=self.states[base].title_language)
                    if model.records:
                        sources.append(Source(game['key'], game['title'], game['short'], model, model.airdates))
            if not sources:
                raise unread[0][1] if unread else OSError('No game is set up yet.')
            if unread:
                title, error = unread[0]
                app.message = (f'{title}: {error}' if str(error) == MANIFEST_LOST else
                               f"{title} can't be opened right now, so its episodes aren't listed.")
            elif repaired:
                app.message = ' '.join(repaired)
            self.sources = sources
            first = next(iter(self.libraries.values()))
            for source in sources:          # (an info card's Last played and Lines seen, as the game's own list binds them)
                base = source.key.split('/')[0]
                library, state = self.libraries[base], self.states[base]
                source.model.played_times = (lambda library, state: lambda: app.played_times(library, state))(library, state)
                source.model.read_lines = (lambda state: lambda: getattr(state, 'read_lines', None) or {})(state)
            starred = set().union(*(app.favorite_ids(library, self.states[base]) for base, library in self.libraries.items()))
            self.model = AllEpisodesModel(sources, first, getattr(app.settings, 'all_episodes_sort', None) or BY_GAME,
                                          starred=starred)
            self.picker = app.picker_classes(first)[1](first, self.model, lambda record: None)
            self.picker.card = card
            self.picker.show_restore = False
            self.picker.enter(None)
            self.refresh()
        except Exception:
            self.close()
            raise

    def refresh(self):
        """The rows' play icons, finished marks, trophies and read shares, every game's."""
        app, picker = self.app, self.picker
        picker.saved, picker.finished, picker.trophies, picker.favorites, lines = set(), set(), set(), set(), {}
        for base, library in self.libraries.items():
            state = self.states[base]
            # (only the library's own: a save can outlive its episode, replaced by a newer copy, as the g54's CoD held;
            # resume_path looks its record up, and the game's own list asks only about the episodes it holds)
            held = {record['id'] for record in library.episodes}
            picker.saved |= {i for i in app.saved_episodes(library) & held if state.resume_path(i)}
            picker.finished |= app.finished_ids(library, state)
            picker.trophies |= app.trophy_ids(library, state)
            picker.favorites |= app.favorite_ids(library, state)
            lines.update(getattr(state, 'read_lines', None) or {})
        picker.eligible = frozenset()
        picker.show_trophies = 'earned'
        picker.read_lines = lines

    def star(self, record_id):
        """A star tapped (ROADMAP 3.84): kept in the episode's own library at once."""
        base = self.model.game(record_id).split('/')[0]
        state, picker = self.states[base], self.picker
        self.app.star(state, record_id, record_id not in picker.favorites)
        self.app._attempt(state.persist)
        picker.favorites = set().union(*(self.app.favorite_ids(library, self.states[key])
                                         for key, library in self.libraries.items()))

    def set_sort(self, sort):
        """The list in another sort, remembered; scrolled to its top."""
        from .all_episodes import AllEpisodesModel
        self.model = AllEpisodesModel(self.sources, self.model.library, sort, starred=self.picker.favorites)
        picker = self.picker
        picker.model, picker.alert, picker.scroll_y = self.model, None, 0
        picker.expanded = {row.key for row in self.model.rows}
        try:
            self.app.settings.set_all_episodes_sort(self.model.sort)
        except (OSError, ValueError, AttributeError):
            pass

    def close(self):
        from . import episode_thumbnails
        for library in getattr(self, 'libraries', {}).values():
            library.close()
        self.libraries = {}
        episode_thumbnails.release_game_caches()


def busy_shown(app):
    """Whether the app's busy card is up (Application.busy_shown: a round about to open has none at first)."""
    shown = getattr(app, 'busy_shown', None)
    return shown() if shown is not None else app.busy


class ScrollList:
    """A card's list that scrolls up and down under a drag (gliding on touch hosts), the wheel or a controller's highlight."""

    def __init__(self):
        from . import momentum
        self.at, self.most, self.area, self.drag, self.fling = 0., 0., None, None, momentum.Fling()

    def lay(self, area, height):
        """Each frame: the list's rectangle (frame points) and its whole height."""
        self.area, self.most = area, max(0., height - area.height)
        values = self.fling.step(self.at)
        if values is not None:
            self.at = values[0]
        self.at = min(self.most, max(0., self.at))
        if values is not None:
            self.fling.settled(self.at)

    def reveal(self, top, height):
        """Scroll as far as shows `height` points from `top` of the list."""
        self.fling.stop()
        self.at = min(self.most, max(0., min(top, max(self.at, top + height - self.area.height))))

    def down(self, point):
        """A press: True if it only caught a glide (no tap)."""
        self.drag = None
        if self.area is None or not self.area.collidepoint(point):
            return False
        caught = self.fling.stop()
        self.drag = dict(start=point[1], last=point[1], sliding=False, caught=caught)
        return caught

    def move(self, point):
        """A drag: True once it scrolls the list."""
        drag = self.drag
        if drag is None:
            return False
        if not drag['sliding'] and abs(point[1] - drag['start']) > ROW_DRAG_THRESHOLD and self.most:
            drag['sliding'] = True
        if drag['sliding']:
            self.at = min(self.most, max(0., self.at - (point[1] - drag['last'])))
            self.fling.track(self.at)
        drag['last'] = point[1]
        return drag['sliding']

    def up(self):
        """The release: True if the press scrolled the list or caught its glide (no tap)."""
        drag, self.drag = self.drag, None
        if drag is None:
            return False
        if drag['sliding']:
            self.fling.release()
        return drag['sliding'] or drag['caught']

    def wheel(self, dy):
        self.fling.stop()
        self.at = min(self.most, max(0., self.at - dy * 40))

    def bar(self, card, layer):
        """The scroll bar, as the file browser's."""
        if self.most:
            track = self.area.height - 16
            thumb = max(40., track * self.area.height / (self.area.height + self.most))
            y = self.area.top + 8 + (track - thumb) * self.at / self.most
            card.rect(layer, (150, 160, 178), (self.area.right - 10, y, 5, thumb), 3)


class AppScreens:
    """Draws APP_SCREENS and their cards into an HD canvas; `buttons` are [(rect in frame points, command)]."""

    choice = None                       # the chooser's open episode list (ChooserList), on screen 'choice'

    def open_choice(self, kind, game):
        """The chooser's Episodes page: `game`'s list to choose from (a game with none to offer says so instead)."""
        from .application import EPISODE_CHOICES
        from .content import ContentError
        try:
            choice = ChooserList(self.app, kind, game, self.card)
        except (ContentError, OSError) as error:
            self.options.notice('Cannot Open', str(error))
            return
        if not choice.allowed:
            choice.close()
            self.options.notice(*EPISODE_CHOICES[kind][2])
            return
        self.choice = choice
        self.app.show('choice')

    def open_absent(self):
        """Data Management's Missing Episodes: every game's, in one list; Back returns to the Episodes page."""
        from .content import ContentError
        from .episode_sets import NONE_TEXT, NONE_TITLE
        try:
            choice = MissingList(self.app, self.card)
        except (ContentError, OSError) as error:
            self.options.notice('Cannot Open', str(error))
            return
        if choice.picker is None:
            choice.close()
            self.options.notice(NONE_TITLE, NONE_TEXT)
            return
        self.choice = choice
        self.app.show('choice')

    def open_all_episodes(self):
        """The chooser's All Episodes (ROADMAP 3.68): every game's episodes in one list; Back returns to the chooser."""
        from .content import ContentError
        try:
            choice = AllEpisodesList(self.app, self.card)
        except (ContentError, OSError) as error:
            self.app.message = str(error)           # (on the chooser: Options' notice would wait unseen on its page)
            return
        self.choice = choice
        self.app.show('choice')

    def open_missing(self, key):
        """The chooser's list of an add-on game whose add-on is missing (owner, 2026-11-28; C2_DECISIONS.md second pass
        2a): its episodes, locked; Back returns to the chooser."""
        from .content import ContentError
        from .game_chooser import split
        base = split(key)[0] if split(key) else None
        game = next((g for g in self.app.chooser_games(base) if g['key'] == key and g.get('missing')), None) if base else None
        if game is None:
            return
        try:
            choice = ChooserList(self.app, None, base, self.card, missing=game)
        except (ContentError, OSError) as error:
            self.app.message = str(error)
            return
        self.choice = choice
        self.app.show('choice')

    def leave_choice(self, ask=None):
        """Back to the chooser's Episodes page (with `ask` there: the action's question, or its notice); from a missing
        game's list, back to the chooser itself."""
        choice, self.choice = self.choice, None
        if choice is not None:
            choice.close()
        if choice is not None and (choice.missing is not None or choice.kind == 'all'):
            self.app.history = []
            self.app.show('games', remember=False)
            return
        self.options.next_screen, self.options.next_ask = 'data:episodes', ask
        self.app.history = ['games']
        self.app.show('options', remember=False)

    def choice_event(self, event):
        """The list's input, as the app's picker takes it: taps and drags, the wheel, keys; Back and the verb."""
        app, picker = self.app, self.choice.picker
        command = None
        if hasattr(picker, 'search_event') and picker.search_event(event):
            return True
        if event.type == pygame.KEYDOWN:
            command = picker.key(event.key)
        elif event.type == pygame.MOUSEWHEEL:
            picker.wheel(event.x, event.y, app.picker_point(pygame.mouse.get_pos()))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            picker.pointer_down(app.picker_point(event.pos))
        elif event.type == pygame.MOUSEMOTION and event.buttons[0]:
            picker.pointer_move(app.picker_point(event.pos))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            command = picker.pointer_up(app.picker_point(event.pos))
        if command == ('back',) and picker.alert is not None and self.choice.kind == 'all':
            picker.alert = None                         # (the sort menu's back button)
        elif command == ('back',) and getattr(picker, 'search', None) is not None:
            app._click_sound()
            picker.close_search()
        elif command == ('back',):
            app._click_sound()
            self.leave_choice()
        elif command is not None and self.choice.kind == 'all':
            self.all_episodes_command(command)
        elif command is not None and command[0] in ('locked', 'tile') and picker.locked and command[1] in picker.locked:
            # (Enter on a locked row, a controller's confirm, says what it needs as a tap does: ROADMAP 3.74)
            app._click_sound()
            app.message = picker.locked.get(command[1], '')
        elif command == ('act',) and self.choice.kind == 'missing':
            app._click_sound()
            app.command(('browse', 'episodes', app.SORT_CONTENT))       # Add Content: each file to its game's library
        elif command == ('act',) and self.choice.missing is not None:
            app._click_sound()
            app.command(('browse', 'episodes', self.choice.game))   # Add Content: into that game's library (import_paths)
        elif command == ('act',) and picker.choosing.chosen:
            app._click_sound()
            self.choice_act()
        return True

    def all_episodes_command(self, command):
        """All Episodes' sort button and menu, and a tap on an episode: its game opens and the episode with it, as that
        game's picker opens one (Application.open_from_all_episodes)."""
        from .desktop_episode_list_hd import SortMenu
        app, choice = self.app, self.choice
        picker, kind = choice.picker, command[0]
        if kind == 'sort_menu':
            app._click_sound()
            picker.alert = SortMenu(choice.model.sort, choice.model.sorts)
        elif kind == 'sort':
            app._click_sound()
            choice.set_sort(command[1])
        elif kind in ('search', 'search_close', 'search_key'):
            app._click_sound()
            app.search_command(command)
        elif kind == 'dismiss':
            picker.close_alert()
        elif kind == 'info' and command[1] in choice.model.by_id:
            app._click_sound()
            picker.alert, picker.alert_focus = choice.model.info(choice.model.by_id[command[1]]), None
        elif kind == 'episode_rounds' and command[1] in choice.model.by_id:
            app._click_sound()
            self.open_rounds(command[1], picker.alert)
        elif kind == 'play_replay':
            app._click_sound()
            record_id = self.rounds_open
            app.start_replay(*command[1:], origin=dict(key=None, game=choice.model.game(record_id), record=record_id))
        elif kind == 'star' and command[1] in choice.model.by_id:
            app._click_sound()
            choice.star(command[1])
        elif kind == 'tile' and command[1] in choice.model.by_id:
            app._click_sound()
            game, record_id = choice.model.game(command[1]), command[1]
            self.choice = None
            choice.close()
            app.open_from_all_episodes(game, record_id)

    rounds_open = None                  # the episode whose mini-games are over All Episodes (its library id)

    def open_rounds(self, record_id, under=None):
        """All Episodes' info card's Mini-Games: the episode's rounds on a card over the list."""
        choice = self.choice
        base, record = choice.model.game(record_id).split('/')[0], choice.model.by_id[record_id]
        self.rounds_open = record_id
        choice.picker.alert = self.app.rounds_card(choice.libraries[base], choice.states[base], base, record,
                                                   under or choice.model.info(record), choice.picker.card)

    def choice_act(self):
        """The list's verb: back on the Episodes page, Delete and Reset ask there first; the job opens the library for
        itself, and its notice shows there."""
        from .application import EPISODE_CHOICES
        app, choice = self.app, self.choice
        kind, game, chosen = choice.kind, choice.game, set(choice.picker.choosing.chosen)
        count = f'{len(chosen)} episode{"s" if len(chosen) != 1 else ""}'

        def run():
            def job(_):
                with app.opened_library(game) as (library, state):
                    return getattr(app, kind)(library, chosen)
            if kind == 'export_episodes':
                from .desktop_addons import export_offer

                def export_job(_):
                    with app.opened_library(game) as (library, state):
                        return app.export_episodes(library, chosen), app.addons_needed(library, chosen)

                def library_job(job_title, work, done):
                    def run_it(_):
                        with app.opened_library(game) as (library, state):
                            return work(library)
                    app.start_data_job(job_title, run_it, done)
                options = self.options
                host = SimpleNamespace(notice=options.notice, confirm=options.confirm)
                app.start_data_job(EPISODE_CHOICES[kind][3], export_job, lambda result: export_offer(app, host, result, library_job))
                return
            app.start_data_job(EPISODE_CHOICES[kind][3], job, lambda result: self.options.notice(*result))
        title = GAMES[game].TITLE
        if kind == 'delete_episodes':
            ask = ('Delete Episodes?', f'{count} will be deleted from {title}, with their saved games and Decision '
                   'Trees. Add Content brings one back from its file.', ('No', 'Delete'), (None, run))
        elif kind == 'reset_trees':
            ask = ('Reset Decision Tree?', f'The Decision Tree of {count} will be cleared, with its saved scenes. Saved '
                   'games stay.', ('No', 'Reset'), (None, run))
        else:
            ask = None
        self.leave_choice(ask)
        if ask is None:
            run()

    def draw_choice(self, app, layer):
        picker = self.choice.picker
        if getattr(picker, 'grows', False):
            # The chooser's frame, and clear of a phone's bars, as the game's own list (Application.render_picker).
            picker.height = self.height
            if hasattr(app, 'menu_top_pad'):
                picker.top_pad, picker.bottom_pad = app.menu_top_pad(self.height), app.menu_bottom_pad(self.height)
        picker.under = self.flat
        drawn = picker.draw(backdrop=False)
        if drawn.get_size() == layer.get_size():
            return drawn            # (the page's layer itself: a second full-screen blend cost the g54 ~6 ms a frame)
        layer.fill((0, 0, 0, 0))    # (clear_layer leaves it to this)
        layer.blit(drawn, (0, 0))

    def __init__(self, app=None):
        self.card = AppCard()
        self.buttons = []
        self.icons = {}                 # game -> (library.json's stamp, its app icon at GAME_ICON, or None)
        self.tile_icons = {}            # (chooser key, size) -> (its picture's bytes, the rounded icon, or None)
        self.last = None                # (screen, its last canvas without cards)
        self.last_view = ()             # the Mini-Games page `last` shows (minigame_view)
        self.slide = None               # (direction, previous canvas, start ms)
        self.options = AppOptions(app) if app is not None else None
        self.app = app

    @staticmethod
    def handles(app):
        """Whether the app's screen is one of these: APP_SCREENS, Options with no library open (the chooser's), and
        the file browser (in either dress)."""
        return (app.screen in APP_SCREENS or app.screen in ('browser', 'choice')
                or (app.screen == 'options' and app.library is None))

    browser_scroll = 0.0                # the file list's scroll, in points
    browser_folder = None               # the folder it was scrolled in (a new one starts at the top)
    browser_area = None                 # the list's rectangle (points), for scrolling

    # -- the frame --------------------------------------------------------------------------------------------

    # shshd-runtime (General's Aspect Ratio, owner 2026-11-12): the screens are drawn at the menu frame's height
    # (Application.menu_frame): the gradient fills it, HD's 768 x 1024 composition (the kiwi above its card) is centred
    # in it, `dy` points down, and the tall cards (the file browser, Options' text pages) run its height, showing more.
    height = FRAME[1]
    dy = 0
    lift = 0            # points a page with a long list goes up by in a taller frame, the kiwi with it (draw_minigames)
    lift_from = 0       # the page before's, while the two slide

    @property
    def kiwi_top(self):
        return self.dy - self.lift + KIWI_Y

    @lru_cache(maxsize=4)
    def backdrop(self, height=FRAME[1], kiwi=True):
        """The dark gradient with the kiwi at the top: it stays put under every page (a tall card covers it). Without
        it under All Episodes, whose card is the game lists' and starts above the kiwi's top (iPad, 2026-12-11: the
        kiwi's top showed over the card's edge, faded by it)."""
        size = (FRAME[0] * S, round(height * S))
        surface = pygame.Surface(size)
        top, bottom = BACKDROP
        for y in range(size[1]):
            f = y / (size[1] - 1)
            surface.fill(tuple(round(a + (b - a) * f) for a, b in zip(top, bottom)), (0, y, size[0], 1))
        if kiwi:
            icon = icon_surface(KIWI * S)
            surface.blit(icon, ((size[0] - icon.get_width()) // 2, round((KIWI_Y + (height - FRAME[1]) / 2) * S)))
        return surface

    # What a frame is drawn on, kept: a new frame-sized picture each frame was 8 to 13 ms of a page standing still at 2x, and
    # 4.85 ms of All Episodes' on the g54 (audit speed I-4). A host's own backend makes and copies them for nothing.
    _canvas = None
    _layers = ()
    flat = None         # All Episodes standing still: the backdrop its list draws itself on, with no layer of its own

    def lies_flat(self, screen):
        """Whether the page is a list that no slide shows, now or in this frame: it's drawn right on the backdrop."""
        picker = getattr(getattr(self, 'choice', None), 'picker', None)
        return (screen == 'choice' and self.slide is None and self.last is not None and self.last[0] == screen
                and hasattr(picker, 'flat_layer') and not pygame.native())

    def last_layer(self):
        """The last page's own layer, for the slide it leaves by: a list drawn flat draws itself once more, on a clear one."""
        picker = self.last[2] if len(self.last) > 2 else None
        if picker is None:
            return self.last[1]
        picker.under = None
        return picker.draw(backdrop=False)

    def frame_canvas(self, backdrop):
        """The frame's canvas with `backdrop` (which is opaque) on it."""
        if pygame.native():
            return backdrop.copy()
        if self._canvas is None or self._canvas.get_size() != backdrop.get_size():
            self._canvas = pygame.Surface(backdrop.get_size())
        self._canvas.blit(backdrop, (0, 0))
        return self._canvas

    def clear_layer(self, size, screen):
        """A clear layer for the page: one of those kept that no slide still shows. (A list hands on its own: not cleared for
        it; the Mini-Games page keeps the one it's given.)"""
        if pygame.native() or screen == 'minigames':
            return pygame.Surface(size, pygame.SRCALPHA)
        shown = [self.slide[1]] if self.slide is not None else []
        if self.last is not None and self.last[0] != screen:
            shown.append(self.last[1])
        self._layers = tuple(layer for layer in self._layers if layer.get_size() == size)
        layer = next((layer for layer in self._layers if not any(layer is other for other in shown)), None)
        if layer is None:
            layer = pygame.Surface(size, pygame.SRCALPHA)
            self._layers += (layer,)
        elif screen != 'choice':
            layer.fill((0, 0, 0, 0))
        return layer

    def let_go(self):
        """Another kind of screen is up: the next page comes afresh, and the frame-sized pictures go."""
        self.last = self.slide = self._canvas = None
        self._layers = ()

    def draw(self, app):
        """The screen and, over it, a busy / message / update card; returns the canvas."""
        self.card.pressed = app.pressed
        self.buttons = []
        screen = app.screen
        self.height = app.menu_frame()[1] if hasattr(app, 'menu_frame') else FRAME[1]
        self.dy = (self.height - FRAME[1]) / 2
        if self.options is not None:
            self.options.menu.frame_height = self.height
            if hasattr(app, 'menu_top_pad'):
                # (its text pages keep clear of a phone's status and navigation bars: HdPauseMenu.text_page)
                self.options.menu.top_pad = app.menu_top_pad(self.height)
                self.options.menu.bottom_pad = app.menu_bottom_pad(self.height)
        if screen == 'options' and (self.last is None or self.last[0] != 'options'):
            self.options.enter()                        # Options opens on its list (or the page asked for)
        # The pages are drawn on a clear layer over a backdrop that stays put (owner, 2026-10-30): the gradient with the
        # kiwi, which only a card over it hides; a library's browser has its game's main menu there instead.
        self.flat = self.backdrop(self.height, False) if self.lies_flat(screen) else None
        canvas = self.flat or ((self.game_backdrop(app) if screen == 'browser' else None)
                               or self.frame_canvas(self.backdrop(self.height, screen != 'choice')))
        if canvas.get_height() < round(self.height * S):
            # (A game's main menu still drawn at 3:4 behind the browser: centred on the gradient.)
            whole = self.frame_canvas(self.backdrop(self.height))
            whole.blit(canvas, (0, round(self.dy * S)))
            canvas = whole
        layer = self.clear_layer(canvas.get_size(), screen)
        lifted, self.lift = self.lift, 0
        self.row_area = None                            # (draw_games sets it while the chooser shows)
        if screen == 'games' and (self.last is None or self.last[0] != 'games'):
            # (the chooser opened: its row from the start, where the game played last now is, after SHS and CoD)
            self.row_x = 0.
            self._row_fling().stop()
        drawn = getattr(self, 'draw_' + screen)(app, layer)
        if screen in ('choice', 'minigames') and drawn is not None:
            layer = drawn           # (a list's own clear layer, as draw_choice hands it on: All Episodes, owner 2026-12-09)
        now = time.monotonic() * 1000
        view, last_view = self.minigame_view if screen == 'minigames' else (), self.last_view
        self.last_view = view
        if self.last is not None and (self.last[0] != screen or view != last_view):
            # (Mini-Games' own pages slide too, on going in and back on coming out: owner, 2026-12-30)
            direction = (getattr(app, 'transition_direction', 1) if self.last[0] != screen
                         else 1 if len(view) > len(last_view) else -1)
            self.slide = (direction, self.last_layer(), now)
            self.lift_from = lifted
        flat = self.flat is not None and drawn is not None      # (`drawn`: the whole picture, backdrop and all)
        self.last = (screen, layer, self.choice.picker) if flat else (screen, layer)
        if flat:
            canvas = layer
        elif self.flat is not None:
            canvas = self.frame_canvas(self.flat)               # (never drawn on: it's kept)
        progress = 1.
        if self.slide is not None and not ui_motion.reduced():
            progress = ease_in_out(min(1., (now - self.slide[2]) / SLIDE_MS))
        lift = self.lift_from + (self.lift - self.lift_from) * progress
        if lift and screen not in ('browser', 'choice'):
            self.lift_kiwi(canvas, lift)            # (up with a lifted page, and back down as it's left)
        if self.slide is not None:
            direction, previous, _ = self.slide
            if progress >= 1:                               # (Limited Animations: the new page at once)
                self.slide = None
            else:
                width = FRAME[0] * S
                offset = round(width * progress) * direction
                canvas.blit(previous, (-offset, 0))
                canvas.blit(layer, (width * direction - offset, 0))
                self.buttons = []                       # nothing takes a tap while it slides
        if self.slide is None:
            if not flat:
                canvas.blit(layer, (0, 0))
            if screen == 'options' and self.options is not None and self.options.ask is None and not (
                    busy_shown(app) or app.message or app.update_prompt is not None):
                # (Not under a question or notice of its own: UIKit's switches show over everything, and after Sync
                # Devices its "Sync Complete" had the page's switches on top, iPad 2026-11-19.)
                # The switches and sliders as the host's own (iOS's UISwitches and UISliders), in the frame's points:
                # the page is drawn on the frame's own canvas, so its points are the frame's.
                from .desktop_pause_hd import place_controls
                place_controls(self.options.menu, (FRAME[0] / 2, FRAME[1] / 2), 1.0, space='frame')
        if busy_shown(app) or app.message or app.update_prompt is not None:
            self.buttons = []
            self.draw_card(app, canvas)
        fade = getattr(app, 'chooser_fade', None)
        if fade is not None and screen == 'games':
            # After More Games (the game's menu faded to black): the chooser fades in from black (owner, 2026-11-28)
            progress = (time.monotonic() - fade) * 1000 / CHOOSER_FADE_MS
            if progress >= 1 or ui_motion.reduced():
                app.chooser_fade = None
            else:
                black = pygame.Surface(canvas.get_size())
                black.set_alpha(round(255 * (1 - ease_in_out(max(0., progress)))))
                canvas.blit(black, (0, 0))
        if getattr(app, 'focus', None) == 'buttons' and self.buttons:
            if hasattr(app, 'keep_focus'):
                app.keep_focus(self.buttons)
            rect = self.buttons[app.focus_index % len(self.buttons)][0]
            self.card.rect(canvas, FOCUS, rect.inflate(8, 8), 12, 3)
        return canvas

    def lift_kiwi(self, canvas, lift):
        """The kiwi on `canvas`'s backdrop, `lift` points higher."""
        icon = icon_surface(KIWI * S)
        x, y = (canvas.get_width() - icon.get_width()) // 2, round((self.dy + KIWI_Y) * S)
        canvas.blit(self.backdrop(self.height, False), (x, y), (x, y, *icon.get_size()))
        canvas.blit(icon, (x, round((self.dy - lift + KIWI_Y) * S)))

    # -- pieces -----------------------------------------------------------------------------------------------

    def header(self, title):
        """The card's header height: taller for a title that wraps ("Surviving High School"), as HD's lists do."""
        return HEADER + 40 if len(self.card.title_lines(title)) > 1 else HEADER

    def card_frame(self, layer, top, title, height, foot):
        """The card at `top`: its header, `height` body points of page background, then a footer `foot` high (a
        short closing band when nothing sits in it); returns (body top, card bottom)."""
        header = self.header(title)
        bottom = top + header + height + foot
        # A card tall enough to cover the kiwi (the file browser's) is drawn solid, as the host's text pages are (ROADMAP
        # 9.14; smoke test 2026-12-02: the kiwi showed through "Choose Game").
        opaque = top < self.kiwi_top + KIWI
        body = self.card.panel(layer, top, bottom, title, header=header, opaque=opaque)
        fill = ROW_BACKGROUND if opaque else self.card.see_through(ROW_BACKGROUND)
        self.card.rect(layer, fill, (PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, height))
        self.card.rect(layer, SEPARATOR, (PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, 1))
        if foot == FOOT:
            self.card.rect(layer, SEPARATOR, (PANEL_X + BORDER, bottom - FOOT, PANEL_W - 2 * BORDER, 1))
        return body, bottom

    def page(self, layer, title, height, *, back=True):
        """A card of `height` body points under `title`, below the kiwi; returns (body top, card bottom)."""
        foot = FOOT if back else SHORT_FOOT
        total = self.header(title) + height + foot
        top = self.dy - self.lift + max(KIWI_Y + KIWI + 20, (FRAME[1] + KIWI_Y + KIWI - total) / 2)
        body, bottom = self.card_frame(layer, top, title, height, foot)
        if back:
            self.buttons.append((self.card.back_button(layer, bottom), ('back',)))
        return body, bottom

    def text(self, layer, text, y, *, points=TEXT_PT, color=GRAY, center=False, width=PANEL_W - 70):
        """Wrapped text from `y`, `points` large at Normal's Menu Text Size; returns the y after it."""
        points = menu_text.px(points)
        for line in self.card.wrap(text, points, width):
            x = 384 if center else PANEL_X + 35
            self.card.text(layer, line, x, y, points, color, center=center)
            y += TEXT_PITCH * points / TEXT_PT
        return y

    def text_height(self, text, points=TEXT_PT, width=PANEL_W - 70):
        points = menu_text.px(points)
        return len(self.card.wrap(text, points, width)) * TEXT_PITCH * points / TEXT_PT

    def page_scale(self, title, height, foot=FOOT):
        """The largest Menu Text Size at which a page of `height()` body points under `title` stands under the kiwi."""
        room = self.height - (self.dy + KIWI_Y + KIWI + 20) - self.page_clear() - self.header(title) - foot
        return menu_text.largest(lambda: height() <= room)

    @staticmethod
    def intro_top():
        """Where an import page's text starts, under its heading."""
        return 76 + max(0, menu_text.tall(HEADING_PT) - HEADING_PT)

    def page_clear(self):
        """The points a page keeps under it: clear of a phone's navigation bar, or a gap."""
        app = self.app
        return max(PAGE_GAP, app.menu_bottom_pad(self.height) if hasattr(app, 'menu_bottom_pad') else 0)

    def action(self, layer, top, label, command, index, height=None):
        """An action row (HD's Data Management rows): the whole row is the button."""
        lit = self.card.pressed == command
        height = menu_text.tall(ROW) if height is None else height
        self.card.row(layer, top, label, height=height, background=self.card.row_color(index), lit=lit,
                      across=self.card.CHEVRON_ROOM)
        rect = pygame.Rect(PANEL_X + BORDER, top, PANEL_W - 2 * BORDER, height)
        self.chevron(layer, rect)
        self.buttons.append((rect, command))
        return top + height

    def chevron(self, layer, rect, color=LABEL_BLUE):
        x, y = rect.right - 34, rect.centery
        points = [(x - 7, y - 12), (x + 5, y), (x - 7, y + 12)]
        color = dark_mode.text_tone(color)
        pygame.draw.lines(layer, color, False, [(round(px * S), round(py * S)) for px, py in points], 3 * S)

    def icon(self, app, key):
        """A game's own app icon at GAME_ICON points (from its library), or None before it is imported."""
        path = app.library_path(key) / 'library.json'
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            return None
        cached = self.icons.get(key)
        if cached is None or cached[0] != stamp:
            image = None
            try:
                from .content import ContentLibrary
                with ContentLibrary(path.parent) as library:
                    image = game_icon_surface(library)
            except Exception:                           # an unreadable library still lists its game, iconless
                image = None
            if image is not None:
                size = round(GAME_ICON * S)
                image = pygame.transform.smoothscale(image.convert_alpha(), (size, size))
                mask = pygame.Surface((size, size), pygame.SRCALPHA)
                pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, size, size), border_radius=round(18 * S))
                image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            cached = self.icons[key] = (stamp, image)
        return cached[1]

    # -- screens ----------------------------------------------------------------------------------------------

    # -- the game chooser's grid ------------------------------------------------------------------------------------

    def chooser_tiles(self, app):
        """[(chooser key, title, base game)] in the grid's order: SHS and CoD, then the add-on games their libraries hold,
        the one played last first (game_chooser.ordered; never played: by their add-on's import, newest first)."""
        from .game_chooser import ordered
        tiles = [(key, game.TITLE, key) for key, game in GAMES.items()]
        chooser_games = getattr(app, 'chooser_games', None)
        if chooser_games is None:
            return tiles
        extra = [game for key in GAMES for game in chooser_games(key)]
        played = getattr(getattr(app, 'settings', None), 'played', None) or {}
        return tiles + [(game['key'], game['short'], game['base']) for game in ordered(extra, played)]

    def tile_icon(self, app, key, base, size):
        """A tile's icon at `size` points, rounded as the chooser's icons are: a base game's own app icon (from its
        library), an add-on game's from its add-on (spec 26950); None before its library is imported."""
        if key == base:
            image = self.icon(app, key)
            if image is None:
                return None
            if image.get_width() != round(size * S):
                image = pygame.transform.smoothscale(image, (round(size * S), round(size * S)))
            return image
        game = next((g for g in app.chooser_games(base) if g['key'] == key), None)
        picture = game and game.get('picture')
        cached = self.tile_icons.get((key, size))
        if cached is not None and cached[0] is picture:
            return cached[1]
        image = None
        if picture:
            try:
                import io
                image = pygame.image.load(io.BytesIO(picture)).convert_alpha()
                pixels = round(size * S)
                image = (pygame.transform.smoothscale(image, (pixels, pixels)) if game['smooth']
                         else pygame.transform.scale(image, (pixels, pixels)))
                mask = pygame.Surface((pixels, pixels), pygame.SRCALPHA)
                pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, pixels, pixels), border_radius=round(size * 0.21 * S))
                image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            except Exception:                           # a broken picture: a blank icon, the game still listed
                image = None
        self.tile_icons[(key, size)] = (picture, image)
        return image

    def tile_text(self, tiles, width):
        """(points, pitch, lines, a tile's height) of the games' names at Menu Text Size, in tiles `width` wide: up to three
        lines above Normal (two at it), no larger than their longest word allows."""
        if menu_text.scale() <= 1:
            return TILE_POINTS, TILE_PITCH, 2, TILE_H
        key = menu_text.scale(), width, tuple(title for _, title, _ in tiles)
        kept = self.__dict__.get('_tile_text')            # (measured afresh each frame it took 8 ms on the g54)
        if kept is not None and kept[0] == key:
            return kept[1]
        words = [word for _, title, _ in tiles for word in title.split(' ')]
        with menu_text.at(menu_text.largest(lambda: max(
                self.card.font(menu_text.small(TILE_POINTS)).size(word)[0] / S for word in words) <= width - 4)):
            points, pitch = menu_text.small(TILE_POINTS), menu_text.small(TILE_PITCH)
        lines = min(3, max(len(self.card.wrap(title, points, width - 4)) for _, title, _ in tiles))
        self._tile_text = key, (points, pitch, lines, TILE_H + max(0, round(lines * pitch - 2 * TILE_PITCH)))
        return self._tile_text[1]

    def draw_tiles(self, app, layer, tiles, top, *, row=None):
        """The grid of `tiles` from `top`; returns the y under it. With `row` (the chooser's: (column width, scroll x,
        visible rectangle)), one row of every tile, slid left by the scroll and cut to the rectangle."""
        card = self.card
        width = (PANEL_W - 2 * BORDER - 40) / GRID_COLUMNS if row is None else row[0]
        points, pitch, most, tile_height = self.tile_text(tiles, width)
        room = width - (10 if menu_text.scale() <= 1 else 4)
        for index, (key, title, base) in enumerate(tiles):
            column, line = (index % GRID_COLUMNS, index // GRID_COLUMNS) if row is None else (index, 0)
            x, y = PANEL_X + BORDER + 20 + column * width - (0 if row is None else row[1]), top + line * tile_height
            game = None if key == base else next((g for g in app.chooser_games(base) if g['key'] == key), None)
            missing = bool(game and game.get('missing'))
            command = ('missing_game', key) if missing else ('choose_game', key)
            rect = pygame.Rect(round(x), round(y), round(width), tile_height - 6)
            if row is not None:
                # (a tile slid partly out takes taps on what shows of it; one slid wholly out, none)
                rect = rect.clip(row[2])
                if rect.width <= 0:
                    self.buttons.append((rect, command))    # (kept in order, for a controller's focus to reach it)
                    continue
            if card.pressed == command:
                card.rect(layer, TILE_PRESSED, rect, 16)
            icon = None if missing else self.tile_icon(app, key, base, TILE_ICON)
            left, icon_top = x + (width - TILE_ICON) / 2, y + 6
            if icon is not None:
                layer.blit(icon, (round(left * S), round(icon_top * S)))
            elif missing or key != base:
                # (a game whose add-on is missing, or whose icon can't be read: a generic blank icon; owner, 2026-11-28)
                card.rect(layer, (222, 226, 234), (left, icon_top, TILE_ICON, TILE_ICON), 22)
            else:
                # (a game not imported yet: an empty icon with a plus, as before; its tap leads to its setup)
                card.rect(layer, (222, 226, 234), (left, icon_top, TILE_ICON, TILE_ICON), 22)
                cx, cy = left + TILE_ICON / 2, icon_top + TILE_ICON / 2
                plus = dark_mode.text_tone(LABEL_BLUE)
                card.rect(layer, plus, (cx - 18, cy - 3, 36, 6), 3)
                card.rect(layer, plus, (cx - 3, cy - 18, 6, 36), 3)
            colour = BLUE if key == base else LABEL_BLUE
            for line_index, text in enumerate(card.wrap(title, points, room)[:most]):
                card.text(layer, text, x + width / 2, y + TILE_ICON + 14 + pitch * line_index, points, colour,
                          center=True)
            self.buttons.append((rect, command))
        lines = (len(tiles) + GRID_COLUMNS - 1) // GRID_COLUMNS if row is None else 1
        return top + lines * tile_height

    def draw_allgames(self, app, layer):
        """All Games: every game the chooser has, SHS and CoD first (owner, 2026-11-28)."""
        tiles = self.chooser_tiles(app)
        lines = (len(tiles) + GRID_COLUMNS - 1) // GRID_COLUMNS
        width = (PANEL_W - 2 * BORDER - 40) / GRID_COLUMNS

        def height():
            return 24 + lines * self.tile_text(tiles, width)[3]
        with menu_text.at(self.page_scale('All Games', height)):
            body, _ = self.page(layer, 'All Games', height())
            self.draw_tiles(app, layer, tiles, body + 18)

    # Mini-Games (ROADMAP 3.81; owner, 2026-12-25 and 2026-12-30): Endless (arcade.py), each game with its best run; and
    # Episode Rounds, the stories' own games (replays.py), all open: by game, then episode, then the round where an episode has
    # more than one. An episode's info card has its rounds on a card over its list (desktop_rounds_card.py).
    ENDLESS, ROUNDS = 'endless', 'rounds'
    minigame_rows = ()                  # arcade.listing's, read as the page opens
    replay_rows = None                  # Application.replay_rows', read as Episode Rounds first opens; None: not yet
    minigame_pictures = {}              # minigame_picture's (a page's own dict, made as it opens)
    # The page open: () the two choices, (ENDLESS,), (ROUNDS, [kind, [game, record]])
    minigame_view = ()
    minigame_ask = None                 # the question over the page: a game's key (Continue or New Run), or 'reset'
    minigame_list = None                # the rows' scroll (ScrollList)
    minigame_focus = None               # the row a controller's highlight was last on, brought into view as it moves
    minigame_scrolls = {}               # {view: how far its list was scrolled}, for Back
    minigame_laid = None                # minigame_page's (view, its answer), kept while neither changes
    round_names = None                  # Application.round_names of the episode open: ((game, record), {place: name})

    def read_minigames(self, app):
        self.minigame_rows, self.replay_rows, self.minigame_ask = app.minigame_rows(), None, None
        self.minigame_laid = self.round_names = None

    def rounds_read(self):
        if self.replay_rows is None:
            self.replay_rows = self.app.replay_rows()
        return self.replay_rows

    def one_line(self, text):
        from .desktop_rounds_card import one_line
        return one_line(self.card, text)

    def replays_shown(self):
        """The open list's rounds."""
        kind, *episode = self.minigame_view[1:] or (None,)
        return [row for row in self.rounds_read() if kind in (None, row['kind'])
                and (not episode or episode == [row['game'], row['record']])]

    def named(self, rows):
        """An episode's rounds, each with its name (episode_rounds.named, from Application.round_names)."""
        from .episode_rounds import named
        episode = rows[0]['game'], rows[0]['record']
        if self.round_names is None or self.round_names[0] != episode:
            self.round_names = episode, (self.app.round_names(*episode) if any(not row['name'] for row in rows) else {})
        return named(rows, self.round_names[1])

    def minigame_page(self):
        """The page open, as (title, its line of text, rows): a row is (command, title, value, whether it's dimmed)."""
        kept = self.minigame_laid
        if kept is None or kept[0] != self.minigame_view:
            kept = self.minigame_laid = self.minigame_view, self._minigame_page()
        return kept[1]

    def _minigame_page(self):
        from .episode_rounds import best_text as best
        from .replays import KINDS
        view = self.minigame_view

        def count(number, word):
            return f"{number:,} {word}{'' if number == 1 else 's'}"
        if not view:
            endless = (count(len(self.minigame_rows), 'game') + ', each round harder than the last' if self.minigame_rows
                       else 'Comes with Surviving High School')
            return ('Mini-Games', 'Play a mini-game for as long as you can, or one of your stories\' own.',
                    [(('mini_page', self.ENDLESS), 'Endless', endless, False),
                     (('mini_page', self.ROUNDS), 'Episode Rounds', 'Every mini-game in your episodes', False)])
        if view[0] == self.ENDLESS:
            rows = []
            for row in self.minigame_rows:
                line = row['needs'] or ' \u00b7 '.join(
                    ([f"Best {row['best']['total']:,}, round {row['best']['round']}"] if row['best'] else [])
                    + ([f"On round {row['run']['round']}"] if row['run'] else [])) or 'Not played yet'
                rows.append((('mini_game', row['key']), row['title'], line, bool(row['needs'])))
            if not rows:
                return 'Endless', 'These come with Surviving High School. Choose it in the game list to set it up.', rows
            return 'Endless', 'Each round asks for a higher score. Miss it and the run ends.', rows
        rounds = self.replays_shown()
        if len(view) == 1:
            rows = []
            for kind, title in KINDS.items():
                kept = [row for row in rounds if row['kind'] == kind]
                if kept:
                    episodes = len({(row['game'], row['record']) for row in kept})
                    rows.append((('mini_page', self.ROUNDS, kind), title,
                                 f"{count(len(kept), 'round')} in {count(episodes, 'episode')}", False))
            return ('Episode Rounds', "Your episodes' own mini-games, all open. Nothing here changes a story." if rows else
                    "Your episodes' mini-games are listed here. Add an episode that has some.", rows)
        if len(view) == 2:
            # (Random first, where there's a choice to make: owner, 2026-12-30)
            rows = [(('random_round', view[1]), 'Random', 'Any round of any episode', False)] if len(rounds) > 1 else []
            episodes = {}
            for row in rounds:
                episodes.setdefault((row['game'], row['record']), []).append(row)
            for (game, record), games in episodes.items():
                line = count(len(games), 'round') if len(games) > 1 else best(games[0])
                rows.append((('mini_page', self.ROUNDS, view[1], game, record) if len(games) > 1
                             else ('play_replay', game, games[0]['key']), games[0]['episode'],
                             ' \u00b7 '.join(filter(None, (games[0]['short'], line))), False))
            return KINDS[view[1]], 'Pick an episode.', rows
        rows = [(('play_replay', row['game'], row['key']), name, best(row), False)
                for row, name in (self.named(rounds) if rounds else ())]
        return KINDS[view[1]], rounds[0]['episode'] if rounds else '', rows

    def open_minigames(self, *view, at=0.):
        """A page of Mini-Games, its list scrolled to `at`."""
        if self.minigame_list is not None:
            self.minigame_scrolls = {**self.minigame_scrolls, self.minigame_view: self.minigame_list.at}
        self.minigame_view, self.minigame_list, self.minigame_focus = view, ScrollList(), None
        self.minigame_list.at = at
        self.app.focus = self.app.focus_command = None

    def leave_minigames(self):
        """Back: from an episode's rounds to its game's episodes, from those to the games, and on to the two choices."""
        view = self.minigame_view
        up = () if len(view) == 1 else view[:1] if len(view) == 2 else view[:2]
        self.open_minigames(*up, at=self.minigame_scrolls.get(up, 0.))

    minigame_kept = None                # draw_minigames' page: dict(shown, layer, area, at, before, after)

    def draw_minigames(self, app, layer):
        """The page on a layer of its own, kept between frames: its card is drawn again only when something on it changes,
        its rows when they move, each from a kept picture (every row's text drawn every frame held the g54 at 40 fps beside
        the chooser's 55, 2026-12-26)."""
        if self.last is None or self.last[0] != 'minigames':
            self.read_minigames(app)
            self.minigame_kept, self.minigame_pictures = None, {}
            self.minigame_list = ScrollList()
            self.minigame_list.at = self.minigame_scrolls.get(self.minigame_view, 0.)       # (back from a round: where it was)
        while len(self.minigame_view) > 1 and not self.minigame_page()[2]:
            self.leave_minigames()                      # (its rounds have gone since)
        title, intro, rows = self.minigame_page()
        scroll = self.minigame_list
        below = max(16, app.menu_bottom_pad(self.height) if hasattr(app, 'menu_bottom_pad') else 0)
        reset = (self.minigame_view == (self.ENDLESS,) and any(row['best'] or row['run'] for row in self.minigame_rows)
                 or self.minigame_view == (self.ROUNDS,) and any(row['best'] for row in self.rounds_read()))
        question = self.minigame_question()
        above = app.menu_top_pad(self.height) if hasattr(app, 'menu_top_pad') else 0
        shown = (title, intro, rows, above, below, reset, question, self.card.pressed, self.height, layer.get_size(),
                 menu_text.size())
        kept = self.minigame_kept
        if kept is None or kept['shown'] != shown:
            kept = self.minigame_kept = self.minigame_card(layer, title, intro, rows, above, below, reset)
            kept['shown'] = shown
        layer, area, self.lift = kept['layer'], kept['area'], kept['lift']
        if kept['asked'] is not None:                       # (the question over it, drawn: nothing under it moves)
            self.buttons = list(kept['asked'])
            return layer
        row_height = menu_text.tall(ROW)
        scroll.lay(area, len(rows) * row_height)
        focus = getattr(app, 'focus_command', None) if getattr(app, 'focus', None) == 'buttons' else None
        if focus != self.minigame_focus:
            self.minigame_focus = focus
            at = next((i for i, row in enumerate(rows) if focus == row[0]), None)
            if at is not None:
                scroll.reveal(at * row_height, row_height)
        at = round(scroll.at * S)
        if kept['at'] != at:
            kept['at'] = at
            window = pygame.Rect(area.x * S, area.y * S, area.width * S, area.height * S)
            layer.set_clip(window)
            try:
                layer.fill((0, 0, 0, 0), window)            # (the rows are see-through: over clear pixels, not each other)
                for index, row in enumerate(rows):
                    y = window.y + round(index * row_height * S) - at
                    if y < window.bottom and y + row_height * S > window.y:
                        layer.blit(self.minigame_picture(area, index, row), (window.x, y))
            finally:
                layer.set_clip(None)
            scroll.bar(self.card, layer)
            # (a row out of view stays a button, for a controller to reach)
            kept['rows'] = [(pygame.Rect(area.x, round(area.y + index * row_height - scroll.at), area.width, row_height).clip(area),
                             row[0]) for index, row in enumerate(rows)]
        if question is not None:
            self.buttons = []
            self.window(layer, *question)
            kept['asked'] = list(self.buttons)
            return layer
        self.buttons = [*kept['before'], *kept['rows'], *kept['after']]
        return layer

    def minigame_card(self, layer, title, intro, rows, above, below, reset):
        """The page without its rows on `layer`: as many as the frame has room for under the kiwi show, the next one
        peeking in; the rest scroll."""
        head = 24 + self.text_height(intro) + 20
        # A taller frame's composition is centred, its top left empty: a list too long for what's under it goes up there,
        # the kiwi too, as far as a phone's status bar (owner, 2026-12-26).
        room = self.height - below - (self.dy + KIWI_Y + KIWI + 20) - self.header(title) - FOOT - head
        row = menu_text.tall(ROW)
        self.lift = max(0, min(len(rows) * row - room, self.dy - above))
        room += self.lift
        if self.lift:                                       # (where all of it fits: in the middle, not down at the bottom)
            self.lift += (self.dy - above - self.lift) / 2
        height = len(rows) * row if len(rows) * row <= room else room if room % row > row / 4 else room - row / 2
        self.buttons = []
        body, bottom = self.page(layer, title, head + height)
        self.text(layer, intro, body + 24)
        before, after = self.buttons, []
        if reset:
            box = pygame.Rect(PANEL_X + PANEL_W - 14 - 200, bottom - BACK[1] - BUTTON_SIZE[1], 200, 58)
            self.card.cycle_button(layer, box, 'Reset Scores', pressed=self.card.pressed == ('reset_mini_games',))
            after = [(box, ('reset_mini_games',))]
        area = pygame.Rect(PANEL_X + BORDER, round(body + head), PANEL_W - 2 * BORDER, round(height))
        return dict(layer=layer, area=area, at=None, before=before, after=after, asked=None, lift=self.lift)

    def minigame_picture(self, area, index, row):
        """A row's picture, `area` wide, kept while the page is open."""
        command, name, value, dim = row
        lit = self.card.pressed == command
        key, height = (row, index % 2, lit, menu_text.size()), menu_text.tall(ROW)
        found = self.minigame_pictures.get(key)
        if found is None:
            sheet = pygame.Surface((FRAME[0] * S, height * S), pygame.SRCALPHA)
            self.card.row(sheet, 0, self.one_line(name), height=height, background=self.card.row_color(index), value=value,
                          color=GRAY if dim else None, lit=lit, across=self.card.CHEVRON_ROOM)
            if not dim:
                self.chevron(sheet, pygame.Rect(area.x, 0, area.width, height))
            found = pygame.Surface((area.width * S, height * S), pygame.SRCALPHA)
            found.blit(sheet, (-area.x * S, 0))
            self.minigame_pictures[key] = found
        return found

    def minigame_question(self):
        """The question over the page, as (title, text, labels, commands), or None."""
        if self.minigame_ask == 'reset':
            return ('Reset Scores?', 'Every Endless game\'s best run, and any run left partway, will be forgotten.'
                    if self.minigame_view == (self.ENDLESS,) else 'Your best score in every episode\'s round will be forgotten.',
                    ('No', 'Reset'), (('back',), ('reset_mini_games', True)))
        row = next((row for row in self.minigame_rows if row['key'] == self.minigame_ask and row['run']), None)
        if row is None:
            return None
        return (row['title'], f"You're on round {row['run']['round']} with {row['run']['total']:,} points.",
                ('New Run', 'Continue'), (('play_mini_game', row['key'], True), ('play_mini_game', row['key'], False)))

    def ask_minigame(self, ask):
        self.minigame_ask = ask
        self.app.focus_command = self.minigame_question()[3][0 if ask == 'reset' else 1]    # (No, or Continue)

    def press_minigame(self, key):
        """A tap on a game: it plays, or asks first about a run left partway; one that can't be played says what it needs."""
        row = next((row for row in self.minigame_rows if row['key'] == key), None)
        if row is None:
            return
        if row['needs']:
            self.app.message = f"{row['needs']}. Bring it in with Add Content, in Surviving High School."
        elif row['run']:
            self.ask_minigame(key)
        else:
            self.app.start_minigame(key)

    # The chooser's row (owner, 2026-11-30): every game in one row that slides sideways, as the episode grid's rows do,
    # SHS and CoD first, then the add-on games by when they were played; All Games still shows them all at once. With
    # more than fit, the next tile peeks in at the right edge so the row reads as one that slides.
    ROW_PEEK = 0.35                     # how much of a fifth column shows (of a column's width)
    row_x = 0.0                         # the row's scroll, in points from its start
    row_max = 0.0                       # how far it can slide
    row_area = None                     # its visible rectangle (frame points) while the chooser shows, else None
    row_drag = None                     # a press in it: dict(start, last, sliding, caught)
    row_fling = None                    # its glide after a drag (momentum.Fling; touch hosts)

    def draw_games(self, app, layer):
        """Choose a Game: the row of games (SHS, CoD, then the add-on games, the one played last first), All Games when
        there are more than fit (owner, 2026-11-28; C2_DECISIONS.md P2), then All Episodes (every game's in one list: ROADMAP
        3.68, owner 2026-12-09), Mini-Games (3.81; mini_games.py), Bulk Import and Options."""
        tiles = self.chooser_tiles(app)
        more = len(tiles) > GRID_COLUMNS
        actions = ([('All Games', ('all_games',))] if more else []) + [('All Episodes', ('all_episodes',))] + (
            [('Mini-Games', ('mini_games',))] if mini_games.offered() else []) + [
            ('Bulk Import', ('bulk',)), ('Options', ('options',))]
        inner = PANEL_W - 2 * BORDER - 40
        width = inner / (GRID_COLUMNS + self.ROW_PEEK) if more else inner / GRID_COLUMNS
        # (larger text: the rows as tall as the frame has room for, down to what a line of it takes)
        title, tile_height = 'SHSHD Runtime', self.tile_text(tiles, width)[3]
        row = menu_text.tall(ROW)
        if row > ROW:
            room = (self.height - (self.dy + KIWI_Y + KIWI + 20) - self.page_clear() - self.header(title) - SHORT_FOOT
                    - (70 + tile_height + 8))
            row = min(row, max(LEAST_ROW, int(room // len(actions))))
        height = 70 + tile_height + 8 + len(actions) * row
        body, _ = self.page(layer, title, height, back=False)
        heading = menu_text.tall(HEADING_PT)
        self.card.text(layer, 'Choose a game', 384, body + 18 - (heading - HEADING_PT) / 2, heading, BLUE, center=True)
        area = pygame.Rect(PANEL_X + BORDER + 20, round(body + 70), inner, tile_height)
        self.row_area, self.row_max = area, max(0., len(tiles) * width - inner)
        self.glide_row()
        focus = getattr(app, 'focus_index', 0) % (len(tiles) + len(actions)) \
            if getattr(app, 'focus', None) == 'buttons' else None
        if focus is not None and focus < len(tiles):
            # (a controller or the keyboard on a tile slid out: the row brings it in)
            self.row_x = min(max(self.row_x, (focus + 1) * width - inner), focus * width)
        self.row_x = min(self.row_max, max(0., self.row_x))
        layer.set_clip(pygame.Rect(area.x * S, area.y * S, area.width * S, area.height * S))
        try:
            y = self.draw_tiles(app, layer, tiles, body + 70, row=(width, self.row_x, area)) + 8
        finally:
            layer.set_clip(None)
        for index, (label, command) in enumerate(actions):
            y = self.action(layer, y, label, command, index, row)

    def _row_fling(self):
        if self.row_fling is None:
            from . import momentum
            self.row_fling = momentum.Fling()
        return self.row_fling

    def glide_row(self):
        """Each frame: a released drag's glide, ended at either end."""
        fling = self._row_fling()
        values = fling.step(self.row_x)
        if values is None:
            return
        self.row_x = min(self.row_max, max(0., values[0]))
        fling.settled(self.row_x)

    def row_down(self, point):
        """A press: on the row, it may slide it (a touch that catches a glide only stops it). True if it was on the
        row while the chooser shows, and the press isn't a tap on what slid under it (False: the caller taps as usual)."""
        if self.row_area is None or not self.row_area.collidepoint(point):
            self.row_drag = None
            return False
        caught = self._row_fling().stop()
        self.row_drag = dict(start=point[0], last=point[0], sliding=False, caught=caught)
        return caught

    def row_move(self, point):
        """A drag: True once it slides the row (from then on it isn't a tap)."""
        drag = self.row_drag
        if drag is None:
            return False
        if not drag['sliding'] and abs(point[0] - drag['start']) > ROW_DRAG_THRESHOLD:
            drag['sliding'] = True
        if drag['sliding']:
            self.row_x = min(self.row_max, max(0., self.row_x - (point[0] - drag['last'])))
            self._row_fling().track(self.row_x)
        drag['last'] = point[0]
        return drag['sliding']

    def row_up(self):
        """The release: True if the press slid the row or caught its glide (no tap)."""
        drag, self.row_drag = self.row_drag, None
        if drag is None:
            return False
        if drag['sliding']:
            self._row_fling().release()
        return drag['sliding'] or drag['caught']

    def row_wheel(self, dx, dy, point):
        """The wheel (or a trackpad's sideways scroll) over the row slides it. True if it did."""
        if self.row_area is None or not self.row_area.collidepoint(point) or not self.row_max:
            return False
        self._row_fling().stop()
        # (as the episode grid's rows take a sideways scroll; a plain wheel turned down slides it on)
        self.row_x = min(self.row_max, max(0., self.row_x - (dx or dy) * 40))
        return True

    def draw_bulk(self, app, layer):
        intro = ('Choose the one ZIP or RAR file that holds your game files: the SHS APK, the SHS HD and Cause of '
                 'Death IPAs, the fonts, and the episode folders.')
        how = ('Choose it below.' if app.file_picker else 'Drag it here, or choose it below.') + \
            ' Back leads to each game\'s own setup.'
        extra = '' if app.file_picker else 'Or put it in the import folder beside the app before starting it.'

        def height():
            return self.intro_top() + self.text_height(intro) + 18 + self.text_height(how) + (
                18 + self.text_height(extra, 22) if extra else 0) + 26 + menu_text.tall(ROW)
        with menu_text.at(self.page_scale('Bulk Import', height)):
            body, _ = self.page(layer, 'Bulk Import', height())
            self.card.text(layer, 'Bring your games', PANEL_X + 35, body + 22, menu_text.tall(HEADING_PT), BLUE)
            y = self.text(layer, intro, body + self.intro_top()) + 18
            y = self.text(layer, how, y)
            if extra:
                y = self.text(layer, extra, y + 18, points=22)
            self.action(layer, y + 26, 'Choose File', ('browse', 'bulk'), 0)

    def draw_setup(self, app, layer):
        game = GAMES[app.selected_game]
        intro = f'Choose your {game.SOURCES}. It includes the base assets and bundled episodes.'
        later = ('You can add EXP files or ZIP/RAR archives afterward.' if app.file_picker else
                 'Add EXP files, ZIP/RAR archives or folders afterward: drag them here, or browse.')
        hd = ' Add your HD (iPad) IPA alongside the APK too, if you have one, for HD art.' \
            if app.selected_game == 'shs' else ''

        def height():
            return self.intro_top() + self.text_height(intro) + 18 + self.text_height(later + hd) + 26 + 2 * menu_text.tall(ROW)
        with menu_text.at(self.page_scale(game.TITLE, height)):
            body, _ = self.page(layer, game.TITLE, height())
            self.card.text(layer, 'Bring your game', PANEL_X + 35, body + 22, menu_text.tall(HEADING_PT), BLUE)
            y = self.text(layer, intro, body + self.intro_top()) + 18
            y = self.text(layer, later + hd, y) + 26
            y = self.action(layer, y, 'Choose Game Files', ('browse', 'apk'), 0)
            self.action(layer, y, 'Open Library', ('browse', 'library'), 1)

    # -- the file browser (Add Episodes, Open Library, Choose Game, Bulk Import, Add APK Music, the folders) -------

    @staticmethod
    def game_card(app):
        """The open game's own menu card (HdPauseMenu / CodPauseMenu), or None before a library."""
        shell = getattr(app, 'shell', None)
        return shell.pause if app.library is not None and shell is not None else None

    def game_backdrop(self, app):
        """The open game's HD main menu without its buttons, under its own card (as On Demand's list sits), or None."""
        if self.game_card(app) is None:
            return None
        try:
            return app.shell.main.draw(buttons=False).copy()
        except Exception:                               # the menu's art unavailable: the app's backdrop instead
            return None

    def scroll_browser(self, delta):
        """Scroll the file list by `delta` points (the wheel, Page Up / Down)."""
        if self.browser_area is not None:
            self.browser_scroll = max(0., min(self.browser_max, self.browser_scroll + delta))

    browser_max = 0.

    def reveal_browser_row(self, index):
        """The file list scrolled so row `index` shows whole (the highlight walking it: a controller's D-pad)."""
        area = self.browser_area
        if area is None:
            return
        row = menu_text.tall(BROWSER_ROW)
        top = index * row
        if top < self.browser_scroll:
            self.browser_scroll = float(top)
        elif top + row > self.browser_scroll + area.height:
            self.browser_scroll = float(top + row - area.height)
        self.browser_scroll = max(0., min(self.browser_max, self.browser_scroll))

    def draw_browser(self, app, layer):
        """A tall card in the game's dress (else the app's): the folder's path (a tap types one), Up (and Default for
        a folder setting), the folder's entries as rows, Back and Use This Folder."""
        from .desktop_pause_hd import TALL
        card = self.game_card(app) or self.card
        titles = {'apk': 'Choose Game', 'music_apk': 'Add APK Music', 'episodes': 'Add Content',
                  'library': 'Open Library', 'bulk': 'Bulk Import', 'backups': 'Backups Folder',
                  'exports': 'Exports Folder'}
        folder_kind = app.browser_kind in ('backups', 'exports')
        top, bottom = TALL[0], TALL[1] + self.height - FRAME[1]
        if hasattr(app, 'menu_top_pad'):
            # Clear of a phone's status and navigation bars, as the text pages keep (HdPauseMenu.text_page).
            from .desktop_pause_hd import HdPauseMenu
            above, below = app.menu_top_pad(self.height), app.menu_bottom_pad(self.height)
            if above:
                top = max(top, above + HdPauseMenu.BAR_GAP)
            if below:
                bottom = min(bottom, self.height - below - HdPauseMenu.BAR_GAP)
        # (over the kiwi, solid: card_frame's rule)
        opaque = top < self.kiwi_top + KIWI
        body = card.panel(layer, top, bottom, titles.get(app.browser_kind, 'Files'), opaque=opaque)
        inner = PANEL_X + BORDER, PANEL_W - 2 * BORDER
        pressed = app.pressed
        # The path: tapped, it takes a typed one (Enter opens it).
        typing = getattr(app, 'focus', None) == 'path'
        card.rect(layer, ROW_BACKGROUND if opaque and getattr(card, 'ui', None) is None else card.see_through(ROW_BACKGROUND),
                  (inner[0], body, inner[1], 64))      # (an add-on look's page: its light text was lost on white)
        text = (app.path_text + '|') if typing else str(app.folder)
        px = menu_text.px(22)
        font, width = card.font(px), PANEL_W - 70
        while font.size(text)[0] / S > width and len(text) > 4:
            text = '…' + text[2:] if text.startswith('…') else '…' + text[1:]
        card.text(layer, text, PANEL_X + 35, body + 20 - (card.cap_offset(px) - card.cap_offset(22)), px, BLUE if typing else GRAY)
        self.buttons.append((pygame.Rect(inner[0], body, inner[1], 64), ('path',)))
        # Up, a hint, and Default for the folder settings.
        strip = body + 64
        card.rect(layer, card.see_through(ROW_BACKGROUND), (inner[0], strip, inner[1], 70))
        card.rect(layer, SEPARATOR, (inner[0], strip, inner[1], 1))
        up = pygame.Rect(PANEL_X + 26, strip + 13, 110, 44)
        card.cycle_button(layer, up, 'Up', pressed=pressed == ('up',))
        self.buttons.append((up, ('up',)))
        hint, across = 'Choose a folder to open it', PANEL_X + PANEL_W - 26 - (130 + 14 if folder_kind else 0) - up.right - 20
        with menu_text.at(menu_text.largest(lambda: card.font(menu_text.px(20)).size(hint)[0] / S <= across)):
            px = menu_text.px(20)
        card.text(layer, hint, up.right + 20, strip + 22 - (card.cap_offset(px) - card.cap_offset(20)), px, GRAY)
        if folder_kind:
            default = pygame.Rect(PANEL_X + PANEL_W - 26 - 130, strip + 13, 130, 44)
            card.cycle_button(layer, default, 'Default', pressed=pressed == ('default_folder',))
            self.buttons.append((default, ('default_folder',)))
        # The entries, scrolled; a new folder starts at the top.
        area = pygame.Rect(inner[0], strip + 70, inner[1], bottom - FOOT - strip - 70)
        self.browser_area = area
        if self.browser_folder != app.folder:
            self.browser_folder, self.browser_scroll = app.folder, 0.
        files, row_height, px = list(app.files), menu_text.tall(BROWSER_ROW), menu_text.px(24)
        self.browser_max = max(0., len(files) * row_height - area.height)
        self.browser_scroll = min(self.browser_scroll, self.browser_max)
        card.rect(layer, SEPARATOR, (inner[0], area.top, inner[1], 1))
        clip = pygame.Rect(round(area.x * S), round(area.y * S), round(area.width * S), round(area.height * S))
        layer.set_clip(clip)
        card.rect(layer, card.see_through(ROW_BACKGROUND), area)
        first = int(self.browser_scroll // row_height)
        for index in range(first, min(len(files), first + area.height // row_height + 2)):
            path = files[index]
            y = area.top + index * row_height - self.browser_scroll
            command = ('file', path)
            card.rows_body(layer, y, row_height, card.row_color(index), lit=pressed == command)
            self.file_icon(layer, card, PANEL_X + 30, y + row_height / 2, path)
            name, font = path.name, card.font(px)
            while font.size(name)[0] / S > PANEL_W - 170 and len(name) > 4:
                name = name[:-2] + '…'
            card.text(layer, name, PANEL_X + 92, y + row_height / 2 - card.cap_offset(px), px, card.row_mark())
            row = pygame.Rect(inner[0], y, inner[1], row_height).clip(area)
            if path.is_dir():
                self.chevron(layer, row.move(0, (y + row_height / 2) - row.centery), card.row_mark())
            if row.height > row_height / 2:
                self.buttons.append((row, command))
        if not files:
            message = 'No folders in this folder.' if folder_kind else 'No matching files in this folder.'
            self.text(layer, message, area.top + 40, center=True)
        layer.set_clip(None)
        if self.browser_max:
            track = area.height - 16
            thumb = max(40., track * area.height / (area.height + self.browser_max))
            y = area.top + 8 + (track - thumb) * self.browser_scroll / self.browser_max
            card.rect(layer, (150, 160, 178), (area.right - 10, y, 5, thumb), 3)
        card.rect(layer, SEPARATOR, (inner[0], bottom - FOOT, inner[1], 1))
        self.buttons.append((card.back_button(layer, bottom, lit=pressed == ('back',)), ('back',)))
        if app.browser_kind in ('episodes', 'library', 'backups', 'exports'):
            use = pygame.Rect(PANEL_X + PANEL_W - 14 - 230, bottom - 13 - 58, 230, 58)
            card.cycle_button(layer, use, 'Use This Folder', pressed=pressed == ('folder',))
            self.buttons.append((use, ('folder',)))

    @staticmethod
    def file_icon(layer, card, x, middle, path):
        """A folder (its tab and body) or a file (a page, its kind's letters under it), as shapes."""
        if path.is_dir():
            card.rect(layer, (226, 170, 64), (x, middle - 15, 20, 8), 3)
            card.rect(layer, (240, 190, 84), (x, middle - 11, 44, 28), 5)
            return
        card.rect(layer, (214, 220, 230), (x + 6, middle - 20, 32, 40), 4)
        card.rect(layer, (150, 160, 178), (x + 6, middle - 20, 32, 40), 4, 2)
        kind = path.suffix.lstrip('.').upper()[:4]
        if kind:
            label = card.font(12).render(kind, True, (90, 100, 120))
            layer.blit(label, label.get_rect(center=(round((x + 22) * S), round((middle + 6) * S))))

    def draw_options(self, app, layer):
        """The chooser's Options (AppOptions): the pause menu's pages, and a question / notice window over them.
        They take their own input (AppOptions.event), so this screen lists no buttons of its own."""
        options = self.options
        options.draw(layer)
        if options.ask is not None:
            title, text, labels, _ = options.ask
            self.card.pressed = options.pressed
            self.window(layer, title, text, labels, [('ask', index) for index in range(len(labels))])
            focus = options.ask_focused()
            if focus is not None and focus < len(self.buttons):
                self.card.rect(layer, FOCUS, self.buttons[focus][0].inflate(8, 8), 12, 3)
            options.buttons, self.buttons = self.buttons, []

    # -- cards over a screen -----------------------------------------------------------------------------------

    def window(self, layer, title, text, labels, commands, *, note=None, spinner=False):
        """A centred window: `title`, `text` (and a gray `note`), then orange buttons in a row; dims what is under. Over a
        game whose card wears Story UI (Everywhere), Classic's popup instead."""
        dim = pygame.Surface(layer.get_size(), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 120))
        layer.blit(dim, (0, 0))
        game = self.game_card(self.app) if self.app is not None else None
        ui = game.skin() if game is not None and hasattr(game, 'skin') else None
        if ui is not None:
            held = next((i for i, command in enumerate(commands) if self.card.pressed == command), None)
            words = f'{text}\n\n{note}' if note else text
            rects, *_ = ui.window(layer, S, FRAME[0], title, words, labels, pressed=held,
                                  spinner=time.monotonic() * 2.5 if spinner else None, dense=True)
            self.buttons.extend(zip(rects, commands))
            return
        card = self.card
        words, foot = text, FOOT if labels else SHORT_FOOT

        def broken():
            return long_words_broken(words, lambda part: card.font(menu_text.px(28)).size(part)[0] / S <= PANEL_W - 70)

        def tall():
            return (30 + self.text_height(broken(), 28) + (16 + self.text_height(note, 22) if note else 0)
                    + (60 if spinner else 0) + 20)
        with menu_text.at(menu_text.largest(
                lambda: self.header(title) + tall() + foot <= self.height - 2 * WINDOW_GAP)):
            text, height = broken(), tall()
            total = self.header(title) + height + foot
            top = max(WINDOW_TOP + self.dy, (self.height - total) / 2)
            if menu_text.scale() > 1:                   # (a tall one up from where windows start, to stay on the frame)
                top = min(top, self.height - WINDOW_GAP - total)
            body, bottom = self.card_frame(layer, top, title, height, foot)
            y = self.text(layer, text, body + 30, points=28, color=BLUE, center=True)
            if note:
                y = self.text(layer, note, y + 16, points=22, center=True)
        if spinner:
            phase = time.monotonic() * 2.5
            for i in range(3):
                bright = .45 + .55 * max(0., 1 - abs(((phase - i * .35) % 3) - 1))
                rest = dark_mode.pick((255, 255, 255), dark_mode.HEAD)
                color = tuple(round(c * bright + r * (1 - bright)) for c, r in zip(BLUE, rest))
                card.rect(layer, color, (384 - 40 + i * 32 - 8, y + 22, 16, 16), 8)
        y = bottom - BACK[1] - BUTTON_SIZE[1]
        if labels:
            spread = 0 if len(labels) == 1 else (PANEL_W - 2 * 40 - BUTTON_SIZE[0])
            for index, (label, command) in enumerate(zip(labels, commands)):
                x = (384 - BUTTON_SIZE[0] / 2 if len(labels) == 1
                     else PANEL_X + 40 + spread * index / (len(labels) - 1))
                box = (x, y, *BUTTON_SIZE)
                self.buttons.append((card.button(layer, box, label, lit=card.pressed == command), command))

    def draw_card(self, app, layer):
        if busy_shown(app):
            title = (app.busy_title() if hasattr(app, 'busy_title')
                     else {'previews': 'Preparing episodes', 'data': getattr(app, 'job_title', '')}.get(
                         app.job_kind, 'Importing content'))
            line = app.progress_text or 'Checking and copying your files...'
            cancel = getattr(app, 'can_cancel_job', bool)()
            self.window(layer, title, line, ('Cancel',) if cancel else (), (('cancel_job',),) if cancel else (), note=None if app.job_kind in ('previews', 'data') else IMPORT_NOTE,
                        spinner=True)
        elif app.message:
            self.window(layer, app.game_title, app.message, ('OK',), (('dismiss',),))
        elif app.update_prompt is not None:
            from .updates import UPDATE_TITLE, update_offer
            self.window(layer, UPDATE_TITLE, *update_offer(app))


@lru_cache(maxsize=32)
def _gradient_box(_backend, width, height, stops, radius):
    """HdScreen.gradient_box's picture: `width` x `height` pixels, `radius` its corners in pixels. Kept, so callers only
    blit it."""
    surface = pygame.Surface((width, height), pygame.SRCALPHA)
    for row in range(height):
        t = row / max(1, height - 1) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        f = t - i
        surface.fill(tuple(round(a + (b - a) * f) for a, b in zip(stops[i], stops[i + 1])) + (255,), (0, row, width, 1))
    mask = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, width, height), border_radius=radius)
    surface.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return surface
