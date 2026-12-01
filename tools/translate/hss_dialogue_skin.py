"""High School Story's Story UI skin (HSS_HU_PLAN.md H4d; owner, 2026-11-30: look B, the ring for every portrait), cut from
the game's own art in its APK folder: the cream dialogue box (`dialog_background`, HSS's DialogBackground9Slice) for the
speaker and narration boxes, the green `button_generic03` as Continue, and its Freshman varsity face for names, maroon with
a white edge as its bitmap `freshman_title_18_font` draws them. The ring and its disc are new, drawn in the box's colours.
The name sits on the box's top edge at its left end (`tab.align`), over a tab with no picture of its own, as HSS's names
straddle its box.

The spec is the Claire Hart skin's format (ch_dialogue_skin.py, docs/ADDONS.md "Skins"); the HSS add-on carries it.

    build(apk) -> {resource: bytes}
"""
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

SPEC = 29100
SPEAKER, TAB, NARRATOR, RING, DISC, PILL, PILL_PRESSED, SLOT = range(29101, 29109)
NAME_FACE = 29190                       # Freshman.ttf
FONT_PREFIX = 'HSSFreshman'
DENSITY = 4                             # stored pixels a layout unit
# HSS's -hd art is 2 pixels a point; its 340-point box is SHS HD's about 278-unit one: 0.41 units an art pixel.
UNITS_PER_ART_PIXEL = 278 / 680
BOX_SLICE = 18                          # dialog_background's corners (art pixels)
TEXT = (0, 0, 0)                        # script_dialog.ccb's text labels
NAME = (122, 26, 34)                    # Freshman's maroon (freshman_title_18_font's fill)
EMPHASIS = NAME
NAME_STROKE = 0.16                      # the white edge, of the face's size (SHS HD's Pajama Hip: 8 at 52)
BOX_EDGE, BOX_FILL, DISC_FILL = (200, 191, 157), (238, 232, 203), (236, 224, 196)
PILL_SIZE = (64, 28)                    # units: button_generic03's 77 x 34 points, as HSS's box is to SHS's
TAB_SIZE = (64, 112)                    # stored pixels: an empty tab 28 units tall, the box's edge through its middle


def png(image):
    out = io.BytesIO()
    image.convert('RGBA').save(out, 'PNG', optimize=True)
    return out.getvalue()


def scaled(image, factor):
    return image.resize((max(1, round(image.width * factor)), max(1, round(image.height * factor))), Image.LANCZOS)


def ring_pictures():
    """The ring (128 units across) and its disc (105) in the box's colours: its tan edge, then the cream."""
    k = DENSITY * 4                                     # drawn 4x over, then reduced: smooth edges
    size = 128 * k
    ring = Image.new('RGBA', (size, size))
    draw = ImageDraw.Draw(ring)
    c = size / 2
    for radius, colour in ((64.0, BOX_EDGE), (60.5, BOX_FILL)):
        r = radius * k
        draw.ellipse((c - r, c - r, c + r, c + r), fill=colour + (255,))
    hole = 52.0 * k
    draw.ellipse((c - hole, c - hole, c + hole, c + hole), fill=(0, 0, 0, 0))
    ring = ring.resize((128 * DENSITY, 128 * DENSITY), Image.LANCZOS)
    size = 105 * k
    disc = Image.new('RGBA', (size, size))
    ImageDraw.Draw(disc).ellipse((0, 0, size - 1, size - 1), fill=DISC_FILL + (255,))
    return ring, disc.resize((105 * DENSITY, 105 * DENSITY), Image.LANCZOS)


def interface(apk):
    """{frame key: picture} of the game's interface atlas."""
    import hss_art
    lib = next(p for p in (Path(apk) / 'lib/armeabi-v7a/libHSS.so', Path(apk) / 'lib/armeabi/libHSS.so') if p.exists())
    return hss_art.Rig(Path(apk) / 'assets', lib).atlas('interface.png')


def build(apk):
    """The skin's resources from the game's extracted APK folder."""
    assets = Path(apk) / 'assets'
    factor = UNITS_PER_ART_PIXEL * DENSITY
    box = scaled(Image.open(assets / 'dialog_background-hd.png').convert('RGBA'), factor)
    cut = round(BOX_SLICE * factor)
    button = interface(apk)['button_generic03.png']
    button = button.crop(button.getbbox())
    pressed = ImageEnhance.Brightness(button).enhance(0.82)
    ring, disc = ring_pictures()
    spec = {
        # (the name's face draws its own maroon and edge: the colour the layout tints it by stays white)
        'version': 1, 'density': DENSITY, 'text': list(TEXT), 'emphasis': list(EMPHASIS), 'name_colour': [255, 255, 255],
        'name_upper': True, 'fonts': {'bold': NAME_FACE},
        'outlines': {'bold': {'fill': list(NAME), 'stroke': NAME_STROKE}},
        'font_names': {'body': 'ArialRoundedMTBold16', 'narration': 'ArialRoundedMTBold16',
                       'name': f'{FONT_PREFIX}Bold18', 'pill': 'ArialRoundedMTBold11'},
        # (room under the text for the button, which sits on the box's bottom edge)
        'speaker': {'picture': SPEAKER, 'slice': [cut] * 4, 'outset': [10, 10, 10, 16]},
        'narrator': {'picture': NARRATOR, 'slice': [cut] * 4, 'outset': [10, 10, 10, 20]},
        # (the name's band a little below the edge: its ink's middle on the box's visible top)
        'tab': {'picture': TAB, 'size': list(TAB_SIZE), 'caps': [16, 16], 'base': TAB_SIZE[1] // 2,
                'name': [24, TAB_SIZE[1]], 'inset': 8, 'align': 'start'},
        'ring': RING, 'disc': DISC, 'pill': [PILL, PILL_PRESSED], 'slot': SLOT,
        'pill_label': 'CONTINUE', 'pill_text': [255, 255, 255], 'pill_size': list(PILL_SIZE),
    }
    return {SPEC: json.dumps(spec, separators=(',', ':')).encode(), SPEAKER: png(box), NARRATOR: png(box),
            TAB: png(Image.new('RGBA', TAB_SIZE)), RING: png(ring), DISC: png(disc), PILL: png(button),
            PILL_PRESSED: png(pressed), SLOT: png(box), NAME_FACE: (assets / 'Freshman.ttf').read_bytes()}


MANIFEST_SKIN = {'key': 'hss', 'name': 'High School Story', 'spec': SPEC, 'font_prefix': FONT_PREFIX}
