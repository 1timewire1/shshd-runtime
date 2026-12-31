"""Shared gameplay frontend; all story decisions remain in the KiWi runtime."""
from collections import OrderedDict
from dataclasses import astuple
from io import BytesIO
from copy import deepcopy
import logging
import math
import os
import random
import re
from types import SimpleNamespace
import weakref
import webbrowser

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
from .graphics import faded
from . import graphics as pygame

from .app_icon import set_window_icon
from .content import ContentError, presentation_feature
from .audio import music_cue
from .games import GAMES, game_id, has_translated_minigames
from .content import feature_pack, free_setting, optional_art_offered, pack_setting
from .dsi import picture_for as dsi_picture_for
from .backdrop_slices import pan_box
from .desktop_text import BitmapTextRenderer
from .desktop_dialogue import DialogueRenderer
from .desktop_choice import ChoiceRenderer
from .desktop_pause import PAUSE_OPEN_MS, PauseRenderer, pause_scale
try:
    # SHS HD's football and word grid draw with SHS's own layout helpers (exp_runtime.shs), which a CoD-only install
    # lacks; CoD never plays either (tools/test_packages.py's cod-player case).
    from .desktop_football_hd import HdFootballRenderer
    from .desktop_word_hd import HdWordRenderer
    from .desktop_shs11_hd import Shs11HdRenderer
except ImportError:
    HdFootballRenderer = HdWordRenderer = Shs11HdRenderer = None
from .location_pan import LocationPan, default_ease
from .desktop_message_hd import CodMessageRenderer, HdMessageRenderer
from .desktop_nr_arena import NRArenaRenderer
from .desktop_nr_arena_x360 import X360ArenaRenderer
from .desktop_x360_diss import X360DissRenderer
from .desktop_x360_battle import X360BattleRenderer
from .desktop_x360_leash import X360LeashRenderer, drag_direction, stick_direction
from .desktop_cutscene import CutsceneRenderer
from .desktop_x360_puzzle import X360PuzzleRenderer, cell_at, on_board
from .desktop_x360_slot import X360SlotRenderer
from .desktop_shs11_memory import Shs11MemoryRenderer, memory_spec
from .desktop_brew_catch import BrewCatchRenderer
from .desktop_hss_bubbles import HssBubblesRenderer, K as BUBBLE_K
from .desktop_claire_round import ClaireRoundRenderer, SOUND_BUTTON as CLAIRE_BUTTON
from .desktop_shadows_round import ShadowsRoundRenderer, SOUND_BUTTON as SHADOWS_BUTTON
from .desktop_shs11_reflex import Shs11ReflexRenderer
from .gamepad import REPEAT_DELAY_MS, REPEAT_MS
from .x360_games import DOWN, LEFT, RIGHT, SHAKE_WINDOW_STICK_MS, UP
from .x360_diss import (ROUND_BACKGROUNDS as X360_ROUND_BACKGROUNDS, ROUND_EPISODE as X360_ROUND_EPISODE,
                        SOUND_BAD as X360_SOUND_BAD,
                        SOUND_GOOD as X360_SOUND_GOOD, SOUND_REMIX as X360_SOUND_REMIX)
from .shs11_games import GAME_SOUNDS as SHS11_GAME_SOUNDS, GRID_SOUNDS, PLAY
from . import desktop_tree_zoom, frame_log, momentum, scene_fade
from .menu import skip_ahead_mode
from .desktop_pause_hd import (BONUS_SCENES_NAMES, SHOW_TROPHIES_NAMES, SKIP_AHEAD_NAMES, promo_settings, ASPECT_NAMES, current_name, offered_names, CH_BACKDROP_NAMES, CLAIRE_POWERUPS_NAMES, ROUND_STYLE_NAMES, SD_PORTRAITS_NAMES, TEXT_ANIMATION_NAMES, AUTOPLAY_SPEED_NAMES, CONFIRM_NAMES, CONFIRM_NOTE, DSI_LANGUAGE_NAMES, DSI_BACKGROUNDS_NAMES, dsi_backgrounds_value, SHS11_LANGUAGE_NAMES, STORY_LANGUAGE_NAMES, GRID_CONTROLS_NAMES, HdPauseMenu, HISTORY_LABEL, KEYS_ACTIVATE, LANGUAGE_NAMES,
                               drag_scroll, focus_step, place_controls, scroll_press, scroll_release)
from . import backdrop_fit, frame_shape
from . import dark_mode
from .vector_text import sizable
from . import menu_text
from . import text_size
from . import motion as ui_motion
from .desktop_badge_hd import HdSceneBadge
from .ad_intro import has_links
from .game_links import web_page
from .hd_choice import SELECT_MS, TRANSITION_MS, panel_alpha
from .hd_ui import FRAME as HD_FRAME, S as HD_S
from .menu_engine import BACK, CUSTOM_MENUS, ENGINE, MenuEngineData, MenuEngineError, MenuStack
from .desktop_picker import CharacterPickerRenderer, CodCharacterPickerRenderer, HdCharacterPickerRenderer
from .animation_curves import ease_in_out
from .desktop_loading import HdLoadingRenderer, LOADING_CLOSE_MS, LoadingRenderer
from .desktop_message import MessageRenderer
from .desktop_panels import DTViewRenderer, FaceplacePanelRenderer
from .desktop_title import CodTitleRenderer, HdTitleRenderer, TitleRenderer
from .desktop_faceplace_alert import ALERT_SOUND as FACEPLACE_ALERT_SOUND, FaceplaceAlertRenderer
from .desktop_input import InputRenderer, INPUT_RECT
from .desktop_side_panels import SidePanels
from .dtview_faceplace import NOT_WARPABLE
from .fonts import TextStyle
from .loading import LoadingScreen
from .runtime import SERIALS, SaveError, Session, serial_of
from .skip_ahead import can_skip, skip_ahead
from .replays import ReplayKeeper
from .undo import chain_for, is_stop
from .safety import REPORT_IT, STORY_KEPT, STORY_STOPPED
from . import quest_journal
from .minigame_footer import footer as minigame_footer
from .minigames import MINIGAMES
from .choice_hints import (ARENA_RESULTS, arena_outcomes, arena_skip_options, brew_catch_outcomes,  # noqa: F401 (options: re-exported)
                           brew_catch_skip_options, shs11_outcomes, shs11_skip_options, word_game_options, word_game_outcomes,
                           x360_slot_outcomes)
from .scene_badge import outline_badge_text
from .pointer import ButtonPress, step_focus
from .text_input import accept_name_character, validate_name
from .ui_sound import UiSounds
from .ambience import Ambience
from .music_stream import FADE_MS, MusicStream
from .ui_assets import ImagePack, Rect
from .vibration import buzz_wav
from .vm import VMError
from .addon_features import game_table


# G3 (owner, 2026-11-29): this player's own questions over a story, in the game's window: their menus and Yes actions
LOAD_ASK, SAVE_ASK, REWIND_ASK, ASK_ACTIONS = CUSTOM_MENUS + 10, CUSTOM_MENUS + 11, CUSTOM_MENUS + 12, 90000
TOLD = CUSTOM_MENUS + 14            # Desktop.tell
OPEN_ASK = CUSTOM_MENUS + 13        # a cross-game link's "Open <game>?" (ROADMAP 3.67)
REWIND_WARNING = 'Your game goes back to this choice. Progress since then will be lost.'
LOAD_WARNING = 'Your game goes back to where you saved it. Progress since then will be lost.'
HISTORY_ANSWER = 'You chose: "{}"'           # G1: an answer picked, on the History page


def history_text(history, rewindable=()):
    """G1: the History page's text: each line with its speaker's name before it (a narrator's alone), each answer
    picked as HISTORY_ANSWER; oldest first, a blank line between. An answer whose choice is in `rewindable` (points of
    Undo's saves) is a link, rewind:<its index>, that goes back to it (Rewind from History; owner, 2026-11-29)."""
    entries = []
    points = {tuple(point) for point in rewindable}
    for index, entry in enumerate(history or ()):
        kind, speaker, text = entry[:3]
        if kind == 'answer':
            answer = HISTORY_ANSWER.format(text)
            if len(entry) > 3 and tuple(entry[3]) in points:
                answer = '[{}](rewind:{})'.format(answer.replace('[', '(').replace(']', ')'), index)
            entries.append(answer)
        else:
            entries.append(f'{speaker}: {text}' if speaker else text)
    return '\n\n'.join(entries)


def _decoded_size(data: bytes) -> tuple[int, int]:
    if data.startswith((b'\x89PNG', b'\xff\xd8')):
        return pygame.image.load(BytesIO(data)).get_size()
    frame = ImagePack.parse(data).images[0]
    return frame.width, frame.height


SIZE = (480, 720)
# Pixels per logical unit for screens drawn at HD density (see DialogueRenderer.scale).
STORY_SCALE = 2
# HD's own main game view is a fixed 768x1024 (3:4) in every orientation --
# confirmed from SHSViewController::setupLocalInterfaceOrientation:, which
# only ever rotates that rectangle, never resizes it (see docs/UI_FIDELITY.md
# and legacy/findings.md's DTView/Faceplace layout section). The UI chrome
# below stays at SIZE's 2:3 (Android-authored, unchanged); only the initial
# window is wider so there's real room for the background layer to use it.
DEFAULT_WINDOW_SIZE = (round(SIZE[1] * 3 / 4), SIZE[1])
FRAME_UNITS = (384, 512)
BAR_UNITS = 72                  # the column's bottom bar and gear band, in its 480 units (the edge layer's height)
HD_BG_SHIFT = (48, -20.5)
UI_BOTTOM_INSET = 5.5
INK = (245, 241, 233)
MUTED = (183, 187, 198)
ACCENT = (247, 190, 94)
PANEL = (23, 29, 45)
# shshd-runtime: a tap on a dialogue line or page in its first CONTINUE_GUARD_MS is ignored, so a double click or tap
# that advanced the last line does not also finish (or skip) the next one (owner, 2026-10-25; this player's own).
CONTINUE_GUARD_MS = 250
# What waits on a clock of the player's own: a frame counts for STALL_MS at most there, as in the newer mini-games
# (runtime.ARENA_FRAME_CAP_MS). The app standing still, as while its window is dragged on Windows, spent the time unseen
# (owner, 2026-12-28).
STALL_CLOCKS, STALL_MS = frozenset(('choice', 'word_game', 'word_grid', 'football')), 250


OPAQUE_ENOUGH = 250
# shshd-runtime: the pictures `_image` cut from a 4:3 scene about its 3:4 slice (Claire Hart decision M), a quarter wider so
# they pan with the speaker as CoD's own scenes do (`_slice_placement`).
SLICED_BACKDROPS = weakref.WeakSet()
# ...and the whole 4:3 scene each was cut from, drawn in its place in Claire Hart's 4:3 frame (Desktop.wide_frame).
WHOLE_BACKDROPS = weakref.WeakKeyDictionary()
# "DSi Pixels" (the DSiWare add-on's backgrounds): nearest neighbour, the DS's own pixels (the default), or smooth scaling.
DSI_PIXELS = ('sharp', 'smooth')


def _covers(surface, size):
    """Whether blitting `surface` at an area of `size` replaces every pixel there: that size, with no per-pixel alpha,
    surface alpha or colour key (an opaque picture is drawn as a copy, so what was under it can go undrawn)."""
    if tuple(surface.get_size()) != tuple(size) or surface.get_masks()[3]:
        return False
    alpha = surface.get_alpha() if hasattr(surface, 'get_alpha') else None
    key = surface.get_colorkey() if hasattr(surface, 'get_colorkey') else None
    return alpha in (None, 255) and key is None


def opaque_enough(surface, least=OPAQUE_ENOUGH):
    """Whether every pixel of `surface` is at least `least` opaque (255: wholly). A mask's count, in C: reading the
    alpha bytes back into Python took about 40 ms for a 1080 x 2400 picture on a PC (several times that on a phone),
    on every new location and every frame of a location pan."""
    if not surface.get_masks()[3]:
        return True
    min_alpha = getattr(surface, 'min_alpha', None)
    if min_alpha is not None:                   # (the iOS backend's: from what the surface is made of)
        return min_alpha(least) >= least
    mask = getattr(pygame, 'mask', None)
    if mask is None:
        return min(pygame.image.tobytes(surface, 'RGBA')[3::4]) >= least
    width, height = surface.get_size()
    return mask.from_surface(surface, least - 1).count() == width * height


def frame_wide(size):
    """Whether a story layer of `size` pixels is frame-wide: the 320 x 480-unit column with HD's 32-unit margins either
    side (384 x 480). Within a pixel of that shape: at a density like 2.4 pixels a unit (a frame narrower than HD's) the
    margins round to whole pixels (77 for 76.8), and such a layer squeezed into the column warped every portrait."""
    width, height = size
    return abs(width * 480 - height * FRAME_UNITS[0]) <= 480


def set_story_scale(renderer, scale):
    """A story renderer (DialogueRenderer, ChoiceRenderer, InputRenderer, MessageRenderer) drawing at `scale` pixels
    per layout unit from now on: its canvases made again at that density and everything it cached at the old one
    dropped. Nothing changes when it already draws at that scale (3:4 always: STORY_SCALE)."""
    if renderer is None or getattr(renderer, 'scale', scale) == scale:
        return
    renderer.scale = scale
    size = (round(320 * scale), round(480 * scale))
    if hasattr(renderer, 'wide'):
        renderer.margin = round(32 * scale)
        renderer.wide = pygame.Surface((size[0] + 2 * renderer.margin, size[1]), pygame.SRCALPHA).convert_alpha()
        renderer.canvas = renderer.wide.subsurface((renderer.margin, 0, *size))
    else:
        renderer.canvas = pygame.Surface(size, pygame.SRCALPHA).convert_alpha()
    if hasattr(renderer, 'name_layer'):
        renderer.name_layer = pygame.Surface(size, pygame.SRCALPHA).convert_alpha()
    if getattr(renderer, 'cached_key', None) is not None:
        renderer.rescaled_key = renderer.cached_key     # (ChoiceRenderer.page: the same choice keeps its fade's age)
    for name in ('cached_key', 'cached_page', 'hint_key'):
        if hasattr(renderer, name):
            setattr(renderer, name, None)
    for kind in type(renderer).__mro__:
        for value in vars(kind).values():
            if hasattr(value, 'cache_clear'):
                value.cache_clear()


def window_margins(size, frame):
    """The parts of a window of `size` outside the rect `frame`."""
    width, height = size
    areas = (pygame.Rect(0, 0, width, frame.top), pygame.Rect(0, frame.bottom, width, height - frame.bottom),
             pygame.Rect(0, frame.top, frame.left, frame.height),
             pygame.Rect(frame.right, frame.top, width - frame.right, frame.height))
    return [area for area in areas if area.width > 0 and area.height > 0]


# shshd-runtime: a skip prompt's outcomes are worked out on this worker, from a copy of the session, with the loading band on
# show if they take longer than PROMPT_QUICK_S (owner, 2026-11-07: M.A.S.H. 3 and 4's took 2 s on the g54).
_PROMPT_WORKER = None
PROMPT_SEARCHING = object()


def _prompt_worker():
    global _PROMPT_WORKER
    if _PROMPT_WORKER is None:
        from concurrent.futures import ThreadPoolExecutor
        _PROMPT_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='skip-prompt')
    return _PROMPT_WORKER


class _PromptEngine:
    """The engine as a host prompt's stand-in session shows it: the same state, but no word quiz, so a prompt over
    one is drawn as an ordinary choice."""
    word_game = None

    def __init__(self, engine):
        self._engine = engine

    def __getattr__(self, name):
        return getattr(self._engine, name)


# Disable Choice Timer's extra row: picking it lets the choice's time run out (Session.expire_choice).
LET_TIME_RUN_OUT_LABEL = 'Let the Timer Run Out'


class _UntimedChoice:
    """A timed choice as Disable Choice Timer shows it (this player's option): no clock, and one more row, last, that
    lets the time run out for the scenes that need no answer. Everything else is the real session's."""
    remaining_ms = None

    def __init__(self, session):
        self.real_session = session
        details = session.pending.details
        shown = dict(details, timeout_ms=0, options=list(details['options']) + [LET_TIME_RUN_OUT_LABEL],
                     values=list(details['values']) + [details.get('timeout_result', -1)],
                     enabled=list(details['enabled']) + [True])
        self.pending = SimpleNamespace(name='choice', details=shown, request=session.pending.request)

    def __getattr__(self, name):
        return getattr(self.real_session, name)


# New Rules' minigame arena (desktop_nr_arena.py): its frames, its menu and its info box draw over it.
ARENA_ACTIONS = ('arena_entrance', 'arena_frame', 'arena_menu', 'arena_info', 'arena_exit')
# Keys as New Rules' Nokia key codes (nr_arena.KEY_BITS): OK / fire, the joystick, the right soft key.
LEASH_KEYS = {pygame.K_LEFT: LEFT, pygame.K_RIGHT: RIGHT, pygame.K_UP: UP, pygame.K_DOWN: DOWN,
              pygame.K_a: LEFT, pygame.K_d: RIGHT, pygame.K_w: UP, pygame.K_s: DOWN}
MEMORY_DIGITS = {**{getattr(pygame, f'K_{n}'): n - 1 for n in range(1, 10)},
                 **{getattr(pygame, f'K_KP{n}'): n - 1 for n in range(1, 10)}}
MEMORY_MOVES = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1),
                pygame.K_a: (-1, 0), pygame.K_d: (1, 0), pygame.K_w: (0, -1), pygame.K_s: (0, 1)}
ARENA_KEYS = {pygame.K_RETURN: -5, pygame.K_KP_ENTER: -5, pygame.K_SPACE: -5, pygame.K_UP: -1, pygame.K_DOWN: -2,
              pygame.K_LEFT: -3, pygame.K_RIGHT: -4, pygame.K_BACKSPACE: -7}
ARENA_NUMBER_KEYS = {**{getattr(pygame, f'K_{n}'): 48 + n for n in range(10)},
                     **{getattr(pygame, f'K_KP{n}'): 48 + n for n in range(10)}}


# New Rules' text is all lowercase (its fonts had only capitals); a game's name in its menus, word by word, where
# capitalising the word isn't enough (owner, 2026-10-31: "welcome to the dj fever game").
ARENA_GAME_WORDS = {'dj': 'DJ'}


def arena_menu_prompt(details):
    """(title, text, options) for New Rules' menu shown as SHS's choice: its last sentence, a question ("view
    tutorial?"), is the title and the rest ("welcome to the `rhyming` game.") the text, without New Rules' font
    switches and in sentence case, as SHS's own menus are written. The words it highlights (between backticks) are
    the game's name, written as a name (ARENA_GAME_WORDS: "DJ Fever")."""
    def name(match):
        return ' '.join(ARENA_GAME_WORDS.get(word, word.capitalize()) for word in match.group(1).split())

    def sentences(string):
        string = re.sub(r'`([^`]*)`', name, string)
        string = re.sub(r'\s+', ' ', string.replace('`', '').replace('~', '')).strip()
        return re.sub(r'(^|[.!?] )([a-z])', lambda m: m.group(1) + m.group(2).upper(), string)
    body = sentences(details.get('title') or '')
    parts = re.split(r'(?<=[.!])\s+(?=[^.!?]*\?$)', body, maxsplit=1)
    title, text = (parts[1], parts[0]) if len(parts) == 2 else (body, '')
    return title, text, [sentences(option) for option in details.get('options', [])]


CLAIRE_ROUNDS_OF = {'chc': 'chcrounds', 'ch2': 'ch2rounds'}     # a Claire Hart story add-on -> its rounds add-on


def claire_rounds_to_warm(requires, style='own'):
    """The rounds add-ons whose spec (26000) a Claire Hart case needing the story add-ons `requires` reads at its rounds,
    in order: its own game's, and under a Round Style that isn't Each Game's Own also the other game's (its rules and round
    screen read that spec too). Empty for any other episode."""
    own = [CLAIRE_ROUNDS_OF[addon] for addon in ('chc', 'ch2') if addon in requires]
    if not own or style == 'own':
        return own
    return own + [rounds for rounds in CLAIRE_ROUNDS_OF.values() if rounds not in own]


# After New Rules' exit the arena's last picture (the bare frame) fades out over the story's next screen, rather than
# cutting to it (owner, 2026-10-30; this player's own, as New Rules shows the next screen at once).
ARENA_HANDOVER_MS = 400
MINIGAME_EXITS = {'football': 26, 'word_grid': 7}       # each game's phase while `finishGame` runs
MINIGAME_FADE_MS, MINIGAME_EXIT_MS = 800, 960
# Football's nine plays (football.py SLOTS: three rows of three, top left first) by controller position (owner,
# 2026-10-29): the face buttons are the edges' middles, the triggers the top corners, the bumpers the bottom corners
# and the right stick's click the centre. The number pad matches the field (7 8 9 above 1 2 3); the number row keeps
# reading order (1 is the top left).
FOOTBALL_BUTTONS = {'lt': 0, 'north': 1, 'rt': 2, 'west': 3, 'r3': 4, 'east': 5, 'lb': 6, 'south': 7, 'rb': 8}
# Hold mode's drag (Options' Word Grid Controls): a push steps one cell at once, then one every GRID_HOLD_STEP_MS while
# it is held (this player's pace; a finger moves as fast as it likes).
GRID_HOLD_FIRST_MS, GRID_HOLD_STEP_MS = 0, 220
FOOTBALL_KEYPAD = {pygame.K_KP7: 0, pygame.K_KP8: 1, pygame.K_KP9: 2, pygame.K_KP4: 3, pygame.K_KP5: 4,
                   pygame.K_KP6: 5, pygame.K_KP1: 6, pygame.K_KP2: 7, pygame.K_KP3: 8}


class _DateFirstCard:
    """shshd-runtime: a session as a date-first card's renderer sees it (Desktop._date_first): the pending card's title and subtitle
    swapped, everything else the session's own."""

    def __init__(self, session):
        self._session = session
        details = session.pending.details
        self.pending = _Swapped(session.pending, dict(details, title=details['subtitle'], subtitle=details['title']))

    def __getattr__(self, name):
        return getattr(self._session, name)


class _Swapped:
    def __init__(self, pending, details):
        self._pending, self.details = pending, details

    def __getattr__(self, name):
        return getattr(self._pending, name)


class Desktop:
    story_layer = None
    story_over_scene = False        # the story layer is HD's frame over the scene (the look picker)
    story_band = None               # a 3:4 game's own background, lengthened into the band above it (band_picture)
    story_lift = 0                  # units the story layer is drawn above its place (a picker centred in a tall frame)
    story_fills_frame = False       # the story layer is the whole frame, of its shape (a title card)
    story_centred = False           # the story layer is a picture at the frame's width, centred (a storyboard)
    # An HD choice being closed after a pick: {'action', 'index', 'ms'}. The row shows its pressed colour, the panel
    # fades out (hd_choice.SELECT_MS, TRANSITION_MS), then the choice is answered.
    choice_closing = None
    # An HD choice kept faded out after its pick opened a prompt (a script link, _answer): {'action', 'index'}. The scene
    # under the prompt is the one without the panel; once the prompt has closed, the choice fades in again with its
    # whole entrance, unless the pick went on.
    choice_held = None
    # The app's own way to open a link (Application.open_url: a mobile host's), or None for webbrowser.
    url_opener = None
    # The host's window is its screen (a mobile host's): the side panels never widen it; landscape gives them room.
    fixed_window = False
    # General's Aspect Ratio (frame_shape.CHOICES), as the app gives it: the frame's shape (frame_units).
    aspect_ratio = '3:4'
    # The option the arrow keys have selected. Enter or Space picks it. Mouse clears it.
    choice_focus = None
    # The same for the Android pause menu's rows (HD's pause menu keeps its own, `pause_hd.state.focus`).
    menu_focus = None
    # A narrator-style choice of this player's own over the pending screen (`_open_prompt`): "Ask to skip mini-games"
    # before a football game or word grid (Win, Lose or Play). (The High School Story ad's own "skip these?" question went
    # once Skip Promos' Surveys & Link Questions took Ad Intros over: owner, 2026-12-09.)
    # {'action', 'session', 'options', 'resolve'} while it is up (`session` stands in for the real one when drawing it).
    # `minigame_played` is the game the player chose to play.
    _skip_minigames = False
    _skip_promos = ()
    _story_corrections = True       # Story Corrections (ROADMAP 3.61): the writers' slips fixed where shown
    _restore_sd_scenes = True       # Restore SD Scenes (SHS HD episodes; story_corrections.SD_SCENES)
    # Autoplay Dialogue (this player's option): dialogue, title cards and message panels take no taps; once their text
    # is out they wait AUTOPLAY_WAIT_MS (a title card AUTOPLAY_TITLE_WAIT_MS) and advance by themselves (owner's
    # choice, 2026-10-21: longer than the Continue pill's 250 ms expansion, to be safe).
    autoplay = False
    _skip_ahead_mode = 'off'     # Extras' Allow Skip Ahead: the pause menu's row and the N key (skip_ahead.py), menu.SKIP_AHEAD_MODES

    @property
    def skip_ahead(self):
        return self._skip_ahead_mode

    @skip_ahead.setter
    def skip_ahead(self, value):
        # F4 (owner, 2026-11-29): 'off', 'all' or 'read' (Read Lines Only); the old switch's True / False carry over
        from .menu import skip_ahead_mode
        self._skip_ahead_mode = skip_ahead_mode(value) or 'off'

    @property
    def skip_ahead_on(self):
        return self._skip_ahead_mode != 'off'

    @property
    def story_corrections(self):
        """Story Corrections (ROADMAP 3.61; story_corrections.py): the original episodes' slips fixed where shown; a
        change reaches the story from its next line."""
        return self._story_corrections

    @story_corrections.setter
    def story_corrections(self, value):
        self._story_corrections = bool(value)
        if self._session is not None:
            self._session.story_corrections = self._story_corrections
        library = getattr(getattr(self._session, 'resources', None), 'library', None)
        if library is not None and getattr(library, 'story_corrections', None) != self._story_corrections:
            library.story_corrections = self._story_corrections     # (its flipped portraits: content ._facing)
            self._drop_portraits()

    @property
    def restore_sd_scenes(self):
        """Restore SD Scenes (Reading; story_corrections.SD_SCENES): an HD episode's scenes drawn as its standard release
        drew them. The library reads it from the next picture drawn (content.EpisodeResources._sd_scene), and the cached
        pictures are dropped so the scene on screen takes it at once."""
        return self._restore_sd_scenes

    @restore_sd_scenes.setter
    def restore_sd_scenes(self, value):
        self._restore_sd_scenes = bool(value)
        library = getattr(getattr(self._session, 'resources', None), 'library', None)
        if library is not None:
            library.restore_sd_scenes = self._restore_sd_scenes
            self._drop_portraits()

    def restore_sd_scenes_switch(self):
        """Whether Restore SD Scenes concerns this story: an SHS episode, with the SD Portraits add-on at the revision
        that carries every scene (story_corrections.SD_SCENES_REVISION)."""
        from .story_corrections import sd_scenes_ready
        library = getattr(self.session.resources, 'library', None)
        return game_id(self.session.resources) == 'shs' and library is not None and sd_scenes_ready(library)

    @property
    def show_read_lines(self):
        """G2 (owner, 2026-11-29): Extras' Show Read Lines: a line read before this showing is drawn softer."""
        return getattr(self.dialogue_renderer, 'read_softly', False)

    @show_read_lines.setter
    def show_read_lines(self, value):
        self.dialogue_renderer.read_softly = bool(value)

    @property
    def show_picked_choices(self):
        """Extras' Show Picked Choices (owner, 2026-11-29): a tick on a story choice's answers picked before."""
        return getattr(self.choice_renderer, 'show_picked', False)

    @show_picked_choices.setter
    def show_picked_choices(self, value):
        self.choice_renderer.show_picked = bool(value)

    @property
    def show_unseen_counts(self):
        """Extras' Show Unseen Counts (ROADMAP 3.65 (2), owner 2026-12-09): under a picked answer's tick, how many lines
        past it, to the next decision, are still unread."""
        return getattr(self.choice_renderer, 'show_unseen', False)

    @show_unseen_counts.setter
    def show_unseen_counts(self, value):
        self.choice_renderer.show_unseen = bool(value)

    undo = False        # Extras' Allow Undo: a save at each stop, the pause menu's Undo row and the U key (undo.py)
    _undo_chain = None  # (record id, its UndoChain)
    _undo_seen = None   # the pending screen last looked at for a save
    _replay_keeper = property(lambda self: self.__dict__.setdefault('_keeper', ReplayKeeper()))
    _undo_was_on = None  # Allow Undo as the last frame saw it (None: not looked yet), to see it switched on
    _undo_arrived = None  # (the screen, the session's answer count) as the story reached it or Undo landed on it
    AUTOPLAY_WAIT_MS = 750
    AUTOPLAY_TITLE_WAIT_MS = 1500
    # General's Autoplay Speed (ROADMAP 3.60): the waits above scaled, by menu.AUTOPLAY_SPEEDS. A line still comes out at
    # its own pace first (Text Animation), so Fast cuts only the pause after it.
    AUTOPLAY_PACE = {'slow': 2.0, 'normal': 1.0, 'fast': 0.4}
    autoplay_speed = 'normal'
    autoplay_ms = 0
    _disable_choice_timer = False
    _untimed = None                 # (action, _UntimedChoice) for the pending timed choice
    hd_backdrop = True              # CoD: SHS HD's collage beside the frame (the player's "SHS HD Backdrop" switch)
    hires_portraits = True          # translated New Rules episodes: the "Hi-Res Portraits" switch (set_hires_portraits)
    ms3_characters = False          # translated X360 episodes: the "MS3 Characters" switch (set_ms3_characters)
    java_look = False               # translated BREW episodes: the "Java '08 Look" switch (set_java_look)
    brew_08_backgrounds = False     # '07-badged BREW episodes: the "'08 Backgrounds" switch (set_brew_08_backgrounds)
    hollywood_art = True            # the BREW Surviving Hollywood Preview with `shshw`: the "Hollywood Art" switch (set_hollywood_art)
    dsi_backgrounds = False         # with `shsdsi`: the "DSi Backgrounds" switch (set_dsi_backgrounds; off by default, owner)
    dsi_pixels = 'sharp'            # ...and "DSi Pixels" (set_dsi_pixels)
    # General's "Preferred Language" (set_preferred_language; owner, 2026-11-18), and what it gives each add-on's stories
    # (languages.language_settings; HD only): the DSi's in its translations, SHS '11's in their own Italian and Creator
    # episodes in their other languages
    preferred_language = 'en'
    dsi_language = 'off'
    shs11_language = 'off'
    story_language = 'off'
    smartphone_music = True        # translated SHS '11 episodes: the "Smartphone Music" switch (smartphone_switch)
    _word_grid_skin = False         # ...their minigames in the HD word game's look: the "Use Word Grid Skin" switch
    ch_portraits = True             # CoD with its portrait addon: the CH "HD Portraits in CoD" switch (set_ch_portraits)
    ch_backdrop = 'classic'         # ...and the Backdrop choice (menu.CH_BACKDROPS), in place of SHS HD's collage
    dim_backdrops = True            # Claire Hart's translations: the "Dim Backdrops" switch (backdrop_dim)
    ch_43 = True                    # ...and "4:3 Layout": their cases in their own 4:3 where there's room (wide_frame)
    _ch_dialogue = 'auto'           # Story UI: Auto, Off, Claire Hart Classic or Secret in the Shadows (content.skin_entry)
    _claire_powerups = 'once'       # Claire Hart's rounds' Power-Ups: Once Each Round, Unlimited or Off
    _claire_round_style = 'own'     # ...and their Round Style: each game's own, Classic's or the sequel's
    _arena_minigames = True         # translated episodes: the "Use Translated Mini-Games" switch (arena_minigames)
    _cast_couples = False           # High School Story's translations: the "Cast Couples" switch (cast_couples)
    _date_salvage = False           # ...and the "Date Salvage" switch (date_salvage)
    _unlimited_hints = False        # an add-on's recharging Hint never waits (Unlimited Hints; manifest hint_setting)
    x360_tutorial = None            # a tutorial taken in the X360 look: the game's music request it began under
    arena_skin = False              # ...drawn in the X360 prototype's look: the "Use X360 Arena Skin" switch (x360_arena_switch)
    host_prompt = None
    minigame_played = None
    panel_alpha = None          # the HD menu view's alpha for this frame (None: drawn whole)
    panel_overlay = None        # the HD timer layers for this frame (outside the view's fades)
    panel_overlay_area = None   # the part of it drawn on (the choice renderer's overlay_area), None: all of it
    edge_layer = None
    _edge_scaled = (None, None, None)   # (edge_layer, size, the layer at that size)
    minigame_shown = None               # (the minigame's state, when it first showed) for its fade in
    loading_handover = None             # {layer, since} the HD band, to close over what follows it
    _blank_canvas = b''
    fade = None
    # Warping through the story tree: `warp_unlocked` is the app's option (the iOS app keeps it locked until Football
    # Season has been completed once); touches on the tree are ignored until `warp_lockout` (a warp locks them for a second).
    warp_unlocked = True
    controller_confirm = 'auto'     # a controller's confirm button (Options' Controller page; the app's MenuState)
    grid_controls = 'hold'          # the word grid with a controller: 'hold' or 'tap' (Options' Controller page)

    @property
    def text_animation(self):
        """General's Text Animation (dialogue_animation.TEXT_ANIMATIONS), kept on the library: the session reads it there
        as each page starts (Session._text_reveal), across loads and restarts."""
        return getattr(getattr(self.session.resources, 'library', None), 'text_animation', 'letters')

    @text_animation.setter
    def text_animation(self, value):
        from .dialogue_animation import TEXT_ANIMATIONS
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.text_animation = value if value in TEXT_ANIMATIONS else 'letters'
    warp_lockout = 0
    panels_open = False
    panels_progress = 0.0
    # shshd-runtime (owner, 2026-11-12): the Side Panels setting (player.json `side_panels`, on by default), and the
    # panels closed for this episode with Tab or the switch while there's room beside the game (panels_wanted).
    side_panels_enabled = True
    panels_dismissed = False
    # ...and without room beside the game, the panels over the whole screen, half each, behind the corner button (the
    # story waits while they're up): open or closed, and how far they've slid down.
    panels_overlay = False
    overlay_progress = 0.0
    OVERLAY_MS = 300
    # The corner button: resource 18's frame (the two faces), on a card this many of the alert's points square (at HD's
    # frame, and in one the column's width), its top right corner here: where the Faceplace alert's card sits (its left
    # 569, top 86: desktop_faceplace_alert), so a new post covers it. Small enough to clear the tallest boxes, which it
    # overlapped at 112 (owner, 2026-12-25): Football Star's quiz questions of four answers and the name entry.
    PANELS_BUTTON_ICON, PANELS_BUTTON_SIZES, PANELS_BUTTON_CORNER = 5, (92, 100), (758, 86)
    ALERT_TAP = (560, 76, 208, 140)         # the alert's card, in its points: a tap there opens the panels too
    # Where the corner button shows: the story's own screens, not a minigame's (whose score or clock sits there).
    PANELS_BUTTON_ACTIONS = ('dialogue', 'choice', 'message_panel', 'survey_confirmation', 'presentation', 'vm_pause',
                             'text_input', 'character_picker', 'cutscene')
    # Milliseconds spent computing Choice hints (choice_hints.preview_choices runs inside render()). That time shows
    # up in the next frame's elapsed; tick() leaves it off the story clock so a slow preview never shortens a timed
    # choice's countdown.
    hint_discount_ms = 0
    _panels_wide = False

    # The library's name-replacement table (MenuState.names, player.json): every session this window plays shares it
    # (Session.share_names), so a name typed in one episode is the one every later episode shows. None plays alone.
    names = None
    store = None                    # the game store, as the names (Session.share_store; HSS_HU_PLAN.md H2)
    notice_stack = None             # the native notice/confirm windows, when an HD bundle provides them (see __init__)
    notice_shown = None             # the notice window last drawn, and ms since it opened (its zoom, `pause_scale`)
    notice_ms = PAUSE_OPEN_MS
    pause_closing = False

    @property
    def session(self):
        return self._session

    @session.setter
    def session(self, session):
        if self.names is not None:
            session.share_names(self.names)
        if self.store is not None:
            session.share_store(self.store)
        session.choice_click = False        # the tap plays it (`_menu_sound`), not the later answer
        session.choice_timer = not self._disable_choice_timer
        session.nr_arena = self._arena_minigames
        session.cast_couples = self._cast_couples
        session.date_salvage = self._date_salvage
        session.grids_as_memory = self._grids_as_memory
        session.shs11_hd_sounds = self._skin_has_its_sounds()
        session.shs11_seen_this_run = self._shs11_seen_this_run
        session.skip_arena = self._skip_minigames
        session.skip_promos = self._skip_promos
        session.story_corrections = self._story_corrections
        library = getattr(getattr(session, 'resources', None), 'library', None)
        if library is not None:
            library.restore_sd_scenes = self._restore_sd_scenes
            library.story_corrections = self._story_corrections
        session.cutscenes = True            # (this player draws them: desktop_cutscene)
        if self.read_lines is not None:
            session.read_lines = self.read_lines    # (F4: the record goes with a load, Undo or a warp)
        self._session = session
        if self.read_lines is not None:
            self._note_shown(session)

    read_lines = None   # F4: the episode's read lines (MenuState.read_lines' set), handed to each session it plays

    def use_read_lines(self, lines):
        """F4 (owner, 2026-11-29): keep the lines this episode shows in `lines` (the app's record of them)."""
        self.read_lines = lines
        self._session.read_lines = lines
        self._note_shown(self._session)

    @staticmethod
    def _note_shown(session):
        """The line on screen as the record arrives (an episode's first line is shown as its session starts, before
        the app hands the record over; a load's, Undo's or a warp's line is restored, not shown anew): noted, and marked
        read where it was (G2)."""
        note = getattr(session, '_note_line', None)
        if note is not None:
            note(session.pending)

    @property
    def skip_promos(self):
        """Skip Promos (promo_lines.py, C3): the promo kinds skipped as the story plays (Session.skip_promos), and its Ad
        Intros, the High School Story ad episodes started at their title card (ad_intro.py, as an episode opens)."""
        return list(self._skip_promos)

    @skip_promos.setter
    def skip_promos(self, kinds):
        from .promo_lines import chosen
        self._skip_promos = chosen(kinds)
        if getattr(self, '_session', None) is not None:
            self._session.skip_promos = self._skip_promos

    @property
    def skip_ad_intros(self):
        """The switch Skip Promos replaced (the ad's own prompt turns it on): since Ad Intros merged into it (owner,
        2026-12-09), Skip Promos' Surveys & Link Questions."""
        return 'surveys' in self._skip_promos

    @skip_ad_intros.setter
    def skip_ad_intros(self, value):
        kinds = set(self._skip_promos)
        self.skip_promos = kinds | {'surveys'} if value else kinds - {'surveys'}

    @property
    def word_grid_skin(self):
        """The "Use Word Grid Skin" switch: SHS '11's games in the HD word game's look, and with its sounds (Session.shs11_hd_sounds)."""
        return self._word_grid_skin

    @word_grid_skin.setter
    def word_grid_skin(self, value):
        self._word_grid_skin = bool(value)
        if getattr(self, '_session', None) is not None:
            self._session.shs11_hd_sounds = self._skin_has_its_sounds()

    def _skin_has_its_sounds(self):
        """Only where the skin really draws: without the HD bundle's art, '11's own look keeps '11's own sounds."""
        hd = getattr(self, 'shs11_hd', None)
        if hd is not None and not hd.has_addon() and hd.art_available():
            return True                 # without '11's addon its games are the word game's (Memory with HD's art alone)
        return self._word_grid_skin and hd is not None and hd.available()

    _shs11_seen_this_run = None

    @property
    def shs11_seen_this_run(self):
        """The SHS '11 tutorials finished since the app started, a set the Application keeps from episode to episode."""
        return self._shs11_seen_this_run

    @shs11_seen_this_run.setter
    def shs11_seen_this_run(self, seen):
        self._shs11_seen_this_run = seen
        if getattr(self, '_session', None) is not None:
            self._session.shs11_seen_this_run = seen

    _grids_as_memory = False

    @property
    def grids_as_memory(self):
        """shshd-runtime's "Use '11's Memory for Word Grid" (owner, 2026-11-04): letter grids play as SHS '11's Memory.
        Asked as each grid opens (shs11_games.grid_memory), so one already open stays as it is."""
        return self._grids_as_memory

    @grids_as_memory.setter
    def grids_as_memory(self, value):
        self._grids_as_memory = bool(value) and self.memory_grid_switch()
        if getattr(self, '_session', None) is not None:
            self._session.grids_as_memory = self._grids_as_memory

    def memory_grid_switch(self):
        """Whether the switch is offered: in SHS, with what can draw the game: the HD word game's art (the Word Grid skin, which it
        always has), or failing that SHS '11's addon (its own look)."""
        if game_id(self.session.resources) != 'shs':
            return False
        if self.shs11_hd is not None and self.shs11_hd.art_available():
            return True
        try:
            return memory_spec(self.session.resources) is not None
        except (ContentError, OSError, ValueError):
            return False

    @property
    def asks_to_skip(self):
        """Skip Mini-Games, but for an Endless run or a replay (arcade.py, replays.py), which is the mini-game."""
        return self._skip_minigames and getattr(self.session, 'arcade', None) is None

    @property
    def skip_minigames(self):
        """Ask to Skip Mini-Games: football, the word grid and the word quiz first ask Win, Lose or Play, and so do
        New Rules' arena games (Session.skip_arena: their stories wait at service 213)."""
        return self._skip_minigames

    @skip_minigames.setter
    def skip_minigames(self, value):
        self._skip_minigames = bool(value)
        if getattr(self, '_session', None) is not None:
            self._session.skip_arena = self._skip_minigames

    @property
    def arena_minigames(self):
        """shshd-runtime's "Use Translated Mini-Games" (owner, 2026-10-31, as Minigame Arena): translated episodes play
        their minigames for real, New Rules' in its arena; off, as the timed choices they carry for players without it.
        A story asks as each game starts (service 70's arena query), so a game already playing keeps its form."""
        return self._arena_minigames

    @arena_minigames.setter
    def arena_minigames(self, value):
        self._arena_minigames = bool(value)
        if getattr(self, '_session', None) is not None:
            self._session.nr_arena = self._arena_minigames

    @property
    def cast_couples(self):
        """High School Story's "Cast Couples" (owner, 2026-12-01; HSS_HU_PLAN.md D17): its cast couples (Nishan and
        Sakura...) date where the player dates neither; off, the stories' general lines. A story asks at each quest
        (hss_services.CAST_COUPLES_QUERY)."""
        return self._cast_couples

    @cast_couples.setter
    def cast_couples(self, value):
        self._cast_couples = bool(value)
        if getattr(self, '_session', None) is not None:
            self._session.cast_couples = self._cast_couples

    @property
    def date_salvage(self):
        """High School Story's "Date Salvage" (owner, 2026-12-04; HSS_SIDE_CONTENT_PLAN.md 5a): a failed date night
        offers HSS's salvage scene; off (the default), a failed date stays failed. A date night asks as it fails
        (hss_services.DATE_SALVAGE_QUERY)."""
        return self._date_salvage

    @date_salvage.setter
    def date_salvage(self, value):
        self._date_salvage = bool(value)
        if getattr(self, '_session', None) is not None:
            self._session.date_salvage = self._date_salvage

    @property
    def disable_choice_timer(self):
        """Disable Choice Timer (this player's option): timed choices hold their clock and gain a row that lets it
        run out. The quiz (service 71) keeps its clock; that is Ask to Skip Mini-Games'."""
        return self._disable_choice_timer

    @disable_choice_timer.setter
    def disable_choice_timer(self, value):
        self._disable_choice_timer = bool(value)
        if getattr(self, '_session', None) is not None:
            self._session.choice_timer = not self._disable_choice_timer

    def _choice_source(self):
        """What the choice renderer draws: the session, or its untimed stand-in under Disable Choice Timer."""
        action = self.session.pending
        if (not self._disable_choice_timer or action is None or action.name != 'choice'
                or self.session.remaining_ms is None):
            return self.session
        if self._untimed is None or self._untimed[0] is not action:
            self._untimed = (action, _UntimedChoice(self.session))
        return self._untimed[1]

    def _timeout_row(self, action, index):
        """Whether `index` is the untimed stand-in's last row, Let the Timer Run Out."""
        source = self._choice_source()
        return (source is not self.session and action is source.real_session.pending
                and index == len(action.details['options']))

    def __init__(self, session: Session, *, audio: bool = True, window=None, on_main_menu=None, capture=False,
                 episode_title=None, on_menu_page=None, names=None, vibration_enabled=False,
                 device_vibration_enabled=False, store=None):
        self.names, self.store = names, store
        pygame.display.init()
        pygame.font.init()
        # A capture draws one clean frame into `window` (a plain surface): no display, caption, or edge bar.
        self.capture = capture
        if window is None:
            set_window_icon(session.resources.library)
        self.window = window if window is not None else pygame.display.set_mode(DEFAULT_WINDOW_SIZE, pygame.RESIZABLE)
        self.on_main_menu = on_main_menu
        self.on_menu_page = on_menu_page
        self.pause_renderer = None
        self.pause_elapsed_ms = PAUSE_OPEN_MS
        self.gear_pointer_down = False
        self.ui_sounds = UiSounds()
        self.episode_title = episode_title if episode_title is not None else session.resources.record['titles'][0]
        if not capture:
            pygame.display.set_caption(GAMES[game_id(session.resources)].TITLE + ' — ' + self.episode_title)
        # SRCALPHA (was opaque .convert(32)): backgrounds for dialogue and
        # the generic/text-input path are now composited separately by
        # _present(), directly at window resolution instead of this fixed
        # SIZE canvas, so this canvas is left transparent where a
        # background belongs -- see _present() and self.pending_background.
        self.canvas = pygame.Surface(SIZE, pygame.SRCALPHA).convert_alpha()
        self.font = pygame.font.Font(None, 27)
        self.heading = pygame.font.Font(None, 34)
        self.small = pygame.font.Font(None, 22)
        # The session's own settings (MenuState.session set them) are this player's until the app hands its own over:
        # the session setter below copies these back, and __init__ plays to the first screen before the app's handover,
        # so the class defaults (no Skip Promos...) reached that first screen (smoke test 2026-12-02: Chapter One's
        # opening store plug still showed with Store Plugs on).
        from .promo_lines import chosen
        self._skip_promos = chosen(getattr(session, 'skip_promos', ()) or ())
        self._skip_minigames = bool(getattr(session, 'skip_arena', self._skip_minigames))
        self._arena_minigames = bool(getattr(session, 'nr_arena', self._arena_minigames))
        self._grids_as_memory = bool(getattr(session, 'grids_as_memory', self._grids_as_memory))
        # Story Corrections and Restore SD Scenes as the library has them (the app set them at its open, from the
        # player's settings): the session setter hands them back to the library, and a script read before the app sets
        # this window's switches (The New Girl's second, read while the first starts) must not see this class's defaults.
        library = getattr(session.resources, 'library', None)
        self._restore_sd_scenes = bool(getattr(library, 'restore_sd_scenes', self._restore_sd_scenes))
        self._story_corrections = bool(getattr(library, 'story_corrections', self._story_corrections))
        self.session = session
        # Story UI's other game's look (game_look.py; owner, 2026-12-09): the screens' renderers read their interface
        # (layout bank, packs, faces) from the other game's library, the minigames and content stay this game's. It
        # takes effect as a story opens (`ui` is the resources themselves without it).
        from .game_look import look_resources
        ui = self.look = look_resources(session.resources)
        self.story_text = BitmapTextRenderer(ui.library)
        self.dialogue_renderer = DialogueRenderer(ui, self.story_text, self._image, scale=STORY_SCALE)
        self.choice_renderer = ChoiceRenderer(ui, self.story_text, self.dialogue_renderer,
                                             scale=STORY_SCALE)
        self.grid_renderer = self.football_renderer = None
        if game_id(session.resources) == 'shs':
            from .shs.desktop_grid import GridRenderer
            from .shs.desktop_football import FootballRenderer
            self.grid_renderer = GridRenderer(session.resources, self.story_text, self.dialogue_renderer)
            self.football_renderer = FootballRenderer(session.resources, self.story_text, self.dialogue_renderer)
        self.football_hd = HdFootballRenderer(session.resources) if HdFootballRenderer else None
        self.word_hd = HdWordRenderer(session.resources, self.dialogue_renderer) if HdWordRenderer else None
        self.shs11_hd = Shs11HdRenderer(session.resources, self.dialogue_renderer) if Shs11HdRenderer else None
        self.nr_arena_renderer = NRArenaRenderer(session.resources)
        self.x360_arena_renderer = X360ArenaRenderer(session.resources)
        self.x360_slot_renderer = X360SlotRenderer(session.resources)
        self.shs11_memory_renderer = Shs11MemoryRenderer(session.resources)
        self.shs11_reflex_renderer = Shs11ReflexRenderer(session.resources)
        # (One cache for both: Reflex draws Memory's grid, clock and score, and what _prime_games loads serves either.)
        self.shs11_reflex_renderer._images = self.shs11_memory_renderer._images
        self.shs11_reflex_renderer._glyphs = self.shs11_memory_renderer._glyphs
        self.brew_catch_renderer = BrewCatchRenderer(session.resources)
        self.classic_round_renderer = ClaireRoundRenderer(session.resources)
        self.shadows_round_renderer = ShadowsRoundRenderer(session.resources)    # (the sequel's rules: Round Style)
        self.classic_round_renderer.backdrop = self.shadows_round_renderer.backdrop = self.round_backdrop
        self._warm_claire_rounds(session)
        self.x360_leash_renderer = X360LeashRenderer(session.resources)
        self.x360_puzzle_renderer = X360PuzzleRenderer(session.resources)
        self.hss_bubbles_renderer = HssBubblesRenderer(session.resources)
        self.cutscene_renderer = CutsceneRenderer(session.resources)
        self.x360_diss_renderer = X360DissRenderer(session.resources)
        self.x360_battle_renderer = X360BattleRenderer(session.resources)
        self.puzzle_key = None          # the jewel puzzle: (key, direction, ms to its next repeat) of a held direction key
        self.puzzle_pad = False         # OK came from a controller's confirm, and is held
        self.leash_anchor = None        # where a drag last turned, in frame units, while one is shaking the leash
        self._x360_arena = None             # whether the X360 addon's arena skin is there (x360_arena_switch)
        from .desktop_pause_skin import SkinnedPauseMenu
        self.pause_hd = SkinnedPauseMenu(ui)     # (an SHS add-on's Story UI skin where an episode wears one; SHS HD's own in its look)
        # Released drags gliding on: the tree slows as HD's does (UIScrollView's fast rate), the wall at the normal one.
        self.tree_fling, self.wall_fling = momentum.Fling(momentum.RATE_FAST), momentum.Fling()
        self.choice_fling = momentum.Fling()        # a long choice's rows gliding on after a flick (touch hosts)
        if self.dialogue_renderer.game_id() == 'cod':
            # Cause of Death's own Pause / Options / Help & About (its menu engine windows in its own art).
            from .desktop_cod_pause import CodPauseMenu
            self.pause_hd = CodPauseMenu(ui, self.dialogue_renderer, self.story_text)
        self.badge_hd = HdSceneBadge(self.dialogue_renderer, self._image)
        self.pause_buttons = []
        self.music_volume = self.sound_volume = 1.0
        self.on_settings = None       # called after the pause menu changes music / sound
        self.picker_renderer = CharacterPickerRenderer(ui, self.story_text, self.dialogue_renderer)
        self.picker_hd = HdCharacterPickerRenderer(ui, self.story_text, self.dialogue_renderer)
        self.picker_cod = CodCharacterPickerRenderer(ui, self.story_text, self.dialogue_renderer)
        self.loading_renderer = LoadingRenderer(ui, self.story_text, self.dialogue_renderer)
        self.loading_hd = HdLoadingRenderer(ui, self.dialogue_renderer)
        self.message_renderer = MessageRenderer(ui, self.story_text, self.dialogue_renderer,
                                                scale=STORY_SCALE)
        self.message_hd = HdMessageRenderer(ui, self.dialogue_renderer)
        self.message_cod = CodMessageRenderer(ui, self.dialogue_renderer)
        self.title_renderer = TitleRenderer(ui, self.story_text, self.dialogue_renderer)
        self.title_hd = HdTitleRenderer(ui, self.dialogue_renderer)
        self.title_cod = None
        self.dtview_renderer = DTViewRenderer(session.resources, self.story_text, self._image)
        self.faceplace_panel_renderer = FaceplacePanelRenderer(session.resources, self.story_text,
                                                                self._image, self.dialogue_renderer)
        self.input_renderer = InputRenderer(ui, self.story_text, self.dialogue_renderer,
                                            scale=STORY_SCALE)
        self.faceplace_alert = FaceplaceAlertRenderer(ui, self.story_text, self.dialogue_renderer)
        self.side_panels = SidePanels(session.resources, self.story_text, self.dialogue_renderer, self.faceplace_alert)
        # The menu engine's own native notice/confirm windows (resource 17), drawn modally over the running
        # episode instead of the game's usual toast: a faceplace wall link opens through the app's own
        # "Exit Game?" confirmation (menu 17) instead of straight to the browser -- this player's own addition
        # (see `_wall_pointer`'s own note) -- and the Decision Tree's own "Locked" notice (menu 28, string 271,
        # `touchesEnded:` while `warp_unlocked` is false) reuses the same stack rather than a one-off. Absent
        # without an HD bundle imported (no resource 17 to read); a wall link opens directly without confirming,
        # and the lock falls back to the toast, matching the base app either way.
        self.notice_data = self.notice_windows = self.notice_stack = None
        # shshd-runtime (V120_PLAN.md I3): the journal open as its game's notebook (desktop_case_notebook), over everything.
        self.notebook = None
        # The "Exit Game?" window and its Yes action: SHS HD's menu 17 / action 18, CoD's menu 16 / action 24. The
        # Connection Error window (SHS HD's 41, CoD's 38) answers a link only another app could open (_answer).
        self.exit_menu, self.exit_action, self.connection_menu = 17, 18, 41
        raw = self.pause_hd.raw(17)
        if raw is not None:
            try:
                self.notice_data = MenuEngineData(raw)
                # (in the episode's Story UI skin where it wears one: High School Story's; owner, 2026-12-08)
                from .desktop_skin_windows import SkinnedMenuWindows
                self.notice_windows = SkinnedMenuWindows(session.resources.library, self.notice_data,
                                                         self.dialogue_renderer)
                self.notice_windows.skin_from_art = True
                self.notice_stack = MenuStack(self.notice_data, self._wall_perform)
            except MenuEngineError as error:
                logging.warning('Native notice/confirm windows unavailable: %s', error)
        elif self.dialogue_renderer.game_id() == 'cod' and self.dialogue_renderer.cod_hd_common() is not None:
            # Cause of Death's own menu engine (logical resource 15) and its "Exit Game?" alert (desktop_cod_menu.py),
            # with the SHS HD art source like the rest of its HD presentation.
            from .desktop_cod_menu import CONNECTION_ERROR, EXIT_ACTION, EXIT_GAME, CodMenuWindows
            try:
                self.notice_data = MenuEngineData(ui.library.android_asset(15))
                self.notice_windows = CodMenuWindows(ui.library, self.notice_data, self.dialogue_renderer)
                self.notice_stack = MenuStack(self.notice_data, self._wall_perform)
                self.exit_menu, self.exit_action, self.connection_menu = EXIT_GAME, EXIT_ACTION, CONNECTION_ERROR
            except (MenuEngineError, ContentError) as error:
                logging.warning('Native notice/confirm windows unavailable: %s', error)
                self.notice_data = self.notice_windows = self.notice_stack = None
        self.wall_link = ''
        self.link_answer = None         # a choice answered once its link's "Exit Game?" prompt closes (_answer)
        self.link_resources = None      # (resources, whether their scripts hold links)
        self.notice_pressed = None
        self.input_action = None
        self.input_error = None
        self.input_typed = False        # (typed or erased in this prompt: a hinted field keeps its script text until then)
        self.osk = self.osk_action = None   # the on-screen keyboard and the prompt it is for (_keyboard)
        self.input_keyboard = False
        self.text_input_started = None  # Force the first sync to set SDL's state.
        self.picker_pointer_down = False
        self.press = ButtonPress()
        self.images = OrderedDict()
        self._background_layer_cache = None   # (key, scaled surface) from the last _draw_background_layer call
        self._frame_backdrop_cache = (None, {})     # (key, {resource: scaled surface or None}), see _frame_backdrop
        self.buttons = []
        self.scroll = self.max_scroll = 0
        self.screen_token = None
        self.message = ''
        self.message_until = 0
        self.error = None
        self.pending_background = None
        self.pending_background_origin = (160, 180)
        self.pending_background_alpha = 255
        self.last_background_id = -1         # the last real scene background seen (render()); episode_exit clears
                                              # panel.background_id to -1, so the end-of-episode screen falls back
                                              # to this instead of showing no background at all
        self.location_pan = LocationPan()
        # The location layer's last picture, placement and card flag, and its running implicit animation
        # (_location_change).
        self.location_shown = self.location_changing = None
        # The last dialogue frame's UI layers, and CoD's message panel fading them out over itself (_panel_handover).
        self.ui_layers, self.ui_handover = None, None
        self.fade = None                     # the player's own fade from black (a warp; scene_fade.py)
        self.music_token = None
        self.music_stream = MusicStream()
        self.ambience = Ambience()          # an add-on's loop under the music while its backdrop shows (ambience.py)
        self.music_stream.chain = self._music_loop
        self.music_was_enabled = True
        # The menu's song in the pause menu (see `_sync_pause_song`): its Sound, the ticks its fade-out began, and
        # whether the Music switch has asked for it (SHSEngine +0xb22c), and the pause page that switch was on.
        self.pause_song = self.pause_song_fade = None
        self.pause_song_wanted = False
        self.pause_song_page = None
        self.sound_serial = session.engine.sound_serial
        self.vibration_serial = session.engine.vibration_serial
        self.audio = False
        self.music_enabled = self.sound_enabled = True
        # Off by default (the buzz is an opt-in addition, PR #10); set here so the first script's requests obey it.
        self.vibration_enabled = vibration_enabled
        # General's Vibration: the device's own vibrator (graphics.set_vibrator), where there is one.
        self.device_vibration_enabled = device_vibration_enabled
        self.choice_hints = False
        self.active = True
        self.menu_open = False
        # DTView/Faceplace panels: toggled by a device rotation in the real
        # app (see desktop_panels.py); this desktop app has no such
        # gesture, so the user chose the Tab key instead. progress is a
        # 0..1 slide fraction, not a recovered native animation constant.
        self.panels_open = False
        self.panels_progress = 0.0
        self._panels_wide = False
        if audio:
            try:
                pygame.mixer.init()
                self.audio = True
            except pygame.error as error:
                logging.warning('Audio unavailable: %s', error)
        self._attempt(session.advance)

    def _attempt(self, operation):
        try:
            operation()
        except (ContentError, VMError, SaveError, OSError, ValueError) as error:
            self.error = str(error)
            logging.error('Playback stopped: %s', error)
        finally:
            self._sync_vibration()

    def stop(self, text='', *, broken=False):
        """The safety net's stop (Application.guarded): "Playback paused" over whatever was open. `text` is shown when it
        says something to a player. `broken`: nobody expected the error, so the story may have stopped halfway through a
        step; nothing saves it from here (MenuState.checkpoint), and the last save stays the one to continue."""
        self.error = text or STORY_STOPPED
        if broken:
            self.session.broken = True
        # What is open would take the taps meant for the page's buttons.
        self.menu_open = self.pause_closing = False
        self.panels_open, self.panels_progress, self.overlay_progress = False, 0.0, 0.0
        self.host_prompt = self.notebook = self.fade = None
        if self.notice_stack is not None:
            self.notice_stack.clear()
        if self.tree_zoom.showing or self.tree_zoom.tab is not None:
            self.tree_zoom.close(instantly=True)
        self.tree_drag = self.wall_drag = self.choice_drag = None
        self.press.cancel()

    def _sync_vibration(self):
        """exp-runtime v0.6.0's device vibration (graphics.vibrate: the iOS backend; nothing on a desktop). This fork's
        simulated buzz is separate (`_buzz`, from service 82's serial)."""
        count = self.session.take_vibrations()
        if not count or not self.device_vibration_enabled or not self.active or self.menu_open:
            return
        for _ in range(count):
            pygame.vibrate()

    def capture_audio(self):
        """exp-runtime's checkpoint hook (platforms/ios.py): its own player stores the playing cue's playhead in
        `engine.music_playback`. This fork's music is music_stream.py's and is not captured, so the hook does nothing."""

    def _notice(self, message):
        self.message, self.message_until = message, pygame.time.get_ticks() + 3500

    def _image(self, asset_id):
        if asset_id < 0:
            return None
        if asset_id not in self.images:
            try:
                data = self.session.resources.read_asset(asset_id)
                if data.startswith((b'\x89PNG', b'\xff\xd8')):
                    self.images[asset_id] = pygame.image.load(BytesIO(data)).convert_alpha()
                else:
                    pack = ImagePack.parse(data)
                    if len(pack.images) != 1 or pack.images[0].mode != 'RGBA':
                        raise ContentError(f'Resource {asset_id} is not a single RGBA image')
                    frame = pack.images[0]
                    self.images[asset_id] = pygame.image.frombytes(frame.pixels, (frame.width, frame.height), 'RGBA').convert_alpha()
                self._slice_backdrop(asset_id)
            except (ContentError, pygame.error, OSError) as error:
                self.images[asset_id] = None
                logging.warning('Image %s cannot be displayed: %s', asset_id, error)
                self._notice(f'Image {asset_id} could not be displayed')
            if len(self.images) > 64:
                self.images.popitem(last=False)
        self.images.move_to_end(asset_id)
        return self.images[asset_id]

    def _chrome_image(self, asset_id):
        """Like _image(), but normalized back to the Android apparent size
        for small UI icons/badges that have no HD-scale compensation of
        their own -- unlike backgrounds and portraits, which are meant to
        gain real extra density and explicitly compensate for it elsewhere.
        Confirmed live: relationship icons (ids 3010-3012) silently double
        in size (22x24 -> 44x48) through the same HD_SHARED_CONTENT_RANGE
        fallback that correctly upgrades backgrounds/portraits, because
        nothing downstream of it was scaling these back down. See
        legacy/findings.md, "Chrome icons render oversized with an HD ipa".
        """
        image = self._image(asset_id)
        if image is None:
            return None
        try:
            android_size = _decoded_size(self.session.resources.android_asset(asset_id))
        except (ContentError, pygame.error, OSError):
            return image
        if image.get_size() != android_size:
            image = pygame.transform.smoothscale(image, android_size)
        return image

    def _lines(self, text, font, width):
        # Backticks delimit native emphasis. Font styling is currently simplified.
        lines = []
        for paragraph in text.replace('`', '').split('\n'):
            line = ''
            for word in paragraph.split():
                proposed = f'{line} {word}' if line else word
                if line and font.size(proposed)[0] > width:
                    lines.append(line)
                    line = ''
                for char in word:
                    proposed = line + char
                    if line and font.size(proposed)[0] > width:
                        lines.append(line)
                        line = ''
                    line += char
                line += ' '
            lines.append(line.rstrip())
        return lines

    def _text(self, text, x, y, width, *, font=None, color=INK):
        font = font or self.font
        for line in self._lines(text, font, width):
            self.canvas.blit(font.render(line, True, color), (x, y))
            y += font.get_linesize() + 3
        return y

    def _button(self, label, rect, command, *, enabled=True, small=False):
        pygame.draw.rect(self.canvas, (49, 62, 84) if enabled else (33, 37, 46), rect, border_radius=8)
        if enabled and command == ('choose', self.choice_focus):
            pygame.draw.rect(self.canvas, ACCENT, rect, 2, border_radius=8)
        else:
            pygame.draw.rect(self.canvas, (102, 115, 135), rect, 1, border_radius=8)
        self._text(label, rect.x + 12, rect.y + 10, rect.width - 24,
                   font=self.small if small else self.font, color=INK if enabled else MUTED)
        if enabled:
            self.buttons.append((rect.clip(self.canvas.get_clip()), command))

    def _portrait(self, character, expression, bottom):
        variants = self.session.engine.character_art_variants.get(character)
        if not variants:
            return
        # FUN_00095c60 takes expression modulo five; panel setup clamps
        # negative expression overrides to zero.
        portrait = self._image(variants[max(0, expression) % len(variants)])
        if portrait is not None:
            width, height = portrait.get_size()
            scale = min(160 / width, 180 / height)
            portrait = pygame.transform.smoothscale(portrait, (int(width * scale), int(height * scale)))
            self.canvas.blit(portrait, (SIZE[0] - portrait.get_width() - 22, bottom - portrait.get_height()))

    @property
    def music_loaded(self):
        """Whether the story's music holds a cue (playing, fading, paused or kept by the pause menu)."""
        return self.music_stream.loaded

    def _sync_music(self):
        """The story's music, as SHSSoundManager plays it (music_stream.py): requests and service 81's fading stop from
        the engine, the Music switch, the pause menu's store and restore, and the immediate pause while the window is
        inactive or the script has paused the music (service 83)."""
        if not self.audio:
            return
        engine, stream, now = self.session.engine, self.music_stream, pygame.time.get_ticks()
        if stream.volume != self.music_volume:
            stream.set_volume(self.music_volume)
        # A translated episode's smartphone music, with its switch off, goes as it does with Music off.
        enabled = self.music_enabled and (self.smartphone_music or not self.smartphone_switch())
        if enabled != self.music_was_enabled:
            self.music_was_enabled = enabled
            if not enabled:
                stream.disable(now)                  # setMusicEnabled(false): stopMusic(-1, true)
        token = (engine.music_id, engine.music_flag, engine.music_serial)
        if token != self.music_token:
            if self.music_token is None:
                stream.reset()                       # a new or reloaded session starts its own cue
            self.music_token = token
            if engine.music_id >= 0:
                if enabled:                          # playMusic ignores requests while Music is off
                    music_id, opener = engine.music_id, self._open_cue
                    swaps = self._x360_swaps()
                    if swaps is not None and music_id in swaps[1]:
                        # The X360 look's own music for the games' track (owner, 2026-10-31), under its own ID, so
                        # a later request for New Rules' track isn't taken for it.
                        archive, music_id = swaps[2], swaps[1][music_id]
                        opener = lambda _id: (archive.read(music_id), 0)       # noqa: E731
                    stream.play(music_id, engine.music_flag, opener, now, held=self.menu_open,
                                takes_loop=self.smartphone_switch())
            else:
                stream.stop(engine.music_stop_ms, now)
        self._x360_tutorial_music(stream, now)
        self._end_x360_music(stream, engine, now)
        stream.update(now, enabled=enabled, menu_open=self.menu_open,
                      paused=(not self.active or engine.music_paused or self._panels_hold_music()
                              or self._cutscene_waiting()),
                      held_back=self.pause_song is not None)
        self._sync_pause_song(now)

    def _sync_pause_song(self, now):
        """The menu's song in the pause menu. Switching Music on sets `SHSEngine` +0xb22c, which
        `doSoundManagerTransition` (SHS HD 0002a830, CoD 00025c60) turns into the menu's song (MENU_MUSIC, once) as
        soon as the paused episode's music has gone quiet. Switching Music off again fades it over 1000 ms; Resume
        fades it too, and the episode's song comes back only after it has stopped (`restoreGameAudio`). Leaving the
        page whose switch turned Music on (Options > Sound) fades it as Resume does (owner's choice, 2026-10-23). The
        Main Menu row hands a song still playing to the main menu (`take_pause_song`)."""
        song = self.pause_song
        if song is not None and song.get_num_channels() == 0:
            song = self.pause_song = self.pause_song_fade = None             # it played out
        left_page = self.pause_hd.state.screen != self.pause_song_page
        if left_page:
            self.pause_song_wanted = False
        if (self.pause_song_wanted and song is None and self.menu_open and self.music_enabled and self.active
                and self.music_stream.silent):
            self.pause_song_wanted = False
            library = self.session.resources.library
            try:
                song = pygame.mixer.Sound(file=BytesIO(library.read_asset(GAMES[game_id(self.session.resources)].MENU_MUSIC)))
                song.set_volume(self.music_volume)
                song.play()
                self.pause_song = song
            except (AttributeError, ContentError, pygame.error, OSError, ValueError) as error:
                logging.warning('Menu music cannot be played: %s', error)
            return
        if not self.menu_open:
            self.pause_song_wanted = False
        if song is None:
            return
        if self.pause_song_fade is None and (not self.menu_open or not self.music_enabled or left_page):
            self.pause_song_fade = now                                      # Resume, Music off or Back: stop(false)
        if self.pause_song_fade is None:
            song.set_volume(self.music_volume)
            return
        level = 1 - (now - self.pause_song_fade) / FADE_MS
        if level <= 0:
            song.stop()
            self.pause_song = self.pause_song_fade = None
        else:
            song.set_volume(self.music_volume * level)

    def release_art(self):
        """shshd-runtime: let go of the X360 games' animation art (Josh's dance, the leash cast: about 100 MB decoded each)
        when the episode is left: a game left for Resume draws them again as it's resumed, and the app no longer holds a
        replaced episode's (Application.start; owner, 2026-11-18: the g54 at about 1 GB)."""
        for name in ('x360_diss', 'x360_battle', 'x360_arena'):
            dancer = self.__dict__.get(name + '_renderer')
            if dancer is not None and dancer.holds_dance:
                dancer.drop_dance()
        leash = self.__dict__.get('x360_leash_renderer')
        if leash is not None and (leash.holds_cast or leash._prefetch is not None):
            leash.drop_cast()
            leash._cast_look = None

    def release_pictures(self):
        """Let go of the pictures a story left for Resume holds (audit SPD-3; owner, 2026-12-29: about 90 MB of them stood
        at the main menu until the next story): its backgrounds and portraits, the screens' canvases, the pause menu's last
        page. The story itself stays as it is, and draws them again if it's resumed."""
        from .episode_thumbnails import release_episode_caches
        from .on_first_use import let_go
        self.images.clear()
        self.__dict__.pop('_dsi_screens', None)
        self._background_layer_cache, self._frame_backdrop_cache, self._pause_card = None, (None, {}), None
        for renderer in list(vars(self).values()):
            let_go(renderer)
        for arena in (self.nr_arena_renderer, self.x360_arena_renderer):
            arena._frame_scaled = arena._layer_scaled = None
        self.pause_hd.shown = self.pause_hd.drawn = None
        if self.cutscene_renderer is not None:
            self.cutscene_renderer.forget()
        self._cutscene_drawn = self._cutscene_started = None        # (its clock waits for them again: _cutscene_waiting)
        release_episode_caches()

    def take_pause_song(self):
        """The menu's song if the pause menu is playing it (not fading): the main menu keeps it going, where the
        original fades it out and leaves the main menu silent (owner's choice, 2026-10-20)."""
        song = self.pause_song
        if song is None or self.pause_song_fade is not None or song.get_num_channels() == 0:
            return None
        self.pause_song = None
        return song

    def _open_cue(self, music_id):
        """A music request's MP3 and where it starts (s): SHS's segment cues name a place in another track."""
        cue = music_cue(music_id, game=game_id(self.session.resources))
        return self.session.resources.read_asset(cue.asset_id), cue.start_ms / 1000

    def _music_loop(self, music_id):
        """shshd-runtime: the loop a translated pack's intro cue runs into (the game profile's TRANSLATED_MUSIC_LOOPS,
        or the episode's own declaration: content.presentation_feature), as bytes, or None (MusicStream.chain)."""
        resources = self.session.resources
        loops = presentation_feature(resources, 'music_loops') or {}
        if music_id not in loops:
            return None
        try:
            return resources.read_asset(loops[music_id])
        except ContentError as error:
            logging.warning('Music loop %s cannot be read: %s', loops[music_id], error)
            return None

    def _sync_audio(self):
        if not self.audio:
            return
        self._sync_music()
        self._sync_ambience()
        engine = self.session.engine
        if engine.sound_serial != self.sound_serial:
            self.sound_serial = engine.sound_serial
            self._play_sounds(engine.sound_ids or [engine.sound_id])
        if engine.vibration_serial != self.vibration_serial:
            if engine.vibration_serial > self.vibration_serial:
                self._buzz()
            self.vibration_serial = engine.vibration_serial
        # `animationDidStop:` of the alert's slide on: sound 0x1f52. The strip is only on show in portrait, so there is
        # none while the panels are open.
        toast = engine.faceplace_toast
        if toast is not None and toast is not self.alert_sounded and toast.enter_progress >= 1 and not self.panels_open:
            self.alert_sounded = toast
            self._play_sounds([FACEPLACE_ALERT_SOUND])

    def _focus_changed(self, active):
        """The window gained or lost the focus: the music pauses or resumes, and the ambience stops at once on a loss, as
        the music pauses: its fade-out needs frames, and Android's app switcher stops drawing them (owner, 2026-12-01: it
        played on there until Home). The next frame starts it again, faded in."""
        self.active = active
        self._sync_music()
        if not active:
            self.ambience.stop()
        self.cancel_pointer()
        self._sync_text_input()

    def _sync_ambience(self):
        """An add-on's scene ambience (ambience.py; the manifest's AMBIENCE_LOOPS): the loop of the backdrop this frame
        draws, at its share of Sound's volume, silent while Sound is off, the pause menu is open, the window is inactive
        or the story's panels or a cutscene hold the music."""
        resources = self.session.resources
        loops = pack_setting(resources, 'AMBIENCE_LOOPS')
        if loops is None and self.ambience.loop is None:
            return
        wanted = None
        background = self.session.engine.panel.background_id
        if (loops is not None and background >= 0 and self.pending_background is not None
                and self.images.get(background) is self.pending_background):
            wanted = loops[1].get(background)
        held = not self.active or self.menu_open or self._panels_hold_music() or self._cutscene_waiting()
        volume = self.sound_volume if self.sound_enabled and not held else 0.0
        addon = loops[0] if loops is not None else None
        self.ambience.update(pygame.time.get_ticks(), wanted, volume,
                             lambda loop: resources.library.addon_resource(addon, loop))

    alert_sounded = None        # the alert whose sound has played
    buzz_sound = None           # service 82's stand-in for the vibrator (vibration.py), built on first use

    def _buzz(self):
        if not (self.vibration_enabled and self.sound_enabled):
            return                          # (a device's own vibrator is General's Vibration: `_sync_vibration`)
        try:
            if self.buzz_sound is None:
                self.buzz_sound = pygame.mixer.Sound(file=BytesIO(buzz_wav()))
            self.buzz_sound.set_volume(self.sound_volume)
            self.buzz_sound.play()
        except pygame.error as error:
            logging.warning('Vibration buzz cannot be played: %s', error)

    def _end_x360_music(self, stream, engine, now):
        """The X360 look's game music fades out as the game ends: as "Time's up!" appears (the panel's time_up; owner,
        2026-11-01, at first "your score"), or once the arena is gone. Diss Practice's music belongs to the game, and
        the story doesn't stop it."""
        from .desktop_nr_arena_x360 import MUSIC_FADE_MS
        current = stream.current
        if current is None or stream.fade is not None or getattr(self, '_x360_arena', None) is not True:
            return                          # (the addon's skin is known to be there once the switch was offered)
        try:
            spec = self.x360_arena_renderer.x360()[0]
        except ValueError:
            return
        music = {*spec.get('music_track', {}).values(), spec.get('tutorial_music')}
        if current['id'] not in music:
            return
        arena = engine.nr_arena
        if arena is None or arena.time_up:
            stream.stop(MUSIC_FADE_MS, now)

    def _in_x360_tutorial(self):
        """Whether a tutorial is running in the X360 look: from a yes to "view tutorial?" until the game's own music
        request, which comes as the game starts. Not kept in a save: a tutorial resumed from one plays as New Rules' does."""
        if self.x360_tutorial is None:
            return False
        engine = self.session.engine
        if engine.music_serial != self.x360_tutorial or self._x360_swaps() is None:
            self.x360_tutorial = None
            return False
        return True

    def _x360_tutorial_music(self, stream, now):
        """New Rules plays no music in a tutorial; the X360 look plays the tutorials' own (owner, 2026-11-01)."""
        if not self.music_enabled or not self._in_x360_tutorial():
            return
        spec, archive = self.x360_arena_renderer.x360()
        resource = spec.get('tutorial_music')
        if resource is not None:
            stream.play(resource, True, lambda _id: (archive.read(resource), 0), now, held=self.menu_open)

    def _x360_tutorial_sounds(self):
        """New Rules plays no sound in a tutorial's practice; the X360 look plays the game's for each hit effect there."""
        if self._in_x360_tutorial() and self.x360_arena_renderer.hits:
            from .desktop_nr_arena_x360 import HIT_TRACKS, NR_TRACK_BASE
            hits = self.x360_arena_renderer.hits
            self._play_sounds([NR_TRACK_BASE + HIT_TRACKS[kind] for kind in hits])
            hits.clear()

    def _x360_swaps(self):
        """While the arena is open in the X360 look: ({New Rules sound: [X360 sounds]}, {New Rules music: X360 music},
        the X360 addon's archive), from its skin's spec (owner, 2026-10-31: right, wrong and the swaps' bonus noise,
        and the games' track, Diss Practice's); else None. Nothing the script sees changes."""
        if not (self.arena_skin and self.session.engine.nr_arena is not None and self.x360_arena_switch()):
            return None
        from .desktop_nr_arena_x360 import NR_TRACK_BASE
        spec, archive = self.x360_arena_renderer.x360()
        return ({NR_TRACK_BASE + int(track): ids for track, ids in spec.get('sound_tracks', {}).items()},
                {NR_TRACK_BASE + int(track): music for track, music in spec.get('music_track', {}).items()}, archive)

    def _play_sounds(self, assets):
        if not self.sound_enabled:
            return
        swaps = self._x360_swaps()
        try:
            for asset in assets:
                if swaps is not None and swaps[0].get(asset):
                    name = random.choice(swaps[0][asset])       # one of the X360's, as it picks
                    sound = self._sound(name, lambda: swaps[2].read(name))
                else:
                    sound = self._sound(asset, lambda: self.session.resources.read_asset(asset))
                sound.set_volume(self.sound_volume)
                if asset in self._one_channel():
                    if self._channel_sound is not None:
                        self._channel_sound.stop()
                    self._channel_sound = sound
                sound.play()
        except (ContentError, pygame.error, OSError, ValueError) as error:      # (OSError: a library on a drive gone away)
            logging.warning('Sound %s cannot be played: %s', assets, error)

    _channel_sound = None               # the last of a translated pack's one-channel sounds (TRANSLATED_ONE_SOUND_CHANNEL)

    def _one_channel(self):
        return pack_setting(self.session.resources, 'TRANSLATED_ONE_SOUND_CHANNEL', ()) or ()

    SOUNDS_KEPT = 32
    SOUND_KEPT_SECONDS = 5
    def _open_notebook(self, journal):
        """V120_PLAN.md I3: the journal as its game's own notebook, where the story's pack has one (NOTEBOOKS) and its add-on
        holds it. The story stays paused under it, its music too, and closing it shows the pause menu again (owner's g54
        review, 2026-12-03). False: show the journal's pages as ever."""
        record = getattr(self.session.resources, 'record', None) or {}
        entry = getattr(GAMES[game_id(self.session.resources)], 'NOTEBOOKS', {}).get(record.get('pack_id'))
        library = getattr(self.session.resources, 'library', None)
        if entry is None or not journal or library is None or library.addon_resource(*entry) is None:
            return False
        from .desktop_case_notebook import CaseNotebook
        addon = entry[0]

        def play(resource):
            if self.sound_enabled:
                try:
                    self._sound(('notebook', addon, resource), lambda: library.addon_resource(addon, resource)).play()
                except (ContentError, pygame.error, TypeError) as error:
                    logging.warning('The notebook sound cannot be played: %s', error)
        try:
            self.notebook = CaseNotebook(library, addon, entry[1], journal, play=play)
        except (ContentError, pygame.error, OSError, ValueError) as error:
            logging.warning('The notebook cannot open: %s', error)
            return False
        play(self.notebook.spec['flip'])
        return True

    def _notebook_event(self, event):
        """The open notebook takes every event: the corners and arrow keys turn, Escape, Back or any other tap closes."""
        frame = self.bg_viewport

        def keys(*names):               # (by name: a host's key table may lack one, as iOS's lacked F11, b44255ba)
            return {getattr(pygame, name) for name in names if hasattr(pygame, name)}
        if event.type == pygame.KEYDOWN:
            if event.key in keys('K_LEFT', 'K_UP', 'K_PAGEUP'):
                self.notebook.turn(-1)
            elif event.key in keys('K_RIGHT', 'K_DOWN', 'K_PAGEDOWN', 'K_SPACE'):
                self.notebook.turn(1)
            elif event.key in keys('K_ESCAPE', 'K_RETURN', 'K_AC_BACK'):
                self.notebook = None
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, 'button', 1) == 1:
            self.notebook.pressed = True
        elif event.type == pygame.MOUSEBUTTONUP and getattr(event, 'button', 1) == 1:
            pressed, self.notebook.pressed = self.notebook.pressed, False
            if pressed and not self.notebook.tap(event.pos, frame):
                self.notebook = None    # (a release with no press on the notebook: the one that opened it, ignored)
        return True

    _sounds_kept = (None, {})           # (the resources they came from, {key: decoded Sound})

    def _sound(self, key, read):
        """A sound effect, decoded once: read and decoded at every play, each hit in a minigame cost a phone's frame 45 ms.
        The last few short ones are kept, per episode (its ids are its own)."""
        resources = self.session.resources
        if self._sounds_kept[0] is not resources:
            self._sounds_kept = (resources, {})
        kept = self._sounds_kept[1]
        sound = kept.pop(key, None)
        if sound is None:
            sound = pygame.mixer.Sound(file=BytesIO(read()))
            if sound.get_length() > self.SOUND_KEPT_SECONDS:
                return sound
            if len(kept) >= self.SOUNDS_KEPT:
                del kept[next(iter(kept))]
        kept[key] = sound
        return sound

    def _sync_text_input(self):
        if self.capture:
            return
        action = self.session.pending
        if action is not None and action.name != 'text_input':
            action = None
        if action is not self.input_action:
            self.input_action, self.input_error = action, None
            self.input_typed = False            # (a hinted field's script text goes until this: InputRenderer.draw)
            self.input_keyboard = action is not None
            if action is not None:
                action.details.setdefault('draft', action.details['default'])
        enabled = bool(action and self.input_keyboard and self.active and not self.menu_open
                       and not self.input_error and not self.error
                       # A phone with a controller types on the on-screen keyboard (_keyboard): its own keyboard, which
                       # SDL's text input brings up, would cover the prompt (ROADMAP 3.74 stage 7). A computer's keyboard
                       # still types beside a controller.
                       and not (pygame.touch_screen and pygame.controller_connected()))
        if enabled != self.text_input_started:
            (pygame.key.start_text_input if enabled else pygame.key.stop_text_input)()
            self.text_input_started = enabled
        if enabled and hasattr(self, 'viewport'):
            x, y, w, h = INPUT_RECT
            y -= self._input_lift()                     # (the box is drawn higher in a taller frame)
            pygame.key.set_text_input_rect(pygame.Rect(
                self.viewport.x + x * self.viewport.width / 320,
                self.viewport.y + y * self.viewport.height / 480,
                w * self.viewport.width / 320, h * self.viewport.height / 480))

    def _answer(self, *value):
        """Answer the pending element. A queued transition (service 16) is the session's (fade_transition.py): the
        element stays up under the closing blinds, the script runs once they are shut, and the next one is revealed."""
        if self.fade or self.session.transitioning:
            return
        # A choice that opens a link (service 100, a no-op in HD) is offered behind the "Exit Game?" prompt. One that
        # then ends the script -- the High School Story ad's "Go to the High School Story app!" -- would leave the
        # episode stopped: it stays on the choice. Any other (the novels' "Yes, please!") goes on, to the survey, once
        # the prompt has closed.
        probe = self._link_probe(value)
        if probe is not None:
            link, finished = probe
            if self._hd_choice_drawn():
                self.choice_held = dict(action=self.session.pending, index=value[0] if value else None)
            if not web_page(link):
                self._refuse_link()             # (the choice stays up)
                return
            found = self._game_link(link)
            if found is not None:
                # ROADMAP 3.67: a game this runtime plays opens here instead (the choice is answered first, as the
                # store's prompt leaves it to be; one that would stop the episode stays up, as there).
                self._offer_game(found, None if finished else value)
                return
            self._offer_link(link)
            if finished:
                return
            if self.notice_stack is not None and self.notice_stack.stack:
                self.link_answer = value
                return
        self._answer_now(value)

    def _answer_now(self, value):
        self.session.engine.store_link = ''
        self._attempt(lambda: self.session.answer(*value))
        self.session.engine.store_link = ''

    def _link_probe(self, value):
        """(link, whether the script then finishes) if answering the pending choice with `value` opens a link, found on
        a throwaway copy of the session (as choice_hints previews a branch), else None."""
        session = self.session
        if session.pending is None or session.pending.name != 'choice':
            return None
        if self.link_resources is None or self.link_resources[0] is not session.resources:
            self.link_resources = (session.resources, has_links(session.resources))
        if not self.link_resources[1]:
            return None
        try:
            probe = deepcopy(session, {id(session.resources): session.resources,
                                       id(session.vm.program): session.vm.program})
            probe.ephemeral, probe.durable = True, False
            probe.engine.store_link = ''
            probe.answer(*value)
        except (VMError, ValueError) as error:
            logging.debug('Link probe failed: %s', error)
            return None
        link = probe.engine.store_link
        if not link:
            return None
        return link, probe.episode_exited or (probe.pending is not None and probe.pending.name == 'finished')

    link_target = None              # ROADMAP 3.67 (Application.linked_game): (link, episode name) -> what it opens here
    on_report = None                # Report a Problem's page (Application.open_report), where the host has one
    reported = None                 # (what it was made about, the button's words since): stuck's, once a report is on its way

    @property
    def stuck(self):
        """What keeps the story from going on, or None: an error, or a step this build can't play."""
        action = self.session.pending
        if self.error:
            return self.error
        return ('unhandled_yield', self.session.scene, action.request.pc) if action and action.name == 'unhandled_yield' else None

    def _offers_report(self):
        """Whether the page of a story that can't go on offers a report about it (owner, 2026-12-28): not once one is made."""
        return self.on_report is not None and self.stuck is not None and (self.reported or (None,))[0] != self.stuck

    def _draw_report_offer(self):
        rect = pygame.Rect(24, 586, 432, 46)
        if self._offers_report():
            pygame.draw.rect(self.canvas, ACCENT, rect, border_radius=8)
            self.buttons.append((rect, ('report',)))
            words, color = 'Report This Problem', PANEL
        else:
            pygame.draw.rect(self.canvas, (102, 115, 135), rect, 1, border_radius=8)
            words, color = self.reported[1], MUTED
        text = self.font.render(words, True, color)
        self.canvas.blit(text, text.get_rect(center=rect.center))
    on_open_game = None             # ...and Application.open_linked_game, which opens it

    def _game_link(self, link):
        """What a store link opens in this runtime (Application.linked_game), or None for its store page."""
        if self.link_target is None or self.on_open_game is None:
            return None
        try:
            return self.link_target(link, self.session.resources.record.get('name'))
        except Exception as error:                      # noqa: BLE001 -- a link that can't be placed keeps its store page
            logging.warning('Could not place the link %s: %s', link, error)
            return None

    def _offer_game(self, found, value=None):
        """ROADMAP 3.67 (owner, 2026-12-09): "Open <game>?" in the game's window, as the store's "Exit Game?" asks; Open
        saves this story and opens the other game (its plugged episode, where there is one). `value`, the choice that
        offered the link, is answered first on Open, and once the window closes on No."""
        game = found['title']
        where = f"{found['episode_title']} in {game}" if found.get('episode_title') else game
        title, message = f'Open {game}?', f'This opens {where}. Your progress in this episode will be saved.'

        def opened():
            if value is not None:
                self.link_answer = self.choice_held = None
                self._answer_now(value)
            self.on_open_game(found)

        if self.notice_stack is not None:
            self._ask(OPEN_ASK, title, message, 'Open', opened)
            if value is not None:
                self.link_answer = value
        elif self.session.pending is not None and self.session.pending.name == 'choice':
            def resolve(index):
                if index == 0:
                    opened()
                elif value is not None:
                    self._answer_now(value)
            self._open_prompt(self.session.pending, title, message, ('Open', 'Not Now'), resolve)
        else:
            opened()

    def _refuse_link(self):
        """A link with no web page behind it: the Connection Error window. An app's own scheme (CoD's Halloween special:
        `ghostharvest://crosspromotion`, to unlock a ghost in Ghost Harvest; owner's choice, 2026-10-21), or a path on this
        computer, which a story must never open."""
        self.wall_link = ''
        if self.notice_stack is not None:
            self.notice_stack.queue(self.connection_menu)
        else:
            self._notice('Connection Error')

    def _confirm_button(self, value):
        """Options' Controller page: the confirm button is now `value` (gamepad.Gamepads.choose); the app keeps it."""
        self.controller_confirm = value
        pads = pygame.gamepads()
        if pads is not None:
            pads.choose(value)
        if self.on_settings:
            self.on_settings()

    def _offer_link(self, link):
        """Open a link in the browser, behind the app's "Exit Game?" confirmation: a script's, a help page's or a post's on
        Faceplace's wall. An App Store link (`itms://`) becomes its web page."""
        url = web_page(link)
        if not url:
            self._refuse_link()
        elif self.notice_stack is not None:
            self.wall_link = url
            self.notice_stack.queue(self.exit_menu)
        else:
            self._open_link(url)

    SKIP_OPTIONS = ('Win', 'Lose', 'Play')

    PROMPT_QUICK_S = 0.1        # a skip prompt's outcomes found this fast show it at once; slower, the loading band first
    prompt_job = None           # the outcome search under way: {action, future, started}

    def _search_outcomes(self, action, search, wait=False):
        """`search(session)`'s outcomes for the skip prompt of `action`, worked out on the prompt worker from a copy of the
        session; PROMPT_SEARCHING while it runs past PROMPT_QUICK_S (the loading band shows meanwhile: _loading_prompt), or
        at once with `wait`. A search that fails gives None, as the outcome functions do when they can't tell."""
        from concurrent.futures import TimeoutError as Pending
        job = self.prompt_job
        if job is None or job['action'] is not action:
            session = self.session
            vm = getattr(session, 'vm', None)
            if vm is None:
                return search(session)          # (a stand-in session, as tests use: nothing to copy)
            copy = deepcopy(session, {id(session.resources): session.resources, id(vm.program): vm.program})
            copy.ephemeral = True
            job = self.prompt_job = dict(action=action, future=_prompt_worker().submit(search, copy),
                                         started=pygame.time.get_ticks())
        try:
            outcomes = job['future'].result(timeout=None if wait else 0 if job.get('waited') else self.PROMPT_QUICK_S)
        except Pending:
            job['waited'] = True
            return PROMPT_SEARCHING
        except Exception:               # noqa: BLE001 -- a search that fails: the prompt offers what it can without one
            outcomes = None
        self.prompt_job = None
        return outcomes

    def _loading_prompt(self, action):
        """A stand-in prompt while its outcomes are worked out: it holds the game as the prompt does, takes no picks, and is
        drawn as the loading band (render)."""
        self.host_prompt = dict(action=action, session=None, options=(), resolve=lambda index: None, loading=True)
        return self.host_prompt

    def _host_prompt(self, wait=False):
        """The host prompt over the pending screen, or None; the mini-game prompt opens the first time a football game,
        word grid or word quiz (service 71, both games) is seen. `wait`: don't stand in while its outcomes are worked out."""
        action = self.session.pending
        prompt = self.host_prompt
        if prompt is not None and (prompt['action'] is not action or prompt.get('loading')):
            prompt = self.host_prompt = None
        if (prompt is None and self.asks_to_skip and action is not None
                and action.name in ('football', 'word_grid', 'word_game')
                and self.minigame_played is not action and not self.error):
            if action.name == 'word_game':
                # shshd-runtime: a quiz offers each outcome its story has (choice_hints.word_game_outcomes): most have
                # two, some three (Football Star's movie date: 0-3, 4-5, 6 or more), a vote package's one.
                outcomes = self._search_outcomes(action, word_game_outcomes, wait)
                if outcomes is PROMPT_SEARCHING:
                    return self._loading_prompt(action)
                options, scores = word_game_options(outcomes, self.session.engine.word_game)
                prompt = self._open_prompt(action, 'Skip this mini-game?', self._minigame_summary(action, outcomes),
                                           options, lambda index: self._resolve_word_game(action, scores, index))
            else:
                prompt = self._open_prompt(action, 'Skip this mini-game?', self._minigame_summary(action),
                                           self.SKIP_OPTIONS, lambda index: self._resolve_minigame(action, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name == 'x360_slot'
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            # shshd-runtime: the X360's slot machine offers each outcome its story has.
            outcomes = self._search_outcomes(action, x360_slot_outcomes, wait)
            if outcomes is PROMPT_SEARCHING:
                return self._loading_prompt(action)
            options, points = arena_skip_options(outcomes)
            options = tuple(option.replace(' or more', '') for option in options)       # (5 is all there is)
            prompt = self._open_prompt(action, 'Skip this mini-game?', 'The slot machine: hit the light bulbs.', options,
                                       lambda index: self._resolve_x360_slot(action, points, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name in ('shs11_memory', 'shs11_reflex')
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            # shshd-runtime: SHS '11's games offer each result their story treats differently.
            outcomes = self._search_outcomes(action, shs11_outcomes, wait)
            if outcomes is PROMPT_SEARCHING:
                return self._loading_prompt(action)
            options, results = shs11_skip_options(outcomes, getattr(getattr(self.session.engine, action.name), 'best_result', 2))
            prompt = self._open_prompt(action, 'Skip this mini-game?', self._minigame_summary(action, len(results)), options,
                                       lambda index: self._resolve_shs11(action, results, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name == 'brew_catch'
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            # shshd-runtime: it offers each outcome its story has (choice_hints.brew_catch_outcomes): most two, some three.
            target = self.session.engine.brew_catch.target
            outcomes = self._search_outcomes(action, brew_catch_outcomes, wait)
            if outcomes is PROMPT_SEARCHING:
                return self._loading_prompt(action)
            options, scores = brew_catch_skip_options(outcomes, target)
            prompt = self._open_prompt(action, 'Skip this mini-game?', self._brew_catch_summary(outcomes, target),
                                       options, lambda index: self._resolve_brew_catch(action, scores, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name == 'x360_leash'
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            prompt = self._open_prompt(action, 'Skip this mini-game?', 'The leash: shake the way the arrows point.',
                                       self.SKIP_OPTIONS, lambda index: self._resolve_x360_leash(action, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name in ('x360_diss', 'x360_battle')
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            summary = ('Diss practice: catch the good notes with the needle.' if action.name == 'x360_diss'
                       else 'Diss battle: catch the word that rhymes with the needle.')
            prompt = self._open_prompt(action, 'Skip this mini-game?', summary,
                                       self.SKIP_OPTIONS, lambda index: self._resolve_x360_diss(action, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name == 'claire_round'
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            prompt = self._open_prompt(action, 'Skip this mini-game?', 'A hidden-object round. Its score changes nothing that '
                                       'follows.', ('Skip', 'Play'), lambda index: self._resolve_claire_round(action, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name == 'hss_bubbles'
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            stars = self.session.engine.hss_bubbles.spec['stars']
            prompt = self._open_prompt(action, 'Skip this mini-game?', f'A word bubble round. Skipping scores {stars[1]}: '
                                       'two stars.', ('Skip', 'Play'), lambda index: self._resolve_hss_bubbles(action, index))
        if (prompt is None and self.asks_to_skip and action is not None and action.name == 'x360_puzzle'
                and self.minigame_played is not action and self.session.minigame_unstarted and not self.error):
            prompt = self._open_prompt(action, 'Skip this mini-game?', 'A jewel puzzle. Its score changes nothing that follows.',
                                       ('Skip', 'Play'), lambda index: self._resolve_x360_puzzle(action, index))
        if prompt is None and action is not None and action.name == 'bonus_prompt' and not self.error:
            # C4: Bonus Scenes on Ask, at a bonus test the player's score missed.
            prompt = self._open_prompt(action, 'Show the bonus scene anyway?',
                                       "Your score didn't open this episode's bonus scene. Seeing it now earns no trophy.",
                                       ('Show It', 'Not Now'),
                                       lambda index: self._attempt(lambda: self.session.answer(index == 0)))
        if prompt is None and action is not None and action.name == 'arena_skip' and not self.error:
            if self.skip_minigames and hasattr(self.session.resources, 'read_asset'):
                # shshd-runtime: a New Rules arena game offers each outcome its story has (choice_hints.arena_outcomes,
                # the results 0-15): most two, a few three.
                outcomes = self._search_outcomes(action, arena_outcomes, wait)
                if outcomes is PROMPT_SEARCHING:
                    return self._loading_prompt(action)
                options, results = arena_skip_options(outcomes)
                prompt = self._open_prompt(action, 'Skip this mini-game?', self._arena_summary(outcomes), options,
                                           lambda index: self._resolve_arena_skip(action, results, index))
            else:
                self._attempt(lambda: self.session.answer(-1))     # switched off meanwhile: it plays
        if (prompt is None and action is not None and action.name == 'arena_menu' and not self.error
                and hasattr(self.session.resources, 'read_asset')):
            # shshd-runtime (owner, 2026-10-31): New Rules' menu over the arena (its tutorial offer) is SHS's choice,
            # drawn over the arena (render's under_layer); the pick goes back to the library as its option's index.
            title, text, options = arena_menu_prompt(action.details)
            prompt = self._open_prompt(action, title, text, options,
                                       lambda index: self._resolve_arena_menu(action, index))
        return prompt

    @staticmethod
    def _arena_summary(outcomes):
        """What the arena game about to start decides, for its skip prompt."""
        game = 'A New Rules minigame, in its arena.'
        if outcomes is None or len(outcomes) == 2:
            passed = f' (a result of {outcomes[1][0]} or more)' if outcomes else ''
            return f'{game} Win passes it{passed}; Lose fails it.'
        if len(outcomes) == 1:
            return f'{game} Its result changes nothing that follows.'
        return f'{game} Its story goes {len(outcomes)} ways, by result.'

    def _resolve_arena_skip(self, action, results, index):
        """The arena game's skip prompt: an outcome hands its story that result instead of the game; Play plays it."""
        if self.session.pending is action:
            value = results[index] if index < len(results) else -1
            self._attempt(lambda: self.session.answer(value))

    def _resolve_x360_slot(self, action, points, index):
        """The slot machine's skip prompt: an outcome hands its story those points; Play plays it."""
        if self.session.pending is not action:
            return
        if index >= len(points):
            self.minigame_played = action
            self.session.engine.x360_slot.start()       # the prompt was its go-ahead: no second one
            return
        self._attempt(lambda: self.session.skip_x360_slot(points[index]))

    def _resolve_shs11(self, action, results, index):
        """An SHS '11 game's skip prompt: an outcome finishes it with that result, Play plays it."""
        if self.session.pending is not action:
            return
        if index >= len(results):
            self.minigame_played = action
            return
        self._attempt(lambda: self.session.skip_shs11(results[index]))

    @staticmethod
    def _brew_catch_summary(outcomes, target):
        """What the catch game about to start decides, for its skip prompt."""
        game = 'The catch game: catch the good things, dodge the bad.'
        if outcomes is None or len(outcomes) == 2:
            return f'{game} Win scores {target}; Lose scores nothing.'
        if len(outcomes) == 1:
            return f'{game} Its score changes nothing that follows.'
        return f'{game} Its story goes {len(outcomes)} ways, by score (at most {target}).'

    def _resolve_brew_catch(self, action, scores, index):
        """The catch game's skip prompt: an outcome finishes it with that score (brew_catch_skip_options), Play plays it."""
        if self.session.pending is not action:
            return
        if index >= len(scores):
            self.minigame_played = action
            return
        self._attempt(lambda: self.session.skip_brew_catch(scores[index]))

    def _resolve_x360_leash(self, action, index):
        """The leash game's skip prompt: Win / Lose finish it with that result, Play plays it."""
        if self.session.pending is not action:
            return
        if index == 2:
            self.minigame_played = action
            self.session.engine.x360_leash.start()      # the prompt was its go-ahead: no second one
            return
        self._attempt(lambda: self.session.skip_minigame(index == 0))

    def _resolve_x360_diss(self, action, index):
        """Diss Practice's skip prompt, and the Diss Battle's: Win / Lose finish it with that result, Play plays it."""
        if self.session.pending is not action:
            return
        if index == 2:
            self.minigame_played = action
            getattr(self.session.engine, action.name).start()      # the prompt was its go-ahead: no second one
            return
        self._attempt(lambda: self.session.skip_minigame(index == 0))

    def _resolve_claire_round(self, action, index):
        """A Claire Hart round's skip prompt: Skip goes straight on, Play plays it."""
        if self.session.pending is not action:
            return
        if index == 1:
            self.minigame_played = action
            self.session.start_minigame()
            return
        self._attempt(lambda: self.session.skip_minigame(True))

    # -- shshd-runtime: Claire Hart's rounds (desktop_claire_round.py) ---------------------------------------------------------
    CLAIRE_LEFT = (pygame.K_LEFT, pygame.K_q, pygame.K_a, pygame.K_PAGEUP)        # (a controller's L: PAGEUP, gamepad.py)
    CLAIRE_RIGHT = (pygame.K_RIGHT, pygame.K_e, pygame.K_d, pygame.K_PAGEDOWN)    # (and its R: PAGEDOWN)

    @property
    def claire_round_renderer(self):
        """The round's screen: the sequel's for a round under its rules (shadows_rounds.ShadowsRound), else Classic's."""
        game = self.session.engine.claire_round if getattr(self, 'session', None) is not None else None
        if game is not None and type(game).__name__ == 'ShadowsRound':
            return self.shadows_round_renderer
        return self.classic_round_renderer

    @claire_round_renderer.setter
    def claire_round_renderer(self, renderer):
        """(A stand-in for both screens: a test's.)"""
        self.classic_round_renderer = self.shadows_round_renderer = renderer

    _round_backdrop = (None, None)          # (what it was cut for, the surface)

    def round_backdrop(self, size):
        """The window's backdrop behind the frame (the Claire Hart Backdrop chosen, else SHS HD's collage: _window_backdrop),
        scaled to a round's canvas `size`, so a zoomed scene panned past its edge shows what's beside the frame; None when
        neither is on (black, as before) or before the frame's first draw (owner, 2026-11-25)."""
        frame = self.__dict__.get('bg_viewport')
        window = getattr(self, 'window', None)
        if frame is None or window is None:
            return None
        backdrop = self._window_backdrop(window.get_size())
        if backdrop is None:
            return None
        key = (id(backdrop), tuple(frame), tuple(size))
        if self._round_backdrop[0] != key:
            area = frame.clip(backdrop.get_rect())
            picture = None
            if area.width and area.height:
                picture = pygame.transform.smoothscale(backdrop.subsurface(area), size)
            self._round_backdrop = (key, picture)
        return self._round_backdrop[1]

    def _claire_ready(self):
        action = self.session.pending
        return (action is not None and action.name == 'claire_round' and not self.menu_open and not self.error
                and self.host_prompt is None and self.claire_round_renderer.view is not None)

    def _loading_view(self, loading):
        """The stand-in a skip prompt's loading band draws from: the state service 91's band reads. The scene's pan too:
        Android's band places its background by it (a CoD word quiz's skip prompt closed the app while its outcomes were
        worked out without it, Ask to Skip on: found 2026-11-21)."""
        engine = self.session.engine
        return SimpleNamespace(engine=SimpleNamespace(panel=engine.panel, loading=loading,
                                                      background_pan=engine.background_pan))

    def _warm_claire_rounds(self, session):
        """A Claire Hart case (one needing `chc` or `ch2`) opening with a rounds add-on in: the specs its rounds read
        (claire_rounds_to_warm; the sequel's 1.9 MB, 54 ms a parse on the PC, 2026-11-25) parsed now, behind the opening,
        once for the library (ContentLibrary.addon_json), not at the case's first round (owner, 2026-11-21: ~200 ms a
        parse on the g54, and both the engine and the renderer parsed it); and the choice panel's fonts, which its rounds'
        skip prompt is the case's first use of (~300 ms on the g54 at a start's first round; the library keeps them)."""
        library = getattr(session.resources, 'library', None)
        record = getattr(session.resources, 'record', None)
        if not getattr(session.engine, 'claire_rounds_ready', False) or library is None or record is None:
            return
        try:
            specs = claire_rounds_to_warm({addon for addon, _ in library.episode_requires(record)},
                                          self._claire_round_style)
            if specs:
                for addon in specs:
                    library.addon_json(addon, 26000)
                from .choice import BODY_FONT
                from .vector_text import load_font
                for name in ('PajamaHipY26', BODY_FONT):
                    self.story_text.font(name)
                load_font(library, 'ArialRoundedMTBold15')
        except (ContentError, OSError, ValueError, AttributeError, KeyError, pygame.error) as error:
            logging.warning('Claire Hart rounds not read ahead: %s', error)

    CLAIRE_PRELOAD_MS = 6                   # a frame's share of a round's preload while its skip prompt shows
    CLAIRE_PRELOAD_AFTER_MS = 350           # (after the prompt's own entrance: those frames stay smooth)
    _claire_preload = None                  # (the round, its preload steps or None once done)

    def _preload_claire(self):
        """While a round's skip prompt shows: its first frame's art read and drawn ahead (ClaireRoundRenderer.preload_steps),
        CLAIRE_PRELOAD_MS a frame, so Play opens on a ready scene."""
        game = self.session.engine.claire_round
        if game is None or self.choice_renderer.age_ms < self.CLAIRE_PRELOAD_AFTER_MS:
            return
        current = self._claire_preload
        if current is None or current[0] is not game:
            current = self._claire_preload = (game, self.claire_round_renderer.preload_steps(game))
        steps = current[1]
        if steps is None:
            return
        end = pygame.time.get_ticks() + self.CLAIRE_PRELOAD_MS
        try:
            while pygame.time.get_ticks() < end:
                next(steps)
        except StopIteration:
            self._claire_preload = (game, None)
        except (ContentError, pygame.error, OSError, ValueError, KeyError, IndexError) as error:
            logging.warning('Claire Hart round not read ahead: %s', error)     # (its first frame reads it, as before)
            self._claire_preload = (game, None)

    def _claire_sounds(self, renderer):
        """Play the sounds the round's renderer queued (Classic's, from chcrounds)."""
        due, renderer.sounds = renderer.sounds, []
        if not self.sound_enabled:
            return
        library = self.session.resources.library
        addon = renderer.sound_addon()
        for name in dict.fromkeys(due):
            resource = renderer.sound_resource(name)
            if resource is None:
                continue
            try:
                self._sound(('claire', addon, name), lambda r=resource: library.addon_resource(addon, r)).play()
            except (ContentError, pygame.error, TypeError) as error:
                logging.warning('Sound %s cannot be played: %s', name, error)

    def _claire_point(self, pos):
        """Window point `pos` on the round's canvas (the whole frame: fills_frame)."""
        renderer, frame = self.claire_round_renderer, self.bg_viewport
        width, height = renderer.canvas.get_size()
        return (pos[0] - frame.x) * width / frame.width, (pos[1] - frame.y) * height / frame.height

    def _claire_pointer(self, event):
        """Taps, drags (panning once a press moves 5 points), the wheel (zoom), and the edge arrows (hovered with a mouse,
        held with a finger) on a Claire Hart round."""
        renderer, game = self.claire_round_renderer, self.session.engine.claire_round
        if renderer.canvas is None or renderer.view is None or game is None:
            return True
        sequel = renderer is self.shadows_round_renderer
        if event.type == pygame.MOUSEWHEEL:
            if renderer.tutorial is not None or (sequel and renderer.zoom_locked):
                return True                             # (the sensor locks the zoom: ENGINE 5.3)
            x, y = self._claire_point(pygame.mouse.get_pos())
            renderer.view.zoom_at(0.05 if event.y > 0 else -0.05, x, y)
            return True
        x, y = self._claire_point(event.pos)
        touch = bool(getattr(event, 'touch', False))
        self.round_cursor_shown = False                 # (the mouse or a finger again: the controller's cursor goes)
        if sequel:
            renderer.last_touch = touch
            if not touch and event.type == pygame.MOUSEMOTION:
                renderer.pointer = (x, y)               # (the ring and the light follow a mouse)
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button != 1:
                return True
            meaning = renderer.hit(game, x, y)
            if meaning and meaning[0] == 'arrow':
                renderer.held, renderer.drag = meaning[1], None
            else:
                renderer.drag = ((x, y), (x, y), False)
                renderer.pressed = 'continue' if meaning == ('continue',) else None
            return True
        if event.type == pygame.MOUSEMOTION:
            if renderer.drag is not None and event.buttons[0]:
                start, last, moving = renderer.drag
                if moving or abs(x - start[0]) > 10 or abs(y - start[1]) > 10:
                    renderer.view.pan(x - last[0], y - last[1])
                    renderer.drag = (start, (x, y), True)
                return True
            if not event.buttons[0]:
                over = [side for side, rect in zip((-1, 1), renderer.arrows()) if rect.collidepoint(x, y)]
                renderer.held = over[0] if over else 0
            return True
        if event.button != 1:
            return True
        drag, renderer.drag, renderer.pressed = renderer.drag, None, None
        renderer.held = 0
        if drag is not None and drag[2]:
            if sequel and touch and game.sensor_on:
                renderer.move_ring(x, y)                # (a drag moves the ring on touch)
            return True                                 # (a pan, not a tap)
        self._claire_act(renderer, game, x, y, touch, drag)
        return True

    def _claire_act(self, renderer, game, x, y, touch=False, drag=None):
        """A tap at canvas (x, y) on a round: a finger's, the mouse's, or the controller's cursor (touch False)."""
        sequel = renderer is self.shadows_round_renderer
        meaning = renderer.hit(game, x, y)
        if not meaning:
            return
        kind = meaning[0]
        if sequel and kind == 'scene' and touch and (game.sensor_on or game.spotlight):
            # The touch rule (plan S1): with the sensor or a spotlight on, a tap counts only near its ring or light; a tap
            # elsewhere moves the ring there and is no misclick.
            moved = 0 if drag is None else math.hypot(x - drag[0][0], y - drag[0][1])
            counts = renderer.touch_counts(x, y, moved)
            if game.sensor_on:
                renderer.move_ring(x, y)
            if not counts:
                return
        if kind == 'scene':
            self._attempt(lambda: self.session.claire_tap(meaning[1]))
        elif kind == 'tutorial':
            renderer.tutorial_tap()
        elif kind == 'help':
            renderer.open_tutorial()
        elif kind == 'sensor':
            renderer.sounds.append(SHADOWS_BUTTON)
            self._attempt(lambda: self.session.claire_use('sensor'))
        elif kind in ('open_pip', 'close_pip'):
            self._attempt(lambda: self.session.claire_use(kind))
        elif kind == 'backing':
            self._attempt(self.session.claire_backing)
        elif kind == 'hint':
            self._attempt(lambda: self.session.claire_use('hint'))
        elif kind == 'powerup':
            renderer.sounds.append(SHADOWS_BUTTON if sequel else CLAIRE_BUTTON)
            self._attempt(lambda: self.session.claire_use(meaning[1]))
        elif kind == 'label' and game.locating:
            self._attempt(lambda: self.session.claire_pick(meaning[1]))
        elif kind == 'continue':
            renderer.sounds.append(SHADOWS_BUTTON if sequel else CLAIRE_BUTTON)
            self._attempt(self.session.claire_continue)
        elif kind == 'menu':
            renderer.sounds.append(SHADOWS_BUTTON if sequel else CLAIRE_BUTTON)
            self.command(('menu',))

    def claire_pinch_start(self, centre):
        """Two fingers landing on a Claire Hart round (the Android host's pinch): (its zoom then, the scene point between
        them), or None when no round is being played."""
        if (not self._claire_ready() or getattr(self.claire_round_renderer, 'zoom_locked', False)
                or getattr(self.claire_round_renderer, 'tutorial', None) is not None):
            return None
        view = self.claire_round_renderer.view
        self.claire_round_renderer.drag = None
        return view.zoom, view.to_scene(*self._claire_point(centre))

    def claire_pinch(self, start, factor, centre):
        """The fingers `factor` times as far apart as they began: touchdetector's 1x to 2x, the scene point that was between
        them kept there."""
        if not self._claire_ready() or start is None:
            return
        zoom, (sx, sy) = start
        view = self.claire_round_renderer.view
        view.zoom = max(1.0, min(2.0, zoom * factor))
        x, y = self._claire_point(centre)
        view.cx += sx - view.to_scene(x, y)[0]
        view.cy += sy - view.to_scene(x, y)[1]
        view.clamp()

    def _claire_key(self, event):
        """The arrows, Q / E (A / D) and a controller's L / R pan while held; OK goes on from the Level Summary."""
        if not self._claire_ready():
            return False
        renderer, game = self.claire_round_renderer, self.session.engine.claire_round
        pad = getattr(event, 'controller', None)
        if pad is not None and self._round_pad_key(renderer, game, event):
            return True
        if event.key in self.CLAIRE_LEFT:
            renderer.held = -1
            return True
        if event.key in self.CLAIRE_RIGHT:
            renderer.held = 1
            return True
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and getattr(renderer, 'tutorial', None):
            renderer.tutorial_tap()
            return True
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and game is not None and game.over:
            if getattr(renderer, 'summary_ready', lambda: True)():
                renderer.sounds.append(CLAIRE_BUTTON if renderer is self.classic_round_renderer else SHADOWS_BUTTON)
                self._attempt(self.session.claire_continue)
            return True
        return False

    # The controller's cursor on a round (ROADMAP 3.74 stage 3, CONTROLLER_PLAN.md G2; owner 2026-12-17): the D-pad or
    # the left stick moves it (ROUND_CURSOR_SPEED of the canvas's width a second, up to ROUND_CURSOR_FAST once held
    # ROUND_CURSOR_RAMP_MS), pushing on the canvas's edge pans, LB / RB pan, the triggers zoom about it, confirm taps
    # what is under it, Y is the Hint, X takes the cursor to the next power-up's button (confirm then uses it: one
    # press away, none spent by mistake), B closes an open close-up.
    ROUND_CURSOR_SPEED, ROUND_CURSOR_FAST, ROUND_CURSOR_RAMP_MS = .35, 1.0, 700
    ROUND_ZOOM_SPEED = 1.0                  # zoom a second with a trigger held (the wheel's notch is .05)
    round_cursor = None                     # the cursor's canvas point, or None before a round's first frame
    round_cursor_shown = False              # (shown from a controller's first move; a mouse or a finger hides it)
    round_cursor_held_ms = 0
    round_pad_pan = False                   # (LB / RB set the renderer's held pan: let go, it stops)
    round_zoom_due = 0.                     # trigger zoom not yet a whole hundredth

    def _round_pad_key(self, renderer, game, event):
        """A controller's button on a round; True where it was the cursor's."""
        if getattr(renderer, 'tutorial', None) is not None or game is None or game.over:
            return False                        # (How To Play's pages and the summary take confirm as before)
        self._round_cursor_start(renderer)
        key = event.key
        if key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            return True                         # (the cursor and the pan follow the held buttons: _round_cursor_frame)
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._claire_act(renderer, game, *self.round_cursor)
            return True
        if key == pygame.K_i:
            if renderer is self.shadows_round_renderer:
                renderer.sounds.append(SHADOWS_BUTTON)      # (the sequel's Hint is a button: its tap's sound)
            self._attempt(lambda: self.session.claire_use('hint'))
            return True
        if key == pygame.K_BACKSPACE:
            self._round_next_powerup(renderer, game)
            return True
        if key == pygame.K_ESCAPE and getattr(game, 'pip_open', False):
            self._attempt(lambda: self.session.claire_use('close_pip'))
            return True
        return False

    def _round_cursor_start(self, renderer):
        """Shows the cursor, at the canvas's middle for a round that has none yet."""
        size = renderer.canvas.get_size() if renderer.canvas is not None else None
        if size is not None and (self.round_cursor is None or not (0 <= self.round_cursor[0] <= size[0]
                                                                   and 0 <= self.round_cursor[1] <= size[1])):
            self.round_cursor = (size[0] / 2, size[1] / 2)
        self.round_cursor_shown = self.round_cursor is not None

    def _round_next_powerup(self, renderer, game):
        """The cursor onto the next power-up button after the one it is on (the first from elsewhere)."""
        rects = [rect for rect in renderer.powerup_rects(game)
                 if (renderer.hit(game, *rect.center) or ('',))[0] in ('powerup', 'sensor')]
        if not rects:
            return
        at = next((i for i, rect in enumerate(rects) if rect.collidepoint(*self.round_cursor)), -1)
        self.round_cursor = tuple(map(float, rects[(at + 1) % len(rects)].center))

    def _round_cursor_frame(self, elapsed_ms):
        """Each frame of a round with a controller: the cursor follows the D-pad or the stick, the shoulders pan, the
        triggers zoom; the sequel's ring and light follow the cursor as they follow a mouse."""
        pads = pygame.gamepads()
        if pads is None or not pads.connected or not self._claire_ready():
            return
        renderer, game = self.claire_round_renderer, self.session.engine.claire_round
        if renderer.canvas is None or game is None or game.over or getattr(renderer, 'tutorial', None) is not None:
            return
        held = {button for _, button in pads.down}
        triggers = {trigger for _, trigger in pads.triggers}
        dx, dy = pads.steering()
        if not (dx or dy or held & {'lb', 'rb'} or triggers):
            self.round_cursor_held_ms = 0
            if self.round_pad_pan:
                renderer.held, self.round_pad_pan = 0, False
            return
        self._round_cursor_start(renderer)
        view, (width, height) = renderer.view, renderer.canvas.get_size()
        seconds = elapsed_ms / 1000
        if dx or dy:
            self.round_cursor_held_ms += elapsed_ms
            ramp = min(1, self.round_cursor_held_ms / self.ROUND_CURSOR_RAMP_MS)
            speed = width * (self.ROUND_CURSOR_SPEED + (self.ROUND_CURSOR_FAST - self.ROUND_CURSOR_SPEED) * ramp)
            step = speed * seconds / (math.sqrt(2) if dx and dy else 1)
            x, y = self.round_cursor[0] + dx * step, self.round_cursor[1] + dy * step
            # (past the edge: the scene pans instead, as an edge arrow does)
            view.pan(-(x - min(width - 1, max(0, x))), -(y - min(height - 1, max(0, y))))
            self.round_cursor = (min(width - 1, max(0, x)), min(height - 1, max(0, y)))
        else:
            self.round_cursor_held_ms = 0
        side = -1 if 'lb' in held else 1 if 'rb' in held else 0
        if side or self.round_pad_pan:
            renderer.held, self.round_pad_pan = side, bool(side)
        locked = renderer is self.shadows_round_renderer and getattr(renderer, 'zoom_locked', False)
        if triggers and not locked and ('lt' in triggers) != ('rt' in triggers):
            # (in whole hundredths, as RoundView.zoom_at keeps it: short frames add up until they make one)
            self.round_zoom_due += (1 if 'rt' in triggers else -1) * self.ROUND_ZOOM_SPEED * seconds
            step = int(self.round_zoom_due * 100) / 100
            if step:
                self.round_zoom_due -= step
                view.zoom_at(step, *self.round_cursor)
        if renderer is self.shadows_round_renderer:
            renderer.pointer, renderer.last_touch = self.round_cursor, False

    def _draw_round_cursor(self, renderer):
        """The cursor over the round's canvas: a white ring with a dark edge and a dot, its size by the canvas's width."""
        if not (self.round_cursor_shown and self.round_cursor is not None and pygame.controller_connected()):
            return
        self._draw_pad_cursor(renderer.canvas, self.round_cursor)

    def _claire_key_up(self, event):
        for renderer in (getattr(self, 'classic_round_renderer', None), getattr(self, 'shadows_round_renderer', None)):
            if renderer is not None and event.key in self.CLAIRE_LEFT + self.CLAIRE_RIGHT:
                renderer.held = 0

    def _resolve_hss_bubbles(self, action, index):
        """The bubble game's skip prompt: Skip scores its two-star mark (a middling score: HSS_BUBBLE_PLAN.md), Play plays."""
        if self.session.pending is not action:
            return
        if index == 1:
            self.minigame_played = action
            self.session.start_minigame()
            return
        score = self.session.engine.hss_bubbles.spec['stars'][1]
        self._attempt(lambda: self.session.skip_hss_bubbles(score))

    def _resolve_x360_puzzle(self, action, index):
        """The jewel puzzle's skip prompt: Skip goes straight on, Play plays it."""
        if self.session.pending is not action:
            return
        if index == 1:
            self.minigame_played = action
            self.session.engine.x360_puzzle.start()     # the prompt was its go-ahead: no second one
            return
        self._attempt(lambda: self.session.skip_minigame(False))

    def _resolve_arena_menu(self, action, index):
        if self.session.pending is action:
            details = action.details
            taken = ('view tutorial' in (details.get('title') or '').casefold()
                     and details['options'][index].casefold() == 'yes' and self._x360_swaps() is not None)
            self.x360_tutorial = self.session.engine.music_serial if taken else None
            if taken:
                self.x360_arena_renderer.hits.clear()   # (the game before's)
            self._attempt(lambda: self.session.answer(index))

    PROMPT_PAGE = 5             # outcomes on a page of a skip prompt with more than PROMPT_ROWS rows
    PROMPT_ROWS = 7
    # The HD panel's height limit for these prompts, past the native 964 points: seven rows under a four-line description (a catch
    # game's, with its page) need 975 (owner, 2026-11-07: a bit taller rather than a scroll).
    PROMPT_PANEL_LIMIT = 984

    def _open_prompt(self, action, title, text, options, resolve, page=0):
        """A narrator-style choice (no character: the gold theme, no portrait) over `action`; `resolve(index)` runs
        once the pick has closed it. A skip prompt with more outcomes than its panel shows at once (more than
        PROMPT_ROWS rows, its last Play) goes in pages of PROMPT_PAGE outcomes, each with Next Page (the last back to the
        first) and Play (owner, 2026-11-07: M.A.S.H.'s catch games go fifteen ways)."""
        options = tuple(options)
        if len(options) > self.PROMPT_ROWS and options[-1] == 'Play':
            outcomes, size = options[:-1], self.PROMPT_PAGE
            pages = -(-len(outcomes) // size)
            shown = outcomes[page * size:(page + 1) * size]

            def turn(index):
                if index < len(shown):
                    resolve(page * size + index)
                elif index == len(shown):
                    # The next page is there at once: no closing, fade-in or fly-on (owner, 2026-11-07: paging felt slow).
                    self._open_prompt(action, title, text, options, resolve, (page + 1) % pages)['instant'] = True
                else:
                    resolve(len(outcomes))                  # Play
            prompt = self._open_prompt(action, title, f'{text} Page {page + 1} of {pages}.', shown + ('Next Page', 'Play'),
                                       turn)
            prompt['next_row'] = len(shown)
            return prompt
        details = dict(title=title, text=text, options=list(options), values=list(range(len(options))),
                       enabled=[True] * len(options), timeout_ms=0, timeout_result=0, character_id=-1, portrait_mode=0,
                       panel_limit=self.PROMPT_PANEL_LIMIT)
        stand_in = SimpleNamespace(serial=next(SERIALS), pending=SimpleNamespace(name='choice', details=details, request=None),
                                   engine=_PromptEngine(self.session.engine), vm=SimpleNamespace(steps_executed=0),
                                   scene=self.session.scene, remaining_ms=None, resources=self.session.resources)
        self.host_prompt = dict(action=action, session=stand_in, options=tuple(options), resolve=resolve)
        return self.host_prompt

    def _pick(self, action, index):
        """Answer the script's choice. Disable Choice Timer's last row lets the time run out."""
        if self._timeout_row(action, index):
            self._attempt(self.session.expire_choice)
            return
        self._answer(index)

    def _minigame_summary(self, action, outcomes=None):
        """What the game about to start holds, for the skip prompt: football's half and starting score, the quiz's
        outcomes (word_game_outcomes), the grid's target and its puzzles' words."""
        engine = self.session.engine
        if action.name == 'football':
            game = engine.football
            try:
                from .shs.football_layout import team_name
                strings = self._football().strings()
                home, away = team_name(strings, game.teams[0]) or 'Home', team_name(strings, game.teams[1]) or 'Away'
            except (ContentError, pygame.error, OSError, ValueError, AttributeError, IndexError):
                home, away = 'Home', 'Away'
            half = {1: 'First half', 2: 'Second half'}.get(game.half, 'Overtime')
            side = 'defense' if game.defense else 'offense'
            return f'Football. {half}, starting on {side}. {home} {game.home}, {away} {game.away}.'
        if action.name == 'word_game':
            game = engine.word_game
            seconds = round(game.duration_ms / 1000)
            quiz = f'Word quiz. Pick the right word, again and again, for {seconds} seconds.'
            if outcomes is None or len(outcomes) == 2:
                passed = f' (a score of {outcomes[1][0]} or more)' if outcomes else ''
                return f'{quiz} Win passes it{passed}; Lose scores nothing.'
            if len(outcomes) == 1:
                return f'{quiz} Its score changes nothing that follows.'
            return f'{quiz} Its story goes {len(outcomes)} ways, by score.'
        if action.name == 'shs11_memory':
            game = engine.shs11_memory
            words = list(dict.fromkeys(round_[1] for round_ in game.rounds))
            shown = ', '.join(words[:8]) + (' ...' if len(words) > 8 else '')
            return f'Memory. Score {game.win_score} in {round(game.clock_ms / 1000)} seconds. Words: {shown}.'
        if action.name == 'shs11_reflex':
            game = engine.shs11_reflex
            middle = f' {game.close_score} or more comes close.' if outcomes == 3 else ''
            return (f'Reflex. Score {game.win_score} in {round(game.clock_ms / 1000)} seconds, '
                    f'picking the right icons to fill the gauge.{middle}')
        game = engine.word_grid
        words = []
        for problem in game.problems:
            for word in problem.words:
                if word.upper() not in words:
                    words.append(word.upper())
        shown = ', '.join(words[:8]) + (' ...' if len(words) > 8 else '')
        seconds = round(game.remaining_ms / 1000)
        return f'Word game. Score {game.target} in {seconds} seconds. Words: {shown}.'

    def _resolve_word_game(self, action, scores, index):
        """The quiz's skip prompt: an outcome finishes it with that score (word_game_options), Play starts it."""
        if self.session.pending is not action:
            return
        if index >= len(scores):
            self.minigame_played = action
            return
        self._attempt(lambda: self.session.skip_word_game(scores[index]))

    def _resolve_minigame(self, action, index):
        """The skip prompt's answer: Win / Lose finish the game with that result, Play starts it."""
        if self.session.pending is not action:
            return
        if index == 2:
            self.minigame_played = action
            return
        self._attempt(lambda: self.session.skip_minigame(index == 0))

    def _hd_choice_closes(self, action, index):
        """Whether a pick of `index` closes the HD choice panel natively (pressed row, then a fade) rather than at once:
        an enabled row of an HD-drawn choice."""
        return self._choice_pickable(action, index) and self._hd_choice_drawn()

    @staticmethod
    def _choice_enabled(action, index):
        enabled = action.details.get('enabled', ())
        return 0 <= index < len(enabled) and bool(enabled[index])

    def _choice_pickable(self, action, index):
        return self._choice_enabled(action, index) or self._timeout_row(action, index)

    def _hd_choice_drawn(self):
        return hasattr(self.choice_renderer.cached_page, 'rows_top')

    def _tick_choice_closing(self, elapsed_ms):
        closing = self.choice_closing
        if closing['action'] is not self.session.pending:
            self.choice_closing = None          # loaded, restarted or answered elsewhere
            return
        closing['ms'] += elapsed_ms
        if closing['ms'] >= SELECT_MS + (0 if ui_motion.reduced() else TRANSITION_MS):    # (Limited Animations: no fade-out)
            self.choice_closing = None
            if closing.get('prompt'):           # a host prompt (not the script's choice)
                self.host_prompt = None
                closing['prompt']['resolve'](closing['index'])
            elif closing['index'] is None and closing['action'].name == 'choice':     # timed out: run out now
                self._attempt(self.session.expire_choice)
            elif closing['index'] is None:      # the quiz's clock: let it run out now, as before
                self._attempt(lambda: self.session.tick(max(1, self.session.remaining_ms or 0)))
            else:
                self._pick(closing['action'], closing['index'])

    def _release_choice(self):
        """Show a held choice again as a new menu is: the panel fades in, its labels fly on and taps wait out its
        attachment."""
        held, self.choice_held = self.choice_held, None
        if held['action'] is self.session.pending:          # (not loaded, restarted or answered elsewhere)
            self.choice_renderer.age_ms = 0
            self.session.engine.choice_ms = 0

    def reads_itself(self):
        """Whether Autoplay turns the page that shows (`_tick_autoplay`): nobody touches the screen meanwhile."""
        action = self.session.pending
        return bool(self.autoplay and not self.menu_open and action is not None and action.name in (
            'dialogue', 'message_panel', 'survey_confirmation', 'presentation', 'cutscene'))

    def _tick_autoplay(self, elapsed_ms):
        """Autoplay Dialogue: once a dialogue page's text is out (or a title card or message panel is ready), wait
        AUTOPLAY_WAIT_MS (a title card AUTOPLAY_TITLE_WAIT_MS; either at Autoplay Speed's AUTOPLAY_PACE), then advance it as a tap would. Anything that wants an answer (a choice, name entry, a
        mini-game, the portrait picker) waits for the player as usual."""
        action, engine = self.session.pending, self.session.engine
        ready = False
        if self.autoplay and action is not None and not self.session.transitioning and self.host_prompt is None:
            if action.name == 'dialogue':
                # (Text Animation's wipe or instant page also waits out the time its letters would have taken: owner,
                # 2026-11-22, so Autoplay reads the same at any setting.)
                motion = engine.dialogue_animation
                ready = motion is not None and motion.complete and (
                    getattr(motion, 'text_mode', 'letters') == 'letters' or motion.elapsed_ms >= motion.letters_end_ms)
            elif action.name in ('message_panel', 'survey_confirmation'):
                ready = engine.message_panel is not None and engine.message_panel.ready
            elif action.name == 'presentation':
                ready = engine.title_screen is not None and engine.title_screen.ready
            elif action.name == 'cutscene':
                ready = engine.cutscene is not None and engine.cutscene.held
        if not ready:
            self.autoplay_ms = 0
            return
        self.autoplay_ms += elapsed_ms
        wait = self.AUTOPLAY_TITLE_WAIT_MS if action.name in ('presentation', 'cutscene') else self.AUTOPLAY_WAIT_MS
        wait *= self.AUTOPLAY_PACE.get(self.autoplay_speed, 1.0)
        if self.autoplay_ms >= wait:
            self.autoplay_ms = 0
            self._answer()

    cutscene_renderer = None
    _cutscene_drawn = _cutscene_started = None      # the cutscene (engine.cutscene) last drawn / let run
    _snapshotting = False                           # snapshot()'s render: a saved game's picture, not the screen

    _story_warm = False

    def _warm_story(self):
        """Loaded in the frame that loads a cutscene's pictures, whose time neither its clock nor its music counts
        (_cutscene_waiting), once a view: the first line's fonts (DialogueLayout.warm_fonts) and the bar's hint font,
        and the add-on's ambience loops to decode ahead (AMBIENCE_PRELOAD: decoding stops the music; ambience.py). A
        story opening on cutscenes otherwise did both on its first line: a second's hang on the g54 with the music cut
        out (owner, 2026-12-02)."""
        if self._story_warm:
            return
        self._story_warm = True
        resources = self.session.resources
        preload = pack_setting(resources, 'AMBIENCE_PRELOAD') if self.audio else None
        if preload is not None:
            addon, loops = preload
            self.ambience.preload(loops, lambda loop: resources.library.addon_resource(addon, loop))
        try:
            layout = getattr(self.session.resources, 'dialogue_layout', None)
            if layout is not None:
                layout().warm_fonts()
            renderer = self.dialogue_renderer
            renderer.text.font(renderer.footer_font())
        except (ContentError, OSError, ValueError, KeyError, AttributeError, pygame.error) as error:
            logging.warning('Story fonts not read ahead: %s', error)

    def _cutscene_waiting(self):
        """A cutscene's clock and music wait until its first frame is on the screen: drawing it loads all its pictures,
        which took a phone seconds while the episode's loading screen stayed up and the music, and the clock that
        follows it, ran on (owner's g54, 2026-11-18: most of Day of Diss's first sweep was missed)."""
        action = self.session.pending
        game = self.session.engine.cutscene
        return action is not None and action.name == 'cutscene' and game is not None and self._cutscene_started is not game

    def _sync_cutscene(self):
        """A cutscene that names a track runs on that track's position, so its sounds land on their beats. With Music off, or
        once a press has jumped, it runs on the session's clock."""
        action = self.session.pending
        if action is None or action.name != 'cutscene':
            return
        stream = self.music_stream
        if stream.current is None or stream.paused:
            return
        game = self.session.engine.cutscene
        if game is not None and stream.current['id'] == game.music:
            game.sync(round(stream.position() * 1000))

    def _tick_fade(self, elapsed_ms):
        fade = self.fade
        ms = pygame.time.get_ticks() - fade['since']
        if fade['phase'] == 'out' and ms >= scene_fade.out_ms(fade['kind']):
            fade.update(phase='in', since=pygame.time.get_ticks(), frozen=None)
        elif fade['phase'] == 'in' and (ms >= scene_fade.in_ms(fade['kind']) or ui_motion.reduced()):
            # (Limited Animations: nothing fades, so nothing is held back; taps were lost for 1.5 seconds: audit SCR-2)
            if fade['kind'] == 6 and ui_motion.reduced():
                self.clock_waits_until = fade['since'] + self.WARP_CLOCK_MS
            self.fade = None

    WARP_CLOCK_MS = 1440                # when a warp's fade-in shows WARP_SHOWN of the frame (_warp_covering)
    clock_waits_until = 0               # Limited Animations: ticks until which a timed choice's clock waits after a warp

    WARP_SHOWN = 0.8                    # how much of the frame a warp's fade-in shows before a timed choice's clock runs

    def _warp_covering(self):
        """Whether a warp's fade back in (Skip Ahead, Undo, a restart: kind 6) still hides more than 1 - WARP_SHOWN of the
        frame."""
        fade = self.fade
        if not fade or fade.get('kind') != 6 or fade.get('phase') != 'in' or ui_motion.reduced():
            return False
        ms = pygame.time.get_ticks() - fade['since']
        return scene_fade.coverage(6, 'in', ms) > 1 - self.WARP_SHOWN

    def _game_covered(self):
        """Whether a warp's black still hides a mini-game, whose input waits as its clock does."""
        return (self._warp_covering() and self.session.pending is not None
                and self.session.pending.name in (*MINIGAMES, *ARENA_ACTIONS))     # (the arena's too: audit SCR-7)

    def _draw_fade(self):
        fade = self.fade
        if fade['frozen'] is not None:
            self.window.blit(fade['frozen'], (0, 0))
        if ui_motion.reduced():
            return              # (Limited Animations: no fade; the new picture comes when the old one goes)
        ms = pygame.time.get_ticks() - fade['since']
        self._draw_cover(fade['kind'], scene_fade.coverage(fade['kind'], fade['phase'], ms))

    def _fade_minigame(self, action, renderer):
        """HD's minigame is a view over the scene: `internalTransitionOn` eases its alpha up over 0.8 s, and `finishGame`
        eases it back to 0 over 0.8 s (UIKit's curve 0, 1.4.38 00048728 / 000485b0), the callback following at 960 ms."""
        engine = self.session.engine
        game = engine.football if action.name == 'football' else engine.word_grid
        faded(renderer.canvas, None)                # (a plain surface keeps the whole-surface alpha it was last given)
        now = pygame.time.get_ticks()
        if self.minigame_shown is None or self.minigame_shown[0] is not game:
            self.minigame_shown = (game, now)
        if game.phase == MINIGAME_EXITS[action.name]:
            alpha = 1 - ease_in_out((MINIGAME_EXIT_MS - game.phase_ms) / MINIGAME_FADE_MS)
        else:
            alpha = ease_in_out((now - self.minigame_shown[1]) / MINIGAME_FADE_MS)
        if alpha < 1 and not self.capture and not ui_motion.reduced():     # (Limited Animations: no fade)
            self.panel_alpha = alpha
            background = self.dialogue_renderer.image(engine.panel.background_id)
            self.pending_background = background
            self.pending_background_origin = self.dialogue_renderer.background_origin(background, engine)

    def _draw_loading_handover(self):
        """The band closing over what follows it (`hideLoadingScreen`: desktop_loading.LOADING_CLOSE_MS)."""
        handover = self.loading_handover
        action = self.session.pending
        if handover is None or (action is not None and action.name == 'loading') or not hasattr(self, 'bg_viewport'):
            return
        now = pygame.time.get_ticks()
        if handover['since'] is None:
            handover['since'] = now
        ms = now - handover['since']
        if ms >= LOADING_CLOSE_MS or self.capture or ui_motion.reduced():
            self.loading_handover = None
            return
        area = getattr(self, 'picture_frame', self.bg_viewport)
        if not self._hd_frame_shape():
            area = self._scene_card((self._frame_tall - FRAME_UNITS[1]) / 2)      # where the band was (render)
        scale = 1 - ease_in_out(ms / LOADING_CLOSE_MS)
        height = max(1, round(area.height * scale))
        band = pygame.transform.smoothscale(handover['layer'], (area.width, height))
        self.window.blit(band, (area.x, area.y + round(area.height * (1 - scale) / 2)))

    def _draw_arena_handover(self):
        """The arena's last picture fading out over the screen that follows it (ARENA_HANDOVER_MS)."""
        handover = getattr(self, 'arena_handover', None)
        action = self.session.pending
        if (handover is None or (action is not None and action.name in ARENA_ACTIONS)
                or not hasattr(self, 'bg_viewport')):
            return
        now = pygame.time.get_ticks()
        if handover['since'] is None:
            handover['since'] = now
        ms = now - handover['since']
        if ms >= ARENA_HANDOVER_MS or self.capture or ui_motion.reduced():
            self.arena_handover = None
            return
        area = getattr(self, 'picture_frame', self.bg_viewport)
        width, height = handover['layer'].get_size()
        if abs(height * 3 - width * 4) > 8:
            area = self.bg_viewport             # a canvas of the frame's own shape (the X360 skin's: fills_frame)
        if handover['scaled'] is None or handover['scaled'].get_size() != area.size:
            handover['scaled'] = pygame.transform.smoothscale(handover['layer'], area.size)
        self.window.blit(faded(handover['scaled'], round(255 * (1 - ms / ARENA_HANDOVER_MS))), area)

    def _draw_transition(self):
        """The session's queued transition over the frame (fade_transition.FadeTransition; Android's has no layers)."""
        transition = self.session.engine.scene_transition
        if transition is not None and transition.active and transition.coverage > 0:
            # Limited Animations: no blinds or fade; only the covered moment between the two screens is black. The engine
            # still holds its tick for the transition's time.
            amount = (1. if transition.phase == 1 else 0.) if ui_motion.reduced() else transition.coverage
            if amount > 0:
                self._draw_cover(transition.selector, amount)

    def _ui_closed(self, action):
        """Whether `action` is an answered menu, entry or picker waiting under the queued fade-out: it has closed
        (the menu's view faded out, the entry's panel gone), so only the scene shows under the closing blinds."""
        transition = self.session.engine.scene_transition
        return (action is not None and transition is not None and transition.phase == 4
                and action.name in ('choice', 'text_input', 'character_picker', 'word_game'))

    def _draw_cover(self, kind, amount):
        area = getattr(self, 'bg_viewport', self.window.get_rect()).clip(self.window.get_rect())
        if kind == 6:
            shade = pygame.Surface(area.size)
            shade = faded(shade, round(255 * amount))
            self.window.blit(shade, area)
        else:
            for x, y, w, h in scene_fade.blind_rects(kind, amount, area.size):
                self.window.fill((0, 0, 0), (area.x + x, area.y + y, w, h))

    def input_alert(self):
        """The name entry's alert as UIKit shows it (`SHSUITextEntry::tick`'s UIAlertView: HD strings 235 "Alert",
        237 and its button 154; the Android bank's 258 / 260 / 164 say the same), while there is one; else None. A
        host showing UIKit's controls (graphics.native_controls) presents it instead of the drawn alert."""
        action = self.session.pending
        if not self.input_error or action is None or action.name != 'text_input' or self.menu_open:
            return None
        if self.pause_hd.available():
            strings, (title, message, button) = self.pause_hd.strings(), (235, 237, 154)
        else:
            strings, (title, message, button) = self.input_renderer.strings(), (258, 260, 164)
        return dict(title=strings[title], message=strings[message], button=strings[button])

    def _keyboard(self, action):
        """The on-screen keyboard for a typed answer or a name while a controller is connected (ROADMAP 3.74 stage 2,
        owner 2026-12-17: CONTROLLER_PLAN.md G1/G8), else None: not under the pause menu or the refused-name alert, and
        not where the host shows its own controls. One per prompt, so its highlight stays put while the prompt lasts."""
        if (action is None or action.name != 'text_input' or self.menu_open or self.input_error
                or pygame.native_controls is not None or not pygame.controller_connected()):
            return None
        if self.osk_action is not action:
            from .onscreen_keyboard import Keyboard
            self.osk = Keyboard(self.session.name_input_metrics(), action.details.get('draft', action.details['default']))
            self.osk_action = action
        return self.osk

    def _type_text(self, action, text):
        """Typed characters into the field by its game's rules (text_input.accept_name_character); a refused one stops
        the rest and shows the alert, as a paste does."""
        self.input_typed = True
        if self.input_error:
            return
        metrics = self.session.name_input_metrics()
        for char in text:
            draft, error = accept_name_character(action.details.get('draft', action.details['default']), char, **metrics)
            action.details['draft'] = draft
            if error:
                self.input_error, self.input_keyboard = error, False
                break  # A modal alert also stops the rest of a paste.
            self.input_keyboard = True

    def _erase_input(self, action):
        action.details['draft'] = action.details.get('draft', action.details['default'])[:-1]
        self.input_error, self.input_keyboard, self.input_typed = None, True, True

    def _press_key(self, action, index):
        """A key of the on-screen keyboard, by the highlight, a tap or a click."""
        keyboard = self._keyboard(action)
        if keyboard is None or not 0 <= index < len(keyboard.keys):
            return
        keyboard.focus = index
        result = keyboard.press(index, action.details.get('draft', action.details['default']))
        self._ui_sound('CLICK_SOUND')
        if result is None:
            return
        if result[0] == 'type':
            self._type_text(action, result[1])
        elif result[0] == 'erase':
            self._erase_input(action)
        else:
            self._submit_input(action)

    def _keyboard_key(self, action, event):
        """A key while the on-screen keyboard shows: True where it was the keyboard's. The D-pad moves the highlight and
        the controller's confirm presses it; Y (I) is Shift; the left button (Backspace) erases as it always did. The
        keyboard's own Enter still sends the answer, and its letters still type (TEXTINPUT)."""
        keyboard = self._keyboard(action)
        if keyboard is None:
            return False
        steps = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        from_pad = getattr(event, 'controller', None) is not None
        if event.key in steps:
            keyboard.move(*steps[event.key])
        elif from_pad and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._press_key(action, keyboard.focus)
        elif from_pad and event.key == pygame.K_i:
            self._press_key(action, next(i for i, (key, _) in enumerate(keyboard.keys) if key == 'shift'))
        else:
            return False
        return True

    def _submit_input(self, action):
        if self.input_error:
            self.input_error, self.input_keyboard = None, True
            return
        value = action.details.get('draft', action.details['default'])
        if not value:
            self.input_keyboard = False  # Empty Return hides the native keyboard.
            return
        try:
            validate_name(value, **self.session.name_input_metrics())
        except ValueError as error:
            self.input_error, self.input_keyboard = str(error), False
            return
        self._attempt(lambda: self.session.answer(value))

    def _menu_sound(self, *, opening=False, load_only=False):
        self._ui_sound('PAUSE_SOUND' if opening else 'CLICK_SOUND', load_only=load_only)

    def _ui_sound(self, name, *, volume=None, stop_others=False, when_idle=False, start_ms=0, load_only=False):
        """Play the game profile's interface sound `name` from the base bank (ui_sound.py): at the Sound FX volume,
        and only with Sound on, unless a `volume` of its own is given (the Music slider's preview); `start_ms` into it."""
        library = self.session.resources.library
        if not self.audio or not hasattr(library, 'read_asset') or (volume is None and not self.sound_enabled):
            return
        asset = getattr(GAMES[game_id(self.session.resources)], name)
        if load_only:
            self.ui_sounds.ready(library, asset)
            return
        self.ui_sounds.play(library, asset, self.sound_volume if volume is None else volume,
                            stop_others=stop_others, when_idle=when_idle, start_ms=start_ms)

    # A speaker's bubble may hold extra rows in a frame taller than HD's (owner, 2026-11-11): as many whole rows (HD's
    # 26-unit line step) as fit in this share of the height the frame adds.
    EXTRA_ROWS_SHARE = .5
    # Claire Hart's 4:3 frame (wide_frame): the column's dialogue drawn this much larger, to use the room (owner's pick
    # of 1.2 / 1.35 / 1.5, 2026-11-22: claire_hart/43_dialogue_sizes.png).
    WIDE_DIALOGUE = 1.35
    WIDE_STATUS_MARGIN = .1         # ...where the margins beside it take this share of the width, nothing hangs below a status bar

    def column_zoom(self, units):
        """How much larger than HD's the column is drawn in a frame `units` (width, tall) in size: WIDE_DIALOGUE in
        Claire Hart's 4:3 frame (wider than HD's 384 units), else 1."""
        return self.WIDE_DIALOGUE if units[0] > FRAME_UNITS[0] else 1
    ROW_UNITS = 26

    def _sync_story_scale(self):
        """The story's renderers draw the frame 768 pixels wide whatever its width in units (General's Aspect Ratio:
        384 at 3:4 and 2:3, 2 pixels a unit; 320 from 9:16, 2.4), so on a phone, whose drawing surface is 768 pixels
        wide, their layers need no resampling; `_edge_units` is the frame's margin each side of the column (32, 0)."""
        width, tall = self.frame_units()
        self._edge_units = (width - 320) / 2
        self.session.text_scale = text_size.scale()             # (Display's Text Size)
        self.session.dialogue_extra_rows = max(0, int((tall - FRAME_UNITS[1]) * self.EXTRA_ROWS_SHARE / self.ROW_UNITS))
        # A narrator's bubble keeps HD's distance from the frame's edge (its 32-unit margin less this frame's), and every
        # bubble sits nearer the middle of a taller frame, as the choice does (owner, 2026-11-11: narration was cut at a
        # phone's edge, and the bubbles read low).
        # (Claire Hart's 4:3 frame keeps the bubbles in the column, enlarged with it: wide_frame.)
        self.session.dialogue_offset = (0 if width > FRAME_UNITS[0] else FRAME_UNITS[0] / 2 - 160 - self._edge_units,
                                        (tall - FRAME_UNITS[1]) / 2)
        # A phone's status bar over the frame's top (Android draws an app under it): what hangs from the frame's top (a
        # game's HUD, the Faceplace alert) keeps below it.
        window_w, window_h = self.usable_size()     # (the frame keeps above a phone's navigation bar)
        scale = min(window_w / width, window_h / tall) if window_w > 0 and window_h > 0 else 1.
        self._top_pad = max(0., self.top_inset * window_h - (window_h - tall * scale) / 2) / scale
        if self.column_zoom((width, tall)) != 1 and window_w - width * scale >= window_w * self.WIDE_STATUS_MARGIN:
            # Claire Hart's 4:3 frame on a phone in landscape: the status bar's time and icons sit at the screen's ends,
            # over the margins beside the frame, so the round's top bar keeps Classic's place (g54, 2026-11-24: it sat
            # under a strip). An iPad's 4:3 screen leaves none, and keeps the pad.
            self._top_pad = 0.
        for game in (getattr(self, 'football_hd', None), getattr(self, 'word_hd', None), getattr(self, 'shs11_hd', None),
                     getattr(self, 'classic_round_renderer', None),     # (a Claire Hart round's top bar too: R7)
                     getattr(self, 'shadows_round_renderer', None), getattr(self, 'hss_bubbles_renderer', None)):
            if game is not None:
                game.top_pad = round(self._top_pad * 768 / width)       # (in its canvas's points)
        from .desktop_nr_arena import NATIVE
        for arena in (getattr(self, 'nr_arena_renderer', None), getattr(self, 'x360_arena_renderer', None)):
            if arena is not None:
                arena.top_pad = round(self._top_pad * NATIVE[0] / width)  # (in its native pixels)
        for card in (getattr(self, 'title_hd', None), getattr(self, 'title_cod', None),
                     getattr(self, 'cutscene_renderer', None), getattr(self, 'x360_arena_renderer', None),
                     getattr(self, 'nr_arena_renderer', None), getattr(self, 'football_hd', None),
                     getattr(self, 'word_hd', None), getattr(self, 'shs11_hd', None),
                     getattr(self, 'shs11_memory_renderer', None), getattr(self, 'shs11_reflex_renderer', None),
                     getattr(self, 'x360_slot_renderer', None), getattr(self, 'x360_leash_renderer', None),
                     getattr(self, 'x360_puzzle_renderer', None), getattr(self, 'x360_diss_renderer', None),
                     getattr(self, 'x360_battle_renderer', None), getattr(self, 'classic_round_renderer', None),
                     getattr(self, 'shadows_round_renderer', None), getattr(self, 'hss_bubbles_renderer', None)):
            if card is not None:
                card.frame_units = (width, tall)        # drawn over the whole frame, its shape (desktop_title)
        scale = STORY_SCALE * FRAME_UNITS[0] / width
        zoom = self.column_zoom((width, tall))
        if zoom != 1:
            # Claire Hart's 4:3 frame: drawn at the enlarged column's own density (a phone then needs no resample).
            px = min(window_w / width, window_h / tall) if window_w > 0 and window_h > 0 else STORY_SCALE / 2
            scale = round(px * zoom, 3)
        self.dialogue_renderer.edge_units = self._edge_units        # its bar's margins (cached with its scale)
        for renderer in (self.dialogue_renderer, self.choice_renderer, self.input_renderer, self.message_renderer):
            set_story_scale(renderer, scale)

    def render(self):
        self._sync_story_scale()
        self.buttons = []
        action = self.session.pending
        if getattr(getattr(self, 'nr_arena_renderer', None), 'pad_cursor', None) is not None:
            arena = getattr(self.session.engine, 'nr_arena', None)
            if action is None or action.name != 'arena_frame' or arena is None or not arena.keypad or arena.time_up:
                self.nr_arena_renderer.pad_cursor = self.x360_arena_renderer.pad_cursor = None   # (_arena_pad's)
        if action is not None and action.name == 'dialogue':
            self._prime_games()
        leash = self.__dict__.get('x360_leash_renderer')
        if leash is not None and action is not None and action.name == 'x360_leash':
            leash.prefetch()                    # its cast decoding from when it's due, its skip prompt included
        for name, games in (('x360_diss', ('x360_diss',)), ('x360_battle', ('x360_battle',)), ('x360_arena', ARENA_ACTIONS)):
            dancer = self.__dict__.get(name + '_renderer')
            if dancer is not None and dancer.holds_dance and (action is None or action.name not in games):
                dancer.drop_dance()             # (Josh's dance atlas, once its game has gone)
        if (leash is not None and (action is None or action.name != 'x360_leash')
                and ((leash._cast_look is not None and leash.holds_cast) or leash._prefetch is not None)):
            leash.drop_cast()                   # (the leash game's cast, about 96 MB decoded, once it has gone or been skipped)
            leash._cast_look = None
        if self.session.engine.panel.background_id >= 0:
            self.last_background_id = self.session.engine.panel.background_id
        self._sync_text_input()
        token = self._screen_token()
        self.press.validate(self._press_token())
        self.dialogue_renderer.gear_pressed = self.press.pressed == ('menu',) and not self.menu_open
        if token != self.screen_token:
            self.screen_token, self.scroll, self.choice_focus = token, 0, None
        if not (self._canvas_was_empty and self._canvas_empty()):
            # (A screen drawn on its own layer leaves the canvas as it was cleared: clearing a clear canvas again was about
            # 1 ms of a g54 frame, 2026-12-10; the compare is a tenth of that.)
            self.canvas.fill((0, 0, 0, 0))
        self.story_layer = None
        self.under_fills_frame = False
        self.story_over_scene = False
        self.story_band = None
        self.story_fills_frame = False
        self.story_below = False
        self.story_centred = False
        self.story_lift = 0
        self.scene_zoom = self._practice_scene_zoom()
        self.under_layer = None
        self.edge_layer = None
        self.pending_background = None
        self.pending_background_alpha = 255
        if self._scene_held_under_pause():
            # The story is held under the pause menu and its scene was captured sepia when the menu opened (_draw_tinted):
            # whatever the scene's screen would draw is covered by that picture, so none of it is drawn (a character
            # picker under the menu held it at 33 ms a frame on the g54, 2026-12-10).
            self._present()
            return
        details = action.details if action else {}
        ask = self._host_prompt()
        closed = self._ui_closed(action)
        if ask and action.name in ARENA_ACTIONS and not self.error:
            # The arena's menu as SHS's choice (_host_prompt): the arena, without its own menu, under the choice.
            try:
                renderer = self._arena_renderer()
                renderer.draw(None, self.session, overlay=False)
                self.under_layer = renderer.canvas
                self.story_band = getattr(renderer, 'band_picture', lambda: None)()
                self.under_fills_frame = getattr(renderer, 'fills_frame', False)
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Panel rendering stopped: %s', error)
        if ask and ask.get('loading') and not self.error:
            # A skip prompt's outcomes being worked out (_search_outcomes): service 91's loading band over the scene (HD's, or
            # Android's where HD's can't be drawn, as service 91 picks), from a stand-in for the state it reads, as the poll's
            # bar is; it takes no clicks but the gear.
            job = self.prompt_job or {}
            elapsed = max(0, pygame.time.get_ticks() - job.get('started', pygame.time.get_ticks()))
            renderer = self.loading_hd if self.loading_hd.available() else self.loading_renderer
            loading = LoadingScreen(blocking=False, elapsed_ms=min(3000, elapsed))
            loading.elapsed_ms = elapsed                    # (its own clock, past service 91's 3 s cap: the runner keeps running)
            view = self._loading_view(loading)
            buttons = renderer.draw(self.canvas, view) or [((-32, 422, 92, 58), ('menu',))]     # (the gear: the pause menu)
            if getattr(renderer, 'hd_layer', False):
                self.story_layer = renderer.canvas
                if not self._hd_frame_shape():
                    # Over the scene, centred in a taller frame, as service 91's own band is (owner, 2026-11-12: it sat
                    # low before a BREW catch game's skip prompt).
                    self.story_over_scene = True
                    self.story_lift = (self._frame_tall - FRAME_UNITS[1]) / 2
            self.pending_background = getattr(renderer, 'pending_background', None)
            self.pending_background_origin = getattr(renderer, 'pending_background_origin', (160, 180))
            self.buttons = [(pygame.Rect(*(round(value * 1.5) for value in rect)), command) for rect, command in buttons]
            edge_bar = getattr(renderer, 'edge_bar', None)
            if edge_bar:
                # No hint under it: service 91's "Touch the screen to continue" asks for a tap this band doesn't take.
                self.edge_layer = self.dialogue_renderer.bottom_bar_layer('', self.dialogue_renderer.gear_pressed,
                                                                          edge_bar == 'bar')
            self.scroll = self.max_scroll = 0
            self._present()
            return
        if action and not ask and not closed and action.name in ('word_grid', 'football', 'character_picker', 'loading', 'download_poll', 'message_panel', 'survey_confirmation', 'presentation', 'text_input', *ARENA_ACTIONS) and not self.error:
            try:
                # A dict of values here would build every branch eagerly -- each an `available()` gate that
                # reads and (pre-caching) re-decompressed an HD resource -- for the one the dict ends up
                # indexing out; a dict of zero-argument callables evaluates only the selected action's own.
                message = lambda: (self.message_hd if self.message_hd.available()
                                   else self.message_cod if self.message_cod.available() else self.message_renderer)
                selectors = {
                    'word_grid': self._word_grid, 'football': self._football, 'character_picker': self._picker,
                    'loading': lambda: self.loading_hd if self.loading_hd.available() else self.loading_renderer,
                    'download_poll': lambda: self.loading_hd if self.loading_hd.available() else self.loading_renderer,
                    'message_panel': message, 'survey_confirmation': message,
                    'presentation': self._title_renderer,
                    'text_input': lambda: self.input_renderer,
                    **{name: self._arena_renderer for name in ARENA_ACTIONS},
                }
                renderer = selectors[action.name]()
                # (where the host presents the alert itself, input_alert, the entry stays drawn under it)
                options = (dict(error=self.input_error if pygame.native_controls is None else None,
                                cursor_visible=self.text_input_started and pygame.time.get_ticks() % 1000 < 500,
                                choice_hints=self.choice_hints, prefilled=not self.input_typed,
                                keyboard=self._keyboard(action))
                           if action.name == 'text_input' else {})
                # The name-entry screen draws at story density (see STORY_SCALE)
                # and is composited by _present(), like dialogue and choices.
                if action.name == 'download_poll':
                    # `showLoadingBar` is the same band and runner wheel as service 91's overlay. The loading renderers are drawn
                    # from a stand-in for the state they read (the scene's background and the runner's frame), so service 91's own
                    # state and drawing are untouched; the poll's bar takes no clicks (`g_pauseButton setEnabled:NO`).
                    engine = self.session.engine
                    poll = LoadingScreen(blocking=False, elapsed_ms=min(3000, details['elapsed_ms']))
                    poll.elapsed_ms = details['elapsed_ms']        # the poll's own clock, past service 91's 3 s cap
                    view = SimpleNamespace(engine=SimpleNamespace(panel=engine.panel, loading=poll))
                    renderer.draw(self.canvas, view)
                    buttons = []
                elif action.name == 'presentation' and self._date_first(details):
                    buttons = renderer.draw(self.canvas, _DateFirstCard(self.session))
                else:
                    buttons = renderer.draw(None if action.name == 'text_input' else self.canvas,
                                            self.session, **options)
                if action.name == 'text_input' or getattr(renderer, 'hd_layer', False):
                    self.story_layer = renderer.canvas
                    self.story_over_scene = getattr(renderer, 'over_scene', False)
                    self.story_band = getattr(renderer, 'band_picture', lambda: None)()
                    self.story_fills_frame = getattr(renderer, 'fills_frame', False)
                    if action.name == 'character_picker':
                        # A taller frame centres the picker as HD's frame does (owner, 2026-11-11): its layer moves
                        # up by half the height added (its taps follow, _picker_point).
                        self.story_lift = (self.__dict__.get('_frame_tall', FRAME_UNITS[1]) - FRAME_UNITS[1]) / 2
                    elif action.name in ('loading', 'download_poll') and not self._hd_frame_shape():
                        # HD's loading band is a layer over the scene (the frame's own background): in a frame of another
                        # shape it goes over the scene centred, as the picker does, not as a 3:4 picture with the window's
                        # backdrop above it (owner, 2026-11-11: the scene was cut to 3:4 before a minigame).
                        self.story_over_scene = True
                        self.story_lift = (self._frame_tall - FRAME_UNITS[1]) / 2
                    elif action.name in ('message_panel', 'survey_confirmation') and not self._hd_frame_shape():
                        # A notice (an objective list, a minigame's instructions) is a card over the scene too: centred
                        # in a taller frame, as the loading band is, its buttons with it (owner, 2026-11-12: they sat
                        # low). The gear and the bar's hint stay at the frame's bottom.
                        self.story_over_scene = True
                        self.story_lift = (self._frame_tall - FRAME_UNITS[1]) / 2
                    elif action.name == 'text_input':
                        self.story_lift = self._input_lift()
                if action.name in ARENA_ACTIONS:
                    self.arena_handover = dict(layer=renderer.canvas, since=None, scaled=None)
                self.pending_background = getattr(renderer, 'pending_background', None)
                self.pending_background_origin = getattr(renderer, 'pending_background_origin', (160, 180))
                self.pending_background_alpha = getattr(renderer, 'pending_background_alpha', 255)
                if action.name in MINIGAME_EXITS and getattr(renderer, 'hd_layer', False):
                    self._fade_minigame(action, renderer)
                elif action.name == 'loading' and renderer is self.loading_hd:
                    self.loading_handover = dict(layer=renderer.canvas, since=None)
                if action.name == 'text_input':
                    # The gear opens the pause menu here too (owner, 2026-10-29). The originals leave it inert, but their
                    # keyboard covered it; this player's gear stays in sight (on a desktop always), so an inert one read as
                    # broken. The pause menu stops text input, which hides the keyboard (_sync_text_input) until Resume.
                    buttons = [*buttons, ((-32, 422, 92, 58), ('menu',))]
                # The gear's button is at the frame's left edge, 32 units outside the column in HD's frame.
                buttons = [((rect[0] + 32 - self._edge_units, *rect[1:]) if command == ('menu',) and rect[0] == -32
                            else rect, command) for rect, command in buttons]
                if self.story_lift and action.name in ('message_panel', 'survey_confirmation', 'text_input'):
                    # (A centred notice's buttons go up with it, as the name entry's field does; the gear stays.)
                    buttons = [(rect if command == ('menu',) else (rect[0], rect[1] - self.story_lift, *rect[2:]), command)
                               for rect, command in buttons]
                self.buttons = [(pygame.Rect(*(round(value * 1.5) for value in rect)), command)
                                for rect, command in buttons]
                edge_bar = getattr(renderer, 'edge_bar', None)
                if edge_bar:
                    # Bar and gear (or the gear alone) run to the frame's edges;
                    # the renderer's own canvas draws any hint text over them.
                    footer = (minigame_footer(self.session.engine, action, pygame.input_kind()) if action.name in ARENA_ACTIONS
                              else getattr(renderer, 'footer_text', ''))
                    self.edge_layer = self.dialogue_renderer.bottom_bar_layer(
                        footer, self.dialogue_renderer.gear_pressed,
                        edge_bar == 'bar')
                self.scroll = self.max_scroll = 0
                self._present()
                return
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Panel rendering stopped: %s', error)
        # The skip prompt (`_minigame_ask`) is drawn as a choice, from a stand-in for the session.
        source = ask['session'] if ask else self._choice_source()
        if ask and not ask.get('loading') and action is not None and action.name == 'claire_round' and not self.error:
            self._preload_claire()              # (the round behind it read ahead, a little a frame)
        if (action and (action.name in ('choice', 'word_game') or ask) and not self.error and not closed
                and not (ask and ask.get('loading'))
                and hasattr(self.session.resources, 'read_asset')):
            try:
                page = self.choice_renderer.page(source)
                if ask and ask.get('instant'):
                    self.choice_renderer.age_ms, ask['instant'] = 60_000, False      # a prompt's next page: shown at once
                self.max_scroll = page.max_scroll * 1.5
                self.scroll = min(self.scroll, self.max_scroll)
                # A taller frame centres the choice as HD's frame does (owner, 2026-11-11): its layer, its rows' taps
                # and its timer move up by half the height added; the gear stays at the bottom.
                lift = (self.__dict__.get('_frame_tall', FRAME_UNITS[1]) - FRAME_UNITS[1]) / 2
                pointer = None
                if hasattr(self, 'viewport') and self.press.origin is None and not self.menu_open:
                    x, y = pygame.mouse.get_pos()
                    if self.viewport.collidepoint(x, y):
                        pointer = ((x - self.viewport.x) * 320 / self.viewport.width,
                                   (y - self.viewport.y) * 480 / self.viewport.height + lift)
                closing = self.choice_closing if self.choice_closing and self.choice_closing['action'] is action else None
                if closing is None and self.choice_held is not None and self.choice_held['action'] is action:
                    closing = dict(index=self.choice_held['index'], ms=SELECT_MS + TRANSITION_MS)     # faded out
                pressed = self.press.pressed if not self.menu_open else None
                focus = self.choice_focus if not self.menu_open else None
                if focus is not None:
                    pointer = None
                if closing is not None:
                    pointer, pressed, focus = None, ('choose', closing['index']), None
                _, buttons = self.choice_renderer.draw(None, source,
                                                        scroll=self.scroll / 1.5, pointer=pointer,
                                                        pressed=pressed, focus=focus,
                                                        choice_hints=self.choice_hints and not ask
                                                        and getattr(self.session, 'arcade', None) is None)
                if hasattr(page, 'rows_top'):
                    # HD: the menu view fades in and, after a pick, out (hd_choice.panel_alpha); the timer layers do not
                    # fade and are hidden when the fade-out starts.
                    self.panel_alpha = panel_alpha(self.choice_renderer.age_ms, closing['ms'] if closing else None)
                    if ((closing is None or closing['ms'] < SELECT_MS)
                            and (getattr(page, 'timer_center', None) is not None or getattr(page, 'scored', False))):
                        self.panel_overlay = self.choice_renderer.overlay     # (only a timer or a quiz draws on it)
                        self.panel_overlay_area = getattr(self.choice_renderer, 'overlay_area', None)
                if closing is not None:
                    buttons = [button for button in buttons if button[1] == ('menu',)]
                self.hint_discount_ms += self.choice_renderer.take_hint_ms()
                self.story_layer = self.choice_renderer.wide
                self.story_lift = lift
                self.edge_layer = self.dialogue_renderer.bottom_bar_layer(self.choice_renderer.footer_text,
                                                                          self.dialogue_renderer.gear_pressed)
                self.pending_background = self.choice_renderer.pending_background
                self.pending_background_origin = self.choice_renderer.pending_background_origin
                buttons = [(rect if command == ('menu',) else (rect[0], rect[1] - lift, rect[2], rect[3]), command)
                           for rect, command in buttons]
                self.buttons = [(pygame.Rect(*(round(value * 1.5) for value in rect)), command)
                                for rect, command in buttons]
                if pygame.time.get_ticks() < self.message_until:
                    self._text(self.message, 90, 672, 375, font=self.small)
                self._present()
                return
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Choice rendering stopped: %s', error)
        if action and action.name == 'cutscene' and not ask and not closed and not self.error:
            try:
                engine = self.session.engine
                self.cutscene_renderer.draw(self.session)
                if not self._snapshotting:
                    if self._cutscene_drawn is not engine.cutscene and self._cutscene_started is not engine.cutscene:
                        self._warm_story()
                    self._cutscene_drawn = engine.cutscene       # (shown, not a saved game's picture: _cutscene_waiting)
                self.story_layer = self.cutscene_renderer.canvas
                self.story_centred = True           # no taller than its spec serves: centred, backdrop round it
                self.panel_alpha = None
                self.pending_background = self.dialogue_renderer.image(engine.panel.background_id)
                self.pending_background_origin = self.dialogue_renderer.background_origin(self.pending_background, engine)
                self.edge_layer = None              # it has the whole frame
                self.buttons = [(pygame.Rect(0, 0, *SIZE), ('continue',))]
                self.scroll = self.max_scroll = 0
                self._present()
                return
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Cutscene rendering stopped: %s', error)
        if (action and action.name in ('x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'x360_battle', 'shs11_memory', 'shs11_reflex', 'brew_catch', 'claire_round', 'hss_bubbles') and not ask and not closed
                and not self.error):
            try:
                engine = self.session.engine
                renderer = {'x360_leash': self.x360_leash_renderer, 'x360_puzzle': self.x360_puzzle_renderer,
                            'x360_slot': self.x360_slot_renderer, 'x360_diss': self.x360_diss_renderer,
                            'x360_battle': self.x360_battle_renderer, 'brew_catch': self.brew_catch_renderer,
                            'shs11_memory': self.shs11_renderer(action), 'shs11_reflex': self.shs11_renderer(action),
                            'claire_round': self.claire_round_renderer, 'hss_bubbles': self.hss_bubbles_renderer}[action.name]
                if action.name in ('shs11_memory', 'shs11_reflex', 'x360_diss', 'x360_battle'):
                    self._warm_shs11_sounds(getattr(engine, action.name), action.name)
                if action.name == 'x360_leash':
                    self._leash_scene(renderer, action, engine)
                if action.name == 'hss_bubbles':
                    self.session.hss_bubbles_fit(renderer.world_height())     # (before its first bubble: the frame's height)
                renderer.draw(self.session)
                if action.name == 'claire_round':
                    self._draw_round_cursor(renderer)
                elif action.name == 'hss_bubbles':
                    self._draw_bubbles_pad(renderer)
                self.story_layer = renderer.canvas
                self.story_fills_frame = getattr(renderer, 'fills_frame', False)     # ('11's game in the Word Grid skin)
                self.story_below = getattr(renderer, 'extended_below', False)           # (the X360's: desktop_x360_slot)
                self.scene_zoom = getattr(renderer, 'scene_zoom', 1.)                   # (Diss Practice's scene)
                screen = getattr(renderer, 'SCREEN_HEIGHT', None)
                if screen is not None and not self._hd_frame_shape():
                    # A game in a frame of its own at the canvas's top (the BREW catch game, both looks): in a taller
                    # frame that screen is centred, the bottom bar and gear staying at the frame's bottom (owner,
                    # 2026-11-12). Never lower than HD's place (2:3 lifts it a little, 3:4 not at all).
                    picture = self.__dict__.get('_frame_width', FRAME_UNITS[0]) * 4 / 3      # the 3:4 picture, units
                    tall = self.__dict__.get('_frame_tall', FRAME_UNITS[1])
                    self.story_lift = max(0., (tall - picture * (2 - screen / renderer.canvas.get_height())) / 2)
                self.panel_alpha = renderer.alpha(getattr(engine, action.name))
                # The Word Grid skin draws the whole frame, its background too: nothing goes under it.
                if renderer is self.claire_round_renderer:
                    # Claire Hart's round draws the whole frame, its own bottom bar too (menu button, list, wheel).
                    self._claire_sounds(renderer)
                    self.pending_background = self.edge_layer = None
                    self.buttons = []
                    self.scroll = self.max_scroll = 0
                    self._present()
                    return
                self.pending_background = None if renderer is self.shs11_hd else self.dialogue_renderer.image(
                    action.details.get('background_id', engine.panel.background_id))     # (a grid names its own)
                if self.pending_background is not None:
                    self.pending_background_origin = self.dialogue_renderer.background_origin(self.pending_background, engine)
                bar = getattr(renderer, 'edge_bar', 'bar') == 'bar'
                self.edge_layer = self.dialogue_renderer.bottom_bar_layer(
                    minigame_footer(engine, action, pygame.input_kind()) if bar else '', self.dialogue_renderer.gear_pressed, bar)
                self.buttons = [(pygame.Rect(-round(self._edge_units * 1.5), 633, 150, 87), ('menu',))]
                self.scroll = self.max_scroll = 0
                self._present()
                return
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Minigame rendering stopped: %s', error)
        if closed and not self.error:
            # An answered menu, entry or picker under the closing blinds: the scene and the bottom bar alone.
            engine = self.session.engine
            self.pending_background = self.dialogue_renderer.image(engine.panel.background_id)
            self.pending_background_origin = self.dialogue_renderer.background_origin(self.pending_background, engine)
            self.edge_layer = self.dialogue_renderer.bottom_bar_layer('', False)
            self.buttons = []
            self._present()
            return
        if action and action.name == 'dialogue' and not self.error:
            try:
                self.dialogue_renderer.autoplay = self.autoplay
                self.dialogue_renderer.draw(None, self.session)
                self.story_layer = self.dialogue_renderer.wide
                self.edge_layer = self.dialogue_renderer.bottom_bar_layer(self.dialogue_renderer.footer_text,
                                                                          self.dialogue_renderer.gear_pressed)
                self.pending_background = self.dialogue_renderer.pending_background
                self.pending_background_origin = self.dialogue_renderer.pending_background_origin
                self.scroll = self.max_scroll = 0
                # The gear is flush with the frame's left edge, 48 canvas pixels (32 units) outside the UI column.
                self.buttons = [(pygame.Rect(-round(self._edge_units * 1.5), 633, 150, 87), ('menu',)),
                                (pygame.Rect(0, 0, *SIZE), ('continue',))]
                if pygame.time.get_ticks() < self.message_until:
                    self._text(self.message, 20, 701, 450, font=self.small, color=MUTED)
                self._present()
                return
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Dialogue rendering stopped: %s', error)
        if action and action.name in ('finished', 'episode_exit') and not self.error:
            # Live gameplay never actually renders this state (application.py's `render()` calls
            # `return_to_menu()` the moment `episode_ended` is set, instead of `Desktop.render()`), so the only
            # real caller is `snapshot()` building the end-of-episode card's sepia backdrop. That backdrop should
            # read as a frozen scene photo, the same as pausing mid-dialogue already does (a clean early return,
            # no bar drawn over it) -- not this class's own placeholder "Episode complete" bar, title strip and
            # Save/Load buttons below, which a real device never shows here and which this player only ever
            # draws today because 'finished'/'episode_exit' fall to the same catch-all as a genuine error or the
            # "not supported yet" screen, both of which do need that bar to stay usable.
            background_id = self.session.engine.panel.background_id
            if background_id < 0:
                background_id = self.last_background_id
            self.pending_background = self._image(background_id)
            self.pending_background_origin = None
            if self._frame_backdrop(getattr(self, 'bg_viewport', self.window.get_rect()).size) is not None:
                # shshd-runtime: a translated pack's strip stays where the episode showed it, over its frame
                # backdrop (owner: New Rules' end card keeps the frame under the sepia), not stretched over both.
                self.pending_background_origin = self.dialogue_renderer.background_origin(self.pending_background,
                                                                                          self.session.engine)
            # Settled, not mid-crossfade: this snapshot follows the last screen at once, so a picture of that screen's
            # own (New Rules' King of Diss ends on a download notice over a full-frame SHS lot) would otherwise still
            # cover the scene at full strength, the 0.25 s location change not yet begun.
            self.location_shown = self.location_changing = None
            self._present()
            return
        if action and action.name == 'presentation':
            background_id = details.get('asset_id', -1)
        else:
            # episode_exit (and 'finished') clear panel.background_id to -1 -- the episode is over, so the script
            # no longer has a "current scene" -- but the screen behind "Episode complete" (and, through it, the
            # end-of-episode card's sepia snapshot) should still freeze on the last real scene rather than show
            # nothing, the same as pausing mid-scene already does by reading a still-valid panel.background_id.
            background_id = self.session.engine.panel.background_id
            if background_id < 0:
                background_id = self.last_background_id
        background = self._image(background_id)
        self.pending_background = background
        self.pending_background_origin = None  # stretch to fill, not centered-crop
        bar = pygame.Surface((480, 38), pygame.SRCALPHA)
        bar.fill((15, 20, 33, 230))
        self.canvas.blit(bar, (0, 0))
        title = self.episode_title
        self.canvas.set_clip(pygame.Rect(12, 0, 456, 38))
        self._text(title, 14, 10, 900, font=self.small)
        self.canvas.set_clip(None)
        panel_top = 300 if self.stuck is not None else 420 if action and action.name == 'dialogue' else 320
        if action and action.name in ('dialogue', 'choice') and not self.error:
            character = details.get('character_id', -1)
            expression = details.get('expression', self.session.engine.character_expressions.get(character, 0))
            self._portrait(character, expression, panel_top + 2)
        overlay = pygame.Surface((480, 720 - panel_top), pygame.SRCALPHA)
        overlay.fill((*PANEL, 245))
        self.canvas.blit(overlay, (0, panel_top))
        pygame.draw.line(self.canvas, ACCENT, (0, panel_top), (480, panel_top), 2)
        offer = self.on_report is not None and self.stuck is not None
        foot = 580 if offer else 638                        # (the text's end: the offer of a report is below it)
        clip = pygame.Rect(0, panel_top + 2, 480, foot - panel_top)
        self.canvas.set_clip(clip)
        y = panel_top + 18 - self.scroll
        if self.error:
            y = self._text('Playback paused', 24, y, 432, font=self.heading, color=ACCENT)
            broken = getattr(self.session, 'broken', False) is True or self.session.pending is None
            y = self._text(STORY_STOPPED, 24, y + 16, 432)
            if self.on_main_menu is not None and getattr(self.session, 'arcade', None) is None and broken:
                y = self._text(STORY_KEPT, 24, y + 12, 432)
            if self._offers_report():
                y = self._text(REPORT_IT, 24, y + 12, 432)
            if self.error != STORY_STOPPED:         # (an error with words of its own: a missing add-on, a script's)
                y = self._text(self.error, 24, y + 16, 432, font=self.small, color=MUTED)
        elif action is None:
            y = self._text('Loading…', 24, y, 432)
        elif action.name == 'presentation':
            y = self._text(details['title'], 24, y, 432, font=self.heading, color=ACCENT)
            y = self._text(details['subtitle'], 24, y + 18, 432)
        elif action.name == 'choice':
            y = self._text(details['title'], 24, y, 432, font=self.heading, color=ACCENT)
            y = self._text(details['text'], 24, y + 8, 432) + 14
            if self.session.remaining_ms is not None:
                y = self._text(f'{self.session.remaining_ms / 1000:.1f}s remaining', 24, y, 432,
                               font=self.small, color=MUTED) + 6
            for index, label in enumerate(details['options']):
                label = f'{index + 1}. {label}'
                height = max(48, len(self._lines(label, self.font, 404)) * (self.font.get_linesize() + 3) + 20)
                rect = pygame.Rect(24, y, 432, height)
                self._button(label, rect, ('choose', index), enabled=details['enabled'][index])
                y += height + 10
        elif action.name in ('finished', 'episode_exit'):
            y = self._text('Episode complete', 24, y, 432, font=self.heading, color=ACCENT)
        elif action.name == 'unhandled_yield':
            y = self._text('This part is not supported yet', 24, y, 432, font=self.heading, color=ACCENT)
            y = self._text('Your progress can be saved here. This episode needs an engine feature that is still being implemented.',
                           24, y + 18, 432)
            y = self._text(f'Scene {self.session.scene} · service {action.request.yield_id} · PC {action.request.pc}',
                           24, y + 16, 432, font=self.small, color=MUTED)
            if details.get('reason'):
                y = self._text(details['reason'], 24, y + 10, 432, font=self.small, color=MUTED)
        self.max_scroll = max(0, y + self.scroll - (foot - 8))
        self.scroll = min(self.scroll, self.max_scroll)
        self.canvas.set_clip(None)
        pygame.draw.rect(self.canvas, PANEL, (0, 640, 480, 80))
        if offer:
            self._draw_report_offer()
        if action and action.name in ('dialogue', 'presentation') and not self.error:
            self._button('Continue  ›', pygame.Rect(310, 650, 148, 44), ('continue',), small=True)
        if self.error and self.on_main_menu is not None:
            # The way out for a finger or a mouse (UI-1 of the 2026-12 audit: the page had none, and the menu Escape
            # opens took no taps). A stopped story can't be saved, so Save goes; Load is there when a game was kept.
            if self.save_kept():
                self._button('Load Progress', pygame.Rect(22, 650, 148, 44), ('load',), small=True)
            self._button('Main Menu', pygame.Rect(310, 650, 148, 44), ('main_menu',), small=True)
        else:
            self._button('Save', pygame.Rect(22, 650, 83, 44), ('save',), small=True)
            self._button('Load', pygame.Rect(115, 650, 83, 44), ('load',), small=True)
            if self.stuck is not None and self.on_main_menu is not None:
                self._button('Main Menu', pygame.Rect(310, 650, 148, 44), ('main_menu',), small=True)
        message = (self.message if pygame.time.get_ticks() < self.message_until
                  else '' if pygame.input_kind() == 'touch'
                  else 'Esc menu' if self.error else 'F5 save · F9 load · Esc menu · Tab panels')
        self._text(message, 22, 700, 450, font=self.small, color=MUTED)
        self._present()

    def _screen_token(self):
        details = self.session.pending.details if self.session.pending else {}
        game = self.session.engine.word_game
        grid = self.session.engine.word_grid
        football = self.session.engine.football
        dialogue = self.session.engine.dialogue_animation
        picker = self.session.engine.character_picker
        title = self.session.engine.title_screen
        return (serial_of(self.session), self.session.scene, self.session.vm.steps_executed,
                details.get('page_start', 0), game.round if game else None,
                grid.round if grid else None, (football.round, football.phase) if football else None,
                (dialogue.finish_requested, dialogue.complete) if dialogue else None,
                tuple(picker.order) if picker else None,
                (title.reveal_width == 320, title.ready) if title else None,
                # (Not the name being typed: a frame's later keys were dropped after its first letter, as for a new
                # screen, so "Sam" typed in one frame came out "S" and its Enter was lost; a keyboard's autocorrect or
                # suggestion sends several at once. v1.1.1 check, 2026-11-22. A refused letter's alert still counts.)
                self.input_error, self.menu_open)

    def _football(self):
        """HD's football art when an HD app bundle is imported, else the Android renderer."""
        return self.football_hd if self.football_hd is not None and self.football_hd.available() else self.football_renderer

    def _picker(self):
        if self.picker_cod.available():
            return self.picker_cod
        return self.picker_hd if self.picker_hd.available() else self.picker_renderer

    def _word_grid(self):
        """HD's word game art when an HD app bundle is imported, else the Android renderer (with the keys' highlighted
        cell, grid_cursor)."""
        renderer = self.word_hd if self.word_hd is not None and self.word_hd.available() else self.grid_renderer
        if renderer is not None:
            renderer.cursor = self.grid_cursor
        return renderer

    _canvas_was_empty = False       # _present found the canvas as render() cleared it
    _backdrop = (None, None)        # (window size, surface) of the last window backdrop

    def _canvas_empty(self):
        """Whether the canvas is still as render() cleared it. All zero bytes, so a compare: get_bounding_rect costs as
        much as the scale it would save. iOS's drawing backend keeps no pixels: its surface says so itself (blank)."""
        blank = getattr(self.canvas, 'blank', None)
        if blank is not None:
            return blank()
        buffer = self.canvas.get_buffer()
        if len(self._blank_canvas) != buffer.length:
            self._blank_canvas = bytes(buffer.length)
        return self._blank_canvas.startswith(buffer)

    def _window_backdrop(self, size):
        """While the "SHS HD Backdrop" switch is on, SHS HD's faded main-menu collage around the frame
        (hd_ui.window_backdrop), else None (the dark fill)."""
        key = size, self.hd_backdrop, self.ch_backdrop
        if self._backdrop[0] != key:
            surface = None
            try:
                if self.ch_backdrop != 'off':
                    from .desktop_cod_main import addon_backdrop
                    surface = addon_backdrop(self.session.resources.library, size, self.ch_backdrop)
                collage = self.backdrop_collage() if self.hd_backdrop and surface is None else None
                if collage is not None:
                    from .hd_ui import window_backdrop
                    surface = window_backdrop(collage, size)
            except (ContentError, pygame.error, OSError, ValueError, AttributeError):
                surface = None
            self._backdrop = (key, surface)
        return self._backdrop[1]

    _collage = ()                   # not looked up yet

    def backdrop_collage(self):
        """SHS HD's collage (resource 10): the HD bundle's for SHS, the SHS HD art source's for CoD; None without."""
        if self._collage == ():
            library = self.session.resources.library
            try:
                if getattr(library, 'game_id', None) == 'cod':
                    from .desktop_cod_main import hd_collage
                    self._collage = hd_collage(library)
                else:
                    self._collage = self.side_panels.collage()
            except (ContentError, pygame.error, OSError, ValueError, AttributeError, TypeError):
                self._collage = None
        return self._collage

    def backdrop_switch(self):
        """Whether the "SHS HD Backdrop" switch has a collage to show."""
        return self.backdrop_collage() is not None

    def hires_switch(self):
        """shshd-runtime: whether this episode has a second, hi-res portrait set to choose (the game profile's
        HIRES_SWITCH_PACKS: translated New Rules episodes), so the "Hi-Res Portraits" switch changes something."""
        return feature_pack(self.session.resources) in getattr(GAMES.get(game_id(self.session.resources)), 'HIRES_SWITCH_PACKS', ())

    def ms3_switch(self):
        """shshd-runtime: whether this episode has the April build's looks to choose (MS3_CHARACTER_ART: translated X360
        episodes), so the "MS3 Characters" switch changes something."""
        return feature_pack(self.session.resources) in getattr(GAMES.get(game_id(self.session.resources)), 'MS3_CHARACTER_ART', ())

    def java_look_switch(self):
        """shshd-runtime: whether this episode has the Java '08 demo's look to choose (JAVA_LOOK_ART: translated BREW
        episodes, with an addon that carries it), so the "Java '08 Look" switch changes something."""
        resources = self.session.resources
        if feature_pack(resources) not in getattr(GAMES.get(game_id(resources)), 'JAVA_LOOK_ART', ()):
            return False
        from .desktop_brew_catch import library_has_java_look
        return library_has_java_look(getattr(resources, 'library', None))

    def brew_08_switch(self):
        """shshd-runtime: whether this episode shows BREW's shared locations in '07's art (BREW_08_BACKGROUNDS), so the "'08
        Backgrounds" switch changes something."""
        return feature_pack(self.session.resources) in getattr(GAMES.get(game_id(self.session.resources)), 'BREW_08_BACKGROUNDS', ())

    def hollywood_switch(self):
        """shshd-runtime: whether this episode names pictures of an optional add-on the library holds (presentation
        `optional_art`, the profile's OPTIONAL_ART: the Surviving Hollywood Preview with `shshw`), so the "Hollywood Art"
        switch changes something."""
        return optional_art_offered(self.session.resources, 'hollywood_art')

    def smartphone_switch(self):
        """shshd-runtime: whether this episode has the smartphone's music (SMARTPHONE_MUSIC_PACKS: translated SHS '11
        episodes), so the "Smartphone Music" switch changes something. It only picks what's heard: the engine and a save
        hold the same requests either way, so changing it needs nothing else."""
        resources = self.session.resources
        record = getattr(resources, 'record', None) or {}
        return record.get('pack_id') in getattr(GAMES.get(game_id(resources)), 'SMARTPHONE_MUSIC_PACKS', ())

    def word_grid_switch(self):
        """shshd-runtime: whether the "Use Word Grid Skin" switch is offered: Use Translated Mini-Games on, the games having
        been asked for by this episode (smartphone_switch's pack), and the HD bundle's word game art there."""
        return self.arena_minigames and self.shs11_hd is not None and self.shs11_hd.available()

    def ch_switch(self):
        """shshd-runtime: whether the library has the game's optional portrait addon (PORTRAIT_ADDON), so the CH
        switches change something."""
        library = getattr(self.session.resources, 'library', None)
        addon = getattr(GAMES.get(game_id(self.session.resources)), 'PORTRAIT_ADDON', None)
        return addon is not None and hasattr(library, 'addon') and library.addon(addon[0]) is not None

    @property
    def ch_dialogue(self):
        return self._ch_dialogue

    @ch_dialogue.setter
    def ch_dialogue(self, value):
        """Claire Hart Dialogue's choice, kept by the library too (content.EpisodeResources.dialogue_skin); the line on screen
        takes it at once (its page is laid out again)."""
        from .content import skin_choice
        self._ch_dialogue = skin_choice(value)
        library = getattr(getattr(self.__dict__.get('_session'), 'resources', None), 'library', None)
        if library is not None:
            library.ch_dialogue = self._ch_dialogue
        renderer = self.__dict__.get('dialogue_renderer')
        if renderer is not None:
            renderer.cached_key = renderer._rest_drawn = None

    @property
    def claire_powerups(self):
        return self._claire_powerups

    @claire_powerups.setter
    def claire_powerups(self, value):
        """The Power-Ups setting, kept by the library too (a round opened next takes it); a round being played takes it at
        once."""
        from .claire_rounds import POWERUP_MODES
        self._claire_powerups = value if value in POWERUP_MODES else 'once'
        session = self.__dict__.get('_session')
        library = getattr(getattr(session, 'resources', None), 'library', None)
        if library is not None:
            library.claire_powerups = self._claire_powerups
        engine = getattr(session, 'engine', None)
        if engine is not None:
            engine.claire_powerups = self._claire_powerups
            if engine.claire_round is not None:
                engine.claire_round.powerups = self._claire_powerups

    @property
    def unlimited_hints(self):
        return self._unlimited_hints

    @unlimited_hints.setter
    def unlimited_hints(self, value):
        """Unlimited Hints (owner, 2026-12-01), kept by the library too (a round opened next takes it); a round being
        played with the add-on's own Hint takes it at once."""
        self._unlimited_hints = bool(value)
        session = self.__dict__.get('_session')
        library = getattr(getattr(session, 'resources', None), 'library', None)
        if library is not None:
            library.unlimited_hints = self._unlimited_hints
        engine = getattr(session, 'engine', None)
        if engine is not None:
            engine.unlimited_hints = self._unlimited_hints
            game = getattr(engine, 'claire_round', None)
            if game is not None and getattr(game, 'hint_only', False):
                from .shadows_rounds import ONCE_EACH, UNLIMITED
                game.powerups = UNLIMITED if self._unlimited_hints else ONCE_EACH

    def unlimited_hints_switch(self):
        """Whether this episode's add-on offers Unlimited Hints (the profile's UNLIMITED_HINTS, from manifests)."""
        from .content import game_table
        resources = self.session.resources
        record = getattr(resources, 'record', None) or {}
        return record.get('pack_id') in (game_table(game_id(resources), 'UNLIMITED_HINTS', {}) or {})

    @property
    def claire_round_style(self):
        return self._claire_round_style

    @claire_round_style.setter
    def claire_round_style(self, value):
        """Round Style, kept by the library too: the next round opened plays by it (one being played keeps its rules)."""
        from .claire_round_style import ROUND_STYLES
        self._claire_round_style = value if value in ROUND_STYLES else 'own'
        session = self.__dict__.get('_session')
        library = getattr(getattr(session, 'resources', None), 'library', None)
        if library is not None:
            library.claire_round_style = self._claire_round_style
        engine = getattr(session, 'engine', None)
        if engine is not None:
            engine.claire_round_style = self._claire_round_style

    def ch_backdrops_offered(self):
        """The Backdrop choices this library has art for (desktop_cod_main.ch_backdrops_offered), [] for none."""
        from .desktop_cod_main import ch_backdrops_offered
        try:
            return ch_backdrops_offered(getattr(self.session.resources, 'library', None))
        except (ContentError, OSError, ValueError, AttributeError):
            return []

    def backdrops_offered(self):
        """General's Backdrop choices here (owner, 2026-11-28; C2 third pass 3): Off, SHS HD's collage when there is one,
        then each held add-on's."""
        return (['off'] + (['hd'] if self.backdrop_switch() else [])
                + [key for key in self.ch_backdrops_offered() if key != 'off'])

    def backdrop_settings(self):
        """The pause menu's Backdrop choice (its current name, and the names it offers), or {} with nothing to choose."""
        from .menu import backdrop_value
        offered = self.backdrops_offered()
        if len(offered) < 2:
            return {}
        names = offered_names('backdrop', game_id(self.session.resources), offered)
        return {'backdrop': current_name(names, backdrop_value(self.hd_backdrop, self.ch_backdrop, offered)),
                'backdrop_names': names}

    def ch_dialogue_choices(self):
        """Story UI's choices here: Off, and each skin whose add-on the library holds with its art (no Auto: each game
        keeps its own value, owner 2026-11-28), the other game's library's skins after this game's (owner, 2026-12-09)."""
        from .addon_features import held_skins
        library = getattr(self.session.resources, 'library', None)
        return ['off'] + (held_skins(library) if library is not None else [])

    def ch_dialogue_settings(self):
        """The pause menu's Story UI choice (its current name, and the names it offers), or {} with no skin to choose."""
        choices = self.ch_dialogue_choices()
        if len(choices) <= 1:
            return {}
        names = offered_names('ch_dialogue', game_id(self.session.resources), choices)
        return {'ch_dialogue': current_name(names, self.ch_dialogue), 'ch_dialogue_names': names}

    def claire_round_style_switch(self):
        """Whether this is a Claire Hart case and the library holds both games' rounds (plan S2)."""
        library = getattr(self.session.resources, 'library', None)
        held = {a.get('addon') for a in getattr(library, 'addons', None) or ()}
        return (game_id(self.session.resources) == 'cod' and self.minigames_switch()
                and {'chcrounds', 'ch2rounds'} <= held)

    def claire_powerups_switch(self):
        """Whether this is a Claire Hart case and the library holds its rounds (chcrounds)."""
        # (a pack's TRANSLATED_MINIGAMES entry is None for all its episodes: minigames_switch asks it rightly; pack_setting's
        # None read as "not one", and the setting never showed in a case, owner 2026-11-20)
        library = getattr(self.session.resources, 'library', None)
        return (game_id(self.session.resources) == 'cod' and self.minigames_switch()
                and any(a.get('addon') in ('chcrounds', 'ch2rounds') for a in getattr(library, 'addons', None) or ()))

    def ch_dialogue_switch(self):
        """Whether Story UI has a skin to offer here (this library's or the other game's library's). Not in a story drawn
        in the other game's look (game_look.py): that is chosen on the main menu and takes effect as a story opens."""
        return self.look is self.session.resources and len(self.ch_dialogue_choices()) > 1

    def dim_switch(self):
        """shshd-runtime: whether this episode's backdrops are darkened by the "Dim Backdrops" switch (the game profile's
        TRANSLATED_BACKDROP_DIM: Claire Hart's translations)."""
        return pack_setting(self.session.resources, 'TRANSLATED_BACKDROP_DIM') is not None

    def cast_couples_switch(self):
        """Whether this episode asks the "Cast Couples" switch (the game profile's TRANSLATED_CAST_COUPLES: High School
        Story's translations)."""
        return pack_setting(self.session.resources, 'TRANSLATED_CAST_COUPLES', False) is not False

    def date_salvage_switch(self):
        """Whether this episode asks the "Date Salvage" switch (the game profile's TRANSLATED_DATE_SALVAGE: High
        School Story's translations)."""
        return pack_setting(self.session.resources, 'TRANSLATED_DATE_SALVAGE', False) is not False

    def ch_43_switch(self):
        """Whether this episode's scenes are 4:3 ones cut to a 3:4 slice (the profile's BACKDROP_SLICES: Claire Hart's
        cases), which "4:3 Layout" shows whole in a 4:3 frame."""
        session = self.__dict__.get('_session')
        resources = getattr(session, 'resources', None)      # (none before a story opens)
        # (an upright pack's slices are its whole pictures, filled and panned: no 4:3 Layout; UPRIGHT_SLICES)
        return (resources is not None and pack_setting(resources, 'BACKDROP_SLICES') is not None
                and not pack_setting(resources, 'UPRIGHT_SLICES', False))

    def wide_frame(self):
        """Whether the frame is Claire Hart's 4:3 (CLAIRE_HART_43_PLAN.md): the switch on, a Claire Hart case, and a window
        (above a phone's navigation bar) at least 4:3. Asked as each frame is laid out, so turning a phone or resizing the
        window switches it at once."""
        return bool(self.ch_43) and frame_shape.has_wide_room(self.usable_size()) and self.ch_43_switch()

    def backdrop_dim(self):
        """The level this episode's backdrops are darkened to (0-255), or None to draw them as they are."""
        session = self.__dict__.get('_session')
        resources = getattr(session, 'resources', None)      # (none before a story opens)
        pending = getattr(session, 'pending', None)
        if pending is not None and pending.name == 'presentation':
            return None             # a title card's picture is a store picture's scene, which Claire Hart never dims (owner,
                                    # 2026-11-20), and the picker's previews are photos of it
        return pack_setting(resources, 'TRANSLATED_BACKDROP_DIM') if self.dim_backdrops and resources is not None else None

    def _dimmed(self, background):
        """`background` darkened to backdrop_dim() (Claire Hart's backdrop node colour, a multiply), made once a picture and
        kept while it is in use; the picture itself when it isn't dimmed."""
        level = self.backdrop_dim()
        if level is None or level >= 255:
            return background
        cache = self.__dict__.setdefault('_dimmed_art', {})
        found = cache.get(id(background))
        if found is None or found[0] is not background or found[1] != level:
            if len(cache) >= 4:
                cache.clear()
            dark = background.copy()
            dark.fill((level, level, level), special_flags=pygame.BLEND_RGB_MULT)
            found = cache[id(background)] = (background, level, dark)
        return found[2]

    def minigames_switch(self):
        """shshd-runtime: whether this episode has minigames the "Use Translated Mini-Games" switch changes (the game
        profile's TRANSLATED_MINIGAMES)."""
        resources = self.session.resources
        record = getattr(resources, 'record', None) or {}
        return has_translated_minigames(GAMES.get(game_id(resources)), record, getattr(resources, 'presentation', None))

    def set_hires_portraits(self, enabled):
        """shshd-runtime: the "Hi-Res Portraits" switch, from either Options page. The library reads the other set
        from the next portrait drawn (EpisodeResources._hires_portrait), and every cached portrait is dropped, so the
        story shows it at once: both sets fill the ring alike, so nothing else moves. Saves name the standard
        portraits, so a story always loads with the current set."""
        self.hires_portraits = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.hires_portraits = enabled
        self._drop_portraits()

    def set_ms3_characters(self, enabled):
        """shshd-runtime: the "MS3 Characters" switch, as set_hires_portraits: the next portrait drawn is the other set's,
        and a save names the standard portraits, so it needs nothing of its own."""
        self.ms3_characters = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.ms3_characters = enabled
        self._drop_portraits()

    def set_java_look(self, enabled):
        """shshd-runtime: the "Java '08 Look" switch: the library serves the Java copies of the BREW addon's pictures from the
        next one drawn (EpisodeResources._java_look), so every cached picture is dropped; the catch game picks its skin as it
        draws. Saves name the addon's own pictures, so they need nothing of their own."""
        self.java_look = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.java_look = enabled
        self._drop_portraits()
        self.dialogue_renderer.drop_translated_badges()
        self.brew_catch_renderer.drop_images()
        self.classic_round_renderer.drop_images()
        self.shadows_round_renderer.drop_images()
        self._frame_backdrop_cache = (None, {})          # both box colours' backdrops, as scaled so far
        self.badge_hd._tab_cache = None                  # a time badge on screen, with its icon

    def set_brew_08_backgrounds(self, enabled):
        """shshd-runtime: the "'08 Backgrounds" switch: the library serves '08's shared locations from the next picture drawn
        (EpisodeResources._brew_08_background), so cached pictures are dropped. Saves name '07's, so they need nothing."""
        self.brew_08_backgrounds = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.brew_08_backgrounds = enabled
        self._drop_portraits()

    def set_hollywood_art(self, enabled):
        """shshd-runtime: the "Hollywood Art" switch: the library serves `shshw`'s pictures from the next one drawn
        (EpisodeResources._optional_art), so cached pictures are dropped: portraits and backgrounds, the frame's backdrop, a time
        badge's icon, relationship icons and the catch game's skin. Saves name the BREW addon's, so they need nothing."""
        self.hollywood_art = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.hollywood_art = enabled
        self._drop_portraits()
        self.dialogue_renderer.drop_translated_badges()
        self.brew_catch_renderer.drop_images()
        self.classic_round_renderer.drop_images()
        self.shadows_round_renderer.drop_images()
        self._frame_backdrop_cache = (None, {})
        self.badge_hd._tab_cache = None

    def dsi_switch(self):
        """shshd-runtime: whether this episode shows the DSiWare add-on's backgrounds when "DSi Backgrounds" is on: the add-on
        imported, and every background the episode can show drawn by the DSi (dsi.episode_pictures)."""
        dsi_pictures = getattr(self.session.resources, 'dsi_pictures', None)
        return dsi_pictures is not None and bool(dsi_pictures())

    def set_dsi_backgrounds(self, enabled):
        """shshd-runtime: the "DSi Backgrounds" switch. The DSi's screens are drawn in place of the picture the story set
        (_dsi_screen), so nothing the story or a save holds changes; the new picture crossfades in."""
        self.dsi_backgrounds = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.dsi_backgrounds = enabled

    def set_dsi_pixels(self, value):
        """shshd-runtime: "DSi Pixels", how the DSi's 192 x 256 screens are enlarged: 'sharp' (nearest neighbour, the DS's own
        pixels) or 'smooth'."""
        self.dsi_pixels = value if value in DSI_PIXELS else 'sharp'
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.dsi_pixels = self.dsi_pixels
        self._background_layer_cache = None
        self.__dict__.pop('_whole_arts', None)

    def dsi_language_switch(self):
        """shshd-runtime: whether "DSi Language" changes this episode: one of the stories the DSi ported, the add-on's
        translations imported, and the HD presentation (SD's bitmap fonts have no accents; owner, 2026-11-15)."""
        resources = self.session.resources
        return (getattr(self.session.engine, 'hd_version', None) is not None and hasattr(resources, 'dsi_translation')
                and resources.dsi_translation('fr') is not None)

    def preferred_language_switch(self):
        """shshd-runtime: whether "Preferred Language" changes this episode's lines: the DSi's, '11's or the Creator's
        translations reach it (HD only)."""
        return self.dsi_language_switch() or self.shs11_language_switch() or self.story_language_switch()

    def set_preferred_language(self, value):
        """shshd-runtime: "Preferred Language": the next line shown is in it, where the episode's add-on has it."""
        from .languages import PREFERRED_LANGUAGES, language_settings
        self.preferred_language = value if value in PREFERRED_LANGUAGES else 'en'
        values = language_settings(self.preferred_language)
        self.set_dsi_language(values['dsi_language'])
        self.set_shs11_language(values['shs11_language'])
        self.set_story_language(values['story_language'])

    def set_dsi_language(self, value):
        """shshd-runtime: "DSi Language": the next line shown is in it (the engine asks for it as it shows each line)."""
        self.dsi_language = value if value in DSI_LANGUAGE_NAMES else 'off'
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.dsi_language = self.dsi_language

    def shs11_language_switch(self):
        """shshd-runtime: whether "'11 Language" changes this episode: it carries translations answering to it (resource
        6), in the HD presentation (owner, 2026-11-17: HD only, as DSi Language)."""
        own = getattr(self.session.resources, 'own_languages', None)
        record = own() if callable(own) else None
        return (getattr(self.session.engine, 'hd_version', None) is not None and record is not None
                and record['setting'] == 'shs11_language')

    def story_language_switch(self):
        """shshd-runtime: whether "Story Language" changes this episode: made in the Creator with other languages in it
        (resource 6, `story_language`), in the HD presentation."""
        own = getattr(self.session.resources, 'own_languages', None)
        record = own() if callable(own) else None
        return (getattr(self.session.engine, 'hd_version', None) is not None and record is not None
                and record['setting'] == 'story_language')

    def set_story_language(self, value):
        """shshd-runtime: "Story Language": the next line shown is in it (a language the episode lacks shows its own)."""
        self.story_language = value if value in STORY_LANGUAGE_NAMES else 'off'
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.story_language = self.story_language

    def set_shs11_language(self, value):
        """shshd-runtime: "'11 Language": the next line shown is in it."""
        self.shs11_language = value if value in SHS11_LANGUAGE_NAMES else 'off'
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.shs11_language = self.shs11_language

    def _slice_backdrop(self, asset_id):
        """A translated pack's 4:3 scene cut to the window it pans across about its 3:4 slice
        (content.EpisodeResources.backdrop_slice, backdrop_slices.pan_box; Claire Hart decision M), in place of the whole
        picture in `images`."""
        slicer = getattr(self.session.resources, 'backdrop_slice', None)
        x = slicer(asset_id) if slicer is not None else None
        image = self.images.get(asset_id)
        if x is None or image is None:
            return
        sliced = image.subsurface(pan_box(image.get_size(), x)).copy()
        self.images[asset_id] = sliced
        SLICED_BACKDROPS.add(sliced)
        WHOLE_BACKDROPS[sliced] = image          # (kept: a 4:3 frame shows it whole, and the frame may switch at any time)

    def _dsi_screen(self, background):
        """shshd-runtime: the DSi screen to draw in place of `background` (DSi Backgrounds), or None: the left screen while the
        location is aligned left (a speaker on the left), the right one while it's aligned right, and the last one shown for
        anything else (narration keeps it; owner, 2026-11-15)."""
        if not self.dsi_backgrounds or background is None:
            return None
        resources = self.session.resources
        if not getattr(resources, 'dsi_pictures', None) or not resources.dsi_pictures():
            return None
        background_id = next((key for key, surface in self.images.items() if surface is background), None)
        picture = None if background_id is None else dsi_picture_for(resources, background_id)
        if picture is None:
            return None
        align = self.session.engine.panel.location_align
        side = 0 if align == 1 else 1 if align == 3 else self.__dict__.get('_dsi_side', 0)
        self._dsi_side = side
        screens = self.__dict__.setdefault('_dsi_screens', {})
        key = (id(resources), picture)
        if key not in screens:
            try:
                found = resources.dsi_screens(picture)
                screens[key] = None if found is None else tuple(pygame.image.load(BytesIO(data)).convert()
                                                                for data in found)
            except (ContentError, KeyError, OSError, pygame.error) as error:
                logging.warning('DSi screen %s cannot be displayed: %s', picture, error)
                screens[key] = None
            while len(screens) > 16:
                screens.pop(next(iter(screens)))
        pair = screens[key]
        return None if pair is None else pair[side]

    def _dsi_shown(self, background):
        """Whether `background` is one of the DSi's screens: changing between them crossfades in either presentation."""
        return background is not None and any(background is screen for pair in self.__dict__.get('_dsi_screens', {}).values()
                                              if pair for screen in pair)

    def _sharp_art(self, background):
        """Whether `background` is a DSi screen to enlarge with nearest neighbour ("DSi Pixels: Sharp")."""
        return self.dsi_pixels == 'sharp' and self._dsi_shown(background)

    def set_ch_portraits(self, enabled):
        """shshd-runtime: the CH "HD Portraits in CoD" switch, as set_hires_portraits."""
        self.ch_portraits = enabled
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.ch_portraits = enabled
        self._drop_portraits()

    sd_portraits = 'off'        # SD Portraits (Extras): 'off', 'all' or 'redesigns' (set_sd_portraits)
    _show_trophies = 'earned'   # C4: Extras' Show Trophies, 'off', 'earned' or 'all' (the session's chapter menus)

    _bonus_scenes = 'off'       # C4 stage 5: Extras' Bonus Scenes, 'off', 'ask' or 'always' (this game's)

    @property
    def bonus_scenes(self):
        return self._bonus_scenes

    @bonus_scenes.setter
    def bonus_scenes(self, value):
        from .score_lines import BONUS_MODES
        self._bonus_scenes = value if value in BONUS_MODES else 'off'
        session = getattr(self, 'session', None)
        if session is not None:
            session.bonus_scenes = self._bonus_scenes

    @property
    def show_trophies(self):
        return self._show_trophies

    @show_trophies.setter
    def show_trophies(self, value):
        from .score_lines import SHOW_MODES
        self._show_trophies = value if value in SHOW_MODES else 'earned'
        session = getattr(self, 'session', None)
        if session is not None:
            session.show_trophies = self._show_trophies


    def set_sd_portraits(self, value):
        """shshd-runtime: Extras' SD Portraits, from either Options page. The library reads it from the next portrait drawn
        (content.EpisodeResources._sd_original) and every cached portrait is dropped, so the story shows it at once; both
        looks fill the ring alike, so nothing else moves. Saves name resources, never pictures, so they need nothing."""
        from .desktop_pause_hd import SD_PORTRAITS_NAMES
        self.sd_portraits = value if value in SD_PORTRAITS_NAMES else 'off'
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.sd_portraits = self.sd_portraits
        self._drop_portraits()

    def bonus_scenes_switch(self):
        """C4: whether Bonus Scenes concerns this story: one with a bonus test (score_lines_data.GATES; a split episode's
        are kept under its pack's name)."""
        from .episode_split import table_name
        from .score_lines import listed
        from .score_lines_data import GATES
        record = getattr(self.session.resources, 'record', None) or {}
        return listed(record, GATES, table_name(record))

    def sd_portraits_switch(self):
        """Whether SD Portraits concerns this story: an SHS episode."""
        return game_id(self.session.resources) == 'shs'

    sd_tints = False            # SD Background Tints (Extras, with the SD add-on): set_sd_tints

    def set_sd_tints(self, value):
        """shshd-runtime: Extras' SD Background Tints. The library reads it from the next picture drawn
        (content.EpisodeResources._sd_tint), and the cached pictures are dropped so the background on screen takes it at
        once. Saves name resources, never pictures, so they need nothing."""
        self.sd_tints = bool(value)
        library = getattr(self.session.resources, 'library', None)
        if library is not None:
            library.sd_tints = self.sd_tints
        self._drop_portraits()

    def sd_tints_switch(self):
        """Whether SD Background Tints concerns this story: an SHS episode, with the SD Portraits add-on imported."""
        from .hd_twins import SD_ADDON
        library = getattr(self.session.resources, 'library', None)
        return (game_id(self.session.resources) == 'shs' and library is not None and hasattr(library, 'addon')
                and library.addon(SD_ADDON) is not None)

    def _drop_portraits(self):
        self.images.clear()
        cached = [DialogueRenderer.portrait, DialogueRenderer.hd_portrait, DialogueRenderer._portrait_parts,
                  DialogueRenderer.portrait_group, DialogueRenderer._window_portrait,
                  CharacterPickerRenderer.portrait, HdCharacterPickerRenderer.portrait]
        if HdWordRenderer is not None:
            cached.append(HdWordRenderer.portrait_image)
        for method in cached:
            method.cache_clear()
        # A phone keeps a settled line's layer (desktop_dialogue.REUSE_AT_REST), which names the line, not its pictures:
        # without this the line on screen kept its old portrait until the next (SD Portraits on the g54, 2026-11-25).
        renderer = self.__dict__.get('dialogue_renderer')
        if renderer is not None:
            renderer.cached_key = renderer._rest_drawn = None

    def _present(self):
        engine = self.session.engine
        held = self._scene_held_under_pause()       # (the captured scene covers the frame: nothing under it is drawn)
        hd_badge = None
        if (engine.scene_badge or self.badge_hd.leaving()) and not self.error and not held:
            try:
                if self.badge_hd.available():
                    hd_badge = self.badge_hd.draw(engine.scene_badge, engine.panel.theme)
                else:
                    self._draw_scene_badge(engine.scene_badge,
                                           previous_glyph=engine.text_history.initial('scene_badge'))
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Scene label rendering stopped: %s', error)
        # Confirmed against a real device: the corner alert doesn't fire
        # while the Faceplace panel itself is open -- the same content is
        # already visible there, so the redundant popup is suppressed.
        hd_alert = None
        if engine.faceplace_toast and not self.panels_open and not self.error and not held:
            try:
                if self.faceplace_alert.available():
                    hd_alert = self.faceplace_alert.draw(engine, engine.faceplace_toast)
                else:
                    self._draw_faceplace_toast(engine.faceplace_toast)
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Faceplace alert rendering stopped: %s', error)
        hd_pause = self.menu_open and self.pause_hd.available() and not self.error
        if self.menu_open and not hd_pause:
            self._draw_menu()
        self._sync_audio()
        width, height = self.window.get_size()
        # HD's frame is 384x512 layout units (an iPad's 768x1024 points at half
        # size). The 320x480 UI column sits in it bottom-anchored and centered,
        # 32 units in from each side, with a 32-unit band of background above
        # it; the background fills the whole frame and the bottom bar and gear
        # run to its edges. Measured from HD photos: the UI is ~3.9 px per
        # unit at 1500x2000 (this build used to fit it to the window height at
        # 4.17), with the bar's 24-unit strip exactly 24 units tall.
        # General's Aspect Ratio (frame_shape.py) keeps the frame's width and makes it taller: the column stays at the
        # bottom, the extra height above it. A screen drawn as a whole 3:4 picture (a minigame, the arena) sits at the
        # bottom too (picture_frame), so its own bar and gear are where the story's are; a card over the scene (the
        # pause menu, a notice) is centred (card_frame); the Faceplace alert's strip keeps to the top (alert_frame).
        # At 3:4 all four are the frame.
        units = self.frame_units()
        self._frame_width, self._frame_tall = units
        edge = (units[0] - 320) / 2                 # the frame's margin each side of the column: 32 units, 0 from 9:16
        usable = self.usable_size()[1]               # (above a phone's navigation bar: nav_height)
        scale = min(width / units[0], usable / units[1])
        self._present_scale = scale
        frame = pygame.Rect(0, 0, max(1, round(units[0] * scale)), max(1, round(units[1] * scale)))
        frame.center = (width // 2, usable // 2)
        # A whole 3:4 picture is as wide as the frame (narrower than HD's from 9:16, so a fifth smaller there); in Claire
        # Hart's 4:3 frame (wide_frame) it is as tall as the frame, centred across it.
        across = min(units[0], units[1] * 3 / 4)
        picture = pygame.Rect(0, 0, max(1, round(across * scale)), max(1, round(across * 4 / 3 * scale)))
        picture.x = (frame.width - picture.width) // 2
        self._frames = (frame, picture.move(frame.x, frame.bottom - picture.height),
                        picture.move(frame.x, frame.centery - picture.height // 2), picture.move(frame.x, frame.y))
        # Claire Hart's 4:3 frame draws the column's dialogue WIDE_DIALOGUE larger (the gear and bar as they are).
        zoom = self.column_zoom(units)
        target_size = (max(1, round(320 * scale * zoom)), max(1, round(480 * scale * zoom)))
        with frame_log.section('present'):
            # A screen with its own layer leaves the canvas empty: no pass, and nothing to blit.
            self._canvas_was_empty = self._canvas_empty()
            if self._canvas_was_empty:
                scaled = None
            elif self.canvas.get_size() == target_size:
                scaled = self.canvas
            else:
                scaled = pygame.transform.smoothscale(self.canvas, target_size)
        alpha, overlay, overlay_area = self.panel_alpha, self.panel_overlay, self.panel_overlay_area
        self.panel_alpha = self.panel_overlay = self.panel_overlay_area = None
        if scaled is not None and alpha is not None and alpha < 1:
            scaled = faded(scaled, round(255 * alpha))
        # The column also sits 5.5 units above the frame's bottom edge (box
        # top and bottom lines both measured 21.5 px lower than HD's at
        # 3.9 px per unit; the right border matched to a pixel).
        self.viewport = pygame.Rect(frame.x + round(edge * scale),
                                    frame.bottom - target_size[1] - round(UI_BOTTOM_INSET * scale), *target_size)
        if zoom != 1:
            # Enlarged about the top of the column's bar, so the bubbles keep their place above the (unenlarged) bar;
            # the column's top runs past the frame's, where nothing of a line is drawn.
            self.viewport.x = frame.centerx - target_size[0] // 2
            self.viewport.y += round(BAR_UNITS * (zoom - 1) * scale)
        self.bg_viewport = frame
        bg_size = frame.size
        with frame_log.section('backdrop'):
            backdrop = self._window_backdrop(self.window.get_size())
            # Only around the frame: the background layer starts by filling the frame itself.
            for area in window_margins((width, height), frame):
                if backdrop is not None:
                    self.window.blit(backdrop, area, area)
                else:
                    self.window.fill((8, 12, 20), area)
            nav = self.nav_height()
            if nav:
                # Under a phone's navigation bar, below the frame: the bar's own dark, as Android apps leave it.
                self.window.fill((20, 20, 24), pygame.Rect(0, height - nav, width, nav))
            self._draw_background_layer(bg_size, self.bg_viewport, held or self._frame_covered(alpha))
        under = getattr(self, 'under_layer', None)
        if under is not None:
            # A screen under the choice that covers the whole frame (New Rules' arena under its menu): a 3:4 picture at
            # the frame's bottom, or one of the frame's own shape over all of it (the X360 skin's: fills_frame).
            if self.__dict__.get('under_fills_frame'):
                self.window.blit(pygame.transform.smoothscale(under, frame.size), frame)
            else:
                self.window.blit(pygame.transform.smoothscale(under, self.picture_frame.size), self.picture_frame)
                self._draw_picture_band(backdrop, height)
        ui_layers = []
        if self.story_layer is not None:
            # Drawn at HD density and resampled once, straight to the window.
            layer = self.story_layer
            if self.story_centred:
                # A picture as wide as the frame and no taller (a storyboard: desktop_cutscene), centred; past the shape
                # its spec serves, black above and below it.
                tall = round(frame.width * layer.get_height() / layer.get_width())
                area = frame if abs(tall - frame.height) <= 1 else pygame.Rect(
                    frame.x, frame.centery - tall // 2, frame.width, tall)
                self._draw_bands(area)
            elif self.story_fills_frame:
                # A card drawn over the whole frame in its own shape (desktop_title: HD's 768 x 1024 at 3:4).
                area = frame
            elif self.story_below:
                # A game's canvas going on below HD's 3:4 to the frame's bottom, that 3:4 centred (desktop_x360_slot).
                tall = round(layer.get_height() * frame.width / layer.get_width())
                area = pygame.Rect(frame.x, frame.bottom - tall, frame.width, tall)
            elif layer.get_width() * FRAME_UNITS[1] == layer.get_height() * FRAME_UNITS[0] and self.story_over_scene:
                # HD's frame drawn over the scene (the look picker): at the story's scale with the column, its bottom
                # the frame's, cut by a narrower frame's sides; the scene shows above it.
                area = self._scene_card(0)
            elif layer.get_width() * FRAME_UNITS[1] == layer.get_height() * FRAME_UNITS[0]:
                # The whole 384x512-unit frame (HD's football): 3:4, at the bottom of a taller frame. A game drawn over
                # the scene (see-through: the BREW catch game, '11's and the X360's games) leaves the scene above it
                # as the background layer drew it, not the window's backdrop (owner, 2026-11-12).
                area = self.picture_frame
                if not (layer.get_masks()[3] and self.pending_background is not None and self.story_band is None):
                    self._draw_picture_band(backdrop, height)
            elif frame_wide(layer.get_size()):
                # A frame-wide layer (its column plus HD's 32-unit side margins), cut by a narrower frame's edges.
                margin = round(32 * scale)
                area = pygame.Rect(self.viewport.x - margin, self.viewport.y, self.viewport.width + 2 * margin,
                                   self.viewport.height)
            else:
                area = self.viewport
            if self.story_lift:
                area = area.move(0, -round(self.story_lift * scale))
            with frame_log.section('present'):
                # Already the area's size when the window is drawn at the story's own density (Android): no pass.
                layer = layer if layer.get_size() == area.size else pygame.transform.smoothscale(layer, area.size)
            if alpha is not None and alpha < 1:
                layer = faded(layer, round(255 * alpha))
            clip = self.window.get_clip()
            self.window.set_clip(frame.clip(clip))
            self.window.blit(layer, area)
            self.window.set_clip(clip)
            ui_layers.append((layer, area))
        if self.edge_layer is not None and not self.capture:
            # HD's bottom bar and gear run to the edges of its frame.
            edge_height = round(self.viewport.height * BAR_UNITS / 480 / zoom)
            edge_size = (self.bg_viewport.width, edge_height)
            # The layer is the same surface until the bar changes (bottom_bar_layer's cache).
            if self._edge_scaled[:2] != (self.edge_layer, edge_size):
                self._edge_scaled = (self.edge_layer, edge_size, pygame.transform.smoothscale(self.edge_layer, edge_size))
            self.window.blit(self._edge_scaled[2], (self.bg_viewport.x, self.bg_viewport.bottom - edge_height))
        if scaled is not None:
            self.window.blit(scaled, self.viewport)
            ui_layers.append((scaled, self.viewport))
        if overlay is not None and overlay.get_size() == target_size and overlay_area is not None:
            # (Already the column's size where the story is drawn at the window's density, Android: no resample.) Only
            # the part drawn on it (the choice renderer's overlay_area): the rest is clear.
            if overlay_area.width and overlay_area.height:
                at = self.viewport.move(0, -round(self.story_lift * scale))
                self.window.blit(overlay, (at.x + overlay_area.x, at.y + overlay_area.y), overlay_area)
        elif overlay is not None:
            self.window.blit(overlay if overlay.get_size() == target_size
                             else pygame.transform.smoothscale(overlay, target_size),
                             self.viewport.move(0, -round(self.story_lift * scale)))
        self._panel_handover(ui_layers)
        hd_frame = (self.__dict__.get('_frame_width', FRAME_UNITS[0]), self._frame_tall) == FRAME_UNITS
        alert_area = self._alert_area(frame, scale, hd_frame)
        self._panels_button_rect = None
        if self._panels_button_shown():
            self._draw_panels_button(alert_area)
        self._alert_tap_rect = None
        if hd_alert is not None:
            # HD's alert is a strip of the frame, cut by the frame's own edge: in another shape, at the story's scale,
            # against the frame's right edge and top as on HD's.
            if hd_frame:
                self.window.blit(pygame.transform.smoothscale(hd_alert, self.alert_frame.size), self.alert_frame)
            else:
                self._blit_part(hd_alert, alert_area, frame, self.ALERT_REGION)
            self._alert_tap_rect = self._alert_points(alert_area, self.ALERT_TAP)
        if hd_badge is not None:
            # The scene label's tab at HD's (15, 50) units: in another shape, at the story's scale, as far from the
            # frame's left edge, and centred in a taller frame as the narration it sits over is.
            if hd_frame:
                self.window.blit(pygame.transform.smoothscale(hd_badge, self.picture_frame.size), self.picture_frame)
            else:
                lift = round(self._badge_drop() * scale)
                self._blit_part(hd_badge, pygame.Rect(frame.x, frame.y + lift, round(FRAME_UNITS[0] * scale),
                                                      round(FRAME_UNITS[1] * scale)), frame, self.BADGE_REGION)
        if hd_pause:
            self._draw_hd_pause(frame)
        # A window raised from the side panels over the screen (the tree's "Locked", a Faceplace link's "Exit Game?") is
        # drawn over them, after them below (v1.1.1 check, 2026-11-22: it was drawn under them, so a phone, whose panels
        # go over the screen, showed nothing while the window waited for its answer).
        notice_over_panels = (self.notice_stack is not None and bool(self.notice_stack.stack)
                              and self.overlay_progress > 0)
        if self.notice_stack is not None and self.notice_stack.stack:
            if not notice_over_panels:
                self._draw_notice(frame, dim=not hd_pause)
        elif not hd_pause:
            self._tinted = None             # the next pause menu or notice tints the scene as it is then
        # Real device confirmed: panels occupy the window space *beside*
        # the game view -- not overlaid on top of it -- and render at real
        # window resolution instead of being funneled through self.canvas's
        # fixed budget (see desktop_panels.py's module docstring).
        #
        # Real device correction: these margins used to start at
        # self.viewport's own edge, but the background layer above is
        # deliberately drawn *wider* than that (bg_viewport, showing more
        # of HD's true 3:4 background beyond the narrower Android-authored
        # UI canvas) -- so a panel starting at self.viewport's edge covered
        # the outermost strip of that wider background instead of sitting
        # fully beside it. Margins now start at bg_viewport's own edge.
        zoom_mode = self._tree_zoom_mode()
        if zoom_mode is None:
            self.tree_zoom.close(instantly=True)
            self.tree_zoom.tab = self.tree_zoom.portrait_tab = None
        if zoom_mode is not None and self.tree_zoom.showing:
            try:
                with frame_log.section('panels'):
                    self._draw_tree_zoom(zoom_mode, width, height)
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Tree zoom rendering stopped: %s', error)
        elif self.overlay_progress > 0 and not self.error:
            try:
                with frame_log.section('panels'):
                    self._draw_panels_overlay()
                    self._draw_panel_focus()
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('Side panel rendering stopped: %s', error)
        elif (self.panels_open or self.panels_progress > 0) and not self.error:
            from .desktop_side_panels import PANEL as SIDE_PANEL
            self.side_panels.tree_shape = self.side_panels.wall_shape = SIDE_PANEL     # (beside the game: HD's column)
            left_margin = pygame.Rect(0, 0, self.bg_viewport.x, height)
            right_margin = pygame.Rect(self.bg_viewport.right, 0, width - self.bg_viewport.right, height)
            try:
                with frame_log.section('panels'):
                    if self.side_panels.available():
                        self.side_panels.warp_locked = not self.warp_unlocked
                        self.side_panels.draw(self.window, self.session, self.panels_progress, left_margin, right_margin)
                        if self.panel_keys:
                            if self.panel_focus is None:        # (after a warp: on the new current scene)
                                self._panel_focus_first(self._panel_targets())
                            self._draw_panel_focus()
                    else:
                        self.dtview_renderer.draw(self.window, self.session, self.panels_progress, left_margin)
                        self.faceplace_panel_renderer.draw(self.window, self.session, self.panels_progress,
                                                           right_margin)
            except (ContentError, pygame.error, OSError, ValueError) as error:
                self.error = str(error)
                logging.error('DTView/Faceplace panel rendering stopped: %s', error)
        if notice_over_panels:
            self._draw_notice(frame, dim=not hd_pause)
        if getattr(self, "notebook", None) is not None:
            try:
                self.notebook.draw(self.window, self.bg_viewport)     # (V120_PLAN.md I3: the journal's notebook, on top)
            except (ContentError, pygame.error, OSError, ValueError) as error:
                logging.warning('The notebook closed: %s', error)
                self.notebook = None
        if zoom_mode is not None and not self.capture:
            self.tree_zoom.draw_tab(self.window, self.tree_zoom.tab_rect(zoom_mode, self.bg_viewport))
            if zoom_mode == 'portrait':
                self.tree_zoom.draw_portrait_tab(self.window, self.tree_zoom.portrait_tab_rect(self.bg_viewport))
            else:
                self.tree_zoom.portrait_tab = None      # `SHSPZButton` is off the screen in landscape
        self._draw_arena_handover()
        self._draw_loading_handover()
        self._draw_transition()
        if self.fade:
            self._draw_fade()
        if not self.capture:
            with frame_log.section('flip'):
                pygame.display.flip()

    @property
    def tree_zoom(self):
        """HD's tree zoom tab and portrait zoom button (desktop_tree_zoom.py; exploration), made when first used."""
        zoom = self.__dict__.get('_tree_zoom')
        if zoom is None:
            zoom = self.__dict__['_tree_zoom'] = desktop_tree_zoom.TreeZoom()
        return zoom

    def _tree_zoom_mode(self):
        """Where HD's tree zoom tab is (desktop_tree_zoom.py): 'landscape' beside the open side panels, 'portrait' in
        an upright window without them, or None (switched off, no tree in this episode, the panels moving, an error)."""
        if not desktop_tree_zoom.ENABLED or self.error or not hasattr(self, 'bg_viewport'):
            return None
        if not self.session.engine.dt_view.enabled or not self.side_panels.available():
            return None                 # `setEnable:` follows the tree panels' own switch for the episode
        if self.panels_open and self.panels_progress >= 1:
            return 'landscape'
        if not self.panels_open and self.panels_progress <= 0:
            return desktop_tree_zoom.TreeZoom.mode(self.window.get_size(), False)
        return None

    def _draw_tree_zoom(self, mode, width, height):
        """The screen while the tree zoom is in or moving (desktop_tree_zoom.py has HD's numbers): the game drawn so
        far moves off as one, and the panels are drawn where the zoom has them now."""
        from .desktop_side_panels import PANEL
        zoom, panels = self.tree_zoom, self.side_panels
        a = zoom.amount
        s, left, top = zoom.screen(mode, self.bg_viewport)
        panels.warp_locked = not self.warp_unlocked
        game = self.window.copy()
        self.window.fill((0, 0, 0))
        if mode == 'landscape':
            self.window.blit(game, (round(desktop_tree_zoom.GAME_SHIFT * s * a), 0))
            wall = pygame.Rect(self.bg_viewport.right + round(desktop_tree_zoom.LANDSCAPE_WALL_SHIFT * s * a), 0,
                               width - self.bg_viewport.right, height)
            panels.draw_wall(self.window, self.session, 1.0, wall)
            column = round(PANEL[0] * height / PANEL[1])
            start, end = self.bg_viewport.x - column, (width - column) // 2
            panels.draw_tree(self.window, self.session, 1.0,
                             pygame.Rect(round(start + (end - start) * a), 0, column, height))
            return
        shut, zoomed = desktop_tree_zoom.PORTRAIT_TREE_Y
        w, h = desktop_tree_zoom.PORTRAIT_TREE
        middle = shut + (zoomed - shut) * a
        panels.tree_shape = desktop_tree_zoom.PORTRAIT_TREE
        try:
            panels.draw_tree(self.window, self.session, 1.0, pygame.Rect(
                round(left), round(top + (middle - h / 2) * s), round(w * s), round(h * s)))
        finally:
            panels.tree_shape = PANEL
        # `SHSEngine::onStart` adds the wall after the tree, so where they overlap the wall is on top. The game comes
        # last: it is brought to the front (`bringSubviewToFront:`).
        x, y, w, h = desktop_tree_zoom.PORTRAIT_WALL
        panels.draw_wall(self.window, self.session, 1.0,
                         pygame.Rect(round(left + x * s), round(top + y * s), round(w * s), round(h * s)))
        frame = self.bg_viewport
        rect = zoom.game_rect(frame)
        if rect.size == frame.size:
            self.window.blit(game, (rect.x - frame.x, rect.y - frame.y))
        else:
            source = frame.clip(game.get_rect())
            self.window.blit(pygame.transform.smoothscale(game.subsurface(source), rect.size), rect.topleft)

    def _tree_zoom_toggled(self):
        """`toggleDTZ`: zooming in during the story pauses it (`invokePauseMenu`, with its sound 8011); either way
        8017 plays. The pause menu is on the game, off the screen until the tree is put back."""
        if self.tree_zoom.zoomed:
            self.tree_drag = self.wall_drag = None
            self.tree_fling.stop()
            if not self.menu_open and self.session.pending is not None:
                self.open_pause()
        if hasattr(GAMES[game_id(self.session.resources)], 'TREE_ZOOM_SOUND'):
            self._ui_sound('TREE_ZOOM_SOUND')

    def _tree_zoom_pointer(self, event):
        """Input while the tree zoom tab is there: the tab toggles the zoom; zoomed, the tree (and the wall beside it in
        portrait) take the pointer and the game, off the screen, takes none. True when the event is used up."""
        result = self.tree_zoom.pointer(event, down=pygame.MOUSEBUTTONDOWN, up=pygame.MOUSEBUTTONUP)
        if result == 'toggled':
            self._tree_zoom_toggled()
        # `togglePZ` has no sound and no pause: the story carries on in the smaller game.
        result = result or self.tree_zoom.portrait_pointer(event, down=pygame.MOUSEBUTTONDOWN, up=pygame.MOUSEBUTTONUP)
        if result:
            return True
        if not self.tree_zoom.showing:
            return False
        if not self.tree_zoom.tree_showing:
            return self._portrait_zoom_pointer(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.tree_zoom.toggle()
            self._tree_zoom_toggled()
            return True
        pointer = event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION, pygame.MOUSEWHEEL)
        if not pointer or not self.tree_zoom.settled:
            return pointer
        return self._zoomed_panels_pointer(event)

    def _zoomed_panels_pointer(self, event):
        """A pointer event on the panels a zoom has uncovered. In portrait the wall lies over the tree's right end, so
        it comes first there. Always used up."""
        position = pygame.mouse.get_pos() if event.type == pygame.MOUSEWHEEL else event.pos
        wall = self.side_panels.wall_rect
        if not self.tree_drag and wall is not None and wall.collidepoint(position):
            self._wall_pointer(event)
            return True
        if self._tree_pointer(event) or self._wall_pointer(event):
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._tree_click(event.pos)
        return True

    def _portrait_zoom_pointer(self, event):
        """Input with only the portrait zoom in: what the shrunken game covers is the game's (False, and
        _portrait_game_event moves it), what it uncovers is the tree's and the wall's. A press stays with whichever got
        it. True when the event is used up."""
        zoom = self.tree_zoom
        pointer = event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION, pygame.MOUSEWHEEL)
        if not pointer:
            return False
        if zoom.game_down:
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                zoom.game_down = False
            return False
        if not zoom.settled:
            return True
        position = pygame.mouse.get_pos() if event.type == pygame.MOUSEWHEEL else event.pos
        if not (self.tree_drag or self.wall_drag) and zoom.game_rect(self.bg_viewport).collidepoint(position):
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                zoom.game_down = True
            return False
        return self._zoomed_panels_pointer(event)

    def _portrait_game_event(self, event):
        """A pointer event the shrunken game takes, at the same place on the game at full size."""
        zoom = self.tree_zoom
        if zoom.portrait_t <= 0 or not hasattr(event, 'pos'):
            return event
        return pygame.event.Event(event.type, {**event.dict, 'pos': zoom.to_game(self.bg_viewport, event.pos)})

    def _frame_covered(self, alpha):
        """Whether this frame's story layer hides all of the frame (the arena's): nothing under it needs drawing. Not with
        any alpha channel, which a `convert()`ed canvas has on a Mac and can hold at 0 (graphics.opaque)."""
        layer = self.story_layer
        if layer is None or not (alpha is None or alpha >= 1) or layer.get_masks()[3]:
            return False
        if self.story_fills_frame:
            return True             # an opaque canvas of the frame's own shape (a game in a taller frame) hides it all
        return (self.pending_background is None
                and layer.get_width() * FRAME_UNITS[1] == layer.get_height() * FRAME_UNITS[0])

    _background_cover = None        # what `_blit_art` last covered the whole frame with, opaquely
    _edge_units = 32                # the frame's margin each side of the column (_sync_story_scale)
    top_inset = 0.                  # the share of the window's height a phone's status bar covers (platforms/android.py)
    bottom_inset = 0.               # ...and its navigation or gesture bar, at the bottom
    pixels_per_point = None         # the screen's pixels a point (an iPad mini's 2), where the host knows it
    STRIP_PAD = 8                   # panel points kept under the close strip besides (owner, 2026-11-12: to be safe)
    _top_pad = 0.                   # units of the frame's top under it (_sync_story_scale)

    def _draw_background_layer(self, target_size, viewport, covered=False):
        """Composited directly at window resolution, under the UI canvas.

        self.canvas is left transparent where a background belongs (see
        render()) specifically so this can source from the background's own
        real pixel density in one resampling step, instead of that density
        being capped by self.canvas's fixed 480x720 size first and then
        resampled a second time to fit the window. A background asset wider
        than the 480px Android reference (HD content; confirmed exactly 2x
        in the one real case measured) is real extra detail, not something
        to discard before it reaches the screen.

        target_size/viewport cover a wider 3:4 area than the UI canvas's own
        2:3 footprint (see DEFAULT_WINDOW_SIZE): HD's real game view is a
        fixed 768x1024 regardless of orientation (confirmed from
        SHSViewController::setupLocalInterfaceOrientation:, see
        legacy/findings.md), so showing more background around the edges of
        the unchanged, Android-authored UI chrome is closer to HD's own
        proportions without needing HD's still-undeciphered chrome layout.
        """
        # The game view is black under its background: a scene with none (the Spirit Week and Series Finale intros
        # open before any is set, issue #8) or one still fading in shows black, not the window's backdrop.
        background = self.pending_background
        dsi = self._dsi_screen(background)
        if dsi is None and background is not None and background in SLICED_BACKDROPS:
            whole = WHOLE_BACKDROPS.get(background)
            if whole is not None and self.__dict__.get('_frame_width', FRAME_UNITS[0]) > FRAME_UNITS[0]:
                # Claire Hart's 4:3 frame: the whole scene, as Classic framed it, fitted to the frame, no pan.
                background, placement = whole, self._whole_placement(whole, target_size)
            else:
                placement = self._slice_placement(background, target_size)
        elif dsi is not None:
            # A DSi screen is the frame's own 3:4: it fills HD's frame, and covers a taller one centred, its sides cut
            # (owner, 2026-11-15); the speaker's side picks the screen rather than panning it.
            background, origin = dsi, self.pending_background_origin
            self.pending_background_origin = None
            try:
                placement = self._background_placement(background, target_size)
            finally:
                self.pending_background_origin = origin
        else:
            placement = None if background is None else self._background_placement(background, target_size)
        change = self._location_change(background, placement)
        # What is under an opaque picture that filled the frame last frame and does again needn't be drawn.
        hidden = (change is None and self.pending_background_alpha >= 255 and placement is not None
                  and self._background_cover == (id(background), tuple(placement), tuple(viewport)))
        if not covered and not hidden:
            # shshd-runtime: a translated episode may carry its own picture for that (profile TRANSLATED_FRAME_BACKDROP).
            if placement is not None and background.get_width() >= 2 * background.get_height():
                # A location strip: where it is in the frame, as frame units from the top (the backdrop's bars hug it).
                unit = target_size[1] / self.__dict__.get('_frame_tall', FRAME_UNITS[1])
                self._strip_units = (placement[1] / unit, (placement[1] + placement[3]) / unit)
            frame_backdrop = self._frame_backdrop(viewport.size)
            # An opaque backdrop of the frame's size covers every pixel the black would: that fill was 3.3 ms of every
            # translated episode's frame on a phone (g54, 2026-11-17).
            if frame_backdrop is None or not _covers(frame_backdrop, viewport.size):
                self.window.fill((0, 0, 0), viewport)
            if frame_backdrop is not None:
                self.window.blit(frame_backdrop, viewport)
        self._background_cover = None
        if placement is not None:
            if change is not None and change['from'] is not None:
                placement = tuple(a + (b - a) * change['p'] for a, b in zip(change['from'], placement))
            self._blit_art(background, placement, target_size, viewport, self.pending_background_alpha)
        old_at = placement or change['from'] or change.get('at') if change is not None else None
        if change is not None and change['old'] is not None and change['p'] < 1 and old_at is not None:
            # The outgoing picture, in the same (animated) layer, fading out over the incoming one; where the new one
            # went away mid-fade (the pause menu over a scene change, g54 2026-12-17), where it was.
            alpha = (self.pending_background_alpha if placement is not None else 255) * (1 - change['p'])
            self._blit_art(change['old'], old_at, target_size, viewport, alpha, cache=False)

    def _frame_backdrop(self, size):
        """The playing episode's picture for the whole frame, scaled to `size`, or None for black: the resource its
        pack names in the game profile's TRANSLATED_FRAME_BACKDROP (New Rules' UI backdrop for its translations,
        whose 3:1 location strips leave bands above and below), when the episode carries it. A pack may have another for
        the speaker's box colour (TRANSLATED_THEME_BACKDROP: BREW's panel is pink behind a pink box)."""
        resources = self.session.resources
        record = getattr(resources, 'record', None) or {}
        game = GAMES.get(self.session.engine.game_key)
        asset_id = pack_setting(resources, 'TRANSLATED_FRAME_BACKDROP')
        exists = getattr(resources, 'exists', None)
        if asset_id is None or exists is None or not exists(asset_id):
            return None
        engine = self.session.engine
        theme = engine.panel.theme
        picker, pending = engine.character_picker, self.session.pending
        if picker is not None and pending is not None and pending.name == 'character_picker' and picker.characters:
            # On a portrait picker it follows the highlighted portrait: a boy's blue, a girl's pink (owner, 2026-11-07).
            theme = engine.numbers.get(engine.number_key(picker.characters[picker.selected], 651), 0)
        elif pending is not None and pending.name == 'choice':
            # On a choice it follows the choice's own box (desktop_choice: its character's theme), not the last line's
            # speaker: the player's choices are blue after a girl's pink line (owner, 2026-11-09).
            theme = engine.numbers.get(engine.number_key((pending.details or {}).get('character_id', -1), 651), 0)
        themed = (pack_setting(resources, 'TRANSLATED_THEME_BACKDROP', {}) or {}).get(theme)
        if themed is not None and exists(themed):
            asset_id = themed
        tall = self.__dict__.get('_frame_tall', FRAME_UNITS[1])
        strip = (None if (self.__dict__.get('_frame_width', FRAME_UNITS[0]), tall) == FRAME_UNITS
                 else self._backdrop_strip(tall))
        key = (id(resources), size, getattr(getattr(resources, 'library', None), 'java_look', False),
               strip and tuple(round(v, 1) for part in strip for v in part))
        if self._frame_backdrop_cache[0] != key:
            self._frame_backdrop_cache = (key, {})      # (the surfaces of this episode at this size: one per colour)
        surfaces = self._frame_backdrop_cache[1]
        if asset_id not in surfaces:
            image = self._image(asset_id)
            if image is None:
                surfaces[asset_id] = None
            elif pack_setting(resources, 'FRAME_BACKDROP_FILLS') and backdrop_fit.is_photo(image):
                # An add-on's photo (its manifest's frame_backdrop, no pattern to repeat): it covers the frame, its shape
                # kept, at 3:4 and taller alike (owner, 2026-11-27: repeated rows streaked round an unsliced scene, and
                # 3:4 squashed it). Claire Hart's and the translators' panels keep the ways below.
                surfaces[asset_id] = backdrop_fit.cover(image.convert_alpha(), size)
            elif strip is None:
                surfaces[asset_id] = pygame.transform.smoothscale(image, size)      # the 3:4 frame, as always
            else:
                # Taller (General's Aspect Ratio): lengthened so its bars stay round the strip (backdrop_fit.py).
                k = image.get_width() / FRAME_UNITS[0]                          # source pixels per frame unit
                (top, bottom), (new_top, new_bottom) = strip
                long = backdrop_fit.lengthen(image.convert_alpha(), (top * k, bottom * k), (new_top * k, new_bottom * k),
                                             round(tall * k))
                # A frame narrower than HD's (from 9:16) shows the middle of it, cut at the sides as the strip is.
                wide = self.__dict__.get('_frame_width', FRAME_UNITS[0])
                cut = round((FRAME_UNITS[0] - wide) / 2 * k)
                if cut > 0:
                    long = long.subsurface((cut, 0, long.get_width() - 2 * cut, long.get_height()))
                surfaces[asset_id] = pygame.transform.smoothscale(long, size)
            # An opaque backdrop is drawn as one, without blending: in a taller frame it shows round the strip every
            # frame, and a frame-sized alpha blit cost about 20 ms on a PC (the BREW catch game, 2026-11-12). HD's own
            # frame only when wholly opaque, so its pixels stay as they were.
            found = surfaces[asset_id]
            if found is not None and opaque_enough(found, OPAQUE_ENOUGH if strip is not None else 255):
                surfaces[asset_id] = found.convert()
        return surfaces[asset_id]

    # Where a location strip sits in the 3:4 frame, in frame units from its top (DialogueRenderer.background_origin's
    # y 180 less HD_BG_SHIFT's 20.5, 32 in, half the strip's 160 units either side): the backdrops' bars hug it.
    STRIP_AT_3_4 = (111.5, 271.5)

    def _backdrop_strip(self, tall):
        """The strip's rows in frame units, ((top, bottom) in the 3:4 frame, (top, bottom) in this one): where this
        frame's strip was drawn (`_strip_units`), else where `_shaped_placement` puts one (above the column, risen by
        STRIP_RISE of the added height)."""
        lift = tall - 480 - 32 - (tall - FRAME_UNITS[1]) * self.STRIP_RISE      # below HD's place
        now = self.__dict__.get('_strip_units') or (self.STRIP_AT_3_4[0] + lift, self.STRIP_AT_3_4[1] + lift)
        return self.STRIP_AT_3_4, now

    # `GameModel::setLocationImageID` changes the location layer's contents and bounds with Core Animation's implicit
    # actions on, so a new scene picture crossfades in (0.25 s); `SHSUIChapterScreen::animate` turns the actions off
    # around its own picture (`[CATransaction begin]`, `setValue:forKey:`, `commit`), and its `internalTransitionOff`
    # puts the layer's scale and position back implicitly, so the card's picture glides into the scene's framing as
    # the next picture fades in (CoD 1.4.7 000408f0, SHS HD 0004b37c). Duration: Core Animation's default 0.25 s
    # (`animateLocationLayer` returns 0.25 too); the curve is measured, not in the binaries: lighttouch recordings of
    # Cause of Death fit the default ease best (findings, 2026-10-23).
    LOCATION_CHANGE_MS = 250

    def _location_change(self, background, placement):
        """The location layer's implicit animation this frame: None, or {'p': eased progress, 'old': the outgoing
        picture or None, 'from': the outgoing placement to glide from, or None, 'at': where the outgoing picture was}."""
        action = self.session.pending
        card = action is not None and action.name == 'presentation'
        previous, now = self.location_shown, pygame.time.get_ticks()
        self.location_shown = (background, placement, card) if background is not None else previous
        animated = (self.dialogue_renderer.has_hd_bundle() or self.dialogue_renderer.game_id() == 'cod'
                    or self._dsi_shown(background) or self._dsi_shown(previous[0] if previous else None))
        if (background is None and previous is not None and previous[0] is not None and animated
                and action is not None and action.name == 'message_panel'):
            # CoD's message panel stands on black: the owner's recording (60 fps) shows the scene picture fading out
            # in about 0.2 s as the panel appears, read here as the same implicit animation clearing the layer.
            # Whether a picture after the panel fades back in is unrecorded; it cuts in.
            self.location_changing = dict(since=now, old=previous[0], start=previous[1], at=previous[1])
            self.location_shown = None
            return self._location_progress(now)
        if background is None or previous is None or not animated or card:
            if card:
                self.location_changing = None        # the card sets its picture with the actions off
            return self._location_progress(now)
        old, old_placement, old_card = previous
        if old_card or old is not background:
            self.location_changing = dict(since=now, old=None if old is background else old,
                                          start=old_placement if old_card else None, at=old_placement)
        return self._location_progress(now)

    # CoD's message panel replaces a dialogue panel at once, while the dialogue's name, text, portrait and button fade
    # out over it (owner's recording, 60 fps: the panel's body is opaque in the first changed frame; the old lines
    # are gone within about 0.2 s). Timed like the location layer's fade. Unmodelled: the panel's title fading in.
    HANDOVER_MS = LOCATION_CHANGE_MS

    def _panel_handover(self, layers):
        """Remember a dialogue frame's UI layers; over CoD's message panel that follows one, draw them fading out."""
        action, now = self.session.pending, pygame.time.get_ticks()
        name = action.name if action is not None else None
        if name == 'dialogue':
            self.ui_layers, self.ui_handover = (action, layers), None
            return
        previous, self.ui_layers = self.ui_layers, None
        if (name == 'message_panel' and previous is not None and previous[0] is not action
                and self.dialogue_renderer.game_id() == 'cod'):
            self.ui_handover = dict(since=now, action=action, layers=previous[1])
        handover = self.ui_handover
        if handover is None or handover['action'] is not action:
            self.ui_handover = None
            return
        t = (now - handover['since']) / self.HANDOVER_MS
        if t >= 1 or ui_motion.reduced():          # (Limited Animations: gone at once)
            self.ui_handover = None
            return
        alpha = round(255 * (1 - default_ease(max(0., t))))
        for layer, area in handover['layers']:
            self.window.blit(faded(layer, alpha), area)

    def _location_progress(self, now):
        change = self.location_changing
        if change is None:
            return None
        t = (now - change['since']) / self.LOCATION_CHANGE_MS
        if t >= 1 or ui_motion.reduced():          # (Limited Animations: the new picture at once)
            self.location_changing = None
            return None
        return dict(p=default_ease(max(0., t)), old=change['old'], at=change.get('at'), **{'from': change['start']})

    def _leash_scene(self, renderer, action, engine):
        """For the leash game's cast (B1): its background, and where that whole picture lies this frame in the game's
        canvas, as the background layer will draw it (_background_placement: the pound's pan, and its size in a taller
        frame), so the cast stands on it wherever it is. The canvas is 768 wide and ends at the frame's bottom."""
        background = action.details.get('background_id', engine.panel.background_id)
        renderer.background_id, renderer.scene_placement = background, None
        image = self.dialogue_renderer.image(background)
        if image is None:
            return
        self.pending_background_origin = self.dialogue_renderer.background_origin(image, engine)
        wide, tall = self.__dict__.get('_frame_width', FRAME_UNITS[0]), self.__dict__.get('_frame_tall', FRAME_UNITS[1])
        height = 768 * tall / wide                      # the whole frame, in the canvas's pixels (768 wide)
        x, y, w, h = self._background_placement(image, (768, height))
        renderer.scene_placement = (x, y - (height - renderer.canvas_size()[1]), w, h)

    def _practice_scene_zoom(self):
        """J for the story's own screens on one of Monday Planner's Diss Practice round backgrounds (the practice's skip
        prompt, the lines after it, whether it was played or skipped): the game's scene, so the picture never shows more
        height than 3:4 does (round 1's render streaks; owner, 2026-11-16). 1 elsewhere; the game itself sets it from its
        renderer."""
        renderer = self.__dict__.get('x360_diss_renderer')
        record = getattr(self.session.resources, 'record', None) or {}
        if (renderer is None or (record.get('pack_id'), record.get('episode_id')) != X360_ROUND_EPISODE
                or self.session.engine.panel.background_id not in X360_ROUND_BACKGROUNDS):
            return 1.
        return renderer.scene_zoom

    def _background_placement(self, background, target_size):
        """Where the whole picture lies, (x, y, width, height) in target pixels from the frame's top-left: the
        location layer's bounds as scaled and positioned on screen."""
        bw, bh = background.get_size()
        tw, th = target_size
        # General's Aspect Ratio (frame_shape.py): the frame is `wide` x `tall` units, HD's 384 x 512 at 3:4.
        wide = self.__dict__.get('_frame_width', FRAME_UNITS[0])
        tall = self.__dict__.get('_frame_tall', FRAME_UNITS[1])
        zoom = self.__dict__.get('scene_zoom', 1.)
        if zoom > 1 and (wide, tall) != FRAME_UNITS and self.pending_background_origin not in (None, 'cover'):
            # A scene drawn as at 3:4 and scaled to the frame's height about its left edge (Diss Practice: its
            # renderer's scene_zoom, Josh scaled with it): where 3:4 puts the picture in a frame this wide, times J.
            self._frame_width, self._frame_tall = FRAME_UNITS
            try:
                x, y, w, h = self._background_placement(background, (tw, th / zoom))
            finally:
                self._frame_width, self._frame_tall = wide, tall
            return x * zoom, y * zoom, w * zoom, h * zoom
        if (wide, tall) != FRAME_UNITS and self.pending_background_origin is not None:
            return self._shaped_placement(background, target_size, wide, tall)
        if self.pending_background_origin is None:
            if (wide, tall) == FRAME_UNITS:
                return (0., 0., float(tw), float(th))
            # Stretched to the 3:4 frame as before; another shape takes the picture scaled evenly until it covers,
            # centred (a 2:3 picture shows whole at 2:3).
            k = max(tw / bw, th / bh)
            return ((tw - bw * k) / 2, (th - bh * k) / 2, bw * k, bh * k)
        if self.pending_background_origin == 'cover':
            # Cause of Death's chapter card: its iPhone screen shows the whole picture fitted to the 320x480 column;
            # here it is scaled evenly until it covers the 3:4 frame, centred where the column's centre is (owner:
            # no dead space, as SHS fills the frame -- without the stretch SHS HD's own card applies).
            centre = 26.5 + 240                                  # the column's centre, frame units from the top
            k = min(bw / 384, bh / (2 * centre), bh / (2 * (512 - centre)))   # art pixels per frame unit
            crop = pygame.Rect(round(bw / 2 - 192 * k), round(bh / 2 - centre * k), round(384 * k), round(512 * k))
            sx, sy = tw / crop.width, th / crop.height
            return (-crop.x * sx, -crop.y * sy, bw * sx, bh * sy)
        else:
            cx, cy = self.pending_background_origin
            # In HD's frame the art sits 48 units further right and 20.5
            # higher than its Android focal point implies: feature-matched
            # against two HD photos of the same hall (the portrait one and the
            # landscape IMG_0069 both gave dx=-188, dy=80 px at 1500x2000,
            # i.e. this build's image lay that far left and down). Measured
            # for the dialogue scene; assumed constant for other screens.
            bg_scale = bw / 480
            # Cause of Death draws its scenes the way SHS draws its SD backgrounds in the HD frame (owner's choice,
            # 2026-10-14): the 480x720 art panned with the speaker so the frame is always covered. Its own iPhone
            # screen shows the art 1 px per point from the plain focal point (IMG_0483), which leaves the 3:4
            # frame's margins past the art's edge.
            if self._location_pans(cy):
                # HD pans the location layer by speaker (location_pan.py): its center is `x` points from
                # the frame's left edge, i.e. x / 2 - 32 in this crop's UI units. The pan takes the art's width in
                # HD points: 960 for a 480-pixel picture as for its 960-pixel HD twin.
                x = self.location_pan.x(self.session.engine.panel.location_align, bw / bg_scale * 2,
                                        pygame.time.get_ticks())
                cx = x / 2 - 32
            else:
                cx += HD_BG_SHIFT[0]
            cy += HD_BG_SHIFT[1]
            # Frame coordinates (see _present): the frame's top-left is UI
            # (-32, -32) as far as this crop is concerned -- the 5.5-unit inset
            # of the UI column was measured against the same photos after the
            # background, so it moves the column, not the background. The image
            # is drawn 1 px per unit (HD: 2) centered on (cx, cy) in that
            # space, so crop exactly the frame's window out of it.
            window = pygame.Rect(round(bw / 2 + (-32 - cx) * bg_scale), round(bh / 2 + (-32 - cy) * bg_scale),
                                 round(384 * bg_scale), round(512 * bg_scale))
            sx, sy = tw / window.width, th / window.height
            return (-window.x * sx, -window.y * sy, bw * sx, bh * sy)

    @staticmethod
    def _whole_placement(background, target_size):
        """Where a whole 4:3 scene lies in Claire Hart's 4:3 frame, (x, y, width, height) in target pixels: covering it,
        centred (the same shape, so exactly the frame)."""
        bw, bh = background.get_size()
        tw, th = target_size
        k = max(tw / bw, th / bh)
        return (tw - bw * k) / 2, (th - bh * k) / 2, bw * k, bh * k

    def _slice_placement(self, background, target_size):
        """Where a sliced scene lies (SLICED_BACKDROPS), (x, y, width, height) in target pixels: as tall as the frame (or
        wide, in a frame too wide for it), centred upright, panned across as CoD's scenes are, flush left for a speaker on
        the left, flush right for one on the right, narration leaving it where it was (location_pan.py, 0.25 s)."""
        bw, bh = background.get_size()
        tw, th = target_size
        k = max(th / bh, tw / bw)
        width, height = bw * k, bh * k
        centre = self.location_pan.x(self.session.engine.panel.location_align, width, pygame.time.get_ticks(), frame=tw)
        return centre - width / 2, (th - height) / 2, width, height

    def _location_pans(self, cy):
        """Whether the location layer pans by speaker (location_pan.py): a dialogue scene's picture (focal y 180)
        with HD's art, and every Cause of Death scene."""
        return cy == 180 and (self.dialogue_renderer.has_hd_bundle() or self.dialogue_renderer.game_id() == 'cod')

    # How far a strip (New Rules, BREW) rises in a frame taller than HD's: by this share of the added height (the
    # owner's pick B, 2026-11-11).
    STRIP_RISE = .5
    # How much larger the Faceplace alert is drawn in a frame the column's width (a phone) than at HD's scale.
    ALERT_ZOOM = 1.5
    BOX_TOP = 60
    ALERT_TOP = 3                   # units its card keeps below such a frame's top, or its status bar

    def _shaped_placement(self, background, target_size, wide, tall):
        """`_background_placement` in a frame of another shape than HD's 3:4 (General's Aspect Ratio), `wide` x `tall`
        units with the column at its bottom, centred: (x, y, width, height) in target pixels.

        A location picture (480 units wide, 720 tall: one that covers HD's frame) is shown
        - at 2:3 (384 wide) whole: scaled to the frame, nothing panned (owner, 2026-11-11);
        - from 9:16 (the column's 320 wide) as SD SHS and Cause of Death show it on an iPhone's screen, one art unit a
          unit about SD's own focal point, panned by speaker as HD pans; past its height (Fit Screen past 9:20)
          enlarged to the frame's height;
        - in between, at a scale between the two;
        always covering the frame, sliding down or across rather than leave an edge. HD's focal shift (HD_BG_SHIFT,
        measured in its frame) fades out towards SD's layout. A strip (New Rules, BREW) keeps its size and rises with
        the frame (STRIP_RISE); its frame backdrop shows round it (_frame_backdrop). Cause of Death's chapter card
        (`cover`) covers the frame about the column's centre."""
        bw, bh = background.get_size()
        tw, th = target_size
        unit_x, unit_y = tw / wide, th / tall              # target pixels per frame unit
        if self.pending_background_origin == 'cover':
            centre = tall - FRAME_UNITS[1] + 26.5 + 240     # the column's centre, as far from the bottom as in HD's
            k = max(wide / bw, centre * 2 / bh, (tall - centre) * 2 / bh)      # frame units per art pixel
            return ((wide - bw * k) / 2 * unit_x, (centre - bh * k / 2) * unit_y, bw * k * unit_x, bh * k * unit_y)
        cx, cy = self.pending_background_origin
        bg_scale = bw / 480                                 # art pixels per art unit (the picture is 480 units wide)
        high = bh / bg_scale
        side = (wide - 320) / 2                             # the frame's margin each side of the column
        top = tall - 480                                    # the column's top as the background counts it (HD: 32)
        between = (FRAME_UNITS[0] - wide) / (FRAME_UNITS[0] - 320)      # 0 at HD's width, 1 at the column's
        shift_x, shift_y = HD_BG_SHIFT[0] * (1 - between), HD_BG_SHIFT[1] * (1 - between)
        pans = self._location_pans(cy)
        picture = cy + HD_BG_SHIFT[1] + 32 - high / 2 <= 0 and cy + HD_BG_SHIFT[1] + 32 + high / 2 >= FRAME_UNITS[1]
        if picture:
            whole = max(wide / 480, tall / high)            # the picture fitted to the frame (2:3: exactly)
            scale = max(whole + (1 - whole) * between, wide / 480, tall / high)
            width, height = 480 * scale, high * scale
            ay = min(max(top + cy + shift_y, tall - height / 2), height / 2)
        else:
            width, height = 480., high
            # (HD's own offset from the column kept: the strip's place was chosen in HD's frame.)
            ay = top + cy + HD_BG_SHIFT[1] - (tall - FRAME_UNITS[1]) * self.STRIP_RISE
        if pans:
            ax = self.location_pan.x(self.session.engine.panel.location_align, width * 2, pygame.time.get_ticks(),
                                     wide * 2) / 2
        else:
            ax = side + cx + shift_x
        if picture:
            ax = min(max(ax, wide - width / 2), width / 2)
        return ((ax - width / 2) * unit_x, (ay - height / 2) * unit_y, width * unit_x, height * unit_y)

    def _blit_art(self, background, placement, target_size, viewport, alpha, *, cache=True):
        """Draw `background` laid over `placement` (see _background_placement), clipped to the frame. Where the
        picture does not reach the frame's edge (Cause of Death's art is exactly its screen wide, so the frame's side
        margins can reach past it), the art keeps its scale and the rest stays uncovered."""
        background = self._dimmed(background)     # (Claire Hart's translations: Dim Backdrops)
        bw, bh = background.get_size()
        x, y, w, h = placement
        tw, th = target_size
        left, top, right, bottom = max(0., x), max(0., y), min(float(tw), x + w), min(float(th), y + h)
        if right - left < 1 or bottom - top < 1:
            return
        if (x, y, w, h) == (0, 0, tw, th):
            crop, area = None, viewport
        else:
            kx, ky = bw / w, bh / h                              # art pixels per target pixel
            crop = pygame.Rect(round((left - x) * kx), round((top - y) * ky),
                               round((right - left) * kx), round((bottom - top) * ky)).clip(background.get_rect())
            if crop.width <= 0 or crop.height <= 0:
                return
            area = pygame.Rect(viewport.x + round(left), viewport.y + round(top),
                               round(right - left), round(bottom - top))
        key = (id(background), None if crop is None else tuple(crop), area.size)
        shaped = (self.__dict__.get('_frame_width', FRAME_UNITS[0]),
                  self.__dict__.get('_frame_tall', FRAME_UNITS[1])) != FRAME_UNITS
        whole = self._whole_art(background, placement, area, left - x, top - y) if shaped and crop is not None else None
        if whole is not None:
            scaled_bg = whole
            key = None
        # Between two frames of the same scene only the location pan and the implicit animations above change this
        # layer -- each settles after 0.25s -- so a frame whose key matches the last one reuses that scaled surface
        # instead of smoothscaling the same pixels again. Alpha is set fresh every time regardless (never left over
        # from a cache hit): a mid-transition frame's lowered alpha must not stick to a later, fully-opaque one
        # reusing the same cached surface.
        cached_key, cached_surface = self._background_layer_cache or (None, None)
        if whole is not None:
            pass
        elif cache and key == cached_key:
            scaled_bg = cached_surface
        else:
            source = background if crop is None else background.subsurface(crop)
            if (bw >= 2 * bh and shaped) or self._sharp_art(background):
                # A strip (New Rules, BREW: pixel art the translators enlarged with nearest-neighbour) outside HD's
                # frame: pixel-perfect, its pixels kept square-edged (owner, 2026-11-11). So is a DSi screen with
                # "DSi Pixels: Sharp".
                scaled_bg = pygame.transform.scale(source, area.size)
            else:
                scaled_bg = pygame.transform.smoothscale(source, area.size)
            if opaque_enough(scaled_bg):     # smoothscale leaves an opaque picture at 253 or 254
                scaled_bg = scaled_bg.convert()
            if cache:
                self._background_layer_cache = (key, scaled_bg)
        if scaled_bg.get_masks()[3]:
            scaled_bg = faded(scaled_bg, round(alpha))
        elif alpha < 255:
            scaled_bg = faded(scaled_bg.copy(), round(alpha))
        else:
            # Never given a whole-surface alpha, even 255: that takes a blit from about 1 ms to 33 on a phone.
            if cache and area == viewport:
                self._background_cover = (id(background), tuple(placement), tuple(viewport))
        self.window.blit(scaled_bg, area)

    WHOLE_ART_LIMIT = 3     # a whole picture is scaled for _whole_art only up to this many times the frame's pixels

    def _whole_art(self, background, placement, area, dx, dy):
        """shshd-runtime (a frame of another shape than HD's): the part of `background` laid over `placement` that
        `area` shows (`dx`, `dy` target pixels into the picture), cut from the whole picture scaled once (two kept:
        a crossfade's old and new). A location pan then moves a window over it each frame instead of scaling a new
        crop: at 1080 x 2400 that was 13 ms a frame on a PC and the most of a line change on a phone. None when the
        picture would be too large to keep (WHOLE_ART_LIMIT) or rounds smaller than `area` (_blit_art crops then).
        HD's own 3:4 frame never comes here, so it stays as it was."""
        size = round(placement[2]), round(placement[3])
        if (size[0] < area.width or size[1] < area.height
                or size[0] * size[1] > self.WHOLE_ART_LIMIT * area.width * area.height):
            return None
        bw, bh = background.get_size()
        key = id(background), size
        wholes = self.__dict__.setdefault('_whole_arts', OrderedDict())
        scaled = wholes.get(key)
        if scaled is None or scaled[0] is not background:
            if bw >= 2 * bh or self._sharp_art(background):
                image = pygame.transform.scale(background, size)        # a strip: pixel-perfect (see _blit_art)
            else:
                image = pygame.transform.smoothscale(background, size)
            if opaque_enough(image):
                image = image.convert()
            scaled = wholes[key] = background, image
            while len(wholes) > 2:
                wholes.popitem(last=False)
        wholes.move_to_end(key)
        image = scaled[1]
        x = min(max(0, round(dx)), size[0] - area.width)
        y = min(max(0, round(dy)), size[1] - area.height)
        return image.subsurface((x, y, *area.size))

    def _draw_scene_badge(self, badge, *, previous_glyph=-1):
        layer = self.dialogue_renderer.frame(204 if badge.blue else 236, 13).copy()
        icon = self._chrome_image(badge.asset_id)
        if icon is not None:
            layer.blit(icon, icon.get_rect(center=(38, 30)))  # Layout 67 node 2.
        color = (69, 107, 176) if badge.text == 'Free Time' else (223, 163, 52)
        name = 'ArialRoundedMTBold16'
        if getattr(self.story_text.font(name), 'cap_height', None) is not None:
            name = 'ArialMT14'
            region = self.session.resources.dialogue_layout().bank.rectangle(67, 3)
            text, (x, y), scale = outline_badge_text(badge.text, self.story_text.font(name), region, color)
        else:
            text = self.story_text.layout(name, badge.text, 110, TextStyle(14, 1, color),
                                          previous_glyph=previous_glyph)
            x, y, scale = badge.text_origin
        self.story_text.draw_layout(layer, name, text, x, y, scale=scale)
        # 200ms MoveTo from x=-width/2 to center x=100. Ad-free top inset=10.
        left = -171 + (100 + 171 / 2) * badge.elapsed_ms / 200
        self.canvas.blit(pygame.transform.smoothscale(layer, (257, 90)), (round(left * 1.5), 15))

    def _draw_faceplace_toast(self, toast):
        """Corner alert for a newly-arrived Faceplace post: a card reading
        "faceplace alert", the poster's portrait + name + message text,
        persisting until explicitly dismissed -- confirmed from a real HD
        gameplay screenshot and real-device testing (see
        dtview_faceplace.FaceplaceToast), not decompiled; no method matching
        an alert/toast/badge exists anywhere in SHSFSView or
        SHSViewController's own symbol tables (checked exhaustively). Card
        size/colors/exact wording are a best-effort visual match to that
        screenshot, not a recovered native layout constant.
        """
        message = toast.message
        width, margin, padding = 220, 12, 10
        header_h, portrait_size = 26, 44
        name = (self.session.engine.character_names.get(message.from_id, '')
                if message.from_id >= 0 else '')
        text_x = padding + (portrait_size + padding if name else 0)
        text_width = width - padding * 2 - (portrait_size + padding if name else 0)
        # The name leads the message text as one flowing paragraph (e.g.
        # "Beth is remembering..."), not its own line -- matching the real
        # reference screenshot.
        combined = f'{name} {message.text}' if name else message.text
        lines = self._lines(combined, self.small, text_width)
        text_block_h = (self.small.get_linesize() + 3) * len(lines)
        body_h = padding * 2 + max(portrait_size if name else 0, text_block_h)
        layer = pygame.Surface((width, header_h + body_h), pygame.SRCALPHA)
        header_color, border_color = (59, 89, 152), (120, 150, 210)
        pygame.draw.rect(layer, header_color, (0, 0, width, header_h), border_top_left_radius=8,
                         border_top_right_radius=8)
        layer.blit(self.small.render('faceplace alert', True, (255, 255, 255)), (padding, 5))
        pygame.draw.rect(layer, (255, 255, 255), (0, header_h, width, body_h))
        if name:
            portrait = self._faceplace_toast_portrait(message.from_id, message.expression)
            if portrait is not None:
                layer.blit(portrait, (padding, header_h + padding))
        y = header_h + padding
        for index, line in enumerate(lines):
            if index == 0 and name and line.startswith(name):
                name_surface = self.small.render(name, True, (41, 104, 221))
                layer.blit(name_surface, (text_x, y))
                rest = line[len(name):]
                if rest:
                    layer.blit(self.small.render(rest, True, (30, 30, 30)), (text_x + name_surface.get_width(), y))
            else:
                layer.blit(self.small.render(line, True, (30, 30, 30)), (text_x, y))
            y += self.small.get_linesize() + 3
        pygame.draw.rect(layer, border_color, (0, 0, width, header_h + body_h), 2,
                         border_top_left_radius=8, border_top_right_radius=8,
                         border_bottom_left_radius=8, border_bottom_right_radius=8)
        enter = ui_motion.settled(toast.enter_progress)        # (Limited Animations: in place at once)
        layer = faded(layer, round(255 * enter))
        slide = round(16 * (1 - enter))
        self.canvas.blit(layer, (SIZE[0] - width - margin, margin - slide))

    def _faceplace_toast_portrait(self, character_id, expression):
        variants = self.session.engine.character_art_variants.get(character_id)
        if not variants:
            return None
        image = self.dialogue_renderer.portrait(variants[max(0, expression) % len(variants)], False)
        if image is None:
            return None
        size = 44
        scale = min(size / image.get_width(), size / image.get_height())
        return pygame.transform.smoothscale(image, (round(image.get_width() * scale), round(image.get_height() * scale)))

    def _draw_menu(self):
        if self.pause_renderer is None:
            self.pause_renderer = PauseRenderer(self.session.resources.library,
                                                 self.story_text, self.dialogue_renderer)
        buttons = self.pause_renderer.draw(self.canvas, application=self.on_menu_page is not None,
                                            main_menu=self.on_main_menu is not None,
                                            pressed=self.press.pressed or self.menu_focus,
                                            elapsed_ms=self.pause_elapsed_ms, closing=self.pause_closing,
                                            extra_entries=((('Skip Ahead', ('skip_ahead',)),)
                                                           if self.skip_ahead_on and can_skip(self.session) else ())
                                            + ((('Undo', ('undo',)),) if self._undo_ready() else ())
                                            # (F6: the episode's own save slot; the standalone viewer has Save / Load)
                                            + ((('Save Progress', ('save',)),)
                                               if self.on_menu_page is not None and self.save_ready() else ())
                                            + ((('Load Progress', ('load',)),)
                                               if self.on_menu_page is not None and self.save_kept() else ())
                                            + ((('Report a Problem', ('report',)),) if self.on_report is not None else ()))
        self.buttons = [(pygame.Rect(*(round(value * 1.5) for value in rect)), command)
                        for rect, command in buttons]
        if pygame.time.get_ticks() < self.message_until:
            self._text(self.message, 30, 640, 420, font=self.small)

    def _date_first(self, details):
        """shshd-runtime: whether this card shows its date as the title (TRANSLATED_DATE_FIRST_PACKS: the BREW games). Not in a
        capture: an episode's preview picture keeps the story's name as the title (owner, 2026-11-07)."""
        if self.capture or not details.get('subtitle'):
            return False
        return free_setting(self.session.resources, 'TRANSLATED_DATE_FIRST_PACKS', 'date_first')

    def _title_renderer(self):
        """The chapter / week card: Cause of Death's own (SHS HD's at iPhone size), HD's with an HD bundle, else
        Android's."""
        if self.dialogue_renderer.game_id() == 'cod':
            if self.title_cod is None:
                self.title_cod = CodTitleRenderer(self.look, self.dialogue_renderer, self.title_renderer)
            return self.title_cod
        return self.title_hd if self.title_hd.available() else self.title_renderer

    _tinted = None          # (area, window size, the sepia scene) while a pause menu or notice is open
    _pause_card = None      # (key, the scaled card, its buttons) while the pause menu rests

    def _tint_look(self):
        """What the tinted scene was made for: another window, Aspect Ratio (changed in the pause menu's Options) or Dark
        Mode draws the scene again under the menu, for a new one."""
        return self.window.get_size(), self.frame_units(), self.usable_size(), dark_mode.on()

    def _scene_held_under_pause(self):
        """Whether the frame is the pause menu resting over the scene captured when it opened (`_tinted`, for this window):
        not closing, no journal, notice or error over it."""
        tinted = self._tinted
        return (self.menu_open and not self.pause_closing and tinted is not None
                and tinted[0][1:] == self._tint_look() and not self.error
                and getattr(self, 'notebook', None) is None
                and not (self.notice_stack is not None and self.notice_stack.stack)
                and self.pause_hd.available())

    def _story_skin(self):
        """The open story's Story UI skin (its pause menu's card), or None: the game's own look."""
        from .desktop_ch_ui import ChUi
        return ChUi.of(self.session.resources)

    def _draw_tinted(self, area):
        """The scene under a pause menu or notice, dimmed sepia. The game is held while one is open, so the tint is
        made once (as the original captures the scene) and reused, not recomputed every frame (~18 ms at 1080p)."""
        key = (tuple(area), *self._tint_look())
        if self._tinted is None or self._tinted[0] != key:
            scene = self.window.subsurface(area).copy()
            self._tinted = key, self.pause_hd.sepia(scene, dim=dark_mode.on() and self._story_skin() is None)
        self.window.blit(self._tinted[1], area)

    def _frame_part(self, index):
        """One of _present's 3:4 places in the frame, while it's the frame they were made for; else the frame itself
        (the same at 3:4)."""
        frames = self.__dict__.get('_frames')
        return frames[index] if frames is not None and frames[0] is self.bg_viewport else self.bg_viewport

    picture_frame = property(lambda self: self._frame_part(1), doc="A whole 3:4 picture: at the frame's bottom.")
    card_frame = property(lambda self: self._frame_part(2), doc='A card over the scene: centred in the frame.')
    alert_frame = property(lambda self: self._frame_part(3), doc="The Faceplace alert's strip: at the frame's top.")

    # Where the HD overlays' cards can be, in HD's frame points (768 x 1024): the Faceplace alert's strip at the right
    # (desktop_faceplace_alert STRIP_LEFT on, a card some lines tall from CARD_TOP) and the scene label's band
    # (desktop_badge_hd: its tab, TAB_TOP down and 120 tall, sliding in from the left to REST_X).
    ALERT_REGION = (560, 0, 208, 720)
    BADGE_REGION = (0, 90, 410, 140)

    def _blit_part(self, layer, area, clip, region):
        """`layer` laid over `area` (resampled to it), within `clip`: only `region` (HD frame points: where the overlay's
        card can be) is resampled, not the whole frame-sized layer, which on a phone cost a frame's budget."""
        k = layer.get_width() / 768
        bounds = pygame.Rect(*(round(v * k) for v in region)).clip(layer.get_rect())
        if bounds.width <= 0 or bounds.height <= 0:
            return
        kx, ky = area.width / layer.get_width(), area.height / layer.get_height()
        dest = pygame.Rect(area.x + round(bounds.x * kx), area.y + round(bounds.y * ky),
                           max(1, round(bounds.width * kx)), max(1, round(bounds.height * ky)))
        before = self.window.get_clip()
        self.window.set_clip(clip.clip(before))
        self.window.blit(pygame.transform.smoothscale(layer.subsurface(bounds), dest.size), dest)
        self.window.set_clip(before)

    def _hd_frame_shape(self):
        """Whether the frame is HD's own 3:4 (General's Aspect Ratio's 3:4)."""
        return (self.__dict__.get('_frame_width', FRAME_UNITS[0]), self.__dict__.get('_frame_tall', FRAME_UNITS[1])) == FRAME_UNITS

    INPUT_LIFT_SHARE = .75

    def _input_lift(self):
        """Units the name entry is drawn above its place in a taller frame: three quarters of the height the frame adds,
        so the box sits in the frame's upper half, clear of a phone's keyboard below it (owner, 2026-11-12: at 20:9 it
        sat two thirds down, in both games), and still below the Faceplace alert and the side panels' button at the top
        right (all of it put the box under them). Its gear and bar stay at the frame's bottom."""
        if self._hd_frame_shape():
            return 0
        return (self.__dict__.get('_frame_tall', FRAME_UNITS[1]) - FRAME_UNITS[1]) * self.INPUT_LIFT_SHARE

    def _badge_drop(self):
        """Units the scene label's tab is drawn below HD's place in a taller frame: half the height the frame adds, or
        over the name entry what the box keeps (_input_lift), so it stays above the box as on HD's; centred, it covered
        the box's question."""
        added, pending = self._frame_tall - FRAME_UNITS[1], self.session.pending
        return added - self._input_lift() if pending is not None and pending.name == 'text_input' else added / 2

    def _scene_card(self, lift):
        """Where HD's frame drawn over the scene goes (the look picker, the loading band): at the story's scale with the
        column, its bottom the frame's less `lift` units, cut by a narrower frame's sides."""
        frame = self.bg_viewport
        scale = self.__dict__.get('_present_scale') or frame.width / self.__dict__.get('_frame_width', FRAME_UNITS[0])
        margin = round(32 * scale)
        tall = round(FRAME_UNITS[1] * scale)
        return pygame.Rect(self.viewport.x - margin, frame.bottom - tall - round(lift * scale),
                           self.viewport.width + 2 * margin, tall)

    def _draw_bands(self, area):
        """The frame above and below `area` (a storyboard narrower in shape than the frame): black. Not the episode's
        frame backdrop, which is a pack's location-strip art (New Rules' under the X360's storyboards: owner,
        2026-11-12, once those were rendered tall enough that no phone needs bands)."""
        frame = self.bg_viewport
        bands = [pygame.Rect(frame.x, frame.y, frame.width, area.y - frame.y),
                 pygame.Rect(frame.x, area.bottom, frame.width, frame.bottom - area.bottom)]
        for band in bands:
            band = band.clip(self.window.get_rect())
            if band.height > 0:
                self.window.fill((0, 0, 0), band)

    def _draw_picture_band(self, backdrop, height):
        """Above a 3:4 picture in a taller frame (picture_frame), the window's backdrop, as beside the frame; or the
        game's own background (`story_band`, its renderer's band_picture: owner, 2026-11-11) lengthened upward with
        whole repeats of its pattern (backdrop_fit), its part under the game as the game draws it."""
        band = pygame.Rect(self.bg_viewport.x, self.bg_viewport.y, self.bg_viewport.width,
                           self.picture_frame.y - self.bg_viewport.y).clip(self.window.get_rect())
        if band.height <= 0:
            return
        picture = self.story_band
        if picture is not None:
            key = (id(picture), self.bg_viewport.size, self.picture_frame.height)
            cached = self.__dict__.get('_band_cache')
            if cached is None or cached[0] != key:
                # backdrop_fit.extend's picture of the frame's shape: the game draws its bottom (band_picture's
                # game, with the same height), this its top.
                wide = self.__dict__.get('_frame_width', FRAME_UNITS[0])
                long = round(picture.get_height() * self._frame_tall / (wide * 4 / 3))
                lengthened = backdrop_fit.extend(picture, long)
                cached = self._band_cache = (key, pygame.transform.smoothscale(lengthened, self.bg_viewport.size))
            self.window.blit(cached[1], band, band.move(-self.bg_viewport.x, -self.bg_viewport.y))
            return
        if backdrop is not None:
            self.window.blit(backdrop, band, band)
        else:
            self.window.fill((8, 12, 20), band)

    def _draw_hd_pause(self, frame):
        """HD's pause menu: the frame dimmed sepia with UIKit panels over it (desktop_pause_hd.py), its 3:4 card centred
        in a taller frame (card_frame)."""
        area = frame.clip(self.window.get_rect())
        frame = getattr(self, 'card_frame', frame)
        if area.width <= 0 or area.height <= 0:
            return
        if not self.pause_closing:           # Resume takes the tint away at once; only the card zooms out
            self._draw_tinted(area)
        if getattr(self, 'notebook', None) is not None:
            self.pause_buttons = []
            return                          # (the journal's notebook over the paused story: the card waits under it)
        settings = self._pause_settings()
        message = self.message if pygame.time.get_ticks() < self.message_until else ''
        scale = pause_scale(self.pause_elapsed_ms)
        size = tuple(max(1, round(length * scale)) for length in frame.size)
        # At rest (fully zoomed, no page sliding, no switch moving) the card only changes with what it shows, so the
        # drawn and scaled card is kept until then (~15 ms a frame at 1080p).
        resting = self.pause_elapsed_ms >= PAUSE_OPEN_MS and not self.pause_closing and not self.pause_hd.animating()
        key = (repr(settings), message, astuple(self.pause_hd.state), getattr(self.pause_hd, 'pressed', None), size)
        if resting and self._pause_card is not None and self._pause_card[0] == key:
            card, self.pause_buttons = self._pause_card[1:]
        else:
            layer, self.pause_buttons = self.pause_hd.layout(settings, message=message)
            if self.pause_closing:
                self.pause_buttons = []
            card = pygame.transform.smoothscale(layer, size)
            # A switch drawn with a new value has only just started moving.
            self._pause_card = (key, card, self.pause_buttons) if resting and not self.pause_hd.animating() else None
        self.window.blit(card, pygame.Rect((0, 0), size).move(frame.centerx - size[0] // 2, frame.centery - size[1] // 2))
        if not (self.notice_stack is not None and self.notice_stack.stack):      # (a notice is drawn over the card)
            place_controls(self.pause_hd, frame.center, size[0] / HD_FRAME[0])

    def _pause_settings(self):
        """The pause menu's rows: the story's own (each offered test), then only the add-on rows of the game the story is
        one of (owner, 2026-11-28; game_chooser.addon_rows): an add-on game's under Add-Ons, SHS's and CoD's own in their
        General and Extras (`addon_game`)."""
        from .game_chooser import ADDON_ROWS, addon_rows, game_of
        settings = Desktop._story_settings(self)
        resources = getattr(getattr(self, 'session', None), 'resources', None)
        game = game_id(resources) if resources is not None else None
        sub = game_of(game, getattr(resources, 'record', None)) if game in ('shs', 'cod') else None
        allowed = addon_rows(game, sub, creator_minigames=sub is None)
        for key in ADDON_ROWS - allowed:
            settings.pop(key, None)
        settings['addon_game'] = sub is not None
        if sub is not None:                             # (Help & About shows that game's pages: ADDON_HELP_PLAN.md B2)
            from .game_chooser import game_title
            settings['help_game'] = sub
            settings['help_game_title'] = game_title(getattr(resources, 'library', None), sub)
        return settings

    def _story_settings(self):
        # Skip Promos acts at every line, so the story's pause menu lists it too (CoD has no Faceplace wall, so its page
        # leaves Faceplace Ads out).
        resources = getattr(getattr(self, 'session', None), 'resources', None)
        promos = promo_settings(getattr(self, 'skip_promos', ()), shs=resources is None or game_id(resources) != 'cod')
        return dict(**promos, **({'report_row': True} if getattr(self, 'on_report', None) is not None else {}), vibration=self.vibration_enabled, music=self.music_enabled, sound=self.sound_enabled,
                    aspect_ratio=ASPECT_NAMES[self.aspect_ratio],
                    **(dict(text_size=text_size.NAMES[text_size.size()])
                       if sizable(getattr(getattr(self.session, 'resources', None), 'library', None)) else {}),
                    menu_text_size=menu_text.name(),
                    text_animation=TEXT_ANIMATION_NAMES.get(getattr(self, 'text_animation', 'letters'), TEXT_ANIMATION_NAMES['letters']),
                    **({'device_vibration': self.device_vibration_enabled} if pygame.supports_vibration() else {}),
                    **(dict(controller_confirm=CONFIRM_NAMES[self.controller_confirm], controller_confirm_note=CONFIRM_NOTE,
                            grid_controls=GRID_CONTROLS_NAMES[self.grid_controls],
                            controller_vibration=pygame.vibration_source() == 'controller')
                       if pygame.controller_connected() else {}),
                    music_volume=self.music_volume,
                    sound_volume=self.sound_volume, side_panels=getattr(self, 'side_panels_enabled', True), choice_hints=self.choice_hints,
                    skip_minigames=self.skip_minigames, skip_ahead=SKIP_AHEAD_NAMES[skip_ahead_mode(self.skip_ahead) or 'off'],
                    **({'skip_ahead_row': True} if skip_ahead_mode(self.skip_ahead) not in (None, 'off')
                       and can_skip(self.session) else {}),
                    show_read_lines=getattr(self, 'show_read_lines', False),
                    story_corrections=getattr(self, 'story_corrections', True),
                    **({'restore_sd_scenes': self.restore_sd_scenes}
                       if getattr(self, 'restore_sd_scenes_switch', None) and self.restore_sd_scenes_switch() else {}),
                    show_picked_choices=getattr(self, 'show_picked_choices', False),
                    show_unseen_counts=getattr(self, 'show_unseen_counts', False),
                    **({'leave_label': 'Mini-Games'} if getattr(self.session, 'arcade', None) is not None else {}),
                    undo=self.undo, **({'undo_row': True} if self._undo_ready() else {}),
                    # (F6: Save / Load Progress; a stand-in without them, as tests build, offers neither)
                    **({'save_row': True} if getattr(self, 'save_ready', lambda: False)() else {}),
                    **({'load_row': True} if getattr(self, 'save_kept', lambda: False)() else {}),
                    **({'history_row': True} if getattr(self.session, 'history', None) else {}),
                    **({'journal_row': True} if quest_journal.quests(self.session) else {}),
                    autoplay=self.autoplay, disable_choice_timer=self.disable_choice_timer,
                    autoplay_speed=AUTOPLAY_SPEED_NAMES.get(getattr(self, 'autoplay_speed', 'normal'), AUTOPLAY_SPEED_NAMES['normal']),
                    limited_animations=ui_motion.reduced(), dark_mode=dark_mode.on(),
                    **(self.backdrop_settings() if getattr(self, 'backdrop_settings', None) else {}),
                    **({'hires_portraits': self.hires_portraits} if self.hires_switch() else {}),
                    **({'ms3_characters': self.ms3_characters} if self.ms3_switch() else {}),
                    **({'java_look': self.java_look} if self.java_look_switch() else {}),
                    **({'brew_08_backgrounds': self.brew_08_backgrounds} if self.brew_08_switch() else {}),
                    **({'hollywood_art': self.hollywood_art} if self.hollywood_switch() else {}),
                    **({'dsi_backgrounds': DSI_BACKGROUNDS_NAMES[dsi_backgrounds_value(self.dsi_backgrounds, self.dsi_pixels)]}
                       if self.dsi_switch() else {}),
                    **({'sd_portraits': SD_PORTRAITS_NAMES[self.sd_portraits]}
                       if getattr(self, 'sd_portraits_switch', None) and self.sd_portraits_switch() else {}),
                    **({'sd_tints': self.sd_tints} if getattr(self, 'sd_tints_switch', None) and self.sd_tints_switch() else {}),
                    show_trophies=SHOW_TROPHIES_NAMES[getattr(self, 'show_trophies', 'earned')],
                    **({'bonus_scenes': BONUS_SCENES_NAMES[getattr(self, 'bonus_scenes', 'off')]}
                       if getattr(self, 'bonus_scenes_switch', None) and self.bonus_scenes_switch() else {}),
                    **({'preferred_language': LANGUAGE_NAMES[self.preferred_language]}
                       if self.preferred_language_switch() else {}),
                    **({'smartphone_music': self.smartphone_music} if self.smartphone_switch() else {}),
                    **({'word_grid_skin': self.word_grid_skin} if self.smartphone_switch() and self.word_grid_switch() else {}),
                    **({'grids_as_memory': self.grids_as_memory} if self.memory_grid_switch() else {}),
                    **({'ch_portraits': self.ch_portraits} if self.ch_switch() else {}),
                    **({'dim_backdrops': self.dim_backdrops} if self.dim_switch() else {}),
                    **({'cast_couples': self.cast_couples}
                       if getattr(self, 'cast_couples_switch', None) and self.cast_couples_switch() else {}),
                    **({'date_salvage': self.date_salvage}
                       if getattr(self, 'date_salvage_switch', None) and self.date_salvage_switch() else {}),
                    **({'ch_43': self.ch_43} if getattr(self, 'ch_43_switch', None) and self.ch_43_switch() else {}),
                    **(self.ch_dialogue_settings() if self.ch_dialogue_switch() else {}),
                    **({'claire_powerups': CLAIRE_POWERUPS_NAMES[self.claire_powerups]}
                       if getattr(self, 'claire_powerups_switch', None) and self.claire_powerups_switch() else {}),
                    **({'claire_round_style': ROUND_STYLE_NAMES[self.claire_round_style]}
                       if getattr(self, 'claire_round_style_switch', None) and self.claire_round_style_switch() else {}),
                    **({'arena_minigames': self.arena_minigames} if self.minigames_switch() else {}),
                    **({'unlimited_hints': self.unlimited_hints}
                       if getattr(self, 'unlimited_hints_switch', None) and self.unlimited_hints_switch() else {}),
                    **({'arena_skin': self.arena_skin} if self.hires_switch() and self.x360_arena_switch() else {}))

    def frame_units(self):
        """The frame's size in layout units for General's Aspect Ratio in this window (frame_shape.frame_units), above a
        phone's navigation bar (usable_size); Claire Hart's 4:3 where it applies (wide_frame)."""
        if self.wide_frame():
            return frame_shape.WIDE_UNITS
        return frame_shape.frame_units(self.aspect_ratio, self.usable_size(), self.fixed_window)

    def nav_height(self):
        """Pixels at the window's bottom a phone's navigation or gesture bar covers (Host.bottom_inset; none on a
        computer): the frame keeps above them, so the gear and the bar's words aren't under it (owner, 2026-11-12)."""
        return round(self.bottom_inset * self.window.get_height())

    def usable_size(self):
        """The window less its navigation bar: what the frame is fitted to."""
        width, height = self.window.get_size()
        return width, max(1, height - self.nav_height())

    def x360_arena_switch(self):
        """shshd-runtime: whether the "Use X360 Arena Skin" switch is offered: in a translated New Rules episode (hires_switch)
        with Use Translated Mini-Games on, and the X360 addon's arena skin imported (desktop_nr_arena_x360; owner,
        2026-10-31)."""
        if not (self.hires_switch() and self.arena_minigames):
            return False
        if self._x360_arena is None:
            self._x360_arena = self.x360_arena_renderer.available()
        return self._x360_arena

    def pause_box(self):
        if self.pause_hd.available() and not self.error:
            return self.pause_hd.layout(self._pause_settings())[0]
        return None if self.pause_renderer is None else self.pause_renderer.canvas.copy()

    def _draw_notice(self, frame, dim=True):
        """Whichever native menu-engine window is on top of `self.notice_stack` -- the "Exit Game?" confirmation
        (menu 17, a faceplace wall link tap, see `_wall_pointer`'s own note) or the Decision Tree's "Locked"
        notice (menu 28, see `_tree_click`). The scene under it is dimmed sepia the same way the pause menu
        dims it (an HD photo of the "Locked" notice over a dialogue scene shows exactly that), and the tint goes
        when the window's button closes it. `dim` is False when the pause menu has already tinted the frame."""
        area = frame.clip(self.window.get_rect())
        if area.width <= 0 or area.height <= 0:
            return
        if dim:
            self._draw_tinted(area)
        current = self.notice_stack.current
        if current != self.notice_shown:
            # A window that has just opened zooms in over the tinted scene, as "Play with sound?" does
            # (`notifyNewMenu`'s 0.4 s zoom; the owner, on the device).
            self.notice_shown, self.notice_ms = current, 0
        layer = pygame.Surface((HD_FRAME[0] * HD_S, HD_FRAME[1] * HD_S), pygame.SRCALPHA)
        self.notice_windows.draw(layer, current, pressed=self.notice_pressed or self.notice_focus)
        scale = pause_scale(self.notice_ms)
        card = getattr(self, 'card_frame', area)        # the window's 3:4 picture, centred in a taller frame
        size = tuple(max(1, round(length * scale)) for length in card.size)
        self.window.blit(pygame.transform.smoothscale(layer, size),
                         pygame.Rect((0, 0), size).move(card.centerx - size[0] // 2, card.centery - size[1] // 2))

    def _pause_point(self, position):
        frame = self.card_frame
        return ((position[0] - frame.x) * 768 / frame.width, (position[1] - frame.y) * 1024 / frame.height)

    def _set_volume(self, which, value):
        value = min(1., max(0., value))
        changed = value != (self.music_volume if which == 'music' else self.sound_volume)
        if which == 'music':
            self.music_volume = value
            if self.audio:
                self.music_stream.set_volume(value)
        else:
            self.sound_volume = value
        if changed:
            # `SHSWidgetMenu::sliderChanged`: the Music slider previews its sound at its own volume while Music is on
            # (a volume of 0 plays nothing); the Sound FX slider previews at the new Sound FX volume. Neither restarts
            # a preview still playing.
            if which == 'music' and self.music_enabled and value > 0:
                self._ui_sound('MUSIC_SLIDER_SOUND', volume=value, when_idle=True)
            elif which != 'music':
                self._ui_sound('SOUND_SLIDER_SOUND', when_idle=True)
        if self.on_settings:
            self.on_settings()

    def _pause_mouse(self, event):
        """Pointer input for HD's pause menu; returns True when it consumed the event."""
        state = self.pause_hd.state
        if event.type == pygame.MOUSEWHEEL:
            state.scroll = min(state.max_scroll, max(0., state.scroll - event.y * 40))
            return True
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            return False
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            state.focus = None                      # the pointer takes over from the arrow keys
        x, y = self._pause_point(event.pos)
        if event.type == pygame.MOUSEBUTTONUP:
            drag, state.drag = state.drag, None
            scroll_release(state, drag)
            if drag and drag[0] == 'scroll' and not drag[3] and drag[4] is not None:
                self.command(drag[4])               # a tap on a scrolling page: what it began on
            return True
        if event.type == pygame.MOUSEMOTION:
            if state.drag and state.drag[0] == 'slider':
                self._set_volume(state.drag[1], self.pause_hd.slider_value(x))
            elif state.drag and state.drag[0] == 'scroll':
                state.drag = drag_scroll(state, state.drag, y)
            return True
        if event.button != 1:
            return True
        hit = next((command for rect, command in self.pause_buttons
                    if rect.collidepoint(x, y) and command[0] != 'pause_scroll'), None)
        area = self.pause_hd.scroll_area
        if area is not None and area.collidepoint(x, y) and (hit is None or hit[0] != 'pause_slider'):
            # A scrolling page (a text page, or rows too many for the frame): the press scrolls once it moves, else it
            # is a tap on what it began on, sent as it lifts.
            state.drag = scroll_press(state, y, hit)
            return True
        for rect, command in self.pause_buttons:
            if not rect.collidepoint(x, y):
                continue
            if command[0] == 'pause_slider':
                state.drag = ('slider', command[1])
                self._set_volume(command[1], self.pause_hd.slider_value(x))
            elif command[0] == 'pause_scroll':
                state.drag = ('scroll', state.scroll, y, False, None)
            else:
                self.command(command)
            break
        return True

    def open_pause(self, *, sound=True):
        if self.menu_open and not self.pause_closing:
            return
        self.pause_hd.reset()
        self.menu_focus = None
        self.picker_pointer_down = False
        if self.session.engine.word_grid:
            self.session.grid_pointer('cancel')
        self.menu_open = True
        self.session.engine.faceplace_toast = None
        self.pause_elapsed_ms, self.pause_closing = 0, False
        self._sync_music()
        if sound:
            self._menu_sound(opening=True)

    def command(self, command):
        self.press.cancel()
        self.gear_pointer_down = False
        self._sync_text_input()
        kind = command[0]
        if (self.fade or self.session.transitioning) and kind == 'menu':
            return                                   # the pause button is off during a transition
        if kind == 'pause_open':
            # A row of the menu (`SHSWidgetMenu::itemSelected`) and its back button (`buttonPressed`, tags 1-4) both
            # click; switches and sliders do not.
            self.pause_hd.open(command[1])
            self._menu_sound()
            return
        if kind == 'pause_back':
            self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'report':
            # (Report a Problem: the app's page over the paused story)
            if self.on_report is not None:
                self._menu_sound()
                self.on_report()
            return
        if kind == 'history':
            # G1 (owner, 2026-11-29): the story's last lines and answers on a text page in the game's own card, newest at
            # the bottom, opened there (the page clamps the scroll to its end).
            if not self.menu_open:
                self.open_pause()
            self.pause_hd.show_text('story:history', HISTORY_LABEL,
                                    history_text(getattr(self.session, 'history', ()), self._rewind_points()) or ' ', 'pause')
            self.pause_hd.state.scroll = 10 ** 9
            self._menu_sound()
            return
        if kind == 'journal' or (kind == 'pause_action' and str(command[1]).startswith('quest:')):
            # shshd-runtime: the story's quest journal (quest_journal.py; owner, 2026-11-14): its stats first, where it has
            # them, then its quests' titles, each opening its lines.
            journal = quest_journal.quests(self.session)
            stats = quest_journal.stats(self.session)
            if kind == 'journal' and stats is None and self._open_notebook(journal):
                return                          # (the game's own notebook, over the paused story)
            if kind == 'journal':
                rows = [('quest:stats', quest_journal.STATS_TITLE)] if stats is not None else []
                rows += [(f'quest:{n}', title) for n, (title, _) in enumerate(journal)]
                self.pause_hd.show_rows('journal', self.pause_hd.journal_label, rows, 'pause')
            elif command[1] == 'quest:stats':
                self.pause_hd.show_text('journal:stats', quest_journal.STATS_TITLE, stats or ' ', 'journal')
            else:
                n = int(command[1].split(':', 1)[1])
                if n < len(journal):
                    title, lines = journal[n]
                    self.pause_hd.show_text(f'journal:{n}', title, lines or ' ', 'journal')
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'aspect_ratio':
            # General's Aspect Ratio: a shape picked on its choice page (or the next one), kept by the app (on_settings).
            choices = frame_shape.CHOICES
            self.aspect_ratio = (command[2] if len(command) > 2 else
                                 choices[(choices.index(self.aspect_ratio) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'preferred_language' and len(command) > 2:
            # General's Preferred Language, picked on its choice page; the app keeps it.
            self.set_preferred_language(command[2])
            if self.on_settings:
                self.on_settings()
            self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'backdrop':
            # General's Backdrop (owner, 2026-11-28): Off, SHS HD's or an add-on's, picked on its choice page (or stepped
            # to the next it has art for); the app keeps it, as the game's own.
            from .menu import backdrop_parts, backdrop_value
            choices = self.backdrops_offered()
            current = backdrop_value(self.hd_backdrop, self.ch_backdrop, choices)
            value = command[2] if len(command) > 2 else choices[(choices.index(current) + 1) % len(choices)]
            self.hd_backdrop, self.ch_backdrop = backdrop_parts(value)
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'claire_round_style':
            # Round Style (both rounds add-ons), picked on its choice page (or stepped to the next); the app keeps it.
            choices = list(ROUND_STYLE_NAMES)
            self.claire_round_style = (command[2] if len(command) > 2
                                       else choices[(choices.index(self.claire_round_style) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'claire_powerups':
            # Add-Ons' Power-Ups (Claire Hart's rounds), picked on its choice page (or stepped to the next); the app keeps it.
            choices = list(CLAIRE_POWERUPS_NAMES)
            self.claire_powerups = (command[2] if len(command) > 2
                                    else choices[(choices.index(self.claire_powerups) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'bonus_scenes':
            # Extras' Bonus Scenes (C4), picked on its choice page (or stepped to the next); the app keeps it.
            choices = list(BONUS_SCENES_NAMES)
            self.bonus_scenes = (command[2] if len(command) > 2
                                 else choices[(choices.index(self.bonus_scenes) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'skip_ahead':
            # Extras' Allow Skip Ahead (F4): Off / All Lines / Read Lines Only, picked on its page (or stepped to the next)
            choices = list(SKIP_AHEAD_NAMES)
            self.skip_ahead = (command[2] if len(command) > 2
                               else choices[(choices.index(self.skip_ahead) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'show_trophies':
            # Extras' Show Trophies (C4), picked on its choice page (or stepped to the next); the app keeps it.
            choices = list(SHOW_TROPHIES_NAMES)
            self.show_trophies = (command[2] if len(command) > 2
                                  else choices[(choices.index(self.show_trophies) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'sd_portraits':
            # Extras' SD Portraits, picked on its choice page (or stepped to the next); the app keeps it.
            choices = list(SD_PORTRAITS_NAMES)
            self.set_sd_portraits(command[2] if len(command) > 2
                                  else choices[(choices.index(self.sd_portraits) + 1) % len(choices)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'ch_dialogue':
            # Add-Ons' Story UI, picked on its choice page (or stepped to the next installed one); the app keeps it.
            choices = self.ch_dialogue_choices()
            current = self.ch_dialogue if self.ch_dialogue in choices else 'off'
            self.ch_dialogue = command[2] if len(command) > 2 else choices[(choices.index(current) + 1) % len(choices)]
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'dsi_backgrounds':
            # Extras' DSi Backgrounds, picked on its choice page (or stepped to the next): Off, or on with its pixels Sharp
            # or Smooth (owner, 2026-11-19); the app keeps it (on_settings).
            choices = list(DSI_BACKGROUNDS_NAMES)
            value = (command[2] if len(command) > 2 else
                     choices[(choices.index(dsi_backgrounds_value(self.dsi_backgrounds, self.dsi_pixels)) + 1) % len(choices)])
            if value != 'off':
                self.set_dsi_pixels(value)
            self.set_dsi_backgrounds(value != 'off')
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'skip_promos' and len(command) > 2:
            # Skip Promos' page: a kind picked there switches, and the page stays (desktop_pause_hd.MULTI_CHOICES).
            from .promo_lines import toggled
            self.skip_promos = toggled(self.skip_promos, command[2])
            if self.on_settings:
                self.on_settings()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'text_size':
            # Text Size: as Text Animation's page, but the line on screen takes it at once (_sync_story_scale).
            sizes = tuple(text_size.SIZES)
            text_size.set_size(command[2] if len(command) > 2 else sizes[(sizes.index(text_size.size()) + 1) % len(sizes)])
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'menu_text_size':
            menu_text.set_size(command[2] if len(command) > 2 else menu_text.next_size(menu_text.size()))
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'text_animation':
            # Text Animation: a value picked on its choice page (then back), or a step to the next. The page on show
            # keeps its own; the next one takes it.
            from .dialogue_animation import TEXT_ANIMATIONS
            if len(command) > 2:
                self.text_animation = command[2]
            else:
                self.text_animation = TEXT_ANIMATIONS[(TEXT_ANIMATIONS.index(self.text_animation) + 1) % len(TEXT_ANIMATIONS)]
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'autoplay_speed':
            # Autoplay Speed: a value picked on its choice page (then back), or a step to the next.
            from .menu import AUTOPLAY_SPEEDS
            current = self.autoplay_speed if self.autoplay_speed in AUTOPLAY_SPEEDS else 'normal'
            self.autoplay_speed = (command[2] if len(command) > 2 and command[2] in AUTOPLAY_SPEEDS
                                   else AUTOPLAY_SPEEDS[(AUTOPLAY_SPEEDS.index(current) + 1) % len(AUTOPLAY_SPEEDS)])
            self.autoplay_ms = 0
            if self.on_settings:
                self.on_settings()
            if len(command) > 2:
                self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and len(command) > 2 and command[1] in ('grid_controls', 'controller_confirm'):
            # A value picked on the option's choice page (desktop_pause_hd.CHOICE_NAMES): as a step to it, then back.
            if command[1] == 'controller_confirm':
                self._confirm_button(command[2])
            elif getattr(self, command[1]) != command[2]:
                self.command(command[:2])
            self.pause_hd.back()
            self._menu_sound()
            return
        if kind == 'pause_cycle' and command[1] == 'grid_controls':
            self.grid_controls = 'hold' if self.grid_controls == 'tap' else 'tap'
            if self.on_settings:
                self.on_settings()
            return
        if kind == 'pause_cycle' and command[1] == 'controller_confirm':
            # Options' Controller page: the confirm button, by the pad, bottom or right (gamepad.py); the app keeps it.
            values = list(CONFIRM_NAMES)
            self._confirm_button(values[(values.index(self.controller_confirm) + 1) % len(values)])
            return
        if kind == 'pause_link' and str(command[1]).startswith('rewind:'):
            # Rewind from History (owner, 2026-11-29): an answer on the History page, back to its choice, asked first
            self._menu_sound()
            index = int(command[1].split(':', 1)[1])
            self._ask(REWIND_ASK, 'Go Back to This Choice?', REWIND_WARNING, 'Go Back',
                      lambda: self._rewind(index))
            return
        if kind == 'pause_link':
            # A link in a help page's text (an About page's override): behind the game's "Exit Game?" prompt, as the
            # main menu's copy of the page already does (application_hd.HdShell.activate).
            self._offer_link(command[1])
            return
        if kind == 'pause_toggle':
            if command[1] == 'music':
                self.music_enabled = not self.music_enabled
                self.pause_song_wanted = self.music_enabled                 # SHSEngine::setMusicEnabled(on, true)
                self.pause_song_page = self.pause_hd.state.screen
                self._sync_music()
            elif command[1] == 'side_panels':
                # The saved setting (player.json): off, no panels and no button in any episode.
                self.side_panels_enabled = not self.side_panels_enabled
                self.panels_dismissed = False
                self.panels_open = self.panels_wanted()
                if self.on_settings is not None:
                    self.on_settings()
                self._menu_sound()
                return
            elif command[1] == 'choice_hints':
                self.choice_hints = not self.choice_hints
            elif command[1] == 'skip_minigames':
                self.skip_minigames = not self.skip_minigames
            elif command[1] == 'skip_ahead':
                self.skip_ahead = 'off' if self.skip_ahead_on else 'all'
            elif command[1] == 'show_read_lines':
                self.show_read_lines = not self.show_read_lines
            elif command[1] == 'story_corrections':
                self.story_corrections = not self.story_corrections
            elif command[1] == 'restore_sd_scenes':
                self.restore_sd_scenes = not self.restore_sd_scenes
            elif command[1] == 'show_picked_choices':
                self.show_picked_choices = not self.show_picked_choices
            elif command[1] == 'show_unseen_counts':
                self.show_unseen_counts = not self.show_unseen_counts
            elif command[1] == 'undo':
                self.undo = not self.undo
            elif command[1] == 'skip_ad_intros':
                self.skip_ad_intros = not self.skip_ad_intros
            elif command[1] == 'autoplay':
                self.autoplay, self.autoplay_ms = not self.autoplay, 0
            elif command[1] == 'limited_animations':
                ui_motion.set_reduced(not ui_motion.reduced())    # (kept by on_settings: Application.save_game_settings)
            elif command[1] == 'dark_mode':
                dark_mode.set_on(not dark_mode.on())              # (kept the same way)
            elif command[1] == 'disable_choice_timer':
                self.disable_choice_timer = not self.disable_choice_timer
            elif command[1] == 'hd_backdrop':
                self.hd_backdrop = not self.hd_backdrop
            elif command[1] == 'hires_portraits':
                self.set_hires_portraits(not self.hires_portraits)
            elif command[1] == 'ms3_characters':
                self.set_ms3_characters(not self.ms3_characters)
            elif command[1] == 'java_look':
                self.set_java_look(not self.java_look)
            elif command[1] == 'brew_08_backgrounds':
                self.set_brew_08_backgrounds(not self.brew_08_backgrounds)
            elif command[1] == 'hollywood_art':
                self.set_hollywood_art(not self.hollywood_art)
            elif command[1] == 'dsi_backgrounds':
                self.set_dsi_backgrounds(not self.dsi_backgrounds)
            elif command[1] == 'smartphone_music':
                self.smartphone_music = not self.smartphone_music
            elif command[1] == 'word_grid_skin':
                self.word_grid_skin = not self.word_grid_skin
            elif command[1] == 'grids_as_memory':
                self.grids_as_memory = not self.grids_as_memory
            elif command[1] == 'sd_tints':
                self.set_sd_tints(not self.sd_tints)
            elif command[1] == 'ch_portraits':
                self.set_ch_portraits(not self.ch_portraits)
            elif command[1] == 'ch_43':
                self.ch_43 = not self.ch_43
            elif command[1] == 'dim_backdrops':
                self.dim_backdrops = not self.dim_backdrops
            elif command[1] == 'cast_couples':
                self.cast_couples = not self.cast_couples
            elif command[1] == 'date_salvage':
                self.date_salvage = not self.date_salvage
            elif command[1] == 'arena_minigames':
                self.arena_minigames = not self.arena_minigames
            elif command[1] == 'unlimited_hints':
                self.unlimited_hints = not self.unlimited_hints
            elif command[1] == 'arena_skin':
                self.arena_skin = not self.arena_skin
            elif command[1] == 'vibration':
                self.vibration_enabled = not self.vibration_enabled
                if self.vibration_enabled and self.audio:
                    self._buzz()            # SHSEngine::setVibrationEnabled vibrates once when it is switched on
            elif command[1] == 'device_vibration':
                self.device_vibration_enabled = not self.device_vibration_enabled
                if self.device_vibration_enabled and pygame.supports_vibration():
                    pygame.vibrate()        # (the same: the device's own vibrator)
            else:
                self.sound_enabled = not self.sound_enabled
            if command[1] == 'sound':
                if self.sound_enabled:
                    # `SHSEngine::setSoundEnabled(true, true)`: the switch's own sound, other effects stopped.
                    self._ui_sound('SOUND_ON_SOUND', stop_others=True)
            else:
                # The other switches are silent natively; they click as the menu's rows do (owner's choice,
                # 2026-10-23).
                self._menu_sound()
            if self.on_settings:
                self.on_settings()
            return
        if kind == 'menu':
            self.open_pause()
        elif kind == 'skip_ahead':
            self._menu_sound()
            self._skip_ahead()
        elif kind == 'undo':
            self._menu_sound()
            self._undo()
        elif kind == 'resume':
            # The menu scales from 1 to 0.00001 over 400 ms before the story resumes (`notifyNewMenu`'s zoom run
            # backwards, docs/MAIN_MENU.md); `tick` closes it once the zoom is done.
            if not self.pause_closing:
                self._menu_sound()
            self.pause_closing = self.menu_open
        elif kind == 'pause_page' and self.on_menu_page:
            self.on_menu_page(command[1])
            self._menu_sound()
        elif kind == 'main_menu':
            # HD's Main Menu row saves the game, then returns to the main menu (the application's automatic
            # checkpoint does the saving as it leaves the episode). The menu's box goes along: it zooms out over
            # the main menu while that screen's buttons slide in.
            box = self.pause_box() if self.on_main_menu else None
            self.menu_open = False
            if self.on_main_menu:
                # (the click is loaded first: leaving a Mini-Games game closes its library, and reading the sound from it
                # then closed the app; owner, 2026-12-26)
                self._menu_sound(load_only=True)
                self.on_main_menu(pause_box=box)
                self._menu_sound()
        elif kind == 'save':
            # Save Progress (F6; the pause menu's row, and F5): the episode's own slot, beside the autosave. From the
            # pause menu it asks before replacing a kept game (G3; owner, 2026-11-29); F5 saves at once.
            if self.menu_open:
                self._menu_sound()
                if self.save_kept():
                    self._ask(SAVE_ASK, 'Replace Saved Game?', 'Your saved game will be replaced by this one.', 'Save',
                              self._save_progress)
                    return
            self._save_progress()
        elif kind == 'load':
            # Load Progress (F6; the pause menu's row, and F9): back to that slot, faded in as Undo's. From the pause menu
            # it asks first (G3): the progress since is lost. F9 loads at once.
            if self.menu_open:
                self._menu_sound()
            if not self.save_kept():                    # (F9 alone gets here: the row needs one; audit MNU-1)
                self._notice('This episode has no saved progress to load.')
                return
            if self.menu_open:
                self._ask(LOAD_ASK, 'Load Saved Game?', LOAD_WARNING, 'Load', self._load_progress)
                return
            self._load_progress()
        elif not self.error and not self.fade and not self.session.transitioning:
            action = self.session.pending
            if action and action.name == 'text_input' and not self.menu_open and self.active:
                if kind in ('input_dismiss', 'input_focus'):
                    self.input_error, self.input_keyboard = None, True
                    if self.text_input_started:
                        # A phone's keyboard closed by Back (owner's g54) leaves SDL's text input on, so nothing
                        # changes here; asking again shows the on-screen keyboard (SDL_StartTextInput shows it when
                        # it is hidden). A desktop has no on-screen keyboard: nothing to see.
                        pygame.key.start_text_input()
                elif kind == 'continue':
                    self._submit_input(action)
                elif kind == 'osk':
                    self._press_key(action, command[1])
            if action and action.name == 'character_picker' and kind in ('choose', 'continue'):
                self._attempt(lambda: self.session.answer(command[1] if kind == 'choose' else None))
            ask = self.host_prompt if self.host_prompt and self.host_prompt['action'] is action else None
            if self._choice_busy(action):
                pass                    # `SHSMenu`: one selection per menu; input is over until it has closed
            elif ask is not None:
                if kind == 'choose' and 0 <= command[1] < len(ask['options']):
                    self._menu_sound()
                    if self._hd_choice_drawn() and command[1] != ask.get('next_row'):
                        self.choice_closing = dict(action=action, index=command[1], ms=0, prompt=ask)
                    else:
                        self.host_prompt = None
                        ask['resolve'](command[1])
            elif kind == 'choose' and action and action.name == 'choice' and not self.session.choice_ready:
                pass                    # SHSUIMenu ignores selections during its 250 ms attachment (Session.choice_ready)
            elif kind == 'choose' and action and action.name == 'choice' and self._hd_choice_closes(action, command[1]):
                self._menu_sound()      # `SHSUIMenu::handleMenuSelection`, modes 1 and 3 (a timeout is silent)
                self.choice_closing = dict(action=action, index=command[1], ms=0)
            elif kind == 'choose' and action and action.name == 'choice':
                if self._choice_pickable(action, command[1]):
                    self._menu_sound()
                self._pick(action, command[1])
            elif kind == 'choose' and action and action.name == 'word_game':
                self._answer(command[1])
            elif kind == 'continue' and action and action.name in ('presentation', 'dialogue', 'message_panel',
                                                                     'survey_confirmation', 'cutscene'):
                if not self.autoplay and not self._continue_guarded(action):   # Autoplay: `_tick_autoplay`
                    if (action.name == 'message_panel' and self.dialogue_renderer.game_id() == 'cod'
                            and self.session.engine.message_panel is not None
                            and self.session.engine.message_panel.ready):
                        self._menu_sound()      # owner: CoD clicks when its panel's Continue is tapped
                    self._answer()
            elif action and action.name == 'football' and kind in ('continue', 'choose'):
                self._attempt(lambda: self.session.answer(command[1] if kind == 'choose' else None))
            elif kind == 'arena_key' and action and action.name == 'arena_frame':
                self.session.arena_press(command[1])
            elif kind == 'arena_answer' and action and action.name in ('arena_menu', 'arena_info'):
                if not self._arena_info_held(action):
                    self._attempt(lambda: self.session.answer(command[1]))
        self._sync_text_input()

    def _arena_info_held(self, action):
        """Whether OK on New Rules' info box is ignored yet: until its hourglass has run (nr_arena.info_ready, about
        2.2 s), where the look draws New Rules' own box (owner, 2026-11-18), so OK mashed after "view tutorial?"
        can't skip the intro, as in New Rules (class_13.method_374 case 2)."""
        arena = self.session.engine.nr_arena
        return (action.name == 'arena_info' and arena is not None and not arena.info_ready
                and getattr(self._arena_renderer(), 'holds_info', False))

    def _continue_guarded(self, action):
        """Whether a continue tap lands in a dialogue line's or page's first CONTINUE_GUARD_MS (ignored)."""
        motion = self.session.engine.dialogue_animation if action.name == 'dialogue' else None
        return motion is not None and motion.elapsed_ms < CONTINUE_GUARD_MS

    def _choice_busy(self, action):
        """Whether `action`'s choice is closing after a pick, or held faded out behind a link's prompt."""
        return any(state is not None and state['action'] is action for state in (self.choice_closing, self.choice_held))

    def _choice_focus_rows(self, action, asking):
        """The rows the arrow keys step through, top to bottom: a choice's enabled options, the quiz's answers or a
        host prompt's options; none while the pause menu, an error or a closing choice holds the screen."""
        if (self.menu_open or self.error or self.fade or self.session.transitioning or action is None
                or not (asking or action.name in ('choice', 'word_game'))
                or self._choice_busy(action)):
            return []
        if not hasattr(self.session.resources, 'read_asset'):
            if asking or action.name != 'choice':
                return []
            return [SimpleNamespace(index=index, rect=None)
                    for index, enabled in enumerate(action.details['enabled']) if enabled]
        try:
            if asking and self.host_prompt.get('loading'):
                return []
            page = self.choice_renderer.page(self.host_prompt['session'] if asking else self._choice_source())
        except (ContentError, pygame.error, OSError, ValueError):
            return []
        return sorted((row for row in page.rows if row.enabled), key=lambda row: row.rect.y)

    def _move_choice_focus(self, rows, step):
        indices = [row.index for row in rows]
        if self.choice_focus in indices:
            position = max(0, min(len(rows) - 1, indices.index(self.choice_focus) + step))
        else:
            position = 0 if step > 0 else len(rows) - 1
        row = rows[position]
        self.choice_focus = row.index
        if row.rect is None:
            return
        page = self.choice_renderer.cached_page
        area = page.table if hasattr(page, 'rows_top') else self.choice_renderer.viewport
        scroll = self.scroll / 1.5
        if row.rect.y - scroll < area.y:
            scroll = row.rect.y - area.y
        elif row.rect.y + row.rect.height - scroll > area.y + area.height:
            scroll = row.rect.y + row.rect.height - area.y - area.height
        self.scroll = min(self.max_scroll, max(0, scroll * 1.5))

    def _press_token(self):
        action = self.session.pending
        game = self.session.engine.word_game
        return (serial_of(self.session), id(action), self.menu_open,
                self.session.vm.steps_executed, game.round if game else None, self.scroll)

    def cancel_pointer(self):
        self.press.cancel()
        self.gear_pointer_down = False
        self.picker_pointer_down = False
        if self.session.engine.word_grid:
            self.session.grid_pointer('cancel')

    def handle_event(self, event):
        self._sync_text_input()
        if event.type == pygame.QUIT:
            return False
        if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWFOCUSGAINED):
            # (before an open notice or anything else that takes every event: the music played on behind one)
            self._focus_changed(event.type == pygame.WINDOWFOCUSGAINED)
            return True
        notice_open = self.notice_stack is not None and bool(self.notice_stack.stack)
        # (An open window goes first even over the panels over the screen, which raise two of them: v1.1.1 check,
        # 2026-11-22, a "Locked" or "Exit Game?" raised from them could not be answered until they closed.)
        if not notice_open and (self.panels_overlay or self.overlay_progress > 0) and self._overlay_event(event):
            return True                 # the panels over the screen take everything (Escape closes them)
        if notice_open:
            # A native notice/confirm window (the wall's "Exit Game?" confirmation, or the Decision Tree's
            # "Locked" notice) is modal: it takes every event ahead of everything else below, including the
            # pause menu's own Escape handling right after this.
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.notice_stack.pop()
            elif event.type == pygame.KEYDOWN:
                self._notice_key(event.key)
            else:
                self._notice_pointer(event)
            return True
        if getattr(self, "notebook", None) is not None and event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
                                                        pygame.MOUSEMOTION, pygame.MOUSEWHEEL, pygame.TEXTINPUT):
            return self._notebook_event(event)  # (V120_PLAN.md I3: over everything, as the game's)
        if self.pause_closing and self.menu_open and event.type in (
                pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION, pygame.MOUSEWHEEL,
                pygame.TEXTINPUT):
            return True                         # the menu is zooming out after Resume: input waits for the story
        if self.tree_zoom.tab is not None or self.tree_zoom.showing:
            if self._tree_zoom_pointer(event):
                return True
            event = self._portrait_game_event(event)
        if event.type == pygame.KEYUP:
            self._puzzle_key_up(event)
            self._claire_key_up(event)
        if self._panels_beside_event(event):
            return True
        covered = self._game_covered()
        if event.type == pygame.KEYDOWN and not covered and (self._claire_key(event) or self._bubbles_key(event) or self._arena_key(event) or self._slot_key(event) or self._memory_key(event) or self._leash_key(event) or self._puzzle_key(event) or self._football_key(event) or self._grid_key(event)):
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.menu_open:
                if not self.pause_hd.available() or self.pause_hd.back():
                    self.command(('resume',))
                return True
            self.command(('menu',))
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB and not self.menu_open:
            self.toggle_panels()
            return True
        action = self.session.pending
        if action and action.name == 'text_input' and (not self.active or self.error):
            return True
        if self._overlay_event(event):
            return True
        if self._panels_ready() and not self.menu_open and not self.error:
            if self._tree_pointer(event):
                return True
        if self._panels_ready() and not self.menu_open and not self.error:
            if self._wall_pointer(event):
                return True
        if (self._panels_ready() and not self.menu_open and not self.error
                and event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self._tree_click(event.pos)):
            return True
        pointer = (event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
                   and (event.type == pygame.MOUSEMOTION or event.button == 1))
        if self.menu_open and self.pause_elapsed_ms < PAUSE_OPEN_MS and pointer:
            self.press.cancel()
            return True
        if pointer and not self.menu_open and hasattr(self, 'viewport'):
            x = (event.pos[0] - self.viewport.x) * SIZE[0] / self.viewport.width
            y = (event.pos[1] - self.viewport.y) * SIZE[1] / self.viewport.height
            hit = self._gear_hit(event.pos) or (self.viewport.collidepoint(event.pos) and any(
                command == ('menu',) and self._button_hit(rect, command, x, y) for rect, command in self.buttons))
            if event.type == pygame.MOUSEBUTTONDOWN and hit:
                self.gear_pointer_down = True
                self.press.update('down', ('menu',), self._press_token())
                return True
            if self.gear_pointer_down:
                phase = 'up' if event.type == pygame.MOUSEBUTTONUP else 'move'
                command = self.press.update(phase, ('menu',) if hit else None, self._press_token())
                if phase == 'up':
                    self.gear_pointer_down = False
                if command:
                    self.command(command)
                return True
        if (action and action.name == 'character_picker' and not self.menu_open and not self.error
                and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1):
            x = (event.pos[0] - self.viewport.x) * 320 / self.viewport.width
            y = (event.pos[1] - self.viewport.y) * 480 / self.viewport.height + self.story_lift     # (centred)
            if event.type == pygame.MOUSEBUTTONDOWN:
                self.picker_pointer_down = 0 <= x <= 320 and 0 <= y <= 480
            elif self.picker_pointer_down:
                self.picker_pointer_down = False
                if self._picker().confirm_hit((x, y)):
                    self.command(('continue',))
                else:
                    index = self.session.engine.character_picker.hit((x, y))
                    if index is not None:
                        self.command(('choose', index))
            return True
        asking = self.host_prompt is not None and self.host_prompt['action'] is action
        if covered and not self.menu_open and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION,
                                                             pygame.MOUSEWHEEL):
            return True                         # (a mini-game still behind the black of a jump: audit SCR-5)
        if (action and action.name in ARENA_ACTIONS and not self.menu_open and not self.error and not asking
                and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            # A spread arena (desktop_nr_arena SPREAD_TOP) is the whole frame; else its 3:4 picture at the frame's bottom.
            spread = getattr(self._arena_renderer(), 'spread', (0,))[0]
            frame = self.bg_viewport if spread else self.picture_frame
            command = self._arena_tap(action, (event.pos[0] - frame.x) * 768 / frame.width,
                                      (event.pos[1] - frame.y) * 768 / frame.width, 768 * frame.height / frame.width)
            if command is not None:
                self.command(command)
            return True
        if (action and action.name == 'claire_round' and not self.menu_open and not self.error and not asking
                and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION, pygame.MOUSEWHEEL)):
            return self._claire_pointer(event)
        if (action and action.name in ('x360_slot', 'x360_diss', 'x360_battle', 'brew_catch') and not self.menu_open and not self.error
                and not asking and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            x, y, height = self._game_point(event.pos, {'x360_slot': self.x360_slot_renderer,
                                                        'x360_diss': self.x360_diss_renderer,
                                                        'x360_battle': self.x360_battle_renderer}.get(action.name))
            if 0 <= x < 150 and height - 144 <= y <= height:
                self.command(('menu',))
            elif (0 <= x <= 768 and 0 <= y <= height) or (action.name in ('brew_catch', 'x360_slot')
                                                           and self.bg_viewport.collidepoint(event.pos)):
                # (The catch game's screen and the slots are centred in a taller frame: a tap anywhere counts.)
                self._attempt(lambda: self.session.answer(None))
            return True
        if (action and action.name in ('shs11_memory', 'shs11_reflex') and not self.menu_open and not self.error and not asking
                and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            game, renderer = self._shs11_game(action)
            # A canvas of the frame's own shape (the Word Grid skin's, fills_frame) over the frame, the game `dy` lower.
            tall = getattr(renderer, 'fills_frame', False)
            frame = self.bg_viewport if tall else self.picture_frame
            width, height = renderer.canvas_size() if tall else (768, 1024)
            x = (event.pos[0] - frame.x) * width / frame.width
            y = (event.pos[1] - frame.y) * height / frame.height
            if 0 <= x < 150 and height - 144 <= y <= height:
                self.command(('menu',))
            elif 0 <= x <= width and 0 <= y <= height:
                y -= getattr(renderer, 'dy', 0) if tall else 0
                cell = None if game.phase != PLAY else renderer.cell_at(x, y)
                renderer.cursor_shown = False
                if game.phase != PLAY or cell is not None:
                    self._attempt(lambda: self.session.answer(cell))
            return True
        if (action and action.name == 'x360_leash' and not self.menu_open and not self.error and not asking
                and (event.type == pygame.MOUSEMOTION
                     or (event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1))):
            self._leash_pointer(event)
            return True
        if (action and action.name == 'hss_bubbles' and not self.menu_open and not self.error and not asking
                and (event.type == pygame.MOUSEMOTION
                     or (event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1))):
            self._bubbles_pointer(event)
            return True
        if (action and action.name == 'x360_puzzle' and not self.menu_open and not self.error and not asking
                and (event.type == pygame.MOUSEMOTION
                     or (event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1))):
            self._puzzle_pointer(event)
            return True
        if (action and action.name == 'football' and not self.menu_open and not self.error and not asking
                and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            if self._football().__class__ is HdFootballRenderer:
                hd = self.football_hd
                # Its canvas (HD's 768 x 1024, or the frame's shape: desktop_football_hd) over the frame; the gear at
                # its bottom, the plays `dy` below HD's place.
                frame = self.bg_viewport if hd.fills_frame else self.picture_frame
                width, height = hd.canvas_size()
                x = (event.pos[0] - frame.x) * width / frame.width
                y = (event.pos[1] - frame.y) * height / frame.height
                if 0 <= x < 150 and height - 144 <= y <= height:
                    self.command(('menu',))
                elif 0 <= x <= width and 0 <= y <= height:
                    self._attempt(lambda: self.session.answer(hd.hit((x, y - hd.dy))))
                return True
            x = (event.pos[0] - self.viewport.x) * 320 / self.viewport.width
            y = (event.pos[1] - self.viewport.y) * 480 / self.viewport.height
            if 0 <= x <= 320 and 0 <= y <= 480:
                self._attempt(lambda: self.session.answer(self.football_renderer.hit((x, y))))
            return True
        if (action and action.name == 'word_grid' and not self.menu_open and not self.error and not asking
                and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
                and (event.type == pygame.MOUSEMOTION or event.button == 1)):
            hd = self._word_grid().__class__ is HdWordRenderer
            if hd:
                word = self.word_hd
                # Its canvas (HD's 768 x 1024, or the frame's shape: desktop_word_hd) over the frame; the gear at its
                # bottom, the board `dy` below HD's place.
                frame = self.bg_viewport if word.fills_frame else self.picture_frame
                width, height = word.canvas_size()
                x = (event.pos[0] - frame.x) * width / frame.width
                y = (event.pos[1] - frame.y) * height / frame.height
                (cx, cy), radius = self.GEAR_FRAME_CENTRE, self.GEAR_FRAME_RADIUS     # (in points, twice the units)
                gear = (x - 2 * cx) ** 2 + (y - (height - FRAME_UNITS[1] * 2) - 2 * cy) ** 2 <= (2 * radius) ** 2
                y -= word.dy
            else:
                x = (event.pos[0] - self.viewport.x) * 320 / self.viewport.width
                y = (event.pos[1] - self.viewport.y) * 480 / self.viewport.height
                gear = 0 <= x < 60 and 422 <= y < 480
            if event.type == pygame.MOUSEBUTTONDOWN and gear:
                self.command(('menu',))
            else:
                phase = {pygame.MOUSEBUTTONDOWN: 'down', pygame.MOUSEMOTION: 'move',
                         pygame.MOUSEBUTTONUP: 'up'}[event.type]
                self.grid_cursor = None
                renderer = self.word_hd if hd else self.grid_renderer
                grid = self.session.engine.word_grid
                if phase == 'move' and getattr(grid, 'dragging', False) and self.grid_last_point is not None:
                    # shshd-runtime (ROADMAP 3.19, 2026-11-29): a fast drag reports points cells apart; the cells
                    # crossed between them join the word in order, as a finger sliding over them would (the grid's own
                    # rules still decide each: adjacency, backtracking).
                    for crossed in self._grid_crossed(renderer, grid, self.grid_last_point, (x, y), hd):
                        self._attempt(lambda crossed=crossed: self.session.grid_pointer('move', crossed))
                index = renderer.hit((x, y), grid)
                self.grid_last_point = None if phase == 'up' else (x, y)
                self._attempt(lambda: self.session.grid_pointer(phase, index))
            return True
        # (stopped by an error, the menu drawn is the classic one: _present)
        if self.menu_open and self.pause_hd.available() and not self.error and self._pause_mouse(event):
            return True
        if self.menu_open and event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_F5, pygame.K_F9):
                self.command(('save' if event.key == pygame.K_F5 else 'load',))
            elif self.pause_hd.available() and not self.error:
                command = self.pause_hd.key(event.key)
                if command is not None and command[0] == 'pause_volume':
                    volume = self.music_volume if command[1] == 'music' else self.sound_volume
                    self._set_volume(command[1], volume + command[2])
                elif command is not None:
                    self.command(command)
            else:
                targets = [command for _, command in self.buttons]
                focus = self.menu_focus if self.menu_focus in targets else None
                if focus_step(event.key):
                    self.menu_focus = step_focus(targets, focus, focus_step(event.key))
                elif event.key in KEYS_ACTIVATE and focus is not None:
                    self.command(focus)
                elif event.key in KEYS_ACTIVATE and targets:
                    self.menu_focus = targets[0]    # nothing highlighted: Enter shows where it is (ROADMAP 3.74)
            return True
        if self.menu_open and event.type in (pygame.MOUSEWHEEL, pygame.TEXTINPUT):
            return True
        # Native table rows remain selected under the finger and dispatch on
        # release. Keep the originating panel/deal so expiry cannot answer a
        # successor, and dragging off a row cannot activate a different one.
        if ((self.menu_open or action and action.name in ('choice', 'word_game'))
                and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
                and (event.type == pygame.MOUSEMOTION or event.button == 1)):
            x = (event.pos[0] - self.viewport.x) * SIZE[0] / self.viewport.width
            y = (event.pos[1] - self.viewport.y) * SIZE[1] / self.viewport.height
            hit = (next((command for rect, command in self.buttons if self._button_hit(rect, command, x, y)), None)
                   if self.viewport.collidepoint(event.pos) else None)
            phase = {pygame.MOUSEBUTTONDOWN: 'down', pygame.MOUSEBUTTONUP: 'up',
                     pygame.MOUSEMOTION: 'move'}[event.type]
            if event.type == pygame.MOUSEMOTION:
                self.choice_focus = self.menu_focus = None
            if self._choice_drag(phase, y):
                return True
            command = self.press.update(phase, hit, self._press_token())
            if command is not None:
                self.command(command)
            return True
        if event.type == pygame.KEYDOWN:
            self.press.cancel()
            # The letter shortcuts are letters while a name is typed (owner, 2026-11-07: a name with a `u` undid the game).
            typing = action is not None and action.name == 'text_input'
            if typing and self._keyboard_key(action, event):
                return True
            if event.key == pygame.K_n and not typing and self.skip_ahead_on and self._skip_ahead_ready():
                self._skip_ahead()
            if event.key == pygame.K_u and not typing and self._undo_ready():
                self._undo()
                return True
            if event.key == pygame.K_h and not typing and getattr(self.session, 'history', None) and self.pause_hd.available():
                self.command(('history',))                       # G1: the pause menu's History page, at once
                return True
            rows = (self._choice_focus_rows(action, asking)
                    if event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
                    else [])
            if event.key in (pygame.K_F5, pygame.K_F9):
                self.command(('save' if event.key == pygame.K_F5 else 'load',))
            elif event.key in (pygame.K_UP, pygame.K_DOWN) and rows:
                self._move_choice_focus(rows, -1 if event.key == pygame.K_UP else 1)
            elif (event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
                    and any(row.index == self.choice_focus for row in rows)):
                self.command(('choose', self.choice_focus))
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and rows:
                # Nothing highlighted on a choice: Enter (a controller's confirm) shows where the first one is, as the
                # pause menu and windows do (ROADMAP 3.74, 2026-12-17: it did nothing until the D-pad moved)
                self._move_choice_focus(rows, 1)
            elif event.key == pygame.K_RETURN and self._offers_report() and not self.menu_open:
                self.command(('report',))           # (a controller's confirm too)
            elif event.key == pygame.K_RETURN or (event.key == pygame.K_SPACE and action and action.name != 'text_input'):
                self.command(('continue',))
            elif action and action.name == 'character_picker' and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                # Left / Right bring the previous / next portrait (by its original place) to the front, as tapping it
                # does; Enter confirms. Keyboard play is this player's addition.
                picker = self.session.engine.character_picker
                if picker is not None and picker.characters and not picker.moving:
                    step = 1 if event.key == pygame.K_RIGHT else -1
                    self.command(('choose', (picker.selected + step) % len(picker.characters)))
            elif action and action.name == 'character_picker' and (pygame.K_1 <= event.key <= pygame.K_9 or event.key == pygame.K_0):
                picker = self.session.engine.character_picker
                # 1-9, and 0 for a tenth (a translated pack's ten photos, BREW's M.A.S.H.; owner, 2026-11-07).
                # Keys wait for a running swap to end (CharacterPicker.moving): mashed keys left the rings misplaced.
                index = 9 if event.key == pygame.K_0 else event.key - pygame.K_1
                if index < len(picker.characters) and not picker.moving:
                    self.command(('choose', index))
            elif action and (action.name in ('choice', 'word_game', 'football') or asking) and pygame.K_1 <= event.key <= pygame.K_9:
                index = event.key - pygame.K_1
                if asking:
                    if index < len(self.host_prompt['options']):
                        self.command(('choose', index))
                elif action.name == 'football' or (action.name == 'word_game' and index < len(self.session.engine.word_game.options)) or (action.name == 'choice'
                        and index < len(action.details['options']) and action.details['enabled'][index]):
                    self.command(('choose', index))
            elif action and action.name == 'text_input' and event.key == pygame.K_BACKSPACE:
                self._erase_input(action)
            elif event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
                delta = -60 if event.key in (pygame.K_UP, pygame.K_PAGEUP) else 60
                self.scroll = min(self.max_scroll, max(0, self.scroll + delta))
        elif event.type == pygame.TEXTINPUT and action and action.name == 'text_input':
            self._type_text(action, event.text)
        elif event.type == pygame.MOUSEWHEEL:
            self.press.cancel()
            self.scroll = min(self.max_scroll, max(0, self.scroll - event.y * 40))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._gear_hit(event.pos):
                self.command(('menu',))
            elif self.viewport.collidepoint(event.pos):
                x = (event.pos[0] - self.viewport.x) * SIZE[0] / self.viewport.width
                y = (event.pos[1] - self.viewport.y) * SIZE[1] / self.viewport.height
                for rect, command in self.buttons:
                    if self._button_hit(rect, command, x, y):
                        self.command(command)
                        break
            elif getattr(self, 'bg_viewport', None) is not None and self.bg_viewport.collidepoint(event.pos):
                # Outside the column but in the frame (HD's margins; a taller frame's height above the column): a
                # screen that continues on a tap anywhere in the column does here too, as HD's whole view does.
                whole = pygame.Rect(0, 0, *SIZE)
                if any(command == ('continue',) and rect.contains(whole) for rect, command in self.buttons):
                    self.command(('continue',))
        self._sync_text_input()
        return True

    # HD's gear (pack 155 frame 58, 74 x 72 units placed at (-3.5, 441)) sits flush with the frame's left and bottom
    # edges, partly in the 32-unit margin outside the UI column, so its touch area is tested in frame units, not column
    # units. Its frame is mostly transparent: the gear itself fills (0, 462)-(47, 511), centred at (23.5, 486.5), 26.4
    # units at most from the centre (the pressed glow 30.8). The touch area is that circle at the glow's radius; the
    # frame's box and the column buttons' rect (-32, 422, 92, 58) reached twice as far right and 24 units above, so taps
    # on the bar opened the pause menu (owner, 2026-11-07).
    GEAR_FRAME_CENTRE, GEAR_FRAME_RADIUS = (23.5, 486.5), 30

    def _hd_gear_shown(self):
        try:
            return self.dialogue_renderer.hd_bar() is not None
        except (AttributeError, ValueError, pygame.error):
            return False

    def _gear_hit(self, position):
        if not any(command == ('menu',) for _, command in self.buttons) or self.menu_open or not self._hd_gear_shown():
            return False
        # The gear is at the frame's bottom left whatever its shape (General's Aspect Ratio), at the story's scale.
        frame = self.bg_viewport
        unit = frame.width / self.__dict__.get('_frame_width', FRAME_UNITS[0])
        x, y = (position[0] - frame.x) / unit, (position[1] - frame.bottom) / unit + FRAME_UNITS[1]
        (cx, cy), radius = self.GEAR_FRAME_CENTRE, self.GEAR_FRAME_RADIUS
        return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2

    def _button_hit(self, rect, command, x, y):
        """A button under column point (x, y). With HD's gear, the gear's own button is `_gear_hit`, not its rect."""
        if command == ('menu',) and self._hd_gear_shown():
            return False
        return rect.collidepoint(x, y)

    # -- warping through the story tree (SHSDTView touchesEnded / SHSDTTitleOverView / SHSDTHelpOverView) --------

    # -- a choice too long for its panel (hd_choice: the rows that don't fit scroll) ------------------------------------

    choice_drag = None          # [y at the press (column units), scroll then, moved] while a finger is down on a choice
    CHOICE_DRAG_START = 4       # column units a finger moves before it scrolls the rows instead of pressing one

    def _choice_drag(self, phase, y):
        """A drag scrolls a choice's rows when they don't all fit, as native's table view scrolls under the finger
        (owner, 2026-11-08: the scroll bar showed on the g54 but touch couldn't move it; only the wheel and keys did).
        Once the finger has moved it picks nothing on release, and a flick glides on (momentum, on touch hosts; owner,
        2026-11-09). A touch that catches a gliding list only stops it. True when the event was the drag's."""
        if phase == 'down':
            caught = self.choice_fling.stop()
            self.choice_drag = [y, self.scroll, False, caught] if self.max_scroll > 0 and not self.menu_open else None
            if caught and self.choice_drag is not None:
                self.press.cancel()
                return True
            return False
        drag = self.choice_drag
        if drag is None:
            return False
        if phase == 'up':
            self.choice_drag = None
            if drag[2]:
                self.choice_fling.release()
            if drag[2] or drag[3]:
                self.press.cancel()
                return True
            return False
        if not drag[2] and abs(y - drag[0]) < self.CHOICE_DRAG_START:
            return drag[3]
        if not drag[2]:
            drag[2] = True
            self.press.cancel()
        self.scroll = min(self.max_scroll, max(0, drag[1] - (y - drag[0]) * 1.5))
        self.choice_fling.track(self.scroll)
        return True

    def _coast_choice(self):
        """Each frame: a flicked choice's rows gliding on, until they slow to nothing or reach the first or last row."""
        fling = getattr(self, 'choice_fling', None)
        if fling is None:
            return
        if getattr(self, 'max_scroll', 0) <= 0:
            fling.stop()
            return
        values = fling.step(self.scroll)
        if values is not None:
            self.scroll = min(self.max_scroll, max(0, values[0]))
            fling.settled(self.scroll)

    # -- the panels with a controller or the keyboard (ROADMAP 3.74 stage 5, reference/CONTROLLER_PLAN.md G6) --------
    # A highlight on what the panels show that a tap reaches: the tree's scenes, Rewind and Fast Forward, and the wall's
    # linked posts. The D-pad (or the arrows) moves it to the nearest one that way, or scrolls the panel when there is
    # none; confirm warps or opens; LB / RB (Page Up / Down) scroll the panel it is on; the triggers zoom the tree. Over
    # the screen the panels take the keys while they are up; beside the game a controller's Back moves the highlight
    # onto them, and Back or B gives the keys back to the story (the keyboard's Tab still closes them there).
    panel_focus = None          # (what it is: ('tree', command) | ('wall', url), its last centre in the window)
    panel_keys = False          # the panels beside the game have the keys
    PANEL_KEY_SCROLL = 60       # points a D-pad press scrolls a panel with nothing further that way

    def _panels_beside_ready(self):
        return (self.panels_open and self.panels_progress >= 1 and not self.panels_overlay and not self.menu_open
                and not self.error and self.side_panels.available())

    def _panels_beside_event(self, event):
        """Keys for the panels beside the game: a controller's Back hands them the keys, and while they have them every
        key is theirs but Start (pause). True when the event was used up."""
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.panel_keys, self.panel_focus = False, None
            return False
        if event.type != pygame.KEYDOWN:
            return False
        pad = getattr(event, 'controller', None)
        if not self._panels_beside_ready():
            self.panel_keys = False
            return False
        if not self.panel_keys:
            if pad == 'back' and event.key == pygame.K_TAB:
                self.panel_keys, self.panel_focus = True, None
                self._panel_focus_first(self._panel_targets())
                self._menu_sound()
                return True
            return False
        if pad == 'start':
            self.panel_keys = False
            return False                                    # (Start pauses, as anywhere)
        if event.key in (pygame.K_ESCAPE, pygame.K_TAB):
            self.panel_keys, self.panel_focus = False, None
            self._menu_sound()
            return True
        self._panel_key(event)
        return True

    def _panel_targets(self):
        panels = self.side_panels
        tree = [(rect, ('tree', command)) for rect, command in panels.tree_targets] if panels.tree_rect is not None else []
        wall = [(rect, ('wall', url)) for rect, url in panels.wall_targets] if panels.wall_rect is not None else []
        return tree + wall

    def _panel_focused(self, targets):
        """The highlighted (rect, what) among `targets`, or None when it is off the panels now."""
        if self.panel_focus is None:
            return None
        what, (fx, fy) = self.panel_focus
        found = [t for t in targets if t[1] == what]
        if not found:
            return None
        rect, _ = min(found, key=lambda t: abs(t[0].centerx - fx) + abs(t[0].centery - fy))
        self.panel_focus = (what, rect.center)
        return rect, what

    def _panel_focus_first(self, targets):
        """The highlight's first place: by where it last was, else on the current scene, else the first target."""
        if not targets:
            self.panel_focus = None
            return
        if self.panel_focus is not None:
            fx, fy = self.panel_focus[1]
            rect, what = min(targets, key=lambda t: abs(t[0].centerx - fx) + abs(t[0].centery - fy))
        else:
            current = self.session.engine.dt_view.current
            rect, what = next((t for t in targets if t[1][0] == 'tree' and t[1][1][0] == 'node'
                               and t[1][1][1] is current), targets[0])
        self.panel_focus = (what, rect.center)

    def _panel_key(self, event):
        """A key on the panels; True when it was theirs."""
        key, pad = event.key, getattr(event, 'controller', None)
        panels = self.side_panels
        targets = self._panel_targets()
        focus = self._panel_focused(targets)
        step = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}.get(key)
        if step is not None:
            if focus is None:
                self._panel_focus_first(targets)
                return True
            (fx, fy), (dx, dy) = focus[0].center, step

            def reach(rect):
                """(how far that way, how far off to the side) to `rect`: the side measured to its nearest edge, so a
                wide bar (Rewind, Fast Forward) is straight up or down from any scene under it."""
                along = (rect.centerx - fx) * dx + (rect.centery - fy) * dy
                if dx:
                    side = max(rect.top - fy, fy - rect.bottom, 0)
                else:
                    side = max(rect.left - fx, fx - rect.right, 0)
                return along, side
            ahead = [(reach(t[0]), t) for t in targets if t[1] != focus[1]]
            ahead = [(a, side, t) for (a, side), t in ahead if a > 4 and side <= a]     # (within 45 degrees)
            if ahead:
                _, _, (rect, what) = min(ahead, key=lambda c: c[0] + 2 * c[1])
                self.panel_focus = (what, rect.center)
            elif focus[1][0] == 'tree':
                panels.scroll_tree(dy * self.PANEL_KEY_SCROLL, dx * self.PANEL_KEY_SCROLL)
            elif dy:
                panels.scroll_wall(dy * self.PANEL_KEY_SCROLL)
            return True
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if focus is None:
                self._panel_focus_first(targets)
            elif focus[1][0] == 'tree':
                self._tree_target(focus[1][1])
            else:
                self._wall_link(focus[1][1])
            return True
        if key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            which = focus[1][0] if focus is not None else ('tree' if panels.tree_rect is not None else 'wall')
            rect = panels.tree_rect if which == 'tree' else panels.wall_rect
            if rect is not None:
                scale = (panels.tree_scale if which == 'tree' else panels.wall_scale) or 1.0
                page = (-1 if key == pygame.K_PAGEUP else 1) * rect.height * .6 / scale
                if which == 'tree':
                    panels.scroll_tree(page)
                else:
                    panels.scroll_wall(page)
            return True
        if pad in ('lt', 'rt'):
            if panels.tree_rect is not None:
                at = focus[0].center if focus is not None and focus[1][0] == 'tree' else panels.tree_rect.center
                panels.zoom_tree(1 if pad == 'rt' else -1, at)
            return True
        return False

    def _draw_panel_focus(self):
        focus = self._panel_focused(self._panel_targets())
        if focus is not None:
            pygame.draw.rect(self.window, (255, 214, 102), focus[0].inflate(8, 8), 3, border_radius=6)

    tree_drag = None            # [pointer, scroll (y, x) at the start, moved] while a finger is down on the tree

    def _tree_pointer(self, event):
        """The wheel and a drag scroll a tree taller than its panel; a drag that moved is not a tap."""
        panels = self.side_panels
        area = panels.tree_rect
        if area is None:
            return False
        s = panels.tree_scale or 1.0
        if event.type == pygame.MOUSEWHEEL:
            if not area.collidepoint(pygame.mouse.get_pos()):
                return False
            self.tree_fling.stop()
            if pygame.key.get_mods() & pygame.KMOD_SHIFT:          # shift: the wheel scrolls instead of zooming
                panels.scroll_tree(-event.y * 40 / s, event.x * 40 / s)
            else:
                panels.zoom_tree(event.y, pygame.mouse.get_pos())
                panels.scroll_tree(0, event.x * 40 / s)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 2 and area.collidepoint(event.pos):
            panels.reset_tree_zoom()                               # the middle button fits the tree to the panel again
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and area.collidepoint(event.pos):
            # A touch that catches the gliding tree only stops it; it is not a tap on the scene under it.
            self.tree_drag = [event.pos, (panels.tree_scroll, panels.tree_scroll_x), self.tree_fling.stop()]
            return True
        elif event.type == pygame.MOUSEMOTION and self.tree_drag:
            (x, y), (down, across) = event.pos, (self.tree_drag[0], self.tree_drag[1])
            if max(abs(x - down[0]), abs(y - down[1])) > 6:
                self.tree_drag[2] = True
            if self.tree_drag[2]:
                panels.tree_scroll = across[0] - (y - down[1]) / s
                panels.tree_scroll_x = across[1] - (x - down[0]) / s
                panels.tree_follow = False
                self.tree_fling.track(panels.tree_scroll, panels.tree_scroll_x)
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.tree_drag:
            dragged, self.tree_drag = self.tree_drag[2], None
            if dragged:
                self.tree_fling.release()
            return dragged
        return False

    # -- the faceplace wall (`SHSFSView`'s scroll view and `SHSFSMessageContentView touchesEnded:`) -------------------

    wall_drag = None            # [pointer, scroll at the start, moved] while a finger is down on the wall

    def _wall_pointer(self, event):
        """The wheel and a drag scroll the wall; a tap (a touch that did not move) on a linked message opens its
        link -- natively straight to the browser (`SHSFSMessageContentView touchesEnded:`), but through the app's
        own "Exit Game?" confirmation first when one is available (`self.notice_stack`; see its own setup note),
        this player's own addition."""
        panels = self.side_panels
        area = panels.wall_rect
        if area is None:
            return False
        s = panels.wall_scale or 1.0
        if event.type == pygame.MOUSEWHEEL:
            if not area.collidepoint(pygame.mouse.get_pos()):
                return False
            self.wall_fling.stop()
            panels.scroll_wall(-event.y * 40 / s)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and area.collidepoint(event.pos):
            # As the tree's: catching the gliding wall is not a tap on a link.
            self.wall_drag = [event.pos, panels.wall_scroll, self.wall_fling.stop()]
            return True
        if event.type == pygame.MOUSEMOTION and self.wall_drag:
            down = self.wall_drag[0]
            if max(abs(event.pos[0] - down[0]), abs(event.pos[1] - down[1])) > 6:
                self.wall_drag[2] = True
            if self.wall_drag[2]:
                panels.wall_scroll = self.wall_drag[1] - (event.pos[1] - down[1]) / s
                panels.wall_scrolled_at = pygame.time.get_ticks()
                self.wall_fling.track(panels.wall_scroll)
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.wall_drag:
            dragged, self.wall_drag = self.wall_drag[2], None
            if dragged:
                self.wall_fling.release()
            if not dragged:
                url = next((url for rect, url in panels.wall_targets if rect.collidepoint(event.pos)), None)
                if url:
                    self._wall_link(url)
            return dragged or area.collidepoint(event.pos)
        return False

    def _wall_link(self, url):
        """A tap on a wall post's link: "Exit Game?" first where the game has that window, else the link."""
        self._close_panels_now()        # (over the screen they'd hide the window and take its taps)
        found = self._game_link(url)
        if found is not None:
            self._offer_game(found)         # (ROADMAP 3.67: Faceplace's CoD and Pogo Games posts)
            return
        self._offer_link(url)

    def _wall_perform(self, number):
        """`SHSEngine::doMenuEngineAction` action 18 ("Exit Game?" -> Yes; CoD: menu 16's action 24): the only action menu 17's two buttons
        ever reach here -- its "No" button is a plain back step, popped by `MenuStack.press()` itself without
        calling this (the Decision Tree's "Locked" notice, menu 28, is the same: its one OK button is also a
        plain back step, so `self.notice_stack`'s shared `perform` callback never runs for it either)."""
        self.notice_stack.clear()
        asked = (self._asked or {}).pop(number, None)
        if asked is not None:
            asked()                                 # (G3: a question of this player's own, answered Yes)
            return
        if number == self.exit_action and self.wall_link:
            self._open_link(self.wall_link)

    notice_focus = None             # the notice window's button the arrow keys (or a controller) have highlighted

    def _notice_key(self, key):
        """Keys while a notice window is open: the arrows highlight its buttons and Enter presses the highlighted one;
        with none highlighted, Enter presses a window's only button, or highlights the first of several (Escape steps
        back: handle_event)."""
        if self.notice_ms < PAUSE_OPEN_MS:
            return
        targets = [command for _, command in self.notice_windows.hits]
        focus = self.notice_focus if self.notice_focus in targets else None
        if focus_step(key):
            self.notice_focus = step_focus(targets, focus, focus_step(key))
        elif key in KEYS_ACTIVATE and targets:
            if focus is None and len(targets) > 1:
                self.notice_focus = targets[0]
                return
            self.notice_focus = None
            self.notice_stack.press(self.notice_data.action((focus or targets[0])[1]))

    def _arena_renderer(self):
        """New Rules' arena, told how tall the frame is in the window so it scales its art up to there: in the X360
        look where the "Use X360 Arena Skin" switch is on and the X360 addon is imported, else New Rules' own."""
        renderer = (self.x360_arena_renderer if self.arena_skin and self.x360_arena_switch()
                    else self.nr_arena_renderer)
        viewport = getattr(self, 'picture_frame', None)
        if viewport is not None:
            renderer.target_height = viewport.height
        return renderer

    def _arena_tap(self, action, x, y, height=1024):
        """The command for a click at (x, y) in frame pixels (768 wide, `height` tall: 1024 at 3:4) on New Rules' arena:
        the gear, bottom left, opens the pause menu as on football's frame; Sequences' items (their number keys, 765) and
        the info box take clicks. Anywhere else a tap is the OK key, the only key the turning games play by (owner,
        2026-10-31)."""
        if 0 <= x < 150 and height - 144 <= y <= height:
            return ('menu',)
        if not (0 <= x <= 768 and 0 <= y <= height):
            return None
        command = self._arena_renderer().hit((x, y))
        if command is None and action.name == 'arena_frame':
            command = ('arena_key', -5)
        return command

    def _arena_key(self, event):
        """New Rules' arena by keys (a controller's arrive as these, gamepad.py): Enter / Space (a controller's
        confirm) are its OK, the arrows its joystick, Backspace its right soft key and 0-9 its number keys; on its menu
        the arrows move the highlight and Enter picks. Escape stays the pause menu. True when the key was one."""
        action = self.session.pending
        if (action is None or action.name not in ARENA_ACTIONS or self.menu_open or self.error
                or self.host_prompt is not None):
            return False
        key = event.key
        if action.name in ('arena_entrance', 'arena_exit'):
            return key in ARENA_KEYS or key in ARENA_NUMBER_KEYS          # New Rules takes no keys meanwhile
        if action.name == 'arena_frame' and self._arena_pad(event):
            return True
        if action.name == 'arena_frame':
            code = ARENA_KEYS.get(key)
            if code is None:
                code = ARENA_NUMBER_KEYS.get(key)
            if code is None:
                return False
            self.command(('arena_key', code))
            return True
        if action.name == 'arena_menu' and key in (pygame.K_UP, pygame.K_DOWN):
            self._arena_renderer().move_focus(action, -1 if key == pygame.K_UP else 1)
            return True
        if key in KEYS_ACTIVATE:
            focus = self._arena_renderer().focus(action)
            self.command(('arena_answer', focus if focus is not None else 0))
            return True
        return False

    def _arena_pad(self, event):
        """Sequences with a controller (owner, 2026-11-17): it is played on the number keys 1-6 around the ring (765),
        and a controller has none. While they show and the game runs, the D-pad (or stick) moves a highlight around
        them, in their order round the ring, and confirm presses the highlighted one; before the first move, and while
        a bubble shows ("Press OK to start"), confirm is OK as always. Keyboards, touch and the other arena games are
        unchanged. True when the event was used."""
        from .desktop_nr_arena import KEYPAD
        arena = getattr(self.session.engine, 'nr_arena', None)
        renderers = [r for r in (getattr(self, 'nr_arena_renderer', None), getattr(self, 'x360_arena_renderer', None))
                     if r is not None]
        if arena is None or not arena.keypad or arena.time_up or not renderers:
            for renderer in renderers:
                renderer.pad_cursor = None
            return False
        if getattr(event, 'controller', None) is None:
            return False
        cursor = renderers[0].pad_cursor
        step = {pygame.K_RIGHT: 1, pygame.K_DOWN: 1, pygame.K_LEFT: -1, pygame.K_UP: -1}.get(event.key)
        if step is not None:
            cursor = 0 if cursor is None else (cursor + step) % len(KEYPAD)
            for renderer in renderers:
                renderer.pad_cursor = cursor
            return True
        if event.key in KEYS_ACTIVATE and cursor is not None and not any(arena.bubbles):
            # (a bubble, "Press OK to start" among them, waits for OK: confirm stays OK while one shows)
            self.command(('arena_key', 48 + int(KEYPAD[cursor])))
            return True
        return False

    def _football_input(self):
        action = self.session.pending
        return (action is not None and action.name == 'football' and not self.menu_open and not self.error
                and self.host_prompt is None)

    def _slot_key(self, event):
        """The slot machine and Diss Practice take one input: Enter, Space or a controller's confirm. True when the key
        was one."""
        action = self.session.pending
        if (action is None or action.name not in ('x360_slot', 'x360_diss', 'x360_battle', 'brew_catch') or self.menu_open or self.error
                or self.host_prompt is not None or event.key not in KEYS_ACTIVATE):
            return False
        self._attempt(lambda: self.session.answer(None))
        return True

    def shs11_renderer(self, action):
        """What draws an SHS '11 game: its own look, or the word game's with the switch on and its art there."""
        game = self.session.engine.shs11_memory if action.name == 'shs11_memory' else None
        stands_in = game is not None and game.grid          # in a grid's place it always has a grid's look (owner, 2026-11-04)
        # A Creator episode's Memory, or its Reflex with the author's own icons, with no '11 addon: the same grid look, from SHS
        # HD's art alone (owner, 2026-11-17).
        bare = self.shs11_hd is not None and not self.shs11_hd.has_addon()
        if self.shs11_hd is not None and (self.shs11_hd.art_available() if stands_in or bare
                                          else self.word_grid_skin and self.shs11_hd.available()):
            return self.shs11_hd
        return self.shs11_memory_renderer if action.name == 'shs11_memory' else self.shs11_reflex_renderer

    PRIMED_PACK = 31600             # SHS '11's translated stories (ADDON_FEATURE_PACKS)

    def _prime_games(self):
        """shshd-runtime: in an SHS '11 story, the art its games draw with, loaded a step a frame while a line sits still
        (the dialogue's layer unchanged), so a game's first frame has little left to load (owner, 2026-11-12: a hitch
        as one opened; the Word Grid skin's fonts and haze took a PC 100 ms in that frame). Whichever look the games
        will wear; a step that fails ends it, and the game loads what it needs as before."""
        resources = self.session.resources
        if (getattr(resources, 'record', None) or {}).get('pack_id') != self.PRIMED_PACK:
            return
        if not getattr(self.dialogue_renderer, 'still', False):
            return
        key = (id(resources), self.word_grid_skin)
        priming = self.__dict__.get('_priming')
        if priming is None or priming[0] != key:
            renderers = [self.shs11_memory_renderer, self.shs11_reflex_renderer]
            if self.shs11_hd is not None and self.word_grid_skin:
                renderers.insert(0, self.shs11_hd)
            background = self.session.engine.panel.background_id
            steps = (step for renderer in renderers for step in renderer.prime_steps(background))
            priming = self._priming = (key, steps)
        try:
            next(priming[1])()
        except StopIteration:
            self._priming = (key, iter(()))
        except Exception as error:      # noqa: BLE001 -- only a head start: the game loads it itself if this can't
            logging.warning('Preparing the minigames stopped: %s', error)
            self._priming = (key, iter(()))

    def _warm_shs11_sounds(self, game, kind=''):
        """Decode a game's sounds as it opens ('11's and the X360 turntable's), so that the first of each isn't decoded
        in the frame it plays in: one a frame (all in its first frame was a hitch on a phone as a game opened, owner
        2026-11-12); its opening plays none, and any played sooner is decoded then, as it would be anyway."""
        if not self.sound_enabled:
            return
        if game is not self._shs11_warmed:
            self._shs11_warmed = game
            if kind in ('x360_diss', 'x360_battle'):     # the X360 turntable's (Diss Practice, the Diss Battle): its hits, 2026-11-16
                assets = (*X360_SOUND_GOOD, X360_SOUND_BAD, X360_SOUND_REMIX)     # (g54: a first YEAH! cost 128 ms)
            else:
                hd_sounds = getattr(game, 'grid', False) or self.session.shs11_hd_sounds
                assets = [a for assets in GRID_SOUNDS.values() for a in assets] if hd_sounds else SHS11_GAME_SOUNDS
            self._shs11_to_warm = list(dict.fromkeys(assets))
        if self._shs11_to_warm:
            asset = self._shs11_to_warm.pop(0)
            try:
                self._sound(asset, lambda name=asset: self.session.resources.read_asset(name))
            except (ContentError, pygame.error) as error:
                logging.warning('Sound %s cannot be played: %s', asset, error)

    _shs11_warmed = None
    _shs11_to_warm = ()

    def _shs11_game(self, action):
        """(The SHS '11 game in play, its renderer)."""
        game = self.session.engine.shs11_memory if action.name == 'shs11_memory' else self.session.engine.shs11_reflex
        return game, self.shs11_renderer(action)

    def _memory_key(self, event):
        """SHS '11's games: 1 to 9 pick their cells, as '11's keys do. The arrows, WASD and a D-pad move a cursor over the grid and
        Enter, Space or confirm pick under it, or go on from the tutorial's boxes. True when the key was one."""
        action = self.session.pending
        if (action is None or action.name not in ('shs11_memory', 'shs11_reflex') or self.menu_open or self.error
                or self.host_prompt is not None):
            return False
        game, renderer = self._shs11_game(action)
        playing = game.phase == PLAY
        cell = MEMORY_DIGITS.get(event.key)
        if cell is not None:
            if playing:
                renderer.cursor = cell
                self._attempt(lambda: self.session.answer(cell))
            return True
        if event.key in KEYS_ACTIVATE:
            chosen = renderer.cursor if playing else None
            self._attempt(lambda: self.session.answer(chosen))
            return True
        move = MEMORY_MOVES.get(event.key)
        if move is None:
            return False
        if playing:
            column, row = renderer.cursor % 3, renderer.cursor // 3
            renderer.cursor = (row + move[1]) % 3 * 3 + (column + move[0]) % 3
            renderer.cursor_shown = True
        return True

    def _leash_ready(self):
        action = self.session.pending
        return (action is not None and action.name == 'x360_leash' and not self.menu_open and not self.error
                and self.host_prompt is None)

    def _leash_key(self, event):
        """The leash game: OK starts it; the arrows, WASD and a controller's D-pad shake it. A controller's stick reads as
        arrows too, but _leash_stick reads it for itself. True when the key was one."""
        if not self._leash_ready():
            return False
        if event.key in KEYS_ACTIVATE:
            self._attempt(lambda: self.session.answer(None))
            return True
        direction = LEASH_KEYS.get(event.key)
        if direction is None:
            return False
        button = getattr(event, 'controller', None)
        if button is None or pygame.gamepads().holding(button):
            self.session.engine.x360_leash.shake(direction)
        return True

    def _leash_stick(self):
        """The leash game, each frame: a controller's sticks, read as the prototype reads its one. The prototype reads the
        right stick only (MS4 `FUN_82141778`, input/aim* bound to sThumbRX/RY; 2026-11-17); the left one shakes too, as it
        did here before, a convenience. One shake counts a frame (LeashGame.shake), as natively."""
        if not self._leash_ready() or self._game_covered():
            self.leash_anchor = None
            return
        pads = pygame.gamepads()
        sticks = [*pads.right_sticks.values(), *pads.sticks.values()] if pads is not None else []
        for x, y in sticks:
            direction = stick_direction(x, y)
            if direction is not None:
                self.session.engine.x360_leash.shake(direction, SHAKE_WINDOW_STICK_MS)

    def _leash_pointer(self, event):
        """The leash game's mouse and touch: a press is OK, or the gear; holding it and dragging back and forth shakes."""
        x, y, height = self._game_point(event.pos, self.x360_leash_renderer)
        if event.type == pygame.MOUSEBUTTONUP:
            self.leash_anchor = None
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if 0 <= x < 150 and height - 144 <= y <= height:
                self.command(('menu',))
            elif (0 <= x <= 768 and 0 <= y <= height) or self.bg_viewport.collidepoint(event.pos):
                self.leash_anchor = (x, y)
                self._attempt(lambda: self.session.answer(None))
        elif self.leash_anchor is not None:
            direction = drag_direction(self.leash_anchor, x, y)
            if direction is not None:
                self.leash_anchor = (x, y)
                self.session.engine.x360_leash.shake(direction)

    def _game_point(self, pos, renderer):
        """(x, y, height): window point `pos` in a minigame canvas's pixels, and the canvas's height. HD's 768 x 1024 at
        the frame's bottom (picture_frame), or a canvas going on below it to the frame's bottom (`renderer`'s
        extended_below: the X360's in a taller frame), whose top is that 3:4's, centred."""
        if renderer is not None and getattr(renderer, 'extended_below', False):
            frame = self.bg_viewport
            height = renderer.canvas_size()[1]
            k = frame.width / 768
            return (pos[0] - frame.x) / k, (pos[1] - frame.bottom) / k + height, height
        frame = self.picture_frame
        return (pos[0] - frame.x) * 768 / frame.width, (pos[1] - frame.y) * 1024 / frame.height, 1024

    def _puzzle_ready(self):
        action = self.session.pending
        return (action is not None and action.name == 'x360_puzzle' and not self.menu_open and not self.error
                and self.host_prompt is None)

    def _puzzle_key(self, event):
        """The jewel puzzle: OK starts it, is held to drag, and goes on past the score; the arrows, WASD and a controller's
        D-pad or stick move the cursor, repeating while held. True when the key was one."""
        if not self._puzzle_ready():
            return False
        if event.key in KEYS_ACTIVATE:
            self.puzzle_pad = getattr(event, 'controller', None) is not None
            self._attempt(lambda: self.session.answer(None))
            return True
        direction = LEASH_KEYS.get(event.key)
        if direction is None:
            return False
        self.session.engine.x360_puzzle.move(direction)
        if getattr(event, 'controller', None) is None:          # (a controller's direction repeats by itself)
            self.puzzle_key = (event.key, direction, REPEAT_DELAY_MS)
        return True

    def _puzzle_key_up(self, event):
        if self.puzzle_key is not None and self.puzzle_key[0] == event.key:
            self.puzzle_key = None
        action = self.session.pending
        if event.key in KEYS_ACTIVATE and action is not None and action.name == 'x360_puzzle':
            self.session.engine.x360_puzzle.release()

    def _puzzle_frame(self, elapsed_ms):
        """The jewel puzzle, each frame: a held key's repeats, and a controller's confirm let go."""
        action = self.session.pending
        if action is None or action.name != 'x360_puzzle':
            self.puzzle_key, self.puzzle_pad = None, False
            return
        game = self.session.engine.x360_puzzle
        if not self._puzzle_ready():
            game.let_go()
            self.puzzle_key, self.puzzle_pad = None, False
            return
        if self.puzzle_pad:
            pads = pygame.gamepads()
            if pads is None or not pads.holding('confirm'):
                game.release()
                self.puzzle_pad = False
        if self.puzzle_key is not None:
            key, direction, left = self.puzzle_key
            left -= elapsed_ms
            if left <= 0:
                game.move(direction)
                left = REPEAT_MS
            self.puzzle_key = (key, direction, left)

    bubble_hold = None              # the bubble game: (bubble id, [(ms, x, y) of the finger lately, frame pixels])

    def _bubbles_pointer(self, event):
        """The bubble game's mouse and touch: a press on a bubble holds it, a drag carries it and letting go throws it at the
        finger's speed of its last tenth of a second; a press on a dialog's button or a slide answers it; the gear."""
        game, renderer = self.session.engine.hss_bubbles, self.hss_bubbles_renderer
        x, y = self._bubbles_point(event.pos)
        height = renderer.canvas_size()[1]
        self.round_cursor_shown = self.bubble_pad       # (the mouse or a finger: the controller's cursor goes)
        now = pygame.time.get_ticks()
        if event.type == pygame.MOUSEBUTTONUP:
            self._bubble_let_go(x, y, now)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if 0 <= x < 150 and height - 144 <= y <= height:
                self._bubble_let_go(None, None, now)
                self.command(('menu',))
            elif game.phase == 'play':
                bubble = game.bubble_at(*renderer.to_points(game, x, y))
                if bubble is not None:
                    self._attempt(lambda: self.session.hss_bubbles_move('grab', bubble))
                    self.bubble_hold = (bubble, [(now, x, y)])
            elif game.phase in ('ask', 'ready', 'goals', 'slide'):
                move = renderer.move_at(x, y)
                if move is None:
                    self._attempt(lambda: self.session.hss_bubbles_move('tap'))
                elif move in (True, False):
                    self._attempt(lambda: self.session.hss_bubbles_move('answer', move))
        elif self.bubble_hold is not None:
            bubble, trail = self.bubble_hold
            last = trail[-1]
            self._attempt(lambda: self.session.hss_bubbles_move('drag', bubble, (x - last[1]) / BUBBLE_K,
                                                                 (last[2] - y) / BUBBLE_K))
            self.bubble_hold = (bubble, [p for p in trail if now - p[0] <= 100] + [(now, x, y)])

    def _bubbles_point(self, pos):
        """Window point `pos` on the bubble game's canvas (the whole frame: fills_frame)."""
        renderer, frame = self.hss_bubbles_renderer, self.bg_viewport
        width, height = renderer.canvas_size()
        return (pos[0] - frame.x) * width / frame.width, (pos[1] - frame.y) * height / frame.height

    def _bubble_let_go(self, x, y, now):
        """Lets the held bubble go: thrown at the finger's speed over its last 100 ms (points a second, y up), or dropped
        still when there is no finger (the menu, the round gone)."""
        if self.bubble_hold is None:
            return
        bubble, trail = self.bubble_hold
        self.bubble_hold = None
        action = self.session.pending
        if action is None or action.name != 'hss_bubbles':
            return
        first = trail[0]
        seconds = (now - first[0]) / 1000
        if x is None or seconds <= 0:
            self._attempt(lambda: self.session.hss_bubbles_move('release', bubble))
            return
        vx, vy = (x - first[1]) / BUBBLE_K / seconds, (first[2] - y) / BUBBLE_K / seconds
        self._attempt(lambda: self.session.hss_bubbles_move('release', bubble, vx, vy))

    def _bubbles_frame(self, elapsed_ms=0):
        """A held bubble is let go when the round stops taking the finger (the pause menu, a prompt, the round over)."""
        action = self.session.pending
        if self.bubble_hold is not None and (action is None or action.name != 'hss_bubbles' or self.menu_open
                                             or self.error or self.host_prompt is not None):
            self._bubble_let_go(None, None, 0)
            self.bubble_pad = False
        self._bubbles_pad_frame(elapsed_ms)

    # A controller in the bubble game (ROADMAP 3.74 stage 4, CONTROLLER_PLAN.md G3): its asks take the D-pad and confirm
    # (nothing highlighted: confirm shows the first), its slides and goals confirm; in play the rounds' cursor
    # (_round_cursor_frame) moves with the D-pad or the stick, holding confirm on a bubble grabs it, moving carries it,
    # and letting go throws it at the cursor's speed of its last tenth of a second, as a finger's.
    BUBBLE_CURSOR_SPEED, BUBBLE_CURSOR_FAST = .5, 1.4     # the canvas's width a second, as ROUND_CURSOR_*
    bubble_focus = None             # the highlighted button of an ask (its index among the renderer's buttons)
    bubble_cursor = None            # the cursor's canvas point in play
    bubble_cursor_held_ms = 0
    bubble_pad = False              # (the held bubble is the controller's: let go when confirm is)

    def _bubbles_ready(self):
        action = self.session.pending
        return (action is not None and action.name == 'hss_bubbles' and not self.menu_open and not self.error
                and self.host_prompt is None and self.session.engine.hss_bubbles is not None)

    def _bubbles_key(self, event):
        """A key in the bubble game; True where it was the game's."""
        if not self._bubbles_ready():
            return False
        game, renderer = self.session.engine.hss_bubbles, self.hss_bubbles_renderer
        key, pad = event.key, getattr(event, 'controller', None) is not None
        confirm = key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
        if game.phase in ('ask', 'ready'):
            answers = [i for i, (_, move) in enumerate(getattr(renderer, 'buttons', ())) if move in (True, False)]
            if not answers:
                return False
            step = focus_step(key)
            if step:
                at = answers.index(self.bubble_focus) if self.bubble_focus in answers else None
                self.bubble_focus = answers[(0 if step > 0 else -1) if at is None
                                            else min(len(answers) - 1, max(0, at + step))]
                return True
            if confirm:
                if self.bubble_focus not in answers:
                    self.bubble_focus = answers[0]          # (nothing highlighted: confirm shows the first)
                    return True
                move = renderer.buttons[self.bubble_focus][1]
                self.bubble_focus = None
                self._attempt(lambda: self.session.hss_bubbles_move('answer', move))
                return True
            return False
        if game.phase in ('goals', 'slide') and confirm:
            self._attempt(lambda: self.session.hss_bubbles_move('tap'))
            return True
        if game.phase == 'play' and pad:
            if key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
                self._bubble_cursor_start()
                return True                                  # (the cursor follows the held D-pad: _bubbles_pad_frame)
            if confirm:
                self._bubble_cursor_start()
                x, y = self.bubble_cursor
                bubble = game.bubble_at(*renderer.to_points(game, x, y))
                if bubble is not None and self.bubble_hold is None:
                    self._attempt(lambda: self.session.hss_bubbles_move('grab', bubble))
                    self.bubble_hold, self.bubble_pad = (bubble, [(pygame.time.get_ticks(), x, y)]), True
                return True
        return False

    def _bubble_cursor_start(self):
        width, height = self.hss_bubbles_renderer.canvas_size()
        if self.bubble_cursor is None or not (0 <= self.bubble_cursor[0] <= width and 0 <= self.bubble_cursor[1] <= height):
            self.bubble_cursor = (width / 2, height / 2)
        self.round_cursor_shown = True

    def _bubbles_pad_frame(self, elapsed_ms):
        """Each frame of play with a controller: the cursor follows the D-pad or the stick, carrying a held bubble; letting
        go of confirm throws it."""
        pads = pygame.gamepads()
        if pads is None or not pads.connected or not self._bubbles_ready():
            return
        game, renderer = self.session.engine.hss_bubbles, self.hss_bubbles_renderer
        now = pygame.time.get_ticks()
        if self.bubble_pad and self.bubble_hold is not None and not pads.holding('confirm'):
            self.bubble_pad = False
            self._bubble_let_go(*self.bubble_cursor, now)
            return
        if game.phase != 'play':
            return
        dx, dy = pads.steering()
        if not (dx or dy):
            self.bubble_cursor_held_ms = 0
            if self.bubble_pad and self.bubble_hold is not None:       # (held still: the trail ages, a throw slows)
                bubble, trail = self.bubble_hold
                x, y = self.bubble_cursor
                self.bubble_hold = (bubble, [p for p in trail if now - p[0] <= 100] + [(now, x, y)])
            return
        self._bubble_cursor_start()
        width, height = renderer.canvas_size()
        self.bubble_cursor_held_ms += elapsed_ms
        ramp = min(1, self.bubble_cursor_held_ms / self.ROUND_CURSOR_RAMP_MS)
        speed = width * (self.BUBBLE_CURSOR_SPEED + (self.BUBBLE_CURSOR_FAST - self.BUBBLE_CURSOR_SPEED) * ramp)
        step = speed * elapsed_ms / 1000 / (math.sqrt(2) if dx and dy else 1)
        last = self.bubble_cursor
        x = min(width - 1, max(0, last[0] + dx * step))
        y = min(height - 1, max(0, last[1] + dy * step))
        self.bubble_cursor = (x, y)
        if self.bubble_pad and self.bubble_hold is not None:
            bubble, trail = self.bubble_hold
            self._attempt(lambda: self.session.hss_bubbles_move('drag', bubble, (x - last[0]) / BUBBLE_K,
                                                                 (last[1] - y) / BUBBLE_K))
            self.bubble_hold = (bubble, [p for p in trail if now - p[0] <= 100] + [(now, x, y)])

    def _draw_pad_cursor(self, canvas, point, width=None):
        """The controller's cursor on a game's canvas (`width` wide, if not the canvas): a white ring with a dark edge
        and a gold dot."""
        r = max(6, round((width or canvas.get_width()) * .022))
        at = tuple(round(v) for v in point)
        pygame.draw.circle(canvas, (20, 20, 20), at, r + 2, max(2, r // 3 + 2))
        pygame.draw.circle(canvas, (255, 255, 255), at, r, max(2, r // 3))
        pygame.draw.circle(canvas, (255, 214, 102), at, max(2, r // 4))

    def _draw_bubbles_pad(self, renderer):
        """The ask's highlighted button, and the cursor in play, over the bubble game's canvas."""
        game = self.session.engine.hss_bubbles
        if game is None:
            return
        buttons = getattr(renderer, 'buttons', ())
        if game.phase in ('ask', 'ready') and self.bubble_focus is not None and self.bubble_focus < len(buttons):
            pygame.draw.rect(renderer.canvas, (255, 214, 102), buttons[self.bubble_focus][0].inflate(14, 14), 5,
                             border_radius=20)
        elif game.phase != 'ask' and game.phase not in ('ready',):
            self.bubble_focus = None
        if (game.phase == 'play' and self.round_cursor_shown and self.bubble_cursor is not None
                and pygame.controller_connected() and not (self.bubble_pad and self.bubble_hold is not None)):
            # (see-through, so a bubble's word under it still reads; hidden while it carries one: the bubble shows where)
            canvas = renderer.canvas
            r = max(6, round(canvas.get_width() * .022)) + 4
            mark = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
            self._draw_pad_cursor(mark, (r + 1, r + 1), canvas.get_width())
            mark.set_alpha(150)
            canvas.blit(mark, (round(self.bubble_cursor[0]) - r - 1, round(self.bubble_cursor[1]) - r - 1))

    def _puzzle_pointer(self, event):
        """The jewel puzzle's mouse and touch: a press on a jewel holds it and a drag takes its row or column along; off
        the board a press is OK, or the gear; a mouse over the board with its button up points the cursor."""
        x, y, height = self._game_point(event.pos, self.x360_puzzle_renderer)
        game = self.session.engine.x360_puzzle
        if event.type == pygame.MOUSEBUTTONUP:
            game.let_go()
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if 0 <= x < 150 and height - 144 <= y <= height:
                self.command(('menu',))
            elif on_board(x, y) and game.phase == 'running':
                game.grab(*cell_at(x, y))
            elif (0 <= x <= 768 and 0 <= y <= height) or self.bg_viewport.collidepoint(event.pos):
                self._attempt(lambda: self.session.answer(None))
                if game.button:                                 # (not a hold of its own: nothing to let go of)
                    game.release()
        elif game.target is not None:
            game.drag(*cell_at(x, y))
        elif on_board(x, y):
            game.point(*cell_at(x, y))

    def _football_key(self, event):
        """A play picked by its position (FOOTBALL_BUTTONS, FOOTBALL_KEYPAD); True when the key was one."""
        if not self._football_input():
            return False
        slot = FOOTBALL_BUTTONS.get(getattr(event, 'controller', None), FOOTBALL_KEYPAD.get(event.key))
        if slot is None:
            return False
        self.command(('choose', slot))
        return True

    grid_cursor = None              # the word grid's cell the arrow keys (or a controller) have highlighted

    def _grid_key(self, event):
        """The word grid by keys (this player's; a finger draws the word natively): the arrows move a highlighted
        cell, Enter adds it to the word (starting one; only a neighbour of the last letter joins, as under a finger),
        Backspace lets the word go as lifting the finger would (its error sound when it was no word). The first key
        only shows the highlight. True when the key was one of these."""
        action = self.session.pending
        game = self.session.engine.word_grid
        if (action is None or action.name != 'word_grid' or game is None or self.menu_open or self.error
                or self.host_prompt is not None):
            return False
        key, width = event.key, game.problem.width
        cells = len(game.board)
        moves = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        if key not in moves and key not in KEYS_ACTIVATE and key != pygame.K_BACKSPACE:
            return False
        if self._grid_holding_mode(event):
            if key in KEYS_ACTIVATE and self.grid_cursor is not None and 0 <= self.grid_cursor < cells:
                cursor = self.grid_cursor
                self._attempt(lambda: self.session.grid_pointer('down', cursor))
                self.grid_drag, self.grid_step_ms = True, GRID_HOLD_FIRST_MS
                return True
            if key in moves and self.grid_drag:
                return True                     # the held drag steers itself (_grid_hold)
        if self.grid_cursor is None or not 0 <= self.grid_cursor < cells:
            if key == pygame.K_BACKSPACE and game.selection:
                self._attempt(lambda: self.session.grid_pointer('up'))
            else:
                self.grid_cursor = cells // 2 if not game.selection else game.selection[-1]
            return True
        if key in moves:
            dx, dy = moves[key]
            col, row = self.grid_cursor % width, self.grid_cursor // width
            col = min(width - 1, max(0, col + dx))
            row = min(cells // width - 1, max(0, row + dy))
            self.grid_cursor = row * width + col
        elif key == pygame.K_BACKSPACE:
            if game.selection:
                self._attempt(lambda: self.session.grid_pointer('up'))
        else:
            cursor = self.grid_cursor
            self._attempt(lambda: self.session.grid_pointer('move' if game.selection else 'down', cursor))
        return True

    grid_last_point = None          # the word grid's last pointer point in its canvas, while a drag goes on
    GRID_SAMPLES = 40               # the drag between two pointer events is sampled at 1/40 of the canvas width

    @classmethod
    def _grid_crossed(cls, renderer, grid, start, end, hd):
        """The cells a drag from `start` to `end` (canvas points) crosses on the way, in order, without the ones under
        either end: sampled along the segment every 1/GRID_SAMPLES of the canvas width (a cell is about a fifth)."""
        (x0, y0), (x1, y1) = start, end
        step = (768 if hd else 320) / cls.GRID_SAMPLES
        count = int(max(abs(x1 - x0), abs(y1 - y0)) / step)
        first, last = renderer.hit(start, grid), renderer.hit(end, grid)
        crossed, previous = [], first
        for k in range(1, count + 1):
            t = k / (count + 1)
            cell = renderer.hit((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t), grid)
            if cell is not None and cell != previous and cell != last:
                crossed.append(cell)
            if cell is not None:
                previous = cell
        return crossed

    grid_drag = False               # Hold mode: the confirm button is down on the grid (a finger laid on it)
    grid_step_ms = 0                # Hold mode: ms until the held drag steps to the next cell

    def _grid_holding_mode(self, event):
        """Whether a controller key works the grid in Hold mode (Options' Word Grid Controls)."""
        return (self.grid_controls == 'hold' and getattr(event, 'controller', None) is not None
                and pygame.gamepads() is not None)

    def _grid_hold(self, elapsed_ms):
        """Hold mode, each frame: while the confirm button is held the highlighted cell follows the D-pad or the stick,
        eight ways (gamepad.Gamepads.steering), every GRID_HOLD_STEP_MS, and each cell it reaches joins the word as
        under a dragged finger; letting go lifts the finger (a word that was none gets its error sound)."""
        if not self.grid_drag:
            return
        pads, game = pygame.gamepads(), self.session.engine.word_grid
        action = self.session.pending
        # (no cursor: the mouse took over in the middle of the hold, which stopped the story: audit SCR-4)
        if (pads is None or game is None or action is None or action.name != 'word_grid' or self.menu_open or self.error
                or self.grid_cursor is None or self.grid_cursor >= len(game.board) or not pads.holding('confirm')):
            self.grid_drag = False
            if game is not None and action is not None and action.name == 'word_grid' and not self.error:
                self._attempt(lambda: self.session.grid_pointer('up'))
            return
        dx, dy = pads.steering()
        if not (dx or dy):
            self.grid_step_ms = 0                     # a fresh push steps at once
            return
        self.grid_step_ms -= elapsed_ms
        if self.grid_step_ms > 0:
            return
        self.grid_step_ms = GRID_HOLD_STEP_MS
        width = game.problem.width
        col = min(width - 1, max(0, self.grid_cursor % width + dx))
        row = min(len(game.board) // width - 1, max(0, self.grid_cursor // width + dy))
        if row * width + col != self.grid_cursor:
            self.grid_cursor = cursor = row * width + col
            self._attempt(lambda: self.session.grid_pointer('move', cursor))

    def _notice_pointer(self, event):
        """Pointer input while a native notice/confirm window is open (same hit-list convention as
        `HdShell.pointer_down`/`pointer_up`, driven here instead of there)."""
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) or self.notice_ms < PAUSE_OPEN_MS:
            return                          # nothing takes input while the window zooms in
        point = self._pause_point(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.notice_pressed = next((c for r, c in reversed(self.notice_windows.hits) if r.collidepoint(point)), None)
            return
        pressed, self.notice_pressed = self.notice_pressed, None
        if pressed is None:
            return
        for rect, command in reversed(self.notice_windows.hits):
            if rect.collidepoint(point) and command == pressed:
                self.notice_stack.press(self.notice_data.action(command[1]))
                return

    def _open_link(self, url):
        """`UIApplication openURL:` -- the system's handler for the link, for web pages only (game_links.web_page)."""
        page = web_page(url)
        try:
            if page and self.url_opener is not None:
                opened = self.url_opener(page) is not False
            else:
                opened = bool(page) and webbrowser.open(page)
        except webbrowser.Error:
            opened = False
        if not opened:
            logging.warning("failed to open URL: '%s'", url)

    def _tree_click(self, position):
        """A tap on the Decision Tree: a node warps to that scene, Rewind to the scene before the current one and
        Fast Forward to the next one already seen. Returns whether the tap landed on the tree's controls."""
        target = next((command for rect, command in self.side_panels.tree_targets if rect.collidepoint(position)), None)
        if target is None:
            return False
        self._tree_target(target)
        return True

    def _tree_target(self, target):
        """A tapped tree control, ('node', node), ('rewind',) or ('forward',): the warp, or the "Locked" notice; nothing
        for a scene a warp can't reach. (The test channel's `tree` taps these by name.)"""
        engine = self.session.engine
        if (self.fade or self.session.transitioning or pygame.time.get_ticks() < self.warp_lockout
                or engine.dt_view.current is None):
            return
        view = engine.dt_view
        if not self.warp_unlocked:
            # `touchesEnded:` -- while the lock flag is set a touch on any scene (or on Rewind / Fast Forward)
            # shows the native "Locked" notice (menu 28, string 271) -- a modal window pausing the game behind
            # it, not the toast `_notice()` draws for host-side messages; falls back to the toast only without
            # an HD bundle imported (no resource 17 to read menu 28 from either).
            if self.notice_stack is not None and self.exit_menu == 17:      # SHS HD's menus (CoD's 28 is an info page)
                self.notice_stack.queue(28)
            else:
                self._notice(self._locked_message())
            return
        if target[0] == 'node':
            # Only a scene on the followed story (`DTNode` flag +0x1b1, `active`) is a target; the grayed ones and the automatic
            # branches and joins are not.
            node = target[1] if target[1].active and target[1].node_type not in NOT_WARPABLE else None
        elif target[0] == 'rewind':
            node = view.real_parent(view.current)
        else:
            node = view.real_child(view.current)
        if node is None or not self.session.has_tree_state(node):
            return
        self._warp(node)

    def _locked_message(self):
        try:
            from .menu import MenuStrings
            return MenuStrings.parse(self.session.resources.library.hd_raw_resource(15))[271]
        except (AttributeError, ContentError, ValueError, IndexError):
            return 'Please complete Football Season episode to unlock this feature.'

    def _skip_ahead_ready(self):
        """Nothing is holding the story up that a skip shouldn't run over."""
        return (not self.error and not self.fade and self.host_prompt is None and can_skip(self.session)
                and not (self.notice_stack is not None and self.notice_stack.stack))

    def _skip_ahead(self):
        """Skip Ahead (skip_ahead.py): the session goes to the next stop, and the screen fades in from black on it, as a
        warp's does. Its music is whichever should be playing there. The sounds and buzzes along the way are dropped."""
        if not self._skip_ahead_ready():
            return
        moved = []
        self._attempt(lambda: moved.append(skip_ahead(self.session, read_only=self.skip_ahead == 'read')))
        if self.error:
            return
        if not moved[0]:
            self._notice('Nothing left to skip')
            return
        engine = self.session.engine
        self.sound_serial, self.vibration_serial = engine.sound_serial, engine.vibration_serial
        self.menu_open = self.pause_closing = False
        self.autoplay_ms = 0
        self.side_panels.tree_follow = True
        self.location_pan = LocationPan()
        self.location_shown = self.location_changing = None
        self.ui_layers = self.ui_handover = None
        self.fade = dict(kind=6, phase='in', since=pygame.time.get_ticks(), frozen=None)

    def _undo_for(self, session):
        """The undo chain of the episode `session` plays (undo.py), or None."""
        record_id = (getattr(session.resources, 'record', None) or {}).get('id')
        if self._undo_chain is None or self._undo_chain[0] != record_id:
            self._undo_chain = (record_id, chain_for(session))
        return self._undo_chain[1]

    def _record_undo(self):
        """Each frame, while Allow Undo is on: a save when a new stop has come up; the chain goes once the episode ends.
        Switched on mid-story, a save where the story waits, so the first Undo comes back there. While it's off, the
        first new stop the story reaches drops the chain: its saves are from before what was played since (a tester,
        2026-12-06: switched on in Volume One's chapter 3, Undo went back to chapter 1, where it was last on)."""
        session = self.session
        if self.error or getattr(session, 'ephemeral', False):
            return
        switched_on = self.undo and self._undo_was_on is False
        if self._undo_was_on is None:
            opened = self._undo_for(session)                    # (the story just opened: only its own past's saves stay)
            if opened is not None:
                self._undo_attempt(lambda: opened.settle(session))
        self._undo_was_on = self.undo
        if not self.undo:
            self._drop_stale_undo(session)
            return
        chain = self._undo_for(session)
        if chain is None:
            return
        if switched_on and not session.episode_ended and not session.transitioning:
            self._undo_attempt(lambda: chain.record(session, force=True))
            self._undo_seen = session.pending
            return
        if session.episode_ended:
            if self._undo_seen is not False:
                chain.clear()
                self._undo_seen = False
            return
        action = session.pending
        if action is None or action is self._undo_seen or session.transitioning:
            return
        self._undo_seen = action
        self._undo_arrived = (action, session.answered)
        self._undo_attempt(lambda: chain.record(session))

    def _undo_attempt(self, work):
        """Undo's saves are a convenience: one that fails (a virus scanner holding the new file, a full disk) is logged and
        the story goes on, as with the tree's (audit SAVE-13: it stopped on "Playback paused" until the app restarted)."""
        try:
            work()
        except OSError as error:
            logging.warning('Undo: could not keep a save: %s', error)
        except Exception:                   # (nor may a save damaged in some new way stop the story: audit FXD-4)
            logging.exception('Undo: could not keep a save')

    def _drop_stale_undo(self, session):
        """Allow Undo off: at the first new stop the story reaches, the chain's saves go (they'd skip what was played
        since). Switching it off and on again without playing on keeps them, as does the stop the chain ends on (the
        story resumed where it was left)."""
        action = session.pending
        if action is None or action is self._undo_seen or session.transitioning or not is_stop(action):
            return
        self._undo_seen = action
        chain = self._undo_for(session)
        if chain is not None and chain.numbers() and not chain.at_latest(session):
            self._attempt(chain.clear)

    def _undo_ready(self):
        """Undo is on, nothing holds the story up, and there's a save to go back to. A mini-game's skip prompt doesn't
        hold it: the pause menu opens over the prompt, which is a stop of its own (undoing there goes back one)."""
        if (not self.undo or self.error or self.fade or self.session.episode_ended
                or getattr(self.session, 'arcade', None) is not None):
            return False
        chain = self._undo_for(self.session)
        return chain is not None and (chain.can_undo(self.session) or self._undo_restarts())

    def _undo_restarts(self):
        """Whether Undo restarts the mini-game under way rather than going back (owner, 2026-11-06): one of the engine's
        games is being played (with Skip Mini-games on, Play was picked: at its skip prompt it goes back as at any
        stop) and its save is the chain's latest. New Rules' arena games are the story's own script, stops and all."""
        action = self.session.pending
        if action is None or action.name not in MINIGAMES:
            return False
        if self.host_prompt is not None and self.host_prompt['action'] is action:
            return False                                            # (still at its skip prompt)
        if not self._minigame_played_since_arrival(action):
            return False                                            # (nothing played yet: back one, as at the prompt)
        chain = self._undo_for(self.session)
        return chain is not None and chain.at_latest(self.session)

    def _minigame_played_since_arrival(self, action):
        """Whether the game has had a move since the story reached it or Undo landed on it. Without one, Undo goes back
        one rather than starting it over (found 2026-12-08 looking into a tester's Undo report: with Skip Mini-games off
        there's no prompt, and each Undo restarted the game Undo had just landed on, so nothing before it was reachable)."""
        arrived = self._undo_arrived
        if arrived is None or arrived[0] is not action or arrived[1] != self.session.answered:
            return True
        return bool(getattr(getattr(self.session.engine, action.name, None), 'started', False))

    def _save_progress(self):
        if not self.save_ready():
            return
        try:
            self.session.save()
            self._notice('Progress saved')
        except (OSError, ValueError) as error:
            self._notice(f'Save failed: {error}')

    _asked = None                   # G3: the action a question of this player's own runs on its Yes ({action number: it})

    def _ask(self, menu, title, message, verb, action):
        """G3 (owner, 2026-11-29): a question of this player's own in the game's window ("Load Saved Game?"), No and
        `verb`; `verb` runs `action`. Without the game's windows (no HD art), `action` runs at once."""
        if self.notice_stack is None:
            action()
            return
        number = ASK_ACTIONS + menu - CUSTOM_MENUS
        self.notice_data.add_window(menu, title, message, (('No', ((BACK, 0),)), (verb, ((ENGINE, number),))))
        self._asked = {number: action}
        self.notice_ms, self.notice_focus = 0, None
        self.notice_stack.queue(menu)

    def tell(self, title, message):
        """Something the player should know, in the game's window with an OK; without the game's windows, as a notice."""
        if self.notice_stack is None:
            self._notice(message)
            return
        self.notice_data.add_window(TOLD, title, message, (('OK', ((BACK, 0),)),))
        self.notice_ms, self.notice_focus = 0, None
        if TOLD not in self.notice_stack.stack:
            self.notice_stack.queue(TOLD)

    def save_ready(self):
        """F6: whether Save Progress is offered: a story under way (not ended, not stopped by an error)."""
        session = getattr(self, 'session', None)
        return (session is not None and not self.error and not session.episode_ended
                and getattr(session, 'arcade', None) is None)       # (an Endless run keeps itself: arcade.ArcadeStore)

    def save_kept(self):
        """F6: whether the episode has a game kept by Save Progress (its slot)."""
        try:
            return getattr(self.session, 'arcade', None) is None and self.session.save_path.is_file()
        except (AttributeError, KeyError, OSError):
            return False

    def _hand_over(self, restored):
        """What a session brought back in this one's place (Undo, History, Load Progress) takes from it: the one names table
        (Session.share_names), the game store (Session.share_store) and the bundle chapters whose trophy was earned, which its
        chapter menu marks (2026-12-27: they were unmarked from then on)."""
        restored.share_names(self.session.engine.strings)
        restored.share_store(self.session.engine.store)
        restored.earned_chapters = frozenset(self.session.earned_chapters) | frozenset(self.session.trophies)

    def _load_progress(self):
        """Load Progress (F6; owner, 2026-11-29): the game Save Progress kept, faded in from black as Undo's is. The Undo
        chain starts again from it, so Undo never steps forward past the load."""
        try:
            restored = Session.load(self.session.resources, self.session.save_path)
        except (SaveError, OSError) as error:
            self._notice(str(error))
            return
        self._hand_over(restored)
        if hasattr(self.session, 'process'):
            self.session.process.attach(restored, restored=True)
        chain = self._undo_for(self.session)        # (with Allow Undo off too: switched on again, it went forward to them)
        if chain is not None:
            chain.clear()
        self.session = restored
        self._undo_seen = None
        self.error, self.music_token = None, None
        self.sound_serial = restored.engine.sound_serial
        self.vibration_serial = restored.engine.vibration_serial
        self.menu_open = self.pause_closing = False
        self.host_prompt = None
        self.minigame_played = None
        self.autoplay_ms = 0
        self.side_panels.tree_follow = True
        self.location_pan = LocationPan()
        self.location_shown = self.location_changing = None
        self.ui_layers = self.ui_handover = None
        self.fade = dict(kind=6, phase='in', since=pygame.time.get_ticks(), frozen=None)
        self._notice('Progress loaded')

    def _rewind_points(self):
        """The points of Undo's saves, which the History page's answers can go back to; none with Allow Undo off."""
        if not self.undo or self.error or self.session.episode_ended:
            return ()
        chain = self._undo_for(self.session)
        try:
            return list(chain.points().values()) if chain is not None else ()
        except OSError:
            return ()

    def _go_back_to(self, restored):
        """The story goes on from one of the undo chain's saves."""
        if hasattr(self.session, 'process'):
            self.session.process.attach(restored, restored=True)
        self._undo_seen = restored.pending                          # (it's the chain's end already)
        self._undo_arrived = (restored.pending, restored.answered)
        self._take_session(restored)

    def _play_again(self):
        """A replay's Play Again (replays.py): the same mini-game dealt afresh."""
        self.session.again = False
        self._attempt(lambda: self._take_session(self.session.reopened()))

    def _take_session(self, restored):
        """The game goes on in session `restored`, faded in from black."""
        self.session = restored
        self.error, self.music_token = None, None
        self.sound_serial = restored.engine.sound_serial
        self.vibration_serial = restored.engine.vibration_serial
        self.menu_open = self.pause_closing = False
        self.host_prompt = None
        self.minigame_played = None
        self.autoplay_ms = 0
        self.side_panels.tree_follow = True
        self.location_pan = LocationPan()
        self.location_shown = self.location_changing = None
        self.ui_layers = self.ui_handover = None
        self.fade = dict(kind=6, phase='in', since=pygame.time.get_ticks(), frozen=None)

    def _rewind(self, index):
        """Rewind from History: back to the choice History entry `index` answered (its Undo save), faded in from black
        as Undo's is; the saves after it go, so Undo carries on from there."""
        history = getattr(self.session, 'history', ())
        entry = history[index] if 0 <= index < len(history) else None
        chain = self._undo_for(self.session) if self.undo else None
        if entry is None or len(entry) < 4 or chain is None:
            return
        try:
            restored = chain.rewind(self.session, entry[3])
        except (SaveError, VMError, OSError, ValueError) as error:
            self._notice(f'Could not go back: {error}')
            return
        if restored is None:
            self._notice('That choice is too far back to go to.')
            return
        self._hand_over(restored)
        self._go_back_to(restored)

    def _undo(self):
        """Undo (undo.py): back to the last stop kept, faded in from black as Skip Ahead's and a warp's are. In a
        mini-game under way, that game from its start, without its skip prompt (Play was already picked)."""
        if not self._undo_ready():
            return
        restart = self._undo_restarts()
        try:
            chain = self._undo_for(self.session)
            restored = chain.restart(self.session) if restart else chain.undo(self.session)
        except (SaveError, VMError, OSError, ValueError) as error:
            self._notice(f'Could not undo: {error}')
            return
        if restored is None:
            return
        self._hand_over(restored)
        self._go_back_to(restored)
        if restart:
            prompt = self._host_prompt(wait=True)                   # (Skip Mini-games: its prompt, answered Play)
            if prompt is not None and prompt['action'] is restored.pending:
                self.host_prompt = None
                prompt['resolve'](len(prompt['options']) - 1)

    def _warp(self, node):
        """`SHSDTView warpToNode:animatedScroll:`: load the scene's saved game and fade the game back in from black; the
        side panels stay open and the tree scrolls to the scene."""
        self.tree_zoom.close()          # `warpToNode:` -> `closeDTZ`
        self.panels_overlay = False     # (owner, 2026-11-12: a warp closes the panels over the screen; the story goes on)
        self.panel_focus = None         # (the highlight comes back on the new current scene at the next key)
        try:
            restored = self.session.warp(node)
        except (SaveError, VMError, OSError, ValueError) as error:
            self._notice(f'Could not warp: {error}')
            return
        if hasattr(self.session, 'process') and restored is not self.session:
            self.session.process.attach(restored, restored=True)
        self.session = restored
        self.error, self.music_token = None, None
        self.sound_serial = restored.engine.sound_serial
        self.vibration_serial = restored.engine.vibration_serial
        self.menu_open = False
        self.side_panels.tree_follow = True
        self.location_pan = LocationPan()
        self.location_shown = self.location_changing = None
        self.ui_layers = self.ui_handover = None
        now = pygame.time.get_ticks()
        self.fade = dict(kind=6, phase='in', since=now, frozen=None)
        self.warp_lockout = now + 1000

    def snapshot(self, size=(432, 580), *, shaped=False):
        """The game's frame as a saved-game screenshot for the episode picker (the pause menu left out); 3:4, or with
        `shaped` the frame's own shape (General's Aspect Ratio: the end-of-episode menu's backdrop), `size` then giving
        only its width."""
        opened, self.menu_open = self.menu_open, False
        shape = self.aspect_ratio
        # What the last presented frame left (the drawing reads the frame's size from it, as `present` sets it after
        # the story is drawn), kept for the live frame that follows.
        presented = {key: self.__dict__[key] for key in self.PRESENTED if key in self.__dict__}
        wide = self.__dict__.get('ch_43', missing := object())
        if not shaped:
            self.aspect_ratio = '3:4'
            # ...and not Claire Hart's 4:3 (wide_frame): a save's picture is 3:4, its slice and dialogue as at 3:4 (a 4:3
            # frame was squeezed into it; owner, 2026-11-24).
            self.ch_43 = False
            # This render's own shape from its first draw: else the story is laid out for the live frame and presented
            # in a 3:4 one, which from 9:16 (a narrower frame) lost the choice and the portrait (2026-11-18, 9:20 save).
            self._frame_width, self._frame_tall = self.frame_units()
        # A live (non-capture) Desktop's own render() ends with pygame.display.flip(), presenting straight to the
        # real screen -- fine for its normal per-frame use, but this method also runs mid-transition (the
        # end-of-episode card's sepia source, a resume tile's screenshot) purely to read pixels back off `window`,
        # not to be seen. Without this, that flip briefly shows the live, un-sepia'd frame (this method's own
        # render(), menu_open forced off) before the real next frame replaces it -- confirmed live: the
        # "Want More Content?" card flashing over raw gameplay chrome first instead of appearing straight over
        # the sepia backdrop, the one the pause menu's own equivalent path never does.
        was_capture, self.capture = self.capture, True
        self._snapshotting = True
        # The location layer's pan settled where this frame puts it, the live one left as it was: the pan keeps its
        # place between frames, so a 3:4 picture taken from another shape (Fit Screen on a phone) asked for a new place
        # and was drawn at the live frame's, short of the frame's edge (a black bar down a save's thumbnail; owner,
        # g54, 2026-11-20). It also set the live pan moving.
        live_pan, self.location_pan = self.location_pan, LocationPan()
        try:
            self.render()
        finally:
            self._snapshotting = False
            self.location_pan = live_pan
            self.menu_open = opened
            self.capture = was_capture
            self.aspect_ratio = shape
            if wide is missing:
                self.__dict__.pop('ch_43', None)
            else:
                self.ch_43 = wide
        frame = self.bg_viewport.clip(self.window.get_rect())
        if shaped:
            size = (size[0], max(1, round(frame.height * size[0] / max(1, frame.width))))
        picture = pygame.transform.smoothscale(self.window.subsurface(frame).copy(), size)
        self.__dict__.update(presented)
        return picture

    # What `present` sets for the frame it drew and the next frame's drawing reads (snapshot puts them back).
    PRESENTED = ('_frame_width', '_frame_tall', '_present_scale', '_frames', 'viewport', 'bg_viewport')

    def _coast_panels(self):
        """Each frame: the story tree and the wall gliding on after a drag (momentum); the panels' own clamps end a
        glide at an edge."""
        panels = getattr(self, 'side_panels', None)
        if panels is None:
            return
        values = self.tree_fling.step(panels.tree_scroll, panels.tree_scroll_x)
        if values is not None:
            (panels.tree_scroll, panels.tree_scroll_x), panels.tree_follow = values, False
        values = self.wall_fling.step(panels.wall_scroll)
        if values is not None:
            panels.wall_scroll, = values
            panels.wall_scrolled_at = pygame.time.get_ticks()

    def tick(self, elapsed_ms):
        self._record_undo()
        if getattr(self.session, 'again', False) is True:
            self._play_again()
        elif not self.error:
            self._replay_keeper.look(self.session)          # (a story's mini-games, kept to play again: replays.py)
        if self.active:
            self._coast_panels()
            self._coast_choice()
            self._grid_hold(elapsed_ms)
            self._round_cursor_frame(elapsed_ms)
            self._leash_stick()
            self._puzzle_frame(elapsed_ms)
            self._bubbles_frame(elapsed_ms)
            self._x360_tutorial_sounds()
        self.tree_zoom.advance(elapsed_ms)
        if self.hint_discount_ms:
            discount = min(elapsed_ms, self.hint_discount_ms)
            self.hint_discount_ms -= discount
            elapsed_ms -= discount
        if self.active and self.notice_stack is not None and self.notice_stack.stack:
            self.notice_ms = PAUSE_OPEN_MS if ui_motion.reduced() else min(PAUSE_OPEN_MS, self.notice_ms + elapsed_ms)
        elif self.notice_stack is not None and not self.notice_stack.stack:
            self.notice_shown = None
            if self.link_answer is not None:
                value, self.link_answer = self.link_answer, None
                self.choice_held = None
                self._answer_now(value)
        if self.active and self.menu_open and self.pause_closing:
            if ui_motion.reduced():
                self.pause_elapsed_ms = min(self.pause_elapsed_ms, elapsed_ms)     # (Limited Animations: gone at once)
            remaining, self.pause_elapsed_ms = self.pause_elapsed_ms, max(0, self.pause_elapsed_ms - elapsed_ms)
            if not self.pause_elapsed_ms:
                self.menu_open = self.pause_closing = False
                self._sync_music()
                elapsed_ms -= remaining             # the story runs on only from the moment the menu has gone
        elif self.active and self.menu_open:
            # (Limited Animations: a window is whole at once, so its buttons are too: audit SCR-8)
            self.pause_elapsed_ms = (PAUSE_OPEN_MS if ui_motion.reduced() else
                                     min(PAUSE_OPEN_MS, self.pause_elapsed_ms + elapsed_ms))
            self.pause_hd.advance(elapsed_ms)
        if self.fade:
            self._tick_fade(elapsed_ms)
        # A native notice (the "Locked" notice, the wall link's "Exit Game?") holds the game like the pause menu does:
        # it is modal, and the scene behind it is dimmed sepia, so typing and clocks wait for its button (owner's report).
        notice_open = self.notice_stack is not None and bool(self.notice_stack.stack)
        if (self.active and not self.error and not self.menu_open and not notice_open and not self.panels_overlay
                and not (self.fade and self.fade['phase'] == 'out')):
            pending, remaining = self.session.pending, self.session.remaining_ms
            game = self.session.engine.word_game
            if pending is not None and pending.name == 'word_game' and game is not None and game.hd:
                remaining = game.remaining_ms if game.selected < 0 and game.duration_ms > 0 else None
            ask = self._host_prompt()
            stalls = pending is not None and pending.name in STALL_CLOCKS
            story_ms = min(elapsed_ms, STALL_MS) if stalls else elapsed_ms
            if self.choice_closing is not None:
                # The selection is pending: the menu's own clock no longer runs out (`SHSUIMenu::tick`).
                self._tick_choice_closing(story_ms)
            elif self.choice_held is not None:
                self._release_choice()          # the prompt has closed (this runs only without one)
            elif ask is not None:
                # The mini-game has not started: its clocks wait for the skip prompt. A scene transition still runs to
                # its end (fade-in included), the game held, or the prompt would wait under a black screen.
                if self.session.transitioning:
                    self._attempt(lambda: self.session.tick(story_ms, pause_minigame=True))
            elif (pending is not None and pending.name in ('choice', 'word_game') and remaining is not None
                  and (pending.name == 'word_game' or self.session.choice_timer)
                  and remaining < story_ms and self._hd_choice_drawn()):     # exactly 0 is still selectable
                # `SHSUIMenu::tick`: out of time with nothing selected -> `finishUI`, the same fade-out (no pressed row);
                # for the quiz this is how the game ends. The clock is held at 0 and runs out after the fade.
                if pending.name == 'choice':
                    self.session.remaining_ms = 0
                else:
                    game.remaining_ms = 0
                self.choice_closing = dict(action=pending, index=None, ms=SELECT_MS)
            elif (pending is not None and pending.name == 'choice' and remaining is not None
                  and self.session.choice_timer and (self._warp_covering() or pygame.time.get_ticks() < self.clock_waits_until)
                  or self._game_covered()):
                # Skip Ahead / Undo landing on a timed choice: its clock waits until the screen has mostly faded back
                # in (owner, 2026-11-27: it ran down behind the black); the rest of the frame runs on. A mini-game's too (audit
                # SCR-5).
                self._attempt(lambda: self.session.tick(0))
                if pending.name == 'choice' and not self._warp_covering():
                    # (Limited Animations: the answers are in sight, so they take a tap after their quarter second as
                    # ever, while the clock waits: audit FXF-1)
                    engine = self.session.engine
                    engine.choice_ms = min(250, engine.choice_ms + story_ms)
            elif (pending is not None and pending.name == 'claire_round'
                  and getattr(self.claire_round_renderer, 'tutorial', None) is not None):
                pass                            # How To Play shows: the round's clock waits (the sequel's tutorial)
            elif self._cutscene_waiting():
                # Held until its first frame is drawn; the tick after that (whose time is that frame's loading) lets
                # it run from 0, its music with it.
                if self._cutscene_drawn is self.session.engine.cutscene:
                    self._cutscene_started = self._cutscene_drawn
            else:
                self._attempt(lambda: self.session.tick(story_ms))
                self._sync_cutscene()
            if self.session.pending is not None and (self.session.pending.name in ('choice', 'word_game')
                                                     or self.host_prompt is not None):
                self.choice_renderer.age_ms += story_ms     # the HD panel's fade-in and its labels' fly-on
            self._tick_autoplay(story_ms)
            if (self.cutscene_renderer is not None and self.session.pending is not None
                    and self.session.pending.name != 'cutscene'):
                self.cutscene_renderer.forget()
        self.panels_open = self.panels_wanted()
        if self.panels_overlay and not self._overlay_allowed():
            self.panels_overlay = False         # (room beside the game now, or the setting off)
        goal = 1.0 if self.panels_overlay else 0.0
        if self.overlay_progress != goal:
            move = 1.0 if ui_motion.reduced() else elapsed_ms / self.OVERLAY_MS   # (Limited Animations: at once)
            self.overlay_progress = (min(goal, self.overlay_progress + move) if self.overlay_progress < goal
                                     else max(goal, self.overlay_progress - move))
        target = 1.0 if self.panels_open else 0.0
        step = 1.0 if ui_motion.reduced() else elapsed_ms / 250  # Not a recovered native duration; a reasonable slide speed.
        if self.panels_progress < target:
            self.panels_progress = min(target, self.panels_progress + step)
        elif self.panels_progress > target:
            self.panels_progress = max(target, self.panels_progress - step)
        # The window itself snaps to its new shape instantly (like a real
        # device's own rotation-driven bounds change), while the panel
        # content slides into the newly-available margin over `progress`.
        # Closing leaves the window as it is (owner's choice): the game stays
        # centred in whatever shape the player has.
        # (The window is no longer widened for them: they open where there is room. Owner, 2026-11-12.)

    # A panel is HD's 224 x 768 points at the window's height beside the frame (desktop_side_panels.PANEL); a pixel's
    # rounding short of that still counts (a 4:3 window's margins are 298 for 298.7).
    PANELS_ROOM_SLACK = 2

    def _overlay_allowed(self):
        """The panels may open over the whole screen: the setting on, the episode using one, HD's panel art, and no
        room for them beside the game."""
        return (self.side_panels_enabled and any(self.panels_used()) and not self.panels_room()
                and self.side_panels.available())

    def open_panels_overlay(self):
        """The corner button, a tap on the Faceplace alert, or Tab: the panels slide down over the whole screen, and the
        story waits under them (owner, 2026-11-12)."""
        if not self._overlay_allowed():
            return
        self.panels_overlay = True
        self.side_panels.tree_follow = True
        self.session.engine.faceplace_toast = None      # (its post is on the wall now)
        self._sync_music()                              # (its music waits, as under the pause menu)
        self._panels_whoosh()

    def close_panels_overlay(self):
        """The close strip, Tab or Escape (or a warp): the panels slide back up and the story goes on."""
        self.panel_focus = None
        if self.panels_overlay:
            self.panels_overlay = False
            self._panels_whoosh()                      # (the music comes back once they're up: _panels_hold_music)

    def _close_panels_now(self):
        """The panels over the screen gone at once, without the slide or its whoosh: a linked Faceplace post asks
        "Exit Game?" first, and that window must be in front with nothing over it (owner, 2026-11-12: the panels stayed
        up, the window behind them, and its No did nothing once they were closed)."""
        self.panel_focus, self.panel_keys = None, False
        if self.panels_overlay or self.overlay_progress > 0:
            self.panels_overlay = False
            self.overlay_progress = 0.0
            self.wall_drag = None
            self._sync_music()

    def _panels_hold_music(self):
        """The story's music waits while the panels cover the screen and until they've slid away (owner, 2026-11-12):
        paused where it is, as when the app loses focus, not stored and played again from its place as the pause menu
        does. That replay seeks in the cue, which on a phone held the audio a second, so the closing whoosh came late,
        and done as they began to close it held that frame too, so they jumped shut."""
        return self.panels_overlay or self.overlay_progress > 0

    # The whoosh swells for 0.6 s (under 7% of its peak for the first 0.3), so from its start its peak came after the
    # panels' 300 ms slide had ended: a second's silence, then the sound (owner, g54, 2026-11-19). Begun this far in, it
    # peaks as they settle. HD's own tree zoom tab keeps the whole sound.
    PANELS_WHOOSH_START_MS = 300

    def _panels_whoosh(self):
        """The panels over the screen opening or closing: the whoosh HD's tree zoom tab plays on every toggle (8017,
        `toggleDTZ`; owner, 2026-11-12), from PANELS_WHOOSH_START_MS, else the menus' click."""
        if hasattr(GAMES[game_id(self.session.resources)], 'TREE_ZOOM_SOUND'):
            self._ui_sound('TREE_ZOOM_SOUND', start_ms=self.PANELS_WHOOSH_START_MS)
        else:
            self._menu_sound()

    def _panels_ready(self):
        """The panels take input: beside the game or over the screen, settled."""
        return ((self.panels_open and self.panels_progress >= 1)
                or (self.panels_overlay and self.overlay_progress >= 1))

    def _panels_button_shown(self):
        action = self.session.pending
        return (self._overlay_allowed() and not self.panels_overlay and self.overlay_progress <= 0
                and not self.menu_open and not self.error and not self.capture
                and action is not None and action.name in self.PANELS_BUTTON_ACTIONS)

    def _frame_narrow(self):
        """0 in a frame of HD's width, 1 in one the column's (a phone's)."""
        return max(0., min(1., (FRAME_UNITS[0] - self.__dict__.get('_frame_width', FRAME_UNITS[0])) / (FRAME_UNITS[0] - 320)))

    def _alert_area(self, frame, scale, hd_frame):
        """Where the Faceplace alert's 768 x 1024-point layer lies on the window (its card at its top right)."""
        if hd_frame:
            return self.alert_frame
        # HD's card is small on a phone: enlarged towards ALERT_ZOOM as the frame narrows to the column's width (owner,
        # 2026-11-11), about its top-right corner.
        narrow = self._frame_narrow()
        zoom = 1 + (self.ALERT_ZOOM - 1) * narrow
        width = round(FRAME_UNITS[0] * scale * zoom)
        # ...and as it narrows its card goes up to ALERT_TOP below the frame's top (or a phone's status bar), with the
        # corner button: at HD's place, enlarged, both lay over a tall choice's title (owner, 2026-12-25).
        rise = max(0., self.PANELS_BUTTON_CORNER[1] / 2 * zoom - self.ALERT_TOP) * narrow
        return pygame.Rect(frame.right - width, frame.y + round((self._top_pad - rise) * scale), width,
                           round(FRAME_UNITS[1] * scale * zoom))

    @staticmethod
    def _alert_points(area, rect):
        """`rect` in the alert layer's points, on the window."""
        kx, ky = area.width / 768, area.height / 1024
        x, y, w, h = rect
        return pygame.Rect(area.x + round(x * kx), area.y + round(y * ky), round(w * kx), round(h * ky))

    def _draw_panels_button(self, area):
        """The corner button: the story tree's two-faces icon on a white card, where the alert's card sits."""
        (right, y), (small, large) = self.PANELS_BUTTON_CORNER, self.PANELS_BUTTON_SIZES
        narrow = self._frame_narrow()
        size = small + (large - small) * narrow
        if narrow == 1:
            # The tallest box there can be (a Creator story's long question with many answers) starts BOX_TOP units down
            # HD's frame, and lower by half the height a taller one adds: a short phone's status bar leaves less room.
            unit = area.width / (FRAME_UNITS[0] * self.ALERT_ZOOM)
            room = (self._frame_tall - FRAME_UNITS[1]) / 2 + self.BOX_TOP - (area.y - self.bg_viewport.y) / unit
            size = max(small * .7, min(size, room / self.ALERT_ZOOM * 2 - y))
        rect = self._alert_points(area, (right - size, y, size, size))
        frames = self.side_panels.node_frames()
        if not frames or rect.width < 4:
            return
        radius = max(2, rect.width // 6)
        pygame.draw.rect(self.window, dark_mode.pick((255, 255, 255), dark_mode.HEAD), rect, border_radius=radius)
        pygame.draw.rect(self.window, (41, 104, 221), rect, max(2, rect.width // 28), border_radius=radius)
        icon = frames[self.PANELS_BUTTON_ICON][0]
        side = round(rect.width * 0.8)
        fit = min(side / icon.get_width(), side / icon.get_height())
        icon = pygame.transform.smoothscale(icon, (max(1, round(icon.get_width() * fit)), max(1, round(icon.get_height() * fit))))
        self.window.blit(icon, icon.get_rect(center=rect.center))
        self._panels_button_rect = rect

    def _overlay_geometry(self):
        """(scale, top, body height, strip height): the panels over the whole window at HD's panel scale for half its
        width (no more than the screen's pixels a point, where the host knows them), below a phone's status bar, above
        the close strip."""
        from .desktop_side_panels import BAR
        width, height = self.window.get_size()
        s = width / 2 / 224
        # No bigger than a point a point, as HD drew its panels: half a tablet's width is more than a panel, and filling
        # it drew everything 1.7 times HD's size on an iPad mini (owner, 2026-11-13). A phone's half is less: as before.
        if self.pixels_per_point:
            s = min(s, self.pixels_per_point)
        frame = getattr(self, 'bg_viewport', None)
        top = round(self.top_inset * height) if frame is None or frame.y <= 0 else 0
        strip = round(BAR * 1.25 * s)
        below = round(self.bottom_inset * height + self.STRIP_PAD * s)
        self._overlay_below = below
        return s, top, height - top - strip - below, strip

    def _draw_panels_overlay(self):
        """The panels over the whole screen, sliding down from its top as they open: the tree in the left half and the
        wall in the right (one alone across the screen), each laid out at HD's scale in its half's taller shape (on a
        tablet wider than HD's panel: owner, 2026-11-13), and the close strip across the bottom, rising into place
        (owner, 2026-11-12)."""
        from .desktop_side_panels import DARK_BAR
        panels, window = self.side_panels, self.window
        width, height = window.get_size()
        s, top, body, strip = self._overlay_geometry()
        eased = ease_in_out(self.overlay_progress)
        drop = round((1 - eased) * (top + body))
        tree, wall = self.panels_used()
        half = width // 2
        if top:
            window.fill((0, 0, 0), pygame.Rect(0, -drop, width, top))
        if tree:
            rect = pygame.Rect(0, top - drop, half if wall else width, body)
            panels.tree_shape = (rect.width / s, body / s)
            panels.draw_tree(window, self.session, 1.0, rect)
        else:
            panels.tree_rect = None
        if wall:
            span = round(224 * s)
            rect = pygame.Rect(half if tree else (width - span) // 2, top - drop, width - half if tree else span, body)
            panels.wall_shape = (max(224, rect.width / s), body / s)   # (wider than HD's 224 on a tablet: posts run on)
            panels.draw_wall(window, self.session, 1.0, rect)
        else:
            panels.wall_rect = None
        below = self.__dict__.get('_overlay_below', 0)
        band = pygame.Rect(0, height - round(eased * (strip + below)), width, strip)
        # (the bar's art is see-through: nothing under it shows; its colour runs on under it, below the padding)
        window.fill((24, 24, 28), pygame.Rect(0, band.y, width, height - band.y))
        window.blit(panels.frame(DARK_BAR, band.size), band.topleft)
        label = pygame.Surface(band.size, pygame.SRCALPHA)
        panels.centered(label, 'ArialRoundedMTBold14', 16, 'Close', width / s / 2, 13 * 1.25, 200, (255, 255, 255), s)
        window.blit(label, band.topleft)
        self._overlay_strip = band

    def _overlay_event(self, event):
        """Input for the corner button, the alert's tap and the panels over the screen; True when it was theirs."""
        down = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        up = event.type == pygame.MOUSEBUTTONUP and event.button == 1
        if self.panels_overlay or self.overlay_progress > 0:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_TAB):
                self.close_panels_overlay()
                return True
            if event.type == pygame.KEYDOWN and self.overlay_progress >= 1 and not self.error and self._panel_key(event):
                return True
            if event.type == pygame.MOUSEBUTTONDOWN:
                self.panel_focus = None                 # (the mouse or a finger: the highlight goes)
            strip = self.__dict__.get('_overlay_strip')
            if up and strip is not None and strip.collidepoint(event.pos):
                self.close_panels_overlay()
                return True
            if self.overlay_progress >= 1 and not self.error and event.type in (
                    pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION, pygame.MOUSEWHEEL):
                if self._tree_pointer(event) or self._wall_pointer(event):
                    return True
                if up and self._tree_click(event.pos):
                    return True
            # Nothing under the panels takes input while they cover the screen (the story waits).
            return event.type != pygame.KEYUP
        if self.menu_open or self.error or not (down or up):
            return False
        for rect in (self.__dict__.get('_panels_button_rect'),
                     self.__dict__.get('_alert_tap_rect') if self._overlay_allowed() else None):
            if rect is not None and rect.collidepoint(event.pos):
                if up:
                    self.open_panels_overlay()
                return True
        return False

    def panels_used(self):
        """(tree, wall): the panels this episode turns on (services 101 and 114: only Football Star, so far)."""
        engine = self.session.engine
        return bool(engine.dt_view.enabled), bool(engine.faceplace.enabled)

    def panels_room(self):
        """Whether the panels this episode uses fit beside the frame at the window's height (a wide window, a phone or
        tablet in landscape)."""
        frame = getattr(self, 'bg_viewport', None)
        if frame is None:
            return False
        width, height = self.window.get_size()
        need = 224 * height / 768 - self.PANELS_ROOM_SLACK
        tree, wall = self.panels_used()
        return (not tree or frame.x >= need) and (not wall or width - frame.right >= need)

    def panels_wanted(self):
        """The side panels are open beside the game: the setting on, the episode using one or both, room for them, and
        not closed for this episode (owner, 2026-11-12). Without room they wait behind the corner button."""
        return (self.side_panels_enabled and not self.panels_dismissed and any(self.panels_used())
                and self.panels_room())

    def toggle_panels(self):
        """Tab: where the panels have room beside the game, close them for this episode or open them again; where they
        don't, open or close them over the whole screen."""
        if not self.panels_room():
            if self.panels_overlay:
                self.close_panels_overlay()
            elif self._overlay_allowed():
                self.open_panels_overlay()
            return
        self.panels_dismissed = not self.panels_dismissed
        self.panels_open = self.panels_wanted()
        self.side_panels.tree_follow = True
        if self.panels_open:
            # Real device confirmed: opening the side panels dismisses a
            # showing Faceplace toast, not just hides it -- that data is
            # visible in the panel already (see FaceplaceToast).
            self.session.engine.faceplace_toast = None

    def _widen_for_panels(self):
        """Real device confirmed: opening both panels turns the window's
        own 3:4 shape into 4:3, with the center game view keeping its
        original 3:4 pixel size rather than shrinking -- see
        desktop_panels.py's module docstring. Each panel is 224x768 points
        beside the 576x768 game, so they fit at full height once the window
        is 4:3 or wider: a window already that wide is left alone, and a
        narrower one is widened to 4:3 at its own height (owner's choice)."""
        is_fullscreen = getattr(pygame.display, 'is_fullscreen', None)
        if self.fixed_window or (is_fullscreen is not None and is_fullscreen()):
            return                          # (a full-screen window is the screen: set_mode would leave full screen)
        width, height = self.window.get_size()
        needed = max(1, round(height * 4 / 3))
        if width >= needed - 1:          # a pixel of rounding either way
            return
        self.window = pygame.display.set_mode((needed, height), pygame.RESIZABLE)

    def run(self):
        from .gamepad import Gamepads
        clock = pygame.time.Clock()
        running = True
        gamepads = Gamepads.start()
        try:
            while running:
                elapsed = clock.tick(60)
                # Draw before hit-testing to keep button positions in sync after a load.
                self.render()
                for event in gamepads.events() if gamepads else pygame.event.get():
                    running = self.handle_event(event)
                    if not running:
                        break
                    # One game input per frame prevents queued double-clicks
                    # from accidentally answering the next dialogue or choice.
                    if self.screen_token != self._screen_token():
                        break
                if running:
                    self.tick(elapsed)
        finally:
            if gamepads:
                gamepads.stop()
            pygame.quit()


def play(resources, *, load_path=None, audio=True):
    session = Session.load(resources, load_path) if load_path else Session(resources)
    Desktop(session, audio=audio).run()
