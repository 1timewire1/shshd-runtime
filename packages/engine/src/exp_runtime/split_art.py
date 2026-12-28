"""shshd-runtime: the art add-on that split packs share (reference/COD_SPLIT_SORT_PLAN.md, decision 4; owner, 2026-12-05).

A pack split into its stories (pack_split.py) would give each story a copy of the pack's whole art: its menu script
registers the whole cast, so every story uses most of it. Cause of Death's sets and collections also share much of it
with each other (145 MB of art, 63 MB distinct), as do Surviving High School's (448 MB as whole copies, 53 MB
distinct; owner, 2026-12-05: SHS after CoD's pilot). So where the game ships a numbering for a pack (the profile's
`split_art_table`, tools/export_split_art.py), its split episodes keep only their scripts, and the library holds the
art once, in an add-on of its own making (ADDON): each distinct piece at its fixed shared number. A split episode
requires the add-on (resource 4) and maps its own art numbers to the shared ones (its split record's `art`,
episode_split.py), which `EpisodeResources` follows.

The numbers are fixed per piece, not per library, so the add-on any library makes holds each piece at the same
number: one library's add-on merges into another's piece by piece (`merged`, when an import or a sync brings one), and
a split episode reads the same picture from either. Its revision stays REVISION; it only grows. This is the pilot for
ROADMAP 3.29 (all of a library's art held once). Split episodes made before their game shared their art are made again
with it shared as their library opens (pack_split.share_art).

The shared numbers start at FIRST (50000), clear of the ids an add-on's own records take (26948 its features, 26950
its picker icons, the 269xx its manifest names): a pack's art (BANK, 26000 and up) maps onto them.
"""
import hashlib

from .addons import RESOURCE as ADDON_RECORD, addon_record, provides_bytes
from .exp import encode_exp
from .games import GAMES

ADDON = 'split-art'
TITLE = 'Split Packs Art'
REVISION = 1
FILE = 'Split_Packs_Art.exp'
BANK = 26000                    # a pack's episode-bank resources (its art and sounds)
FIRST = 50000                   # the add-on's shared numbers (65535 at most)
# The add-ons a library makes itself, as part of the game: its base episodes need them, so Data Management neither lists,
# exports nor deletes them (owner, 2026-12-05: the g54's CoD round). Sync and Export Episodes still carry them.
PART_OF_GAME = frozenset({ADDON})


def table(game):
    """The game's shared art numbering ({pack file: (menu digest, ((resource, shared number)...))}, {number: piece
    digest}), or None where it has none (its splits keep whole copies)."""
    numbering = getattr(GAMES.get(game), 'split_art_table', None)
    if numbering is None:
        return None
    data = numbering()
    return data.PACKS, data.PIECES


def numbers(game, name, menu, archive):
    """{the pack's resource: its shared number} for pack file `name` with menu digest `menu`, where the game numbers
    that pack and every piece is the one numbered (a pack of other bytes keeps whole copies); else None."""
    found = table(game)
    if found is None or name not in found[0] or found[0][name][0] != menu:
        return None
    pairs, pieces = found[0][name][1], found[1]
    if {resource for resource in archive.entries if resource >= BANK} != {resource for resource, _ in pairs}:
        return None
    for resource, number in pairs:
        if hashlib.sha256(archive.read(resource)).hexdigest()[:16] != pieces.get(number):
            return None
    return dict(pairs)


def is_store(archive):
    """Whether an archive is a split art add-on."""
    record = addon_record(archive)
    return record is not None and record[0] == 'provides' and record[1]['id'] == ADDON


def store_bytes(pieces):
    """The add-on holding `pieces` ({shared number: bytes})."""
    resources = dict(pieces)
    resources[ADDON_RECORD] = provides_bytes(ADDON, TITLE, REVISION)
    return encode_exp(resources)


# SHS's and CoD's add-ons have the same id and count from the same first number, so only the pieces themselves tell whose
# one is (audit IMP-9, 2026-12-28): an exported SHS add-on went into CoD's library, its pieces under CoD's numbers.

def _piece(archive, number):
    return hashlib.sha256(archive.read(number)).hexdigest()[:16]


def store_game(archive):
    """The game a split art add-on was made for: the one that numbers its first piece only one game numbers; None when
    neither does."""
    pieces = {game: found[1] for game in GAMES if (found := table(game)) is not None}
    for number in sorted(resource for resource in archive.entries if resource >= FIRST):
        digest = _piece(archive, number)
        games = [game for game, numbered in pieces.items() if numbered.get(number) == digest]
        if len(games) == 1:
            return games[0]
    return None


def fitting(archive, game):
    """The numbers of an add-on's pieces that can be `game`'s: not a number the game has another piece at, nor another
    game's piece. One that no game here numbers stays (a newer version's)."""
    own = table(game)
    if own is None:
        return {resource for resource in archive.entries if resource >= FIRST}
    others = [found[1] for other in GAMES if other != game and (found := table(other)) is not None]
    fits = set()
    for number in (resource for resource in archive.entries if resource >= FIRST):
        digest = _piece(archive, number)
        if own[1].get(number) == digest or (number not in own[1]
                                            and not any(numbered.get(number) == digest for numbered in others)):
            fits.add(number)
    return fits


def checked(archive, game):
    """A library's first add-on, as `merged` checks a later one: None when it is `game`'s as it is, False when none of its
    pieces are, else its bytes with only those."""
    pieces = {resource for resource in archive.entries if resource >= FIRST}
    fits = fitting(archive, game)
    if fits == pieces:
        return None
    return store_bytes({number: archive.read(number) for number in fits}) if fits else False


def merged(held, incoming, game=None):
    """The add-on holding both archives' pieces that are `game`'s (`held`'s where both have a number, which the fixed
    numbering makes the same piece), or None when `incoming` brings none `held` lacks."""
    bring = fitting(incoming, game)
    if bring <= set(held.entries) and table(game) is None:
        return None
    keep = fitting(held, game)                          # (one that took another game's pieces before gets its own back)
    new = bring - keep
    if not new:
        return None
    pieces = {number: held.read(number) for number in keep}
    pieces.update((number, incoming.read(number)) for number in new)
    return store_bytes(pieces)
