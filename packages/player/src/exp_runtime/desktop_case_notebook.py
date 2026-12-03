"""shshd-runtime: a story's journal as its game's own notebook (owner, 2026-12-02; reference/V120_PLAN.md I3): Secret in
the Shadows' (`ch2` revision 5, its JournalUI / notebookPrefab), opened by the pause menu's Case Journal.

The book over the dimmed screen, every part's notes so far (quest_journal.quests: each part's title in bold, then its
entries) set on its pages, opened at the newest. A frame no taller than 2:3 (a computer, the iPad) shows the whole book,
two pages a spread; a taller one (a phone) shows one page at a time, the book's half it is on, so the text is twice the
size (owner, 2026-12-02). The corner buttons turn (dimmed where there is no page that way, shown from three pages, as the
game's), the close button, Escape or a tap anywhere else closes it; the arrow keys turn too.

The spec (an add-on resource; cod/profile.py NOTEBOOKS names it per pack) gives the pictures, the fonts and the places,
from the book's centre on the game's 1066 x 600 stage, y up (claire_hart_shadows.notebook_resources).
"""
import io
import json

from . import graphics as pygame

SINGLE_ABOVE = 1.5          # frames taller than 2:3 show one page at a time
FILL = 0.94                 # of the frame the book (or page) may take, each way
DISABLED_ALPHA = 76         # a corner with no page that way (the game's)
CORNERS_FROM = 3            # pages before a spread's corners show (the game's); a page at a time: two


def blocks(journal):
    """The notes as [(text, bold)] paragraphs: each part's title, then its lines, a blank paragraph between parts."""
    out = []
    for n, (title, lines) in enumerate(journal):
        if n:
            out.append(('', False))
        out.append((title, True))
        for line in (lines or '').split('\n'):
            out.append((line, False))
    return out


def wrap(text, font, width):
    """`text` as lines no wider than `width` in `font` (a long word on a line of its own)."""
    if not text.strip():
        return ['']
    lines, line = [], ''
    for word in text.split():
        trial = f'{line} {word}' if line else word
        if line and font.size(trial)[0] > width:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    return lines


def paginate(paragraphs, fonts, width, per_page):
    """[[(line, bold)]] pages of `per_page` lines; a page never starts with a blank line."""
    lines = []
    for text, bold in paragraphs:
        lines += [(line, bold) for line in wrap(text, fonts[bold], width)]
    pages, page = [], []
    for line in lines:
        if not page and not line[0] and pages:
            continue
        page.append(line)
        if len(page) == per_page:
            pages.append(page)
            page = []
    if page or not pages:
        pages.append(page)
    return pages


class CaseNotebook:
    def __init__(self, library, addon, spec_id, journal, play=None):
        self.library, self.addon = library, addon
        data = library.addon_resource(addon, spec_id)
        if data is None:
            raise ValueError(f'The {addon} add-on has no notebook: import its latest build')
        self.spec = json.loads(data)
        self.paragraphs = blocks(journal)
        self.play = play                        # (called with the page-flip sound's resource)
        self.page = None                        # the first page shown (a spread's left one); None: the newest
        self.single = False
        # A press began on the open notebook: only its release is a tap. (The pause menu's row opens it on the press, so
        # that press lifts on the notebook; owner's g54 review 2026-12-03: it closed as it opened.)
        self.pressed = False
        self._pictures, self._fonts, self._layout = {}, {}, None
        self._drawn = None                      # (key, surface): the composed book, made again only when it changes

    # -- pieces -------------------------------------------------------------------------------------------------------------
    def picture(self, name):
        if name not in self._pictures:
            resource = self.spec['pictures'][name][0]
            data = self.library.addon_resource(self.addon, resource)
            if data is None:
                raise ValueError(f'The {self.addon} add-on is missing resource {resource}')
            self._pictures[name] = pygame.image.load(io.BytesIO(data)).convert_alpha()
        return self._pictures[name]

    def font(self, bold, px):
        key = (bold, px)
        if key not in self._fonts:
            data = self.library.addon_resource(self.addon, self.spec['bold' if bold else 'font'])
            self._fonts[key] = pygame.font.Font(io.BytesIO(data), px) if data is not None else pygame.font.Font(None, px)
        return self._fonts[key]

    # -- layout -------------------------------------------------------------------------------------------------------------
    def layout(self, frame):
        """(scale, book rect, single) for `frame` (window pixels), the pages set at that size."""
        book_w, book_h = self.spec['pictures']['book'][1:]
        single = frame.height > frame.width * SINGLE_ABOVE
        shown_w = self.spec['spine'] if single else book_w
        # (the close button stands above the book's top: counted each way, so a frame the book's height fills keeps it
        # whole; iPad landscape, 2026-12-03: its top was cut by the screen's edge)
        over = max(0., self.spec['close'][1] + self.spec['pictures']['btn_secondary_round'][2] / 2 - book_h / 2)
        scale = min(frame.width * FILL / shown_w, frame.height * FILL / (book_h + 2 * over))
        size = self.spec['text']['size']
        px = max(8, round(size * scale))
        key = (px, round(scale * 1000))
        if self._layout is None or self._layout[0] != key:
            fonts = {False: self.font(False, px), True: self.font(True, px)}
            width = round(self.spec['pages'][0][2] * scale)
            per_page = max(1, int(self.spec['pages'][0][3] // self.spec['text']['line']))
            self._layout = (key, paginate(self.paragraphs, fonts, width, per_page), fonts)
        self.single = single
        rect = pygame.Rect(0, 0, round(shown_w * scale), round(book_h * scale))
        rect.center = frame.center
        return scale, rect

    @property
    def pages(self):
        return self._layout[1] if self._layout else []

    def step(self):
        return 1 if self.single else 2

    def first(self):
        """The first page shown now: the page (or spread) where the newest part begins, until turned (owner's g54 review,
        2026-12-03: opened at the last page, the reader landed halfway through a part)."""
        last = max(0, len(self.pages) - 1)
        page = self.newest() if self.page is None else min(self.page, last)
        return page if self.single else page - page % 2

    def newest(self):
        """The page holding the newest part's title (a bold line), else the last page."""
        return next((n for n in range(len(self.pages) - 1, -1, -1) if any(bold for _, bold in self.pages[n])),
                    max(0, len(self.pages) - 1))

    def corners(self):
        """Whether the turning corners show: more pages than are shown at once (the game's three for a spread; two a page
        at a time on a tall frame: owner's g54 review 2026-12-03, a two-page journal opened with no way back)."""
        return len(self.pages) >= (2 if self.single else CORNERS_FROM)

    def turn(self, delta):
        """Turn a page (or spread) back (-1) or on (+1); whether it turned."""
        target = self.first() + delta * self.step()
        if not 0 <= target < len(self.pages):
            return False
        self.page = target
        if self.play is not None:
            self.play(self.spec['flip'])
        return True

    # -- the buttons ----------------------------------------------------------------------------------------------------------
    def _places(self, scale, rect):
        """{'prev' / 'next' / 'close': its rect in window pixels}."""
        spine = self.spec['spine']
        # (a page's own half: the left page's book x 0..spine, the right page's spine..width)
        offset = (spine if self.single and self.first() % 2 else 0) if self.single else 0
        cx = rect.x + (spine - offset) * scale                  # the book's centre (the spine), in the window
        cy = rect.centery
        out = {}
        w, h = self.spec['pictures']['btn_secondary_round'][1:]
        size = (round(w * scale), round(h * scale))
        def at(x, y):
            r = pygame.Rect((0, 0), size)
            r.center = (round(cx + x * scale), round(cy - y * scale))
            return r
        (lx, ly), (rx, ry) = self.spec['corners']
        if self.single:
            # (one page: its outer corner as the book's, the other just inside the spine; the close at its top by the spine
            # on a left page, the book's own on a right one)
            inner = 12 + w / 2
            # (both below the text, between it and the book's foot, as far outside the text's two sides: at the corners'
            # height the spine-side one covered a line's first letters, and the owner asked for the pair alike; g54
            # review, 2026-12-03)
            x0, top, width, tall = self.spec['pages'][0]
            low = ((top - tall) - self.spec['pictures']['book'][2] / 2) / 2
            outer = 2 * x0 + width + inner                      # (the left page's outer side; a right page's mirrored)
            left_page = self.first() % 2 == 0
            out['prev'] = at(outer, low) if left_page else at(inner, low)
            out['next'] = at(-inner, low) if left_page else at(-outer, low)
            # (the close at the page's top right, as far in from its edge on either page: a right page's at the book's
            # own corner ran past the screen's edge on a phone; iPad smoke test, 2026-12-03)
            out['close'] = at(-inner if left_page else spine - inner, self.spec['close'][1])
        else:
            out['prev'], out['next'] = at(lx, ly), at(rx, ry)
            out['close'] = at(*self.spec['close'])
        return out

    def hit(self, pos, frame):
        """'prev', 'next', 'close' or None (anywhere else) for a tap at window point `pos`."""
        scale, rect = self.layout(frame)
        for name, area in self._places(scale, rect).items():
            if area.inflate(area.width // 2, area.height // 2).collidepoint(pos):
                if name in ('prev', 'next') and not self.corners():
                    continue
                return name
        return None

    def tap(self, pos, frame):
        """A tap: the corners turn, anything else closes. Returns whether the notebook stays open."""
        name = self.hit(pos, frame)
        if name in ('prev', 'next'):
            self.turn(-1 if name == 'prev' else 1)
            return True
        return False

    # -- drawing ------------------------------------------------------------------------------------------------------------
    def draw(self, window, frame):
        scale, rect = self.layout(frame)
        key = (frame.size, rect.size, self.single, self.first(), len(self.pages))
        if self._drawn is None or self._drawn[0] != key:
            self._drawn = (key, self._compose(scale, rect, frame))
        dim = pygame.Surface(frame.size, pygame.SRCALPHA)
        dim.fill((0, 0, 0, self.spec.get('dim', 166)))
        window.blit(dim, frame)
        window.blit(self._drawn[1], frame)

    def _compose(self, scale, rect, frame):
        layer = pygame.Surface(frame.size, pygame.SRCALPHA)
        local = rect.move(-frame.x, -frame.y)
        book = self.picture('book')
        spine = self.spec['spine']
        if self.single:
            half = self.first() % 2
            area = pygame.Rect(round(spine) if half else 0, 0, book.get_width() - round(spine) if half else round(spine),
                               book.get_height())
            piece = book.subsurface(area)
        else:
            piece = book
        layer.blit(pygame.transform.smoothscale(piece, local.size), local)
        colour = tuple(self.spec['text']['colour'])
        line_h = self.spec['text']['line'] * scale
        fonts = self._layout[2]
        cx = local.x + (spine - (spine if self.single and self.first() % 2 else 0)) * scale
        cy = local.centery
        shown = [self.first()] if self.single else [self.first(), self.first() + 1]
        for page_index in shown:
            if page_index >= len(self.pages):
                continue
            side = page_index % 2
            x, top = self.spec['pages'][side][:2]
            for n, (line, bold) in enumerate(self.pages[page_index]):
                if line:
                    text = fonts[bold].render(line, True, colour)
                    layer.blit(text, (round(cx + x * scale), round(cy - top * scale + n * line_h)))
        places = self._places(scale, rect)
        button = pygame.transform.smoothscale(self.picture('btn_secondary_round'), places['close'].size)
        for name, icon_name, enabled in (
                ('prev', 'icn_arrow_left', self.first() > 0),
                ('next', 'icn_arrow_right', self.first() + self.step() < len(self.pages)),
                ('close', 'icn_close', True)):
            if name != 'close' and not self.corners():
                continue
            area = places[name].move(-frame.x, -frame.y)
            icon = self.picture(icon_name)
            fit = min(area.width * 0.55 / icon.get_width(), area.height * 0.55 / icon.get_height())
            icon = pygame.transform.smoothscale(icon, (max(1, round(icon.get_width() * fit)),
                                                       max(1, round(icon.get_height() * fit))))
            piece = button.copy()
            piece.blit(icon, icon.get_rect(center=(area.width // 2, area.height // 2)))
            if not enabled:
                piece.set_alpha(DISABLED_ALPHA)
            layer.blit(piece, area)
        return layer

    def report(self):
        """The test channel's view: the page shown first, the page count, the mode."""
        return dict(page=self.first(), pages=len(self.pages), single=self.single)
