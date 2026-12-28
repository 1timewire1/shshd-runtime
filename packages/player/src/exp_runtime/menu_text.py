"""shshd-runtime: Display's Menu Text Size (owner, 2026-12-28; ROADMAP 3.78, reference/TEXT_SIZE_PLAN.md).

The menus' own text (Options and its pages, Help & About, the questions and notices, the episode lists, the game chooser's
pages) smaller or larger than drawn before, apart from Text Size, which is a story's. Normal changes nothing: every use below
hands back what it was given. Page titles, buttons, switches and icons keep their size, and so do the main menu's own buttons,
whose words sit in button art.

How a screen asks, for a size it has at Normal:
- `px(points)`: text;
- `small(points)`: small print (a row's value, an airdate), never under Normal's, which is small enough;
- `tall(points)`: the height of a row holding it.
A page too tall for its frame at the size is laid out smaller: `largest(fits)`, `at(scale)`.
"""
from contextlib import contextmanager

from .text_size import NAMES, SIZES

# Rows grow by less than their text (their padding doesn't), and shrink by less: they're what a finger taps.
TALLER, SHORTER = .75, .6

_size = 'normal'
_at = None                              # a page's own scale, inside `at`


def size():
    return _size


def name():
    """The size as Options shows it."""
    return NAMES[_size]


def set_size(value):
    """The player's setting; returns whether it changed."""
    global _size
    value = value if value in SIZES else 'normal'
    changed, _size = value != _size, value
    return changed


def next_size(value):
    """The size after `value`, round again: a row stepped without its page."""
    sizes = tuple(SIZES)
    return sizes[(sizes.index(value if value in SIZES else 'normal') + 1) % len(sizes)]


def scale():
    """The size's share of Normal's (1)."""
    return SIZES[_size] if _at is None else _at


@contextmanager
def at(value):
    """The block laid out at `value` of Normal's size, whatever the setting."""
    global _at
    was, _at = _at, value
    try:
        yield
    finally:
        _at = was


def px(points):
    k = scale()
    return points if k == 1 else points * k


def small(points):
    return points * max(1, scale())


def tall(points):
    k = scale()
    return points if k == 1 else round(points * (1 + (k - 1) * (TALLER if k > 1 else SHORTER)))


def steps():
    """The scales a page may be laid out at, largest first: the size's own, then smaller by a twentieth, to Normal's."""
    k = scale()
    if k <= 1:
        return (k,)
    return tuple(round(k - n * .05, 2) for n in range(round((k - 1) / .05))) + (1,)


def largest(fits):
    """The largest of `steps` at which `fits()` holds, asked with the text at that scale; the last if none does."""
    tried = steps()
    if len(tried) == 1:
        return tried[0]
    found = 1
    for found in tried:
        with at(found):
            if fits():
                break
    return found
