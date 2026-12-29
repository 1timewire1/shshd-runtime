"""shshd-runtime: splitting packs into episodes (owner, 2026-12-05; reference/PACK_SPLITTING_PLAN.md).

A pack holding several stories becomes one episode per story: a season set with a chapter menu (Troublemakers 2 and
3, A New Start 2 and 3), or an episode with a side story on its opening menu (7: A Fallon Family Christmas and The
Christmas Curse...). Each split episode is the pack's own file without the other stories' scripts, and a split record
(episode_split.py, resource 9) saying which of the pack's menus it answers and where its story ends, so it plays the
pack's scripts byte for byte: a save made in the pack plays on in it (EpisodeResources.same_content).

`PACKS` is the table, made by playing every pack through: for each pack, the digest of its menu script (a pack is only
split when its scripts are the ones the table was made from) and its stories. One story may have several copies: a
standalone episode the library holds (matched by its text, `episode_index.signature_overlap`), and a story of one pack
or more (A New Start 3's seventh chapter is 7: A Fallon Family Christmas's own story). `plan` lists each story's copies
and preselects one: with "Keep only missing" a held copy; with "Replace all" the HD one, a held one on a tie (it keeps
its polls; owner, 2026-12-05); either way the one with a game in progress, when only one has. `apply` makes the
chosen splits, takes the packs and the replaced copies out, and moves a pack's saved game to the story its scene is in.

`REMOVABLE` sets (A New Start 4 and 5, Sets 9-12) are only offered for removal, when the library holds every chapter.

Season 1: A New Start stays whole: its later episodes take the player's names and scores from Episode One's script
and can't start on their own (tried 2026-12-05).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field

from .episode_index import script_signature, signature_overlap
from . import moves, split_art
from .addons import RESOURCE as ADDON_RECORD, requires_bytes
from .episode_info import RESOURCE as INFO_RESOURCE, info_bytes
from .episode_split import split_bytes
from .exp import ContentError, ExpArchive, Metadata, encode_exp, read_file_resource

MENU = 25001
MATCH = 0.8                     # a held episode is a story's copy at this text overlap (copies 0.91-1.0, others < 0.15)
METADATA = 1
VERSION_RESOURCE = 5            # (episode_version.py: a split is a new episode, not a version of the pack)
HD, STANDARD = 'hd', 'standard'


@dataclass(frozen=True)
class Story:
    """One story of a pack, as an episode: its title and ids (a held copy's where the library has one, else following
    the originals' pattern: guesses), the menu answers that start it ((scene, pc, value)...), its scripts, and the
    choices where it ends ((scene, pc)...). `role`: 'chapter' (a set's), 'main' (a side-story pack's own story), 'side',
    or 'copy' (a set's copy of another pack's story: that pack's copy is preselected). `category` and `order` place a
    story no catalog knows; `description` is its info card's text where the game's store has none (episode_info.py).
    `shared_with`: another game whose library may hold the story too (its key): there, it is not split out (CoD's
    Christmas Curse stays with SHS: reference/COD_SPLIT_SORT_PLAN.md, decision 5)."""
    title: str
    pack_id: int
    episode_id: int
    file: str
    scripts: tuple
    answers: tuple
    ends: tuple = ()
    role: str = 'chapter'
    category: str | None = None
    order: float | None = None
    description: str | None = None
    shared_with: str | None = None

    @property
    def key(self):
        return self.pack_id, self.episode_id


@dataclass(frozen=True)
class Pack:
    name: str
    menu: str                   # the first 16 hex digits of the SHA-256 of its menu script (resource 25001)
    kind: str                   # 'set' or 'side'
    stories: tuple = field(default_factory=tuple)
    menus: tuple = ()           # menu scripts every story loads before its own (Volume 13's 25002): kept in each split


def _file(prefix, title):
    return f"{prefix}_{re.sub(r'[^A-Za-z0-9]+', '_', title.split(': ', 1)[-1]).strip('_')}.exp"


def _set(name, digest, chapters, *, common=(), halves, first_half, second_half, split, category=None):
    """A season set: `chapters` (title, (pack, episode), file or None, scripts, extra answers, ends[, place]) in order;
    each is started by answering `common`, then the halves menu (pc `halves`: 0 first half, 1 second), then the half's
    menu (pc `first_half` or `second_half`) with its place in the half: its place in `chapters` unless given (a story
    reached through another chapter's entry, as Paige's is through Holiday Special's)."""
    stories = []
    for index, chapter in enumerate(chapters):
        title, (pack, episode), file, scripts, extra, ends = chapter[:6]
        index = chapter[6] if len(chapter) > 6 else index
        second = index >= split
        answers = tuple(common) + ((MENU, halves, int(second)),
                                   (MENU, second_half if second else first_half, index - split if second else index))
        stories.append(Story(title, pack, episode, file, tuple(scripts), answers + tuple(extra), tuple(ends),
                             'chapter' if not extra or extra[-1][2] == 0 else 'side', category))
    return Pack(name, digest, 'set', tuple(stories))


def _pairs(first, count):
    return [(first + 2 * i, first + 2 * i + 1) for i in range(count)]


_TM2 = ('1: The Tutors', '2: Homecoming Kiss', "3: A Troublemaker's Thanksgiving", "4: Nate's Revenge", '5: Getaway',
        '6: Christmas Stories')
_TM2_IDS = ((2101, 10), (2101, 20), (2002, 30), (2101, 40), (2101, 50), (2101, 60))
_TM2_FILES = ('2_1_The_Tutors.exp', '2_2_Homecomingkiss.exp', '2_3_A_Troublemakers_Thanksgiving.exp',
              '2_4_Nates_Revenge.exp', '2_5_Getaway.exp', '2_6_Christmas_Stories.exp')
_TM3 = ('1: The Date', '2: Pyramid Scheme', '3: The Secret Life of Owen Harris', '4: Exposed', '5: Spencer Betrayed',
        '6: The Winter Dance', '7: Heart to Hart', '8: Hart Attack')
_ANS2 = ("1: Howard's Return", '2: Swim Team Retreat, Part 1', '3: Swim Team Retreat, Part 2', "4: Howard's Secret",
         '5: Psych Project, Subject: Owen', '6: Psych Project, Subject: Paige', '7: The Halloween Dance, Part 1',
         '8: The Halloween Dance, Part 2')
_ANS3 = ('1: Basketball Tryouts', '2: The Dance_Dilemma, Part 1', '3: The Dance Dilemma, Part 2',
         "4: Paige's Thanksgiving Party", '5: The Snow Ball, Part 1', '6: The Snow Ball, Part 2',
         '7: A Fallon Family Christmas', '8: Holiday Special')
_PAIGE = "Paige's Nightmare After Christmas"
_ANS_CATEGORY = 'A New Start'

PACKS = {pack.name: pack for pack in (
    # Troublemakers 2 and 3: "Select from chapters 1-3 / 4-6" (1-4 / 5-8), then the chapter; each chapter is two
    # scripts and ends by loading the menu script again. The missing chapters take the season's pattern.
    _set('Troublemakers_Season_2.exp', 'fe228a5cda35170a',
         [(t, i, f, s, (), ()) for t, i, f, s in zip(_TM2, _TM2_IDS, _TM2_FILES, _pairs(25002, 6))],
         halves=108, first_half=134, second_half=182, split=3, category='Troublemakers'),
    _set('Troublemakers_Season_3.exp', '0a8434c90781bb3c',
         [(t, (2201, 10 * (k + 1)), _file(f'3_{k + 1}', t), s, (), ()) for k, (t, s) in enumerate(zip(_TM3, _pairs(25002, 8)))],
         halves=108, first_half=134, second_half=195, split=4, category='Troublemakers'),
    # A New Start 2 and 3 (HD; the library's standalones are the standard release): "Start from the beginning / Select
    # a chapter", the halves, the chapter. Chapter ends load the menu script.
    _set('A_New_Start_Season_2.exp', '32dbfaa7d8b186c1',
         [(t, (1401, 10 * (k + 1)), _file(f'2_{k + 1}', t), s, (), ()) for k, (t, s) in enumerate(zip(_ANS2, _pairs(25002, 8)))],
         common=((MENU, 108, 1),), halves=132, first_half=158, second_half=219, split=4, category=_ANS_CATEGORY),
    # A New Start 3: chapter 7 ends at "Play 'A Christmas Curse.' / Return to the episode menu / ... season menu"
    # (the Curse itself is only reached from there: it comes from 7: A Fallon Family Christmas); chapter 8 opens on
    # "Play 'Howard's Holidays' / Play 'Paige's Nightmare After Christmas' / Go back", which Howard's comes back to.
    _set('A_New_Start_Season_3.exp', '900b9b1fe6c8ec28',
         [(t, (1501, 10 * (k + 1)), _file(f'3_{k + 1}', t), s, (), ()) for k, (t, s) in enumerate(zip(_ANS3[:6], _pairs(25002, 6)))]
         + [(_ANS3[6], (1501, 70), '3_7_A_Fallon_Family_Christmas.exp', (25015,), (), ((25015, 2214),)),
            (_ANS3[7], (1501, 80), '3_8_Howards_Holidays.exp', (25017,), ((25017, 104, 0),), ((25017, 104),)),
            # (Paige's is reached through Holiday Special's entry, the second half's fourth: 2026-12-11, it was given
            # a fifth the menu doesn't have, so its menu was shown; episode_split.REPAIRS mends splits made so)
            (_PAIGE, (1501, 81), 'Paiges_Nightmare_After_Christmas.exp', (25017, 25018), ((25017, 104, 1),),
             ((25017, 104),), 7)],
         common=((MENU, 108, 1),), halves=132, first_half=158, second_half=219, split=4, category=_ANS_CATEGORY),
    # Side stories: the pack's opening menu picks one; the pack's own story keeps its identity.
    Pack('3_7_A_Fallon_Family_Christmas.exp', '2e821263cadeb0b5', 'side', (
        Story(_ANS3[6], 1501, 70, '3_7_A_Fallon_Family_Christmas.exp', (25002,), ((MENU, 118, 0),), ((25002, 2215),),
              'main', _ANS_CATEGORY),
        Story('The Christmas Curse', 7, 9011, 'Magic_School_The_Christmas_Curse.exp', (25003,), ((MENU, 118, 1),),
              ((25003, 2108),), 'side', 'Magic School', 9001.5))),
    Pack('1_9_College_Scavenger_Hunt.exp', '482761db5c6f38f5', 'side', (
        Story('College Scavenger Hunt', 1901, 90, '1_9_College_Scavenger_Hunt.exp', (25002,), ((MENU, 125, 0),),
              role='main'),
        Story('Magic School Homecoming', 7, 9013, 'Magic_School_Homecoming.exp', (25003,), ((MENU, 125, 1),),
              role='side', category='Magic School', order=9003.5))),
    Pack('3_8_Howards_Holidays.exp', '29b8ddaca1cdaac4', 'side', (
        Story(_ANS3[7], 1501, 80, '3_8_Howards_Holidays.exp', (25001,), ((MENU, 193, 0),), role='main',
              category=_ANS_CATEGORY),
        Story(_PAIGE, 1501, 81, 'Paiges_Nightmare_After_Christmas.exp', (25002,), ((MENU, 193, 1),), role='side',
              category=_ANS_CATEGORY, order=80.5))),
    Pack('11_4_The_Last_Straw.exp', 'cf30e58114c8b610', 'side', (
        Story('4: The Last Straw', 1101, 4, '11_4_The_Last_Straw.exp', (25002, 25003), ((MENU, 112, 1),), role='main'),
        Story("Mother's Day", 1101, 41, 'Mothers_Day.exp', (25001,), ((MENU, 112, 0),), role='side',
              category='Season 11', order=4.5))),
    Pack('amanda_valentines.exp', 'dec50502089248d8', 'side', (
        Story("Amanda's Valentine's Day", 7, 2004, 'amanda_valentines.exp', (25003, 25004, 25005), ((MENU, 123, 0),),
              role='main'),
        Story('Soul Searching: A Claire Hart Story', 7, 20041, 'Soul_Searching.exp', (25002,), ((MENU, 123, 1),),
              role='side', category='Premium Content', order=2004.5))),
)}

# Sets whose chapters are all standalones too: only removed. Each chapter's first script (a chapter runs to the next).
REMOVABLE = {
    'A_New_Start_Season_4.exp': tuple(range(25002, 25017, 2)),
    'A_New_Start_Set_5.exp': tuple(range(25002, 25017, 2)),
    'Set_9.exp': (25002, 25005, 25008, 25011, 25014, 25017, 25020, 25023),
    'Set_10.exp': (25002, 25005, 25009, 25012, 25014, 25017, 25020, 25023),
    'Set_11.exp': (25002, 25004, 25006, 25008, 25011, 25013, 25015, 25017),
    'Set_12.exp': tuple(range(25002, 25017, 2)),
}


def tables(game):
    """The game's packs ({file name: Pack}) and its removable sets: SHS's above, another game's from its profile
    (`split_packs`: Cause of Death's, cod/split_packs.py), else none."""
    if game == 'shs':
        return PACKS, REMOVABLE
    from .games import GAMES
    made = getattr(GAMES.get(game), 'split_packs', None)
    return (made(), {}) if made is not None else ({}, {})


def held_keys(directory, game):
    """The stories (pack id, episode id) the library at `directory` holds: its episodes and its packs' stories. Read
    from its manifest; an unreadable or missing one holds none."""
    try:
        manifest = json.loads((directory / 'library.json').read_text(encoding='utf-8'))
        records = [r for r in manifest['episodes'] if isinstance(r, dict) and 'file' in r and not r.get('legacy')]
    except (OSError, ValueError, KeyError, TypeError):
        return frozenset()
    packs = tables(game)[0]
    keys = set()
    for record in records:
        if isinstance(record.get('pack_id'), int) and isinstance(record.get('episode_id'), int):
            keys.add((record['pack_id'], record['episode_id']))
        if record.get('name') in packs and not record.get('split'):
            keys.update(story.key for story in packs[record['name']].stories)
    return frozenset(keys)


def menu_digest(archive):
    return hashlib.sha256(archive.read(MENU)).hexdigest()[:16] if MENU in archive.entries else ''


def _archive(library, record):
    return ExpArchive((library.directory / record['file']).read_bytes())


def _bundled(record):
    from .content import is_bundled
    return is_bundled(record)


def _candidate(record):
    return 'file' in record and not record.get('split') and not record.get('legacy') and not _bundled(record)


def find_packs(library):
    """The library's packs that can be split ({record id: Pack}; the table's, with the scripts it was made from) and
    its sets that can only be removed ({record id: chapters' first scripts})."""
    table, sets = tables(getattr(library, 'game_id', None))
    packs, removable = {}, {}
    for record in library.episodes:
        name = record.get('name')
        if not _candidate(record) or (name not in table and name not in sets):
            continue
        if name in table:
            try:
                menu = read_file_resource(library.directory / record['file'], MENU)     # (its index and one record)
            except (OSError, ValueError, ContentError):
                continue
            if menu is not None and hashlib.sha256(menu).hexdigest()[:16] == table[name].menu:
                packs[record['id']] = table[name]
        else:
            removable[record['id']] = sets[name]
    return packs, removable


def offered(library):
    """Whether the library has a pack to split or a set to remove (Data Management's Split Packs; the offers after an
    import and on a library's first opening since)."""
    packs, removable = find_packs(library)
    return bool(packs or removable)          # (whether a set's chapters are all held is the plan's to say: it reads them)


@dataclass
class Copy:
    """One copy of a story: an episode the library holds (`story` None), or a pack's story to split out of it."""
    record: dict                # the held episode, or the pack
    variant: str | None
    saved: bool                 # a game in progress in this copy (in the pack: in this story's scripts)
    story: Story | None = None

    @property
    def held(self):
        return self.story is None


@dataclass
class Row:
    key: tuple                  # (pack id, episode id)
    title: str
    copies: list
    pick: int = 0               # the copy preselected (the player may change it)

    @property
    def missing(self):
        return not any(copy.held for copy in self.copies)


@dataclass
class Plan:
    packs: list                 # the packs split (records), each taken out after
    removable: list             # the sets removed whole (records): every chapter held
    rows: list
    chapters: dict = field(default_factory=dict)    # a removable set's id: [(its chapter's scripts, the held copy)]

    @property
    def changes(self):
        return bool(self.packs or self.removable)


def _saved_scene(library, record):
    """The scene of a game in progress in `record` (its autosave first), or None."""
    saves = library.directory / 'saves'
    for suffix in ('.shs-auto.json', '.shs-save.json'):
        path = saves / (record['id'] + suffix)
        if path.is_file() and library.has_saved_game(record):
            try:
                scene = json.loads(path.read_text(encoding='utf-8')).get('scene')
            except (OSError, ValueError, AttributeError):
                continue
            if type(scene) is int:
                return scene
    return None


def _matches(held, signature):
    return [r for r in held if signature_overlap(signature, r.get('signature', '')) >= MATCH]


def plan(library, *, replace=False, only=None, elsewhere=None):
    """What splitting the library's packs (those with ids in `only`, or all) would do: a row per story with its copies,
    one preselected (module doc). `elsewhere` ({game: keys}, held_keys) is what the other games' libraries hold: a
    story `shared_with` one of them that holds it gets no row (it goes with its pack)."""
    packs, removable = find_packs(library)
    if only is not None:
        packs = {k: v for k, v in packs.items() if k in only}
        removable = {k: v for k, v in removable.items() if k in only}
    records = {r['id']: r for r in library.episodes}
    # (a pack or set not being split is a held copy too, as is an episode split before)
    held = [r for r in library.episodes if r['id'] not in packs and r['id'] not in removable
            and 'file' in r and not r.get('legacy') and not _bundled(r)]
    rows, gone = {}, []
    for record_id, pack in packs.items():
        record = records[record_id]
        archive = _archive(library, record)
        programs = archive.programs()
        scene = _saved_scene(library, record)
        gone.append(record)
        for story in pack.stories:
            if story.shared_with and story.key in (elsewhere or {}).get(story.shared_with, ()):
                continue
            row = rows.get(story.key)
            if row is None:
                signature = script_signature({s: programs[s] for s in story.scripts if s in programs})
                copies = [Copy(r, r.get('variant'), library.has_saved_game(r)) for r in _matches(held, signature)]
                row = rows[story.key] = Row(story.key, story.title, copies)
            row.copies.append(Copy(record, record.get('variant'), scene in story.scripts, story))
    removed, chapters = [], {}
    for record_id, firsts in removable.items():
        record = records[record_id]
        programs = _archive(library, record).programs()
        bounds = list(firsts) + [max(s for s in programs if s < 26000) + 1]
        found = []
        for a, b in zip(bounds, bounds[1:]):
            scripts = tuple(s for s in range(a, b) if s in programs)
            # (a pack being split counts: Set 11's fourth chapter is 4: The Last Straw with its Mother's Day)
            copies = _matches(held + gone, script_signature({s: programs[s] for s in scripts}))
            if not copies:
                break
            found.append((scripts, copies[0]))
        else:
            removed.append(record)
            chapters[record_id] = found
    for row in rows.values():
        row.copies.sort(key=lambda copy: copy.story is not None and copy.story.role == 'copy')     # (stable)
        row.pick = preselect(row.copies, replace)
    return Plan(gone, removed, sorted(rows.values(), key=lambda row: row.key), chapters)


def _shared_art(library, record, archive):
    """{resource: shared number} where the game keeps this pack's split art in the shared add-on (split_art.py),
    else None (whole copies)."""
    if ADDON_RECORD in archive.entries:
        return None                                 # (a pack that declares add-ons of its own keeps its art)
    return split_art.numbers(getattr(library, 'game_id', None), record['name'], menu_digest(archive), archive)


def preselect(copies, replace):
    """The copy a row preselects (module doc)."""
    saved = [i for i, copy in enumerate(copies) if copy.saved]
    if len(saved) == 1:
        return saved[0]
    if not replace:
        held = [i for i, copy in enumerate(copies) if copy.held]
        if held:
            return held[0]
    for want in (lambda c: c.variant == HD and c.held, lambda c: c.variant == HD, lambda c: c.held, lambda c: True):
        found = [i for i, copy in enumerate(copies) if want(copy)]
        if found:
            return found[0]
    return 0


def build(archive, pack_record, pack, story, *, titles=None, name=None, art=None, game=None):
    """The split episode's bytes: the pack's resources without its other stories' scripts (and without an episode
    version), its own metadata and its split record. With `art` ({resource: shared number}, split_art.numbers), the
    pack's art stays in the library's shared art add-on instead: the episode requires it and maps its art there."""
    others = ({s for other in pack.stories if other is not story for s in other.scripts} - set(story.scripts)
              - {MENU} - set(pack.menus))
    resources = {rid: archive.read(rid) for rid in archive.entries
                 if rid not in others and rid not in (METADATA, VERSION_RESOURCE, INFO_RESOURCE)
                 and not (art and rid in art)}
    titles = tuple(titles or ()) or (story.title,) * 5
    resources[METADATA] = Metadata(story.pack_id, story.episode_id, (tuple(titles) + (titles[0],) * 5)[:5]).to_bytes()
    record = dict(pack=dict(sha256=pack_record['sha256'], name=pack_record['name'], pack_id=pack_record['pack_id'],
                            episode_id=pack_record['episode_id']),
                  answers=[list(a) for a in story.answers], ends=[list(e) for e in story.ends],
                  scripts=sorted(set(story.scripts) | set(pack.menus)))
    if story.description:
        resources[INFO_RESOURCE] = info_bytes(story.description)
    if story.category:
        record['category'] = story.category
    if story.order is not None:
        record['order'] = story.order
    if art:
        record['art'] = art_record(archive, art, game)
        resources[ADDON_RECORD] = requires_bytes([(split_art.ADDON, split_art.REVISION)])
    from .episode_split import RESOURCE
    resources[RESOURCE] = split_bytes(record)
    return encode_exp(resources)


def art_record(archive, art, game):
    """A split record's `art` (episode_split.py) for the pack in `archive` whose art `art` maps to shared numbers: the
    map and, for SHS, the release its art is, which the split episode's own pictures no longer tell (its HD twins and
    SD Portraits go by it). Cause of Death's splits name none: its HD backgrounds come by its own path whatever the
    release (content.py `raw_asset`), and they were made without one."""
    from .episode_index import image_variant
    variant = image_variant(archive) if game == 'shs' else None
    return dict(addon=split_art.ADDON, map=[[rid, number] for rid, number in sorted(art.items())],
                **({'variant': variant} if variant else {}))


@dataclass
class Result:
    added: list = field(default_factory=list)       # the split episodes' records
    removed: list = field(default_factory=list)     # packs, sets and replaced copies taken out
    moved: list = field(default_factory=list)       # (pack record, split record) a game in progress went to
    lost: list = field(default_factory=list)        # records whose game in progress had nowhere to go
    # (old record, new record, scripts or None, role): the player's marks to follow (MenuState.adopt_split). `scripts`
    # are the story's in the old record (a pack's), with `role` its Story.role; None for another copy of the same story.
    progress: list = field(default_factory=list)
    unfinished: list = field(default_factory=list)  # the removed whose files another program holds (moves.finish's to do)


def apply(library, plan, picks=None):
    """Make `plan` so, with `picks` ({row key: copy index}, else each row's preselected copy): the chosen splits added,
    the packs, removable sets and replaced copies taken out, a pack's game in progress moved to the split its scene
    is in. Returns a Result. What it is about to do is noted first (moves.note_split), for an app ended before the marks have
    followed (audit WIP-11)."""
    picks = picks or {}
    result = Result()
    builds, drop = [], {r['id']: r for r in plan.packs + plan.removable}
    for row in plan.rows:
        chosen = row.copies[picks.get(row.key, row.pick)]
        if chosen.held:
            continue
        for copy in row.copies:
            if copy.held:
                drop[copy.record['id']] = copy.record
        held = next((c.record for c in row.copies if c.held), None)
        builds.append((chosen, held))
    archives, shared, pieces = {}, {}, {}
    table = tables(getattr(library, 'game_id', None))[0]
    episodes = []
    for chosen, held in builds:
        pack_record = chosen.record
        archive = archives.get(pack_record['id'])
        if archive is None:
            archive = archives[pack_record['id']] = _archive(library, pack_record)
            shared[pack_record['id']] = _shared_art(library, pack_record, archive)
            for rid, number in (shared[pack_record['id']] or {}).items():
                if number not in pieces:
                    pieces[number] = archive.read(rid)
        name = held['name'] if held is not None else chosen.story.file
        titles = held.get('titles') if held is not None else None
        data = build(archive, pack_record, table[pack_record['name']], chosen.story, titles=titles, name=name,
                     art=shared[pack_record['id']], game=getattr(library, 'game_id', None))
        episodes.append((data, name, {}))
    if pieces:
        # (first: the add-on the split episodes need; one the library holds already takes these pieces in)
        episodes.insert(0, (split_art.store_bytes(pieces), split_art.FILE, {}))
    # (a split episode's id is its bytes' digest: who gets what is known before the library changes)
    by_story = {(chosen.record['id'], chosen.story): dict(id=hashlib.sha256(data).hexdigest())
                for (chosen, held), (data, name, _) in zip(builds, episodes[1:] if pieces else episodes)}
    for row in plan.rows:
        chosen = row.copies[picks.get(row.key, row.pick)]
        target = chosen.record if chosen.held else by_story[(chosen.record['id'], chosen.story)]
        for copy in row.copies:
            if copy.record is not target:
                result.progress.append((copy.record, target, None if copy.held else copy.story.scripts,
                                        None if copy.held else copy.story.role))
    # (first: a set's chapter whose copy is a pack being split hands it on to the pack's stories after)
    result.progress[:0] = [(drop[record_id], held, scripts, 'chapter')
                           for record_id, found in plan.chapters.items() for scripts, held in found]
    # The scenes of each pack's own menus (where its stories' answers are given): a game saved there has no story to
    # carry on in, but nothing of one is lost either (v1.2.1 smoke test: First Date, First Kiss, First Kill saved at its
    # menu was reported as a game that couldn't be kept).
    menus = {}
    for row in plan.rows:
        for copy in row.copies:
            if not copy.held:
                menus.setdefault(copy.record['id'], set()).update(answer[0] for answer in copy.story.answers)
    scenes = {record_id: _saved_scene(library, record) for record_id, record in drop.items()}
    targets = {record_id: next((new['id'] for (pack_id, story), new in by_story.items()
                                if pack_id == record_id and scene in story.scripts), None)
               for record_id, scene in scenes.items() if scene is not None}
    moves.note_split(library, drop.values(), {old: new for old, new in targets.items() if new is not None},
                     [(old['id'], new['id'], None if scripts is None else list(scripts), role)
                      for old, new, scripts, role in result.progress])
    before = {r['id'] for r in library.episodes}
    library._install_episodes(episodes, drop=set(drop), replace_saved=True)
    now = {r['id']: r for r in library.episodes}
    result.added = [r for r in library.episodes if r['id'] not in before]
    result.progress = [(old, now.get(new['id'], new), scripts, role) for old, new, scripts, role in result.progress]
    for record in drop.values():
        scene, target = scenes[record['id']], now.get(targets.get(record['id']))
        if target is None and scene is not None and scene not in menus.get(record['id'], ()):
            result.lost.append(record)
        result.removed.append(record)
        try:
            if target is not None:
                library.move_episode_files(record, target)
                result.moved.append((record, target))
            library.forget_episode_files(record)
            (library.directory / record['file']).unlink(missing_ok=True)
        except OSError as error:            # (one file held: the other packs' games follow all the same)
            logging.warning('Split Packs: %s', error)
            result.unfinished.append(record)
    return result


# -- Split episodes made before their game shared their art (owner, 2026-12-05: SHS's g54 splits) ------------------------

def unshared(library):
    """The library's split episodes that hold a whole copy of their pack's art where the game now keeps it in the
    shared add-on (split_art.table names their pack). Reads each one's split record only: whether its art is still
    the numbered pieces is `share_art`'s to check."""
    from .episode_split import RESOURCE, MAGIC
    found = split_art.table(getattr(library, 'game_id', None))
    if found is None:
        return []
    records = []
    for record in library.episodes:
        split = record.get('split')
        if (not isinstance(split, dict) or split.get('name') not in found[0] or 'file' not in record
                or record.get('legacy')):
            continue
        try:
            data = read_file_resource(library.directory / record['file'], RESOURCE)
            kept = json.loads(data[len(MAGIC):]) if data is not None and data.startswith(MAGIC) else None
        except (OSError, ValueError, UnicodeError, ContentError):
            continue
        if isinstance(kept, dict) and 'art' not in kept:
            records.append(record)
    return records


def share_art(library, records=None):
    """`records` (else `unshared`'s) made again as `build` makes them today: their scripts kept, their art in the
    library's shared add-on. A split's pack art that is not the numbered pieces, or a pack that declared add-ons of its
    own, keeps its copy. Each new copy plays the same scripts, so it carries the old one (its saves, Decision Tree and
    undo chain move to it, and the player's marks follow: ContentLibrary `last_carried`, MenuState.adopt_carried).
    Returns [(old record, new record)]."""
    from .episode_split import RESOURCE, split_record
    game = getattr(library, 'game_id', None)
    pieces, episodes, carried = {}, [], {}
    for record in unshared(library) if records is None else records:
        try:
            archive = _archive(library, record)
            kept = split_record(archive)
        except (OSError, ContentError):
            continue
        if kept is None or 'art' in kept or ADDON_RECORD in archive.entries:
            continue
        art = split_art.numbers(game, kept['pack']['name'], menu_digest(archive), archive)
        if not art:
            continue
        resources = {rid: archive.read(rid) for rid in archive.entries if rid not in art}
        resources[ADDON_RECORD] = requires_bytes([(split_art.ADDON, split_art.REVISION)])
        resources[RESOURCE] = split_bytes(dict(kept, art=art_record(archive, art, game)))
        for rid, number in art.items():
            if number not in pieces:
                pieces[number] = archive.read(rid)
        data = encode_exp(resources)
        carried[hashlib.sha256(data).hexdigest()] = record
        episodes.append((data, record['name'], {}))
    if not episodes:
        return []
    episodes.insert(0, (split_art.store_bytes(pieces), split_art.FILE, {}))
    for sha, record in carried.items():
        for suffix in ('.jpg', '.none'):            # (the same pictures: its preview is the new copy's)
            preview = library.directory / 'thumbs' / (record['id'] + suffix)
            if preview.is_file():
                preview.replace(preview.with_name(sha + suffix))
    library._install_episodes(episodes, carried=carried)
    pairs = list(getattr(library, 'last_carried', ()))
    from .hd_twins import carry
    carry(library, pairs)                           # (the same pictures: not searched again for HD twins)
    return pairs
