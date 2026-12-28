"""shshd-runtime: an episode's own translations (owner, 2026-11-17), resource 6 (SCHEMA.md "Episode languages extension").

An episode can carry its text in other languages, shown in place of its own when the switch it names says so (SHS '11's
Italian: the "'11 Language" switch, `shs11_language`). The record is MAGIC, then gzip'd JSON:

    {format, version, setting, languages: {code: name}, titles: {code: title},
     lines, context, menu, words: {key: {code: text}} (and context: {key: {previous key: {code: text}}}),
     ui: {code: {game: {name: text}}}}

`lines`, `context`, `menu` and `words` are the DSiWare add-on's table shape (dsi.Translation reads either): a line is
found by its key (dsi.key: lower case, letters, digits and name tokens), a line translated two ways by the line shown
before it, a name or title in `menu`, a word grid's words and letters in `words`. `ui` holds a translated game's own
interface text (SHS '11's Memory and Reflex). Native players and upstream exp-runtime never read resource 6.
"""
import gzip
import json
import re
import zlib

from .exp import ContentError

RESOURCE = 6
MAGIC = b'SHSHD-LANGUAGES\0'
FORMAT = 'shshd-languages'
VERSION = 1
MAX_RECORD = 16 * 1024 * 1024       # the most a record's JSON may unpack to
SETTINGS = ('shs11_language', 'story_language')     # the switches a record may answer to: "'11 Language" (SHS '11's
# Italian) and "Story Language" (an episode made in the Creator, with its project's translations; owner, 2026-11-17)
STORY_LANGUAGES = {'en': 'English', 'fr': 'Français', 'it': 'Italiano', 'de': 'Deutsch', 'es': 'Español'}
GRID = re.compile(r'[a-z]+(\|[a-z]+)*')   # a word grid's words or letters (as dsi.GRID)


def line_key(text):
    """A line as the tables key it (as dsi.key): lower case, letters, digits and name tokens."""
    return ' '.join(re.findall(r'[a-z0-9$]+', text.lower()))
TABLES = ('lines', 'context', 'menu', 'words')
OFF = 'off'


# A translation's text is Windows-1252 in the games it comes from, and the engine lays out Latin-1 alone: a line with one
# of these stopped the story (14 lines of SHS '11's Italian end in the one-character ellipsis; found 2026-12-27).
LATIN1 = {'\u0153': 'oe', '\u0152': 'OE', '\u2026': '...', '\u2019': "'", '\u2018': "'", '\u201c': '"', '\u201d': '"',
          '\u2013': '-', '\u2014': '-', '\u20ac': 'EUR'}


def latin1(text):
    """`text` in the characters the engine draws (a character with no stand-in becomes `?`)."""
    if text.isascii():
        return text
    for character, written in LATIN1.items():
        text = text.replace(character, written)
    return text.encode('latin-1', 'replace').decode('latin-1')


def drawable(value):
    """A table's texts through latin1, its keys as they are."""
    if isinstance(value, str):
        return latin1(value)
    if isinstance(value, dict):
        return {key: drawable(entry) for key, entry in value.items()}
    return [drawable(entry) for entry in value] if isinstance(value, list) else value


def _texts(value, codes, where):
    if not isinstance(value, dict) or not value or not set(value) <= codes or not all(
            isinstance(text, str) for text in value.values()):
        raise ValueError(f'{where} must give text for the record\'s languages')


def normalize(record):
    """The record, checked. Raises ValueError."""
    if not isinstance(record, dict) or record.get('format') != FORMAT or record.get('version') != VERSION:
        raise ValueError('unsupported episode languages record')
    if record.get('setting') not in SETTINGS:
        raise ValueError(f'an episode languages record answers to one of {", ".join(SETTINGS)}')
    languages = record.get('languages')
    if (not isinstance(languages, dict) or not languages or OFF in languages
            or not all(isinstance(k, str) and 2 <= len(k) <= 8 and isinstance(v, str) for k, v in languages.items())):
        raise ValueError('an episode languages record names its languages: {code: name}')
    codes = set(languages)
    if 'titles' in record:
        _texts(record['titles'], codes, 'titles')
    for table in TABLES:
        entries = record.get(table, {})
        if not isinstance(entries, dict):
            raise ValueError(f'{table} must be a table')
        for found, entry in entries.items():
            if table == 'context':
                if not isinstance(entry, dict):
                    raise ValueError('context must be {key: {previous key: texts}}')
                for previous, texts in entry.items():
                    _texts(texts, codes, f'context {found!r}')
            else:
                _texts(entry, codes, f'{table} {found!r}')
    ui = record.get('ui', {})
    if not isinstance(ui, dict) or not set(ui) <= codes or not all(
            isinstance(games, dict) and all(isinstance(texts, dict) and all(isinstance(t, str) for t in texts.values())
                                            for texts in games.values()) for games in ui.values()):
        raise ValueError('ui must be {code: {game: {name: text}}}')
    unknown = set(record) - {'format', 'version', 'setting', 'languages', 'titles', 'ui', *TABLES}
    if unknown:
        raise ValueError(f'an episode languages record has no {", ".join(sorted(unknown))}')
    return record


def _inflate(data):
    """The record's JSON, MAX_RECORD at most: a small damaged or hostile file could ask for gigabytes (audit IMP-6)."""
    reader = zlib.decompressobj(wbits=31)
    try:
        text = reader.decompress(data, MAX_RECORD + 1)
    except zlib.error as error:
        raise ValueError(str(error)) from error
    if len(text) > MAX_RECORD:
        raise ValueError(f'more than {MAX_RECORD // 2 ** 20} MB of text')
    if not reader.eof:
        raise ValueError('it is cut short')
    return text


def languages_bytes(record):
    """Resource 6's payload for `record` (format and version added)."""
    record = drawable(normalize(dict(record, format=FORMAT, version=VERSION)))
    return MAGIC + gzip.compress(json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), mtime=0)


def episode_languages(archive):
    """The archive's languages record, None without one. Raises ContentError for a malformed record."""
    if RESOURCE not in archive.entries:
        return None
    data = archive.read(RESOURCE)
    if not data.startswith(MAGIC):
        return None
    try:
        return drawable(normalize(json.loads(_inflate(data[len(MAGIC):]))))
    except (ValueError, UnicodeError, RecursionError, OSError, EOFError) as error:
        raise ContentError(f'Invalid episode languages record: {error}') from error


def import_fields(archive):
    """What the library keeps of an episode's languages, read at import: {languages: {setting, names, titles}}, or {}
    (none, or a malformed record, which then plays in its own language only)."""
    try:
        record = episode_languages(archive)
    except ContentError:
        return {}
    if record is None:
        return {}
    return dict(languages=dict(setting=record['setting'], names=record['languages'], titles=record.get('titles', {})))
