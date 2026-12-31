"""A scrollable text list of episodes at HD's frame size, standing in for the tile grid
(`desktop_episode_picker.py`) when Episodes On Demand is pressed -- or, grouped by release year instead of
category, when Now Airing is (`episode_picker.PickerModel`'s own `chronological` flag decides which; see
`episode_index.build_chronological_rows` and `docs/EPISODE_RELEASE_DATES.md` for where the dates come from).

Not decompiled from the HD .ipa (`SHSMTXMenu` has no such screen of its own) but built to look like the one the
standard-edition app already has (`MenuRenderer`'s "episodes" screen in `desktop_menu.py`, native to the base
APK's own asset bank, 320 x 480 points): a blue-bordered white card, a blue or orange category strip per group
(orange only for the "Mega Packs" bundle group -- sampled from the APK's own pack 16 frames 73 and 76, which
`MenuRenderer` does not yet tell apart, always drawing 76), alternating near-white/pale-cyan rows in blue text
(pack 16 frames 82/83/84, `(238,249,249)`/`(255,255,255)`/`(168,224,249)`), and a pale blue play/pause icon per
row (frames 101/96, a translucent ring and glyph, sampled and reproduced here as flat shapes -- see below for why).
The orange/blue split is native to the *category* screen specifically; grouped by year instead, no group is ever
named "Mega Packs", so every header simply draws blue -- not a separate code path, just the same rule never
matching.

Colors and layout are sampled straight from the APK's own art (`tools`-less, via `MenuRenderer.art.frame`, in a
throwaway script) rather than eyeballed from a photo, so they match exactly; the shapes themselves (the card's
border, the header strips, the row bands, the play/pause icon) are drawn as flat vectors in those exact colors
instead of the APK's own low-density bitmaps stretched to HD size, since scaling 1x Android art up to HD's frame
would look soft next to the crisp HD chrome around it -- the one deliberate departure from the source art, in
service of the same screen looking right at this size.

`HdEpisodeList` subclasses `HdEpisodePicker` and shares its `PickerModel`, its input-command shape (a tap still
resolves to `('tile', id)`, opening the tile grid's own resume popup unchanged) and its dimmed main-menu backdrop
and footer buttons; only the list's own interior is drawn differently. Every category starts expanded (the
standard app itself starts them collapsed, but this being a new addition without an established default worth
preserving, expanded reads better on a first visit); tapping a header's own strip folds or unfolds just that one.

**The card (owner's design, 2026-10-20).** With a menu card renderer (`card`: the shell's `HdPauseMenu`, or CoD's
`CodPauseMenu`), the list is drawn as the game's other menus are: no dim over the main menu, a tall card like a
Help & About text page (`desktop_pause_hd.TALL`, the title header, two lines for a long title), the solid rows
scrolling in its body, and the back button inside its footer. Without one (a test, or no shell), the free-standing
card and back button below it are drawn instead.

Every row also carries a second, smaller line under its title (`PickerModel.subtitle()`) -- native to neither
screen, so no reference to sample: the episode's own category and its researched airdate on Now Airing (whose rows
aren't grouped by category, so each one names its own), or just the airdate on Episodes On Demand (its header
already names the category). Dulled down from the title's own blue via alpha rather than a second invented color.
"""
from functools import lru_cache

from . import graphics as pygame
from . import dark_mode
from . import menu_text
from .dark_mode import shade

from .desktop_episode_picker import BACK_X, BUTTON_SIZE, BUTTON_Y, FRAME, HdEpisodePicker, S
from .desktop_episode_search import CLOSE, HINT, KEY, NONE_FOUND, SEARCH, SearchableList
from .desktop_main_hd import STRING_AIRING, STRING_DEMAND

PANEL_MARGIN_X = 56
PANEL_TOP = 48
PANEL_BOTTOM = BUTTON_Y - 20
PANEL_RADIUS = 22
PANEL_BORDER = 5
PANEL_FILL = (255, 255, 255)
PANEL_BORDER_COLOR = (41, 104, 221)
STANDARD_MARK_COLOR = (128, 132, 140)   # the SD tag's gray (owner, 2026-10-25: blue is New Rules' "NR")
# `MenuRenderer.panel()` draws this exact card as `art.box(canvas, rect, 1, alpha=248)` -- one 248/255 layer, not
# fully opaque. A row or header bar paints a second, fully-opaque layer over it and so looks solid; the bare card
# behind the title (nothing drawn over it there) shows a faint bleed of whatever is behind the screen, same as
# the native card does (confirmed against the owner's own zoomed-in screenshot of the real thing).
PANEL_ALPHA = 248
TITLE_HEIGHT = 76
TITLE_POINTS = 34

# Sized as the other menus' rows read (owner, 2026-11-12: the text was smaller than every other menu's; it was 46 /
# 72 points with a 19 / 13 point title and subtitle, and 16 / 14 in a group's strip).
HEADER_HEIGHT = 54
ROW_HEIGHT = 86
TITLE_SIZE = 25
SUBTITLE_SIZE = 17
# A title too long for its line goes on two in the same row, at most this large, closer together (owner, 2026-12-28).
TWO_LINE_SIZE, TWO_LINE_PITCH = 28, .95
SUBTITLE_GAP = 4
HEADER_TEXT, COUNT_TEXT = 20, 18
HEADER_INSET = 46                # points a header's centred title keeps clear of each end (its arrow, its count)
BLUE_HEADER = (41, 104, 221)
ORANGE_HEADER = (213, 138, 58)
ROW_WHITE = (255, 255, 255)
ROW_ALT = (238, 249, 249)
ROW_SELECTED = (168, 224, 249)
ROW_SEPARATOR = (222, 227, 233)
ROW_TEXT = (41, 104, 221)
# The category/airdate subtitle (this player's own addition, no native screen to sample) is the same blue as
# the title, just dulled down via alpha so it reads as a secondary line without a second colour to invent.
ROW_SUBTITLE_ALPHA = 150
ICON_SIZE = 34
TROPHY_SIZE = 24             # C4: a row's best-score trophy, in points (trophy_icon.py)
STAR_SIZE, STAR_COLUMN = 26, 34     # ROADMAP 3.84: a row's star, and how far it moves the title right
READ_SIZE = 17               # ROADMAP 3.65: a row's percentage read, as large as its subtitle
ICON_RING = (60, 157, 255)
ICON_GLYPH = (10, 133, 255)
# An episode played to its end once (owner, 2026-11-19): its icon in green, at the same alphas.
FINISHED_RING, FINISHED_GLYPH = (52, 190, 92), (18, 158, 62)


TICK_SIZE = 30                  # a choice row's tick box, in the play / pause icon's place
CHOICE_ACT = ('act',)           # the choice footer's verb button
SORT_MENU = ('sort_menu',)      # On Demand's sort button: opens SortMenu
SORT_BUTTON_WIDTH = 196         # (wider than the others: "Recently Played", "Reading Order")
SORT_OPTION_WIDTH = 300         # the menu's own buttons
SORT_COLUMN_GAP = 14            # six sorts (with Unread, ROADMAP 3.65) in two columns, this far apart and from the card's edges
SORT_TICK_ROOM = 44             # a two-column button's label starts past the current sort's tick
SORT_TITLE = 'Sort Episodes'
# Search (ROADMAP 3.79; desktop_episode_search.py): the footer's magnifier, midway between Back and the sort button, and the
# field over the rows
SEARCH_BUTTON_WIDTH, SEARCH_BUTTON_CENTRE = 84, 365
# ...and Restore as an arrow beside it on On Demand (ROADMAP 3.90): the two share the room between Back and the sort button
CHECK_CENTRE, SEARCH_BESIDE_CENTRE = 313, 415
RESTORE = ('restore',)
SEARCH_FIELD, SEARCH_GAP, SEARCH_TEXT = 52, 11, 24


def sort_menu_rows(menu):
    """How many rows the sort menu's buttons take: one column of up to five, else two columns."""
    count = len(menu.sorts)
    return count if count <= 5 else (count + 1) // 2


class SortMenu:
    """On Demand's sort menu, open as the list's alert (owner, 2026-12-05; reference/EPISODE_SORTING_PLAN.md): a button
    per sort (episode_sorting.SORTS), the current one orange; a tap picks one (('sort', key)), the back button or a tap
    outside closes it. `sorts`: the ones offered (Trophies only while Extras' Show Trophies is on)."""
    def __init__(self, current, sorts=None):
        from .episode_sorting import SORTS
        self.current = current
        self.sorts = tuple(SORTS if sorts is None else sorts)
        self.focus = self.sorts.index(current) if current in self.sorts else 0      # (the keyboard's highlight)


class EpisodeChoice:
    """Data Management's episode multi-select (owner, 2026-10-29): the list shows only the episodes `allowed`, each
    with a tick box, and `verb` is the footer button that acts on the ticked ones (`chosen`). Mark as Finished's
    list (owner, 2026-11-21) starts with the finished ones ticked (`chosen`) and saves with none ticked too (`act_when_empty`).
    `kind`: which list it is, for a game's own menus (Application.choice_kind)."""

    def __init__(self, title, verb, allowed, chosen=(), act_when_empty=False, kind=None):
        self.kind = kind
        self.title, self.verb, self.allowed = title, verb, set(allowed)
        self.chosen = set(chosen) & self.allowed
        self.act_when_empty = act_when_empty

    def can_act(self):
        return bool(self.chosen) or self.act_when_empty

    def toggle(self, record_id):
        if record_id in self.allowed:
            self.chosen.symmetric_difference_update({record_id})


class HdEpisodeList(SearchableList, HdEpisodePicker):
    # Style, overridable like the tile grid's (desktop_cod_episodes.CodEpisodeList).
    TITLES = (STRING_DEMAND, STRING_AIRING)            # the card's title: by category / by airdate
    TITLE_COLOR, BORDER_COLOR = shade(PANEL_BORDER_COLOR, dark_mode.TITLE), PANEL_BORDER_COLOR
    HEADER_COLOR, MEGA_HEADER_COLOR = shade(BLUE_HEADER, (34, 78, 164)), shade(ORANGE_HEADER, (158, 98, 34))
    ROW_COLORS = shade((ROW_WHITE, ROW_ALT), (dark_mode.FACE, dark_mode.ROW_A))
    SELECTED_COLOR, SEPARATOR_COLOR = shade(ROW_SELECTED, dark_mode.SELECTED), shade(ROW_SEPARATOR, dark_mode.LIST_RULE)
    TEXT_ROW_COLOR, LIST_FILL = shade(ROW_TEXT, dark_mode.LABEL), shade(ROW_WHITE, dark_mode.FACE)
    ICON_RING_COLOR, PLAY_COLOR, PAUSE_COLOR = ICON_RING, shade(ICON_GLYPH, (150, 202, 255)), shade(ICON_GLYPH, (150, 202, 255))
    RING_ALPHA, PLAY_ALPHA, PAUSE_ALPHA = 140, 220, 220
    FINISHED_RING_COLOR, FINISHED_GLYPH_COLOR = FINISHED_RING, shade(FINISHED_GLYPH, (112, 222, 142))
    TICK_COLOR = None               # the tick boxes' colour where it isn't the icon ring's (a skin's: StorySkinList)
    finished = frozenset()          # the library ids played to their end (Application.finished_ids), set by the app
    # C4 (trophy_icon.py): the ids with their best-score trophy, those that can earn one, and Extras' Show Trophies
    star_focus = False              # the keyboard is on the highlighted row's star (Left; Right goes back)
    trophies = frozenset()
    eligible = frozenset()
    show_trophies = 'earned'
    read_lines = None               # ROADMAP 3.65: the read-lines record ({library id: keys}) for each row's percentage read

    card = None                     # the game's menu card renderer (HdPauseMenu / CodPauseMenu), set by the app
    choosing = None                 # an EpisodeChoice while the list is Data Management's multi-select
    # The game chooser's list of a game whose add-on is missing (owner, 2026-11-28): each row a lock in place of the
    # play icon, a tap says what it needs ({record id: the message}), and the footer's orange button is Add Content.
    locked = None
    LOCKED_VERB = 'Add Content'
    act_focus = False               # the keyboard is on the choice footer's verb button
    checks = False                  # On Demand's Restore arrow (ROADMAP 3.90): the app knows this game's episodes
    absent = False                  # this is the list of missing episodes (episode_sets.MissingModel; show_missing)

    def __init__(self, library, model, shots):
        super().__init__(library, model, shots)
        self.expanded = {row.key for row in model.rows}

    locked_title = None             # (the locked list's card title: its game's name)

    def show_missing(self):
        """The missing episodes' list (Application.open_missing, the chooser's): a locked one, its rows a plus sign, its sets
        folded unless the few there are fit."""
        self.absent, self.show_restore = True, False
        self.locked = {record['id']: self.model.message(record['id']) for record in self.model.records}
        if len(self.model.records) > self.model.FEW:
            self.expanded = set()

    def title_text(self):
        if self.choosing is not None:
            return self.choosing.title
        if self.locked is not None and self.locked_title:
            return self.locked_title
        if getattr(self.model, 'list_title', None):
            return self.model.list_title                # (the chooser's All Episodes: all_episodes.py)
        if getattr(self.model, 'story_order', None):
            return self.model.story_order               # (an add-on game's lists by kind in story order)
        if getattr(self.model, 'recent', None) is not None and getattr(self.model, 'sort', None) is None:
            from .game_chooser import RECENTLY_PLAYED
            return RECENTLY_PLAYED                      # (F3: an add-on game without air dates)
        return self.strings()[self.TITLES[1 if self.model.chronological else 0]]

    def row_episodes(self, row):
        """A group's episodes as the list shows them: while choosing, only those the choice allows."""
        if self.choosing is None:
            return row.episodes
        return [record for record in row.episodes if record['id'] in self.choosing.allowed]

    def card_layout(self):
        """(top, header, bottom) of the menu card, in frame points."""
        from .desktop_pause_hd import HEADER, TALL
        top, bottom = TALL[0], TALL[1] + self.extra
        # Clear of a phone's status and navigation bars, as the text pages keep (HdPauseMenu.page_bounds): the card ran
        # under the g54's status bar and its camera hole covered the title's "On" (owner, 2026-11-22).
        gap = getattr(self.card, 'BAR_GAP', self.BAR_GAP)
        if self.top_pad:
            top = max(top, self.top_pad + gap)
        if self.bottom_pad:
            bottom = min(bottom, self.height - self.bottom_pad - gap)
        header = HEADER + 40 if len(self.card.title_lines(self.title_text())) > 1 else HEADER
        return top, header, bottom

    def list_area(self):
        """The rectangle (points) the rows scroll in."""
        if self.card is not None:
            from .desktop_pause_hd import BORDER, FOOT, PANEL_W, PANEL_X
            top, header, bottom = self.card_layout()
            area = pygame.Rect(PANEL_X + BORDER, top + header + 1, PANEL_W - 2 * BORDER, bottom - FOOT - top - header - 1)
            if self.search is not None:
                area.top, area.height = area.top + self.search_height(), area.height - self.search_height()
                if self.search.typing and self.search.keyboard is not None:
                    area.height -= round(self.card.keys_height())
            return area
        divider_y = PANEL_TOP + TITLE_HEIGHT
        return pygame.Rect(PANEL_MARGIN_X + PANEL_BORDER, divider_y + 2,
                           FRAME[0] - 2 * PANEL_MARGIN_X - 2 * PANEL_BORDER,
                           PANEL_BOTTOM + self.extra - divider_y - 2 - PANEL_RADIUS)

    # ------------------------------------------------------------ layout

    @staticmethod
    def search_height():
        """The search field's strip over the rows, in points."""
        return menu_text.tall(SEARCH_FIELD) + 2 * SEARCH_GAP

    def entries(self):
        """[(top, height, row, record_or_None)] for every header and, if its row is expanded, its episodes; kept while
        the rows and what's folded stay the same (not while choosing: the tick lists filter by what they allow). All
        Episodes' 1,300 entries were built afresh two or three times a frame (owner, 2026-12-09: rough on the g54)."""
        key, rows = None, self.shown_rows()
        if self.choosing is None:
            key = (id(rows), len(rows), frozenset(self.expanded), self.finding(), menu_text.size())
            kept = self.__dict__.get('_entries')
            if kept is not None and kept[0] == key:
                return kept[1]
        result, y = [], 0
        header_height, row_height = menu_text.tall(HEADER_HEIGHT), menu_text.tall(ROW_HEIGHT)
        for row in rows:
            episodes = self.row_episodes(row)
            if not episodes:
                continue                # (only while choosing: a group with nothing to choose)
            if row.title:
                result.append((y, header_height, row, None))
                y += header_height
            # (an untitled group, an add-on game's flat On Demand list, has no header and so is never folded)
            if self.is_open(row):
                for record in episodes:
                    result.append((y, row_height, row, record))
                    y += row_height
        if key is not None:
            # (with the rows themselves held, so their id can't pass to another list; and each entry's row shading, every
            # other episode, and the tops for visible()'s search)
            shading, alternate = [], True
            for entry in result:
                shading.append(alternate)
                if entry[3] is not None:
                    alternate = not alternate
            laid = (result, y)
            self._entries = (key, laid, rows, shading, [top + height for top, height, _row, _record in result])
            return laid
        return result, y

    def visible(self, top, bottom):
        """[(entry, alternate)]: the entries between list points `top` and `bottom`, each with its row's shading, found
        by a search, not a walk through every entry (All Episodes, owner 2026-12-09)."""
        from bisect import bisect_right
        entries = self.entries()[0]
        kept = self.__dict__.get('_entries')
        if kept is None or kept[1][0] is not entries:
            out, alternate = [], True               # (choosing: the walk)
            for entry in entries:
                if entry[0] + entry[1] > top and entry[0] < bottom:
                    out.append((entry, alternate))
                if entry[3] is not None:
                    alternate = not alternate
            return out
        shading, ends = kept[3], kept[4]
        out = []
        for index in range(bisect_right(ends, top), len(entries)):
            if entries[index][0] >= bottom:
                break
            out.append((entries[index], shading[index]))
        return out

    def content_height(self):
        return self.entries()[1]

    def list_height(self):
        # The same rectangle `draw()` clips the rows to (`list_area`), so scrolling to `max_scroll_y()` always shows
        # the last row whole.
        return self.list_area().height

    def max_scroll_y(self):
        return max(0, self.content_height() - self.list_height())

    def clamp(self):
        self.scroll_y = max(0, min(self.max_scroll_y(), self.scroll_y))

    def row_at(self, point):
        return None            # no per-row horizontal scroll in a flat list; every drag is vertical

    def reveal(self, record_id):
        for top, height, _row, record in self.entries()[0]:
            if record is not None and record['id'] == record_id:
                if top < self.scroll_y:
                    self.scroll_y = top
                elif top + height > self.scroll_y + self.list_height():
                    self.scroll_y = top + height - self.list_height()
                self.clamp()
                return

    # ------------------------------------------------------------ input

    def pointer_down(self, point):
        super().pointer_down(point)
        if self.drag['caught'] and not self.list_area().collidepoint(point):
            self.drag['caught'], self.pressed = False, self.command_at(point)       # (only rows glide: a button answers)

    def pointer_up(self, point):
        command = super().pointer_up(point)
        if command is not None and self.search is not None and pygame.touch_screen and command not in (SEARCH, CLOSE):
            self.search.typing = False                  # (a tap on the list: a phone's keyboard goes)
        if command is not None and command[0] == 'toggle':
            if self.finding():
                return None                             # (what's found isn't folded)
            self.expanded.symmetric_difference_update({command[1]})
            self.clamp()
            return None
        if command is not None and command[0] == 'pick':
            self.choosing.toggle(command[1])
            return None
        return command

    def pointer_move(self, point):
        super().pointer_move(point)
        if self.search is not None and pygame.touch_screen and self.drag is not None and self.drag['mode'] is not None:
            self.search.typing = False                  # (a finger scrolls the list: a phone's keyboard goes)

    def sortable(self):
        """Whether the footer has the sort button: On Demand's list of a game with sorts (PickerModel.sort), not a tick list
        or a locked game's."""
        return (getattr(self.model, 'sort', None) is not None and self.choosing is None and self.locked is None
                and not self.show_restore)

    def checkable(self):
        """Whether the footer has the Restore arrow: On Demand's list, for a game whose episodes the app knows."""
        return self.checks and self.sortable()

    def starring(self):
        """Whether the rows have their star (ROADMAP 3.84): every list of episodes to play, not a tick list or a locked
        game's."""
        return self.choosing is None and self.locked is None

    def sort_key(self, key):
        """The sort menu's keys: Up and Down move its highlight (Left and Right between its columns, when it has two),
        Enter picks, Escape closes."""
        menu = self.alert
        rows = sort_menu_rows(menu)
        steps = {pygame.K_UP: -1, pygame.K_DOWN: 1}
        if rows < len(menu.sorts):
            steps.update({pygame.K_LEFT: -rows, pygame.K_RIGHT: rows})
        if key in steps:
            if self.keyboard:                           # (the first press shows the highlight where it is)
                moved = menu.focus + steps[key]
                if 0 <= moved < len(menu.sorts):
                    menu.focus = moved                  # (Left / Right past the last column's end stay put)
            self.keyboard = True
            return None
        if key in (pygame.K_RETURN, pygame.K_SPACE):
            return ('sort', menu.sorts[menu.focus])
        return ('dismiss',) if key in (pygame.K_ESCAPE, self.SORT_KEY, self.SORT_BUTTON) else None

    SORT_KEY = pygame.K_s           # opens the sort menu from the keyboard
    # ... and from a controller: its left face button, Backspace (gamepad.py), which the lists don't otherwise use
    # (owner, 2026-12-17; ROADMAP 3.74)
    SORT_BUTTON = pygame.K_BACKSPACE
    SEARCH_KEYS = (pygame.K_f, pygame.K_TAB)        # Search: F, or a controller's Back / View / Share (gamepad.py)

    def key(self, key):
        if isinstance(self.alert, SortMenu):
            return self.sort_key(key)
        if self.alert:
            return self.alert_key(key)
        if self.popup:
            return self.popup_key(key)
        if key == self.INFO_KEY and self.choosing is None:
            return self.info_key()
        if key in (self.SORT_KEY, self.SORT_BUTTON) and self.sortable():
            return SORT_MENU
        if key in self.SEARCH_KEYS and self.searchable():
            return SEARCH
        if key == self.RESTORE_KEY and (self.checkable() or self.show_restore):
            return RESTORE
        if self.absent:
            return self.absent_key(key)
        if key in (pygame.K_LEFT, pygame.K_RIGHT) and self.starring() and self.keyboard:
            self.star_focus = key == pygame.K_LEFT      # the highlighted row's star (ROADMAP 3.84): Enter taps it
            return None
        if key not in (pygame.K_UP, pygame.K_DOWN, pygame.K_RETURN, pygame.K_SPACE):
            return None
        episodes = [record for row in self.shown_rows() if self.is_open(row) for record in self.row_episodes(row)]
        if (self.choosing is not None or self.locked is not None) and self.act_focus:
            # On the verb button: Enter presses it (a tick list's once something is ticked; a locked game's Add
            # Content always), Up goes back to the last row.
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                return CHOICE_ACT if self.choosing is None or self.choosing.can_act() else None
            if key == pygame.K_UP:
                self.act_focus = False
            return None
        if not episodes:
            return None
        ids = {record['id'] for record in episodes}
        if not self.keyboard or self.selected not in ids:
            self.keyboard, self.star_focus = True, False
            if self.selected not in ids:
                self.selected = episodes[0]['id']
            self.reveal(self.selected)
            return None
        if key in (pygame.K_RETURN, pygame.K_SPACE):
            if self.choosing is not None:
                self.choosing.toggle(self.selected)
                return None
            return ('star' if self.star_focus and self.starring() else 'tile', self.selected)
        index = next(i for i, record in enumerate(episodes) if record['id'] == self.selected)
        if (self.choosing is not None or self.locked is not None) and key == pygame.K_DOWN and index == len(episodes) - 1:
            self.act_focus = True                       # past the last row: the verb button (Add Content: ROADMAP 3.74)
            return None
        index = max(0, min(len(episodes) - 1, index + (1 if key == pygame.K_DOWN else -1)))
        self.selected = episodes[index]['id']
        self.reveal(self.selected)
        return None

    def absent_key(self, key):
        """The missing episodes' keys: Up and Down through the sets' headers too, Enter folds one or says how to add an
        episode; past the last, Add Content."""
        if key not in (pygame.K_UP, pygame.K_DOWN, pygame.K_RETURN, pygame.K_SPACE):
            return None
        entries = self.entries()[0]
        places = [record['id'] if record is not None else row.key for _, _, row, record in entries]
        enter = key in (pygame.K_RETURN, pygame.K_SPACE)
        if self.act_focus:
            if key == pygame.K_UP:
                self.act_focus = False
            return CHOICE_ACT if enter else None
        if not self.keyboard or self.selected not in places:
            self.keyboard, self.selected = True, self.selected if self.selected in places else places[0]
        elif enter:
            if self.selected in self.model.by_id:
                return ('locked', self.selected)
            self.expanded.symmetric_difference_update({self.selected})
        elif key == pygame.K_DOWN and self.selected == places[-1]:
            self.act_focus = True
            return None
        else:
            step = 1 if key == pygame.K_DOWN else -1
            self.selected = places[max(0, min(len(places) - 1, places.index(self.selected) + step))]
        top, height = entries[places.index(self.selected)][:2]
        self.scroll_y = max(min(self.scroll_y, top), top + height - self.list_height())
        self.clamp()
        return None

    # ------------------------------------------------------------ drawing

    def draw_icon(self, layer, cx, cy, saved, finished=False):
        """The pale blue play/pause icon a row carries instead of a preview (frames 101/96 of the APK's own
        pack 16, reproduced as flat shapes in their sampled colors -- see the module docstring); green, play or pause,
        once the episode has been played to its end (this fork's, owner 2026-11-19)."""
        ring = self.FINISHED_RING_COLOR if finished else self.ICON_RING_COLOR
        play = self.FINISHED_GLYPH_COLOR if finished else self.PLAY_COLOR
        pause = self.FINISHED_GLYPH_COLOR if finished else self.PAUSE_COLOR
        size = ICON_SIZE * S
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        center = (size / 2, size / 2)
        radius = ICON_SIZE / 2 * S
        pygame.draw.circle(surface, (*ring, self.RING_ALPHA), center, radius)
        pygame.draw.circle(surface, self.ICON_MIDDLE, center, radius - 4 * S)
        if saved:
            for dx in (-5, 5):
                bar = pygame.Rect(0, 0, 4 * S, 14 * S)
                bar.center = (center[0] + dx * S, center[1])
                pygame.draw.rect(surface, (*pause, self.PAUSE_ALPHA), bar, border_radius=2 * S)
        else:
            points = [(center[0] - 5 * S, center[1] - 8 * S), (center[0] - 5 * S, center[1] + 8 * S),
                      (center[0] + 8 * S, center[1])]
            pygame.draw.polygon(surface, (*play, self.PLAY_ALPHA), points)
        layer.blit(surface, (round(cx * S - size / 2), round(cy * S - size / 2)))

    def draw_lock(self, layer, cx, cy):
        """A locked row's icon, in the play icon's ring: a padlock, its shackle over a rounded body."""
        size = ICON_SIZE * S
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        center = (size / 2, size / 2)
        radius = ICON_SIZE / 2 * S
        pygame.draw.circle(surface, (*self.ICON_RING_COLOR, self.RING_ALPHA), center, radius)
        pygame.draw.circle(surface, self.ICON_MIDDLE, center, radius - 4 * S)
        colour = (*self.PLAY_COLOR, self.PLAY_ALPHA)
        body = pygame.Rect(0, 0, 14 * S, 11 * S)
        body.midtop = (center[0], center[1] - 1 * S)
        shackle = pygame.Rect(0, 0, 10 * S, 12 * S)
        shackle.midbottom = (center[0], center[1] + 3 * S)
        pygame.draw.ellipse(surface, colour, shackle, 2 * S)
        pygame.draw.rect(surface, colour, body, border_radius=2 * S)
        layer.blit(surface, (round(cx * S - size / 2), round(cy * S - size / 2)))

    def draw_absent(self, layer, cx, cy, newer):
        """A missing episode's icon, in the play icon's ring: a plus sign, or an arrow up where a newer version is out."""
        size = ICON_SIZE * S
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        center, radius = size / 2, ICON_SIZE / 2 * S
        pygame.draw.circle(surface, (*self.ICON_RING_COLOR, self.RING_ALPHA), (center, center), radius)
        pygame.draw.circle(surface, self.ICON_MIDDLE, (center, center), radius - 4 * S)
        colour, arm, half = (*self.PLAY_COLOR, self.PLAY_ALPHA), 8 * S, 2 * S
        if newer:
            points = ((0, -9), (8, 0), (3, 0), (3, 8), (-3, 8), (-3, 0), (-8, 0))
            pygame.draw.polygon(surface, colour, [(center + x * S, center + y * S) for x, y in points])
        else:
            pygame.draw.rect(surface, colour, (center - arm, center - half, 2 * arm, 2 * half))
            pygame.draw.rect(surface, colour, (center - half, center - arm, 2 * half, 2 * arm))
        layer.blit(surface, (round(cx * S - size / 2), round(cy * S - size / 2)))

    def draw_tick(self, layer, cx, cy, ticked):
        """A choice row's tick box: a rounded square in the icon ring's blue, filled with a white tick when ticked."""
        size = TICK_SIZE * S
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        box = surface.get_rect()
        colour = self.TICK_COLOR or self.ICON_RING_COLOR
        if ticked:
            pygame.draw.rect(surface, colour, box, border_radius=7 * S)
            points = [(box.w * .24, box.h * .52), (box.w * .42, box.h * .70), (box.w * .76, box.h * .32)]
            pygame.draw.lines(surface, (255, 255, 255), False, points, 4 * S)
        else:
            pygame.draw.rect(surface, self.ICON_MIDDLE[:3], box, border_radius=7 * S)
            pygame.draw.rect(surface, (*colour, self.RING_ALPHA + 60), box, 2 * S, border_radius=7 * S)
        layer.blit(surface, (round(cx * S - size / 2), round(cy * S - size / 2)))

    def draw_choice_footer(self, layer, back, act):
        """The choice's footer: how many are ticked between the back button and the verb button (dimmed and inert
        until something is ticked)."""
        chosen = len(self.choosing.chosen)
        button = pygame.Surface((BUTTON_SIZE[0] * S, BUTTON_SIZE[1] * S), pygame.SRCALPHA)
        self.draw_button(button, 0, 0, orange=True, label=self.choosing.verb,
                         pressed=self.pressed == CHOICE_ACT or (self.act_focus and self.choosing.can_act()))
        if not self.choosing.can_act():
            button.set_alpha(110)
        layer.blit(button, (act.x * S, act.y * S))
        text = f'{chosen} selected'
        width = act.left - back.right
        size = next((n for n in (menu_text.small(18) - i for i in range(8)) if self.measure(text, n) <= width - 8), 18)
        self.text(layer, text, size, back.right, back.centery - self.font(size).get_height() / S / 2,
                  color=self.TEXT_ROW_COLOR, outline=False, width=width)
        if self.choosing.can_act() and not (self.popup or self.alert):
            self.hits.append((act, CHOICE_ACT))

    def mark_width(self, mark):
        """The tag plate's width in points: 32, wider for a tag that needs it (the X360 translations' "X360")."""
        return max(menu_text.small(32), -(-self.font(menu_text.small(11)).size(mark)[0] // S) + 10)

    def draw_standard_mark(self, layer, x, y, mark='SD', color=None):
        """A small "SD" tag on episodes that come from the standard (non-HD) release; this player's own addition,
        restyled from the tile grid's dark plate to sit on this screen's white rows. Gray, so that blue is New
        Rules' own: an episode translated from another SHS game shows its game's tag ("NR") in its game's colour
        (owner, 2026-10-25)."""
        width, height = self.mark_width(mark), menu_text.small(18)         # (`y`: Normal's top, 18 points tall)
        color = STANDARD_MARK_COLOR if color is None else color
        plate = pygame.Surface((round(width * S), round(height * S)), pygame.SRCALPHA)
        pygame.draw.rect(plate, (*color, 30), plate.get_rect(), border_radius=6 * S)
        pygame.draw.rect(plate, (*color, 200), plate.get_rect(), max(1, S), border_radius=6 * S)
        text = self.font(menu_text.small(11)).render(mark, True, color)
        plate.blit(text, text.get_rect(center=plate.get_rect().center))
        layer.blit(plate, (x * S, (y + 9 - height / 2) * S))

    def draw_header(self, layer, row, rect):
        # `episode_index.build_rows()` title-cases every row's own label (`MEGA PACKS` -> `Mega Packs`) before
        # storing it, but `PickerModel.mega_label` keeps the raw string it was passed -- an exact `==` here never
        # matched, so every header, including Mega Packs itself, always drew blue (`build_rows()`'s own sort key
        # already compares case-insensitively for the same reason; this needs to as well).
        color = (self.MEGA_HEADER_COLOR if row.title.casefold() == self.model.mega_label.casefold()
                 else self.HEADER_COLOR)
        if self.absent and self.keyboard and self.selected == row.key and not self.act_focus:
            color = tuple(round(c + (255 - c) * .35) for c in color[:3])        # (absent_key's place)
        pygame.draw.rect(layer, color, (rect.x * S, rect.y * S, rect.width * S, rect.height * S))
        cx, cy = rect.x + 22, rect.centery
        points = ([(cx - 5, cy - 3), (cx + 5, cy - 3), (cx, cy + 4)] if self.is_open(row)
                  else [(cx - 4, cy - 5), (cx - 4, cy + 5), (cx + 5, cy)])
        pygame.draw.polygon(layer, (255, 255, 255), [(round(px * S), round(py * S)) for px, py in points])
        title, size, small = row.title.upper(), menu_text.px(HEADER_TEXT), menu_text.small(COUNT_TEXT)
        # A long header (Reading Order's "The New Girl - Season 1: Cheerleading Crush") smaller, clear of the arrow and count
        while size > 14 and self.measure(title, size) > rect.width - 2 * HEADER_INSET:
            size -= 1
        self.text(layer, title, size, rect.x, rect.y + (rect.height - size - 4) / 2,
                  color=(255, 255, 255), width=rect.width, outline=False)
        count = str(len(self.row_episodes(row)))
        width = self.measure(count, small)
        self.text(layer, count, small, rect.right - 16 - width, rect.y + (rect.height - small - 4) / 2,
                  color=(255, 255, 255), outline=False)
        if self.absent:             # (most of these are folded, one right under another)
            pygame.draw.line(layer, self.LIST_FILL, (rect.x * S, (rect.bottom - 1) * S), (rect.right * S, (rect.bottom - 1) * S), S)
        self.hits.append((rect, ('toggle', row.key)))

    def line_height(self, points):
        """A line of text's height at `points`, in points (its font's own)."""
        return self.font(points).get_height() / S

    def title_lines(self, title, width):
        """(points, lines) of a row's title: one line at Menu Text Size, or a long one's two, smaller where two don't hold
        it."""
        size = menu_text.px(TITLE_SIZE)
        if self.measure(title, size) <= width:
            return size, [title]
        # (one just too long: a line a little smaller, down to the two lines' size, not that size at once)
        for points in range(int(size), TWO_LINE_SIZE - 1, -1):
            if self.measure(title, points) <= width:
                return points, [title]
        size = min(size, TWO_LINE_SIZE)
        for points in (size, size - 2, size - 4):
            lines = self.wrap(title, points, width)
            if len(lines) <= 2:
                return points, lines
        return points, self.wrap(title, points, width, 2)

    def draw_row(self, layer, record, rect, alternate):
        selected = self.keyboard and record['id'] == self.selected
        color = self.SELECTED_COLOR if selected else self.ROW_COLORS[0 if alternate else 1]
        pygame.draw.rect(layer, color, (rect.x * S, rect.y * S, rect.width * S, rect.height * S))
        pygame.draw.line(layer, self.SEPARATOR_COLOR, (rect.x * S, (rect.bottom - 1) * S),
                         (rect.right * S, (rect.bottom - 1) * S), max(1, S))
        right = rect.right - 16
        icon_cx = right - ICON_SIZE / 2
        if self.choosing is not None:
            self.draw_tick(layer, icon_cx, rect.centery, record['id'] in self.choosing.chosen)
        elif self.absent:
            self.draw_absent(layer, icon_cx, rect.centery, self.model.missing[record['id']].version)
        elif self.locked is not None:
            self.draw_lock(layer, icon_cx, rect.centery)
        else:
            self.draw_icon(layer, icon_cx, rect.centery, record['id'] in self.saved, record['id'] in self.finished)
        right = icon_cx - ICON_SIZE / 2 - 10
        if self.choosing is None and self.locked is None:
            # The best-score trophy (C4, mock-up A): beside the play button, the info button and tags left of it.
            from .trophy_icon import draw_trophy, shown
            state = shown(self.show_trophies, record['id'], self.trophies, self.eligible)
            if state is not None:
                width = TROPHY_SIZE * 28 / 26
                draw_trophy(layer, (right - width / 2) * S, rect.centery * S, TROPHY_SIZE * S, state == 'earned')
                right -= width + 8
            # How much of it is read (owner, 2026-12-06, from a tester's idea; ROADMAP 3.65): "73%" beside the trophy, once
            # started and until all of it is read (none for a story of unread.UNCOUNTED_PACKS).
            percent = getattr(self.model, 'read_percent', None)
            read = percent(record, (self.read_lines or {}).get(record['id'])) if percent is not None else None
            if read is not None:
                label = f'{read}%'
                small = menu_text.small(READ_SIZE)
                width = self.measure(label, small)
                self.text(layer, label, small, right - width, rect.y + (rect.height - self.line_height(small)) / 2,
                          color=self.TEXT_ROW_COLOR, outline=False, alpha=ROW_SUBTITLE_ALPHA)
                right -= width + 8
        info = None
        if self.model.has_info(record) and self.choosing is None:
            # The info button (this fork), left of the play / pause icon.
            info = pygame.Rect(0, 0, ICON_SIZE, ICON_SIZE)
            info.center = (round(right - ICON_SIZE / 2), rect.centery)
            self.draw_info_icon(layer, right - ICON_SIZE / 2, rect.centery, ICON_SIZE)
            right -= ICON_SIZE + 10
        dsi = self.model.dsi_mark(record) if hasattr(self.model, 'dsi_mark') else None
        if dsi is not None:
            # The DSi tag (this fork's, owner 2026-11-15): with "DSi Backgrounds" on, an episode that shows them, next to
            # the play button; SD (or another game's tag) beside it. The tile grid shows none.
            right -= self.mark_width(dsi)
            self.draw_standard_mark(layer, right, rect.y + (rect.height - 18) / 2, dsi, self.model.dsi_mark_color())
            right -= 8
        mark = self.model.mark(record)
        if mark is not None:
            right -= self.mark_width(mark)
            self.draw_standard_mark(layer, right, rect.y + (rect.height - 18) / 2, mark, self.model.mark_color(record))
            right -= 8
        # The star (ROADMAP 3.84), left of the title: gold once the episode is a favorite
        starring = self.starring()
        text_x = rect.x + 18 + (STAR_COLUMN if starring else 0)
        if starring:
            from .star_icon import draw_star
            cx = rect.x + 14 + STAR_SIZE / 2
            if selected and self.star_focus:
                pygame.draw.circle(layer, self.TEXT_ROW_COLOR, (cx * S, rect.centery * S), (STAR_SIZE / 2 + 6) * S, 2 * S)
            draw_star(layer, cx * S, rect.centery * S, STAR_SIZE * S, record['id'] in self.favorites, self.TEXT_ROW_COLOR)
        text_width = right - text_x
        size, titles = self.title_lines(self.model.label(record), text_width)
        subtitle = self.model.subtitle(record)
        line = self.line_height(size)
        step = line * TWO_LINE_PITCH
        title_height = line + step * (len(titles) - 1)
        below = 0
        if subtitle:
            # (a long one smaller, as far as Normal's, before it's cut)
            small = menu_text.small(SUBTITLE_SIZE)
            while small > SUBTITLE_SIZE and self.measure(subtitle, small) > text_width:
                small = max(SUBTITLE_SIZE, small - 1)
            below = SUBTITLE_GAP + self.line_height(small)
        title_y = rect.y + (rect.height - (title_height + below)) / 2
        for index, title in enumerate(titles):
            self.text(layer, title, size, text_x, title_y + index * step, color=self.TEXT_ROW_COLOR, outline=False)
        if subtitle:
            subtitle = self.wrap(subtitle, small, text_width, 1)[0]
            self.text(layer, subtitle, small, text_x, title_y + title_height + SUBTITLE_GAP,
                     color=self.TEXT_ROW_COLOR, outline=False, alpha=ROW_SUBTITLE_ALPHA)
        self.hits.append((rect, ('locked' if self.locked is not None else 'tile' if self.choosing is None else 'pick',
                                 record['id'])))
        if starring:
            self.hits.append((pygame.Rect(rect.x, rect.y, STAR_COLUMN + 14, rect.height), ('star', record['id'])))
        if info is not None:                  # after the row's own hit, so it wins
            self.hits.append((info.inflate(8, 8), ('info', record['id'])))

    ROW_STORE_SIZE = 96             # rows kept drawn (a screen holds about 16): a scroll back finds them too

    def row_store(self, key):
        """The rows drawn so far, each kept apart while the list shows them the same (`draw`'s key without the scroll,
        the place or the open groups), or None where rows can't be kept: a scroll then draws only the rows coming into
        view (every visible row drawn again each frame was ~10 ms of an All Episodes frame on the g54, 2026-12-10).
        Only for opaque rows, so a kept row put back is the row drawn in place."""
        if key is None or not all(len(colour) == 3 or colour[3] == 255
                                  for colour in (*self.ROW_COLORS, self.SELECTED_COLOR)):
            return None
        look = key[2:3] + key[4:]                      # (draw's key: clip, scroll, selection, open groups, the rest)
        store = self.__dict__.get('_row_store')
        if store is None or store[0] != look:
            from collections import OrderedDict
            store = self._row_store = (look, OrderedDict())
        return store[1]

    def kept_row(self, layer, rows, record, rect, alternate):
        """`draw_row` from the row store: drawn once on a clear picture of the row's size, then put back where the row
        is, its hit areas moved with it."""
        name = (record['id'], alternate, rect.x, rect.width, rect.height)
        kept = rows.get(name)
        if kept is None:
            picture = pygame.Surface(((rect.right) * S, rect.height * S), pygame.SRCALPHA)
            hits, self.hits = self.hits, []
            try:
                self.draw_row(picture, record, pygame.Rect(rect.x, 0, rect.width, rect.height), alternate)
                own = self.hits
            finally:
                self.hits = hits
            # (kept without an alpha channel: the row is opaque, and an opaque picture is copied in, not blended)
            kept = rows[name] = (picture.subsurface((rect.x * S, 0, rect.width * S, rect.height * S)).convert(), own)
            if len(rows) > self.ROW_STORE_SIZE:
                rows.popitem(last=False)
        else:
            rows.move_to_end(name)
        picture, own = kept
        layer.blit(picture, (rect.x * S, rect.y * S))
        self.hits.extend((hit.move(0, rect.y), command) for hit, command in own)

    def draw_panel(self, layer, panel):
        """The card's own translucent base layer (`PANEL_ALPHA`); rows and headers paint fully opaque over it."""
        surface = pygame.Surface((panel.width * S, panel.height * S), pygame.SRCALPHA)
        box = surface.get_rect()
        pygame.draw.rect(surface, (*dark_mode.pick(PANEL_FILL, dark_mode.HEAD), PANEL_ALPHA), box, border_radius=PANEL_RADIUS * S)
        pygame.draw.rect(surface, (*self.BORDER_COLOR, PANEL_ALPHA), box, PANEL_BORDER * S, border_radius=PANEL_RADIUS * S)
        layer.blit(surface, (panel.x * S, panel.y * S))

    def base_layer(self, backdrop, title):
        """The layer a frame starts from: the backdrop with the card (the game's menu card, or this list's own panel)
        and its title drawn on it. Kept while nothing it shows changes: rebuilt every frame it was most of an idle
        list's frame on the g54 (2026-11-30)."""
        dim = self.card is None
        key = None
        if self.under is not None and not backdrop:
            return self.flat_layer(title)
        if backdrop:
            source = self.backdrop(self.height) if dim else self.plain_backdrop()
            geometry = self.card_layout() if self.card is not None else (self.extra,)
            key = ((round(self.width * S), round(self.height * S)), id(source), id(self.card), geometry, title,
                   self.TITLE_COLOR, dark_mode.on())
            kept = self.__dict__.get('_base')
            if kept is not None and kept[0] == key and self.canvas.get_size() == kept[1].get_size():
                self.canvas.blit(kept[1], (0, 0))
                return self.canvas
        else:
            # On a clear layer (the chooser's lists: AppScreens.draw_choice), the card kept too, copied whole in place of
            # the layer's clearing and the card drawn afresh (All Episodes on the g54, owner 2026-12-09)
            geometry = self.card_layout() if self.card is not None else (self.extra,)
            key = ('clear', (round(self.width * S), round(self.height * S)), dim, id(self.card), geometry, title,
                   self.TITLE_COLOR, dark_mode.on())
            kept = self.__dict__.get('_clear_base')
            if kept is not None and kept[0] == key:
                own = getattr(self, 'see_through', None)
                if own is None or own is kept[1] or own.get_size() != kept[1].get_size() or pygame.native():
                    self.see_through = kept[1].copy()
                else:
                    # (into the same layer, not a new one each frame: audit speed I-4. The kept one doesn't blend: _clear_base)
                    own.blit(kept[1], (0, 0))
                return self.see_through
        layer = self.begin_layer(backdrop, dim=dim)
        if self.card is not None:
            # The game's own menu card (see the module docstring): its header, its footer rule and its back button.
            from .desktop_pause_hd import BORDER, FOOT, PANEL_W, PANEL_X
            top, header, bottom = self.card_layout()
            self.card.panel(layer, top, bottom, title, header=header)
            for rule in (top + header, bottom - FOOT):
                self.card.rect(layer, self.card.SEPARATOR_COLOR, (PANEL_X + BORDER, rule, PANEL_W - 2 * BORDER, 1))
        else:
            panel = pygame.Rect(PANEL_MARGIN_X, PANEL_TOP, FRAME[0] - 2 * PANEL_MARGIN_X, PANEL_BOTTOM + self.extra - PANEL_TOP)
            self.draw_panel(layer, panel)
            self.text(layer, title, TITLE_POINTS, panel.x, panel.y + (TITLE_HEIGHT - TITLE_POINTS - 6) / 2,
                     color=self.TITLE_COLOR, width=panel.width, outline=False)
            divider_y = panel.y + TITLE_HEIGHT
            pygame.draw.line(layer, self.BORDER_COLOR, ((panel.x + 10) * S, divider_y * S),
                             ((panel.right - 10) * S, divider_y * S), max(1, S))
        if key is not None:
            if backdrop:
                self._base = (key, layer.copy())
            else:
                self._clear_base = (key, layer.copy())
                if not pygame.native():
                    self._clear_base[1].set_alpha(None)         # (copied in whole, clear parts and all)
        return layer

    under = None                # an opaque picture for a clear layer's list to be drawn right on (AppScreens.draw): `flat_layer`

    def flat_layer(self, title):
        """The clear layer's start already on `under`, opaque: the page's own clearing, its backdrop and the blend of one over
        the other are one copy (All Episodes on the g54, 2026-12-30: 16 ms a frame at the phone's best, 24 on its small
        cores)."""
        geometry = self.card_layout() if self.card is not None else (self.extra,)
        key = (id(self.under), self.under.get_size(), id(self.card), geometry, title, self.TITLE_COLOR, dark_mode.on())
        kept = self.__dict__.get('_flat_base')
        if kept is None or kept[0] != key:
            under, self.under = self.under, None
            try:
                clear = self.base_layer(False, title)
            finally:
                self.under = under
            flat = under.copy()
            flat.blit(clear, (0, 0))
            kept = self._flat_base = key, flat, flat.copy()
        kept[2].blit(kept[1], (0, 0))
        return kept[2]

    HELD_MS = 5000                  # (no previews to come: its read counts are in the key)

    def held_key(self):
        """The list under a card is redrawn for what changes there (scrolling an episode's mini-games was 23 ms a frame on
        the g54, the list's own 16: 2026-12-30)."""
        return super().held_key() + (id(self.under), getattr(self.model, 'counted', 0), id(self.read_lines), menu_text.size())

    def draw(self, *, backdrop=True):
        """Render into the 2x canvas; returns it. `self.hits` lists the clickable rectangles (points). With
        `backdrop` off it renders onto a transparent layer instead (`begin_layer`)."""
        self.coast()
        self.clamp()
        self._holding = backdrop or self.under is not None and not pygame.native()
        if self._holding and self.draw_held():
            return self._held[3]
        self.hits = []
        strings = self.strings()
        title = self.title_text()
        layer = self.base_layer(backdrop, title)
        if self.card is not None:
            from .desktop_pause_hd import PANEL_W, PANEL_X
            top, header, bottom = self.card_layout()
        # Inset clear of the card's rounded corners; the height is `list_height()`'s, so the scroll clamp matches.
        list_rect = self.list_area()
        clip = pygame.Rect(list_rect.x * S, list_rect.y * S, list_rect.width * S, list_rect.height * S)
        # The rows as drawn, with their hit areas, kept while nothing they show changes (the rows redrawn every frame were
        # half of a list's frame on the g54, 2026-11-30: a 28 ms median). Kept only once the list has stood still a frame,
        # so a scroll or a glide doesn't copy each frame; never for the tick lists, a locked list, or while DSi marks may
        # still arrive from their background measuring. A read count made in the background draws them again (its row's
        # percentage: ROADMAP 3.65).
        key = None
        if self.choosing is None and self.locked is None and not getattr(self.model.library, 'dsi_backgrounds', False):
            key = (tuple(clip), self.scroll_y, self.keyboard and self.selected,
                   (frozenset(self.expanded), self.search and self.search.words()), id(self.model),
                   id(self.saved), len(self.saved), id(self.finished), len(self.finished), id(self.trophies),
                   len(self.trophies), id(getattr(self, 'eligible', None)), self.show_trophies, id(self.card),
                   getattr(self.model, 'counted', 0), id(self.read_lines), frozenset(self.favorites),
                   self.keyboard and self.star_focus, dark_mode.on(), menu_text.size())
        kept = self.__dict__.get('_rows')
        if key is not None and kept is not None and kept[0] == key:
            layer.blit(kept[1], clip.topleft)
            self.hits.extend(kept[2])
        else:
            first_hit = len(self.hits)
            layer.set_clip(clip)
            pygame.draw.rect(layer, self.LIST_FILL, clip)
            rows = self.row_store(key)
            for (top, height, row, record), alternate in self.visible(self.scroll_y,
                                                                      self.scroll_y + list_rect.height):
                y = list_rect.y + top - self.scroll_y
                rect = pygame.Rect(list_rect.x, y, list_rect.width, height)
                if record is None:
                    self.draw_header(layer, row, rect)
                elif rows is None:
                    self.draw_row(layer, record, rect, alternate)
                else:
                    self.kept_row(layer, rows, record, rect, alternate)
            layer.set_clip(None)
            if self.finding() and not self.shown_rows():
                self.text(layer, NONE_FOUND, menu_text.px(TITLE_SIZE), list_rect.x, list_rect.y + 40,
                          color=self.TEXT_ROW_COLOR, outline=False, width=list_rect.width, alpha=ROW_SUBTITLE_ALPHA)
            if key is not None and self.__dict__.get('_rows_last') == key:
                rows = layer.subsurface(clip).copy()
                if not pygame.native():
                    rows.set_alpha(None)                        # (what is there, put back whole: nothing to blend)
                self._rows = (key, rows, self.hits[first_hit:])
            self._rows_last = key
        dim = bool(self.popup or self.alert)
        if self.card is not None:
            back = self.card.back_button(layer, bottom)
            restore = pygame.Rect(0, 0, *BUTTON_SIZE)
            restore.bottomright = (PANEL_X + PANEL_W - 14, bottom - 13)
        else:
            back = pygame.Rect(BACK_X, self.button_y, *BUTTON_SIZE)
            restore = pygame.Rect(FRAME[0] - BACK_X - BUTTON_SIZE[0], self.button_y, *BUTTON_SIZE)
            self.draw_button(layer, back.x, back.y, pressed=self.pressed == ('back',))
        if self.choosing is not None:
            self.draw_choice_footer(layer, back, restore)
        elif self.locked is not None:
            self.draw_button(layer, restore.x, restore.y, orange=True, label=self.LOCKED_VERB,
                             pressed=self.pressed == CHOICE_ACT or self.act_focus)
            if not dim:
                self.hits.append((restore, CHOICE_ACT))
        elif self.show_restore:
            self.draw_button(layer, restore.x, restore.y, orange=True, label=strings[self.RESTORE],
                             pressed=self.pressed == ('restore',))
        elif self.sortable():
            # On Demand's sort button (owner, 2026-12-05), in Restore's place, named for the list's sort
            from .episode_sorting import sort_name
            restore = pygame.Rect(restore.right - SORT_BUTTON_WIDTH, restore.y, SORT_BUTTON_WIDTH, restore.height)
            self.draw_button(layer, restore.x, restore.y,
                             label=sort_name(self.model.sort, getattr(self.model, 'flat_list', False)),
                             pressed=self.pressed == SORT_MENU, width=SORT_BUTTON_WIDTH)
            if not dim:
                self.hits.append((restore, SORT_MENU))
        if self.checkable():
            check = pygame.Rect(CHECK_CENTRE - SEARCH_BUTTON_WIDTH // 2, restore.y, SEARCH_BUTTON_WIDTH, BUTTON_SIZE[1])
            self.draw_button(layer, check.x, check.y, label=' ', width=check.width, pressed=self.pressed == RESTORE)
            ui = getattr(self, 'ui', None)
            self.draw_restore_arrow(layer, check.centerx, check.centery - 1,
                                    getattr(ui, 'PILL_TEXT', (255, 255, 255)) if ui is not None else (255, 255, 255))
            if not dim:
                self.hits.append((check, RESTORE))
        if self.searchable():
            self.draw_search(layer, list_rect, restore.y, dim)
        if not dim:
            self.hits.append((back, ('back',)))
            if self.show_restore:
                self.hits.append((restore, ('restore',)))
        self.draw_overlay(layer, strings)
        return layer

    def draw_search(self, layer, area, button_y, dim):
        """The footer's magnifier, and while a search is open its field over the rows (`area`) and a controller's keys under
        them."""
        centre = SEARCH_BESIDE_CENTRE if self.checkable() else SEARCH_BUTTON_CENTRE
        button = pygame.Rect(centre - SEARCH_BUTTON_WIDTH // 2, button_y, SEARCH_BUTTON_WIDTH, BUTTON_SIZE[1])
        search = self.search
        self.draw_button(layer, button.x, button.y, label=' ', width=button.width,
                         pressed=self.pressed == SEARCH or (search is not None and search.typing))
        ui = getattr(self, 'ui', None)
        self.draw_magnifier(layer, button.centerx, button.centery - 1, 16,
                            getattr(ui, 'PILL_TEXT', (255, 255, 255)) if ui is not None else (255, 255, 255))
        hits = [(button, SEARCH)]
        if search is not None:
            card, ink = self.card, self.card.entry_ink()
            strip = pygame.Rect(area.x, area.y - self.search_height(), area.width, self.search_height())
            card.rect(layer, self.LIST_FILL, strip)
            field = pygame.Rect(strip.x + 16, strip.y + SEARCH_GAP, strip.width - 32, strip.height - 2 * SEARCH_GAP)
            card.rows_field(layer, field)
            faint = tuple(round(a * .4 + b * .6) for a, b in zip(ink[:3], self.LIST_FILL[:3]))      # (a skin's rule may not show)
            pygame.draw.rect(layer, faint, [v * S for v in field], max(1, 2 * S), border_radius=10 * S)
            card.rect(layer, card.SEPARATOR_COLOR, (strip.x, strip.bottom - 1, strip.width, 1))
            self.draw_magnifier(layer, field.x + 25, field.centery, 11, ink)
            size, left, room = menu_text.px(SEARCH_TEXT), field.x + 46, field.width - 46 - 54
            y = field.centery - card.cap_offset(size, self.font(size))
            shown = search.query
            while shown and self.measure(shown, size) > room:
                shown = shown[1:]                       # (a long one's end, where the typing is)
            self.text(layer, shown or HINT, size, left + (0 if shown else 4), y, color=ink, outline=False,
                      alpha=255 if shown else 120)
            if search.typing:
                caret = left + (self.measure(shown, size) + 2 if shown else -2)
                card.rect(layer, card.TITLE_COLOR, (caret, field.y + 11, 3, field.height - 22))
            cross = pygame.Rect(field.right - 50, field.y, 50, field.height)
            x, y, r = cross.centerx, cross.centery, 8
            for a, b in (((x - r, y - r), (x + r, y + r)), ((x - r, y + r), (x + r, y - r))):
                pygame.draw.line(layer, ink, (round(a[0] * S), round(a[1] * S)), (round(b[0] * S), round(b[1] * S)),
                                 max(2, round(3 * S)))
            hits += [(field, SEARCH), (pygame.Rect(cross.x, strip.y, strip.right - cross.x, strip.height), CLOSE)]
            if search.typing and search.keyboard is not None:
                card.draw_keys(layer, hits, area.bottom, search.keyboard, search.query, KEY)
        if not dim:
            self.hits.extend(hits)

    @staticmethod
    @lru_cache(maxsize=4)
    def restore_arrow(color):
        """Restore's arrow: most of a ring, turning back on itself (drawn large, then made small: its edges are smooth)."""
        from math import cos, pi, sin
        size, big = 34 * S, 4 * 34 * S
        surface = pygame.Surface((big, big), pygame.SRCALPHA)
        surface.fill((*color[:3], 0))
        unit = big / 34
        point = lambda angle, radius: (big / 2 + radius * unit * cos(angle), big / 2 + radius * unit * sin(angle))
        # (from the arrow's head at the upper left, clockwise over the top and round to the lower left)
        angles = [(-.78 + i / 40 * 1.55) * pi for i in range(41)]
        pygame.draw.polygon(surface, color, [point(a, 13) for a in angles] + [point(a, 9) for a in reversed(angles)])
        head = angles[0]
        tip = point(head - .52, 11)
        pygame.draw.polygon(surface, color, [tip, point(head + .12, 17.5), point(head + .12, 4.5)])
        return pygame.transform.smoothscale(surface, (size, size))

    def draw_restore_arrow(self, layer, x, y, color):
        picture = self.restore_arrow(tuple(color[:3]))
        layer.blit(picture, (round(x * S) - picture.get_width() // 2, round(y * S) - picture.get_height() // 2))

    @staticmethod
    def draw_magnifier(layer, x, y, radius, color):
        """A magnifying glass, its ring and handle centred on (x, y)."""
        ring, width = radius * .72, max(2, round(radius * .3 * S))
        cx, cy = x - radius * .25, y - radius * .25
        pygame.draw.circle(layer, color, (round(cx * S), round(cy * S)), round(ring * S), width)
        near, far = ring * .78, radius * 1.15
        pygame.draw.line(layer, color, (round((cx + near) * S), round((cy + near) * S)),
                         (round((cx + far) * S), round((cy + far) * S)), round(width * 1.3))

    def draw_message(self, layer):
        if isinstance(self.alert, SortMenu):
            self.draw_sort_menu(layer, self.alert)
        else:
            super().draw_message(layer)

    def draw_tick_mark(self, layer, cx, cy):
        """The current sort's tick inside its button, in the button's text colour (a Story UI skin's pills have no orange
        one to mark it by: seen on the g54, 2026-12-05)."""
        ui = getattr(self, 'ui', None)
        color = getattr(ui, 'PILL_TEXT', (255, 255, 255)) if ui is not None else (255, 255, 255)
        points = [(cx - 9, cy), (cx - 3, cy + 7), (cx + 10, cy - 8)]
        pygame.draw.lines(layer, color, False, [(round(x * S), round(y * S)) for x, y in points], max(2, round(3.5 * S)))

    def sort_label(self, layer, label, rect):
        """A two-column sort button's label, white as draw_button's, in the room right of the current sort's tick (the
        largest size up to 28 points that fits)."""
        room = rect.width - SORT_TICK_ROOM - 10
        size = 28
        text = self.font(size).render(label, True, (255, 255, 255))
        while text.get_width() > room * S and size > 16:
            size -= 2
            text = self.font(size).render(label, True, (255, 255, 255))
        center = ((rect.x + SORT_TICK_ROOM + room / 2) * S, (rect.y + BUTTON_SIZE[1] / 2 - 2) * S)
        layer.blit(text, text.get_rect(center=center))

    def draw_sort_menu(self, layer, menu):
        """The sort menu on the alert's card: its title, a button per sort (the current one orange; the keyboard's highlight
        drawn pressed), and the back button below them."""
        from .desktop_episode_picker import CARD
        from .episode_sorting import sort_name
        flat = getattr(self.model, 'flat_list', False)
        self.draw_card(layer)
        left, top = self.card_top_left
        # (four sorts as first laid out; five, with Trophies, closer together to keep the back button on the card; six,
        # with Unread, in two columns of three;
        rows = sort_menu_rows(menu)
        # seven, with Favorites (ROADMAP 3.84), in two of four)
        title_y, first, step, back_y = ((26, 86, 64, 359) if len(menu.sorts) <= 4 else (18, 66, 61, 376)
                                        if rows == len(menu.sorts) else (26, 86, 80, 359) if rows == 3
                                        else (20, 78, 68, 366))
        width = SORT_OPTION_WIDTH if rows == len(menu.sorts) else (CARD[0] - 3 * SORT_COLUMN_GAP) // 2
        heading = self.font(32).render(SORT_TITLE, True, self.TEXT_COLOR)
        layer.blit(heading, heading.get_rect(midtop=(FRAME[0] // 2 * S, (top + title_y) * S)))
        # A tap outside the card closes it (the whole frame, under the card's own buttons).
        self.hits.append((self.frame_rect.move(-(self.width - FRAME[0]) // 2, 0), ('dismiss',)))
        for index, sort in enumerate(menu.sorts):
            column, row = divmod(index, rows)
            x = (left + (CARD[0] - width) // 2 if rows == len(menu.sorts)
                 else left + SORT_COLUMN_GAP + column * (width + SORT_COLUMN_GAP))
            rect = pygame.Rect(x, top + first + row * step, width, BUTTON_SIZE[1])
            command = ('sort', sort)
            two = rows < len(menu.sorts)
            self.draw_button(layer, rect.x, rect.y, orange=sort == menu.current,
                             label=' ' if two else sort_name(sort, flat),
                             pressed=self.pressed == command or (self.keyboard and menu.focus == index), width=width)
            if two:
                self.sort_label(layer, sort_name(sort, flat), rect)
            if sort == menu.current:
                self.draw_tick_mark(layer, rect.x + 30, rect.centery - 2)
            self.hits.append((rect, command))
        back = pygame.Rect(FRAME[0] // 2 - BUTTON_SIZE[0] // 2, top + back_y, *BUTTON_SIZE)
        self.draw_button(layer, back.x, back.y, pressed=self.pressed == ('dismiss',))
        self.hits.append((back, ('dismiss',)))
