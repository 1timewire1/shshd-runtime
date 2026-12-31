"""An episode's mini-games over the list its info card is on (owner, 2026-12-30): the card's Mini-Games button opens them here, in
the game's own menu card, where it used to leave for the game chooser's Mini-Games page. A tap plays one (Application.start_replay);
Back is the info card again. A list too long for the frame scrolls."""
from . import graphics as pygame
from . import dark_mode, menu_text
from .desktop_pause_hd import BORDER, FOOT, HEADER, PANEL_W, PANEL_X, ROW, ROW_PX, S, TALL

BACK = ('dismiss',)
NAME_PT, NAME_PITCH, NAME_PAD = 24, 30, 14      # the episode's title, over the rows


def one_line(card, text):
    """A row's name, cut short with dots where the row would wrap it (it has a line of its own under it); on two lines
    above Normal's Menu Text Size, cut where those don't hold it."""
    points, shown = menu_text.px(ROW_PX), text
    large = menu_text.scale() > 1

    def runs_over():
        if large:
            return len(card.label_lines(shown, points, card.CHEVRON_ROOM)[0]) > 2
        return card.font(points).size(shown)[0] / S > 500 or len(card.label_lines(shown, points, 500)[0]) > 1
    while runs_over():
        text = text[:-1]
        shown = text.rstrip() + '...'
    return shown


class RoundsCard:
    """The list's alert while it's open. `rows`: [(command, name, value)]; `under`: the info card it came from, or None."""

    def __init__(self, card, title, episode, rows, under=None):
        from .desktop_app_hd import ScrollList
        self.card, self.title, self.episode, self.rows, self.under = card, title, episode, rows, under
        self.list, self.focus = ScrollList(), None
        self._base, self._pictures = None, {}

    # -- input (the picker's own, desktop_episode_picker) ---------------------------------------------------------

    def key(self, key):
        """The arrows or Tab move the highlight over the rows and Back, Enter or Space presses it, Escape goes back."""
        if key == pygame.K_ESCAPE:
            return BACK
        commands = [row[0] for row in self.rows] + [BACK]
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if self.focus in commands:
                return self.focus
            self.focus = commands[0]
        step = (-1 if key in (pygame.K_UP, pygame.K_LEFT) or key == pygame.K_TAB and pygame.key.get_mods() & pygame.KMOD_SHIFT
                else 1 if key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_TAB) else 0)
        if step:
            at = commands.index(self.focus) + step if self.focus in commands else 0
            self.focus = commands[max(0, min(len(commands) - 1, at))]
        if self.focus in commands[:-1] and self.list.area is not None:
            height = menu_text.tall(ROW)
            self.list.reveal(commands.index(self.focus) * height, height)
        return None

    # -- drawing --------------------------------------------------------------------------------------------------

    def layout(self, picker):
        """(top, header, the episode's title in lines, the rows' rectangle, bottom), in frame points: the card centred, as
        tall as its rows, or as the frame less a phone's bars has room for."""
        card, gap = self.card, getattr(self.card, 'BAR_GAP', 12)
        first, last = TALL[0], TALL[1] + picker.extra
        if picker.top_pad:
            first = max(first, picker.top_pad + gap)
        if picker.bottom_pad:
            last = min(last, picker.height - picker.bottom_pad - gap)
        header = HEADER + 40 if len(card.title_lines(self.title)) > 1 else HEADER
        lines = card.wrapped(self.episode, menu_text.px(NAME_PT), PANEL_W - 70) if self.episode else []
        head = header + (len(lines) * menu_text.px(NAME_PITCH) + 2 * NAME_PAD if lines else 0)
        row = menu_text.tall(ROW)
        rows, room = len(self.rows) * row, last - first - head - FOOT
        if rows > room:                                 # (the next row peeks in, so the list reads as one that scrolls)
            rows = room if room % row > row / 4 else room - row / 2
        total = head + rows + FOOT
        top = round(first + (last - first - total) / 2)
        area = pygame.Rect(PANEL_X + BORDER, round(top + head), PANEL_W - 2 * BORDER, round(rows))
        return top, header, lines, area, area.bottom + FOOT

    def picture(self, size, left, top, draw):
        """`draw(sheet)`, which draws in frame points, cut to `size` points from (`left`, `top`)."""
        found = pygame.Surface((round(size[0] * S), round(size[1] * S)), pygame.SRCALPHA)
        sheet = pygame.Surface((768 * S, round((top + size[1]) * S)), pygame.SRCALPHA)
        draw(sheet)
        found.blit(sheet, (-left * S, -round(top * S)))
        return found

    def base(self, top, header, lines, area, bottom, lit):
        """The card without its rows, kept while nothing on it changes."""
        card = self.card
        key = (top, bottom, tuple(area), menu_text.size(), dark_mode.on(), lit)
        if self._base is None or self._base[0] != key:
            def draw(sheet):
                body = card.panel(sheet, top, bottom, self.title, header=header)
                if getattr(card, 'ui', None) is None:
                    card.rect(sheet, card.see_through(card.PAGE_BACKGROUND), (area.x, body, area.width, bottom - FOOT - body))
                y, pitch = body + NAME_PAD, menu_text.px(NAME_PITCH)
                for line in lines:
                    card.text(sheet, line, 384, y, menu_text.px(NAME_PT), card.LABEL_COLOR, center=True)
                    y += pitch
                for rule in (body, bottom - FOOT):
                    card.rect(sheet, card.SEPARATOR_COLOR, (area.x, rule, area.width, 1))
                self.back = card.back_button(sheet, bottom, lit=lit)
            self._base = key, self.picture((PANEL_W, bottom - top), PANEL_X, top, draw)
        return self._base[1]

    def row(self, index, row, width, lit):
        """A row's picture, kept while the card is open (its text drawn afresh each frame is slow on a phone)."""
        command, name, value = row
        height = menu_text.tall(ROW)
        key = (command, name, value, index % 2, lit, menu_text.size(), dark_mode.on())
        found = self._pictures.get(key)
        if found is None:
            def draw(sheet):
                card = self.card
                card.row(sheet, 0, one_line(card, name), height=height, background=card.row_color(index), value=value, lit=lit,
                         across=card.CHEVRON_ROOM)
                card.chevron(sheet, PANEL_X + PANEL_W - card.control_right() - 8, height / 2)
            found = self._pictures[key] = self.picture((width, height), PANEL_X + BORDER, 0, draw)
        return found

    def draw(self, picker, layer):
        """On the picker's frame, over its dimmed list; the taps go in `picker.hits`."""
        top, header, lines, area, bottom = self.layout(picker)
        scroll, height = self.list, menu_text.tall(ROW)
        scroll.lay(area, len(self.rows) * height)
        layer.blit(self.base(top, header, lines, area, bottom, BACK in (picker.pressed, self.focus)), (PANEL_X * S, top * S))
        window = pygame.Rect(area.x * S, area.y * S, area.width * S, area.height * S)
        layer.set_clip(window)
        try:
            for index, row in enumerate(self.rows):
                y = window.y + round((index * height - scroll.at) * S)
                if y < window.bottom and y + height * S > window.y:
                    layer.blit(self.row(index, row, area.width, row[0] in (picker.pressed, self.focus)), (window.x, y))
                    picker.hits.append((pygame.Rect(area.x, round(area.y + index * height - scroll.at), area.width,
                                                    height).clip(area), row[0]))
            scroll.bar(self.card, layer)
        finally:
            layer.set_clip(None)
        picker.hits.append((self.back, BACK))
        # A tap beside the card goes back too (not one on it: a drag of the list may end there)
        wide = picker.frame_rect.move(-(picker.width - 768) // 2, 0)
        picker.hits += [(pygame.Rect(wide.x, 0, wide.width, top), BACK),
                        (pygame.Rect(wide.x, bottom, wide.width, max(0, wide.height - bottom)), BACK),
                        (pygame.Rect(wide.x, top, PANEL_X - wide.x, bottom - top), BACK),
                        (pygame.Rect(PANEL_X + PANEL_W, top, wide.right - PANEL_X - PANEL_W, bottom - top), BACK)]
