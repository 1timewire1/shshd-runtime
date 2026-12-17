"""shshd-runtime: Diss Practice drawn over the story's scene (x360_diss.DissPractice), with the X360 addon's skin (spec
`booth`; tools/translate/x360_arena_art.py).

The deck, digits and hit effects are the arena's X360 look's (desktop_x360_deck.py), with nothing of New Rules' panel. The
notes stand where the game's camera sees them on the record, with its depth, as the booth shot them; they keep facing the
camera as the record turns, as the X360's do. Their smoke, sparks and flames are drawn here, as they move. Nothing here
decides anything in the game.
"""
import io
import math

from . import graphics as pygame
from .addon_help import prompt
from . import motion as ui_motion
from .desktop_nr_arena_x360 import BMFont, addon_skin, animation_source
from .desktop_x360_deck import FX, SCORE_BOX, X360Deck
from .desktop_x360_slot import X360SlotRenderer
from .x360_diss import (BAD, BLANK, COUNTDOWN, COUNTDOWN_MS, COUNTDOWN_STEPS_MS, CLOSING_MS, DOUBLE, ENDED, ELEMENTS, FIRE,
                        NOTE, REMIX, RUNNING, SPIN_DOWN, TUTORIAL, TUTORIAL_MS, arm_angle)
from .x360_games import CLOSING, OPENING, OPENING_MS, READY

FRAME = (768, 1024)
NOTE_PICTURE = {NOTE: 'note', BAD: 'bad', REMIX: 'swap', DOUBLE: 'double', FIRE: 'double'}
NOTE_EFFECTS = {BAD: ('stink',), DOUBLE: ('sparks',), FIRE: ('flames', 'sparks')}
GROW_MS = 500                           # a new note scales in, as its effect's emitter has it
RISE = 420                              # the deck comes up from below, as the arena's does
FADE_MS = CLOSING_MS
START_TEXT, START_Y, START_HEIGHT, START_FONT = 'Press OK to start', 150, 30, 'badaboom_white'
POPUP_MS, POPUP_GROW_MS, POPUP_GONE_MS = 1100, 500, 900     # minigame/multiplier's script
POPUP_RED = (255, 0, 0)                 # me.msg.TextColor
COUNTDOWN_HEIGHT = 70                   # native pixels, at its smallest
# hud/tutorial: each card's final place (the group's own, as fractions of the frame's size from its centre), scaled to fit
# the 3:4 frame's width and stacked; where it comes from; and when, one a second. Then the prompt.
CARD_WIDTH = 610
CARDS = (('tutorial_1', (.06, -.27), (.06, 1.2), 0), ('tutorial_2', (-.05, -.03), (1.2, -.03), 1000),
         ('tutorial_3', (.03, .21), (.03, -1.2), 2000))
CARD_MOVE_MS, CARD_FADE_MS = 1000, 1500
TUTORIAL_PROMPT_MS = 4000
TUTORIAL_PROMPT_Y = 915
DANCE_WAIT_MS = 2000                    # the first practice's Wait(2), before Josh dances


class X360DissRenderer(X360Deck):
    hd_layer = True
    # shshd-runtime (General's Aspect Ratio, owner 2026-11-12, reference/handoff_x360_storyboard_v2_ready.md): in a
    # taller frame the canvas goes on below HD's 3:4 to the frame's bottom, that 3:4 centred, as the slots' does; the deck
    # and cards keep their places and the deck rises from the frame's edge. The scene, the background and Josh on it, is
    # drawn as at 3:4 and scaled by `scene_zoom` (J) about the frame's left edge, so it fills the frame's height and
    # Josh keeps his share of the screen (Desktop._background_placement scales the background).
    frame_units = (384, 512)
    extended_below = X360SlotRenderer.extended_below
    canvas_size = X360SlotRenderer.canvas_size

    @property
    def scene_zoom(self):
        """J: the frame's height over its width, x 3/4 (1 at 3:4 and wider)."""
        wide, tall = self.frame_units
        return max(1., tall * 3 / (wide * 4))

    def __init__(self, resources):
        self.resources = resources
        self.canvas = None
        self.k = FRAME[1] / 652
        self._x360 = None
        self._images = {}
        self._scaled = {}
        self._seams = {}
        self._texts = {}
        self._fonts = {}
        self._notes = {}
        self.effects = []
        self.hits = []
        self.game = None
        self._shown_effects = []
        self._dancer = None
        self._dance_from = None
        self._josh_frame = None, None
        self._josh_atlas = None
        self._anim = None               # (resources, animation_source's result): read once

    def x360(self):
        if self._x360 is None:
            found = addon_skin(self.resources)
            if found is None:
                raise ValueError('The X360 addon\'s skin is missing')
            self._x360 = found
        return self._x360

    def alpha(self, game):
        """The game's fade as it closes (None: whole)."""
        if game.phase == CLOSING:
            return max(0.0, game.phase_ms / FADE_MS)
        return None

    def _arm_frame(self, arm, now):
        """The tone arm's frame: the game's swing decides what it catches, so it's the game's angle that's drawn."""
        angle = arm_angle(self.game.arm_ms)
        return min(arm['frames'], key=lambda frame: abs(frame['angle'] - angle))

    # -- text --------------------------------------------------------------------------------------------------
    def _text(self, words, height, colour=None, font='badaboom'):
        key = (words, height, colour, font)
        found = self._texts.get(key)
        if found is None:
            spec = self.x360()[0]['fonts'][font]
            fkey = (font, colour)
            if fkey not in self._fonts:
                self._fonts[fkey] = BMFont(spec, [self.image(page) for page in spec['pages']], colour)
            face = self._fonts[fkey]
            line = face.render([(words.upper(), None)])
            scale = height * self.k / face.line_height
            found = self._texts[key] = pygame.transform.smoothscale(
                line, (max(1, round(line.get_width() * scale)), max(1, round(line.get_height() * scale))))
        return found

    # -- drawing -----------------------------------------------------------------------------------------------
    def draw(self, session):
        game = self.game = session.engine.x360_diss
        # The canvas covers the whole frame when the scene is scaled (Josh may reach above the 3:4's top); the deck and
        # cards are drawn in its lower part, canvas_size's, whose top is the centred 3:4's (taps count from there).
        width, height = self.canvas_size()
        whole = round(FRAME[0] * self.scene_zoom * 4 / 3) if self.scene_zoom != 1 else height
        if self.canvas is None or self.canvas.get_size() != (width, whole):
            self.canvas = pygame.Surface((width, whole), pygame.SRCALPHA)
        self.canvas.fill((0, 0, 0, 0))
        surface = self.canvas if whole == height else self.canvas.subsurface((0, whole - height, width, height))
        now = game.now_ms
        self._josh(self.canvas, game, session.engine.panel.background_id)
        if game.phase == TUTORIAL or (game.phase == OPENING and game.tutorial):
            self._tutorial(surface, game)
            return
        rise = 0
        if game.phase == OPENING:           # (from the frame's edge: the canvas below the 3:4 too)
            rise = (RISE + surface.get_height() - FRAME[1]) * (max(0, game.phase_ms) / OPENING_MS) ** 2
        parts = self.x360()[0]['booth']['parts']
        self._deck_piece(surface, self.image(parts['body']['id']), parts['body']['box'], 1, rise)
        self._deck_piece(surface, self.image(parts['record']['id']), parts['record']['box'], 1, rise)
        self._record_seams(surface, game, parts['seams'], 1, rise)
        self._deck_piece(surface, self.image(parts['spindle']['id']), parts['spindle']['box'], 1, rise)
        frame = self._arm_frame(parts['arm'], now)
        self._deck_piece(surface, self._arm_cell(parts['arm'], frame), frame['box'], 1, rise)
        self._notes_on_record(surface, game, now)
        self._hit_effects(surface, game, now)
        if game.phase in (RUNNING, SPIN_DOWN, ENDED, CLOSING):
            self._digits(surface, game, now)
        self._combo(surface, game, now)
        if game.phase == READY:
            words = self._text(prompt(START_TEXT, pygame.input_kind()), START_HEIGHT, font=START_FONT)
            surface.blit(words, words.get_rect(center=(FRAME[0] // 2, round(START_Y * self.k))))
        if game.phase == COUNTDOWN:
            self._countdown_digit(surface, game)

    def _dance_ms(self, game):
        """How far into his dance Josh is (None: he's still standing). The first practice has him stand until two seconds
        after its tutorial returns, as the countdown starts (episode3/practice_diss_001: Wait(2)), and the others start him
        at once, before theirs. Whether it's that round goes by the tutorial's being due, which is only different if the
        player skipped the morning's practice. Only the drawing depends on this, so it's kept here, not in the game."""
        if ui_motion.reduced():
            return None                         # (Limited Animations: Josh stands; nothing in the game depends on it)
        if self._dancer is not game:
            self._dancer, self._dance_from = game, None if game.tutorial else 0
        if self._dance_from is None and game.phase not in (OPENING, TUTORIAL, READY):
            into = COUNTDOWN_MS - game.phase_ms if game.phase == COUNTDOWN else COUNTDOWN_MS
            self._dance_from = round(game.now_ms - into + DANCE_WAIT_MS)
        if self._dance_from is None or game.now_ms < self._dance_from:
            return None
        return game.now_ms - self._dance_from

    def _josh(self, surface, game, background):
        """Josh behind the deck (reference tools x360_dbpdance.py), the frames drawn one to one as the game's camera has him
        on the front's steps. The hallway's and his room's marks are off this frame's deck, so he stays on this side there,
        at the size their backgrounds need (the spec's `places`, by background: scale, about his feet, and where those
        are). The loop's jump where it wraps is the game's."""
        # From the animations add-on (owner, 2026-11-18), or the X360 add-on itself up to its revision 21.
        found = self._animations()
        dances = found[0] if found is not None else {}
        dance = dances.get('dance')
        if getattr(getattr(self.resources, 'library', None), 'ms3_characters', False):
            dance = dances.get('dance_ms3', dance)      # the April build's Josh, in Zack's model and his own dance
        if dance is None:                               # no animations add-on, and an X360 add-on without him
            return
        # The room's own lights (owner, 2026-11-17: shsx360 revision 20): the hallway's and his room's frames are an atlas
        # of the front steps' layout each; an addon without them draws the front steps' everywhere.
        atlas = dance.get('rooms', {}).get(str(background), dance['atlas'])
        if self._josh_atlas != atlas:                   # the switch or the room: the other frames aren't needed now
            self._images.pop(self._josh_atlas, None)
            self._josh_atlas = atlas
        ms = self._dance_ms(game)
        if ms is None:
            cell = dance['stand']
        else:
            frames = dance['frames']
            cell = frames[(ms % dance['period_ms']) * len(frames) // dance['period_ms']]
        x, y, _, _ = self._to_native(cell['box'])
        place = dance.get('places', {}).get(str(background))
        zoom = self.scene_zoom
        if place is None and zoom == 1:
            image = self._anim_image(atlas).subsurface(pygame.Rect(cell['rect']))
        else:
            scale = 1
            if place is not None:
                left, top, width, height = self._to_native(dance['stand']['box'])
                feet_x, feet_y = left + width / 2, top + height
                to_x, to_y = place.get('feet', (feet_x, feet_y))
                x, y = to_x + (x - feet_x) * place['scale'], to_y + (y - feet_y) * place['scale']
                scale = place['scale']
            image = self._josh_scaled(atlas, cell, scale * zoom)
        if zoom != 1:
            # The 3:4 scene scaled by J about the frame's top-left (this canvas is the whole frame then).
            surface.blit(image, (round(x * self.k * zoom), round(y * self.k * zoom)))
            return
        surface.blit(image, (round(x * self.k), round(y * self.k)))

    def drop_dance(self):
        """Forget Josh's dance atlas and its scaled frame once the game has gone (Desktop): kept, an episode left for Resume
        held it while another played (the g54 at about 1 GB with Dating Beth after Monday Planner; owner, 2026-11-18)."""
        self._images.pop(self._josh_atlas, None)
        self._josh_atlas = None
        self._josh_frame = None, None

    @property
    def holds_dance(self):
        return self._josh_atlas is not None

    def _animations(self):
        """({dance, dance_ms3, leash_cast}, archive) for this episode's library, or None (animation_source)."""
        if self._anim is None or self._anim[0] is not self.resources:
            try:
                skin = self.x360()
            except ValueError:
                skin = None
            self._anim = (self.resources, animation_source(self.resources, skin))
        return self._anim[1]

    def _anim_image(self, resource):
        """One of the animations' atlases, from the archive they come from (kept with the skin's pictures)."""
        found = self._images.get(resource)
        if found is None:
            found = pygame.image.load(io.BytesIO(self._animations()[1].read(resource)), 'x360.png').convert_alpha()
            self._images[resource] = found
        return found

    def _josh_scaled(self, atlas, cell, scale):
        """A frame at a place's size, kept for the draws it stays up: only the last one, as 171 of them would be a lot."""
        key = atlas, cell['rect'][0], cell['rect'][1], scale
        if self._josh_frame[0] != key:
            image = self._anim_image(atlas).subsurface(pygame.Rect(cell['rect']))
            size = round(image.get_width() * scale), round(image.get_height() * scale)
            self._josh_frame = key, pygame.transform.smoothscale(image, size)
        return self._josh_frame[1]

    def _tutorial(self, surface, game):
        """hud/tutorial: the three cards come in, a second apart, then the prompt."""
        t = TUTORIAL_MS - game.phase_ms if game.phase == TUTORIAL else 0
        for name, place, start, at in CARDS:
            if t <= at:
                continue
            image = self.picture(name)
            into = min(1, (t - at) / CARD_MOVE_MS)
            x = start[0] + (place[0] - start[0]) * into
            y = start[1] + (place[1] - start[1]) * into
            size = (CARD_WIDTH, CARD_WIDTH * image.get_height() // image.get_width())
            card = self.scaled(image, size)
            fade = min(1, (t - at) / CARD_FADE_MS)
            if fade < 1:
                card = card.copy()
                card.set_alpha(round(255 * fade))
            surface.blit(card, card.get_rect(center=(round(FRAME[0] * (.5 + x)), round(FRAME[1] * (.5 + y)))))
        if t >= TUTORIAL_PROMPT_MS:
            words = self._text(prompt(START_TEXT, pygame.input_kind()), START_HEIGHT, font=START_FONT)
            grow = 1 + .1 * (1 - abs(1 - (t % 1000) / 500))     # B2Scale2ToAndBackLoop, (1,1) to (1.1,1.1) over 1 s
            size = (round(words.get_width() * grow), round(words.get_height() * grow))
            surface.blit(pygame.transform.smoothscale(words, size),
                         pygame.transform.smoothscale(words, size).get_rect(center=(FRAME[0] // 2, TUTORIAL_PROMPT_Y)))

    def _notes_on_record(self, surface, game, now):
        shown = []
        for index in range(len(ELEMENTS)):
            element = game.elements[index]
            if element['shown'] != BLANK:
                x, z = game.element_at(index)
                nx, ny, depth = self._native_point(x, z, 0)
                shown.append((depth, index, element, nx, ny))
        for depth, index, element, nx, ny in sorted(shown, key=lambda item: -item[0]):
            kind = element['shown']
            grow = min(1, max(0, now - element['born_ms']) / GROW_MS)
            self._stand_note(surface, NOTE_PICTURE[kind], NOTE_EFFECTS.get(kind, ()), nx, ny, depth, grow, now, index)

    def _hit_effects(self, surface, game, now):
        for effect in game.effects:
            if effect not in self._shown_effects:
                x, y, _ = self._native_point(effect[1], effect[2], 0)
                self._spawn(effect[0], x, y, effect[3])
        self._shown_effects = [list(e) for e in game.effects]
        self.effects = [e for e in self.effects if 0 <= now - e[3] < FX[e[0]]['life']]
        for effect in self.effects:
            self._draw_effect(surface, effect, now)

    def _digits(self, surface, game, now):
        digits = self.x360()[0]['booth']['digits']
        u, left, top = self._score_transform()
        for slot, ch in zip(digits['score'], f'{min(game.score, 999999):06d}'):
            box = digits['slots'][slot][int(ch)]['box']
            self._digit(surface, slot, int(ch), (SCORE_BOX[0] + (box[0] - left) * u, SCORE_BOX[1] + (box[1] - top) * u,
                                                  (box[2] - box[0]) * u, (box[3] - box[1]) * u), now)
        for slot, ch in zip(digits['time'], f'{max(0, game.total_time):02d}'):
            x, y, w, h = self._to_native(digits['slots'][slot][int(ch)]['box'])
            self._digit(surface, slot, int(ch), (x, y, w, h), now)

    def _combo(self, surface, game, now):
        """minigame/multiplier: the streak in red on the record's label, growing in, then gone."""
        streak, since = game.popup
        age = now - since
        if streak < 2 or not 0 <= age < POPUP_MS:
            return
        grow = min(1, .5 + .5 * age / POPUP_GROW_MS)
        words = self._text(f'x{streak}', 30, POPUP_RED)
        size = (max(1, round(words.get_width() * grow)), max(1, round(words.get_height() * grow)))
        image = pygame.transform.smoothscale(words, size)
        if age > POPUP_GONE_MS:
            image.set_alpha(round(255 * (POPUP_MS - age) / (POPUP_MS - POPUP_GONE_MS)))
        _, cx, cy, _, _, _, _ = self._deck()
        surface.blit(image, image.get_rect(center=(round(cx * self.k), round(cy * self.k))))

    def _countdown_digit(self, surface, game):
        """The HUD's 3, 2, 1, each scaling up and back."""
        elapsed = COUNTDOWN_MS - game.phase_ms
        digits = self.x360()[0]['booth']['digits']
        for n, length in zip((3, 2, 1), COUNTDOWN_STEPS_MS):
            if elapsed < length:
                grow = 1 + math.sin(math.pi * elapsed / length)
                ax, ay, aw, ah = digits['slots'][7][n]['rect']
                cell = self.image(digits['atlas']).subsurface(pygame.Rect(ax, ay, aw, ah))
                h = COUNTDOWN_HEIGHT * grow
                _, cx, cy, _, _, _, _ = self._deck()
                self.blit(surface, cell, cx, cy - 20, h * aw / ah, h, anchor='midbottom')
                return
            elapsed -= length
