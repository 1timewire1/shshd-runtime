"""shshd-runtime: Move to add-on (CREATOR_ADDON_MAKER_PLAN.md stage 4; owner, 2026-11-26: a project's scope can change
midway). An episode project's embedded pictures and sounds go into an add-on folder (addon_folder.py), and the project
takes them from the add-on by reference, as User Test's converter does: the episode gets small, and other episodes can share
the files.

A moved file keeps its number when the add-on has it free (or holds the very same file), so nothing in the project
changes but the asset. When the add-on's number is taken by another file (a second episode moved into the same add-on),
the file takes a free number of its kind, and the project's references follow it: in nodes (`asset`, `portrait`, their
parameters' pictures and sounds), characters, emoticons and optional art. A file whose number also turns up anywhere
else in the project stays embedded, and the report says so, rather than risk a reference left behind. Cutscene specs stay
embedded: they name other files by number, and follow a file that takes a new one.

A character's own five-face set becomes a look in the add-on (its faces portraits there), and the character takes the
look: an add-on's five faces are a look, which the player reads from any add-on the episode needs (content.py
`_required_look`; 2026-11-26). Faces nothing else uses leave the project.
"""
from dataclasses import asdict

from .addon_folder import GENERATED
from .cutscenes import read_project_spec, spec_bytes
from .model import Asset, ProjectError, is_audio, is_image

# Node parameters that hold a picture or sound's number (music, sound, journal_updated, Reflex rounds' icons, the catch
# game's items, a cutscene's spec)
ASSET_PARAMS = ('resource', 'then_loop', 'icon', 'sound', 'picture', 'spec', 'right', 'wrong', 'skull')


def expression_sets(project):
    """{number: character name} of the pictures in characters' own five-face sets: the compiler packs those from the
    project (an add-on's five faces are a look instead, made in its window), so they stay."""
    out = {}
    for c in project.characters:
        if c.expressions and any(value is not None for value in c.expressions):
            variants = [value if value is not None else c.portrait for value in c.expressions]
            portrait = c.portrait if c.portrait is not None else -1
            if not all(value == portrait + i for i, value in enumerate(variants)):
                out.update({value: c.name for value in variants if value is not None})
    return out


def _kind(project, asset):
    """The add-on kind an embedded asset goes in as, by how the project uses it."""
    number = asset.id
    if is_audio(asset.data):
        music = any(node.kind == 'music' and number in (node.params.get('resource'), node.params.get('then_loop'))
                    for node in project.nodes)
        return 'music' if music else 'sound'
    if not is_image(asset.data):
        return None                                         # (a cutscene spec, or anything else: kept)
    if any(number == c.portrait or number in c.expressions for c in project.characters) or \
            any(node.kind == 'dialogue' and node.portrait == number for node in project.nodes):
        return 'portrait'
    if any(node.kind == 'background' and node.asset == number for node in project.nodes):
        return 'backdrop'
    return 'picture'


def _suffix(data):
    if data[:4] == b'RIFF':
        return '.wav'
    if data[:4] == b'OggS':
        return '.ogg'
    if is_audio(data):
        return '.mp3'
    return '.jpg' if data[:2] == b'\xff\xd8' else '.png'


def _mentions(value, number):
    """How many times the whole number `number` appears in `value` (a project record's part)."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return int(value == number)
    if isinstance(value, dict):
        return sum(_mentions(v, number) for v in value.values()) + sum(1 for k in value if k == str(number))
    if isinstance(value, (list, tuple)):
        return sum(_mentions(v, number) for v in value)
    return 0


def _params_remap(params, old, new):
    count = 0
    for key, value in list(params.items()):
        if key in ASSET_PARAMS and type(value) is int and value == old:
            params[key] = new
            count += 1
        elif isinstance(value, dict):
            count += _params_remap(value, old, new)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    count += _params_remap(item, old, new)
    return count


def renumber(project, old, new, *, dry_run=False):
    """Point the project's known references to asset `old` at `new`. Returns how many it found (and, unless `dry_run`,
    changed). A dry run works on a copy."""
    if dry_run:
        from copy import deepcopy
        project = deepcopy(project)
    count = 0
    for node in project.nodes:
        if node.asset == old:
            node.asset, count = new, count + 1
        if node.portrait == old:
            node.portrait, count = new, count + 1
        count += _params_remap(node.params, old, new)
    for character in project.characters:
        if character.portrait == old:
            character.portrait, count = new, count + 1
        for k, value in enumerate(character.expressions):
            if value == old:
                character.expressions[k], count = new, count + 1
    for k, value in enumerate(project.emoticons):
        if value == old:
            project.emoticons[k], count = new, count + 1
    for addon, pictures in project.optional_art.items():
        if str(old) in pictures:
            pictures[str(new)] = pictures.pop(str(old))
            count += 1
    return count


def _renumber_cutscenes(project, old, new):
    """Point the project's own cutscenes (their shots, overlays and sounds) at `new` where they name `old`."""
    for asset in project.assets:
        spec = read_project_spec(asset)
        if spec is None:
            continue
        named = [(item, key) for part, key in (('shots', 'image'), ('overlays', 'image'), ('sounds', 'sound'))
                 for item in spec.get(part, ()) if item.get(key) == old]
        for item, key in named:
            item[key] = new
        if named:
            asset.data = spec_bytes(spec)


def _faces_to_looks(project, folder, ids, report):
    """Each character's own five-face set (all embedded, and in `ids` when given) as a look in the add-on: its faces go in
    as portraits, the character's portrait becomes the look, and faces nothing else names leave the project."""
    assets = {asset.id: asset for asset in project.assets}
    for c in project.characters:
        if not c.expressions or not any(value is not None for value in c.expressions):
            continue
        variants = [value if value is not None else c.portrait for value in c.expressions]
        portrait = c.portrait if c.portrait is not None else -1
        if all(value == portrait + i for i, value in enumerate(variants)):
            continue                                       # (a native bank's five: nothing of the project's)
        if ids is not None and not set(variants) <= set(ids):
            continue
        if any(value not in assets or assets[value].data is None or not is_image(assets[value].data) for value in variants):
            report['kept'].append((portrait, f'{c.name}: a five-face set not all embedded pictures stays'))
            continue
        look_number = 30000 + 5 * len(folder.looks)
        if any(n in assets for n in range(look_number, look_number + 5)):
            report['kept'].append((portrait, f'{c.name}: the project holds a number the look would take, so the faces '
                                             'stay'))
            continue
        placed = {}
        for value in dict.fromkeys(variants):
            data = assets[value].data
            placed[value] = folder.add('portrait', data, _suffix(data), f'{c.name} {assets[value].name}')
            report['bytes'] += len(data)
        number = folder.add_look(c.name, [placed[value] for value in variants])
        c.portrait, c.expressions = number, []
        project.assets.append(Asset(number, f'{c.name} (look)', None, folder.addon_id))
        report['looks'].append((c.name, number, [placed[value] for value in variants]))
        record = asdict(project)
        record.pop('assets')
        for value in placed:
            if _mentions(record, value) == 0:
                project.assets.remove(assets[value])


def movable(project):
    """The embedded assets Move to add-on can take: [(asset, kind)]."""
    if project.native:
        return []
    faces = expression_sets(project)          # (they go as looks: _faces_to_looks)
    return [(asset, _kind(project, asset)) for asset in project.assets
            if asset.data is not None and asset.id not in faces and _kind(project, asset) is not None]


def move_to_addon(project, folder, ids=None):
    """Move the project's embedded pictures and sounds (those numbered in `ids`, or all) into the add-on `folder` (an
    AddonFolder of the project's game). Returns a report: {'moved': [(old, new, kind)], 'kept': [(number, why)],
    'bytes': bytes moved}. The project then needs the add-on (declared at the folder's revision)."""
    if project.native:
        raise ProjectError('An imported original episode keeps its own files.')
    if folder.game != project.game:
        raise ProjectError(f'The add-on is for {folder.game}; the project is {project.game}.')
    report = {'moved': [], 'kept': [], 'bytes': 0, 'looks': []}
    for asset in project.assets:
        if asset.data is not None and _kind(project, asset) is None and (ids is None or asset.id in ids):
            report['kept'].append((asset.id, f'{asset.name}: a cutscene names its pictures by number, so it stays'))
    _faces_to_looks(project, folder, ids, report)
    record = asdict(project)
    record.pop('assets')
    taken = {asset.id for asset in project.assets}
    for asset, kind in movable(project):
        if ids is not None and asset.id not in ids:
            continue
        number = asset.id
        held = folder.entries.get(number)
        same = held is not None and folder.read(number) == asset.data
        if held is not None and not same or number in GENERATED:
            new = folder.next_number(kind, avoid=taken, block=5 if kind == 'portrait' else 1)   # (its own stay)
            found = renumber(project, number, new, dry_run=True)
            if found != _mentions(record, number):
                report['kept'].append((number, f'{asset.name}: its number is used somewhere Move to add-on does not '
                                               'follow, so it stays in the project'))
                continue
        else:
            new = number
        if not same or new != number:
            folder.add(kind, asset.data, _suffix(asset.data), asset.name, number=new)
        if new != number:
            renumber(project, number, new)
            _renumber_cutscenes(project, number, new)       # (they went on naming the old number: audit CRE-10)
        index = project.assets.index(asset)
        project.assets[index] = Asset(new, asset.name, None, folder.addon_id)
        taken.discard(number)
        taken.add(new)
        report['moved'].append((number, new, kind))
        report['bytes'] += len(asset.data)
    if report['moved'] or report['looks']:
        from .addons import require_addon
        require_addon(project, folder.addon_id, int(folder.about.get('revision', 1)))
    return report
