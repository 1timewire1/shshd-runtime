"""Episodes On Demand's sorts (owner, 2026-12-05; reference/EPISODE_SORTING_PLAN.md): the button beside the list's back
button switches it between the game's categories (as it always was), A-Z, Recently Played, Reading Order, Trophies and Unread (ROADMAP 3.65). SHS's,
every add-on game's (2026-12-06: those that suit it) and
Cause of Death's (COD_SPLIT_SORT_PLAN.md); each game keeps its own (MenuState.episode_sorts).

Rows are episode_index.PickerRow, as the other lists' are; the picker model builds them (episode_picker.PickerModel).
"""
from bisect import bisect_right
import re

from .creator_series import created_rows
from .episode_index import PickerRow, USER_CREATED_LABEL, sort_key

CATEGORIES, ALPHABETICAL, RECENT, READING, TROPHIES, UNREAD = ('categories', 'az', 'recent', 'reading', 'trophies',
                                                                'unread')
FAVORITES = 'favorites'                                     # (ROADMAP 3.84; owner, 2026-12-28)
SORTS = (CATEGORIES, ALPHABETICAL, RECENT, READING, TROPHIES, UNREAD, FAVORITES)    # the menu's order
# The chooser's All Episodes list (ROADMAP 3.68; owner, 2026-12-09) adds two of its own: by release date, and by game
RELEASE, BY_GAME = 'release', 'games'
ALL_EPISODES_SORTS = (READING, RELEASE, BY_GAME, ALPHABETICAL, FAVORITES)
SORT_NAMES = {CATEGORIES: 'Categories', ALPHABETICAL: 'A-Z', RECENT: 'Recently Played', READING: 'Reading Order',
              TROPHIES: 'Trophies', UNREAD: 'Unread', RELEASE: 'Release Date', BY_GAME: 'By Game', FAVORITES: 'Favorites'}
# Favorites' groups; the first's name while nothing is starred
STARRED, NONE_STARRED, NOT_STARRED = 'Favorites', 'No Favorites Yet', 'Everything Else'
# Trophies' groups (owner, 2026-12-05, from a tester's idea: ROADMAP 3.65), as the Trophies page orders them
STILL_TO_EARN, EARNED, NO_TROPHY = 'Trophy Still to Earn', 'Trophy Earned', 'No Trophy'
# Unread's (owner, 2026-12-06; ROADMAP 3.65): an episode's status (PickerModel.unread_status) and its group's header
PARTLY, STARTED, NOT_STARTED, FULLY = 'partly', 'started', 'none', 'fully'
UNREAD_GROUPS = ((PARTLY, 'Partly Read'), (STARTED, 'Started'), (NOT_STARTED, 'Not Started'), (FULLY, 'Fully Read'))
SORTED_GAMES = frozenset({'shs', 'cod'})                    # the games whose On Demand has the button
# (and every add-on game's list (owner, 2026-12-06), with the sorts that suit it: Application.episode_sorts_offered)


def sort_name(sort, flat=False):
    """A sort's name on its button and in the menu: Categories is All Episodes in an add-on game's one flat list."""
    return 'All Episodes' if flat and sort == CATEGORIES else SORT_NAMES[sort]

# ------------------------------------------------------------------ A-Z

# An episode's numbering, left out when sorting ("01: ", "Set 9: ", "Season 1: "); "The ..." stays under T (owner).
_NUMBERING = re.compile(r'^(?:(?:set|season)\s+)?\d+\s*:\s*', re.IGNORECASE)


# Cause of Death's chapters are numbered in words ("Chapter Three: Prey"): filed by their names
COD_NUMBERING = re.compile(r'^chapter\s+\w+\s*:\s*', re.IGNORECASE)
# SHS '08's, by legacy tag: a title opens with its chapter and part ("2.10 Another Catastrophe"; owner, 2026-12-30). Only its own:
# another game's title may truly open with a number ("300's A Crowd"). Its quizzes and special keep theirs, as part of the name.
CHAPTER_NUMBERING = {'SHS08': re.compile(r'^\d+\.\d+\s+')}


def alphabetical_key(label, numbering=_NUMBERING):
    """(the letter it is filed under, '#' for a digit or anything else; the key it sorts by in its letter)."""
    text = numbering.sub('', label).strip()
    bare = re.sub(r'^[^0-9A-Za-z]+', '', text)
    first = bare[:1].upper()
    return ('#' if not ('A' <= first <= 'Z') else first), bare.casefold()


def alphabetical_rows(records, label, numbering=_NUMBERING):
    """A-Z: a row per letter (digits and the rest under '#', first), each sorted by title; `label(record)` is the title
    the list shows, `numbering` what is left off its start."""
    letters = {}
    for record in records:
        text, chapter = label(record), CHAPTER_NUMBERING.get(record.get('legacy'))
        letter, key = alphabetical_key(text if chapter is None else chapter.sub('', text), numbering)
        letters.setdefault(letter, []).append((key, sort_key(record), record))
    return [PickerRow(f'letter:{letter}', letter, tuple(record for *_, record in sorted(letters[letter],
                                                                                        key=lambda item: item[:2])))
            for letter in sorted(letters, key=lambda letter: (letter != '#', letter))]


# ------------------------------------------------------------------ Trophies

def trophy_rows(rows, earned, eligible):
    """Trophies: `rows`' episodes (On Demand's, in the game's order) under Trophy Still to Earn, Trophy Earned and No
    Trophy; `earned` the ids whose best-score trophy was won, `eligible` those that can win one (Application.trophy_ids,
    trophy_eligible). An empty group has no header."""
    records = [r for row in rows for r in row.episodes]
    groups = ((STILL_TO_EARN, [r for r in records if r['id'] in eligible and r['id'] not in earned]),
              (EARNED, [r for r in records if r['id'] in earned]),
              (NO_TROPHY, [r for r in records if r['id'] not in eligible and r['id'] not in earned]))
    return [PickerRow(f'trophies:{title}', title, tuple(episodes)) for title, episodes in groups if episodes]


# ------------------------------------------------------------------ Unread

def unread_rows(rows, status):
    """Unread (owner, 2026-12-06, from a tester's idea; ROADMAP 3.65): `rows`' episodes (On Demand's, in the game's order)
    under Partly Read, Started, Not Started and Fully Read, by `status(record)` (PARTLY, STARTED, NOT_STARTED or FULLY).
    Started holds those played whose lines can't be counted: a story of unread.UNCOUNTED_PACKS, or one played
    only before lines were recorded (2026-11-29). An empty group has no header."""
    records = [r for row in rows for r in row.episodes]
    statuses = {r['id']: status(r) for r in records}
    return [PickerRow(f'unread:{key}', title, episodes) for key, title in UNREAD_GROUPS
            for episodes in (tuple(r for r in records if statuses[r['id']] == key),) if episodes]


# ------------------------------------------------------------------ Favorites

def favorite_rows(rows, starred):
    """Favorites (ROADMAP 3.84; owner, 2026-12-28): `rows`' episodes (On Demand's, in the game's order), those of the ids
    `starred` under Favorites, then Everything Else. With none starred, one group says so: a star is tapped there."""
    records = [r for row in rows for r in row.episodes]
    ours, rest = [r for r in records if r['id'] in starred], [r for r in records if r['id'] not in starred]
    groups = ((STARRED, ours), (NOT_STARRED if ours else NONE_STARRED, rest))
    return [PickerRow(f'favorites:{title}', title, tuple(episodes)) for title, episodes in groups if episodes]


# ------------------------------------------------------------------ Reading Order

def storyline_title(storyline):
    """'The New Girl - Season 4: Holiday Fun', 'Football'."""
    era, section = storyline
    return f'{era} - {section}' if section else era


def opens_header(storyline):
    """Whether an episode of this storyline starts a header where the list moves into it: a season's (the Classics'
    Summer Season counts as one). Football's episodes have no season: only the list's first header is theirs."""
    section = storyline[1]
    return section is not None and (section.startswith('Season') or section == 'Summer Season')


def reading_order_rows(records, release_dates, *, order=None, storylines=None, redundant_bundles=(),
                       mega_label='Mega Packs', legacy_label='Legacy Game Episodes', unknown_label='Date Unknown',
                       created_label=USER_CREATED_LABEL, opens=opens_header, titled=storyline_title):
    """Reading Order's rows and the episodes listed away from their own storyline.

    The episodes the order lists come in its order, under a header wherever the list moves into a season
    (`opens_header`); an episode of another storyline (a Football sequel, a premium story) stays where the order has it
    and is returned in `away`, {record id: its storyline's title, or None where it has none}, for its second line. One
    the order doesn't list is slotted in by its release date, after the listed episode with the latest date not after
    its own. Then, last: the bundles sold again after their episodes (`redundant_bundles`, under `mega_label`), episodes
    translated from other SHS games, those with no date, and the Creator's.

    Cause of Death's (cod/reading_order.py) passes its own: `storylines` its Volumes' titles, every one opening a header
    (`opens`, `titled`), and `legacy_label` a function, a row per game its translations come from (the Claire Hart
    cases, by category)."""
    from .episode_reading_order import READING_ORDER, STORYLINES
    order = READING_ORDER if order is None else order
    storylines = STORYLINES if storylines is None else storylines
    place = {title: index for index, title in enumerate(order)}
    dated = sorted((release_dates[title], index) for index, title in enumerate(order) if title in release_dates)
    main, bundles, legacy, unknown, created = [], [], [], [], []
    for record in records:
        title = record['titles'][0]
        if record.get('legacy'):
            legacy.append(record)
        elif record.get('category') == USER_CREATED_LABEL:
            created.append(record)
        elif title in redundant_bundles:
            bundles.append(record)
        elif title in place:
            main.append(((place[title], 0, ''), sort_key(record), record))
        elif title in release_dates:
            date = release_dates[title]
            at = bisect_right(dated, (date, len(order)))
            main.append(((dated[at - 1][1] if at else -1, 1, date), sort_key(record), record))
        else:
            unknown.append(record)
    main.sort(key=lambda item: item[:2])
    rows, away, current, keys = [], {}, None, set()
    for *_, record in main:
        storyline = storylines.get(record['titles'][0])
        if storyline is not None and storyline != current and (not rows or opens(storyline)):
            current, title = storyline, titled(storyline)
            key = f'story:{title}'
            while key in keys:
                key += '+'                              # (a storyline the order comes back to: its own header again)
            keys.add(key)
            rows.append([key, title, []])
        elif not rows:
            rows.append(['story:', '', []])            # (an order that starts outside any storyline)
        rows[-1][2].append(record)
        if storyline != current:
            away[record['id']] = titled(storyline) if storyline is not None else None
    result = [PickerRow(key, title, tuple(episodes)) for key, title, episodes in rows]
    if callable(legacy_label):
        games = {}
        for record in legacy:
            games.setdefault(legacy_label(record), []).append(record)
        extras = [('extra:legacy' + ('' if not index else f'+{index}'), title, games[title])
                  for index, title in enumerate(sorted(games))]
    else:
        extras = [('extra:legacy', legacy_label, legacy)]
    for key, title, episodes in (('extra:bundles', mega_label, bundles), *extras,
                                 ('extra:unknown', unknown_label, unknown)):
        if episodes:
            result.append(PickerRow(key, title, tuple(sorted(episodes, key=sort_key))))
    result += created_rows(created, 'extra:created', created_label)
    return result, away
