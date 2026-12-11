"""shshd-runtime: an episode split out of a pack (owner, 2026-12-05), resource 9 (SCHEMA.md "Split episode extension").

A pack holding several stories (a season set with a chapter menu, or an episode with a side story) is split into one
episode per story (`reference/PACK_SPLITTING_PLAN.md`). Each split episode keeps the pack's scripts byte for byte, so
a save made in the pack plays on in it, and carries this record saying how it plays its one story:

    {format, version, pack: {sha256, name, pack_id, episode_id}, answers: [[scene, pc, value]...],
     ends: [[scene, pc]...], scripts: [id...] or absent, category: str or absent, order: number or absent,
     art: {addon, map: [[resource, shared]...], variant: 'hd' or 'standard' or absent} or absent}

* `answers`: the pack's own menus that pick the story (the chapter menu, a "Which story?" menu), each answered for the
  player with `value` (the option's script value) when the choice at `pc` in script `scene` comes up. Until the last
  of them is answered the pack's lines before it (its "two stories this week!" introduction) are passed unseen.
* `ends`: choices where the story is over and the pack would offer what's next ("Replay chapter / Play next chapter /
  Chapter select", "Play 'A Christmas Curse.' / Return to the main menu."): the episode ends there instead.
* `scripts`: when present, the story's scripts; a scene load of any other script (the next story of a pack that plays
  its stories in a row) ends the episode instead.
* `category`, `order`: where the episode is listed (episode_index.episode_category, sort_key), for a story no catalog
  knows (a side story listed beside its main story, the Magic School ones under Magic School).
* `art`: {addon, map: [[resource, shared]...]}, where the pack's art went to the library's shared art add-on
  (split_art.py; Cause of Death, COD_SPLIT_SORT_PLAN.md decision 4): each of the pack's episode-bank resources, which
  the episode no longer holds, is that add-on's resource `shared`. The episode also requires the add-on (resource 4).
  `variant`: the release the pack's art is (HD or standard), which the episode's own pictures no longer tell (SHS's
  HD twins and SD Portraits go by it).

The record is MAGIC, then UTF-8 JSON. Native players and upstream exp-runtime never read resource 9.
"""
import json
import re

from .exp import ContentError

RESOURCE = 9
MAGIC = b'SHSHD-SPLIT\0'
FORMAT = 'shshd-split'
VERSION = 1
MAX_ENTRIES = 64
MAX_ART = 8192
SHARED_ART = 50000              # the shared numbers' start (split_art.FIRST): clear of an add-on's own records
ADDON_ID = re.compile('[a-z0-9][a-z0-9-]{0,31}')
VARIANTS = ('hd', 'standard')       # (the release the pack's art is: episode_index.image_variant)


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


def _art(art):
    if (not isinstance(art, dict) or not {'addon', 'map'} <= set(art) <= {'addon', 'map', 'variant'}
            or not isinstance(art['addon'], str) or not ADDON_ID.fullmatch(art['addon'])
            or art.get('variant', 'hd') not in VARIANTS):
        raise ValueError('art must be {addon, map, variant (hd or standard) or absent}')
    pairs = art['map']
    if not isinstance(pairs, list) or not 0 < len(pairs) <= MAX_ART:
        raise ValueError(f'art map must list 1 to {MAX_ART} resources')
    rows = []
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError('each art map entry must be [resource, shared]')
        rows.append([_word(pair[0], 'an art resource', 26000), _word(pair[1], 'a shared art resource', SHARED_ART)])
    if len({resource for resource, _ in rows}) != len(rows):
        raise ValueError('an art resource is mapped twice')
    return dict(addon=art['addon'], map=sorted(rows), **({'variant': art['variant']} if 'variant' in art else {}))


def normalize(record):
    """The record, checked. Raises ValueError."""
    if not isinstance(record, dict) or record.get('format') != FORMAT or record.get('version') != VERSION:
        raise ValueError('unsupported split episode record')
    unknown = set(record) - {'format', 'version', 'pack', 'answers', 'ends', 'scripts', 'category', 'order', 'art'}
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
    if record.get('art') is not None:
        out['art'] = _art(record['art'])
    if not out['answers'] and not out['ends'] and 'scripts' not in out:
        raise ValueError('a split episode record says how its story starts or ends')
    return out


def split_bytes(record):
    """Resource 9's payload for `record`."""
    return MAGIC + json.dumps(normalize(dict(record, format=FORMAT, version=VERSION)),
                              separators=(',', ':')).encode('utf-8')


# Splits made before a fix to their pack's table: (pack file name, answers as made) -> the answers the story needs.
# A New Start 3's Paige's Nightmare After Christmas (2026-12-11): the second half's menu has four entries and Paige's is
# reached through the fourth (Holiday Special's), but splits were made answering a fifth, so the menu was shown.
REPAIRS = {
    ('A_New_Start_Season_3.exp', ((25001, 108, 1), (25001, 132, 1), (25001, 219, 4), (25017, 104, 1))):
        [[25001, 108, 1], [25001, 132, 1], [25001, 219, 3], [25017, 104, 1]],
}

# Scripts a split keeps only for the menu that starts its story, whose own lines are another story's: (pack file name,
# answers) -> those scripts. unread doesn't count them, or the split could never be read whole. Paige's Nightmare After
# Christmas in A New Start 3 starts at Holiday Special's script's menu (25017) and is told in 25018.
MENU_ONLY_SCRIPTS = {
    ('A_New_Start_Season_3.exp', ((25001, 108, 1), (25001, 132, 1), (25001, 219, 3), (25017, 104, 1))): (25017,),
}


def menu_only_scripts(record):
    """The scripts split record `record` keeps only for a menu (MENU_ONLY_SCRIPTS), else ()."""
    key = (record.get('pack') or {}).get('name'), tuple(tuple(answer) for answer in record.get('answers', ()))
    return MENU_ONLY_SCRIPTS.get(key, ())


def split_record(archive):
    """The archive's split record, None without one (REPAIRS applied). Raises ContentError for a malformed record."""
    if RESOURCE not in archive.entries:
        return None
    data = archive.read(RESOURCE)
    if not data.startswith(MAGIC):
        return None
    try:
        record = normalize(json.loads(data[len(MAGIC):]))
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ContentError(f'Invalid split episode record: {error}') from error
    mended = REPAIRS.get((record['pack'].get('name'), tuple(tuple(answer) for answer in record['answers'])))
    if mended is not None:
        record['answers'] = [list(answer) for answer in mended]
    return record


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
