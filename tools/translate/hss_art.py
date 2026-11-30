"""High School Story's (and Hollywood U's) characters composited from the game's own parts, as SHS HD busts
(reference/Other Games/docs/HSS_HU_PLAN.md, stage H4).

The game draws a character from four part atlases (skin, face, hair, outfit: `-hd` darthkitty SpriteFrameFiles) posed by
a rig symbol in CHARACTERS_ANIMS.dat, a Flash/XFL export (`HSS.Proto.XMLParserObjects`, its schema in libHSS.so). The
config's `character_animations` name each animation's symbols; the stand is `avatar_front_stand`. A symbol's children are
its layers, one per part: the part's bitmap, where its top-left sits in the layer (`child_matrix`) and the layer's affine
`matrix`. Positions are y-up (the feet at 0); the matrix's rotation is Flash's, y-down, so its b and c change sign here.
Flash draws layer 0 on top: the highest `layer_index` first. A `Customize_` layer is the outfit's piece over the skin's
plain one; the face is `<face atlas>/<skin>/Front_FaceNN.png` (one of 14 frames), the hair `<colour>/Front_Hair01` and
`Front_HairBack01`, the hat the outfit's. An atlas frame's trimmed piece sits in its source size by its centre offset
(y-up). Julian composited this way matches his store render (H4a, 2026-11-30).

A bust is the stand's head and shoulders, BUST_WIDTH symbol units across, at SHS HD's 226 x 256 (SD halves it), mirrored to
face the dialogue box's text (owner, 2026-11-30). Each of SHS's five expressions takes one of the face frames (FACES).
"""
import io
from pathlib import Path

STAND = 'avatar_front_stand'
BUST = (226, 256)                       # SHS HD's bust (SD: 113 x 128)
SD_BUST = (113, 128)
BUST_WIDTH = 135                        # symbol units across a bust (owner, 2026-11-30: a little wider than 125)
HEAD_TOP = 352                          # the symbol y a bust's top edge sits at (a little above the tallest hair)
# SHS's expression slots (neutral, angry, happy, sad, surprised) -> the face frame each shows (owner, 2026-11-30: happy is 9,
# 11's smile with the eyes straight ahead)
FACES = (1, 13, 9, 12, 14)
PLACEHOLDER = 2                         # an atlas frame this small (2 x 2) holds nothing


class Rig:
    """A game's character rig: its part atlases and pose symbols (from the APK folder and its libHSS.so)."""

    def __init__(self, assets, lib):
        import hss_proto
        self.assets = Path(assets)
        _, self.messages, self.enums = hss_proto.load_schema(str(lib))
        self._atlases, self._symbols, self._objects = {}, {}, None

    @classmethod
    def of(cls, game):
        return cls(game.apk / 'assets', game.lib)

    def objects(self):
        if self._objects is None:
            import hss_proto
            data = (self.assets / 'CHARACTERS_ANIMS.dat').read_bytes()
            self._objects = hss_proto.decode(data, '.HSS.Proto.XMLParserObjects', self.messages, self.enums)['objects']
        return self._objects

    def symbol(self, name):
        """A pose symbol's layers, by layer index."""
        if name not in self._symbols:
            objects = self.objects()
            root = next((o for o in objects if o.get('instance_name') == name and not o.get('parent_id')), None)
            if root is None:
                raise KeyError(f'no symbol {name}')
            self._symbols[name] = sorted((o for o in objects if o.get('parent_id') == root['id']),
                                         key=lambda o: o.get('layer_index') or 0)
        return self._symbols[name]

    def atlas(self, png_name):
        """{frame key: RGBA picture at its full source size} of a part atlas ('male_skin_darktan.png')."""
        from PIL import Image
        import hss_proto
        base = png_name[:-4] if png_name.endswith('.png') else png_name
        if base not in self._atlases:
            plist = self.assets / f'{base}-hd.plist'
            frames = {}
            if plist.exists():
                data = hss_proto.decode(plist.read_bytes(), '.darthkitty.Proto.SpriteFrameFile', self.messages, self.enums)
                texture = Image.open(self.assets / data['texture_filename']).convert('RGBA')
                for frame in data['frames']['frames']:
                    rect = frame['frame_rect']
                    x, y, w, h = (int(round(rect[k])) for k in ('x', 'y', 'w', 'h'))
                    if w <= PLACEHOLDER and h <= PLACEHOLDER:
                        continue
                    piece = (texture.crop((x, y, x + h, y + w)).rotate(90, expand=True) if frame.get('rotated')
                             else texture.crop((x, y, x + w, y + h)))
                    sw, sh = (int(round(frame['source_size'][k])) for k in ('w', 'h'))
                    offset = frame.get('offset') or {}
                    canvas = Image.new('RGBA', (sw, sh))
                    canvas.paste(piece, (int(round((sw - piece.width) / 2 + offset.get('x', 0))),
                                         int(round((sh - piece.height) / 2 - offset.get('y', 0)))))
                    frames[frame['key']] = canvas
            self._atlases[base] = frames
        return self._atlases[base]

    def part(self, layer, look, face):
        """The picture a pose layer shows for `look` (skin, face, outfit, hair style, hair colour), or None."""
        name = layer.get('layer_name') or ''
        bitmap = (layer.get('child_library_item_name_bitmap') or '').rsplit('/', 1)[-1]
        skin, face_atlas, outfit, hair, colour = look
        if name == 'Shadow':
            return None
        if name.startswith('Front_Face'):
            return self.atlas(face_atlas).get(f'{skin[:-4]}/Front_Face{face:02d}.png')
        if name in ('Front_Hair', 'Back_Hair', 'Front_HairBack'):
            return self.atlas(hair).get(f'{colour}/{bitmap}')
        if name.startswith('Customize_') or name.endswith('Hat'):
            return self.atlas(outfit).get(bitmap)
        return self.atlas(skin).get(bitmap)

    def compose(self, look, *, face=1, symbol=STAND, scale=1.0, size=(420, 460), origin=(210, 420)):
        """`look` in the symbol's pose, symbol units * `scale` around `origin` (the feet), y down in the picture."""
        from PIL import Image
        out = Image.new('RGBA', size)
        for layer in reversed(self.symbol(symbol)):           # (Flash: layer 0 on top; the highest index first)
            picture = self.part(layer, look, face)
            if picture is None:
                continue
            child, m = layer.get('child_matrix') or {}, layer.get('matrix') or {}
            a, b, c, d = (m.get(k, 1.0 if k in 'ad' else 0.0) for k in 'abcd')
            b, c = -b, -c                                       # (Flash's rotation is y-down; positions are y-up)
            tx, ty, cx, cy = m.get('tx', 0.0), m.get('ty', 0.0), child.get('tx', 0.0), child.get('ty', 0.0)
            # bitmap pixel (u, v) -> symbol (cx + u, cy - v) -> layer (a x + c y + tx, b x + d y + ty) -> picture
            # (origin.x + X scale, origin.y - Y scale); PIL takes the inverse.
            A, B, C = a * scale, -c * scale, origin[0] + (a * cx + c * cy + tx) * scale
            D, E, F = -b * scale, d * scale, origin[1] - (b * cx + d * cy + ty) * scale
            det = A * E - B * D
            inverse = (E / det, -B / det, (B * F - C * E) / det, -D / det, A / det, (C * D - A * F) / det)
            out.alpha_composite(picture.transform(size, Image.AFFINE, inverse, resample=Image.BICUBIC))
        return out

    def bust(self, look, face=1, *, width=BUST_WIDTH, head_top=HEAD_TOP, mirror=True):
        """The head and shoulders at SHS HD's bust size (226 x 256), mirrored to face the text."""
        from PIL import ImageOps
        scale = BUST[0] / width
        size = (int(320 * scale), int(460 * scale))
        origin = (size[0] / 2, size[1] - 20 * scale)
        full = self.compose(look, face=face, scale=scale, size=size, origin=origin)
        top = int(origin[1] - head_top * scale)
        left = int(size[0] / 2 - BUST[0] / 2 - 2 * scale)
        picture = full.crop((left, top, left + BUST[0], top + BUST[1]))
        return ImageOps.mirror(picture) if mirror else picture


def look_of(entry):
    """A config character's (game_maker_character_list entry's) look: (skin, face, outfit, hair style, hair colour)."""
    return tuple(entry.get(k) for k in ('skin', 'face', 'outfit', 'hair_style', 'hair_color'))


def busts(rig, look):
    """The five expression busts ((SD PNG, HD PNG) each, in SHS's slot order) for a look."""
    from PIL import Image
    result = []
    for face in FACES:
        hd = rig.bust(look, face)
        result.append((png(hd.resize(SD_BUST, Image.LANCZOS)), png(hd)))
    return result


def png(picture):
    out = io.BytesIO()
    picture.save(out, 'PNG', optimize=True)
    return out.getvalue()
