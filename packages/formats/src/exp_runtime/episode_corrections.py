"""shshd-runtime: an episode's own Story Corrections (owner, 2026-12-17), resource 11.

The app's Story Corrections layer (story_corrections.py) fixes the original stories' lines from a table that ships with the
app. An episode made in the Creator can carry its own: the script keeps every line as it was written, and this record
lists the fixes the app shows in its place while Story Corrections is on (Options -> Reading). Off, the episode shows as
written; saves keep the script's text either way, so they load with the switch either way.

    {"format": "shshd-corrections", "version": 1, "lines": {"0123456789abcdef": [[4, 9, "there"]]}}

`lines` by line digest (the first 16 hex digits of the SHA-256 of the line's exact script text, before names are put in,
as story_corrections.digest), each line's edits as [start, end, replacement] on that text, in order and not overlapping.
A format pattern (a line with `{placeholders}`) is keyed by the pattern the script holds. Resources 1-10 are the other
episode records; 11 was free in every Cause of Death and SHS episode (914, checked 2026-12-17). Native players and older
builds never read it.
"""
import json
from difflib import SequenceMatcher
from hashlib import sha256

from .exp import ContentError

RESOURCE = 11
MAGIC = b'SHSHD-CORRECTIONS\0'
FORMAT = 'shshd-corrections'
VERSION = 1
HEX = frozenset('0123456789abcdef')


def digest(text):
    """A line's key: its exact script text, hashed (story_corrections.digest's)."""
    return sha256(text.encode('utf-8')).hexdigest()[:16]


def edits_between(original, corrected):
    """The (start, end, replacement) edits that make `corrected` from `original`, fewest characters changed."""
    matcher = SequenceMatcher(None, original, corrected, autojunk=False)
    return [(i1, i2, corrected[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != 'equal']


def _edits(value, line):
    if not isinstance(value, list) or not value:
        raise ValueError(f'line {line}: edits are a list of [start, end, replacement]')
    out, at = [], 0
    for edit in value:
        if (not isinstance(edit, list) or len(edit) != 3 or type(edit[0]) is not int or type(edit[1]) is not int
                or not isinstance(edit[2], str) or not at <= edit[0] <= edit[1]):
            raise ValueError(f'line {line}: an edit is [start, end, replacement], in order, not overlapping')
        out.append((edit[0], edit[1], edit[2]))
        at = edit[1]
    return tuple(out)


def normalize(record):
    """{line digest: ((start, end, replacement), ...)} of a record. Raises ValueError."""
    if not isinstance(record, dict) or record.get('format') != FORMAT or record.get('version') != VERSION:
        raise ValueError('unsupported corrections record')
    if not set(record) <= {'format', 'version', 'lines'}:
        raise ValueError('a corrections record holds only its lines')
    lines = record.get('lines', {})
    if not isinstance(lines, dict):
        raise ValueError("a corrections record's lines are a table")
    result = {}
    for key, edits in lines.items():
        if not isinstance(key, str) or len(key) != 16 or not set(key) <= HEX:
            raise ValueError(f'{key!r} is not a line digest')
        result[key] = _edits(edits, key)
    return result


def corrections_bytes(lines):
    """Resource 11's payload for {line digest: edits}."""
    record = dict(format=FORMAT, version=VERSION,
                  lines={key: [list(edit) for edit in edits] for key, edits in sorted(lines.items())})
    normalize(record)
    return MAGIC + json.dumps(record, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def corrections_from_bytes(data):
    """{line digest: edits} from resource 11's bytes, None if they aren't a record. Raises ContentError for a broken one."""
    if data is None or not data.startswith(MAGIC):
        return None
    try:
        return normalize(json.loads(data[len(MAGIC):]))
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ContentError(f'Invalid corrections record: {error}') from error


def episode_corrections(archive):
    """{line digest: edits} of an archive's own record, None without one. Raises ContentError for a broken one."""
    if archive is None or RESOURCE not in getattr(archive, 'entries', ()):
        return None
    return corrections_from_bytes(archive.read(RESOURCE))
