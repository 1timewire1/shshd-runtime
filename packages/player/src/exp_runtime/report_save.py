"""shshd-runtime: the save a problem report takes along (ROADMAP 3.82; owner, 2026-12-28), so the maintainer can open the story
where the problem was, with the choices made before it.

It is a save of the app's own (Session.snapshot), gzipped JSON as Undo's are, with the names the player typed taken out: each
letter of one becomes a stand-in's ("Pat" -> "Aaa", the next name "Bbb"), so every text keeps its length and the save loads. They go
from the names' table, every text in the save and the script's own memory, where the engine packs two characters to a word.

A story stopped halfway through a step has nothing whole to save there, so the save before it goes instead: Undo's latest, from
the last choice or so, else the autosave, else the one Save Progress kept."""
import gzip
import json
import logging
from pathlib import Path
import re

MOST = 400_000                          # bytes of one, packed; a larger one stays out (they are 20 to 45 KB)
NOW, UNDO, AUTOSAVE, KEPT = 'as it was', 'before the last stop (Undo)', 'the last autosave', 'the kept save'
UNDO_LAST = 'the last stop (Undo)'
WORDS = 'data', 'stack', 'linked_data'  # the machine's memory in a save: signed 16-bit words, None where never written


def stand_in(name, number):
    letter = chr(ord('a') + number % 26)
    text = ''.join(' ' if c == ' ' else letter for c in name)
    return text[:1].upper() + text[1:]


def stand_ins(names):
    """{name: its stand-in}, and each name as a script can show it (problem_report.spellings)."""
    from .problem_report import spellings
    out = {}
    for number, name in enumerate(sorted(names, key=lambda name: (-len(name), name))):
        out[name] = stand_in(name, number)
    for number, name in enumerate(sorted(names, key=lambda name: (-len(name), name))):
        for spelling in sorted(spellings(name)):
            out.setdefault(spelling, out[name].upper() if spelling == name.upper() else stand_in(spelling, number))
    return out


def _pattern(names, encode=None):
    listed = [re.escape(name) for name in sorted(names, key=len, reverse=True)]
    if encode is None:
        return re.compile(rf'(?<!\w)(?:{"|".join(listed)})(?!\w)')
    return re.compile(rb'(?<![A-Za-z0-9_\xc0-\xff])(?:' + b'|'.join(name.encode(encode) for name in listed) + rb')(?![A-Za-z0-9_\xc0-\xff])')


def _in_words(words, pattern, found):
    """The machine's memory without the names packed in it, each word where it was."""
    data = bytearray()
    for word in words:
        data += ((0 if word is None else word) & 0xFFFF).to_bytes(2, 'big')
    clean = pattern.sub(lambda match: found[match.group().decode('latin-1')].encode('latin-1'), bytes(data))
    if clean == data:
        return words
    return [word if word is None else int.from_bytes(clean[at * 2:at * 2 + 2], 'big', signed=True) for at, word in enumerate(words)]


def without_names(state, names):
    """The save `state` with stand-ins for `names` in every text and in the machines' memories."""
    if not names:
        return state
    found = stand_ins(names)
    pattern = _pattern(found)
    plain = [name for name in found if all(ord(c) < 256 for c in name)]
    packed = _pattern(plain, 'latin-1') if plain else None

    def walk(value, key=None):
        if isinstance(value, str):
            return pattern.sub(lambda match: found[match.group()], value)
        if isinstance(value, dict):
            return {name: walk(item, name) for name, item in value.items()}
        if isinstance(value, (list, tuple)):
            if key in WORDS and packed is not None and all(item is None or type(item) is int for item in value):
                return _in_words(value, packed, found)
            return [walk(item) for item in value]
        return value
    return walk(state)


def private_names(state, defaults=()):
    """(names, single letters): what the player may have typed in a save. Its table's (problem_report.typed_names) and the last
    thing typed, unless that is a name of the game's own."""
    from types import SimpleNamespace
    from .problem_report import STORY_KEYS, STORY_WORDS, typed_names
    engine = state.get('engine') or {}
    table = engine.get('strings') or {}
    names = set(typed_names(SimpleNamespace(names=table, name_sets={}), defaults))
    last = engine.get('last_input')
    if isinstance(last, str) and any(c.isalpha() for c in last):
        own = {name.lower() for _key, name in defaults} | {key[1:].lower() for key in table} | STORY_WORDS
        if last.strip().lower() not in own:
            names.add(last.strip())
    letters = {value.strip() for key, value in table.items() if isinstance(value, str) and key.startswith('$')
               and not key.startswith(STORY_KEYS) and len(value.strip()) == 1 and value.strip().isalpha()}
    return names, letters


def cleaned(state, defaults=()):
    """A save's state as it may be sent."""
    names, letters = private_names(state, defaults)
    state = without_names(state, names)
    if letters:                                         # (one letter is a word of its own in any text: the table's alone)
        strings = {key: 'X' if isinstance(value, str) and value.strip() in letters else value
                   for key, value in state['engine']['strings'].items()}
        engine = dict(state['engine'], strings=strings)
        if engine.get('last_input') in letters:
            engine['last_input'] = 'X'
        state = dict(state, engine=engine)
    return state


def packed(state):
    return gzip.compress(json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 6, mtime=0)


def _candidates(game, state):
    """(which, a call for its state) of the saves that could go, the best first."""
    from .runtime import read_packed_save
    session = game.session
    if getattr(session, 'broken', False) is not True and session.pending is not None:
        yield NOW, lambda: json.loads(json.dumps(session.snapshot()))
    if getattr(session, 'arcade', None) is not None:
        return
    chain = game._undo_for(session)
    numbers = chain.numbers() if chain is not None else []
    if numbers:
        yield UNDO, lambda: chain._read(numbers[-1])['save']
    record = session.resources.record['id']
    for which, automatic in ((AUTOSAVE, True), (KEPT, False)):
        path = state.save_path(record, automatic=automatic)
        if path.is_file():
            yield which, lambda path=path: json.loads(path.read_text(encoding='utf-8'))


def last_save(directory, record_id, defaults=()):
    """(which save, its bytes) of an episode that isn't open: the newer of its autosave and Undo's latest, else the kept one, for
    a report about a run that ended (crash_watch.py). (None, None) without one."""
    from .undo import UndoChain, directory as undo_folder
    saves, found = Path(directory) / 'saves', []
    try:
        chain = UndoChain(undo_folder(directory, record_id))
        numbers = chain.numbers()
        if numbers:
            path = chain._path(numbers[-1])
            found.append((1, path.stat().st_mtime, UNDO_LAST, lambda: chain._read(numbers[-1])['save']))
        for which, name, rank in ((AUTOSAVE, '.shs-auto.json', 1), (KEPT, '.shs-save.json', 0)):
            path = saves / (record_id + name)
            if path.is_file():
                found.append((rank, path.stat().st_mtime, which, lambda path=path: json.loads(path.read_text(encoding='utf-8'))))
        for _rank, _time, which, read in sorted(found, key=lambda entry: entry[:2], reverse=True):
            data = packed(cleaned(read(), defaults))
            if len(data) <= MOST:
                return which, data
    except Exception as error:
        logging.warning('A report goes without the last save: %s', error)
    return None, None


def story_save(app, defaults=()):
    """(which save, its bytes) for a report about the open story; (None, None) without one."""
    game = getattr(app, 'game', None)
    if game is None:
        return None, None
    try:
        for which, read in _candidates(game, getattr(app, 'state', None)):
            try:
                data = packed(cleaned(read(), defaults))
            except Exception as error:                  # (a stopped story's own can be past saving: the one before it, then)
                logging.warning('A report goes without the save %s: %s', which, error)
                continue
            if len(data) <= MOST:
                return which, data
    except Exception as error:
        logging.warning('A report goes without a save: %s', error)
    return None, None
