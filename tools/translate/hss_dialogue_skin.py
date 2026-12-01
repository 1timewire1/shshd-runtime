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
# Units: HSS's NEXT button as it shows (owner's photo, 2026-11-30: about 97 x 36 points), as HSS's box is to SHS's. Its
# label is baked into the art (`next_label`): HSS's own bitmap Arial Black (arial_black_study_12_font), white with a thin
# dark edge, which no face the player has draws.
PILL_SIZE = (78, 30)
PILL_LABEL, PILL_LABEL_HEIGHT, PILL_LABEL_WIDTH = 'NEXT', 0.4, 0.9     # (its caps a share of the button's height; x scale)


def bitmap_text(assets, name, text):
    """`text` in one of the game's BMFont pictures (white with its baked edge), at the font's own size."""
    fields = lambda line: dict(p.split('=', 1) for p in line.split()[1:] if '=' in p)     # noqa: E731
    chars, page, height = {}, None, 0
    for line in (assets / name).read_text(encoding='utf-8').splitlines():
        if line.startswith('common '):
            height = int(fields(line)['lineHeight'])
        elif line.startswith('page '):
            page = Image.open(assets / fields(line)['file'].strip('"')).convert('RGBA')
        elif line.startswith('char '):
            f = {k: int(v) for k, v in fields(line).items() if v.lstrip('-').isdigit()}
            chars[f['id']] = f
    width = sum(chars[ord(c)]['xadvance'] for c in text if ord(c) in chars)
    out = Image.new('RGBA', (width + 16, height + 16))
    x = 8
    for c in text:
        g = chars.get(ord(c))
        if g is None:
            continue
        out.alpha_composite(page.crop((g['x'], g['y'], g['x'] + g['width'], g['y'] + g['height'])),
                            (x + g['xoffset'], 8 + g['yoffset']))
        x += g['xadvance']
    return out.crop(out.getbbox())


def next_label(button, label):
    """`button` with `label` centred on it, its letters PILL_LABEL_HEIGHT of its height, PILL_LABEL_WIDTH as wide."""
    height = round(button.height * PILL_LABEL_HEIGHT)
    label = label.resize((max(1, round(label.width * height / label.height * PILL_LABEL_WIDTH)), height), Image.LANCZOS)
    out = button.copy()
    out.alpha_composite(label, ((button.width - label.width) // 2, (button.height - label.height) // 2))
    return out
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


# The other screens (the `ui` pieces desktop_ch_ui.ChUi draws; owner, 2026-11-30: choices, name entry, the look picker,
# panels, the pause menu and story windows in HSS's dress), from HSS's story menu (script_menu.ccb): the cream box with its
# Freshman title (no tab: the header is plain cream), a navy button_generic07 bar an answer with white text, and for a
# timed menu the stopwatch (dialogue_timer_body / face / hand, three frames of one size, the hand turning about its pivot).
(UI_PANEL, UI_POPUP, UI_ROW, UI_ROW_LIT, UI_CAPSULE, UI_CLOSE, UI_CLOSE_PRESSED, UI_PILL_LIT, UI_DIAL,
 UI_HAND, UI_PILL, UI_PILL_PRESSED) = range(29109, 29121)
UI_ART = 0.41 / 0.3                     # HSS -hd pixels -> ChUi art pixels (drawn at 0.3 units each: SKIN_ART)
PANEL_SIZE = (718, 498)                 # (as Classic's: the panel the choices stretch)
PILL_EDGE = (28, 52, 24)                # the main menu's button labels' edge: the green button's darkest
PANEL_HEADER, PANEL_FOOTER = 84, 30     # art pixels: the title band, the bottom margin
POPUP_SIZE = (328, 244)
DIAL_PIVOT = (85, 123)                  # the hand's pivot in the 174 x 214 frames (script_menu.ccb's anchors)
UI_COLOURS = {'title': list(NAME), 'title_edge': [255, 255, 255], 'text': list(TEXT), 'gold': list(NAME),
              'lit': [255, 255, 255], 'row_text': [255, 255, 255], 'row_lit_text': [255, 255, 255],
              'pill_text': [255, 255, 255], 'popup_title': list(NAME), 'popup_text': list(TEXT),
              'teal': [40, 150, 60], 'wrong': [200, 40, 40], 'field_text': [255, 255, 255], 'caret': [255, 255, 255],
              'page': [247, 243, 226], 'rule': list(BOX_EDGE)}     # (the pause menu's text pages and rules)


def nine(picture, size, corner, scale):
    """`picture` cut `corner` pixels in from each side, its corners at `scale`, laid out at `size`."""
    w, h = picture.size
    c = round(corner * scale)
    out = Image.new('RGBA', size)
    for sx0, sx1, dx0, dx1 in ((0, corner, 0, c), (corner, w - corner, c, size[0] - c), (w - corner, w, size[0] - c, size[0])):
        for sy0, sy1, dy0, dy1 in ((0, corner, 0, c), (corner, h - corner, c, size[1] - c),
                                   (h - corner, h, size[1] - c, size[1])):
            out.alpha_composite(picture.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.LANCZOS), (dx0, dy0))
    return out


def ui_pieces(assets, atlas):
    """{resource: picture} of the other screens' pieces, and their spec."""
    box = Image.open(assets / 'dialog_background-hd.png').convert('RGBA')
    corner = round(BOX_SLICE * UI_ART)
    bar = scaled(atlas['button_generic07.png'].crop(atlas['button_generic07.png'].getbbox()), UI_ART)
    button = atlas['button_generic03.png']
    button = scaled(button.crop(button.getbbox()), UI_ART)
    close = atlas['button_close.png']
    dial = atlas['dialogue_timer_body.png'].copy()
    dial.alpha_composite(atlas['dialogue_timer_face.png'])
    pieces = {UI_PANEL: nine(box, PANEL_SIZE, BOX_SLICE, UI_ART), UI_POPUP: nine(box, POPUP_SIZE, BOX_SLICE, UI_ART),
              UI_ROW: bar, UI_ROW_LIT: ImageEnhance.Brightness(bar).enhance(1.35), UI_CAPSULE: button,
              UI_CLOSE: close, UI_CLOSE_PRESSED: ImageEnhance.Brightness(close).enhance(0.82),
              UI_PILL_LIT: ImageEnhance.Brightness(button).enhance(1.15), UI_DIAL: dial,
              UI_HAND: atlas['dialogue_timer_hand.png'], UI_PILL: button,
              UI_PILL_PRESSED: ImageEnhance.Brightness(button).enhance(0.82)}
    w, h = PANEL_SIZE
    end = round(20 * UI_ART)
    spec = {
        'panel': {'picture': UI_PANEL, 'size': [w, h], 'caps': [corner, corner],
                  'rows': [PANEL_HEADER, h - PANEL_FOOTER], 'tab': [w // 2 - 60, w // 2 - 40, w // 2 + 40, w // 2 + 60],
                  'title': [18, PANEL_HEADER - 6], 'tab_clear': 0, 'title_face': 'bold', 'text_as_title': True},
        'popup': {'picture': UI_POPUP, 'size': list(POPUP_SIZE), 'title': 46, 'text': [78, 176], 'buttons': 206},
        # (the lit row lies whole over the row: the brighter bar)
        'row': {'picture': UI_ROW, 'slice': [end, 0, end, 0]}, 'row_lit': {'picture': UI_ROW_LIT, 'slice': [end, 0, end, 0]},
        'capsule': {'picture': UI_CAPSULE, 'slice': [end, 0, end, 0]},
        'clock': {'dial': UI_DIAL, 'hand': UI_HAND, 'size': list(dial.size), 'pivot': list(DIAL_PIVOT)},
        'close': [UI_CLOSE, UI_CLOSE_PRESSED], 'pill_lit': UI_PILL_LIT, 'pill': [UI_PILL, UI_PILL_PRESSED],
        'colours': UI_COLOURS, 'text_shadow': False,
        # (the title screen's button labels: white with a thin dark edge, as the game's bitmap Arial Black draws its
        # buttons' words; desktop_main_hd.HdMainMenu.skin_label)
        'pill_edge': list(PILL_EDGE),
    }
    return pieces, spec


def build(apk):
    """The skin's resources from the game's extracted APK folder."""
    assets = Path(apk) / 'assets'
    factor = UNITS_PER_ART_PIXEL * DENSITY
    box = scaled(Image.open(assets / 'dialog_background-hd.png').convert('RGBA'), factor)
    cut = round(BOX_SLICE * factor)
    atlas = interface(apk)
    button = atlas['button_generic03.png']
    button = button.crop(button.getbbox())
    pressed = ImageEnhance.Brightness(button).enhance(0.82)
    label = bitmap_text(assets, 'arial_black_study_12_font-hd.fnt', PILL_LABEL)
    button, pressed = next_label(button, label), next_label(pressed, label)
    ring, disc = ring_pictures()
    pieces, ui = ui_pieces(assets, atlas)
    spec = {
        # (the name's face draws its own maroon and edge: the colour the layout tints it by stays white)
        'version': 1, 'density': DENSITY, 'text': list(TEXT), 'emphasis': list(EMPHASIS), 'name_colour': [255, 255, 255],
        # (the other screens' text in SHS's own Arial Rounded, a face the player supplies: `ui` names its role)
        'name_upper': True, 'fonts': {'bold': NAME_FACE, 'ui': 'arial-rounded'},
        'outlines': {'bold': {'fill': list(NAME), 'stroke': NAME_STROKE}},
        'font_names': {'body': 'ArialRoundedMTBold16', 'narration': 'ArialRoundedMTBold16',
                       'name': f'{FONT_PREFIX}Bold18', 'pill': 'ArialRoundedMTBold11'},
        # (room under the text for the button, which sits on the box's bottom edge)
        'speaker': {'picture': SPEAKER, 'slice': [cut] * 4, 'outset': [10, 10, 10, 16]},
        'narrator': {'picture': NARRATOR, 'slice': [cut] * 4, 'outset': [10, 10, 10, 24]},
        # (the name's band a little below the edge: its ink's middle on the box's visible top)
        'tab': {'picture': TAB, 'size': list(TAB_SIZE), 'caps': [16, 16], 'base': TAB_SIZE[1] // 2,
                'name': [24, TAB_SIZE[1]], 'inset': 8, 'align': 'start'},
        'ring': RING, 'disc': DISC, 'pill': [PILL, PILL_PRESSED], 'slot': SLOT,
        # (the label is the art's: nothing drawn over it)
        'pill_label': '', 'pill_text': [255, 255, 255], 'pill_size': list(PILL_SIZE), 'ui': ui,
    }
    out = {SPEC: json.dumps(spec, separators=(',', ':')).encode(), SPEAKER: png(box), NARRATOR: png(box),
           TAB: png(Image.new('RGBA', TAB_SIZE)), RING: png(ring), DISC: png(disc), PILL: png(button),
           PILL_PRESSED: png(pressed), SLOT: png(box), NAME_FACE: (assets / 'Freshman.ttf').read_bytes()}
    out.update({resource: png(picture) for resource, picture in pieces.items()})
    return out


MANIFEST_SKIN = {'key': 'hss', 'name': 'High School Story', 'spec': SPEC, 'font_prefix': FONT_PREFIX}
