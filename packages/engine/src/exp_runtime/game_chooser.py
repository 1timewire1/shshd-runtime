"""shshd-runtime: the add-on games the game chooser lists beside SHS and CoD (owner, 2026-11-28; V120_PLAN.md C2,
reference/C2_DECISIONS.md P1-P5).

An add-on game is a game an add-on holds: its add-on carries the chooser's icon spec (ICONS: ``{"version": 1, "games":
[{"key", "title", "icon", "smooth"[, "edition"]}]}``, docs/ADDONS.md "Picker icons"), and its episodes are the packs whose
Title Screen Look is that key (the profile's TITLE_LOOK_PACKS, with the add-ons' manifests: BREW's '07 is 31100 and
31200, Claire Hart Classic 31500, User Test 31950). One shows only while its add-on and at least one of its episodes are in its
library. It is opened as its library, the main menu dressed in its look and tune and the episode lists holding its
episodes alone (Application.game_view).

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
            continue
        for entry in spec.get('games') or ():
            sub = entry.get('key') if isinstance(entry, dict) else None
            if not isinstance(sub, str) or split(f'{base}/{sub}') is None or sub in seen:
                continue
            packs = frozenset(pack for pack, key in looks.items() if key == sub)
            count = sum(counts.get(pack, 0) for pack in packs)
            if not count:
                continue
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
                    game['picture'] = library.addon_resource(record['addon'], game['icon'])
                except Exception:                       # (the tile shows a blank icon)
                    game['picture'] = None
            games.append(game)
    return games


def ordered(games, played):
    """The add-on games in the chooser's order: the one played last first, then the others played, then those never
    played by their add-on's import, newest first (`played`: {chooser key: time})."""
    return sorted(games, key=lambda game: (game['key'] not in played, -played.get(game['key'], 0.0), -game['imported']))
