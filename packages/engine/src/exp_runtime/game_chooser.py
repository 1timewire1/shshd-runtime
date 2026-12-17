"""shshd-runtime: the add-on games the game chooser lists beside SHS and CoD (owner, 2026-11-28; V120_PLAN.md C2,
reference/C2_DECISIONS.md P1-P5).

An add-on game is a game an add-on holds: its add-on carries the chooser's icon spec (ICONS: ``{"version": 1, "games":
[{"key", "title", "icon", "smooth"[, "edition"]}]}``, docs/ADDONS.md "Picker icons"), and its episodes are the packs whose
Title Screen Look is that key (the profile's TITLE_LOOK_PACKS, with the add-ons' manifests: BREW's '07 is 31100 and
31200, Claire Hart Classic 31500, User Test 31950). It shows while its add-on is in its library, with episodes or none (opened
with none, its lists are empty: owner, 2026-11-28). It is opened as its library, the main menu dressed in its look and
tune and the episode lists holding its episodes alone (Application.game_view). An add-on game's episodes are never listed
in SHS's or CoD's own (is_addon_episode).

A game whose episodes are there but whose add-on isn't is **missing** (`missing`: True): the chooser shows it with a blank
icon and lists its episodes, locked, on the chooser itself (owner, 2026-11-28; C2_DECISIONS.md second pass 2a). It is
known by its episodes' packs (a built-in game's, by TITLE_LOOK_PACKS) or else their title's tag (`legacy`: a made add-on's,
whose manifest went with it), and named by their category.

A chooser key is a base game's (``shs``, ``cod``) or an add-on game's, ``base/key`` (``shs/nr``, ``cod/chc``): what Start
In, Last Played and the chooser's order (AppSettings.played) keep.
"""
import json
import logging
import re

from .addon_features import game_table

ICONS = 26950                           # an add-on's chooser icon spec (tools/translate/addon_icons.py)
KEY = re.compile(r'(shs|cod)/([a-z][a-z0-9_]{0,23})')
FIRST_ROW = 4                           # the chooser's one row: SHS, CoD and the two add-on games played last
# Its title in a tile, where "Surviving High School" says the library: "Surviving High School: New Rules" is New Rules.
_SHS = 'Surviving High School'


def split(key):
    """(base game, add-on game key or None) of a chooser key, or None for anything else."""
    if key in ('shs', 'cod'):
        return key, None
    match = KEY.fullmatch(key) if isinstance(key, str) else None
    return (match.group(1), match.group(2)) if match else None


def short_title(title):
    """A game's title as a tile shows it: SHS's own name taken off ("Surviving High School '07" is SHS '07), and a
    series' name before a colon ("Claire Hart: Secret in the Shadows" is Secret in the Shadows)."""
    if ': ' in title and not title.startswith(_SHS):
        return title.split(': ', 1)[1].strip() or title
    if title.startswith(_SHS):
        rest = title[len(_SHS):].strip()
        if rest.startswith(':'):
            return rest[1:].strip()
        if rest.startswith('(') and rest.endswith(')'):
            return rest[1:-1]
        return f'SHS {rest}' if rest else title
    return title


def library_games(library, *, pictures=False):
    """[dict(key, base, sub, title, short, addon, icon, smooth, packs, count, imported)] of the add-on games `library`
    holds with at least one episode, in its add-ons' order. `imported` is its add-on file's time (the chooser's order
    before a game is played). With `pictures`, each also has its icon's PNG bytes (`picture`, None if unreadable)."""
    base = getattr(library, 'game_id', None)
    if base not in ('shs', 'cod'):
        return []
    looks = game_table(base, 'TITLE_LOOK_PACKS', {}) or {}
    counts = {}
    for record in library.episodes:
        counts[record.get('pack_id')] = counts.get(record.get('pack_id'), 0) + 1
    games, seen = [], set()
    for record in getattr(library, 'addons', None) or ():
        try:
            data = library.addon_resource(record['addon'], ICONS)
            spec = json.loads(data) if data else None
        except Exception as error:                      # an unreadable add-on is the content checks' business
            logging.warning('Add-on %s: its chooser icons could not be read: %s', record.get('addon'), error)
            continue
        if not isinstance(spec, dict) or spec.get('version') != 1:
            # An add-on from before the icon spec whose name is one of the profile's game keys (Claire Hart Classic's
            # `chc` revision 2, the sequel's `ch2` revision 3) is still that game, with a blank icon: not a missing one,
            # whose episodes would be locked although its add-on is there (the g54, 2026-11-29).
            name = record.get('addon')
            if data is None and isinstance(name, str) and name in looks.values() and split(f'{base}/{name}'):
                spec = {'version': 1, 'games': [{'key': name, 'title': record.get('title') or name, 'icon': None}]}
            else:
                continue
        for entry in spec.get('games') or ():
            sub = entry.get('key') if isinstance(entry, dict) else None
            if not isinstance(sub, str) or split(f'{base}/{sub}') is None or sub in seen:
                continue
            packs = frozenset(pack for pack, key in looks.items() if key == sub)
            count = sum(counts.get(pack, 0) for pack in packs)
            seen.add(sub)
            try:
                imported = (library.directory / record['file']).stat().st_mtime
            except (OSError, KeyError, TypeError):
                imported = 0.0
            title = str(entry.get('title') or sub)
            game = dict(key=f'{base}/{sub}', base=base, sub=sub, title=title, short=short_title(title),
                        addon=record['addon'], icon=entry.get('icon'), smooth=entry.get('smooth', True) is not False,
                        packs=packs, count=count, imported=imported)
            if pictures:
                try:
                    game['picture'] = (library.addon_resource(record['addon'], game['icon'])
                                       if game['icon'] is not None else None)
                except Exception:                       # (the tile shows a blank icon)
                    game['picture'] = None
            games.append(game)
    games.extend(missing_games(library, base, looks, games))
    return games


def missing_games(library, base, looks, present):
    """The add-on games of `library` whose episodes are there without their add-on (see the module's docstring)."""
    covered = frozenset(pack for game in present for pack in game['packs'])
    groups = {}
    for record in library.episodes:
        pack = record.get('pack_id')
        if pack in covered or not (record.get('legacy') or pack in looks):
            continue
        key = looks.get(pack) or str(record.get('legacy') or pack).lower()
        group = groups.setdefault(key, dict(packs=set(), records=[], title=record.get('category') or key))
        group['packs'].add(pack)
        group['records'].append(record)
    out = []
    for key, group in groups.items():
        sub = re.sub(r'[^a-z0-9_]', '', key) or 'game'
        if not sub[0].isalpha():
            sub = 'g' + sub
        out.append(dict(key=f'{base}/{sub[:24]}', base=base, sub=sub[:24], title=group['title'],
                        short=short_title(group['title']), addon=None, icon=None, smooth=True,
                        packs=frozenset(group['packs']), count=len(group['records']), imported=0.0, missing=True,
                        records=[r['id'] for r in group['records']]))
    return out


GRID_WIDTH = 3                          # tiles a row in an add-on game's grid: as many as the frame shows whole


def chapter_of_08(record):
    """SHS '08's grid rows (owner, 2026-11-28): its Campaign by chapter (episode 302 is chapter 3), then its quizzes
    (9001-9003) and its specials (9101)."""
    episode = record.get('episode_id') or 0
    if episode >= 9100:
        return (100, 'Specials')
    if episode >= 9000:
        return (99, 'Quizzes')
    return (episode // 100, f'Chapter {episode // 100}')


# Add-on games whose grid keeps a sideways row per group instead of one wrapped grid: the key -> its grouping.
GRID_GROUPS = {'brew08': chapter_of_08}


def _grouped(episodes, group_of):
    """A row per group (GRID_GROUPS), in episode order."""
    from .episode_index import PickerRow
    groups = {}
    for record in sorted(episodes, key=lambda r: r.get('episode_id') or 0):
        groups.setdefault(group_of(record), []).append(record)
    return [PickerRow(f'group:{order}', label, tuple(members)) for (order, label), members in sorted(groups.items())]


# An episode an add-on game's lists by kind don't place (EPISODE_GROUPS) goes in a list of its own, last.
MORE_EPISODES = 'More Episodes'


def episode_groups(game, packs):
    """{pack: lists} of `packs` whose add-on gives its episodes lists by kind (the profile's EPISODE_GROUPS, an add-on
    manifest's `episode_groups`: High School Story's Main Story, Side Stories, Dates..., owner 2026-12-05), or None."""
    table = game_table(game, 'EPISODE_GROUPS', {}) or {}
    found = {pack: table[pack] for pack in packs if pack in table}
    return found or None


def _placed(record, groups):
    table = groups.get(record.get('pack_id'))
    entry = table['episodes'].get(record.get('episode_id')) if table else None
    return (table, entry) if entry else (None, None)


def _by_kind(episodes, groups):
    """A row per list (EPISODE_GROUPS) in its labels' order, each in its places' order; those none places after them, in
    MORE_EPISODES."""
    from .episode_index import PickerRow
    lists = {}
    for record in episodes:
        table, entry = _placed(record, groups)
        key, label, place = (((0, entry[0]), table['labels'][entry[0]], entry[1]) if entry
                             else ((1, 0), MORE_EPISODES, record.get('episode_id') or 0))
        lists.setdefault((key, label), []).append((place, record.get('episode_id') or 0, record))
    return [PickerRow(f'group:{key[0]}:{key[1]}', label,
                      tuple(m[2] for m in sorted(members, key=lambda m: (m[0], m[1]))))
            for (key, label), members in sorted(lists.items(), key=lambda item: item[0])]


def promo_episodes(groups):
    """(pack, episode id) of the episodes `groups` (episode_groups) mark as promos of other games, which the lists leave
    out while Skip Promos' Other Games is on (High School Story's Choices and Hollywood U promos; owner, 2026-12-05)."""
    return frozenset((pack, episode) for pack, table in (groups or {}).items() for episode in table.get('promos', ()))


def story_order_name(groups):
    """The name of Now Airing's button and list in an add-on game whose lists by kind have a story order, or None."""
    return next((table['story_order'] for table in (groups or {}).values() if table.get('story_order')), None)


def story_order_rows(rows, groups):
    """Story Order's list (owner, 2026-12-05; ROADMAP 4.5b): every episode of `rows` in one untitled list in its story
    place's order (EPISODE_GROUPS), those with none after them."""
    from .episode_index import PickerRow
    def place(record):
        _, entry = _placed(record, groups)
        return (0, entry[2]) if entry else (1, record.get('episode_id') or 0)
    records = sorted((r for row in rows for r in row.episodes), key=place)
    return [PickerRow('story', '', tuple(records))] if records else []


def story_labels(records, groups):
    """{record id: the name of the list it is in}, for Story Order's rows to say which (story_order_rows)."""
    out = {}
    for record in records:
        table, entry = _placed(record, groups)
        out[record['id']] = table['labels'][entry[0]] if entry else MORE_EPISODES
    return out


def game_grid_rows(rows, sub, width=GRID_WIDTH, groups=None):
    """An add-on game's tile grid (owner, 2026-11-28; C2_DECISIONS.md second and third passes): its episodes in their
    rows' order, `width` a row flowing down, uncaptioned (an add-on game shows no categories); or, for a game in
    GRID_GROUPS, a row per group (SHS '08's chapters), each scrolling sideways as SHS's own rows do; or, with `groups`
    (episode_groups), a row per list by kind, the same way."""
    from .episode_index import PickerRow
    episodes = [record for row in rows for record in row.episodes]
    if groups:
        return _by_kind(episodes, groups)
    group_of = GRID_GROUPS.get(sub)
    if group_of is not None:
        return _grouped(episodes, group_of)
    return [PickerRow(f'grid:{start // width}', '', tuple(episodes[start:start + width]))
            for start in range(0, len(episodes), width)]


def wide_columns(width, tile=216, step=236, margin=20):
    """Tiles a row in a grid `width` points across (HD's tiles: 216 wide, 236 apart, 20 from the edges): a 4:3 game's
    grid at 4:3 takes five (owner, 2026-11-28: its rows use the extra space)."""
    return max(1, int((width - 2 * margin + (step - tile)) // step))


def game_list_rows(rows, sub, groups=None):
    """An add-on game's Episodes On Demand list (owner, 2026-11-28; C2_DECISIONS.md third pass 1): one flat, header-less
    group (an untitled row: HdEpisodeList draws no header for it), or GRID_GROUPS' groups (SHS '08's chapters), or with
    `groups` (episode_groups) its lists by kind."""
    from .episode_index import PickerRow
    episodes = [record for row in rows for record in row.episodes]
    if groups:
        return _by_kind(episodes, groups)
    group_of = GRID_GROUPS.get(sub)
    if group_of is not None:
        return _grouped(episodes, group_of)
    return [PickerRow('all', '', tuple(episodes))] if episodes else []


def air_dates(game, packs, records):
    """{record id: ISO date} of an add-on game's episodes from the profile's TRANSLATED_AIR_DATES (by pack and episode);
    {} for a game with none, whose Now Airing is hidden (owner, 2026-11-28)."""
    table = game_table(game, 'TRANSLATED_AIR_DATES', {}) or {}
    out = {}
    for record in records:
        date = (table.get(record.get('pack_id')) or {}).get(record.get('episode_id'))
        if record.get('pack_id') in packs and date:
            out[record['id']] = date
    return out


def airing_rows(rows, dates, unknown_label='Date Unknown'):
    """Now Airing's rows for an add-on game: its episodes by release year, earliest first, each year in date order;
    those without a date after them. SHS '08's too: its chapters are On Demand's and the grid's, Now Airing is release
    order (owner, 2026-11-28, after the third pass: its Quizzes fell out of order grouped by chapter)."""
    from .episode_index import PickerRow
    years, unknown = {}, []
    for record in (r for row in rows for r in row.episodes):
        date = dates.get(record['id'])
        (years.setdefault(date[:4], []) if date else unknown).append(record)
    out = [PickerRow(f'year:{year}', year, tuple(sorted(members, key=lambda r: (dates[r['id']], r.get('episode_id') or 0))))
           for year, members in sorted(years.items())]
    if unknown:
        out.append(PickerRow('year:unknown', unknown_label, tuple(unknown)))
    return out


# F3 (owner, 2026-11-29; ROADMAP 3.47): in an add-on game without air dates, Now Airing's button and list are Recently
# Played: the episodes played, latest first, then a section of those not played yet in the game's own order.
RECENTLY_PLAYED, NOT_PLAYED = 'Recently Played', 'Not Played Yet'


def recently_played_rows(rows, played, unplayed_label=NOT_PLAYED):
    """Recently Played's rows: `rows`' episodes (On Demand's, in the game's order) played (`played`: {id: when}) first,
    the latest first, under no header; then the rest under `unplayed_label`."""
    from .episode_index import PickerRow
    records = [r for row in rows for r in row.episodes]
    seen = [r for r in records if r['id'] in played]
    rest = [r for r in records if r['id'] not in played]
    out = []
    if seen:
        out.append(PickerRow('played', '', tuple(sorted(seen, key=lambda r: -played[r['id']]))))
    if rest:
        out.append(PickerRow('played:none', unplayed_label, tuple(rest)))
    return out


# Options' add-on rows by the game they concern (owner, 2026-11-28; C2_DECISIONS.md second pass 5): SHS's and CoD's own
# (in their General and Extras), each built-in add-on game's own (in its Add-Ons), and those any add-on game has by what its
# packs have (addon_rows). A row still shows only when it's offered (its add-on held, its episodes there).
BASE_ROWS = {'shs': ('dsi_backgrounds', 'sd_portraits', 'sd_tints', 'grids_as_memory'), 'cod': ('ch_portraits',)}
GAME_ROWS = {'nr': ('hires_portraits', 'arena_skin'), 'x360': ('ms3_characters',),
             'brew07': ('brew_08_backgrounds', 'hollywood_art'), 'brew08': ('java_look',),
             'shs11': ('smartphone_music', 'word_grid_skin'), 'chc': ('claire_powerups', 'claire_round_style'),
             'ch2': ('claire_powerups', 'claire_round_style')}
ADDON_ROWS = frozenset({key for rows in (*BASE_ROWS.values(), *GAME_ROWS.values()) for key in rows}
                       | {'arena_minigames', 'dim_backdrops', 'ch_43', 'ch_dialogue', 'title_look', 'cast_couples', 'date_salvage', 'unlimited_hints'})


def game_title(library, sub):
    """Add-on game `sub`'s title as the chooser names it, or '' (kept until the library's add-on list changes)."""
    if library is None or not sub:
        return ''
    addons = getattr(library, 'addons', None)
    kept = library.__dict__.get('_game_titles') if hasattr(library, '__dict__') else None
    if kept is None or kept[0] is not addons:
        kept = (addons, {game['sub']: game['title'] for game in library_games(library)})
        if hasattr(library, '__dict__'):
            library.__dict__['_game_titles'] = kept
    return kept[1].get(sub, '')


def game_packs(game, sub):
    """An add-on game's packs, by its key (TITLE_LOOK_PACKS)."""
    return frozenset(pack for pack, key in (game_table(game, 'TITLE_LOOK_PACKS', {}) or {}).items() if key == sub)


def game_of(game, record):
    """The add-on game key an episode is one of (by its pack), or None for SHS's or CoD's own."""
    return (game_table(game, 'TITLE_LOOK_PACKS', {}) or {}).get((record or {}).get('pack_id'))


def addon_rows(game, sub, creator_minigames=False):
    """The add-on rows the Options of `game` (SHS or CoD) open as add-on game `sub` (None: itself) may show.
    `creator_minigames`: SHS's or CoD's own episodes include Creator stories that ask for translated mini-games."""
    from .addon_features import story_ui_skins
    skins = bool(story_ui_skins(game))                  # (the other game's library's skins too, owner 2026-12-09)
    if sub is None:
        rows = set(BASE_ROWS.get(game, ()))
        if skins:
            rows.add('ch_dialogue')                     # (CoD's own Story UI: its episodes and menus in a skin)
        if creator_minigames:
            rows.add('arena_minigames')
        return rows
    packs = game_packs(game, sub)
    rows = set(GAME_ROWS.get(sub, ()))      # (Backdrop is General's in every game: not an add-on row since the third pass)
    if skins:
        rows.add('ch_dialogue')
    for row, table in (('arena_minigames', 'TRANSLATED_MINIGAMES'), ('dim_backdrops', 'TRANSLATED_BACKDROP_DIM'),
                       ('cast_couples', 'TRANSLATED_CAST_COUPLES'), ('date_salvage', 'TRANSLATED_DATE_SALVAGE'),
                       ('unlimited_hints', 'UNLIMITED_HINTS')):
        if packs & frozenset(game_table(game, table, {}) or {}):
            rows.add(row)
    if packs & wide_scene_packs(game):
        rows.add('ch_43')
    return rows


def wide_scene_packs(game):
    """The packs whose scenes are 4:3 ones cut to a 3:4 slice, which 4:3 Layout shows whole (BACKDROP_SLICES: Claire Hart's,
    User Test), not the upright ones that only borrow the slices' filling and panning (UPRIGHT_SLICES: High School Story)."""
    return (frozenset(game_table(game, 'BACKDROP_SLICES', {}) or {})
            - frozenset(game_table(game, 'UPRIGHT_SLICES', ()) or ()))


# Built-in add-on games whose own backdrop isn't their manifest's side_backdrop: Claire Hart Classic's green comes with
# CoD's portrait add-on (cod/profile.py PORTRAIT_ADDON), its Backdrop choice 'classic'.
OWN_BACKDROPS = {'chc': 'classic'}


def own_backdrop(game, sub):
    """The Backdrop an add-on game `sub` starts on (owner, 2026-11-28; third pass 3a): its own add-on's (the
    SIDE_BACKDROPS entry from the add-on its title look comes from), OWN_BACKDROPS', or None to keep the shared one."""
    if sub is None:
        return None
    look = (game_table(game, 'TITLE_LOOKS', {}) or {}).get(sub)
    if look is not None:
        for key, entry in (game_table(game, 'SIDE_BACKDROPS', {}) or {}).items():
            if entry[0] == look[0]:
                return key
    return OWN_BACKDROPS.get(sub)


def own_skin(game, packs):
    """The Story UI skin an add-on game's own add-on declares for its packs, or None."""
    for key, entry in (game_table(game, 'DIALOGUE_SKINS', {}) or {}).items():
        if packs & frozenset(entry[2]):
            return key
    return None


def addon_packs(game):
    """The packs of `game`'s add-on games (TITLE_LOOK_PACKS, with the active and built-in manifests)."""
    return frozenset(game_table(game, 'TITLE_LOOK_PACKS', {}) or {})


def is_addon_episode(record, packs):
    """Whether an episode is an add-on game's, so not listed in SHS's or CoD's own (owner, 2026-11-28): a translation
    (its title's tag, `legacy`) or one of the add-on games' packs (`packs`: addon_packs)."""
    return bool(record.get('legacy')) or record.get('pack_id') in packs


def ordered(games, played):
    """The add-on games in the chooser's order: the one played last first, then the others played, then those never
    played by their add-on's import, newest first (`played`: {chooser key: time})."""
    return sorted(games, key=lambda game: (game['key'] not in played, -played.get(game['key'], 0.0), -game['imported']))
