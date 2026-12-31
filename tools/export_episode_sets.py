"""Export every game's episodes by their sets (packages/player/src/exp_runtime/episode_sets_data.py; episode_sets.py, ROADMAP
3.90) from libraries that hold them all.

    python tools/export_episode_sets.py LIBRARY [LIBRARY...] [--check]

Each library gives the games it holds (SHS's or CoD's own episodes, and its add-on games'), by On Demand's categories; where two
hold a game, the sets are the first one's and each episode's version the newest. Only the games of GAMES: an add-on game not in
it (a private one, or a test) is left out and named. Holds titles, pack and episode numbers and versions, no story text.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for package in ('player', 'engine', 'formats', 'shs', 'cod', 'creator'):
    sys.path.insert(0, str(ROOT / f'packages/{package}/src'))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import _table  # noqa: E402

OUTPUT = ROOT / 'packages/player/src/exp_runtime/episode_sets_data.py'
GAMES = ('shs', 'cod', 'shs/brew07', 'shs/brew08', 'shs/nr', 'shs/shs11', 'shs/x360', 'shs/shw', 'shs/hss', 'cod/chc', 'cod/ch2')
# Made for this player and handed out on its own, so no one's library lacks it.
LEFT_OUT = {(32000, 30)}
# The packs whose every story the store sold on its own too: (pack, number) -> its stories. pack_split.REMOVABLE's, whose files
# say only where each starts (their stories' numbers: checked against the scripts by `same_stories`).
SEASONS = {(1601, 16000): 1601, (1701, 17000): 1701, (9000, 1): 901, (10000, 1): 1001, (11000, 1): 1101, (12000, 1): 1201}
HEADER = '''"""Every game's episodes by their sets, exported by tools/export_episode_sets.py from libraries that hold them all
(episode_sets.py). Titles and numbers only. Export again when a story gets a new version, or a game new episodes.

SETS: a game -> its sets in On Demand's order: (the set, its episodes: (pack, number, title[, version[, a pack's stories that are
no episode of their own: (pack, number, title)...]])). BUNDLES: a game -> {a pack's own (pack, number): its stories'}."""

'''


def same_stories(library, record, chapters):
    """Whether the season pack `record` holds each of `chapters` (records): by their scripts' text."""
    from exp_runtime.episode_index import script_signature, signature_overlap
    from exp_runtime.exp import ExpArchive
    from exp_runtime.pack_split import MATCH, REMOVABLE
    archive = ExpArchive((library.directory / record['file']).read_bytes())
    starts = REMOVABLE[record['name']]
    ends = (*starts[1:], 1 << 30)
    programs = archive.programs()
    copies = [script_signature({i: p for i, p in programs.items() if a <= i < b}) for a, b in zip(starts, ends)]
    for chapter in chapters:
        best = max(signature_overlap(chapter['signature'], copy) for copy in copies)
        if best < MATCH:
            print(f'  {record["titles"][0]}: {chapter["titles"][0]} not found in it ({best:.2f})')
            return False
    return True


def own_sets(library, records, model):
    """(sets, bundles) of SHS's or CoD's own episodes."""
    from exp_runtime.episode_sets import _plain
    from exp_runtime.pack_split import tables
    packs, _ = tables(library.game_id)
    keys = {(r['pack_id'], r['episode_id'], _plain(model.label(r))) for r in model.records}
    bundles, left_out, parts = {}, set(LEFT_OUT), {}
    for record in model.records:
        key = record['pack_id'], record['episode_id']
        pack = packs.get(record['name'])
        if pack is not None:
            # (a set's copy of another pack's story, or its side story, is that pack's)
            stories = [s for s in pack.stories if s.shared_with is None and s.role not in ('copy', 'side')
                       or pack.kind == 'side']
            if any(s.key == key and s.role == 'main' for s in stories):
                continue                        # (a side story's pack: split, its own story keeps its number)
            bundles[key] = tuple(s.key for s in pack.stories)
            own = [(*s.key, s.title.split(': ', 1)[1] if s.title[:1].isdigit() and ': ' in s.title else s.title) for s in stories]
            alone = [s for s in own if (*s[:2], _plain(s[2])) not in keys]
            if alone:
                parts[key] = tuple(alone)
            else:
                left_out.add(key)
        elif key in SEASONS:
            chapters = [r for r in model.records if r['pack_id'] == SEASONS[key] and (key[0] != 12000 or r['episode_id'] <= 8)
                        and (r['pack_id'], r['episode_id']) != key]
            if same_stories(library, record, chapters):
                bundles[key] = tuple(sorted((c['pack_id'], c['episode_id']) for c in chapters))
                left_out.add(key)
    sets = []
    for row in model.rows:
        episodes = [(r['pack_id'], r['episode_id'], model.label(r), r.get('revision') or 0, parts.get((r['pack_id'], r['episode_id']), ()))
                    for r in row.episodes if (r['pack_id'], r['episode_id']) not in left_out]
        if episodes:
            sets.append((row.title, episodes))
    return sets, bundles


def read(directory):
    """{game key: (sets, bundles)} of the library at `directory`."""
    from exp_runtime.content import ContentLibrary
    from exp_runtime.episode_picker import PickerModel
    from exp_runtime.game_chooser import (addon_packs, chapter_of_08, episode_groups, game_list_rows, is_addon_episode,
                                          library_games)
    library = ContentLibrary(Path(directory), remember_checks=True)
    out, base = {}, library.game_id
    packs = addon_packs(base)
    model = PickerModel(library, keep=lambda r: not is_addon_episode(r, packs))
    if len(model.records) > 1:
        out[base] = own_sets(library, library.episodes, model)
    for game in library_games(library):
        if game.get('missing') or not game['count']:
            continue
        if game['key'] not in GAMES:
            print(f'{game["key"]}: left out')
            continue
        groups = episode_groups(base, game['packs'])
        model = PickerModel(library, keep=lambda r: r.get('pack_id') in game['packs'],
                            grid=lambda rows: game_list_rows(rows, game['sub'], groups=groups))
        rows = [(row.title or game['short'], row.episodes) for row in model.rows]
        if game['sub'] == 'brew08':
            chapters = {}
            for record in sorted((r for _, episodes in rows for r in episodes), key=lambda r: r['episode_id']):
                chapters.setdefault(chapter_of_08(record), []).append(record)
            rows = [(title, chapters[order, title]) for order, title in sorted(chapters)]
        out[game['key']] = [(title, [(r['pack_id'], r['episode_id'], model.label(r), r.get('revision') or 0, ()) for r in episodes])
                            for title, episodes in rows], {}
    library.close()
    return out


def text(games):
    lines = [HEADER + 'SETS = {']
    for key in GAMES:
        if key not in games:
            raise SystemExit(f'No library given holds {key}')
        lines.append(f'    {key!r}: (')
        for title, episodes in games[key][0]:
            lines.append(f'        ({title!r}, (')
            for pack, number, name, version, parts in episodes:
                more = f', {version}, {parts!r}' if parts else f', {version}' if version else ''
                lines.append(f'            ({pack}, {number}, {name!r}{more}),')
            lines.append('        )),')
        lines.append('    ),')
    lines += ['}', 'BUNDLES = {']
    for key in GAMES:
        if games[key][1]:
            lines.append(f'    {key!r}: {{')
            lines += [f'        {bundle!r}: {stories!r},' for bundle, stories in sorted(games[key][1].items())]
            lines.append('    },')
    return '\n'.join(lines + ['}']) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('library', type=Path, nargs='+')
    _table.add_check(parser)
    args = parser.parse_args(argv)
    games = {}
    for directory in args.library:
        for key, (sets, bundles) in read(directory).items():
            if key not in games:
                games[key] = sets, bundles
                continue
            newest = {(p, n, t): v for _, episodes in sets for p, n, t, v, _ in episodes}
            games[key] = [(title, [(p, n, t, max(v, newest.get((p, n, t), 0)), parts) for p, n, t, v, parts in episodes])
                          for title, episodes in games[key][0]], games[key][1]
    _table.write(OUTPUT, text(games), args.check)
    for key in GAMES:
        print(f'{key}: {sum(len(episodes) for _, episodes in games[key][0])} episodes in {len(games[key][0])} sets')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
