"""The iOS HD build's pause menu (the gear), drawn in HD's 768 x 1024 point frame.

It is UIKit, not game art: the running scene is dimmed and tinted sepia, and a
white rounded panel with a blue border (Pause -> Options / Help & About, and
text pages) is centered on it. Only the blue back button (resource 32) and the
two speaker icons (resource 155) are art; the rest is drawn here from
measurements of `reference/screenshots/pause gear menu`. Text is bold Helvetica
in HD (Arial Bold here). Colors come from the owner's light-mode photos (the first
set had an iOS dark-mode tweak): rows alternate lavender-gray / pink down every card,
1 pt gray rules, a near-white translucent card, and the classic blue/white UISwitch.

The layer is 2x supersampled (1536 x 2048) so the caller's resample stays sharp.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import lru_cache
import re

from . import graphics as pygame
from . import dark_mode
from . import menu_text
from .dark_mode import shade
from . import motion as ui_motion
from PIL import Image

from .desktop_pause import ease_in_out
from .help_text_overrides import ADDON_GAME_HELP, HELP_TEXT_OVERRIDES, addon_about, controls_text, player_page
from . import addon_help
from .menu import MenuStrings
from .pointer import step_focus
from .promo_lines import KINDS as PROMO_KINDS, chosen as promo_chosen, summary as promo_summary
from .text_size import NAMES as TEXT_SIZE_NAMES
from .ui_assets import ImagePack

FRAME = (768, 1024)
from .hd_scale import S
from .addon_features import game_table
BLUE = (41, 104, 221)
HEADER_COLOR, FOOTER_COLOR = (248, 246, 245), (253, 251, 249)
PANEL = FOOTER_COLOR
SWITCH_ROW, SLIDER_ROW_COLOR = (231, 230, 238), (247, 234, 245)     # light-mode photos: rows alternate
PLAIN_ROW = SWITCH_ROW
ROW_BACKGROUND = (250, 249, 247)      # a text page's body
# The card is slightly see-through (the photos show the scene faintly through every row); the
# colors above are what was measured over the sepia backdrop, so the fill is brightened to match.
CARD_ALPHA, TYPICAL_BACKDROP = 240, (150, 130, 100)
LABEL_BLUE = (85, 130, 215)           # row labels are a lighter blue than the title
SEPARATOR = (135, 135, 137)
PANEL_X, PANEL_W, BORDER, RADIUS = 82, 604, 6, 18
HEADER, ROW, FOOT = 112, 88, 86
DIVIDER_ROW = 24                    # a choice page's divider (CHOICE_DIVIDER)
TALL = (30, 993)                      # text pages fill the frame
TITLE_PX, ROW_PX, TEXT_PX, TEXT_PITCH = 56, 28, 28.8, 31
INTRO_PAD = 14                          # points above and below a host row page's text in the skin (the legal page's)
INTRO_LEFT = 31                         # ...and its inset, the rows' labels'
BACK = (14, 13)                       # back button inset from the panel's left / bottom
SLIDER_ROW = 130
SIDE_PANELS_LABEL = 'Side Panels'
CHOICE_HINTS_LABEL = 'Choice & Answer Hints'      # (a typed puzzle's faint answer too, input_hints.py)
SKIP_MINIGAMES_LABEL = 'Ask to Skip Mini-Games'
SKIP_AHEAD_LABEL = 'Skip Ahead'                # the pause menu's row, and its key's action (skip_ahead.py)
UNDO_LABEL = 'Undo'                            # the pause menu's row: back to the last stop kept (undo.py)
# F6 (owner, 2026-11-29): the episode's own save slot, under Undo (F5 / F9 on a keyboard)
SAVE_PROGRESS_LABEL, LOAD_PROGRESS_LABEL = 'Save Progress', 'Load Progress'
HISTORY_LABEL = 'History'                  # G1: the story's last lines and answers (desktop.py's history_text)
JOURNAL_LABEL = 'Quest Journal'                # the pause menu's row in a story with a journal (quest_journal.py)
COD_JOURNAL_LABEL = 'Case Journal'            # ...in CoD's (Claire Hart: Secret in the Shadows' case notes)
SHOW_READ_LINES_LABEL = 'Show Read Lines'      # Extras: a line read before, softer (G2; owner, 2026-11-29)
SHOW_PICKED_LABEL = 'Show Picked Choices'      # Extras: a tick on a story choice's answers picked before (2026-11-29)
SHOW_UNSEEN_LABEL = 'Show Unseen Counts'       # Extras: under that tick, the lines unseen past it (3.65 (2), 2026-12-09)
ALLOW_UNDO_LABEL = 'Allow Undo'                # Extras: keeps a save at each stop and offers that row (owner, 2026-11-06)
UP_NEXT_LABEL = 'Up Next'                      # Reading: the end-of-episode window's row (up_next.py; main menus only)
ALLOW_SKIP_AHEAD_LABEL = 'Allow Skip Ahead'    # Extras: offers that row and key (owner, 2026-11-04)
# ...a choice since F4 (owner, 2026-11-29): every line, or only those read before (menu.SKIP_AHEAD_MODES)
SKIP_AHEAD_NAMES = {'off': 'Off', 'all': 'All Lines', 'read': 'Read Lines Only'}
# Extras' SD Background Tints (owner, 2026-11-25; with the SD Portraits add-on): HD episodes' scenes tinted as their story's
# standard release showed them (content.EpisodeResources._sd_tint).
SD_TINTS_LABEL = 'SD Background Tints'
GRIDS_AS_MEMORY_LABEL = "Use '11's Memory for Word Grid"     # SHS '11's game in place of letter grids (owner, 2026-11-04)
SKIP_AD_INTROS_LABEL = 'Skip Ad Intros'
# Skip Promos (C3, owner 2026-11-28): one row whose page checks the promo kinds to skip (promo_lines.KINDS), each on
# its own: a multi-check page, the choice page's look with a tick on each kind that is on. It replaced Skip Ad Intros
# (its Ad Intros, merged into Surveys & Link Questions 2026-12-09) and Skip Upsell Intros.
SKIP_PROMOS_LABEL = 'Skip Promos'
STORY_CORRECTIONS_LABEL = 'Story Corrections'    # Reading: the original episodes' slips fixed (ROADMAP 3.61, owner 2026-12-12)
RESTORE_SD_SCENES_LABEL = 'Restore SD Scenes'    # ...and HD episodes' scenes as their standard release drew them (2026-12-16)
VIBRATION_SOUND_LABEL = 'Simulated Vibration Sound'
# General's switch for the device's own vibrator (owner, 2026-10-29), offered where the host has one
# (graphics.supports_vibration: Android's, the iPhone's); the simulated sound stays in Sound.
DEVICE_VIBRATION_LABEL = 'Vibration'
AUTOPLAY_LABEL = 'Autoplay Dialogue'           # dialogue advances by itself (this player's); choices still wait
# General's Limited Animations (2026-12-04, for an e-ink display; motion.py): final states at once, no in-between frames
LIMITED_ANIMATIONS_LABEL = 'Limited Animations'
TEXT_SIZE_LABEL = 'Text Size'            # (text_size.py; owner, 2026-12-25)
MENU_TEXT_SIZE_LABEL = 'Menu Text Size'  # (menu_text.py; owner, 2026-12-28)
DARK_MODE_LABEL = 'Dark Mode'            # (dark_mode.py; owner, 2026-12-24)
DISABLE_CHOICE_TIMER_LABEL = 'Disable Choice Timer'     # timed choices wait (this player's)
HIRES_PORTRAITS_LABEL = 'Hi-Res Portraits'      # translated New Rules episodes: the X1i's redrawn faces
MS3_CHARACTERS_LABEL = 'MS3 Characters'         # translated X360 episodes: the April build's looks, else the May build's
JAVA_LOOK_LABEL = "Java '08 Look"               # translated BREW episodes: the Java '08 demo's backdrop, icons and catch game
BREW_08_BACKGROUNDS_LABEL = "'08 Backgrounds"   # '07-badged BREW episodes: '08's art for the shared locations (decision 7B)
HOLLYWOOD_ART_LABEL = 'Use SHW Art in Preview'  # the BREW Surviving Hollywood Preview: the demo's own art (`shshw`; owner,
                                                # 2026-11-19: it was "Hollywood Art")
DSI_BACKGROUNDS_LABEL = 'DSi Backgrounds'       # SHS's own episodes the DSiWare game drew: its two screens (`shsdsi`)
DSI_PIXELS_NAMES = {'sharp': 'Sharp', 'smooth': 'Smooth'}      # ...enlarged with nearest neighbour (Sharp) or smoothly
# Extras' DSi Backgrounds (owner, 2026-11-19): one choice, Off or on with its pixels Sharp or Smooth, in place of Add-Ons'
# switch and its DSi Pixels. The two stay separate settings underneath (menu.MenuState dsi_backgrounds, dsi_pixels).
DSI_BACKGROUNDS_NAMES = {'off': 'Off', **DSI_PIXELS_NAMES}


def dsi_backgrounds_value(enabled, pixels):
    """DSi Backgrounds' choice (DSI_BACKGROUNDS_NAMES) for the two settings."""
    return pixels if enabled and pixels in DSI_PIXELS_NAMES else 'sharp' if enabled else 'off'
# The values Preferred Language gives the stories' translations (languages.language_settings; HD presentation only): the
# DSi's eight stories in its translations, SHS '11's in their own Italian and Creator episodes in their project's other
# languages (resource 6). Each was a choice of its own until 2026-11-18 (DSi Language, '11 Language, Story Language).
DSI_LANGUAGE_NAMES = {'off': 'Off', 'fr': 'Français', 'it': 'Italiano', 'de': 'Deutsch', 'es': 'Español'}
SHS11_LANGUAGE_NAMES = {'off': 'English', 'it': 'Italiano'}
STORY_LANGUAGE_NAMES = {'off': 'Off', 'en': 'English', 'fr': 'Français', 'it': 'Italiano', 'de': 'Deutsch', 'es': 'Español'}
SMARTPHONE_MUSIC_LABEL = 'Smartphone Music'     # translated SHS '11 episodes: the smartphone's music, else none
WORD_GRID_SKIN_LABEL = 'Use Word Grid Skin'     # ...their minigames in the HD word game's look (with its art imported)
CH_PORTRAITS_LABEL = 'HD Portraits in CoD'      # CoD with its portrait addon: Claire Hart's sharper originals
# ...and beside the frame a Claire Hart game's backdrop, in place of SHS HD's collage (owner, 2026-11-25: Classic's green or
# the sequel's violet; a switch, Classic's, until then; menu.CH_BACKDROPS), offered with the art for one
CH_BACKDROP_LABEL = 'Backdrop'
CH_BACKDROP_NAMES = {'off': 'Off', 'classic': 'Claire Hart Classic', 'shadows': 'Secret in the Shadows'}
# General's one Backdrop (owner, 2026-11-28; C2 third pass 3): SHS HD Backdrop's switch and the add-ons' Backdrop as one
# choice each game keeps (menu.backdrop_value / backdrop_parts): Off, SHS HD's collage, or a held add-on's
BACKDROP_LABEL = 'Backdrop'
BACKDROP_NAMES = {'off': 'Off', 'hd': 'SHS HD', **{k: v for k, v in CH_BACKDROP_NAMES.items() if k != 'off'}}
DIM_BACKDROPS_LABEL = 'Dim Backdrops'           # Claire Hart's translations: backdrops darkened as the game drew them
# ...their scenes whole in a 4:3 frame where the window has room (owner, 2026-11-22, as Claire Hart 4:3; renamed 4:3 Scenes
# 2026-11-26 when any add-on's sliced scenes could have it: User Test's)
CH_43_LABEL = '4:3 Layout'     # (4:3 Scenes until 2026-11-28: the menus turn 4:3 with it, C25_43_MENUS_PLAN.md)
# Story UI (owner, 2026-11-19 as Claire Hart Dialogue; Claire Hart UI 2026-11-22 when it took CoD's other screens; four
# choices 2026-11-24; Story UI 2026-11-25, any add-on's skin: CUSTOM_ADDONS_PLAN.md decision 2): CoD's dialogue, choices,
# windows and pause menu in a translated game's dress. Auto gives each game's cases its own (Classic's, the sequel's, an
# add-on's) and leaves CoD's episodes and menus CoD's; a game by name is every episode's and the main menu's screens too
# (but the episode grid). content.skin_entry chooses; the choices are those installed (`ch_dialogue_names`).
CH_DIALOGUE_LABEL = 'Story UI'
CH_DIALOGUE_NAMES = {'off': 'Off', 'classic': 'Claire Hart Classic', 'shadows': 'Secret in the Shadows'}   # (no Auto: per game)
# Extras' SD Portraits (owner, 2026-11-25): SHS's portraits in their standard originals, everywhere or only the pairs the HD
# release redesigned (content.EpisodeResources._sd_original; the originals HD episodes need come from the player's standard
# episodes or the SD Portraits add-on, `shssd`).
SD_PORTRAITS_LABEL = 'SD Portraits'
# Extras' Show Trophies (C4; owner, 2026-11-28): the best-score trophies in the episode lists and bundles' chapter menus.
SHOW_TROPHIES_LABEL = 'Show Trophies'
SHOW_TROPHIES_NAMES = {'off': 'Off', 'earned': 'Show Earned', 'all': 'Show All'}
# Extras' Bonus Scenes (C4 stage 5; owner, 2026-11-28), each game its own: a bonus scene the player's score missed.
BONUS_SCENES_LABEL = 'Bonus Scenes'
BONUS_SCENES_NAMES = {'off': 'Off', 'ask': 'Ask', 'always': 'Always Show'}
SD_PORTRAITS_NAMES = {'off': 'Off', 'all': 'Everywhere', 'redesigns': 'Redesigns Only'}
CLAIRE_POWERUPS_LABEL = 'Power-Ups'           # Claire Hart's rounds' four power-ups (R2, owner, 2026-11-20)
CLAIRE_POWERUPS_NAMES = {'once': 'Once Each Round', 'unlimited': 'Unlimited', 'off': 'Off'}
# ...and which game's rules and screen a round plays under (owner's idea, 2026-11-24; claire_round_style.py), offered with
# both rounds add-ons, beside Power-Ups (plan S2)
ROUND_STYLE_LABEL = 'Round Style'
ROUND_STYLE_NAMES = {'own': "Each Game's Own", 'classic': 'Claire Hart Classic', 'shadows': 'Secret in the Shadows'}
UNLIMITED_HINTS_LABEL = 'Unlimited Hints'       # an add-on's recharging Hint never waits (manifest hint_setting; H8c)
ARENA_MINIGAMES_LABEL = 'Use Translated Mini-Games'      # translated episodes' real minigames, else timed choices
ARENA_SKIN_LABEL = 'Use X360 Arena Skin'        # ...New Rules' arena in the X360 prototype's look (its addon imported)
# (Each switch's game tag before its label, SWITCH_BADGES, is retired: owner, 2026-11-28, C2 third pass 2b. Each game's
# Options hold only its own rows; tinted game names inside labels stay, LABEL_TINTS.)
# A label naming another game names it in that game's colour (owner, 2026-11-02): key -> the tag whose name in the label
# is coloured.
LABEL_TINTS = {'arena_skin': 'SHSX360', 'hollywood_art': 'SHW'}
BADGE_PX, BADGE_PAD, BADGE_HEIGHT, BADGE_GAP = 20, 9, 30, 12


def legacy_tag(tag):
    """(text, colour) of a game's tag in a profile's LEGACY_GAMES, or None."""
    from .games import GAMES
    for game in ('shs', 'cod'):
        legacy = game_table(game, 'LEGACY_GAMES', {}).get(tag)
        if legacy is not None:
            return legacy['badge'], legacy['color']
    return None

# High School Story's (owner, 2026-12-01; HSS_HU_PLAN.md D17): its cast couples date (hss_services), off by default
CAST_COUPLES_LABEL = 'Cast Couples'
# ...and its Date Salvage (owner, 2026-12-04): a failed date night may be salvaged (hss_services), off by default
DATE_SALVAGE_LABEL = 'Date Salvage'
HD_BACKDROP_LABEL = 'SHS HD Backdrop'          # SHS HD's collage beside the frame, else a dark fill (this player's)
CHECK_UPDATES_LABEL = 'Check for Updates'      # the release check at launch (updates.py); main menu only
# Options lists categories, each opening a page of its own switches (owner, 2026-10-14; no native strings, this
# player's own: SHS HD's Options is one page). A row shows when its setting is offered (`layout`'s `settings`), so a
# game leaves out what does not apply to it.
# Add-Ons holds what only concerns translated games and addons (owner, 2026-11-02); like any category, it's hidden when
# it has no rows. ROADMAP 3.70 (owner, 2026-12-09): General (11 rows in SHS) and Extras (15) split into short pages, each
# one tap from Options as before: General keeps the app's own choices, Display the screen's, Reading how a story moves on
# (Skip Ahead and Undo with Autoplay), Play Aids what helps at a choice or a game, Marks what's been read and earned, Look
# each game's art and look choices. A setting's key is unchanged; only its page moved.
OPTION_CATEGORIES = (('general', 'General'), ('display', 'Display'), ('reading', 'Reading'), ('sound', 'Sound'),
                     ('controller', 'Controller'), ('aids', 'Play Aids'), ('marks', 'Marks'), ('look', 'Look'),
                     ('addons', 'Add-Ons'), ('data', 'Data Management'))
REPORT_ROW = ('Report a Problem', ('report',))     # desktop_report.py's page (ROADMAP 3.82)
OPTION_PAGE_KEYS = {
    'general': ('preferred_language', 'start_in', 'check_updates'),
    'display': ('aspect_ratio', 'dark_mode', 'text_size', 'menu_text_size', 'side_panels', 'backdrop', 'limited_animations',
                'text_animation'),
    'reading': ('autoplay', 'autoplay_speed', 'skip_promos', 'skip_ahead', 'undo', 'up_next', 'story_corrections',
                'restore_sd_scenes'),
    'aids': ('disable_choice_timer', 'choice_hints', 'skip_minigames', 'grids_as_memory', 'arena_minigames', 'unlock_warp'),
    'marks': ('my_stats', 'show_read_lines', 'show_picked_choices', 'show_unseen_counts', 'show_trophies', 'trophy_count', 'bonus_scenes'),
    'look': ('dsi_backgrounds', 'sd_portraits', 'sd_tints', 'ch_portraits', 'ch_dialogue', 'title_music'),
}
# (the pages before 3.70, as a name: General's and Extras' rows are now on these)
GENERAL_KEYS = OPTION_PAGE_KEYS['general'] + OPTION_PAGE_KEYS['display'] + OPTION_PAGE_KEYS['reading'][:3]
EXTRAS_KEYS = OPTION_PAGE_KEYS['aids'] + OPTION_PAGE_KEYS['reading'][3:] + OPTION_PAGE_KEYS['marks'] + OPTION_PAGE_KEYS['look']
OWN_ADDON_ROWS = ('arena_minigames', 'ch_portraits')    # SHS's and CoD's own add-on rows: an add-on game's are on Add-Ons
ACTION_ROWS = ('my_stats', 'trophy_count', 'unlock_warp')
# In the episode lists' order of their games (owner, 2026-11-19): '07, '08, New Rules, X360, '11, then CoD's; last the two
# that need two add-ons, Use SHW Art in Preview ('07's story with `shshw`) and the X360 Arena Skin.
ADDON_KEYS = ('arena_minigames', 'brew_08_backgrounds', 'java_look', 'hires_portraits', 'ms3_characters', 'smartphone_music',
              'word_grid_skin', 'ch_portraits', 'dim_backdrops', 'ch_43', 'cast_couples', 'date_salvage', 'hollywood_art', 'arena_skin',
              'unlimited_hints')
# General's Preferred Language (owner, 2026-11-18; it was Episode Titles): the episode titles, and the stories of the
# add-ons that have a translation (DSi, SHS '11, the Creator's), in it where each has it (languages.language_settings);
# `settings['preferred_language']` is the current one's name. Data Management's rows are actions, tapped like Help &
# About's rows; it is offered by the main menu only.
PREFERRED_LANGUAGE_LABEL = 'Preferred Language'
# General's Start In, also offered by the main menus only (owner, 2026-10-29): which game the app opens in
# (settings.AppSettings.start_in); `settings['start_in']` is the current choice's name.
START_IN_LABEL = 'Start In'
START_IN_NAMES = {'auto': 'Last Played', 'games': 'Choose a Game', 'shs': 'Surviving High School',
                  'cod': 'Cause of Death'}
# General's Aspect Ratio (owner, 2026-11-11; frame_shape.py): the frame's shape, this device's own (settings.AppSettings),
# offered by every Options page that has General, the pause menu's too.
ASPECT_LABEL = 'Aspect Ratio'
ASPECT_NAMES = {'3:4': '3:4 (HD)', '2:3': '2:3 (Whole Picture)', '9:16': '9:16', 'fit': 'Fit Screen'}
# Extras' Unlock Warping (owner, 2026-10-29): SHS's story-tree lock (`SHSEngine +0x6490a`, cleared by finishing
# Football Season) undone at once, with the app's own notice (menu 29); offered only while warping is locked.
UNLOCK_WARP_LABEL = 'Unlock Warping'
# Sound's last row on the main menu (owner, 2026-10-29): launch without asking "Play with sound?" (the music and sound
# switches as set).
SKIP_SOUND_PROMPT_LABEL = 'Skip Sound Prompt'
# Controller (owner, 2026-10-29), offered while a controller is connected: which face button confirms, the bottom one
# or the right one (a Nintendo layout; the other face buttons swap with it). Football's plays stay by position.
CONFIRM_BUTTON_LABEL = 'Confirm Button'
CONFIRM_NAMES = {'auto': 'Automatic', 'south': 'Bottom', 'east': 'Right'}
CONFIRM_NOTE = 'Automatic is the button marked A on Xbox and Nintendo controllers, and Cross on PlayStation ones.'
# How a controller draws a word in the word grid: Hold (the default), confirm held drags; Tap, confirm adds the
# highlighted cell.
GRID_CONTROLS_LABEL = 'Word Grid Controls'
GRID_CONTROLS_NAMES = {'tap': 'Tap', 'hold': 'Hold'}
# The preferred languages (languages.PREFERRED_LANGUAGES), by their own names; the main menu names them from the game's
# strings instead (settings['preferred_language_names']).
LANGUAGE_NAMES = {'en': 'English', 'fr': 'Français', 'it': 'Italiano', 'de': 'Deutsch', 'es': 'Español'}
# An option that is one of a few values (owner, 2026-11-09): its row opens a menu page of them (screen 'choice:<key>', a
# row each, the current one ticked) instead of a button that steps through them, and shows the current one under its name
# in smaller letters, as the episode lists show a category or airdate under a title (desktop_episode_list_hd: 13 points
# under 19, at alpha 150). Picking one sends ('pause_cycle', key, value), and the host slides back to the option's page.
# Add-Ons' Title Screen Music (main menu only; owner, 2026-11-09): the tune the main menu plays, the game's own, a translated
# game's from its addon, or Auto (the game last played). The host offers those whose addon it has (`title_music_names`).
TITLE_MUSIC_LABEL = 'Title Screen Music'
# The games are listed in the episode lists' order ('07, Surviving Hollywood, '08, New Rules, X360, '11; owner, 2026-11-19);
# BREW's one tune stands for '07 and '08 together, before Surviving Hollywood.
# (Default is retired, owner 2026-11-28 third pass 5a: it was each game's own, so SHS's and CoD's own tunes couldn't be
# picked in an add-on game; both base tunes are named instead)
TITLE_MUSIC_NAMES = {'shs': 'Surviving High School', 'cod': 'Cause of Death', 'brew': "'07 / '08", 'shw': 'Surviving Hollywood', 'nr': 'New Rules',
                     'x360': 'X360', 'shs11': "'11", 'chc': 'Claire Hart Classic', 'ch2': 'Secret in the Shadows'}
# Add-Ons' Title Screen Look (main menu only; owner, 2026-11-16): the main menu's art, the same way; BREW's editions are two.
TITLE_LOOK_LABEL = 'Title Screen Look'
TITLE_LOOK_NAMES = {'default': 'Default', 'auto': 'Auto', 'brew07': "'07", 'shw': 'Surviving Hollywood', 'brew08': "'08",
                    'nr': 'New Rules', 'x360': 'X360', 'shs11': "'11", 'chc': 'Claire Hart Classic',
                    'ch2': 'Secret in the Shadows'}
# On the main menu, Add-Ons keeps Use Translated Mini-Games, Title Screen Music and Title Screen Look, and the other add-on switches go one page
# further in, Per-Game Settings (owner, 2026-11-09); the pause menu lists them all on Add-Ons, as before.
PER_GAME_LABEL = 'Per-Game Settings'
# (Per-Game Settings is retired, owner 2026-11-28: an add-on game's Options hold its own rows on Add-Ons; PER_GAME_LABEL
# stays for the test channel's old page name)
PAGE_TITLES = {}
PAGE_PARENTS = {}
# General's Text Animation (owner, 2026-11-22): a dialogue page's text letter by letter (Android's, the default), in the
# iOS builds' line wipe, or at once (dialogue_animation.TEXT_ANIMATIONS)
TEXT_ANIMATION_LABEL = 'Text Animation'
TEXT_ANIMATION_NAMES = {'letters': 'Letter by Letter', 'wipe': 'Line Wipe', 'instant': 'Instant'}
# General's Autoplay Speed (ROADMAP 3.60, 2026-12-09), under Autoplay Dialogue: the pause before a line advances by itself
# (menu.AUTOPLAY_SPEEDS; desktop.Desktop.AUTOPLAY_PACE)
AUTOPLAY_SPEED_LABEL = 'Autoplay Speed'
AUTOPLAY_SPEED_NAMES = {'slow': 'Slow', 'normal': 'Normal', 'fast': 'Fast'}
CHOICE_NAMES = {'aspect_ratio': ASPECT_NAMES, 'preferred_language': LANGUAGE_NAMES, 'start_in': START_IN_NAMES,
                'text_size': TEXT_SIZE_NAMES, 'menu_text_size': TEXT_SIZE_NAMES, 'text_animation': TEXT_ANIMATION_NAMES, 'autoplay_speed': AUTOPLAY_SPEED_NAMES, 'controller_confirm': CONFIRM_NAMES,
                'grid_controls': GRID_CONTROLS_NAMES, 'title_music': TITLE_MUSIC_NAMES, 'title_look': TITLE_LOOK_NAMES,
                'dsi_backgrounds': DSI_BACKGROUNDS_NAMES, 'backdrop': BACKDROP_NAMES, 'ch_dialogue': CH_DIALOGUE_NAMES,
                'sd_portraits': SD_PORTRAITS_NAMES, 'claire_powerups': CLAIRE_POWERUPS_NAMES, 'claire_round_style': ROUND_STYLE_NAMES,
                'skip_promos': dict(PROMO_KINDS), 'show_trophies': SHOW_TROPHIES_NAMES,
                'bonus_scenes': BONUS_SCENES_NAMES, 'skip_ahead': SKIP_AHEAD_NAMES}
CHOICE_LABELS = {'aspect_ratio': ASPECT_LABEL, 'preferred_language': PREFERRED_LANGUAGE_LABEL, 'start_in': START_IN_LABEL,
                 'text_size': TEXT_SIZE_LABEL, 'menu_text_size': MENU_TEXT_SIZE_LABEL, 'text_animation': TEXT_ANIMATION_LABEL, 'autoplay_speed': AUTOPLAY_SPEED_LABEL,
                 'controller_confirm': CONFIRM_BUTTON_LABEL, 'grid_controls': GRID_CONTROLS_LABEL,
                 'title_music': TITLE_MUSIC_LABEL, 'title_look': TITLE_LOOK_LABEL, 'dsi_backgrounds': DSI_BACKGROUNDS_LABEL,
                 'backdrop': BACKDROP_LABEL, 'ch_dialogue': CH_DIALOGUE_LABEL, 'claire_powerups': CLAIRE_POWERUPS_LABEL,
                 'sd_portraits': SD_PORTRAITS_LABEL, 'claire_round_style': ROUND_STYLE_LABEL, 'skip_promos': SKIP_PROMOS_LABEL,
                 'show_trophies': SHOW_TROPHIES_LABEL, 'bonus_scenes': BONUS_SCENES_LABEL, 'skip_ahead': ALLOW_SKIP_AHEAD_LABEL}
CHOICE_PARENTS = {'controller_confirm': 'options:controller', 'grid_controls': 'options:controller',
                  'title_look': 'options:addons', 'claire_powerups': 'options:addons', 'claire_round_style': 'options:addons',
                  **{key: 'options:' + page for page, keys in OPTION_PAGE_KEYS.items() for key in keys}}
# The choices whose page checks several values (the row's value says how many: promo_lines.summary); a value picked there
# switches, and the page stays.
MULTI_CHOICES = ('skip_promos',)


def promo_settings(kinds, *, shs=True):
    """Skip Promos' row and page for a host's settings: its value, the kinds offered (CoD's pause and main menu leave
    SHS's own out, Faceplace Ads: it has no wall) and the names of those on."""
    from .promo_lines import SHS_ONLY_KINDS
    names = {key: name for key, name in PROMO_KINDS if shs or key not in SHS_ONLY_KINDS}
    return dict(skip_promos=promo_summary(kinds, tuple(names)), skip_promos_names=names,
                skip_promos_checked=[names[key] for key in promo_chosen(kinds) if key in names])

# shshd-runtime (CUSTOM_ADDONS_PLAN.md A1): the choices an add-on's manifest declares (addon_features), by the names it gives
MANIFEST_CHOICE_KINDS = {'ch_dialogue': 'skin', 'backdrop': 'side_backdrop', 'title_look': 'title_look',
                         'title_music': 'title_music'}


# A choice page's divider (owner, 2026-12-09: Story UI lists the other game's skins after its own, past a line): a value no
# choice has, named '', drawn as a rule with nothing to press.
CHOICE_DIVIDER = '-'


def offered_names(key, game, offered=None):
    """CHOICE_NAMES[key] with the active add-ons' choices for it after the built-in ones; only those in `offered` (in its
    order) when given. Story UI's also names the other game's library's skins, and given `offered` puts CHOICE_DIVIDER
    before the first of them (addon_features.story_ui_skins: an entry's fifth part)."""
    from .addon_features import choice_names, neighbour_choice_names, story_ui_skins
    from .game_look import LOOK_NAMES, LOOKS
    names = dict(CHOICE_NAMES[key])
    if key in MANIFEST_CHOICE_KINDS:
        for value, name in choice_names(game, MANIFEST_CHOICE_KINDS[key]).items():
            names.setdefault(value, name)
        if key == 'ch_dialogue':
            for value, name in neighbour_choice_names(game, MANIFEST_CHOICE_KINDS[key]).items():
                names.setdefault(value, name)
            names.update({look: LOOK_NAMES[look] for look in LOOKS.get(game, ())})    # (another game's look: game_look.py)
    if offered is not None:
        names = {value: names[value] for value in offered if value in names}
        if key == 'ch_dialogue':
            skins = story_ui_skins(game)
            other = next((value for value in names if len(skins.get(value, ())) > 4 or value in LOOKS.get(game, ())), None)
            if other is not None:
                values = list(names)
                at = values.index(other)
                names = {**{v: names[v] for v in values[:at]}, CHOICE_DIVIDER: '',
                         **{v: names[v] for v in values[at:]}}
    return names


def current_name(names, value):
    """The name of `value` among `names`, or the first one's (Default / Off / Auto) for a choice not offered here."""
    return names.get(value, next(iter(names.values())))


ADDON_CHOICES = ('ch_dialogue', 'claire_powerups', 'claire_round_style')     # an add-on game's Add-Ons choices
VALUE_PX, VALUE_GAP, VALUE_ALPHA = 19, 3, 150
# Data Management (owner, 2026-10-29) lists Add Content, its pages, then Add-Ons and Reset Settings; each page's rows are
# the actions the main menu offers (`settings` has the key). A row is (key, label); a page is (screen, title, rows).
# Add Content (episodes, add-ons and fonts) is on Data Management's own page, first (owner, 2026-11-21; it was the
# Episodes page's Add Episodes).
DATA_FIRST = (('add_episodes', 'Add Content'),)
DATA_PAGES = (('data:library', 'Library', (('library_info', 'Library Info'), ('storage', 'Storage'),
                                           ('verify_library', 'Verify Library'), ('rebuild_previews', 'Rebuild Previews'),
                                           ('rebuild_hd_art', 'Rebuild HD Art'), ('open_library', 'Open Another Library'),
                                           ('delete_library', 'Delete Library'),
                                           ('delete_game', 'Delete Game'),     # (an add-on game's: its title)
                                           # The chooser's (both games, owner 2026-10-30): a row per game, then both.
                                           ('delete_library_shs', 'Delete Surviving High School'),
                                           ('delete_library_cod', 'Delete Cause of Death'),
                                           ('delete_libraries', 'Delete Both Libraries'))),
              ('data:episodes', 'Episodes', (('missing_episodes', 'Missing Episodes'),
                                             ('mark_read', 'Mark as Finished'), ('mark_trophies', 'Mark Trophies'),
                                             ('delete_episodes', 'Delete Episodes'),
                                             ('split_packs', 'Split Packs'),
                                             ('export_episodes', 'Export Episodes'), ('export_folder', 'Exports Folder'),
                                             ('reset_trees', 'Reset Decision Tree'))),
              ('data:progress', 'Progress', (('back_up', 'Back Up Progress'), ('restore', 'Restore Progress'),
                                             ('backup_folder', 'Backups Folder'), ('edit_names', 'Edit Names'),
                                             ('reset_names', 'Reset Names & Choices'),
                                             ('delete_saves', 'Delete All Saves'))),
              ('data:sync', 'Sync Devices', (('sync_send', 'Send to Another Device'),
                                             ('sync_receive', 'Receive from Another Device'))))
# Add-Ons opens the host's page of them (desktop_addons), as Restore Progress does its rows.
DATA_LAST = (('manage_addons', 'Add-Ons'), ('reset_settings', 'Reset Settings'))
DATA_ACTIONS = DATA_FIRST + tuple(row for _, _, rows in DATA_PAGES for row in rows) + DATA_LAST
# A row's control sits against the card's right side, CONTROL_RIGHT points in (owner, 2026-10-14; SHS HD's own
# switches sat 168 in): the switch (79 x 27) and the value button, a little bigger (104 x 34, its label at 18 points).
CONTROL_RIGHT = 26
CYCLE_SIZE, CYCLE_POINTS = (104, 34), 18
FOOTER_ACTION_POINTS = 26               # a host row page's footer button's label (show_rows' `action`)
SWITCH_LABELS = {'side_panels': SIDE_PANELS_LABEL, 'device_vibration': DEVICE_VIBRATION_LABEL,
                 'autoplay': AUTOPLAY_LABEL, 'limited_animations': LIMITED_ANIMATIONS_LABEL, 'dark_mode': DARK_MODE_LABEL, 'disable_choice_timer': DISABLE_CHOICE_TIMER_LABEL, 'choice_hints': CHOICE_HINTS_LABEL,
                 'skip_minigames': SKIP_MINIGAMES_LABEL, 'skip_ad_intros': SKIP_AD_INTROS_LABEL,
                 'grids_as_memory': GRIDS_AS_MEMORY_LABEL, 'sd_tints': SD_TINTS_LABEL, 'skip_ahead': ALLOW_SKIP_AHEAD_LABEL, 'show_read_lines': SHOW_READ_LINES_LABEL, 'story_corrections': STORY_CORRECTIONS_LABEL, 'restore_sd_scenes': RESTORE_SD_SCENES_LABEL, 'show_picked_choices': SHOW_PICKED_LABEL, 'show_unseen_counts': SHOW_UNSEEN_LABEL, 'undo': ALLOW_UNDO_LABEL, 'up_next': UP_NEXT_LABEL,
                 'hd_backdrop': HD_BACKDROP_LABEL, 'hires_portraits': HIRES_PORTRAITS_LABEL,
                 'ms3_characters': MS3_CHARACTERS_LABEL, 'java_look': JAVA_LOOK_LABEL, 'brew_08_backgrounds': BREW_08_BACKGROUNDS_LABEL, 'hollywood_art': HOLLYWOOD_ART_LABEL, 'dsi_backgrounds': DSI_BACKGROUNDS_LABEL, 'smartphone_music': SMARTPHONE_MUSIC_LABEL, 'word_grid_skin': WORD_GRID_SKIN_LABEL,
                 'ch_portraits': CH_PORTRAITS_LABEL,
                 'dim_backdrops': DIM_BACKDROPS_LABEL, 'ch_43': CH_43_LABEL, 'cast_couples': CAST_COUPLES_LABEL, 'date_salvage': DATE_SALVAGE_LABEL,
                 'arena_minigames': ARENA_MINIGAMES_LABEL, 'arena_skin': ARENA_SKIN_LABEL,
                 'unlimited_hints': UNLIMITED_HINTS_LABEL, 'check_updates': CHECK_UPDATES_LABEL}
# HD dims and sepia-tints what was on screen; a fit to IMG_0110's untouched margins
# (rms ~2 levels): out = M . (r, g, b) + c.
SEPIA = (0.779, 0.166, 0.0, 102.1,
         0.703, 0.144, 0.0, 90.5,
         0.549, 0.110, 0.0, 70.5)
# The native app's own CFBundleShortVersionString (1.4.38) is irrelevant to a player here -- the only place the
# string bank's ~276~ token appears at all is the About page (checked against a real HD string bank), and only
# this project's own override of it (`help_text_overrides.py`) is ever shown, so this reports shshd-runtime's
# own release instead. The one line to edit on a release; nothing else about the About text needs to change.
VERSION = '1.2.2'
# The upstream exp-runtime release this fork last merged (owner, 2026-10-21: shown under the version, About pages'
# `~upstream~`). Change it with each upstream merge.
UPSTREAM_VERSION = 'v0.6.1'
# A text page's own body never carries a literal URL natively (EULA/Privacy/Terms are full menu rows, never
# inline text); these only ever match inside override text (`help_text_overrides.py`), making it tappable: a bare
# URL, or `[label](url)` shown as the label (this fork, 2026-10-15: the About page's project links). A page may have
# any number.
LINK_PATTERN = re.compile(r'https?://\S+')
LABELED_LINK = re.compile(r'\[([^\]]+)\]\(((?:https?://|rewind:)[^)\s]+)\)')   # (rewind: the History page's answers)


def link_words(paragraph):
    """A paragraph's words, each a list of (text, url or None) pieces: `[label](url)` keeps its url on the label's
    words, a bare URL links itself. Splitting on single spaces keeps the text's own double spaces, as before."""
    pieces, position = [], 0
    for match in LABELED_LINK.finditer(paragraph):
        pieces += [(paragraph[position:match.start()], None), (match.group(1), match.group(2))]
        position = match.end()
    pieces.append((paragraph[position:], None))
    words = [[]]
    for text, url in pieces:
        for index, part in enumerate(text.split(' ')):
            if index:
                words.append([])
            if part:
                words[-1].append((part, url or (part if LINK_PATTERN.fullmatch(part) else None)))
    return words

PAGES = {'intro': (133, 136), 'controls': (134, 137), 'airing': (119, 138),
         'demand': (83, 139), 'network': (135, 140), 'about': (16, 0), 'push': (238, 240)}
HELP_ORDER = ('intro', 'controls', 'airing', 'demand', 'network', 'player', 'about')
# The main menu's Help & About (menu 15 of the menu engine) also lists Push Notifications and, last, the legal page
# (Privacy Policy / EULA / Terms & Conditions), which the main menu draws itself.
MAIN_HELP_ORDER = ('intro', 'controls', 'airing', 'demand', 'network', 'push', 'player', 'about', 'privacy')
# shshd-runtime: pages left out of both lists (owner, 2026-12-17, ADDON_HELP_PLAN.md decision 7): Network's online
# features and fees and Push Notifications' badges are none of this player's.
HIDDEN_HELP = frozenset(('network', 'push'))
# A page that is not the pause card itself (menu-engine entrance other than 20) slides: `SHSEngine::notifyNewMenu`
# (SHS HD 00027f1a) starts the new menu one width to the right and moves it, and the old one a width to the left, in a
# 0.4 s UIKit ease-in-out (curve 0) with no delay (0.4 s only under a loading screen).
SLIDE_MS = 400
# A switch's knob slides to its new side, carrying the track (the blue ON half and the white OFF half) with it, as the
# classic UISwitch's does. The duration and the ease-in-out are not measured from the device.
SWITCH_MS = 200
# Keyboard navigation (not native): arrows highlight a row, Enter or Space taps it, Left / Right move a slider.
FOCUS_SHADE, VOLUME_STEP = .85, .1
KEYS_ACTIVATE = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
PAGE_KEYS = {pygame.K_UP: -40, pygame.K_DOWN: 40, pygame.K_PAGEUP: -400, pygame.K_PAGEDOWN: 400}
# shshd-runtime: how far (points) a press on a scrolling page moves before it scrolls the page instead of pressing what
# it began on (a row, a link).
DRAG_SLOP = 8


def row_command(kind, key):
    """The command an Options row of `kind` sends (a slider's: its first two parts; the track's Rect follows)."""
    if kind == 'slider':
        return 'pause_slider', key
    if kind == 'pick':
        return ('pause_cycle',) + tuple(key)
    if kind == 'choice':
        return 'pause_open', 'choice:' + key
    if kind == 'folder':
        return 'pause_cycle', key
    return {'switch': 'pause_toggle', 'cycle': 'pause_cycle', 'page': 'pause_open'}.get(kind, 'pause_action'), key


def scroll_fling(state):
    """The page's glide after a flick (momentum.Fling, touch hosts): every scrolling page of these menus, text pages
    (History, Help & About, the Quest Journal) and rows alike (owner, 2026-11-30: they never had it)."""
    fling = state.__dict__.get('fling')
    if fling is None:
        from . import momentum
        fling = state.fling = momentum.Fling()
    return fling


def scroll_press(state, y, hit=None):
    """A press on a scrolling page at frame point `y`: the drag it begins. A press that catches a glide only stops it
    (moved already, so lifting taps nothing)."""
    caught = scroll_fling(state).stop()
    return ('scroll', state.scroll, y, caught, hit)


def scroll_release(state, drag):
    """The finger lifted: a drag that scrolled glides on."""
    if drag is not None and drag[0] == 'scroll' and drag[3]:
        scroll_fling(state).release()


def glide_scroll(state):
    """Each frame: the page moved on by its glide, kept inside the page (an edge ends it)."""
    fling = state.__dict__.get('fling')
    if fling is None or not fling.moving:
        return
    values = fling.step(state.scroll)
    if values is not None:
        state.scroll = min(state.max_scroll, max(0., values[0]))
        fling.settled(state.scroll)


def drag_scroll(state, drag, y):
    """A press on a scrolling page (`HdPauseMenu.scroll_area`) followed to frame point `y`: `drag` is ('scroll', the scroll
    it began at, its y, moved). Returns the drag as it now stands, moved once past DRAG_SLOP, the page scrolled with it."""
    _kind, start, origin, moved = drag[:4]
    if not moved and abs(y - origin) < DRAG_SLOP:
        return drag
    state.scroll = min(state.max_scroll, max(0., start - (y - origin)))
    scroll_fling(state).track(state.scroll)
    return ('scroll', start, origin, True) + tuple(drag[4:])


def place_controls(renderer, centre, scale, *, space='window', alpha=1.0):
    """Hand the host this frame's controls (graphics.native_controls), the card being drawn `scale` times its size
    about `centre` (where the frame's centre lands): in the window's pixels, or with `space='frame'` in the frame's
    points (the HD menus' canvas, which the host maps to the window). `scale` is that space's units per point."""
    if pygame.native_controls is None:
        return
    cx, cy = centre
    for control in renderer.placed_controls():
        placed = dict(control, space=space, alpha=alpha, scale=scale, middle=cy + (control['middle'] - FRAME[1] / 2) * scale)
        for edge in ('left', 'right'):
            if edge in control:
                placed[edge] = cx + (control[edge] - FRAME[0] / 2) * scale
        pygame.native_controls.append(placed)
NAME_PAGE = 'data:name'                 # Edit Names' page for one name (desktop_names.py; HdPauseMenu.name_page)
DATA_TITLES = {screen: title for screen, title, _ in DATA_PAGES}


def focus_step(key):
    """-1 or 1 for a key that moves a menu's highlight back or on (Up / Left / Shift-Tab, Down / Right / Tab), else
    None."""
    if key in (pygame.K_UP, pygame.K_LEFT) or key == pygame.K_TAB and pygame.key.get_mods() & pygame.KMOD_SHIFT:
        return -1
    if key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_TAB):
        return 1
    return None


@dataclass
class PauseState:
    screen: str = 'pause'
    scroll: float = 0.
    drag: str | None = None
    max_scroll: float = 0.
    focus: tuple | None = None      # the command the arrow keys have highlighted


def lit_row(menu, color):
    """A row's `color` under the keys' highlight (or a press): darker; in Dark Mode, whose rows are near black, the lists'
    selected colour (audit UI-2). A skin (`menu.ui`) has rows of its own."""
    if dark_mode.on() and getattr(menu, 'ui', None) is None:
        return dark_mode.SELECTED
    return tuple(round(c * FOCUS_SHADE) for c in color)


class HdPauseMenu:
    main_menu = False               # the main menu's copy: the longer Help & About list
    journal_label = JOURNAL_LABEL   # the row of a story's journal (CoD's: a case journal)
    scale = S                       # layer pixels per frame point
    PAGES = PAGES                   # page -> (title, body) string ids
    # Style, overridable by a game that keeps this layout in its own dress (desktop_cod_pause.CodPauseMenu).
    TITLE_COLOR = TEXT_COLOR = shade(BLUE, dark_mode.TITLE)
    LABEL_COLOR = shade(LABEL_BLUE, dark_mode.LABEL)
    CYCLE_FRAMES = ((26, 27, 28), (30, 31, 32))   # pack 32: the orange button (layouts 72 / 73), up and pressed
    SEPARATOR_COLOR, PAGE_BACKGROUND = shade(SEPARATOR, dark_mode.RULE), shade(ROW_BACKGROUND, dark_mode.FACE)
    ROW_COLORS = shade((PLAIN_ROW, SLIDER_ROW_COLOR), (dark_mode.ROW_A, dark_mode.ROW_B))

    def __init__(self, resources):
        self.resources = resources
        self.state = PauseState()

    # -- assets ---------------------------------------------------------
    def raw(self, resource_id):
        try:
            return self.resources.library.hd_raw_resource(resource_id)
        except AttributeError:
            return None

    _available = None

    def available(self):
        # Asked every frame while paused; the bundle and fonts stay as they are for the episode (a font lookup took
        # ~1.7 ms a frame on a phone).
        if self._available is None:
            try:
                self._available = bool(all(self.raw(i) is not None for i in (15, 32, 155))
                                       and pygame.font.match_font('arial', bold=True))
            except (AttributeError, KeyError):
                self._available = False
        return self._available

    @lru_cache(maxsize=1)
    def strings(self):
        hd = MenuStrings.parse(self.raw(15))
        return [hd[i] for i in range(273)]

    @lru_cache(maxsize=None)
    def pack(self, resource_id):
        return ImagePack.parse(self.raw(resource_id))

    @lru_cache(maxsize=None)
    def art(self, resource_id, index):
        image = self.pack(resource_id).images[index]
        surface = pygame.image.frombytes(image.pixels, (image.width, image.height), 'RGBA').convert_alpha()
        # Art pixels are frame points here; the layer is S times denser.
        return pygame.transform.smoothscale(surface, (image.width * S, image.height * S))

    @lru_cache(maxsize=16)
    def font(self, points):
        return pygame.font.Font(pygame.font.match_font('arial', bold=True), round(points * self.scale))

    def control_font(self, points):
        """A UIKit control's own label (the switches' ON / OFF): the system bold face, whatever the menu's text face."""
        return HdPauseMenu.font(self, points)

    def show_text(self, screen, title, body, parent):
        """Open a text page the host wrote (Data Management's Library Info): `title` over `body`, its back step to
        `parent`."""
        self.text_pages = dict(self.text_pages, **{screen: (title, body, parent)})      # (the class's stays empty)
        self.open(screen)

    def show_rows(self, screen, title, rows, parent, text=None, action=None):
        """Open a page of rows the host wrote (Restore Progress's backups, Sync's pages): `rows` are (key, label), each
        a ('pause_action', key), or (key, label, kind) for another kind ('switch': its value is `settings[key]`); its
        back step to `parent`. `text`: a few lines over the rows (the legal page's, from its window's message).
        `action`: (key, label) of a button across the footer from the back button, a ('pause_action', key) (Split Packs'
        Split; owner, 2026-12-05: not a row among what it acts on)."""
        self.row_pages = dict(self.row_pages, **{screen: (title, tuple(rows), parent)})
        self.row_texts = dict(self.row_texts, **{screen: text})
        self.row_actions = dict(self.row_actions, **{screen: action})
        self.open(screen)

    row_texts = {}                  # screen -> the text over a host row page's rows, or None (show_rows)
    row_actions = {}                # screen -> (key, label) of a host row page's footer button, or None (show_rows)

    def footer_action(self, layer, bottom, label, *, lit=False):
        """A host row page's footer button (show_rows' `action`): the orange button, as tall as the back button and level
        with it, at the panel's right."""
        width = max(156, self.font(FOOTER_ACTION_POINTS).size(label)[0] / self.scale + 48)
        box = pygame.Rect(PANEL_X + PANEL_W - BACK[0] - width, bottom - BACK[1] - 58, width, 58)
        self.cycle_button(layer, box, label, pressed=lit, points=FOOTER_ACTION_POINTS)
        return box

    # The game's own menu window's header, as desktop_hd_menu.layout lays it out: its title at 56 points 58 down, or at 44
    # points from 55 down when it takes two lines (TITLE_WIDTH 564), the lines 43.5 apart; its message at 28 points, 41 in,
    # its lines 26.6 apart, the first 78 under the last title line; the header ending 24.4 under the last message line.
    WINDOW_TITLE = (56, 58), (44, 55), 43.5, PANEL_W - 40
    WINDOW_MESSAGE = 28, 41, 26.6, 522, 78, 24.4

    def window_header(self, title, text):
        """(header height, title lines, their points, the first's centre, message lines, the first's centre) of a page
        whose header is the game's window's (the legal page's)."""
        (big, first_big), (small, first_small), pitch, width = self.WINDOW_TITLE
        points, first = big, first_big
        lines = self.wrapped(title, points, width)
        if len(lines) > 1:
            points, first = small, first_small
            lines = self.wrapped(title, points, width)
        size, _left, line_pitch, message_width, gap, below = self.WINDOW_MESSAGE
        size, line_pitch, below = menu_text.px(size), menu_text.px(line_pitch), menu_text.px(below)
        message = self.wrapped(text, size, message_width)
        first_message = first + pitch * (len(lines) - 1) + gap
        return first_message + line_pitch * (len(message) - 1) + below, lines, points, first, message, first_message

    def draw_window_header(self, layer, top, head):
        _header, lines, points, first, message, first_message = head
        S, pitch = self.scale, self.WINDOW_TITLE[2]
        size, left, line_pitch = self.WINDOW_MESSAGE[:3]
        size, line_pitch = menu_text.px(size), menu_text.px(line_pitch)
        for index, line in enumerate(lines):
            surface = self.font(points).render(line, True, self.TITLE_COLOR)
            layer.blit(surface, surface.get_rect(center=(round(FRAME[0] / 2 * S), round((top + first + index * pitch) * S))))
        for index, line in enumerate(message):
            surface = self.font(size).render(line, True, self.TEXT_COLOR)
            layer.blit(surface, surface.get_rect(
                midleft=(round((PANEL_X + left) * S), round((top + first_message + index * line_pitch) * S))))

    def wrapped(self, text, points, width):
        """`text`'s lines at `points`, broken at spaces to `width` points (paragraphs kept)."""
        font, lines = self.font(points), []
        for paragraph in text.split('\n'):
            current = ''
            for word in paragraph.split(' '):
                trial = f'{current} {word}' if current else word
                if current and font.size(trial)[0] / self.scale > width:
                    lines.append(current)
                    current = word
                else:
                    current = trial
            lines.append(current)
        return lines

    def text_lines(self, page):
        if page in self.text_pages:
            return self.text_pages[page][:2]
        found = self.help_page(page)
        if found is not None:
            return found
        override = HELP_TEXT_OVERRIDES.get(page)
        if override is not None:
            title, body = override
            return title, addon_help.fill(body.replace('~276~', VERSION).replace('~upstream~', UPSTREAM_VERSION),
                                          pygame.input_kind())
        title_id, body_id = self.PAGES[page]
        strings = self.strings()
        # HD's string bank stores the trademark sign as control byte 2 (EA, Arts).
        body = strings[body_id].replace('~276~', VERSION).replace('', '™')
        if page == 'controls':                      # (tap, click or press A: owner, 2026-12-17)
            body = addon_help.fill(controls_text(body), pygame.input_kind())
        return strings[title_id], body

    # -- Help & About by game (ADDON_HELP_PLAN.md B2; owner, 2026-12-17) ---------------------------------------------
    help_game = None                # the add-on game whose Help shows (settings['help_game']), None for SHS's or CoD's
    help_game_title = ''            # its title, for this player's pages (settings['help_game_title'])
    ABOUT_BASE = 'shs'              # whose About blocks an add-on game's About takes (addon_about; CoD's: 'cod')

    def help_order(self):
        """Help & About's pages: an add-on game's own (its add-on's, `help:<n>`) and this player's page; without its own,
        this player's page and a short About. SHS's and CoD's leave out HIDDEN_HELP; this player's page is before About."""
        if self.help_game:
            pages = self.game_help_pages()
            return (tuple(f'help:{i}' for i in range(len(pages))) + ('player',)) if pages else ('player', 'help:about')
        return tuple(page for page in (MAIN_HELP_ORDER if self.main_menu else HELP_ORDER) if page not in HIDDEN_HELP)

    def game_help_pages(self):
        return addon_help.game_pages(getattr(self.resources, 'library', None), self.help_game) or ()

    def help_page(self, page):
        """(title, body) of an add-on game's Help page (`help:<n>`, 'help:about', 'player'), filled for the input in
        use, or SHS's and CoD's own 'player'; None for any other page."""
        if page in ('player', 'help:about'):
            if page == 'player' and not self.help_game:
                title, body = player_page(self.ABOUT_BASE)
            elif page == 'player':
                phone = addon_help.from_phone(getattr(self.resources, 'library', None), self.help_game)
                title, body = ADDON_GAME_HELP['player' if phone else 'made_player']
            else:
                title, body = ADDON_GAME_HELP['about']
        elif isinstance(page, str) and page.startswith('help:') and page[5:].isdigit():
            pages = self.game_help_pages()
            if int(page[5:]) >= len(pages):
                return None
            title, body = pages[int(page[5:])]
        else:
            return None
        if page == 'help:about' or title == 'About':        # (this project's notice, links, thanks and versions)
            body = addon_about(body, self.ABOUT_BASE, self.help_game)
        body = body.replace('~game~', self.help_game_title or 'This game').replace('~version~', VERSION) \
                   .replace('~upstream~', UPSTREAM_VERSION)
        return title, addon_help.fill(body, pygame.input_kind())

    def help_label(self, page, strings):
        """A Help & About row's label."""
        if page == 'privacy':
            return strings[170]
        found = self.help_page(page)
        return found[0] if found is not None else strings[self.PAGES[page][0]]

    # -- state ----------------------------------------------------------
    text_pages = {}                 # screen -> (title, body, parent) of the host's own text pages (show_text)
    row_pages = {}                  # screen -> (title, rows, parent) of the host's own row pages (show_rows)
    slide = None
    shown = None
    drawn = None
    switches = None                 # key -> (from, to, elapsed ms): each drawn switch's knob, 0 off .. 1 on

    def reset(self):
        self.state = PauseState()
        self.slide = self.shown = self.drawn = self.switches = None

    def open(self, screen):
        """A row's page, pushed in from the right. A choice page goes back to the page it was opened from (owner,
        2026-11-28: its row's page depends on the game; it was Per-Game Settings', hidden in the pause menu)."""
        if screen.startswith('choice:') and not self.state.screen.startswith('choice:'):
            if not isinstance(getattr(self, 'choice_from', None), dict):
                self.choice_from = {}
            self.choice_from[screen] = self.state.screen
        self.state.screen, self.state.scroll = screen, 0.
        self.start_slide(1)

    def back(self):
        """One step out: returns True once the pause panel itself was showing."""
        state = self.state
        if state.screen == 'pause':
            return True
        leaving = state.screen
        host = self.text_pages.get(state.screen) or self.row_pages.get(state.screen)
        state.screen = (((getattr(self, 'choice_from', None) or {}).get(state.screen)
                         or CHOICE_PARENTS.get(state.screen[7:], 'options'))
                        if state.screen.startswith('choice:')
                        else PAGE_PARENTS[state.screen] if state.screen in PAGE_PARENTS
                        else 'help' if state.screen in PAGES or self.help_page(state.screen) is not None else host[2]
                        if host is not None else 'options:data' if state.screen in DATA_TITLES
                        else 'options' if state.screen.startswith('options:') else 'pause')
        if self.main_menu and state.screen == 'pause':
            return True
        if self.shown is not None and self.drawn is not None:
            screen, state.screen = state.screen, leaving
            pressed, self.pressed = self.pressed, ('pause_back',)
            self.shown = self.screen_layout(*self.drawn[0], **self.drawn[1])[0]
            state.screen, self.pressed = screen, pressed
        state.scroll, state.drag = 0., None
        self.start_slide(-1)
        return False

    def start_slide(self, direction):
        # (Limited Animations, motion.py: the new page at once)
        self.slide = (direction, self.shown, 0.) if self.shown is not None and not ui_motion.reduced() else None
        self.slid_controls = self.shown_controls     # the page sliding out takes its host controls along
        self.switches = None        # a page's switches first show at rest

    # A page's host controls (graphics.native_controls), in frame points: {'kind': 'switch', 'key', 'right', 'middle',
    # 'on'} or {'kind': 'slider', 'key', 'left', 'right', 'middle', 'value'}.
    screen_controls = shown_controls = slid_controls = ()

    def placed_controls(self):
        """Where the last laid-out screen's host controls are, sliding with their pages (`layout`) as UIKit's
        subviews would."""
        if self.slide is None:
            return list(self.shown_controls)
        direction, _, elapsed = self.slide
        shift = ease_in_out(elapsed / SLIDE_MS) * FRAME[0]

        def moved(control, by):
            return dict(control, **{edge: control[edge] + by for edge in ('left', 'right') if edge in control})
        return ([moved(control, -direction * shift) for control in self.slid_controls]
                + [moved(control, direction * (FRAME[0] - shift)) for control in self.shown_controls])

    def advance(self, ms):
        if self.slide is not None:
            direction, previous, elapsed = self.slide
            self.slide = (direction, previous, elapsed + ms) if elapsed + ms < SLIDE_MS else None
        if self.switches:
            self.switches = {key: (start, end, min(SWITCH_MS, elapsed + ms))
                             for key, (start, end, elapsed) in self.switches.items()}

    def animating(self):
        """Whether a page is sliding or a switch's knob is moving."""
        return self.slide is not None or any(elapsed < SWITCH_MS for _, _, elapsed in (self.switches or {}).values())

    def switch_position(self, key, on):
        """Where switch `key`'s knob is drawn (0 off .. 1 on). A value unlike the last one drawn starts it moving, from
        wherever it is."""
        if self.switches is None:
            self.switches = {}
        target = 1. if on else 0.
        if ui_motion.reduced():                     # (Limited Animations: the knob where it goes, at once)
            self.switches[key] = (target, target, SWITCH_MS)
            return target
        start, end, elapsed = self.switches.get(key, (target, target, SWITCH_MS))
        position = start + (end - start) * ease_in_out(elapsed / SWITCH_MS)
        self.switches[key] = (position, target, 0.) if end != target else (start, end, elapsed)
        return position

    # -- drawing helpers (points; S scales to the layer) -----------------
    @staticmethod
    def see_through(color):
        a = CARD_ALPHA / 255
        color = dark_mode.fill_tone(color)
        return tuple(max(0, min(255, round((c - (1 - a) * b) / a))) for c, b in zip(color, TYPICAL_BACKDROP)) + (CARD_ALPHA,)

    def rect(self, layer, color, box, radius=0, width=0):
        x, y, w, h = box
        S = self.scale
        if getattr(self, 'ui', None) is None:
            color = dark_mode.fill_tone(color)          # (the app screens' shared constants)
        pygame.draw.rect(layer, color, (round(x * S), round(y * S), round(w * S), round(h * S)),
                         round(width * S), border_radius=round(radius * S))

    def text(self, layer, text, x, y, points, color=BLUE, *, center=False, font=None):
        if getattr(self, 'ui', None) is None:
            color = dark_mode.text_tone(color)
        surface = self.kept_line(font or self.font(points), text, color)
        S = self.scale
        if center:
            x -= surface.get_width() / S / 2
        layer.blit(surface, (round(x * S), round(y * S)))
        return surface.get_height() / S

    LINES_KEPT = 64                 # (a tall phone's help page shows about 40; a line is 0.1 to 0.3 MB)

    def kept_line(self, font, text, color):
        """`text` drawn, kept while it is among the last LINES_KEPT: a help page drew its 33 lines afresh each frame it scrolled
        (31 fps on the g54, 2026-12-28), and the chooser its names and rows. Not to be drawn on."""
        kept = self.__dict__.setdefault('_lines', OrderedDict())
        key = id(font), text, tuple(color)
        found = kept.get(key)
        if found is None:
            found = kept[key] = font, font.render(text, True, color)      # (with its font: an id is used again after it)
            if len(kept) > self.LINES_KEPT:
                kept.popitem(last=False)
        else:
            kept.move_to_end(key)
        return found[1]

    def cap_offset(self, points, font=None):
        """Distance from a rendered line's top to the middle of its capitals."""
        font = font or self.font(points)
        bounds = font.render('H', True, (0, 0, 0)).get_bounding_rect()
        return (bounds.y + bounds.height / 2) / self.scale

    def title_lines(self, text):
        if self.font(TITLE_PX).size(text)[0] / S <= PANEL_W - 60:
            return [text]
        # Long titles wrap onto two lines ("Episodes On Demand"), 52 points apart.
        words = text.split(' ')
        half = len(words) // 2 + (len(words) % 2)
        return [' '.join(words[:half]), ' '.join(words[half:])]

    def title(self, layer, text, top, height):
        lines = self.title_lines(text)
        pitch = 52 if len(lines) > 1 else self.font(TITLE_PX).get_linesize() / S * .92
        y = top + height / 2 - pitch * len(lines) / 2
        for line in lines:
            self.text(layer, line, 384, y + (pitch - self.font(TITLE_PX).get_height() / S) / 2 + 3, TITLE_PX, self.TITLE_COLOR,
                      center=True)
            y += pitch

    def panel(self, layer, top, bottom, title, *, header=HEADER, opaque=False):
        """The rounded bordered card: white header, `ROW_BACKGROUND` body, white footer. `opaque`: drawn solid, for the
        host's own text pages (ROADMAP 9.14: Sync's Receive page showed the kiwi logo behind it through its middle)."""
        fill = (lambda color: color) if opaque else self.see_through
        self.rect(layer, BLUE, (PANEL_X, top, PANEL_W, bottom - top), RADIUS)
        self.rect(layer, fill(FOOTER_COLOR), (PANEL_X + BORDER, top + BORDER, PANEL_W - 2 * BORDER, bottom - top - 2 * BORDER),
                  RADIUS - 4)
        self.rect(layer, fill(HEADER_COLOR), (PANEL_X + BORDER, top + BORDER, PANEL_W - 2 * BORDER, header - BORDER),
                  RADIUS - 4)
        self.rect(layer, fill(HEADER_COLOR), (PANEL_X + BORDER, top + header - 20, PANEL_W - 2 * BORDER, 20))
        self.title(layer, title, top, header)
        return top + header

    def back_button(self, layer, bottom, *, lit=False):
        lit = lit or self.pressed == ('pause_back',)        # held or just clicked, the blue turns darker
        left, lift = PANEL_X + BACK[0], BACK[1]
        top = bottom - lift - 58

        def art(index):
            image = self.art(32, index)
            if lit:
                image = image.copy()
                image.fill((round(255 * FOCUS_SHADE),) * 3, special_flags=pygame.BLEND_RGB_MULT)
            return image
        # Frames 13/14/15 are the button's cap, middle and cap (10 + 136 + 10 = 156 wide).
        x = left
        for index in (13, 14, 15):
            image = art(index)
            layer.blit(image, (x * S, top * S))
            x += image.get_width() / S
        arrow = art(12)
        layer.blit(arrow, (round((left + 78) * S - arrow.get_width() / 2), round((top + 29) * S - arrow.get_height() / 2)))
        return pygame.Rect(left, top, 156, 58)

    def gradient_pill(self, box, stops):
        """A pill whose color runs down through `stops` [(t, (r, g, b))], at the layer's density (shared: draw it,
        copy it to change it)."""
        S = self.scale
        return self._pill(round(box[2] * S), round(box[3] * S), tuple(stops))

    # Kept, as the pill's mask is a blend the iOS host draws in Python (the Options page's switches, every frame).
    @lru_cache(maxsize=32)
    def _pill(self, width, height, stops):
        surface = pygame.Surface((width, height), pygame.SRCALPHA).convert_alpha()
        for row in range(height):
            t = row / max(1, height - 1)
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t0 <= t <= t1:
                    f = (t - t0) / (t1 - t0) if t1 > t0 else 0
                    surface.fill(tuple(round(a + (b - a) * f) for a, b in zip(c0, c1)) + (255,), (0, row, width, 1))
                    break
        mask = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, width, height), border_radius=height // 2)
        surface.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return surface

    def control_right(self):
        """Points from the card's right side to its rows' controls (CONTROL_RIGHT; a skin's rows may keep more clear)."""
        return CONTROL_RIGHT

    def skin_switch(self):
        """Whether a skin draws its own switches (the host's native one is then not placed over them)."""
        return False

    def switch(self, layer, right, middle, on):
        """A classic UISwitch (light mode, from the owner's photo): 79 x 27 points. ON is a blue
        glossy track with a white label and the knob on the right; OFF a white track with a gray
        label and the knob on the left. `on` may be a knob position between them (`switch_position`): the track
        moves with the knob, the blue side and its label to its left, the white side and its label to its right."""
        width, height, knob = 79, 27, 27
        S = self.scale
        left, top = right - width, middle - height / 2
        rim = self.gradient_pill((left, top, width, height), [(0, (110, 110, 112)), (1, (150, 150, 152))])
        layer.blit(rim, (round(left * S), round(top * S)))
        layer.blit(self.switch_track(on), (round((left + .5) * S), round((top + .5) * S)))
        kx = left + float(on) * (width - knob)
        shade = self.gradient_pill((kx, top, knob, knob), [(0, (120, 120, 122)), (1, (140, 140, 142))])
        layer.blit(shade, (round(kx * S), round(top * S)))
        face = self.gradient_pill((kx + .6, top + .6, knob - 1.2, knob - 1.2),
                                  [(0, (205, 205, 205)), (.5, (232, 232, 232)), (1, (252, 252, 252))])
        layer.blit(face, (round((kx + .6) * S), round((top + .6) * S)))

    @lru_cache(maxsize=4)
    def switch_track(self, on):
        """The switch's track (inset half a point in its rim) with the knob at `on`, cut to its pill; it does not
        depend on where the switch sits, so a still switch is drawn once (its mask is a Python blend on iOS)."""
        width, height, knob = 79, 27, 27
        S = self.scale
        box = (.5, .5, width - 1, height - 1)
        track = self.gradient_pill(box, [(0, (15, 98, 163)), (.08, (0, 123, 227)), (.5, (2, 126, 232)),
                                         (.55, (30, 143, 238)), (1, (107, 178, 243))]).copy()
        off = self.gradient_pill(box, [(0, (170, 170, 172)), (.12, (215, 215, 217)), (.55, (240, 240, 242)),
                                       (1, (252, 252, 253))])
        kx = float(on) * (width - knob)
        split = round((kx + knob / 2 - box[0]) * S)
        track.fill((0, 0, 0, 0), (split, 0, track.get_width() - split, track.get_height()))
        track.blit(off, (split, 0), (split, 0, off.get_width() - split, off.get_height()))
        # The labels ride on the track, cut off by the pill: ON 27 points left of the knob, OFF 52 points right.
        control = self.control_font(15)
        y = height / 2 - self.cap_offset(15, control) - .5
        for label, x, color in (('ON', kx - 27, (255, 255, 255)), ('OFF', kx + 52, (128, 128, 128))):
            # (HdPauseMenu's own text: the label is the control's, not the page's. The Claire Hart skin's `text` turns
            # grey text off-white for its teal pages, and the OFF label vanished on the white track; g54, 2026-11-22.)
            HdPauseMenu.text(self, track, label, x - box[0], y, 15, color, center=True, font=control)
        mask = pygame.Surface(track.get_size(), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=track.get_height() // 2)
        track.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return track

    def slider(self, layer, top, value, key=None, *, place=True):
        """A UISlider row's control line (track between the two speaker icons). Where the host shows its own (iOS:
        a UISlider, graphics.native_controls), the icons are drawn and the track is placed for it instead (`place`
        False: not placed, a row scrolled partly out)."""
        middle = top + 86
        small, large = self.art(155, 53), self.art(155, 54)
        if dark_mode.on() and getattr(self, 'ui', None) is None:
            small, large = small.copy(), large.copy()
            for icon in (small, large):
                icon.fill((90, 94, 106), special_flags=pygame.BLEND_RGB_ADD)      # (dark grey art, on a dark row)
        layer.blit(small, (round(108 * S), round(middle * S - small.get_height() / 2)))
        layer.blit(large, (round(620 * S), round(middle * S - large.get_height() / 2)))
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

    @staticmethod
    def slider_value(x):
        """The volume a pointer at frame x sets: the slider's track runs from 143 to 603."""
        return (x - 143) / 460

    def rows_body(self, layer, top, height, color=None, *, lit=False):
        color = color or self.ROW_COLORS[0]
        if lit:
            color = lit_row(self, color)
        self.rect(layer, self.see_through(color), (PANEL_X + BORDER, top, PANEL_W - 2 * BORDER, height))
        self.rect(layer, self.SEPARATOR_COLOR, (PANEL_X + BORDER, top, PANEL_W - 2 * BORDER, 1))

    def row_color(self, index):
        return self.ROW_COLORS[index % 2]

    # Menu Text Size: the points a row's label may take beside a switch or a value, a chevron or a tick, and nothing, and the
    # room its lines leave of the row (at Normal, 500 points and whatever they take, as before).
    ROW_ROOM, CHEVRON_ROOM, LIST_ROOM, ROW_CLEAR = 440, 500, 530, 8

    valued = False                  # the page has rows with a value line: every row's label is as large as those leave it

    def row_text(self, label, height, value, across):
        """(label points, its lines, their pitch, value points) of a row: Menu Text Size's, the label smaller where its lines
        would run past the row."""
        def measured():
            px, small = menu_text.px(ROW_PX), menu_text.small(VALUE_PX)
            room = 500 if menu_text.scale() <= 1 else across or self.ROW_ROOM
            return (px, *self.label_lines(label, px, room), small)

        def fits():
            px, lines, pitch, small = measured()
            below = self.value_pitch(small) if value is not None or self.valued else 0
            return pitch * len(lines) + below <= height - self.ROW_CLEAR
        with menu_text.at(menu_text.largest(fits)):
            return measured()

    def label_lines(self, label, px, room):
        """(a row's label in lines of at most `room` points, their pitch)."""
        return self.wrapped(label, px, room), menu_text.px(26.6)

    def value_pitch(self, small):
        return VALUE_GAP + self.font(small).get_height() / S

    def row(self, layer, top, label, *, height=None, color=None, background=None, lit=False, badge=None, tint=None,
            value=None, across=None):
        """`badge`: (text, colour) of a tag before the label (none now: SWITCH_BADGES retired), in the episode list's style. `tint`: (word,
        colour) of a word in the label to colour (LABEL_TINTS). `value`: a line under the label in smaller letters (an
        option's current choice, CHOICE_NAMES). `height`: a row's at Menu Text Size unless given; `across`: its label's points
        at the larger ones (ROW_ROOM unless given)."""
        color = color or self.LABEL_COLOR
        height = menu_text.tall(ROW) if height is None else height
        self.rows_body(layer, top, height, background, lit=lit)
        x = PANEL_X + 31
        if badge is not None:
            x += self.badge(layer, x, top + height / 2, *badge) + BADGE_GAP
        # ("Privacy Policy/ EULA/ Terms & Conditions" wraps)
        px, lines, pitch, small = self.row_text(label, height, value, across)
        font = self.font(px)
        centre = top + height / 2
        if value is not None:
            # The label and its value line, centred together as the episode lists' title and subtitle are.
            label_height, value_height = font.get_height() / S, self.font(small).get_height() / S
            more = pitch * (len(lines) - 1) if menu_text.scale() > 1 else 0     # (a label on two lines, over its value)
            label_top = top + (height - (label_height + more + VALUE_GAP + value_height)) / 2
            centre = label_top + more / 2 + self.cap_offset(px)
            shown = self.font(small).render(value, True, color)
            shown.set_alpha(VALUE_ALPHA)
            layer.blit(shown, (round(x * S), round((label_top + label_height + more + VALUE_GAP) * S)))
        for index, line in enumerate(lines):
            middle = centre + (index - (len(lines) - 1) / 2) * pitch
            y = middle - self.cap_offset(px)
            self.text(layer, line, x, y, px, color)
            if tint is not None and tint[0] in line:
                self.text(layer, tint[0], x + font.size(line.partition(tint[0])[0])[0] / self.scale, y, px, tint[1])

    def badge(self, layer, x, middle, text, color):
        """A game's tag at (x, vertical middle), as the episode list draws it (desktop_episode_list_hd
        draw_standard_mark): a light plate in the colour, its border and its text. Returns its width."""
        S = self.scale
        label = self.font(menu_text.px(BADGE_PX)).render(text, True, color)
        width, height = label.get_width() / S + 2 * BADGE_PAD, menu_text.px(BADGE_HEIGHT)
        plate = pygame.Surface((round(width * S), round(height * S)), pygame.SRCALPHA)
        pygame.draw.rect(plate, (*color, 30), plate.get_rect(), border_radius=round(8 * S))
        pygame.draw.rect(plate, (*color, 200), plate.get_rect(), max(1, round(2 * S)), border_radius=round(8 * S))
        plate.blit(label, label.get_rect(center=plate.get_rect().center))
        layer.blit(plate, (round(x * S), round((middle - height / 2) * S)))
        return width

    # -- screens ---------------------------------------------------------
    def layout(self, settings, host_rows=(), *, message=''):
        """(layer, buttons): buttons are (Rect in points, command). Commands:
        ('pause_open', screen), ('pause_back',), ('resume',), ('main_menu',), ('save',), ('load',),
        ('pause_toggle', 'vibration'|'device_vibration'|'music'|'sound'|'side_panels'|'choice_hints'|'skip_minigames'|'hd_backdrop'|'hires_portraits'|'arena_minigames'|'arena_skin'),
        ('pause_slider', 'music'|'sound', Rect), ('pause_link', url). Options is a list of categories
        ('pause_open', 'options:<category>'), each a page of its switches and sliders. While a page slides in
        (`open` / `back`) the layer holds both cards and there are no buttons."""
        glide_scroll(self.state)                    # (a flicked page gliding on: scroll_fling)
        self.help_game, self.help_game_title = settings.get('help_game'), settings.get('help_game_title') or ''
        layer, buttons = self.screen_layout(settings, host_rows, message=message)
        self.valued = False
        self.shown, self.drawn = layer, ((settings, host_rows), {'message': message})
        self.shown_controls = self.screen_controls
        if self.slide is None:
            return layer, buttons
        direction, previous, elapsed = self.slide
        shift = ease_in_out(elapsed / SLIDE_MS) * layer.get_width()
        both = pygame.Surface(layer.get_size(), pygame.SRCALPHA).convert_alpha()
        both.blit(previous, (round(-direction * shift), 0))
        both.blit(layer, (round(direction * (layer.get_width() - shift)), 0))
        return both, []

    # shshd-runtime (General's Aspect Ratio): the frame's height in points the pages are laid out in. HD's 1024 for the
    # pause menu over a story (its card is centred in a taller frame: Desktop.card_frame); the app's own Options
    # (desktop_app_hd) set the menu frame's (Application.menu_frame), so a page is centred in it and a text page's card
    # runs taller, showing more lines.
    frame_height = FRAME[1]

    @staticmethod
    def row_height(count, room):
        """A row's height at Menu Text Size, or as tall as lets `count` of them stand in `room` points without scrolling,
        never under Normal's (one line of the largest text stands in that). A page too long even so scrolls, its rows as
        tall as the size asks."""
        row = menu_text.tall(ROW)
        fitted = int(room // count) if count else row
        return row if row <= ROW or fitted >= row or fitted < ROW else fitted

    def list_page(self, layer, buttons, title, rows, focus, *, back=True):
        """A card of plain rows, [(label, command)], centred: Pause, Options, Help & About. Rows too many for the frame (ten at
        3:4) scroll in a text page's bounds, as a page of options does; the card ran off the frame, its Back button with it
        (audit UI-4). Returns the foot's rule."""
        row = self.row_height(len(rows), self.frame_height - 2 * TALL[0] - HEADER - FOOT)
        height = HEADER + row * len(rows) + FOOT
        scrolling = height > self.frame_height
        top = (self.frame_height - height) / 2
        top, bottom = self.page_bounds() if scrolling else (top, top + height)
        body = self.panel(layer, top, bottom, title)
        area = pygame.Rect(PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, bottom - FOOT - body)
        if scrolling:
            state = self.state
            self.scroll_area, self.scroll_rows = area, True
            state.max_scroll = max(0., row * len(rows) - area.height)
            for i, (_, command) in enumerate(rows):
                if command == focus:            # The row the arrow keys reached comes into view.
                    state.scroll = min(max(state.scroll, (i + 1) * row - area.height), i * row)
            state.scroll = max(0., min(state.max_scroll, state.scroll))
            body -= state.scroll
            layer.set_clip(pygame.Rect(area.x * S, area.y * S, area.width * S, area.height * S))
            buttons.append((area, ('pause_scroll',)))       # (under the rows: a press scrolls once it moves)
        for i, (label, command) in enumerate(rows):
            y = body + i * row
            self.row(layer, y, label, height=row, background=self.row_color(i), lit=focus == command,
                     across=self.LIST_ROOM)
            rect = pygame.Rect(PANEL_X, y, PANEL_W, row)
            buttons.append((rect.clip(area) if scrolling else rect, command))
        if scrolling:
            layer.set_clip(None)
            self.rect(layer, self.SEPARATOR_COLOR, (area.x, area.y, area.width, 1))
        if back:
            buttons.append((self.back_button(layer, bottom, lit=focus == ('pause_back',)), ('pause_back',)))
        return bottom - FOOT

    def message_line(self, layer, message, buttons):
        """The menu's one-line message ("Progress saved") on a dark band of its own near the frame's foot: white on the card,
        which reaches there from eight rows and on History, it couldn't be read (audit UI-8). Over a
        page's Back button, not on it."""
        px = menu_text.px(22)
        lines = self.wrapped(message, px, 540)
        pitch, width = menu_text.px(28), max(self.font(px).size(line)[0] for line in lines) / self.scale
        height = pitch * len(lines) + 20
        back = next((rect.top for rect, command in buttons if command == ('pause_back',)), None)
        top = (self.frame_height - 58 if back is None else back - 24) - height
        pygame.draw.rect(layer, (24, 27, 36), [round(v * self.scale) for v in (384 - width / 2 - 22, top, width + 44, height)],
                         border_radius=round(14 * self.scale))
        for index, line in enumerate(lines):
            self.text(layer, line, 384, top + 10 + pitch * (index + .5) - self.cap_offset(px), px, (255, 255, 255), center=True)

    def screen_layout(self, settings, host_rows=(), *, message=''):
        """The current screen alone, at rest: `layout`'s (layer, buttons)."""
        layer = pygame.Surface((FRAME[0] * S, round(self.frame_height * S)), pygame.SRCALPHA).convert_alpha()
        strings, state, buttons = self.strings(), self.state, []
        self.screen_controls = []
        # (a page that scrolls sets these again; one that doesn't keeps no scroll a text page or wheel left)
        self.scroll_area, self.scroll_rows, state.max_scroll = None, False, 0.
        bottom_rule = None
        focus = state.focus
        if state.screen == 'pause':
            # Resume, then the story's own rows in order (Skip Ahead, Undo, Save / Load Progress, History, the Quest Journal), then
            # Options, Help and Main Menu
            entries = [(strings[20], ('resume',))]
            for flag, label, command in (('skip_ahead_row', SKIP_AHEAD_LABEL, ('skip_ahead',)),
                                         ('undo_row', UNDO_LABEL, ('undo',)),
                                         ('save_row', SAVE_PROGRESS_LABEL, ('save',)),
                                         ('load_row', LOAD_PROGRESS_LABEL, ('load',)),
                                         ('history_row', HISTORY_LABEL, ('history',)),
                                         ('journal_row', self.journal_label, ('journal',))):
                if settings.get(flag):
                    entries.append((label, command))
            entries += [(strings[10], ('pause_open', 'options')), (strings[120], ('pause_open', 'help')),
                        *([REPORT_ROW] if settings.get('report_row') else []),
                        (settings.get('leave_label') or strings[9], ('main_menu',))]     # (an Endless run's: Mini-Games)
            entries += list(host_rows)
            bottom_rule = self.list_page(layer, buttons, strings[8], entries, focus, back=False)
        elif state.screen == 'options':
            # The categories that have rows here, laid out as Help & About's list is.
            categories = [(label, ('pause_open', 'options:' + category)) for category, label in OPTION_CATEGORIES
                          if self.option_rows(category, settings, strings)]
            if settings.get('report_options'):
                categories.append(REPORT_ROW)           # (the chooser's, which has no Help & About)
            bottom_rule = self.list_page(layer, buttons, strings[10], categories, focus)
        elif state.screen == NAME_PAGE and self.entry is not None:
            self.name_page(layer, buttons)
        elif (state.screen.startswith(('options:', 'choice:')) or state.screen in DATA_TITLES
              or state.screen in self.row_pages):
            # Sound: the app's own Music / Sound switches and sliders. General: in a story, the side panels (a native
            # feature: the device shows them on rotation, so it has no switch or string of its own), then this
            # player's switches (exp-runtime's Options -> Cheats; no native strings, so the labels are this project's).
            category = (state.screen if state.screen in DATA_TITLES or state.screen in self.row_pages
                        or state.screen.startswith('choice:') else state.screen.split(':', 1)[1])
            rows = self.option_rows(category, settings, strings)
            # A host page's text over its rows (the legal page's, from its window's message). Plainly, the header is the
            # window's own (desktop_hd_menu.layout: a two-line title set smaller, the message in the header under it);
            # in the Claire Hart skin, whose panel keeps the title on its tab, the text sits on the panel over the rows
            # at their labels' inset (owner, 2026-11-22: the first version's big title and band read wrong in both).
            text = (self.row_texts.get(category) if category in self.row_pages
                    else settings.get(category[7:] + '_note') if category.startswith('choice:') else None)
            skinned = getattr(self, 'ui', None) is not None
            header, intro, intro_lines, window_head = HEADER, 0, [], None
            title = (DATA_TITLES.get(category) or (self.row_pages[category][0] if category in self.row_pages else None)
                     or CHOICE_LABELS.get(category[7:] if category.startswith('choice:') else None)
                     or PAGE_TITLES.get(category)
                     or dict(OPTION_CATEGORIES).get(category, strings[10]))
            if text and skinned:
                intro_px, intro_pitch = menu_text.px(TEXT_PX), menu_text.px(TEXT_PITCH)
                intro_lines = self.wrapped(text, intro_px, PANEL_W - 2 * BORDER - 2 * INTRO_LEFT)
                intro = len(intro_lines) * intro_pitch + 2 * INTRO_PAD
            elif text:
                window_head = self.window_header(title, text)
                header = window_head[0]
            low, high = self.page_bounds()
            # Rows at Menu Text Size (row_height): a slider's as much taller for its label, its track lower in it by that.
            sliders, dividers = (sum(kind == name for kind, _, _ in rows) for name in ('slider', 'divider'))
            single = len(rows) - sliders - dividers
            row = self.row_height(single + sliders, high - low - header - intro - FOOT - dividers * DIVIDER_ROW
                                  - sliders * (SLIDER_ROW - ROW))
            self.valued = any(kind in ('choice', 'folder', 'named', 'off') for kind, _, _ in rows)
            slider_row, lower = SLIDER_ROW + row - ROW, row - ROW
            heights = [slider_row if kind == 'slider' else DIVIDER_ROW if kind == 'divider' else row for kind, _, _ in rows]
            height = header + intro + sum(heights) + FOOT
            top = (self.frame_height - height) / 2
            # shshd-runtime: a page too tall to be centred whole (General's ten rows at 3:4, its back button cut off;
            # owner, 2026-11-22) fills a text page's bounds, and its rows scroll as a text page's lines do.
            scrolling = height > high - low
            top, bottom = (low, high) if scrolling else (top, top + height)
            if window_head is not None:
                body = self.panel(layer, top, bottom, '', header=header)
                self.draw_window_header(layer, top, window_head)
            else:
                body = self.panel(layer, top, bottom, title)
            if intro_lines:
                for index, line in enumerate(intro_lines):
                    self.text(layer, line, PANEL_X + INTRO_LEFT, body + INTRO_PAD + index * intro_pitch, intro_px,
                              self.TEXT_COLOR)
                body += intro
            area = pygame.Rect(PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, bottom - FOOT - body)
            if scrolling:
                self.scroll_area, self.scroll_rows = area, True
                state.max_scroll = max(0., sum(heights) - area.height)
                offset = 0.
                for (kind, _label, key), row_height in zip(rows, heights):
                    command = row_command(kind, key)
                    if focus is not None and (focus[:2] if kind == 'slider' else focus) == command:
                        # The row the arrow keys reached comes into view.
                        state.scroll = min(max(state.scroll, offset + row_height - area.height), offset)
                    offset += row_height
                state.scroll = max(0., min(state.max_scroll, state.scroll))
                layer.set_clip(pygame.Rect(area.x * S, area.y * S, area.width * S, area.height * S))
            y = body - state.scroll

            def add(rect, command):
                """A row's button, cut to what shows of it: a row scrolled out keeps an empty one, which no pointer
                hits but the arrow keys still reach (the next layout scrolls it into view)."""
                rect = pygame.Rect(rect)
                buttons.append((rect.clip(area) if scrolling else rect, command))

            def whole(row_top, row_height):
                """Whether a row shows whole: only then does the host place its own control over it (a UISwitch or
                UISlider is not cut by the card)."""
                return area.top - .5 <= row_top and row_top + row_height <= area.bottom + .5

            for index, (kind, label, key) in enumerate(rows):
                if kind == 'slider':
                    self.rows_body(layer, y, slider_row, self.row_color(index),
                                   lit=focus is not None and focus[:2] == ('pause_slider', key))
                    px = menu_text.px(ROW_PX)
                    self.text(layer, label, PANEL_X + 31, y + 39 + lower / 2 - self.cap_offset(px), px, self.row_mark())
                    track = self.slider(layer, y + lower, settings[key + '_volume'], key=key,
                                        place=not scrolling or whole(y, slider_row))
                    add(track, ('pause_slider', key, track))
                    y += slider_row
                    continue
                if kind == 'divider':
                    # (Story UI's line between this game's skins and the other game's: nothing to press)
                    self.rect(layer, self.PAGE_BACKGROUND, (PANEL_X + BORDER, y, PANEL_W - 2 * BORDER, DIVIDER_ROW))
                    self.rect(layer, self.SEPARATOR_COLOR, (PANEL_X + BORDER + 24, y + DIVIDER_ROW / 2 - 1,
                                                            PANEL_W - 2 * BORDER - 48, 2))
                    y += DIVIDER_ROW
                    continue
                command = row_command(kind, key)
                if kind == 'pick':
                    # A choice page's row: `key` is (option, value); the option's current value is ticked.
                    option, _value = key
                    self.row(layer, y, label, height=row, background=self.row_color(index), lit=focus == command,
                             across=self.CHEVRON_ROOM)
                    if label == settings.get(option) or label in settings.get(option + '_checked', ()):
                        self.check(layer, PANEL_X + PANEL_W - self.control_right() - 6, y + row / 2)
                    add((PANEL_X, y, PANEL_W, row), command)
                    y += row
                    continue
                if kind == 'folder':
                    # Data Management's Backups / Exports Folder: the folder in use under the label; the row opens the
                    # host's folder browser (the command its value button sent).
                    self.row(layer, y, label, height=row, background=self.row_color(index), lit=focus == command, value=settings[key],
                             across=self.CHEVRON_ROOM)
                    self.chevron(layer, PANEL_X + PANEL_W - self.control_right() - 8, y + row / 2)
                    add((PANEL_X, y, PANEL_W, row), command)
                    y += row
                    continue
                if kind == 'choice':
                    self.row(layer, y, label, height=row, background=self.row_color(index), lit=focus == command,
                             tint=legacy_tag(LABEL_TINTS.get(key)), value=settings[key], across=self.CHEVRON_ROOM)
                    self.chevron(layer, PANEL_X + PANEL_W - self.control_right() - 8, y + row / 2)
                    add((PANEL_X, y, PANEL_W, row), command)
                    y += row
                    continue
                if kind == 'off':
                    # A host page's greyed row with the reason under its label (a newer version's backup); a press says more.
                    value = next(row[3] for row in self.row_pages[category][1] if row[:2] == (key, label))
                    self.row(layer, y, label, height=row, background=self.row_color(index), lit=focus == command, value=value,
                             across=self.LIST_ROOM)
                    veil = pygame.Surface(((PANEL_W - 2 * BORDER) * S, (row - 2) * S), pygame.SRCALPHA)
                    veil.fill((*self.PAGE_BACKGROUND[:3], 120))
                    layer.blit(veil, ((PANEL_X + BORDER) * S, y * S))
                    add((PANEL_X, y, PANEL_W, row), command)
                    y += row
                    continue
                if kind == 'named':
                    # A host page's row with its value under the label (Edit Names: the name now), opening another page.
                    value = next(row[3] for row in self.row_pages[category][1] if row[0] == key)
                    self.row(layer, y, label, height=row, background=self.row_color(index), lit=focus == command, value=value,
                             across=self.CHEVRON_ROOM)
                    self.chevron(layer, PANEL_X + PANEL_W - self.control_right() - 8, y + row / 2)
                    add((PANEL_X, y, PANEL_W, row), command)
                    y += row
                    continue
                self.row(layer, y, label, height=row, background=self.row_color(index), lit=focus == command,
                         tint=legacy_tag(LABEL_TINTS.get(key)),
                         across=None if kind in ('switch', 'cycle') else self.LIST_ROOM)
                if kind == 'switch' and pygame.native_controls is not None and not self.skin_switch():
                    # The host's own control (the iOS host's UISwitch), placed over the row (place_controls).
                    if not scrolling or whole(y, row):
                        self.screen_controls.append(dict(kind='switch', key=key,
                                                         right=PANEL_X + PANEL_W - self.control_right(),
                                                         middle=y + row / 2, on=bool(settings.get(key, False))))
                    add((PANEL_X + PANEL_W - 250, y, 250, row), ('pause_toggle', key))
                elif kind == 'switch':
                    self.switch(layer, PANEL_X + PANEL_W - self.control_right(), y + row / 2,
                                self.switch_position(key, settings.get(key, False)))
                    add((PANEL_X + PANEL_W - 250, y, 250, row), ('pause_toggle', key))
                elif kind == 'cycle':
                    # As wide as its value needs (Start In's "Surviving High School"), at least CYCLE_SIZE.
                    points, tall = menu_text.small(CYCLE_POINTS), menu_text.small(CYCLE_SIZE[1])
                    width = max(CYCLE_SIZE[0], self.font(points).size(settings[key])[0] / self.scale + 28)
                    box = pygame.Rect(PANEL_X + PANEL_W - self.control_right() - width, y + (row - tall) / 2, width, tall)
                    self.cycle_button(layer, box, settings[key], pressed=self.pressed == ('pause_cycle', key), points=points)
                    add(box, ('pause_cycle', key))
                else:
                    add((PANEL_X, y, PANEL_W, row), command)     # an action or a page
                y += row
            if scrolling:
                layer.set_clip(None)
                self.rect(layer, self.SEPARATOR_COLOR, (area.x, area.y, area.width, 1))
                buttons.insert(0, (area, ('pause_scroll',)))   # (under the rows: a press scrolls once it moves)
            bottom_rule = bottom - FOOT
            buttons.append((self.back_button(layer, bottom, lit=focus == ('pause_back',)), ('pause_back',)))
            action = self.row_actions.get(category) if category in self.row_pages else None
            if action is not None:
                command = ('pause_action', action[0])
                buttons.append((self.footer_action(layer, bottom, action[1],
                                                   lit=focus == command or self.pressed == command), command))
        elif state.screen == 'help':
            pages = [(self.help_label(page, strings), ('pause_open', page)) for page in self.help_order()]
            if settings.get('report_help'):
                pages.append(REPORT_ROW)                # (the main menu's: in a story it's on the pause menu itself)
            bottom_rule = self.list_page(layer, buttons, strings[120], pages, focus)
        else:
            self.text_page(layer, buttons)
        if self.scroll_area is None:
            state.scroll = 0.
        if bottom_rule is not None:
            self.rect(layer, self.SEPARATOR_COLOR, (PANEL_X + BORDER, bottom_rule, PANEL_W - 2 * BORDER, 1))
        if message:
            self.message_line(layer, message, buttons)
        self.buttons = buttons
        return layer, buttons

    pressed = None                  # the command under the pointer, for buttons drawn pressed (set by the host)
    buttons = ()                    # the last layout's buttons, for `key`
    # shshd-runtime: the last layout's scrolling area (points), or None: a text page's body, or the rows of a page too
    # tall for its frame (General's ten rows at 3:4, 2026-11-22). A press in it scrolls once it moves (`drag_scroll`).
    scroll_area = None
    scroll_rows = False             # the scrolling page is one of rows: the arrow keys move between them, not the page

    def key(self, key):
        state = self.state
        commands = [command for _, command in self.buttons]
        if ('pause_scroll',) in commands and key in PAGE_KEYS and (
                not self.scroll_rows or key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN)):
            state.scroll = min(state.max_scroll, max(0., state.scroll + PAGE_KEYS[key]))
            return None
        # (a text page's links too, those in view: Up and Down scroll the page, Left / Right / Tab reach them; ROADMAP
        # 3.74, 2026-12-17: only a tap opened one)
        # A link over two lines is two buttons and one stop: the walk stayed at its first (audit UI-3).
        targets = []
        for command in commands:
            if command[0] != 'pause_scroll' and command not in targets:
                targets.append(command)
        focus = state.focus if state.focus in targets else None
        if focus is not None and focus[0] == 'pause_slider' and key in (pygame.K_LEFT, pygame.K_RIGHT):
            return 'pause_volume', focus[1], VOLUME_STEP if key == pygame.K_RIGHT else -VOLUME_STEP
        if focus_step(key):
            state.focus = step_focus(targets, focus, focus_step(key))
        elif key in KEYS_ACTIVATE and focus is not None and focus[0] != 'pause_slider':
            return focus
        elif key in KEYS_ACTIVATE and focus is None and targets:
            state.focus = targets[0]        # nothing highlighted: Enter (a controller's confirm) shows where it is
        return None

    SWITCH_LABELS = SWITCH_LABELS        # a game's own wording (desktop_cod_pause.CodPauseMenu)

    def option_rows(self, category, settings, strings):
        """[(kind, label, key)] of an Options category: 'switch', 'slider', 'cycle' or 'action' rows, those whose
        setting the host offers."""
        if category == 'sound':
            # This player's buzz in place of the iPhone's vibration (PR #10), under its own name. A device's own
            # vibrator is Vibration (DEVICE_VIBRATION_LABEL), a separate switch after it.
            vibration = [('switch', VIBRATION_SOUND_LABEL, 'vibration')] if 'vibration' in settings else []
            prompt = [('switch', SKIP_SOUND_PROMPT_LABEL, 'skip_sound_prompt')] if 'skip_sound_prompt' in settings else []
            # The device's own vibrator (General's before 3.70), unless only a controller vibrates: the Controller page's
            device = ([('switch', self.SWITCH_LABELS['device_vibration'], 'device_vibration')]
                      if 'device_vibration' in settings and not settings.get('controller_vibration') else [])
            return [('switch', strings[12], 'music'), ('slider', strings[13], 'music'),
                    ('switch', strings[14], 'sound'), ('slider', strings[15], 'sound')] + vibration + device + prompt
        if category == 'controller':
            if 'controller_confirm' not in settings:
                return []
            rows = [('choice', CONFIRM_BUTTON_LABEL, 'controller_confirm')]
            if 'grid_controls' in settings:
                rows.append(('choice', GRID_CONTROLS_LABEL, 'grid_controls'))
            if 'device_vibration' in settings and settings.get('controller_vibration'):
                rows.append(('switch', self.SWITCH_LABELS['device_vibration'], 'device_vibration'))
            return rows
        if category in OPTION_PAGE_KEYS:
            rows = []
            for key in OPTION_PAGE_KEYS[category]:
                if key not in settings or key in OWN_ADDON_ROWS and settings.get('addon_game'):
                    continue
                if key in ACTION_ROWS:
                    label = UNLOCK_WARP_LABEL if key == 'unlock_warp' else settings[key]      # (G5, 3.84: opens its page)
                    rows.append(('action', label, key))
                elif key in CHOICE_LABELS:
                    rows.append(('choice', CHOICE_LABELS[key], key))
                else:
                    rows.append(('switch', self.SWITCH_LABELS[key], key))
            return rows
        if category == 'addons':
            # Only an add-on game's own rows (owner, 2026-11-28): SHS and CoD have no Add-Ons; the dependent skins
            # follow their game's Use Translated Mini-Games
            if not settings.get('addon_game'):
                return []
            return [('switch', self.SWITCH_LABELS[key], key) for key in ADDON_KEYS
                    if key in settings and key != 'ch_portraits'] + self.addon_choices(settings)
        if category == 'data':
            first = [('action', label, key) for key, label in DATA_FIRST if key in settings]
            pages = [('page', title, screen) for screen, title, rows in DATA_PAGES
                     if any(key in settings for key, _ in rows)]
            return first + pages + [('action', label, key) for key, label in DATA_LAST if key in settings]
        if category in DATA_TITLES:
            # A row whose setting is a name (Backups / Exports Folder: the folder's) shows it under its label, as General's
            # choices show theirs (owner, 2026-11-19; it was on a value button).
            rows = next(rows for screen, _, rows in DATA_PAGES if screen == category)
            return [('folder' if isinstance(settings[key], str) else 'action',
                     settings.get(key + '_label', label), key) for key, label in rows if key in settings]
        if category in self.row_pages:
            return [(kind[0] if kind else 'action', label, key) for key, label, *kind in self.row_pages[category][1]]
        if category.startswith('choice:'):
            option = category[7:]
            names = settings.get(option + '_names') or CHOICE_NAMES.get(option, {})
            return ([('divider', '', CHOICE_DIVIDER) if value == CHOICE_DIVIDER else ('pick', name, (option, value))
                     for value, name in names.items()] if option in settings else [])
        return []

    @staticmethod
    def addon_choices(settings):
        """The add-on options that are one of a few values, after the switches (Claire Hart's Power-Ups and Round Style;
        Story UI is in Extras)."""
        return [('choice', CHOICE_LABELS[key], key) for key in ADDON_CHOICES if key in settings and key != 'ch_dialogue']

    def check(self, layer, right, middle):
        """The tick on a choice page's current row, ending `right`, centred on `middle`."""
        S = self.scale
        points = [(right - 26, middle), (right - 16, middle + 10), (right, middle - 12)]
        pygame.draw.lines(layer, self.TITLE_COLOR, False, [(round(x * S), round(y * S)) for x, y in points], round(5 * S))

    def row_mark(self):
        """The colour of what is drawn on a row beside its label (a chevron), and of a slider's label."""
        return self.LABEL_COLOR

    def chevron(self, layer, right, middle):
        """The `>` on a row that opens a page of choices."""
        S = self.scale
        points = [(right - 10, middle - 12), (right, middle), (right - 10, middle + 12)]
        pygame.draw.lines(layer, self.row_mark(), False, [(round(x * S), round(y * S)) for x, y in points], round(4 * S))

    def cycle_button(self, layer, box, label, *, pressed=False, points=None):
        """A footer-style button holding a value: caps and middle from pack 32 scaled to `box` (the caps keep their
        shape), the label in white."""
        S = self.scale
        first, middle, last = (self.art(32, i) for i in self.CYCLE_FRAMES[bool(pressed)])
        x, y, width, height = box
        cap = first.get_width() / S * height / (first.get_height() / S)
        layer.blit(pygame.transform.smoothscale(first, (round(cap * S), round(height * S))), (round(x * S), round(y * S)))
        layer.blit(pygame.transform.smoothscale(middle, (round((width - 2 * cap) * S), round(height * S))),
                   (round((x + cap) * S), round(y * S)))
        layer.blit(pygame.transform.smoothscale(last, (round(cap * S), round(height * S))),
                   (round((x + width - cap) * S), round(y * S)))
        text = self.font(points or CYCLE_POINTS).render(label, True, (255, 255, 255))
        layer.blit(text, text.get_rect(center=(round((x + width / 2) * S), round((y + height / 2 - 2) * S))))

    # Points of the frame's top and bottom that a phone's status bar and navigation or gesture bar cover (the host's
    # menu_top_pad / menu_bottom_pad): a text page, which otherwise runs the frame's height, keeps BAR_GAP clear of them
    # (owner, g54, 2026-11-19: About and Help's pages came close to both).
    top_pad = bottom_pad = 0
    BAR_GAP = 12

    def page_bounds(self):
        """(top, bottom) a card may fill: a text page's, and a page of rows too tall to be centred whole."""
        top, bottom = TALL[0], TALL[1] + self.frame_height - FRAME[1]
        if self.top_pad:
            top = max(top, self.top_pad + self.BAR_GAP)
        if self.bottom_pad:
            bottom = min(bottom, self.frame_height - self.bottom_pad - self.BAR_GAP)
        return top, bottom

    @staticmethod
    def word_parts(word, width, font):
        """A word of `page_lines` in as many parts as lines it needs: one too wide for its own (a folder's path or a web address
        at a large Menu Text Size) broken as a message's is (hd_ui.long_words_broken), each part keeping its links."""
        plain = ''.join(text for text, _ in word)
        if font.size(plain)[0] / S <= width:
            return [word]
        from .hd_ui import long_words_broken
        parts, letters = [], [(letter, url) for text, url in word for letter in text]
        for part in long_words_broken(plain, lambda piece: font.size(piece)[0] / S <= width).split('\n'):
            taken, letters = letters[:len(part)], letters[len(part):]
            pieces = []
            for letter, url in taken:
                if pieces and pieces[-1][1] == url:
                    pieces[-1] = (pieces[-1][0] + letter, url)
                else:
                    pieces.append((letter, url))
            parts.append(pieces)
        return parts

    def page_lines(self, body, width, font):
        """`body` in lines no wider than `width` points: each a list of words, each a list of (text, url) pieces. Kept per
        text and width (V120_PLAN.md H1: a long History re-wrapped every frame, a size measured a word, made the page
        crawl), so a page is wrapped once while it's open."""
        key = (body, width, id(font), menu_text.scale())
        wraps = self.__dict__.setdefault('_wraps', {})        # (each menu its own)
        lines = wraps.get(key)
        if lines is not None:
            return lines
        lines = []
        for paragraph in body.split('\n'):
            current, words = [], []                 # (words: the line's plain texts, measured as one string)
            for word in (part for whole in link_words(paragraph) for part in self.word_parts(whole, width, font)):
                plain = ''.join(t for t, _ in word)
                if current and font.size(' '.join(words + [plain]))[0] / S > width:
                    lines.append(current)
                    current, words = [word], [plain]
                else:
                    current, words = current + [word], words + [plain]
            lines.append(current)
        if len(wraps) > 8:
            wraps.clear()
        wraps[key] = lines
        return lines

    def text_page(self, layer, buttons):
        state = self.state
        title, body = self.text_lines(state.screen)
        top, bottom = self.page_bounds()
        # Two-line titles get a taller header, as photographed (152 points).
        header = HEADER + 40 if len(self.title_lines(title)) > 1 else HEADER
        # shshd-runtime (ROADMAP 9.14): the host's own text pages (Sync's Receive, Library Info) have no original to
        # match and stand over the menus' logos, so they're solid; the game's own text pages keep the see-through card.
        opaque = state.screen in self.text_pages
        self.panel(layer, top, bottom, title, header=header, opaque=opaque)
        first = top + header
        area = pygame.Rect(PANEL_X + BORDER, first, PANEL_W - 2 * BORDER, bottom - FOOT - first)
        self.rect(layer, self.PAGE_BACKGROUND if opaque else self.see_through(self.PAGE_BACKGROUND), area)
        self.rect(layer, self.SEPARATOR_COLOR, (area.x, area.y, area.width, 1))
        px, pitch = menu_text.px(TEXT_PX), menu_text.px(TEXT_PITCH)
        font = self.font(px)
        lines = self.page_lines(body, area.width - 36, font)
        state.max_scroll = max(0., len(lines) * pitch + 24 - area.height)
        state.scroll = max(0., min(state.max_scroll, state.scroll))
        clip = pygame.Rect(area.x * S, area.y * S, area.width * S, area.height * S)
        layer.set_clip(clip)
        y = area.y + 16 - state.scroll
        links = []
        for line in lines:
            if area.y - pitch < y < area.bottom:
                self.text(layer, ' '.join(''.join(t for t, _ in word) for word in line), area.x + 21, y, px,
                          self.TEXT_COLOR)
                # Each linked piece is underlined and tappable where it sits in its line (this player's own addition;
                # a native text page's body never carries a link, see `LINK_PATTERN`).
                prefix, spans = '', []              # [left, right, url]; a link's words join across their spaces
                linked = any(url is not None for word in line for _, url in word)
                for index, word in enumerate(line if linked else ()):
                    if index:
                        prefix += ' '
                    for text, url in word:
                        left, right = font.size(prefix)[0] / S, font.size(prefix + text)[0] / S
                        if url is not None:
                            if spans and spans[-1][2] == url and spans[-1][1] >= font.size(prefix.rstrip(' '))[0] / S:
                                spans[-1][1] = right
                            else:
                                spans.append([left, right, url])
                        prefix += text
                underline_y = round(y + px - 2)
                for left, right, url in spans:
                    pygame.draw.line(layer, self.TEXT_COLOR, (round((area.x + 21 + left) * S), underline_y * S),
                                     (round((area.x + 21 + right) * S), underline_y * S), max(1, S))
                    links.append((pygame.Rect(area.x + 21 + left, y, right - left, pitch), url))
            y += pitch
        layer.set_clip(None)
        self.rect(layer, self.SEPARATOR_COLOR, (area.x, area.bottom, area.width, 1))
        buttons.append((self.back_button(layer, bottom, lit=state.focus == ('pause_back',)), ('pause_back',)))
        buttons.append((area, ('pause_scroll',)))
        self.scroll_area = area
        for rect, url in links:
            buttons.append((rect.clip(area), ('pause_link', url)))
            if state.focus == ('pause_link', url) and rect.clip(area).height:
                self.rect(layer, (255, 214, 102), rect.clip(area).inflate(6, 4), 4, 2)

    entry = None                    # Edit Names' field (desktop_names.NameEntry) for its page, NAME_PAGE
    ENTRY_LEFT, ENTRY_H, ENTRY_PX = 31, 74, 40
    ENTRY_BODY = 176                # the page's body: the field, and a line under it
    KEYS_GAP = 14                   # from the card to the on-screen keyboard under it

    def name_page(self, layer, buttons):
        """Edit Names' page for one name: a card at the frame's top, clear of a phone's keyboard, with the field, a line under
        it, Back and Save; and with a controller the on-screen keyboard under the card (onscreen_keyboard.py's keys)."""
        entry, state = self.entry, self.state
        top = self.page_bounds()[0]
        px, pitch = menu_text.px(TEXT_PX), menu_text.px(TEXT_PITCH)
        note = (self.wrapped(f'Leave it empty to go back to {entry.default}.', px, PANEL_W - 2 * self.ENTRY_LEFT)
                if entry.default else [])
        room = self.ENTRY_BODY + round(max(0, len(note) - 1) * pitch + max(0, pitch - TEXT_PITCH))
        bottom = top + HEADER + room + FOOT
        body = self.panel(layer, top, bottom, entry.title, opaque=True)
        self.rect(layer, self.PAGE_BACKGROUND, (PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, room))
        self.rect(layer, self.SEPARATOR_COLOR, (PANEL_X + BORDER, body, PANEL_W - 2 * BORDER, 1))
        field = pygame.Rect(PANEL_X + self.ENTRY_LEFT, body + 26, PANEL_W - 2 * self.ENTRY_LEFT, self.ENTRY_H)
        self.rows_field(layer, field)
        font = self.font(self.ENTRY_PX)
        shown = entry.draft or entry.default
        x, middle = field.x + 18, field.y + field.height / 2
        if shown:
            surface = font.render(shown, True, self.entry_ink())
            if not entry.draft:
                surface.set_alpha(110)                  # (empty: the game's own name, faint, which Save goes back to)
            layer.blit(surface, (round(x * S), round((middle - self.cap_offset(self.ENTRY_PX)) * S)))
        caret = x + (font.size(entry.draft)[0] / S + 3 if entry.draft else -4)
        self.rect(layer, self.TITLE_COLOR, (caret, field.y + 15, 3, field.height - 30))
        if entry.default and entry.draft != entry.default:
            for index, line in enumerate(note):
                self.text(layer, line, field.x, field.bottom + 14 + index * pitch, px, self.TEXT_COLOR)
        buttons.append((field, ('name_field',)))
        self.rect(layer, self.SEPARATOR_COLOR, (PANEL_X + BORDER, bottom - FOOT, PANEL_W - 2 * BORDER, 1))
        buttons.append((self.back_button(layer, bottom, lit=state.focus == ('pause_back',)), ('pause_back',)))
        save = ('pause_action', 'name_save')
        buttons.append((self.footer_action(layer, bottom, 'Save', lit=save in (state.focus, self.pressed)), save))
        if entry.keyboard is not None:
            self.draw_keys(layer, buttons, bottom + self.KEYS_GAP, entry.keyboard, entry.draft, 'name_key')

    def entry_ink(self):
        color = self.TEXT_COLOR
        return dark_mode.text_tone(color) if getattr(self, 'ui', None) is None else color

    def rows_field(self, layer, box):
        """A field to type in: a row's fill inside a rule."""
        self.rect(layer, self.SEPARATOR_COLOR, box, 10)
        inner = pygame.Rect(box.x + 2, box.y + 2, box.width - 4, box.height - 4)
        self.rect(layer, self.PAGE_BACKGROUND, inner, 8)

    KEYS_BORDER = BLUE              # the on-screen keyboard's, as the card's

    @staticmethod
    def keys_height():
        """How tall draw_keys' keyboard is, in points."""
        from .onscreen_keyboard import BOTTOM, TOP, WIDTH
        return (BOTTOM - TOP) * PANEL_W / WIDTH

    def draw_keys(self, layer, buttons, top, keyboard, draft, command):
        """The on-screen `keyboard` for `draft` from `top` down, as wide as the card, its keys in their own places, each
        (`command`, its index): under the name page's card, and over a searched list's lower part (desktop_episode_search)."""
        from .onscreen_keyboard import BOTTOM, LEFT, TOP, WIDTH
        k = PANEL_W / WIDTH
        place = lambda x, y, w, h: pygame.Rect(PANEL_X + (x - LEFT) * k, top + (y - TOP) * k, w * k, h * k)
        self.rect(layer, self.KEYS_BORDER if getattr(self, 'ui', None) is None else self.SEPARATOR_COLOR,
                  place(LEFT, TOP, WIDTH, BOTTOM - TOP), RADIUS)
        panel = place(LEFT, TOP, WIDTH, BOTTOM - TOP)
        self.rect(layer, self.PAGE_BACKGROUND, (panel.x + BORDER, panel.y + BORDER, panel.width - 2 * BORDER,
                                                panel.height - 2 * BORDER), RADIUS - 4)
        ink = self.entry_ink()
        for index, ((key, box), (label, enabled)) in enumerate(zip(keyboard.keys, keyboard.labels(draft))):
            box = place(*box)
            if index == keyboard.focus:
                self.rect(layer, (255, 214, 102), box.inflate(8, 8), 11)
            self.rows_field(layer, box)
            if key == 'shift' and keyboard.shift and enabled:
                self.rect(layer, self.TITLE_COLOR, box.inflate(-10, -10), 6, 2)     # (Shift on: an inner ring)
            points = 30 if len(label) == 1 else 22
            surface = self.font(points).render(label, True, ink)
            if not enabled:
                surface.set_alpha(90)
            layer.blit(surface, (round(box.centerx * S - surface.get_width() / 2),
                                 round((box.centery - self.cap_offset(points)) * S)))
            buttons.append((box, (command, index)))

    # -- dimming ----------------------------------------------------------
    @staticmethod
    def sepia(surface, dim=True):
        """The frame dimmed and tinted the way the pause overlay does."""
        native = getattr(pygame.transform, 'color_matrix', None)
        if native is not None:
            # the iOS host's color_matrix: no Python pass over the frame
            return HdPauseMenu.dimmed(native(surface, SEPIA), dim)
        image = Image.frombytes('RGB', surface.get_size(), pygame.image.tobytes(surface, 'RGB'))
        image = image.convert('RGB', SEPIA)
        scene = pygame.image.frombytes(image.tobytes(), image.size, 'RGB')
        if not surface.get_flags() & pygame.SRCALPHA:
            # In the window's own format: its 24-bit picture took 9 ms of every paused frame on the g54 (2026-12-25).
            scene = scene.convert(surface)
        return HdPauseMenu.dimmed(scene, dim)

    @staticmethod
    def dimmed(scene, dim=True):
        """The tinted scene, darker under Dark Mode's card (not under a skin's: `dim` False)."""
        if dim and dark_mode.on():
            scene.fill(dark_mode.DIM, special_flags=pygame.BLEND_RGB_MULT)
        return scene
