"""shshd-runtime: an episode split out of a pack (owner, 2026-12-05), resource 9 (SCHEMA.md "Split episode extension").

A pack holding several stories (a season set with a chapter menu, or an episode with a side story) is split into one
episode per story (`reference/PACK_SPLITTING_PLAN.md`). Each split episode keeps the pack's scripts byte for byte, so
a save made in the pack plays on in it, and carries this record saying how it plays its one story:

    {format, version, pack: {sha256, name, pack_id, episode_id}, answers: [[scene, pc, value]...],
     ends: [[scene, pc]...], scripts: [id...] or absent, category: str or absent, order: number or absent}

* `answers`: the pack's own menus that pick the story (the chapter menu, a "Which story?" menu), each answered for the
  player with `value` (the option's script value) when the choice at `pc` in script `scene` comes up. Until the last
  of them is answered the pack's lines before it (its "two stories this week!" introduction) are passed unseen.
* `ends`: choices where the story is over and the pack would offer what's next ("Replay chapter / Play next chapter /
  Chapter select", "Play 'A Christmas Curse.' / Return to the main menu."): the episode ends there instead.
* `scripts`: when present, the story's scripts; a scene load of any other script (the next story of a pack that plays
  its stories in a row) ends the episode instead.
* `category`, `order`: where the episode is listed (episode_index.episode_category, sort_key), for a story no catalog
  knows (a side story listed beside its main story, the Magic School ones under Magic School).

The record is MAGIC, then UTF-8 JSON. Native players and upstream exp-runtime never read resource 9.
"""
import json

from .exp import ContentError

RESOURCE = 9
MAGIC = b'SHSHD-SPLIT\0'
FORMAT = 'shshd-split'
VERSION = 1
MAX_ENTRIES = 64


def _word(value, where, low=0, high=0xffff):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{where} must be a number from {low} to {high}')
    return value


def _rows(value, width, where):
    if not isinstance(value, list) or len(value) > MAX_ENTRIES:
        raise ValueError(f'{where} must be a list of at most {MAX_ENTRIES} entries')
    rows = []
    for row in value:
        if not isinstance(row, list) or len(row) != width:
            raise ValueError(f'each of {where} must be {width} numbers')
        scene, pc = _word(row[0], f'{where} scene', 25000, 25999), _word(row[1], f'{where} pc')
        rows.append([scene, pc] + ([_word(row[2], f'{where} value', -0x8000, 0x7fff)] if width == 3 else []))
    return rows


def normalize(record):
    """The record, checked. Raises ValueError."""
    if not isinstance(record, dict) or record.get('format') != FORMAT or record.get('version') != VERSION:
        raise ValueError('unsupported split episode record')
    unknown = set(record) - {'format', 'version', 'pack', 'answers', 'ends', 'scripts', 'category', 'order'}
    if unknown:
        raise ValueError(f'a split episode record has no {", ".join(sorted(unknown))}')
    pack = record.get('pack')
    if (not isinstance(pack, dict) or set(pack) != {'sha256', 'name', 'pack_id', 'episode_id'}
            or not isinstance(pack['sha256'], str) or len(pack['sha256']) != 64
            or not isinstance(pack['name'], str) or not pack['name']):
        raise ValueError('pack must name the split pack: {sha256, name, pack_id, episode_id}')
    out = dict(format=FORMAT, version=VERSION,
               pack=dict(sha256=pack['sha256'], name=pack['name'], pack_id=_word(pack['pack_id'], 'pack_id'),
                         episode_id=_word(pack['episode_id'], 'episode_id')),
               answers=_rows(record.get('answers', []), 3, 'answers'), ends=_rows(record.get('ends', []), 2, 'ends'))
    if record.get('scripts') is not None:
        scripts = record['scripts']
        if not isinstance(scripts, list) or not scripts or len(scripts) > 1000:
            raise ValueError('scripts must be a list of script ids')
        out['scripts'] = sorted({_word(s, 'scripts', 25000, 25999) for s in scripts})
    if record.get('category') is not None:
        if not isinstance(record['category'], str) or not 0 < len(record['category']) <= 80:
            raise ValueError('category must be a short label')
        out['category'] = record['category']
    if record.get('order') is not None:
        order = record['order']
        if type(order) not in (int, float) or not 0 <= order <= 0xffff:
            raise ValueError('order must be a number from 0 to 65535')
        out['order'] = order
    if not out['answers'] and not out['ends'] and 'scripts' not in out:
        raise ValueError('a split episode record says how its story starts or ends')
    return out


def split_bytes(record):
    """Resource 9's payload for `record`."""
    return MAGIC + json.dumps(normalize(dict(record, format=FORMAT, version=VERSION)),
                              separators=(',', ':')).encode('utf-8')


def split_record(archive):
    """The archive's split record, None without one. Raises ContentError for a malformed record."""
    if RESOURCE not in archive.entries:
        return None
    data = archive.read(RESOURCE)
    if not data.startswith(MAGIC):
        return None
    try:
        return normalize(json.loads(data[len(MAGIC):]))
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ContentError(f'Invalid split episode record: {error}') from error


def import_fields(archive):
    """What the library keeps of a split episode, read at import: {split: {sha256, name, pack_id, episode_id}} (the pack it
    came from) and its category and order where it has them, or {}. A malformed record refuses the import
    (ContentError), as a malformed episode version does."""
    record = split_record(archive)
    if record is None:
        return {}
    return dict(split=dict(record['pack']), **{key: record[key] for key in ('category', 'order') if key in record})


def table_name(record):
    """The file name an episode's tables are kept under (score_lines_data's trophies and bonus gates, promo_lines'
    lists): a split episode's pack's, whose scripts it plays byte for byte; any other episode's own."""
    split = record.get('split') if isinstance(record, dict) else None
    if isinstance(split, dict) and isinstance(split.get('name'), str) and split['name']:
        return split['name']
    return record.get('name', '') if isinstance(record, dict) else ''
