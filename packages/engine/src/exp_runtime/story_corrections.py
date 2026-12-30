"""Story Corrections (ROADMAP 3.61; reference/CORRECTIONS_PLAN.md): the writers' slips in SHS and Cause of Death's original
episodes, fixed where a line is shown. Every line of every original story was proofread and each fix reviewed by the
owner (reference/corrections-review: ALL_CHANGES.md, COD_ALL_CHANGES.md); story_corrections_data.py keeps a digest of
each corrected line's script text and its edits, with the episodes it belongs to, never the story's text.

The layer is a switch (Options -> Reading -> Story Corrections, On by default): off, every line shows as the episode has
it. A line is looked up by its exact script text, before names are put in (`$ZOE`, not the name shown), and only in the
episodes its fix lists (by original file name, episode_split.table_name), so a translation with the same line, or one
read later, is untouched. Edits are (start, end, replacement) on that text; a fix
that leaves nothing takes the line out (Session._corrected_away passes it, unseen).
"""
from hashlib import sha256

_tables = {}

# Player switches (service 74) the owner ruled on, by episode: `calls` {(script, call pc): the player it makes instead, or
# None to leave the player as it was}, `lines` {line digest: the player made as that line shows} (reference/corrections-
# review: S1_trial_review.md P1, COD_VOLUMES_REVIEW.md). Only while Story Corrections is on.
SWITCHES = {
    # Best Party Ever: Spike walks in on the Truth or Dare in Hannah's branch, but both of that scene's choices are
    # Brendan's, so Brendan stays the player until the scene changes (owner, 2026-12-11; Kat's announced switch stays).
    ('shs', '12_Best_Party_Ever.exp'): {'calls': {(25002, 141): None}},
    # Peacemaker, Part 2: the saloon is Jeremy's scene ("you" is Jeremy), so Blaise storming in doesn't make her the player.
    ('cod', 'SS18_Peacemaker_2.exp'): {'calls': {(25001, 868): None}},
    # Volume 8: the home invasion's player is "Capt. Maria Yeong" (43), as the scene speaks; one switch picked her other
    # cast entry, "Captain Maria Yeong" (2), the one she speaks under when someone else is the player.
    ('cod', 'Volume_8.exp'): {'calls': {(25013, 563): 43}},
    # Life Lessons, Deadly Desires: Kai (3) is the player in his late-night cram scene, from "Late that night, much later than
    # you thought you'd be up..." to the kiss; Mal (0) again at "You lie in your bed in your retreat quarters...".
    ('cod', 'MTX_Life_Lessons_Deadly_Desires.exp'): {'lines': {'f0366827367ec244': 3, 'a26ce578a4c7d0e2': 0}},
}


def digest(text):
    """A line's key: its exact script text, hashed."""
    return sha256(text.encode('utf-8')).hexdigest()[:16]


def apply_edits(text, edits):
    """`text` with each (start, end, replacement) made, the edits being in order and not overlapping."""
    out, at = [], 0
    for start, end, replacement in edits:
        out.append(text[at:start])
        out.append(replacement)
        at = end
    out.append(text[at:])
    return ''.join(out)


def _rows(data):
    """{(game, line digest): (edits, episode indexes)} from the data module's LINES (JSON in one string)."""
    import json
    return {(game, line): (tuple(map(tuple, edits)), tuple(episodes)) for game, line, edits, episodes in json.loads(data.LINES)}


_parsed = {}


def table(game, episode, data=None):
    """{line digest: edits} for one episode (`game` 'shs' / 'cod', `episode` its original file name); empty if none."""
    key = (game, episode)
    if data is None and key in _tables:
        return _tables[key]
    if data is None:
        from . import story_corrections_data as data
    rows = _parsed.get(id(data))
    if rows is None:
        rows = _parsed[id(data)] = (data, _rows(data))
    indexes = {index for index, named in enumerate(data.EPISODES) if named == key}
    result = {line: edits for (line_game, line), (edits, episodes) in rows[1].items()
              if line_game == game and indexes.intersection(episodes)} if indexes else {}
    if data is not None and getattr(data, '__name__', '').endswith('story_corrections_data'):
        _tables[key] = result
    return result


def correct(lines, text):
    """`text` corrected by an episode's table (`table`), or as it is."""
    if not lines or not text:
        return text
    edits = lines.get(digest(text))
    if edits:
        return apply_edits(text, edits)
    if len(text) > 2 and (text[0], text[-1]) in WRAPS:
        # A thought or an emphasised line: the engine wraps the script's text before it's shown (present_dialogue), and
        # the table keys the script's text (L5: every thought in the corpus had gone uncorrected, 2026-12-16).
        edits = lines.get(digest(text[1:-1]))
        if edits:
            return text[0] + apply_edits(text[1:-1], edits) + text[-1]
    return text


WRAPS = (('(', ')'), ('`', '`'))     # (EngineState.present_dialogue: mode -2 a thought, -3 emphasised)


def switches(game, episode):
    """An episode's player-switch fixes: (calls, lines) as SWITCHES keeps them, each empty if none."""
    entry = SWITCHES.get((game, episode), {})
    return dict(entry.get('calls', {})), dict(entry.get('lines', {}))


# Restore SD Scenes (owner, 2026-12-15/16; reference/corrections-review/HD_SD_REVIEW.md, its own switch on Options > Reading,
# offered with the SD add-on from SD_SCENES_REVISION on, owner 2026-12-16, so no scene is half restored):
# an HD episode's picture drawn as the episode's standard release drew that scene. By the episode's original file name and
# the picture's resource: (the HD picture's fingerprint, what to draw): ('id', n) another resource of the episode (a bank
# picture, or the other boy's portrait), or ('sd', key) a standard picture by fingerprint -- its HD version where the twin
# store has one, else the standard picture itself from the SD Portraits store (the SD add-on from revision 3, or the
# player's own standard episodes), else nothing: the HD picture shows as shipped. The fingerprint check leaves any other
# build of an episode alone.
_RAINY_DRIVE, _STORMY_BEACH = '6cc7b2e59d13a76c383d', '4f75f2c427b7fa89eb7a'
_SUNNY_DRIVE, _SUNNY_BEACH = '70972857b6160a0cc54a', '0e230b5b4c4d816345f3'
SD_SCENES_REVISION = 4
_BRIAN = ('de11ecd7a2d4177a3460', 'ec25a96e907ff52ed87e', '0c90af560ed1a1e382a8', '81f793c19c33a7bb074b', '02a7a1715a07e2501522')
_PIETRO = ('d82a13fa2240b2dd9b38', '247d069f4c9f2d3f3bc0', '7dcf531d0b006d5be6cd', '7067f41de91685149e01', 'ab42704ce3ab19c24513')
SD_SCENES = {
    # A1-A2: The Storm's and The Break Up's rain, which HD made sunny (no HD rain picture exists: the standard ones show).
    'MTX_The_Storm_Part_1.exp': {26024: (_SUNNY_DRIVE, ('sd', _RAINY_DRIVE)), 26025: (_SUNNY_BEACH, ('sd', _STORMY_BEACH))},
    'MTX_The_Storm_Part_2.exp': {26093: (_SUNNY_DRIVE, ('sd', _RAINY_DRIVE)),
                                 # B2: Mordack's dark fortress, which HD drew as a sunny cliff
                                 26090: ('5d035a910b21a70f0c17', ('sd', '5c94324446c673ba18e3'))},
    '33_The_Break_Up.exp': {26000: (_SUNNY_DRIVE, ('sd', _RAINY_DRIVE)), 26001: (_SUNNY_BEACH, ('sd', _STORMY_BEACH)),
                            26002: (_SUNNY_BEACH, ('sd', 'f5f6d840e1fb7c0dccfe'))},
    # A3: Spring Break's overcast drive
    '68_spring_Break.exp': {26116: (_SUNNY_DRIVE, ('sd', '207224a6bd419e2bd681'))},
    # B1: Thanksgiving Surprise's dining room with the set table ("Jessica ushers Denni into the dining room"), not the kitchen
    '8_5_Thanksgiving_Surprise.exp': {1049: ('0267fdc1f284c5abbc8c', ('sd', '194ba6891a5c2cb61b7f'))},
    # A5: The Floating Isle's explosion at night (the shared bank's 1061, as the standard script sets it), not the meadow
    'MTX_SNG_The_Floating_Isle.exp': {1060: ('73905793e5ad59e50fc6', ('id', 1061))},
}

# Swapped portraits (Story Corrections, owner 2026-12-16; HD_SD_REVIEW.md C1): an HD episode's portrait drawn as another of
# its own resources, by episode and resource: (the HD picture's fingerprint, the resource to draw). Magic School 2: HD drew
# each boy with the other's look (its Brian is a redraw of the standard Pietro, its Pietro of the standard Brian),
# expression for expression: Brian 26113-26117, Pietro 26118-26122.
PORTRAIT_SWAPS = {
    '1_2_Magic_School.exp': {**{26113 + k: (key, 26118 + k) for k, key in enumerate(_BRIAN)},
                             **{26118 + k: (key, 26113 + k) for k, key in enumerate(_PIETRO)}},
}


# Flipped portraits (owner, 2026-12-16; reference/screenshots/verify/portrait_flips_verify.png): pictures drawn facing the
# other way from the rest of the cast, so they face away from the centre where everyone else faces it. While Story
# Corrections is on, each is drawn mirrored wherever it shows (EpisodeResources._facing), by the fingerprint of the
# picture as stored (hd_twins.fingerprint): an HD picture, a standard one, or a shared-bank one. A standard picture is
# listed only where it faces away too, and only with its HD version (a standard episode drawing that HD version from the
# twin store is mirrored by either). Grey-bubble pictures are never mirrored by the player, so the Beast and the Gryphon
# (hd 0390, 0392), which face the centre as drawn, are not listed; nor is the Cat Bat (hd 0074), which faces as its
# standard picture does.
FLIPPED_PORTRAITS = frozenset({
    # Magic School 1 and 2: the Drakeling, Pig Bird and Eagle Badger (hd 0072, 0073, 0075; their standard pictures face the
    # centre already)
    '763640968e32ab9e9d4a', 'a1ccf33edaab3b22978a', '5f4e3ef7c59fcd6d7598',
    # Ben in his light shirt (hd 0425-0429, as his other light-shirt set 0399-0403 faces; his standard pictures face the
    # centre already)
    'f3b00330eeedd36aa2af', 'b93bd8d85d6e04bb7274', '0780e35d7052e8571e4d', '20d9893dec97f9f3647c', 'e5aa43a06b622ad74494',
    # Jeasyxs (hd 1085; sd 1287, 1486)
    'efeafe8f677cb43d2f94', '8809cadc5fd468eea1da', '2ed1ef679cf05daa9acd',
    # the Pig (hd 1493; sd 1748)
    'e186737ae6418d0eb129', '2cd264a7fce9d5e85d71',
    # Kenji (hd 1178-1182; sd 2387-2391)
    'f6323efa0bb2cd49db4c', '9e5eaab57d2c162f1f2c', '120e576d3bf4cc6d4366', '1cdfc72e122903b9a2e6', 'ce0c600b32705f1b3027',
    '77435f6a04d30686d3e3', 'cf041b0b94b75c6d76f4', 'efee70b3dd6801e63e8f', 'd1d50f877d813ec6f2c6', '7f0f3a5a8b01af7ec1de',
    # The shared bank: Petunia the badger and the other badgers (2045: hd 0378, sd 0464), Kenji (2245-2249: hd 1183-1187,
    # sd 1405-1409) and Lisa (2265-2269: hd 1279-1283, sd 1466-1470); HD then standard
    'd860d72c23c30f7dc21a', 'acb3b6adcf39017819f9',
    '997a4bae78830c7a5f56', '8d2c9e084c86db2106a1', '6080b1be66f5c1f2b06c', 'e313b2ae701ba78afc42', '5704b3429a8f9f2f016c',
    '51f57839e03830d36be8', '126d9fa9fc60a1394549', 'fd2cb6338b4d81cdd581', 'b5eee84a7c12c5372f30', 'eae20c54de266c308bf8',
    '40d1d7f74c61c300a631', '92a318a032d260acb3b1', 'ff3095d52f52d9a3dc66', '58fb787a65006419f998', '174d139c28c64b660077',
    'ce70d9434d39a92c3a6b', '9d9c7c5bbd78e246e477', '9db54006c685c83f6f2a', '8b728439537b9d813f23', 'bced9cfad05df4dd8504',
    # Standard pictures with no HD version: Captain Lisa (Halloween, sd 0685-0689) and Piratica (Battle of the Schools,
    # sd 1753-1757)
    '47c3e025ce644b86b523', 'f626f18fc67534b91470', 'cec27b9849c5e4d22741', '3b3e0a23cb6125469546', '7433144e56257a1f6ed6',
    '7686a4cfe6d6584768cf', '5ba10edae11224b6beee', '120b2a193b7b0c95bf0f', 'd1480e88308b7e9eaa22', '197696cc717351af88e1',
})


# Restored scenes (Restore SD Scenes, owner 2026-12-15/16; HD_SD_REVIEW.md group A1/A3): scenes the HD release cut, played
# from an HD episode's script rebuilt with the standard release's lines, which the SD add-on carries from
# SD_SCENES_REVISION on (tools/build_sd_addon.py makes them; no story text is in the project). By episode and script:
# 'hd', the shipped HD script's fingerprint (another build is left alone); 'sd', the standard script's, which the build
# reads; 'restored', the rebuilt script's, which the app finds in the add-on; and how the build makes it: 'from' N, the
# standard script whole, its pictures and sounds renumbered to the HD episode's (its first N instructions are the HD
# script's own); or 'insert' (HD pc, SD start, SD end), the standard instructions [start, end) played just before the HD
# one at that pc, from the script's end, so no other instruction moves; and 'text' (HD pc, SD pc), the line pushed there
# in its standard wording. A sound or picture the HD episode lacks is the add-on's, by fingerprint, under the number in
# CUT_SCENE_RESOURCES. A save keeps the script it was made with (EpisodeResources.pin_script): the switch reaches a
# script from the episode's next start.
CUT_SCENES = {
    # The Storm, Part 1: the crash (the car through the guardrail, "And all is still.") and, with a grade of A or higher,
    # the memory scene with Nick, where HD has one line.
    'MTX_The_Storm_Part_1.exp': {25002: {'hd': 'dddcdc3edc0081355500', 'sd': '46085f1ef6e4b0099eb4',
                                         'restored': '8cd7cf33523103d7f8c8', 'from': 852}},
    # The New Girl: Sam's "Uh no thanks... Hey there... You." and Mom's reply, after Mom's "Come over here and hug your
    # cousin." (HD: "say hi to your cousin..."), which leads to them.
    'The_New_Girl.exp': {25002: {'hd': 'c84c43407f466115f2fa', 'sd': '16855b9b697ad50e2bf2', 'restored': '47c5a1427d142167872d',
                                 'insert': (206, 206, 212), 'text': (203, 203)}},
}
CUT_SCENE_RESOURCES = {
    'MTX_The_Storm_Part_1.exp': {26100: 'e8f6b56f4df7e8484457'},       # the crash's sound (the standard episode's 26020)
}


def cut_scene(episode, resource_id):
    """Restore SD Scenes' entry for an HD episode's script, or None."""
    return CUT_SCENES.get(episode, {}).get(resource_id)


def cut_scene_resource(episode, resource_id):
    """The fingerprint of the add-on's sound or picture a restored scene draws under this number, or None."""
    return CUT_SCENE_RESOURCES.get(episode, {}).get(resource_id)


def sd_scene(episode, resource_id):
    """Restore SD Scenes' entry for an HD episode's picture: (the HD picture's fingerprint, what to draw), or None."""
    return SD_SCENES.get(episode, {}).get(resource_id)


def portrait_swap(episode, resource_id):
    """Story Corrections' swapped portrait for an HD episode's picture: (the HD picture's fingerprint, the resource to
    draw), or None."""
    return PORTRAIT_SWAPS.get(episode, {}).get(resource_id)


def sd_scenes_ready(library):
    """Whether Restore SD Scenes can draw every scene: the library holds the SD add-on at SD_SCENES_REVISION or later."""
    from .hd_twins import sd_addon_revision
    revision = sd_addon_revision(library)
    return isinstance(revision, int) and revision >= SD_SCENES_REVISION


def sd_scene_pictures():
    """The standard pictures Restore SD Scenes can draw (the SD Portraits store gathers them)."""
    return {target for table in SD_SCENES.values() for _, (kind, target) in table.values() if kind == 'sd'}
