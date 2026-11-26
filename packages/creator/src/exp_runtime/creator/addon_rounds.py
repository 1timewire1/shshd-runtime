"""shshd-runtime: an add-on's hidden-object rounds, made in the Creator (CREATOR_ADDON_MAKER_PLAN.md stage 7; owner,
2026-11-26: layered pictures, as hidden-object games make them). A scene is a picture without its objects and each object
a transparent picture placed on it; a round is a scene played with some of its objects always listed. The add-on folder
keeps them in `_rounds.json` (the packer leaves `_` files out); packing writes the sequel's round spec (ROUNDS_SPEC: its
format, docs/ENGINE_ABI.md 5.6c) and a sprite pack a scene, so the round screen plays them as it plays User Test's.

The authoring record:
    {"version": 1,
     "rules": {"list_size": 6, "to_find": 12, "scoring": true, "powerups": "sequel"|"hint", "hint_refill_s": 45,
               "spam": true},
     "key_base": 31300,                                       (its rounds' keys: key_base + 1 on)
     "scenes": {"Office": {"base": 27100, "objects": [{"name": "Cup", "picture": 27101, "at": [x, y],
                                                      "list_picture": 27150?}],
                           "groups": [{"name": "Bird", "members": [3, 4, 5]}],       (counted: found in any order)
                           "list_size": 6?, "to_find": 9?}},
     "rounds": [{"scene": "Office", "title": "The Office", "always": [0, 2], "spotlight": false}]}
"""
import io
import json
import zlib

ROUNDS_SPEC = 27000                  # the round spec; the scenes' sprite packs follow it (27001 on)
PACKS_END = 27100                    # (to 27099: at most 99 scenes)
ROUNDS_JSON = '_rounds.json'
ADDON_KEY_BASE, KEY_END = 30800, 32768
DEFAULT_RULES = {'list_size': 6, 'to_find': 12, 'scoring': True, 'powerups': 'sequel', 'hint_refill_s': 45,
                 'spam': True}


def default_key_base(addon_id):
    """Its rounds' keys: 100 from a base by its id, 30800-32699, clear of Claire Hart's (below 30800). The maker may move
    it (two add-ons' rounds mustn't share keys)."""
    return ADDON_KEY_BASE + zlib.crc32(addon_id.encode('utf-8')) % 19 * 100


def empty(addon_id):
    return {'version': 1, 'rules': dict(DEFAULT_RULES), 'key_base': default_key_base(addon_id), 'scenes': {}, 'rounds': []}


def round_key(record, index):
    return record['key_base'] + 1 + index


def _size(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as picture:
        return picture.size


def problems(record, held):
    """What keeps the rounds from playing: pictures the add-on lacks (`held`), objects placed off their scene, rounds
    naming missing scenes or objects, keys out of range."""
    out = []
    base = record.get('key_base')
    if type(base) is not int or not ADDON_KEY_BASE <= base or base + 100 > KEY_END:
        out.append(f'the rounds\' keys start from 30800 to {KEY_END - 100}')
    for name, scene in record.get('scenes', {}).items():
        if scene.get('base') not in held:
            out.append(f'scene {name}: its picture is missing')
        objects = scene.get('objects', [])
        if not objects:
            out.append(f'scene {name}: it has no objects')
        for k, obj in enumerate(objects):
            if obj.get('picture') not in held:
                out.append(f'scene {name}: {obj.get("name") or k}\'s picture is missing')
            if obj.get('list_picture') is not None and obj['list_picture'] not in held:
                out.append(f'scene {name}: {obj.get("name") or k}\'s list picture is missing')
            if not (obj.get('name') or '').strip():
                out.append(f'scene {name}: object {k} has no name')
        grouped = [m for group in scene.get('groups', []) for m in group.get('members', [])]
        if len(grouped) != len(set(grouped)) or any(not 0 <= m < len(objects) for m in grouped):
            out.append(f'scene {name}: an object is in two groups, or a group names one it lacks')
        for group in scene.get('groups', []):
            if len(group.get('members', [])) < 2:
                out.append(f'scene {name}: group {group.get("name")} counts fewer than two objects')
        listed = len(objects) - len(grouped) + len(scene.get('groups', []))
        to_find = scene.get('to_find', record['rules'].get('to_find'))
        if listed and to_find and to_find > listed:
            out.append(f'scene {name}: it asks for {to_find} finds but has {listed} things to find')
    for k, entry in enumerate(record.get('rounds', [])):
        scene = record.get('scenes', {}).get(entry.get('scene'))
        if scene is None:
            out.append(f'round {k + 1}: its scene {entry.get("scene")!r} is missing')
            continue
        if any(not 0 <= i < len(scene.get('objects', [])) for i in entry.get('always', [])):
            out.append(f'round {k + 1}: an object always listed isn\'t in its scene')
    if len(record.get('scenes', {})) > PACKS_END - ROUNDS_SPEC - 1:
        out.append(f'at most {PACKS_END - ROUNDS_SPEC - 1} scenes')
    if len(record.get('rounds', [])) > 99:
        out.append('at most 99 rounds')
    return out


def build(record, read):
    """{resource: bytes}: the round spec (ROUNDS_SPEC) and a sprite pack a scene (27001 on), from the authoring record;
    `read(number)` gives a picture's bytes. Objects keep their order (a round's `always` and a group's `members` are
    their places), each group adding its counted whole after them."""
    from exp_runtime.claire_rounds import encode_sprite_pack
    rules = dict(DEFAULT_RULES, **record.get('rules', {}))
    spec = {'version': 1, 'rules': {'list_size': rules['list_size'], 'to_find': rules['to_find'],
                                    'scoring': bool(rules['scoring'])},
            'scenes': {}, 'rounds': {}}
    if rules['powerups'] == 'hint':
        spec['rules'].update(powerups='hint', hint_refill_s=rules['hint_refill_s'])
    if not rules['spam']:
        spec['rules']['spam'] = False
    out = {}
    for n, (name, scene) in enumerate(record.get('scenes', {}).items()):
        pack = ROUNDS_SPEC + 1 + n
        files, objects, grouped = [], [], {}
        for group in scene.get('groups', []):
            for member in group['members']:
                grouped[member] = group['name']
        for k, obj in enumerate(scene['objects']):
            data = read(obj['picture'])
            w, h = _size(data)
            files.append(data)
            entry = [len(files) - 1, w, h, round(obj['at'][0]), round(obj['at'][1])]
            objects.append([grouped.get(k, obj['name']), 'c' if k in grouped else 'o', entry, entry, [0, 0]])
        parts, counted = {}, []
        for group in scene.get('groups', []):
            objects.append([group['name'], 'w', None, objects[group['members'][0]][3], [0, 0]])
            whole = len(objects) - 1
            parts[str(whole)] = list(group['members'])
            counted.append(whole)
        entry = {'base': scene['base'], 'sprites': pack, 'size': list(_size(read(scene['base']))), 'objects': objects,
                 'parts': parts, 'counted': counted, 'close_up': None}
        pictures = {str(k): obj['list_picture'] for k, obj in enumerate(scene['objects'])
                    if obj.get('list_picture') is not None}
        if pictures:
            entry['list_pictures'] = pictures
        for key in ('list_size', 'to_find'):
            if scene.get(key):
                entry[key] = scene[key]
        spec['scenes'][name] = entry
        out[pack] = encode_sprite_pack(files)
    for k, entry in enumerate(record.get('rounds', [])):
        scene = record['scenes'][entry['scene']]
        groups = {m: g for g, group in enumerate(scene.get('groups', [])) for m in group['members']}
        always = []
        for i in entry.get('always', []):           # (a counted object's member: its whole is what's listed)
            listed = len(scene['objects']) + groups[i] if i in groups else i
            if listed not in always:
                always.append(listed)
        spec['rounds'][str(round_key(record, k))] = [entry['scene'], always, entry.get('title') or entry['scene'],
                                                     1 if entry.get('spotlight') else 0]
    out[ROUNDS_SPEC] = json.dumps(spec, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return out


def manifest_part(record):
    """The manifest's `rounds` for these rounds (the sequel's rules, its screen)."""
    return {'spec': ROUNDS_SPEC, 'key_base': record['key_base'], 'key_count': 100, 'rules': 'shadows'}
