"""shshd-runtime: Claire Hart Dialogue's pieces for Cause of Death's other screens (CLAIRE_HART_SKIN_PLAN.md; owner,
2026-11-21): Classic's own panel (its title on its cream tab), dark rows with the gold-edged highlight, the Play Now pill,
the teal capsule, its combo bar as a timer, and its Yes/No popup, in Romic Bold. The art is chc's from revision 2 (29109 on;
tools/translate/ch_dialogue_skin.py), and the spec's `ui` says where each piece is cut; a library with chc revision 1 has no
`ui`, so `ChUi.of` gives None and the screens keep CoD's own look.

Pieces are drawn at an art scale `s` (canvas pixels a piece's own pixel): their caps keep that scale, their middles stretch.
Everything made is kept by its size (a screen draws the same panel every frame), the least recently drawn let go past a
budget (Made)."""
from collections import OrderedDict
from io import BytesIO

from . import graphics as pygame
from . import menu_text
from .hd_ui import long_words_broken

ADDON = 'chc'


class Made(OrderedDict):
    """ChUi's pieces by size, the least recently used dropped once they hold more than `budget` pixels. A ChUi lives as
    long as its library, and each size of panel, row, pill or timer bar it draws is a new piece: unbounded, High School
    Story's choices (a panel a height) took the iPad past its 1.85 GB limit in about an hour of play (2026-12-20)."""
    BUDGET = 16_000_000                     # about 64 MB of RGBA: a screen's pieces many times over

    def __init__(self, budget=BUDGET):
        super().__init__()
        self.budget, self.pixels = budget, 0

    @staticmethod
    def _size(value):
        try:
            return value.get_width() * value.get_height()
        except AttributeError:
            return 0

    def get(self, key, default=None):
        if key not in self:
            return default
        self.move_to_end(key)
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if key in self:
            self.pixels -= self._size(super().__getitem__(key))
        super().__setitem__(key, value)
        self.move_to_end(key)
        self.pixels += self._size(value)
        while self.pixels > self.budget and len(self) > 1:
            _key, old = self.popitem(last=False)
            self.pixels -= self._size(old)


class ChUi:
    TAB_CLEAR = 40                          # the panel tab's slanted ends: art pixels from each end a title keeps clear of

    def __init__(self, library, spec):
        self.library, self.spec, self.ui = library, spec, spec['ui']
        self.addon = spec.get('addon', ADDON)          # (the skin's own add-on: chc's, or the sequel's ch2)
        # (where its art is read: the library, or the other game's library's reader for that game's skin, owner 2026-12-09)
        from .addon_features import skin_source
        self.source = skin_source(library, spec.get('game'))
        # (a tab whose ends hold something a title mustn't cover, User Test's bolts: the art pixels from each end it keeps clear)
        self.tab_clear = self.ui.get('panel', {}).get('tab_clear', self.TAB_CLEAR)
        self._pictures, self._made, self._fonts = {}, Made(), {}
        colours = self.ui.get('colours', {})
        self.TITLE = tuple(colours.get('title', (125, 66, 14)))
        self.TEXT = tuple(colours.get('text', (239, 235, 226)))
        self.GOLD = tuple(colours.get('gold', (255, 205, 78)))
        self.LIT = tuple(colours.get('lit', (238, 226, 90)))
        self.TEAL = tuple(colours.get('teal', (18, 224, 188)))
        self.WRONG = tuple(colours.get('wrong', (240, 80, 70)))
        # (a skin whose rows, pills or popup are light, User Test's paper and green pills: dark text there; each as above
        # unless the spec's `colours` says)
        self.ROW_TEXT = tuple(colours.get('row_text', self.TEXT))
        self.ROW_LIT_TEXT = tuple(colours.get('row_lit_text', self.LIT))
        self.PILL_TEXT = tuple(colours.get('pill_text', self.TEXT))
        self.POPUP_TITLE_COLOUR = tuple(colours.get('popup_title', self.GOLD))
        self.POPUP_TEXT_COLOUR = tuple(colours.get('popup_text', self.TEXT))
        # (High School Story's: titles with a white edge, as its Freshman labels have, and no drop shadow under light text)
        self.TITLE_EDGE = tuple(colours['title_edge']) if colours.get('title_edge') else None
        # (the name entry's field text and caret: on Classic's teal capsule its text colour and gold; High School Story's
        # white on its green)
        self.FIELD_TEXT = tuple(colours.get('field_text', self.TEXT))
        self.CARET = tuple(colours.get('caret', self.GOLD))
        self.SHADOW = self.ui.get('text_shadow', True)

    @classmethod
    def of(cls, resources):
        """The skin's pieces for this episode's screens, or None: the switch off for it, or chc without them (revision 1).
        Resources with no episode (the main menu's: a bare `library`) take the menus' skin (Story UI's Everywhere:
        ContentLibrary.menu_skin)."""
        episode = getattr(resources, 'dialogue_skin', None)
        # (the main menu's art holds the library itself as its resources)
        library = resources if episode is None and hasattr(resources, 'menu_skin') else getattr(resources, 'library', None)
        try:
            spec = episode() if episode is not None else library.menu_skin()
        except Exception:                                   # (a stand-in without either, a damaged spec)
            return None
        if not spec or 'ui' not in spec:
            return None
        # One per skin (its add-on and game), kept with the spec it was made for: each episode reads its own copy of the
        # spec (EpisodeResources.dialogue_skin), and keyed by that copy every episode opened left another ChUi, its art
        # and pieces, on the library (the iPad past its memory limit, 2026-12-20). An equal spec shares it; a skin
        # switched in Story UI or a changed spec makes it again (owner, 2026-11-27, Shadows -> Classic).
        key = (spec.get('addon'), spec.get('game'))
        cache = library.__dict__.setdefault('_ch_ui', {}) if library is not None and hasattr(library, '__dict__') else {}
        found = cache.get(key)
        if found is None or (found[0] is not spec and found[0] != spec):
            found = cache[key] = spec, cls(library, spec)
        elif found[0] is not spec:
            found = cache[key] = spec, found[1]             # (the same skin: the newest copy kept, the older let go)
        return found[1]

    # -- art -------------------------------------------------------------------------------------------------------------
    def picture(self, resource):
        found = self._pictures.get(resource)
        if found is None:
            data = self.source.addon_resource(self.addon, resource)
            if data is None:
                raise ValueError(f'{self.addon} is missing resource {resource}: import its latest build')
            found = self._pictures[resource] = pygame.image.load(BytesIO(data), 'piece.png').convert_alpha()
        return found

    def font(self, px, face='ui'):
        """Romic Bold at `px` pixels (regular Romic lacks "&", "/" and more: the dialogue skin's choice). `face` 'title':
        the panel's own title face where the spec names one (`panel.title_face`: High School Story's Freshman). A face
        given by role, not resource ("arial-rounded": a face the player supplies, SHS's own Arial Rounded), is found as
        the dialogue's are (vector_text.system_font_path)."""
        px = max(6, round(px))
        fonts = self.spec['fonts']
        key = fonts.get(self.ui.get('panel', {}).get('title_face')) if face == 'title' else None
        if key is None:
            key = fonts.get('ui', fonts.get('bold'))
        found = self._fonts.get((key, px))
        if found is None:
            if isinstance(key, str):
                from .vector_text import system_font_path
                path = system_font_path(key, self.library)
                found = pygame.font.Font(path, px) if path else pygame.font.Font(None, px)
            else:
                from .vector_text import addon_face
                found = addon_face(self.source.addon_resource(self.addon, key), px)
            self._fonts[(key, px)] = found
        return found

    def _sliced(self, picture, size, cols, rows, s):
        """`picture` cut at `cols` / `rows` ((start, end, mode) in its pixels; mode 'fix' keeps scale `s`, 'grow' shares
        what's left, a number is that many pixels) and laid out at `size`."""
        width, height = (max(1, round(v)) for v in size)

        def spans(parts, total):
            def fixed(a, b, mode):
                return (b - a) * s if mode == 'fix' else mode if isinstance(mode, (int, float)) else None
            taken = sum(fixed(*p) for p in parts if fixed(*p) is not None)
            grow = sum(b - a for a, b, mode in parts if mode == 'grow') or 1
            out, at = [], 0.
            for a, b, mode in parts:
                length = fixed(a, b, mode)
                if length is None:
                    length = (b - a) / grow * max(0., total - taken)
                out.append((a, b, round(at), round(at + length)))
                at += length
            return out
        surface = pygame.Surface((width, height), pygame.SRCALPHA).convert_alpha()
        surface.fill((0, 0, 0, 0))
        for sy0, sy1, dy0, dy1 in spans(rows, height):
            row_cols = cols(sy0) if callable(cols) else cols
            for sx0, sx1, dx0, dx1 in spans(row_cols, width):
                if dx1 > dx0 and dy1 > dy0 and sx1 > sx0 and sy1 > sy0:
                    piece = picture.subsurface(pygame.Rect(sx0, sy0, sx1 - sx0, sy1 - sy0))
                    surface.blit(pygame.transform.smoothscale(piece, (dx1 - dx0, dy1 - dy0)), (dx0, dy0))
        return surface

    def _nine(self, name, size, s, resource=None, slice_=None):
        entry = self.ui[name]
        resource = resource or entry['picture']
        left, top, right, bottom = slice_ or entry['slice']
        picture = self.picture(resource)
        w, h = picture.get_size()
        key = (name, resource, round(size[0]), round(size[1]), round(s, 3))
        found = self._made.get(key)
        if found is None:
            cols = [(0, left, 'fix'), (left, w - right, 'grow'), (w - right, w, 'fix')]
            rows = ([(0, top, 'fix'), (top, h - bottom, 'grow'), (h - bottom, h, 'fix')] if top or bottom
                    else [(0, h, 'grow')])
            found = self._made[key] = self._sliced(picture, size, cols, rows, s)
        return found

    # -- the pieces ----------------------------------------------------------------------------------------------------
    def header_height(self, s):
        """The panel's header band (the dark top with the tab) at art scale `s`, canvas pixels."""
        return self.ui['panel']['rows'][0] * s

    def footer_height(self, s):
        p = self.ui['panel']
        return (p['size'][1] - p['rows'][1]) * s

    def tab_bounds(self, width, s, title_width=0, tab_centre=None):
        """(middle, before): the tab's middle's length and the header's run before the tab, pixels, for a panel `width`
        across with the tab centred on `tab_centre` (pixels from its left; None: the middle), kept off the caps."""
        p = self.ui['panel']
        w = p['size'][0]
        left, right = p['caps']
        t0, t1, t2, t3 = p['tab']
        # The tab's ends are slanted: a title may run into each but for its outer TAB_CLEAR pixels.
        middle = max((t2 - t1) * s, title_width - ((t1 - t0) + (t3 - t2) - 2 * self.tab_clear) * s)
        tab = (t1 - t0 + t3 - t2) * s + middle
        room = max(0., width - (left + right) * s - tab)
        if tab_centre is None:
            return middle, room * (t0 - left) / max(1, (t0 - left) + (w - right - t3))
        return middle, max(0., min(room, tab_centre - left * s - tab / 2))

    TAB_MARGIN = 16                         # art pixels the widest tab keeps from each of the header's caps

    def title_room(self, width, s):
        """The widest title, pixels, whose tab still fits a panel `width` across: TAB_MARGIN short of each cap (a wider
        one ran the tab over the frame's right edge, owner 2026-11-22: the legal page's long title)."""
        p = self.ui['panel']
        left, right = p['caps']
        t0, t1, t2, t3 = p['tab']
        middle = width - (left + right + 2 * self.TAB_MARGIN) * s - (t1 - t0 + t3 - t2) * s
        return max(0., middle + max(0, (t1 - t0) + (t3 - t2) - 2 * self.tab_clear) * s)

    def panel(self, size, s, title_width=0, tab_centre=None):
        """Classic's panel at `size`: its header (with the cream tab) and footer kept at scale `s`, its teal middle
        stretched; the tab's middle wide enough for a title `title_width` pixels across, the tab centred on `tab_centre`
        (pixels from the left; None: the middle, as Classic's)."""
        p = self.ui['panel']
        w, h = p['size']
        left, right = p['caps']
        top, bottom = p['rows']
        t0, t1, t2, t3 = p['tab']
        middle, before = self.tab_bounds(size[0], s, title_width, tab_centre)
        after = max(0., size[0] - (left + right) * s - (t1 - t0 + t3 - t2) * s - middle - before)
        # A skin whose spec says `untitled_tab: false` has no tab over a panel with no title (a choice that asks
        # nothing): the header's plain run before the tab is stretched across instead (owner, g54 2026-11-27: User Test's
        # empty gold plate). Without it the tab shows, empty, as Classic's does.
        plain = not title_width and p.get('untitled_tab', True) is False
        key = ('panel', round(size[0]), round(size[1]), round(s, 3), round(middle), round(before), plain)
        found = self._made.get(key)
        if found is None:
            def cols(row_top):
                if row_top == 0 and plain:
                    return [(0, left, 'fix'), (left, t0, 'grow'), (w - right, w, 'fix')]
                if row_top == 0:
                    return [(0, left, 'fix'), (left, t0, before), (t0, t1, 'fix'), (t1, t2, middle), (t2, t3, 'fix'),
                            (t3, w - right, after), (w - right, w, 'fix')]
                return [(0, left, 'fix'), (left, w - right, 'grow'), (w - right, w, 'fix')]
            found = self._made[key] = self._sliced(self.picture(p['picture']), size, cols,
                                                   [(0, top, 'fix'), (top, bottom, 'grow'), (bottom, h, 'fix')], s)
        return found

    def title_centre(self, s):
        """The tab's title band's middle, pixels below the panel's top."""
        a, b = self.ui['panel'].get('title', (6, 74))
        return (a + b) / 2 * s

    def draw_panel(self, target, rect, s, title, title_px, *, alpha=255, tab_centre=None):
        """The panel at `rect` with `title` on its tab in Romic Bold, Classic's brown; the tab centred on `tab_centre`
        (pixels from the panel's left, beside a portrait) or the panel's middle. A title too wide for the tab to fit
        is set smaller until it does."""
        room = self.title_room(rect.width, s)
        while title and title_px > 8 and self.font(title_px, 'title').size(title)[0] > room:
            title_px -= 1
        words = self.titled(title, title_px, self.TITLE) if title else None
        width = words.get_width() if words else 0
        piece = self.panel(rect.size, s, width, tab_centre)
        if alpha < 255:
            piece = piece.copy()
            piece.set_alpha(alpha)
        target.blit(piece, rect.topleft)
        if words is not None:
            if alpha < 255:
                words.set_alpha(alpha)
            p = self.ui['panel']
            t0, t1, t2, t3 = p['tab']
            middle, before = self.tab_bounds(rect.width, s, width, tab_centre)
            centre = rect.x + (p['caps'][0] + (t1 - t0)) * s + before + middle / 2
            target.blit(words, words.get_rect(center=(round(centre), round(rect.y + self.title_centre(s)))))

    def titled(self, words, px, colour):
        """`words` in the title face, with the spec's white edge round them where it has one (TITLE_EDGE: the face drawn
        in the edge's colour a step off every way, then over it in `colour`)."""
        font = self.font(px, 'title')
        fill = font.render(words, True, colour)
        if self.TITLE_EDGE is None:
            return fill
        edge = font.render(words, True, self.TITLE_EDGE)
        step = max(1, round(px / 12))
        out = pygame.Surface((fill.get_width() + 2 * step, fill.get_height() + 2 * step), pygame.SRCALPHA).convert_alpha()
        out.fill((0, 0, 0, 0))
        for dx in range(-step, step + 1):
            for dy in range(-step, step + 1):
                if dx * dx + dy * dy <= step * step + step:
                    out.blit(edge, (step + dx, step + dy))
        out.blit(fill, (step, step))
        return out

    def clock(self, height, fraction):
        """The spec's `clock` (High School Story's stopwatch: its dial and the hand turning about `pivot`, art pixels in
        their one frame size) `height` pixels high, the hand a turn round as `fraction` runs from 1 to 0; None for a
        skin without one (its `timer` bar)."""
        spec = self.ui.get('clock')
        if not spec:
            return None
        w, h = spec['size']
        scale = height / h
        key = ('dial', round(height))
        dial = self._made.get(key)
        if dial is None:
            dial = self._made[key] = pygame.transform.smoothscale(self.picture(spec['dial']),
                                                                  (max(1, round(w * scale)), max(1, round(height))))
        out = dial.copy()
        hand = self._made.get(('hand', round(height)))
        if hand is None:
            hand = self._made[('hand', round(height))] = pygame.transform.smoothscale(
                self.picture(spec['hand']), (max(1, round(w * scale)), max(1, round(height))))
        px, py = (v * scale for v in spec['pivot'])
        # (turned about the pivot: the frame padded so the pivot is its middle, rotated, set back on the pivot)
        pad = round(2 * max(px, out.get_width() - px, py, out.get_height() - py))
        square = pygame.Surface((pad, pad), pygame.SRCALPHA).convert_alpha()
        square.fill((0, 0, 0, 0))
        square.blit(hand, (round(pad / 2 - px), round(pad / 2 - py)))
        turned = pygame.transform.rotate(square, -360 * (1 - max(0., min(1., fraction))))
        out.blit(turned, turned.get_rect(center=(round(px), round(py))))
        return out

    def row(self, size, s, lit=False):
        """A dark option row; `lit` the gold-edged highlight over it (the picked or focused row)."""
        base = self._nine('row', size, s)
        if not lit:
            return base
        key = ('row lit', round(size[0]), round(size[1]), round(s, 3))
        found = self._made.get(key)
        if found is None:
            found = base.copy()
            found.blit(self._nine('row_lit', size, s), (0, 0))
            self._made[key] = found
        return found

    def capsule(self, size, s):
        return self._nine('capsule', size, s)

    def pill(self, size, s, state='idle'):
        """The Play Now pill (chc's Continue: idle and pressed; the hover one lit) at `size`, its caps at scale `s`."""
        # (a skin whose Continue has its label in the art, High School Story's NEXT, gives the screens plain ones: `ui.pill`)
        pills = self.ui.get('pill', self.spec['pill'])
        resource = {'pressed': pills[1], 'lit': self.ui.get('pill_lit', pills[0])}.get(state, pills[0])
        key = ('pill', resource, round(size[0]), round(size[1]), round(s, 3))
        found = self._made.get(key)
        if found is None:
            picture = self.picture(resource)
            w, h = picture.get_size()
            found = self._made[key] = self._sliced(picture, size, [(0, 28, 'fix'), (28, w - 28, 'grow'), (w - 28, w, 'fix')],
                                                   [(0, h, 'grow')], s)
        return found

    EDGE = 120                              # how unlike a row's middle (its channels' differences summed) its edge is

    def row_edges(self, height, s):
        """(top, bottom): the pixels of a row `height` tall that its art spends on an edge or a shadow, which its text keeps
        clear of; (0, 0) for a band whose edges are thin lines (Classic's, the sequel's). High School Story's rows have a
        white rim with a shadow under it, and an answer of two lines ran over its foot (2026-12-28)."""
        entry = self.ui['row']
        if self._row_edges is None:
            picture = self.picture(entry['picture'])
            w, h = picture.get_size()
            column = [picture.get_at((w // 2, y)) for y in range(h)]
            middle = column[h // 2]
            face = [y for y, p in enumerate(column) if sum(abs(a - b) for a, b in zip(p, middle)) < self.EDGE]
            above, below = face[0], h - 1 - face[-1]
            self._row_edges = (above, below, h) if above + below > h / 8 else (0, 0, h)
        above, below, tall = self._row_edges
        # (as `_nine` lays the art: a sliced edge keeps its scale, a row stretched whole takes its share of the height)
        k = s if entry['slice'][1] or entry['slice'][3] else height / tall
        return above * k, below * k

    _row_edges = None

    def panel_colour(self, usual):
        """The panel's middle, for the fade over rows scrolled out of it: `usual` (Classic's teal) unless this skin's panel
        is plainly another colour (High School Story's is cream)."""
        if self._panel_colour is None:
            picture, p = self.picture(self.ui['panel']['picture']), self.ui['panel']
            self._panel_colour = tuple(picture.get_at((p['size'][0] // 2, sum(p['rows']) // 2)))[:3]
        return self._panel_colour if sum(abs(a - b) for a, b in zip(self._panel_colour, usual)) > 60 else usual

    _panel_colour = None

    def row_end(self):
        """Art pixels at a row's right end that its controls keep clear of (the spec's row `end`: User Test's tags end in an
        arrow), 0 for a plain band."""
        return self.ui['row'].get('end', 0)

    def switch(self, height, on):
        """The skin's own on/off switch (the spec's `switch`: its two pictures, their art size, each state's label and where
        it sits), `height` pixels high, or None for a skin without one (CoD's is drawn)."""
        spec = self.ui.get('switch')
        if not spec:
            return None
        key = ('switch', round(height), bool(on))
        found = self._made.get(key)
        if found is None:
            w, h = spec['size']
            scale = height / h
            found = pygame.transform.smoothscale(self.picture(spec['on' if on else 'off']),
                                                 (max(1, round(w * scale)), max(1, round(height)))).copy()
            words, x, y = spec['on_label' if on else 'off_label']
            colour = tuple(spec.get('label_colour', self.PILL_TEXT))
            self.text(found, words, spec.get('label_px', 17) * scale, colour, (round(x * scale), round(y * scale)))
            self._made[key] = found
        return found

    def timer(self, size, s, fraction):
        """Classic's combo bar running down: its dark backing, the gold fill cut to `fraction` (1 full, 0 empty)."""
        t = self.ui['timer']
        left, _, right, _ = t['slice']
        back = self._nine('timer', size, s, resource=t['back'], slice_=(left, 0, right, 0))
        surface = back.copy()
        if t.get('shrink'):
            # (the sequel's: its fill a capsule as long as the time left, its ends rounded as the bar's; owner,
            # 2026-11-24: cut square, its end was flat. Shorter than its two ends, it is cut from the shortest whole one.)
            shown = round(size[0] * max(0., min(1., fraction)))
            if shown:
                least = (left + right) * s
                fill = self._nine('timer', (max(shown, least), size[1]), s, resource=t['fill'], slice_=(left, 0, right, 0))
                surface.blit(fill, (0, 0), pygame.Rect(0, 0, shown, fill.get_height()))
            return surface
        fill = self._nine('timer', size, s, resource=t['fill'], slice_=(left, 0, right, 0))
        shown = max(0, min(fill.get_width(), round(fill.get_width() * fraction)))
        if shown:
            surface.blit(fill, (0, 0), pygame.Rect(0, 0, shown, fill.get_height()))
        return surface

    # Classic's Yes/No popup as a window, in a layer's frame points (HD's 768-point frame): its width, the title / body /
    # button sizes, a button pill and the gap between two buttons' centres.
    POPUP_W, POPUP_TITLE, POPUP_BODY, POPUP_LABEL, POPUP_PILL, POPUP_GAP = 640, 40, 25, 27, (230, 64), 260

    def window(self, layer, unit, frame_width, title, message, labels, *, pressed=None, spinner=None, dense=False):
        """Classic's popup centred on `layer` (`unit` pixels a frame point, the frame `frame_width` points wide): its
        curved backing scaled whole (stretched a little for a long message), the title in gold, the message off-white,
        a Play Now pill for each label (`pressed`: the index held down), or three pulsing dots at `spinner` (a phase).
        `dense`: the glass drawn twice, for a window over a list whose rows would show through it (the main menu's).
        Returns (the pills' rectangles, the backing's top and height, all in frame points; the message's lines). The
        message is at Menu Text Size, as far as the window then fits `layer`."""
        spec = self.ui['popup']
        art_w, art_h = spec['size']
        k = self.POPUP_W / art_w                                # frame points an art pixel
        across = round(self.POPUP_W * 0.74 * unit)
        room = (spec['text'][1] - spec['text'][0]) * k          # the backing's text band, frame points

        def placed():
            body_px = menu_text.px(self.POPUP_BODY) * unit
            words = long_words_broken(message or '', lambda words: self.font(body_px).size(words)[0] <= across)
            lines = self.wrap(words, body_px, across) if words else []
            pitch = self.pitch(body_px) / unit
            height = art_h * k + max(0., pitch * len(lines) - room)
            if menu_text.scale() > 1:
                # (the text's band is only part of the art, so the last lines of a long message ran over the buttons: taller
                # until they clear them)
                def over(height):
                    share = height / art_h                      # points an art pixel, stretched
                    foot = (spec['text'][0] + spec['text'][1]) / 2 * share + pitch * len(lines) / 2
                    return foot > spec['buttons'] * share - self.POPUP_PILL[1] / 2 - 4
                while labels and over(height) and height < 2000:
                    height += 8
            return body_px, lines, pitch, height
        with menu_text.at(menu_text.largest(lambda: placed()[3] <= layer.get_height() / unit - 60)):
            body_px, lines, pitch, height = placed()
        top = (layer.get_height() / unit - height) / 2
        left = (frame_width - self.POPUP_W) / 2
        stretch = height / (art_h * k)
        backing = self.popup((round(self.POPUP_W * unit), round(height * unit)))
        for _ in range(2 if dense else 1):
            layer.blit(backing, (round(left * unit), round(top * unit)))
        middle_x = round(frame_width / 2 * unit)
        self.text(layer, title, self.POPUP_TITLE * unit, self.POPUP_TITLE_COLOUR,
                  (middle_x, round((top + spec['title'] * k * stretch) * unit)))
        y = top + spec['text'][0] * k * stretch + (room * stretch - pitch * len(lines)) / 2 + pitch / 2
        for line in lines:
            if line:
                self.text(layer, line, body_px, self.POPUP_TEXT_COLOUR, (middle_x, round(y * unit)))
            y += pitch
        middle = top + spec['buttons'] * k * stretch
        if spinner is not None:
            for i in range(3):
                bright = .35 + .65 * max(0., 1 - abs(((spinner - i * .35) % 3) - 1))
                colour = tuple(round(c * bright) for c in self.GOLD)
                pygame.draw.circle(layer, colour, (round((frame_width / 2 - 32 + 32 * i) * unit), round(middle * unit)),
                                   round(8 * unit))
        rects = []
        centres = ([frame_width / 2] if len(labels) == 1
                   else [frame_width / 2 + self.POPUP_GAP * (i - (len(labels) - 1) / 2) for i in range(len(labels))])
        w, h = self.POPUP_PILL
        for index, (label, centre) in enumerate(zip(labels, centres)):
            rect = pygame.Rect(round(centre - w / 2), round(middle - h / 2), w, h)
            piece = self.pill((w * unit, h * unit), h * unit / 57, 'pressed' if pressed == index else 'idle')
            layer.blit(piece, (rect.x * unit, rect.y * unit))
            self.text(layer, label, self.POPUP_LABEL * unit, self.PILL_TEXT, (rect.centerx * unit, rect.centery * unit + unit))
            rects.append(rect)
        return rects, top, height, lines

    def arrow(self, target, centre, unit):
        """Classic's back arrow, white with a soft shadow, pointing left, centred on `centre` (`unit` pixels a point of
        the 156 x 58 back button)."""
        cx, cy = centre
        u = unit
        shape = [(cx - 22 * u, cy), (cx - 4 * u, cy - 15 * u), (cx - 4 * u, cy - 6 * u), (cx + 24 * u, cy - 6 * u),
                 (cx + 24 * u, cy + 6 * u), (cx - 4 * u, cy + 6 * u), (cx - 4 * u, cy + 15 * u)]
        pygame.draw.polygon(target, (0, 0, 0, 110), [(x + 2 * u, y + 3 * u) for x, y in shape])
        pygame.draw.polygon(target, self.TEXT + (255,), shape)

    def sized(self, resource, size):
        """A chc picture scaled whole to `size` (the dialogue skin's portrait ring and disc)."""
        key = ('sized', resource, round(size[0]), round(size[1]))
        found = self._made.get(key)
        if found is None:
            found = self._made[key] = pygame.transform.smoothscale(self.picture(resource),
                                                                   (max(1, round(size[0])), max(1, round(size[1]))))
        return found

    def popup(self, size):
        """Classic's Yes/No popup backing, scaled whole (its sides are curved)."""
        key = ('popup', round(size[0]), round(size[1]))
        found = self._made.get(key)
        if found is None:
            found = self._made[key] = pygame.transform.smoothscale(self.picture(self.ui['popup']['picture']),
                                                                   (round(size[0]), round(size[1])))
        return found

    def text(self, target, words, px, colour, centre=None, *, topleft=None, alpha=255, shadow=True):
        """Romic Bold `words`, centred on `centre` (or from `topleft`), with Classic's soft drop shadow (none under dark
        text: a light piece's)."""
        font = self.font(px)
        surface = font.render(words, True, colour)
        rect = surface.get_rect(center=centre) if centre is not None else surface.get_rect(topleft=topleft)
        if shadow and self.SHADOW and sum(colour[:3]) >= 300:
            shade = font.render(words, True, (0, 0, 0))
            shade.set_alpha(round(150 * alpha / 255))
            target.blit(shade, rect.move(max(1, px // 22), max(1, px // 14)))
        if alpha < 255:
            surface.set_alpha(alpha)
        target.blit(surface, rect)
        return rect

    def pitch(self, px):
        """A line's height for Romic Bold at `px`: its file's own line size is too tight (lines overlapped), so 1.3 x."""
        return max(self.font(px).get_linesize(), round(px * 1.3))

    def fit(self, words, px, width, height, smallest=None):
        """(px, lines): `words` wrapped to `width` at `px`, made smaller (down to `smallest`, two thirds of `px` by
        default) until its lines' pitch fits `height`."""
        smallest = smallest or px * 2 / 3
        while True:
            lines = self.wrap(words, px, width)
            if px <= smallest or self.pitch(px) * len(lines) <= height:
                return px, lines
            px = max(smallest, px - max(1, px / 14))

    def wrap(self, words, px, width):
        """Lines of `words` at `px` that fit `width` pixels; explicit newlines break."""
        font, lines = self.font(px), []
        for paragraph in words.split('\n'):
            current = ''
            for word in paragraph.split(' '):
                trial = f'{current} {word}' if current else word
                if current and font.size(trial)[0] > width:
                    lines.append(current)
                    current = word
                else:
                    current = trial
            lines.append(current)
        return lines
