"""Original choice-panel artwork; selection values remain in the session."""
import gc
import math
import sys
import threading
import time
from functools import lru_cache

from .graphics import faded
from . import graphics as pygame
from . import dark_mode
from . import text_size
from . import motion as ui_motion

from .choice import BODY_FONT, FOOTER_FONT, ChoiceLayout
from .content import ContentError
from .runtime import serial_of
from .desktop_dialogue import DialogueRenderer
from .choice_hints import preview_choices

# Work the hints out on a worker, from a copy of the session made as the choice comes up, so the choice shows at once
# and its hints follow (the preview took ~450 ms of a phone's frame, and up to 0.8 s of a PC's: owner, 2026-11-12, every
# platform now). The worker steps aside for the frames (_stepping_aside): the interpreter lock it held otherwise kept
# the frame thread waiting as long as the preview ran, a freeze all the same.
BACKGROUND_HINTS = True
HINT_SLICE_S, HINT_REST_S = .002, .002      # the worker's turns: so long at work, then so long asleep (where frames go unmarked)
# shshd-runtime (2026-11-27, the g54 rounds): the app marks each frame's work (Application.render / tick: frame_begin,
# frame_end) and what the player does (Application.handle_event: note_input; the choice's own scrolling: note_scroll).
# While the player touches, drags, scrolls or types, and INPUT_GRACE_S after (a flick's glide included), the worker
# waits while a frame is being made, so the screen answers smoothly; the rest of the time it takes the slices above, as
# before frames were marked. Frames first all the time cost the phone 2.2 times the preview's time (Graduation Stories'
# survey 39 -> 88 s): a phone's choice frame (~25 ms) leaves no time between frames. FRAME_MARKS_S: a host whose frames
# went unmarked this long (a standalone Desktop, the Creator's preview) always gets the slices. FRAME_WAIT_S: the longest
# one wait.
FRAME_MARKS_S, FRAME_WAIT_S, INPUT_GRACE_S = .5, .05, .4
# How the worker shares the frames: "touch" (above), or "frames": frames first all the time (a499d40's way), which on the g54
# made choice screens smoother and previews 2.2 times slower; with presenting now a gap (frame_gap) it may cost less. For
# timing both on a phone: settings.json's hidden "hint_worker".
WORKER_MODES = ('touch', 'frames')
WORKER_MODE = 'touch'
_frame_idle = threading.Event()
_frame_idle.set()
_frame_state = {'depth': 0, 'seen': -1e9}
_input_state = {'held': 0, 'at': -1e9}
_INPUT_EVENTS = None


def _input_events():
    global _INPUT_EVENTS
    if _INPUT_EVENTS is None:
        names = ('MOUSEBUTTONDOWN', 'MOUSEBUTTONUP', 'MOUSEMOTION', 'MOUSEWHEEL', 'FINGERDOWN', 'FINGERUP', 'FINGERMOTION',
                 'KEYDOWN', 'KEYUP', 'CONTROLLERBUTTONDOWN', 'CONTROLLERAXISMOTION', 'JOYBUTTONDOWN', 'JOYAXISMOTION')
        _INPUT_EVENTS = {getattr(pygame, n) for n in names if hasattr(pygame, n)}
    return _INPUT_EVENTS


def note_input(event):
    """The player did something (Application.handle_event): frames come first for a while. A press holds it until let go."""
    kind = getattr(event, 'type', None)
    if kind not in _input_events():
        return
    _input_state['at'] = time.perf_counter()
    down = getattr(pygame, 'MOUSEBUTTONDOWN', None), getattr(pygame, 'FINGERDOWN', None)
    up = getattr(pygame, 'MOUSEBUTTONUP', None), getattr(pygame, 'FINGERUP', None)
    if kind in down:
        _input_state['held'] += 1
    elif kind in up:
        _input_state['held'] = max(0, _input_state['held'] - 1)


def note_scroll():
    """The choice's list moved this frame (a drag, a flick's glide, the wheel): frames come first for a while."""
    _input_state['at'] = time.perf_counter()


def interacting(now=None):
    now = time.perf_counter() if now is None else now
    return bool(_input_state['held']) or now - _input_state['at'] < INPUT_GRACE_S


def frame_begin():
    """A frame's work starts (the frame thread): the hints' worker waits until frame_end. Nests."""
    _frame_state['depth'] += 1
    _frame_state['seen'] = time.perf_counter()
    _frame_idle.clear()


def frame_end():
    _frame_state['depth'] = max(0, _frame_state['depth'] - 1)
    if not _frame_state['depth']:
        _frame_idle.set()


class frame_gap:
    """A stretch of a frame that waits without the interpreter lock (presenting it: pygame.display.flip, which on a phone
    waits for the display): the hints' worker may run through it even while frames come first."""

    def __enter__(self):
        self.depth, _frame_state['depth'] = _frame_state['depth'], 0
        _frame_idle.set()
        return self

    def __exit__(self, *exc):
        _frame_state['depth'] = self.depth
        if self.depth:
            _frame_idle.clear()
        return False


def _stepping_aside():
    """The preview's `pause` (choice_hints.preview_choices, input_hints.preview_answer): while the player is touching or
    scrolling, wait for the frame being made to finish; otherwise, after HINT_SLICE_S of work sleep HINT_REST_S, which
    lets the frame thread take the interpreter lock."""
    since, mode = [time.perf_counter()], [None]

    def pause():
        now = time.perf_counter()
        first = now - _frame_state['seen'] < FRAME_MARKS_S and (WORKER_MODE == 'frames' or interacting(now))
        if first != mode[0]:
            # A waking frame waits for the worker to let go of the interpreter lock, at most the switch interval: 1 ms
            # while the player is at it, Python's own (5 ms) otherwise, as previews ran before frames were marked.
            mode[0] = first
            sys.setswitchinterval(SWITCH_S if first else _quiet['switch'])
        if first:
            if not _frame_idle.is_set():
                _frame_idle.wait(FRAME_WAIT_S)
            since[0] = time.perf_counter()
            return
        if now - since[0] >= HINT_SLICE_S:
            time.sleep(HINT_REST_S)
            since[0] = time.perf_counter()
    return pause


_quiet_lock = threading.Lock()
_quiet = {'depth': 0, 'was': False, 'switch': .005}
SWITCH_S = .001


def _quietly(work, *args, **kwargs):
    """`work` with the cycle collector's automatic runs held off (the hints' worker). CPython 3.14's collector isn't
    incremental: a full collection walks every tracked object in the app holding the interpreter lock, and a preview's
    many short-lived copies set one off (on the g54 a 3.3 s frozen frame; 0.5 s on the PC with a heap of 2 million
    objects). The copies hold no cycles, so they go as soon as they're dropped, and nothing waits for collecting. The
    frame thread's own cycles wait for the end of the preview; collecting resumes then."""
    with _quiet_lock:
        if not _quiet['depth']:
            _quiet['was'] = gc.isenabled()
            gc.disable()
            _quiet['switch'] = sys.getswitchinterval()       # (the worker's pause sets it by the player's doing)
        _quiet['depth'] += 1
    try:
        return work(*args, **kwargs)
    finally:
        with _quiet_lock:
            _quiet['depth'] -= 1
            if not _quiet['depth']:
                sys.setswitchinterval(_quiet['switch'])
                if _quiet['was']:
                    gc.enable()


_HINT_WORKER = None


def _hint_worker():
    global _HINT_WORKER
    if _HINT_WORKER is None:
        from concurrent.futures import ThreadPoolExecutor
        _HINT_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='choice-hints')
    return _HINT_WORKER


def submit_hint(work, *args, **kwargs):
    """`work(*args, pause=..., **kwargs)` on the hints' worker, stepping aside for the frames, the collector held off."""
    return _hint_worker().submit(_quietly, work, *args, pause=_stepping_aside(), **kwargs)
from .fonts import TextStyle
from .ui_assets import Rect


# Choice hints' row tints (choice_hints.preview_choices), shared with exp-runtime's minigame prompt colours.
# shshd-runtime: `track` (a notice that only says something changed, CHOICE_HINTS_PLAN.md W8) is drawn as mixed: amber.
HINT_COLORS = {'gain': (189, 237, 199), 'loss': (251, 201, 199),
               'no_gain': (251, 201, 199), 'mixed': (251, 228, 175), 'track': (251, 228, 175)}
# shshd-runtime: the same hints on the Claire Hart skin's dark rows (owner, 2026-11-22: they have to read there too),
# saturated enough to tell apart over its teal (ChoiceRenderer.draw_skinned).
SKIN_HINT_COLORS = {'gain': (62, 190, 104), 'loss': (214, 74, 70), 'no_gain': (214, 74, 70), 'mixed': (226, 168, 52),
                    'track': (226, 168, 52)}
# A hinted row's tab: its width and its mark's size, in points, and the mark's colour. The mark says the hint without the
# colour, for players who see green and red alike (audit UI-6; the owner's pick, 2026-12-28): up a gain, down a loss, a
# diamond anything else.
HINT_TAB, HINT_MARK, HINT_INK = 9, 5.6, (24, 28, 38)


@lru_cache(maxsize=48)
def _hint_tab(hint, width, height, k, _native):
    large = 4                                           # (drawn large and scaled down: smooth edges)
    tab = pygame.Surface((width * large, height * large), pygame.SRCALPHA)
    tab.fill(SKIN_HINT_COLORS[hint])
    half = HINT_MARK * k * large / 2
    x, y = width * large / 2, height * large / 2
    pygame.draw.polygon(tab, HINT_INK, {
        'gain': [(x - half, y + half), (x, y - half), (x + half, y + half)],
        'loss': [(x - half, y - half), (x, y + half), (x + half, y - half)],
    }.get('loss' if hint == 'no_gain' else hint) or [(x - half, y), (x, y - half), (x + half, y), (x, y + half)])
    return pygame.transform.smoothscale(tab, (width, height))


def draw_hint_tab(canvas, area, hint, k):
    """The tab down a hinted row's left edge (`area`, pixels; `k` pixels a point)."""
    canvas.blit(_hint_tab(hint, max(2, round(HINT_TAB * k)), max(1, area.height), k, pygame.native()), area.topleft)


# `SHSWidgetMenu::setPortrait` keeps three ARGB colors per theme: (even row, odd row, pressed row). Blue, pink
# and gold are (white, near-white tint, saturated tint); theme 3 (gray) holds opaque green / red / blue, which
# reads as an unfinished placeholder (no gray character ever has a choice). The odd-row values below are the
# binary's, darkened by the ~8 levels the light-mode photos show over them (blue and gold measured, pink assumed).
ROW_COLORS = {1: ((255, 255, 255, 243), (233, 243, 242, 243), (170, 225, 249, 180)),
              2: ((255, 255, 255, 243), (242, 231, 230, 243), (250, 214, 211, 180)),
              3: ((0, 255, 0, 255), (255, 0, 0, 255), (0, 0, 255, 180)),
              0: ((255, 255, 255, 243), (226, 208, 188, 243), (238, 188, 130, 180))}
RULE, END_RULE = (136, 136, 136), (175, 175, 175)     # HD's row rules and the closing rule (light-mode photos)


class ChoiceRenderer:
    hint_job = None

    def __init__(self, resources, text_renderer, artwork, scale=1):
        self.resources, self.text, self.art = resources, text_renderer, artwork
        self.layout = None
        # `scale` is canvas pixels per 320x480 logical unit (see
        # DialogueRenderer): every position below is logical and multiplied
        # by it, so HD art keeps its own density instead of being shrunk to
        # 1x and stretched back up.
        self.scale = scale
        # SRCALPHA: the background is composited separately by Desktop, at
        # real window resolution instead of this canvas's fixed 320x480 --
        # see desktop_dialogue.py's DialogueRenderer for the same treatment.
        # `wide` spans HD's whole 384-unit frame; `canvas` is a view of the
        # 320-unit column (see DialogueRenderer), and the portrait housing,
        # which reaches 7 units past the column's left edge, draws on `wide`.
        self.margin = round(32 * scale)
        self.wide = pygame.Surface((320 * scale + 2 * self.margin, 480 * scale), pygame.SRCALPHA).convert_alpha()
        self.canvas = self.wide.subsurface((self.margin, 0, 320 * scale, 480 * scale))
        self.footer_text = ''
        self.cached_key = self.cached_page = self.cached_details = None
        self.hint_key = None
        self.hints = ()
        self.hint_ms = 0            # preview time not yet handed to Desktop (take_hint_ms)
        self.hint_job = None        # (page key, future) of hints being worked out on the worker (BACKGROUND_HINTS)
        self.hint_since = None      # ticks when the page on show first wanted its hints (the test channel's timing)
        self.hint_took_ms = None    # from then until they were ready, for the last page worked out
        self.viewport = pygame.Rect(0, 0, 320, 421)
        self.pending_background = None
        self.pending_background_origin = (160, 180)

    def take_hint_ms(self):
        """Milliseconds spent on Choice hints since the last call."""
        spent, self.hint_ms = self.hint_ms, 0
        return spent

    def hd(self):
        try:
            return bool(self.art.hd_chrome())
        except AttributeError:
            return False

    def hd_timer(self):
        """Whether the HD build's own timed-choice wheel applies: it needs
        HD-only resource 155 (see content.HD_ASSET_MAP). Without an HD app
        bundle -- e.g. an episode that never shipped on HD -- a timed choice
        falls back to Android's lower timer panel (layout 22, assets 708/709)."""
        try:
            return self.art.has_hd_bundle()
        except (AttributeError, ContentError):
            return False

    def page(self, session):
        details = session.pending.details
        game = session.engine.word_game
        # (Show Picked Choices: the record's size too, or a choice laid out before the answer would keep no tick)
        picked = (len(getattr(getattr(session, 'real_session', session), 'read_lines', None) or ())
                  if self.show_picked or self.show_unseen else -1)
        self.text_scale = self.scale_for(session, details, game)
        # (last, what the choice on show can have changed under it, the pause menu's Text Size and Disable Choice Timer: laid
        # out again, but not faded in again. The switch left the choice as it was, and the classic look's clock then stopped
        # the story: audit SCR-1, 2026-12-30)
        key = (serial_of(session), session.scene, session.vm.steps_executed, game.round if game else None, picked,
               (self.text_scale, details.get('timeout_ms') or 0, len(details.get('options') or ())))
        if game:
            details = dict(details, options=game.options, enabled=[True] * len(game.options), minigame=True)
        if key != self.cached_key:
            marks = self.row_marks(session, game)
            if marks:
                details = dict(details, marks=marks)    # (C4: a bundle's chapter menu marks its chapters' trophies)
            if self.layout is None:
                self.layout = ChoiceLayout(self.resources)
            character = details['character_id']
            from .game_look import character_type
            theme = character_type(self.resources, session.engine, character)
            variants = session.engine.character_art_variants.get(character, ())
            has_portrait = character >= 0 and bool(variants) and variants[0] > 0
            page = None
            if game and getattr(game, 'hd', False) and self.hd() and self.hd_timer():
                # SHSUIMenu::initActionMenu: the same menu, timed and scored.
                page = self.fitting_page(self.hd_page, dict(details, timeout_ms=game.duration_ms), theme, has_portrait, scored=True)
            elif not game and self.hd() and self.hd_timer():
                page = self.fitting_page(self.hd_page, details, theme, has_portrait)
            elif game and getattr(game, 'hd', False) and self.cod():
                page = self.fitting_page(self.cod_page, dict(details, timeout_ms=game.duration_ms), theme, has_portrait, scored=True)
            elif not game and self.cod():
                page = self.fitting_page(self.cod_page, details, theme, has_portrait)
            if page is None:
                page = self.layout.page(details, theme=theme, has_portrait=has_portrait,
                                        text_history=getattr(session, 'bitmap_history', None),
                                        timer_panel=not self.hd_timer())
            self.cached_page, self.cached_details = page, details
            self.fitted_scale = self.text_scale
            # The key before a density change (set_story_scale): the same choice laid out again, not a new one, keeps
            # its age (2026-11-18: a saved game's 3:4 screenshot at 9:20 drew the choice faded out, and so did the frame after).
            previous = self.cached_key if self.cached_key is not None else self.__dict__.pop('rescaled_key', None)
            if previous is not None and previous[:-1] == key[:-1]:
                previous = key              # (Text Size or the timer's switch changed under it: the same choice)
            if key != previous and (game is None or previous is None or previous[0] != key[0] or previous[3] is None):
                self.age_ms = 0          # a new choice (or the quiz's first deal): it fades in, its labels fly on again
            self.cached_key = key
        if self.fitted_scale is not None:
            self.text_scale = self.fitted_scale         # (what the page on show is drawn at)
        return self.cached_page

    fitted_scale = None
    text_pitch = None       # how far apart lines sit, as a share of the game's own; None text_size.spacing's
    # A text too long for one answer to show under it (hd_choice's `crowded`; no story of the games has one): the game's own
    # size where Text Size made it larger, then smaller ones, their lines closer too in the end.
    SMALLER = ((.85, None), (.7, None), (.6, .8), (.5, .65), (.4, .5), (.3, .4))

    def fitting_page(self, make, details, theme, has_portrait, **options):
        """`make`'s page (hd_page, cod_page) at the choice's size, or at the largest under it that leaves room for an answer."""
        scale, self.text_pitch = self.text_scale, None
        page = make(details, theme, has_portrait, **options)
        if page is None or not page.crowded:
            return page
        for smaller, pitch in ((1, None), *self.SMALLER):
            if smaller < scale:
                self.text_scale, self.text_pitch = smaller, pitch
                page = make(details, theme, has_portrait, **options)
                if not page.crowded:
                    break
        return page

    def pitch(self):
        return text_size.spacing(self.text_scale) if self.text_pitch is None else self.text_pitch

    text_scale = 1      # Display's Text Size for the choice shown (text_size.py); 1 the game's own

    def scale_for(self, session, details, game):
        """The size this choice is laid out at: a quiz and the app's own long prompts (`panel_limit`) keep theirs."""
        return 1 if game is not None or details.get('panel_limit') else text_size.of(session)

    def sized(self, name, size=None):
        """(the face's name, the face, its FontMetrics' gap maker) at the choice's Text Size; `size` for a face at a size of
        its own (load_font_sized)."""
        from .vector_text import cap_height, load_font_sized
        scale = self.text_scale
        library = self.resources.library
        own = self.text.font(name) if size is None else load_font_sized(library, name, size)
        if scale == 1 or own is None or cap_height(own) is None:
            return name, own, lambda gap: gap
        font = self.text.font(text_size.sized_name(name, scale)) if size is None else text_size.sized_font(own, scale)
        pitch = self.pitch()
        return (text_size.sized_name(name, scale), font,
                lambda gap: (cap_height(own) + gap) * pitch - cap_height(font))

    OPTION_FONT = 'ArialRoundedMTBold16@15'     # SHSEngine::initFonts: the option labels are 30 points
    # shshd-runtime: an option's detail line (a place's opening hours) in the option face, smaller and lighter, as the settings
    # show an option's value under its name (owner, 2026-11-14).
    DETAIL_FONT, DETAIL_SIZE, DETAIL_LIGHTEN = 'ArialRoundedMTBold16@11', 11, .35

    age_ms = 0          # since the current choice appeared (Desktop.tick), for its labels' fly-on and its fade-in
    overlay = None      # the HD timer layers (circle timer, running man), outside the menu view's fades

    def hd_page(self, details, theme, has_portrait, scored=False):
        """SHSWidgetMenu's own panel (hd_choice.py), or None when the HD layout bank or vector fonts are missing."""
        from .choice import TITLE_FONTS
        from .hd_choice import FontMetrics, hd_choice_page, TITLE_GAP, DESCRIPTION_GAP, OPTION_GAP
        from .vector_text import cap_height, descent
        library = getattr(self.resources, 'library', None)
        layouts = self.hd_layouts()
        if library is None or layouts is None:
            return None
        title_font = TITLE_FONTS.get(theme, 'PajamaHipY26')
        title = self.text.font(title_font)
        body_name, body, body_gap = self.sized(BODY_FONT)
        _, option, option_gap = self.sized(BODY_FONT, 15)
        if option is None or None in (cap_height(title), cap_height(body), cap_height(option), descent(title)):
            return None
        self.text.register(self.option_font(), option)
        _, detail, detail_gap = self.sized(BODY_FONT, self.DETAIL_SIZE) if details.get('details') else (None, None, None)
        if detail is not None and cap_height(detail) is not None:
            self.text.register(self.detail_font(), detail)
        else:
            detail = None
        if not self.cod():
            # The menu's description and options are HD's dialogue body face, whose '{' is a song note (dialogue.py
            # NOTE_FRAMES): King of Diss's sung choices ("{ It looks like his father was a grizzly... {").
            from .dialogue import NOTE_ADVANCE, NOTE_OFFSET, NOTE_SIZE, with_note
            k = self.text_scale
            note = (NOTE_SIZE, NOTE_OFFSET, NOTE_ADVANCE) if k == 1 else (
                tuple(n * k for n in NOTE_SIZE), tuple(n * k for n in NOTE_OFFSET), NOTE_ADVANCE * k)
            body, option = with_note(body, *note), with_note(option, *note)
        color = {1: (1, 76, 215), 2: (166, 45, 45), 3: (108, 108, 108)}.get(theme, (223, 163, 52))
        # The option font is the theme color itself (SHSEngine::initFonts); the two half-alpha labels make it
        # lighter (draw_hd), so the photo-fitted OPTION_COLORS do not apply here.
        return hd_choice_page(
            layouts, details, theme=theme, has_portrait=has_portrait,
            title=FontMetrics(title, cap_height(title), TITLE_GAP / 2, descent(title)), title_font=title_font,
            description=FontMetrics(body, cap_height(body), body_gap(DESCRIPTION_GAP / 2)), description_font=body_name,
            option=FontMetrics(option, cap_height(option), option_gap(OPTION_GAP / 2)), color=color,
            spacing=self.pitch(),
            option_color=color, scored=scored,
            detail=None if detail is None else FontMetrics(detail, cap_height(detail), detail_gap(OPTION_GAP / 2)),
            detail_color=tuple(round(c + (255 - c) * self.DETAIL_LIGHTEN) for c in color))

    def cod(self):
        """Cause of Death: its iPhone SHSWidgetMenu, which is SHS HD's at half scale (hd_choice.COD_GEOMETRY)."""
        try:
            return self.art.game_id() == 'cod'
        except AttributeError:
            return False

    def cod_page(self, details, theme, has_portrait, scored=False):
        """CoD's own panel from its layout bank (resource 14), or None without vector fonts (an IPA library with no
        art source draws with fixed atlases, so it keeps the Android page). initFonts (1.4.7 00026234), per theme:
        the title is the bundled name face 26 in dark red (theme 2 rose 0xffb44e4e) with its stroke twin (4.0), gap
        8; the description Arial Rounded 16, black (theme 2 rose), gap 10; the options Arial Rounded 15, black
        (theme 2 rose), gap 8."""
        from .choice import TITLE_FONTS
        from .hd_choice import COD_GEOMETRY, FontMetrics, hd_choice_page
        from .hd_layout import BankLayouts
        from .vector_text import cap_height, descent, load_font
        library = getattr(self.resources, 'library', None)
        if library is None:
            return None
        if self.layout is None:
            self.layout = ChoiceLayout(self.resources)
        title_font = TITLE_FONTS.get(theme, 'PajamaHipY26')
        title = self.text.font(title_font)
        body_name, body, body_gap = self.sized(BODY_FONT)
        own_option = load_font(library, 'ArialRoundedMTBold15')
        option = load_font(library, text_size.sized_name('ArialRoundedMTBold15', self.text_scale))
        if None in (cap_height(title), cap_height(body), cap_height(option), descent(title)):
            return None
        self.text.register(self.option_font(), option)
        spacing = self.pitch()
        color = (180, 78, 78) if theme == 2 else (0, 0, 0)
        return hd_choice_page(
            BankLayouts(self.layout.bank), details, theme=theme, has_portrait=has_portrait,
            title=FontMetrics(title, cap_height(title), 8, descent(title)), title_font=title_font,
            description=FontMetrics(body, cap_height(body), body_gap(10)), description_font=body_name,
            option=FontMetrics(option, cap_height(option),
                               8 if spacing == self.text_scale == 1 else (cap_height(own_option) + 8) * spacing - cap_height(option)),
            color=color, option_color=color, scored=scored, geometry=COD_GEOMETRY, spacing=spacing)

    def option_font(self):
        """The option labels' face, by the name the text renderer keeps it under at the choice's Text Size."""
        return text_size.sized_name(self.OPTION_FONT, self.text_scale)

    def detail_font(self):
        return text_size.sized_name(self.DETAIL_FONT, self.text_scale)

    def hd_layouts(self):
        if getattr(self, '_hd_layouts', None) is None:
            from .hd_layout import HdLayouts
            library = getattr(self.resources, 'library', None)
            layouts = HdLayouts(library) if library is not None else None
            self._hd_layouts = layouts if layouts is not None and layouts.bank() is not None else False
        return self._hd_layouts or None

    # Real HD device confirmed (reference/IMG_0084.PNG, and a screenshot of
    # this exact "parking ticket" choice sent directly): a timed choice
    # shows a 12-slice wheel straddling the choice box's own bottom border,
    # horizontally centered -- not the top-right icon this build first
    # guessed at, and not this build's original "Xs" text appended to the
    # footer hint. Measured directly against that screenshot: the wheel's
    # diameter is ~22% of the box's own width (re-measured at HD's true
    # ~3.9 px per unit; the first pass assumed 4.27 and read 17.6%), and its center sits
    # almost exactly on the border (~5.7% of its own diameter above it).
    # Colors sampled from the same screenshot: a fixed cyan fill/light-gray
    # unfilled split (not theme-colored -- unlike the box border, this
    # didn't visibly vary between the one blue-theme and one default-theme
    # reference available), with the box's own border color carried
    # through as the wheel's outer rim so it reads as one continuous
    # shape instead of a circle sitting on top of a straight line.
    #
    # SHSCircleTimerLayer's native mechanism -- 16 pre-baked frame images
    # cross-fading in over the countdown, from HD-only resource 155's
    # frames 12-27 (see content.HD_ASSET_MAP) -- is understood at the
    # decompile level, but Ghidra's float-heavy per-frame position formula
    # didn't resolve to a geometrically consistent layout on inspection.
    # This renders the same real-device-measured *appearance* (a 12-slice
    # wheel, not literally the 16 native frames) with plain pygame drawing
    # instead of compositing the real frames at guessed positions.
    _WHEEL_SEGMENTS = 12
    _WHEEL_FILL = (90, 225, 255)
    _WHEEL_EMPTY = (226, 226, 226)
    _WHEEL_RING = (245, 245, 245)

    @lru_cache(maxsize=8)
    def timer_panel(self, theme, width, height, dark=False):
        """Android's timed-choice lower panel (layout 22), at canvas density."""
        k = self.scale
        layer = pygame.Surface((width * k, height * k), pygame.SRCALPHA).convert_alpha()
        bank = self.layout.bank
        hidden_until = 0
        for number, (node, rect) in enumerate(bank.walk(22, Rect(0, 0, width, height)), 1):
            if number <= hidden_until:
                continue
            # 000d9038 hides the score capsule (root 13) for ordinary choices.
            visible = node.flags & 16 and number != 13
            if node.kind == 7 and not visible:
                hidden_until = number + sum(1 for _ in bank.walk(node.payload[0]))
                continue
            if node.kind == 1 and visible and rect.width > 0 and rect.height > 0:
                slot, frame = node.payload
                pack = {1: 204, 2: 220, 3: 252}.get(theme, 236)
                image = self.art.page_frame({0: 126, 2: pack}[slot], frame, k)
                layer.blit(pygame.transform.scale(image, (round(rect.width * k), round(rect.height * k))),
                           (round(rect.x * k), round(rect.y * k)))
        return layer

    def draw_timer(self, position, elapsed_fraction):
        """00082744: base 708, then 709 swept clockwise from twelve o'clock."""
        k = self.scale
        position = round(position[0] * k), round(position[1] * k)
        fraction = min(1., max(0., elapsed_fraction))
        if getattr(getattr(self.resources, 'library', None), 'kind', 'apk') == 'ipa':
            # GameModel::init passes common frames 7..22 to the native iOS
            # circle layer. Each wedge fades over its own 1/16 interval,
            # holding opacity .8 for the first .4 of that interval.
            for index in range(16):
                progress = fraction * 16 - index
                opacity = min(1., max(0., (1 - progress) / .6)) * .8
                if opacity <= 0:
                    continue
                image = self.art.frame_scaled(126, 7 + index, k).copy()
                quadrant = index // 4
                x = 25 * k - image.get_width() if quadrant >= 2 else 25 * k
                y = 25 * k - image.get_height() if quadrant in (0, 3) else 25 * k
                image = faded(image, round(opacity * 255))
                self.canvas.blit(image, (position[0] + 6 * k + x, position[1] + 5 * k + y))
            return
        self.canvas.blit(self.art.frame_scaled(708, 0, k), position)
        if fraction <= 0:
            return
        timer = self.art.frame_scaled(709, 0, k).copy()
        if fraction < 1:
            mask = pygame.Surface(timer.get_size(), pygame.SRCALPHA)
            cx, cy = timer.get_width() / 2, timer.get_height() / 2
            radius = math.hypot(cx, cy) + 1
            points = [(cx, cy)] + [(cx + radius * math.sin(t), cy - radius * math.cos(t))
                                  for t in (fraction * 2 * math.pi * i / 120 for i in range(121))]
            pygame.draw.polygon(mask, (255, 255, 255, 255), points)
            timer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.canvas.blit(timer, position)

    def draw_timer_wheel(self, page, remaining_ms, timeout_ms):
        box = page.box
        k = self.scale
        # The rim carries the box's own border color, which follows the theme.
        rim_color = {1: (41, 104, 221), 2: (196, 90, 90), 3: (100, 100, 100)}.get(page.theme, (207, 152, 62))
        diameter = max(16, round((box.width - 20) * 0.22))
        radius = diameter / 2 * k
        cx = (box.x + box.width / 2) * k
        # The box's visible bottom line sits BORDER_LINE_OFFSET below the
        # rect box() is given (here inset 10 from page.box); see
        # DialogueRenderer.BORDER_LINE_OFFSET.
        border_y = box.y + box.height - 10 + DialogueRenderer.BORDER_LINE_OFFSET
        cy = (border_y - diameter * 0.057) * k
        # The wheel starts fully cyan and loses segments as time runs out,
        # not the other way around (direct user guidance -- a real
        # sequence of frames confirming the animation's own time direction
        # wasn't available, but this matches the more common "draining"
        # countdown convention and is what was actually asked for).
        fraction = max(0, remaining_ms) / timeout_ms if timeout_ms else 0
        filled = fraction * self._WHEEL_SEGMENTS

        # HD's wheel (light-mode photo): a thin gray rim where it stands inside the box, the box's own
        # colored border bulging below the border line, a white ring, then the pie (0.85 of the radius)
        # with faint seams.
        hd = self.hd()
        if hd:
            clip = self.canvas.get_clip()
            below = clip.clip(pygame.Rect(0, round(border_y * k) - 1, self.canvas.get_width(),
                                          self.canvas.get_height()))
            above = clip.clip(pygame.Rect(0, 0, self.canvas.get_width(), round(border_y * k) - 1))
            self.canvas.set_clip(above)
            pygame.draw.circle(self.canvas, (177, 177, 177), (cx, cy), radius)
            self.canvas.set_clip(below)
            pygame.draw.circle(self.canvas, rim_color, (cx, cy), radius * 1.1)
            self.canvas.set_clip(clip)
            pygame.draw.circle(self.canvas, (255, 255, 255), (cx, cy), radius * 0.965)
            pie_radius = radius * 0.85
        else:
            pygame.draw.circle(self.canvas, rim_color, (cx, cy), radius)
            pygame.draw.circle(self.canvas, self._WHEEL_RING, (cx, cy), radius * 0.85)
            pie_radius = radius * 0.74
        for index in range(self._WHEEL_SEGMENTS):
            level = min(1.0, max(0.0, filled - index))
            if level <= 0:
                color = self._WHEEL_EMPTY
            elif level >= 1:
                color = self._WHEEL_FILL
            else:
                color = tuple(round(e + (f - e) * level) for e, f in zip(self._WHEEL_EMPTY, self._WHEEL_FILL))
            # Counter-clockwise from 12 o'clock: confirmed from a real
            # half-elapsed screenshot (reference/IMG_0086.PNG) showing the
            # filled half on the wheel's left side, not the right.
            start = -math.pi / 2 - index * 2 * math.pi / self._WHEEL_SEGMENTS
            end = start - 2 * math.pi / self._WHEEL_SEGMENTS
            points = [(cx, cy)] + [(cx + pie_radius * math.cos(t), cy + pie_radius * math.sin(t))
                                   for t in (start + (end - start) * i / 8 for i in range(9))]
            pygame.draw.polygon(self.canvas, color, points)
        if hd:
            for index in range(self._WHEEL_SEGMENTS):
                angle = -math.pi / 2 - index * 2 * math.pi / self._WHEEL_SEGMENTS
                pygame.draw.line(self.canvas, (110, 226, 250), (cx, cy),
                                 (cx + pie_radius * math.cos(angle), cy + pie_radius * math.sin(angle)), max(1, round(k * .5)))
        # A divider line at every one of the 12 segment seams read as too
        # prominent against the small wheel (direct user feedback against
        # a live render, matched against the real screenshots' own much
        # subtler lines) -- the color transitions between filled and
        # unfilled wedges already read as segments without them.

    # -- HD (hd_choice.py) ---------------------------------------------------------------------------------------
    @lru_cache(maxsize=64)
    def hd_piece(self, slot, frame, theme, cod=False):
        """A widget node's image at canvas density (the HD packs are one pixel per point). Cause of Death's widgets
        name its common pack 126 (slot 0) and its theme's box pack (slot 2), drawn as its dialogue draws them (2x with
        the SHS HD art source)."""
        if cod:
            pack = 126 if slot == 0 else {1: 204, 2: 220, 3: 252}.get(theme, 236) if slot == 2 else None
            try:
                return None if pack is None else self.art.frame_scaled(pack, frame, self.scale)
            except (ContentError, IndexError, ValueError):
                return None
        layouts = self.hd_layouts()
        image = layouts.frame(layouts.pack_for(slot, theme), frame)
        if image is None:
            return None
        k = self.scale / 2
        if k == 1:
            return image
        return pygame.transform.smoothscale(image, (max(1, round(image.get_width() * k)),
                                                    max(1, round(image.get_height() * k))))

    TILED_KEPT = 96

    def tile(self, image, rect):
        """`CSMasterImage::drawTiledNoCP`: the image repeated from the rectangle's top-left, clipped to it. A run of
        repeats is one sheet, made once (the panel's edge strips were hundreds of blits a frame: 15 ms of the choice
        screen's frame on a PC, three times that on the iPad)."""
        clip = self.canvas.get_clip()
        self.canvas.set_clip(rect.clip(clip))
        w, h = image.get_size()
        columns, rows = -(-rect.width // w), -(-rect.height // h)
        if columns * rows <= 2:
            for y in range(rect.y, rect.bottom, h):
                for x in range(rect.x, rect.right, w):
                    self.canvas.blit(image, (x, y))
        else:
            tiled = self.__dict__.setdefault('_tiled', {})
            key = (id(image), columns, rows)
            found = tiled.pop(key, None)
            if found is None or found[0] is not image:
                sheet = pygame.Surface((columns * w, rows * h), pygame.SRCALPHA)
                for y in range(rows):
                    for x in range(columns):
                        sheet.blit(image, (x * w, y * h))
                found = image, sheet
            tiled[key] = found                  # (most recently used last)
            while len(tiled) > self.TILED_KEPT:
                del tiled[next(iter(tiled))]
            self.canvas.blit(found[1], rect.topleft)
        self.canvas.set_clip(clip)

    def panel_layouts(self, geometry):
        """The layout bank a panel of `geometry` is drawn from: HD's, or (CoD) the game's own resource 14."""
        from .hd_choice import HD_GEOMETRY
        if geometry is HD_GEOMETRY:
            return self.hd_layouts()
        from .hd_layout import BankLayouts
        return BankLayouts(self.layout.bank)

    def hd_widget(self, layout_id, x, y, width, height, theme, *, hidden=(), shown=(), geometry=None):
        """`CSLightWeightWidget::setLocation` + `draw` at the build's points (x, y, width, height)."""
        from .hd_choice import HD_GEOMETRY
        g = geometry or HD_GEOMETRY
        k, d = self.scale, g.density
        # The pieces' places, worked out once: walking the layout tree for the header, the description and the footer
        # was about 5 ms of each redrawn menu frame on a phone (g54, 2026-11-17). The same places, in the same order.
        key = (id(self.resources), id(g), layout_id, x, y, width, height, tuple(hidden), tuple(shown), k)
        places = self.__dict__.setdefault('_widget_places', {}).get(key)
        if places is None:
            ox, oy = g.units(x, y)
            places = []
            for _, node, visible, (nx, ny, w, h) in self.panel_layouts(g).nodes(
                    layout_id, (ox, oy), size=(width / d, height / d), hidden=hidden, shown=shown):
                if not visible or node.kind != 1 or w <= 0 or h <= 0:
                    continue
                places.append((node.payload, pygame.Rect(round(nx * k), round(ny * k), round(w * k), round(h * k))))
            if len(self._widget_places) > 64:
                self._widget_places.clear()
            self._widget_places[key] = places
        for payload, rect in places:
            image = self.page_piece(*payload, theme, g is not HD_GEOMETRY)
            if image is not None:
                self.tile(image, pygame.Rect(rect))

    def hd_line(self, color, x, y, width, geometry=None):
        """A one-point rule at the build's points."""
        from .hd_choice import HD_GEOMETRY
        g = geometry or HD_GEOMETRY
        k = self.scale
        ux, uy = g.units(x, y)
        self.canvas.fill(color, (round(ux * k), round(uy * k), round(width / g.density * k),
                                 max(1, round(k / g.density))))

    def draw_hd(self, target, session, page, scroll, pointer, pressed, choice_hints, focus=None):
        from .hd_choice import (DESCRIPTION_WIDGET, SCORE_CAPSULE, SEPARATOR, ROW_SEPARATOR, HEADER_NORMAL_ROOT,
                                HEADER_TALL_ROOT)
        k = self.scale
        g = page.geometry
        x0, width, inset = g.panel_x, g.panel_width, g.table_inset

        def px(rect):
            return pygame.Rect(round(rect.x * k), round(rect.y * k), round(rect.width * k), round(rect.height * k))

        # A settled menu (its labels flown on, no timer or quiz) that nothing changed since the last frame -- the same
        # page, scroll, pressed / hovered / focused row and hints -- is last frame's: redrawing it was about 15 ms a
        # frame on a phone (more at a narrow frame's 2.4 pixels a unit), most of a frame's budget.
        game = session.engine.word_game if page.scored else None
        timed = page.timer_center is not None and session.remaining_ms is not None
        ui = self.ch_ui(page)
        rest = None
        # shshd-runtime: a timed menu and the quiz too, while only their timer moves (the wheel and the running man are
        # on the overlay, redrawn alone): the whole panel every frame was about 26 ms of the quiz's frame on a phone
        # (g54, 2026-11-17: 20-29 fps). The quiz's score is in the key, its effect is the overlay's; its labels' flights
        # are not still.
        still_game = game is None or (not game.fly_off_ms and game.fly_off_row < 0)
        if (target is None and still_game and all(self.label_home(row, game) >= 1 for row in page.rows)):
            table = page.table
            if game is not None:
                downs = tuple(game.selected == row.index or game.selected < 0 and focus == row.index
                              for row in page.rows)
            else:
                downs = tuple(pressed == ('choose', row.index) or focus == row.index or (
                    pointer is not None and pygame.Rect(row.rect.x, row.rect.y - scroll, row.rect.width, row.rect.height)
                    .clip(pygame.Rect(table.x, table.y, table.width, table.height)).collidepoint(pointer))
                    for row in page.rows)
            hints = (tuple(hint.kind for hint in self.hints) if choice_hints and self.hint_key == self.cached_key
                     else None)
            unseen = self.unseen_key == self.cached_key if self.show_unseen else None     # (Show Unseen Counts' arrival)
            rest = (id(page), scroll, downs, hints, unseen, id(self.wide), k, timed, game is not None and game.score, id(ui),
                    dark_mode.on(), self.text_scale)
            if rest == self.__dict__.get('_rest_key') and self.__dict__.get('_rest_buttons') is not None:
                if game is not None or timed:
                    self._overlay_clear()
                    self._draw_hd_clock(page, session, game, ui)
                return page, list(self._rest_buttons)
        self._rest_key = self._rest_buttons = None

        self.canvas.set_clip(None)
        self.wide.fill((0, 0, 0, 0))
        # The circle timer and the running man are layers of the engine view, not of the menu's view: they do not take
        # part in its fades (hd_choice.TRANSITION_MS), so they are drawn apart.
        if self.overlay is None or self.overlay.get_size() != self.canvas.get_size():
            self.overlay = pygame.Surface(self.canvas.get_size(), pygame.SRCALPHA).convert_alpha()
            self.overlay_area = None
        self._overlay_clear()
        self.pending_background = self.art.image(session.engine.panel.background_id)
        self.pending_background_origin = self.art.background_origin(self.pending_background, session.engine)
        if ui is not None:
            buttons = self.draw_skinned(ui, session, page, scroll, pointer, pressed, choice_hints, focus, game)
            return self._finish_hd(target, session, page, scroll, game, buttons, rest, ui)
        theme = page.theme
        # drawSelf: header, description, its separator, title, description text, footer, side strips.
        tall = (HEADER_NORMAL_ROOT,), (HEADER_TALL_ROOT,)
        hidden, shown = (tall if page.tall_title else tall[::-1])
        self.hd_widget(page.header_widget, x0, page.top, width, page.header_height, theme,
                       hidden=hidden, shown=shown, geometry=g)
        body_top = page.top + page.header_height
        self.hd_widget(DESCRIPTION_WIDGET, x0, body_top, width, page.description_height, theme, geometry=g)
        self.hd_line(dark_mode.CHOICE_RULE if dark_mode.dark() else SEPARATOR, x0 + inset, body_top + page.description_height - 1, width - 2 * inset, g)
        x, y = page.title_origin
        # On the frame-wide layer: a title's stroke and italic overhang may pass the column's edge.
        self.text.draw_layout(self.wide, page.title_font, page.title, x * k + self.margin, y * k, scale=k)
        x, y = page.description_origin
        self.text.draw_layout(self.canvas, page.description_font, page.description, x * k, y * k, scale=k,
                              inline=self.hd_notes(theme), inline_density=2 / self.text_scale)
        self.hd_widget(page.footer_widget, x0, page.footer_top, width, page.footer_height, theme,
                       hidden=(SCORE_CAPSULE,) if page.timer_center and not page.scored else (), geometry=g)
        strip = self.page_piece(2, 3, theme, g.density == 1)
        if strip is not None:
            _, top = g.units(0, body_top)
            height = (page.description_height + page.rows_height) / g.density
            for left in (x0, x0 + width - inset):
                ux, _ = g.units(left, 0)
                self.tile(strip, px(Rect(ux, top, inset / g.density, height)))
        # SHSMenu's table view.
        buttons = []
        table = px(page.table)
        self.canvas.set_clip(table)
        even, odd, selected = dark_mode.choice_rows(theme) if dark_mode.dark() else page.row_colors
        row_rule = dark_mode.CHOICE_ROW_RULE if dark_mode.dark() else ROW_SEPARATOR
        game = session.engine.word_game if page.scored else None
        for row in page.rows:
            rect = Rect(row.rect.x, row.rect.y - scroll, row.rect.width, row.rect.height)
            # Rounded by its edges, so each row starts where the one above it ends: rounding the top and the height
            # apart left some rows a pixel over the next, whose band then hid that row's one-pixel rule (the g54, 2.4
            # pixels a unit, 2026-11-28: every other rule gone).
            top, left = round(rect.y * k), round(rect.x * k)
            area = pygame.Rect(left, top, round((rect.x + rect.width) * k) - left, round((rect.y + rect.height) * k) - top)
            hit = pygame.Rect(rect.x, rect.y, rect.width, rect.height).clip(
                pygame.Rect(page.table.x, page.table.y, page.table.width, page.table.height))
            hint = (self.hints[row.index].kind if choice_hints and self.hint_key == self.cached_key
                    and row.index < len(self.hints) else 'unknown')
            hint_color = HINT_COLORS.get(hint)
            down = (pressed == ('choose', row.index) or focus == row.index
                    or pointer is not None and hit.collidepoint(pointer))
            if game is not None:
                down = game.selected == row.index or game.selected < 0 and focus == row.index
            band = pygame.Surface(area.size, pygame.SRCALPHA)
            band.fill(selected if down else odd if row.position % 2 else even)
            self.canvas.blit(band, area.topleft)
            if hint_color:
                self.draw_hd_hint(area, hint, down, k)
            rule = max(1, round(k / g.density))
            self.canvas.fill(row_rule, (area.x, area.bottom - rule, area.width, rule))
            self.draw_hd_label(row, rect, scroll, self.label_home(row, game), g, theme)
            self.draw_chapter_mark(page, row, rect)
            if hit.height > 0:
                buttons.append((hit, ('choose', row.index)))
        if page.max_scroll:
            # shshd-runtime: more options above or below (owner, 2026-11-09): a fade over the edge row and a chevron that way.
            if scroll > .5:
                self.draw_hd_more(table, up=True)
            if scroll < page.max_scroll - .5:
                self.draw_hd_more(table, up=False)
        self.canvas.set_clip(None)
        return self._finish_hd(target, session, page, scroll, game, buttons, rest, None)

    # A hinted row's cue on SHS HD's rows (owner, 2026-12-09, ROADMAP 1.15: it was the whole row filled): the row keeps
    # its own colour under a wash of the hint's (lighter on the lit row), with a tab in the skin's stronger one (draw_hint_tab).
    HD_HINT_ALPHA, HD_HINT_ALPHA_LIT = 150, 90

    def draw_hd_hint(self, area, hint, down, k):
        """A hinted row's tint and tab over its band (`area`, pixels)."""
        tint = pygame.Surface(area.size, pygame.SRCALPHA)
        tint.fill((dark_mode.HINT_WASH if dark_mode.dark() else HINT_COLORS)[hint] + (self.HD_HINT_ALPHA_LIT if down else self.HD_HINT_ALPHA,))
        self.canvas.blit(tint, area.topleft)
        draw_hint_tab(self.canvas, area, hint, k)

    def chapter_mark_room(self, page, row):
        """C4: the room (units) a bundle's chapter menu keeps at `row`'s right end for its trophy, or 0."""
        marks = (self.cached_details or {}).get('marks')
        if not marks or row.index not in marks or not page.rows:
            return 0
        from .hd_choice import MARK_ROOM
        return MARK_ROOM * min(other.rect.height for other in page.rows)       # (a native row's)

    def draw_chapter_mark(self, page, row, rect):
        """C4 (mock-up V1): a bundle chapter's best-score trophy at its row's right end (`rect`, units), in the room the
        layout kept; grey and faint for one not earned yet (Show All)."""
        room = self.chapter_mark_room(page, row)
        if not room:
            return
        from .trophy_icon import draw_trophy
        k = self.scale
        mark = self.cached_details['marks'][row.index]
        if mark == 'picked':
            x, y, size = (rect.x + rect.width - room / 2 - 4) * k, (rect.y + rect.height / 2) * k, 0.72 * room * k
            unseen = self.unseen.get(row.index) if self.show_unseen and self.unseen_key == self.cached_key else None
            ink, rim = self.mark_colours(x, y)
            if unseen is None or not unseen.count:
                self.draw_picked_tick(x, y, size, ink, rim)
                return
            # (mock-up D, owner 2026-12-09: the count under a smaller tick, in the room the tick has today)
            small = 0.75 * size
            self.draw_picked_tick(x, y - 0.42 * small, small, ink, rim)
            self.draw_unseen_count(f'{unseen.count}' + ('' if unseen.whole else '+'), x, y + 0.55 * small, room * k,
                                   ink, rim)
            return
        earned = mark == 'earned'
        draw_trophy(self.canvas, (rect.x + rect.width - room / 2 - 4) * k, (rect.y + rect.height / 2) * k, 0.84 * room * k,
                    earned)

    show_picked = False     # Extras' Show Picked Choices (Desktop.show_picked_choices)
    show_unseen = False     # Extras' Show Unseen Counts (Desktop.show_unseen_counts; ROADMAP 3.65 (2)): it ticks the picked
                            # answers too, each with its count under it
    unseen = {}             # {row index: unread.Unseen or None} for the page `unseen_key`
    unseen_key = unseen_job = None

    def row_marks(self, session, game=None):
        """The marks at the rows' right ends: a bundle's chapter trophies (C4), else, with Show Picked Choices, the
        story choice's answers picked before ({index: 'earned' / 'eligible' / 'picked'}), or None."""
        from .score_lines import chapter_marks
        marks = chapter_marks(session)
        if not marks and (self.show_picked or self.show_unseen) and not game:
            real = getattr(session, 'real_session', session)          # (Disable Choice Timer's stand-in)
            marks = real.picked_marks() if hasattr(real, 'picked_marks') else None
        return marks or None
    PICKED_TICK = (96, 96, 96)      # the tick's grey, over a white edge, on a light row
    # On a dark row (the Claire Hart skins'), light over a dark edge: the white edge looked washed out there (owner,
    # 2026-12-09, with Show Unseen Counts' mock-ups). A row is dark when what's drawn under the mark is (MARK_DARK).
    PICKED_TICK_DARK, PICKED_EDGE_DARK, MARK_DARK = (232, 232, 232), (25, 25, 25), 110

    def mark_colours(self, x, y):
        """A picked answer's tick and count colours, (ink, edge), by the row drawn under (x, y) (canvas pixels)."""
        try:
            under = self.canvas.get_at((round(x), round(y)))
        except (IndexError, pygame.error):
            return self.PICKED_TICK, (255, 255, 255)
        if 0.3 * under.r + 0.59 * under.g + 0.11 * under.b < self.MARK_DARK:
            return self.PICKED_TICK_DARK, self.PICKED_EDGE_DARK
        return self.PICKED_TICK, (255, 255, 255)

    def draw_unseen_count(self, text, x, y, room, ink, rim):
        """Show Unseen Counts: `text` centred on (x, y) in the mark's room (`room` pixels wide), with an edge as the tick's."""
        size = max(9, round(room * 0.4))
        face = self._unseen_font(size)
        while size > 7 and face.size(text)[0] > room:
            size -= 1
            face = self._unseen_font(size)
        body, edge = face.render(text, True, ink), face.render(text, True, rim)
        place = body.get_rect(center=(round(x), round(y)))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            self.canvas.blit(edge, place.move(dx, dy))
        self.canvas.blit(body, place)

    def _unseen_font(self, size):
        fonts = self.__dict__.setdefault('_unseen_fonts', {})
        if size not in fonts:
            # (the system's bold Arial where there is one, as the HD menus' own text; else pygame's font)
            fonts[size] = pygame.font.Font(pygame.font.match_font('arial', bold=True) or None, size)
        return fonts[size]

    def _update_unseen(self, session):
        """Show Unseen Counts (ROADMAP 3.65 (2)): the picked answers' counts for the page on show (unread.unseen_past),
        worked out on the hints' worker after the choice's first frame (none drawn until they're ready), else now."""
        marks = (self.cached_details or {}).get('marks') or {}
        if self.unseen_key == self.cached_key or not any(mark == 'picked' for mark in marks.values()):
            return
        from .unread import unseen_past

        def job():
            from copy import deepcopy
            real = getattr(session, 'real_session', session)     # (Disable Choice Timer's stand-in)
            known = frozenset(real.read_lines or ())
            copy = deepcopy(real, {id(real.resources): real.resources, id(real.vm.program): real.vm.program,
                                   id(real.read_lines): None})
            copy.ephemeral, copy.read_lines = True, None
            return copy, sorted(index for index, mark in marks.items() if mark == 'picked'), known
        if BACKGROUND_HINTS:
            if self.__dict__.get('unseen_held') != self.cached_key:
                self.unseen_held = self.cached_key           # (not against the choice's own first frame)
                return
            if self.unseen_job is None or self.unseen_job[0] != self.cached_key:
                self.unseen_job = (self.cached_key, submit_hint(unseen_past, *job()))
            elif self.unseen_job[1].done():
                try:
                    self.unseen = self.unseen_job[1].result()
                except Exception:       # noqa: BLE001 -- a count that fails draws the tick alone
                    self.unseen = {}
                self.unseen_key, self.unseen_job = self.cached_key, None
        else:
            self.unseen, self.unseen_key = unseen_past(*job()), self.cached_key

    def draw_picked_tick(self, x, y, size, ink=None, rim=None):
        """Show Picked Choices: a tick of `size` pixels centred on (x, y), where a chapter's trophy would sit."""
        points = [(x - .5 * size, y), (x - .15 * size, y + .35 * size), (x + .5 * size, y - .4 * size)]
        width = max(2, round(size * .2))
        for colour, extra in ((rim or (255, 255, 255), max(2, round(size * .12))), (ink or self.PICKED_TICK, 0)):
            pygame.draw.lines(self.canvas, colour, False, points, width + extra)
            for point in points:
                pygame.draw.circle(self.canvas, colour, point, (width + extra) / 2)

    def _finish_hd(self, target, session, page, scroll, game, buttons, rest, ui):
        """The menu's portrait, timer, quiz score, footer hint and scroll bar (CoD's, or the Claire Hart skin's), then
        the frame handed over."""
        k = self.scale

        def px(rect):
            return pygame.Rect(round(rect.x * k), round(rect.y * k), round(rect.width * k), round(rect.height * k))

        if page.portrait is not None:
            self.draw_hd_portrait(session, page, ui)
        self._draw_hd_clock(page, session, game, ui)
        if game is not None:
            if ui is not None:
                self.draw_skin_score(ui, page, game)
            else:
                self.draw_hd_quiz(page, game)
        # initActionMenu calls setTimed: the quiz shows the timed hint (CoD IMG_0516-0521).
        timed = session.remaining_ms is not None or page.scored
        hint = 'Touch choice before time runs out' if timed else 'Touch the best choice'
        if hasattr(self.art, 'footer_hint'):
            hint = self.art.footer_hint(40 if timed else 38, hint)
        self.footer_text = hint
        if page.max_scroll:
            # A desktop affordance: the table view scrolls, as native, but has no visible indicator here otherwise.
            track = Rect(page.table.x + page.table.width - 4, page.table.y + 2, 3, page.table.height - 4)
            pygame.draw.rect(self.canvas, (100, 100, 100) if ui is None else (8, 30, 27), px(track))
            thumb = max(20, track.height * page.table.height / (page.table.height + page.max_scroll))
            y = track.y + (track.height - thumb) * scroll / page.max_scroll
            pygame.draw.rect(self.canvas, (225, 225, 225) if ui is None else ui.GOLD, px(Rect(track.x, y, track.width, thumb)))
        buttons.append((pygame.Rect(-32, 422, 92, 58), ('menu',)))
        if target is not None:
            target.blit(pygame.transform.smoothscale(self.canvas, target.get_size()), (0, 0))
            target.blit(pygame.transform.smoothscale(self.overlay, target.get_size()), (0, 0))
        if rest is not None:
            self._rest_key, self._rest_buttons = rest, list(buttons)
        return page, buttons

    # -- the Claire Hart skin (desktop_ch_ui.ChUi; CLAIRE_HART_SKIN_PLAN.md, owner 2026-11-21) ------------------------------
    # CoD's places stay (the panel's, the rows', the table's scrolling and taps, the timer's footer); its art and text
    # become Classic's: the panel with its title on the tab, dark rows with the gold-edged highlight on the picked one,
    # Romic Bold, the combo bar running down for a timer, the quiz's score on the teal capsule. In CoD points (one a
    # column unit): the pieces' art scale, the title / description / option sizes, the bar's height and side margin,
    # the capsule, and the gap round a row.
    SKIN_ART, SKIN_TITLE, SKIN_TEXT, SKIN_OPTION = .3, 17, 14, 14
    SKIN_BAR, SKIN_BAR_MARGIN, SKIN_CAPSULE, SKIN_ROW_GAP = 12, 30, (58, 20), 2
    SKIN_TEAL = (14, 56, 50)                        # the panel's middle (the "more" fade)
    SKIN_CLOCK = 64                                 # a skin's stopwatch timer's height (High School Story's), units

    def ch_ui(self, page):
        """The Story UI skin's pieces for this choice (CoD's panel, or SHS HD's: an SHS add-on's skin, High School
        Story's), or None: the game's own look."""
        from .desktop_ch_ui import ChUi
        return ChUi.of(self.resources)

    def skin_y(self, page, y):
        """A height in the panel's own points (`page.top`, `footer_top`...) as units: CoD's are units, SHS HD's twice."""
        return page.geometry.units(0, y)[1]

    def skin_rect(self, ui, page):
        """The panel in canvas pixels: CoD's, but its top Classic's header above the description (CoD's header is sized
        for its large title face, up to two lines: on the tab the title is one line of Romic), and grown at the bottom
        where Classic's footer band is taller than CoD's footer."""
        k, g = self.scale, page.geometry
        s = self.SKIN_ART * k
        top = self.skin_y(page, page.top + page.header_height) * k - ui.header_height(s)
        footer = self.skin_y(page, page.footer_top) * k
        bottom = max(self.skin_y(page, page.footer_top + page.footer_height) * k, footer + ui.footer_height(s))
        x, _ = g.units(g.panel_x, 0)
        return pygame.Rect(round(x * k), round(top), round(g.panel_width / g.density * k), round(bottom - top))

    def skin_footer(self, ui, page, quiz):
        """(bar, capsule) in canvas pixels: the combo bar across the footer (above Classic's footer band where CoD's
        timed footer leaves it room, else in the band), the quiz's score capsule at its right."""
        k = self.scale
        rect = self.skin_rect(ui, page)
        band = rect.bottom - ui.footer_height(self.SKIN_ART * k)
        height = self.SKIN_BAR * k
        footer = self.skin_y(page, page.footer_top) * k
        room = band - footer
        centre = (footer + band) / 2 if room >= height + 4 * k else (band + rect.bottom) / 2
        margin = self.SKIN_BAR_MARGIN * k
        cw, ch = (v * k for v in self.SKIN_CAPSULE)
        width = rect.width - 2 * margin - (cw + 8 * k if quiz else 0)
        bar = pygame.Rect(round(rect.x + margin), round(centre - height / 2), round(width), round(height))
        capsule = pygame.Rect(round(rect.right - margin - cw), round(centre - ch / 2), round(cw), round(ch))
        return bar, capsule

    def draw_skinned(self, ui, session, page, scroll, pointer, pressed, choice_hints, focus, game):
        """The panel, its title, description and rows in the skin; the taps CoD's."""
        k, g = self.scale, page.geometry
        s = self.SKIN_ART * k
        details = getattr(self, 'cached_details', None) or session.pending.details
        rect = self.skin_rect(ui, page)
        title = details.get('title') or ''
        text = details.get('text') or ''
        if not title and text and ui.ui.get('panel', {}).get('text_as_title'):
            # (a skin whose menus ask in their title, High School Story's "What do you say?" in Freshman: the question,
            # SHS's text, goes up there when the choice has no title of its own)
            title, text = text, ''
        title_px = self.SKIN_TITLE * k
        # The description (and, beside a portrait, the tab): CoD's region below the header, clear of the housing.
        left, right = rect.x + 14 * k, rect.right - 14 * k
        tab_centre = None
        if page.portrait is not None:
            housing = page.portrait
            if housing.center[0] < g.units(g.panel_x + g.panel_width / 2, 0)[0]:
                left = max(left, (housing.x + housing.width) * k - 8 * k)
                tab_centre = (left + rect.right) / 2 - rect.x
            else:
                right = min(right, housing.x * k + 8 * k)
                tab_centre = (rect.x + right) / 2 - rect.x
        room = rect.width - 40 * k if tab_centre is None else min(tab_centre, rect.width - tab_centre) * 2 - 40 * k
        while title_px > 10 * k and ui.font(title_px, 'title').size(title)[0] > room:
            title_px -= k / 2
        ui.draw_panel(self.canvas, rect, s, title, title_px, tab_centre=tab_centre)
        top = self.skin_y(page, page.top + page.header_height) * k
        height = page.description_height / g.density * k
        if text:
            px, lines = ui.fit(text, self.SKIN_TEXT * self.text_scale * k, right - left, height - 6 * k)
            pitch = ui.pitch(px)
            y = top + height / 2 - pitch * (len(lines) - 1) / 2
            for line in lines:
                if line:
                    ui.text(self.canvas, line, px, ui.TEXT, (round((left + right) / 2), round(y)))
                y += pitch
        # The rows: CoD's cells, scrolled and clipped to its table.
        buttons = []
        table = pygame.Rect(round(page.table.x * k), round(page.table.y * k), round(page.table.width * k),
                            round(page.table.height * k))
        self.canvas.set_clip(table)
        options = details.get('options') or ()
        extra = details.get('details') or ()          # an option's detail line (engine.OPTION_DETAIL), under its label
        gap = max(1, round(self.SKIN_ROW_GAP * k))
        for row in page.rows:
            cell = Rect(row.rect.x, row.rect.y - scroll, row.rect.width, row.rect.height)
            area = pygame.Rect(round(cell.x * k), round(cell.y * k), round(cell.width * k), round(cell.height * k))
            hit = pygame.Rect(cell.x, cell.y, cell.width, cell.height).clip(
                pygame.Rect(page.table.x, page.table.y, page.table.width, page.table.height))
            hint = (self.hints[row.index].kind if choice_hints and self.hint_key == self.cached_key
                    and row.index < len(self.hints) else 'unknown')
            hint_color = HINT_COLORS.get(hint)
            if game is not None:
                down = game.selected == row.index or game.selected < 0 and focus == row.index
            else:
                down = (pressed == ('choose', row.index) or focus == row.index
                        or pointer is not None and hit.collidepoint(pointer))
            band = area.inflate(-2 * gap, -2 * gap)
            if band.width > 0 and band.height > 0:
                self.canvas.blit(ui.row(band.size, s, lit=down), band.topleft)
                skin_hint = SKIN_HINT_COLORS.get(hint) if hint_color else None
                if skin_hint:
                    # Choice Hints on the skin's dark rows: CoD's pastels washed out to one grey-green there, so the
                    # row takes a stronger tint of its own colour and a tab of it down its left edge.
                    tint = pygame.Surface(band.size, pygame.SRCALPHA)
                    tint.fill(skin_hint + (self.SKIN_HINT_ALPHA_LIT if down else self.SKIN_HINT_ALPHA,))
                    self.canvas.blit(tint, band.topleft)
                    draw_hint_tab(self.canvas, band, hint, k)
                words = options[row.index] if row.index < len(options) else ''
                detail = extra[row.index] if row.index < len(extra) and extra[row.index] else None
                room = self.chapter_mark_room(page, row)
                label_band = pygame.Rect(band.x, band.y, band.width - round(room * k), band.height) if room else band
                self.draw_skin_label(ui, words, label_band, self.label_home(row, game), g, down, detail)
                self.draw_chapter_mark(page, row, cell)
            if hit.height > 0:
                buttons.append((hit, ('choose', row.index)))
        if page.max_scroll:
            if scroll > .5:
                self.draw_hd_more(table, up=True, colour=ui.panel_colour(self.SKIN_TEAL), chevron=ui.GOLD)
            if scroll < page.max_scroll - .5:
                self.draw_hd_more(table, up=False, colour=ui.panel_colour(self.SKIN_TEAL), chevron=ui.GOLD)
        self.canvas.set_clip(None)
        return buttons

    SKIN_DETAIL, SKIN_DETAIL_ALPHA = .75, 170       # a detail line's size against its option's, and its alpha
    # A hinted row's tint (lighter on the lit row, whose gold label and tab stay the cue).
    SKIN_HINT_ALPHA, SKIN_HINT_ALPHA_LIT = 96, 56

    def draw_skin_label(self, ui, words, band, home, geometry, lit, detail=None):
        """An option in Romic Bold, centred on its row (gold on the lit one), with its detail line smaller and fainter
        under it, flying on as CoD's two labels do."""
        from .hd_choice import label_offsets
        k = self.scale
        key = ('ch', words, band.size, lit, detail, self.text_scale)
        cache = self.__dict__.setdefault('_labels', {})
        if key not in cache:
            if len(cache) > 32:
                cache.clear()
            label = pygame.Surface(band.size, pygame.SRCALPHA).convert_alpha()
            label.fill((0, 0, 0, 0))
            size = self.SKIN_OPTION * self.text_scale * k
            small = size * self.SKIN_DETAIL
            above, below = ui.row_edges(band.height, self.SKIN_ART * k)
            room = band.height - 4 * k - (ui.pitch(small) if detail else 0)
            if above or below:                    # (its lines' ink on the row's face: a line's pitch is 1.3 of its size)
                room = min(room, room - above - below + 2 * k + .3 * size)
            px, lines = ui.fit(words, size, band.width - 16 * k, room)
            pitch = ui.pitch(px)
            block = pitch * len(lines) + (ui.pitch(small) if detail else 0)
            y = (band.height + above - below) / 2 - block / 2 + pitch / 2
            colour = ui.ROW_LIT_TEXT if lit else ui.ROW_TEXT
            for line in lines:
                if line:
                    ui.text(label, line, px, colour, (band.width // 2, round(y)))
                y += pitch
            if detail:
                y += (ui.pitch(small) - pitch) / 2
                ui.text(label, detail, small, colour, (band.width // 2, round(y)), alpha=self.SKIN_DETAIL_ALPHA)
            cache[key] = label, faded(label, 128)
        whole, half = cache[key]
        offsets = label_offsets(home, geometry)
        if home >= 1:
            self.canvas.blit(whole, band.topleft)
            return
        for offset in offsets:                    # (two half-alpha labels in flight, as CoD's)
            self.canvas.blit(half, (round(band.x + offset / geometry.density * k), band.y))

    def draw_skin_score(self, ui, page, game):
        """The quiz's score on the teal capsule, at the combo bar's right."""
        _, capsule = self.skin_footer(ui, page, True)
        self.canvas.blit(ui.capsule(capsule.size, capsule.height / ui.picture(ui.ui['capsule']['picture']).get_height()),
                         capsule.topleft)
        ui.text(self.canvas, str(game.score), capsule.height * .72, ui.TEXT, capsule.center)

    def _draw_skin_effect(self, ui, page, game):
        """The score's "+n" (teal) or "-n" (red) rising from the capsule, timed as CoD's doScoreEffectAnimation."""
        if not game.effect_ms:
            return
        k = self.scale
        _, capsule = self.skin_footer(ui, page, True)
        t = .5 if ui_motion.reduced() else 1 - game.effect_ms / game.HD_EFFECT_MS   # (Limited Animations: held still)
        alpha = t / .1 if t < .1 else 1 if t < .9 else (1 - t) / .1
        delta = game.last_delta
        y = capsule.y - 8 * k - page.geometry.effect_rise * t * k
        self.overlay_area = None            # (drawn by the skin's text: where, unknown, so the whole layer)
        ui.text(self.overlay, f'+{delta}' if delta >= 0 else str(delta), 14 * k, ui.TEAL if delta >= 0 else ui.WRONG,
                (capsule.centerx, round(y)), alpha=round(255 * max(0., min(1., alpha))))

    def label_home(self, row, game):
        """How far `row`'s labels have flown home (hd_choice.fly_on / fly_off)."""
        from .hd_choice import QUIZ_FLY_ON_SECONDS, fly_off, fly_on
        if game is None:
            return fly_on(row.position, self.age_ms / 1000)
        if game.fly_off_ms:
            return 1 - fly_off(row.position, game.fly_off_row, (game.HD_FLY_OFF_MS - game.fly_off_ms) / 1000,
                               count=len(game.options))
        if game.fly_off_row >= 0:
            return 0.
        return fly_on(row.position, game.shown_ms / 1000, QUIZ_FLY_ON_SECONDS)

    def hd_notes(self, theme):
        """The inline images for '{' in the HD menu's text: the theme's song note, or the gray one in the gold text
        color for the narrator's menu (as dialogue.py gives the gold fonts)."""
        from .dialogue import NOTE_CODE, NOTE_FRAMES
        if self.cod():
            return None
        if theme in NOTE_FRAMES:
            return {NOTE_CODE: self.art.note_image(NOTE_FRAMES[theme])}
        gold = (223, 163, 52)
        return {NOTE_CODE: self.art.note_image(NOTE_FRAMES[3], dark_mode.ink(gold) if dark_mode.dark() else gold)}

    def page_piece(self, slot, frame, theme, cod=False):
        """hd_piece for the panel itself (its paper, borders and bars), on Dark Mode's face while it is on."""
        image = self.hd_piece(slot, frame, theme, cod)
        return dark_mode.night(image) if dark_mode.dark() else image

    def draw_hd_label(self, row, rect, scroll, home, geometry=None, theme=1):
        """The cell's two SHSLabels (alpha 0.5 each) at their flight offsets (points)."""
        from .hd_choice import label_offsets
        k = self.scale
        width, height = round(rect.width * k), round(rect.height * k)
        key = (row.text, row.detail, width, height, theme, dark_mode.dark(), self.text_scale)
        cache = self.__dict__.setdefault('_labels', {})
        if key not in cache:
            if len(cache) > 32:
                cache.clear()
            label = pygame.Surface((width, height), pygame.SRCALPHA).convert_alpha()
            x, y = row.origin
            self.text.draw_layout(label, self.option_font(), row.text, (x - rect.x) * k, (y - row.rect.y) * k, scale=k,
                                  inline=self.hd_notes(theme), inline_density=2 / self.text_scale)
            if row.detail is not None:
                dx, dy = row.detail_origin
                self.text.draw_layout(label, self.detail_font(), row.detail, (dx - rect.x) * k, (dy - row.rect.y) * k, scale=k)
            label = faded(label, 200 if dark_mode.dark() else 128)     # (light on dark reads fainter)
            cache[key] = label
        density = geometry.density if geometry is not None else 2
        for offset in label_offsets(home, geometry):
            self.canvas.blit(cache[key], (round((rect.x + offset / density) * k), round(rect.y * k)))

    MORE_FADE, MORE_CHEVRON = 22, (84, 92, 112)     # the fade's height (units) and the chevron's colour

    def draw_hd_more(self, table, *, up, colour=(255, 255, 255), chevron=None):
        """shshd-runtime: a choice's rows go on past the table's top (`up`) or bottom: the edge fades to white (the Claire
        Hart skin: its panel's teal) and a chevron points the way the hidden rows are (owner, 2026-11-09: on a phone the
        scroll bar alone didn't say so)."""
        k = self.scale
        height = max(1, round(self.MORE_FADE * k))
        if chevron is None and dark_mode.dark():
            colour, chevron = dark_mode.FACE, dark_mode.SOFT
        chevron = chevron or self.MORE_CHEVRON
        key = (table.width, height, up, tuple(colour), tuple(chevron))
        cache = self.__dict__.setdefault('_more', {})
        if key not in cache:
            band = pygame.Surface((table.width, height), pygame.SRCALPHA).convert_alpha()
            for y in range(height):
                t = (height - y) / height if up else (y + 1) / height
                band.fill((*colour[:3], round(230 * t ** 1.5)), (0, y, table.width, 1))
            cx, cy, w, h, t = table.width / 2, height * (.38 if up else .62), 9 * k, 4.5 * k, max(2, round(1.6 * k))
            d = -1 if up else 1                     # the chevron's point: up, or down
            points = [(cx - w, cy - d * h / 2), (cx, cy + d * h / 2), (cx + w, cy - d * h / 2),
                      (cx + w, cy - d * h / 2 - d * t), (cx, cy + d * h / 2 - d * t), (cx - w, cy - d * h / 2 - d * t)]
            pygame.draw.polygon(band, tuple(chevron[:3]) + (255,), points)
            cache[key] = band
        self.canvas.blit(cache[key], (table.x, table.y if up else table.bottom - height))

    def draw_hd_portrait(self, session, page, ui=None):
        """The menu's SHSPortraitLayer: ring clipped by clipPortraitHousing, disc, then the expression-zero art. Under the
        Claire Hart skin (`ui`) the ring and disc are the dialogue skin's, at CoD's sizes."""
        k, m = self.scale, self.margin
        cx, cy = page.portrait.center
        skin = ui is not None and 'ring' in ui.spec and 'disc' in ui.spec
        ring = (ui.sized(ui.spec['ring'], (round(128 * k),) * 2) if skin else self.art.ring_frame(k)).copy()
        left, top = round(cx * k) - ring.get_width() // 2, round(cy * k) - ring.get_height() // 2
        if not skin:            # (the skin's ring stays whole, as the dialogue skin draws it: owner, 2026-11-21)
            pygame.draw.polygon(ring, (0, 0, 0, 0), [(x * k - left, y * k - top) for x, y in page.portrait_clip])
        center = (round(cx * k) + m, round(cy * k))
        self.wide.blit(ring, ring.get_rect(center=center))
        disc = self.art.disc_frame(page.theme, k)
        if skin:
            disc = ui.sized(ui.spec['disc'], disc.get_size())
        self.wide.blit(disc, disc.get_rect(center=center))
        details = session.pending.details
        asset = session.engine.character_art_variants[details['character_id']][0]
        # FUN_000ae5d4 requests expression zero, independently of dialogue.
        flipped = details['portrait_mode'] == 2 and page.theme != 3
        window = (self.art.window_portrait(asset, flipped, ring.get_width(), ui.spec)
                  if skin and ui.spec.get('portrait_window') else None)
        if window is not None:                  # (a skin's square frame: dialogue's window_portrait)
            self.wide.blit(window, window.get_rect(center=center))
            return
        composed = self.art.hd_portrait(asset, flipped, k)
        if composed is not None:
            art, lift = composed
            housing = ring.get_rect(center=center)
            self.wide.blit(art, (housing.x, housing.y - lift))

    def quiz_fonts(self):
        """drawScore's TrebuchetMS-Bold 50 (white, with a 0.6-point 0xffb4b4b4 stroke over it: initFonts 0002bab0) and
        drawScoreEffect's 32 (0xff08851f / 0xfff41111)."""
        if getattr(self, '_quiz_fonts', None) is None:
            from .fonts import BitmapFont
            from .vector_text import FaceSource, system_font_path, vector_font
            library = self.resources.library
            try:
                base = BitmapFont.parse(library.read_ui_asset('fonts/TrebuchetMS_Bold14.fnt'))
            except ContentError:
                # An IPA (Cause of Death: initFonts +0x3e668 TrebuchetMS-Bold 25, stroke 0.3, the same ratio; the
                # effects +0x3fe88 / +0x416a8 at 16) has no Android descriptor: its own Trebuchet atlas sets the
                # glyph set.
                base = self.text.font('TrebuchetMS_Bold16')
            path = system_font_path('trebuchet-bold', library)
            self._quiz_fonts = (
                self.text.register('HD_QUIZ_SCORE', vector_font(base, FaceSource(path=path, label='trebuchet-bold'),
                                                                25, fill=(255, 255, 255), embolden=.6 / 50,
                                                                embolden_color=(180, 180, 180))),
                self.text.register('HD_QUIZ_EFFECT', vector_font(base, FaceSource(path=path, label='trebuchet-bold'),
                                                                 16)))
        return self._quiz_fonts

    def _draw_hd_clock(self, page, session, game, ui=None):
        """What moves on the overlay (outside the menu's fades): the circle timer and, in the quiz, the running man (the
        Claire Hart skin: Classic's combo bar running down, and the score's effect)."""
        g = page.geometry
        if ui is not None:
            if game is not None:
                fraction = max(0, game.remaining_ms) / game.duration_ms if game.duration_ms else 0
            elif page.timer_center is not None and session.remaining_ms is not None:
                total = session.pending.details.get('timeout_ms') or 0
                fraction = max(0, session.remaining_ms) / total if total else 0
            else:
                return
            clock = ui.clock(round(self.SKIN_CLOCK * self.scale), fraction)
            if clock is not None:
                # (High School Story's stopwatch at the panel's left, over its lower corner, as its menu has it)
                rect = self.skin_rect(ui, page)
                k = self.scale
                self._overlay_blit(clock, clock.get_rect(midbottom=(round(rect.x + 6 * k), round(rect.bottom + 14 * k))))
            else:
                bar, _ = self.skin_footer(ui, page, game is not None)
                back = ui.picture(ui.ui['timer']['back']).get_height()
                self._overlay_blit(ui.timer(bar.size, bar.height / back, fraction), bar.topleft)
            if game is not None:
                self._draw_skin_effect(ui, page, game)
            return
        if game is not None:
            self.draw_hd_timer(page.timer_center, max(0, game.remaining_ms), game.duration_ms, g)
            k, d, cod = self.scale, g.density, g.density == 1
            cx, cy = page.timer_center
            first, count, seconds = g.running_man
            frame = int((game.duration_ms - max(0, game.remaining_ms)) / 1000 / seconds) % count
            image = self.hd_piece(0, first + frame, 0, cod)
            if image is not None:
                # g_layerRunningMan's frames are centred on the layer, a point below the wheel's centre.
                self._overlay_blit(image, image.get_rect(center=(round(cx * k), round((cy + g.running_drop / d) * k))))
            self._draw_hd_effect(page, game)
        elif page.timer_center is not None and session.remaining_ms is not None:
            self.draw_hd_timer(page.timer_center, session.remaining_ms, session.pending.details['timeout_ms'], g)

    def draw_hd_quiz(self, page, game):
        """The quiz's score and its rising effect, on the panel (the running man is the overlay's: _draw_hd_clock)."""
        from .hd_choice import FontMetrics, text_in_region
        from .vector_text import cap_height
        k, g = self.scale, page.geometry
        d = g.density
        score_font, effect_font = self.quiz_fonts()
        x, y, w, h = g.score_box
        ux, uy = g.units(g.panel_x + x, page.footer_top + y)
        layout, origin = text_in_region(FontMetrics(score_font, cap_height(score_font), 0), str(game.score),
                                        Rect(ux, uy, w / d, h / d), 10, (255, 255, 255), density=d)
        self.text.draw_layout(self.canvas, 'HD_QUIZ_SCORE', layout, origin[0] * k, origin[1] * k, scale=k)

    def _draw_hd_effect(self, page, game):
        """The score's rising effect ("+2"), on the overlay with the timer (_draw_hd_clock): so a frame of it leaves the
        still panel as it was (owner, 2026-11-17; it redrew the whole quiz for its second after each answer). Drawn on
        a surface the size of its text, at a whole-pixel offset, so its glyphs fall on the same pixels."""
        from .hd_choice import FontMetrics, text_in_region
        from .vector_text import cap_height
        if not game.effect_ms:
            return
        k, g = self.scale, page.geometry
        d = g.density
        _, effect_font = self.quiz_fonts()
        # doScoreEffectAnimation: opacity 0, 1, 1, 0 at 0, 0.1, 0.9, 1 of 1 s while rising 30 points.
        t = .5 if ui_motion.reduced() else 1 - game.effect_ms / game.HD_EFFECT_MS   # (Limited Animations: held still)
        alpha = t / .1 if t < .1 else 1 if t < .9 else (1 - t) / .1
        x, y, w, h = g.effect_box
        ux, uy = g.units(g.panel_x + x, page.footer_top + y - g.effect_rise * t)
        delta = game.last_delta
        color = (8, 133, 31) if delta >= 0 else (244, 17, 17)
        layout, origin = text_in_region(FontMetrics(effect_font, cap_height(effect_font), 0),
                                        f'+{delta}' if delta >= 0 else str(delta),
                                        Rect(ux, uy, w / d, h / d), 10, color, density=d)
        margin = round(40 * k)
        left, top = int(ux * k) - margin, int(uy * k) - margin
        layer = pygame.Surface((round(w / d * k) + 2 * margin, round(h / d * k) + 2 * margin), pygame.SRCALPHA)
        self.text.draw_layout(layer, 'HD_QUIZ_EFFECT', layout, origin[0] * k - left, origin[1] * k - top, scale=k)
        self._overlay_blit(faded(layer, round(255 * max(0., min(1., alpha)))), (left, top))

    # The overlay holds only the timer, the running man and the score's rise: clearing and compositing the whole
    # screen-sized layer was about 3 ms of a g54 quiz frame (2026-12-10), so what is drawn on it is kept as one area.
    overlay_area = None         # the part of the overlay drawn this frame (empty: nothing), or None: unknown, the whole

    def _overlay_clear(self):
        area = self.overlay_area
        if area is None:
            self.overlay.fill((0, 0, 0, 0))
        elif area.width and area.height:
            self.overlay.fill((0, 0, 0, 0), area)
        self.overlay_area = pygame.Rect(0, 0, 0, 0)

    def _overlay_blit(self, image, dest, *args, **kwargs):
        drawn = self.overlay.blit(image, dest, *args, **kwargs)
        if self.overlay_area is not None:
            self.overlay_area = drawn if not (self.overlay_area.width and self.overlay_area.height) else \
                self.overlay_area.union(drawn)
        return drawn

    def draw_hd_timer(self, center, remaining_ms, timeout_ms, geometry=None):
        """SHSCircleTimerLayer over the timed footer's notch: resource 155's frames 12-27 (CoD: its common pack 126's
        7-22), each fading in its own sixteenth of the timeout (hd_choice.wedge_opacity / wedge_position)."""
        from .hd_choice import HD_GEOMETRY, wedge_opacity, wedge_position
        g = geometry or HD_GEOMETRY
        k, d, size = self.scale, g.density, g.timer_size
        cod = g is not HD_GEOMETRY
        elapsed = max(0, timeout_ms - remaining_ms)
        left, top = center[0] - size / 2 / d, center[1] - size / 2 / d
        for index in range(16):
            opacity = wedge_opacity(index, elapsed, timeout_ms)
            if opacity <= 0:
                continue
            image = self.hd_piece(0, (7 if cod else 12) + index, 0, cod)
            if image is None:
                continue
            points = (self.art.logical_size(126, 7 + index) if cod
                      else self.hd_layouts().frame(155, 12 + index).get_size())
            x, y = wedge_position(index, *points, centre=size / 2)
            image = image.copy()
            image = faded(image, round(255 * opacity))
            self._overlay_blit(image, (round((left + x / d) * k), round((top + y / d) * k)))

    def _update_hints(self, session):
        """The pending choice's hints (choice_hints.preview_choices) for the page on show: worked out now, or on the
        worker under BACKGROUND_HINTS (unknown until they are ready)."""
        if self.hint_key == self.cached_key:
            return
        if BACKGROUND_HINTS:
            if self.__dict__.get('hint_held') != self.cached_key:
                # The choice's own first frame is its heaviest: the worker starts on the next one, not against it.
                self.hint_held = self.cached_key
                self.hint_since = pygame.time.get_ticks()
                return
            if self.hint_job is None or self.hint_job[0] != self.cached_key:
                from copy import deepcopy
                real = getattr(session, 'real_session', session)     # (Disable Choice Timer's stand-in)
                try:
                    copy = deepcopy(real, {id(real.resources): real.resources, id(real.vm.program): real.vm.program})
                except Exception:       # noqa: BLE001 -- as a preview that fails: the choice goes on without hints
                    self.hints, self.hint_key = (), self.cached_key
                    return
                copy.ephemeral = True
                self.hint_job = (self.cached_key, submit_hint(preview_choices, copy))
            elif self.hint_job[1].done():
                try:
                    self.hints = self.hint_job[1].result()
                except Exception:       # noqa: BLE001 -- a preview that fails leaves every hint unknown
                    self.hints = ()
                self.hint_key, self.hint_job = self.cached_key, None
                self.hint_took_ms = (pygame.time.get_ticks() - self.hint_since if self.hint_since is not None
                                     else None)
        else:
            started = self.hint_since = pygame.time.get_ticks()
            self.hints = preview_choices(getattr(session, 'real_session', session))     # (Disable Choice Timer's stand-in)
            self.hint_key = self.cached_key
            self.hint_took_ms = pygame.time.get_ticks() - started
            self.hint_ms += self.hint_took_ms

    def draw(self, target, session, *, scroll=0, pointer=None, pressed=None, focus=None, choice_hints=False):
        """_draw, on Dark Mode's face and text unless the panel wears a skin."""
        page = self.page(session)
        with dark_mode.darkened(self.ch_ui(page) is None):
            return self._draw(target, session, page, scroll, pointer, pressed, focus, choice_hints)

    def _draw(self, target, session, page, scroll, pointer, pressed, focus, choice_hints):
        if choice_hints:
            self._update_hints(session)
        if self.show_unseen:
            self._update_unseen(session)
        scroll = min(page.max_scroll, max(0, scroll))
        if scroll != self.__dict__.get('_hint_scroll', scroll):
            note_scroll()               # (Choice Hints' worker gives way while the list moves)
        self._hint_scroll = scroll
        from .hd_choice import HdChoicePage
        if isinstance(page, HdChoicePage):
            return self.draw_hd(target, session, page, scroll, pointer, pressed, choice_hints, focus)
        k = self.scale

        def px(rect):
            """A logical rect in canvas pixels."""
            return pygame.Rect(round(rect.x * k), round(rect.y * k),
                               round(rect.width * k), round(rect.height * k))

        self.viewport.height = page.timer_panel.y if page.timer_panel else 421
        self.canvas.set_clip(None)
        self.wide.fill((0, 0, 0, 0))
        self.pending_background = self.art.image(session.engine.panel.background_id)
        # The word game's separate background is centered at GL (160,240); the story's own pans with the speaker.
        self.pending_background_origin = ((160, 240) if session.engine.word_game else
                                          self.art.background_origin(self.pending_background, session.engine))
        self.canvas.set_clip(px(self.viewport))
        box = page.box
        body_height = box.height - page.timer_panel.height + 10 if page.timer_panel else box.height
        self.art.box(self.canvas, Rect(box.x + 10, box.y + 10 - scroll,
                                       box.width - 20, body_height - 20), page.theme, alpha=243, scale=k)
        buttons = []
        rows = dark_mode.choice_rows(page.theme) if dark_mode.dark() else ROW_COLORS.get(page.theme, ROW_COLORS[0])
        rule, end_rule = (((dark_mode.CHOICE_RULE,) * 2) if dark_mode.dark() else (RULE, END_RULE) if self.hd()
                          else ((178, 179, 179),) * 2)
        for row in page.rows:
            rect = pygame.Rect(row.rect.x, row.rect.y - scroll, row.rect.width, row.rect.height)
            hit = rect.clip(self.viewport)
            hint = (self.hints[row.index].kind if choice_hints and row.enabled
                    and self.hint_key == self.cached_key and row.index < len(self.hints) else 'unknown')
            hint_color = HINT_COLORS.get(hint)
            lit = row.enabled and (pressed == ('choose', row.index) or focus == row.index
                                   or pointer is not None and hit.collidepoint(pointer))
            if lit:
                color = rows[2] if self.hd() or dark_mode.dark() else (
                    (250, 214, 211, 180) if page.theme == 2 else (170, 225, 249, 180))
                highlight = pygame.Surface(px(rect).size, pygame.SRCALPHA)
                highlight.fill(color)
                self.canvas.blit(highlight, px(rect).topleft)
            elif self.hd() or dark_mode.dark():
                # Every second row has its own tint; a pressed row shows the pressed color instead.
                even, odd, _ = rows
                tint = odd if row.index % 2 else even
                if tint[:3] != (255, 255, 255):
                    band = pygame.Surface(px(rect).size, pygame.SRCALPHA)
                    band.fill(tint)
                    self.canvas.blit(band, px(rect).topleft)
            if hint_color is not None:
                self.draw_hd_hint(px(rect), hint, lit, k)       # (as SHS HD's rows: ROADMAP 1.15)
            self.canvas.fill(rule,
                             (round(rect.x * k), round(rect.y * k), round(rect.width * k), k))
            game = session.engine.word_game
            offset = 0
            if game and game.animation_ms and not ui_motion.reduced():      # (Limited Animations: in place)
                offset = (game.animation_ms / 200) * (-210 if row.index % 2 == 0 else 410)
            self.canvas.set_clip(px(hit))
            self.text.draw_layout(self.canvas, BODY_FONT, row.text, (row.origin[0] + offset) * k,
                                  (row.origin[1] - scroll) * k, scale=k * page.text_scale)
            self.canvas.set_clip(px(self.viewport))
            self.draw_chapter_mark(page, row, rect)
            if row.enabled and hit.height:
                buttons.append((hit, ('choose', row.index)))
        if page.rows:
            rect = page.rows[-1].rect
            y = rect.y + rect.height - scroll
            self.canvas.fill(end_rule,
                             (round(rect.x * k), round(y * k), round(rect.width * k), k))

        if page.portrait is not None:
            cx, cy = page.portrait.center
            cy -= scroll
            cx, cy = cx * k, cy * k
            ring = self.art.ring_frame(k)
            disc_image = self.art.disc_frame(page.theme, k)
            if self.art.ios_housing():
                # HD's ring is not drawn inside the panel (clipped against the
                # bubble, see DialogueRenderer.ring_frame); the disc is.
                ring = ring.copy()
                left, top = round(cx) - ring.get_width() // 2, round(cy) - ring.get_height() // 2
                pygame.draw.polygon(ring, (0, 0, 0, 0), [
                    (px * k - left, (py - scroll) * k - top)
                    # The panel's art is drawn from the inner rect (10 in), so its
                    # outer edge is page.box itself.
                    for px, py in self.art.housing_polygon(
                        Rect(page.box.x + 10, page.box.y + 10, page.box.width - 20, page.box.height - 20))])
            m = self.margin
            self.wide.blit(ring, ring.get_rect(center=(round(cx) + m, round(cy))))
            self.wide.blit(disc_image, disc_image.get_rect(center=(round(cx) + m, round(cy))))
            details = session.pending.details
            asset = session.engine.character_art_variants[details['character_id']][0]
            # FUN_000ae5d4 requests expression zero, independently of dialogue.
            flipped = details['portrait_mode'] == 2 and page.theme != 3
            image = None
            if self.art.ios_housing():
                # HD's menu portrait is an SHSPortraitLayer too (SHSUIMenu::addPortraitToMenu), composed as the
                # dialogue's (DialogueRenderer.hd_portrait) in the ring's square.
                composed = self.art.hd_portrait(asset, flipped, k)
                if composed is not None:
                    art, lift = composed
                    housing = ring.get_rect(center=(round(cx) + m, round(cy)))
                    self.wide.blit(art, (housing.x, housing.y - lift))
            else:
                image = self.art.portrait(asset, flipped, k, crop=True)
            if image is not None:
                # portrait(crop=True) already removed FUN_0005afbc's final
                # 12 rows after masking.
                # Top-anchored to the fixed outer ring (37, 128px, shared by
                # every theme), not bottom-anchored like the dialogue
                # panel's own portrait. Measured directly against a real
                # device screenshot of this exact choice
                # (reference/IMG_0085.PNG, pixel-traced): the portrait
                # nearly fills the ring's own diameter top to bottom (hair
                # sits ~3% of the ring's diameter below the ring's own top,
                # chin/shoulders reach to ~97% of the way down) -- bottom-
                # anchoring it (this file's first pass, copying the
                # dialogue panel's own anchor without checking whether the
                # same model applied here) left a large empty gap of ring
                # backdrop showing above the hair instead.
                #
                # portrait()'s own HD-vs-Android scale (this session's
                # earlier fix, for the dialogue panel) fits the HD source
                # to *contain* within the Android original's own bounding
                # box (scaling by whichever axis needs it more, so neither
                # exceeds the Android size). That's the right call for
                # dialogue, where the portrait is meant to stay within a
                # fixed frame. It's the wrong one here: this asset's HD
                # source (226x256) and Android original (94x123) don't
                # share an aspect ratio, so containing by width leaves the
                # result short on height (94px trimmed, not the ~120px
                # needed) -- direct user feedback confirmed with a
                # zoomed-in comparison against the real device (the
                # portrait's own bottom curve should line up with the
                # ring's, not fall short of it). Re-scaled here,
                # specifically for this panel, to the real measured target
                # instead: real device confirmed
                # (reference/IMG_0085.PNG) the portrait fills ~94% of the
                # ring's own diameter.
                ring_radius = self.art.ring_frame(k).get_height() / 2
                target_height = ring_radius * 2 * 0.94
                if image.get_height() != target_height:
                    scale = target_height / image.get_height()
                    size = (max(1, round(image.get_width() * scale)), max(1, round(target_height)))
                    image = pygame.transform.smoothscale(image, size)
                # Direct user feedback against a live render: the bottom
                # (shoulders) escaped past the ring's own bottom edge,
                # unlike the real device where they stay inside it --
                # shifted up from the first pass's +3% offset.
                top = round(cy - ring_radius + ring_radius * 2 * -0.02)
                left = round(cx) - image.get_width() // 2
                # Real HD clips the portrait's lower half to the colored
                # inner disc's own curve (user's zoomed comparison: HD's
                # shirt follows the blue circle's edge, ours spilled past
                # it onto the white below). The disc frame's own alpha is
                # that curve; only rows below its center are clipped, so
                # the hair above is left alone.
                disc = self.art.disc_frame(page.theme, k)
                mask = pygame.Surface(image.get_size(), pygame.SRCALPHA)
                mask.fill((255, 255, 255, 255))
                dx, dy = round(cx - disc.get_width() / 2) - left, round(cy - disc.get_height() / 2) - top
                lower = max(0, round(cy) - top)
                if lower < image.get_height():
                    mask.fill((255, 255, 255, 0), (0, lower, image.get_width(), image.get_height() - lower))
                    below = disc.subsurface((0, disc.get_height() // 2, disc.get_width(), disc.get_height() - disc.get_height() // 2))
                    mask.blit(below, (dx, dy + disc.get_height() // 2), special_flags=pygame.BLEND_RGBA_MAX)
                image = image.copy()
                image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                self.wide.blit(image, (left + self.margin, top))
        # exp-runtime v0.6.0's overflow fit (choice.ChoiceLayout.page) shrinks the text instead of scrolling.
        self.text.draw_layout(self.canvas, page.title_font, page.title, page.title_origin[0] * k,
                              (page.title_origin[1] - scroll) * k, scale=k * page.text_scale)
        self.text.draw_layout(self.canvas, BODY_FONT, page.description, page.description_origin[0] * k,
                              (page.description_origin[1] - scroll) * k, scale=k * page.text_scale)
        self.canvas.set_clip(None)
        if page.timer_panel is not None:
            panel = page.timer_panel
            self.canvas.blit(self.timer_panel(page.theme, panel.width, panel.height, dark_mode.dark()),
                             (round(panel.x * k), round(panel.y * k)))
            clock = self.layout.bank.rectangle(22, 10, panel)
            self.draw_timer((clock.x, clock.y),
                            1 - session.remaining_ms / session.pending.details['timeout_ms'])
        game = session.engine.word_game
        if game:
            pack = {1: 204, 2: 220, 3: 252}.get(page.theme, 236)
            frame = lambda asset, index: self.art.frame_scaled(asset, index, k)
            self.canvas.blit(frame(pack, 9), (130 * k, 353 * k))
            self.canvas.blit(frame(pack, 10), (182 * k, 375 * k))
            self.canvas.blit(pygame.transform.scale(frame(pack, 11), (12 * k, 39 * k)), (221 * k, 375 * k))
            self.canvas.blit(frame(pack, 12), (233 * k, 375 * k))
            self.draw_timer((130, 353), 1 - game.remaining_ms / game.duration_ms)
            # Native score text is at (230,88) in GL coordinates (top y=392).
            score = self.text.layout(BODY_FONT, str(game.score), 60, TextStyle(14, 0, (255, 255, 255)))
            self.text.draw_layout(self.canvas, BODY_FONT, score, (230 - score.width / 2) * k, 392 * k, scale=k)
            if game.animation_ms and game.last_delta:
                color = (37, 147, 56) if game.last_delta > 0 else (255, 0, 0)
                delta = self.text.layout(BODY_FONT, f'{game.last_delta:+d}', 40, TextStyle(14, 0, color))
                self.text.draw_layout(self.canvas, BODY_FONT, delta, 275 * k,
                                      (365 + (0 if ui_motion.reduced() else game.animation_ms / 10)) * k, scale=k)
        # The bar's hint is bank-13 string 40 for a timed choice (HD shows it:
        # "Touch choice before time runs out", `IMG_0085`), otherwise 38.
        hint = 'Touch the best choice'
        if hasattr(self.art, 'footer_hint'):
            timed = session.remaining_ms is not None
            hint = self.art.footer_hint(40 if timed else 38,
                                        'Touch choice before time runs out' if timed else hint)
        if session.remaining_ms is not None and page.timer_panel is None:
            timeout_ms = session.pending.details['timeout_ms']
            self.draw_timer_wheel(page, session.remaining_ms, timeout_ms)
        # Desktop draws the bar, gear and this hint edge to edge (see
        # DialogueRenderer.bottom_bar_layer).
        self.footer_text = hint
        if page.max_scroll:
            # A desktop affordance for unusually long options; no choices are
            # discarded or mapped to a different script-visible index.
            track = pygame.Rect(310, 40, 3, self.viewport.height - 43)
            pygame.draw.rect(self.canvas, (100, 100, 100), px(track))
            visible_height = self.viewport.height - 31
            thumb = max(20, int(track.height * visible_height / (visible_height + page.max_scroll)))
            y = track.y + int((track.height - thumb) * scroll / page.max_scroll)
            pygame.draw.rect(self.canvas, (225, 225, 225), px(pygame.Rect(track.x, y, track.width, thumb)))
        # The gear is flush with the frame's left edge, 32 units outside this column.
        buttons.append((pygame.Rect(-32, 422, 92, 58), ('menu',)))
        if target is not None:
            target.blit(pygame.transform.smoothscale(self.canvas, target.get_size()), (0, 0))
        return page, buttons
