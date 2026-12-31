"""The game chooser's All Episodes list (ROADMAP 3.68; owner, 2026-12-09, from a playtester's idea): every game's
episodes in one list, on the chooser's card as its Episodes lists are (desktop_app_hd.ChooserList), in one of five sorts:

- **Reading Order:** SHS and Cause of Death read together as the owner's "SHS CoD Reading Order"
  spreadsheet reads them, row by row (joint_reading_order.JOINT, exported from it); each game's own Reading Order
  (episode_sorting.reading_order_rows) gives its episodes their places, and an episode that order slots in by date keeps
  its place after the one before it. SHS's own Reading Order headers (a header where the list moves into a season, CoD's
  episodes under the SHS season they're read in). Then each game's extras (Mega Packs, translations, Date Unknown) and every
  add-on game, by game. No cross-game order is guessed beyond the sheet's (owner: a modest list, not a timeline built on
  assumptions), but for `PLACED`.
- **Release Date:** a header per year, the episodes with a sourced date (episode_dates, cod/episodes, an add-on game's
  TRANSLATED_AIR_DATES) by date; the rest last, under their game. No date is estimated.
- **By Game** (the default; owner, 2026-12-09): SHS, CoD, then the add-on games, each in its own Episodes On Demand
  categories.
- **A-Z:** every title, numbering left out, as On Demand's A-Z.
- **Favorites** (ROADMAP 3.84): every game's starred episodes, then the rest, each in By Game's order.

Each row's second line names its game, then its category and airdate; an episode with an info card (CoD's store
listing, Claire Hart's cases...) has its info button, the card as its own game's list shows it. A tap acts as the game's own picker does
(Application.open_from_all_episodes): the game opens, a new episode starts, a saved one opens New Game / Continue.
"""
import re

from .episode_dates import RELEASE_DATES, REDUNDANT_BUNDLES
from .episode_index import PickerRow, format_airdate
from .episode_sorting import (ALL_EPISODES_SORTS, ALPHABETICAL, BY_GAME, FAVORITES, READING, RELEASE, alphabetical_rows,
                              favorite_rows, reading_order_rows)

TITLE = 'All Episodes'
SHORT = {'shs': 'SHS', 'cod': 'CoD'}
UNKNOWN = 'Date Unknown'
# A title's numbering, either game's ("01: ", "Season 1: ", "Chapter One: "), left out for A-Z as On Demand's A-Z
# leaves it (episode_sorting's two)
NUMBERING = re.compile(r'^(?:(?:(?:set|season)\s+)?\d+\s*:\s*|chapter\s+\w+\s*:\s*)', re.IGNORECASE)


class Source:
    """One game's part of the list: `key` (the chooser's: 'shs', 'cod', 'shs/nr'), `title`, `short` (its rows' second
    line), `model` (its own Episodes On Demand model, by category: episode_picker.PickerModel), and `dates` ({record id:
    ISO date}, the sourced ones). `reading` is SHS's or CoD's own Reading Order (rows, away), else None."""

    def __init__(self, key, title, short, model, dates, reading=None):
        self.key, self.title, self.short, self.model, self.dates, self.reading = key, title, short, model, dates, reading
        self.records = list(model.records)
        self.categories = {record['id']: row.title for row in model.rows for record in row.episodes if row.title}


def own_dates(base, records):
    """{record id: ISO date} of SHS's or CoD's own episodes (their researched release dates; none for a translation)."""
    if base == 'cod':
        from .cod.episodes import RELEASE_DATES as table
    else:
        table = RELEASE_DATES
    return {r['id']: table[r['titles'][0]] for r in records if not r.get('legacy') and r['titles'][0] in table}


def own_reading(base, records, mega_label='Mega Packs'):
    """SHS's or CoD's Reading Order (rows, away), as its On Demand sorts it (episode_picker.PickerModel._sorted_rows)."""
    if base == 'cod':
        from .cod.episodes import RELEASE_DATES as dates
        from .cod.reading_order import READING_ORDER, STORYLINES
        return reading_order_rows(records, dates, order=READING_ORDER, storylines=STORYLINES,
                                  opens=lambda storyline: True, titled=str,
                                  legacy_label=lambda record: record.get('category') or 'Legacy Game Episodes')
    return reading_order_rows(records, RELEASE_DATES, redundant_bundles=REDUNDANT_BUNDLES, mega_label=mega_label)


def _game_rows(source, placed=frozenset()):
    """A game's own categories as rows of this list, less those `placed` elsewhere (ids): each header names the game."""
    prefix = source.short
    rows = [(row, tuple(r for r in row.episodes if r['id'] not in placed)) for row in source.model.rows]
    return [PickerRow(f'{source.key}:{row.key}', f'{prefix}: {row.title}' if row.title else prefix, episodes)
            for row, episodes in rows if episodes]


# (pack id, episode id) of an add-on game's story read among SHS's: the title it comes just before, whose season it is in.
# King of Diss opens New Rules, never had a smartphone version, and the Classics go back to it: Kim and Nicole fight over
# Josh's leaving in Skate Video and Best Party Ever, and Lost Recipe names him (owner, 2026-12-30).
PLACED = {(31300, 1): '01: Making Some Dough'}


def reading_rows(sources):
    """Reading Order's rows (see the module's docstring)."""
    from .episode_reading_order import STORYLINES
    from .episode_sorting import opens_header, storyline_title
    from .joint_reading_order import JOINT
    rank = {entry: index for index, entry in enumerate(JOINT)}
    merged, extras = [], []
    for order, source in enumerate(source for source in sources if source.reading is not None):
        last, index = -1, 0
        for row in source.reading[0]:
            if not row.key.startswith('story:'):
                extras.append(PickerRow(f'{source.key}:{row.key}', f'{source.short}: {row.title}', tuple(row.episodes)))
                continue
            for record in row.episodes:
                found = rank.get((source.key, record['titles'][0]))
                last = found if found is not None else last
                merged.append(((last, order, index), source, record))
                index += 1
    placed, seasons = set(), {}
    if any(source.key == 'shs' for _, source, _ in merged):
        for source in sources:
            for record in source.records if source.reading is None else ():
                before = PLACED.get((record.get('pack_id'), record.get('episode_id')))
                if before is not None:
                    merged.append(((rank['shs', before], -1, 0), source, record))
                    placed.add(record['id'])
                    seasons[record['id']] = STORYLINES[before]
    merged.sort(key=lambda item: item[0])
    rows, current = [], None
    for _, source, record in merged:
        storyline = STORYLINES.get(record['titles'][0]) if source.key == 'shs' else seasons.get(record['id'])
        # (as SHS's own: a header where the list moves into a season; Football's episodes and CoD's stay where they are)
        if not rows or (storyline is not None and storyline != current and opens_header(storyline)):
            current = storyline
            rows.append([f'story:{len(rows)}', storyline_title(storyline) if storyline else source.title, []])
        rows[-1][2].append(record)
    result = [PickerRow(key, title, tuple(episodes)) for key, title, episodes in rows]
    result += extras
    for source in sources:
        if source.reading is None:
            result += _game_rows(source, placed)
    return result


def release_rows(sources):
    """Release Date's rows: a header per year, the dated episodes by date (then by game, then as their lists order them);
    each game's undated episodes after, under its own header."""
    dated, undated = [], []
    for order, source in enumerate(sources):
        rest = []
        for index, record in enumerate(r for row in source.model.rows for r in row.episodes):
            date = source.dates.get(record['id'])
            if date:
                dated.append((date, order, index, record))
            else:
                rest.append(record)
        if rest:
            undated.append(PickerRow(f'unknown:{source.key}', f'{source.short}: {UNKNOWN}', tuple(rest)))
    dated.sort(key=lambda item: item[:3])
    years = {}
    for date, *_, record in dated:
        years.setdefault(date[:4], []).append(record)
    return [PickerRow(f'year:{year}', year, tuple(records)) for year, records in years.items()] + undated


def game_rows(sources):
    """By Game's rows: each game's own categories, the game named in each header."""
    return [row for source in sources for row in _game_rows(source)]


def az_rows(sources, label):
    return alphabetical_rows([r for source in sources for r in source.records], label, NUMBERING)


class AllEpisodesModel:
    """The list's model, as HdEpisodeList reads one (episode_picker.PickerModel's shape): its rows in `sort`, and each
    record's title, mark and read share from its own game's model. `library` is the one whose HD art the list wears."""

    chronological = False
    flat_list = False
    story_order = None
    recent = None
    mega_label = 'Mega Packs'
    list_title = TITLE
    sorts = ALL_EPISODES_SORTS

    def __init__(self, sources, library, sort=BY_GAME, starred=()):
        self.sources, self.library, self.starred = sources, library, frozenset(starred)
        self.source_of = {record['id']: source for source in sources for record in source.records}
        self.by_id = {record['id']: record for source in sources for record in source.records}
        self.records = list(self.by_id.values())
        self.sort = None
        self.set_sort(sort)

    def set_sort(self, sort):
        if sort not in ALL_EPISODES_SORTS:
            sort = BY_GAME                  # (the list's first sort; owner, 2026-12-09: By Game or Release Date first)
        self.sort = sort
        self.rows = {READING: lambda: reading_rows(self.sources), RELEASE: lambda: release_rows(self.sources),
                     BY_GAME: lambda: game_rows(self.sources),
                     FAVORITES: lambda: favorite_rows(game_rows(self.sources), self.starred),
                     ALPHABETICAL: lambda: az_rows(self.sources, self.label)}[sort]()
        self.position = {r['id']: (row, column) for row, entry in enumerate(self.rows)
                         for column, r in enumerate(entry.episodes)}

    def game(self, record_id):
        """The chooser key of the game an episode is in."""
        return self.source_of[record_id].key

    def label(self, record):
        return self.source_of[record['id']].model.label(record)

    def subtitle(self, record):
        source = self.source_of[record['id']]
        date = source.dates.get(record['id'])
        category = source.categories.get(record['id'], '')
        return ' - '.join(part for part in (source.short, category.upper(),
                                            f'Airdate: {format_airdate(date)}' if date else '') if part)

    def mark(self, record):
        return self.source_of[record['id']].model.mark(record)

    def mark_color(self, record):
        return self.source_of[record['id']].model.mark_color(record)

    def read_percent(self, record, keys):
        return self.source_of[record['id']].model.read_percent(record, keys)

    @property
    def counted(self):
        return sum(source.model.counted for source in self.sources)

    # Each episode's info card, as its own game's list shows it (owner, 2026-12-09: CoD's, Claire Hart's...); no DSi tags
    # or previews here: the game's own lists have them.
    def has_info(self, record):
        return self.source_of[record['id']].model.has_info(record)

    def info(self, record):
        return self.source_of[record['id']].model.info(record)

    def dsi_mark(self, record):
        return None

    def dsi_mark_color(self):
        return None

    def preview(self, record):
        return None

    def want_preview(self, record):
        return None

    def waiting_preview(self):
        return False

    def preview_soon(self, record):
        return None
