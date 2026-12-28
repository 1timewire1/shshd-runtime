"""shshd-runtime: Display's Dark Mode (owner, 2026-12-24; ROADMAP 3.76, reference/DARK_MODE_PLAN.md).

One app-wide switch, off by default, for Surviving High School's and Cause of Death's own light looks: the menus' cards,
rows and lists, and the stories' dialogue box, choices, name entry and messages, on dark faces with light text. Borders,
buttons, portraits, scenes and title screens keep their colours. A Story UI skin (Claire Hart's, High School Story's) is its
own look and never changes.

Off, nothing here changes a pixel: every colour below is a pair, the game's own first.

How a screen asks:
- A class's style colour is a `shade(light, dark)`: read from an instance it is the dark one while the mode is on, unless
  the instance wears a skin (`ui`), whose own colours are instance attributes and win as before.
- A menu card's drawing calls (HdPauseMenu.text, rect, see_through) take the app screens' shared constants through
  `text_tone` / `fill_tone`.
- A story's text and box art are drawn by shared renderers that other screens use too, so they go dark only inside a
  `darkened()` block (`dark()` says so): the renderers that were given a dark face open one, everything else stays light.
"""
from array import array
import colorsys
from contextlib import contextmanager
from functools import lru_cache
import sys

# The palette (the owner's approved samples, 2026-12-24).
FACE, HEAD, ROW_A, ROW_B = (27, 30, 40), (33, 37, 49), (36, 40, 53), (43, 40, 55)
RULE, LIST_RULE, SELECTED = (78, 84, 102), (58, 64, 80), (44, 74, 118)
TITLE, LABEL, SUB = (122, 170, 255), (168, 196, 248), (160, 168, 186)
WHITE, SOFT = (236, 238, 244), (208, 212, 224)
ICON_FACE = (52, 60, 80)                # a play button's middle, a blank icon
DIM = (84, 88, 112)                     # the scene under the pause menu, after its sepia wash

_on = False
_dark = 0


def on():
    """Whether Dark Mode is on."""
    return _on


def set_on(value):
    """Switch Dark Mode (the player's setting); returns whether it changed."""
    global _on
    value = bool(value)
    changed = value != _on
    _on = value
    return changed


@contextmanager
def dark_mode(value=True):
    """Dark Mode switched to `value` for a block (tests, a headless check), then back to what it was."""
    global _on
    was, _on = _on, bool(value)
    try:
        yield
    finally:
        _on = was


def dark():
    """Whether what is being drawn now is drawn dark: the mode is on, inside a `darkened()` block."""
    return _on and _dark > 0


@contextmanager
def darkened(when=True):
    """The block's shared art and text (DialogueRenderer.box, TextRenderer) drawn dark while the mode is on; with `when`
    False (a page in a skin) light again inside an outer block."""
    global _dark
    was, _dark = _dark, 1 if when else 0
    try:
        yield
    finally:
        _dark = was


def pick(light, night):
    """`light`, or `night` while the mode is on."""
    return night if _on else light


class shade:
    """A class's style colour in both looks (see the module's docstring). A non-data descriptor: a skin's colours, set on
    the instance, come before it."""

    def __init__(self, light, night):
        self.light, self.night = light, night

    def __get__(self, owner, kind=None):
        return self.night if _on and getattr(owner, 'ui', None) is None else self.light


# The app screens' shared constants (desktop_pause_hd, desktop_app_hd) -> their dark counterparts. BLUE is a border as a
# fill, and keeps its colour there.
TEXT_TONES = {(41, 104, 221): TITLE, (85, 130, 215): LABEL, (104, 112, 128): SUB, (90, 100, 120): SUB}
FILL_TONES = {(248, 246, 245): HEAD, (253, 251, 249): HEAD, (250, 249, 247): FACE, (135, 135, 137): RULE,
              (166, 166, 166): RULE, (212, 226, 248): SELECTED, (222, 226, 234): ICON_FACE, (255, 255, 254): FACE}


def text_tone(color):
    return TEXT_TONES.get(tuple(color), color) if _on else color


def fill_tone(color):
    return FILL_TONES.get(tuple(color), color) if _on else color


# A choice's rows by theme: (even, odd, lit). The lit one is the theme's own colour, deep enough for light text.
CHOICE_ROWS = {1: (FACE, (33, 42, 56), (38, 84, 132)), 2: (FACE, (46, 37, 46), (124, 58, 72)),
               0: (FACE, (48, 42, 36), (130, 88, 34)), 3: (FACE, ROW_A, (60, 66, 84))}
CHOICE_RULE, CHOICE_ROW_RULE = (84, 90, 106), (66, 72, 88)
HINT_WASH = {'gain': (44, 120, 66), 'loss': (140, 48, 50), 'no_gain': (140, 48, 50), 'mixed': (128, 92, 26),
             'track': (128, 92, 26)}


def choice_rows(theme):
    return tuple((*color, alpha) for color, alpha in zip(CHOICE_ROWS.get(theme, CHOICE_ROWS[0]), (243, 243, 220)))


# Answer labels, as drawn (vector_text.HD_COLORS): each theme's own tint, near white.
ANSWERS = {(75, 127, 225): (196, 218, 255), (192, 106, 106): (255, 206, 206), (162, 162, 162): (236, 238, 244),
           (194, 136, 79): (255, 220, 172)}


@lru_cache(maxsize=256)
def ink(color):
    """A story text colour made for a white page, light enough for a dark one: its hue kept."""
    color = tuple(color[:3])
    if color in ANSWERS:
        return ANSWERS[color]
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in color))
    if l > .75:
        return color
    if l < .2:
        l = 1 - .5 * l
    else:
        l, s = .82, s if s < .1 else max(s, .75)
    return tuple(round(255 * c) for c in colorsys.hls_to_rgb(h, l, s))


@lru_cache(maxsize=8192)
def face(r, g, b):
    """A light art piece's pixel on its dark counterpart: paper and pale tints turn dark, a border's strong colour stays."""
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if s > .8 and .35 < l < .8 or s > .6 and .35 < l < .7:
        return r, g, b
    if l > .5:
        l = .5 - (l - .5) * .74
        if l < .3:
            s = min(s, .55) * .6
            if .3 < h < .6:                 # the pages' pale teal: green once dark, so the palette's blue
                h = .62
    if l < .3 and s < .12:
        h, s = .62, .18
    return tuple(round(255 * c) for c in colorsys.hls_to_rgb(h, l, s))


def _turned(pixel):
    """One RGBA pixel (its four bytes as an int) by `face`, its alpha kept."""
    r, g, b, a = pixel.to_bytes(4, sys.byteorder)
    return int.from_bytes(bytes((*face(r & ~3, g & ~3, b & ~3), a)), sys.byteorder) if a else pixel


_art = {}
ART_KEPT = 128


def night(image):
    """`image` (a box piece, a popup card) recoloured by `face`, kept until ART_KEPT newer ones push it out."""
    if image is None:
        return None
    from . import graphics as pygame
    found = _art.pop(id(image), None)
    if found is None or found[0] is not image:
        # As RGBA bytes (the iOS drawing backend has no pixel arrays: desktop_cod_episodes.recolor_border).
        # Each different pixel is worked out once and the picture mapped through them: a popup card in about 30 ms, where
        # a pass pixel by pixel took 120 (a hitch on a phone).
        pixels = array('I', pygame.image.tobytes(image, 'RGBA'))
        turned = {pixel: _turned(pixel) for pixel in set(pixels)}
        pixels = array('I', map(turned.__getitem__, pixels))
        found = image, pygame.image.frombytes(pixels.tobytes(), image.get_size(), 'RGBA').convert_alpha()
    _art[id(image)] = found                             # (most recently used last)
    while len(_art) > ART_KEPT:
        del _art[next(iter(_art))]
    return found[1]
