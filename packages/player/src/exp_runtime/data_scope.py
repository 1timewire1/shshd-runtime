"""shshd-runtime: what Data Management acts on (owner, 2026-12-09; ROADMAP 3.69, DATA_MANAGEMENT_PLAN.md).

Inside a game, Data Management touches that game alone: an add-on game (High School Story, New Rules, Claire Hart...)
its own packs' episodes, SHS or Cause of Death itself its own episodes without the add-on games' (the lists' own
`Application.episode_filter`). The game chooser's Data Management keeps the whole library (`whole_scope`).

A scope says which episodes are the game's (`keep`), whose progress is its (`ids`: the kept episodes' ids with their
older copies' `progress_ids`, and Football Star's shared tree for the base game), which progress files are its
(`owns`), and which names tables and game stores (`name_keys`, `store_keys`). Progress kept for an episode the library
doesn't hold ("waiting" for it: a backup or sync of an episode not imported here) is no game's: only the whole scope
holds it (owner, 2026-12-09). (In a sync, `sent_scope` gives it to the game it was sent for.)
"""
from dataclasses import dataclass, field
import re
from typing import Callable

from .content import progress_ids
from .game_chooser import addon_packs, is_addon_episode
from .games import GAMES
from .minigame_progress import ENDLESS
from .progress_bundle import SHARED_TREE, member_episode

_UNSAFE = re.compile(r'[<>"|?*\x00-\x1f]')


def file_title(title):
    """`title` as a file name's part on every system: "Claire Hart: Secret in the Shadows" -> "Claire Hart - Secret in
    the Shadows" (Windows takes no colon), a slash a space, the other reserved characters dropped, no trailing dot or space."""
    text = _UNSAFE.sub('', title.replace(':', ' -').replace('/', ' ').replace('\\', ' ')).strip().rstrip('. ')
    return re.sub(r'\s+', ' ', text) or 'Game'


def export_name(name):
    """An episode file's name as every system can write it: as it is where it can, else as `file_title` has it (a story named
    on a Mac or a phone, "Who? Me.exp", ended Export Episodes on Windows: audit WID-1)."""
    name = re.split(r'[\\/]', name)[-1]
    stem, suffix = (name[:-4], name[-4:]) if name.lower().endswith('.exp') else (name, '.exp')
    if _UNSAFE.search(stem) or ':' in stem or stem != stem.strip().rstrip('. ') or not stem:
        stem = file_title(stem)
    return stem + suffix


def possessive(title):
    """"New Rules'" and "High School Story's", for the texts naming a game's own."""
    return f"{title}'" if title.endswith('s') else f"{title}'s"


@dataclass(frozen=True)
class DataScope:
    key: str                            # the chooser's key: `shs`, `cod`, `shs/hss`
    title: str                          # the game's own title ("High School Story"), or the base game's for the library
    whole: bool                         # the whole library (the chooser's Data Management)
    keep: Callable = field(repr=False)  # keep(record): whether the episode is the game's
    records: tuple = field(repr=False)  # the library's episodes `keep` keeps, in its order
    ids: frozenset = field(repr=False)  # the progress ids that are the game's (see the module's docstring)
    packs: frozenset = frozenset()      # an add-on game's packs (empty for the base game and the whole library)
    addon: str = None                   # an add-on game's own add-on (game_chooser.library_games' `addon`), if known

    @property
    def base(self):
        """SHS or CoD itself (or the whole library), not an add-on game."""
        return '/' not in self.key

    @property
    def file_title(self):
        return file_title(self.title)

    def owns_id(self, episode_id):
        """Whether an episode id's progress (finished, trophies, played, lines read, saves) is the game's."""
        return self.whole or episode_id in self.ids

    def owns_mini_game(self, owner_id):
        """Whether a mini-game's score or kept game is the game's (minigame_progress' owners): an episode's, or Endless',
        which are SHS's own."""
        return self.base if owner_id == ENDLESS else self.owns_id(owner_id)

    def owns(self, name):
        """Whether a progress file (a path under the library, `saves/<id>.shs-save.json`, `dtsaves/<id>/...`,
        `dtview/<id>.json`, `dtview_tree.json`: progress_bundle.member_episode's names) is the game's."""
        owner = member_episode(name)
        return owner is not None and (self.whole or owner in self.ids)

    def name_keys(self, state):
        """The keys of the names tables the game's episodes use (MenuState.name_set): None is the library's own table.
        The base game takes the library's table and, where its profile has one, the Creator's own (CREATOR_NAME_SET:
        a Creator episode is the base game's); the whole library every table."""
        if self.whole:
            return {None, *state.name_sets}
        keys = {state.name_set(record) for record in self.records}
        if self.base:
            keys.add(None)
            creator = getattr(GAMES.get(getattr(state.library, 'game_id', None)), 'CREATOR_NAME_SET', None)
            if creator is not None:
                keys.add(creator)
        return keys

    def store_keys(self, state):
        """The keys of the game stores the game's episodes keep (MenuState.store_for: by its names' key, '' for the
        library's own)."""
        keys = {key or '' for key in self.name_keys(state)}
        return keys | set(getattr(state, 'stores', None) or ()) if self.whole else keys


def _scope(library, key, title, whole, keep, packs=frozenset(), shared_tree=False, addon=None, waiting=()):
    records = tuple(record for record in library.episodes if keep(record))
    ids = {record['id'] for record in records} | set(waiting)
    for record in records:
        ids.update(progress_ids(record))
    if shared_tree:
        ids.add(SHARED_TREE)
    return DataScope(key=key, title=title, whole=whole, keep=keep, records=records, ids=frozenset(ids),
                     packs=frozenset(packs), addon=addon)


def whole_scope(library):
    """The whole library (the game chooser's Data Management): every episode, and progress kept for none."""
    base = library.game_id
    return _scope(library, base, GAMES[base].TITLE, True, lambda record: True, shared_tree=True)


def game_scope(library, view=None, waiting=()):
    """The game the library is open as: `view`, its add-on game (game_chooser.library_games' entry), or None for SHS's
    or CoD's own episodes (as Application.episode_filter keeps them)."""
    base = library.game_id
    if view is not None:
        packs = frozenset(view['packs'])
        return _scope(library, view['key'], view['title'], False, lambda record: record.get('pack_id') in packs, packs,
                      addon=view.get('addon'), waiting=waiting)
    others = addon_packs(base)
    return _scope(library, base, GAMES[base].TITLE, False, lambda record: not is_addon_episode(record, others),
                  shared_tree=True, waiting=waiting)


def sent_scope(library, sent):
    """The scope a sync sent from a game names (`sent`: the hello's `scope`, dict(key, title, packs); ROADMAP 3.69), in
    this device's `library`: its base game's own episodes, or the add-on game with those packs (whether or not its
    add-on is here yet). `owners` (the ids whose progress the sync's bundle holds: progress_bundle.bundle_owners) are the
    game's too where this library has no such episode: the sender sent its game's alone, and the episode may only come
    with the sync. None for a sync of whole libraries, or one of another game's library."""
    if not isinstance(sent, dict) or not isinstance(sent.get('key'), str):
        return None
    key = sent['key']
    owners = sent.get('owners')
    known = {SHARED_TREE, ENDLESS}
    for record in library.episodes:
        known.update((record['id'], *progress_ids(record)))
    waiting = ({owner for owner in owners if isinstance(owner, str)} - known) if isinstance(owners, list) else ()
    if key == library.game_id:
        return game_scope(library, waiting=waiting)
    base, _, sub = key.partition('/')
    packs = sent.get('packs')
    if base != library.game_id or not sub or not isinstance(packs, list) or not all(type(p) is int for p in packs):
        return None
    return game_scope(library, dict(key=key, sub=sub, title=str(sent.get('title') or sub), packs=frozenset(packs)),
                      waiting=waiting)


def scope_hello(scope):
    """What a sync's hello says of a game's scope (sent_scope reads it), or None for whole libraries."""
    if scope is None or scope.whole:
        return None
    return dict(key=scope.key, title=scope.title, packs=sorted(scope.packs))


def scope_addons(library, scope):
    """The add-ons a game's Data Management lists (Manage Add-Ons, Library Info, Storage, Verify; owner, 2026-12-09,
    ROADMAP 3.69), of ContentLibrary.listed_addons: every one for the whole library; an add-on game's own and those its
    episodes need; SHS's or CoD's own, those its episodes need and those no episode needs that are no add-on game's own
    (the X360 Arena Skin). Reads every episode's file the first time (ContentLibrary.episode_requires): off the UI
    thread."""
    listed = list(getattr(library, 'listed_addons', ()))
    if scope is None or scope.whole or not listed:
        return listed
    from .game_chooser import library_games
    owners = {}
    for game in library_games(library):
        owners.setdefault(game.get('addon'), set()).add(game['key'])
    used = {}
    for record in library.episodes:
        for name, _ in library.episode_requires(record):
            used.setdefault(name, set()).add(record['id'])

    def users(addon):
        return set().union(*(used.get(name, set()) for name in (addon['addon'], *addon.get('supersedes', ()))))
    kept = []
    for addon in listed:
        mine = users(addon) & scope.ids
        if not scope.base:
            if mine or scope.key in owners.get(addon['addon'], ()):
                kept.append(addon)
        elif mine or (not users(addon) and addon['addon'] not in owners):
            kept.append(addon)
    return kept


def deleted_addons(library, scope):
    """The add-ons Delete <Game> takes with an add-on game (owner, 2026-12-09; ROADMAP 3.69): its own, unless another
    game of the library is in the same add-on, and those only its episodes need. Never Split Packs Art (not listed)."""
    from .game_chooser import library_games
    others = {game.get('addon') for game in library_games(library) if game['key'] != scope.key}
    gone = []
    for addon in scope_addons(library, scope):
        names = {addon['addon'], *addon.get('supersedes', ())}
        users = {record['id'] for record in library.episodes
                 if any(name in names for name, _ in library.episode_requires(record))}
        own = addon['addon'] == scope.addon or any(game['key'] == scope.key and game.get('addon') == addon['addon']
                                                   for game in library_games(library))
        if addon['addon'] in others:
            continue
        if (own and users <= scope.ids) or (users and users <= scope.ids):
            gone.append(addon)
    return gone
