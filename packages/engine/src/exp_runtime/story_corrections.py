"""Story Corrections (ROADMAP 3.61; reference/CORRECTIONS_PLAN.md): the writers' slips in SHS and Cause of Death's original
episodes, fixed where a line is shown. Every line of every original story was proofread and each fix reviewed by the
owner (reference/corrections-review: ALL_CHANGES.md, COD_ALL_CHANGES.md); story_corrections_data.py keeps a digest of
each corrected line's script text and its edits, with the episodes it belongs to, never the story's text.

The layer is a switch (Options -> Reading -> Story Corrections, On by default): off, every line shows as the episode has
it. A line is looked up by its exact script text, before names are put in (`$ZOE`, not the name shown), and only in the
episodes its fix lists (by original file name, episode_split.table_name), so a translation with the same line, or one
read later, is untouched. Edits are (start, end, replacement) on that text.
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
    return apply_edits(text, edits) if edits else text


def switches(game, episode):
    """An episode's player-switch fixes: (calls, lines) as SWITCHES keeps them, each empty if none."""
    entry = SWITCHES.get((game, episode), {})
    return dict(entry.get('calls', {})), dict(entry.get('lines', {}))
