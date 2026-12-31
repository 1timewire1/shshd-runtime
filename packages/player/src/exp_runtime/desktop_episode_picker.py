"""The iOS HD episode picker (`SHSMTXMenu`): rows of episode tiles over the main-menu photo.

Decompiled (`reloadContents_VT`, `addVTRow:withWidth:addDivider:`, `MTXEpisodeViewController`, `MTXEpisodeButton`,
`showResumePopup:`) and measured on the owner's photos (`reference/screenshots/main menu`, IMG_0154 and IMG_0244).
Everything is in frame points (768 x 1024); the canvas is drawn at twice that.

* Rows are horizontal scroll views 320 points tall, the first at y 0, one per catalog category, stacked in a
  vertical scroll view; the tiles are 216 x 290 at x = 20 + 236 i, y = row + 15, each with a drop shadow, its
  caption drawn over the top-left corner (ArialRoundedMTBold 24, white, dark outline and shadow), and a 4-point
  divider (`VT_divider.png`) at the row's bottom.
* An episode with a save is cut in two by a zigzag: the top is its preview under mask resource 14 (216 x 160), the
  bottom its saved-game screenshot under mask 13 (216 x 136, bottom-aligned), the screenshot sitting 50 points below
  the tile's top; the masks hide where they are 255. Either half opens the resume popup.
* The popup dims the screen and centers `popupBackground.png` (502 x 444): "New Game" over the preview at card
  (22, 44), "Continue" over the screenshot at (260, 44), and a blue back button at (22, 359). It and the alerts zoom
  in from the centre as the HD menus' windows do (`pause_scale`, 400 ms) while the dim fades in: this fork's choice
  (owner, 2026-10-21), not measured on the iPad.
* The bottom bar is a blue arrow button (layout 70/71 with pack 32 frame 12) at (97, 965) and an orange "Restore"
  button (layout 72/73) mirrored at 768 - 97 - 156; Restore shows the app's "Restore Not Necessary" message.
* The backdrop is the main menu's: wood (resource 6), photo (9), ribbon (8) and title (7), art 640 wide shown at
  768 (x1.2).

Not verified against a photo: the backdrop's exact placement, the sepia "not owned" and download-badge tile states
(nothing here is unowned), scroll inertia, and the standard-edition marker, which is this player's own addition.

Two further additions, neither measured against a reference photo: the backdrop is dimmed behind the rows (the app
appears to darken the main menu it is drawn over, going by the owner's own screenshots, but the exact shade is a
guess -- `BACKDROP_DIM_ALPHA`); and each row's catalog category is captioned in the otherwise-empty gutter above its
tiles, which is this player's own addition with no native equivalent to measure.
"""
from collections import OrderedDict
from functools import lru_cache
from io import BytesIO

from . import graphics as pygame
from . import dark_mode
from . import menu_text
from .dark_mode import shade

from . import momentum
from . import motion as ui_motion

DELETE_SAVE_LABEL = 'Delete'        # the popup's Delete Save button
LOAD_SAVE_LABEL = 'Load Save'       # ...and, with a game saved by Save Progress, its Load (F6; owner, 2026-11-29)
ROUNDS_WIDTH = 190                  # the info card's Mini-Games button
LOAD_SAVE_WIDTH = 130               # (narrower than the others, so the three fit the card's foot)
from .desktop_pause import PAUSE_OPEN_MS, pause_scale
from .graphics import faded
from .episode_picker import EpisodeInfo, PREVIEWS_KEPT
from .episode_thumbnails import BUNDLE
from .hd_layout import HdLayouts
from .hd_ui import HdUi
from .desktop_rounds_card import RoundsCard

from .hd_scale import S

BACKGROUND_PREVIEWS = S == 1          # a phone's tiles load behind the scene (EpisodePicker.preview_soon)
FRAME = (768, 1024)
ROW_HEIGHT = 320
TILE = (216, 290)
TILE_X, TILE_STEP, TILE_Y = 20, 236, 15
# HD resources 14 (216 x 160) and 13 (216 x 136) are image masks, CGImageMask style: a sample of 0 shows the picture and
# 255 hides it, and the hidden triangles are a zigzag along the bottom of 14 and the top of 13. The top half is the
# preview under 14, the bottom half the screenshot under 13, bottom-aligned; the black tile behind shows through
# where the two zigzags leave a gap.
TOP_MASK, BOTTOM_MASK = 14, 13
BOTTOM_MASK_TOP = TILE[1] - 136
SHOT_OFFSET = 50                            # the saved screenshot sits this far below the tile's top (measured)
BUTTON_SIZE = (156, 58)
BUTTON_Y, BACK_X = 965, 97
CARD = (502, 444)
CARD_TOP_LEFT = ((FRAME[0] - CARD[0]) // 2, (FRAME[1] - CARD[1]) // 2)
BLUE = (41, 104, 221)
SCALE_ART = FRAME[0] / 640                  # the backdrop art is 640 wide
STRING_NEW_GAME, STRING_BACK, STRING_CONTINUE, STRING_RESTORE = 19, 22, 26, 197
STRING_RESTORE_TITLE, STRING_RESTORE_TEXT = 191, 192
DRAG_THRESHOLD = 10
SCROLL_STEP = 80
BACKDROP_DIM_ALPHA = 90       # unverified guess (see module docstring); the popup/alert dim to 140 on top of this
DIM_ALPHA = 140
ROW_LABEL_POINTS = 14         # unverified (see module docstring); drawn in the row's empty top gutter, TILE_Y tall
# The episode info button and card (this fork; no native screen). In the lists it is the play / pause icon with an
# "i"; on a tile it is the SD mark's dark plate (owner, 2026-10-15) holding an "i" in a ring, where that mark sits.
# The card is the alert's, its text fitted between the title and the OK button.
INFO_ICON = 34
INFO_PLATE = (34, 26)         # the SD plate's width; a little taller, for the ring
MARK_COLOR = (235, 238, 245)  # the SD mark's text
MARK_TINT = .35               # a legacy game's tag colour, this much toward white to read on the dark plate
INFO_TITLE_POINTS, INFO_META_POINTS = 26, 18
INFO_TEXT_POINTS = (20, 19, 18, 17, 16, 15)


def rgba_from_alpha(alpha, size):
    data = bytearray(4 * len(alpha))
    data[0::4] = data[1::4] = data[2::4] = b'\xff' * len(alpha)
    data[3::4] = alpha
    return pygame.image.frombytes(bytes(data), size, 'RGBA').convert_alpha()


class HdEpisodePicker(HdUi):
    hd_layer = True
    # C4 (trophy_icon.py): the ids with their best-score trophy, those that can earn one, and Extras' Show Trophies
    favorites = frozenset()             # ROADMAP 3.84: the starred ids (Application.favorite_ids)
    trophies = frozenset()
    eligible = frozenset()
    show_trophies = 'earned'
    # Style, overridable by a game that keeps this screen in its own dress (desktop_cod_episodes.py).
    TEXT_COLOR = shade(BLUE, dark_mode.TITLE)                                   # the popup's labels and the alert's text
    FOCUS_TEXT_COLOR = (213, 138, 58)                   # the keyboard's choice in the popup: SHS HD's orange accent
    # The list's play / pause icon colours (desktop_episode_list_hd.py), shared by the info button.
    ICON_RING_COLOR = (60, 157, 255)
    PLAY_COLOR = PAUSE_COLOR = shade((10, 133, 255), (150, 202, 255))
    ICON_MIDDLE = shade((255, 255, 255, 235), (*dark_mode.ICON_FACE, 235))     # a play / info button's middle
    RING_ALPHA, PLAY_ALPHA, PAUSE_ALPHA = 140, 220, 220
    NEW_GAME, CONTINUE, RESTORE = STRING_NEW_GAME, STRING_CONTINUE, STRING_RESTORE
    RESTORE_TITLE, RESTORE_TEXT = STRING_RESTORE_TITLE, STRING_RESTORE_TEXT

    # shshd-runtime (General's Aspect Ratio, owner 2026-11-12): drawn at the menu frame's height (Application.menu_frame,
    # set by the application when `grows`): the rows have that much more room, so more of them show; the bottom bar
    # keeps HD's distance from the frame's bottom; the popup and alerts are centred; the backdrop is the main menu's
    # taller layout (HdUi.main_layout). HD's 1024 at 3:4.
    grows = True
    height = FRAME[1]
    top_pad = 0             # points at the top the rows start below (a phone's status bar over a taller frame's top)
    bottom_pad = 0          # ...and at the bottom the buttons keep above (its navigation or gesture bar: owner, 2026-11-12)

    @property
    def extra(self):
        return self.height - FRAME[1]

    BAR_GAP = 8             # points kept besides between the buttons and that bar (as the story's gear has)

    @property
    def button_y(self):
        return BUTTON_Y + self.extra - (self.bottom_pad + self.BAR_GAP if self.bottom_pad else 0)

    @property
    def card_top_left(self):
        return CARD_TOP_LEFT[0], CARD_TOP_LEFT[1] + self.extra // 2

    # A 4:3 game's grid at 4:3 (owner, 2026-11-28; reference/C25_43_MENUS_PLAN.md): frame_shape.WIDE_MENU across, its rows
    # taking more tiles (Application.ensure_picker), centred; its popups and notices keep HD's 3:4 frame in the middle.
    width = FRAME[0]

    @property
    def frame_rect(self):
        return pygame.Rect(0, 0, self.width, self.height)

    @property
    def tile_x(self):
        """The first tile's left: HD's, or on a wider grid the rows' widest run of tiles centred."""
        if self.width <= FRAME[0]:
            return TILE_X
        columns = max((len(row.episodes) for row in self.model.rows), default=1)
        return max(TILE_X, round((self.width - columns * TILE_STEP + (TILE_STEP - TILE[0])) / 2))

    @staticmethod
    def frame_area(layer):
        """HD's 3:4 frame in the middle of a wider layer (a 4:3 grid's), where its popups and notices draw; else the layer."""
        width = FRAME[0] * S
        if layer.get_width() <= width:
            return layer
        return layer.subsurface(((layer.get_width() - width) // 2, 0, width, layer.get_height()))

    def __init__(self, library, model, shots):
        """`shots(record)` gives a record's saved-game screenshot (432 x 580) or None."""
        super().__init__(library)
        self.model, self.shots = model, shots
        self.canvas = pygame.Surface((FRAME[0] * S, FRAME[1] * S)).convert()
        self.scroll_y = 0
        self.row_x = {}
        self.selected = None
        self.keyboard = False
        self.popup = None            # the record whose resume popup is open
        self.popup_focus = None      # the popup's highlighted command, while the keyboard drives it
        self.alert = None            # (title, text)
        self.hits = []
        self.pressed = None
        self.saved = set()
        self.drag = None
        self.fling = momentum.Fling()   # a released drag gliding on
        self.fling_row = None        # the row it slides sideways, or None for the rows' column
        self.show_restore = True     # only the Play/Resume picker has the Restore button

    # ------------------------------------------------------------ availability and resources

    @staticmethod
    def available(library):
        if library is None or library.hd_ipa is None:
            return False
        try:
            layouts = HdLayouts(library)
            return (layouts.bank() is not None and library.hd_raw_resource(6) is not None
                    and library.hd_raw_resource(TOP_MASK) is not None)
        except Exception:
            return False

    def raw(self, resource_id):
        """An HD app resource's bytes (the tile masks)."""
        return self.library.hd_raw_resource(resource_id)

    RESTORE_KEY = pygame.K_r

    def restore_alert(self):
        """Restore's answer with no episode missing (Application.open_missing): "Restore Not Necessary" (title, text)."""
        strings = self.strings()
        return strings[self.RESTORE_TITLE], strings[self.RESTORE_TEXT]

    @lru_cache(maxsize=2)
    def mask(self, resource_id):
        from .ui_assets import ImagePack
        image = ImagePack.parse(self.raw(resource_id)).images[0]
        surface = rgba_from_alpha(bytes(255 - value for value in image.pixels), (image.width, image.height))
        return pygame.transform.smoothscale(surface, (image.width * S, image.height * S))

    # ------------------------------------------------------------ navigation state

    def content_height(self):
        return len(self.model.rows) * ROW_HEIGHT

    def max_scroll_y(self):
        return max(0, self.content_height() - (self.button_y - self.top_pad))

    def max_scroll_x(self, row):
        return max(0, self.tile_x + len(row.episodes) * TILE_STEP - self.width)

    def clamp(self):
        self.scroll_y = max(0, min(self.max_scroll_y(), self.scroll_y))
        for index, row in enumerate(self.model.rows):
            if row.key in self.row_x:
                self.row_x[row.key] = max(0, min(self.max_scroll_x(row), self.row_x[row.key]))

    def reveal(self, record_id):
        """Scroll so a record's tile is fully on screen."""
        place = self.model.position.get(record_id)
        if place is None:
            return
        row_index, column = place
        row = self.model.rows[row_index]
        top = row_index * ROW_HEIGHT
        if top < self.scroll_y:
            self.scroll_y = top
        elif top + ROW_HEIGHT > self.scroll_y + self.button_y - self.top_pad:
            self.scroll_y = top + ROW_HEIGHT - (self.button_y - self.top_pad)
        offset = self.row_x.get(row.key, 0)
        left = self.tile_x + column * TILE_STEP
        if left < offset + self.tile_x:
            offset = left - self.tile_x
        elif left + TILE[0] > offset + self.width - self.tile_x:
            offset = left + TILE[0] - self.width + self.tile_x
        self.row_x[row.key] = offset
        self.clamp()

    def enter(self, selected):
        self.popup = self.alert = self.drag = self.pressed = None
        self.fling.stop()
        self.selected = selected if selected in self.model.position else None
        if getattr(self.model, 'sort', None) == 'favorites' and self.selected not in self.model.starred:
            self.selected, self.scroll_y = None, 0      # (Favorites opens on the starred, at its top; ROADMAP 3.84)
        self.keyboard = False
        if self.selected:
            self.reveal(self.selected)

    def tile_at(self, point):
        for rect, command in self.hits:
            if command[0] == 'tile' and rect.collidepoint(point):
                return command[1]
        return None

    # ------------------------------------------------------------ input

    def command_at(self, point):
        for rect, command in reversed(self.hits):
            if rect.collidepoint(point):
                return command
        return None

    def pointer_down(self, point):
        command = self.command_at(point)
        # A touch that catches a gliding list only stops it; it is not a tap on what slid under it.
        caught = self.fling.stop()
        self.pressed = None if caught else command
        self.drag = dict(start=point, last=point, mode=None, row=self.row_at(point), caught=caught)
        self.keyboard = False
        self.popup_focus = None
        if isinstance(self.alert, RoundsCard):
            self.alert.focus = None
            if self.alert.list.down(point):
                self.pressed = None                     # (it caught the card's own glide)

    def row_at(self, point):
        index = int((point[1] - self.top_pad + self.scroll_y) // ROW_HEIGHT)
        return self.model.rows[index] if 0 <= index < len(self.model.rows) else None

    def pointer_move(self, point):
        drag = self.drag
        if isinstance(self.alert, RoundsCard) and self.alert.list.move(point):
            self.pressed = None
        if drag is None or self.popup or self.alert:
            return
        dx, dy = point[0] - drag['start'][0], point[1] - drag['start'][1]
        if drag['mode'] is None and max(abs(dx), abs(dy)) > DRAG_THRESHOLD:
            drag['mode'] = 'x' if abs(dx) > abs(dy) and drag['row'] is not None else 'y'
            self.pressed = None
            self.fling_row = drag['row'].key if drag['mode'] == 'x' else None
        if drag['mode'] == 'x':
            self.row_x[drag['row'].key] = self.row_x.get(drag['row'].key, 0) - (point[0] - drag['last'][0])
        elif drag['mode'] == 'y':
            self.scroll_y -= point[1] - drag['last'][1]
        drag['last'] = point
        self.clamp()
        if drag['mode'] is not None:
            self.fling.track(*self.fling_values())

    def pointer_up(self, point):
        """The command a click ends in, or None (a drag, or a release somewhere else)."""
        drag, pressed = self.drag, self.pressed
        self.drag = self.pressed = None
        if isinstance(self.alert, RoundsCard) and self.alert.list.up():
            return None
        if drag is not None and drag['mode'] is not None:
            self.fling.release()
            return None
        if drag is not None and drag['caught']:
            return None
        command = self.command_at(point)
        return command if command is not None and command == pressed else None

    def fling_values(self):
        return (self.scroll_y,) if self.fling_row is None else (self.row_x.get(self.fling_row, 0),)

    def coast(self):
        """Each frame: a released drag's glide (momentum), ended by the clamp at an edge."""
        values = self.fling.step(*self.fling_values())
        if values is None:
            return
        if self.fling_row is None:
            self.scroll_y = values[0]
        else:
            self.row_x[self.fling_row] = values[0]
        self.clamp()
        self.fling.settled(*self.fling_values())

    def wheel(self, dx, dy, point):
        if isinstance(self.alert, RoundsCard) and dy:
            self.alert.list.wheel(dy)
        if self.popup or self.alert:
            return
        self.fling.stop()
        row = self.row_at(point)
        if dx and row is not None:
            self.row_x[row.key] = self.row_x.get(row.key, 0) - dx * SCROLL_STEP
        if dy:
            self.scroll_y -= dy * SCROLL_STEP
        self.clamp()

    INFO_KEY = pygame.K_i            # the highlighted episode's info card (an episode that has one)

    def popup_commands(self):
        """The popup's New Game, Continue, back, Load Save (when there's a saved game) and Delete Save, in keyboard order."""
        record = self.popup
        load = [('load_save', record['id'])] if self.has_manual_save(record['id']) else []
        return [('new', record['id']), ('continue', record['id']), ('close',), *load, ('delete_save', record['id'])]

    # F6 (owner, 2026-11-29): whether an episode has a game saved by Save Progress (its own slot, beside the autosave);
    # the application binds it. Asked for the popup's episode only, and kept while the popup stays on it.
    manual_save = staticmethod(lambda record_id: False)
    _manual = (None, False)

    def forget_manual_save(self):
        """A popup opens: whether its episode has a kept game is asked again (the picker lives on, and a game may have been
        saved since it was last open: found on User Test, 2026-11-29)."""
        self._manual = (None, False)

    def has_manual_save(self, record_id):
        if self._manual[0] != record_id:
            self._manual = (record_id, bool(self.manual_save(record_id)))
        return self._manual[1]

    def popup_key(self, key):
        """The New Game / Continue popup's keys: arrows or Tab move a highlight over its two cards and its back button,
        Enter or Space taps the highlighted one, Escape closes it. Continue is highlighted first."""
        if key == pygame.K_ESCAPE:
            return ('close',)
        commands = self.popup_commands()
        if self.popup_focus not in commands:
            if key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_TAB):
                self.popup_focus = commands[1]
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.popup_focus = commands[1]
            return None
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            return self.popup_focus
        step = (-1 if key in (pygame.K_LEFT, pygame.K_UP) or key == pygame.K_TAB and pygame.key.get_mods() & pygame.KMOD_SHIFT
                else 1 if key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_TAB) else 0)
        if step:
            self.popup_focus = commands[(commands.index(self.popup_focus) + step) % len(commands)]
        return None

    def info_key(self):
        """`I` on a highlighted episode with an info card: that card."""
        if self.keyboard and self.selected is not None:
            record = next((r for row in self.model.rows for r in row.episodes if r['id'] == self.selected), None)
            if record is not None and self.model.has_info(record):
                return ('info', record['id'])
        return None

    alert_focus = None              # the highlighted button of an info card with two, or None (OK's)

    def close_alert(self):
        """OK, Back or a tap beside the alert: what it was opened from comes back (an info card, under its mini-games)."""
        self.alert, self.pressed, self.alert_focus = getattr(self.alert, 'under', None), None, None

    def alert_key(self, key):
        """A key on the alert: OK, or an info card's other button, the arrows going between them."""
        if isinstance(self.alert, RoundsCard):
            return self.alert.key(key)
        rounds = getattr(self.alert, 'rounds', None)
        if rounds and key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_TAB):
            self.alert_focus = ('dismiss',) if self.alert_focus == ('episode_rounds', rounds) else ('episode_rounds', rounds)
            return None
        if key == pygame.K_ESCAPE or key in (pygame.K_RETURN, pygame.K_SPACE):
            focus, self.alert_focus = self.alert_focus, None
            return focus if focus and rounds and key != pygame.K_ESCAPE else ('dismiss',)
        return None

    def key(self, key):
        """A keyboard navigation key -> a command, or None."""
        if self.alert:
            return self.alert_key(key)
        if self.popup:
            return self.popup_key(key)
        if key == self.INFO_KEY:
            return self.info_key()
        if key in (self.RESTORE_KEY, pygame.K_BACKSPACE) and self.show_restore:
            return ('restore',)         # (R, or a controller's left face button: ROADMAP 3.90)
        if key not in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_RETURN, pygame.K_SPACE):
            return None
        if not self.model.rows:
            return None
        if not self.keyboard or self.selected not in self.model.position:
            self.keyboard = True
            if self.selected not in self.model.position:
                self.selected = self.model.rows[0].episodes[0]['id']
            self.reveal(self.selected)
            return None
        if key in (pygame.K_RETURN, pygame.K_SPACE):
            return ('tile', self.selected)
        row_index, column = self.model.position[self.selected]
        if key in (pygame.K_UP, pygame.K_DOWN):
            row_index = max(0, min(len(self.model.rows) - 1, row_index + (1 if key == pygame.K_DOWN else -1)))
        else:
            column += 1 if key == pygame.K_RIGHT else -1
        episodes = self.model.rows[row_index].episodes
        self.selected = episodes[max(0, min(len(episodes) - 1, column))]['id']
        self.reveal(self.selected)
        return None

    # ------------------------------------------------------------ drawing

    def shaped_backdrop(self):
        """The main menu's backdrop at this frame's height (a 3:4 one's own where it has no taller layout)."""
        return self.main_backdrop(self.height) if self.height != FRAME[1] else self.main_backdrop()

    def backdrop(self, height=FRAME[1]):
        """The main menu's backdrop, dimmed behind the rows (see module docstring)."""
        return self._dimmed(self.shaped_backdrop())

    @lru_cache(maxsize=2)
    def _dimmed(self, backdrop):
        """(Keyed by the menu's backdrop itself, which HdUi keeps per height and Title Screen Look: owner, 2026-11-16, Auto's
        look changed by another game played still showed its old look here, and only here.)"""
        layer = backdrop.copy()
        shade = pygame.Surface(layer.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, BACKDROP_DIM_ALPHA))
        layer.blit(shade, (0, 0))
        return layer

    @lru_cache(maxsize=1)
    def shadow(self):
        """A soft drop shadow for a tile: 216 x 290 plus a 16-point blur margin on every side."""
        margin = 16
        w, h = TILE[0] + 2 * margin, TILE[1] + 2 * margin
        small = pygame.Surface((w // 4, h // 4), pygame.SRCALPHA)
        pygame.draw.rect(small, (0, 0, 0, 200), (margin // 4, margin // 4, TILE[0] // 4, TILE[1] // 4))
        return pygame.transform.smoothscale(small, (w * S, h * S))

    def caption(self, layer, record, x, y):
        """The tile's caption over its top-left corner."""
        text = self.model.label(record)
        wrapped = self.__dict__.setdefault('_captions', {})
        if text not in wrapped:
            for points in (24, 20):
                lines = self.wrap(text, points, TILE_STEP - 4, 2)
                if len(lines) == 1 or points == 20:
                    break
            wrapped[text] = points, lines
        points, lines = wrapped[text]
        for index, line in enumerate(lines):
            self.text(layer, line, points, x - 10, y - 12 + index * (points + 4))

    _faces = None                   # {record id: (preview, saved screenshot, the tile's face made of them)}, the last shown

    def tile_image(self, record):
        """The tile's face at 2x: the preview, or preview above / saved screenshot below the zigzag."""
        preview = self.model.preview_soon(record) if BACKGROUND_PREVIEWS else self.model.preview(record)
        if preview is None:
            return self.model.waiting_preview()
        shot = self.saved_face(record)
        if shot is None:
            return preview
        if self._faces is None:
            self._faces = OrderedDict()
        cached = self._faces.get(record['id'])
        if cached is not None and cached[0] is preview and cached[1] is shot:
            self._faces.move_to_end(record['id'])
            return cached[2]
        face = pygame.Surface((TILE[0] * S, TILE[1] * S), pygame.SRCALPHA)
        face.fill((0, 0, 0, 255))
        top = preview.subsurface((0, 0, TILE[0] * S, self.mask(TOP_MASK).get_height())).convert_alpha()
        top.blit(self.mask(TOP_MASK), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        face.blit(top, (0, 0))
        bottom_mask = self.mask(BOTTOM_MASK)
        window = shot_window(shot, BOTTOM_MASK_TOP - SHOT_OFFSET, bottom_mask.get_height() // S)
        window.blit(bottom_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        face.blit(window, (0, BOTTOM_MASK_TOP * S))
        self._faces[record['id']] = (preview, shot, face)
        self._faces.move_to_end(record['id'])
        while len(self._faces) > PREVIEWS_KEPT:
            self._faces.popitem(last=False)
        return face

    def release_pictures(self):
        """Let the tiles' and rows' kept pictures go (a device short of memory, or another list taking this one's place):
        each is made again when it's shown."""
        self.model.release_previews()
        self._faces = None
        for name in ('_pieces', '_row_store', '_rows', '_base', '_clear_base', '_flat_base', '_held', '_shots', '_card'):
            self.__dict__.pop(name, None)

    def draw_tile(self, layer, record, x, y):
        shadow = self.shadow()
        layer.blit(shadow, ((x - 16 + 6) * S, (y - 16 + 6) * S))
        layer.blit(self.tile_image(record), (x * S, y * S))
        if self.keyboard and record['id'] == self.selected:
            pygame.draw.rect(layer, (255, 255, 255), (x * S - 3 * S, y * S - 3 * S, TILE[0] * S + 6 * S, TILE[1] * S + 6 * S),
                             2 * S, border_radius=4 * S)
        mark = self.model.mark(record)
        if mark is not None:
            self.draw_standard_mark(layer, x + TILE[0] - 8 - self.mark_width(mark), y + TILE[1] - 30, mark,
                                    self.model.mark_color(record))
        info = self.info_rect(record, x, y)
        if info is not None:
            self.draw_info_mark(layer, info)
        from .trophy_icon import draw_trophy, shown
        state = shown(self.show_trophies, record['id'], self.trophies, self.eligible)
        if state is not None:
            # The best-score trophy (C4, mock-up T1): on a plate at the tile's bottom left, as the SD mark's.
            layer.blit(self.trophy_plate(), ((x + 8) * S, (y + TILE[1] - 40) * S))
            draw_trophy(layer, (x + 25) * S, (y + TILE[1] - 25) * S, 22 * S, state == 'earned')
        if record['id'] in self.favorites:
            # A favorite's star (ROADMAP 3.84), on the same plate, right of the trophy's; given and taken in the lists
            from .star_icon import draw_star
            left = x + 8 + (38 if state is not None else 0)
            layer.blit(self.trophy_plate(), (left * S, (y + TILE[1] - 40) * S))
            draw_star(layer, (left + 17) * S, (y + TILE[1] - 25) * S, 24 * S, True)
        self.caption(layer, record, x, y)

    # A tile drawn into a picture of its own, kept while it looks the same (native drawing only: iOS). Its shadow, face,
    # tags and caption were each a step of the grid's layer, about 100 a frame, and the iOS host composites a layer on
    # the GPU only up to 64 steps: the grid was redrawn on the CPU each scrolled frame, 16-30 fps on the iPad (v1.2.1
    # smoke test, 2026-12-12). (Not with pygame: its blend onto a see-through picture darkens part-transparent edges.)
    PIECE_ORIGIN = (-16, -20)                        # points from the tile's top left: its shadow and caption fit
    PIECE_SIZE = (TILE_STEP + 24, TILE[1] + 46)
    PIECES_KEPT = PREVIEWS_KEPT

    def draw_tile_piece(self, layer, record, x, y):
        from .trophy_icon import shown
        mark = self.model.mark(record)
        look = (id(self.tile_image(record)), bool(self.keyboard and record['id'] == self.selected), mark,
                self.model.mark_color(record) if mark is not None else None, self.model.has_info(record),
                shown(self.show_trophies, record['id'], self.trophies, self.eligible), self.model.label(record),
                record['id'] in self.favorites)
        pieces = self.__dict__.setdefault('_pieces', OrderedDict())
        kept = pieces.get(record['id'])
        if kept is None or kept[0] != look:
            piece = pygame.Surface((self.PIECE_SIZE[0] * S, self.PIECE_SIZE[1] * S), pygame.SRCALPHA)
            self.draw_tile(piece, record, -self.PIECE_ORIGIN[0], -self.PIECE_ORIGIN[1])
            kept = pieces[record['id']] = (look, piece)
            while len(pieces) > self.PIECES_KEPT:
                pieces.popitem(last=False)
        pieces.move_to_end(record['id'])
        layer.blit(kept[1], ((x + self.PIECE_ORIGIN[0]) * S, (y + self.PIECE_ORIGIN[1]) * S))

    @lru_cache(maxsize=2)
    def divider(self, width):
        return pygame.transform.smoothscale(self.bundle_image('VT_divider.png'), (width, 4 * S))

    def info_rect(self, record, x, y):
        """A tile's info button (points), where SHS's SD mark sits (bottom-aligned with it, left of it if both
        show); None without an info card."""
        if not self.model.has_info(record):
            return None
        mark = self.model.mark(record)
        right = x + TILE[0] - 8 - (self.mark_width(mark) + 8 if mark is not None else 0)
        return pygame.Rect(right - INFO_PLATE[0], y + TILE[1] - 10 - INFO_PLATE[1], *INFO_PLATE)

    # The tiles' plates are made once each, not every frame: on iOS a picture made afresh is drawn again by the host, and
    # High School Story's list (a tag, an info button and often a trophy on every tile) scrolled at 30 fps on the iPad
    # with them made each frame (v1.2.1 smoke test, 2026-12-12).
    @lru_cache(maxsize=1)
    def trophy_plate(self):
        plate = pygame.Surface((34 * S, 30 * S), pygame.SRCALPHA)
        pygame.draw.rect(plate, (0, 0, 0, 150), plate.get_rect(), border_radius=6 * S)
        return plate

    def draw_info_mark(self, layer, rect):
        """The tile's info button in the SD mark's style: its dark plate, an "i" in a ring in its text colour."""
        layer.blit(self.info_plate(rect.width, rect.height), (rect.x * S, rect.y * S))

    @lru_cache(maxsize=4)
    def info_plate(self, width, height):
        plate = pygame.Surface((width * S, height * S), pygame.SRCALPHA)
        pygame.draw.rect(plate, (0, 0, 0, 150), plate.get_rect(), border_radius=6 * S)
        center = plate.get_rect().center
        pygame.draw.circle(plate, MARK_COLOR, center, 9 * S, round(1.5 * S))
        pygame.draw.circle(plate, MARK_COLOR, (center[0], center[1] - 4 * S), 2 * S)
        stem = pygame.Rect(0, 0, 3 * S, 7 * S)
        stem.midtop = (center[0], center[1] - 1 * S)
        pygame.draw.rect(plate, MARK_COLOR, stem, border_radius=1 * S)
        return plate

    def draw_info_icon(self, layer, cx, cy, size=INFO_ICON):
        """The info button: the list's play / pause icon ring with an "i" for its glyph."""
        surface = pygame.Surface((size * S, size * S), pygame.SRCALPHA)
        center = (size * S / 2, size * S / 2)
        pygame.draw.circle(surface, (*self.ICON_RING_COLOR, self.RING_ALPHA), center, size / 2 * S)
        pygame.draw.circle(surface, self.ICON_MIDDLE, center, (size / 2 - 4) * S)
        glyph = (*self.PLAY_COLOR, self.PLAY_ALPHA)
        pygame.draw.circle(surface, glyph, (center[0], center[1] - 6.5 * S), 2.5 * S)
        stem = pygame.Rect(0, 0, 4 * S, 11 * S)
        stem.midtop = (center[0], center[1] - 2 * S)
        pygame.draw.rect(surface, glyph, stem, border_radius=2 * S)
        layer.blit(surface, (round(cx * S - size * S / 2), round(cy * S - size * S / 2)))

    def mark_width(self, mark):
        """The tag plate's width in points: 34, wider for a tag that needs it (the X360 translations' "X360")."""
        return max(34, -(-self.font(13).size(mark)[0] // S) + 10)

    def draw_standard_mark(self, layer, x, y, mark='SD', color=None):
        """A small "SD" tag on episodes that come from the standard (non-HD) release; this player's own addition.
        An episode translated from another SHS game shows its game's tag ("NR") on the same plate, in its game's
        colour lightened for the dark plate (owner, 2026-10-25)."""
        layer.blit(self.mark_plate(mark, None if color is None else tuple(color)), (x * S, y * S))

    @lru_cache(maxsize=32)
    def mark_plate(self, mark, color):
        width, height = self.mark_width(mark), 20
        plate = pygame.Surface((width * S, height * S), pygame.SRCALPHA)
        pygame.draw.rect(plate, (0, 0, 0, 150), plate.get_rect(), border_radius=6 * S)
        tint = MARK_COLOR if color is None else tuple(round(c + (255 - c) * MARK_TINT) for c in color)
        text = self.font(13).render(mark, True, tint)
        plate.blit(text, text.get_rect(center=plate.get_rect().center))
        return plate

    def draw_row_label(self, layer, row, top):
        """The row's catalog category, right-aligned in the otherwise-empty gutter above its tiles; this player's
        own addition (see module docstring) -- fixed to the frame rather than the row's own horizontal scroll, and
        drawn last over the tiles on a small dark plate (like the SD mark), so a wide row's last tile can never
        bury it."""
        if not row.title:
            return                                      # (an add-on game's wrapped rows after its first: no caption)
        width = round(self.measure(row.title, ROW_LABEL_POINTS))
        x, y, pad = self.width - 16 - width, top + 1, 6
        layer.blit(self.row_label_plate(width + 2 * pad), ((x - pad) * S, (y - 2) * S))
        self.text(layer, row.title, ROW_LABEL_POINTS, x, y, outline=False)

    @lru_cache(maxsize=64)
    def row_label_plate(self, width):
        plate = pygame.Surface((width * S, (ROW_LABEL_POINTS + 4) * S), pygame.SRCALPHA)
        pygame.draw.rect(plate, (0, 0, 0, 130), plate.get_rect(), border_radius=5 * S)
        return plate

    def plain_backdrop(self):
        """The main menu's backdrop, undimmed (the list screens' card sits over it as the menus' cards do)."""
        return self.shaped_backdrop()

    def begin_layer(self, backdrop=True, *, dim=True):
        """The layer a draw starts from: the canvas over the main-menu backdrop (dimmed for the tile grid), or, with
        `backdrop` off, a transparent layer holding only that dim, for zooming in over the live main menu while its
        buttons slide out (Application.render_picker)."""
        size = (round(self.width * S), round(self.height * S))
        if self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size).convert()
            self.see_through = None
        if backdrop:
            self.canvas.blit(self.backdrop(self.height) if dim else self.plain_backdrop(), (0, 0))
            return self.canvas
        if getattr(self, 'see_through', None) is None:
            self.see_through = pygame.Surface(self.canvas.get_size(), pygame.SRCALPHA).convert_alpha()
        self.see_through.fill((0, 0, 0, BACKDROP_DIM_ALPHA if dim else 0))
        return self.see_through

    # Only the New Game / Continue popup, over the backdrop (owner, 2026-11-28): an add-on game of one episode has no grid,
    # and its Play/Resume opens the popup alone when the episode has a save (Application.play_single).
    bare = False

    def draw(self, *, backdrop=True):
        """Render into the 2x canvas; returns it. `self.hits` lists the clickable rectangles (points). With
        `backdrop` off it renders onto a transparent layer instead (`begin_layer`)."""
        self.coast()
        self.clamp()
        self._holding = backdrop
        if backdrop and self.draw_held():
            return self._held[3]
        layer = self.begin_layer(backdrop)
        self.hits = []
        strings = self.strings()
        if self.bare:
            self.draw_overlay(layer, strings)
            return layer
        if BACKGROUND_PREVIEWS:
            self.want_nearby()
        pieces = getattr(layer, 'native', False)
        for index, row in enumerate(self.model.rows):
            top = index * ROW_HEIGHT - self.scroll_y + self.top_pad
            if top + ROW_HEIGHT <= 0 or top >= self.height:
                continue
            offset = self.row_x.get(row.key, 0)
            for column, record in enumerate(row.episodes):
                x = self.tile_x + column * TILE_STEP - offset
                if x + TILE[0] + 20 <= 0 or x - 20 >= self.width:
                    continue
                if pieces:
                    self.draw_tile_piece(layer, record, x, top + TILE_Y)
                else:
                    self.draw_tile(layer, record, x, top + TILE_Y)
                self.hits.append((pygame.Rect(x, top + TILE_Y, *TILE).clip(self.frame_rect), ('tile', record['id'])))
                info = self.info_rect(record, x, top + TILE_Y)
                if info is not None:          # after the tile's own hit, so it wins
                    self.hits.append((info.inflate(8, 8).clip(self.frame_rect), ('info', record['id'])))
            self.draw_row_label(layer, row, top)
            layer.blit(self.divider(round((self.width - 20) * S)), (10 * S, (top + ROW_HEIGHT - 2) * S))
        back = pygame.Rect(BACK_X, self.button_y, *BUTTON_SIZE)
        restore = pygame.Rect(self.width - BACK_X - BUTTON_SIZE[0], self.button_y, *BUTTON_SIZE)
        dim = bool(self.popup or self.alert)
        self.draw_button(layer, back.x, back.y, pressed=self.pressed == ('back',))
        if self.show_restore:
            self.draw_button(layer, restore.x, restore.y, orange=True, label=strings[self.RESTORE],
                             pressed=self.pressed == ('restore',))
        if not dim:
            self.hits.append((back, ('back',)))
            if self.show_restore:
                self.hits.append((restore, ('restore',)))
        if dim and self.width > FRAME[0]:
            self.hits = []                  # (a 4:3 grid's popup or notice takes the taps, in its 3:4 frame: input_dx)
        self.draw_overlay(layer, strings)
        return layer

    def want_nearby(self):
        """Have the previews just out of sight ready for a scroll: a row above and below, a tile either side. Asked for
        before the visible tiles, which the thread takes first."""
        for index, row in enumerate(self.model.rows):
            top = index * ROW_HEIGHT - self.scroll_y + self.top_pad
            if top + 2 * ROW_HEIGHT <= 0 or top - ROW_HEIGHT >= self.height:
                continue
            offset = self.row_x.get(row.key, 0)
            for column, record in enumerate(row.episodes):
                x = self.tile_x + column * TILE_STEP - offset
                if x + TILE[0] + TILE_STEP > 0 and x - TILE_STEP < self.width:
                    self.model.want_preview(record)

    overlay_shown = None
    overlay_opened = 0
    overlay_over = False            # it took another's place: the list stays dimmed

    def show_whole(self, before):
        """The alert just opened takes `before`'s place (the same card, made again), where that was scrolled to and with no
        zoom of its own."""
        if getattr(before, 'list', None) is not None and getattr(self.alert, 'list', None) is not None:
            self.alert.list.at, self.alert.focus = before.list.at, before.focus
        self.overlay_shown, self.overlay_opened = ('alert', self.alert), pygame.time.get_ticks() - PAUSE_OPEN_MS

    def overlay_ms(self):
        shown = ('popup', self.popup['id']) if self.popup else ('alert', self.alert) if self.alert else None
        now = pygame.time.get_ticks()
        if shown != self.overlay_shown:
            self.overlay_over = self.overlay_shown is not None
            self.overlay_shown, self.overlay_opened = shown, now
        return now - self.overlay_opened

    # The grid (or list) dimmed under an open popup or alert, kept while it stands still: drawing its tiles again each frame held
    # the popup at 24-30 ms on the g54 (2026-12-25). Drawn afresh every HELD_MS, for a preview that has since loaded.
    HELD_MS = 500
    _held = None                    # (key, when it was drawn, the picture, the layer it goes on)
    _holding = False                # (only on an opaque layer: over its own backdrop, or drawn flat on the chooser's)
    _held_last = None               # the key of the last frame drawn whole: kept from the second alike

    def held_key(self):
        return (self.overlay_shown, self.canvas.get_size(), self.width, self.height, self.top_pad, self.scroll_y,
                tuple(sorted(self.row_x.items())), id(self.model), len(self.saved), len(getattr(self, 'finished', ())),
                self.show_trophies, self.selected, frozenset(self.favorites), dark_mode.on())

    def draw_held(self):
        """The open popup or alert over the kept grid, if it still stands; whether it was drawn."""
        if self._held is None or not (self.popup or self.alert):
            self._held = None
            return False
        ms = self.overlay_ms()
        key, when, picture, layer = self._held
        if (ms < PAUSE_OPEN_MS and not ui_motion.reduced()) or key != self.held_key() \
                or pygame.time.get_ticks() - when >= self.HELD_MS:
            self._held = None
            return False
        layer.blit(picture, (0, 0))
        self.hits = []
        self.draw_overlay_card(self.frame_area(layer), self.strings())
        return True

    def hold(self, layer):
        """Keep `layer` (the grid, dimmed) for `draw_held`; not on iOS, whose layers are lists of drawing calls."""
        if not self._holding:
            return
        key = self.held_key()
        if layer is not getattr(self, 'see_through', None) and not getattr(layer, 'native', False) and self._held_last == key:
            self._held = (key, pygame.time.get_ticks(), layer.copy(), layer)
        self._held_last = key

    def draw_overlay(self, layer, strings):
        if not (self.popup or self.alert):
            self.overlay_shown = self._held_last = None
            return
        ms = self.overlay_ms()
        if ms >= PAUSE_OPEN_MS or ui_motion.reduced():                  # (Limited Animations: whole at once)
            self.dim(layer)
            self.hold(layer)
            self.draw_overlay_card(self.frame_area(layer), strings)
            return
        self.dim(layer, alpha=DIM_ALPHA if self.overlay_over else round(DIM_ALPHA * min(1.0, ms / PAUSE_OPEN_MS)))
        area = self.frame_area(layer)
        card = pygame.Surface(area.get_size(), pygame.SRCALPHA).convert_alpha()
        self.draw_overlay_card(card, strings)
        scale = pause_scale(ms)
        card = pygame.transform.smoothscale(card, tuple(max(1, round(length * scale)) for length in card.get_size()))
        area.blit(card, card.get_rect(center=area.get_rect().center))

    def draw_overlay_card(self, layer, strings):
        if self.popup:
            self.draw_popup(layer, self.popup, strings)
        else:
            self.draw_message(layer)

    def draw_message(self, layer):
        """The open alert: an episode's info card or a (title, text) message."""
        if isinstance(self.alert, EpisodeInfo):
            self.draw_info(layer, self.alert)
        elif isinstance(self.alert, RoundsCard):
            self.alert.draw(self, layer)
        else:
            self.draw_alert(layer, *self.alert)

    def dim(self, layer, alpha=DIM_ALPHA):
        shade = pygame.Surface(layer.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, alpha))
        layer.blit(shade, (0, 0))
        self.hits = []

    def card_image(self):
        return self.popup_face(self.bundle_image('popupBackground.png'))

    def popup_face(self, card):
        """The popup's card art, on Dark Mode's face while it is on (a skin's popup draws its own)."""
        return dark_mode.night(card) if dark_mode.on() and getattr(self, 'ui', None) is None else card

    _shots = None                   # {record id: (saved screenshot, it at the tile's width)}

    def saved_face(self, record):
        """A saved game's screenshot at the tile's width in layer pixels, or None. They are saved 432 pixels wide
        (the tile at 2x); a layer at another scale (hd_scale) gets them resized, once each."""
        shot = self.shots(record) if record['id'] in self.saved else None
        width = TILE[0] * S
        if shot is None or shot.get_width() == width:
            return shot
        if self._shots is None:
            self._shots = {}
        cached = self._shots.get(record['id'])
        if cached is None or cached[0] is not shot:
            size = (width, round(shot.get_height() * width / shot.get_width()))
            cached = self._shots[record['id']] = (shot, pygame.transform.smoothscale(shot, size))
        return cached[1]

    _card = None                    # (the card image, it at the layer's scale): scaled once, not every frame

    def draw_card(self, layer):
        card = self.card_image()
        if self._card is None or self._card[0] is not card:
            self._card = (card, pygame.transform.smoothscale(card, (CARD[0] * S, CARD[1] * S)))
        layer.blit(self._card[1], (self.card_top_left[0] * S, self.card_top_left[1] * S))

    def draw_popup(self, layer, record, strings):
        self.draw_card(layer)
        left, top = self.card_top_left
        preview = self.model.preview(record)
        shot = self.saved_face(record)
        for label, image, x, command in ((strings[self.NEW_GAME], preview, left + 22, ('new', record['id'])),
                                         (strings[self.CONTINUE], shot or preview, left + 260, ('continue', record['id']))):
            shade = self.shadow()
            layer.blit(shade, ((x - 16 + 6) * S, (top + 44 - 16 + 6) * S))
            layer.blit(image, (x * S, (top + 44) * S))
            font = self.font(28)
            text = font.render(label, True, self.FOCUS_TEXT_COLOR if self.popup_focus == command else self.TEXT_COLOR)
            layer.blit(text, text.get_rect(midbottom=((x + TILE[0] / 2) * S, (top + 40) * S)))
            self.hits.append((pygame.Rect(x, top + 44, *TILE), command))
            if self.popup_focus == command:          # the keyboard's highlight, as on the grid's tiles
                pygame.draw.rect(layer, (255, 255, 255), ((x - 3) * S, (top + 44 - 3) * S, (TILE[0] + 6) * S,
                                                          (TILE[1] + 6) * S), 2 * S, border_radius=4 * S)
        back = pygame.Rect(left + 22, top + 359, *BUTTON_SIZE)
        self.draw_button(layer, back.x, back.y, pressed=self.pressed == ('close',) or self.popup_focus == ('close',))
        self.hits.append((back, ('close',)))
        # Delete Save (this player's; Data Management, owner 2026-10-29): the back button's twin at the card's right,
        # asking "Delete Saved Game?" first (Application.picker_command).
        delete = pygame.Rect(left + CARD[0] - 22 - BUTTON_SIZE[0], top + 359, *BUTTON_SIZE)
        command = ('delete_save', record['id'])
        self.draw_button(layer, delete.x, delete.y, label=DELETE_SAVE_LABEL,
                         pressed=self.pressed == command or self.popup_focus == command)
        self.hits.append((delete, command))
        if self.has_manual_save(record['id']):
            # Load Save (F6): the game Save Progress kept, between the two, a little narrower
            load = pygame.Rect(left + (CARD[0] - LOAD_SAVE_WIDTH) // 2, top + 359, LOAD_SAVE_WIDTH, BUTTON_SIZE[1])
            command = ('load_save', record['id'])
            self.draw_button(layer, load.x, load.y, label=LOAD_SAVE_LABEL, width=LOAD_SAVE_WIDTH,
                             pressed=self.pressed == command or self.popup_focus == command)
            self.hits.append((load, command))
        # A click outside the card closes it.
        # (the whole screen closes it: on a 4:3 grid its sides too, left of the 3:4 frame its taps are in)
        self.hits.insert(0, (self.frame_rect.move(-(self.width - FRAME[0]) // 2, 0), ('close',)))

    def draw_alert(self, layer, title, text):
        self.draw_card(layer)
        left, top = self.card_top_left
        font = self.font(32)
        heading = font.render(title, True, self.TEXT_COLOR)
        layer.blit(heading, heading.get_rect(midtop=(FRAME[0] // 2 * S, (top + 30) * S)))
        start = self.info_text_top(top + 100)           # (a skin's popup with a rule across it: under the rule)
        room = top + 100 + 8 * 32 - start
        with menu_text.at(menu_text.largest(
                lambda: len(self.wrap(text, menu_text.px(24), CARD[0] - 60)) * menu_text.px(32) <= room)):
            points, pitch = menu_text.px(24), menu_text.px(32)
        body = self.font(points)
        for index, line in enumerate(self.wrap(text, points, CARD[0] - 60, 8)):
            surface = body.render(line, True, self.TEXT_COLOR)
            layer.blit(surface, surface.get_rect(midtop=(FRAME[0] // 2 * S, (start + index * pitch) * S)))
        button = pygame.Rect(FRAME[0] // 2 - BUTTON_SIZE[0] // 2, top + 359, *BUTTON_SIZE)
        self.draw_button(layer, button.x, button.y, label='OK', pressed=self.pressed == ('dismiss',))
        self.hits.append((button, ('dismiss',)))

    def info_text_top(self, y):
        """Where the info card's description starts, in points: under the title and airdate (`y`). A skinned card whose
        art has bands of its own starts it at its text band (desktop_cod_episodes.CodSkinnedCards)."""
        return y

    def info_layout(self, info, top):
        """The info card's text at Menu Text Size, its card's top at `top`: ([(line, points, alpha, y)] over the description,
        the description's points, its top, its lines, whether all of it shows)."""
        width, head = CARD[0] - 60, []
        y = top + 24
        size, small = menu_text.px(INFO_TITLE_POINTS), menu_text.small(INFO_META_POINTS)
        for line in self.wrap(info.title, size, width, 2):
            head.append((line, size, 255, y))
            y += size + 6
        meta = '    '.join(part for part in (info.airdate, info.price and f'Price: {info.price}') if part)
        if meta:
            head.append((meta, small, 190, y + 2))
            y += small + 10
        # G4 (owner, 2026-11-29): when it was last played, under the airdate and price, as they're drawn; then ROADMAP 3.59:
        # how much of it is read
        shown = bool(meta)
        for words in (getattr(info, 'played', None), getattr(info, 'seen', None)):
            if words:
                head.append((words, small, 190, y + 2 - (4 if shown else 0)))
                y += small + (6 if shown else 10)
                shown = True
        whole = all(self.measure(words, size) <= width + 20 for words, size, _alpha, _y in head)
        bottom = top + 359 - 12
        # The skin's text band first (info_text_top), else straight under the airdate when it only fits from there
        # (Classic's long cases, a line per part): the largest size that fits; at the smallest, what fits of it.
        start = y + 8
        band = self.info_text_top(start)
        whole = whole and (band <= start or y + 34 <= band)     # (a skin's rule is drawn that far over its band)
        largest = round(menu_text.px(INFO_TEXT_POINTS[0]))
        sizes = tuple(range(largest, INFO_TEXT_POINTS[0], -1)) + tuple(n for n in INFO_TEXT_POINTS if n <= max(largest, 15))
        for y in ((band, start) if band > start else (start,)):
            for points in sizes:
                lines = self.wrap(info.description, points, width)
                if len(lines) * round(points * 1.3) <= bottom - y:
                    return head, points, y, lines, whole
        points = INFO_TEXT_POINTS[-1]
        room = max(1, int((bottom - start) // round(points * 1.3)))
        return head, points, start, self.wrap(info.description, points, width)[:room], False

    def draw_info(self, layer, info):
        """An episode's info card on the alert's card: its title, airdate and price, then the store description at
        the largest size that fits above the OK button."""
        self.draw_card(layer)
        left, top = self.card_top_left
        # (Menu Text Size: as large as leaves the description no smaller than Normal's)
        with menu_text.at(1):
            least = self.info_layout(info, top)[1]

        def fits():
            _head, points, _start, _lines, whole = self.info_layout(info, top)
            return whole and points >= least
        with menu_text.at(menu_text.largest(fits)):
            head, points, start, lines, _whole = self.info_layout(info, top)
        for words, size, alpha, y in head:
            surface = self.font(size).render(words, True, self.TEXT_COLOR)
            surface = faded(surface, alpha) if alpha < 255 else surface
            layer.blit(surface, surface.get_rect(midtop=(FRAME[0] // 2 * S, y * S)))
        step = round(points * 1.3)
        for index, line in enumerate(lines):
            surface = self.font(points).render(line, True, self.TEXT_COLOR)
            layer.blit(surface, ((left + 30) * S, (start + index * step) * S))
        button = pygame.Rect(FRAME[0] // 2 - BUTTON_SIZE[0] // 2, top + 359, *BUTTON_SIZE)
        rounds = getattr(info, 'rounds', None)
        if rounds:                      # its mini-games (episode_rounds.py), left of OK
            button.x = left + CARD[0] - 22 - BUTTON_SIZE[0]
            other, command = pygame.Rect(left + 22, top + 359, ROUNDS_WIDTH, BUTTON_SIZE[1]), ('episode_rounds', rounds)
            self.draw_button(layer, other.x, other.y, label='Mini-Games', width=ROUNDS_WIDTH,
                             pressed=command in (self.pressed, self.alert_focus))
            self.hits.append((other, command))
        self.draw_button(layer, button.x, button.y, label='OK', pressed=self.pressed == ('dismiss',)
                         or bool(rounds) and self.alert_focus == ('dismiss',))
        self.hits.append((button, ('dismiss',)))
        self.hits.insert(0, (pygame.Rect(0, 0, *FRAME), ('dismiss',)))      # a click outside the card closes it


def shot_window(shot, top, height):
    """`height` points of a 2x saved screenshot starting `top` points down it, as a new alpha surface."""
    window = pygame.Surface((TILE[0] * S, height * S), pygame.SRCALPHA)
    window.fill((0, 0, 0, 255))
    window.blit(shot, (0, -top * S))
    return window
