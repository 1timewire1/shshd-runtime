"""shshd-runtime (ROADMAP 3.84; owner, 2026-12-28): a favorite's star as the lists and the tile grid draw it: gold for a
starred episode, else its outline in the list's own text colour. Flat shapes, at any scale, no art of the games'."""
from math import cos, pi, sin

from . import graphics as pygame          # (the player's drawing layer: pygame, or the iOS host's)
from .trophy_icon import GOLD, GOLD_DARK

OUTLINE_ALPHA = 120                     # a star not given yet
INNER = .47                             # the inner corners' distance from the middle, of the points'


def _points(middle, radius):
    return [(middle + r * sin(k * pi / 5), middle - r * cos(k * pi / 5))
            for k in range(10) for r in ((radius if k % 2 == 0 else radius * INNER),)]


def star_surface(size_px, starred, color):
    """A star in a `size_px` square, on a transparent surface. Drawn large and scaled down: its edges are slanted."""
    big = size_px * 3
    surface = pygame.Surface((big, big), pygame.SRCALPHA)
    middle, radius = big / 2, big * .48
    if starred:
        pygame.draw.polygon(surface, GOLD_DARK, _points(middle, radius))
        pygame.draw.polygon(surface, GOLD, _points(middle, radius * .82))
    else:
        surface.fill((*color[:3], 0))                   # (no dark edge from the scaling)
        points, width = _points(middle, radius * .88), max(2, round(big * .07))
        pygame.draw.lines(surface, color[:3], True, points, width)
        for x, y in points:
            pygame.draw.circle(surface, color[:3], (x, y), width / 2)
    surface = pygame.transform.smoothscale(surface, (size_px, size_px))
    if not starred:
        surface.set_alpha(OUTLINE_ALPHA)
    return surface


_MADE = {}                              # (size, starred, colour): its surface, drawn once (as trophy_icon's)
CACHE_SIZES = 12


def draw_star(layer, cx, cy, size_px, starred, color=(255, 255, 255)):
    """A star centred at (cx, cy) in `layer`'s pixels."""
    key = (round(size_px), bool(starred), None if starred else tuple(color[:3]))
    surface = _MADE.get(key)
    if surface is None:
        if len(_MADE) >= CACHE_SIZES:
            _MADE.clear()
        surface = _MADE[key] = star_surface(key[0], starred, color)
    layer.blit(surface, (round(cx - surface.get_width() / 2), round(cy - surface.get_height() / 2)))
