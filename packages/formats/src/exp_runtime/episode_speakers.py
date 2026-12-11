"""shshd-runtime: an episode's own speaker key (owner, 2026-12-10; GENDER_KEY_PLAN.md G1), resource 10.

SHS HD's look over a Cause of Death story colours each speaker blue, pink or gray (game_look.speaker_key). Cause of
Death gives everyone the same type, so the look reads keys: Cause of Death's own, each add-on's (its resource 26949) and
this one, the story's own episode's, which wins. An episode made in the Creator writes it for its own people:

    {"format": "shshd-speakers", "version": 1, "characters": {"4": 2}, "names": {"Radio": 3}, "faces": {}}

`characters` by script character number (the type stays theirs whatever picture they show), `names` for named lines
without a portrait (0 for SHS's yellow named-line box), `faces` by picture fingerprint (hd_twins.fingerprint), as an
add-on's key; types 1 blue, 2 pink, 3 gray. Resources 1-9 are the other episode records; 10 was free in every Cause of
Death and SHS episode (702, checked 2026-12-10). Native players and older builds never read it.
"""
import json

from .exp import ContentError

RESOURCE = 10
MAGIC = b'SHSHD-SPEAKERS\0'
FORMAT = 'shshd-speakers'
VERSION = 1


def _types(table, allowed, name):
    if not isinstance(table, dict):
        raise ValueError(f'a speaker key\'s {name} must be a table')
    for key, value in table.items():
        if not isinstance(key, str) or not key or type(value) is not int or value not in allowed:
            raise ValueError(f'a speaker key\'s {name} entry {key!r}: {value!r} is not one of {sorted(allowed)}')
    return table


def normalize(record):
    """(faces, names, characters) of a record: {fingerprint: type}, {name: type}, {character number: type}. Raises
    ValueError."""
    if not isinstance(record, dict) or record.get('format') != FORMAT or record.get('version') != VERSION:
        raise ValueError('unsupported speaker key record')
    if not set(record) <= {'format', 'version', 'faces', 'names', 'characters'}:
        raise ValueError('a speaker key holds only faces, names and characters')
    faces = _types(record.get('faces', {}), (1, 2, 3), 'faces')
    names = _types(record.get('names', {}), (0, 1, 2, 3), 'names')
    characters = _types(record.get('characters', {}), (1, 2, 3), 'characters')
    if not all(key.isdigit() for key in characters):
        raise ValueError('a speaker key\'s characters are script character numbers')
    return dict(faces), dict(names), {int(key): value for key, value in characters.items()}


def speakers_bytes(*, characters=None, names=None, faces=None):
    """Resource 10's payload. Raises ValueError for a type that isn't one."""
    record = dict(format=FORMAT, version=VERSION)
    for key, table in (('characters', {str(k): v for k, v in (characters or {}).items()}), ('names', names or {}),
                       ('faces', faces or {})):
        if table:
            record[key] = dict(sorted(table.items()))
    normalize(record)
    return MAGIC + json.dumps(record, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def episode_speakers(archive):
    """(faces, names, characters) of an archive's own key, or None without one. Raises ContentError for a broken one."""
    if RESOURCE not in (getattr(archive, 'entries', None) or ()):
        return None
    data = archive.read(RESOURCE)
    if not data.startswith(MAGIC):
        raise ContentError('resource 10 is not a speaker key')
    try:
        return normalize(json.loads(data[len(MAGIC):].decode('utf-8')))
    except (ValueError, UnicodeDecodeError) as error:
        raise ContentError(f'speaker key: {error}') from error
