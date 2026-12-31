"""The iOS HD main menu (`SHSEngine::setAppMode(101)` and `animateMainMenuButtonsIn`), in HD's 768 x 1024 point frame.

Decompiled and fitted to `reference/screenshots/main menu/IMG_0124`:

* Four art layers over the frame: wood (resource 6, x1.25), the photo (9, x1, tilted in the art), the dark ribbon (8, x1.25,
  tilted 6 degrees at (384, 212)) and the title (7, x1.25 at (384, 218)); `HdUi.main_backdrop`.
* The first time in, the photo zooms in from 10x while turning up from -30 degrees, starting 0.4 s in over 1.9375 s (scale
  keyframes 10 -> 1 at 88.2%, 1.1 at 94.1%, 1 at 100% of 1.7 s); the ribbon grows from nothing (scale y over 0.6 s) and the
  title fades in over the same 0.6 s, both from 2.6 s. Coming back from another screen only the buttons slide in.
* The buttons (layout 74's nodes, pack 315) come and go with `animateMainMenuButtonsIn(p)` / `Out(p)` (SHS HD `000233ac` /
  `0002323c`, CoD 1.4.7 the same at iPhone scale). `p` is 1.5 the first time in (`setAppMode(101)`) and 0 otherwise.
  - Each layer gets `createMainMenuAnimation{In,Out}ForLayer(layer, base, d)` (`0001b9a8` / `0001bda0`), a keyframe
    animation that begins at base + d, lasts d + 0.35 s and holds its first value until key time d / (d + 0.35).
    Each layer therefore moves from 2d to 2d + 0.35 s (`layer_progress`).
  - In (base = now, d = p + 0.08 k): the wedge, then Play/Resume, Now Airing, Episodes On Demand and More EA Games
    translate -550 -> +5 (key time 0.96) -> 0. The gear (+0x1e0) scales 0.01 -> 1.2 -> 1 with d = p + 0.36. The info button
    (+0x1dc) fades 0 -> 1 over 0.6 s from 2p + 0.32 (`createFadeAnimationForLayer`). Which layer is which was settled
    against the iPad (owner, 2026-10-20), as Android's menu also does (docs/MAIN_MENU.md).
  - Out (base = now + p, d = 0.36 / 0.32 / 0.24 / 0.16 / 0.08 for the wedge .. More EA Games, 0 for the gear):
    0 -> +5 (key time d / (d + 0.35) + 0.04) -> -550, the gear 1 -> 1.2 -> 0. The info button fades 1 -> 0 over 0.6 s
    from 3p + 0.08.
  - The doubled delay was missed at first (the buttons were 0.08 s apart), and PR #9 slowed them 1.6x to make up for it.
  - Out runs whenever a main-menu option is taken (`SHSEngine::buttonPressed`; Play/Resume's episode menu through
    `setAppMode`, which also zooms that menu in: `animateView(20)`).
* Labels are the embedded glyph fonts 593 (brown) and 594 (green, "More EA Games"), 48 pixels tall at 1 px per point.

Not decompiled: the exact origin of the button group (fitted to the photo).
"""
import math
from functools import lru_cache

from . import graphics as pygame
from . import motion as ui_motion

from .graphics import faded
from .hd_ui import HdUi, S, FRAME
from .menu import MenuFont

INTRO_PHOTO_START, INTRO_PHOTO_ZOOM, INTRO_PHOTO_TURN = 0.4, 1.7, 1.9375
PHOTO_TURN_COARSE = 2 if S == 1 else 1      # a phone turns the photo at half that: its rotozoom held the intro at 18 fps
INTRO_STRIP_START, INTRO_STRIP_TIME = 2.6, 0.6
BUTTONS_START_INTRO = 1.5             # `animateMainMenuButtonsIn(1.5)` (SHS HD 00027916; CoD the same)
# Each layer's animation (see the docstring): 0.35 s of movement after its delay, held twice.
SLIDE_TIME, STAGGER, GEAR_DELAY = 0.35, 0.08, 0.36
OUT_DELAYS, GEAR_OUT_DELAY = (0.36, 0.32, 0.24, 0.16, 0.08), 0.0     # the wedge .. More EA Games, then the gear
INFO_FADE, INFO_IN_AT, INFO_OUT_AT = 0.6, 0.32, 0.08
SLIDE_FROM, SLIDE_OVERSHOOT = -550.0, 5.0
READY_AFTER = 2 * GEAR_DELAY + SLIDE_TIME           # after the last layer (the gear) has settled
LEAVE_TIME = 2 * OUT_DELAYS[0] + SLIDE_TIME         # the slide out, until the wedge has gone
# Layout 74 (the widget the buttons come from) is 275 x 135 units; its origin on the frame, fitted to the photo.
GROUP_ORIGIN = (0.0, 744.0)
BUTTON_NODES = ((13, 2.5, 205, 28), (37.5, 36.5, 205, 28), (27.5, 70, 205, 28), (7, 104, 155, 28))   # units
GEAR_NODE = (174, 104, 39, 28)
INFO_CENTER = (726, 983)
STRING_PLAY, STRING_AIRING, STRING_DEMAND, STRING_MORE = 118, 119, 83, 230
COMMANDS = (('play',), ('airing',), ('demand',), ('more',), ('options',), ('help',))
# The fourth button switches games (upstream's Switch Game) and is labelled with the other game's name; one too wide
# for the button takes its short form (owner's choice, 2026-10-14).
SHORT_TITLES = {'Surviving High School': 'Surviving HS'}
SWITCH_MARGIN = 6                       # points kept clear at each end of the 155-unit (310-point) button


def layer_progress(age, delay):
    """How far through its keyframes a `createMainMenuAnimation*ForLayer` layer is `age` seconds after the call, for a
    delay `delay`. It begins at `delay` and lasts `delay + SLIDE_TIME`; returns (fraction 0..1, the hold's key time)."""
    duration = delay + SLIDE_TIME
    return max(0.0, min(1.0, (age - delay) / duration)), delay / duration


def keyframes(times, values, t):
    """Linear interpolation over keyframes (`times` ascending in 0..1), holding the ends."""
    if t <= times[0]:
        return values[0]
    for (t0, v0), (t1, v1) in zip(zip(times, values), zip(times[1:], values[1:])):
        if t <= t1:
            return v0 + (v1 - v0) * ((t - t0) / (t1 - t0) if t1 > t0 else 1)
    return values[-1]


class HdMainMenu(HdUi):
    hd_layer = True
    LABELS = (STRING_PLAY, STRING_AIRING, STRING_DEMAND, STRING_MORE)      # the four buttons' string ids
    # The info button's frames (pack 315), (at rest, pressed). SHS HD draws 14 at rest and 15 pressed; here they are
    # the other way round (owner's choice, 2026-10-20) so the button at rest does not look highlighted next to the
    # keyboard's highlight. CoD's own states already read that way (desktop_cod_main.CodMainMenu).
    INFO_FRAMES = (15, 14)

    # shshd-runtime (General's Aspect Ratio): the menu frame's height in points (Application.menu_frame, set by the shell):
    # HD's 1024, or taller, laid out as mock-up B2 (HdUi.main_layout): the ribbon and title at the top as in HD, the
    # buttons, gear and info button as far from the bottom as in HD, the photo centred between and grown.
    height = FRAME[1]
    grows = True

    def __init__(self, library):
        super().__init__(library)
        self.canvas = pygame.Surface((FRAME[0] * S, FRAME[1] * S)).convert()
        self.age = 0.0
        self.intro = False
        self.leaving = None             # the age the buttons started to slide out (`animateMainMenuButtonsOut`)
        self.hits = []
        self.pressed = None
        self.fonts = None
        self.switch_title = None        # the other game's title; None keeps the native "More EA Games"
        # Now Airing's button (owner, 2026-11-28): hidden in an add-on game with no air dates, the buttons after it moving
        # up into its place (Application.airing_shown)
        self.show_airing = True
        # ...and named Recently Played where the add-on game has none (F3, owner 2026-11-29: Application.recently_played)
        self.airing_label = None
        # ...and both lists' (owner, 2026-11-28): an add-on game of one episode (User Test) has Play/Resume alone
        # (Application.single_episode)
        self.show_lists = True

    width = FRAME[0]                # points across: frame_shape.WIDE_MENU for a 4:3 game's menus at 4:3 (draw_wide)

    @staticmethod
    def available(library):
        try:
            return library is not None and library.hd_ipa is not None and all(
                library.hd_raw_resource(i) is not None for i in (6, 7, 8, 9, 15, 17, 315, 593, 594))
        except Exception:
            return False

    def start(self, *, intro):
        """Enter the screen: `intro` runs the first-launch entrance, otherwise only the buttons slide in. Limited
        Animations (motion.py): no entrance; the photo, ribbon and buttons are in place at once."""
        self.age, self.intro, self.pressed, self.leaving = 0.0, intro and not ui_motion.reduced(), None, None

    def leave(self):
        """A main-menu option was taken: the buttons slide out (`animateMainMenuButtonsOut(0)`). Input closes."""
        if self.leaving is None:
            self.leaving, self.pressed = self.age, None

    def away(self):
        """The buttons already out: a list opens over a menu that wasn't on the screen (a 4:3 game's shows behind its grid)."""
        self.leaving, self.pressed = self.age - LEAVE_TIME, None

    @property
    def left(self):
        """Whether the buttons have slid out completely."""
        return self.leaving is not None and (self.age - self.leaving >= LEAVE_TIME or ui_motion.reduced())

    def tick(self, seconds):
        self.age += seconds

    @property
    def buttons_start(self):
        return BUTTONS_START_INTRO if self.intro else 0.0

    @property
    def ready(self):
        return self.leaving is None and (self.age >= self.buttons_start + READY_AFTER or ui_motion.reduced())

    # ------------------------------------------------------------ art

    def glyph_fonts(self):
        if self.fonts is None:
            self.fonts = [MenuFont.parse(self.library.hd_raw_resource(i)) for i in (593, 594)]
        return self.fonts

    def switch_text(self):
        """The fourth button's label: the other game's title, or its short form when that is too wide."""
        room = BUTTON_NODES[3][2] * 2 - 2 * SWITCH_MARGIN
        if self.label(self.switch_title, 1).get_width() / S <= room:
            return self.switch_title
        return SHORT_TITLES.get(self.switch_title, self.switch_title)

    def label(self, text, variant):
        ui = self.skin()
        if ui is not None:
            return self.skin_label(ui, text, variant)
        return self.glyph_label(text, variant)

    @lru_cache(maxsize=16)
    def glyph_label(self, text, variant):
        font = self.glyph_fonts()[variant]
        widths = [font.space if c == ' ' else (font.glyph(c).width + font.tracking if font.glyph(c) else font.space) for c in text]
        surface = pygame.Surface((max(1, sum(widths) - font.tracking), font.height), pygame.SRCALPHA).convert_alpha()
        x = 0
        for c, width in zip(text, widths):
            glyph = font.glyph(c)
            if c != ' ' and glyph:
                surface.blit(pygame.image.frombytes(glyph.pixels, (glyph.width, glyph.height), 'RGBA').convert_alpha(), (x, 0))
            x += width
        return pygame.transform.smoothscale(surface, (surface.get_width() * S, surface.get_height() * S))

    # -- a Story UI skin's buttons (desktop_ch_ui.ChUi.of(library): the skin Story UI names, or an add-on game's own;
    # owner, 2026-11-22 for Claire Hart's in CoD, 2026-12-01 for High School Story's in SHS) ----------------------------
    # The title screen's buttons as the skin's pill (the gear's too), their labels in its face and pill colour; the
    # backdrop, the info button, the buttons' places, motion and taps stay the game's. A busy card (an import, a Data
    # Management job) is the skin's popup with the dots running.
    SKIN_LABEL = (25, 21)                       # a label's points: Play/Resume and the rest, the game switch's

    def skin(self):
        kept = self.__dict__.get('_frame_skin')
        if kept is not None:
            return kept[0]                      # (asked about ten times a frame: once per frame, by `draw`)
        from .desktop_ch_ui import ChUi
        return ChUi.of(self.library)

    @lru_cache(maxsize=16)
    def skin_label(self, ui, text, variant):
        font = ui.font(self.SKIN_LABEL[1 if variant else 0] * S)
        surface = font.render(text, True, ui.PILL_TEXT)
        plate = pygame.Surface((surface.get_width() + 3 * S, surface.get_height() + 3 * S), pygame.SRCALPHA)
        edge = ui.ui.get('pill_edge')
        if edge:
            # (High School Story's: a thin dark edge round the white, as its buttons' bitmap Arial Black has)
            shade = font.render(text, True, tuple(edge))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                plate.blit(shade, (round(1.5 * S + dx * S * .7), round(1.5 * S + dy * S * .7)))
            plate.blit(surface, (round(1.5 * S), round(1.5 * S)))
            return plate
        if sum(ui.PILL_TEXT) >= 300:                    # (no shadow under dark text: a light pill's)
            shade = font.render(text, True, (0, 0, 0))
            shade.set_alpha(150)
            plate.blit(shade, (S, 2 * S))
        plate.blit(surface, (0, 0))
        return plate

    def draw_busy(self, canvas, title, text):
        ui = self.skin()
        if ui is None:
            return super().draw_busy(canvas, title, text)
        import time
        shade = pygame.Surface(canvas.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 110))
        canvas.blit(shade, (0, 0))
        ui.window(canvas, S, FRAME[0], title, text, (), spinner=time.monotonic() * 2.5, dense=True)

    def piece(self, size_units, pressed=False):
        """A three-piece button drawn from layout 75 / 77 at a width of `size_units` (units, half points); with a skin,
        its pill."""
        ui = self.skin()
        if ui is not None:
            w, h = size_units[0] * 2, size_units[1] * 2            # (points: the layout's units are half points)
            pill = ui.pill((round(w * S), round(h * S)), h * S / 57 * .9, 'pressed' if pressed else 'idle')
            return [(pill, (0, 0, w, h))]
        pieces = []
        for _, node, visible, (x, y, w, h) in self.layouts.nodes(77 if pressed else 75, size=size_units):
            if node.kind != 1 or w <= 0 or h <= 0:
                continue
            image = self.layouts.frame(self.layouts.pack_for(*node.payload), node.payload[1])
            if image is not None:
                pieces.append((image, (x * 2, y * 2, w * 2, h * 2)))
        return pieces

    def scaled_piece(self, image, size):
        """`image` scaled to `size` pixels, kept: the buttons' and the wedge's pieces were rescaled every frame, about a
        fifth of an idle main menu's frame on the g54 (2026-11-30)."""
        cache = self.__dict__.setdefault('_piece_cache', {})
        key = (id(image), size)
        found = cache.get(key)
        if found is None or found[0] is not image:
            if len(cache) > 96:
                cache.clear()
            found = cache[key] = (image, pygame.transform.smoothscale(image, size))
        return found[1]

    def draw_piece(self, layer, pieces, x, y):
        for image, (px, py, pw, ph) in pieces:
            layer.blit(self.scaled_piece(image, (max(1, round(pw * S)), max(1, round(ph * S)))),
                       (round((x + px) * S), round((y + py) * S)))

    # ------------------------------------------------------------ animation

    def slide(self, index):
        """The x offset (points) of the `index`th sliding layer (0 wedge, 1-4 buttons)."""
        if ui_motion.reduced():
            return SLIDE_FROM if self.leaving is not None else 0.0
        if self.leaving is not None:
            progress, hold = layer_progress(self.age - self.leaving, OUT_DELAYS[index])
            return keyframes((0, hold, hold + .04, 1), (0.0, 0.0, SLIDE_OVERSHOOT, SLIDE_FROM), progress)
        progress, hold = layer_progress(self.age, self.buttons_start + STAGGER * index)
        return keyframes((0, hold, .96, 1), (SLIDE_FROM, SLIDE_FROM, SLIDE_OVERSHOOT, 0.0), progress)

    def pop(self):
        """The gear's scale: in 0.01 -> 1.2 -> 1, out 1 -> 1.2 -> 0."""
        if ui_motion.reduced():
            return 0.0 if self.leaving is not None else 1.0
        if self.leaving is not None:
            progress, hold = layer_progress(self.age - self.leaving, GEAR_OUT_DELAY)
            return keyframes((0, hold, hold + .04, 1), (1.0, 1.0, 1.2, 0.0), progress)
        progress, hold = layer_progress(self.age, self.buttons_start + GEAR_DELAY)
        return keyframes((0, hold, .96, 1), (0.01, 0.01, 1.2, 1.0), progress)

    def info_alpha(self):
        """The info button's opacity (`createFadeAnimationForLayer`, 0.6 s): in from 2p + 0.32, out from 3p + 0.08
        (p = 0)."""
        if ui_motion.reduced():
            return 0.0 if self.leaving is not None else 1.0
        if self.leaving is not None:
            return 1.0 - max(0.0, min(1.0, (self.age - self.leaving - INFO_OUT_AT) / INFO_FADE))
        return max(0.0, min(1.0, (self.age - 2 * self.buttons_start - INFO_IN_AT) / INFO_FADE))

    _photo_1x = None        # (the photo, its copy at 1 pixel per point) for the intro's turn

    @property
    def extra(self):
        """Points the frame is taller than HD's, less the buttons' raise: what the buttons move down by."""
        return self.height - FRAME[1] - self.buttons_raise(self.height)

    def draw_photo(self, layer):
        placed = self.main_layout(self.height)[1]
        if placed is None:              # a Title Screen Look with no photo: nothing drops in
            return
        photo, (cx, cy) = placed
        t = self.age - INTRO_PHOTO_START
        look = self.title_look()
        settled = not self.intro or (look is not None and not look.photo_drops)       # (BREW '07's stays put)
        if settled or t >= INTRO_PHOTO_ZOOM and t >= INTRO_PHOTO_TURN:
            layer.blit(photo, photo.get_rect(center=(round(cx * S), round(cy * S))))
            return
        zoom = keyframes((0, .882, .941, 1), (10.0, 1.0, 1.1, 1.0), max(0.0, t) / INTRO_PHOTO_ZOOM)
        turn = -30.0 * (1 - min(1.0, max(0.0, t) / INTRO_PHOTO_TURN))
        # Turned at 1 pixel per point and then scaled up: rotozoom at S had to write the whole turned square (about
        # 13 million pixels, ~155 ms a frame); a quarter of that, and only the part inside the frame scaled up. A
        # 1080p window shows the frame at about 1 pixel per point anyway, and the settled photo is drawn at S.
        coarse = PHOTO_TURN_COARSE
        if self._photo_1x is None or self._photo_1x[0] is not photo:
            self._photo_1x = photo, pygame.transform.smoothscale(photo, (photo.get_width() // S // coarse,
                                                                        photo.get_height() // S // coarse))
        small = self._photo_1x[1]
        # Only the part of the photo that lands in the frame is turned: the frame's corners taken back through the turn
        # and zoom to the photo, their box. A square the frame's diagonal wide (as before) turned two to three times the
        # pixels while the photo is zoomed in, its first second (g54, 2026-12-10).
        angle = math.radians(turn)
        cos, sin = math.cos(angle), math.sin(angle)
        px, py = round(cx) // coarse, round(cy) // coarse
        frame_w, frame_h = FRAME[0] // coarse, self.height // coarse
        middle = small.get_width() / 2, small.get_height() / 2
        xs, ys = [], []
        for x, y in ((0, 0), (frame_w, 0), (0, frame_h), (frame_w, frame_h)):
            dx, dy = (x - px) / zoom, (y - py) / zoom
            xs.append(middle[0] + dx * cos - dy * sin)
            ys.append(middle[1] + dx * sin + dy * cos)
        left, top = math.floor(min(xs)) - 2, math.floor(min(ys)) - 2
        crop = pygame.Rect(left, top, math.ceil(max(xs)) + 2 - left, math.ceil(max(ys)) + 2 - top).clip(small.get_rect())
        if not (crop.width and crop.height):
            return
        image = pygame.transform.rotozoom(small.subsurface(crop), turn, zoom)
        dx, dy = crop.x + crop.width / 2 - middle[0], crop.y + crop.height / 2 - middle[1]       # (its middle, turned)
        placed = image.get_rect(center=(round(px + (dx * cos + dy * sin) * zoom), round(py + (dy * cos - dx * sin) * zoom)))
        visible = placed.clip(pygame.Rect(0, 0, frame_w, frame_h))
        if visible.width > 0 and visible.height > 0:
            piece = image.subsurface(visible.move(-placed.x, -placed.y))
            layer.blit(pygame.transform.smoothscale(piece, (visible.width * S * coarse, visible.height * S * coarse)),
                       (visible.x * S * coarse, visible.y * S * coarse))

    def draw_ribbon_title(self, layer):
        layers = self.main_layout(self.height)
        t = self.age - INTRO_STRIP_START
        progress = 1.0 if not self.intro else max(0.0, min(1.0, t / INTRO_STRIP_TIME))
        if progress > 0 and layers[2] is not None:          # (a Title Screen Look has no ribbon)
            ribbon, ribbon_center = layers[2]
            image = ribbon if progress >= 1 else pygame.transform.smoothscale(
                ribbon, (ribbon.get_width(), max(1, round(ribbon.get_height() * progress))))
            layer.blit(image, image.get_rect(center=(round(ribbon_center[0] * S), round(ribbon_center[1] * S))))
        if progress > 0 and layers[3] is not None:
            title, title_center = layers[3]
            fade = title if progress >= 1 else title.copy()
            if progress < 1:
                fade = faded(fade, round(255 * progress))
            layer.blit(fade, fade.get_rect(center=(round(title_center[0] * S), round(title_center[1] * S))))

    # ------------------------------------------------------------ drawing

    def draw_backdrop(self, layer):
        """The wood, the photo and the ribbon and title, as this frame of the opening shows them."""
        wood, (cx, cy) = self.main_layout(self.height)[0]
        layer.blit(wood, wood.get_rect(center=(round(cx * S), round(cy * S))))
        self.draw_photo(layer)
        self.draw_ribbon_title(layer)

    def backdrop_still(self):
        """Whether the photo and the ribbon have finished their opening (draw_photo, draw_ribbon_title): from then on
        the backdrop doesn't change."""
        if not self.intro:
            return True
        look = self.title_look()
        t = self.age - INTRO_PHOTO_START
        photo = (look is not None and not look.photo_drops) or (t >= INTRO_PHOTO_ZOOM and t >= INTRO_PHOTO_TURN)
        return photo and self.age - INTRO_STRIP_START >= INTRO_STRIP_TIME

    _frame_skin = None

    def draw(self, *, buttons=True):
        """Render into the 2x canvas; `self.hits` lists the buttons (points, command) once input is open. With
        `buttons` off (a window is open over the menu) only the backdrop is drawn. The skin is looked up once for the
        frame (about ten lookups a frame, through the add-on tables, were ~1.5 ms of it on the g54, 2026-12-10)."""
        self._frame_skin = None
        self._frame_skin = (self.skin(),)
        try:
            return self.draw_frame(buttons=buttons)
        finally:
            self._frame_skin = None

    def draw_frame(self, *, buttons=True):
        if self.width > FRAME[0]:
            return self.draw_wide(buttons=buttons)
        size = (FRAME[0] * S, round(self.height * S))
        if self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size).convert()
        layer = self.canvas
        if self.backdrop_still():
            # Once the photo and the ribbon have settled, the wood, photo, ribbon and title are one still picture: made
            # once and laid down whole (four full-frame blits a frame were most of an idle menu's time on the g54,
            # 2026-11-30: 20-32 fps).
            layers = self.main_layout(self.height)
            key = (size, tuple(id(entry[0]) if entry else None for entry in layers[:4]))
            kept = self.__dict__.get('_backdrop')
            if kept is None or kept[0] != key:
                still = pygame.Surface(size).convert()
                self.draw_backdrop(still)
                kept = self._backdrop = (key, still)
            layer.blit(kept[1], (0, 0))
        else:
            self.draw_backdrop(layer)
        self.hits = []
        if not buttons:
            return layer
        ox, oy = GROUP_ORIGIN[0], GROUP_ORIGIN[1] + self.extra
        # The wedge: layout 74's two backdrop pieces (pack 315 frames 0 and 1, from layout 79), 13 units down.
        wedge_x = ox + self.slide(0)
        for _, node, visible, (x, y, w, h) in self.layouts.nodes(74):
            if node.kind == 1 and w > 0 and h > 0:
                image = self.layouts.frame(self.layouts.pack_for(*node.payload), node.payload[1])
                layer.blit(self.scaled_piece(image, (round(w * 2 * S), round(h * 2 * S))),
                           (round((wedge_x + x * 2) * S), round((oy + y * 2) * S)))
        strings = self.strings()
        labels = tuple(strings[i] for i in self.LABELS)
        if self.airing_label:
            labels = labels[:1] + (self.airing_label,) + labels[2:]
        if self.switch_title:
            labels = labels[:3] + (self.switch_text(),)
        shown = [(text, command) for text, command in zip(labels, COMMANDS)
                 if (self.show_airing or command != ('airing',))
                 and (self.show_lists or command not in (('airing',), ('demand',)))]
        for index, ((nx, ny, nw, nh), (text, command)) in enumerate(zip(BUTTON_NODES, shown)):
            x, y = ox + nx * 2 + self.slide(index + 1), oy + ny * 2
            pieces = self.piece((nw, nh), self.pressed == command)
            self.draw_piece(layer, pieces, x, y)
            image = self.label(text, 1 if command == ('more',) else 0)
            layer.blit(image, image.get_rect(center=(round((x + nw) * S), round((y + nh) * S))))
            if self.ready:
                self.hits.append((pygame.Rect(round(ox + nx * 2), round(y), nw * 2, nh * 2), command))
        self.draw_gear_info(layer, ox, oy)
        return layer

    # -- a 4:3 game's main menu at 4:3 (owner, 2026-11-28; reference/C25_43_MENUS_PLAN.md, mock-up M2) ------------------
    # Claire Hart's own composition: the look's title centred over its background, the buttons in a block of two a row below
    # it (the four the menu shows, in their order), the gear beside the last, the info button in the corner. Each Story UI
    # skin draws its own buttons (piece, label), so the block is the same in all of them; no wedge.
    WIDE_ROW_GAP, WIDE_COLUMN_GAP, WIDE_BOTTOM = 16, 20, 120     # points: between rows, between columns, below the block

    @lru_cache(maxsize=2)
    def _wide_layout(self, width, height, look):
        if look is not None:
            return look.wide_layers(width, height, S, self.scaled)
        (wood, _), *_ = self.main_layout(FRAME[1])       # (no look: the 3:4 backdrop centred on the dark fill)
        background = pygame.Surface((round(width * S), round(height * S))).convert()
        background.fill((8, 12, 20))
        background.blit(wood, wood.get_rect(center=background.get_rect().center))
        return [(background, (width / 2, height / 2)), None]

    def wide_places(self, shown):
        """[(x, y, w, h) in points] of the shown buttons in the 4:3 block: two a row, the left one ending and the right one
        starting a column gap about the middle (a row of one centred), the last row WIDE_BOTTOM above the bottom."""
        sizes = [(BUTTON_NODES[3 if command == ('more',) else 0][2] * 2, BUTTON_NODES[0][3] * 2) for _, command in shown]
        rows = [list(range(start, min(start + 2, len(shown)))) for start in range(0, len(shown), 2)]
        height = sizes[0][1] if sizes else 0
        top = self.height - self.WIDE_BOTTOM - len(rows) * height - (len(rows) - 1) * self.WIDE_ROW_GAP
        middle, places = self.width / 2, [None] * len(shown)
        for row, members in enumerate(rows):
            y = top + row * (height + self.WIDE_ROW_GAP)
            if len(members) == 1:
                w, h = sizes[members[0]]
                places[members[0]] = (middle - w / 2, y, w, h)
                continue
            left, right = members
            places[left] = (middle - self.WIDE_COLUMN_GAP / 2 - sizes[left][0], y, *sizes[left])
            places[right] = (middle + self.WIDE_COLUMN_GAP / 2, y, *sizes[right])
        return places

    WIDE_SLIDE_MARGIN = 20          # points past the frame's edge a 4:3 button waits at and leaves to

    def wide_slide(self, index, x, w):
        '''A 4:3 button's slide (owner, 2026-11-28, from the 4:3 bursts): the portrait menu's own (slide: its timing,
        stagger and overshoot) stretched so the button waits and leaves wholly outside the frame, the left column (and a
        row's lone button) through the left edge, the right column mirrored through the right. 0 at rest.'''
        share = self.slide(index) / SLIDE_FROM           # 1 parked or gone, 0 at rest; a little below 0 at the overshoot
        if x + w / 2 <= self.width / 2:
            return -share * (x + w + self.WIDE_SLIDE_MARGIN)
        return share * (self.width - x + self.WIDE_SLIDE_MARGIN)

    def draw_wide(self, *, buttons=True):
        size = (round(self.width * S), round(self.height * S))
        if self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size).convert()
        layer = self.canvas
        background, title = self._wide_layout(self.width, self.height, self.title_look())
        layer.blit(background[0], (0, 0))
        if title is not None:
            image, (cx, cy) = title
            layer.blit(image, image.get_rect(center=(round(cx * S), round(cy * S))))
        self.hits = []
        if not buttons:
            return layer
        strings = self.strings()
        labels = tuple(strings[i] for i in self.LABELS)
        if self.airing_label:
            labels = labels[:1] + (self.airing_label,) + labels[2:]
        if self.switch_title:
            labels = labels[:3] + (self.switch_text(),)
        shown = [(text, command) for text, command in zip(labels, COMMANDS)
                 if (self.show_airing or command != ('airing',))
                 and (self.show_lists or command not in (('airing',), ('demand',)))]
        places = self.wide_places(shown)
        for index, ((text, command), (x, y, w, h)) in enumerate(zip(shown, places)):
            if self.ready:
                self.hits.append((pygame.Rect(round(x), round(y), round(w), round(h)), command))
            x += self.wide_slide(index + 1, x, w)
            self.draw_piece(layer, self.piece((w / 2, h / 2), self.pressed == command), x, y)
            image = self.label(text, 1 if command == ('more',) else 0)
            layer.blit(image, image.get_rect(center=(round((x + w / 2) * S), round((y + h / 2) * S))))
        if places:
            x, y, w, h = places[-1]
            nx, ny, nw, nh = GEAR_NODE
            self.draw_gear_info(layer, x + w + 16 - nx * 2, y - ny * 2,
                                info_at=(self.width - 42, self.height - 41))
        return layer

    def draw_gear_info(self, layer, ox, oy, info_at=None):
        """The gear at GEAR_NODE from (ox, oy) and the info button at INFO_CENTER (or `info_at`, a 4:3 menu's corner)."""
        nx, ny, nw, nh = GEAR_NODE
        ix, iy = info_at or (INFO_CENTER[0], INFO_CENTER[1] + self.extra)
        scale, alpha = self.pop(), self.info_alpha()
        x, y = ox + nx * 2, oy + ny * 2
        gear_pieces = self.piece((nw, nh), self.pressed == ('options',))
        gear = self.layouts.frame(315, 13)
        surface = pygame.Surface((nw * 2 * S, nh * 2 * S), pygame.SRCALPHA)
        for image, (px, py, pw, ph) in gear_pieces:
            surface.blit(pygame.transform.smoothscale(image, (max(1, round(pw * S)), max(1, round(ph * S)))), (round(px * S), round(py * S)))
        surface.blit(pygame.transform.smoothscale(gear, (gear.get_width() * S, gear.get_height() * S)),
                     (surface.get_width() // 2 - gear.get_width() * S // 2, surface.get_height() // 2 - gear.get_height() * S // 2))
        center = (round((x + nw) * S), round((y + nh) * S))
        if scale > 0.005:
            if scale != 1.0:
                surface = pygame.transform.smoothscale(surface, (max(1, round(surface.get_width() * scale)),
                                                                 max(1, round(surface.get_height() * scale))))
            layer.blit(surface, surface.get_rect(center=center))
        info = self.layouts.frame(315, self.INFO_FRAMES[1 if self.pressed == ('help',) else 0])
        if alpha > 0:
            info = pygame.transform.smoothscale(info, (max(1, round(info.get_width() * S)), max(1, round(info.get_height() * S))))
            if alpha < 1:
                info = faded(info, round(255 * alpha))
            layer.blit(info, info.get_rect(center=(round(ix * S), round(iy * S))))
        if self.ready:
            self.hits.append((pygame.Rect(round(x), round(y), nw * 2, nh * 2), ('options',)))
            self.hits.append((pygame.Rect(round(ix) - 42, round(iy) - 42, 84, 84), ('help',)))
