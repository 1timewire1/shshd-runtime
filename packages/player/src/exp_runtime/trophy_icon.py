"""shshd-runtime (C4, reference/C4_PLAN.md; owner, 2026-11-28): the best-score trophy as the lists, the tile grid and a
bundle's chapter menu draw it (the Stage 3 mock-ups A, T1 and V1). A gold cup; one not earned yet (Extras' Show Trophies:
Show All) is grey and faint. Flat shapes, at any scale, no art of the games'."""
from . import graphics as pygame          # (the player's drawing layer: pygame, or the iOS host's)

GOLD, GOLD_LIT, GOLD_DARK = (236, 178, 38), (255, 214, 92), (150, 100, 10)
GREY, GREY_LIT, GREY_DARK = (176, 176, 176), (214, 214, 214), (112, 112, 112)
UNEARNED_ALPHA = 140                    # a trophy not earned yet: grey, and see-through


def trophy_surface(height_px, earned=True):
    """A trophy `height_px` pixels tall (its width is 28/26 of that), on a transparent surface."""
    k = height_px / 26
    color, shine, outline = (GOLD, GOLD_LIT, GOLD_DARK) if earned else (GREY, GREY_LIT, GREY_DARK)
    surface = pygame.Surface((max(1, round(28 * k)), max(1, round(26 * k))), pygame.SRCALPHA)

    def p(x, y):
        return (round(x * k), round(y * k))
    w = max(1, round(1.6 * k))
    for x0 in (2, 18):                                                  # the handles
        box = (*p(x0, 3), max(1, round(8 * k)), max(1, round(9 * k)))
        pygame.draw.ellipse(surface, outline, box, w + 1)
        pygame.draw.ellipse(surface, color, box, w)
    bowl = [p(6, 1), p(22, 1), p(21, 9), p(18, 14), p(14, 15.5), p(10, 14), p(7, 9)]
    pygame.draw.polygon(surface, color, bowl)
    pygame.draw.polygon(surface, outline, bowl, w)
    pygame.draw.line(surface, shine, p(9.5, 3), p(10.5, 10), max(1, round(1.8 * k)))
    stem = (*p(12.5, 15), max(1, round(3 * k)), max(1, round(4 * k)))
    pygame.draw.rect(surface, color, stem)
    pygame.draw.rect(surface, outline, stem, max(1, w - 1))
    base = pygame.Rect(*p(8, 19), max(1, round(12 * k)), max(1, round(5 * k)))
    pygame.draw.rect(surface, color, base, border_radius=max(1, round(1.5 * k)))
    pygame.draw.rect(surface, outline, base, w, border_radius=max(1, round(1.5 * k)))
    if not earned:
        surface.set_alpha(UNEARNED_ALPHA)
    return surface


_MADE = {}                              # (height, earned): its surface, drawn once (g54, 2026-11-29: a tile grid
CACHE_SIZES = 12                        # scrolling rebuilt one a tile a frame, a sixth of its time)


def draw_trophy(layer, cx, cy, height_px, earned=True):
    """A trophy centred at (cx, cy) in `layer`'s pixels."""
    key = (round(height_px, 1), bool(earned))
    surface = _MADE.get(key)
    if surface is None:
        if len(_MADE) >= CACHE_SIZES:
            _MADE.clear()                 # (a window resized through many sizes: start again)
        surface = _MADE[key] = trophy_surface(height_px, earned)
    layer.blit(surface, (round(cx - surface.get_width() / 2), round(cy - surface.get_height() / 2)))


def shown(mode, record_id, trophies, eligible):
    """What a list draws for an episode under Show Trophies `mode`: 'earned', 'unearned' (Show All) or None."""
    if mode == 'off':
        return None
    if record_id in trophies:
        return 'earned'
    if mode == 'all' and record_id in eligible:
        return 'unearned'
    return None
