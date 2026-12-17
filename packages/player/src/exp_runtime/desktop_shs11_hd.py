"""shshd-runtime: SHS '11's Memory and Reflex in the iOS HD word game's look (desktop_word_hd.py), the "Use Word Grid Skin" switch
(owner, 2026-11-04). The games play exactly as they do in '11's own look (shs11_games.py); only the drawing differs.

What each part becomes, from the art in the player's own HD bundle:
- The whole frame: the word game's scene, spinning haze, cloud edges and time and score, and the player's portrait in its ring.
- '11's grid: three rows of three of the word game's 3D cubes. A hidden cell is `?`, a right one green, a wrong one red, as the
  word game colours its start and wrong-prefix cubes. A cell changing turns over, as the word game's cubes do between boards.
- Memory's cue: the word game's question, sliding in. Its word: the orange keyword, going to the bottom left as a keyword does.
- Reflex's icons: '11's own (the addon's), since the word game has none like them, in the cube letters' blue on the cube faces,
  with their green bars. Its gauge: '11's bar and marker, between two small cube faces with its wrong and right icons.
- Points: the word game's "+N" flying to the score; a finished word or gauge throws off the word game's shards. Boxes: its tutorial
  popup. Spelling Bonus and "Time's up!": its centre banner.

Nothing in '11 or the word game says how these fit together: the arrangement is this player's.
"""
import math
from types import SimpleNamespace

from . import graphics as pygame
from . import motion as ui_motion

from .desktop_shs11_memory import memory_spec, translated_text
from .desktop_word_hd import (ATLAS, EFFECT_SLOTS, FRAME, HEADING_LINES, HEADING_SLIDE, SHARDS, TOP_FACE, EffectState, HdWordRenderer, Shard,
                              keyword_pose, turn_ms)
from .graphics import opaque
from .hd_gl import to_pil
from .shs.grid_layout import clamp, ease
from .addon_help import fill
from .shs11_games import (GRID_TEXT, OWN_ICON, REFLEX_TEXT, SHEET_ICONS, AGE, BAD, BARS, BARS_SHOWN, BONUS_SHOWN_MS, CUE, CUE_MS, DEAL, DELAY, ENTER, ENTER_MS, FLASH_MS_WORD, GAUGE, GOAL, HIDDEN,
                          LOOK, PENALTY, PICTURE, PLAY, READY, RIGHT, RIGHT_PICTURE, SELECT, SHOWN, SHUT_MS, SHUTTING, SKULL, SKULL_PICTURE, TIME_UP, TIME_UP_MS,
                          WRONG, WRONG_PICTURE)

BOARD = SimpleNamespace(width=3, height=3)
QUESTION_STROKE, QUESTION_EDGE = 120, 60        # how little blue is all stroke, and how much more is all fill
GRID_QUESTION, QUESTION_FONT = '\uF8FF', 'big'     # a hidden cell's face in Memory in a grid's place, and the font it comes from
ICON_BASE = 0xE000                      # a tile's "letter" that is one of Reflex's icons: + 10 x its picture + its bars
BAR_FRAMES = (14, 15, 16)
ICON_TINT = (60, 120, 225, 255)         # the cube letters' blue
ICON_HEIGHT = 382.5                     # board units, as `drawTileIcon` scales a picture tile's art
QUESTION_HEIGHT = 240                   # about the cube font's capitals
TURN_MS = 300                           # a cube turning to a new face (the word game's own take 700)
GAUGE_SCALE, GAUGE_Y = 1.25, 112        # in this frame
GAUGE_TILE = 88
POPUP_TITLES = {'shs11_memory': 'Memory', 'shs11_reflex': 'Reflex'}
MEMORY_BOXES = {GOAL: 'goal', LOOK: 'look', SHOWN: 'select', BAD: 'careful', READY: 'ready'}
REFLEX_BOXES = {GOAL: 'goal', GAUGE: 'gauge', SELECT: 'select', BARS: 'bars', PENALTY: 'penalty', SKULL: 'skull', READY: 'ready'}
# Without '11's addon (a Creator episode's Reflex with its own icons; owner, 2026-11-17): the sheet's box, bars drawn in its green,
# and a gauge of plain bars with a round marker, in place of the addon's pictures.
PLAIN_BOX = (74, 64)
BAR_GREEN, BAR_EDGE = (70, 190, 70, 255), (20, 90, 20, 255)
GAUGE_TRAVEL, GAUGE_HEIGHT = 300, 22
GAUGE_TRACK, GAUGE_FILL, GAUGE_MARKER = (20, 40, 80), (70, 190, 70), (250, 250, 250)


def icon_area(frames, box):
    """Where an episode's own icon goes in '11's icon box: where its own icons sit (sheet frames 0-13), as a Rect. Their bars
    overlap the icon's right side, as on '11's own icons."""
    rects = [pygame.Rect(f[4], f[5], f[2], f[3]) for f in frames[:SHEET_ICONS]]
    return rects[0].unionall(rects[1:]).clip(pygame.Rect(0, 0, *box))


class Shs11HdRenderer(HdWordRenderer):
    edge_bar = 'gear'

    def __init__(self, resources, art):
        super().__init__(resources, art)
        self.cursor = 4
        self.cursor_shown = False
        self.game = None
        self.turns = {}
        self._loaded = None
        self._has_addon = None
        self._pictures = {}

    def _spec(self):
        if self._loaded is None:
            self._loaded = memory_spec(self.resources)
        return self._loaded

    def available(self):
        """The player's HD bundle has the word game's art, and the library the addon's."""
        try:
            found = self._spec()
        except Exception:                               # a damaged addon: '11's own look says so
            return False
        return found is not None and found[0].get('reflex') is not None and super().available()

    def art_available(self):
        """The player's HD bundle has the word game's art, which is all Memory in a grid's place needs (it wants no addon)."""
        return HdWordRenderer.available(self)

    def has_addon(self):
        """Whether the library has SHS '11's addon (a damaged one counts as none). Without it, Memory is drawn as it is in a
        grid's place: an episode made in the Creator may play Memory with only SHS HD's art (owner, 2026-11-17)."""
        if self._has_addon is None:
            try:
                self._has_addon = self._spec() is not None
            except Exception:                           # a damaged addon: as if it weren't there
                self._has_addon = False
        return self._has_addon

    def alpha(self, game):
        return None

    def picture(self, resource):
        found = self._pictures.get(resource)
        if found is None:
            import io
            found = self._pictures[resource] = pygame.image.load(io.BytesIO(self._spec()[1].read(resource)), 's11.png').convert_alpha()
        return found

    # -- what a cell shows ----------------------------------------------
    def icon_tile(self, code):
        """A Reflex icon and its bars, in the sheet's own box, as a PIL image with its width in board units."""
        code -= ICON_BASE
        picture, bars = code // 10, code % 10
        loaded = self._spec() if self.has_addon() else None
        spec = loaded[0]['reflex']['icons'] if loaded is not None else None
        key = ('tile', code)
        found = self._pictures.get(key)
        if found is None:
            box = pygame.Surface(spec['box'] if spec else PLAIN_BOX, pygame.SRCALPHA).convert_alpha()
            if picture >= OWN_ICON:
                # The episode's own picture (owner, 2026-11-17), as it is: the author's colours, not the cube letters' blue.
                import io
                own = pygame.image.load(io.BytesIO(self.resources.read_asset(picture)), 'own.png').convert_alpha()
                # Where '11's icons sit in the box (beside its bars), or most of a plain box above its bars.
                area = (icon_area(spec['frames'], spec['box']) if spec is not None
                        else pygame.Rect(round(box.get_width() * .1), round(box.get_height() * .06),
                                         round(box.get_width() * .8), round(box.get_height() * .72)))
                scale = min(area.width / own.get_width(), area.height / own.get_height())
                own = pygame.transform.smoothscale(own, (max(1, round(own.get_width() * scale)), max(1, round(own.get_height() * scale))))
                box.blit(own, own.get_rect(center=area.center))
            else:
                sheet = self.picture(spec['picture'])
                x, y, w, h, ox, oy = spec['frames'][picture][:6]
                part = sheet.subsurface((x, y, w, h)).copy()
                part.fill(ICON_TINT, special_flags=pygame.BLEND_RGBA_MULT)
                box.blit(part, (ox, oy))
            if spec is not None:
                sheet = self.picture(spec['picture'])
                for frame in BAR_FRAMES[:bars]:
                    x, y, w, h, ox, oy = spec['frames'][frame][:6]
                    box.blit(sheet, (ox, oy), (x, y, w, h))
            else:
                self.plain_bars(box, bars)
            found = self._pictures[key] = to_pil(box), box
        return found

    @staticmethod
    def plain_bars(box, bars):
        """An icon's bars without the addon's art: up to three green bars along the box's foot, the sheet's way of showing them."""
        width, height = box.get_size()
        bar_w, bar_h, gap = round(width * .2), max(3, round(height * .09)), round(width * .06)
        left = (width - (3 * bar_w + 2 * gap)) // 2
        for n in range(bars):
            rect = pygame.Rect(left + n * (bar_w + gap), height - bar_h - 2, bar_w, bar_h)
            pygame.draw.rect(box, BAR_GREEN, rect)
            pygame.draw.rect(box, BAR_EDGE, rect, 1)

    def question_mark(self):
        """Memory's `?`, which the cube font hasn't got: '11's letter font's, in the cube letters' blue."""
        found = self._pictures.get('?')
        if found is None:
            font = self._spec()[0]['fonts']['letters']
            x, y, w, h = font['glyphs'][str(ord('?'))][:4]
            part = self.picture(font['picture']).subsurface((x, y, w, h)).copy()
            part.fill(ICON_TINT[:3] + (0,), special_flags=pygame.BLEND_RGBA_MAX)
            part.fill(ICON_TINT, special_flags=pygame.BLEND_RGBA_MIN)
            found = self._pictures['?'] = to_pil(part)
        return found

    def grid_question_mark(self):
        """The same, for Memory in a grid's place: '11's with its addon (owner, 2026-11-04), so the addon is never needed for it, else
        the HD word game's big font's. Only that one's white fill, in the cube letters' blue: its orange stroke would make it far
        heavier than they are. Orange is low in blue, white isn't."""
        found = self._pictures.get(GRID_QUESTION)
        if found is None:
            try:
                has_addon = self._spec() is not None
            except Exception:                           # a damaged addon: as if it weren't there
                has_addon = False
            if has_addon:
                found = self._pictures[GRID_QUESTION] = self.question_mark()
                return found
            font = self.font(QUESTION_FONT)
            x, y, w = font.font.glyph('?')
            part = font.sheet.subsurface((x, y, w, font.height)).copy()
            for py in range(part.get_height()):
                for px in range(part.get_width()):
                    colour = part.get_at((px, py))
                    keep = clamp((min(colour.r, colour.g, colour.b) - QUESTION_STROKE) / QUESTION_EDGE)
                    part.set_at((px, py), (*ICON_TINT[:3], round(colour.a * keep)))
            found = self._pictures[GRID_QUESTION] = to_pil(part.subsurface(part.get_bounding_rect()).copy())
        return found

    def glyph_quad(self, char, vertex, depth, mirrored, symbols):
        if char == GRID_QUESTION:
            image, h = self.grid_question_mark(), QUESTION_HEIGHT
        elif char == '?':
            image, h = (self.question_mark() if self.has_addon() else self.grid_question_mark()), QUESTION_HEIGHT
        elif ord(char) >= ICON_BASE:
            image, h = self.icon_tile(ord(char))[0], ICON_HEIGHT
        else:
            return super().glyph_quad(char, vertex, depth, mirrored, symbols)
        w = h * image.width / image.height
        left, up = -w / 2, -h / 2
        xs = (left + w, left) if mirrored else (left, left + w)
        return image, [vertex(xs[0], up, depth), vertex(xs[1], up, depth), vertex(xs[1], up + h, depth), vertex(xs[0], up + h, depth)]

    @staticmethod
    def memory_cell(game, cell):
        """(the face's letter, the cube's colour)."""
        show = game.shows[cell]
        if show == RIGHT:
            return game.cells[cell], 2
        if show == WRONG:
            return 'X', 4
        if show == HIDDEN:
            return GRID_QUESTION if game.grid else '?', 0
        if game.phase in (DEAL, LOOK) and cell in game.order[:len(game.landing)]:
            return game.cells[cell], 0
        return '', 0

    @staticmethod
    def reflex_cell(game, cell):
        icon = game.cells[cell]
        mode = {RIGHT: 2, WRONG: 4}.get(game.shows[cell], 0)
        if not icon or icon[SHUTTING] >= 0 or icon[AGE] < icon[DELAY]:
            return '', mode
        return chr(ICON_BASE + icon[PICTURE] * 10 + icon[BARS_SHOWN]), mode

    def board_cells(self, game, reflex):
        """The cubes, each turning from what it showed when that changed."""
        for cell in range(9):
            face, mode = self.reflex_cell(game, cell) if reflex else self.memory_cell(game, cell)
            turn = self.turns.get(cell)
            if turn is None or turn[0] != face:
                turn = self.turns[cell] = [face, turn[0] if turn else '', game.visual_ms]
            length = ((SHUT_MS if not face else game.row[FLASH_MS_WORD]) if reflex else TURN_MS)
            angle = (1 - clamp(turn_ms(game.visual_ms - turn[2], cell) / length)) * 180
            if not reflex and ui_motion.reduced():
                angle = 0       # (Limited Animations: Memory's cubes show their face at once; Reflex's turn is its timing)
            self.cube(3, 3, cell % 3, cell // 3, mode, face, turn[1] if angle else '', angle=angle)

    def warm_icons(self, game):
        for row in game.rounds:
            for picture in (row[RIGHT_PICTURE], row[WRONG_PICTURE], row[SKULL_PICTURE]):
                for bars in range(len(BAR_FRAMES) + 1):
                    self.icon_tile(ICON_BASE + picture * 10 + bars)

    # -- the rest of the frame --------------------------------------------
    def hud(self, game):
        strings = self.strings()
        seconds = math.ceil(game.clock_ms / 1000)
        for text, edge, y, mono in ((strings[32], 412, 4, None), (f'{seconds:03}', 412, 44, '3'),
                                    (strings[33], 620, 4, None), (f'{game.score:05}', 620, 44, '3')):
            self.text('status', text, edge, y, right=True, monospace=mono)

    def heading(self, game):
        """The cue as the word game's question, and its word as the keyword."""
        if not game.word or game.phase == GOAL:
            return
        since = game.phase_ms if game.phase == CUE and not ui_motion.reduced() else CUE_MS     # (Limited Animations)
        font = self.font('status')
        for index, (line, (x, y)) in enumerate(zip(font.wrap(self.cue_line(game), 768 - 2 * 250)[:3], HEADING_LINES)):
            x += int((1 - ease(since / 1800 + (2 - index) * .1, 0, .9, .85)) * HEADING_SLIDE)
            self.text('status', line, x, y)
        big = self.font('big')
        pose = keyword_pose(since / CUE_MS, 0, big.width(game.word), 1, big.height)
        if pose is not None:
            self.scaled_text('big', game.word, *pose, 1.)

    @staticmethod
    def cue_line(game):
        return game.cue

    def gauge_tile(self, frame_top, picture, centre):
        key = ('gauge', frame_top, picture)
        found = self._pictures.get(key)
        if found is None:
            face = pygame.transform.smoothscale(self.atlas(ATLAS).frame(frame_top), (GAUGE_TILE, GAUGE_TILE))
            box = self.icon_tile(ICON_BASE + picture * 10)[1]
            height = round(GAUGE_TILE * .85)
            icon = pygame.transform.smoothscale(box, (round(height * box.get_width() / box.get_height()), height))
            face.blit(icon, icon.get_rect(center=face.get_rect().center))
            found = self._pictures[key] = face
        self.canvas.blit(found, found.get_rect(center=centre))

    def plain_gauge(self, game):
        """The gauge without the addon's bar and marker: a track, its fill up to the marker, and a round marker, between the
        same two small cube faces with the wrong and right icons."""
        span = GAUGE_TRAVEL * GAUGE_SCALE
        left, top = (FRAME[0] - span) / 2, GAUGE_Y
        drop = 0
        if game.phase == ENTER:
            drop = round((max(0, game.phase_ms) / ENTER_MS) ** 2 * (top + GAUGE_TILE))
        height = round(GAUGE_HEIGHT * GAUGE_SCALE)
        y = top + GAUGE_TILE / 2 - height / 2 - drop
        track = pygame.Rect(round(left), round(y), round(span), height)
        pygame.draw.rect(self.canvas, GAUGE_TRACK, track, border_radius=height // 2)
        at = round(span * min(1000, max(0, game.marker_at)) / 1000)
        if at > 0:
            pygame.draw.rect(self.canvas, GAUGE_FILL, (track.left, track.top, at, height), border_radius=height // 2)
        pygame.draw.circle(self.canvas, GAUGE_MARKER, (track.left + at, track.centery), round(height * .7))
        middle = round(top + GAUGE_TILE / 2) - drop
        self.gauge_tile(TOP_FACE[4], game.row[WRONG_PICTURE], (round(left - GAUGE_TILE / 2 - 6), middle))
        self.gauge_tile(TOP_FACE[2], game.row[RIGHT_PICTURE], (round(left + span + GAUGE_TILE / 2 + 6), middle))

    def draw_gauge(self, game):
        if not self.has_addon():
            self.plain_gauge(game)
            return
        spec = self._spec()[0]['reflex']
        marker, bar = spec['marker'], spec['bar']
        scale = GAUGE_SCALE
        span = (marker['travel'] + 43) * scale
        left, top = (FRAME[0] - span) / 2, GAUGE_Y
        drop = 0
        if game.phase == ENTER:
            drop = round((max(0, game.phase_ms) / ENTER_MS) ** 2 * (top + GAUGE_TILE))
        picture = self.picture(bar['picture'])
        key = ('bar', scale)
        found = self._pictures.get(key)
        if found is None:
            found = self._pictures[key] = pygame.transform.smoothscale(picture, (round(picture.get_width() * scale), round(picture.get_height() * scale)))
        bar_top = top + round((bar['place'][1] - marker['place'][1]) * scale)
        self.canvas.blit(found, (round(left + (bar['place'][0] - marker['place'][0]) * scale), bar_top))
        picture = self.picture(marker['pictures'][game.marker_look])
        key = ('marker', game.marker_look, scale)
        found = self._pictures.get(key)
        if found is None:
            found = self._pictures[key] = pygame.transform.smoothscale(picture, (round(picture.get_width() * scale), round(picture.get_height() * scale)))
        self.canvas.blit(found, (round(left + marker['travel'] * scale * game.marker_at / 1000), top))
        middle = top + round(found.get_height() * .62)
        self.gauge_tile(TOP_FACE[4], game.row[WRONG_PICTURE], (round(left - GAUGE_TILE / 2 - 6), middle - drop))
        self.gauge_tile(TOP_FACE[2], game.row[RIGHT_PICTURE], (round(left + span + GAUGE_TILE / 2 + 6), middle - drop))

    def floats(self, game):
        """The word game's "+N": it waits over its cell, then flies to the score as it arrives."""
        for ms, points, cell in game.pending:
            x, y = self.cell_center(BOARD, cell) if cell >= 0 else (384, 512)
            if ms < 400 and not ui_motion.reduced():   # (Limited Animations: it waits over its cell, then is counted)
                f = ease(1 - ms / 400)
                x, y = x + (520 - x) * f, y + (84 - y) * f
            self.text('status', f'+{points}', x, y)

    def shards(self, game, reflex):
        state = self._effects
        if state is None or state.game is not game:
            state = self._effects = EffectState(game)
            state.done = False
        dt = min(250, game.visual_ms - state.last)
        state.last = game.visual_ms
        done = game.full if reflex else bool(game.word) and game.found >= len(game.word)
        if done and not state.done:
            cells = [game.flash[0]] if reflex else game.order
            for x, y in (self.cell_center(BOARD, cell) for cell in cells[-EFFECT_SLOTS:]):
                scale = 1 + (y - 300) * .00110497
                for _ in range(SHARDS):
                    state.shards.append(Shard(x + state.rng.randrange(50), y + state.rng.randrange(50), scale, state.rng.randrange(250),
                                              state.rng.randrange(350) - 250, state.rng.randrange(360), state.rng.randrange(360),
                                              state.rng.randrange(5000)))
        state.done = done
        state.score = state.shown = game.score
        state.tick(dt)
        self.draw_effects(state)

    def box(self, title, text):
        """The word game's tutorial popup, where its `bottom` place leaves the board and what's over it in sight."""
        surface, text_height = self.popup(title, text)
        centre = 1024 - ((text_height + 40) / 2 + 60)
        self.canvas.blit(surface, (round(384 - self.POPUP_WIDTH / 2), round(centre - surface.get_height() / 2)))

    def banner_text(self, text, age, length):
        scale = clamp(age / 200)
        alpha = scale if age < 200 else clamp(1 - (age / length - .6) / .4)
        if ui_motion.reduced():
            scale = alpha = 1.                  # (Limited Animations: whole for as long as it's up)
        self.scaled_text('big', text, 384, 512, scale, alpha)

    def cell_at(self, x, y):
        return self.hit((x, y), SimpleNamespace(problem=BOARD, selection=()))

    # -- frame ------------------------------------------------------------
    def draw(self, session):
        name = session.pending.name
        reflex = name == 'shs11_reflex'
        game = session.engine.shs11_reflex if reflex else session.engine.shs11_memory
        if self.game is not game:
            self.game, self.turns, self._effects = game, {}, None
            if reflex:                          # now, not in the middle of its first set
                self.warm_icons(game)
        spec = None if (game.grid if not reflex else False) or not self.has_addon() else self._spec()[0]
        texts = GRID_TEXT if spec is None else translated_text(self.resources, 'memory', spec['text'])
        background = session.pending.details.get('background_id', session.engine.panel.background_id)
        size = self.canvas_size()
        if size == FRAME:
            if self.canvas.get_size() != FRAME:
                self.canvas = pygame.Surface(FRAME).convert()
            self.dy = 0
            self.backdrop(game, background)
            self.play(session, game, reflex, spec, texts)
            return
        # A taller frame, as the word game's (desktop_word_hd.HdWordRenderer.draw): the scene over all of it, the time and
        # score at its top (below a phone's status bar), the game in HD's 3:4 centred.
        if self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size).convert()
        whole = self.canvas
        self.dy = (size[1] - FRAME[1]) // 2
        self.tall_scene(game, background)
        self.canvas = whole.subsurface((0, self.top_pad, FRAME[0], size[1] - self.top_pad))
        try:
            self.hud(game)
        finally:
            self.canvas = whole
        self.canvas = whole.subsurface((0, self.dy, *FRAME))
        try:
            self.play(session, game, reflex, spec, texts, hud=False)
        finally:
            self.canvas = whole
        opaque(self.canvas)

    def play(self, session, game, reflex, spec, texts, hud=True):
        """Everything over the scene: the portraits, the time and score (`hud`), the board and what goes over it."""
        name = session.pending.name
        self.portraits(session, game)
        if hud:
            self.hud(game)
        if reflex and game.row and game.phase != GOAL:
            self.draw_gauge(game)
        self.board_cells(game, reflex)
        if not reflex:
            self.heading(game)                  # over the board: the keyword crosses it on its way to the corner
        if self.cursor_shown and game.phase == PLAY:
            self.cursor_outline(BOARD)
        self.shards(game, reflex)
        self.floats(game)
        if not reflex and game.bonus_ms > 0:
            self.banner_text(texts['spelling'], BONUS_SHOWN_MS - game.bonus_ms, BONUS_SHOWN_MS)
        if reflex:
            key = REFLEX_BOXES.get(game.phase) if game.tutorial and game.wait_ms <= 0 else None
            if key is not None:
                self.box(POPUP_TITLES[name], fill((translated_text(self.resources, 'reflex', spec['reflex']['text'])
                                                   if spec is not None else REFLEX_TEXT)[key], pygame.input_kind()))
        else:
            key = MEMORY_BOXES.get(game.phase) if game.tutorial or game.phase == GOAL else None
            if game.tutorial and game.phase == DEAL:
                key = 'look'
            if key is not None:
                self.box(POPUP_TITLES[name], texts[key])
        if game.phase == TIME_UP:
            self.banner_text(self.strings()[57], TIME_UP_MS - game.phase_ms, TIME_UP_MS)
        opaque(self.canvas)

