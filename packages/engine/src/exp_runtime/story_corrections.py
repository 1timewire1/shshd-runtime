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
