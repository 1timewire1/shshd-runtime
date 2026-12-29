"""My Stats (ROADMAP 3.84; owner, 2026-12-28): a page for the open game, in Options > Marks: how many of its episodes were
finished, are being played or were starred, the lines read, the trophies earned, and each of its lists' finished episodes.
All of it was already kept for the lists (menu.MenuState's finished, trophies, read_lines, favorites, played)."""
import time

from . import unread
from .content import progress_ids
from .episode_index import format_airdate


def tally(rows, *, finished, started, trophies, favorites, lines, played, count):
    """The page's numbers. `rows`: the game's own lists (episode_picker.PickerModel's, by category); `trophies`
    (earned, still to earn) as the Trophies page counts them, the others sets of library ids, `lines` {id: read-line
    keys}, `played` {id: when}, `count(record)` its unread.Count or None."""
    records = [record for row in rows for record in row.episodes]
    ids = {record['id'] for record in records}
    out = dict(episodes=len(ids), finished=len(ids & finished), playing=len(ids & started), favorites=len(ids & favorites),
               trophies=trophies[0], eligible=sum(trophies), lines=0, whole=0, uncounted=0,
               lists=[(row.title, sum(r['id'] in finished for r in row.episodes), len(row.episodes))
                      for row in rows if row.title and row.episodes])
    for record in records:
        keys = lines.get(record['id'])
        if not keys:
            continue
        counted = count(record)
        out['uncounted'] += counted is None and unread.counted(record)      # (its count is being made: page_text says so)
        if counted is None or not counted.total:
            out['lines'] += len(keys)                   # (not counted: every line and answer noted)
            continue
        out['lines'] += unread.progress(counted._replace(answers=frozenset()), keys)[0]     # (the answers aside)
        out['whole'] += unread.percent(*unread.progress(counted, keys)) == 100
    last = max((i for i in ids if i in played), key=played.get, default=None)
    out['last'] = None if last is None else (next(r for r in records if r['id'] == last), played[last])
    return out


def of(number, total):
    """'7 of 283 (2%)': never 0% once there's one, nor 100% before all."""
    return f'{number:,} of {total:,}' + (f' ({unread.percent(number, total)}%)' if total else '')


def page_text(stats, label, *, show_trophies=True):
    """The page's text; `label(record)` is an episode's title as the lists show it."""
    still = ' (counting...)' if stats['uncounted'] else ''
    lines = [f'Episodes finished: {of(stats["finished"], stats["episodes"])}',
             f'Being played: {stats["playing"]:,}', f'Lines read: {stats["lines"]:,}{still}',
             f'Episodes read in full: {stats["whole"]:,}{still}']
    if show_trophies and stats['eligible']:
        lines.append(f'Trophies: {of(stats["trophies"], stats["eligible"])}')
    lines.append(f'Favorites: {stats["favorites"]:,}')
    if stats['last'] is not None:
        record, when = stats['last']
        lines += ['', f'Last played: {label(record)}, ' + format_airdate(time.strftime('%Y-%m-%d', time.localtime(when)))]
    if len(stats['lists']) > 1:
        lines += ['', 'Finished in each list:'] + [f'{title}: {done:,} of {total:,}' for title, done, total in stats['lists']]
    return '\n'.join(lines)


def read_lines_of(state, records):
    """{id: read-line keys} of `records`, with what a newer copy's older ones still hold."""
    held = getattr(state, 'read_lines', None) or {}
    out = {}
    for record in records:
        keys = set().union(*(held.get(key, ()) for key in (record['id'], *progress_ids(record))))
        if keys:
            out[record['id']] = keys
    return out
