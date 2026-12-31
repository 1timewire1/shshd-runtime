"""The HD launch flow and main menu: boot screens, the sound question, the main menu, Help & About, Options, the legal
windows and the end-of-episode menu, driven by the app's menu engine data (resource 17).

`HdShell` owns the screens (frame points, 768 x 1024) and asks the application for what only it can do (opening the
episode picker, starting an episode, playing a sound, opening a link). Coordinates in and out are frame points.

Stages: `loading` (the EA loading screen), `sound` (menu 7 over it), `flash` (the EA flash), `main`, `end` (the menu shown
when an episode ends: 23 "Want More Content?" after Football Season, else 24 "Miss An Episode?"), `episode` (the loading
overlay over the main menu's art, which fades out, before an episode starts: `load_episode`). Windows of the menu
engine (`stack`) and the pause menu's Options / Help pages (`pause`, drawn by desktop_pause_hd.py) open over `main`.

"More EA Games" (the main menu's fourth button, and the end menus' row, engine action 23) is upstream's Switch Game
(`Application.switch_games`) instead of EA's store page, labelled with the other game's title (owner's choice,
2026-10-14). The native Connection Error window (menu 41) is no longer reached.
"""
import logging
from types import SimpleNamespace
import webbrowser

from . import graphics as pygame
from . import dark_mode
from . import menu_text
from . import text_size

from . import graphics
from . import motion as ui_motion
from .desktop_boot_hd import FLASH_TOTAL, HdBootScreen, JINGLE, LOADING_TIME
from .desktop_skin_windows import SkinnedMenuWindows
from .desktop_main_hd import HdMainMenu
from .animation_curves import ease_in_out
from .desktop_pause import PAUSE_OPEN_MS, pause_scale
from .desktop_pause_hd import (ASPECT_NAMES, current_name, offered_names, TEXT_ANIMATION_NAMES, AUTOPLAY_SPEED_NAMES, CONFIRM_NAMES, CONFIRM_NOTE, DSI_BACKGROUNDS_NAMES, dsi_backgrounds_value, GRID_CONTROLS_NAMES, HdPauseMenu, KEYS_ACTIVATE, MAIN_HELP_ORDER, PAGES,
                               drag_scroll, focus_step, place_controls, scroll_press, scroll_release)
from .menu_engine import BACK, CUSTOM_MENUS, ENGINE
from .hd_ui import S, FRAME
from .languages import TITLE_LANGUAGES
from .pointer import step_focus
from .up_next import UP_NEXT_ACTION

# The fade to black before a game switch: this player's own (owner's choice). CoD's from its EA screen to its menu, and
# in from black after, are decompiled and timed in application_cod.py.
FADE_TIME = 0.5
# A frame that opens a library (a game switch) lasts about half a second, which would otherwise skip a whole fade or
# flash in one step: a step longer than HITCH counts as MAX_STEP. Ordinary frames, however slow (a full-screen window
# scaling SHS HD's intro can take 100+ ms a frame), count in full, so animations keep their real duration.
HITCH, MAX_STEP = 0.25, 1 / 20
from .menu_engine import MenuEngineData, MenuStack

SOUND_MENU, MUSIC_MENU = 7, 8
PRIVACY_MENU, LEAVE_MENU, DISABLE_MENU, ENABLE_MENU = 16, 17, 19, 20
DELETE_MENU, CONNECTION_MENU = 12, 41
END_MENU, MISS_MENU = 23, 24
# Data Management's confirmations (title, message, the Yes button's verb); `~game~` is the title of what the action acts
# on (Application.data_title: the open game's once the action is scoped, else the library's game).
DATA_CONFIRMATIONS = {
    'reset_names': ('Reset Names & Choices?', 'The names you typed in ~game~, and the choices a translated game '
                    'remembers between its episodes (its setup answers, earlier decisions), will be forgotten: new games '
                    'ask for them again (or take their defaults). Saved games keep what they were saved with.', 'Reset'),
    'delete_saves': ('Delete All Saves?', 'Every saved game of ~game~ will be deleted, with the Decision Tree\'s '
                     'saved scenes, the finished marks, the trophies and the lines read. Episodes, names, favorites '
                     'and settings stay.', 'Delete'),
    'verify_library': ('Verify Library?', 'Every file of ~game~ is checked against its checksum, which can take a few '
                       'minutes. A damaged episode\'s file is removed: adding the episode again restores it.', 'Verify'),
    'rebuild_previews': ('Rebuild Previews?', 'Every episode preview of ~game~ is drawn again from its title card, '
                         'which can take a few minutes.', 'Rebuild'),
    'rebuild_hd_art': ('Rebuild HD Art?', 'The HD pictures ~game~ shows in standard episodes are found again in your '
                       'HD files, which can take a few minutes. Every game of the library shares them, so this rebuilds '
                       'them all.', 'Rebuild'),
}
# The Episodes page's rows that open an episode list to choose from (application.EPISODE_CHOICES).
EPISODE_LISTS = ('delete_episodes', 'export_episodes', 'reset_trees', 'mark_read', 'mark_trophies')
# The confirmations above that run as a background job: (the busy card's title, the Application method given the result).
DATA_JOBS = {
    'verify_library': ('Verifying library', 'verify_report'),
    'rebuild_previews': ('Drawing previews', 'previews_rebuilt'),
    'rebuild_hd_art': ('Rebuilding HD Art', 'hd_art_rebuilt'),
}
# "Options Unlocked" / "Warping feature has been unlocked for Football Season Mega Pack!" (strings 115 / 272): shown by
# `SHSEngine::setAppMode` on the main menu after Football Season clears the warp lock (its flag +0x6490b), and by
# Extras' Unlock Warping.
WARP_UNLOCKED_MENU = 29
SOUND_DELAY = 0.3                 # seconds the finished loading screen shows before the question
# Starting an episode (owner, from the original games and a photo of SHS on an iPod touch, 2026-10-22): the story's
# "Loading / Please wait..." overlay with its running man over the main menu's art (without its buttons); the art fades
# out to black under it, and the story starts (its first screen, the title card, opens on black). How long: SHS HD's
# `startNewGame` (00028648) and `resumeGame` both call `showLoadingBar` (000281e4), which sets a 1500 ms timer (0x5dc,
# engine +0x649d8; CoD 1.4.7's 00024620 sets its +0x64938 the same); `onTick` takes min(200, the frame's ms) off it
# and the story's script waits until it is below 1 (`isLoadingBarTimerDone`, from `executeWithSyscalls`). The fade's
# 1 s inside that is the owner's. The runner's frames last 0.07 s each, as `initLoadingBar` gives both iOS games.
EPISODE_TOTAL, EPISODE_FADE, RUNNER_FRAME = 1.5, 1.0, 0.07        # the art fades at once; the overlay stays on black
EPISODE_LOAD = EPISODE_TOTAL - EPISODE_FADE
URLS = {14: 204, 15: 205, 16: 203}        # engine actions 14 / 15 / 16 -> the string holding the EULA / privacy / terms link
SETTLE = 0.05


class HdShell:
    # The menu engine's window ids and link strings (SHS HD's resource 17); `application_cod.CodShell` names CoD's.
    SOUND_MENU, MUSIC_MENU, PRIVACY_MENU, LEAVE_MENU = SOUND_MENU, MUSIC_MENU, PRIVACY_MENU, LEAVE_MENU
    DISABLE_MENU, ENABLE_MENU, DELETE_MENU, CONNECTION_MENU = DISABLE_MENU, ENABLE_MENU, DELETE_MENU, CONNECTION_MENU
    END_MENU, MISS_MENU, URLS = END_MENU, MISS_MENU, URLS

    def __init__(self, app):
        self.app = app
        library = app.library
        self.library = library
        self.boot = HdBootScreen(library)
        self.main = HdMainMenu(library)
        self.data = MenuEngineData(library.hd_raw_resource(17))
        # (in the game's Story UI skin where it wears one: High School Story's; owner, 2026-12-08)
        self.windows = SkinnedMenuWindows(library, self.data, app.renderer.art)
        self.stack = MenuStack(self.data, self.perform)
        # (Options, Help & About and Data Management in the menus' Story UI skin where the game wears one: High School
        # Story's, as CoD's CodPauseMenu does for Claire Hart's; owner, 2026-12-05)
        from .desktop_pause_skin import SkinnedPauseMenu
        self.pause = SkinnedPauseMenu(SimpleNamespace(library=library))
        self.pause.main_menu = True
        self.main.backdrop_enabled = lambda: app.state.hd_backdrop
        from .hd_ui import HdUi
        HdUi.look_source = app.title_look       # Add-Ons' Title Screen Look, on every HD screen showing the menu's art
        self.stage = 'loading'
        self.age = 0.0
        self.flash_age = 0.0
        self.pause_open = False
        self.pressed = None
        self.link = ''
        self.pending_yes = None
        self.end_backdrop = None
        self.body_scroll = 0.0
        self.drag = None
        self.silent = False
        self.fade = None                # ('out', seconds, then, time) to black, or ('in', seconds, None, time) from it
        self.flash_over_black = False   # the flash after a game switch starts from black, not the loading screen

    # ------------------------------------------------------------ availability

    @staticmethod
    def available(library):
        return HdBootScreen.available(library) and HdMainMenu.available(library)

    # ------------------------------------------------------------ flow

    def set_switch_title(self, title):
        """Label the Switch Game buttons (main menu, end menus) with the other game's title."""
        self.main.switch_title = self.windows.switch_title = title

    def begin(self):
        """Start the launch flow: the loading screen, then the sound question."""
        self.stage, self.age, self.flash_age = 'loading', 0.0, 0.0
        self.stack.clear()
        self.pause_open = False
        self.pause.reset()

    flash_held = False      # warm_main ran on the last frame (tick)

    def warm_main(self):
        """The main menu's art read and laid out as the EA flash begins (its first 0.2 s holds the finished loading
        screen, or black after a game switch), not on the menu's first frame, where reading it (0.2 s on the g54,
        2026-12-10) held the photo and moved its drop on by as much."""
        main = getattr(self, 'main', None)
        if main is None or not hasattr(main, 'main_layout'):
            return
        try:
            self.sync_height()
            main.main_layout(main.height)
        except (pygame.error, OSError, ValueError, KeyError) as error:   # (ContentError is a ValueError)
            logging.debug('Main menu art not read ahead: %s', error)     # (its first frame reads it, and reports it)

    def enter_main(self, *, intro=False):
        if intro:
            self.app.play_menu_music()          # the first arrival at the main menu
        self.stage = 'main'
        self.stack.clear()
        self.pause_open = False
        self.pause.reset()
        self.main.start(intro=intro)

    def zoom_out(self, box):
        self.leaving = (pygame.transform.smoothscale(box, (FRAME[0] * S, FRAME[1] * S)), 0.0)   # (HD's 3:4 card: centred)
        self.replay_launch()

    def replay_launch(self):
        """Back from an episode's Main Menu row: the main menu's first-launch entrance from the photo animation on
        (`HdMainMenu.start(intro=True)`), without the EA flash or its jingle (owner, on the device, 2026-10-20)."""
        self.main.start(intro=True)

    def show_end_menu(self, backdrop, football):
        """The menu shown when an episode ends, over `backdrop` (the last frame, already sepia, as a 768 x 1024 surface)."""
        self.stage = 'end'
        self.end_backdrop = self.frame_wide(backdrop)
        self.windows.airing_title = self.story_order_title()
        self.windows.up_next = None                         # (Application.offer_up_next, once the saves are read again)
        self.stack.clear()
        self.stack.queue(self.END_MENU if football else self.MISS_MENU)
        self.window_ms = 0                                  # it pops up (zooms in) like the other windows

    STORY_ORDER_ROW = True          # (CoD's end menus keep their own rows)

    def story_order_title(self):
        """The game open's Story Order (Application.airing_name: an add-on game's, High School Story's), which "Miss An
        Episode?" offers too, or None."""
        from .game_chooser import RECENTLY_PLAYED
        name = self.app.airing_name() if self.STORY_ORDER_ROW and hasattr(self.app, 'airing_name') else None
        return name if name not in (None, RECENTLY_PLAYED) else None

    @property
    def overlay_active(self):
        """Whether a menu-engine window is open (over the main menu, the picker or the end-of-episode scene)."""
        return bool(self.stack.stack)

    @property
    def fading(self):
        return self.fade is not None

    @property
    def loaded(self):
        """The launch's loading screen has run its course (what follows is "Play with sound?", unless the update
        offer comes first: Application.update_holds_launch)."""
        return self.stage == 'loading' and self.age >= LOADING_TIME + SOUND_DELAY

    def leave(self, then, *, hold=0.0, time=FADE_TIME):
        """Fade the screen to black over `time` after `hold` seconds, then call `then` (a game switch, or CoD's way
        from its EA screen to its menu). A fade's age starts at minus its hold, so the frame stays as it is until 0."""
        self.pressed = self.drag = None
        self.fade = ('out', -hold, then, time)

    def load_episode(self, then, *, picture=None):
        """An episode is starting: the loading overlay over the main menu's art, which at once fades out under it over
        EPISODE_FADE seconds; the overlay stays on black until the native EPISODE_TOTAL has passed, and then `then`
        (Application.start) takes over. `picture` (the episode picker's own layer) zooms out over it first, as the
        pause box does (`zoom_out`). Nothing takes input meanwhile."""
        self.stack.clear()
        self.pause_open = False
        self.pressed = self.drag = self.focus = None
        self.main.start(intro=False)
        self.stage, self.episode_age, self.episode_then = 'episode', 0.0, then
        self.leaving = None if picture is None else (self.frame_wide(picture), 0.0)

    def tick_episode(self, seconds):
        self.episode_age += seconds
        if self.leaving is not None:
            box, ms = self.leaving
            ms += seconds * 1000
            self.leaving = (box, ms) if ms < PAUSE_OPEN_MS else None
        if self.episode_age >= EPISODE_TOTAL:
            then, self.episode_then = self.episode_then, None
            self.stage = 'main'                 # what the menu returns to once the episode is left
            then()

    @staticmethod
    def band_class():
        """The episode loading screen's band: SHS HD's own (CodShell's is CoD's)."""
        from .desktop_loading import HdLoadingRenderer
        return HdLoadingRenderer

    def band_resources(self):
        return SimpleNamespace(library=self.library)

    def loading_band(self, frame):
        """The story's loading overlay (service 91) with runner `frame` (23-27) as a transparent 2x frame layer, or
        None: SHS HD's band (desktop_loading.HdLoadingRenderer) where the HD chrome is, else the iPhone panels
        (LoadingRenderer) fitted to the frame's width, as the story picks them (Desktop's 'loading')."""
        if self.band is None:
            from .desktop_loading import LoadingRenderer
            menu = self.app.renderer
            try:
                band = self.band_class()(self.band_resources(), menu.art)
                if not band.available():
                    resources = SimpleNamespace(library=self.library, dialogue_layout=lambda: SimpleNamespace(bank=menu.bank))
                    band = LoadingRenderer(resources, menu.text, menu.art)
                self.band = band
            except Exception:
                self.band = False
        if not self.band:
            return None
        try:
            if hasattr(self.band, 'draw_band'):
                return self.band.draw_band(frame)
            panel = self.band.draw_panel(frame)
        except Exception:               # art missing: the fade alone
            self.band = False
            return None
        width = FRAME[0] * S
        height = round(panel.get_height() * width / panel.get_width())
        tall = self.main.height if getattr(self.main, 'grows', False) else FRAME[1]
        layer = pygame.Surface((width, round(tall * S)), pygame.SRCALPHA).convert_alpha()
        layer.blit(pygame.transform.smoothscale(panel, (width, height)), (0, (layer.get_height() - height) // 2))
        return layer

    def draw_episode_loading(self):
        canvas = self.episode_canvas
        size = (FRAME[0] * S, round((self.main.height if getattr(self.main, 'grows', False) else FRAME[1]) * S))
        if canvas is None or canvas.get_size() != size:
            canvas = self.episode_canvas = pygame.Surface(size).convert()
        canvas.fill((0, 0, 0))
        # The art fades out from the start; the overlay stays over it throughout.
        fade = max(0.0, min(1.0, 1 - self.episode_age / EPISODE_FADE))
        if fade > 0:
            # By colour, not alpha: on a real display the menu's canvas can carry alpha 0 (see draw_fade).
            canvas.blit(self.main.draw(buttons=False), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            keep = round(255 * fade)
            canvas.fill((keep, keep, keep), special_flags=pygame.BLEND_RGB_MULT)
        band = self.loading_band(23 + int(self.episode_age / RUNNER_FRAME) % 5)
        if band is not None:
            canvas.blit(band, (0, (canvas.get_height() - band.get_height()) // 2))
        self.draw_leaving(canvas)
        return canvas

    def arrive(self):
        """Arriving from another game (the frame is black): SHS HD's flash, with its jingle, into the main menu."""
        self.stack.clear()
        self.pause_open = False
        self.stage, self.flash_age, self.flash_over_black = 'flash', 0.0, True
        self.app.play_asset(JINGLE)

    def tick(self, seconds):
        if seconds > HITCH:
            seconds = MAX_STEP
        if self.stage == 'episode':
            self.tick_episode(seconds)
            return
        if self.fade is not None:
            kind, age, then, time = self.fade
            age += seconds
            if age >= (0 if ui_motion.reduced() else time):        # (Limited Animations: a cut once its hold is over, MNU-4)
                self.fade = None
                if kind == 'out':
                    # May replace this shell (a game switch): nothing more to do here. A failure (a held story that
                    # can't be saved) is a message on this menu, which shows again.
                    self.app._attempt(then)
                    return
            else:
                self.fade = (kind, age, then, time)
        self.age += seconds
        if ui_motion.reduced():             # (Limited Animations: windows open and close at once, so nothing waits: SCR-8)
            self.pause_ms, self.leaving = PAUSE_OPEN_MS, None
            if self.stack.stack:
                self.window_ms = PAUSE_OPEN_MS
        if self.pause_open:
            self.pause_ms = min(PAUSE_OPEN_MS, self.pause_ms + seconds * 1000)
            self.pause.advance(seconds * 1000)          # a page sliding in or out (its buttons wait for it)
        if self.leaving is not None:
            box, ms = self.leaving
            ms += seconds * 1000
            self.leaving = (box, ms) if ms < PAUSE_OPEN_MS else None
        if self.stack.stack:
            self.window_ms = min(PAUSE_OPEN_MS, self.window_ms + seconds * 1000)
            if self.stage == 'end' and self.windows.up_next is not None and self.window_ms >= PAUSE_OPEN_MS:
                self.windows.up_next.start()                # (its picture, once the window has zoomed in)
        covered = self.overlay_active or self.pause_open
        if self.stage == 'main' and self.was_covered and not covered and getattr(self.app, 'screen', 'main') == 'main':
            # The buttons slide in again when a window closes over the main menu (not one closing over the episode
            # picker, such as "Delete Saved Game?").
            self.main.start(intro=False)
        self.was_covered = covered
        if (self.stage == 'loading' and self.age >= LOADING_TIME + SOUND_DELAY
                and not self.app.update_holds_launch(self.age - LOADING_TIME - SOUND_DELAY)
                and not getattr(self.app, 'split_holds_launch', lambda waited: False)(self.age - LOADING_TIME - SOUND_DELAY)):
            self.stage = 'sound'
            self.ask_sound()
        elif self.stage == 'sound' and not self.stack.stack and self.fade is None:
            # Nothing left to answer: a window over the question closed it with itself (a confirmation's answer clears
            # the stack, as an import's "Replace Saved Episodes?" did on the iPad, 2026-11-17), and the launch waited
            # under a blank screen. Ask again. Not while a fade is under way: CoD's answer fades its EA screen out with
            # the stage still 'sound' (CodShell.perform 1), and asking then showed the question again as the screen
            # faded (owner, 2026-11-19).
            self.ask_sound()
        elif self.stage == 'flash':
            if self.flash_held:
                # (the frame that read the menu's art took its time on the held loading screen: the flash starts from
                # where it was rather than jumping on by that much)
                seconds, self.flash_held = min(seconds, 1 / 60), False
            if self.flash_age == 0.0:
                self.warm_main()
                self.flash_held = True
            self.flash_age += seconds
            if self.boot.flash_done(self.flash_age):
                self.enter_main(intro=True)
        elif self.stage == 'main' and not self.overlay_active and not self.pause_open:
            self.main.tick(seconds)
        elif self.stage == 'main':
            self.main.tick(seconds)         # the buttons keep sliding in behind an opened window

    # ------------------------------------------------------------ settings shown by the pause menu's pages

    def settings(self):
        state = self.app.state
        settings = dict(vibration=state.vibration, music=state.music, sound=state.sound, music_volume=state.music_volume / 100,
                        sound_volume=state.sound_volume / 100, choice_hints=state.choice_hints,
                        skip_minigames=state.skip_minigames,
                        autoplay=state.autoplay, disable_choice_timer=state.disable_choice_timer,
                        limited_animations=getattr(state, 'limited_animations', False),
                        dark_mode=getattr(state, 'dark_mode', False))
        from .desktop_pause_hd import promo_settings
        settings.update(promo_settings(state.skip_promos, shs=getattr(self.app.library, 'game_id', 'shs') != 'cod'))
        if graphics.supports_vibration():
            settings['device_vibration'] = state.device_vibration   # General's Vibration: a device that has one
        settings['side_panels'] = state.side_panels     # (saved since 2026-11-12: Desktop.panels_wanted)
        if self.app.hires_portraits_offered():
            settings['hires_portraits'] = state.hires_portraits
        if self.app.ms3_characters_offered():
            settings['ms3_characters'] = state.ms3_characters
        if self.app.java_look_offered():
            settings['java_look'] = state.java_look
        if self.app.brew_08_backgrounds_offered():
            settings['brew_08_backgrounds'] = state.brew_08_backgrounds
        if self.app.hollywood_art_offered():
            settings['hollywood_art'] = state.hollywood_art
        if self.app.dsi_offered():
            settings['dsi_backgrounds'] = DSI_BACKGROUNDS_NAMES[dsi_backgrounds_value(state.dsi_backgrounds, state.dsi_pixels)]
        if self.app.smartphone_music_offered():
            settings['smartphone_music'] = state.smartphone_music
        if self.app.portrait_addon_offered():
            settings['ch_portraits'] = state.ch_portraits
        game = getattr(self.app.library, 'game_id', None)
        offered = self.backdrops_offered()
        if len(offered) > 1:
            from .menu import backdrop_value
            names = offered_names('backdrop', game, offered)
            settings['backdrop'] = current_name(names, backdrop_value(state.hd_backdrop, state.ch_backdrop, offered))
            settings['backdrop_names'] = names
        if self.app.dim_backdrops_offered():
            settings['dim_backdrops'] = state.dim_backdrops
        if self.app.ch_43_offered():
            settings['ch_43'] = state.ch_43
        if self.app.cast_couples_offered():
            settings['cast_couples'] = state.cast_couples
        if self.app.date_salvage_offered():
            settings['date_salvage'] = state.date_salvage
        if self.app.ch_dialogue_offered():
            names = offered_names('ch_dialogue', game, self.app.ch_dialogue_choices())
            settings['ch_dialogue'], settings['ch_dialogue_names'] = current_name(names, state.ch_dialogue), names
        if self.app.claire_powerups_offered():
            from .desktop_pause_hd import CLAIRE_POWERUPS_NAMES
            settings['claire_powerups'] = CLAIRE_POWERUPS_NAMES[state.claire_powerups]
        if self.app.claire_round_style_offered():
            from .desktop_pause_hd import ROUND_STYLE_NAMES
            settings['claire_round_style'] = ROUND_STYLE_NAMES[state.claire_round_style]
        if self.app.minigames_offered():
            settings['arena_minigames'] = state.arena_minigames
        if self.app.unlimited_hints_offered():
            settings['unlimited_hints'] = getattr(state, 'unlimited_hints', False)
        if self.app.sd_portraits_offered():
            from .desktop_pause_hd import SD_PORTRAITS_NAMES
            settings['sd_portraits'] = SD_PORTRAITS_NAMES[state.sd_portraits]
        if self.app.sd_tints_offered():
            settings['sd_tints'] = state.sd_tints               # ...with the SD Portraits add-on
        from .desktop_pause_hd import SKIP_AHEAD_NAMES
        settings['skip_ahead'] = SKIP_AHEAD_NAMES[state.skip_ahead]                 # (a choice since F4)
        settings['undo'] = state.undo
        settings['show_read_lines'] = getattr(state, 'show_read_lines', False)       # (G2)
        settings['story_corrections'] = getattr(state, 'story_corrections', True)   # (ROADMAP 3.61)
        if self.app.restore_sd_scenes_offered():
            settings['restore_sd_scenes'] = getattr(state, 'restore_sd_scenes', True)
        settings['show_picked_choices'] = getattr(state, 'show_picked_choices', False)
        settings['show_unseen_counts'] = getattr(state, 'show_unseen_counts', False)     # (3.65 (2))
        from .desktop_pause_hd import SHOW_TROPHIES_NAMES
        settings['show_trophies'] = SHOW_TROPHIES_NAMES[getattr(state, 'show_trophies', 'earned')]     # (C4: Extras)
        if getattr(state, 'show_trophies', 'earned') != 'off':
            earned, left = self.app.trophy_summary()                    # (G5: the count, opening the list)
            if earned or left:
                settings['trophy_count'] = f'Trophies: {len(earned)} of {len(earned) + len(left)}'
        settings['my_stats'] = 'My Stats'                               # (3.84: the open game's page)
        if self.app.bonus_scenes_offered():
            from .desktop_pause_hd import BONUS_SCENES_NAMES
            settings['bonus_scenes'] = BONUS_SCENES_NAMES[getattr(state, 'bonus_scenes', 'off')]  # (C4: this game's)
        if self.app.grids_as_memory_offered():
            settings['grids_as_memory'] = state.grids_as_memory     # ...with SHS '11's addon
        if self.app.word_grid_skin_offered() and state.arena_minigames:
            settings['word_grid_skin'] = state.word_grid_skin       # ...with the HD bundle's word game art
        if self.app.arena_skin_offered() and state.arena_minigames:
            settings['arena_skin'] = state.arena_skin               # ...with the X360 addon
        if self.preferred_language_offered():
            settings['preferred_language'] = self.language_name(state.preferred_language)
            settings['preferred_language_names'] = {language: self.language_name(language) for language in TITLE_LANGUAGES}
        offered = self.app.title_music_offered()
        if len(offered) > 1:                            # (one tune alone chooses nothing)
            # (the built-in games in their names' order, the episode lists'; then the add-ons' as offered)
            names = {key: name for key, name in offered_names('title_music', game).items() if key in offered}
            settings['title_music'] = current_name(names, self.app.title_music_choice())
            settings['title_music_names'] = names
        # The add-on rows of the game open (owner, 2026-11-28): an add-on game's own on its Add-Ons, SHS's and CoD's own
        # in their General and Extras (desktop_pause_hd.option_rows; game_chooser.addon_rows)
        from .game_chooser import ADDON_ROWS
        allowed = self.app.addon_rows()
        for key in ADDON_ROWS - allowed:
            settings.pop(key, None)
        settings['addon_game'] = self.app.game_view is not None
        if self.app.game_view is not None:              # (its Help & About: ADDON_HELP_PLAN.md B2)
            settings['help_game'] = self.app.game_view['sub']
            settings['help_game_title'] = self.app.game_view['title']
        # Data Management's rows (main menu only).
        if self.app.library.listed_addons:
            settings['manage_addons'] = True
        # (Delete Library is the game chooser's; an add-on game has Delete <Game>: owner, 2026-12-09, ROADMAP 3.69)
        for key in ('add_episodes', 'open_library', 'library_info', 'storage', 'verify_library', 'reset_names',
                    'delete_saves', 'reset_settings', 'back_up', 'restore', 'sync_send', 'sync_receive') + EPISODE_LISTS:
            settings[key] = True
        settings['report_help'] = True
        from .episode_sets import table
        if self.app.picker_available() and table(self.app.sets_key()) is not None:
            settings['missing_episodes'] = True         # (ROADMAP 3.90: a game whose episodes the app knows)
        if self.name_pages().names():
            settings['edit_names'] = True               # (a game with names the player typed for its other episodes)
        if self.app.game_view is not None:
            settings['delete_game'] = True
            settings['delete_game_label'] = f'Delete {self.app.game_view["title"]}'
        if getattr(state, 'show_trophies', 'earned') == 'off':
            settings.pop('mark_trophies', None)          # (Show Trophies off hides Mark Trophies too; owner, 2026-11-28)
        sync = getattr(self.app, 'sync', None)
        if sync is not None:
            settings.update(sync.switches())            # Sync's send page
        if self.app.picker_available():
            settings['rebuild_previews'] = True
        if self.app.split_packs_offered():
            settings['split_packs'] = True              # (SHS, with a pack to split; owner, 2026-12-05)
        if self.app.hd_art_offered():
            settings['rebuild_hd_art'] = True
        if getattr(self.app, 'file_picker', None) is None:
            # A computer's own file browser chooses them; a phone's backups and exports stay in the app's own folder (USER_FOLDER_ROOT).
            for key in ('backup_folder', 'export_folder'):
                settings[key] = self.app.folder_label(key)
        settings['check_updates'] = self.app.settings.check_for_updates
        names = self.app.start_in_names()
        settings['start_in'], settings['start_in_names'] = names[self.app.settings.start_in], names
        settings['aspect_ratio'] = ASPECT_NAMES[self.app.settings.aspect(self.app.fixed_window)]
        from .vector_text import sizable
        if sizable(getattr(self.app, 'library', None)):
            settings['text_size'] = text_size.NAMES.get(getattr(state, 'text_size', 'normal'), 'Normal')
        settings['menu_text_size'] = text_size.NAMES.get(getattr(state, 'menu_text_size', 'normal'), 'Normal')
        settings['text_animation'] = TEXT_ANIMATION_NAMES.get(state.text_animation, TEXT_ANIMATION_NAMES['letters'])
        settings['autoplay_speed'] = AUTOPLAY_SPEED_NAMES.get(getattr(state, 'autoplay_speed', 'normal'),
                                                              AUTOPLAY_SPEED_NAMES['normal'])
        settings['skip_sound_prompt'] = state.skip_sound_prompt         # Sound's, on the main menu only
        settings['up_next'] = getattr(state, 'up_next', True)           # (Reading's, the same)
        if graphics.controller_connected():
            settings['controller_confirm'] = CONFIRM_NAMES[state.controller_confirm]
            settings['controller_confirm_note'] = CONFIRM_NOTE
            settings['grid_controls'] = GRID_CONTROLS_NAMES[state.grid_controls]
            settings['controller_vibration'] = graphics.vibration_source() == 'controller'
        if self.app.warp_lock_offered():
            settings['unlock_warp'] = True
        return settings

    def preferred_language_offered(self):
        """Whether Preferred Language changes something: an episode titled in another language, or an add-on's stories with
        their translations (DSi, SHS '11, the Creator's)."""
        return (self.translated_titles() or self.app.dsi_language_offered() or self.app.shs11_language_offered()
                or self.app.story_language_offered())

    def translated_titles(self):
        """Whether any episode has a title in another language, so Preferred Language changes its titles."""
        if self._translated is None:
            self._translated = any(len(set(record['titles'])) > 1 for record in self.library.episodes)
        return self._translated

    _translated = None

    def language_name(self, language):
        """A title language's name from the game's own menu strings (SD's 118-122), else its code."""
        try:
            return self.app.renderer.strings[118 + TITLE_LANGUAGES.index(language)]
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            return language

    def backdrops_offered(self):
        """General's Backdrop choices this game has the art for (owner, 2026-11-28; C2 third pass 3b): Off, SHS HD's
        collage, then each held add-on's (Application.ch_backdrops_offered); one alone is nothing to choose."""
        return (['off'] + (['hd'] if self.backdrop_available() else [])
                + [key for key in self.app.ch_backdrops_offered() if key != 'off'])

    def backdrop_available(self):
        """Whether the "SHS HD Backdrop" switch has a backdrop to show: SHS HD's own collage (resource 10)."""
        return True

    def keep(self, **values):
        """Options' new values, saved. One that can't be written (a full disk, a folder that's read-only) says so and goes
        back to what it was, so a row never shows what isn't kept (audit MENU-2, 2026-12-28). Whether they were kept."""
        state = self.app.state
        before = {key: getattr(state, key) for key in values}
        for key, value in values.items():
            setattr(state, key, value)
        try:
            state.persist()
        except OSError as error:
            for key, value in before.items():
                setattr(state, key, value)
            self.app.message = f"That option couldn't be saved: {error.strerror or error}"
            logging.warning('Could not save %s: %s', ', '.join(values), error)
            return False
        return True

    def set_volume(self, which, value):
        value = min(1.0, max(0.0, value))
        state = self.app.state
        key = 'music_volume' if which == 'music' else 'sound_volume'
        changed = round(value * 100) != getattr(state, key)
        if not changed:
            return
        if not self.keep(**{key: round(value * 100)}):
            self.drag = None                        # (let go of: every further step would say it again)
            return
        self.app.menu_music_changed()
        # `SHSWidgetMenu::sliderChanged` previews (ui_sound.py), as in the pause menu (desktop.Desktop._set_volume).
        if which == 'music' and state.music and value > 0:
            self.app.ui_sound('MUSIC_SLIDER_SOUND', volume=value, when_idle=True)
        elif which != 'music':
            self.app.ui_sound('SOUND_SLIDER_SOUND', when_idle=True)

    def choose(self, key, value):
        """A value picked on an option's choice page (desktop_pause_hd.CHOICE_NAMES)."""
        state = self.app.state
        if key == 'start_in':
            self.app._attempt(lambda: self.app.settings.set_start_in(value))
        elif key == 'aspect_ratio':
            self.app._attempt(lambda: self.app.set_aspect_ratio(value))
        elif key == 'backdrop':
            from .menu import backdrop_parts
            hd, ch = backdrop_parts(value)              # (the side art follows at once)
            if self.keep(hd_backdrop=hd, ch_backdrop=ch) and self.app.game is not None:
                self.app.game.hd_backdrop, self.app.game.ch_backdrop = hd, ch
        elif key == 'dsi_backgrounds' and value in DSI_BACKGROUNDS_NAMES:
            # Extras' DSi Backgrounds: Off, or on with its pixels Sharp or Smooth (desktop_pause_hd.DSI_BACKGROUNDS_NAMES).
            if self.keep(dsi_backgrounds=value != 'off', dsi_pixels=value if value != 'off' else state.dsi_pixels):
                self.app.apply_dsi()
        elif key in self.CHOSEN and self.keep(**{key: value}):
            if key == 'preferred_language':
                self.app.picker = None                  # the pickers' captions follow the language
                self.app.apply_dsi()                    # ...and the add-ons' stories (the library and a paused episode)
            elif self.CHOSEN[key]:
                getattr(self.app, self.CHOSEN[key])()

    # An option picked on a choice page -> what carries it further at once, if anything (the menu's own look follows the
    # state as it's drawn: HdUi.look_source). Title Screen Music's plays the new tune from its start.
    CHOSEN = dict(preferred_language=None, controller_confirm='sync_controller', grid_controls=None, text_animation=None,
                  text_size=None, menu_text_size='sync_motion', autoplay_speed=None, title_music='play_menu_music', ch_dialogue='apply_ch_dialogue',
                  bonus_scenes='apply_bonus_scenes', skip_ahead='apply_skip_ahead', show_trophies='apply_show_trophies',
                  sd_portraits='apply_sd_portraits', claire_powerups='apply_claire_powerups',
                  claire_round_style='apply_claire_round_style', title_look=None)

    def toggle(self, which):
        if which.startswith('sync_'):
            self.app.sync_flow().toggle(which)          # Sync's send page: what goes (not a saved option)
            self.app.ui_sound('CLICK_SOUND')
            return
        if which == 'check_updates':
            self.app.set_update_check(not self.app.settings.check_for_updates)
            self.app.ui_sound('CLICK_SOUND')
            return
        state = self.app.state
        if not self.keep(**{which: not getattr(state, which)}):
            return
        if which in ('limited_animations', 'dark_mode'):
            self.app.apply_limited_animations()
        if which == 'hires_portraits':
            self.app.apply_hires_portraits()
        if which == 'ms3_characters':
            self.app.apply_ms3_characters()
        if which == 'java_look':
            self.app.apply_java_look()
        if which == 'brew_08_backgrounds':
            self.app.apply_brew_08_backgrounds()
        if which == 'hollywood_art':
            self.app.apply_hollywood_art()
        if which == 'dsi_backgrounds':
            self.app.apply_dsi()
        if which == 'smartphone_music':
            self.app.apply_smartphone_music()
        if which == 'word_grid_skin':
            self.app.apply_word_grid_skin()
        if which == 'grids_as_memory':
            self.app.apply_grids_as_memory()
        if which == 'sd_tints':
            self.app.apply_sd_tints()
        if which == 'skip_ahead':
            self.app.apply_skip_ahead()
        if which == 'show_read_lines':
            self.app.apply_show_read_lines()
        if which == 'story_corrections':
            self.app.apply_story_corrections()
        if which == 'restore_sd_scenes':
            self.app.apply_restore_sd_scenes()
        if which in ('show_picked_choices', 'show_unseen_counts'):
            self.app.apply_show_picked_choices()
        if which == 'undo':
            self.app.apply_undo()
        if which == 'ch_portraits':
            self.app.apply_ch_portraits()
        self.app.menu_music_changed(switched=which == 'music')
        if which == 'vibration' and state.vibration:
            self.app.play_buzz()        # SHSEngine::setVibrationEnabled vibrates once when it is switched on
        if which == 'device_vibration' and state.device_vibration:
            graphics.vibrate()          # (the same: the device's own vibrator)
        if which == 'sound':
            if state.sound:
                # `SHSEngine::setSoundEnabled(true, true)`: the switch's own sound, other effects stopped.
                self.app.ui_sound('SOUND_ON_SOUND', stop_others=True)
        else:
            # The other switches are silent natively; they click as the menu's rows do, as in the pause menu
            # (desktop.Desktop.command, owner's choice 2026-10-23).
            self.app.ui_sound('CLICK_SOUND')

    # ------------------------------------------------------------ rendering

    def sync_height(self):
        """shshd-runtime (General's Aspect Ratio): the menu frame's height (Application.menu_frame) for the screens drawn
        at it (`grows`: SHS HD's main menu and boot screens; Cause of Death's stay 3:4 for now), and for the main menu's
        Options and Help pages over them (their text pages run its height)."""
        width, height = self.app.menu_frame() if hasattr(self.app, 'menu_frame') else FRAME
        wide = width > FRAME[0]                         # (a 4:3 game's menus at 4:3: Application.menu_wide)
        for part in (getattr(self, 'main', None), getattr(self, 'boot', None)):
            if getattr(part, 'grows', False) or (wide and part is getattr(self, 'main', None)):
                part.height = height
        main = getattr(self, 'main', None)
        if main is not None:
            main.width = width
        boot = getattr(self, 'boot', None)
        if boot is not None and hasattr(boot, 'width'):
            boot.width = width                          # (CoD's grey launch screen, as wide as the menus)
        if main is not None and hasattr(self.app, 'menu_top_pad'):
            main.top_pad = self.app.menu_top_pad(height)    # a Title Screen Look's logo keeps below a phone's status bar
        if hasattr(self, 'pause'):
            self.pause.frame_height = height if getattr(getattr(self, 'main', None), 'grows', False) else FRAME[1]
            if hasattr(self.app, 'menu_top_pad'):
                # (its text pages keep clear of a phone's status and navigation bars)
                self.pause.top_pad = self.app.menu_top_pad(self.pause.frame_height)
                self.pause.bottom_pad = self.app.menu_bottom_pad(self.pause.frame_height)

    @staticmethod
    def frame_wide(picture):
        """`picture` at the frame's width in pixels, its own shape kept (a 3:4 one, or a taller frame's)."""
        width = FRAME[0] * S
        return pygame.transform.smoothscale(picture, (width, round(picture.get_height() * width / picture.get_width())))

    def render(self, *, overlay=True, buttons=True):
        """The current screen as a 2x canvas (without the open window when `overlay` is off, and without the main
        menu's buttons when `buttons` is off)."""
        self.sync_height()
        if self.stage == 'episode':
            return self.draw_episode_loading()
        if self.stage in ('loading', 'sound'):
            canvas = self.boot.draw_loading(min(1.0, self.age / LOADING_TIME))
        elif self.stage == 'flash':
            canvas = self.boot.draw_flash(self.flash_age, over_black=self.flash_over_black)
            self.draw_leaving(canvas)
            self.draw_fade(canvas)
            return canvas
        elif self.stage == 'end':
            canvas = self.__dict__.get('end_canvas')
            if canvas is None or canvas.get_size() != self.end_backdrop.get_size():
                canvas = self.end_canvas = pygame.Surface(self.end_backdrop.get_size()).convert()
            canvas.blit(self.end_backdrop, (0, 0))
        else:
            shown = self.pressed or self.focus
            self.main.pressed = shown if shown and shown[0] in ('play', 'airing', 'demand', 'more', 'options', 'help') else None
            # The buttons also show while they slide out under a window that has just opened.
            leaving = self.main.leaving is not None and not self.main.left
            canvas = self.main.draw(buttons=buttons and (leaving or not (self.overlay_active or self.pause_open)))
        if overlay:
            self.draw_overlay(canvas)
        if self.stage == 'main':
            self.draw_leaving(canvas)
        self.draw_fade(canvas)
        return canvas

    def draw_leaving(self, canvas):
        """The in-game pause menu's box zooming out (`zoom_out`)."""
        if self.leaving is not None and not ui_motion.reduced():        # (Limited Animations: gone at once)
            box, ms = self.leaving
            scale = pause_scale(PAUSE_OPEN_MS - ms)
            box = pygame.transform.smoothscale(box, tuple(max(1, round(length * scale)) for length in box.get_size()))
            canvas.blit(box, box.get_rect(center=canvas.get_rect().center))

    def fade_level(self):
        """How far the frame is faded to black, 0..1. Only the frame fades: the backdrop beside it stays (owner)."""
        if self.fade is None:
            return 0.0
        kind, age, _, time = self.fade
        t = float(age >= 0) if ui_motion.reduced() else min(1.0, max(0.0, age) / time)     # (Limited Animations: a cut)
        return t if kind == 'out' else 1 - t

    def draw_fade(self, canvas):
        level = self.fade_level()
        if level > 0:
            keep = round(255 * (1 - level))
            canvas.fill((keep, keep, keep), special_flags=pygame.BLEND_RGB_MULT)

    @staticmethod
    def frame_area(canvas):
        """HD's 3:4 frame in the middle of a 4:3 menu canvas (its middle 768 points, as tall as the frame), where the windows,
        the Options card, notices and busy cards draw at their own size and place; the canvas itself on a 3:4 screen."""
        width = FRAME[0] * S
        if canvas.get_width() <= width:
            return canvas
        return canvas.subsurface(((canvas.get_width() - width) // 2, 0, width, canvas.get_height()))

    def draw_overlay(self, canvas):
        """The open menu-engine window, or the pause menu's Options / Help page, over `canvas` (in its 3:4 middle on a
        4:3 menu: frame_area; Application.input_dx moves taps there)."""
        canvas = self.frame_area(canvas)
        self.windows.hits = []
        if self.stack.stack:
            current = self.stack.current
            if self.window_slides():
                # It slides in from the right, as `notifyNewMenu` (00027bd0) moves in a window whose entrance is not 20.
                layer = pygame.Surface(canvas.get_size(), pygame.SRCALPHA).convert_alpha()
                self.windows.draw(layer, current, variables=self.variables(), pressed=self.pressed or self.focus,
                                  body_scroll=self.body_scroll)
                shift = 0 if ui_motion.reduced() else 1 - ease_in_out(min(1., self.window_ms / PAUSE_OPEN_MS))
                canvas.blit(layer, (round(canvas.get_width() * shift), 0))
                return
            scale = pause_scale(self.window_ms)
            if scale >= 1:
                self.windows.draw(canvas, current, variables=self.variables(), pressed=self.pressed or self.focus,
                                  body_scroll=self.body_scroll)
                return
            layer = pygame.Surface(canvas.get_size(), pygame.SRCALPHA).convert_alpha()
            self.windows.draw(layer, current, variables=self.variables(), pressed=self.pressed or self.focus,
                              body_scroll=self.body_scroll)
            size = tuple(max(1, round(length * scale)) for length in layer.get_size())
            layer = pygame.transform.smoothscale(layer, size)
            canvas.blit(layer, layer.get_rect(center=canvas.get_rect().center))
        elif self.pause_open and self.stage == 'main':
            self.pause.pressed = self.pressed
            layer, self.pause_buttons = self.options_page(self.settings())
            scale = pause_scale(self.pause_ms)
            size = tuple(max(1, round(length * scale)) for length in layer.get_size())
            if size != layer.get_size():
                layer = pygame.transform.smoothscale(layer, size)
            canvas.blit(layer, layer.get_rect(center=canvas.get_rect().center))
            # (the host's controls in the frame's points, faded with the frame: draw_fade comes after)
            place_controls(self.pause, (FRAME[0] / 2, FRAME[1] / 2), scale, space='frame',
                           alpha=1 - self.fade_level())

    _name_pages = None

    def name_pages(self):
        """Edit Names' pages (desktop_names.py)."""
        if self._name_pages is None:
            from .desktop_names import NamePages
            self._name_pages = NamePages(self.app, self)
        return self._name_pages

    _options_page = None            # (options_page_key, the page laid out, its buttons): the last page, while nothing changes

    def options_page(self, settings):
        """The Options page laid out (pause.layout's layer and buttons): while it shows the same and nothing slides or
        moves, the page laid out last, as the chooser's Options (desktop_app_hd.AppCard.draw) and the pause menu over a
        story (Desktop) keep theirs. Laid out every frame it cost ~10 ms a frame on the g54 sitting still (2026-12-10)."""
        pause, state = self.pause, self.pause.state
        fling = state.__dict__.get('fling')             # (a flicked page glides on inside layout: glide_scroll)
        key = None if pause.animating() or getattr(fling, 'moving', False) else (
            repr(sorted(settings.items())), dark_mode.on(), state.screen, state.scroll, state.drag, state.focus, pause.pressed,
            pause.frame_height, getattr(pause, 'top_pad', 0), getattr(pause, 'bottom_pad', 0), id(getattr(pause, 'ui', None)),
            repr(pause.row_pages), repr(pause.row_texts), repr(pause.text_pages),
            pause.entry.look() if getattr(pause, 'entry', None) is not None else None)
        kept = self._options_page
        if key is not None and kept is not None and kept[0] == key:
            return kept[1], list(kept[2])
        layer, buttons = pause.layout(settings)
        # (a switch drawn with a new value has only just started moving)
        self._options_page = (key, layer, list(buttons)) if key is not None and not pause.animating() else None
        return layer, buttons

    def variables(self):
        strings = self.windows.strings()
        return {'275': strings[173 if self.app.state.logging_disabled else 172],
                '277': self.pending_title or ''}

    pending_title = ''
    was_covered = False
    focus = None
    # Defaults for shells built by their own constructor (CodShell's): no fade, a launch flash over the loading screen.
    fade = None
    flash_over_black = False
    pause_buttons = ()
    pause_ms = PAUSE_OPEN_MS
    leaving = None
    window_ms = PAUSE_OPEN_MS
    episode_age = 0.0
    episode_then = None
    episode_canvas = None
    band = None                     # the loading overlay's renderer, once drawn (False without its art)

    # ------------------------------------------------------------ input (frame points)

    def hits(self):
        if self.fade is not None or self.leaving is not None:
            return []                   # nothing takes input while the screen fades or the pause box zooms out
        if self.stack.stack:
            return self.windows.hits if self.window_ms >= PAUSE_OPEN_MS else []
        if self.pause_open and self.stage == 'main':
            if self.pause_ms < PAUSE_OPEN_MS:
                return []
            return [(rect, command) for rect, command in self.pause_buttons]
        return self.main.hits if self.stage == 'main' and self.main.ready else []

    def pointer_down(self, point):
        self.pressed = None
        for rect, command in reversed(self.hits()):
            if rect.collidepoint(point):
                self.pressed = command
                area = self.pause.scroll_area if command in (c for _, c in self.pause_buttons) else None
                if command[0] == 'pause_slider':
                    self.drag = ('slider', command[1])
                    self.set_volume(command[1], (point[0] - 143) / 460)
                elif area is not None and area.collidepoint(point):
                    # A scrolling page (a text page, or rows too many for the frame): the press scrolls once it
                    # moves, else it is a tap on what it began on.
                    self.drag = scroll_press(self.pause.state, point[1])[:4]
                    if self.drag[3]:
                        self.pressed = None         # (a press that caught a glide taps nothing)
                return

    def pointer_move(self, point):
        if self.drag is None:
            return
        if self.drag[0] == 'slider':
            self.set_volume(self.drag[1], (point[0] - 143) / 460)
        elif self.drag[0] == 'scroll':
            self.drag = drag_scroll(self.pause.state, self.drag, point[1])
            if self.drag[3]:
                self.pressed = None                 # (a scroll: nothing it began on is pressed, or clicks)

    def pointer_up(self, point):
        pressed, self.pressed, drag, self.drag = self.pressed, None, self.drag, None
        scroll_release(self.pause.state, drag)
        if pressed is None or pressed[0] == 'pause_scroll' or (drag is not None and (drag[0] != 'scroll' or drag[3])):
            return
        for rect, command in reversed(self.hits()):
            if rect.collidepoint(point) and command == pressed:
                self.activate(command)
                return

    def key(self, key):
        if self.fade is not None:
            return None
        if self.pause_open and self.stage == 'main' and not self.stack.stack:
            command = self.pause.key(key)
            if command is not None and command[0] == 'pause_volume':
                self.set_volume(command[1], self.settings()[command[1] + '_volume'] + command[2])
                return None
            if command is not None:
                self.activate(command)
            return command
        targets = [command for _, command in self.hits()]
        focus = self.focus if self.focus in targets else None
        if focus_step(key):
            self.focus = step_focus(targets, focus, focus_step(key))
        elif key in KEYS_ACTIVATE and (focus is not None or len(targets) == 1):
            self.activate(focus or targets[0])
            return focus or targets[0]
        elif key in KEYS_ACTIVATE and targets:
            self.focus = targets[0]         # nothing highlighted: Enter (a controller's confirm) shows where it is
        return None

    def wheel(self, dy):
        if self.pause_open and self.stage == 'main':
            state = self.pause.state
            state.scroll = min(state.max_scroll, max(0.0, state.scroll - dy * 40))
        elif self.stack.stack and self.windows.body_rect is not None:
            limit = max(0.0, self.windows.body_height - self.windows.body_rect.height + 30)
            self.body_scroll = min(limit, max(0.0, self.body_scroll - dy * 40))

    def back(self):
        """Escape / back: close the topmost window or page. Returns whether anything was open."""
        if self.fade is not None:
            return True
        if self.stack.stack:
            self.close_window()
            return True
        if self.pause_open:
            if not self.name_pages().leaving() and self.pause.back():
                self.pause_open = False
            return True
        return False

    def ask_sound(self):
        """"Play with sound?" (or its music form), or with Sound's Skip Sound Prompt on, the answer that goes on."""
        if getattr(self.app.state, 'skip_sound_prompt', False):
            # Sound's Skip Sound Prompt: on as "Play with sound?" answered goes (action 1: SHS HD's EA flash, CoD's
            # fade through black), Music and Sound as set.
            self.perform(1)
        else:
            self.stack.queue(self.MUSIC_MENU if self.app.external_music() else self.SOUND_MENU)
            self.window_ms = 0

    def close_window(self):
        if self.stage == 'sound':
            return                       # the question has to be answered
        if self.stack.stack and self.stack.current == self.CONFIRM_MENU and self.declined is not None:
            # Back is the question's No, where No does something: "Replace Saved Episodes?" closed so left the whole import
            # undone without a word (audit IMP-15).
            self.perform(self.DECLINE_ACTION)
            return
        self.stack.pop()
        self.body_scroll = 0.0
        if self.stage == 'end' and not self.stack.stack:
            self.app.leave_end_menu()

    # ------------------------------------------------------------ commands

    MAIN_OPTIONS = ('play', 'airing', 'demand', 'more', 'options', 'help')

    def activate(self, command):
        kind = command[0]
        if kind in self.MAIN_OPTIONS and self.stage == 'main' and not (self.overlay_active or self.pause_open):
            self.main.leave()           # `animateMainMenuButtonsOut(0)`, under whatever opens
        if kind in ('play', 'airing', 'demand'):
            style = {'demand': 'list', 'airing': 'airing'}.get(kind, 'tile')
            self.app.open_picker(restore=kind == 'play', style=style)
        elif kind == 'more':
            self.app.command(('switch_games',))         # upstream's Switch Game, in place of EA's store page
        elif kind == 'options':
            self.pause.reset()
            self.pause.state.screen, self.pause_open, self.pause_ms = 'options', True, 0
        elif kind == 'help':
            self.pause.reset()
            self.pause.state.screen, self.pause_open, self.pause_ms = 'help', True, 0
        elif kind == 'item':
            self.body_scroll = 0.0
            self.stack.press(self.data.action(command[1]))
        elif kind == 'pause_open':
            if command[1] == 'privacy':
                self.open_legal_page()
            else:
                self.pause.open(command[1])
        elif kind == 'pause_action' and str(command[1]).startswith('legal:'):
            # A row of the legal page: the window's own item ("Exit Game?" before the link, as the window had it).
            self.body_scroll = 0.0
            self.stack.press(self.data.action(int(command[1][6:])))
        elif kind == 'pause_back':
            if not self.name_pages().leaving() and self.pause.back():
                self.pause_open = False
        elif kind == 'pause_toggle':
            self.toggle(command[1])
        elif kind == 'pause_cycle' and len(command) > 2 and command[1] == 'skip_promos':
            # Skip Promos' page: the kind picked switches, and the page stays (desktop_pause_hd.MULTI_CHOICES).
            from .promo_lines import toggled
            state = self.app.state
            if self.keep(skip_promos=toggled(state.skip_promos, command[2])) and self.app.game is not None:
                self.app.game.skip_promos = state.skip_promos
        elif kind == 'pause_cycle' and len(command) > 2:
            self.choose(command[1], command[2])
            self.pause.back()                           # a choice page: back to its option's page
        elif kind == 'pause_cycle' and command[1] in ('preferred_language', 'controller_confirm', 'grid_controls',
                                                      'autoplay_speed', 'text_size', 'menu_text_size', 'text_animation',
                                                      'skip_ahead'):
            # A row stepped to its next value
            from .dialogue_animation import TEXT_ANIMATIONS
            from .menu import AUTOPLAY_SPEEDS, SKIP_AHEAD_MODES
            values = dict(preferred_language=TITLE_LANGUAGES, controller_confirm=tuple(CONFIRM_NAMES), grid_controls=('tap', 'hold'),
                          autoplay_speed=AUTOPLAY_SPEEDS, text_size=tuple(text_size.SIZES), menu_text_size=tuple(text_size.SIZES),
                          text_animation=TEXT_ANIMATIONS,
                          skip_ahead=SKIP_AHEAD_MODES)[command[1]]
            current = getattr(self.app.state, command[1])
            self.choose(command[1], values[(values.index(current if current in values else values[0]) + 1) % len(values)])
        elif kind == 'pause_cycle' and command[1] in ('backup_folder', 'export_folder'):
            self.app.choose_folder(command[1])
        elif kind == 'pause_cycle' and command[1] == 'aspect_ratio':
            self.app._attempt(lambda: self.app.set_aspect_ratio(self.app.next_aspect_ratio()))
        elif kind == 'pause_cycle' and command[1] == 'start_in':
            choices = list(self.app.start_in_names())
            self.app._attempt(lambda: self.app.settings.set_start_in(
                choices[(choices.index(self.app.settings.start_in) + 1) % len(choices)]))
        elif kind == 'pause_action' and command[1] == 'unlock_warp':
            if self.app.unlock_warp():
                self.open_window(WARP_UNLOCKED_MENU)
        elif kind == 'pause_action' and command[1] == 'trophy_count':
            # G5 (owner, 2026-11-29): the open game's trophies, still to earn and earned
            self.pause.show_text('extras:trophies', 'Trophies', self.app.trophy_list_text(), 'options:marks')
        elif kind == 'pause_action' and command[1] == 'my_stats':
            # ROADMAP 3.84 (owner, 2026-12-28): the open game's episodes finished, lines read and trophies
            self.pause.show_text('extras:stats', 'My Stats', self.app.my_stats_text(), 'options:marks')
        elif kind == 'pause_action' and command[1] == 'library_info':
            # (a job: in a game, its add-ons are found by reading its episodes' files: ROADMAP 3.69)
            self.app.start_data_job('Reading library', lambda library: self.app.library_info(library),
                                    lambda text: self.pause.show_text('data:info', 'Library Info', text, 'data:library'))
        elif kind == 'pause_action' and command[1] == 'delete_game':
            title = self.app.game_view['title'] if self.app.game_view is not None else ''
            self.pause.show_rows('data:delete_game', f'Delete {title}', [
                ('delete_game:keep', 'Keep Names & Settings'), ('delete_game:all', 'Delete Names & Settings Too')],
                'data:library', text=self.app.delete_game_text())
        elif kind == 'pause_action' and command[1].startswith('delete_game:'):
            names = command[1] == 'delete_game:all'
            title = self.app.data_title('delete_game')
            self.confirm(f'Delete {title}?', f'{title} will be deleted'
                         + (', with its names and own settings.' if names else '; its names and own settings stay.')
                         + ' This cannot be undone.', 'Delete', lambda: self.app.delete_game(names))
        elif kind == 'pause_action' and command[1] == 'edit_names':
            self.name_pages().open()
        elif kind == 'pause_action' and str(command[1]).startswith(('name:', 'name_save')):
            self.name_pages().command(command[1])
        elif kind == 'report':
            self.app.open_report()
        elif kind == 'name_key':
            self.name_pages().press(command[1])
        elif kind == 'name_field':
            self.name_pages().tapped()
        elif kind == 'pause_action' and command[1] in EPISODE_LISTS:
            self.app.open_choice(command[1])
        elif kind == 'pause_action' and command[1] == 'manage_addons':
            self.app.addon_pages().open()
        elif kind == 'pause_action' and command[1].startswith('addon'):
            self.app.addon_pages().command(command[1])
        elif kind == 'pause_action' and command[1] == 'sync_send':
            self.app.sync_flow().show_send_page()
        elif kind == 'pause_action' and command[1] == 'sync_receive':
            self.app.sync_flow().receive()
        elif kind == 'pause_action' and command[1] == 'sync_find':
            self.app.sync_flow().find()
        elif kind == 'pause_action' and command[1].startswith('sync_device:'):
            self.app.sync_flow().choose(command[1])
        elif kind == 'pause_action' and command[1] == 'sync_none':
            pass                                        # "Looking for receivers...": nothing to press yet
        elif kind == 'pause_action' and command[1] == 'delete_library':
            self.app.confirm_delete_library()
        elif kind == 'pause_action' and command[1] == 'back_up':
            self.app.start_back_up()
        elif kind == 'pause_action' and command[1] == 'restore':
            self.app.show_backups()
        elif kind == 'pause_action' and command[1] == 'restore_file':
            self.app.choose_backup()
        elif kind == 'pause_action' and command[1] == 'restore_newer':
            self.notify(*self.app.NEWER_BACKUP)
        elif kind == 'pause_action' and command[1].startswith('restore:'):
            self.app.restore_progress(command[1])
        elif kind == 'pause_action' and command[1] == 'storage':
            self.app.start_data_job('Measuring storage', self.app.storage_text, lambda text: self.pause.show_text(
                'data:storage', 'Storage', text, 'data:library'))
        elif kind == 'pause_action' and command[1] == 'split_packs':
            self.app.open_split_packs()
        elif kind == 'pause_action' and command[1].startswith('split:'):
            self.app.split_command(command[1])
        elif kind == 'pause_action' and command[1] == 'reset_settings':
            # In a game it asks what to put back (owner, 2026-12-09; ROADMAP 3.69): the complete reset, with Start In
            # and the folders, is the game chooser's.
            from .data_scope import possessive
            own = possessive(self.app.data_title('reset_settings'))
            self.pause.show_rows('data:reset_settings', 'Reset Settings',
                                 [(f'reset_settings:{part}', label) for part, label in self.app.RESET_PARTS],
                                 'options:data',          # (v1.2.1 smoke: 'data' isn't a page; Back stopped the app)
                                 text=f"Put back {own} own settings, the options every game shares, or both. "
                                      'Saves, names and the other games\' own settings stay.')
        elif kind == 'pause_action' and str(command[1]).startswith('reset_settings:'):
            from .data_scope import possessive
            part = command[1].split(':', 1)[1]
            own = possessive(self.app.data_title('reset_settings'))
            what = {'game': f'{own} own settings (its look, music, hints and mini-game options) go',
                    'shared': 'The options every game shares (sound, text, Autoplay, Skip Ahead...) go',
                    'both': f'{own} own settings and the options every game shares go'}[part]
            self.confirm('Reset Settings?', f'{what} back to their defaults. Saves and names stay.', 'Reset',
                         lambda: self.notify(*self.app.reset_settings(part)))
        elif kind == 'pause_action' and command[1] in DATA_CONFIRMATIONS:
            title, message, verb = DATA_CONFIRMATIONS[command[1]]
            action = getattr(self.app, command[1])
            if command[1] in DATA_JOBS:
                busy, done = DATA_JOBS[command[1]]
                run = lambda: self.app.start_data_job(busy, action, getattr(self.app, done))
            else:
                run = lambda: self.notify(*action())
            self.confirm(title, message.replace('~game~', self.app.data_title(command[1])), verb, run)
        elif kind == 'pause_action' and command[1] == 'missing_episodes':
            self.app.open_missing(restore=False)
        elif kind == 'pause_action' and command[1] == 'add_episodes':
            self.app.command(('browse', 'episodes'))
        elif kind == 'pause_action' and command[1] == 'open_library':
            self.app.command(('browse', 'library'))
        elif kind == 'pause_link':
            # Not a native row (EULA/Privacy/Terms are full menu rows, never an inline link in a text page's own
            # body) -- a link inside override text (`help_text_overrides.py`) reuses the app's own "Exit Game?"
            # confirmation (menu 17, title/body strings 93/94) exactly the way those rows do: action 18 behind
            # its own Yes button already opens whatever `self.link` holds.
            self.link = command[1]
            self.stack.queue(self.LEAVE_MENU)

    def perform(self, number):
        """`SHSEngine::doMenuEngineAction` for the actions the menus of this shell use."""
        state = self.app.state
        if number in (self.CONFIRM_ACTION, self.DECLINE_ACTION):    # a Data Management confirmation's Yes (or its No)
            self.stack.clear()
            action = self.confirmed if number == self.CONFIRM_ACTION else self.declined
            self.confirmed = self.declined = None
            if action is not None:
                self.app._attempt(action)
            return
        if number == 0:                                   # "Play with sound?" -> No
            state.music = state.sound = False
            self.app._attempt(state.persist)     # (not saved: it holds until the app closes)
        elif number in (2, 3):                            # Yes
            state.music = state.sound = True
            self.app._attempt(state.persist)
        elif number == 4:                                 # "Continue playing your music?" -> Yes: keep the other app's
            state.music, state.sound = False, True
            self.app._attempt(state.persist)
        elif number == 1:                                 # the answer is in: on to the EA flash
            self.stack.clear()
            self.stage, self.flash_age = 'flash', 0.0
            self.app.play_asset(JINGLE)
        elif number == 9:                                 # close every window
            self.stack.clear()
            if self.stage == 'end':
                self.app.leave_end_menu()
        elif number in self.URLS:                              # EULA / privacy policy / terms: remember the link, ask to leave
            self.link = self.windows.strings()[self.URLS[number]]
        elif number == 17:                                # usage sharing
            self.stack.queue(self.ENABLE_MENU if state.logging_disabled else self.DISABLE_MENU)
        elif number in (19, 20):
            state.logging_disabled = number == 19
            self.app._attempt(state.persist)
        elif number == 18:                                # "Exit Game?" -> Yes: open the link in the browser
            self.stack.clear()
            if self.link:
                self.app.open_url(self.link)
        elif number in (21, 22):                          # end menu: Now Airing / Episodes On Demand -> the picker
            self.stack.clear()
            self.app.leave_end_menu(picker=True, style='list' if number == 22 else 'airing')
        elif number == 23:                                # More EA Games -> Switch Game
            self.stack.clear()
            self.app.command(('switch_games',))
        elif number == 24:                                # Main Menu
            self.stack.clear()
            self.app.leave_end_menu()
        elif number == 25:                                # Replay
            self.stack.clear()
            self.app.leave_end_menu(replay=True)
        elif number == 10 and self.pending_yes is not None:    # Delete Saved Game? -> Yes
            callback, self.pending_yes = self.pending_yes, None
            self.stack.clear()
            callback()
        elif number == UP_NEXT_ACTION:                    # the end menu's Up Next (this player's own: ROADMAP 3.80)
            self.stack.clear()
            self.app.leave_end_menu(up_next=self.windows.up_next)

    # Data Management's confirmations and notices: windows of this player's own in the shell's menu engine
    # (menu_engine.MenuEngineData.add_window), drawn as "Delete Saved Game?" is.
    CONFIRM_MENU, NOTICE_MENU, CONFIRM_ACTION = CUSTOM_MENUS, CUSTOM_MENUS + 1, CUSTOM_MENUS
    DECLINE_ACTION = CUSTOM_MENUS + 1   # (an action number: its own namespace, apart from the menus')
    confirmed = None                # what the confirmation window's Yes does
    declined = None                 # what its No does, when it does something (else it only closes)

    def confirm(self, title, message, verb, action, cancel=None, decline='No'):
        """Ask before a Data Management action: `title` and `message`, No (or `decline`: Add Content's font notice
        has OK) and `verb` (orange, as a Yes is); `verb` runs `action`, No runs `cancel` if given (Add Content's
        question goes on either way)."""
        no = ((ENGINE, self.DECLINE_ACTION),) if cancel is not None else ((BACK, 0),)
        self.data.add_window(self.CONFIRM_MENU, title, message, ((decline, no),
                                                                (verb, ((ENGINE, self.CONFIRM_ACTION),))))
        self.confirmed, self.declined = action, cancel
        self.open_window(self.CONFIRM_MENU)

    def notify(self, title, message):
        """A notice with an OK (what a Data Management action did)."""
        self.data.add_window(self.NOTICE_MENU, title, message, (('OK', ((BACK, 0),)),))
        self.open_window(self.NOTICE_MENU)

    def open_window(self, menu):
        """Open menu-engine window `menu` with its entrance (it zooms in, as `showInter`'s windows do)."""
        self.stack.queue(menu)
        self.window_ms = 0

    LEGAL_PAGE = 'help:legal'

    def open_legal_page(self):
        """Help & About's Privacy Policy / EULA / Terms & Conditions: the game's own window (PRIVACY_MENU), its title and
        items as a page of the menu card, sliding in as Help's other pages do and dressed as they are (the Claire Hart
        skin too); each row presses the window's item, so its "Exit Game?" and link are as before (owner, 2026-11-22:
        it was the lone window among the card's pages, unskinned and unslid). Back returns to Help."""
        windows, menu = self.windows, self.data.menu(self.PRIVACY_MENU)
        rows = [(f'legal:{action.id}', windows.item_label(action, None))
                for action in windows.items(self.PRIVACY_MENU) if not action.is_footer_button]
        # (with its message over the rows: "By purchasing and/or using this application...", which a first version
        # of this page left out; owner, 2026-11-22)
        self.pause.show_rows(self.LEGAL_PAGE, windows.text_for(menu.title), rows, 'help',
                             text=windows.text_for(menu.message) or None)

    def confirm_new_game(self, title, callback):
        """Ask "Delete Saved Game?" before starting over an episode that has a save."""
        self.pending_title, self.pending_yes = title, callback
        self.stack.queue(self.DELETE_MENU)
        self.window_ms = 0

    def window_slides(self):
        """"Delete Saved Game?" (entrance byte 0xff) slides in from the right while the episode picker zooms out behind
        it (owner, on the iPad, 2026-10-21). The in-game notices carry 0xff too but zoom on the device, so only this
        window slides."""
        return bool(self.stack.stack) and self.stack.current == self.DELETE_MENU

    def window_layer(self, menu, size):
        """`menu`'s window alone, unpressed, on a transparent layer of `size`: the picture "Delete Saved Game?" slides
        back out with after its "No" (Application.render_picker)."""
        layer = pygame.Surface(size, pygame.SRCALPHA).convert_alpha()
        self.windows.draw(layer, menu, variables=self.variables(), pressed=None, body_scroll=0.)
        self.windows.hits = []
        return layer

    def tick_window(self, seconds):
        if self.stack.stack:
            self.window_ms = (PAUSE_OPEN_MS if ui_motion.reduced() else
                              min(PAUSE_OPEN_MS, self.window_ms + min(seconds, MAX_STEP) * 1000))
