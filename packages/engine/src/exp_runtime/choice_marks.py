"""shshd-runtime (ROADMAP 3.77, reference/ORIGINAL_MARKS_PLAN.md): authored right/wrong (better/worse) answers for the
original SHS and Cause of Death episodes, which have no add-on to carry 3.44's `choice_marks`. Choice Hints shows them
over its preview's guess for the answers they name (choice_hints.authored_marks).

A question is found by where its script asks it: the episode's original file name (episode_split.table_name, so a split
episode finds its pack's; HD and SD copies of a name apart, their scripts differ), the script and the pc of the choice. The
same words can come back at another place with another right answer (a five-stroke swim race), and one place can ask
several questions (a shared quiz routine), so the place is the key and each answer is named by a digest of its own words:
shuffled answers (timed prompts) and menus whose answers come and go (The New Girl's classes) keep their marks. The
words are the story's own (`native_options`) or as shown; the data keeps the shown form after Story Corrections and,
where a correction changed an answer, the script's too, so the marks hold with the switch either way and in a picked
language. A `none` answer shows no colour, over the preview and an add-on's own marks: the right one depends on what was
picked before, so any colour misleads (Spud the Stud's activities, ROADMAP 5.16). No story text: digests only (choice_marks_data.py, exported by tools/export_choice_marks.py).
"""
import json
from hashlib import sha256

KINDS = {'r': 'right', 'w': 'wrong', 'b': 'better', 'x': 'worse', 'n': 'none'}
_CHARACTERS = str.maketrans({'`': None, '\x18': "'", '\x19': "'"})


def digest(text):
    """An answer's key: its words with emphasis marks, the games' quote characters, case and runs of spaces folded."""
    return sha256(' '.join(str(text or '').translate(_CHARACTERS).split()).casefold().encode('utf-8')).hexdigest()[:16]


_table = None


def table(data=None):
    """{(game, episode, hd, script, pc): {answer digest: mark}}."""
    global _table
    if data is None and _table is not None:
        return _table
    shipped = data is None
    if shipped:
        from . import choice_marks_data as data
    result = {(game, episode, bool(hd), script, pc): {answer: KINDS[mark] for answer, mark in answers}
              for game, episode, hd, script, pc, answers in json.loads(data.MARKS)}
    if shipped:
        _table = result
    return result


def marks(game, record, script, pc, options, native=None, data=None):
    """{option index: mark} for a question of episode `record` (a library record) at `script`/`pc`, or {}."""
    from .episode_split import table_name
    if not isinstance(record, dict) or script is None or pc is None:
        return {}
    answers = table(data).get((game, table_name(record), record.get('variant') == 'hd', script, pc))
    if not answers:
        return {}
    native = native if isinstance(native, (list, tuple)) and len(native) == len(options) else None
    found = {}
    for index, option in enumerate(options):
        for text in ((native[index],) if native else ()) + (option,):
            mark = answers.get(digest(text))
            if mark:
                found[index] = mark
                break
    return found
