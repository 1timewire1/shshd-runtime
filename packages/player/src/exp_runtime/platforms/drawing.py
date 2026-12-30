"""Retained drawing commands for native hosts, using the shared renderer API.

Only the primitives used by our presentation code are implemented. This is not
an SDL emulator. Immutable snapshots keep cached layers and fades independent
of later writes. Native hosts rasterize commands; Pillow decodes source images
and performs the small, byte-exact asset operations used by masks and atlases.
"""
import base64
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from itertools import count
import math
import os
import struct
from threading import Lock
from types import SimpleNamespace

from PIL import Image, ImageChops, ImageDraw, ImageMath


class DrawingError(ValueError):
    pass


class Rect:
    cast = int

    def __init__(self, *values):
        if len(values) == 1:
            values = tuple(values[0])
        if len(values) == 2:
            values = (*values[0], *values[1])
        if len(values) != 4:
            raise TypeError('Rectangle requires x, y, width, height')
        self.x, self.y, self.width, self.height = map(self.cast, values)

    def __setattr__(self, key, value):
        object.__setattr__(self, key, self.cast(value) if key in ('x', 'y', 'width', 'height') else value)

    def __iter__(self):
        return iter((self.x, self.y, self.width, self.height))

    def __getitem__(self, index):
        return tuple(self)[index]

    def __eq__(self, other):
        return tuple(self) == tuple(other)

    # pygame's positional attributes, readable and settable (setting one moves the rectangle; `size` resizes it).
    def _half(self, length):
        return length // 2 if self.cast is int else length / 2

    size = property(lambda self: (self.width, self.height),
                    lambda self, value: self._set(width=value[0], height=value[1]))
    w = property(lambda self: self.width, lambda self, value: self._set(width=value))
    h = property(lambda self: self.height, lambda self, value: self._set(height=value))
    left = property(lambda self: self.x, lambda self, value: self._set(x=value))
    top = property(lambda self: self.y, lambda self, value: self._set(y=value))
    right = property(lambda self: self.x + self.width, lambda self, value: self._set(x=self.cast(value) - self.width))
    bottom = property(lambda self: self.y + self.height,
                      lambda self, value: self._set(y=self.cast(value) - self.height))
    centerx = property(lambda self: self.x + self._half(self.width),
                       lambda self, value: self._set(x=self.cast(value) - self._half(self.width)))
    centery = property(lambda self: self.y + self._half(self.height),
                       lambda self, value: self._set(y=self.cast(value) - self._half(self.height)))

    def _set(self, **values):
        for key, value in values.items():
            object.__setattr__(self, key, self.cast(value))

    def _pair(horizontal, vertical):
        return property(lambda self: (getattr(self, horizontal), getattr(self, vertical)),
                        lambda self, point: (setattr(self, horizontal, point[0]), setattr(self, vertical, point[1])))

    topleft, topright = _pair('left', 'top'), _pair('right', 'top')
    bottomleft, bottomright = _pair('left', 'bottom'), _pair('right', 'bottom')
    midtop, midbottom = _pair('centerx', 'top'), _pair('centerx', 'bottom')
    midleft, midright = _pair('left', 'centery'), _pair('right', 'centery')
    center = _pair('centerx', 'centery')
    del _pair

    def clip(self, other):
        other = type(self)(other)
        x, y = max(self.x, other.x), max(self.y, other.y)
        w, h = min(self.right, other.right) - x, min(self.bottom, other.bottom) - y
        return type(self)(x, y, w, h) if w > 0 and h > 0 else type(self)(self.x, self.y, 0, 0)

    def inflate(self, x, y):
        x, y = self.cast(x), self.cast(y)
        return type(self)(self.x - self.cast(x / 2), self.y - self.cast(y / 2), self.width + x, self.height + y)

    def inflate_ip(self, x, y):
        self.x, self.y, self.width, self.height = self.inflate(x, y)

    def move(self, x, y=None):
        if y is None:
            x, y = x
        return type(self)(self.x + self.cast(x), self.y + self.cast(y), self.width, self.height)

    def move_ip(self, x, y=None):
        self.x, self.y = self.move(x, y).topleft

    def union(self, other):
        return self.unionall([other])

    def contains(self, other):
        other = type(self)(other)
        return (self.x <= other.x and self.y <= other.y and other.right <= self.right
                and other.bottom <= self.bottom)

    def __len__(self):
        return 4

    def __repr__(self):
        return f'<{type(self).__name__}({self.x}, {self.y}, {self.width}, {self.height})>'

    def unionall(self, rectangles):
        rectangles = [self, *(type(self)(rect) for rect in rectangles)]
        x, y = min(rect.x for rect in rectangles), min(rect.y for rect in rectangles)
        right, bottom = max(rect.right for rect in rectangles), max(rect.bottom for rect in rectangles)
        return type(self)(x, y, right - x, bottom - y)

    def copy(self):
        return type(self)(self)

    def collidepoint(self, *point):
        x, y = point[0] if len(point) == 1 else point
        return self.x <= x < self.right and self.y <= y < self.bottom

    def colliderect(self, other):
        other = type(self)(other)
        return self.x < other.right and self.right > other.x and self.y < other.bottom and self.bottom > other.y


class FRect(Rect):
    cast = float


_ids = count(1)
SRCALPHA, BLEND_RGBA_MULT, RESIZABLE = 1, 2, 4
# The other blends the HD and CoD screens use (values private to this backend, as pygame's are to it).
BLEND_RGBA_MIN, BLEND_RGBA_MAX, BLEND_RGB_ADD, BLEND_RGB_MULT = 8, 16, 32, 64
# The X360 arena's tinted glyphs (an add on all four channels) and the New Rules arena's premultiplied sprites (a 1x
# window's one pass: desktop_nr_arena).
BLEND_RGBA_ADD, BLEND_PREMULTIPLIED = 128, 256
# The caches below are read and changed by the frame and by a worker drawing the episode previews (2026-12 audit PLAT-06).
_CACHE_LOCK = Lock()
BLENDS = (BLEND_RGBA_MULT, BLEND_RGBA_MIN, BLEND_RGBA_MAX, BLEND_RGB_ADD, BLEND_RGB_MULT, BLEND_RGBA_ADD,
          BLEND_PREMULTIPLIED)


class Color(tuple):
    """pygame's Color as get_at answers it: an RGBA tuple with its channels by name."""
    def __new__(cls, r, g, b, a=255):
        return super().__new__(cls, (r, g, b, a))

    r, g, b, a = (property(lambda self, i=i: self[i]) for i in range(4))


def rgba(color):
    return tuple(color) if len(color) == 4 else (*color, 255)


def _multiply(a, b):
    # SDL's multiply is (a*b + 255) >> 8, per band in Pillow's integer image maths (a byte loop in Python took ~90 ms
    # for an HD portrait's mask, each time a new face came up).
    bands = [ImageMath.lambda_eval(lambda v: (v['x'] * v['y'] + 255) >> 8, x=x.convert('I'), y=y.convert('I')).convert('L')
             for x, y in zip(a.split(), b.split())]
    return Image.merge(a.mode, bands)


def blend(destination, source, flags):
    """SDL's `special_flags` blend of two same-sized RGBA images: the RGBA ones on every channel, the RGB ones on
    colour only (the destination keeps its alpha)."""
    if flags == BLEND_RGBA_MULT:
        return _multiply(destination, source)
    if flags == BLEND_RGBA_MIN:
        return ImageChops.darker(destination, source)
    if flags == BLEND_RGBA_MAX:
        return ImageChops.lighter(destination, source)
    if flags == BLEND_RGBA_ADD:
        return ImageChops.add(destination, source)
    if flags == BLEND_PREMULTIPLIED:
        # SDL's: the source's colour already carries its alpha, so out = source + destination * (1 - source alpha).
        rest = ImageChops.invert(source.getchannel('A'))
        bands = [ImageMath.lambda_eval(lambda v: v['s'] + ((v['d'] * (v['r'] + 1)) >> 8), s=s.convert('I'),
                                       d=d.convert('I'), r=rest.convert('I')).convert('L')
                 for s, d in zip(source.split(), destination.split())]
        return Image.merge('RGBA', bands)
    rgb = (_multiply(destination.convert('RGB'), source.convert('RGB')) if flags == BLEND_RGB_MULT
           else ImageChops.add(destination.convert('RGB'), source.convert('RGB')))
    rgb.putalpha(destination.getchannel('A'))
    return rgb


@dataclass(eq=False)
class Node:
    size: tuple
    ops: tuple = ()
    pixels: Image.Image | None = None
    identifier: int = field(default_factory=lambda: next(_ids))
    encoded: str | None = None
    # Pieces of these pixels read through a subsurface, by box: one node (one PNG for the host) each, however often
    # it is read (a font sheet's glyphs, every frame of a title card).
    crops: dict = field(default_factory=dict, repr=False)
    # get_bounding_rect's answers, by min_alpha: the same drawing has the same ink (the pause menu reads its rows'
    # capitals every frame).
    bounds: dict = field(default_factory=dict, repr=False)

    def record(self):
        record = dict(id=self.identifier, size=self.size)
        if self.pixels is not None:
            if self.encoded is None:
                stream = BytesIO()
                self.pixels.save(stream, 'PNG', compress_level=1)    # in-process: speed over size
                self.encoded = base64.b64encode(stream.getvalue()).decode('ascii')
            record['png'] = self.encoded
        else:
            record['ops'] = [dict(op, source=op['source'].identifier) if 'source' in op else op for op in self.ops]
        return record


class Surface:
    native = True               # graphics.faded/opaque: the host blends whole-surface alpha over per-pixel alpha

    def __init__(self, size, flags=0, depth=None, masks=None):
        # (`depth` / `masks`: pygame's pixel format, an int or a surface to match, as the New Rules arena's scaled
        # layer passes one; this backend's pixels are always RGBA, so only SRCALPHA says anything.)
        self._size = tuple(map(int, size))
        if len(self._size) != 2 or min(self._size) < 0:
            raise DrawingError('Invalid surface dimensions')
        self._alpha = 255
        self._clip = Rect(0, 0, *self._size)
        self._ops = []
        self._node = None
        self._srcalpha = bool(flags & SRCALPHA)
        self.opaque = not bool(flags & SRCALPHA)
        self.fill((0, 0, 0, 255 if self.opaque else 0))

    @classmethod
    def from_pixels(cls, pixels, opaque=None):
        result = cls(pixels.size, SRCALPHA)
        result._ops = []
        result._node = Node(pixels.size, pixels=pixels.convert('RGBA'))
        result.opaque = opaque or result._node.pixels.getextrema()[3] == (255, 255)
        return result

    @classmethod
    def from_node(cls, node):
        result = cls(node.size, SRCALPHA)
        result._ops, result._node = [], node
        return result

    def snapshot(self):
        if self._node is None:
            self._node = Node(self._size, tuple(self._ops))
        return self._node

    def _append(self, op, cover=None):
        """Record `op`. `cover` is the area it paints fully opaque (an opaque fill or blit, clipped), if any."""
        if not self._ops:
            self._cover = []
            if self._node is not None:
                self._ops = [dict(kind='blit', source=self._node, at=(0, 0), alpha=255,
                                  clip=(0, 0, *self._size))]
        self._node = None
        if (cover is not None and len(self._ops) > 1
                and cover.width * cover.height * 16 >= self._size[0] * self._size[1]):
            # (Big covers only: every fill is one, and a scan for each small one, text drawn a letter a box, made
            # drawing several times slower. What a big part covers is what piles up: a canvas's parts put back.)
            self._drop_inside(Rect(cover))
        self._ops.append(dict(op, clip=tuple(self._clip)))
        if cover is not None:
            self._cover.append((len(self._ops) - 1, Rect(cover)))
            self._drop_hidden()

    COVER_LIMIT = 16

    def _drop_inside(self, cover):
        """Forget the ops drawn wholly inside `cover`, which the op about to be recorded paints over. A surface kept
        and redrawn in parts each frame (the BREW catch game's canvas: its header and field put back, then this frame's
        sprites) otherwise kept every frame's sprites under the parts, 2,800 ops after a few seconds, drawn again by
        the host each frame. (Plain numbers, not Rects: the choice screen's hundreds of glyph blits made Rects of this
        cost a frame 30 ms on the iPad.)"""
        left, top, right, bottom = cover.x, cover.y, cover.x + cover.width, cover.y + cover.height
        kept, moved = [], {}
        bounds = self._op_bounds
        for index, op in enumerate(self._ops):
            box = bounds(op)
            if box is not None and left <= box[0] and top <= box[1] and box[2] <= right and box[3] <= bottom:
                continue
            moved[index] = len(kept)
            kept.append(op)
        if len(kept) == len(self._ops):
            return
        self._ops = kept
        self._cover = [(moved[index], rect) for index, rect in self._cover if index in moved]

    @staticmethod
    def _op_bounds(op):
        """The box (left, top, right, bottom) an op can change, within its clip, or None when not worked out (it is
        never dropped)."""
        kind = op.get('kind')
        if kind in ('fill', 'rect', 'ellipse'):
            x, y, w, h = op['rect']
        elif kind == 'blit' and 'source' in op:
            (x, y), (w, h) = op['at'], op['source'].size
        elif kind == 'circle':
            (cx, cy), radius = op['center'], op['radius']
            x, y, w, h = cx - radius, cy - radius, 2 * radius + 1, 2 * radius + 1
        else:
            return None
        clip = op.get('clip')
        if clip:
            cx, cy, cw, ch = clip
            return max(x, cx), max(y, cy), min(x + w, cx + cw), min(y + h, cy + ch)
        return x, y, x + w, y + h

    def _drop_hidden(self):
        """Forget the ops that later opaque ones paint over entirely. One opaque fill or blit of the whole surface
        already starts it afresh; a surface covered in pieces (a window's strips beside the frame, then the frame:
        present_frame) kept every frame's ops, and the host drew them all each frame (the owner's iPad: 0.3 s a frame
        and more, until iOS stopped the app at its memory limit)."""
        cover = self._cover[-self.COVER_LIMIT:]
        width, height = self._size
        if sum(rect.width * rect.height for _index, rect in cover) < width * height:
            self._cover = cover
            return
        for start in range(len(cover) - 1, -1, -1):
            if _covers([rect for _index, rect in cover[start:]], width, height):
                first = cover[start][0]
                self._ops = self._ops[first:]
                self._cover = [(index - first, rect) for index, rect in cover[start:]]
                return
        self._cover = cover

    def get_size(self):
        return self._size

    def get_width(self):
        return self._size[0]

    def get_height(self):
        return self._size[1]

    def get_rect(self, **keywords):
        rect = Rect(0, 0, *self._size)
        for key, value in keywords.items():
            setattr(rect, key, value)
        return rect

    def copy(self):
        result = self.from_node(self.snapshot())
        result._alpha, result.opaque = self._alpha, self.opaque
        result._clip = Rect(self._clip)
        return result

    def premul_alpha(self):
        """pygame's: a copy with each colour multiplied by its alpha (for BLEND_PREMULTIPLIED)."""
        pixels = raster(self.snapshot()).convert('RGBA')
        alpha = pixels.getchannel('A').convert('I')
        bands = [ImageMath.lambda_eval(lambda v: (v['c'] * (v['a'] + 1)) >> 8, c=band.convert('I'), a=alpha).convert('L')
                 for band in pixels.split()[:3]]
        return Surface.from_pixels(Image.merge('RGBA', (*bands, pixels.getchannel('A'))))

    def convert(self, depth=32):
        """pygame's: the surface without per-pixel alpha, so opaque. Returning it unchanged kept a Claire Hart scene's
        alpha, so the scaled scene blitted over a round's canvas each frame never counted as covering it: the canvas kept
        every frame's HUD (thousands of ops), and the host's draw grew to over a second a frame (the iPad, 2026-12-02)."""
        if self.opaque:
            return self
        result = Surface(self.get_size())           # (opaque black, as SDL's conversion leaves see-through pixels)
        result.blit(self, (0, 0))
        result._alpha = self._alpha
        return result

    def convert_alpha(self):
        return self

    def set_alpha(self, alpha):
        self._alpha = 255 if alpha is None else max(0, min(255, int(alpha)))

    def set_clip(self, rect=None):
        self._clip = self.get_rect() if rect is None else self.get_rect().clip(rect)

    def get_clip(self):
        return Rect(self._clip)

    def fill(self, color, rect=None, special_flags=0):
        region = self._clip if rect is None else self._clip.clip(rect)
        if region.width <= 0 or region.height <= 0:
            return region
        if special_flags:
            if special_flags == BLEND_RGB_MULT and self.opaque:
                # An opaque surface's darkening (the HD menus' fades, every frame over the whole canvas): drawn by the
                # host with its multiply blend, as SDL's RGB multiply leaves opaque pixels opaque.
                self._append(dict(kind='fill', color=rgba(color)[:3] + (255,), rect=tuple(region), blend='multiply'))
                return region
            if special_flags == BLEND_RGBA_MULT and rgba(color)[:3] == (255, 255, 255) and region == self.get_rect():
                # graphics.faded's whole-surface fade (the HD screens' text and buttons, each frame of a fade): SDL's
                # multiply by white keeps the colour and scales the alpha, so the host's own alpha on a blit of what
                # is there draws it, not a Python multiply.
                node, alpha = self.snapshot(), rgba(color)[3]
                self._ops, self._node = [], None
                self._append(dict(kind='blit', source=node, at=(0, 0), alpha=alpha))
                self.opaque = self.opaque and alpha == 255
                return region
            solid = Image.new('RGBA', region.size, rgba(color))
            self._blend_into(solid, region.topleft, special_flags, 'fill')
        else:
            if region == self.get_rect():
                self._ops, self._node = [], None
                self.opaque = rgba(color)[3] == 255
            # Any fill without a blend replaces what is under it, see-through or not (pygame's): a cover.
            self._append(dict(kind='fill', color=rgba(color), rect=tuple(region)), cover=region)
        return region

    def blit(self, source, destination, area=None, special_flags=0):
        if area is not None:
            # (A piece drawn with the surface's own whole-surface alpha, as SDL's: the dialogue's name plate, faded
            # out while the speaker changes, showed the next name at once through a piece that forgot it.)
            alpha = source._alpha
            source = source.subsurface(area)
            source._alpha = alpha
        x, y = tuple(destination)[:2]
        at = int(x), int(y)
        bounds = Rect(*at, *source.get_size()).clip(self._clip)
        if special_flags:
            if special_flags == BLEND_RGB_ADD and self.opaque and source.opaque:
                # Opaque over opaque (the episode loading screen's art fading in over black, every frame): drawn by the
                # host with its additive blend.
                if bounds.width > 0 and bounds.height > 0:
                    self._append(dict(kind='blit', source=source.snapshot(), at=at, alpha=source._alpha, blend='add'))
                return bounds
            self._blend_into(raster(source.snapshot()), at, special_flags, 'image')
        elif bounds.width > 0 and bounds.height > 0:
            node = source.snapshot()
            solid = source.opaque and source._alpha == 255
            if solid and bounds == self.get_rect():
                self._ops, self._node = [], None
                self.opaque = True
            self._append(dict(kind='blit', source=node, at=at, alpha=source._alpha), cover=bounds if solid else None)
        return bounds

    def _blend_into(self, source, at, flags, what):
        """SDL's blend of the PIL image `source` placed at `at` into this surface, computed exactly here (masks and
        small pieces: the timer and picker masks, the choice shadows, the switches' pill), within the clip."""
        region = Rect(*at, *source.size).clip(self._clip)
        if region.width <= 0 or region.height <= 0:
            return
        if flags not in BLENDS:
            raise DrawingError(f'Unsupported {what} blend')
        piece = source.crop((region.x - at[0], region.y - at[1], region.right - at[0], region.bottom - at[1]))
        under = self._region(region)
        if under is None:                       # (ops a region can't be cut from: the whole surface, as before)
            pixels = raster(self.snapshot())
            box = (region.x, region.y, region.right, region.bottom)
            pixels.paste(blend(pixels.crop(box), piece, flags), box)
            self._ops, self._node = [], Node(self._size, pixels=pixels)
            self.opaque = pixels.getextrema()[3] == (255, 255)
            return
        # The region alone, put back blended (cleared, then its pixels drawn): the X360 puzzle's sparks and sheen, added
        # into its whole canvas a few times a frame, made the canvas a new full-size picture each time (290 ms a frame
        # on the iPad and a 557 KB PNG).
        blended = blend(under, piece, flags)
        opaque = self.opaque
        self.fill((0, 0, 0, 0), region)
        self.blit(Surface.from_pixels(blended), region.topleft)
        self.opaque = opaque and blended.getextrema()[3] == (255, 255)

    # Ops drawn relative to the whole surface (a stretch to its size, a turn about its middle, a colour matrix over
    # it, projections): a region can't be cut out of them by moving them.
    _WHOLE = frozenset({'scale', 'rotate', 'flip', 'color_matrix', 'textured_quad', 'depth_quad', 'textured_rows'})

    def _region(self, region):
        """The pixels of `region` of this surface (RGBA), drawn from only the ops that reach it, or None when an op
        can't be moved."""
        node = self.snapshot()
        if node.pixels is not None:
            return node.pixels.crop((region.x, region.y, region.right, region.bottom)).convert('RGBA')
        ops = []
        for op in node.ops:
            if op.get('kind') in self._WHOLE:
                return None
            box = self._op_bounds(op)
            if box is not None and (box[2] <= region.x or box[0] >= region.right or box[3] <= region.y
                                    or box[1] >= region.bottom or box[2] <= box[0] or box[3] <= box[1]):
                continue
            moved = _translated(op, -region.x, -region.y)
            moved['clip'] = tuple(Rect(op.get('clip') or (0, 0, *self._size)).move(-region.x, -region.y)
                                  .clip(Rect(0, 0, *region.size)))
            ops.append(moved)
        return raster(Node(region.size, tuple(ops))).convert('RGBA')

    # pygame's queries master's screens ask (2026-11-12): what a surface is and a pixel's colour.
    def get_flags(self):
        return SRCALPHA if self._has_alpha() else 0

    def get_masks(self):
        return 0xff0000, 0xff00, 0xff, 0xff000000 if self._has_alpha() else 0

    def get_alpha(self):
        return self._alpha

    def _has_alpha(self):
        return self.__dict__.get('_srcalpha', True)

    def get_at(self, position):
        """A pixel's colour, read from the surface drawn in Python once for as long as it stays the same (the X360
        arena's flourish scans read a column of them)."""
        node = self.snapshot()
        pixels = node.pixels if node.pixels is not None else node.__dict__.get('_raster')
        if pixels is None:
            pixels = node._raster = raster(node).convert('RGBA')
        return Color(*pixels.getpixel(tuple(map(int, position))))

    def set_at(self, position, color):
        x, y = map(int, position)
        self.fill(color if len(color) == 4 else (*color, 255), Rect(x, y, 1, 1))

    def min_alpha(self, least=None):
        """The lowest alpha of any pixel (`least`: enough to know whether it is at least that): an opaque surface is 255,
        a picture's own is read once, and a stretch or a piece of one picture is no less see-through than it. The iOS
        story asked this of its background each frame of a location change or pan (desktop.opaque_enough), and
        reading the whole raster back took 105 ms a frame on a PC."""
        if self.opaque:
            return 255
        node = self.snapshot()
        bound = _alpha_bound(node)
        if least is not None and bound >= least:
            return bound
        exact = node.__dict__.get('_min_alpha')
        if exact is None:
            exact = node._min_alpha = raster(node).getchannel('A').getextrema()[0]
        return exact

    def blank(self):
        """Nothing drawn since it was cleared: only fills of transparent black (Desktop._canvas_empty, which reads a
        pygame surface's pixel buffer for the same answer; this one keeps no pixels)."""
        return self._node is None and all(op.get('kind') == 'fill' and tuple(op['color'])[3] == 0 and not op.get('blend')
                                          for op in self._ops)

    def get_bounding_rect(self, min_alpha=1):
        """pygame's: the smallest rectangle holding every pixel whose alpha is at least `min_alpha` (the HD screens
        place text by its ink)."""
        node = self.snapshot()
        if min_alpha not in node.bounds:
            alpha = raster(node).getchannel('A').point(lambda a: 255 if a >= min_alpha else 0)
            node.bounds[min_alpha] = alpha.getbbox()
        box = node.bounds[min_alpha]
        return Rect(0, 0, 0, 0) if box is None else Rect(box[0], box[1], box[2] - box[0], box[3] - box[1])

    def subsurface(self, rect):
        rect = Rect(rect)
        if rect.x < 0 or rect.y < 0 or rect.right > self.get_width() or rect.bottom > self.get_height():
            raise DrawingError('Subsurface lies outside its source')
        return SurfaceView(self, rect)


def _covers(rects, width, height):
    """Whether `rects` (each within the surface) together cover a `width` x `height` surface."""
    xs = sorted({0, width, *(r.left for r in rects), *(r.right for r in rects)})
    ys = sorted({0, height, *(r.top for r in rects), *(r.bottom for r in rects)})
    for top, bottom in zip(ys, ys[1:]):
        for left, right in zip(xs, xs[1:]):
            if not any(r.left <= left and right <= r.right and r.top <= top and bottom <= r.bottom for r in rects):
                return False
    return True


def _translated(op, dx, dy):
    """`op` (a drawing command) moved by (dx, dy)."""
    op = dict(op)
    if op['kind'] in ('textured_quad', 'depth_quad', 'textured_rows') and (dx or dy):
        raise DrawingError(f"Unsupported operation on a subsurface: {op['kind']}")
    if 'rect' in op:
        op['rect'] = tuple(Rect(op['rect']).move(dx, dy))
    if 'at' in op:
        op['at'] = (op['at'][0] + dx, op['at'][1] + dy)
    if 'points' in op:
        op['points'] = tuple((x + dx, y + dy) for x, y in op['points'])
    if 'center' in op:
        op['center'] = (op['center'][0] + dx, op['center'][1] + dy)
    return op


class SurfaceView(Surface):
    """pygame's subsurface: a window onto `parent` that draws into it, clipped to itself (the HD dialogue and choice
    renderers draw their 320-unit column into the frame-wide layer through one). Reading it (a blit from it, `copy`)
    takes the parent's pixels as they are then."""
    def __init__(self, parent, rect):
        self._parent, self._offset, self._size = parent, (rect.x, rect.y), rect.size
        self._alpha = 255
        self._clip = Rect(0, 0, *self._size)

    def _has_alpha(self):
        return self._parent._has_alpha()

    @property
    def opaque(self):
        """A window onto an opaque surface is opaque (present_frame's strips of the art beside the frame)."""
        return self._parent.opaque

    @opaque.setter
    def opaque(self, value):
        pass                    # what it shows is its parent's: drawing into it goes there

    def _on_parent(self, call):
        parent, saved = self._parent, self._parent._clip
        parent._clip = self._clip.move(*self._offset)
        try:
            return call(parent)
        finally:
            parent._clip = saved

    def _append(self, op):
        self._on_parent(lambda parent: parent._append(_translated(op, *self._offset)))

    def fill(self, color, rect=None, special_flags=0):
        rect = self.get_rect() if rect is None else Rect(rect)
        region = self._on_parent(lambda parent: parent.fill(color, rect.move(*self._offset), special_flags))
        return region.move(-self._offset[0], -self._offset[1])

    def blit(self, source, destination, area=None, special_flags=0):
        x, y = tuple(destination)[:2]
        at = (x + self._offset[0], y + self._offset[1])
        bounds = self._on_parent(lambda parent: parent.blit(source, at, area, special_flags))
        return bounds.move(-self._offset[0], -self._offset[1])

    def snapshot(self):
        node = self._parent.snapshot()
        (x, y), (w, h) = self._offset, self._size
        if node.pixels is not None:
            box = (x, y, x + w, y + h)
            piece = node.crops.get(box)
            if piece is None:
                # A small piece is a picture of its own (a font sheet's glyphs, read every frame: one node each). A big
                # one is the whole picture placed and clipped: a background panned or zoomed is a new piece of its
                # art each frame, and as pictures each was a new 1.1 MB PNG (Football Star's openings on the iPad).
                piece = (Node(self._size, pixels=node.pixels.crop(box)) if w * h <= self.PICTURE_PIECE else
                         Node(self._size, (dict(kind='blit', source=node, at=(-x, -y), alpha=255,
                                                clip=(0, 0, w, h)),)))
                with _CACHE_LOCK:
                    piece = node.crops.setdefault(box, piece)
                    if len(node.crops) > 256:
                        del node.crops[next(iter(node.crops))]
            return piece
        return Node(self._size, (dict(kind='blit', source=node, at=(-x, -y), alpha=255, clip=(0, 0, w, h)),))

    PICTURE_PIECE = 65_536          # pixels: a subsurface of a picture this small is a picture itself

    def copy(self):
        # (A copy of a window onto an opaque surface is opaque too. Without that, HSS's bubble game cut its background
        # from an opaque picture and the copy no longer covered the canvas when blitted over it: every frame's bubbles
        # stayed under it, and the iPad drew them all each frame, 3 fps (v1.2.1 smoke test, 2026-12-12).)
        result = Surface.from_node(self.snapshot())
        result._alpha, result.opaque = self._alpha, self.opaque
        return result

    def subsurface(self, rect):
        rect = Rect(rect)
        if rect.x < 0 or rect.y < 0 or rect.right > self.get_width() or rect.bottom > self.get_height():
            raise DrawingError('Subsurface lies outside its source')
        return SurfaceView(self._parent, rect.move(*self._offset))


class Draw:
    @staticmethod
    def depth_quad(surface, image, bounds, coefficients, plane):
        surface._append(dict(kind='depth_quad', source=image.snapshot(), alpha=image._alpha,
                             bounds=bounds, coefficients=coefficients, depth_plane=plane))

    @staticmethod
    def textured_quad(surface, image, bounds, coefficients):
        surface._append(dict(kind='textured_quad', source=image.snapshot(), alpha=image._alpha,
                             bounds=bounds, coefficients=coefficients))

    @staticmethod
    def textured_rows(surface, image, top, rows):
        surface._append(dict(kind='textured_rows', source=image.snapshot(),
                             alpha=image._alpha, top=top, rows=tuple(rows)))

    @staticmethod
    def rect(surface, color, rect, width=0, border_radius=0):
        surface._append(dict(kind='rect', color=rgba(color), rect=tuple(Rect(rect)),
                             width=width, radius=border_radius))

    @staticmethod
    def line(surface, color, start, end, width=1):
        surface._append(dict(kind='line', color=rgba(color), points=(start, end), width=width))

    @staticmethod
    def polygon(surface, color, points, width=0):
        surface._append(dict(kind='polygon', color=rgba(color), points=tuple(points), width=width))

    @staticmethod
    def circle(surface, color, center, radius, width=0):
        surface._append(dict(kind='circle', color=rgba(color), center=center, radius=radius, width=width))

    @staticmethod
    def lines(surface, color, closed, points, width=1):
        """A polyline (the Decision Tree panel's branches), on the host's `line` path."""
        points = tuple(tuple(point) for point in points)
        if closed and points:
            points += (points[0],)
        surface._append(dict(kind='line', color=rgba(color), points=points, width=width))

    @classmethod
    def aalines(cls, surface, color, closed, points):
        cls.lines(surface, color, closed, points, 1)

    @staticmethod
    def ellipse(surface, color, rect, width=0):
        surface._append(dict(kind='ellipse', color=rgba(color), rect=tuple(Rect(rect)), width=width))

    @classmethod
    def arc(cls, surface, color, rect, start_angle, stop_angle, width=1):
        """pygame's arc (radians, anticlockwise from 3 o'clock, y up) on the host's line path: a polyline along the
        ellipse in `rect` (the chooser's add icon's ring)."""
        import math
        rect = Rect(rect)
        rx, ry = rect.width / 2, rect.height / 2
        cx, cy = rect.x + rx, rect.y + ry
        if stop_angle < start_angle:
            stop_angle += 2 * math.pi
        steps = max(4, int((stop_angle - start_angle) / (math.pi / 32)))
        points = [(cx + rx * math.cos(start_angle + (stop_angle - start_angle) * i / steps),
                   cy - ry * math.sin(start_angle + (stop_angle - start_angle) * i / steps)) for i in range(steps + 1)]
        cls.lines(surface, color, False, points, max(1, width))


class Transform:
    @staticmethod
    def color_matrix(surface, matrix):
        """The host's RGB matrix: three rows, or Pillow's 12-value convert matrix (a row and its offset per channel,
        rounded as Pillow does: the HD pause overlay's sepia, once over the whole frame when the menu opens)."""
        op = dict(kind='color_matrix', source=surface.snapshot(), matrix=matrix)
        if len(matrix) == 12:
            op.update(matrix=tuple(tuple(matrix[i:i + 3]) for i in (0, 4, 8)), offset=tuple(matrix[3::4]))
        result = Surface.from_node(Node(surface.get_size(), (op,)))
        result.opaque = True
        return result

    @staticmethod
    def _scale(surface, size, smooth):
        size = tuple(map(int, size))
        node = surface.snapshot()
        if min(surface.get_size()) == 0:
            return Surface(size, SRCALPHA)
        # Keep source pixels stable. Realizing resized sprites here encoded
        # dozens of fresh PNGs per football frame (including four large haze
        # tiles). The native canvas already implements both resampling modes.
        result = Surface.from_node(Node(size, (dict(kind='scale', source=node, smooth=smooth),)))
        result._alpha, result.opaque = surface._alpha, surface.opaque
        return result

    @classmethod
    def scale(cls, surface, size, dest_surface=None):
        return cls._into(cls._scale(surface, size, False), dest_surface)

    @classmethod
    def smoothscale(cls, surface, size, dest_surface=None):
        return cls._into(cls._scale(surface, size, True), dest_surface)

    @staticmethod
    def _into(result, dest_surface):
        """pygame's `dest_surface`: the result drawn into that surface, which it then is (the New Rules arena scales
        its frame into a kept canvas)."""
        if dest_surface is None:
            return result
        dest_surface.fill((0, 0, 0, 0))
        dest_surface.blit(result, (0, 0))
        return dest_surface

    @staticmethod
    def flip(surface, horizontal, vertical):
        node = surface.snapshot()
        if node.pixels is not None:
            pixels = node.pixels
            if horizontal:
                pixels = pixels.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if vertical:
                pixels = pixels.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            result = Surface.from_pixels(pixels)
        else:
            result = Surface.from_node(Node(surface.get_size(), (dict(kind='flip', source=node,
                                                                      horizontal=horizontal, vertical=vertical),)))
        result._alpha, result.opaque = surface._alpha, surface.opaque
        return result

    @staticmethod
    def _rotate(surface, angle, scale, smooth):
        w, h = surface.get_size()
        if smooth:
            # pygame's rotozoom binding accepts C floats before calculating
            # the output bounds. Preserve that rounding at integer edges.
            angle, scale = struct.unpack('ff', struct.pack('ff', angle, scale))
        cosine, sine = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
        if smooth and angle % 360:
            size = (max(1, math.ceil((w // 2 * cosine + h // 2 * sine) * scale)) * 2,
                    max(1, math.ceil((w // 2 * sine + h // 2 * cosine) * scale)) * 2)
        else:
            size = (max(1, int((w * cosine + h * sine) * scale + 1e-9)),
                    max(1, int((w * sine + h * cosine) * scale + 1e-9)))
        result = Surface.from_node(Node(size, (dict(kind='rotate', source=surface.snapshot(),
                                                    angle=angle, scale=scale, smooth=smooth),)))
        result._alpha = surface._alpha
        return result

    @classmethod
    def rotate(cls, surface, angle):
        return cls._rotate(surface, angle, 1, False)

    @classmethod
    def rotozoom(cls, surface, angle, scale):
        return cls._rotate(surface, angle, scale, True)


def _alpha_bound(node):
    """A lower bound of `node`'s pixels' alpha without drawing it (0 when it can't be told)."""
    kept = node.__dict__.get('_alpha_bound')
    if kept is not None:
        return kept
    if node.pixels is not None:
        bound = node.pixels.getextrema()[3][0] if node.pixels.mode == 'RGBA' else 255
    elif len(node.ops) == 1 and node.ops[0].get('kind') == 'scale':
        bound = _alpha_bound(node.ops[0]['source'])          # (a resampling stays within its source's alphas)
    elif (len(node.ops) == 1 and node.ops[0].get('kind') == 'blit' and node.ops[0].get('alpha', 255) == 255
          and not node.ops[0].get('blend')):
        op, source = node.ops[0], node.ops[0]['source']
        x, y = op['at']
        covered = x <= 0 and y <= 0 and x + source.size[0] >= node.size[0] and y + source.size[1] >= node.size[1]
        bound = _alpha_bound(source) if covered else 0       # (a piece of one picture: as see-through at most)
    else:
        bound = 0
    node._alpha_bound = bound
    return bound


RASTER_KEPT_PIXELS = 300_000        # a drawn node this small keeps its raster (it never changes)


def raster(node):
    """Realize a small asset mask for the shared portrait/tint algorithms.

    Whole frames are drawn by the native host, not encoded as Python bitmaps.
    This also provides a reference image for protocol tests. A small node keeps what it drew: a region blended into
    the X360 puzzle's canvas drew each jewel's scaled sprite again (874 resizes in a few seconds on the iPad).
    """
    if node.pixels is not None:
        return node.pixels.copy()
    kept = node.__dict__.get('_raster')
    if kept is not None:
        return kept.copy()
    image = _raster_ops(node)
    if node.size[0] * node.size[1] <= RASTER_KEPT_PIXELS:
        node._raster = image.copy()
    return image


def _raster_ops(node):
    image = Image.new('RGBA', node.size)
    depth = None
    for op in node.ops:
        kind = op['kind']
        if kind == 'color_matrix':
            from ..color_transform import transform_rgb
            source = raster(op['source']).convert('RGB')
            if 'offset' in op:      # Pillow's own convert(matrix): the HD pause overlay's sepia
                flat = tuple(value for row, offset in zip(op['matrix'], op['offset']) for value in (*row, offset))
                image = source.convert('RGB', flat).convert('RGBA')
                continue
            image = Image.frombytes('RGB', node.size,
                                    transform_rgb(source.tobytes(), op['matrix'])).convert('RGBA')
            continue
        if kind in ('scale', 'rotate', 'flip'):
            source = raster(op['source'])
            if kind == 'scale':
                image = source.resize(node.size, Image.Resampling.BILINEAR if op['smooth'] else Image.Resampling.NEAREST)
            elif kind == 'flip':
                image = source
                if op['horizontal']:
                    image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if op['vertical']:
                    image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            else:
                scale = op['scale']
                if scale != 1:
                    source = source.resize((max(1, round(source.width * scale)), max(1, round(source.height * scale))))
                rotated = source.rotate(op['angle'], Image.Resampling.BICUBIC if op['smooth'] else Image.Resampling.NEAREST, expand=True)
                image.paste(rotated, ((image.width - rotated.width) // 2, (image.height - rotated.height) // 2))
            continue
        layer = image.copy()
        if op.get('blend'):
            # The host's multiply / additive blends over opaque pixels (Surface.fill / blit), here as SDL's.
            if kind == 'fill':
                x, y, w, h = op['rect']
                piece, at, flags = Image.new('RGBA', (w, h), tuple(op['color'])), (x, y), BLEND_RGB_MULT
            else:
                piece, at, flags = raster(op['source']), tuple(op['at']), BLEND_RGB_ADD
            box = (*at, at[0] + piece.width, at[1] + piece.height)
            layer.paste(blend(layer.crop(box), piece, flags), box)
        elif kind == 'blit':
            source = raster(op['source'])
            x, y = op['at']
            if x < 0 or y < 0 or x + source.width > layer.width or y + source.height > layer.height:
                # Only what lands on this node: Pillow composites the whole source, so a region's strip of a big
                # picture (the X360 puzzle's board rim, 689 x 8 out of 689 x 687) took the whole picture's time.
                left, top = max(0, -x), max(0, -y)
                right, bottom = min(source.width, layer.width - x), min(source.height, layer.height - y)
                source = source.crop((left, top, max(left, right), max(top, bottom)))
                x, y = x + left, y + top
            if op['alpha'] != 255:
                source.putalpha(source.getchannel('A').point(lambda a: a * op['alpha'] // 255))
            if source.width and source.height:
                layer.alpha_composite(source, (x, y))
        elif kind in ('textured_quad', 'depth_quad'):
            from ..projection import warp, depth_mask
            x, y, w, h = op['bounds']
            source = warp(raster(op['source']), (w, h), op['coefficients'])
            if kind == 'depth_quad':
                if depth is None:
                    depth = [0.] * (node.size[0] * node.size[1])
                source = depth_mask(source, op['coefficients'], op['depth_plane'], op['bounds'], depth, node.size)
            if op['alpha'] != 255:
                source.putalpha(source.getchannel('A').point(lambda a: a * op['alpha'] // 255))
            layer.alpha_composite(source, (x, y))
        elif kind == 'textured_rows':
            source = raster(op['source'])
            source = source.resize((source.width, len(op['rows'])), Image.Resampling.BILINEAR)
            for y, (left, width) in enumerate(op['rows']):
                row = source.crop((0, y, source.width, y + 1)).resize((width, 1), Image.Resampling.BILINEAR)
                if op['alpha'] != 255:
                    row.putalpha(row.getchannel('A').point(lambda a: a * op['alpha'] // 255))
                layer.alpha_composite(row, (left, op['top'] + y))
        else:
            draw = ImageDraw.Draw(layer)
            color, width = op['color'], op.get('width', 0)
            if kind in ('fill', 'rect'):
                x, y, w, h = op['rect']
                if w > 0 and h > 0 and op.get('radius', 0):
                    draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=op['radius'],
                                           fill=None if width else color, outline=color, width=width)
                elif w > 0 and h > 0:
                    # (Pillow's rounded_rectangle draws nothing for a box one pixel across: a 1 x 1 fill came out empty)
                    draw.rectangle((x, y, x + w - 1, y + h - 1), fill=None if width else color, outline=color,
                                   width=width or 1)
            elif kind == 'line':
                draw.line(op['points'], fill=color, width=width)
            elif kind == 'polygon':
                draw.polygon(op['points'], fill=None if width else color, outline=color, width=width or 1)
            elif kind == 'circle':
                x, y = op['center']
                r = op['radius']
                draw.ellipse((x - r, y - r, x + r - 1, y + r - 1), fill=None if width else color, outline=color, width=width or 1)
            elif kind == 'ellipse':
                x, y, w, h = op['rect']
                if w > 0 and h > 0:
                    draw.ellipse((x, y, x + w - 1, y + h - 1), fill=None if width else color, outline=color,
                                 width=width or 1)
            else:
                raise DrawingError(f'Unsupported drawing operation: {kind}')
        x, y, w, h = op['clip']
        box = x, y, x + w, y + h
        image.paste(layer.crop(box), box)
    return image


class ImageAPI:
    def __init__(self, icon_path):
        self.icon_path = icon_path

    # Pixels already made into a surface, by their bytes object: an atlas frame read every frame (the side panels'
    # bars, the Continue arrow, Faceplace emoticons) stays one node, not a new PNG for the host each frame. Bounded by
    # bytes as well as entries: each entry keeps its bytes and a surface as large, and pixels made fresh each time (a
    # title card's font atlases and picture, `image.tobytes()`) are never asked for again. Bounded by entries alone, a
    # first-time grid's previews filled it to ~1 GB on the iPad (512 entries of up to 3 MB, twice over) and kept it,
    # and iOS stopped the app after a Bulk Import (2026-11-22).
    _from_bytes = {}
    _from_bytes_held = 0                # the bytes the entries keep (their surfaces as much again)
    FROM_BYTES_ENTRIES = 512
    FROM_BYTES_HELD = 32 * 1024 * 1024

    @classmethod
    def frombytes(cls, data, size, mode):
        if type(data) is not bytes:
            return Surface.from_pixels(Image.frombytes(mode, size, data))
        key = id(data), tuple(size), mode
        with _CACHE_LOCK:
            kept = cls._from_bytes.get(key)
        if kept is None or kept[0] is not data:
            kept = data, Surface.from_pixels(Image.frombytes(mode, size, data))     # (outside the lock: the slow part)
        with _CACHE_LOCK:
            replaced = cls._from_bytes.pop(key, None)
            if replaced is not None:
                cls._from_bytes_held -= len(replaced[0])
            cls._from_bytes[key] = kept
            cls._from_bytes_held += len(data)
            while len(cls._from_bytes) > cls.FROM_BYTES_ENTRIES or (
                    cls._from_bytes_held > cls.FROM_BYTES_HELD and len(cls._from_bytes) > 1):
                oldest = next(iter(cls._from_bytes))
                cls._from_bytes_held -= len(cls._from_bytes.pop(oldest)[0])
        return kept[1].copy()

    @classmethod
    def release_kept(cls):
        """Let `frombytes`' pictures go (a device short of memory)."""
        with _CACHE_LOCK:
            cls._from_bytes.clear()
            cls._from_bytes_held = 0

    @staticmethod
    def load(source, namehint=''):
        try:
            with Image.open(source) as image:
                plain = image.format == 'JPEG' and image.mode in ('RGB', 'L') and not image.info.get('icc_profile')
                try:
                    plain = plain and image.getexif().get(0x0112, 1) == 1
                except Exception:       # noqa: BLE001 -- (a damaged EXIF block raises a SyntaxError and more: audit FXF-2)
                    plain = False
                result = Surface.from_pixels(image.convert('RGBA'), opaque=plain)
            if plain:
                # The host opens a JPEG as it does a PNG: sent as the file it is, a tenth of the PNG's size and none of its
                # making (4.5 ms a tile; audit speed I-5). One with a colour profile or a turn is the picture as read here.
                if hasattr(source, 'read'):
                    source.seek(0)                          # (where Pillow reads it from)
                    data = source.read()
                else:
                    with open(source, 'rb') as stream:
                        data = stream.read()
                result._node.encoded = base64.b64encode(data).decode('ascii')
            return result
        except (OSError, ValueError) as error:
            raise DrawingError(str(error)) from error

    @staticmethod
    def tobytes(surface, mode):
        return raster(surface.snapshot()).convert(mode).tobytes()

    @staticmethod
    def save(surface, file, namehint=''):
        """pygame's: the surface written to `file` (a path or a stream) in the format its name or `namehint` gives
        (the episode screenshots and picker thumbnails are JPEG files)."""
        name = (namehint or str(getattr(file, 'name', file))).rsplit('.', 1)[-1].lower()
        image = raster(surface.snapshot())
        if name in ('jpg', 'jpeg'):
            image.convert('RGB').save(file, 'JPEG')
        else:
            image.save(file, 'PNG' if name not in ('bmp', 'tga') else name.upper())

    def load_sized_svg(self, source, size):
        # The build renders the project's authored SVG; no game image is bundled.
        return Transform.smoothscale(self.load(self.icon_path), size)


class FrameEncoder:
    """Each frame's graph for the host: only nodes it does not hold yet, and the ones no longer drawn to release.
    The shared app redraws its layers every frame, so a surface drawn the same way as last frame (the same ops over
    the same sources) is a new node with last frame's content: it is sent as last frame's node, and the host does not
    raster it again (an idle menu, every layer but the one a typing line changes)."""
    # Pictures (PNG nodes) the host keeps after a frame stops showing them, up to this many pixels, the least recently
    # shown going first: an animation's frames come round again (the X360 puzzle's gems sent 111 KB of PNG again each
    # time they moved, decoded again on the iPad). About 48 MB of decoded RGBA on the host.
    KEEP_PIXELS = 12_000_000

    def __init__(self):
        self.previous = set()       # what the host holds: this frame's nodes and the pictures kept
        self.drawn = {}             # an op node's drawing (size, ops with its sources' identifiers) -> its identifier
        self.kept = OrderedDict()   # pictures not shown in the last frame -> their pixels, least recently shown first
        self.pictures = {}          # every picture the host holds -> its pixels
        self.dropped = set()        # pictures `release_kept` let go: the next frame tells the host
        self.token = object()

    def release_kept(self):
        """Let the pictures go that no frame shows now (a device short of memory); one shown again is sent again."""
        self.dropped.update(self.kept)
        self.previous -= set(self.kept)
        for identifier in self.kept:
            self.pictures.pop(identifier, None)
        self.kept.clear()

    def encode(self, surface):
        nodes, visited, drawn, same = [], set(), {}, {}
        token = self.token                  # (this encoder's own: what another sent says nothing of this host)

        def visit(node):
            """(this node's identifier for the host, every identifier it draws from, itself included)."""
            if node.identifier in same:
                return same[node.identifier]
            # A node the host still holds with everything it draws from (the same Python object: a layer left as it
            # was) is not gone through again: building its key, a repr of its ops, each frame cost the choice screen
            # 30 ms on a PC (about 100 on the iPad).
            known = node.__dict__.get('_encoded')
            if known is not None and known[0] is token and known[2] <= self.previous:
                _token, identifier, ids, key = known
                if key is not None:
                    drawn[key] = identifier
                visited.update(ids)
                same[node.identifier] = identifier, ids
                return identifier, ids
            if node.pixels is not None:
                identifier, record, key, ids = node.identifier, None, None, {node.identifier}
                self.pictures[identifier] = node.size[0] * node.size[1]
            else:
                ids, ops = set(), []
                for op in node.ops:
                    if 'source' in op:
                        source, below = visit(op['source'])
                        ids |= below
                        op = dict(op, source=source)
                    ops.append(op)
                key = repr((node.size, ops))
                identifier = drawn.get(key) or self.drawn.get(key) or node.identifier
                drawn[key] = identifier
                record = dict(id=identifier, size=node.size, ops=ops)
                ids.add(identifier)
            ids = frozenset(ids)
            same[node.identifier] = identifier, ids
            node._encoded = token, identifier, ids, key
            if identifier not in visited:
                visited.add(identifier)
                if identifier not in self.previous:
                    nodes.append(record if record is not None else node.record())
            return identifier, ids

        root = visit(surface.snapshot())[0]
        for identifier in [identifier for identifier in self.kept if identifier in visited]:
            del self.kept[identifier]           # (shown again: no longer only kept)
        released, self.dropped = sorted(self.dropped - visited), set()
        for identifier in sorted(self.previous - visited):
            if identifier in self.pictures and identifier not in self.kept:
                self.kept[identifier] = self.pictures[identifier]
            elif identifier not in self.kept:
                released.append(identifier)
        held = sum(self.kept.values())
        while held > self.KEEP_PIXELS:
            identifier, pixels = self.kept.popitem(last=False)
            held -= pixels
            released.append(identifier)
            del self.pictures[identifier]
        self.previous, self.drawn = visited | set(self.kept), drawn
        return dict(root=root, nodes=nodes, release=sorted(released))


class PlatformFont:
    """pygame's Font on CoreText: `face` is a PostScript name (a system face, or one `Fonts` registered from a file's
    bytes), None for the system face."""
    def __init__(self, bridge, face, size):
        self.bridge, self.face, self.points = bridge, face, max(1, round(size * .75)) if face is None else size

    @lru_cache(maxsize=512)
    def _measure(self, text):
        return self.bridge(dict(operation='text', face=self.face, size=self.points, text=text, measure=True))

    def size(self, text):
        result = self._measure(text)
        return result['width'], result['height']

    def get_linesize(self):
        return self._measure('Mg')['height']

    get_height = get_linesize

    def get_ascent(self):
        return self._measure('Mg')['ascent']

    def get_descent(self):
        return -self._measure('Mg')['descent']

    def cap_height(self):
        """CoreText's cap height in pixels, unrounded (not pygame's: vector_text reads it for a system face)."""
        return self._measure('Mg')['cap']

    def descender(self):
        """CoreText's descent in pixels, unrounded (as `cap_height`)."""
        return self._measure('Mg')['descender']

    @lru_cache(maxsize=512)
    def _glyphs(self, text):
        return tuple(tuple(values) for values in
                     self.bridge(dict(operation='glyphs', face=self.face, size=self.points, text=text))['glyphs'])

    def metrics(self, text):
        """pygame's: (min x, max x, min y, max y, advance) per character, y up from the baseline."""
        return list(self._glyphs(text))

    def render(self, text, antialias, color):
        """A surface of its own each time, as pygame's: a caller that dims it (`set_alpha`) dimmed those words for good."""
        return self._render(text, antialias, color).copy()

    @lru_cache(maxsize=128)
    def _render(self, text, antialias, color):
        # SDL_ttf starts the image at the first character's leftmost ink; CoreText draws at the pen, so a negative left
        # bearing moves the pen in by as much (vector_text steps back by that bearing, as on desktop).
        left = -min(0, self._glyphs(text[:1])[0][0]) if text else 0
        result = self.bridge(dict(operation='text', face=self.face, size=self.points, text=text, color=rgba(color),
                                  left=left))
        return ImageAPI.load(BytesIO(base64.b64decode(result['png'])))

    def stroked(self, text, layers):
        """vector_text's fill-and-stroke glyph on CoreText (`layers`: (width in pixels, colour, filled), drawn in order;
        a width strokes with mitered joins): (surface, left, top) from the pen on the baseline, y down."""
        surface, left, top = self._stroked(text, layers)
        return surface.copy(), left, top

    @lru_cache(maxsize=512)
    def _stroked(self, text, layers):
        result = self.bridge(dict(operation='stroked', face=self.face, size=self.points, text=text,
                                  layers=[dict(width=width, color=rgba(color), fill=fill) for width, color, fill in layers]))
        return ImageAPI.load(BytesIO(base64.b64decode(result['png']))), result['left'], result['top']


class Fonts:
    """pygame's font module for the HD screens: system faces by family name (`match_font` returns the iOS PostScript
    name), and fonts from a file or bytes (the HD app's Pajama Hip, a library's `fonts/` folder) registered with
    CoreText once and then used by name."""
    # Family -> (regular, bold, italic, bold italic) of the faces iOS ships.
    FACES = {'arialroundedmtbold': ('ArialRoundedMTBold',) * 4, 'arialrounded': ('ArialRoundedMTBold',) * 4,
             'arial': ('ArialMT', 'Arial-BoldMT', 'Arial-ItalicMT', 'Arial-BoldItalicMT'),
             'arialbold': ('Arial-BoldMT', 'Arial-BoldMT', 'Arial-BoldItalicMT', 'Arial-BoldItalicMT'),
             'trebuchetms': ('TrebuchetMS', 'TrebuchetMS-Bold', 'TrebuchetMS-Italic', 'Trebuchet-BoldItalic'),
             'trebuchet': ('TrebuchetMS', 'TrebuchetMS-Bold', 'TrebuchetMS-Italic', 'Trebuchet-BoldItalic'),
             'verdana': ('Verdana', 'Verdana-Bold', 'Verdana-Italic', 'Verdana-BoldItalic'),
             'helveticaneue': ('HelveticaNeue', 'HelveticaNeue-Bold', 'HelveticaNeue-Italic',
                               'HelveticaNeue-BoldItalic'),
             'helvetica': ('Helvetica', 'Helvetica-Bold', 'Helvetica-Oblique', 'Helvetica-BoldOblique')}

    def __init__(self, bridge):
        self.bridge = bridge
        self.registered = {}            # sha256 of the bytes -> the PostScript name the host gave them

    @staticmethod
    def init():
        pass

    @staticmethod
    def get_init():
        return True

    def match_font(self, family, bold=False, italic=False):
        faces = self.FACES.get(family.replace(' ', '').lower())
        return None if faces is None else faces[bool(bold) + 2 * bool(italic)]

    def Font(self, source, size):
        if hasattr(source, 'read'):
            source = self.register(source.read())
        elif isinstance(source, str) and os.path.isfile(source):
            with open(source, 'rb') as stream:
                source = self.register(stream.read())
        return PlatformFont(self.bridge, source, size)

    FALLBACK_FACE = 'Helvetica'

    def register(self, data):
        """The PostScript name the host registered a font file's bytes under. A file the host cannot take is logged
        and drawn in a system face instead (FALLBACK_FACE): a supplied font must never stop the runtime."""
        key = sha256(data).hexdigest()
        if key not in self.registered:
            try:
                result = self.bridge(dict(operation='register', data=base64.b64encode(data).decode('ascii')))
                self.registered[key] = result['face'] or self.FALLBACK_FACE
            except Exception as error:
                import logging
                logging.warning('A supplied font could not be registered (%s); drawing it in %s',
                                error, self.FALLBACK_FACE)
                self.registered[key] = self.FALLBACK_FACE
        return self.registered[key]


class Music:
    def __init__(self, owner, channel='music'):
        self.owner, self.channel = owner, channel
        self.paused = False
        self.sound = None               # the EffectSound an effect channel plays (pygame's Channel.get_sound)

    def get_sound(self):
        return self.sound

    def command(self, action, **details):
        if self.channel.startswith('effect:'):
            self.owner.commands.append(dict(kind=f'music_{action}', track=self.channel, **details))
        else:
            self.owner.commands.append(dict(kind=f'{self.channel}_{action}', **details))

    def load(self, stream):
        self.command('load', data=base64.b64encode(stream.read()).decode('ascii'))

    def play(self, loops=0, *, start=0):
        self.command('play', loops=loops, start=start)
        self.paused = False
        self.owner.playing[self.channel] = True
        self.owner.positions[self.channel] = int(start * 1000)

    def queue(self, stream, loops=0):
        """pygame's queue: `stream` plays, repeating `loops` times, when the playing music ends (a translated pack's
        intro running into its loop, MusicStream); the host swaps it in."""
        self.command('queue', data=base64.b64encode(stream.read()).decode('ascii'), loops=loops)

    def set_loops(self, loops):
        self.command('loops', loops=loops)

    def position_ms(self):
        return self.owner.positions.get(self.channel, 0)

    def stop(self):
        self.command('stop')
        self.paused = False
        self.owner.playing.pop(self.channel, None)
        self.owner.positions.pop(self.channel, None)

    def set_volume(self, volume):
        self.command('volume', volume=volume)

    def get_busy(self):
        return self.owner.playing.get(self.channel, False) or (self.paused and self.channel.startswith('effect:'))

    def pause(self):
        if not self.paused and self.get_busy():
            self.command('pause')
            self.paused = True

    def unpause(self):
        if self.paused:
            self.command('resume')
            self.paused = False
            self.owner.playing[self.channel] = True


class EffectSound:
    """pygame's Sound for the HD screens (interface clicks, the pause menu's song, script sounds): each play is one of
    the host's effect channels, at this sound's volume."""
    def __init__(self, mixer, data):
        self.mixer, self.data = mixer, data
        self.volume = 1.0
        self.channels = []
        mixer.sound_ids += 1
        self.ident = mixer.sound_ids            # the host's copy of `data` (Mixer.effect)

    def set_volume(self, volume):
        self.volume = volume
        for channel in self.channels:
            if channel.get_busy():
                channel.set_volume(volume)

    def get_volume(self):
        return self.volume

    def play(self):
        channel = self.mixer.effect(self)
        self.channels = [playing for playing in self.channels if playing.get_busy()] + [channel]
        return channel

    def stop(self):
        for channel in self.channels:
            channel.stop()
        self.channels = []

    def get_num_channels(self):
        return sum(1 for channel in self.channels if channel.get_busy())

    length = 0.0

    def get_length(self):
        return self.length


def _sound_length(raw):
    """Seconds of a sound, for desktop's cache of short effects (which keeps sounds under 5 s): a WAV's own, or the
    bytes at 128 kbit/s for the compressed ones (only the threshold reads it)."""
    if raw[:4] == b'RIFF' and raw[8:12] == b'WAVE':
        import wave
        try:
            with wave.open(BytesIO(raw)) as reader:
                return reader.getnframes() / float(reader.getframerate() or 1)
        except (wave.Error, EOFError):
            pass
    return len(raw) / 16000.0


class Mixer:
    def __init__(self):
        self.commands = []
        self.playing = {}
        self.positions = {}
        self.music = Music(self)
        self.menu_music = Music(self, 'menu')
        self.sound_serial = 0
        self.effects = []               # the effect channels EffectSound.play started, oldest first
        self.sound_ids = 0              # EffectSound.ident's last
        self.held = OrderedDict()       # the sounds' data the host holds (`sound_data`), least recently played first

    def init(self):
        pass  # AVAudioSession is owned by the native host.

    def get_init(self):
        return True

    def stop(self):
        self.commands.append(dict(kind='sounds_stop'))
        for channel in self.effects:
            channel.stop()
        self.effects = []

    def Sound(self, *, file):
        raw = file.read()
        sound = EffectSound(self, base64.b64encode(raw).decode('ascii'))
        sound.length = _sound_length(raw)
        return sound

    # Sounds whose data the host keeps (the player keeps 32 decoded per episode: Desktop.SOUNDS_KEPT, and the menus').
    HELD_SOUNDS = 64

    def effect(self, sound):
        # A sound's data goes to the host once and each play names it: sent with every play, the X360 puzzle's drag
        # sound (12 KB) made each of its frames 39 ms on the iPad with the host's player setup (2026-11-18).
        if sound.ident in self.held:
            self.held.move_to_end(sound.ident)
        else:
            self.commands.append(dict(kind='sound_data', id=sound.ident, data=sound.data))
            self.held[sound.ident] = True
            while len(self.held) > self.HELD_SOUNDS:
                self.commands.append(dict(kind='sound_forget', id=self.held.popitem(last=False)[0]))
        self.sound_serial += 1
        channel = Music(self, f'effect:{self.sound_serial}')
        channel.sound = sound
        channel.command('load', sound=sound.ident)
        channel.set_volume(sound.volume)
        channel.play()
        self.effects = [playing for playing in self.effects if playing.get_busy()] + [channel]
        return channel

    def get_num_channels(self):
        self.effects = [playing for playing in self.effects if playing.get_busy()]
        return len(self.effects)

    def Channel(self, index):
        return self.effects[index]

    def play_sound(self, stream, start_ms=0):
        self.sound_serial += 1
        sound = Music(self, f'effect:{self.sound_serial}')
        sound.load(stream)
        sound.play(start=start_ms / 1000)
        return sound


class Backend:
    error, Rect, FRect, Surface = DrawingError, Rect, FRect, Surface
    SRCALPHA, BLEND_RGBA_MULT, RESIZABLE = SRCALPHA, BLEND_RGBA_MULT, RESIZABLE
    BLEND_RGBA_MIN, BLEND_RGBA_MAX, BLEND_RGB_ADD, BLEND_RGB_MULT = BLEND_RGBA_MIN, BLEND_RGBA_MAX, BLEND_RGB_ADD, BLEND_RGB_MULT
    BLEND_RGBA_ADD, BLEND_PREMULTIPLIED = BLEND_RGBA_ADD, BLEND_PREMULTIPLIED
    # Event values are private to this host. Keyboard digit ordering is used by
    # the shared accessibility/shortcut path, so keep ASCII digits contiguous.
    QUIT, WINDOWFOCUSLOST, WINDOWFOCUSGAINED, DROPBEGIN, DROPFILE, DROPCOMPLETE = range(1, 7)
    KEYDOWN, TEXTINPUT, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, MOUSEWHEEL = range(7, 13)
    K_1, K_5, K_9 = 49, 53, 57
    K_BACKSPACE, K_RETURN, K_ESCAPE, K_SPACE, K_TAB = 8, 13, 27, 32, 9
    K_UP, K_DOWN, K_PAGEUP, K_PAGEDOWN, K_F5, K_F9 = range(256, 262)
    # Keys the HD menus also read; the host sends only Return, Backspace and Escape (ios.Host._event).
    K_LEFT, K_RIGHT, K_KP_ENTER = range(262, 265)
    # (the desktop's full-screen key, Alt+Enter or F11, and the controllers' blanks: the shared code reads them on every
    # key; without them a key in name entry stopped the iPad, 'Backend' object has no attribute 'K_F11', 2026-12-02)
    K_F11 = 265
    K_UNKNOWN = 0
    K_i = 105
    KMOD_SHIFT, KMOD_ALT, KMOD_NONE = 3, 768, 0
    # Events and keys the shared code names though this host never sends them (a keyboard's letters, the keypad, key
    # releases, fingers: desktop and Android input): defined so the code loads and compares, distinct from the rest.
    KEYUP, FINGERDOWN, FINGERUP, FINGERMOTION = range(13, 17)
    locals().update({f'K_{d}': 48 + d for d in range(10)})        # (as K_1, K_5, K_9 above)
    locals().update({f'K_{chr(c)}': c for c in range(ord('a'), ord('z') + 1)})
    locals().update({f'K_KP{d}': 1000 + d for d in range(10)})

    def __init__(self, bridge, icon_path):
        self.bridge = bridge
        self.ticks = 0
        self.keyboard = False
        self.vibration_available = False
        self.vibrations = 0
        self.pointer = (-1, -1)
        self.window = None
        self.image = ImageAPI(icon_path)
        self.draw, self.transform = Draw(), Transform()
        self.mixer = Mixer()
        self.font = Fonts(bridge)
        self.time = SimpleNamespace(get_ticks=lambda: self.ticks)
        self.mouse = SimpleNamespace(get_pos=lambda: self.pointer)
        self.key = SimpleNamespace(start_text_input=lambda: self._keyboard(True),
                                   stop_text_input=lambda: self._keyboard(False), set_text_input_rect=lambda rect: None,
                                   get_mods=lambda: 0)
        self.display = SimpleNamespace(init=lambda: None, set_mode=self._window, flip=lambda: None,
                                       set_icon=lambda icon: None, set_caption=lambda caption: None,
                                       get_surface=lambda: self.window)
        # Events made by the app itself (the test channel's taps, drags and keys), as the host's own are
        # (ios.Host._event); a posted one is handled at the next frame (ios.Host.request, take_posted).
        self.posted = []
        self.event = SimpleNamespace(Event=lambda kind, attributes=None, **more: SimpleNamespace(
            type=kind, **(attributes or {}), **more), post=self.posted.append)

    def take_posted(self):
        posted = list(self.posted)
        self.posted.clear()             # (the same list: `event.post` is its append)
        return posted

    def _keyboard(self, enabled):
        self.keyboard = enabled

    def vibrate(self):
        self.vibrations += 1

    def _window(self, size, flags=0):
        self.window = Surface(size)
        return self.window

    def quit(self):
        for channel in tuple(self.mixer.playing):
            if channel.startswith('effect:'):
                Music(self.mixer, channel).stop()
        self.mixer.music.stop()
        self.mixer.menu_music.stop()
        self.mixer.stop()
        self.keyboard = False
