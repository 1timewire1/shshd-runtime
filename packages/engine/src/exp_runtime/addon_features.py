"""shshd-runtime: what an add-on declares about itself (owner, 2026-11-25; CUSTOM_ADDONS_PLAN.md, Part A1).

A translated game's add-on is known to the runtime through its game profile's tables (Cause of Death's `LOOK_BANKS`,
`DIALOGUE_SKINS`, `TITLE_LOOKS`... in cod/profile.py), so adding a game meant changing the project. An add-on may instead
carry a **manifest**, a JSON resource (FEATURES), that declares the same things, and a user-made add-on needs no change in
the project at all: its art, sounds and data are the whole of it.

The manifest (version 1; every part but `version` and `game` optional):

    {"version": 1, "game": "cod", "pack": 31950,
     "tag": {"code": "UST", "badge": "UST", "colour": [r, g, b], "category": "User Test"},
     "primary": true,                                   the Creator's primary add-on for a project (ADDON_FEATURE_PACKS)
     "narration_portraits": true,                       TRANSLATED_NARRATION_PORTRAITS
     "backdrop_dim": 102,                               TRANSLATED_BACKDROP_DIM (0-255)
     "story_photo": true,                               STORY_OBJECT_PHOTO
     "case_titles": true,                               PREVIEW_CASE_TITLE
     "look_banks": {"spec": 26998, "base": 30000},      LOOK_BANKS
     "backdrop_slices": {"spec": 26998},                BACKDROP_SLICES; with "upright": true (UPRIGHT_SLICES) the scenes
                                                        are upright pictures filled and panned as Claire Hart's slices
                                                        are, with no 4:3 Layout (High School Story's Choices pictures)
     "frame_backdrop": 26999,                           TRANSLATED_FRAME_BACKDROP
     "frame_backdrop_fills": false,                     FRAME_BACKDROP_FILLS: a photo covers the frame (the default);
                                                        false keeps a panel's own way (Claire Hart's)
     "minigames": true,                                 TRANSLATED_MINIGAMES: Use Translated Mini-Games changes its episodes
     "hint_setting": true,                              UNLIMITED_HINTS: its rounds' one recharging Hint (rules.powerups
                                                        'hint') takes the Unlimited Hints switch, off by default
     "side_backdrop": {"key": "usertest", "name": "User Test", "resource": 26999},         SIDE_BACKDROPS (the Backdrop setting)
     "title_look": {"key": "usertest", "name": "User Test", "spec": 26960},               TITLE_LOOKS, TITLE_LOOK_PACKS
     "title_music": {"key": "usertest", "name": "User Test", "resource": 26990},          TITLE_MUSIC, TITLE_MUSIC_PACKS
     "skin": {"key": "usertest", "name": "User Test", "spec": 29100, "font_prefix": "USERTEST"},   DIALOGUE_SKINS (Story UI)
     "rounds": {"spec": 26000, "key_base": 40000, "key_count": 10000, "rules": "shadows"},  ROUND_SOURCES (A2)
     "ambience": {"loops": {"26010": [26901, 0.5]}},    AMBIENCE_LOOPS: while a backdrop shows, its loop (an add-on
                                                        sound) plays under the music at that share of Sound's volume;
                                                        optional "preload": [26901], AMBIENCE_PRELOAD: loops decoded
                                                        ahead, as a cutscene's first frame loads (a long one stops the
                                                        music while it decodes)
     "feedback_cues": {"26985": 1, "26986": -1},        TRANSLATED_FEEDBACK_MUSIC: Choice Hints read these sounds (79) or
                                                        music (80) as right (+) or wrong (-) answers
     "stat_hints": {"32000": 0.2, "32003": -1},         TRANSLATED_STAT_HINTS: owner-0 stats, a change times its weight
                                                        better (+) or worse (-)
     "choice_loops": true,                              CHOICE_LOOP_PACKS: a loop back to the question is a wrong answer
     "choice_marks": {"12": [{"options": ["Yes!", "No."], "marks": {"0": "right", "1": "wrong"}}]}
                                                        TRANSLATED_CHOICE_MARKS (ROADMAP 3.44, AUTHORED_MARKS_PLAN.md):
                                                        authored right/wrong (better/worse) answers, by episode id (or
                                                        "pack:id" for another pack the add-on serves): a
                                                        question is matched by its options (spaces trimmed), and by its
                                                        "title" and "text" where the entry gives them; Choice Hints shows
                                                        the marks over its preview's, for the answers they name
     "relationship_key": 30407,                         TRANSLATED_RELATIONSHIP_KEYS: the relationship property Choice Hints
                                                        read in place of 407
     "episode_groups": {"labels": ["Main Story", "Dates"], "story_order": "Story Order",
                        "episodes": {"12": [0, 3, 7]}}  EPISODE_GROUPS: the add-on game's lists by kind (owner, 2026-12-05,
                                                        High School Story's): each episode id's [list (an index of labels),
                                                        place in that list, place in the story]; the lists show in labels'
                                                        order, each in its places' order, and with `story_order` Now Airing's
                                                        button is that name and lists them all in story order (in place of
                                                        Recently Played, which a game without air dates has otherwise);
                                                        optional "promos": [ids], its episodes that only promote other
                                                        games (High School Story's Choices and Hollywood U promos), left out
                                                        of its lists while Skip Promos' Other Games is on (owner, 2026-12-05)
     "descriptions": {"12": "Text."}                    EPISODE_DESCRIPTIONS: its episodes' info cards (owner, 2026-12-30), by
                                                        episode id; an episode's own (resource 8) comes first

A game's built-in add-ons may be declared the same way by its profile (ADDON_MANIFESTS: Claire Hart's `chc` and `ch2`,
owner 2026-11-28, in place of their rows in the tables). Those take part in the tables always, as the rows did, whatever
library is open, and win over other add-ons' manifests as the rows did; an add-on's own manifest, should a later revision
carry one, replaces its built-in one.

Resources named here are the add-on's own. The pack's episodes take these settings exactly as a built-in game's do: each
declaration becomes an entry of the profile table named beside it, in that table's own shape (`contributions`), and
`game_table` is the profile's table with every active manifest's entries merged in. The profile's own entries win, so a
manifest can't change a built-in game.

Which manifests are active: those of the add-ons in the library opened last for each game (`activate`; a library is one
game's, and the app holds one per game at a time). They are read lazily and kept until the library's add-ons change, so
importing or removing an add-on takes effect at once. A manifest's rows are for its own stories: those naming a pack whose
episodes here don't require the add-on (the game's own, another maker's) are left out (`_own_packs`, audit IMP-13).
"""
import json
import logging
import re
import weakref

FEATURES = 26948                     # the manifest's resource in an add-on (free in every add-on, checked 2026-11-25)
VERSION = 1
KEY = re.compile(r'[a-z][a-z0-9_]{0,23}')         # a choice's key (setting values: Title Screen Look, Story UI...)
TAG = re.compile(r'[A-Z][A-Z0-9]{1,7}')          # an episode title's tag, " (UST)"
RULES = ('shadows', 'classic')
# The settings' own values a choice's key can't take (2026-11-28): Off / Default / Auto, Backdrop's SHS HD, and Title Screen
# Music's two base games' tunes (C2 third pass).
RESERVED_KEYS = frozenset({'off', 'default', 'auto', 'hd', 'shs', 'cod'})
_active = {}                         # game -> weakref to its library


class ManifestError(ValueError):
    pass


def _int(value, name, low=0, high=65535):
    if type(value) is not int or not low <= value <= high:
        raise ManifestError(f'{name} must be a whole number from {low} to {high}')
    return value


def _choice(entry, name, *fields):
    if not isinstance(entry, dict):
        raise ManifestError(f'{name} must be an object')
    if not isinstance(entry.get('key'), str) or not KEY.fullmatch(entry['key']):
        raise ManifestError(f'{name}.key must be lower case letters, digits and _ (at most 24)')
    if entry['key'] in RESERVED_KEYS:
        raise ManifestError(f'{name}.key {entry["key"]!r} is a built-in choice; pick another')
    if not isinstance(entry.get('name'), str) or not 0 < len(entry['name']) <= 40:
        raise ManifestError(f'{name}.name must be a name of at most 40 characters')
    for field in fields:
        _int(entry.get(field), f'{name}.{field}')
    return entry


def parse(data, game=None):
    """The manifest in `data` (JSON bytes), checked; raises ManifestError. With `game`, it must be that game's."""
    try:
        manifest = json.loads(data)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ManifestError(f'not JSON: {error}') from error
    if not isinstance(manifest, dict) or manifest.get('version') != VERSION:
        raise ManifestError(f'version must be {VERSION}')
    if not isinstance(manifest.get('game'), str) or (game is not None and manifest['game'] != game):
        raise ManifestError(f"game must be {game!r}" if game else 'game is missing')
    per_pack = ('tag', 'primary', 'narration_portraits', 'backdrop_dim', 'story_photo', 'case_titles', 'look_banks',
                'backdrop_slices', 'frame_backdrop', 'frame_backdrop_fills', 'title_look', 'title_music', 'skin',
                'ambience', 'feedback_cues', 'stat_hints', 'choice_loops', 'relationship_key', 'minigames', 'hint_setting',
                'episode_groups', 'choice_marks', 'descriptions')
    if any(key in manifest for key in per_pack) or 'pack' in manifest:
        _int(manifest.get('pack'), 'pack', 1, 65535)
    tag = manifest.get('tag')
    if tag is not None:
        if not isinstance(tag, dict) or not isinstance(tag.get('code'), str) or not TAG.fullmatch(tag['code']):
            raise ManifestError('tag.code must be 2-8 capitals and digits')
        if not isinstance(tag.get('badge'), str) or not 0 < len(tag['badge']) <= 4:
            raise ManifestError('tag.badge must be 1-4 characters')
        colour = tag.get('colour')
        if not (isinstance(colour, list) and len(colour) == 3 and all(type(c) is int and 0 <= c <= 255 for c in colour)):
            raise ManifestError('tag.colour must be [r, g, b]')
        if not isinstance(tag.get('category'), str) or not 0 < len(tag['category']) <= 40:
            raise ManifestError('tag.category must be a name of at most 40 characters')
    for flag in ('primary', 'narration_portraits', 'story_photo', 'case_titles', 'choice_loops', 'frame_backdrop_fills',
                 'minigames', 'hint_setting'):
        if flag in manifest and type(manifest[flag]) is not bool:
            raise ManifestError(f'{flag} must be true or false')
    if 'backdrop_dim' in manifest:
        _int(manifest['backdrop_dim'], 'backdrop_dim', 0, 255)
    if 'frame_backdrop' in manifest:
        _int(manifest['frame_backdrop'], 'frame_backdrop')
    if 'look_banks' in manifest:
        banks = manifest['look_banks']
        if not isinstance(banks, dict):
            raise ManifestError('look_banks must be an object')
        _int(banks.get('spec'), 'look_banks.spec')
        _int(banks.get('base'), 'look_banks.base')
    if 'backdrop_slices' in manifest:
        if not isinstance(manifest['backdrop_slices'], dict):
            raise ManifestError('backdrop_slices must be an object')
        _int(manifest['backdrop_slices'].get('spec'), 'backdrop_slices.spec')
        if type(manifest['backdrop_slices'].get('upright', False)) is not bool:
            raise ManifestError('backdrop_slices.upright must be true or false')
    if 'side_backdrop' in manifest:
        _choice(manifest['side_backdrop'], 'side_backdrop', 'resource')
    if 'title_look' in manifest:
        _choice(manifest['title_look'], 'title_look', 'spec')
    if 'title_music' in manifest:
        _choice(manifest['title_music'], 'title_music', 'resource')
    if 'skin' in manifest:
        skin = _choice(manifest['skin'], 'skin', 'spec')
        if not isinstance(skin.get('font_prefix'), str) or not re.fullmatch(r'[A-Za-z0-9]{1,16}', skin['font_prefix']):
            raise ManifestError('skin.font_prefix must be 1-16 letters and digits')
    if 'ambience' in manifest:
        _ambience(manifest['ambience'])
    if 'relationship_key' in manifest:
        _int(manifest['relationship_key'], 'relationship_key', 1, 32767)
    for name, low, high in (('feedback_cues', -1, 1), ('stat_hints', -100, 100)):
        if name in manifest:
            _weights(manifest[name], name, low, high)
    if 'rounds' in manifest:
        rounds = manifest['rounds']
        if not isinstance(rounds, dict) or rounds.get('rules') not in RULES:
            raise ManifestError(f"rounds.rules must be one of {', '.join(RULES)}")
        _int(rounds.get('spec'), 'rounds.spec')
        from .claire_round_services import ADDON_KEY_BASE, KEY_END
        # (a key is a signed word; below ADDON_KEY_BASE are Claire Hart's own: Classic's, then the sequel's to 30,799)
        base = _int(rounds.get('key_base'), 'rounds.key_base', ADDON_KEY_BASE, KEY_END - 1)
        _int(rounds.get('key_count'), 'rounds.key_count', 1, KEY_END - base)
    if 'episode_groups' in manifest:
        _episode_groups(manifest['episode_groups'])
    if 'choice_marks' in manifest:
        _choice_marks(manifest['choice_marks'])
    if 'descriptions' in manifest:
        _descriptions(manifest['descriptions'])
    return manifest


GROUPS_MAX = 16                      # lists an add-on game may have
GROUPED_MAX = 4096                   # episodes it may place


def _episode_groups(groups):
    """{"labels": [names], "episodes": {"id": [list, place, story place]}, "story_order"?: name}."""
    labels = groups.get('labels') if isinstance(groups, dict) else None
    if not (isinstance(labels, list) and 0 < len(labels) <= GROUPS_MAX
            and all(isinstance(label, str) and 0 < len(label) <= 40 for label in labels)):
        raise ManifestError(f'episode_groups.labels must be 1-{GROUPS_MAX} names of at most 40 characters')
    episodes = groups.get('episodes')
    if not isinstance(episodes, dict) or not 0 < len(episodes) <= GROUPED_MAX:
        raise ManifestError(f'episode_groups.episodes must place 1-{GROUPED_MAX} episodes')
    for episode, entry in episodes.items():
        if not episode.isdigit() or not 0 <= int(episode) <= 65535:
            raise ManifestError(f'episode_groups.episodes: {episode!r} is not an episode id (0-65535)')
        if not (isinstance(entry, list) and len(entry) == 3 and all(type(n) is int and n >= 0 for n in entry)
                and entry[0] < len(labels)):
            raise ManifestError(f'episode_groups.episodes.{episode} must be [list (an index of labels), place, story place]')
    order = groups.get('story_order')
    if order is not None and not (isinstance(order, str) and 0 < len(order) <= 40):
        raise ManifestError('episode_groups.story_order must be a name of at most 40 characters')
    promos = groups.get('promos', [])
    if not (isinstance(promos, list) and all(type(n) is int and str(n) in episodes for n in promos)):
        raise ManifestError('episode_groups.promos must be a list of the episode ids it places')


def _descriptions(table):
    """{"episode id": text}: each a card's worth (episode_info.MAX_LENGTH)."""
    from .episode_info import MAX_LENGTH
    if not isinstance(table, dict) or not 0 < len(table) <= GROUPED_MAX:
        raise ManifestError(f'descriptions must describe 1-{GROUPED_MAX} episodes')
    for episode, text in table.items():
        if not episode.isdigit() or not 0 <= int(episode) <= 65535:
            raise ManifestError(f'descriptions: {episode!r} is not an episode id (0-65535)')
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_LENGTH:
            raise ManifestError(f'descriptions.{episode} must be a text of 1 to {MAX_LENGTH} characters')


WEIGHTS_MAX = 256                    # sounds or stats one table may name


MARKED_EPISODES_MAX = 4096          # episodes an add-on may give marks
MARKS_PER_EPISODE_MAX = 512          # questions per episode
MARK_NAMES = ('right', 'wrong', 'better', 'worse')


def _choice_marks(table):
    """{"episode id": [{"options": [texts], "marks": {"index": mark}, "title"?: text, "text"?: text}]} (3.44)."""
    if not isinstance(table, dict) or not 0 < len(table) <= MARKED_EPISODES_MAX:
        raise ManifestError(f'choice_marks must give 1-{MARKED_EPISODES_MAX} episodes their marks')
    for episode, entries in table.items():
        pack, _, number = episode.rpartition(':')
        if pack and not (pack.isdigit() and 1 <= int(pack) <= 65535) or not number.isdigit() or not 0 <= int(number) <= 65535:
            raise ManifestError(f'choice_marks: {episode!r} is not an episode id (0-65535, or pack:id)')
        if not isinstance(entries, list) or not 0 < len(entries) <= MARKS_PER_EPISODE_MAX:
            raise ManifestError(f'choice_marks.{episode} must list 1-{MARKS_PER_EPISODE_MAX} questions')
        for entry in entries:
            options = entry.get('options') if isinstance(entry, dict) else None
            if not (isinstance(options, list) and 0 < len(options) <= 16 and all(isinstance(o, str) for o in options)):
                raise ManifestError(f'choice_marks.{episode}: each question needs its options (1-16 texts)')
            marks = entry.get('marks')
            if not (isinstance(marks, dict) and marks and all(k.isdigit() and int(k) < len(options) and v in MARK_NAMES
                                                              for k, v in marks.items())):
                raise ManifestError(f"choice_marks.{episode}: marks must map option indexes to {', '.join(MARK_NAMES)}")
            for key in ('title', 'text'):
                if key in entry and not isinstance(entry[key], str):
                    raise ManifestError(f'choice_marks.{episode}: {key} must be a text')


def _weights(table, name, low, high):
    """{"resource or key": a non-zero number from low to high}."""
    if not isinstance(table, dict) or not 0 < len(table) <= WEIGHTS_MAX:
        raise ManifestError(f'{name} must map 1-{WEIGHTS_MAX} numbers to their weights')
    for key, weight in table.items():
        if not key.isdigit() or not 0 <= int(key) <= 65535:
            raise ManifestError(f'{name}: {key!r} is not a number from 0 to 65535')
        if type(weight) not in (int, float) or not weight or not low <= weight <= high:
            raise ManifestError(f'{name}.{key} must be a non-zero number from {low} to {high}')


AMBIENCE_MAX = 4096                  # backdrops an add-on may give loops
AMBIENCE_PRELOAD_MAX = 8             # loops it may have decoded ahead (each is kept decoded: ambience.KEEP_BYTES)


def _ambience(ambience):
    loops = ambience.get('loops') if isinstance(ambience, dict) else None
    if not isinstance(loops, dict) or not 0 < len(loops) <= AMBIENCE_MAX:
        raise ManifestError(f'ambience.loops must map 1-{AMBIENCE_MAX} backdrops to their loops')
    for backdrop, entry in loops.items():
        if not backdrop.isdigit() or not 0 <= int(backdrop) <= 65535:
            raise ManifestError(f'ambience.loops: {backdrop!r} is not a backdrop resource (0-65535)')
        if not (isinstance(entry, list) and len(entry) == 2 and type(entry[1]) in (int, float)
                and 0 <= entry[1] <= 1):
            raise ManifestError(f'ambience.loops.{backdrop} must be [loop resource, volume from 0 to 1]')
        _int(entry[0], f'ambience.loops.{backdrop}[0]')
    preload = ambience.get('preload', [])
    given = {entry[0] for entry in loops.values()}
    if not isinstance(preload, list) or len(preload) > AMBIENCE_PRELOAD_MAX or not all(
            type(loop) is int and loop in given for loop in preload):
        raise ManifestError(f'ambience.preload must list up to {AMBIENCE_PRELOAD_MAX} of the loops in ambience.loops')


def contributions(addon_id, manifest):
    """{profile table: entries} that `manifest` (parsed) adds, each in that table's own shape."""
    pack = manifest.get('pack')
    out = {}
    if 'tag' in manifest:
        tag = manifest['tag']
        out['LEGACY_GAMES'] = {tag['code']: dict(badge=tag['badge'], color=tuple(tag['colour']), category=tag['category'])}
    if manifest.get('primary'):
        out['ADDON_FEATURE_PACKS'] = {(addon_id, ''): pack}
    if manifest.get('narration_portraits'):
        out['TRANSLATED_NARRATION_PORTRAITS'] = {pack: True}
    if 'backdrop_dim' in manifest:
        out['TRANSLATED_BACKDROP_DIM'] = {pack: manifest['backdrop_dim']}
    if manifest.get('story_photo'):
        out['STORY_OBJECT_PHOTO'] = (pack,)
    if manifest.get('case_titles'):
        out['PREVIEW_CASE_TITLE'] = (pack,)
    if 'look_banks' in manifest:
        out['LOOK_BANKS'] = {pack: (addon_id, manifest['look_banks']['spec'], manifest['look_banks']['base'])}
    if 'backdrop_slices' in manifest:
        out['BACKDROP_SLICES'] = {pack: (addon_id, manifest['backdrop_slices']['spec'])}
        if manifest['backdrop_slices'].get('upright'):
            out['UPRIGHT_SLICES'] = (pack,)
    if 'frame_backdrop' in manifest:
        out['TRANSLATED_FRAME_BACKDROP'] = {pack: manifest['frame_backdrop']}
        if manifest.get('frame_backdrop_fills', True):
            out['FRAME_BACKDROP_FILLS'] = (pack,)   # (a photo covers the frame: desktop._frame_backdrop, owner 2026-11-27)
    if manifest.get('minigames'):
        out['TRANSLATED_MINIGAMES'] = {pack: None}
    if manifest.get('hint_setting'):
        out['UNLIMITED_HINTS'] = {pack: None}
    if 'side_backdrop' in manifest:
        entry = manifest['side_backdrop']
        out['SIDE_BACKDROPS'] = {entry['key']: (addon_id, entry['resource'])}
    if 'title_look' in manifest:
        entry = manifest['title_look']
        out['TITLE_LOOKS'] = {entry['key']: (addon_id, entry['spec'])}
        out['TITLE_LOOK_PACKS'] = {pack: entry['key']}
    if 'title_music' in manifest:
        entry = manifest['title_music']
        out['TITLE_MUSIC'] = {entry['key']: (addon_id, entry['resource'])}
        out['TITLE_MUSIC_PACKS'] = {pack: entry['key']}
    if 'skin' in manifest:
        entry = manifest['skin']
        out['DIALOGUE_SKINS'] = {entry['key']: (addon_id, entry['spec'], (pack,), entry['font_prefix'])}
    if 'ambience' in manifest:
        out['AMBIENCE_LOOPS'] = {pack: (addon_id, {int(backdrop): (entry[0], float(entry[1]))
                                                   for backdrop, entry in manifest['ambience']['loops'].items()})}
        if manifest['ambience'].get('preload'):
            out['AMBIENCE_PRELOAD'] = {pack: (addon_id, tuple(manifest['ambience']['preload']))}
    if 'feedback_cues' in manifest:
        out['TRANSLATED_FEEDBACK_MUSIC'] = {pack: {int(k): v for k, v in manifest['feedback_cues'].items()}}
    if 'stat_hints' in manifest:
        out['TRANSLATED_STAT_HINTS'] = {pack: {int(k): v for k, v in manifest['stat_hints'].items()}}
    if manifest.get('choice_loops'):
        out['CHOICE_LOOP_PACKS'] = (pack,)
    if 'relationship_key' in manifest:
        out['TRANSLATED_RELATIONSHIP_KEYS'] = {pack: manifest['relationship_key']}
    if 'choice_marks' in manifest:
        marks = {}                          # (a key "31000:12" names another pack's episode: one add-on, several packs)
        for episode, entries in manifest['choice_marks'].items():
            other, _, number = episode.rpartition(':')
            marks.setdefault(int(other) if other else pack, {})[int(number)] = tuple(entries)
        out['TRANSLATED_CHOICE_MARKS'] = marks
    if 'episode_groups' in manifest:
        groups = manifest['episode_groups']
        out['EPISODE_GROUPS'] = {pack: dict(labels=tuple(groups['labels']), story_order=groups.get('story_order'),
                                            episodes={int(k): tuple(v) for k, v in groups['episodes'].items()},
                                            promos=frozenset(groups.get('promos', ())))}
    if 'descriptions' in manifest:
        out['EPISODE_DESCRIPTIONS'] = {pack: {int(k): v.strip() for k, v in manifest['descriptions'].items()}}
    if 'rounds' in manifest:
        rounds = manifest['rounds']
        out['ROUND_SOURCES'] = {addon_id: (rounds['key_base'], rounds['key_count'], rounds['spec'], rounds['rules'])}
    return out


def names(manifest):
    """{kind: {key: name}} of the choices `manifest` offers ('side_backdrop', 'title_look', 'title_music', 'skin')."""
    return {kind: {manifest[kind]['key']: manifest[kind]['name']}
            for kind in ('side_backdrop', 'title_look', 'title_music', 'skin') if kind in manifest}


# ------------------------------------------------------------------------------------------------- the active manifests

def activate(library):
    """`library` is now its game's: its add-ons' manifests take part in `game_table`."""
    game = getattr(library, 'game_id', None)
    if game is not None:
        _active[game] = weakref.ref(library)


def deactivate(library):
    game = getattr(library, 'game_id', None)
    current = _active.get(game)
    if current is not None and current() is library:
        del _active[game]


def manifests(library):
    """[(add-on id, manifest)] of `library`'s add-ons that carry a valid one for its game; a broken one is skipped with a
    warning (it never stops the library). Kept until the library's add-on list changes."""
    # (one value for "no add-ons": `or []` made a new list at each call, so a library without any never kept its
    # manifests, and game_table and story_ui_skins built their tables afresh each time)
    addons = getattr(library, 'addons', None) or _NO_ADDONS
    kept, episodes = library.__dict__.get('_manifests'), getattr(library, 'episodes', None)
    if kept is not None and kept[0] is addons and kept[2] is episodes:
        return kept[1]
    found = []
    for record in addons:
        try:
            data = library.addon_resource(record['addon'], FEATURES)
        except Exception as error:                              # an unreadable add-on is the content checks' business
            logging.warning('Add-on %s: its features could not be read: %s', record.get('addon'), error)
            continue
        if not data:
            continue
        try:
            manifest = _own_packs(library, record, parse(data, library.game_id))
            if manifest is not None:
                found.append((record['addon'], manifest))
        except ManifestError as error:
            logging.warning('Add-on %s: its features are not used: %s', record.get('addon'), error)
    library.__dict__['_manifests'] = (addons, found, episodes)
    return found


def _own_packs(library, record, manifest):
    """`manifest` (parsed) of the add-on `record` without what it sets for packs that aren't its own: a pack the library has
    episodes of, none of them requiring the add-on (or one it stands in for). None when its own `pack` is such a one. A pack
    with no episodes here changes nothing, and is left."""
    from itertools import islice
    episodes = getattr(library, 'episodes', None)
    if not episodes or not hasattr(library, 'episode_requires'):
        return manifest
    names = {record['addon'], *record.get('supersedes', ())}

    def own(pack):
        some = list(islice((episode for episode in episodes if episode.get('pack_id') == pack), 4))
        return not some or any(name in names for episode in some for name, _ in library.episode_requires(episode))
    if 'pack' in manifest and not own(manifest['pack']):
        logging.warning('Add-on %s: its features are not used: pack %d is not its own', record['addon'], manifest['pack'])
        return None
    marks = manifest.get('choice_marks')
    others = {key.rpartition(':')[0] for key in marks or ()} - {''}
    foreign = {pack for pack in others if not own(int(pack))}
    if foreign:
        logging.warning('Add-on %s: its marks for packs %s are not used', record['addon'], ', '.join(sorted(foreign)))
        manifest = dict(manifest, choice_marks={key: value for key, value in marks.items()
                                                if key.rpartition(':')[0] not in foreign})
    return manifest


def builtin_manifests(game):
    """[(add-on id, manifest)] `game`'s profile declares for its built-in add-ons (ADDON_MANIFESTS)."""
    from .games import GAMES
    return list((getattr(GAMES.get(game), 'ADDON_MANIFESTS', None) or {}).items())


_NO_ADDONS = ()                      # (manifests' "no add-ons")
_NONE = ()                           # (one value for "no library", so game_table's cache holds with built-in manifests)


def active_manifests(game):
    ref = _active.get(game)
    library = ref() if ref is not None else None
    return manifests(library) if library is not None else _NONE


def game_table(game, table, default=None):
    """The game profile's `table`, with the active manifests' entries for it merged in (the profile's own entries win);
    `default` when neither has one."""
    from .games import GAMES
    base = getattr(GAMES.get(game), table, None)
    found = active_manifests(game)
    built = builtin_manifests(game)
    if not found and not built:
        return default if base is None else base               # (no manifests: the profile's table itself, every frame)
    kept = _merged.get((game, table))
    if kept is not None and kept[0] is found and kept[1] is base:
        return default if kept[2] is None else kept[2]
    own = {addon for addon, _ in found}
    # (the built-in ones after the add-ons', so another add-on can't take a built-in game's keys, as with the profile's
    # rows; one whose own file carries a manifest is that one instead. The profile's rows win over all.)
    merged = _merge(base, [contributions(addon, manifest).get(table)
                           for addon, manifest in list(found) + [m for m in built if m[0] not in own]])
    _merged[(game, table)] = (found, base, merged)
    return default if merged is None else merged


_merged = {}                         # (game, table) -> (the manifests it came from, the profile's table, the merged table)


def _merge(base, extra):
    extra = [entries for entries in extra if entries]
    if not extra:
        return base
    if isinstance(base, tuple) or (base is None and isinstance(extra[0], tuple)):
        merged = tuple(base or ())
        for entries in extra:
            merged += tuple(e for e in entries if e not in merged)
        return merged
    merged = {}
    for entries in extra:
        merged.update(entries)
    merged.update(base or {})
    return merged


ROUNDS_SPEC = 26000                  # the built-in rounds add-ons' spec (chcrounds, ch2rounds)


def round_source(game, key):
    """(add-on, spec resource, rules) of the active add-on whose declared range holds round `key`, or None (A2)."""
    for addon, (base, count, spec, rules) in game_table(game, 'ROUND_SOURCES', {}).items():
        if base <= key < base + count:
            return addon, spec, rules
    return None


def rounds_spec(game, addon):
    """The resource of `addon`'s rounds spec: its manifest's, else the built-in add-ons' ROUNDS_SPEC."""
    entry = game_table(game, 'ROUND_SOURCES', {}).get(addon)
    return entry[2] if entry is not None else ROUNDS_SPEC


def choice_names(game, kind):
    """{key: name} of the active manifests' choices of `kind` ('skin', 'title_look', 'title_music', 'side_backdrop')."""
    out = {}
    for _, manifest in active_manifests(game):
        out.update(names(manifest).get(kind, {}))
    return out


# ------------------------------------------------------------------------------- Story UI across games (owner, 2026-12-09)
# CROSS_GAME_SKINS_PLAN.md S2: Story UI also offers the skins of the other game's library (High School Story's in Cause of
# Death, Claire Hart's in SHS), read from it by its reader (neighbour_addons; the open library's `neighbours`).

def _open_library(game):
    ref = _active.get(game)
    return ref() if ref is not None else None


def neighbour_table(reader, table, default=None):
    """game_table for another game's library, read by `reader` (neighbour_addons.NeighbourAddons): its game's profile
    table with that library's manifests and its game's built-in ones, kept on the reader."""
    from .games import GAMES
    kept = reader.__dict__.setdefault('_tables', {})
    if table not in kept:
        game = reader.game_id
        found = manifests(reader) if game is not None else []
        built = builtin_manifests(game) if game is not None else []
        own = {addon for addon, _ in found}
        kept[table] = _merge(getattr(GAMES.get(game), table, None),
                             [contributions(addon, manifest).get(table)
                              for addon, manifest in list(found) + [m for m in built if m[0] not in own]])
    return default if kept[table] is None else kept[table]


def story_ui_skins(game):
    """Story UI's skins in `game`: its own DIALOGUE_SKINS (game_table), then the other games' libraries' whose keys it
    lacks, each as (add-on, spec, (), font prefix, that game). With no packs Auto never gives one: a cross-game skin is
    only ever chosen by name (owner, 2026-12-09). The same dict while nothing changes (vector_text keys on it)."""
    own = game_table(game, 'DIALOGUE_SKINS', None) or {}
    library = _open_library(game)
    readers = getattr(library, 'neighbours', ()) if library is not None else ()
    if not readers:
        return own
    kept = _merged.get((game, 'story_ui'))
    if kept is not None and kept[0] is own and kept[1] is readers:
        return kept[2]
    merged = dict(own)
    for reader in readers:
        for key, entry in neighbour_table(reader, 'DIALOGUE_SKINS', {}).items():
            if key not in merged:
                merged[key] = (entry[0], entry[1], (), entry[3] if len(entry) > 3 else None, reader.game_id)
    _merged[(game, 'story_ui')] = (own, readers, merged)
    return merged


def skin_source(library, game=None):
    """Where a Story UI skin's art is read: `library` (the open one) for its own game's skins, the other game's reader
    for one of `game`'s (a skin entry's fifth part, a spec's `game`); `library` when it has no such reader."""
    if game is None or game == getattr(library, 'game_id', None):
        return library
    return next((reader for reader in getattr(library, 'neighbours', ()) or () if reader.game_id == game), library)


def neighbour_choice_names(game, kind):
    """{key: name} of the other games' libraries' manifests' choices of `kind` (their skins' names: 'skin')."""
    library = _open_library(game)
    out = {}
    for reader in (getattr(library, 'neighbours', ()) if library is not None else ()):
        for _, manifest in manifests(reader):
            out.update(names(manifest).get(kind, {}))
    return out


def held_skins(library):
    """The keys of Story UI's skins `library` can draw (story_ui_skins, in order): each whose add-on, in `library` or
    the other game's library, holds its spec."""
    held = []
    for key, entry in story_ui_skins(getattr(library, 'game_id', None)).items():
        source = skin_source(library, entry[4] if len(entry) > 4 else None)
        if hasattr(source, 'addon_has') and source.addon_has(entry[0], entry[1]):
            held.append(key)
    return held
