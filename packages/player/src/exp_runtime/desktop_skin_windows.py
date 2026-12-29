"""shshd-runtime: the menu engine's windows in a Story UI skin (desktop_ch_ui.ChUi), for either game: Cause of Death's in
the Claire Hart skins (CLAIRE_HART_SKIN_PLAN.md; owner, 2026-11-21 and 2026-12-01, V120_PLAN.md H3) and SHS HD's in an
SHS add-on game's (High School Story's; owner, 2026-12-08: the end menu and the Yes / No windows were the last screens
without it).

An alert or a notice ("Exit Game?", "Delete Saved Game?", Data Management's questions) is the skin's own Yes/No popup
(`ChUi.window`): its backing scaled whole, the title and message in its colours, its pills for the buttons. A list with no
message (the end menus' "Miss An Episode?" and "Want More Content?") takes its pause menu's panel and rows (`draw_list`).
Info pages, and a list with a message, keep the game's card. The places, sizes and taps stay.

`StorySkinWindows` sits before the windows class in the bases: CoD's `CodMenuWindows`, SHS HD's `SkinnedMenuWindows`
below. Without a skin every method is the windows' own.
"""
from types import SimpleNamespace

from . import graphics as pygame
from . import menu_text

from .desktop_hd_menu import HdMenuWindows
from .hd_ui import BUTTON_SIZE, FRAME, S
from .menu_engine import NO_STRING
from .up_next import PICTURE_POINTS, ROW as UP_NEXT_ROW


class StorySkinWindows:
    skin_from_art = False           # an episode's windows ("Exit Game?" over a story): its skin, by its resources

    def skin(self):
        """The skin's pieces for these windows, or None: the screens with no episode take the menus' skin (the game open
        wearing its own, or Story UI's skin by name: ContentLibrary.menu_skin); an episode's windows its own."""
        from .desktop_ch_ui import ChUi
        resources = getattr(self.art, 'resources', None) if self.skin_from_art else None
        return ChUi.of(resources) if resources is not None else ChUi.of(self.library)

    def list_menu(self):
        """The skinned pause menu (desktop_pause_skin.StorySkinPause) that draws a list's panel and rows."""
        raise NotImplementedError

    def draw(self, layer, menu_id, *, variables=None, pressed=None, body_scroll=0):
        ui = self.skin()
        menu = self.data.menu(menu_id)
        kind = self.kind_of(menu)
        if ui is not None and kind == 'list' and menu.message == NO_STRING:
            return self.draw_list(layer, menu_id, variables, pressed)
        if ui is None or kind not in ('alert', 'notice'):
            return super().draw(layer, menu_id, variables=variables, pressed=pressed, body_scroll=body_scroll)
        return self.draw_popup(ui, layer, menu_id, variables, pressed)

    def draw_list(self, layer, menu_id, variables, pressed):
        """The pause menu's panel with the title on its tab, a row per item, the held or focused one lit, and a footer
        button as the skin's pill. The rows keep the card's height (Menu Text Size's) and their taps."""
        from .desktop_pause_hd import BACK, FOOT, HEADER, PANEL_W, PANEL_X, TALL
        menu, items = self.data.menu(menu_id), self.items(menu_id)
        footer = next((a for a in items if getattr(a, 'is_footer_button', False)), None)
        rows = [a for a in items if a is not footer]
        title = self.text_for(menu.title, variables)
        pause = self.list_menu()
        frame = layer.get_height() / S
        room, first, lines = frame - 2 * TALL[0] - HEADER - FOOT, 0, ()
        if rows and rows[0] is UP_NEXT_ROW:             # (taller, for its picture: ROADMAP 3.80)
            px, lines, pitch = self.up_next_text(pause, room - pause.row_height(len(rows) - 1, room) * (len(rows) - 1))
            first = self.up_next_height(pitch, lines) + self.row_rim(pause)
        plain = rows[1:] if first else rows
        row = pause.row_height(len(plain), room - first)
        total = HEADER + first + row * len(plain) + FOOT
        top = (frame - total) / 2
        y = pause.panel(layer, top, top + total, title)
        self.hits, self.body_rect = [], None
        if first:
            lit = pressed == ('item', UP_NEXT_ROW.id)
            self.draw_up_next(layer, pause, y, first, px, lines, pitch, lit)
            self.hits.append((pygame.Rect(PANEL_X, round(y), PANEL_W, first), ('item', UP_NEXT_ROW.id)))
            y += first
        for index, action in enumerate(plain):
            pause.row(layer, y + index * row, self.item_label(action, variables), height=row,
                      lit=pressed == ('item', action.id), across=pause.LIST_ROOM)
            self.hits.append((pygame.Rect(PANEL_X, round(y + index * row), PANEL_W, row), ('item', action.id)))
        if footer is not None:
            ui = pause.ui
            box = pygame.Rect(PANEL_X + BACK[0], round(top + total - BACK[1] - BUTTON_SIZE[1]), *BUTTON_SIZE)
            held = pressed == ('item', footer.id)
            layer.blit(ui.pill((box.width * S, box.height * S), box.height * S / 57, 'pressed' if held else 'idle'),
                       (box.x * S, box.y * S))
            label = self.item_label(footer, variables)
            if label:
                ui.text(layer, label, 26 * S * pause.SKIN_TEXT, ui.PILL_TEXT, (box.centerx * S, box.centery * S))
            else:
                ui.arrow(layer, ((box.centerx - 4) * S, (box.centery - 1) * S), S)
            self.hits.append((box, ('item', footer.id)))
        return dict(menu=menu, kind='list', title=[title], message=[], items=items, rows=[], top=top, total=total)

    def up_next_text(self, pause, room):
        """(points, the title's lines, their pitch) of the Up Next row in the skin, at Menu Text Size as far as it fits `room`."""
        from .desktop_pause_hd import ROW_PX
        width = self.up_next_room(pause.LIST_ROOM)

        def measured():
            px = menu_text.px(ROW_PX)
            return (px, *pause.label_lines(self.up_next.title, px, width))

        def fits():
            _px, lines, pitch = measured()
            return self.up_next_height(pitch, lines) + self.row_rim(pause) <= room
        with menu_text.at(menu_text.largest(fits)):
            return measured()

    @staticmethod
    def row_edges(pause):
        """The points of the Up Next row its art spends on an edge or a shadow (ChUi.row_edges), above and below."""
        return tuple(edge / S for edge in pause.ui.row_edges((PICTURE_POINTS + 28) * S, pause.SKIN_ART * S))

    def row_rim(self, pause):
        return pause.SKIN_ROW_GAP + sum(self.row_edges(pause))

    def draw_up_next(self, layer, pause, top, height, px, lines, pitch, lit):
        """The Up Next row on the skin's own row: the picture, "Up Next" in its gold and the title."""
        from .desktop_pause_hd import PANEL_X
        ui, px = pause.ui, px * S * pause.SKIN_TEXT
        over, under = self.row_edges(pause)
        middle = top + (height + over - under) / 2
        pause.rows_body(layer, top, height, lit=lit)
        color, x = ui.ROW_LIT_TEXT if lit else ui.ROW_TEXT, PANEL_X + 31
        self.draw_up_next_picture(layer, x, middle, color)
        x += PICTURE_POINTS + self.PICTURE_GAP
        first = middle - pitch * (len(lines) + 1) / 2
        for index, line in enumerate((self.up_next.caption, *lines)):
            size = px if index else px * self.CAPTION
            y = first + pitch * index + (pitch - ui.font(size).get_height() / S) / 2
            ui.text(layer, line, size, color if index else pause.row_gold(), topleft=(round(x * S), round(y * S)))

    def draw_popup(self, ui, layer, menu_id, variables, pressed):
        menu, items = self.data.menu(menu_id), self.items(menu_id)
        kind = self.kind_of(menu)
        title = self.text_for(menu.title, variables)
        message = self.text_for(menu.message, variables) if menu.message != NO_STRING else ''
        buttons = list(items) if kind == 'alert' else items[:1]
        labels = [self.item_label(a, variables) for a in buttons] if kind == 'alert' else [self.strings()[154]]
        held = next((i for i, a in enumerate(buttons) if pressed == ('item', a.id)), None)
        rects, top, height, lines = ui.window(layer, S, FRAME[0], title, message, labels, pressed=held)
        self.hits, self.body_rect = [(rect, ('item', action.id)) for rect, action in zip(rects, buttons)], None
        return dict(menu=menu, kind=kind, title=[title], message=lines, items=items, rows=[], top=top, total=height)

    def draw_prompt(self, canvas, title, text, labels):
        """The main menu's prompt (a message, Update Available): the skin's popup, else the game's card."""
        ui = self.skin()
        if ui is None:
            return super().draw_prompt(canvas, title, text, labels)
        return ui.window(canvas, S, FRAME[0], title, text, labels, dense=True)[0]


class SkinnedMenuWindows(StorySkinWindows, HdMenuWindows):
    """SHS HD's menu windows, in an SHS add-on game's Story UI skin where the game open wears one (High School Story's)."""

    def list_menu(self):
        from .desktop_pause_skin import SkinnedPauseMenu
        found = self.__dict__.get('_list_menu')
        if found is None or found.resources.library is not self.library:
            found = self._list_menu = SkinnedPauseMenu(SimpleNamespace(library=self.library))
        found.skin()
        return found
