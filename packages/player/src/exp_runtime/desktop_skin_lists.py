"""shshd-runtime: the episode screens (Play/Resume's grid cards, Episodes On Demand, Now Airing or Story Order, Data
Management's tick lists) in a Story UI skin (desktop_ch_ui.ChUi), for either game: Cause of Death's in the Claire Hart
skins (owner, 2026-11-22; desktop_cod_episodes) and SHS HD's in an SHS add-on game's (High School Story's; owner,
2026-12-05: "none of the other menus have the look").

`StorySkinCards` dresses the popup card (New Game / Continue, an episode's info, an alert) as the skin's popup and the
buttons as its pill; `StorySkinPicker` the grid's overlay card; `StorySkinList` the list's rows, bands, icons and tags.
Each sits before the screen class in the bases. Without a skin every method is the screen's own. The places, sizes and
taps stay. `ui` is set for each frame (Story UI may change between two).

The list's colours: Claire Hart Classic's dark teal rows (`SKIN_STYLE`, CoD's); a light skin (its `ui.colours.page`
light, as High School Story's cream) takes `light_style`: rows on its page, its rules as separators, the category bands
in its `ui.colours.band` (else its title colour) and the icons in its `teal`. A skin's `ui.colours.list` (the names
below, `[r, g, b]` each) overrides either.
"""
from . import graphics as pygame

from . import menu_text
from .hd_scale import S


class StorySkinCards:
    """The skin's popup card and buttons, shared by the list and the grid. `ui` is the skin's pieces for this frame, or
    None."""
    ui = None
    SKIN_TEXT = .9                                       # the skin's face against Arial Rounded's points
    SKIN_CARD_GROW = (130, 90)                  # points the skin's popup is drawn wider and taller than the card

    def draw_card(self, layer):
        """The popup card; in the skin, its popup, grown round the card so its art clears the tiles and text laid out
        for the plain card."""
        if self.ui is None:
            return super().draw_card(layer)
        from .desktop_episode_picker import CARD
        gw, gh = self.SKIN_CARD_GROW
        left, top = self.card_top_left
        backing = self.ui.popup(((CARD[0] + gw) * S, (CARD[1] + gh) * S))
        for _ in range(2):                      # (twice: the glass denser, the rows less through it)
            layer.blit(backing, (round((left - gw / 2) * S), round((top - gh / 2) * S)))

    def info_text_top(self, y):
        """The skin's popup keeps its text in a band of its own (`ui.popup.text`, art pixels), under a rule across the
        art (Secret in the Shadows' modal): an episode's description starts there, not across the rule (2026-11-29)."""
        if self.ui is None:
            return super().info_text_top(y)
        from .desktop_episode_picker import CARD
        spec = self.ui.ui['popup']
        gh = self.SKIN_CARD_GROW[1]
        scale = (CARD[1] + gh) / spec['size'][1]                # card points an art pixel
        band = self.card_top_left[1] - gh / 2 + spec['text'][0] * scale
        return max(y, round(band))

    def draw_button(self, layer, x, y, orange=False, label=None, pressed=False, width=None):
        if self.ui is None:
            return super().draw_button(layer, x, y, orange=orange, label=label, pressed=pressed, width=width)
        from .desktop_episode_picker import BUTTON_SIZE
        width, height = width or BUTTON_SIZE[0], BUTTON_SIZE[1]
        pill = self.ui.pill((width * S, height * S), height * S / 57, 'pressed' if pressed else 'idle')
        layer.blit(pill, (round(x * S), round(y * S)))
        centre = (round((x + width / 2) * S), round((y + height / 2 - 1) * S))
        if label:
            size, room = 24 * S, (width - 36) * S
            wide = self.ui.font(size).size(label)[0]
            if wide > room:                         # (a long verb, as Add Content: inside the pill's rim)
                size = int(size * room / wide)
            self.ui.text(layer, label, size, self.ui.PILL_TEXT, centre)
        else:
            self.ui.arrow(layer, (centre[0] - 4 * S, centre[1]), S)


class StorySkinPicker:
    """Play/Resume's grid: its back and Restore buttons, and its New Game / Continue, info and alert cards, take the
    skin (with StorySkinCards); the grid itself (the tiles, the rows' labels) keeps the game's look."""
    _overlay = False                            # drawing the card over the grid: the skin's text there only

    def skin(self):
        from .desktop_ch_ui import ChUi
        ui = ChUi.of(self.library)
        if ui is not self.ui:
            self.ui = ui
            self.__dict__.pop('_card', None)
        return ui

    def draw(self, *, backdrop=True):
        self.skin()
        return super().draw(backdrop=backdrop)

    def draw_overlay_card(self, layer, strings):
        if self.ui is None:
            return super().draw_overlay_card(layer, strings)
        self._overlay = True
        self.TEXT_COLOR, self.FOCUS_TEXT_COLOR = self.ui.TEXT, self.overlay_focus()
        try:
            return super().draw_overlay_card(layer, strings)
        finally:
            self._overlay = False
            for name in ('TEXT_COLOR', 'FOCUS_TEXT_COLOR'):
                self.__dict__.pop(name, None)

    def overlay_focus(self):
        """The keyboard's choice on the card: the skin's lit text (Classic's yellow on its dark glass), or on a light
        popup its gold (High School Story's maroon on cream)."""
        return self.ui.GOLD if light(self.ui) else self.ui.LIT

    def font(self, points):
        if self.ui is not None and self._overlay:
            return self.ui.font(points * S * self.SKIN_TEXT)
        return super().font(points)


def light(ui):
    """Whether the skin's pages are light (High School Story's cream; Claire Hart's dark teal is not)."""
    return sum(ui.ui.get('colours', {}).get('page', (9, 40, 36))[:3]) > 600


def shade(colour, factor):
    return tuple(max(0, min(255, round(c * factor))) for c in colour[:3])


class StorySkinList:
    """The list (Now Airing / Story Order, Episodes On Demand, Data Management's tick lists; not the grid) in the skin's
    dress: its card is the skinned menu card's (StorySkinPause), the rows in the skin's colours with its face, the
    category bands darker, the play / pause icons and tick boxes in its colour, the buttons its pill, and the New Game /
    Continue and info cards its popup (StorySkinCards). The places and taps stay."""
    SKIN_STYLE = dict(TEXT_COLOR=None, FOCUS_TEXT_COLOR=None, TEXT_ROW_COLOR=None, ICON_RING_COLOR=None,
                      ROW_COLORS=((13, 50, 45), (9, 41, 37)), SELECTED_COLOR=(28, 78, 68), SEPARATOR_COLOR=(4, 22, 20),
                      LIST_FILL=(9, 41, 37), HEADER_COLOR=(4, 26, 23), MEGA_HEADER_COLOR=(4, 26, 23),
                      PLAY_COLOR=(150, 105, 10), PAUSE_COLOR=(150, 105, 10), TICK_COLOR=None)

    def skin_style(self, ui):
        """The list's colours in this skin: SKIN_STYLE's names -> colours (see the module's docstring)."""
        colours = ui.ui.get('colours', {})
        if light(ui):
            page, rule = tuple(colours['page'][:3]), tuple(colours.get('rule', (180, 160, 120))[:3])
            band = tuple(colours.get('band', colours.get('title', ui.GOLD))[:3])
            icon = tuple(colours.get('teal', ui.GOLD)[:3])
            # (an episode not yet played to its end in the skin's red, its `wrong`: High School Story's teal is a green
            # like a finished episode's; the tick boxes keep the teal. Owner, 2026-12-06)
            unfinished = tuple(colours.get('unfinished', colours.get('wrong', icon))[:3])
            style = dict(TEXT_COLOR=ui.TEXT, FOCUS_TEXT_COLOR=ui.GOLD, TEXT_ROW_COLOR=ui.TEXT,
                         ICON_RING_COLOR=unfinished, TICK_COLOR=icon,
                         ROW_COLORS=(shade(page, .95), page), SELECTED_COLOR=shade(page, .86), SEPARATOR_COLOR=rule,
                         LIST_FILL=page, HEADER_COLOR=band, MEGA_HEADER_COLOR=shade(band, .8),
                         PLAY_COLOR=unfinished, PAUSE_COLOR=shade(unfinished, .8))
        else:
            # (the list's rows are these dark ones, not the skin's row pictures: its text is the panel's, `text` and
            # `lit`; a skin's `row_text` is for its own rows, User Test's dark on its pale tags, unreadable here on the
            # g54, 2026-11-27)
            style = dict(self.SKIN_STYLE, TEXT_COLOR=ui.TEXT, FOCUS_TEXT_COLOR=ui.LIT, TEXT_ROW_COLOR=ui.TEXT,
                         ICON_RING_COLOR=ui.GOLD)
        for name, value in (colours.get('list') or {}).items():
            if name in self.SKIN_STYLE:
                style[name] = (tuple(tuple(v[:3]) for v in value) if name == 'ROW_COLORS' else tuple(value[:3]))
        return style

    def skin(self):
        from .desktop_ch_ui import ChUi
        ui = ChUi.of(self.library)
        if ui is not self.ui:
            self.ui = ui
            self.__dict__.pop('_texts', None)           # (rendered text is kept by its words and colour, not its face)
            self.__dict__.pop('_card', None)
            for name in self.SKIN_STYLE:
                self.__dict__.pop(name, None)
            if ui is not None:
                for name, value in self.skin_style(ui).items():
                    setattr(self, name, value)
        if self.card is not None and hasattr(self.card, 'skin'):
            self.card.skin()
        return ui

    def draw(self, *, backdrop=True):
        self.skin()
        return super().draw(backdrop=backdrop)

    def mark_width(self, mark):
        if self.ui is None:
            return super().mark_width(mark)
        from .desktop_pause_hd import BADGE_PAD, BADGE_PX
        return self.font(menu_text.small(BADGE_PX)).size(mark)[0] / S + 2 * BADGE_PAD

    def draw_standard_mark(self, layer, x, y, mark='SD', color=None):
        """A row's tag; in the skin Options' badge (StorySkinPause.row, HdPauseMenu.badge): in the skin's gold, at its
        size, centred where the list's smaller tag is (`y` is that one's top, 18 points tall). Claire Hart's own dark
        green was near invisible on the dark rows (owner, g54, 2026-11-22: "make them match the Claire Hart tag in
        options")."""
        if self.ui is None:
            return super().draw_standard_mark(layer, x, y, mark, color)
        from .desktop_pause_hd import BADGE_HEIGHT, BADGE_PX
        color = self.ui.GOLD
        label = self.font(menu_text.small(BADGE_PX)).render(mark, True, color)
        width, height = self.mark_width(mark), menu_text.small(BADGE_HEIGHT)
        plate = pygame.Surface((round(width * S), round(height * S)), pygame.SRCALPHA)
        pygame.draw.rect(plate, (*color, 30), plate.get_rect(), border_radius=round(8 * S))
        pygame.draw.rect(plate, (*color, 200), plate.get_rect(), max(1, round(2 * S)), border_radius=round(8 * S))
        plate.blit(label, label.get_rect(center=plate.get_rect().center))
        layer.blit(plate, (round(x * S), round((y + 9 - height / 2) * S)))

    def font(self, points):
        if self.ui is not None:
            return self.ui.font(points * S * self.SKIN_TEXT)
        return super().font(points)

    def line_height(self, points):
        """In the skin, its face's pitch (desktop_ch_ui.ChUi.pitch): Romic's own line size is too tight (a row's
        airdate ran into its title)."""
        if self.ui is not None:
            return self.ui.pitch(points * S * self.SKIN_TEXT) / S
        return super().line_height(points)


def _shs_classes():
    """SHS HD's grid and list with the skin mixins (imported late: the screens' modules are heavy)."""
    from .desktop_episode_list_hd import HdEpisodeList
    from .desktop_episode_picker import HdEpisodePicker

    class SkinnedEpisodePicker(StorySkinPicker, StorySkinCards, HdEpisodePicker):
        """SHS HD's Play/Resume grid; its cards and buttons in an SHS add-on game's Story UI skin."""
        SKIN_CARD_GROW = (60, 40)               # (a nine-sliced box like High School Story's needs less room)

    class SkinnedEpisodeList(StorySkinList, StorySkinCards, HdEpisodeList):
        """SHS HD's Episodes On Demand, Now Airing / Story Order and tick lists in an SHS add-on game's Story UI skin."""
        SKIN_CARD_GROW = (60, 40)

    return SkinnedEpisodePicker, SkinnedEpisodeList


SHS_CLASSES = None


def shs_classes():
    global SHS_CLASSES
    if SHS_CLASSES is None:
        SHS_CLASSES = _shs_classes()
    return SHS_CLASSES
