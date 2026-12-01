"""shshd-runtime: an add-on's Story UI skin, made in the Creator (CREATOR_ADDON_MAKER_PLAN.md stage 6; docs/ADDONS.md
"Skins"). The skin is a spec (29100) naming the add-on's pictures, the way Claire Hart's and User Test's are: the speaker and
narrator boxes (cut into corners and stretched), the name tab, the portrait ring and its disc, the story object's slot, the
Continue pill, the colours and fonts, and optionally `ui` pieces for CoD's other screens.

`starter_skin` draws a plain set in the maker's colours (each a picture of the add-on, to replace with the maker's own
art) and writes a spec for it on CoD's own fonts, so a skin works from the first click. `problems` says what a spec lacks.
"""
import io
import json
import re

from PIL import Image, ImageDraw

SKIN_SPEC = 29100
DENSITY = 4
# What the dialogue reads (desktop_dialogue.py: skin_box, draw_skin_tab, the ring, disc, slot and pill)
NEEDED = ('density', 'speaker', 'narrator', 'tab', 'ring', 'disc', 'slot', 'pill')
BOX_FIELDS = ('picture', 'slice', 'outset')
TAB_FIELDS = ('picture', 'size', 'caps', 'base', 'name', 'inset')
# CoD's own faces, at the sizes its font table has (ios_fonts.render_font), so a skin needs no font of its own; a skin with
# its own sets font_prefix in the manifest and names its sizes after it (USERTEST15, USERTESTItalic15).
OWN_FACES = re.compile(r'(ArialRoundedMTBold|ArialMT|TrebuchetMS_Bold|TrebuchetMS_Italic)(11|14|15|16|20|22|28|30)')
STARTER_FONTS = {'body': 'ArialRoundedMTBold15', 'narration': 'TrebuchetMS_Italic15', 'name': 'ArialRoundedMTBold16',
                 'pill': 'ArialRoundedMTBold11'}
PREFIXED = re.compile(r'(Bold)?(Italic)?[0-9]+(\.[0-9]+)?')     # what follows a prefix (vector_text.SKIN_SIZE)


def _png(picture):
    out = io.BytesIO()
    picture.save(out, 'PNG', optimize=True)
    return out.getvalue()


def _rounded(size, radius, fill, border, width):
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    ImageDraw.Draw(picture).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=tuple(fill) + (255,),
                                              outline=tuple(border) + (255,), width=width)
    return picture


def _shade(colour, amount):
    return tuple(max(0, min(255, round(c * amount))) for c in colour)


def starter_pieces(box, border, accent):
    """{name: PNG bytes} of a plain skin: rounded boxes in `box` edged in `border`, the tab and pill in `accent`, a ring in
    `border` round a disc of `box`."""
    narrator = tuple(round(c * 0.9 + 255 * 0.1) for c in box)
    ring = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ring)
    draw.ellipse((6, 6, 505, 505), outline=tuple(border) + (255,), width=34)
    draw.ellipse((40, 40, 471, 471), outline=tuple(_shade(border, 1.5)) + (255,), width=6)
    disc = Image.new('RGBA', (420, 420), (0, 0, 0, 0))
    ImageDraw.Draw(disc).ellipse((0, 0, 419, 419), fill=tuple(_shade(box, 0.92)) + (255,))
    slot = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    ImageDraw.Draw(slot).rounded_rectangle((8, 8, 503, 503), radius=48, fill=tuple(box) + (255,),
                                           outline=tuple(border) + (255,), width=24)
    return {
        'speaker': _png(_rounded((96, 96), 22, box, border, 6)),
        'narrator': _png(_rounded((96, 96), 22, narrator, border, 6)),
        'tab': _png(_rounded((144, 116), 30, accent, _shade(accent, 0.6), 5)),
        'ring': _png(ring),
        'disc': _png(disc),
        'slot': _png(slot),
        'pill': _png(_rounded((99, 43), 21, accent, _shade(accent, 0.6), 3)),
        'pill_pressed': _png(_rounded((99, 43), 21, _shade(accent, 0.8), _shade(accent, 0.5), 3)),
    }


def starter_spec(numbers, text=(40, 32, 24), name=(0, 0, 0), pill_text=(255, 255, 255)):
    """A skin spec over the starter pieces (numbers: {piece: resource})."""
    box = lambda n: {'picture': n, 'slice': [30, 30, 30, 30], 'outset': [8, 8, 8, 10]}
    return {'version': 1, 'density': DENSITY, 'text': list(text), 'emphasis': [8, 48, 184], 'name_colour': list(name),
            'font_names': dict(STARTER_FONTS),
            'speaker': box(numbers['speaker']), 'narrator': box(numbers['narrator']),
            'tab': {'picture': numbers['tab'], 'size': [144, 116], 'caps': [36, 36], 'base': 72, 'name': [12, 88],
                    'inset': 80},           # (room past the name: CoD's ring covers the tab's end)
            'ring': numbers['ring'], 'disc': numbers['disc'], 'slot': numbers['slot'],
            'pill': [numbers['pill'], numbers['pill_pressed']], 'pill_label': 'Continue', 'pill_text': list(pill_text)}


def pictures_of(spec):
    """[(where, resource)] of every picture a skin spec names (its `ui` pieces too)."""
    out = []

    def walk(value, where):
        if isinstance(value, dict):
            for key, inner in value.items():
                if key in ('picture', 'ring', 'disc', 'slot', 'back', 'fill', 'on', 'off', 'pill_lit', 'dial', 'hand'):
                    if type(inner) is int:
                        out.append((f'{where}.{key}'.strip('.'), inner))
                        continue
                if key in ('pill', 'close') and isinstance(inner, list):      # (the dialogue's pill, and `ui`'s own)
                    out.extend((f'{where}.{key}[{n}]'.strip('.'), v) for n, v in enumerate(inner) if type(v) is int)
                    continue
                if key in ('fonts',) and isinstance(inner, dict):
                    out.extend((f'{where}.fonts.{k}'.strip('.'), v) for k, v in inner.items() if type(v) is int)
                    continue
                walk(inner, f'{where}.{key}')
    walk(spec, '')
    return out


def problems(spec, held, prefix=None):
    """What a skin spec lacks for the dialogue, the pictures it names that the add-on doesn't hold (`held`), and font
    names the player has no face for (CoD's own at their sizes, or the skin's own after its `prefix`)."""
    out = []
    if not isinstance(spec, dict) or spec.get('version') != 1:
        return ['the skin spec needs "version": 1']
    for key in NEEDED:
        if key not in spec:
            out.append(f'the skin has no {key}')
    for which in ('speaker', 'narrator'):
        part = spec.get(which)
        if isinstance(part, dict):
            for field in BOX_FIELDS:
                if field not in part:
                    out.append(f'the skin\'s {which} box has no {field}')
            if any(not isinstance(part.get(f), list) or len(part.get(f)) != 4 for f in ('slice', 'outset') if f in part):
                out.append(f'the skin\'s {which} box: slice and outset are four numbers (left, top, right, bottom)')
    tab = spec.get('tab')
    if isinstance(tab, dict):
        out.extend(f'the skin\'s tab has no {field}' for field in TAB_FIELDS if field not in tab)
    pill = spec.get('pill')
    if 'pill' in spec and (not isinstance(pill, list) or len(pill) != 2):
        out.append('the skin\'s pill is two pictures: idle and pressed')
    for where, number in pictures_of(spec):
        if number not in held:
            out.append(f'the skin\'s {where} names resource {number}, which the add-on doesn\'t hold')
    for key, name in (spec.get('font_names') or {}).items():
        own = bool(prefix) and isinstance(name, str) and name.startswith(prefix) and PREFIXED.fullmatch(name[len(prefix):])
        if not own and not (isinstance(name, str) and OWN_FACES.fullmatch(name)):
            out.append(f'the skin\'s {key} face {name!r} isn\'t one the player has: CoD\'s ArialRoundedMTBold, ArialMT, '
                       f'TrebuchetMS_Bold or TrebuchetMS_Italic at 11, 14, 15, 16, 20, 22, 28 or 30, or '
                       f'{prefix or "the font prefix"} and a size for the skin\'s own fonts')
    return out


def _sliced(picture, size, cut, k):
    """`picture` stretched to `size`, its corners (`cut`, its own pixels) kept at `k` of their size."""
    w, h = picture.size
    ends = [max(1, round(n * k)) for n in cut]
    width, height = size
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    if ends[0] + ends[2] >= width or ends[1] + ends[3] >= height:
        return picture.resize(size)
    columns = ((0, cut[0], 0, ends[0]), (cut[0], w - cut[2], ends[0], width - ends[2]), (w - cut[2], w, width - ends[2], width))
    rows = ((0, cut[1], 0, ends[1]), (cut[1], h - cut[3], ends[1], height - ends[3]), (h - cut[3], h, height - ends[3], height))
    for sx0, sx1, dx0, dx1 in columns:
        for sy0, sy1, dy0, dy1 in rows:
            if sx1 > sx0 and sy1 > sy0 and dx1 > dx0 and dy1 > dy0:
                out.alpha_composite(picture.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0)), (dx0, dy0))
    return out


def mock(spec, read_picture, scale=2.0):
    """A PNG of a line in the skin, roughly as the dialogue lays it out (the box at `scale` pixels a layout unit, its name
    tab, the ring and disc, the Continue pill), for the Creator's Skin page; the player's own drawing is Try in player."""
    from PIL import ImageFont
    k = scale / spec.get('density', DENSITY)
    canvas = Image.new('RGBA', (round(300 * scale), round(130 * scale)), (60, 70, 80, 255))
    draw = ImageDraw.Draw(canvas)

    def picture(number):
        try:
            return Image.open(io.BytesIO(read_picture(number))).convert('RGBA')
        except Exception:
            return None
    box = spec.get('speaker') or {}
    source = picture(box.get('picture'))
    left, top = 12 * scale, 30 * scale
    width, height = 200 * scale, 70 * scale
    if source is not None:
        out = box.get('outset', [0, 0, 0, 0])
        size = (round(width + (out[0] + out[2]) * scale), round(height + (out[1] + out[3]) * scale))
        canvas.alpha_composite(_sliced(source, size, box.get('slice', [0, 0, 0, 0]), k),
                               (round(left - out[0] * scale), round(top - out[1] * scale)))
    tab = spec.get('tab') or {}
    source = picture(tab.get('picture'))
    if source is not None and tab.get('size'):
        th = round(tab['size'][1] / tab['size'][1] * 24 * scale)
        tw = round(80 * scale)
        caps = tab.get('caps', [0, 0])
        factor = th / source.height
        piece = Image.new('RGBA', (tw, th), (0, 0, 0, 0))
        parts = ((0, caps[0], 0, round(caps[0] * factor)),
                 (caps[0], source.width - caps[1], round(caps[0] * factor), tw - round(caps[1] * factor)),
                 (source.width - caps[1], source.width, tw - round(caps[1] * factor), tw))
        for sx0, sx1, dx0, dx1 in parts:
            if sx1 > sx0 and dx1 > dx0:
                piece.alpha_composite(source.crop((sx0, 0, sx1, source.height)).resize((dx1 - dx0, th)), (dx0, 0))
        canvas.alpha_composite(piece, (round(left + 10 * scale), round(top - th * tab.get('base', th) / max(1, tab['size'][1]))))
        draw.text((left + 22 * scale, top - th * 0.62), 'Name', fill=tuple(spec.get('name_colour', (0, 0, 0))),
                  font=ImageFont.load_default(size=round(9 * scale)))
    draw.text((left + 10 * scale, top + 14 * scale), 'A line in the skin, as long as a line\nmay be, its words wrapped.',
              fill=tuple(spec.get('text', (0, 0, 0))), font=ImageFont.load_default(size=round(8 * scale)))
    for key, size, at in (('disc', 0.82, (240, 48)), ('ring', 1.0, (240, 48))):
        source = picture(spec.get(key))
        if source is not None:
            d = round(56 * scale * size)
            canvas.alpha_composite(source.resize((d, d)), (round(at[0] * scale - d / 2), round(at[1] * scale - d / 2)))
    pill = spec.get('pill') or [None]
    source = picture(pill[0])
    if source is not None:
        pw, ph = round(60 * scale), round(18 * scale)
        canvas.alpha_composite(source.resize((pw, ph)), (round(left + width - pw + 6 * scale), round(top + height - ph / 2)))
        draw.text((left + width - pw + 14 * scale, top + height - ph / 2 + 4 * scale), spec.get('pill_label', 'Continue'),
                  fill=tuple(spec.get('pill_text', (255, 255, 255))), font=ImageFont.load_default(size=round(7 * scale)))
    return _png(canvas)


def read(data):
    try:
        spec = json.loads(data)
    except ValueError as error:
        raise ValueError(f'not a skin spec: {error}') from error
    if not isinstance(spec, dict):
        raise ValueError('a skin spec is a JSON object')
    return spec
