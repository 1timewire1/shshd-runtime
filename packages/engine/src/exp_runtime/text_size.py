"""shshd-runtime: Display's Text Size (owner, 2026-12-25; ROADMAP 3.78, reference/TEXT_SIZE_PLAN.md).

What a story says (dialogue, narration, choices, messages, name entry's question) drawn smaller or larger than the game's
own. Normal is the game's own and changes nothing: every use below is skipped at 1. Only the player's own looks take it (SHS
HD's and Cause of Death's, in vector text); a Story UI skin lays out its own text, and a picture font can't be enlarged.

The size is the display's, not the story's: a session carries it (Session.text_scale) for the line on screen, and a save keeps
the game's own page, so it loads at any size, on any device and in any build.
"""
from dataclasses import replace
import re

SIZES = {'small': .85, 'normal': 1, 'large': 1.2, 'extra_large': 1.4}
NAMES = {'small': 'Small', 'normal': 'Normal', 'large': 'Large', 'extra_large': 'Extra Large'}
# Said on the size's page where the game open, or the story, has an add-on's look of its own (content.skinned): the row
# stays there, as it is one setting for every game.
OWN_LOOK = "This game's own look keeps its text size. Your choice is used in Surviving High School's and Cause of Death's."
# Rows a speaker's bubble may hold past what its box fits at that size (it grows upward), so larger text splits fewer lines.
ROWS = {1.2: 1, 1.4: 2}
MARK = '*'                          # a sized face's name: 'ArialRoundedMTBold16*1.2'

_size = 'normal'


def size():
    return _size


def set_size(value):
    """The player's setting; returns whether it changed."""
    global _size
    value = value if value in SIZES else 'normal'
    changed, _size = value != _size, value
    return changed


def scale():
    """The size's share of the game's own (1 for Normal)."""
    return SIZES[_size]


def spacing(scale):
    """How far apart lines sit, as a share of the game's own: larger text opens up; Small keeps the game's rows, as the
    lines beside a portrait are indented for the rows its ring reaches."""
    return max(1, scale)


def sized_name(name, scale):
    """`name`'s face at `scale` (vector_text.load_font knows it), the name itself at 1."""
    return name if scale == 1 else f'{name}{MARK}{scale}'


def split_name(name):
    """(the face's own name, its scale)."""
    own, mark, scale = name.partition(MARK)
    return own, float(scale) if mark else 1


def sized_font(font, scale):
    """A vector font (vector_text.VectorFont) at `scale` of its size, on the same baseline; None for a picture font."""
    if getattr(font, 'source', None) is None:
        return None
    base = font.base
    glyphs = {code: replace(g, width=g.width * scale, height=g.height * scale, xoffset=g.xoffset * scale,
                            yoffset=base - (base - g.yoffset) * scale, advance=g.advance * scale)
              for code, g in font.glyphs.items()}
    return replace(font, glyphs=glyphs, logical_size=font.logical_size * scale)


def sized_style(style, cap, scale):
    """`style` (a fonts.TextStyle for the game's own size, whose capitals are `cap` units tall) for text at `scale`: the
    first line's capitals start where the game's do, and the rows are `spacing` apart."""
    if scale == 1:
        return style
    height = style.height + cap * (scale - 1)
    return replace(style, height=height, gap=(style.height + style.gap) * spacing(scale) - height)


def rows(extra_rows, scale):
    """The rows a bubble may hold past its own at `scale`, in a frame with room for `extra_rows` of the game's."""
    return extra_rows if scale <= 1 else int(extra_rows / spacing(scale)) + ROWS.get(scale, 0)


def fitting(font, text, width, scale):
    """`scale`, or as near it as keeps the longest word of `text` (in the game's own `font`) whole in a line `width` units
    wide: larger text beside a portrait would break "congratulations" in two. Never under the game's own size."""
    if scale <= 1:
        return scale
    longest = max((sum(font.glyph(c).advance for c in word if c not in '`;')
                   for word in re.findall(r'[^ \n-]+-?', text)), default=0)
    if longest * scale <= width:
        return scale
    return max(1, int(width / longest * 20) / 20)
