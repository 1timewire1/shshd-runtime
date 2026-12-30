"""shshd-runtime: High School Story's bubble game drawn (hss_bubbles.BubbleGame), with HSS's own art from its add-on (shshss,
29400-29499: tools/translate/hss_addon.py bubble_art). The round's screen, 384 points wide, fills the frame 768 pixels wide,
two pixels a point, so the HD art keeps its own size: 512 points tall in HD's 3:4 frame (768 x 1024), as tall as a taller
frame is below a phone's status bar (the world is fitted to it before the round's first bubble: BubbleGame.fit), the
background covering the whole frame (g54, 2026-12-05: the 3:4 round sat at the bottom of the phone's screen). The places are HSS's ccb files' (bubble_game_bubble/target/stage.ccb,
HSS_BUBBLE_DECOMPILE.md section 8): the bubble's picture 7 points below its body's centre (its tail hangs under it), a
target's word on its middle and its pips flying in from its outer edge, the clock at the top and the score bar at the
bottom. Nothing here decides anything in the game.

Left out: the player's avatar in the lower left (the gear is there) and the back arrow (the round plays to its end);
the score bar, whose ccb wasn't read, is drawn plainly (HSS's cap picture stretched, the score against the round's most, its
star marks and the best so far), moved right of the gear; the dialogs are drawn in the HSS skin's colours rather than from its 9-slice."""
import io
import math

from . import addon_help, graphics as pygame
from .hss_bubbles import (ART, ART_BASE, ASK, BACKGROUND_BASE, BAD_TINT, CLOSE, COLOURS, CORNERS, FADE_TIME, FIZZLE,
                          FRAME_W, GOALS, INTRO, OPEN_PER_MATCH, PENALTY, PIP, PLAY, POP, POP_TIME, PTM, PULL,
                          READY, SLIDE, SLIDES, STROKE, TARGET_H, TARGET_W, TEXT, TIME_UP, TIMER_COLOUR,
                          TIMER_WARNING_COLOUR)

ADDON = 'shshss'
FRAME = (768, 1024)
K = 2                                   # pixels a point
BUBBLE_SPRITE = (-44.5, 24.0)           # the thought bubble's top left from the body's centre, points, y up
TARGET_SPRITE = (-57.0, 27.5)           # target.png's (at (7, 0) of the 128 x 62 target)
PIPS = (((12, 7), (34, 0), (57, -3), (80, -3)),          # each corner's four, from its target's bottom left (ccb)
        ((115, 7), (92, 0), (69, -3), (46, -3)),
        ((115, 54), (92, 58), (69, 61), (46, 61)))
PIP_ORIGINS = ((-12, 24), (140, 24), (140, 42))
INTRO_FRAMES = ('minigame_3', 'minigame_2', 'minigame_1', 'minigame_go')
SCORE_BAR = (312, 18)
SCORE_BAR_LEFT = 52                     # (HSS's 312 points, moved right of the gear: HSS centred it, its avatar to the left)
# The tutorial's demo, from its upper-left target's centre (points, y up): bubble_game_tutorial_overlay.ccb's upperLeftGroup
# places its bubble (320, -155), arrow (215, -93) and second hand (108, -45) against a target at (64, -51) of the group.
# The hands are drawn with their fingertip on the bubble or the target (their anchors weren't read).
DEMO_BUBBLE, DEMO_ARROW, DEMO_HAND = (256, -104), (151, -42), (44, -20)
HAND_ON_BUBBLE = (12, -22)
WORD_COLOUR = (40, 40, 40)
PANEL, PANEL_EDGE, TITLE_COLOUR = (255, 250, 235), (128, 32, 48), (128, 32, 48)
BUTTON, BUTTON_TEXT = (60, 170, 60), (255, 255, 255)
DIM = (0, 0, 0, 140)


def ease_back_out(t):
    t = min(1.0, max(0.0, t)) - 1
    return t * t * (2.70158 * t + 1.70158) + 1


def ease_exp_out(t):
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * max(0.0, t))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


class HssBubblesRenderer:
    def __init__(self, resources):
        self.resources = resources
        self.canvas = None
        self._images = {}
        self._fonts = {}
        self._archive = None
        self.buttons = []               # (rect on the frame, move): the dialogs' and the slides'
        self.edge_bar = 'gear'          # (the player's gear alone in the lower left, where HSS had the avatar: no bar)
        self.frame_units = (384, 512)   # (the player sets these: the frame's shape, and a phone's status bar over its top
        self.top_pad = 0                # in canvas pixels)
        self.size = FRAME
        self._game = None
        self._cover = None              # (background, size, surface, opaque)

    fills_frame = True                  # the canvas is the frame's shape (Desktop: story_fills_frame)

    def canvas_size(self):
        wide, tall = self.frame_units
        return FRAME[0], max(FRAME[1], round(FRAME[0] * tall / wide))

    def world_height(self):
        """The world's height (points) this frame gives it: the canvas below the status bar."""
        return (self.canvas_size()[1] - self.top_pad) / K

    def world_top(self, game):
        """The canvas pixel the world's top edge is at: under the status bar, a world of another height centred there."""
        return self.top_pad + (self.size[1] - self.top_pad - game.height * K) / 2

    def to_frame(self, x, y, game=None):
        """Points from the world's centre, y up -> the canvas's pixels."""
        game = game or self._game
        return (x + FRAME_W / 2) * K, self.world_top(game) + (game.height / 2 - y) * K

    def to_points(self, game, x, y):
        """The canvas's pixels -> points from the world's centre, y up."""
        return x / K - FRAME_W / 2, game.height / 2 - (y - self.world_top(game)) / K

    def cover(self, game):
        """The round's background over the whole canvas: scaled to cover it, cut to its middle."""
        key = (game.background, self.size)
        if self._cover is None or self._cover[:2] != key:
            picture = self.picture(BACKGROUND_BASE + game.background)
            # An opaque background (HSS's are) as an opaque copy, for an opaque canvas: see draw. Judged on the picture
            # itself and scaled without its alpha: smoothscale leaves an opaque picture's alpha at 251-253 here and there.
            from .desktop import opaque_enough
            solid = opaque_enough(picture, 255)
            if solid:
                picture = pygame.opaque(picture.convert())
            scale = max(self.size[0] / picture.get_width(), self.size[1] / picture.get_height())
            if abs(scale - 1) > 1e-6:
                picture = pygame.transform.smoothscale(picture, (max(self.size[0], round(picture.get_width() * scale)),
                                                                 max(self.size[1], round(picture.get_height() * scale))))
            x, y = (picture.get_width() - self.size[0]) // 2, (picture.get_height() - self.size[1]) // 2
            self._cover = (*key, picture.subsurface((x, y, *self.size)).copy(), solid)
        return self._cover[2]

    def drop_images(self):
        """Forgets the pictures (another library's add-on, or memory wanted back)."""
        self._images.clear()
        self._archive = None
        self._cover = None

        # -- pictures and letters ---------------------------------------------------------------------------------------------
    def addon(self):
        if self._archive is None:
            library = getattr(self.resources, 'library', None)
            found = library.addon(ADDON) if library is not None and hasattr(library, 'addon') else None
            if found is None or ART_BASE not in found[1].entries:
                raise ValueError("The High School Story add-on has no bubble game art: import its latest build")
            self._archive = found[1]
        return self._archive

    def picture(self, resource):
        found = self._images.get(resource)
        if found is None:
            data = self.addon().read(resource)
            found = self._images[resource] = pygame.image.load(io.BytesIO(data), f'{resource}.png').convert_alpha()
        return found

    def art(self, name, colour=None, scale=1.0, alpha=255):
        """An art piece, multiplied by `colour` (a cocos2d sprite's colour), at `scale`, with `alpha`."""
        key = (name, colour, round(scale, 2), alpha // 8)
        found = self._images.get(key)
        if found is None:
            picture = self.picture(ART_BASE + ART.index(name))
            if colour is not None or alpha < 255:
                picture = picture.copy()
                picture.fill((*(colour or (255, 255, 255)), alpha), special_flags=pygame.BLEND_RGBA_MULT)
            if round(scale, 2) != 1.0:
                size = (max(1, round(picture.get_width() * scale)), max(1, round(picture.get_height() * scale)))
                picture = pygame.transform.smoothscale(picture, size)
            found = self._images[key] = picture
            if len(self._images) > 600:             # (tints and scales come and go: keep the cache small)
                for old in [k for k in self._images if isinstance(k, tuple)][:300]:
                    del self._images[old]
        return found

    def font(self, size, bold=True):
        key = (size, bold)
        found = self._fonts.get(key)
        if found is None:
            from .vector_text import system_font_path
            path = system_font_path('arial-rounded', getattr(self.resources, 'library', None))
            found = self._fonts[key] = pygame.font.Font(path, size)
            if bold and path is None:
                found.set_bold(True)
        return found

    def text(self, surface, text, centre, size, colour, *, width=None, outline=None):
        font = self.font(size)
        while width is not None and size > 10 and font.size(text)[0] > width:
            size -= 1
            font = self.font(size)
        if outline is not None:
            shadow = font.render(text, True, outline)
            for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                surface.blit(shadow, shadow.get_rect(center=(centre[0] + dx, centre[1] + dy)))
        picture = font.render(text, True, colour)
        surface.blit(picture, picture.get_rect(center=centre))

    def wrapped(self, text, size, width):
        font, lines = self.font(size, bold=False), []
        for paragraph in text.split('\n'):
            line = ''
            for word in paragraph.split(' '):
                trial = f'{line} {word}' if line else word
                if line and font.size(trial)[0] > width:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        return lines

    def blit_centred(self, surface, picture, centre):
        surface.blit(picture, picture.get_rect(center=(round(centre[0]), round(centre[1]))))

    # -- the round -------------------------------------------------------------------------------------------------------------
    @staticmethod
    def alpha(game):
        return None

    def draw(self, session):
        game = session.engine.hss_bubbles
        self._game = game
        self.size = self.canvas_size()
        cover = self.cover(game)
        # Over an opaque background the canvas is opaque too: the background is copied rather than blended, and the
        # player draws nothing under a canvas that hides the whole frame (Desktop._frame_covered). With its alpha
        # channel both were a third of a g54 frame (2026-12-10).
        solid = self._cover[3]
        if (self.canvas is None or self.canvas.get_size() != self.size
                or self.__dict__.get('_canvas_solid') != solid):
            self.canvas = (pygame.opaque(pygame.Surface(self.size).convert()) if solid
                           else pygame.Surface(self.size, pygame.SRCALPHA))
            self._canvas_solid = solid
        surface = self.canvas
        surface.blit(cover, (0, 0))
        self.buttons = []
        closing = {e['corner']: e for e in game.effects if e['kind'] == CLOSE}
        for target in game.targets:
            self.draw_target(surface, game, target, closing.get(target['corner']))
        live = [b for b in game.bubbles if not b.get('gone')]
        for bubble in sorted(live, key=lambda b: b['held']):          # (a held one on top)
            self.draw_bubble(surface, game, bubble)
        for effect in game.effects:
            self.draw_effect(surface, game, effect)
        self.draw_hud(surface, game)
        if game.phase == INTRO:
            index = min(3, int(game.phase_time / 0.75))
            scale = ease_exp_out((game.phase_time - index * 0.75) / 0.75)
            self.blit_centred(surface, self.art(INTRO_FRAMES[index], scale=max(0.05, scale)), self.middle(game))
        elif game.phase == TIME_UP:
            scale = ease_exp_out(game.phase_time / 0.75)
            self.blit_centred(surface, self.art('times_up', scale=max(0.05, scale * 0.95)), self.middle(game))
        elif game.phase in (ASK, READY):
            self.dialog(surface, TEXT['tutorial'], TEXT['ask'] if game.phase == ASK else TEXT['ready'],
                        ((TEXT['ask_yes'] if game.phase == ASK else 'Yes', True),
                         (TEXT['ask_no'] if game.phase == ASK else 'No', False)))
        elif game.phase == GOALS:
            self.dialog(surface, TEXT['goals'], game.spec.get('intro_text') or '', (('OK', None),))
        elif game.phase == SLIDE:
            self.draw_slide(surface, game)

    def target_centre(self, game, corner):
        return self.to_frame(*game.target_place(corner), game)

    def middle(self, game):
        return self.to_frame(0, 0, game)

    def draw_target(self, surface, game, target, closing):
        """A target: its open animation (scale 0 to whole, eased back out, over 0.5 s; its pips flying in one at a time),
        or, while one closes, the old word and colour fading under the starburst."""
        cx, cy = self.target_centre(game, target['corner'])
        if closing is not None:
            into = closing['delay'] + 1.0 - closing['left']
            if into < closing['delay'] + 0.2:
                fade = 1.0 if into < closing['delay'] else 1 - (into - closing['delay']) / 0.2
                self.target_face(surface, (cx, cy), closing['word'], closing['colour'], 1.0, fade)
            if into >= closing['delay']:
                self.starburst(surface, (cx, cy), into - closing['delay'])
            return
        since = game.target_open(target)
        if since is None:
            return
        word = game.pack_of(target)['word']
        self.target_face(surface, (cx, cy), word, target['colour'], ease_back_out(since / 0.5), 1.0)
        self.draw_pips(surface, game, target, since)

    def target_face(self, surface, centre, word, colour, scale, fade):
        tint = COLOURS[colour] if 0 <= colour < len(COLOURS) else (255, 255, 255)
        scale = max(0.02, scale)
        for name, alpha in (('target', 204), ('target_highlight', 128), ('target_shadow', 26)):
            self.blit_centred(surface, self.art(name, tint if name == 'target' else None, scale / 1.0,
                                                round(alpha * fade)),
                              (centre[0], centre[1] + 1.5 * K * scale))
        if scale > 0.5 and fade > 0.3:
            self.text(surface, word.upper(), (centre[0], centre[1] + 2 * K), round(17 * K * scale),
                      (255, 255, 255), width=90 * K, outline=(60, 60, 60))

    def draw_pips(self, surface, game, target, since):
        corner = target['corner']
        left, bottom = self.target_centre(game, corner)
        left, bottom = left - TARGET_W / 2 * K, bottom + TARGET_H / 2 * K
        origin = PIP_ORIGINS[corner]
        tint = COLOURS[target['colour']]
        for i in range(target['matches']):
            start = (4 - i) * OPEN_PER_MATCH + 0.25
            if since < start:
                continue
            t = ease_back_out(since - start)
            x = origin[0] + (PIPS[corner][i][0] - origin[0]) * t
            y = origin[1] + (PIPS[corner][i][1] - origin[1]) * t
            at = (left + x * K, bottom - y * K)
            self.blit_centred(surface, self.art('target_minibubble', tint, 1.0, 204), at)
            self.blit_centred(surface, self.art('target_minibubble_highlight', None, 1.0, 128), at)

    def pip_place(self, game, corner, index):
        left, bottom = self.target_centre(game, corner)
        left, bottom = left - TARGET_W / 2 * K, bottom + TARGET_H / 2 * K
        return left + PIPS[corner][index][0] * K, bottom - PIPS[corner][index][1] * K

    def bubble_face(self, surface, game, at, word, *, scale=1.0, tint=None, stroke=None, alpha=255, label=True):
        x, y = at
        sprite = self.art('thought_bubble', tint, scale, alpha)
        top_left = (x + BUBBLE_SPRITE[0] * K * scale, y - BUBBLE_SPRITE[1] * K * scale)
        surface.blit(sprite, (round(top_left[0]), round(top_left[1])))
        surface.blit(self.art('thought_bubble_stroke', stroke or STROKE, scale, alpha), (round(top_left[0]), round(top_left[1])))
        if label and scale > 0.6 and alpha > 100:
            self.text(surface, word, (x + 0.5 * K * scale, y + 1 * K * scale), round(13 * K * scale), WORD_COLOUR,
                      width=round(62 * K * scale))

    def shake(self, seed, amount):
        """CCShake: a jitter of up to `amount` points each frame (by the bubble and the frame, so a frame drawn twice is the same)."""
        return (math.sin(seed * 12.9898) * amount * K, math.cos(seed * 78.233) * amount * K)

    def draw_bubble(self, surface, game, bubble):
        x, y = self.to_frame(bubble['x'] * PTM, bubble['y'] * PTM, game)
        spec = game.spec
        tint, stroke = None, None
        if bubble['warned'] and 0 <= bubble.get('hint', -1) < len(COLOURS):
            window = max(0.01, spec['bubble_expiration_time'] - spec['bubble_warning_time'])
            t = min(1.0, (bubble['age'] - spec['bubble_warning_time']) / window)
            tint = mix((255, 255, 255), COLOURS[bubble['hint']], t)
            stroke = mix(STROKE, COLOURS[bubble['hint']], t)
            dx, dy = self.shake(bubble['id'] * 31 + game.steps, 1.0)
            x, y = x + dx, y + dy
        pop = min(1.0, bubble.get('shown', 1.0) / 0.5)
        scale = 0.2 + 0.8 * pop
        self.bubble_face(surface, game, (x, y), bubble['word'], scale=scale, tint=tint, stroke=stroke)

    def starburst(self, surface, at, into):
        """explosion_starburst: in over 0.4 s (elastic), then out again."""
        if into < 0 or into > 0.8:
            return
        alpha = into / 0.4 if into < 0.4 else (0.8 - into) / 0.4
        self.blit_centred(surface, self.art('explosion_starburst', None, 1.0, round(255 * max(0, min(1, alpha)))), at)

    def draw_effect(self, surface, game, effect):
        kind = effect['kind']
        if kind == POP:
            into = POP_TIME - effect['left']
            at = self.to_frame(effect['x'], effect['y'], game)
            if into < 0.2:
                self.bubble_face(surface, game, at, effect['word'], alpha=round(255 * (1 - into / 0.2)))
            self.starburst(surface, at, into)
        elif kind in (FIZZLE, PULL):
            into = FADE_TIME - effect['left']
            t = min(1.0, into / FADE_TIME)
            x, y = effect['x'], effect['y']
            if kind == PULL:
                tx, ty = effect['to']
                x, y = x + (tx - x) * t, y + (ty - y) * t
                tint = mix((255, 255, 255), COLOURS[effect['colour']], t)
            else:
                tint = mix((255, 255, 255), BAD_TINT, t)
            at = self.to_frame(x, y, game)
            if kind == FIZZLE:
                dx, dy = self.shake(int(effect['left'] * 600) + int(effect['x']), 1.0)
                at = (at[0] + dx, at[1] + dy)
            if 1 - t > 0.03:
                self.bubble_face(surface, game, at, effect['word'], scale=1 - t, tint=tint, label=t < 0.3)
        elif kind == PIP:
            into = 0.5 - effect['left']
            if 0.25 <= into < 0.35 and 0 <= effect['index'] < 4:
                self.blit_centred(surface, self.art('target_minibubble_burst'),
                                  self.pip_place(game, effect['corner'], effect['index']))

    def draw_hud(self, surface, game):
        if game.phase in (PLAY, TIME_UP, INTRO):
            colour = TIMER_WARNING_COLOUR if game.time_warning and game.phase == PLAY else TIMER_COLOUR
            pulse = 1.0
            if game.time_warning and game.phase == PLAY and game.time_shown:
                into = game.elapsed % 1.0
                pulse = 1 + 0.5 * math.sin(math.pi * min(1.0, into))
            self.text(surface, str(game.time_shown), (self.size[0] / 2, self.world_top(game) + 23 * K), round(30 * K * pulse), colour,
                      outline=(40, 40, 40))
            penalty = next((e for e in game.effects if e['kind'] == PENALTY), None)
            if penalty is not None:
                into = 1.0 - penalty['left']
                scale = ease_back_out(into / 0.5) * 1.5 if into < 0.75 else max(0.0, 1.5 * (1 - (into - 0.75) / 0.25))
                if scale > 0.05:                    # (from the clock, left by its label's 46 points, then gone)
                    shift = 46 * K * ease_exp_out(min(1.0, into / 0.5))
                    self.text(surface, f"-{penalty['seconds']}", (self.size[0] / 2 - shift, self.world_top(game) + 23 * K), round(20 * K * scale),
                              TIMER_WARNING_COLOUR, outline=(255, 255, 255))
        self.draw_score_bar(surface, game)

    def draw_score_bar(self, surface, game):
        width, height = SCORE_BAR[0] * K, SCORE_BAR[1] * K
        bar = pygame.Rect(0, 0, width, height)
        bar.bottomleft = (SCORE_BAR_LEFT * K, self.size[1] - 6 * K)
        most = max(1, game.spec.get('max_score') or max(game.spec['stars']))
        self.stretched(surface, self.art('minigame_score_bar'), bar.inflate(8, 8))
        inner = bar.inflate(-6, -6)
        filled = inner.copy()
        filled.width = round(inner.width * min(1.0, game.score / most))
        if filled.width > 0:
            pygame.draw.rect(surface, (255, 216, 0), filled, border_radius=inner.height // 2)
        if game.high_score > 0:
            x = inner.x + round(inner.width * min(1.0, game.high_score / most))
            pygame.draw.polygon(surface, (228, 0, 255), ((x - 8, bar.y - 12), (x + 8, bar.y - 12), (x, bar.y)))
        for stars, score in enumerate(game.spec['stars'], 1):
            x = inner.x + round(inner.width * min(1.0, score / most))
            pygame.draw.line(surface, (255, 255, 255), (x, inner.y), (x, inner.bottom - 1), 2)
            self.star(surface, (min(x, bar.right - 14), bar.y - 4), 15, game.score >= score)
        self.text(surface, str(game.score), bar.center, 26, (255, 255, 255), outline=(40, 40, 40))

    @staticmethod
    def stretched(surface, picture, rect):
        """A cap picture as a bar: its left and right halves at the ends, its middle column stretched between."""
        height = rect.height
        scale = height / picture.get_height()
        half = picture.get_width() // 2
        cap = max(1, round(half * scale))
        left = pygame.transform.smoothscale(picture.subsurface((0, 0, half, picture.get_height())), (cap, height))
        right = pygame.transform.smoothscale(picture.subsurface((half, 0, picture.get_width() - half, picture.get_height())),
                                             (cap, height))
        middle = pygame.transform.smoothscale(picture.subsurface((half - 1, 0, 2, picture.get_height())),
                                              (max(1, rect.width - 2 * cap), height))
        surface.blit(left, rect.topleft)
        surface.blit(middle, (rect.x + cap, rect.y))
        surface.blit(right, (rect.right - cap, rect.y))

    @staticmethod
    def star(surface, centre, radius, lit):
        points = [(centre[0] + math.sin(i * math.pi / 5) * (radius if i % 2 == 0 else radius * 0.45),
                   centre[1] - math.cos(i * math.pi / 5) * (radius if i % 2 == 0 else radius * 0.45)) for i in range(10)]
        pygame.draw.polygon(surface, (255, 216, 0) if lit else (200, 200, 200), points)
        pygame.draw.polygon(surface, (90, 60, 0) if lit else (80, 80, 80), points, 2)

    # -- the dialogs and the tutorial ------------------------------------------------------------------------------------------
    def panel(self, surface, rect):
        pygame.draw.rect(surface, PANEL_EDGE, rect.inflate(8, 8), border_radius=24)
        pygame.draw.rect(surface, PANEL, rect, border_radius=20)

    def button(self, surface, rect, label, move):
        pygame.draw.rect(surface, (30, 110, 30), rect.inflate(4, 4), border_radius=18)
        pygame.draw.rect(surface, BUTTON, rect, border_radius=16)
        self.text(surface, label, rect.center, 28, BUTTON_TEXT, width=rect.width - 16)
        self.buttons.append((rect, move))

    def dialog(self, surface, title, message, buttons):
        veil = pygame.Surface(self.size, pygame.SRCALPHA)
        veil.fill(DIM)
        surface.blit(veil, (0, 0))
        lines = self.wrapped(message, 28, 560)
        rect = pygame.Rect(0, 0, 640, 200 + 38 * len(lines))
        rect.center = tuple(map(round, self.middle(self._game)))
        self.panel(surface, rect)
        self.text(surface, title, (rect.centerx, rect.y + 44), 40, TITLE_COLOUR)
        for i, line in enumerate(lines):
            picture = self.font(28, bold=False).render(line, True, WORD_COLOUR)
            surface.blit(picture, picture.get_rect(center=(rect.centerx, rect.y + 100 + 38 * i)))
        width = 260 if len(buttons) > 1 else 200
        gap = 30
        total = width * len(buttons) + gap * (len(buttons) - 1)
        for i, (label, move) in enumerate(buttons):
            box = pygame.Rect(rect.centerx - total // 2 + i * (width + gap), rect.bottom - 86, width, 64)
            self.button(surface, box, label, move)

    def draw_slide(self, surface, game):
        """The tutorial overlay (bubble_game_tutorial_overlay.ccb): its two demo targets in the top corners (FURIOUS and
        JOYOUS), the demo bubble (ANGRY) from the second slide, the hand pressing it on the third, dragging it along the
        arrow on the fourth, the bubble turning the left target's colour on the fifth; the slide's words in a box at the
        bottom with NEXT."""
        veil = pygame.Surface(self.size, pygame.SRCALPHA)
        veil.fill(DIM)
        surface.blit(veil, (0, 0))
        left_word, right_word, bubble_word = TEXT['demo']
        for corner, word, colour in ((0, left_word, 0), (1, right_word, 1)):
            self.target_face(surface, self.target_centre(game, corner), word, colour, 1.0, 1.0)
        tx, ty = game.target_place(0)
        bubble_at = self.to_frame(tx + DEMO_BUBBLE[0], ty + DEMO_BUBBLE[1], game)
        if game.slide >= 2:
            tint = stroke = None
            if game.slide == 5:
                tint, stroke = COLOURS[0], COLOURS[0]
            self.bubble_face(surface, game, bubble_at, bubble_word, tint=tint, stroke=stroke)
        if game.slide == 3:
            self.blit_centred(surface, self.art('icon_hand_point'), (bubble_at[0] + HAND_ON_BUBBLE[0] * K,
                                                                     bubble_at[1] - HAND_ON_BUBBLE[1] * K))
        if game.slide == 4:
            self.blit_centred(surface, self.art('minigame_arrow'), self.to_frame(tx + DEMO_ARROW[0], ty + DEMO_ARROW[1], game))
            self.blit_centred(surface, self.art('icon_hand_point'), self.to_frame(tx + DEMO_HAND[0], ty + DEMO_HAND[1], game))
        lines = self.wrapped(addon_help.fill(TEXT['slides'][game.slide - 1], pygame.input_kind()), 28, 560)
        rect = pygame.Rect(0, 0, 680, 110 + 38 * len(lines))
        rect.midbottom = (self.size[0] // 2, self.size[1] - 120)
        self.panel(surface, rect)
        for i, line in enumerate(lines):
            picture = self.font(28, bold=False).render(line, True, WORD_COLOUR)
            surface.blit(picture, (rect.x + 32, rect.y + 24 + 38 * i))
        self.button(surface, pygame.Rect(rect.right - 190, rect.bottom - 74, 160, 56), TEXT['next'], None)
        self.buttons.append((pygame.Rect(0, 0, *self.size), None))     # (a tap anywhere goes on, as HSS's gesture node)
        assert 1 <= game.slide <= SLIDES

    def move_at(self, x, y):
        """The dialog or slide move a tap at frame pixel (x, y) makes: True / False answers, None a tap; or 'nothing'."""
        for rect, move in self.buttons:
            if rect.collidepoint(x, y):
                return move
        return 'nothing'
