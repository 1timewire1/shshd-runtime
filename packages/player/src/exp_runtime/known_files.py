"""shshd-runtime: which episodes and add-ons the project already has (ROADMAP 3.88; owner, 2026-12-28).

A problem report offers to send the story's file along only when the project can't have it: a player's own episode, or a build of
one nobody kept. A library's record is named by its file's SHA-256, so this is an exact match and not a guess from a title or
a number: known_files_data.py holds the first eight bytes of the digest of every file the maintainer has, made by
tools/known_files.py, which also finds the file a report names."""
import base64
from functools import lru_cache, partial

from .split_art import PART_OF_GAME

MOST = 50_000_000                       # bytes of an episode sent with a report; its add-ons have as much again together
ADDONS_MOST = 4                         # add-ons sent with one


@lru_cache(maxsize=1)
def digests():
    from .known_files_data import DIGESTS
    data = base64.b64decode(''.join(DIGESTS.split()))
    return frozenset(data[at:at + 8] for at in range(0, len(data), 8))


def known(record):
    """Whether the project has this episode or add-on: its own file, or the pack a split episode was made from."""
    shas = record.get('sha256'), (record.get('split') or {}).get('sha256')
    return any(isinstance(sha, str) and bytes.fromhex(sha[:16]) in digests() for sha in shas)


def needed_addons(library, record):
    """The records of the add-ons an episode declares, as the library holds them."""
    names = {name for name, _revision in library.episode_requires(record)}
    return [addon for addon in library.addons if addon['addon'] not in PART_OF_GAME
            and names & {addon['addon'], *addon.get('supersedes', ())}]


def size_of(library, record):
    """A record's file's size, None where it can't be read."""
    try:
        if 'file' in record:
            return library._content_file(record, '.exp').stat().st_size
        return len(library.episode_bytes(record))
    except (OSError, ValueError, KeyError):         # (ContentError is a ValueError)
        return None


def unknown_files(library, record):
    """What a report about `record`'s story could take along: [{kind, name, sha256, size, goes, read}], the episode first, or
    [] where the project has it. `goes` is False for a file past its limit; `read()` is its bytes."""
    if library is None or not record or known(record):
        return []
    size = size_of(library, record)
    if not size:
        return []
    title = (record.get('titles') or [''])[0] or record.get('name', '')
    out = [dict(kind='episode', name=title, sha256=record['sha256'], size=size, goes=size <= MOST,
                read=partial(library.episode_bytes, record))]
    room = MOST if out[0]['goes'] else 0
    for addon in needed_addons(library, record):
        size = None if known(addon) else size_of(library, addon)
        if size:
            goes = size <= room and len(out) <= ADDONS_MOST
            room -= size if goes else 0
            out.append(dict(kind='addon', name=addon.get('title') or addon['addon'], sha256=addon['sha256'], size=size, goes=goes,
                            read=partial(library.episode_bytes, addon)))
    return out
