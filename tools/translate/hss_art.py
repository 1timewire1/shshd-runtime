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
from collections import defaultdict
import io
from pathlib import Path
import re
import zlib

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


# -- the player's preset looks and the generic classmates' (H4c) -----------------------------------------------------------
GENDERS = ('female', 'male')
PLAYER_TYPES = ('JOCK', 'NERD', 'PREP')
# The owner's 30 (2026-11-30, h4c_presets_v5.png): five per gender and type, one per skin tone (pink, golden tan, dark tan,
# light brown, brown), each row's hair styles and faces all different; no hair style twice in a gender's fifteen. The
# guys never have pink hair, so with four natural colours a guys' row repeats one (black, the owner's picks); the girls'
# colours all differ. Three girls wear a dyed style (dipdye, pinkstreaks, punk) and one guy the goth style. (skin, face,
# hair style, hair colour) as the parts' short names; the outfit is the type's starter one.
PRESETS = {
    ('female', 'JOCK'): (('pink', 'cute', 'longstraight', 'black'), ('goldentan', 'makeup_blue', 'curlyupdo', 'red'),
                         ('darktan', 'gabrielle_blue', 'pixie', 'brown'), ('lightbrown', 'darkmakeup_purple', 'dipdye', 'pink'),
                         ('brown', 'cute_blue', 'sidebangs', 'blonde')),
    ('female', 'NERD'): (('pink', 'cute_blue', 'fingerwaves', 'pink'), ('goldentan', 'gabrielle', 'medcurly', 'brown'),
                         ('darktan', 'asian_blue', 'pinkstreaks', 'black'), ('lightbrown', 'asian3_blue', 'halfuphalfdown', 'blonde'),
                         ('brown', 'gabrielle_blue', 'longcurly', 'red')),
    ('female', 'PREP'): (('pink', 'asian3', 'fancy_updo', 'pink'), ('goldentan', 'gabrielle', 'medstraight', 'blonde'),
                         ('darktan', 'asian2', 'boxbraids', 'black'), ('lightbrown', 'asian', 'punk', 'brown'),
                         ('brown', 'makeup', 'pulledboxbraids', 'red')),
    ('male', 'JOCK'): (('pink', 'asian', 'spiked', 'black'), ('goldentan', 'wide_blue', 'long', 'blonde'),
                       ('darktan', 'small_blue', 'gelled', 'red'), ('lightbrown', 'nose_blue', 'longspiky', 'brown'),
                       ('brown', 'asian_blue', 'curly', 'black')),
    ('male', 'NERD'): (('pink', 'styles', 'straight', 'blonde'), ('goldentan', 'small', 'goth', 'black'),
                       ('darktan', 'asian_blue', 'shortcurly', 'red'), ('lightbrown', 'nose', 'cropped', 'black'),
                       ('brown', 'asian', 'caleb', 'brown')),
    ('male', 'PREP'): (('pink', 'small_blue', 'medspiky', 'red'), ('goldentan', 'small', 'styles', 'brown'),
                       ('darktan', 'asian', 'manbun', 'black'), ('lightbrown', 'wide', 'shaggypixie', 'blonde'),
                       ('brown', 'asian_blue', 'slickback', 'black')),
}
PRESETS_PER_ROW = 5
# A generic classmate's look comes from the customisation lists without the oddities (owner, 2026-11-30): bald, hat
# hair, the beanie, `shaved`, every costume wig, the dyed styles, and the named cast's signature hair and faces.
LEFT_OUT_HAIR = {'bald', 'hathair01', 'beanie', 'dipdye', 'pinkstreaks', 'punk', 'goth', 'shaved', 'lea', 'north',
                 'addison', 'lisa', 'angela', 'ethan', 'thomas', 'chris'}
LEFT_OUT_FACES = {'lea', 'exec', 'ethan', 'cross_ethan', 'cross_lea'}
NATURAL = ('black', 'blonde', 'brown', 'red')


def preset_index(gender, type_name, pick):
    """A preset's number, 0-29: girls' Jock, Nerd, Prep rows, then the guys', five each."""
    return (GENDERS.index(gender) * len(PLAYER_TYPES) + PLAYER_TYPES.index(type_name)) * PRESETS_PER_ROW + pick


class Looks:
    """The looks a game's config dresses people in: the named cast's, the player's presets, and a generic classmate's
    (seeded by its reference, so the same every build)."""

    def __init__(self, config):
        character = config.get('character') or {}
        self.customization = {g: character.get(f'{g}_customization_config') or {} for g in GENDERS}
        types = character.get('type_configs') or {}
        types = next((v for v in types.values() if isinstance(v, list)), []) if isinstance(types, dict) else types
        self.types = {t.get('type'): t for t in types if isinstance(t, dict)}

    def outfit(self, gender, type_name):
        """A type's starter outfit for a gender (a type without one: the Jock's)."""
        for name in (type_name, 'JOCK'):
            outfit = ((self.types.get(name) or {}).get(f'{gender}_config') or {}).get('outfit')
            if outfit:
                return outfit
        return None

    def preset(self, number):
        gender = GENDERS[number // (len(PLAYER_TYPES) * PRESETS_PER_ROW)]
        type_name = PLAYER_TYPES[number // PRESETS_PER_ROW % len(PLAYER_TYPES)]
        skin, face, hair, colour = PRESETS[gender, type_name][number % PRESETS_PER_ROW]
        return (f'{gender}_skin_{skin}.png', f'{gender}_face_{face}.png', self.outfit(gender, type_name),
                f'{gender}_hair_{hair}.png', colour)

    def pools(self, gender):
        """(skins, faces, hair styles) a generic classmate may wear."""
        c = self.customization[gender]
        short = lambda name, kind: name.replace(f'{gender}_{kind}_', '').replace('.png', '')
        hairs = [h for h in c.get('hair_styles', []) if short(h, 'hair') not in LEFT_OUT_HAIR
                 and not short(h, 'hair').startswith('costume')]
        faces = [f for f in c.get('faces', []) if short(f, 'face') not in LEFT_OUT_FACES]
        return c.get('skins', []), faces, hairs

    def generic(self, reference, gender, type_name):
        skins, faces, hairs = self.pools(gender)
        if not (skins and faces and hairs):
            return None
        seed = zlib.crc32(f'look/{reference}'.encode())
        return (skins[seed % len(skins)], faces[(seed >> 4) % len(faces)], self.outfit(gender, type_name),
                hairs[(seed >> 8) % len(hairs)], NATURAL[(seed >> 12) % len(NATURAL)])


# -- the add-on's portrait banks (H4e) -------------------------------------------------------------------------------------
# Every portrait lives in the HSS add-on (shshss), five expressions a bank, at fixed numbers the episodes name: SD from
# PORTRAIT_BASE, HD HIRES_OFFSET above (shs/profile.py TRANSLATED_PORTRAIT_ART 31650: the player takes the HD copy).
# 190 banks: the 30 presets, the 68 dressed cast, the clique classmates (hss_store_keys.json `generics`, only ever added
# to) and a pool for the dates' companions (`_DATE1_..._N_`: 78 one-quest placeholders), DATE_POOL looks a gender in
# turn in each player type's outfit.
# One Direction (tert_hope_4_android's guests, `HARRY`... speakers no config defines): rebuilt from the game's own parts,
# matched to the Cybersmile promo and the HSS wiki's pictures (owner, 2026-11-30). Harry's hair, face and smiley shirt are
# his own in the game (`styles`, `cybersmile_01`); the others' outfits are the closest of the 691 (heartthrob_04 is
# Louis's waistcoat and pink tie, heartthrob_07 Zayn's maroon blazer, grayblazer_01 Liam's plaid and scarf, casual_01
# Niall's red overshirt). Entries as the config's, joined to the cast (Game.cast).
EXTRA_CAST = {reference: dict(reference_name=reference, name=name, gender='MALE', skin=f'male_skin_{skin}.png',
                              face=f'male_face_{face}.png', outfit=f'male_outfit_{outfit}.png',
                              hair_style=f'male_hair_{hair}.png', hair_color=colour)
              for reference, name, skin, face, outfit, hair, colour in (
                  ('HARRY', 'Harry', 'pink', 'styles', 'cybersmile_01', 'styles', 'brown'),
                  # (owner, 2026-11-30, on the first build: Liam and Louis darker, more olive, with the `small` face;
                  # Niall the `styles` face and Liam's hair in blonde; Zayn darker, dark tan, with the `styles` face)
                  ('LIAM', 'Liam', 'goldentan', 'small', 'grayblazer_01', 'medspiky', 'brown'),
                  ('NIALL', 'Niall', 'pink', 'styles', 'casual_01', 'medspiky', 'blonde'),
                  ('LOUIS', 'Louis', 'goldentan', 'small', 'heartthrob_04', 'swept', 'brown'),
                  ('ZAYN', 'Zayn', 'darktan', 'styles', 'heartthrob_07', 'spiked', 'black'))}
# (26945 on is the add-on's own: its manifest at 26948, addon_features.FEATURES; then its icon, title look and music)
PORTRAIT_BASE, PORTRAIT_END, HIRES_OFFSET = 26000, 26945, 1000
# The banks past the first range's 189 (the typed picks' looks, 2026-12-01) go on in a second, 30000-30994, HD 1000
# above as in the first: both are TRANSLATED_PORTRAIT_ART 31650's.
PORTRAIT_SPANS = ((PORTRAIT_BASE, PORTRAIT_END), (30000, 30995))
DATE_POOL = 14                          # (14 a gender: with One Direction's five, 188 of the first range's 189 banks)
# A typed pick ("a Jock") takes one of its clique's looks in its own gender (owner, 2026-12-01: the cliques' single look
# showed half the picks in the other gender's): the clique classmate's (`_JOCK_`) where that is its gender, else and
# besides those hss_store_keys.json `pick_looks` lists ('JOCK/female/0'...), a second for the cliques picked most.
PICK_VARIETY_AT = 50                    # picks of a clique (both genders) that give it a second look a gender
DATE = re.compile(r'_DATE[12]_\w+_')


def skin_tone(skin):
    """A skin part's tone, either gender's ('female_skin_pink.png' -> 'pink')."""
    return re.sub(r'^(fe)?male_skin_|\.png$', '', skin)


def date_slot(reference):
    """The pool look a date's companion (`_DATE1_..._N_`) takes, the same every build."""
    return zlib.crc32(f'date/{reference}'.encode()) % DATE_POOL


def bank_number(n):
    """The nth bank's first SD number, through PORTRAIT_SPANS."""
    for first, end in PORTRAIT_SPANS:
        room = (end - first) // 5
        if n < room:
            return first + 5 * n
        n -= room
    raise ValueError('more portrait banks than PORTRAIT_SPANS hold')


class LookTable:
    """The add-on's banks in their fixed order: (key, name, look) each, a bank's number its place. Keys: 'preset/N', a
    cast reference, a generic reference ('_JOCK_', 'FIRST_CLASSMATE'), 'date/<gender>/N', 'pick/<TYPE>/<gender>/N'."""

    def __init__(self, looks, cast, generics, gender_of, pick_looks=()):
        entries = [(f'preset/{n}', f'Look {n + 1}', looks.preset(n)) for n in range(len(PRESETS) * PRESETS_PER_ROW)]
        for reference, entry in cast.items():
            look = look_of(entry)
            if reference and all(look):
                entries.append((reference, entry.get('name') or reference, look))
        tones = defaultdict(lambda: defaultdict(int))       # clique -> skin tone -> its looks wearing it
        for reference in generics:
            look = looks.generic(reference, gender_of(reference), reference.strip('_'))
            entries.append((reference, reference.strip('_').replace('_', ' ').title(), look))
            if look:
                tones[reference.strip('_')][skin_tone(look[0])] += 1
        for gender in GENDERS:
            for n in range(DATE_POOL):
                key = f'date/{gender}/{n}'
                entries.append((key, f'Date {gender} {n + 1}',
                                looks.generic(key, gender, PLAYER_TYPES[n % len(PLAYER_TYPES)])))
        for pick in pick_looks:
            type_name, gender, n = pick.split('/')
            look = looks.generic(f'pick/{pick}', gender, type_name)
            if look:
                # (a clique's looks mix their skin tones, both genders: the seeded tone, else the next one the clique
                # wears least; owner, 2026-12-01)
                skins = looks.pools(gender)[0]
                start = skins.index(look[0])
                order = [skins[(start + i) % len(skins)] for i in range(len(skins))]
                skin = min(order, key=lambda s: tones[type_name][skin_tone(s)])
                look = (skin,) + look[1:]
                tones[type_name][skin_tone(skin)] += 1
            entries.append((f'pick/{pick}', f'{type_name.replace("_", " ").title()} {gender} {int(n) + 1}', look))
        bank_number(len(entries) - 1)                       # (raises when they don't fit)
        self.entries = entries
        self.index = {key: n for n, (key, _, _) in enumerate(entries)}
        self.gender_of = gender_of
        self.generics = list(generics)

    def bank(self, key):
        """A key's bank (its first SD number), or None for one without a look."""
        n = self.index.get(key)
        return None if n is None else bank_number(n)

    def pick_options(self, type_name, gender):
        """The looks a typed pick of `type_name` and `gender` may take (keys): the clique classmate's where it's that
        gender, then its pick looks."""
        own = f'_{type_name}_'
        options = [own] if own in self.index and self.gender_of(own) == gender else []
        prefix = f'pick/{type_name}/{gender}/'
        return options + [key for key, _, _ in self.entries if key.startswith(prefix)]

    def date_key(self, reference, gender):
        return f'date/{gender}/{date_slot(reference)}'

    def date_options(self, gender):
        """The dates' pool looks of `gender`, in order (keys)."""
        return [f'date/{gender}/{n}' for n in range(DATE_POOL)]


class Art:
    """Portraits for a translation: a look's five expression busts (SD and HD PNGs), made once a run."""

    def __init__(self, rig, looks):
        self.rig, self.looks, self._busts = rig, looks, {}

    @classmethod
    def of(cls, game):
        return cls(Rig.of(game), Looks(game.config))

    def busts(self, look):
        if look not in self._busts:
            self._busts[look] = busts(self.rig, look)
        return self._busts[look]


def png(picture):
    out = io.BytesIO()
    picture.save(out, 'PNG', optimize=True)
    return out.getvalue()
