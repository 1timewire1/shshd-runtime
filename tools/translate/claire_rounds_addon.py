"""`chcrounds`, "Claire Hart Classic: Rounds": the optional add-on that lets the translated cases play Claire Hart Classic's
hidden-object rounds for real (reference/Other Games/docs/CLAIRE_HART_ROUNDS_PLAN.md, step 2). Built from the player's own
mirror, as `chc` is; nothing of it is in the repo.

    python tools/translate/claire_hart.py rounds --mirror CLAIRE_HART_DIR --out DIR

Every scene's base picture, and its objects' sprites (each object's "normal" one, drawn in the scene, and its "found" one,
which flies to the list) as Classic's own PNG files, one pack a scene (the add-on's IDs are 16 bits; the sprites number 78,577:
claire_rounds.encode_sprite_pack); a spec saying where each sprite goes in the scene (build 157's layout: centres, y from the
bottom), each object's name and hint offset, and each round's scene and story objects; Classic's 13 round sound effects (as WAV),
its particle systems and fonts, and the round screen's HUD art (hud_resources). (Atlas pages were tried first: repacked as
true-colour pages, Classic's paletted sprites more than doubled, 2.4 GB.)

The archive is written as it is made (write_exp), so its 1.1 GB never sits in memory at once.
"""
import csv
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROUNDS_ID, ROUNDS_TITLE, ROUNDS_REVISION = 'chcrounds', 'Claire Hart Classic: Rounds', 3   # (2: bases from chc, share_bases;
#                                                                                          3: How To Play, add_tutorial)
PACK_ID = 31500
SPEC = 26000
BASE_FIRST = 26001                      # the scenes' bases, in the scene folders' sorted order (chc's own order)
HUD_FIRST = 26800                       # the round's HUD: its pieces, then each animation as a sprite pack (hud_resources)
# The packs holding the round screen's pieces (HogPTSDcomboScene's own, the menus' and the modals'): every frame of them, cut
# whole (original size, trimmed margins restored); and the animations it plays, each frame in order, as one sprite pack.
HUD_PACKS = ('0f/0f14b4a7e.json', '0b/0b3869fa8.json', '03/03492ab2a.json')
HUD_ANIMATIONS = ('vfx_HintFill', 'vfx_explosion', 'vfx_hint_starburst', 'vfx_hint_tail', 'vfx_sparkles', 'vfx_smoke')
HUD_TEXTURES = {'powerup_Hint': 'textures/SD/HOGscene/powerup_Hint'}     # (a texture of its own: the orb's sparkle ring)
SOUND_FIRST = 26900
PARTICLE_FIRST = 26930                  # plist, then its picture
FONT_FIRST = 26960
SPRITES_FIRST = 27001                   # each scene's sprite pack, in the same order as the bases
SPEC_VERSION = 1
# How To Play (V120_PLAN.md I2, the owner's eight pages, 2026-12-02): Classic has no round tutorial of its own (its code
# names `howToHOG`, but no data exists), so these are new, in its howToEpisodeSelect's form: Claire's lines, each over the
# round screen with the parts it tells of lit (desktop_claire_round.tutorial_lit's names). Her full-size Normal portrait
# rides along (chc's copy is CoD's 220 x 240); the box and font are chc's.
TUTORIAL_CLAIRE = 27790                 # (after the sprite packs, 27001-27787)
CLAIRE_NORMAL = 'references/characters/ClaireHart/Avatar_Claire_Normal'
TUTORIAL_PAGES = (
    ('right', ('list', 'count'), "Find the objects. The list at the bottom names what to find, six at a time. Tap an object "
                                 "in the scene to find it; find all 12 to clear the scene."),
    ('right', ('combo', 'score'), "Keep the combo going. Each find scores 100 points times your combo. Find objects quickly "
                                  "to raise it, up to x5, before the meter runs out."),
    ('left', ('scene',), "Tap with care. A tap on nothing costs 100 points, and six wrong taps in six seconds lock tapping for "
                         "five seconds."),
    ('left', ('scene',), "Look around. Zoom in up to 2x and drag to move around the scene; arrows at the edges show there's "
                         "more to see."),
    ('left', ('hint',), "The hint. Stuck? The hint shows where one of the listed objects is. It recharges after a short wait."),
    ('left', ('focus', 'locator'), "Power-ups. Focus darkens the scene except around one listed object. The Psychic Locator "
                                   "lets you pick a name and points to its object."),
    ('left', ('clairvoyance', 'time_warp'), "More power-ups. Clairvoyance adds six bonus objects to find, named in blue, for "
                                            "more points. Time Warp slows the combo meter until it next runs out. (How many "
                                            "you get each round is the Power-Ups setting.)"),
    ('right', ('score',), "Stars. Finish fast and with few mistakes for time and skill bonuses. Every 600 points earns half a "
                          "star, up to five. A case whose rounds average four stars earns its trophy."),
)
SOUNDS = ('Claire_Hart_2_DS_Focus_Different_Character', 'Claire_Hart_2_GES_Button_Click',
          'Claire_Hart_2_GES_Navigation_Option_Appearing', 'Claire_Hart_2_GS_Hint_Power_Up',
          'Claire_Hart_2_GS_Line_Appearing_Chapter_Result', 'Claire_Hart_2_GS_Object_1_Combo',
          'Claire_Hart_2_GS_Object_6_Combo', 'Claire_Hart_2_GS_Object_In_Objectlist', 'Claire_Hart_2_GS_Pop_UP_Notification',
          'Claire_Hart_2_GS_Roll_Over', 'Claire_Hart_2_GS_Scene_Cleard', 'Claire_Hart_2_GS_Time_Wrap_Power_Up', 'tap')
GAMEBALANCE = 'unpacked/resources_json/config/gamebalance.json'


def is_normal(image):
    image = image.lower()
    return image.endswith('_normal') or image.startswith('ho_obj')


def is_found(image):
    image = image.lower()
    return image.endswith('_found') or image.startswith('hof_obj')


class SceneData:
    """A scene's layout (hd/<Folder>.json) and names (names.json): its base, and its objects, each a (name, normal texture,
    found texture, hint offset); a group without a normal sprite (KeepersCottage's Handbell) is no object."""

    def __init__(self, folder_path):
        self.path = Path(folder_path)
        self.folder = self.path.name
        layout = json.loads((self.path / 'hd' / f'{self.folder}.json').read_text(encoding='utf-8'))
        names = json.loads((self.path / 'names.json').read_text(encoding='utf-8'))['names']
        by_normal = {n['normal'].lower(): n for n in names if n.get('normal')}
        self.base_layers, self.objects = [], []
        for group in layout['textures']:
            if group['id'] == 'default':
                self.base_layers = group['textures']
                continue
            normal = [t for t in group['textures'] if is_normal(t['image'])]
            found = [t for t in group['textures'] if is_found(t['image'])]
            if not normal or not found:
                continue
            entry = by_normal.get(normal[0]['image'].lower(), {})
            name = capitalized((entry.get('name') or '').strip()) or fallback_name(normal[0]['image'])
            self.objects.append((name, normal[0], found[0], list(entry.get('hintOffset') or (0, 0))))
        background = next((t for t in self.base_layers if t['image'].lower() in ('bg', 'background')), None) \
            or max(self.base_layers, key=lambda t: t['width'] * t['height'])
        self.size = (int(background['width']), int(background['height']))
        self.index = {normal['image'].lower(): i for i, (_, normal, _, _) in enumerate(self.objects)}

    def _path(self, image):
        if not hasattr(self, '_files'):
            self._files = {p.stem.lower(): p for p in (self.path / 'hd').iterdir() if p.suffix.lower() == '.png'}
        return self._files[image.lower()]

    def file(self, image):
        return self._path(image).read_bytes()

    def picture(self, image):
        from PIL import Image
        return Image.open(self._path(image)).convert('RGBA')

    def place(self, texture):
        """A texture's top left in the base's pixels (from the top): build 157's layout gives centres, y from the bottom."""
        return (round(texture['x'] - texture['width'] / 2), round(self.size[1] - texture['y'] - texture['height'] / 2))

    def base(self):
        """The base picture: the default group's layers, the largest first (EstateBedroom's bg, then its shadow)."""
        from PIL import Image
        canvas = Image.new('RGBA', self.size, (0, 0, 0, 0))
        for texture in sorted(self.base_layers, key=lambda t: -t['width'] * t['height']):
            canvas.alpha_composite(self.picture(texture['image']), self.place(texture))
        return canvas

    def base_bytes(self):
        """The base as a PNG: Classic's own file when it is one layer filling the scene, else base() flattened."""
        if len(self.base_layers) == 1 and self.place(self.base_layers[0]) == (0, 0):
            return self.file(self.base_layers[0]['image'])
        return png(self.base())


def capitalized(name):
    """A name as the list shows it: Classic writes five in lowercase (ArtStudio's "love", MasterSuite's "flute",
    RetreatLobby's "lemon", SecurityOffice's "microphone", StatueGarden's "fleur-de-lis") and showed them so; here they
    take a capital as every other name has (owner, 2026-11-20)."""
    return name[:1].upper() + name[1:]


def fallback_name(image):
    """activeobjectlist.mapName's own fallback for a sprite names.json doesn't name: its second word, capitalized. (Every
    object of the 787 scenes has a name: this is for a scene that might not.)"""
    words = image.split('_')
    return capitalized(words[1] if len(words) > 1 else image)


def scene_job(path):
    """scene_resources for the scene folder `path`, in a worker process."""
    return scene_resources(SceneData(path))


def scene_resources(scene):
    """A scene's base PNG, its sprite pack (claire_rounds.encode_sprite_pack: every object's normal then found sprite, as
    Classic's own PNG files) and its spec entry (the pack's resource added by the caller)."""
    from exp_runtime.claire_rounds import encode_sprite_pack
    files, objects = [], []
    for name, normal, found, hint in scene.objects:
        sprites = []
        for texture in (normal, found):
            data = scene.file(texture['image'])
            width, height = png_size(data)
            left, top = scene.place(texture)
            sprites.append([len(files), width, height, left, top])
            files.append(data)
        objects.append([name, *sprites, hint])
    return scene.base_bytes(), encode_sprite_pack(files), {'size': list(scene.size), 'objects': objects}


def png_size(data):
    """A PNG's width and height, from its IHDR."""
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a PNG')
    return struct.unpack('>II', data[16:24])


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', compress_level=6)
    return out.getvalue()


def rounds_table(mirror, scenes):
    """{E-number: [[scene folder, [story object indices], the scene's name], ...]} for every round, in order (claire_hart.Mirror.round_items:
    the story lists resolved, then to the scene's objects by their normal sprite)."""
    import claire_hart as ch
    table, unplaced = {}, []
    for _, _, parts in mirror.cases():
        for _, config, sequences in parts:
            rounds = []
            for node in sequences['main']['nodes']:
                if node['type'] != 'playHOG':
                    continue
                number = int(node['hogId'].rsplit(' ', 1)[1])
                chapter = config['sceneRefs'][f'SCENE 1_{number}']
                value = next((v for v in chapter.get('backgrounds', {}).values() if v.get('type') == 'hogScene'), None)
                folder = ch.folder_of(config['hogConfig'][node['hogId']]['scene'])
                scene = scenes[folder]
                story = []
                for entry, item in (mirror.round_items(value) if value else ()):
                    index = scene.index.get(item['normal'].lower()) if item else None
                    if index is None:
                        if item is not None:
                            unplaced.append((config['epid'], number, entry))
                    elif index not in story:
                        story.append(index)
                name = config['hogConfig'][node['hogId']]['scene'].strip()
                rounds.append([folder, story, ch.SCENE_NAMES.get(name, name)])     # (the plate's name, as Classic's)
            table[config['epid']] = rounds
    return table, unplaced


def wav(ogg, folder):
    out = Path(folder) / 'sound.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(ogg), '-acodec', 'pcm_s16le', str(out)], check=True)
    return out.read_bytes()


def hud_resources(mirror_root, rows, first=HUD_FIRST):
    """[(resource, bytes)] and the spec's `hud` {name: resource} (an animation's: [resource, frame count])."""
    import re
    import cocos_frames as cf
    from exp_runtime.claire_rounds import encode_sprite_pack
    cache, out, hud = {}, [], {}
    resource = first
    pieces = cf.frames(mirror_root, HUD_PACKS)
    for name in sorted(pieces):
        out.append((resource, png(cf.cut(mirror_root, pieces[name][0], cache=cache))))
        hud[name] = resource
        resource += 1
    for name, path in HUD_TEXTURES.items():
        row = next(r for r in rows[path] if r['ext'] == '.png')
        out.append((resource, (Path(mirror_root) / row['local_path']).read_bytes()))
        hud[name] = resource
        resource += 1
    every = cf.frames(mirror_root)
    for animation in HUD_ANIMATIONS:
        names = sorted(n for n in every if re.fullmatch(re.escape(animation) + r'\d+', n))
        files = [png(cf.cut(mirror_root, every[n][0], cache=cache)) for n in names]
        out.append((resource, encode_sprite_pack(files)))
        hud[animation] = [resource, len(files)]
        resource += 1
    if resource > SOUND_FIRST:
        raise ValueError('the HUD art runs past its range')
    return out, hud


def native_rows(mirror_root):
    """{real path: [bundle_names.csv rows]} of the mirror's native files."""
    rows = {}
    with open(Path(mirror_root) / 'bundle_names.csv', encoding='utf-8-sig', newline='') as file:
        for row in csv.DictReader(file):
            if row['part'] == 'native':
                rows.setdefault(row['real_path'], []).append(row)
    return rows


def tutorial_resources(mirror_root, rows):
    """How To Play: [(resource, bytes)] (Claire's full-size Normal portrait) and the spec's `tutorial`: {claire: [resource,
    width, height], pages: [{text, name, claire 'left' / 'right', lit: [part names]}]}."""
    row = next(r for r in rows[CLAIRE_NORMAL] if r['ext'] == '.png')
    data = (Path(mirror_root) / row['local_path']).read_bytes()
    width, height = png_size(data)
    pages = [dict(text=text, name='Claire', claire=side, lit=list(lit)) for side, lit, text in TUTORIAL_PAGES]
    return [(TUTORIAL_CLAIRE, data)], dict(claire=[TUTORIAL_CLAIRE, width, height], pages=pages)


def add_tutorial(rounds_path, mirror_root, out_path, progress=print):
    """A built chcrounds (revision 2) given How To Play (tutorial_resources) as revision 3, streaming the rest as it is
    (share_bases' way), so the hour-long build needn't run again."""
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes
    index = archive_index(rounds_path)
    spec = json.loads(read_resource(rounds_path, index, SPEC))
    added, spec['tutorial'] = tutorial_resources(mirror_root, native_rows(mirror_root))
    out_path = Path(out_path)
    work = Path(tempfile.mkdtemp(prefix='.chcrounds-tutorial-', dir=out_path.parent))
    try:
        parts = {}
        for resource, data in added:
            parts[resource] = work / f'{resource}.bin'
            parts[resource].write_bytes(data)
        for resource, (offset, size) in index.items():
            if resource in parts:
                continue
            path = parts[resource] = work / f'{resource}.bin'
            if resource == SPEC:
                path.write_bytes(json.dumps(spec, separators=(',', ':')).encode('utf-8'))
            elif resource == ADDON_RECORD:
                path.write_bytes(provides_bytes(ROUNDS_ID, ROUNDS_TITLE, ROUNDS_REVISION))
            else:
                with open(rounds_path, 'rb') as source, open(path, 'wb') as target:
                    source.seek(offset)
                    shutil.copyfileobj(_Limited(source, size), target, 1 << 20)
        write_exp(out_path, parts)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    progress(f"How To Play: {len(spec['tutorial']['pages'])} pages; revision {ROUNDS_REVISION}")
    return dict(pages=len(spec['tutorial']['pages']), bytes=out_path.stat().st_size)


class _Limited:
    """The next `left` bytes of a file, for copyfileobj."""
    def __init__(self, file, left):
        self.file, self.left = file, left

    def read(self, size=-1):
        size = self.left if size < 0 else min(size, self.left)
        data = self.file.read(size)
        self.left -= len(data)
        return data


def below_normal():
    """This process (and the workers it starts after) at below-normal priority, on Windows."""
    import sys
    if sys.platform == 'win32':
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)


def write_exp(path, parts):
    """A CSPUD archive (exp.encode_exp's layout) from {resource: file} on disk, written as it goes."""
    from exp_runtime.exp import ContentError
    ids = sorted(parts)
    if not ids or len(ids) > 65536 or not all(0 <= i <= 65535 for i in ids):
        raise ContentError('Invalid resource IDs')
    offset = 9 + 6 * len(ids)
    index = bytearray()
    for resource in ids:
        index += struct.pack('>HI', resource, offset)
        offset += 12 + Path(parts[resource]).stat().st_size
    if offset > 0xffffffff:
        raise ContentError('EXP exceeds the native 32-bit archive size')
    with open(path, 'wb') as out:
        out.write(b'CSPUD' + struct.pack('>I', len(ids)) + index)
        for resource in ids:
            size = Path(parts[resource]).stat().st_size
            out.write(struct.pack('>III', size, size, 0))
            with open(parts[resource], 'rb') as source:
                shutil.copyfileobj(source, out, 1 << 20)


def build(mirror, out, *, only=None, workers=3, progress=print):
    """Write `out` (the add-on's .exp) from `mirror` (claire_hart.Mirror); return a report. `only`: these scene folders
    alone (a check build; its rounds table still lists every round)."""
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes
    from exp_runtime.exp import Metadata
    if shutil.which('ffmpeg') is None:
        raise SystemExit('FFmpeg is needed for the sounds')
    root = mirror.scenes_dir
    folders = sorted(p.name for p in root.iterdir() if (p / 'hd' / f'{p.name}.json').exists())
    scenes = {folder: SceneData(root / folder) for folder in folders}
    report = dict(scenes=0, objects=0, unnamed=0)
    out = Path(out)
    work = Path(tempfile.mkdtemp(prefix='.chcrounds-', dir=out.parent))
    parts = {}

    def put(resource, data):
        path = work / f'{resource}.bin'
        path.write_bytes(data)
        parts[resource] = path

    try:
        spec = {'version': SPEC_VERSION, 'scenes': {}, 'sounds': {}, 'particles': {}, 'fonts': {}}
        from concurrent.futures import ProcessPoolExecutor
        below_normal()                  # (the workers take the build's priority: a long build mustn't slow the machine)
        wanted = [(n, folder) for n, folder in enumerate(folders) if only is None or folder in only]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            done = pool.map(scene_job, [root / folder for _, folder in wanted], chunksize=4)
            for (n, folder), (base, sprites, entry) in zip(wanted, done):
                scene = scenes[folder]
                put(BASE_FIRST + n, base)
                put(SPRITES_FIRST + n, sprites)
                entry['base'], entry['sprites'] = BASE_FIRST + n, SPRITES_FIRST + n
                spec['scenes'][folder] = entry
                report['scenes'] += 1
                report['objects'] += len(scene.objects)
                report['unnamed'] += sum(name == fallback_name(normal['image']) for name, normal, _, _ in scene.objects)
                if report['scenes'] % 100 == 0:
                    progress(f"{report['scenes']} scenes")
        spec['rounds'], unplaced = rounds_table(mirror, scenes)
        report['rounds'] = sum(len(r) for r in spec['rounds'].values())
        report['story objects'] = sum(len(entry[1]) for r in spec['rounds'].values() for entry in r)
        report['story objects without a sprite'] = unplaced
        spec['balance'] = json.loads((mirror.root / GAMEBALANCE).read_text(encoding='utf-8'))
        rows = {}
        with open(mirror.root / 'bundle_names.csv', encoding='utf-8-sig', newline='') as file:
            for row in csv.DictReader(file):
                if row['part'] == 'native':
                    rows.setdefault(row['real_path'], []).append(row)
        with tempfile.TemporaryDirectory() as folder:
            for i, name in enumerate(SOUNDS):
                ogg = next(mirror.root / r['local_path'] for r in rows[f'references/gamesfx/ogg/{name}'])
                put(SOUND_FIRST + i, wav(ogg, folder))
                spec['sounds'][name] = SOUND_FIRST + i
        particles = sorted({path for path, rs in rows.items() if path.startswith('particles/')
                            and any(r['ext'] == '.plist' for r in rs)})
        resource = PARTICLE_FIRST
        for path in particles:
            entry = []
            for ext in ('.plist', '.png'):
                found = [r for r in rows[path] if r['ext'] == ext]
                if found:
                    put(resource, (mirror.root / found[0]['local_path']).read_bytes())
                    entry.append(resource)
                    resource += 1
            spec['particles'][path.split('/', 1)[1]] = entry
        fonts = sorted(path for path, rs in rows.items() if path.startswith('font/Roboto') and any(r['ext'] == '.ttf'
                                                                                                  for r in rs))
        for i, path in enumerate(fonts):
            put(FONT_FIRST + i, (mirror.root / next(r for r in rows[path] if r['ext'] == '.ttf')['local_path']).read_bytes())
            spec['fonts'][path.rsplit('/', 1)[1]] = FONT_FIRST + i
        hud, spec['hud'] = hud_resources(mirror.root, rows)
        for resource, data in hud:
            put(resource, data)
        report['hud pieces'] = len(hud)
        tutorial, spec['tutorial'] = tutorial_resources(mirror.root, rows)
        for resource, data in tutorial:
            put(resource, data)
        put(SPEC, json.dumps(spec, separators=(',', ':')).encode('utf-8'))
        put(ADDON_RECORD, provides_bytes(ROUNDS_ID, ROUNDS_TITLE, ROUNDS_REVISION))
        put(1, Metadata(PACK_ID, 0, (ROUNDS_TITLE + ' (addon)',) * 5).to_bytes())
        write_exp(out, parts)
        report['resources'] = len(parts)
        report['bytes'] = out.stat().st_size
        return report
    finally:
        shutil.rmtree(work, ignore_errors=True)


# --- sharing the scenes' bases with the story add-on (2026-11-25) --------------------------------------------------------
def archive_index(path):
    """{resource: (offset of its bytes, length)} of an .exp archive on disk (exp.encode_exp's layout)."""
    with open(path, 'rb') as file:
        head = file.read(9)
        if head[:5] != b'CSPUD':
            raise ValueError(f'{path} is not an EXP archive')
        count, = struct.unpack('>I', head[5:9])
        index = file.read(6 * count)
        out = {}
        for i in range(count):
            resource, offset = struct.unpack('>HI', index[6 * i:6 * i + 6])
            file.seek(offset)
            size, = struct.unpack('>I', file.read(4))
            out[resource] = (offset + 12, size)
    return out


def read_resource(path, index, resource):
    offset, size = index[resource]
    with open(path, 'rb') as file:
        file.seek(offset)
        return file.read(size)


def share_bases(rounds_path, story_path, story_id, out_path, revision, title, rounds_id, spec_id=26000,
                story_spec=26998, progress=print):
    """A rounds add-on rewritten to take each scene's base from its story add-on where that holds the very same picture as
    the scene's backdrop (its spec's `scenes`: {folder: [resource, slice]}): the base resource dropped, the rounds spec's
    entry `base` made [story_id, resource] (desktop_claire_round.base_picture), the add-on record at `revision`. Bases the
    story add-on lacks or holds otherwise stay. Streams resource by resource, so a 1 GB add-on never sits in memory."""
    from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes
    rounds_index, story_index = archive_index(rounds_path), archive_index(story_path)
    spec = json.loads(read_resource(rounds_path, rounds_index, spec_id))
    story = json.loads(read_resource(story_path, story_index, story_spec))
    shared, kept, dropped = 0, 0, set()
    for folder, entry in spec['scenes'].items():
        backdrop = (story.get('scenes') or {}).get(folder)
        base = entry['base']
        if not isinstance(base, int) or not backdrop or backdrop[0] not in story_index:
            kept += 1
            continue
        if read_resource(rounds_path, rounds_index, base) == read_resource(story_path, story_index, backdrop[0]):
            entry['base'] = [story_id, backdrop[0]]
            dropped.add(base)
            shared += 1
        else:
            kept += 1
    out_path = Path(out_path)
    work = Path(tempfile.mkdtemp(prefix='.share-bases-', dir=out_path.parent))
    try:
        parts = {}
        for resource in rounds_index:
            if resource in dropped:
                continue
            path = work / f'{resource}.bin'
            if resource == spec_id:
                path.write_bytes(json.dumps(spec, separators=(',', ':')).encode('utf-8'))
            elif resource == ADDON_RECORD:
                path.write_bytes(provides_bytes(rounds_id, title, revision))
            else:
                offset, size = rounds_index[resource]
                with open(rounds_path, 'rb') as source, open(path, 'wb') as target:
                    source.seek(offset)
                    left = size
                    while left:
                        block = source.read(min(left, 1 << 20))
                        target.write(block)
                        left -= len(block)
            parts[resource] = path
        write_exp(out_path, parts)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    progress(f'bases shared with {story_id}: {shared}, kept: {kept}')
    return dict(shared=shared, kept=kept, bytes=out_path.stat().st_size)
