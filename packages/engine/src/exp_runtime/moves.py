"""Finishing what an app ended partway left undone, when an episode's place in the library was taken by another.

A library's list of episodes changes all at once, and what belongs to an episode follows after it: its saved games, undo chain and
Decision Tree move to the updated copy (ContentLibrary.move_episode_files), and Split Packs hands a pack's game and marks to its
stories (pack_split.apply, MenuState.adopt_split). Until 2026-12-29 an app ended in between, or one file another program held,
left all of it under an id nothing opens: no Continue, and after Split Packs no marks either (audit WIP-6 and WIP-11).

An updated copy's record names the copies it took over (`carries`), so what is left is found by that. Split Packs writes what it is
about to do in PENDING first. `finish` does the rest of both, each time a library opens and after each of its jobs; doing it
twice changes nothing.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import tempfile

from .reading import read_patiently
from .runtime import Session

PENDING = 'split-pending.json'


def _write(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, prefix='.library-', suffix='.json',
                                         delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def note_split(library, drop, targets, progress):
    """Split Packs is about to take the records of `drop` out: {id: the id its saved game goes to} in `targets`, and who gets
    which marks in `progress` (MenuState.adopt_split's, the records as ids)."""
    _write(library.directory / PENDING, dict(version=1, drop=list(drop), targets=targets, progress=progress))


def _pending(library):
    """What Split Packs noted, or None. A file that can't be read just now raises OSError; one that isn't one is dropped."""
    path = library.directory / PENDING
    try:
        data = json.loads(read_patiently(path).decode('utf-8'))
        if (data['version'] == 1 and all(isinstance(r['id'], str) and isinstance(r['sha256'], str) and isinstance(r['file'], str)
                                         for r in data['drop'])
                and all(isinstance(new, str) for new in data['targets'].values())
                and all(isinstance(old, str) and isinstance(new, str) and (scripts is None or isinstance(scripts, list))
                        for old, new, scripts, _role in data['progress'])):
            return data
        raise ValueError('not what Split Packs notes')
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        logging.warning('%s is damaged: %s', PENDING, error)
    path.unlink(missing_ok=True)
    return None


def _finish_split(library, state, held, waiting):
    pending = _pending(library)
    if pending is None:
        return
    left = []
    for record in pending['drop']:
        if record['id'] in held:
            continue                    # (the split never got as far as the library's list, or the pack was added again)
        target = held.get(pending['targets'].get(record['id']))
        try:
            if target is not None:
                library.move_episode_files(record, target, keep=True)
            library.forget_episode_files(record)
            (library.directory / 'content' / Path(record['file']).name).unlink(missing_ok=True)
        except OSError as error:
            logging.warning('Split Packs is not finished: %s', error)
            left.append(record)
            if target is not None:
                waiting.add(target['id'])
    # (a chapter set's marks may go to a pack that is split in turn, and on from there)
    passing = {record['id'] for record in pending['drop']} - held.keys()
    progress = [(dict(id=old), dict(id=new), scripts, role) for old, new, scripts, role in pending['progress']
                if old not in held and (new in held or new in passing)]
    if progress:
        state.adopt_split(progress)
        state.persist()                 # (whatever it says: the marks may be in place and not yet written)
    if left:
        note_split(library, left, pending['targets'], [])
    else:
        (library.directory / PENDING).unlink(missing_ok=True)


def _names(folder):
    try:
        return {entry.name.split('.', 1)[0] for entry in os.scandir(folder)}
    except OSError:
        return set()


def _finish_updates(library, held, waiting):
    left = None
    for record in library.episodes:
        for old in record.get('carries', ()):
            if left is None:            # (one listing of each folder, not a look per episode)
                left = (_names(library.directory / 'saves') | _names(library.directory / 'dtview')
                        | _names(library.directory / Session.TREE_STATE_DIRECTORY)) - held.keys()
            if old not in left or record.get('builtin'):
                continue
            left.discard(old)
            try:
                library.move_episode_files(dict(id=old, sha256=old), record, keep=True)
            except OSError as error:
                logging.warning("An updated episode's progress has not moved yet: %s", error)
                waiting.add(record['id'])


def finish(library, state):
    """Do what is left to do in `library`, with its MenuState. The ids of the episodes whose saved game is still held by
    another program: they must not be begun again before it has moved."""
    held, waiting = {record['id']: record for record in library.episodes}, set()
    try:
        _finish_split(library, state, held, waiting)
    except OSError as error:
        logging.warning('Split Packs is not finished: %s', error)
    _finish_updates(library, held, waiting)
    return waiting
