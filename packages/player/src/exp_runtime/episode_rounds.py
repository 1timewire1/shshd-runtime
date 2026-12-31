"""Episode Rounds (ROADMAP 3.81; owner, 2026-12-30): what the Mini-Games page and an episode's info card list of a library's
rounds (replays.listing): each with its game, its episode's title and, for an add-on game's, the game's short name. In Reading
Order for SHS's and Cause of Death's own episodes, then each add-on game's as the library has them. A second copy of an episode
the lists leave out is left out here too."""
import random

from . import rounds
from .episode_index import HD, STANDARD
from .game_chooser import addon_packs, game_of, game_title, is_addon_episode, short_title
from .replays import listing


def in_order(library, game, records):
    """`records` as the page lists their episodes."""
    from .all_episodes import own_reading
    packs = addon_packs(game)
    own = [record for record in records if not is_addon_episode(record, packs)]
    order = {record['id']: index for index, record in enumerate(
        record for row in own_reading(game, own)[0] for record in row.episodes)}
    subs = {}
    for record in records:
        if record['id'] not in order:
            subs.setdefault(game_of(game, record) or '', len(subs))
    return sorted(records, key=lambda record: ((0, order[record['id']]) if record['id'] in order else
                                               (1 + subs[game_of(game, record) or ''], 0)))


def round_rows(library, game, language='en'):
    """The page's rows: listing's, each with `game`, `episode` (its title) and `short` (its add-on game's, or '')."""
    from .episode_picker import library_variants
    from .languages import episode_title
    by_record = {}
    for row in listing(library):
        by_record.setdefault(row['record'], []).append(row)
    if not by_record:
        return []
    _variants, hidden = library_variants(library, HD if getattr(library, 'hd_ipa', None) is not None else STANDARD)
    rows, shorts = [], {}
    for record in in_order(library, game, [r for r in library.episodes if r['id'] in by_record and r['id'] not in hidden]):
        sub = game_of(game, record)
        if sub not in shorts:
            shorts[sub] = short_title(game_title(library, sub)) if sub else ''
        title = episode_title(record, language)
        rows += [dict(row, game=game, episode=title, short=shorts[sub]) for row in by_record[record['id']]]
    return rows


def random_round(rows, last=None):
    """One of `rows` for a list's Random: any episode, then any of its rounds (owner, 2026-12-30), but not `last` (its game and
    key) again where there's another."""
    rows = [row for row in rows if (row['game'], row['key']) != last] or rows
    episode = random.choice(sorted({(row['game'], row['record']) for row in rows}))
    return random.choice([row for row in rows if (row['game'], row['record']) == episode])


def kinds_of(library, record):
    """The kinds of mini-game an episode's info card offers."""
    from . import mini_games
    if not mini_games.offered():
        return set()
    from .replays import ReplayStore
    kept = getattr(library, '_kept_rounds', None)
    if kept is None:                    # (read once: a list asks for each of its rows)
        kept, store = {}, ReplayStore(library.directory)
        for key, entry in store.games.items():
            if store.playable(key):
                kept.setdefault(entry['record'], set()).add(entry['kind'])
        library._kept_rounds = kept
    story = rounds.story_of(record)
    return {entry.kind for entry in (story.rounds if story is not None else ())} | kept.get(record['id'], set())


def has_rounds(library, record):
    """Whether an episode's info card offers its mini-games."""
    return bool(kinds_of(library, record))


def described_rounds(library, record):
    """An episode's mini-games in words, for the info card of one with no description: 'Mini-games: Word Grid, Football.'"""
    from .replays import KINDS
    kinds = kinds_of(library, record)
    return 'Mini-games: ' + ', '.join(title for kind, title in KINDS.items() if kind in kinds) + '.' if kinds else ''
