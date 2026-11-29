"""shshd-runtime: an episode's own description (owner, 2026-11-29), resource 8 (SCHEMA.md "Episode description extension").

An episode can describe itself for the episode info card, as Cause of Death's store listing describes its own episodes
(cod/store.py): Claire Hart's cases, a Creator project's Description. The record is MAGIC, then UTF-8 JSON:

    {format, version, description, descriptions: {code: text}}

`description` is the episode's own language; `descriptions` (optional) the same text in other languages, picked by the
player's Preferred Language. The library keeps both in the episode's record at import (import_fields), so the lists
never open an episode to show it. Native players and upstream exp-runtime never read resource 8.
"""
import json

from .exp import ContentError

RESOURCE = 8
MAGIC = b'SHSHD-INFO\0'
FORMAT = 'shshd-info'
VERSION = 1
MAX_LENGTH = 2000                       # characters: a card's worth (CoD's longest store description is ~600)


def _text(value, where):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_LENGTH:
        raise ValueError(f'{where} must be text of 1 to {MAX_LENGTH} characters')
    return value.strip()


def normalize(record):
    """The record, checked and trimmed. Raises ValueError."""
    if not isinstance(record, dict) or record.get('format') != FORMAT or record.get('version') != VERSION:
        raise ValueError('unsupported episode description record')
    unknown = set(record) - {'format', 'version', 'description', 'descriptions'}
    if unknown:
        raise ValueError(f'an episode description record has no {", ".join(sorted(unknown))}')
    out = dict(format=FORMAT, version=VERSION, description=_text(record.get('description'), 'description'))
    others = record.get('descriptions', {})
    if not isinstance(others, dict) or not all(isinstance(code, str) and 2 <= len(code) <= 8 for code in others):
        raise ValueError('descriptions must be {language code: text}')
    if others:
        out['descriptions'] = {code: _text(text, f'descriptions {code!r}') for code, text in others.items()}
    return out


def info_bytes(description, descriptions=None):
    """Resource 8's payload for an episode described as `description` (and `descriptions`: {code: text})."""
    record = dict(format=FORMAT, version=VERSION, description=description)
    if descriptions:
        record['descriptions'] = dict(descriptions)
    record = normalize(record)
    return MAGIC + json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def episode_info(archive):
    """The archive's description record, None without one. Raises ContentError for a malformed record."""
    if RESOURCE not in archive.entries:
        return None
    data = archive.read(RESOURCE)
    if not data.startswith(MAGIC):
        return None
    try:
        return normalize(json.loads(data[len(MAGIC):]))
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ContentError(f'Invalid episode description record: {error}') from error


def import_fields(archive):
    """What the library keeps of an episode's description, read at import: {description[, descriptions]}, or {} (none,
    or a malformed record, which the episode then simply goes without)."""
    try:
        record = episode_info(archive)
    except ContentError:
        return {}
    if record is None:
        return {}
    out = dict(description=record['description'])
    if record.get('descriptions'):
        out['descriptions'] = record['descriptions']
    return out


def described(record, language=None):
    """A library record's description in `language` (a Preferred Language code) where it carries one, else its own;
    None for an episode without one."""
    own = record.get('description') if isinstance(record, dict) else None
    if not own:
        return None
    others = record.get('descriptions') or {}
    return others.get(language) or own if language else own
