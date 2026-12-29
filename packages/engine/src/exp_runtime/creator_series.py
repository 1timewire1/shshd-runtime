"""shshd-runtime: series of episodes made in the Creator (ROADMAP 3.87; owner, 2026-12-28).

A series is the Creator's episodes with one pack number, in the order of their episode numbers, as the Creator Guide has had
writers number them since projects got packs of their own. Its name, where a part gives one, is in the part's authoring record
(resource 2's `series`) and kept in the library's record at import (content.authored_fields); the lists give a named series a
row of its own after User-Created Episodes, and Up Next (up_next.py) offers each part after the one before it.
"""
from .episode_index import USER_CREATED_LABEL, PickerRow, sort_key

MOST = 100                                              # characters of a series' name
# Pack numbers that name no series: every project's before v1.2.3, and the Creator's own test episodes'.
SHARED_PACKS = frozenset({30000, 30998, 30999})


def series_name(value):
    """A series' name as an authoring record gives it, or None: one line of text."""
    if not isinstance(value, str):
        return None
    name = ' '.join(value.split())
    return name if 0 < len(name) <= MOST else None


def series_of(record):
    """The pack number of the series `record` is a part of, None for an episode that isn't one the Creator made."""
    if record.get('category') != USER_CREATED_LABEL or record.get('pack_id') in SHARED_PACKS:
        return None
    return record.get('pack_id')


def series_names(records):
    """{pack: name} of the series among `records`: the first part's that gives one."""
    found = {}
    for record in sorted(records, key=lambda r: (r.get('episode_id') or 0, -(r.get('revision') or 0))):
        pack = series_of(record)
        if pack is not None and record.get('series'):
            found.setdefault(pack, record['series'])
    return found


def created_rows(records, key, title=USER_CREATED_LABEL):
    """The Creator's episodes as rows: those in no named series under `title` (`key`), then a row per series."""
    names, alone, parts = series_names(records), [], {}
    for record in sorted(records, key=sort_key):
        pack = series_of(record)
        (parts.setdefault(pack, []) if pack in names else alone).append(record)
    rows = [PickerRow(key, title, tuple(alone))] if alone else []
    return rows + [PickerRow(f'series:{pack}', names[pack], tuple(parts[pack]))
                   for pack in sorted(parts, key=lambda pack: (names[pack].casefold(), pack))]


def next_part(records, record):
    """The part after `record` in its series: the lowest episode number above its own among `records`, of two copies the
    newer. None after the last, or for an episode in no series."""
    pack = series_of(record)
    if pack is None:
        return None
    later = [(r['episode_id'], -(r.get('revision') or 0), -index, r) for index, r in enumerate(records)
             if series_of(r) == pack and r['episode_id'] > record['episode_id']]
    return min(later, key=lambda item: item[:3])[3] if later else None
