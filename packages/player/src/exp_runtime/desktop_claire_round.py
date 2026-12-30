"""shshd-runtime: Claire Hart Classic's hidden-object round on screen (Claire Hart plan Stage 3, step 3; reference/Other Games/
docs/CLAIRE_HART_ROUNDS_PLAN.md). The rules are claire_rounds.ClaireRound's; this draws one and turns taps, drags, the wheel,
pinches, keys and the edge arrows into its moves. Art from `chcrounds` (its spec at 26000: the scene's base and sprite pack, the
HUD) and `chc` (Romic). Nothing here decides anything in the game.

The owner's framing (R1, 2026-11-20): the round fills the whole frame, whatever its shape from 3:4 to 9:21; the scene fits the
frame's height (zoom 1-2x on top), panned across by dragging, by the arrows at either edge (hovered, held or touched) and by
L / R; Classic's HUD runs across the frame's width at its 800-wide design's scale (the top bar; the bottom bar with the list
and the power-up wheel). Places are Classic's (the play-test photos chc_05 and chc_07 and its own mock-up UI-FULL, measured in
its 800 x 600 design units). Pieces measured rather than read from its scene: the wheel's segments (matched against the
bottom bar's art) and the list's centre.
"""
import io
import json
import math

from . import graphics as pygame
from . import motion as ui_motion
from . import addon_help
from . import claire_rounds as cr
from .claire_round_style import display_name
from .addon_features import rounds_spec
from .dialogue import SKIN_NARRATION_RING, SKIN_RING_CLEAR, SKIN_RING_RADIUS

ADDON, SPEC = 'chcrounds', 26000
CHC, ROMIC, ROMIC_BOLD = 'chc', 28004, 28005
PILL, PILL_PRESSED = 29106, 29107          # chc's Play Now button (Claire Hart Dialogue's Continue): the summary's Continue
DIALOGUE_SKIN = 29100                      # chc's Claire Hart Dialogue spec (How To Play's narrator box and text colour)
DESIGN_WIDTH = 800
TOP_BAR, BOTTOM_BAR = 41, 131              # cmp_UIbar_top, cmp_UIbar_bottom: Classic's own design-size bars
BAR_LEFT, BAR_RIGHT = 95, 145              # the bottom bar's menu socket and wheel socket, from either end (R7)
HI_RES = 1 / 1.5625                        # the HUD's large pieces (ui-top-combobar...) to design units
SEGMENT_SCALE = 0.576
SEGMENTS = {cr.CLAIRVOYANCE: ('extraobjs', (690, 6)), cr.FOCUS: ('zoom', (755, 6)), cr.TIME_WARP: ('time', (662, 37)),
            cr.LOCATOR: ('clicks', (661, 91))}      # on the bottom bar, its top left
ORB_CENTRE, ORB_DIAMETER = (749.5, 95.5), 87
# Where each segment's uses left show, as fractions of its picture (UI-FULL's "10"s: by the eye, the frame, the stopwatch, the
# crosshair).
COUNT_AT = {cr.CLAIRVOYANCE: (0.22, 0.35), cr.FOCUS: (0.30, 0.22), cr.TIME_WARP: (0.22, 0.72), cr.LOCATOR: (0.18, 0.72)}
ORB_TINT = (120, 255, 150, 255)             # the fill's pink smoke made Classic's green
LIST_CENTRE = (375, 86)                    # the six names' node, from the bottom bar's top (chc_05's names, 2026-11-22)
LABELS = ((-175, 5), (-175, -15), (0, 5), (0, -15), (175, 17), (175, -3))      # activeobjectlist.labelPositions (y up)
FOUND_LINE = (287, 51)
COMBO_SLOT = (21, 6, 182, 23)              # the combo bar in the top bar: x, y, width, height
NAME_PLATE, SCORE_AT = (370, 18), (596, 17)     # (the score's star is the top bar art's own: R7 dropped a second)
# Classic's HUD text is Romic regular throughout, its sizes fitted to chc_05-chc_10's widths (owner, 2026-11-22: "match
# Claire Hart's layout exactly"; the bold face ran short) but the count, bold: the scene's name, the combo, the score, the
# count, HINT, a name.
NAME_PX, COMBO_PX, SCORE_PX, COUNT_PX, HINT_PX, LABEL_PX = 19, 20, 22, 19, 27, 17     # (the count bold: regular has no /)
HINT_SHIFT = (5, -2)                        # HINT's centre from the orb's, as Classic's sits
MENU_SCALE = 1.0                            # icn_menu at Classic's size (its bars 47 units long; 0.75 drew them short)
MENU_AT = (32, 91)                         # (Classic's bars' centre, chc_05)
TEXT, NAME_TEXT, LIST_TEXT, BLUE_TEXT = (110, 50, 20), (110, 50, 20), (239, 236, 226), (18, 224, 188)
SCORE_TEXT, VALUE_TEXT = (255, 255, 255), (255, 236, 90)
ARROW_SIZE = (54, 120)                     # the edge arrows (new: Classic has none), in canvas pixels at 768 wide
OWN_ARROW_BOX = 100                        # an add-on's own arrow picture: its longer side, likewise (Claire Hart's weight)
ARROW_SPEED = 900                          # canvas pixels a second, as the scene scrolls under a held arrow
SNUG_PAN = 0.01                            # a scene this little wider than the frame fits its width instead (RoundView)
ZOOM_STEP = 0.05                           # touchdetector: the wheel's 0.05 a notch, 1x to 2x
FOUND_POP = 1.08
COUNT_EXPAND_MS = 850                       # Clairvoyance's six more: "n/18 Items Found" grows and shrinks (itemCountExpand)
BLUE_DARK = (10, 120, 110)
FOUND_NAME_ALPHA = 90                      # a found name, greyed until it leaves (chc_06's "Marker")
# hogscene.doHiddenObjectRemovalAnimation: the found particle flies to the object's name along a Catmull-Rom curve through a
# point 130 units above the object and 60 to the name's side, in 1.67 s (its trail: the particle system's, drawn here as fading
# sparks behind a twinkle).
TRAIL_MS, TRAIL_RISE, TRAIL_SIDE = 1670, 130, 60
TRAIL_SPARKS, TRAIL_SPACING_MS = 14, 28
TRAIL_COLOUR = (190, 255, 160)
# hintpowerup.sendIndicatorToPosition: the star drops from the orb to its object in (distance / 400 x 1.2) s, easing out;
# the orb's explosion (hint_explosion: 0.5 s) as it goes.
HINT_SPEED, HINT_TIME = 400, 1.2
EXPLOSION_MS = 500
# Classic's sounds (references/gamesfx): a find (Object_6_Combo at x5, as combometer.increment), a name coming into the list
# (activeobjectlist.queueShowName), the hint (hintpowerup), Time Warp (addtimepowerup), "Clicking Too Fast", the scene cleared
# (levelsummary) and a button.
SOUND_FIND, SOUND_FIND_X5 = 'Claire_Hart_2_GS_Object_1_Combo', 'Claire_Hart_2_GS_Object_6_Combo'
SOUND_NAME, SOUND_HINT = 'Claire_Hart_2_GS_Object_In_Objectlist', 'Claire_Hart_2_GS_Hint_Power_Up'
SOUND_WARP, SOUND_POPUP = 'Claire_Hart_2_GS_Time_Wrap_Power_Up', 'Claire_Hart_2_GS_Pop_UP_Notification'
SOUND_CLEARED, SOUND_BUTTON = 'Claire_Hart_2_GS_Scene_Cleard', 'Claire_Hart_2_GES_Button_Click'
SOUND_FOCUS = 'Claire_Hart_2_DS_Focus_Different_Character'
# How To Play (V120_PLAN.md I2; owner, 2026-12-02: the eight pages, shown as the cases' narration is): Claire's Normal
# face (chc's look) in the narrator's small ring over the narrator box's top-left corner, no name tab, the text wrapping
# around the ring (dialogue.skin_ring_insets' rule), Romic Bold upright (narration's slant left off) in the dialogue's
# red-brown, typed at 80 characters a second, the Continue pill on the box's bottom edge; all in CoD's units, a round's
# canvas being as wide as the story's 384-unit frame, so the box is the story's size. Under it our round screen, dimmed
# but for the parts each page tells of, edged in gold. The "?" sits in the top bar's right socket, where Classic's
# options gear was (the pause menu is the bottom bar's).
HELP_AT, HELP_HEIGHT = (766, 18), 25
TUTORIAL_DIM = 166
TUTORIAL_LIGHT = (255, 205, 78)                           # a lit part's edge (Classic's gold highlight)
TUTORIAL_TEXT = (112, 45, 25)                             # (chc's dialogue text, when its skin spec isn't there)
TYPE_RATE = 80                                            # characters a second
COD_WIDTH = 384                                           # the story's frame, CoD units
WIDE_DIALOGUE = 1.35                                      # (Desktop.WIDE_DIALOGUE: a 4:3 frame's story dialogue)
# Measured from a case's narration line (photo it_narr: 540 pixels across): the box's outer width, the ring's centre from
# its outer top left; the text's cap height, line pitch and insets (its cap top below the box's top, the room under the
# last line for the pill); the pill's size and its right edge in from the box's.
NARRATION_BOX, NARRATION_RING_AT = 274, (30, -12)
NARRATION_TEXT = dict(cap=11, line=20.3, left=11, right=11, top=6.5, bottom=21)
PILL_SIZE, PILL_RIGHT, PILL_CAP = (71, 19.4), 7, 7.8
PILL_OUTLINE = (20, 70, 30)
RING_UNITS, DISC_UNITS = 128, 105                         # (desktop_dialogue's ring and disc)
PORTRAIT_UNITS, PORTRAIT_CROP = (110, 120), 12            # chc's 220 x 240 looks are 2x art; the native 12-row crop
CLAIRE_LOOK = 'references/characters/ClaireHart/Avatar_Claire_Normal'
CHC_SPEC = 26998


def clamp(value, low=0., high=1.):
    return max(low, min(high, value))


class RoundView:
    """Where the scene is: its zoom (1 to 2 over fitting the frame's height) and the middle of what shows, in the scene's
    pixels. Kept by the renderer, not the save: a resumed round opens centred."""

    def __init__(self, scene_size, canvas_size):
        self.scene = scene_size
        self.canvas = canvas_size
        self.zoom = 1.0
        self.cx, self.cy = scene_size[0] / 2, scene_size[1] / 2
        # Canvas pixels the top and bottom bars cover (the renderer keeps them current): zoomed in, the scene may be panned
        # that far past its top or bottom edge, so an object at the edge comes out from under a bar (owner, 2026-11-25,
        # after the audit of every round: a clock or a vent at the top stayed half under the bar even at 2x).
        self.pads = (0, 0)
        # An add-on's rounds may fit the scene between the bars (its rules' scene_between_bars; owner, 2026-12-02: User
        # Test's scenes run to their bottom edge, which its taller list bar covered at every frame shape): its height fills
        # the play area, centred there, the rest of the frame showing the scene's blurred copy (scene_cover).
        self.between_bars = False

    def _play(self):
        """(the play area's top, its height) in canvas pixels: between the bars, or the whole canvas."""
        if not self.between_bars:
            return 0, self.canvas[1]
        top, bottom = self.pads
        return top, max(1, self.canvas[1] - top - bottom)

    @property
    def scale(self):
        """Canvas pixels a scene pixel: the scene fills the frame's height (between the bars: the play area's), or its
        width where filling the height would leave under SNUG_PAN of the frame's width to pan (owner, 2026-11-25: a
        sequel scene, 1026 x 770, in a 4:3 frame got arrows that panned a pixel or two; the rows lost to the bars are
        under them anyway)."""
        fit = self._play()[1] / self.scene[1]
        spare = self.scene[0] * fit - self.canvas[0]
        if 0 < spare <= SNUG_PAN * self.canvas[0]:
            fit = self.canvas[0] / self.scene[0]
        return fit * self.zoom

    def clamp(self):
        half_w, half_h = self.canvas[0] / self.scale / 2, self.canvas[1] / self.scale / 2
        self.cx = clamp(self.cx, half_w, self.scene[0] - half_w) if self.scene[0] > 2 * half_w else self.scene[0] / 2
        if self.between_bars:
            half_play = self._play()[1] / self.scale / 2         # (the play area within the scene, zoomed or not)
            self.cy = clamp(self.cy, half_play, self.scene[1] - half_play) if self.scene[1] > 2 * half_play else self.scene[1] / 2
            return
        if self.zoom > 1 and self.scene[1] > 2 * half_h:
            top, bottom = (pad / self.scale for pad in self.pads)
            self.cy = clamp(self.cy, half_h - top, self.scene[1] - half_h + bottom)
            return
        self.cy = clamp(self.cy, half_h, self.scene[1] - half_h) if self.scene[1] > 2 * half_h else self.scene[1] / 2

    def source(self):
        """The scene's rectangle showing, in its pixels (the view's middle at the play area's)."""
        w, h = self.canvas[0] / self.scale, self.canvas[1] / self.scale
        top, height = self._play()
        return (self.cx - w / 2, self.cy - (top + height / 2) / self.scale, w, h)

    def to_scene(self, x, y):
        left, top, _, _ = self.source()
        return left + x / self.scale, top + y / self.scale

    def to_canvas(self, sx, sy):
        left, top, _, _ = self.source()
        return (sx - left) * self.scale, (sy - top) * self.scale

    def pan(self, dx, dy):
        """Move what shows by (dx, dy) canvas pixels (a drag moves the scene with the finger: the view the other way)."""
        self.cx -= dx / self.scale
        self.cy -= dy / self.scale
        self.clamp()

    def zoom_at(self, delta, x, y):
        """touchdetector.updateZoom: 1x to 2x, about the point (x, y) of the canvas."""
        sx, sy = self.to_scene(x, y)
        self.zoom = clamp(round((self.zoom + delta) * 100) / 100, 1.0, 2.0)
        self.cx += sx - self.to_scene(x, y)[0]
        self.cy += sy - self.to_scene(x, y)[1]
        self.clamp()

    def centre_on(self, sx, sy):
        self.cx, self.cy = sx, sy
        self.clamp()


class ClaireRoundRenderer:
    ADDON = ADDON                          # the add-on whose HUD this screen draws (a scene may be another's: scene_addon)
    fills_frame = True                     # the whole frame, whatever its shape (R1)
    frame_units = (384, 512)               # (the player sets this to the frame's shape)

    def __init__(self, resources):
        self.resources = resources
        self.canvas = None
        self._specs = {}
        self._images = {}
        self._packs = {}
        self._fonts = {}
        self.view = None
        self._scene = None                 # (scene folder, found count) the composed picture is of
        self._composed = None
        self._scaled = None                # (view key, surface)
        self._cover = None                 # (key, surface): a scene between the bars' blurred copy behind it
        self.held = 0                     # -1 / 1: an edge arrow held (or hovered), 0 none
        self.pressed = None
        self.clock = 0                     # ms, for the renderer's own animations
        self._marks = (cr.NO_OBJECT,) * 3     # the hint's, Focus's and the Locator's objects last drawn
        self.effects = []                  # [kind, start clock, data]: trails, the hint's flight, the orb's explosion
        self.sounds = []                   # Classic's sounds due (their names), for the player to play and empty
        # What shows past the scene's top or bottom edge when a zoomed view is panned there (RoundView.pads): the player's
        # backdrop behind the frame at the canvas's size (Desktop.round_backdrop), or None for black (owner, 2026-11-25)
        self.backdrop = lambda size: None
        self._was = None                   # what the last frame showed, for the sounds
        self._ticks = None                 # the wall clock at the last draw (draw: the renderer's own animations)
        self.drag = None                   # (start, last) canvas points of a press on the scene, panning once it moves
        self._seen_found = None            # (game, how many found) last drawn: a new find starts its trail
        self._expanded_at = None           # when Clairvoyance last added its six (the count's expansion)
        self.tutorial = None               # How To Play: {page, start clock} while it shows

    # -- the add-ons ----------------------------------------------------------------------------------------------------------
    def addon(self, addon, resource):
        data = self.resources.library.addon_resource(addon, resource)
        if data is None:
            raise ValueError(f'The {addon} add-on is missing resource {resource}: import its latest build')
        return data

    def base_picture(self, entry, addon=None):
        """A scene's base: the rounds add-on's own resource, or (chcrounds revision 2, ch2rounds) [add-on, resource] in the
        story add-on that holds the same picture as a backdrop (the cases need it, so it is always there; 2026-11-25:
        319 MB of chcrounds and 282 MB of ch2rounds were copies)."""
        base = entry['base']
        return self.addon(*base) if isinstance(base, list) else self.addon(addon or self.ADDON, base)

    def spec(self, addon=None):
        """An add-on's rounds spec: by default this screen's own (its HUD), else the one a round's scene is from."""
        addon = addon or self.ADDON
        found = self._specs.get(addon)
        if found is None:
            shared = getattr(self.resources.library, 'addon_json', None)     # (parsed once for the library, the engine's too)
            resource = rounds_spec(getattr(self.resources.library, 'game_id', None), addon)     # (an add-on's: its own)
            found = shared(addon, resource) if shared is not None else None
            if found is None:
                found = json.loads(self.addon(addon, resource))
            self._specs[addon] = found
        return found

    # -- the scene, from whichever add-on the round's is in (Round Style: a sequel scene under Classic's rules) ------------
    def scene_addon(self, game):
        return getattr(game, 'source', None) or self.ADDON

    def scene_entry(self, game):
        return self.spec(self.scene_addon(game))['scenes'][game.scene]

    def objects(self, game):
        """The scene's objects as (normal sprite, found sprite, hint offset): chcrounds' entries are [name, normal, found,
        hint], ch2rounds' [name, kind, normal, found, hint] (a multi-part object's whole has no normal sprite)."""
        key = ('objects', self.scene_addon(game), game.scene)
        found = self._images.get(key)
        if found is None:
            found = self._images[key] = [(o[2], o[3], o[4]) if len(o) == 5 else (o[1], o[2], o[3])
                                         for o in self.scene_entry(game)['objects']]
        return found

    def base_image(self, game):
        addon = self.scene_addon(game)
        return self.image(('base', addon, game.scene), lambda: self.base_picture(self.scene_entry(game), addon))

    def preload_steps(self, game):
        """What the round's first frame reads and draws, a piece at a time (a generator: one piece a step), so the player can
        spread it over the frames its skip prompt shows (owner, 2026-11-21: entering a round held a frame ~200 ms on the
        g54, 1.8 s the first time). The scene's base, each sprite still to find, the composed and scaled scene, then both
        bars once into the canvas (their pieces and text sizes cached). Nothing here changes the round."""
        self.scene_entry(game)
        self.keep_scene(game)
        yield
        self.base_image(game)
        yield
        for index, (normal, _, _) in enumerate(self.objects(game)):
            if index not in game.found and normal is not None:
                self.sprite(game, normal[0])
                yield
        self.scene_picture(game)
        yield
        size = self.canvas_size()
        if self.canvas is None or self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size).convert()
            self._scaled = None
        self.draw_scene(game)
        yield
        self.draw_top(game)
        yield
        self.draw_bottom(game)

    def image(self, key, data_source):
        found = self._images.get(key)
        if found is None:
            found = self._images[key] = pygame.image.load(io.BytesIO(data_source()), 'piece.png').convert_alpha()
        return found

    _hud_source = None              # the round's add-on, whose own HUD frames its screen prefers (an add-on's rounds: A2)

    def hud_entry(self, name):
        """(add-on, spec entry) of HUD frame `name`: the round's add-on's own when its spec has one (CUSTOM_ADDONS_PLAN.md
        A2), else this screen's add-on's, so a minimal add-on still plays."""
        source = self._hud_source
        if source is not None and source != self.ADDON:
            own = (self.spec(source).get('hud') or {}).get(name)
            if own is not None:
                return source, own
        return self.ADDON, self.spec()['hud'][name]

    def own_part(self, field):
        """(add-on, value) of a rounds spec's `field` (fonts, sounds, spotlight, tutorial, colours): the round's add-on's own
        when its spec has it (an add-on's rounds: they then need no ch2rounds), else this screen's add-on's ({} without)."""
        source = self._hud_source
        if source is not None and source != self.ADDON:
            own = self.spec(source).get(field)
            if own:
                return source, own
        try:
            found = self.spec().get(field)
            return self.ADDON, found if found is not None else {}
        except (ValueError, KeyError, TypeError):    # (a ContentError: this screen's add-on isn't held)
            return self.ADDON, {}

    def hud(self, name):
        try:
            addon, resource = self.hud_entry(name)
        except (KeyError, ValueError, TypeError):       # (neither the round's add-on nor this screen's has it: nothing)
            blank = self._images.get(('hud', None, 'blank'))
            if blank is None:
                blank = self._images[('hud', None, 'blank')] = pygame.Surface((1, 1), pygame.SRCALPHA)
                blank.fill((0, 0, 0, 0))
            return blank
        return self.image(('hud', addon, name), lambda: self.addon(addon, resource))

    def own_frame(self, name):
        """Whether the round's add-on's own spec has HUD frame `name` (an add-on's own buttons: drawn its way)."""
        source = self._hud_source
        if source is None or source == self.ADDON:
            return False
        try:
            return name in (self.spec(source).get('hud') or {})
        except (KeyError, ValueError, TypeError):
            return False

    def pack(self, resource, addon=None):
        addon = addon or self.ADDON
        found = self._packs.get((addon, resource))
        if found is None:
            found = self._packs[addon, resource] = self.addon(addon, resource)
        return found

    def frame(self, animation, number):
        addon, (resource, count) = self.hud_entry(animation)
        number = max(0, min(count - 1, number))
        return self.image((animation, addon, number), lambda: cr.sprite_from_pack(self.pack(resource, addon), number))

    def sprite(self, game, number):
        """Sprite `number` of the round's scene, from the add-on the scene is in."""
        addon = self.scene_addon(game)

        def read():
            resource = self.scene_entry(game)['sprites']
            self.__dict__.setdefault('_scene_packs', set()).add((addon, resource))
            return cr.sprite_from_pack(self.pack(resource, addon), number)
        return self.image(('sprite', addon, game.scene, number), read)

    # (what one scene alone uses: its base, sprites and objects, the pictures scaled from them, list pictures)
    SCENE_KEYS = ('base', 'sprite', 'objects')
    ROUND_KEYS = ('scaled', 'list picture', 'list picture scaled')

    def keep_scene(self, game):
        """Only this round's scene's art kept: a scene's base, sprites and sprite pack are tens of MB, and an episode of many
        rounds (User Test's 21) kept every one it had shown (g54, 2026-11-27: resident 510 -> 955 MB over the episode, 420 MB
        swapped). The HUD's pieces stay."""
        current = (self.scene_addon(game), game.scene)
        if self.__dict__.get('_kept_scene') == current:
            return
        self._kept_scene = current
        for key in [k for k in self._images if type(k) is tuple and k and (
                k[0] in self.ROUND_KEYS or (k[0] in self.SCENE_KEYS and tuple(k[1:3]) != current))]:
            del self._images[key]
        packs = self.__dict__.setdefault('_scene_packs', set())
        for key in list(packs):
            self._packs.pop(key, None)
        packs.clear()
        self._scene = self._composed = self._scaled = None

    def font(self, bold, size):
        key = (bold, size)
        if key not in self._fonts:
            from .vector_text import addon_face
            self._fonts[key] = addon_face(self.addon(CHC, ROMIC_BOLD if bold else ROMIC), max(6, size))
        return self._fonts[key]

    def drop_images(self):
        self._images.clear()
        self._packs.clear()
        self.__dict__.pop('_kept_scene', None)
        self.__dict__.pop('_scene_packs', None)
        self._scene = self._composed = self._scaled = None

    def alpha(self, game):
        return None

    # -- geometry -------------------------------------------------------------------------------------------------------------
    def canvas_size(self):
        wide, tall = self.frame_units
        return 768, round(768 * tall / wide)        # (the frame's own shape: 3:4 to 9:21, a little wider on a desktop)

    @property
    def k(self):
        """Canvas pixels a design unit."""
        return self.canvas.get_width() / DESIGN_WIDTH

    # Taller frames (rounds plan R7, the owner's B, 2026-11-21): Classic's HUD, drawn for 800 x 600, would shrink with the
    # width. From 3:4 (Classic's size) to 20:9 and taller it grows: the bottom bar to TALL_BAR times its height (its menu
    # and wheel sockets scaled with it, its middle stretched across what's left of the width), the names and count and
    # the top bar to TALL_TEXT, the Level Summary from Classic's 57.5% of the width to TALL_SUMMARY.
    TALL_BAR, TALL_TEXT, TALL_SUMMARY = 1.45, 1.3, 0.88
    top_pad = 0                            # canvas pixels of the top under a phone's status bar (Desktop._sync_story_scale)

    def tallness(self):
        """0 at 3:4 (or wider) to 1 at 20:9 (or taller)."""
        width, height = self.canvas.get_size()
        return clamp((height / width - 4 / 3) / (20 / 9 - 4 / 3))

    def grown(self, most):
        return 1 + (most - 1) * self.tallness()

    @property
    def kb(self):
        """The bottom bar's pieces (its sockets, the menu, the wheel and orb): canvas pixels a design unit."""
        return self.k * self.grown(self.TALL_BAR)

    @property
    def kt(self):
        """The top bar's height and the HUD's text (the names, the count, the plate, the score)."""
        return self.k * self.grown(self.TALL_TEXT)

    def bar_slices(self):
        """The bottom bar drawn in three: (its menu socket's width, its middle's, its wheel socket's), canvas pixels."""
        left, right = BAR_LEFT * self.kb, BAR_RIGHT * self.kb
        return left, self.canvas.get_width() - left - right, right

    def bar_top(self):
        return self.canvas.get_height() - BOTTOM_BAR * self.kb

    def top_bar_bottom(self):
        """Where the top bar ends: below a phone's status bar, at the grown height."""
        return self.top_pad + TOP_BAR * self.kt

    def design(self, x, y, bottom=False):
        """A design point (from the top bar's top, or the bottom bar's) in canvas pixels. On the bottom bar, a point in a
        socket keeps to its corner and one in the middle stretches with it (bar_slices)."""
        if not bottom:
            return x * self.k, self.top_pad + y * self.kt
        left, middle, _ = self.bar_slices()
        if x < BAR_LEFT:
            px = x * self.kb
        elif x >= DESIGN_WIDTH - BAR_RIGHT:
            px = self.canvas.get_width() - (DESIGN_WIDTH - x) * self.kb
        else:
            px = left + (x - BAR_LEFT) / (DESIGN_WIDTH - BAR_LEFT - BAR_RIGHT) * middle
        return px, self.bar_top() + y * self.kb

    def scaled(self, surface, factor):
        size = (max(1, round(surface.get_width() * factor)), max(1, round(surface.get_height() * factor)))
        key = ('scaled', id(surface), size)
        found = self._images.get(key)
        if found is None:
            found = self._images[key] = pygame.transform.smoothscale(surface, size)
        return found

    def arrow_shown(self, side):
        """Whether the scene goes on that way (-1 left, 1 right): at its edge, that arrow goes (owner, 2026-11-20)."""
        if self.view is None:
            return True
        left, _, width, _ = self.view.source()
        return left > 0.5 if side < 0 else left + width < self.view.scene[0] - 0.5

    def arrows(self):
        """The two edge arrows' rectangles (left, right), at the scene's middle height between the bars. An add-on's own
        arrow (btn_arrow) is drawn OWN_ARROW_BOX across its longer side, its rectangle as wide as it: fitted into the tab's
        narrow box a wide arrow came out a third of Claire Hart's (owner, 2026-12-01: User Test's tiny arrows)."""
        f = self.k * 800 / 768
        w, h = ARROW_SIZE[0] * f, ARROW_SIZE[1] * f
        if self.own_frame('btn_arrow'):
            aw, ah = self.hud('btn_arrow').get_size()
            scale = OWN_ARROW_BOX * f / max(aw, ah, 1)
            w, h = max(w, aw * scale), max(h, ah * scale)
        middle = (self.top_bar_bottom() + self.bar_top()) / 2
        return (pygame.Rect(0, round(middle - h / 2), round(w), round(h)),
                pygame.Rect(round(self.canvas.get_width() - w), round(middle - h / 2), round(w), round(h)))

    def orb_rect(self):
        cx, cy = self.design(*ORB_CENTRE, bottom=True)
        r = ORB_DIAMETER * self.kb / 2
        return pygame.Rect(round(cx - r), round(cy - r), round(2 * r), round(2 * r))

    def segment(self, name):
        """A wheel segment's own picture: chcrounds holds each whole (Classic's 303 x 235 canvas, the segment inside it), and
        SEGMENTS places what it shows."""
        key = ('segment', name)
        found = self._images.get(key)
        if found is None:
            whole = self.hud(name)
            found = self._images[key] = whole.subsurface(whole.get_bounding_rect()).copy()
        return found

    def segment_rects(self):
        out = {}
        for powerup, (name, (x, y)) in SEGMENTS.items():
            piece = self.segment(name)
            w, h = piece.get_width() * SEGMENT_SCALE * self.kb, piece.get_height() * SEGMENT_SCALE * self.kb
            px, py = self.design(x, y, bottom=True)
            out[powerup] = pygame.Rect(round(px), round(py), round(w), round(h))
        return out

    def powerup_rects(self, game):
        """The power-ups' buttons, in the order a controller's X steps through them (Desktop._round_next_powerup)."""
        return list(self.segment_rects().values())

    def label_point(self, slot):
        dx, dy = LABELS[slot]
        return self.design(LIST_CENTRE[0] + dx, LIST_CENTRE[1] - dy, bottom=True)

    def label_room(self, slot):
        """How wide a name may be drawn in `slot`: short of its neighbouring column's middle by half the gap's margin
        either way, and clear of the wheel (the right column) and the menu button (the left). In a tall frame the text
        grows (TALL_TEXT) as the bar's middle narrows (its sockets grow by TALL_BAR), and two long names met; a name
        wider than its room is drawn smaller to fit (owner's audit of every round, 2026-11-25)."""
        key = (self.canvas.get_size(), slot)
        rooms = self.__dict__.setdefault('_rooms', {})
        if key not in rooms:
            xs = sorted({self.label_point(s)[0] for s in range(len(LABELS))})
            x = self.label_point(slot)[0]
            room = min(b - a for a, b in zip(xs, xs[1:])) - 12 * self.k
            if x == xs[-1]:
                wheel = min([self.orb_rect().left] + [rect.left for rect in self.segment_rects().values()])
                room = min(room, 2 * (wheel - 6 * self.k - x))
            if x == xs[0]:
                menu = self.design(*MENU_AT, bottom=True)[0] + self.hud('icn_menu').get_width() * MENU_SCALE * self.kb / 2
                room = min(room, 2 * (x - menu - 6 * self.k))
            rooms[key] = max(40.0, room)
        return rooms[key]

    def label_rect(self, slot):
        x, y = self.label_point(slot)
        half = 80 * self.k * self.bar_slices()[1] / ((DESIGN_WIDTH - BAR_LEFT - BAR_RIGHT) * self.k)   # (its column's)
        return pygame.Rect(round(x - half), round(y - 10 * self.kt), round(2 * half), round(20 * self.kt))

    # -- the scene --------------------------------------------------------------------------------------------------------------
    def scene_picture(self, game):
        """The scene's base with every unfound object's normal sprite on it, in the layout's order (remade on a find)."""
        self.keep_scene(game)
        key = (self.scene_addon(game), game.scene, self.scene_state(game))
        if self._scene != key:
            base = self.base_image(game).copy()
            for index, (normal, _, _) in enumerate(self.objects(game)):
                if normal is None or not self.in_scene(game, index):
                    continue
                number, _, _, left, top = normal
                base.blit(self.sprite(game, number), (left, top))
            cutout = self.hotspot_cutout(game)
            if cutout is not None:
                base.blit(self.sprite(game, cutout[0]), (cutout[3], cutout[4]))
            # Opaque, once a composition (a find): each view scaled from it is then opaque too, and blits without
            # blending (converting each scaled view instead cost 5 ms a pan frame on the g54).
            self._scene, self._composed, self._scaled = key, base.convert(), None
        return self._composed

    def scene_state(self, game):
        """What the composed scene depends on beyond its objects' places: here, how many are found."""
        return len(game.found)

    def in_scene(self, game, index):
        """Whether object `index` is drawn in the scene (Classic's: every object not yet found; of a sequel scene, not
        those inside its close-up: they're drawn at the close-up's scale, for its backing, not the scene's)."""
        return index not in game.found and self.object_kind(game, index) != 'p'     # (shadows_rounds.CLOSE_UP)

    def object_kind(self, game, index):
        """A sequel scene's object's kind (shadows_rounds.KINDS); a Classic scene's are all ordinary."""
        entry = self.scene_entry(game)['objects'][index]
        return entry[1] if len(entry) == 5 else 'o'

    def hotspot_cutout(self, game):
        """A sequel scene's close-up hotspot (its cutout, part of the scene's art), or None."""
        close_up = self.scene_entry(game).get('close_up')
        return close_up['cutout'] if close_up else None

    def draw_scene(self, game):
        picture = self.scene_picture(game)
        size = self.canvas.get_size()
        pads = (self.top_bar_bottom(), size[1] - self.bar_top())     # (a phone's status bar may move the top)
        between = self.scene_between_bars()
        if self.view is None or self.view.scene != picture.get_size() or self.view.canvas != size:
            self.view = RoundView(picture.get_size(), size)
            self.view.pads, self.view.between_bars = pads, between
            self.view.clamp()
        elif between and (self.view.pads != pads or not self.view.between_bars):
            self.view.pads, self.view.between_bars = pads, True
            self.view.clamp()                                   # (its scale follows the bars)
        self.view.pads, self.view.between_bars = pads, between
        view_key = (id(picture), round(self.view.cx), round(self.view.cy), self.view.zoom, size, between and pads)
        if self._scaled is None or self._scaled[0] != view_key:
            left, top, w, h = self.view.source()
            area = pygame.Rect(math.floor(left), math.floor(top), math.ceil(w) + 1, math.ceil(h) + 1).clip(picture.get_rect())
            scaled = pygame.transform.smoothscale(picture.subsurface(area),
                                                  (round(area.width * self.view.scale), round(area.height * self.view.scale)))
            self._scaled = (view_key, scaled, self.view.to_canvas(area.x, area.y))
        _, scaled, at = self._scaled
        left, top = round(at[0]), round(at[1])
        width, height = size
        if between and (left > 0 or top > 0 or left + scaled.get_width() < width or top + scaled.get_height() < height):
            # (between the bars, a frame wider than the scene, 4:3, left bands at its sides: the scene's own blurred,
            # darkened copy fills them and the rows under the bars, as the cutscene cards' does; owner's 4:3 check)
            self.canvas.blit(self.scene_cover(game, picture, size), (0, 0))
            self.canvas.blit(scaled, (left, top))
            return
        gaps = [pygame.Rect(0, 0, width, top)] if top > 0 else []
        if top + scaled.get_height() < height:
            gaps.append(pygame.Rect(0, top + scaled.get_height(), width, height - top - scaled.get_height()))
        if left > 0 or left + scaled.get_width() < width:
            self.canvas.fill((0, 0, 0))                     # (only where the scene leaves the sides: a fill a frame cost
                                                            # 3.4 ms on the g54)
        backdrop = self.backdrop(size) if gaps else None
        for gap in gaps:
            if backdrop is not None:
                self.canvas.blit(backdrop, gap, gap)
            else:
                self.canvas.fill((0, 0, 0), gap)
        self.canvas.blit(scaled, (left, top))

    COVER_SHRINK, COVER_SHADE = 24, (110, 110, 110)

    def scene_cover(self, game, picture, size):
        """The scene blurred (shrunk COVER_SHRINK times, then grown back) and darkened, covering a canvas of `size`; made
        once a scene and size (its finds don't change it enough to matter)."""
        key = (self.scene_addon(game), game.scene, tuple(size))
        if self._cover is None or self._cover[0] != key:
            w, h = picture.get_size()
            k = max(size[0] / w, size[1] / h)
            small = pygame.transform.smoothscale(picture, (max(1, round(w * k / self.COVER_SHRINK)),
                                                           max(1, round(h * k / self.COVER_SHRINK))))
            grown = pygame.transform.smoothscale(small, (max(size[0], round(w * k)), max(size[1], round(h * k))))
            cover = grown.subsurface(((grown.get_width() - size[0]) // 2, (grown.get_height() - size[1]) // 2,
                                      size[0], size[1])).copy()
            cover.fill(self.COVER_SHADE, special_flags=pygame.BLEND_RGB_MULT)
            self._cover = (key, cover)
        return self._cover[1]

    def scene_between_bars(self):
        """Whether the round's add-on fits its scenes between the bars (its spec's rules.scene_between_bars, RoundView)."""
        source = self._hud_source
        if source is None or source == self.ADDON:
            return False
        try:
            return (self.spec(source).get('rules') or {}).get('scene_between_bars') is True
        except (KeyError, ValueError, TypeError):
            return False

    def scene_rect(self, scene_rect):
        """A rectangle of the scene's pixels on the canvas."""
        x, y = self.view.to_canvas(scene_rect[0], scene_rect[1])
        return pygame.Rect(round(x), round(y), round(scene_rect[2] * self.view.scale), round(scene_rect[3] * self.view.scale))

    # -- the frame ------------------------------------------------------------------------------------------------------------
    def draw(self, session):
        now = pygame.time.get_ticks()
        elapsed = 0 if self._ticks is None else max(0, min(250, now - self._ticks))
        self._ticks = now
        self.draw_game(session.engine.claire_round, elapsed)

    def sound_cues(self, game):
        """Queue Classic's sounds for what changed since the last frame."""
        now = dict(found=len(game.found), x5=game.x5_finds, to_find=game.to_find, names=tuple(game.slots), hint=game.hint_target,
                   warp=game.time_warp, lock=bool(game.lock_ms), over=game.over, focus=game.focus_target,
                   locator=game.locator_target)
        was, self._was = self._was, now
        if was is None:
            return
        if now['found'] > was['found']:
            self.sounds.append(SOUND_FIND_X5 if now['x5'] > was['x5'] else SOUND_FIND)
        if any(o != cr.NO_OBJECT and o != before for o, before in zip(now['names'], was['names'])):
            self.sounds.append(SOUND_NAME)
        if now['hint'] != cr.NO_OBJECT and now['hint'] != was['hint']:
            self.sounds.append(SOUND_HINT)
        if (now['focus'] != was['focus'] and now['focus'] != cr.NO_OBJECT) or \
                (now['locator'] != was['locator'] and now['locator'] != cr.NO_OBJECT):
            self.sounds.append(SOUND_FOCUS)
        if now['warp'] and not was['warp']:
            self.sounds.append(SOUND_WARP)
        if now['to_find'] > was['to_find']:
            self.sounds.append(SOUND_HINT)
            self._expanded_at = self.clock
            self.effects.append(['explosion_at', self.clock, self.segment_rects()[cr.CLAIRVOYANCE].center])
        if now['lock'] and not was['lock']:
            self.sounds.append(SOUND_POPUP)
        if now['over'] and not was['over']:
            self.sounds.append(SOUND_CLEARED)

    def sound_resource(self, name):
        return self.spec()['sounds'].get(name)

    def sound_addon(self):
        return self.ADDON

    def draw_game(self, game, elapsed_ms=0):
        self._hud_source = getattr(game, 'source', None)
        self.clock += elapsed_ms
        size = self.canvas_size()
        if self.canvas is None or self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size).convert()
            self._scaled = None
        if self.held and self.view is not None:
            self.view.pan(-self.held * ARROW_SPEED * elapsed_ms / 1000, 0)
            if not self.arrow_shown(self.held):
                self.held = 0                   # (at the edge: its arrow has gone)
        self.start_effects(game)
        self.sound_cues(game)
        self.follow_marks(game)
        self.draw_scene(game)
        self.draw_marks(game)
        self.draw_found(game)
        self.draw_top(game)
        self.draw_bottom(game)
        self.draw_effects(game)
        self.draw_arrows()
        if game.lock_ms:
            self.draw_spam_popup()
        if game.over:
            self.draw_summary(game)
        if self.tutorial is not None:
            self.draw_tutorial(elapsed_ms)

    def rendered(self, font, text, colour):
        """`font`'s rendering of `text` in `colour`, kept (a round's timer, score and names repeat frame after frame; on
        the g54 rendering them each frame cost 2.6 ms). Callers that change it (set_alpha) take a copy."""
        cache = self.__dict__.setdefault('_texts', {})
        key = (id(font), str(text), tuple(colour))
        found = cache.get(key)
        if found is None:
            if len(cache) > 400:
                cache.clear()
            found = cache[key] = font.render(str(text), True, colour)
        return found

    def text(self, text, bold, size, colour, centre, outline=None, scale=None):
        """`size` in design units, at `scale` canvas pixels a unit (the width's, `k`, unless given: kb, kt, a panel's)."""
        font = self.font(bold, round(size * (self.k if scale is None else scale)))
        surface = self.rendered(font, text, colour)
        rect = surface.get_rect(center=(round(centre[0]), round(centre[1])))
        if outline is not None:
            shade = self.rendered(font, text, outline)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                self.canvas.blit(shade, rect.move(dx, dy))
        self.canvas.blit(surface, rect)
        return rect

    STRIP_DARK = 235                       # the faded strip's darkness at the screen's top (0-255)

    def draw_top(self, game):
        """The top bar (Classic's: the combo, the scene's name, the score), its height grown in a taller frame (R7) and below
        a phone's status bar, the strip above it the bar's own colour run up under the status bar and fading darker
        toward the screen's edge (owner, 2026-11-21). The score's star is the bar art's own (the renderer drew a second,
        icn_star, beside it)."""
        k, kt, pad = self.k, self.kt, round(self.top_pad)
        art = self.hud('cmp_UIbar_top')
        width = self.canvas.get_width()
        key = ('top bar', width, round(TOP_BAR * kt), pad)
        drawn = self._images.get(key)
        if drawn is None:
            drawn = pygame.Surface((width, pad + round(TOP_BAR * kt)), pygame.SRCALPHA)
            drawn.fill((0, 0, 0, 0))
            if pad:
                row = art.subsurface((0, 3, art.get_width(), 2))
                drawn.blit(pygame.transform.smoothscale(row, (width, pad)), (0, 0))
                shade = pygame.Surface((width, pad), pygame.SRCALPHA)
                for y in range(pad):
                    shade.fill((0, 0, 0, round(self.STRIP_DARK * (1 - y / pad) ** 0.8)), (0, y, width, 1))
                drawn.blit(shade, (0, 0))
            drawn.blit(pygame.transform.smoothscale(art, (width, round(TOP_BAR * kt))), (0, pad))
            self._images[key] = drawn
        self.canvas.blit(drawn, (0, 0))
        x, y, w, h = COMBO_SLOT
        if game.combo > 0:
            bar = self.hud('ui-top-combobarfrozen' if game.time_warp else 'ui-top-combobar')
            fitted = pygame.transform.smoothscale(bar, (max(1, round(w * k)), max(1, round(h * kt))))
            shown = max(1, round(w * k * game.combo))
            self.canvas.blit(fitted, (round(x * k), round(pad + y * kt)), pygame.Rect(0, 0, shown, fitted.get_height()))
        if game.combo_running:
            self.text(f'Combo x{game.multiplier}', False, COMBO_PX, TEXT, self.design(x + w / 2, y + h / 2), scale=kt)
        self.text(self.spec_name(game), False, NAME_PX, NAME_TEXT, self.design(*NAME_PLATE), scale=kt)
        self.text(str(game.score), False, SCORE_PX, SCORE_TEXT, self.design(*SCORE_AT), scale=kt)
        if self.has_tutorial():                 # (How To Play: a rounds add-on without one has no "?")
            icon = self.help_icon()
            self.canvas.blit(icon, icon.get_rect(center=self.help_rect().center))

    def spec_name(self, game):
        """The scene's name as its plate shows it (the round's own scene name, given by the service; else the folder's)."""
        return getattr(game, 'title', None) or game.scene

    def draw_bottom(self, game):
        kb, kt = self.kb, self.kt
        top = self.bar_top()
        self.canvas.blit(self.bottom_bar(), (0, round(top)))
        grow = 1.0
        if self._expanded_at is not None and self.clock - self._expanded_at < COUNT_EXPAND_MS and not ui_motion.reduced():
            grow = 1 + 0.35 * math.sin(math.pi * (self.clock - self._expanded_at) / COUNT_EXPAND_MS)   # (itemCountExpand)
        self.text(f'{game.found_count}/{game.to_find} Items Found', True, round(COUNT_PX * grow), TEXT if grow == 1.0 else BLUE_DARK,
                  self.design(*FOUND_LINE, bottom=True), scale=kt)
        for slot, obj in enumerate(game.slots):
            if obj == cr.NO_OBJECT:
                continue
            name = display_name(game.names[obj], getattr(game, 'source', None))     # (the sequel's: Classic's casing)
            leaving = next((left for o, left in game.leaving if o == obj), None)
            alpha = 255
            if leaving is not None:
                alpha = FOUND_NAME_ALPHA if leaving >= cr.NAME_HIDE_MS else round(FOUND_NAME_ALPHA * leaving / cr.NAME_HIDE_MS)
            colour = BLUE_TEXT if game.extra[slot] else LIST_TEXT
            if game.locating and obj not in game.found:
                colour = VALUE_TEXT                                                 # (the Psychic Locator's glow)
            if game.focus_target == obj and ((self.clock // 300) % 2 or ui_motion.reduced()):     # (Limited Animations: lit, no blink)
                colour = VALUE_TEXT                                                 # (Focus: its name blinks)
            font = self.font(False, round(LABEL_PX * kt))
            surface = self.rendered(font, name, colour)
            room = self.label_room(slot)
            if surface.get_width() > room:          # (a tall frame's grown text in its narrowed middle: fit, owner 2026-11-25)
                surface = pygame.transform.smoothscale(
                    surface, (round(room), max(1, round(surface.get_height() * room / surface.get_width()))))
            elif alpha != 255:
                surface = surface.copy()            # (the kept rendering stays as it is)
            if alpha != 255:
                surface.set_alpha(alpha)
            x, y = self.label_point(slot)
            self.canvas.blit(surface, surface.get_rect(center=(round(x), round(y))))
        menu = self.scaled(self.hud('icn_menu'), MENU_SCALE * kb)
        self.canvas.blit(menu, menu.get_rect(center=tuple(round(v) for v in self.design(*MENU_AT, bottom=True))))
        self.draw_wheel(game)

    def bottom_bar(self):
        """The bottom bar's art at this frame: its menu and wheel sockets scaled by kb, its middle stretched between them
        (bar_slices; at 3:4 Classic's bar as it is). Made once a size."""
        width = self.canvas.get_width()
        height = round(BOTTOM_BAR * self.kb)
        key = ('bottom bar', width, height)
        found = self._images.get(key)
        if found is None:
            art = self.hud('cmp_UIbar_bottom')
            left, middle, right = self.bar_slices()
            found = pygame.Surface((width, height), pygame.SRCALPHA)
            found.fill((0, 0, 0, 0))
            for x0, x1, at, size in ((0, BAR_LEFT, 0, left), (BAR_LEFT, DESIGN_WIDTH - BAR_RIGHT, left, middle),
                                     (DESIGN_WIDTH - BAR_RIGHT, DESIGN_WIDTH, left + middle, right)):
                piece = art.subsurface((x0, 0, x1 - x0, art.get_height()))
                found.blit(pygame.transform.smoothscale(piece, (max(1, round(at + size) - round(at)), height)),
                           (round(at), 0))
            self._images[key] = found
        return found

    def draw_wheel(self, game):
        k = self.kb
        for powerup, rect in self.segment_rects().items():
            name = SEGMENTS[powerup][0]
            piece = self.scaled(self.segment(name), SEGMENT_SCALE * k)
            usable = game.can_use(powerup)
            if not usable:
                piece = piece.copy()
                piece.fill((110, 110, 110, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.canvas.blit(piece, rect.topleft)
            left = game.uses_left(powerup)
            if left:
                fx, fy = COUNT_AT[powerup]
                self.text(str(left), True, 13, VALUE_TEXT, (rect.x + fx * rect.width, rect.y + fy * rect.height),
                          outline=(60, 40, 0), scale=k)
        orb = self.orb_rect()
        back = self.scaled(self.hud('hint_empty_back'), orb.width / 84)
        self.canvas.blit(back, back.get_rect(center=orb.center))
        count = self.hud_entry('vfx_HintFill')[1][1]
        if game.hint_refill_ms > cr.HINT_FILL_MS:          # (hint_empty: draining)
            fill_frame = round((game.hint_refill_ms - cr.HINT_FILL_MS) / cr.HINT_EMPTY_MS * (count - 1))
        elif game.hint_refill_ms:                          # (hint_full_fill: refilling)
            fill_frame = round((1 - game.hint_refill_ms / cr.HINT_FILL_MS) * (count - 1))
        else:
            fill_frame = count - 1
        fill = self.scaled(self.green_fill(fill_frame), orb.width / 104)
        self.canvas.blit(fill, fill.get_rect(center=orb.center))
        glass = self.scaled(self.hud('hint_glass_reflection'), orb.width / 84)
        self.canvas.blit(glass, glass.get_rect(center=orb.center))
        self.text('HINT', False, HINT_PX, (232, 255, 236) if game.hint_ready else (150, 170, 150),
                  (orb.centerx + HINT_SHIFT[0] * k, orb.centery + HINT_SHIFT[1] * k), outline=(20, 110, 40),
                  scale=k)

    def green_fill(self, number):
        """The orb's fill: vfx_HintFill's frames are pink smoke, which Classic tints green (its orb is green glass, UI-FULL)."""
        key = ('green fill', number)
        found = self._images.get(key)
        if found is None:
            found = self.frame('vfx_HintFill', number).copy()
            found.fill(ORB_TINT, special_flags=pygame.BLEND_RGBA_MULT)
            self._images[key] = found
        return found

    def draw_arrows(self):
        own = self.own_frame('btn_arrow')       # (an add-on's own arrow, pointing left: the right one mirrored)
        for side, rect in enumerate(self.arrows()):
            if not self.arrow_shown(1 if side else -1):
                continue
            if own:
                art = self.hud('btn_arrow')
                w, h = art.get_size()
                scale = min(rect.width / w, rect.height / h) * (1.1 if self.held == (1 if side else -1) else 1)
                key = ('own arrow', self._hud_source, side, round(scale * 1000))
                picture = self._images.get(key)
                if picture is None:
                    picture = pygame.transform.smoothscale(art, (max(1, round(w * scale)), max(1, round(h * scale))))
                    picture = self._images[key] = pygame.transform.flip(picture, True, False) if side else picture
                self.canvas.blit(picture, picture.get_rect(center=rect.center))
                continue
            key = ('arrow', side, rect.size, self.held == (1 if side else -1))
            tab = self._images.get(key)
            if tab is None:
                tab = pygame.Surface(rect.size, pygame.SRCALPHA)
                tab.fill((0, 0, 0, 0))
                active = key[3]
                pygame.draw.rect(tab, (18, 110, 104, 215 if active else 165), tab.get_rect(), border_radius=rect.width // 3)
                pygame.draw.rect(tab, (160, 235, 220, 230), tab.get_rect(), width=3, border_radius=rect.width // 3)
                w, h = rect.size
                tip, back = (w * 0.30, w * 0.62) if side == 0 else (w * 0.70, w * 0.38)
                pygame.draw.lines(tab, (239, 236, 226), False, [(back, h * 0.26), (tip, h * 0.5), (back, h * 0.74)],
                                  max(4, round(w / 7)))
                self._images[key] = tab
            self.canvas.blit(tab, rect.topleft)

    def mark_centre(self, game, obj):
        """Where a mark on object `obj` goes, in the scene's pixels: its normal sprite's middle, moved by its hint offset."""
        normal, found, hint = self.objects(game)[obj]
        sprite = normal or found
        return sprite[3] + sprite[1] / 2 + hint[0], sprite[4] + sprite[2] / 2 - hint[1]

    # -- effects --------------------------------------------------------------------------------------------------------------
    def start_effects(self, game):
        """A new find starts its trail to its name; a new hint, the star's flight from the orb and the orb's explosion."""
        if self._seen_found is None or self._seen_found[0] is not game:
            self._seen_found = (game, len(game.found))
            self.effects.clear()
        for obj in game.found[self._seen_found[1]:]:
            if obj in game.slots:
                slot = game.slots.index(obj)
                start = self.view.to_canvas(*self.found_centre(game, obj)) if self.view else (0, 0)
                self.effects.append(['trail', self.clock, (start, self.label_point(slot))])
        self._seen_found = (game, len(game.found))
        if game.hint_target != cr.NO_OBJECT and game.hint_target != self._marks[0]:
            self.effects.append(['hint', self.clock, game.hint_target])
            self.effects.append(['explosion', self.clock, None])
        self.effects = [e for e in self.effects if self.clock - e[1] < self.effect_length(e)]

    def effect_length(self, effect):
        kind = effect[0]
        if kind == 'trail':
            return TRAIL_MS + TRAIL_SPARKS * TRAIL_SPACING_MS
        if kind in ('explosion', 'explosion_at'):
            return EXPLOSION_MS
        return self.flight_ms(effect)

    def found_centre(self, game, obj):
        _, found, _ = self.objects(game)[obj]
        return found[3] + found[1] / 2, found[4] + found[2] / 2

    def flight_ms(self, effect):
        """The hint star's flight time (hintpowerup: distance / 400 x 1.2 s, in design units)."""
        game_target = effect[2]
        start, end = self.flight_ends(game_target)
        return max(200, round(math.hypot(end[0] - start[0], end[1] - start[1]) / self.k / HINT_SPEED * HINT_TIME * 1000))

    def flight_ends(self, target):
        game = self._seen_found[0]
        return self.orb_rect().center, self.view.to_canvas(*self.mark_centre(game, target))

    def flying(self, target):
        return any(e[0] == 'hint' and e[2] == target for e in self.effects)

    @staticmethod
    def catmull_rom(points, t):
        """A point along a Catmull-Rom curve through `points` (ends doubled), t from 0 to 1."""
        pts = [points[0], *points, points[-1]]
        segments = len(points) - 1
        f = min(segments - 1e-9, max(0.0, t * segments))
        i = int(f)
        u = f - i
        p0, p1, p2, p3 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        return tuple(0.5 * ((2 * p1[n]) + (-p0[n] + p2[n]) * u + (2 * p0[n] - 5 * p1[n] + 4 * p2[n] - p3[n]) * u * u
                            + (-p0[n] + 3 * p1[n] - 3 * p2[n] + p3[n]) * u ** 3) for n in (0, 1))

    def draw_effects(self, game):
        for kind, start, data in self.effects:
            age = self.clock - start
            if kind == 'trail':
                self.draw_trail(age, *data)
            elif kind == 'hint':
                self.draw_flight(age, data)
            elif kind in ('explosion', 'explosion_at'):
                count = self.hud_entry('vfx_explosion')[1][1]
                frame = self.frame('vfx_explosion', min(count - 1, age * count // EXPLOSION_MS))
                frame = self.scaled(frame, self.orb_rect().width / 120)
                self.canvas.blit(frame, frame.get_rect(center=self.orb_rect().center if kind == 'explosion' else data))

    def draw_trail(self, age, start, end):
        side = TRAIL_SIDE if end[0] > start[0] else -TRAIL_SIDE
        middle = (start[0] + side * self.k, start[1] - TRAIL_RISE * self.k)
        points = (start, middle, end)
        for n in range(TRAIL_SPARKS):
            t = (age - n * TRAIL_SPACING_MS) / TRAIL_MS
            if not 0 <= t <= 1:
                continue
            x, y = self.catmull_rom(points, t)
            fade = 1 - n / TRAIL_SPARKS
            radius = max(1, round((6 - 4 * n / TRAIL_SPARKS) * self.k))
            spark = pygame.Surface((radius * 4, radius * 4), pygame.SRCALPHA)
            spark.fill((0, 0, 0, 0))
            pygame.draw.circle(spark, (*TRAIL_COLOUR, round(90 * fade)), (radius * 2, radius * 2), radius * 2)
            pygame.draw.circle(spark, (255, 255, 240, round(230 * fade)), (radius * 2, radius * 2), radius)
            self.canvas.blit(spark, (round(x) - radius * 2, round(y) - radius * 2))
        t = age / TRAIL_MS
        if 0 <= t <= 1:
            count = self.hud_entry('vfx_sparkles')[1][1]
            twinkle = self.scaled(self.frame('vfx_sparkles', (age // 40) % count), 0.5 * self.k)
            x, y = self.catmull_rom(points, t)
            self.canvas.blit(twinkle, twinkle.get_rect(center=(round(x), round(y))))

    def draw_flight(self, age, target):
        """The hint's star on its way: easing out from the orb to the object, its tail behind it."""
        start, end = self.flight_ends(target)
        length = self.flight_ms(['hint', 0, target])
        t = min(1.0, age / length)
        eased = 1 - (1 - t) ** 2
        x, y = start[0] + (end[0] - start[0]) * eased, start[1] + (end[1] - start[1]) * eased
        tails = self.hud_entry('vfx_hint_tail')[1][1]
        tail = self.scaled(self.frame('vfx_hint_tail', min(tails - 1, round(t * (tails - 1)))), 0.6 * self.k)
        angle = math.degrees(math.atan2(-(end[1] - start[1]), end[0] - start[0])) - 90
        tail = pygame.transform.rotate(tail, angle)
        dx, dy = end[0] - start[0], end[1] - start[1]
        norm = math.hypot(dx, dy) or 1
        behind = (x - dx / norm * tail.get_height() * 0.25, y - dy / norm * tail.get_height() * 0.25)
        self.canvas.blit(tail, tail.get_rect(center=(round(behind[0]), round(behind[1]))))
        count = self.hud_entry('vfx_hint_starburst')[1][1]
        star = self.scaled(self.frame('vfx_hint_starburst', (age // 33) % count), (1.0 - 0.3 * eased) * 0.7 * self.k)
        self.canvas.blit(star, star.get_rect(center=(round(x), round(y))))

    def follow_marks(self, game):
        """A new mark (the hint's star, Focus, the Psychic Locator) brings its object into view, the zoom back to 1x as
        Classic's hint resets it (touchTracker.resetZoomLevel): with the scene wider than the frame, it might be off screen."""
        marks = (game.hint_target, game.focus_target, game.locator_target)
        if self.view is not None and marks != self._marks:
            for new, old in zip(marks, self._marks):
                if new != cr.NO_OBJECT and new != old:
                    self.view.zoom = 1.0
                    self.view.centre_on(*self.mark_centre(game, new))
                    self._scaled = None
        self._marks = marks

    def draw_marks(self, game):
        """The hint's star, Focus's spotlight and the Psychic Locator's marker on their objects."""
        if game.focus_target != cr.NO_OBJECT:
            centre = self.view.to_canvas(*self.mark_centre(game, game.focus_target))
            dark = pygame.Surface(self.canvas.get_size(), pygame.SRCALPHA)
            dark.fill((0, 0, 0, 150))
            pygame.draw.circle(dark, (0, 0, 0, 0), (round(centre[0]), round(centre[1])), round(110 * self.k))
            self.canvas.blit(dark, (0, 0))
        for target in (game.hint_target, game.locator_target):
            if target == cr.NO_OBJECT or (target == game.hint_target and self.flying(target)):
                continue
            centre = self.view.to_canvas(*self.mark_centre(game, target))
            count = self.hud_entry('vfx_hint_starburst')[1][1]
            star = self.frame('vfx_hint_starburst', 0 if ui_motion.reduced() else (self.clock // 33) % count)
            star = self.scaled(star, 0.7 * self.k)
            self.canvas.blit(star, star.get_rect(center=(round(centre[0]), round(centre[1]))))

    def draw_found(self, game):
        """A found object's found sprite pops up where it was (objectClicked: 0.83 s), then is gone."""
        objects = self.objects(game)
        for obj, left in game.leaving:
            age = cr.FOUND_MS + cr.NAME_HIDE_MS - left
            if age >= cr.FOUND_MS:
                continue
            _, found, _ = objects[obj]
            number, w, h, x, y = found
            t = age / cr.FOUND_MS
            grow = 1. if ui_motion.reduced() else 1 + (FOUND_POP - 1) * math.sin(math.pi * min(1, t * 1.5))
            picture = self.sprite(game, number)
            size = (max(1, round(w * self.view.scale * grow)), max(1, round(h * self.view.scale * grow)))
            shown = pygame.transform.smoothscale(picture, size)
            shown.set_alpha(round(255 * clamp(2 - 2 * t)))
            cx, cy = self.view.to_canvas(x + w / 2, y + h / 2)
            self.canvas.blit(shown, shown.get_rect(center=(round(cx), round(cy))))

    @property
    def ku(self):
        """The centred panels' (the Level Summary's, "Clicking Too Fast"'s) canvas pixels a design unit: the width's at 3:4
        (the summary 460 of Classic's 800), growing to TALL_SUMMARY of the width at 20:9 (R7)."""
        share = 460 / DESIGN_WIDTH
        return self.canvas.get_width() * (share + (self.TALL_SUMMARY - share) * self.tallness()) / 460

    def draw_spam_popup(self):
        u = self.ku
        panel = self.scaled(self.hud('panel_background'), 0.62 * u)
        rect = panel.get_rect(center=(self.canvas.get_width() // 2, self.canvas.get_height() // 2))
        self.canvas.blit(panel, rect)
        kind = pygame.input_kind()
        self.text(addon_help.fill('{Tapping|Clicking|Pressing} Too Fast', kind), True, 24, TEXT, (rect.centerx, rect.y + 24 * u), scale=u)
        self.text("Claire can't focus with all", False, 19, LIST_TEXT, (rect.centerx, rect.centery), scale=u)
        self.text(addon_help.fill('those {taps} happening!', kind), False, 19, LIST_TEXT, (rect.centerx, rect.centery + 26 * u), scale=u)

    def summary_rects(self):
        panel = self.hud('panel_summary')
        u = self.ku
        scale = 460 / 372 * u
        size = (round(panel.get_width() * scale), round(panel.get_height() * scale))
        rect = pygame.Rect(0, 0, *size)
        rect.center = (self.canvas.get_width() // 2, round(self.canvas.get_height() * 0.45))
        button = pygame.Rect(0, 0, round(210 * u), round(57 * u))
        button.center = (rect.centerx, round(rect.bottom - 32 * u * 460 / 372))
        return rect, scale, button

    def draw_summary(self, game):
        rect, scale, button = self.summary_rects()
        shade = pygame.Surface(self.canvas.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 90))
        self.canvas.blit(shade, (0, 0))
        self.canvas.blit(self.scaled(self.hud('panel_summary'), scale), rect)
        s = self.summary_values(game)
        u = rect.width / 460                                  # chc_07's panel, 460 wide in its 800 x 600
        self.text('Level Summary', True, 27, TEXT, (rect.centerx, rect.y + 28 * u), scale=u)
        self.text('Your Performance', False, 19, LIST_TEXT, (rect.centerx, rect.y + 84 * u), scale=u)
        star = self.hud('STAR')
        size = round(40 * u)
        whole = self.scaled(star, size / star.get_width())
        dim = whole.copy()
        dim.fill((60, 60, 60, 160), special_flags=pygame.BLEND_RGBA_MULT)
        for i in range(5):
            centre = (round(rect.centerx + (i - 2) * 54 * u), round(rect.y + 128 * u))
            box = whole.get_rect(center=centre)
            self.canvas.blit(dim, box)
            filled = clamp(s['half_stars'] / 2 - i)
            if filled > 0:
                self.canvas.blit(whole, box, pygame.Rect(0, 0, round(box.width * filled), box.height))
        rows = (('Level Score', s['score'], 178), ('Time Bonus', s['time_bonus'], 212), ('Skill Bonus', s['skill_bonus'], 246),
                ('Total Score', s['total'], 306))
        for label, value, y in rows:
            self.text(label, False, 19, LIST_TEXT, (rect.x + 150 * u, rect.y + y * u), scale=u)
            self.text(str(value), True, 19, VALUE_TEXT, (rect.x + 350 * u, rect.y + y * u), scale=u)
        pygame.draw.line(self.canvas, (90, 220, 200), (rect.x + 22 * u, rect.y + 278 * u), (rect.right - 22 * u, rect.y + 278 * u),
                         max(1, round(2 * u)))
        pill = self.image(('chc', PILL_PRESSED if self.pressed == 'continue' else PILL),
                          lambda: self.addon(CHC, PILL_PRESSED if self.pressed == 'continue' else PILL))
        self.canvas.blit(pygame.transform.smoothscale(pill, button.size), button)
        self.text('Continue', True, 24, (255, 251, 236), button.center, outline=(20, 70, 30), scale=u)

    def summary_values(self, game):
        return game.summary()

    # -- input ----------------------------------------------------------------------------------------------------------------
    # -- How To Play ----------------------------------------------------------------------------------------------------------
    def has_tutorial(self):
        """Whether How To Play's "?" shows: the round's own game's tutorial only (chcrounds revision 3 on, ch2rounds 2 on).
        An add-on's rounds never borrow this screen's add-on's (owner, 2026-12-01: User Test's rounds showed Secret in the
        Shadows' How To Play), as its fonts or sounds may be borrowed."""
        source = getattr(self, '_hud_source', None)
        try:
            if source is not None and source != self.ADDON:
                return bool(self.spec(source).get('tutorial'))
            return bool(self.own_part('tutorial')[1])
        except (ValueError, KeyError):
            return False

    def open_tutorial(self):
        if self.has_tutorial():
            self.tutorial = dict(page=0, start=self.clock)
            self.sounds.append(SOUND_BUTTON)

    @staticmethod
    def tutorial_text(page):
        """A How To Play page's text in the words of the input in use (addon_help's token: tap / click / pick; chcrounds
        revision 4 on, ROADMAP 3.72)."""
        return addon_help.fill(page['text'], pygame.input_kind())

    def tutorial_tap(self):
        """A tap on How To Play: it finishes the line, else turns the page; after the last, it closes."""
        if self.tutorial is None:
            return
        pages = self.own_part('tutorial')[1]['pages']
        text = self.tutorial_text(pages[self.tutorial['page']])
        typed = 10 ** 6 if ui_motion.reduced() else (self.clock - self.tutorial['start']) * TYPE_RATE / 1000
        if typed < len(text):
            self.tutorial['start'] = self.clock - len(text) * 1000 / TYPE_RATE - 1
            return
        if self.tutorial['page'] + 1 >= len(pages):
            self.tutorial = None
            return
        self.tutorial['page'] += 1
        self.tutorial['start'] = self.clock

    def wrapped(self, text, font, size, width):
        """`text`'s lines within `width` pixels."""
        lines, line = [], ''
        for word in str(text).split():
            trial = f'{line} {word}'.strip()
            if line and font.size(trial)[0] > width:
                lines.append(line)
                line = word
            else:
                line = trial
        if line:
            lines.append(line)
        return lines

    def help_rect(self):
        """The "?"'s tap area: the top bar's right socket (Classic's gear's)."""
        cx, cy = self.design(*HELP_AT)
        r = 0.9 * HELP_HEIGHT * self.kt
        return pygame.Rect(round(cx - r), round(cy - r), round(2 * r), round(2 * r))

    def help_icon(self):
        """icn_HowToPlay's "?" at the top bar's icon size, in the name plate's brown (our bar's end is cream there)."""
        height = max(1, round(HELP_HEIGHT * self.kt))
        key = ('help icon', height)
        found = self._images.get(key)
        if found is None:
            art = self.hud('icn_HowToPlay')
            glyph = art.subsurface(art.get_bounding_rect()).copy()
            glyph.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            glyph.fill((*NAME_TEXT, 0), special_flags=pygame.BLEND_RGBA_ADD)
            width = max(1, round(glyph.get_width() * height / max(1, glyph.get_height())))
            found = self._images[key] = pygame.transform.smoothscale(glyph, (width, height))
        return found

    def tutorial_lit(self, names):
        """The canvas rectangles of the round screen's parts a page tells of: `list` (the six names), `count`, `combo`,
        `score`, `scene` (between the bars), `hint` (the orb), and the wheel's power-ups by name (claire_rounds')."""
        k, kt = self.k, self.kt
        out = []
        for name in names:
            if name == 'list':
                rects = [self.label_rect(slot) for slot in range(len(LABELS))]
                out.append(rects[0].unionall(rects[1:]))
            elif name == 'count':
                x, y = self.design(*FOUND_LINE, bottom=True)
                out.append(pygame.Rect(round(x - 110 * kt), round(y - 13 * kt), round(220 * kt), round(26 * kt)))
            elif name == 'combo':
                x, y, w, h = COMBO_SLOT
                out.append(pygame.Rect(round(x * k), round(self.top_pad + y * kt), round(w * k), round(h * kt)))
            elif name == 'score':
                x, y = self.design(*SCORE_AT)
                out.append(pygame.Rect(round(x - 110 * k), round(y - 15 * kt), round(220 * k), round(30 * kt)))
            elif name == 'scene':
                top = self.top_bar_bottom()
                out.append(pygame.Rect(0, round(top), self.canvas.get_width(), round(self.bar_top() - top)))
            elif name == 'hint':
                out.append(self.orb_rect())
            else:
                rect = self.segment_rects().get(name)
                if rect is not None:
                    out.append(rect)
        return out

    def draw_tutorial(self, elapsed_ms=0):
        """How To Play's page over the round screen (its look: the constants above)."""
        _, spec = self.own_part('tutorial')
        page = spec['pages'][self.tutorial['page']]
        k = self.k
        width, height = self.canvas.get_size()
        # The screen dimmed but for the page's parts, each edged in gold.
        lit = [rect.inflate(round(8 * k), round(8 * k)) for rect in self.tutorial_lit(page.get('lit') or ())]
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, TUTORIAL_DIM))
        for rect in lit:
            pygame.draw.rect(shade, (0, 0, 0, 0), rect, border_radius=round(10 * k))
        self.canvas.blit(shade, (0, 0))
        for rect in lit:
            pygame.draw.rect(self.canvas, TUTORIAL_LIGHT, rect, width=max(2, round(3 * k)), border_radius=round(10 * k))
        # The narration box, its lines wrapped around the ring, above the bottom bar (the bars' parts stay in sight).
        skin = self.dialogue_skin()
        c = self.story_unit()
        t = NARRATION_TEXT
        font, lift = self.tutorial_font(c)
        lines, insets = self.ring_wrapped(self.tutorial_text(page), font, c)
        box_height = t['top'] + (len(lines) - 1) * t['line'] + t['cap'] + t['bottom']
        box = pygame.Rect(0, 0, round(NARRATION_BOX * c), round(box_height * c))
        box.midbottom = (width // 2, round(self.bar_top() - 10 * self.kb - PILL_SIZE[1] / 2 * c))
        self.draw_box(skin, box, c)
        ring = self.narration_ring(c)
        centre = (box.x + NARRATION_RING_AT[0] * c, box.y + NARRATION_RING_AT[1] * c)
        self.canvas.blit(ring, ring.get_rect(center=(round(centre[0]), round(centre[1]))))
        colour = tuple(skin.get('text') or TUTORIAL_TEXT)
        typed = 10 ** 6 if ui_motion.reduced() else int((self.clock - self.tutorial['start']) * TYPE_RATE / 1000)   # (Limited Animations: typed at once)
        for n, (line, inset) in enumerate(zip(lines, insets)):
            shown = line[:max(0, typed)]
            typed -= len(line) + 1
            if shown:
                top = box.y + (t['top'] + n * t['line']) * c - lift
                self.canvas.blit(self.rendered(font, shown, colour), (round(box.x + inset * c), round(top)))
        self.draw_pill(skin, box, c)

    def story_unit(self):
        """Canvas pixels a CoD unit, as the story's dialogue has them in this frame: the width over the story's 384 units at
        3:4 and taller; in a wider (4:3) frame, a 3:4 slice's, 1.35 times larger (4:3 Layout)."""
        width, height = self.canvas.get_size()
        if width * 4 <= height * 3 + 1:
            return width / COD_WIDTH
        return height * 3 / 4 / COD_WIDTH * WIDE_DIALOGUE

    def tutorial_font(self, c):
        """Romic Bold at the narration's cap height (NARRATION_TEXT cap units at `c` pixels a unit), and how far above its
        caps' top its rendering starts."""
        key = ('tutorial font', round(c * 1000))
        found = self.__dict__.setdefault('_tutorial_fonts', {}).get(key)
        if found is None:
            probe = self.font(True, 100)
            cap = (probe.metrics('H')[0] or (0, 0, 0, 70))[3]
            font = self.font(True, max(6, round(100 * NARRATION_TEXT['cap'] * c / max(1, cap))))
            found = self._tutorial_fonts[key] = (font, font.get_ascent() - (font.metrics('H')[0] or (0, 0, 0, 0))[3])
        return found

    def ring_wrapped(self, text, font, c):
        """`text`'s lines in the narration box, each line's left inset (units) clearing the narrator's ring as the cases'
        narration does (dialogue.skin_ring_insets: the line's ink, caps to descenders, kept SKIN_RING_CLEAR off it)."""
        t = NARRATION_TEXT
        radius = SKIN_RING_RADIUS * SKIN_NARRATION_RING
        cx, cy = NARRATION_RING_AT

        def inset(row):
            top = t['top'] + row * t['line'] - 2
            bottom = top + t['cap'] + 6
            dy = 0 if top <= cy <= bottom else min(abs(top - cy), abs(bottom - cy))
            if dy >= radius:
                return t['left']
            return max(t['left'], cx + math.sqrt(radius ** 2 - dy ** 2) + SKIN_RING_CLEAR)
        lines, insets, line = [], [], ''
        for word in str(text).split():
            room = (NARRATION_BOX - inset(len(lines)) - t['right']) * c
            trial = f'{line} {word}'.strip()
            if line and font.size(trial)[0] > room:
                lines.append(line)
                insets.append(inset(len(lines) - 1))
                line = word
            else:
                line = trial
        if line or not lines:
            lines.append(line)
            insets.append(inset(len(lines) - 1))
        return lines, insets

    def narration_ring(self, c):
        """The narrator's ring as the cases draw it (desktop_dialogue._portrait_parts at SKIN_NARRATION_RING): chc's ring
        and disc, Claire's Normal look (2x art) over them, its bottom on the disc's, kept within the disc below the middle
        and the ring above it."""
        f = c * SKIN_NARRATION_RING
        size = max(2, round(RING_UNITS * f))
        key = ('tutorial ring', size)
        found = self._images.get(key)
        if found is not None:
            return found
        skin = self.dialogue_skin()
        found = pygame.Surface((size, size), pygame.SRCALPHA)
        found.fill((0, 0, 0, 0))
        middle = size / 2
        disc = max(2, round(DISC_UNITS * f))
        try:
            ring = self.image(('tutorial', CHC, 'ring'), lambda: self.addon(CHC, skin['ring']))
            found.blit(pygame.transform.smoothscale(ring, (size, size)), (0, 0))
            art = self.image(('tutorial', CHC, 'disc'), lambda: self.addon(CHC, skin['disc']))
            found.blit(pygame.transform.smoothscale(art, (disc, disc)), (round(middle - disc / 2),) * 2)
        except (KeyError, ValueError, TypeError):
            pygame.draw.circle(found, (30, 90, 80, 255), (round(middle),) * 2, round(middle))
            pygame.draw.circle(found, (230, 235, 210, 255), (round(middle),) * 2, round(disc / 2))
        try:
            look = self.chc_spec()['pictures'][CLAIRE_LOOK][-1]
            face = self.image(('tutorial', CHC, 'claire'), lambda: self.addon(CHC, look))
        except (KeyError, IndexError, ValueError, TypeError):
            face = None
        if face is not None:
            w, h = round(PORTRAIT_UNITS[0] * f), round(PORTRAIT_UNITS[1] * f)
            scaled = pygame.transform.smoothscale(face, (w, h))
            shown = scaled.subsurface((0, 0, w, max(1, h - round(PORTRAIT_CROP * f)))).copy()
            placed = pygame.Surface((size, size), pygame.SRCALPHA)
            placed.fill((0, 0, 0, 0))
            placed.blit(shown, shown.get_rect(midbottom=(round(middle), round(middle + disc / 2))))
            mask = pygame.Surface((size, size), pygame.SRCALPHA)
            mask.fill((255, 255, 255, 0))
            pygame.draw.circle(mask, (255, 255, 255, 255), (round(middle),) * 2, round(middle))
            mask.fill((255, 255, 255, 0), (0, round(middle), size, size))
            pygame.draw.circle(mask, (255, 255, 255, 255), (round(middle),) * 2, round(disc / 2))
            placed.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            found.blit(placed, (0, 0))
        self._images[key] = found
        return found

    def draw_pill(self, skin, box, c):
        """The Continue pill (chc's Play Now button, as the cases' Continue) on the box's bottom edge at its right."""
        w, h = round(PILL_SIZE[0] * c), round(PILL_SIZE[1] * c)
        key = ('tutorial pill', w, h)
        found = self._images.get(key)
        if found is None:
            found = pygame.Surface((w, h), pygame.SRCALPHA)
            found.fill((0, 0, 0, 0))
            try:
                art = self.image(('tutorial', CHC, 'pill'), lambda: self.addon(CHC, (skin.get('pill') or [PILL])[0]))
                found.blit(pygame.transform.smoothscale(art, (w, h)), (0, 0))
            except (ValueError, TypeError):
                pygame.draw.rect(found, (40, 140, 60, 255), found.get_rect(), border_radius=h // 2)
            font = self.font(True, max(6, round(h * 0.62)))
            label = self.rendered(font, 'Continue', (255, 255, 255))
            shade = self.rendered(font, 'Continue', PILL_OUTLINE)
            at = label.get_rect(center=(w // 2, h // 2))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
                found.blit(shade, at.move(dx, dy))
            found.blit(label, at)
            self._images[key] = found
        rect = found.get_rect(midright=(round(box.right - PILL_RIGHT * c), box.bottom))
        self.canvas.blit(found, rect)

    def dialogue_skin(self):
        """chc's Claire Hart Dialogue spec (its narrator box, ring, disc, pill and text colour), or {} without it."""
        found = self.__dict__.get('_dialogue_skin')
        if found is None:
            try:
                found = json.loads(self.addon(CHC, DIALOGUE_SKIN))
            except (ValueError, TypeError):
                found = {}
            self._dialogue_skin = found
        return found

    def chc_spec(self):
        """chc's spec (its looks' pictures), or {} without it."""
        found = self.__dict__.get('_chc_spec')
        if found is None:
            try:
                found = json.loads(self.addon(CHC, CHC_SPEC))
            except (ValueError, TypeError):
                found = {}
            self._chc_spec = found
        return found

    def draw_box(self, skin, rect, c):
        """chc's narrator box over `rect` (a 9-patch: its corners kept at the skin's density, `c` pixels a unit); a plain
        cream box without it."""
        key = ('tutorial box', rect.size, round(c * 1000))
        found = self._images.get(key)
        if found is None:
            narrator = skin.get('narrator')
            found = pygame.Surface(rect.size, pygame.SRCALPHA)
            found.fill((0, 0, 0, 0))
            if narrator:
                art = self.image(('tutorial', CHC, 'narrator'), lambda: self.addon(CHC, narrator['picture']))
                w, h = art.get_size()
                cut = narrator['slice']
                ends = [min(round(n * c / skin.get('density', 4)), d // 2)
                        for n, d in zip(cut, (rect.width, rect.height, rect.width, rect.height))]
                xs, ys = (0, cut[0], w - cut[2], w), (0, cut[1], h - cut[3], h)
                dxs = (0, ends[0], rect.width - ends[2], rect.width)
                dys = (0, ends[1], rect.height - ends[3], rect.height)
                for i in range(3):
                    for j in range(3):
                        sw, sh = xs[i + 1] - xs[i], ys[j + 1] - ys[j]
                        dw, dh = dxs[i + 1] - dxs[i], dys[j + 1] - dys[j]
                        if sw > 0 and sh > 0 and dw > 0 and dh > 0:
                            part = art.subsurface((xs[i], ys[j], sw, sh))
                            found.blit(pygame.transform.smoothscale(part, (dw, dh)), (dxs[i], dys[j]))
            else:
                pygame.draw.rect(found, (239, 236, 226, 255), found.get_rect(), border_radius=round(8 * c))
            self._images[key] = found
        self.canvas.blit(found, rect.topleft)

    def objects_at(self, game, x, y):
        """The objects whose normal sprites a tap at canvas (x, y) hits (claire_rounds.pixel_hit), topmost first."""
        sx, sy = self.view.to_scene(x, y)
        objects = self.objects(game)
        hits = []
        for index in reversed(range(len(objects))):
            if objects[index][0] is None or not self.in_scene(game, index):
                continue
            number, w, h, left, top = objects[index][0]
            if not (left <= sx < left + w and top <= sy < top + h):
                continue
            sprite = self.sprite(game, number)
            if cr.pixel_hit(lambda px, py: sprite.get_at((px, py))[3], w, h, sx - left, sy - top):
                hits.append(index)
        return hits

    def hit(self, game, x, y):
        """What a tap at canvas (x, y) means: ('tutorial',), ('continue',), ('help',), ('hint',), ('powerup', name),
        ('label', slot), ('arrow', -1|1), ('menu',), ('scene', [objects]) or None (the HUD's bare art)."""
        if self.tutorial is not None:
            return ('tutorial',)
        if game.over:
            _, _, button = self.summary_rects()
            return ('continue',) if button.collidepoint(x, y) else None
        for side, rect in zip((-1, 1), self.arrows()):
            if rect.collidepoint(x, y) and self.arrow_shown(side):
                return ('arrow', side)
        if y >= self.bar_top() + 20 * self.kb or y < self.top_bar_bottom():
            if self.help_rect().collidepoint(x, y) and self.has_tutorial():
                return ('help',)
            if self.orb_rect().collidepoint(x, y):
                return ('hint',)
            for powerup, rect in self.segment_rects().items():
                if rect.collidepoint(x, y):
                    return ('powerup', powerup)
            for slot in range(len(game.slots)):
                if self.label_rect(slot).collidepoint(x, y):
                    return ('label', slot)
            menu = self.design(*MENU_AT, bottom=True)
            if math.hypot(x - menu[0], y - menu[1]) < 40 * self.kb:
                return ('menu',)
            return None
        return ('scene', self.objects_at(game, x, y))
