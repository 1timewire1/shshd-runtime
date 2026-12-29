"""shshd-runtime: the in-story pause menu (Pause, Options, Help & About) in a Story UI skin (desktop_ch_ui.ChUi), for
either game: Cause of Death's in the Claire Hart skins (CLAIRE_HART_SKIN_PLAN.md; owner, 2026-11-21) and SHS HD's in an
SHS add-on's (High School Story's; owner, 2026-11-30).

With the skin's pieces for the episode the same pages are drawn in its dress: its panel with the title in it, rows as its
bars with the focused one lit, its face (an option's value line under it too), the back button and the value buttons as
its pill, the tick in its gold. The places, sizes, taps and UIKit's switches and slider stay (a skin may bring its own
switch). `ui` is set for each layout (Story UI may change between two). In HD frame points: the pieces' art scale (the
footer band is FOOT tall at it), the face's size against Arial Rounded's, the title's points, the gap round a row.

`StorySkinPause` sits before the menu class in the bases: CoD's `CodPauseMenu(StorySkinPause, HdPauseMenu)`, SHS HD's
`SkinnedPauseMenu` below. Without a skin every method is the menu's own.
"""
from . import graphics as pygame
from . import menu_text

from .desktop_pause_hd import BORDER, HEADER, PANEL_W, PANEL_X, ROW, HdPauseMenu


class StorySkinPause:
    ui = None
    SKIN_ART, SKIN_TEXT, SKIN_TITLE, SKIN_ROW_GAP = .9, .9, 40, 4
    SKIN_COLOURS = ('TITLE_COLOR', 'LABEL_COLOR', 'TEXT_COLOR', 'SEPARATOR_COLOR', 'PAGE_BACKGROUND')
    # A text page's sunken body and the rules: Classic's dark teal unless the skin's `ui.colours` say (`page`, `rule`:
    # High School Story's light cream and tan).
    SKIN_PAGE, SKIN_RULE = (9, 40, 36), (6, 28, 25)

    def skin(self):
        """The skin's pieces for this episode, or None (the app's own menus, the switch off, a skin without `ui`)."""
        from .desktop_ch_ui import ChUi
        ui = ChUi.of(self.resources)
        if ui is not self.ui:
            self.ui = ui
            for name in self.SKIN_COLOURS + ('skin_page', 'skin_rule'):
                self.__dict__.pop(name, None)
            if ui is not None:
                colours = ui.ui.get('colours', {})
                self.skin_page = tuple(colours.get('page', self.SKIN_PAGE))
                self.skin_rule = tuple(colours.get('rule', self.SKIN_RULE))
                self.TITLE_COLOR, self.LABEL_COLOR, self.TEXT_COLOR = ui.GOLD, ui.TEXT, ui.TEXT
                self.SEPARATOR_COLOR, self.PAGE_BACKGROUND = self.skin_rule, self.skin_page
        return ui

    def layout(self, settings, host_rows=(), *, message=''):
        self.skin()
        return super().layout(settings, host_rows, message=message)

    def font(self, points):
        if self.ui is not None:
            return self.ui.font(points * self.scale * self.SKIN_TEXT)
        return super().font(points)

    def see_through(self, color):
        """A fill on the card; in the skin, solid, and a light page's (the file browser's path, a text page's body) the
        skin's sunken page."""
        if self.ui is not None:
            return (self.skin_page if sum(color[:3]) > 600 else tuple(color[:3])) + (255,)
        return HdPauseMenu.see_through(color)

    def rect(self, layer, color, box, radius=0, width=0):
        """HdPauseMenu.rect; in the skin, the app screens' grey rules (SEPARATOR) the skin's own."""
        from .desktop_pause_hd import SEPARATOR
        if self.ui is not None and tuple(color[:3]) == SEPARATOR:
            color = self.skin_rule
        return super().rect(layer, color, box, radius, width)

    def text(self, layer, text, x, y, points, color=None, *, center=False, font=None):
        """HdPauseMenu.text; in the skin, dark or blue text (the app screens' BLUE and GRAY) the skin's text colour."""
        from .desktop_pause_hd import BLUE
        color = BLUE if color is None else color
        if self.ui is not None and sum(color[:3]) < 450:
            color = self.ui.TEXT
        return super().text(layer, text, x, y, points, color, center=center, font=font)

    def title_lines(self, text):
        return [text] if self.ui is not None else super().title_lines(text)

    def panel(self, layer, top, bottom, title, *, header=HEADER, opaque=False):
        """The skin's panel with the title in it (the card's own without a skin)."""
        if self.ui is None:
            return super().panel(layer, top, bottom, title, header=header, opaque=opaque)
        S = self.scale
        title_px = self.SKIN_TITLE * S
        while title_px > 24 * S and self.ui.font(title_px, 'title').size(title)[0] > (PANEL_W - 120) * S:
            title_px -= S
        self.ui.draw_panel(layer, pygame.Rect(PANEL_X * S, round(top * S), PANEL_W * S, round((bottom - top) * S)),
                           self.SKIN_ART * S, title, title_px)
        return top + header

    def rows_body(self, layer, top, height, color=None, *, lit=False):
        if self.ui is None:
            return super().rows_body(layer, top, height, color, lit=lit)
        S, gap = self.scale, self.SKIN_ROW_GAP
        band = pygame.Rect(round((PANEL_X + BORDER + gap) * S), round((top + gap / 2) * S),
                           round((PANEL_W - 2 * BORDER - 2 * gap) * S), round((height - gap) * S))
        layer.blit(self.ui.row(band.size, self.SKIN_ART * S, lit=lit), band.topleft)

    def label_lines(self, label, px, room):
        if self.ui is None:
            return super().label_lines(label, px, room)
        S = self.scale
        return self.ui.wrap(label, px * S * self.SKIN_TEXT, room * S), self.ui.pitch(px * S * self.SKIN_TEXT) / S

    def value_pitch(self, small):
        if self.ui is None:
            return super().value_pitch(small)
        return self.ui.pitch(small * self.scale * self.SKIN_TEXT) / self.scale

    def row_text(self, label, height, value, across):
        """HdPauseMenu.row_text; in the skin, the text keeps clear of a row's rim too (ChUi.row_edges)."""
        if self.ui is not None:
            tall = round((height - self.SKIN_ROW_GAP) * self.scale)
            height -= self.SKIN_ROW_GAP + sum(self.ui.row_edges(tall, self.SKIN_ART * self.scale)) / self.scale
            from .desktop_pause_hd import CONTROL_RIGHT
            across = (across or self.ROW_ROOM) - (self.control_right() - CONTROL_RIGHT)
        return super().row_text(label, height, value, across)

    def row(self, layer, top, label, *, height=None, color=None, background=None, lit=False, badge=None, tint=None,
            value=None, across=None):
        """HdPauseMenu.row in the skin: the label (and its value line, smaller and fainter) spaced by the face's pitch
        (Romic's own line size is too tight: a value line ran into its label), lit on the lit row, a badge in gold."""
        if self.ui is None:
            return super().row(layer, top, label, height=height, color=color, background=background, lit=lit,
                               badge=badge, tint=tint, value=value, across=across)
        from .desktop_pause_hd import BADGE_GAP, VALUE_ALPHA
        height = menu_text.tall(ROW) if height is None else height
        ui, S = self.ui, self.scale
        color = color or (ui.ROW_LIT_TEXT if lit else ui.ROW_TEXT)
        self.rows_body(layer, top, height, background, lit=lit)
        x = PANEL_X + 31
        if badge is not None:
            x += self.badge(layer, x, top + height / 2, badge[0], ui.GOLD) + BADGE_GAP
        points, lines, _pitch, small = self.row_text(label, height, value, across)
        px, small = points * S * self.SKIN_TEXT, small * S * self.SKIN_TEXT
        font = ui.font(px)
        pitch, below = ui.pitch(px), ui.pitch(small) if value is not None else 0
        y = (top + height / 2) * S - (pitch * len(lines) + below) / 2
        for line in lines:
            at = (round(x * S), round(y + (pitch - font.get_height()) / 2))
            ui.text(layer, line, px, color, topleft=at)
            if tint is not None and tint[0] in line:
                ui.text(layer, tint[0], px, tint[1], topleft=(at[0] + font.size(line.partition(tint[0])[0])[0], at[1]),
                        shadow=False)
            y += pitch
        if value is not None:
            ui.text(layer, value, small, color, topleft=(round(x * S), round(y + (below - ui.font(small).get_height()) / 2)),
                    alpha=VALUE_ALPHA)

    def control_right(self):
        """The skin's rows' end (an arrow tip, User Test's) kept clear too."""
        from .desktop_pause_hd import CONTROL_RIGHT
        return CONTROL_RIGHT + (self.ui.row_end() * self.SKIN_ART if self.ui is not None else 0)

    def skin_switch(self):
        return self.ui is not None and bool(self.ui.ui.get('switch'))

    def switch(self, layer, right, middle, on):
        """The skin's own switch where it has one (User Test's), its right end at `right`, centred on `middle`; it shows the
        state the knob is nearer (its pictures have no knob between)."""
        spec = self.ui.ui.get('switch') if self.skin_switch() else None
        # (its height in points: the spec's `height`, else its art's)
        piece = self.ui.switch(spec.get('height', spec['size'][1]) * self.scale, on >= .5) if spec else None
        if piece is None:
            return super().switch(layer, right, middle, on)
        S = self.scale
        layer.blit(piece, piece.get_rect(midright=(round(right * S), round(middle * S))))

    def back_button(self, layer, bottom, *, lit=False):
        if self.ui is None:
            return super().back_button(layer, bottom, lit=lit)
        from .desktop_pause_hd import BACK
        S = self.scale
        lit = lit or self.pressed == ('pause_back',)
        box = pygame.Rect(PANEL_X + BACK[0], bottom - BACK[1] - 58, 156, 58)
        pill = self.ui.pill((box.width * S, box.height * S), box.height * S / 57, 'pressed' if lit else 'idle')
        layer.blit(pill, (box.x * S, box.y * S))
        self.ui.arrow(layer, ((box.centerx - 4) * S, (box.centery - 1) * S), S)
        return box

    def cycle_button(self, layer, box, label, *, pressed=False, points=None):
        if self.ui is None:
            return super().cycle_button(layer, box, label, pressed=pressed, points=points)
        from .desktop_pause_hd import CYCLE_POINTS
        S = self.scale
        x, y, width, height = box
        pill = self.ui.pill((width * S, height * S), height * S / 57, 'pressed' if pressed else 'idle')
        layer.blit(pill, (round(x * S), round(y * S)))
        self.ui.text(layer, label, (points or CYCLE_POINTS) * S * self.SKIN_TEXT, self.ui.PILL_TEXT,
                     (round((x + width / 2) * S), round((y + height / 2) * S)))

    def row_gold(self):
        """The skin's gold as it reads on a row: the row's own text colour where the gold is a dark one on dark rows (High School
        Story's maroon on its blue buttons)."""
        ui = self.ui
        return ui.GOLD if sum(ui.GOLD) > 300 or sum(ui.ROW_TEXT) < 450 else ui.ROW_TEXT

    def row_mark(self):
        """The rows' own text colour: High School Story's chevrons, slider labels and tick were its page's dark ones on its
        blue rows (2026-12-28)."""
        return self.ui.ROW_TEXT if self.ui is not None else super().row_mark()

    def check(self, layer, right, middle):
        if self.ui is None:
            return super().check(layer, right, middle)
        S = self.scale
        points = [(right - 26, middle), (right - 16, middle + 10), (right, middle - 12)]
        gold = self.row_gold()
        pygame.draw.lines(layer, gold, False, [(round(x * S), round(y * S)) for x, y in points], round(5 * S))


class SkinnedPauseMenu(StorySkinPause, HdPauseMenu):
    """SHS HD's in-story pause menu, in an SHS add-on's Story UI skin where its episode wears one (High School Story's)."""
