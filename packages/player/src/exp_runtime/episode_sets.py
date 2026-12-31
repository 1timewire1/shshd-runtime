"""shshd-runtime: which episodes of a game's sets the library lacks (owner, 2026-12-31; ROADMAP 3.90): the answer of the lists'
Restore, and of Data Management's Missing Episodes.

`episode_sets_data.SETS` lists each game's episodes by On Demand's categories (tools/export_episode_sets.py): SHS's and CoD's own,
and each add-on game's, asked about only as that game. An episode is the pack and number in its file, whichever release it is (HD
or standard); its title tells apart the few that share those. A pack of several stories and the episodes Split Packs makes of it
are the same stories, so either will do.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NEWER = 'Newer Versions'
TITLE = 'Missing Episodes'
NONE_TITLE, NONE_TEXT = 'No Missing Episodes', 'Every episode this app knows of is in your library.'
PART = 'Its {} is missing'
# The standard release's numbers for an episode that HD numbers another way: (pack, number, plain title) -> HD's.
SAME = {(1201, 6, 'season1anewstart'): (7, 220), (301, 63, '63howtofightnerdy'): (401, 63)}


@dataclass(frozen=True)
class Missing:
    title: str
    note: str = ''              # its row's second line: the part of a pack that's gone, or the version held
    version: int = 0            # (NEWER's: the version there is)


@dataclass
class Group:
    title: str
    size: int                   # how many episodes the set has
    episodes: list = field(default_factory=list)

    @property
    def whole(self):
        return self.title != NEWER and len(self.episodes) == self.size


def _plain(title):
    return re.sub(r'[^0-9a-z]+', '', title.casefold())


class _Held:
    """The stories a library's records are."""

    def __init__(self, records, names, bundles):
        """`names`: {(pack, number): how many of the game's stories have it}; `bundles`: a pack's own (pack, number) -> its
        stories'."""
        self.names, self.by_key, self.within = names, {}, set()
        for record in records:
            key = record.get('pack_id'), record.get('episode_id')
            key = SAME.get((*key, _plain((record.get('titles') or [''])[0])), key)
            self.by_key.setdefault(key, []).append(record)
            if not record.get('split'):
                self.within.update(bundles.get(key, ()))

    def find(self, pack, number, title):
        """The records that are this story, or [] (those of a pack holding it aside: `has`)."""
        found = self.by_key.get((pack, number), [])
        if self.names.get((pack, number), 0) < 2:
            return found
        title = _plain(title)               # (as the lists show it: without a number before it, CoD's Volume One with its story's)
        theirs = [(r, _plain((r.get('titles') or [''])[0])) for r in found]
        return [r for r, own in theirs if own.endswith(title) or title.startswith(own)]

    def has(self, pack, number, title):
        return bool(self.find(pack, number, title)) or (pack, number) in self.within and self.names.get((pack, number), 0) < 2


def table(key):
    """(the sets, the packs of several stories) of the game `key` ('shs', 'cod' or an add-on game's 'shs/nr'), or None for a
    game this app has no list of."""
    from .episode_sets_data import BUNDLES, SETS
    return (SETS[key], BUNDLES.get(key, {})) if key in SETS else None


def missing(records, key):
    """[Group] of what `records` (a library's) lack of the game `key`'s sets, in On Demand's order, then the episodes with a
    newer version; [] with nothing missing, None for a game without a list."""
    found = table(key)
    if found is None:
        return None
    sets, bundles = found
    names, own = {}, set()
    for _, episodes in sets:
        for pack, number, title, *more in episodes:
            own.add((pack, number, title))
            for part in ((pack, number, title), *(more[1] if len(more) > 1 else ())):
                names.setdefault(part[:2], set()).add(_plain(part[2]))
    held = _Held(records, {key: len(titles) for key, titles in names.items()}, bundles)
    groups, newer = [], Group(NEWER, 0)
    for set_title, episodes in sets:
        group = Group(set_title, len(episodes))
        for pack, number, title, *more in episodes:
            version, parts = more[0] if more else 0, more[1] if len(more) > 1 else ()
            copies = held.find(pack, number, title)
            if parts:
                copies = [r for r in copies if not r.get('split')]      # (one of its stories can have the pack's own number)
            if copies:
                have = max(record.get('revision') or 0 for record in copies)
                if version and have < version:
                    newer.episodes.append(Missing(title, f'Yours is version {have or 1}. Version {version} is out.', version))
                continue
            if not parts:
                if not held.has(pack, number, title):
                    group.episodes.append(Missing(title))
                continue
            gone = [part[2] for part in parts if not held.has(*part)]
            if gone:
                group.episodes.append(Missing(title, '' if len(gone) == len(parts) else
                                              PART.format(gone[0]) if len(gone) == 1 else
                                              f'{len(gone)} of its {len(parts)} stories are missing'))
        if group.episodes:
            groups.append(group)
    return groups + ([newer] if newer.episodes else [])


class MissingModel:
    """The missing episodes as an episode list's model (desktop_episode_list_hd, as all_episodes.AllEpisodesModel is one): a row
    per set, an entry per episode. `games`: [(the game's name before its sets or '', [Group])]."""

    chronological = flat_list = cod = False
    story_order = recent = sort = None
    mega_label = ''
    list_title = TITLE
    counted = 0
    FEW = 14                        # as many as fit a page are all shown; more start folded

    def __init__(self, games, library):
        from .episode_index import PickerRow
        self.library, self.rows, self.records, self.missing = library, [], [], {}
        for game, groups in games:
            for group in groups:
                entries = []
                for episode in group.episodes:
                    record = {'id': f'missing:{len(self.records)}', 'titles': [episode.title]}
                    self.missing[record['id']] = episode
                    self.records.append(record)
                    entries.append(record)
                title = f'{game}: {group.title}' if game and game != group.title else group.title
                self.rows.append(PickerRow(f'set:{len(self.rows)}', title + (' (All)' if group.whole and group.size > 1 else ''),
                                           tuple(entries)))
        if all(group.title == NEWER for _, groups in games for group in groups):
            self.list_title = NEWER
        self.by_id = {record['id']: record for record in self.records}
        self.position = {r['id']: (row, column) for row, entry in enumerate(self.rows)
                         for column, r in enumerate(entry.episodes)}

    def message(self, record_id):
        """What a tapped episode says."""
        episode = self.missing[record_id]
        if episode.version:
            return f'{episode.title}: version {episode.version} is out. Add its file with Add Content, below, to replace yours.'
        return f'{episode.title} isn\'t in your library. Add its file with Add Content, below.'

    def label(self, record):
        return self.missing[record['id']].title

    def subtitle(self, record):
        return self.missing[record['id']].note

    def has_info(self, record):
        return False

    def mark(self, record):
        return None

    dsi_mark = preview = want_preview = preview_soon = mark

    def waiting_preview(self):
        return False

    def release_previews(self):
        pass
