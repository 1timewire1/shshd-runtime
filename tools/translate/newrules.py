"""Translate a New Rules episode (`.expd`) into an SHS `.exp` for shshd-runtime.

The scripts keep New Rules' own bytecode. Each host call is renamed or sent through a shim (kiwi_rewrite.py) according to
the map below. The map was checked against the 45 New Rules stories that also exist as smartphone EXPs: with the same
answers, the two versions show the same lines through these calls (docs/NEW_RULES.md).

Characters keep their numbers (the paired stories number them identically). Portraits are New Rules' paper-doll
looks, pre-rendered into five-picture expression banks; backgrounds are its location strips (nr_art.py).
"""
import bisect
from collections import Counter
from dataclasses import dataclass, field, replace
import re
import struct

from exp_runtime.addons import RESOURCE as ADDON_RECORD, provides_bytes, requires_bytes
from exp_runtime.episode_version import RESOURCE as VERSION_RECORD, version_bytes
from exp_runtime.decode.bytecode import decode_program
from exp_runtime.exp import ExpArchive, Metadata, encode_exp
from exp_runtime.nr_arena import SHAKE
from exp_runtime.vm import KiwiVM, StopKind, VMError

from kiwi_rewrite import Rewriter
import nr_art

# The stories' version (episode_version.py): a newer one replaces an older copy on import, and a rebuild at the same
# version replaces it too. Raise it when a build must never be replaced by an earlier one.
STORY_VERSION = 4                       # 3: the owner's casing read (2026-12-11, casing.owner_fixes); 4: twin player switches (4.16)
INPUT_VERSION = 5                       # a story with INPUT_EDITS' lines (above STORY_VERSION and NAMED_VERSION, 2026-12-17)
NAMED_VERSION = 3                       # 2: named lines without a portrait as the owner set them (2026-11-18): off-stage
                                        # portraits, things gray, crowds yellow, voices by speaker, no all-capital names;
                                        # 3: the casing read, as STORY_VERSION
QUOTE_VERSION = 6                       # a story with a line whose apostrophe is a curly one, cased since (audit TRN-4)
# A download's own title written as its smartphone twin writes it (New Rules' header has "ANDY"; the menus only, so the
# built file keeps its name).
TITLE_FIXES = (('ANDY Cannelloni', 'Andy Cannelloni'),)


def story_version(edited=False, named=False, quoted=False):
    """A story's version: the highest of the reasons that apply, so a change to every story moves the named ones too (they
    kept 3 when the twin switches made the rest 4: audit TRN-1)."""
    return max(STORY_VERSION, INPUT_VERSION if edited else 0, NAMED_VERSION if named else 0,
               QUOTE_VERSION if quoted else 0)


def shown_title(title):
    """`title` as the menus show it (TITLE_FIXES)."""
    for old, new in TITLE_FIXES:
        title = title.replace(old, new)
    return title
PACK_ID = 31300                         # the owner's block for New Rules (TRANSLATOR_PLAN.md decision 5)
NARRATOR = 199                          # New Rules narrates without a speaker (box mode -4); SHS needs a character
PLAYER = 1                              # the primary speaker (74) when a story has no dialogue to judge by
THOUGHT_WEIGHT = 4                      # protagonist(): a thought line counts as this many lines
THEME = 651                             # SHS character property: dialogue bubble theme (1 male, 2 female)
NO_BADGE = 629                          # SHS character property: 1 hides the relationship badge
MODES = len(nr_art.SKY_MODES)           # time-of-day modes 0-5 (service 35's first argument)
BACKGROUND_BASE = 26000                 # location L in mode M = BACKGROUND_BASE + MODES * L + M
PORTRAIT_BASE = 26200                   # five consecutive IDs per look
# The same looks drawn from the X1i jar's redrawn parts, HD-sized, this far above: the player shows them while its
# "hi-res portraits" option is on (shs/profile.py TRANSLATED_PORTRAIT_ART); the original apps never ask for them.
HIRES_PORTRAIT_OFFSET = 1000
MUSIC_BASE = 26980                      # New Rules music index i = MUSIC_BASE + i
# New Rules' UI backdrop (nr_art.Art.backdrop), which the runtime draws over SHS's frame under the location strip
# instead of black for this pack (shs/profile.py TRANSLATED_FRAME_BACKDROP).
FRAME_BACKDROP = 26999
# The New Rules addon (shshd-runtime addons.py): New Rules' backgrounds in every mode, its music and its frame backdrop,
# shared by every translation that declares it instead of each carrying its own copies (owner, 2026-10-30). Raise the
# revision when an ID above changes meaning; episodes need at least the revision they were built against.
# Revision 2 adds the minigame library and the arena's skin; 3 the arena's copy of the dialogue screens' frame.
ADDON_ID, ADDON_TITLE, ADDON_REVISION = 'shsnr', 'Surviving High School: New Rules', 7    # 7: the game's Help pages (addon_help_pages.py); 6: the picker icon (addon_icons.py); 5: the arena's own info box (layout 23, hourglass); 4: the Title Screen Look
STORIES_NEED = 3        # what a story asks for: revision 4 added only the main menu's art, which no story uses
ADDON_EPISODE = 0                       # the addon's metadata episode number (no story has 0)
# New Rules' minigame arena drawn from the X1i build's art (nr_arena_art.build_skin), after the backgrounds (26000-26173)
# and below the episodes' own portraits (26200 on): the player's desktop_nr_arena.SKIN names the same IDs.
ARENA_SKIN = {'skin.json': 26174, 'static.png': 26175, 'tile.png': 26176, 'atlas.png': 26177, 'frame.png': 26178}
MODE_KEY = 31300                        # SHS global number holding the current mode, for title cards
# The SHS picture each title card (30) shows instead of its stretched New Rules strip, by (download id, script, PC of
# the call): a shared-bank background, which SHS HD replaces with its own HD copy (owner's picks, 2026-10-25, from the
# numbered export in reference/screenshots/verify/nr_title_cards_all; TRANSLATOR_PLAN.md lists them by frame). A card
# whose picture depends on the time of day maps mode -> picture, read from MODE_KEY when it is shown.
TITLE_CARD_BACKGROUNDS = {
    (1, 25003, 12): 1090, (1, 25004, 20): 1108, (2, 25001, 176): 1093, (3, 25001, 1639): 1108, (3, 25002, 30): 1021,
    (3, 25002, 328): 1036, (3, 25002, 921): 1111, (3, 25002, 1363): 1111, (3, 25003, 1808): 1120,
    (3, 25003, 2217): 1020, (3, 25003, 2523): 1108, (3, 25004, 21): 1036, (4, 25001, 1636): 1057,
    (5, 25001, 145): 1057, (6, 25001, 1640): 1108, (7, 25001, 142): 1108, (8, 25001, 1975): 1108,
    (9, 25001, 142): 1057, (10, 25001, 1636): 1108, (11, 25001, 144): 1108, (12, 25001, 1873): 1090,
    (13, 25001, 1931): 1114, (14, 25001, 989): 1108, (15, 25001, 1695): 1108, (16, 25001, 148): 1057,
    (17, 25001, 1974): 1108, (18, 25001, 142): 1108, (19, 25001, 1640): 1093, (20, 25001, 1640): 1048,
    (21, 25001, 1874): 1057, (22, 25001, 1632): 1057, (23, 25001, 1935): 1108, (23, 25001, 2169): 1120,
    (24, 25001, 1872): 1057, (25, 25001, 149): 1057, (26, 25001, 1987): 1108, (27, 25001, 1874): 1054,
    (28, 25001, 144): 1108, (29, 25001, 1636): 1078, (30, 25001, 142): 1078, (31, 25001, 1556): 1057,
    (32, 25001, 1632): 1108, (33, 25001, 1870): 1060, (34, 25001, 1869): 1060, (35, 25001, 142): 1078,
    (36, 25001, 181): 1078, (37, 25001, 2015): 1078, (38, 25001, 1884): 1012, (39, 25001, 1874): 1108,
    (40, 25001, 154): 1108, (41, 25001, 149): 1078, (42, 25001, 153): 1036, (43, 25001, 153): 1078,
    (44, 25001, 163): 1078, (45, 25001, 144): 1057, (46, 25001, 167): 1108, (47, 25001, 1585): 1108,
    (47, 25001, 2159): 1057, (47, 25002, 1745): {0: 1051, 1: 1052, 4: 1053}, (47, 25003, 37): 1108,
    (48, 25002, 178): 1036, (48, 25003, 74): 1057, (100, 25001, 290): 1108, (100, 25001, 335): 1108,
    (100, 25001, 460): 1090, (100, 25001, 535): 1090, (100, 25001, 961): 1015, (100, 25001, 1158): 1057,
    (100, 25001, 1528): 1057, (100, 25001, 1909): 1108, (100, 25001, 2077): 1108, (100, 25001, 2260): 1090,
    (100, 25001, 3072): 1090, (101, 25102, 162): 1108,
}
# The built-in stories with no title card of their own get one before their first line (owner, 2026-11-11), by download id:
# (title, subtitle, SHS picture). Dancing Queen takes the smartphone Homecoming Queen's card (pack 5 episode 10: `Meet the
# new girl...` over 1108) with its own name; King of Diss, bank 1090 (portrait-catalog/bank_backgrounds.md row 0077) and no
# subtitle. (King of Diss Lite opens on its own `Chapter 1` card.)
ADDED_TITLE_CARDS = {101: ('Dancing Queen', 'Meet the new girl...', 1108), 1: ('King of Diss', '', 1090)}
# On the library title only; the story's own title card is unchanged. The importer recognises the tag (shs profile
# LEGACY_GAMES), drops it from the title, files the episode under New Rules and badges it "NR".
TITLE_SUFFIX = ' (SHSNR)'
# The narrator handing over the player (announcements()); `who` is a name, or empty for a pronoun.
ANNOUNCEMENT = re.compile(r"\bplay(?:ing)? as (?:(?P<who>(?!her\b|him\b|them\b)[a-z.]+(?: [a-z.]+)?)|her|him)\b"
                          r"|\bin (?:his|her) shoes\b|\binto (?P<brain>[a-z.]+)'s brain\b")
ANNOUNCEMENT_CONTEXT = 3                # narration lines before an announcement searched for its pronoun's name
PLAYER_KEY = 31301                      # SHS global number holding the current player (74), for choices and word games
# The smartphone versions' word games (71): 20 s with a word every 3 s in 69 of their 70, passed at a score of 6.
WORD_GAME_MS, WORD_GAME_REFRESH_MS, WORD_GAME_PASS = 20000, 3000, 6
WORD_GAME_GOOD, WORD_GAME_BAD = 2, 3          # the fewest entries SHS 71 can deal
# Music index -> the Java builds' track ID (o.g[]). res_large.pud stores the same 15 tracks in index order instead,
# as resources 283 + index (music_resource): their MIDI data match Java's 8004, 8002, 8005... one for one. Until
# 2026-10-25 the translator read them in Java's order, which gave indices 0 and 2-8 another cue (owner: King of
# Diss's "a few hours later..." played the wrong music).
MUSIC_TRACKS = (8004, 8002, 8005, 8006, 8007, 8003, 8008, 8009, 8001, 8010, 8011, 8012, 8013, 8014, 8015)
MUSIC_RESOURCE = 283
MUSIC_PRELOAD = 1                       # service 7 mode that only loads the track (Player.realize/prefetch)
# New Rules' right/wrong answer jingles (music index -> feedback). The smartphone versions play SHS's 8007/8003 there;
# the runtime's choice hints read these as feedback in this pack (shs/profile.py TRANSLATED_FEEDBACK_MUSIC).
FEEDBACK_TRACKS = {13: 1, 1: -1}
# The music indices the smartphone versions play as sound effects (SHS 79) at the same lines: 8003, 8004, 8007, 8006,
# 8012 and 8007, found at 2,222 cue spots on the 45 paired stories (2026-10-25); the other nine are music (80) there.
# They play through 79 with New Rules' own rendered cue (owner: keep the original sounds, only reclassify them).
SOUND_TRACKS = frozenset({1, 2, 5, 6, 11, 13})
# New Rules expression (0 = the character's default) -> SHS expression slot; the banks hold New Rules expressions
# (1, 4, 2, 3, 5) in SHS slots 0-4: neutral, angry, happy, sad, surprised. Found on the paired stories.
EXPRESSION = {0: -1, 1: 0, 2: 2, 3: 3, 4: 1, 5: 4}
BANK_EXPRESSIONS = (1, 4, 2, 3, 5)
DEFAULT_EXPRESSION = {0: 0, 1: 0, 2: 2, 3: 3, 4: 1, 5: 4}
CHOICE_TITLE = 'Make your choice!'
TIMEOUT_OPTION = 0                      # a timed choice's answer when time runs out: the first option shown
# Narration that the smartphone versions show as a notice (88): two-word achievement beats. Every notice in the 45
# paired twins has this shape ("good answer!", "handle approved!", "exhibit successful!"), and no line does.
NOTICE = re.compile(r"^\s*(good [a-z]+|[a-z]+ [a-z]+(ed|ful))!\s*$", re.IGNORECASE)
# Same arguments, same order (New Rules service -> SHS service).
SCRIPT_JUMP = 34                        # (script, entry): SHS 10
RENAME = {1: 22, 2: 25, 6: 27, 15: 54, 16: 55, 17: 46, 18: 47, 19: 64, 27: 6, 33: 9, 34: 10, 65: 10}
# Owned numbers and bits (owner, key, ...): the same calls as SHS's, but New Rules keeps data of its own in character
# keys 651-654 (h.java reads 651 as a text reference), which SHS reads as the dialogue theme (651). Those keys move up
# by PRIVATE_KEYS; every other key is shared (630 means the same in the smartphone versions).
PROPERTY = {20: 50, 21: 51, 22: 52, 23: 53}
OWN_KEYS, PRIVATE_KEYS = range(651, 655), 31000
# Presentation New Rules has and SHS doesn't (stage layout, UI tints, phone-keypad help, no-ops): the call is removed.
DROPPED = {10, 29, 36, 37, 38, 39, 44, 45, 46, 58, 59, 62, 64, 66}
# New Rules' build query (32): selector -> constant.
BUILD = {1: 1, 3: 8, 4: 3, 5: 4, 7: 0, 8: 1, 9: 2}     # the Java build answers 2 to selector 1 (keyboard_guards)
KEYBOARD_WINDOW = 60                    # keyboard_guards(): how far after a selector-1 query the text entry may be
# arena_code(): how far after a selector-1 query the call to the game may be. Most rounds ask "platform 1, or 32(4) is
# 1?" before calling the round's word game, else go on to the arena (2026-10-31): the arena call then sits 22-31 past
# the query, so the first window, 20, found 38 of the downloads' 104 guards: the other rounds played as timed choices
# with the arena on. 40 finds every guarded round in the 47 downloads, each added guard with that shape; 60 adds a
# spurious one.
ARENA_GUARD_WINDOW = 40


class TranslateError(ValueError):
    pass


@dataclass
class Episode:
    download_id: int
    title: str
    scripts: dict                       # resource -> KiwiProgram
    library: object = None              # a built-in story's minigame library (KiwiProgram), which it calls into
    library_entries: dict = None        # its library games by entry PC (LIBRARY_ENTRIES, DANCING_QUEEN_ENTRIES)
    script_offset: int = 0              # how far its scripts sit above SHS's first, 25001 (Dancing Queen's: 100)
    text_addresses: dict = None         # resource -> the addresses of its strings, where its data holds other words
                                        # that could read as text (read_lite's tables of string addresses)


def read_expd(data: bytes) -> Episode:
    """`u16` download ID, `u16` length + title, then the CSPUD archive (SCHEMA.md section 7)."""
    download_id, length = struct.unpack_from('>HH', data)
    title = data[4:4 + length].decode('cp1252')
    archive = ExpArchive(data[4 + length:])
    scripts = {rid: decode_program(archive.read(rid)) for rid in archive.entries
               if archive.read(rid)[:4] == b'kiwi'}
    return Episode(download_id, title, scripts)


@dataclass
class Report:
    calls: dict = field(default_factory=dict)       # (New Rules service, argc) -> count
    unmapped: dict = field(default_factory=dict)
    looks: int = 0
    twin_switches: int = 0                          # lines the twins' player switches went on (twin_switches)
    twin_unmatched: int = 0                         # twin switches whose line no New Rules line tells
    owner_named: int = 0                            # named lines the owner's 2026-11-18 rules changed (NAMED_VERSION)
    unknown_look_sites: int = 0
    unknown: Counter = field(default_factory=Counter)      # words casing left lowercase (the review list)
    notices: int = 0
    music: int = 0                                          # rendered tracks embedded
    protagonist: int = PLAYER                               # the primary speaker chosen (protagonist())
    word_games: int = 0                                     # minigame rounds played as SHS word games
    library_games: dict = field(default_factory=dict)       # a built-in story's library calls by game (LIBRARY_ENTRIES)
    arena_additions: dict = field(default_factory=dict)     # ARENA_ADDITIONS made to the downloads' arena games
    borrowed: int = 0                                       # lines given their full story's expression (King of Diss Lite)


def discover(episode, steps=200000, sexes=None):
    """Each script's look records (service 25: character, address) and character names (19: name -> the characters
    given it), found by running it with a stub host that answers 0. Records are read from the VM's memory, so looks
    built at run time count too. `sexes`, if given, is filled with character -> the look's sex word (1 male, 0
    female)."""
    looks, names = {}, {}
    for rid, program in episode.scripts.items():
        # New Rules' data starts zeroed (kiwi_rewrite.Rewriter zero_gap)
        vm = KiwiVM(replace(program, main_words=program.main_words + (0,) * program.gap_count, gap_count=0))
        for _ in range(4000):
            try:
                stop = vm.run(steps)
            except VMError:
                break               # the stub's answers can lead where the real game never goes: keep what was found
            if stop.kind != StopKind.YIELD:
                break
            if stop.yield_id == 25:
                character, address = stop.args
                record = tuple(vm.read_word(address + 2 + i) for i in range(34))    # property 636, then 33 slots
                looks.setdefault((rid, address), record)
                if sexes is not None:
                    sexes.setdefault(character, record[0])
            if stop.yield_id == 19 and len(stop.args) == 2 and 0 <= stop.args[1] < len(program.main_words):
                name = text_at(program, stop.args[1])
                if name:
                    names.setdefault(name, set()).add(stop.args[0])
            vm.resume(0)
    return looks, names


def used_scenes(episode, shown_elsewhere=()):
    """The (location, mode) pictures an episode can show. A location change (35) names both; a title card (30) shows
    its location in the current mode, any mode the episode sets, unless it is one of `shown_elsewhere` ((script, PC):
    the cards TITLE_CARD_BACKGROUNDS gives an SHS picture). A value computed at run time stands for all."""
    locations, modes = range(len(nr_art.LOCATIONS)), range(MODES)
    changes, cards = set(), set()
    for rid, program in episode.scripts.items():
        for instruction in program.instructions:
            if instruction.opcode != 0x1f or (instruction.operand >> 8) not in (30, 35):
                continue
            if (rid, instruction.pc) in shown_elsewhere:
                continue
            service, argc = instruction.operand >> 8, instruction.operand & 255
            if argc < (3 if service == 30 else 2):
                continue
            values = pushed_values(program, instruction.pc, argc)
            if service == 30:
                cards.update(locations if values[2] is None else [values[2]])
                continue
            mode, location = values[0], values[1]
            for m in (modes if mode is None else [mode if mode >= 0 else 0]):
                changes.update((l, m) for l in (locations if location is None else [location]))
    used_modes = {m for _, m in changes} | {0}
    return {(l, m) for l, m in changes | {(l, m) for l in cards for m in used_modes}
            if 0 <= l < len(nr_art.LOCATIONS) and 0 <= m < MODES}


def title_card_titles(program):
    """The addresses of the titles the program's title cards (30) and closing screen (28) show: a constant, or the
    format string of a formatted one ("%s morning.")."""
    titles = set()
    for i in program.instructions:
        if i.opcode == 0x1f and i.operand >> 8 in (28, 30) and i.operand & 255 >= 1:
            title = pushed_values(program, i.pc, i.operand & 255)[0]
            titles.add(title if title is not None else formatted_title(program, i.pc, i.operand & 255))
    return titles - {None}


# A menu that calls itself again as its last act (a tail call: save the return, jump, then only leave and return) leaves a frame
# each time, and New Rules' stack is 256 words: Train That Brain!'s "Keep up the brain training?" > Yes overflowed it after
# about 33 rounds (TRANSLATION_AUDITS.md §3; owner, 2026-11-18). There the call keeps the caller's return instead (LEAVE in
# place of SAVE_RETURN, one byte each), so the menu runs as a loop. (download id, script, pc of the SAVE_RETURN, the routine).
TAIL_CALL_LOOPS = ((23, 25001, 2358, 1984),)


def tail_call_loops(program, download_id, rid):
    """`program` with its TAIL_CALL_LOOPS made loops; a story whose code there isn't the tail call it should be is refused."""
    for number, script, pc, routine in TAIL_CALL_LOOPS:
        if (number, script) != (download_id, rid):
            continue
        ins = program.instructions
        after = ins[pc + 2]
        tail = after.pc + after.operand if after.opcode == 0x28 else after.pc
        if not (ins[pc].opcode == 0x42 and ins[pc + 1].opcode == 0x29 and ins[pc + 1].operand == routine
                and ins[routine].opcode == 0x48 and ins[tail].opcode == 0x22 and ins[tail + 1].opcode == 0x43):
            raise TranslateError(f'story {download_id}: no tail call to {routine} at {rid}:{pc}')
        program = replace(program, instructions=ins[:pc] + (replace(ins[pc], opcode=0x22),) + ins[pc + 1:])
    return program


def plain_options(program):
    """`program` with the emphasis backticks taken out of its choice options (11's list, 13's text): New Rules marks
    King of Diss's rhymes that way ("`phonics`."), and SHS's menu labels show a backtick as it is. The shorter string
    keeps its place, ended early."""
    words = list(program.main_words)
    for i in program.instructions:
        if i.opcode != 0x1f or i.operand >> 8 not in (11, 13):
            continue
        args = pushed_values(program, i.pc, i.operand & 255)
        address = args[1] if i.operand >> 8 == 11 and len(args) > 1 else args[0]
        text = text_at(replace(program, main_words=tuple(words)), address) if address is not None else None
        if not text or '`' not in text:
            continue
        data = text.replace('`', '').encode('latin-1') + b'\0'
        data += b'\0' * (len(data) % 2)
        for k in range(0, len(data), 2):
            words[address + k // 2] = data[k] << 8 | data[k + 1]
    return replace(program, main_words=tuple(words))


def text_at(program, address):
    out = bytearray()
    for w in program.main_words[address:address + 100]:
        for byte in (w >> 8, w & 255):
            if byte == 0:
                return out.decode('latin-1')
            out.append(byte)
    return None


def used_music(episode):
    """The music indices an episode can play (service 7 outside preload mode); every index if one is computed."""
    found = set()
    for program in episode.scripts.values():
        for instruction in program.instructions:
            if instruction.opcode != 0x1f or instruction.operand >> 8 != 7 or instruction.operand & 255 < 2:
                continue
            index, mode = pushed_values(program, instruction.pc, 2)
            if mode == MUSIC_PRELOAD:
                continue
            if index is None:
                return set(range(len(MUSIC_TRACKS)))
            if 0 <= index < len(MUSIC_TRACKS):
                found.add(index)
    return found


def protagonist(episode):
    """The character the story follows, for SHS's primary speaker (74), which New Rules has no notion of: the one with
    the most lines, a thought line (mode -2) counting THOUGHT_WEIGHT times. Each story follows its own character
    (Brendan, Matt, Howard...); on the 45 paired stories this picks the twin's primary speaker in 37. A story that
    switches perspective moves 74 at each choice the new character makes (chooser)."""
    score = speaker_scores(episode)
    return score.most_common(1)[0][0] if score else PLAYER


def speaker_scores(episode):
    """Lines per speaking character, a thought line counting THOUGHT_WEIGHT times."""
    score = Counter()
    for program in episode.scripts.values():
        for instruction in program.instructions:
            if instruction.opcode != 0x1f or instruction.operand >> 8 not in (40, 41, 42):
                continue
            service, argc = instruction.operand >> 8, instruction.operand & 255
            args = pushed_values(program, instruction.pc, argc)
            first = 2 if args[0] is not None and args[0] < 0 else 1
            index = first + (0 if service == 40 else 1)             # the speaking character after the text (and name)
            if index < argc and args[index] is not None and args[index] != NARRATOR:
                score[args[index]] += THOUGHT_WEIGHT if first == 2 and args[0] == -2 else 1
    return score


def chooser(title, names, scores):
    """The character a choice's title names ("kim", "$matt."): New Rules titles a choice with whoever makes it, so a
    story that switches perspective (Kim to Mallika) shows it here. None for a title that is the question itself."""
    if title is None:
        return None
    key = title.strip().rstrip('.!?:').strip().lower()
    # King of Diss Lite titles Josh's choices "josh", whose name is the `$josh` key (set from it by service 18).
    characters = names.get(key) or names.get('$' + key)
    return max(characters, key=lambda c: scores.get(c, 0)) if characters else None


def has_player(episode, names, scores):
    """Whether the story has a player character: someone who thinks (mode -2 lines), makes a choice titled with a
    name, types their name, or is handed over by the narrator. Train That Brain! has none: Spud and Dexter host a
    quiz, so its choices are the narrator's (gold, without a portrait) while Dexter keeps the player's side."""
    for program in episode.scripts.values():
        if announcements(program, names, scores):
            return True
        for i in program.instructions:
            if i.opcode != 0x1f:
                continue
            service, argc = i.operand >> 8, i.operand & 255
            if service == 49:
                return True
            if service == 40 and argc >= 3 and pushed_values(program, i.pc, argc)[0] == -2:
                return True
            if service in (11, 12):
                title = constant_text(program, None, i.pc, 1, argc)
                if title is not None and (title.startswith('$') or chooser(title, names, scores) is not None):
                    return True
    return False


def set_player(s, character):
    """Make `character` the player: SHS's primary speaker (74), remembered in PLAYER_KEY."""
    s.push(character); s.call(74, 1)
    s.push(PLAYER_KEY); s.push(character); s.call(54, 2)


def push_player(s):
    s.push(PLAYER_KEY); s.call(55, 1); s.push_result()


def music_resource(index):
    """The res_large.pud resource holding music index `index`'s MIDI."""
    return MUSIC_RESOURCE + index


def translate(episode: Episode, art: nr_art.Art, report=None, music=None, casing_dictionary=None, casing_exact=None,
              twin_games=(), casing_titles=(), hires_art=None, borrow_from=None, addon=None, arena=False,
              twin_programs=None):
    """The SHS `.exp` bytes for one New Rules episode. `addon`: the resource IDs the New Rules addon holds (its archive's
    entries), which the episode then leaves out and reads from the addon it declares; None to carry its own copies.
    `hires_art`: the X1i jar's parts, for the second, HD-sized
    portrait set (HIRES_PORTRAIT_OFFSET), if any. `music`: index -> rendered MP3 bytes (a callable), if any;
    `casing_dictionary`: casing.learn's dictionary, which restores capitals (else the text stays lowercase);
    `casing_exact`: the paired smartphone story's strings by lowercase text, whose casing wins where they match;
    `twin_games`: its word games' (good, bad) lists (pairs.twin_word_games), whose extra words fill out the rounds;
    `borrow_from`: the full story a retelling (King of Diss Lite) takes its lines' expressions and its voices' colours
    from (borrowed_presentation). `arena`: where the player has New Rules' minigame arena (SHS 70(ARENA_QUERY)), the
    minigames play there as New Rules wrote them, else as today: a built-in story's library calls enter the library's
    games (library_game), and a download's platform queries before an arena round answer 2 (arena_code).
    `twin_programs`: the smartphone twins' scripts (a list per twin), whose player switches the story takes
    (twin_switches, ROADMAP 4.16); without them the player is guessed (scene_players, announcements, choosers)."""
    report = report or Report()
    resources = {}
    sexes = {}
    looks, names = discover(episode, sexes=sexes)
    borrowed, borrowed_themes = borrowed_presentation(episode, borrow_from) if borrow_from is not None else ({}, {})
    report.borrowed = len(borrowed)
    primary = report.protagonist = protagonist(episode)
    scores = speaker_scores(episode)
    player = has_player(episode, names, scores)
    import casing
    if casing_dictionary is not None:
        episode = replace(episode, scripts={
            rid: replace(program, main_words=casing.recase_program(program, casing_dictionary, names,
                                                                   titles=[shown_title(episode.title), *casing_titles],
                                                                   unknown=report.unknown,
                                                                   exact=casing_exact,
                                                                   addresses=(episode.text_addresses or {}).get(rid),
                                                                   headlines=title_card_titles(program),
                                                                   fixes=True))
            for rid, program in episode.scripts.items()})
        keys = casing.unify_keys(episode.scripts, episode.text_addresses)
        episode = replace(episode, scripts={rid: replace(program, main_words=keys[rid])
                                            for rid, program in episode.scripts.items()})
    episode = replace(episode, scripts={rid: input_words(program) for rid, program in episode.scripts.items()})
    episode = replace(episode, scripts={rid: plain_options(program) for rid, program in episode.scripts.items()})
    episode = replace(episode, scripts={rid: tail_call_loops(program, episode.download_id, rid)
                                        for rid, program in episode.scripts.items()})
    banks, bank_of = {}, {}
    for (rid, address), record in sorted(looks.items()):
        slots = record[1:]
        if slots not in banks:
            base = PORTRAIT_BASE + 5 * len(banks)
            banks[slots] = base
            for i, picture in enumerate(art.portrait_bank(list(slots), BANK_EXPRESSIONS)):
                resources[base + i] = nr_art.png(picture)
            if hires_art is not None:
                pictures = hires_art.portrait_bank(list(slots), BANK_EXPRESSIONS, nr_art.HIRES_PORTRAIT_SCALE)
                for i, picture in enumerate(pictures):
                    resources[base + HIRES_PORTRAIT_OFFSET + i] = nr_art.png(picture)
        bank_of[rid, address] = banks[slots]
    report.looks = len(banks)
    extra_speakers = {}

    def extra_speaker(name):
        """(character, portrait bank, bubble theme) for EXTRA_LOOKS's speaker `name`, its bank rendered the first time."""
        if name not in extra_speakers:
            sex, slots = EXTRA_LOOKS[name]
            if slots not in banks:
                base = PORTRAIT_BASE + 5 * len(banks)
                banks[slots] = base
                for i, picture in enumerate(art.portrait_bank(list(slots), BANK_EXPRESSIONS)):
                    resources[base + i] = nr_art.png(picture)
                if hires_art is not None:
                    for i, picture in enumerate(hires_art.portrait_bank(list(slots), BANK_EXPRESSIONS,
                                                                        nr_art.HIRES_PORTRAIT_SCALE)):
                        resources[base + HIRES_PORTRAIT_OFFSET + i] = nr_art.png(picture)
            extra_speakers[name] = (EXTRA_SPEAKER + len(extra_speakers), banks[slots], 1 if sex == 1 else 2)
        return extra_speakers[name]
    shown_elsewhere = {(rid, pc) for (number, rid, pc) in TITLE_CARD_BACKGROUNDS if number == episode.download_id}
    held = set(addon or ())                     # resources the addon provides: not rendered here
    for location, mode in sorted(used_scenes(episode, shown_elsewhere)):
        if BACKGROUND_BASE + MODES * location + mode not in held:
            resources[BACKGROUND_BASE + MODES * location + mode] = nr_art.jpeg(art.background(location, mode))
    backdrop = art.backdrop() if FRAME_BACKDROP not in held else None
    if backdrop is not None:
        resources[FRAME_BACKDROP] = nr_art.png(backdrop)
    switches = None
    if twin_programs:
        switches, twin_start, report.twin_unmatched = twin_switches(
            twin_programs, episode, TWIN_SWITCH_SKIPS.get(episode.download_id, frozenset()))
        import casing
        for key, who in TWIN_SWITCH_LINES.get(episode.download_id, {}).items():
            for rid, program in episode.scripts.items():
                texts = dict(casing.strings(program))
                for i in program.instructions:
                    if i.opcode == 0x1f and i.operand >> 8 in SWITCH_LINE_SERVICES \
                            and any(line.startswith(key) for line in call_texts(program, i.pc, i.operand & 255,
                                                                                  texts)):
                        switches[rid, i.pc] = who
        report.twin_switches = len(switches)
        if not switches and report.twin_unmatched > 1:      # its twins switch, but none of their lines are here (the
            switches = None                                 # '11 Demos' excerpts): the guesses, as before
    for rid, program in sorted(episode.scripts.items()):
        rewriter = Rewriter(program, zero_gap=True)
        guards = keyboard_guards(program)
        arena_pcs, arena_guards = arena_code(program) if arena and episode.library is None else ((), ())
        if switches is None:
            players = scene_players(program, names, scores)
            handovers = announcements(program, names, scores, sexes)
        else:
            players = {'start': twin_start} if twin_start is not None and rid - episode.script_offset == 25001 else {}
            handovers = {}
        # Arena rounds are the downloads'; a built-in story's timed menus are its own (Dancing Queen's "choose a move!").
        rounds = word_games(program) if episode.library is None else {}
        quiet = game_transitions(program, set(rounds), {pc for pc, _, _ in library_calls(program)})
        for start, game in rounds.items():
            rewriter.replace_function(start, ('word_game', start), lambda s, game=game: word_game(s, program, game, twin_games, player))
            report.word_games += 1
        for pc, target in sorted(arena_calls(program).items()) if arena_pcs else ():
            rewriter.replace_call(pc, ('arena entry', target), 0, lambda s, target=target: arena_entry(s, target))
        for pc, entry, argc in library_calls(program):
            kind = (episode.library_entries or LIBRARY_ENTRIES).get(entry)
            if kind is None or episode.library is None:
                raise TranslateError(f'script {rid} calls library code at {entry}, which has no translation')
            index = report.library_games.get(kind, 0)
            report.library_games[kind] = index + 1
            # The face picker stays SHS's picker: the arena's portraits come with the addon's (not yet).
            own = entry if arena and kind != 'faces' else None
            rewriter.replace_call(pc, ('library', kind, index), argc,
                                  lambda s, kind=kind, index=index, own=own: library_game(
                                      s, kind, index, episode.library, player, music is not None, own))
        last_line = rewriter.words([-1])                       # the last line shown, for a choice's description
        for pc, service, argc in rewriter.calls():
            key = (service, argc)
            report.calls[key] = report.calls.get(key, 0) + 1
            handler = HANDLERS.get(service)
            if pc in arena_pcs and service in ARENA_SERVICES:
                rewriter.rename(pc, ARENA_SERVICES[service])
            elif service == SCRIPT_JUMP and episode.script_offset:
                script_jump(rewriter, pc, episode.script_offset)
            elif service in RENAME:
                rewriter.rename(pc, RENAME[service])
            elif service in DROPPED:
                rewriter.redirect(pc, 'drop', lambda s: s.result(0))
            elif handler is not None:
                who = (switches or {}).get((rid, pc))
                if who is not None:                         # the twin's switch, before this line
                    def redirect(at, key, build, who=who, plain=rewriter.redirect):
                        return plain(at, ('twin player', who, key), lambda s: (set_player(s, who), build(s)))
                    rewriter.redirect = redirect
                handler(rewriter, pc, argc, dict(last_line=last_line, rid=rid, bank_of=bank_of, report=report,
                                                 program=program, music=music, names=names, primary=primary,
                                                 service=service, keyboard_guards=guards, scores=scores,
                                                 arena_guards=arena_guards,
                                                 scene_players=players, announcements=handovers,
                                                 player=player, episode_id=episode.download_id, sexes=sexes,
                                                 quiet_transitions=quiet, borrowed=borrowed,
                                                 borrowed_themes=borrowed_themes, extra_speaker=extra_speaker,
                                                 paired=switches is not None))
                if who is not None:
                    del rewriter.redirect                   # the instance's wrapper: back to Rewriter.redirect
            elif service not in ARENA_SERVICES:
                # (as every other translator does: it once went on with an answer of 0, and a line of the log; audit TRN-6)
                raise TranslateError(f'script {rid} at {pc}: no translation for service {service} ({argc} arguments)')
            else:                                           # the arena's, built without it: its rounds are word games
                report.unmapped[key] = report.unmapped.get(key, 0) + 1
                rewriter.redirect(pc, ('unmapped', service), lambda s: s.result(0))
        if arena_pcs:
            for name, _ in arena_additions(rewriter, program, arena_pcs, music is not None):
                report.arena_additions[name] = report.arena_additions.get(name, 0) + 1
        if rid - episode.script_offset == 25001:
            card = ADDED_TITLE_CARDS.get(episode.download_id)
            rewriter.prologue(lambda s: (s.push(NARRATOR), s.call(75, 1), set_player(s, players.get('start', primary)),
                                         s.push(NARRATOR), s.text(''), s.call(64, 2),
                                         s.push(NARRATOR), s.push(-1), s.call(72, 2),
                                         *((s.text(card[0]), s.text(card[1]), s.push(card[2]), s.push(0), s.call(8, 4))
                                           if card else ())))
        elif 'start' in players:
            rewriter.prologue(lambda s: set_player(s, players['start']))
        resources[rid - episode.script_offset] = rewriter.finish().to_bytes()
    if music is not None:
        # with New Rules' right and wrong jingles always: the speed disses (speed_diss) and the word games (71, shs
        # profile TRANSLATED_WORD_GAME_SOUNDS) play them
        tracks = used_music(episode) | {RIGHT_TRACK, WRONG_TRACK}
        for index in sorted(tracks):
            if MUSIC_BASE + index not in held:
                resources[MUSIC_BASE + index] = music(index)
        report.music = len(tracks)
    if addon is not None:
        resources[ADDON_RECORD] = requires_bytes([(ADDON_ID, STORIES_NEED)])
    looped = any(number == episode.download_id for number, *_ in TAIL_CALL_LOOPS)
    edited = any(new.encode('latin-1') in struct.pack(f'>{len(program.main_words)}H', *program.main_words)
                 for program in episode.scripts.values() for _, new in INPUT_EDITS)
    quoted = any(re.search(r'[A-Za-z][\x18\x19][a-z]', text) for program in episode.scripts.values()
                 for _, text in casing.strings(program))
    resources[VERSION_RECORD] = version_bytes(story_version(edited, report.owner_named or looped, quoted))
    # The tag tells the importer this is a New Rules story, which the picker never hides as its smartphone version.
    resources[1] = Metadata(PACK_ID, episode.download_id, (shown_title(episode.title) + TITLE_SUFFIX,) * 5).to_bytes()
    return encode_exp(resources), report


# Lines that told the phone's keys, in this player's words: the input token, filled as each shows (addon_help.story; ROADMAP
# 3.72 stage 4, the owner's decision 1: always, not a Story Corrections fix). The arena's "Press OK to start" bubble; Sequences'
# keys 1 to 6 (the line the translator's phone type shows: an item on the ring is tapped, clicked or picked with the D-pad,
# and a keyboard's 1-6 still work); Hector's Guide's name entry (the typed-answer field). Each is no longer than the line it
# replaces, so it's written in place. The other phone types' Sequences lines are never shown, and the vault keypad in The
# Prince Plot is the story's.
INPUT_EDITS = (
    ('Press OK to start', '$[Tap] to start'),
    ('Use the number keys 1 to 6 to select the items in the sequences shown up top.',
     '$[Tap|Click|Pick] the items on the ring to match the sequences up top.'),
    ('Use the number pad to type out a name. Press the back key to erase letters.', 'Type out a name.'),
)


def input_words(program):
    """A program with INPUT_EDITS made in place (a string's edit padded with NULs to its length)."""
    import casing
    words = list(program.main_words)
    data = bytearray(struct.pack(f'>{len(words)}H', *words))
    changed = False
    for address, text in casing.strings(program):
        edited = text
        for old, new in INPUT_EDITS:
            edited = edited.replace(old, new)
        if edited != text:
            raw = edited.encode('latin-1')
            data[address * 2:address * 2 + len(text)] = raw + b'\0' * (len(text) - len(raw))
            changed = True
    return replace(program, main_words=struct.unpack(f'>{len(words)}H', bytes(data))) if changed else program


def build_addon(art, music=None, library=None, arena_source=None, title_look=None):
    """The New Rules addon's `.exp` bytes: every location's background in every mode, the frame backdrop and, with
    `music` (index -> MP3 bytes), every music track, at the IDs the translations use; with `library` (New Rules'
    minigame library, a KiwiProgram) its translation (translate_library) at LIBRARY, which the runtime runs beside
    every story declaring the addon; with `arena_source` (the X1i jar's resources) the arena's skin (ARENA_SKIN,
    nr_arena_art.build_skin), which the player draws the arena from; with `title_look` (title_looks.nr_look's
    resources) the HD main menu's Title Screen Look (revision 4)."""
    resources = dict(title_look or {})
    if library is not None:
        resources[LIBRARY] = translate_library(library, music=music is not None).to_bytes()
    if arena_source is not None:
        import nr_arena_art
        # The arena stands on the dialogue screens' frame (owner, 2026-10-30), without the scene frame's bars.
        for name, data in nr_arena_art.build_skin(arena_source, backdrop=art.backdrop(bars=False)).items():
            resources[ARENA_SKIN[name]] = data
    for location in range(len(nr_art.LOCATIONS)):
        for mode in range(MODES):
            resources[BACKGROUND_BASE + MODES * location + mode] = nr_art.jpeg(art.background(location, mode))
    backdrop = art.backdrop()
    if backdrop is not None:
        resources[FRAME_BACKDROP] = nr_art.png(backdrop)
    if music is not None:
        for index in range(len(MUSIC_TRACKS)):
            resources[MUSIC_BASE + index] = music(index)
    import addon_icons
    addon_icons.add_icons(resources, ADDON_ID)              # rev 6: the game chooser's icon
    from addon_help_pages import help_resources_here
    resources.update(help_resources_here(['nr']))
    from addon_choice_marks import marks_resources_here        # (ROADMAP 3.44: the answer marks)
    resources.update(marks_resources_here('shsnr'))
    resources[ADDON_RECORD] = provides_bytes(ADDON_ID, ADDON_TITLE, ADDON_REVISION)
    resources[1] = Metadata(PACK_ID, ADDON_EPISODE, (ADDON_TITLE + ' (addon)',) * 5).to_bytes()
    return encode_exp(resources)


# -- shims ---------------------------------------------------------------------------------------------------------
def borrowed_expression(context, pc):
    """The SHS expression for the line at `pc` that its full story gives it (context 'borrowed', see
    borrowed_presentation), or None."""
    value = context.get('borrowed', {}).get((context.get('rid'), pc))
    return None if value is None else EXPRESSION.get(value, -1)


def remember_line(s, i, context):
    """Store argument i (a text reference) as the last line shown."""
    s.push(context['last_line']); s.arg(i); s.emit(0x3e); s.emit(0x15)


def dialogue(rewriter, pc, argc, context):
    """40: ([mode], text, char[, expression]), the mode present when the first word is negative (f.java); -2 and -3 are
    SHS's thought and emphasis prefixes too, another box mode (-5) is dropped. Expression 0 means the character's
    default. The scripts push the mode as a constant; a four-word call's computed mode is tested when it runs. A thought
    stays its thinker's: it shows on the player's side only when the player thinks it (Mrs. Faulkner's don't). A line
    without an expression word takes one borrowed from its full story (borrowed_presentation), if any."""
    mode = pushed_values(context['program'], pc, argc)[0]
    borrowed = borrowed_expression(context, pc)
    if argc == 3 and mode is not None and mode < 0:
        prefix = mode if mode in (-2, -3) else None

        def build_mode(s):
            remember_line(s, 2, context)
            if prefix is not None:
                s.push(prefix)
            s.arg(2); s.arg(3)
            if borrowed is not None:
                s.push(borrowed)
            s.call(13, 2 + (prefix is not None) + (borrowed is not None))
        rewriter.redirect(pc, ('dialogue', 'mode', prefix, borrowed), build_mode)
        return
    if argc == 2 and borrowed is not None:
        def build_borrowed(s):
            remember_line(s, 1, context)
            s.arg(1); s.arg(2); s.push(borrowed); s.call(13, 3)
        rewriter.redirect(pc, ('dialogue', 40, borrowed), build_borrowed)
        return

    def build(s):
        if argc == 4:
            # SHS 13 understands the -2/-3 prefixes; another box mode is dropped.
            mode_kept = s.label()
            remember_line(s, 2, context)
            s.arg(1); s.push(-2); s.emit(0x0a); s.arg(1); s.push(-3); s.emit(0x0a); s.emit(0x11)
            s.jump_if_nonzero(mode_kept)
            s.arg(2); s.arg(3); s.select(4, EXPRESSION, -1); s.call(13, 3)
            done = s.label(); s.jump(done)
            s.label(mode_kept)
            s.arg(1); s.arg(2); s.arg(3); s.select(4, EXPRESSION, -1); s.call(13, 4)
            s.label(done)
            return
        remember_line(s, 1, context)
        s.arg(1); s.arg(2)
        if argc == 3:
            s.select(3, EXPRESSION, -1)
        s.call(13, argc)
    rewriter.redirect(pc, ('dialogue', 40), build)


# A line two characters (or more) say together ("both", "andy and laura"): the second's ID + 1 and expression go in
# these SHS global numbers for the line, and the runtime shows the gray box with a portrait on each side and the name
# centered (shs/profile.py TRANSLATED_DUETS, owner 2026-10-24). An app without it shows the first speaker alone.
DUET_KEYS = (31310, 31311)
# A named line without a portrait (SHS 15) takes the colour New Rules gives its bubble: the SHS global number the
# translator sets around the line (1 blue, 2 pink, 3 gray), read by the runtime (shs/profile.py
# TRANSLATED_NARRATION_THEMES, owner 2026-10-25). An app without it shows the yellow named-line box.
NARRATION_KEY = 31312
NAME_WORDS = 32                        # named_dialogue: a character's own name kept while another is shown (63 bytes)
# Names a line is spoken under that are no one on stage: objects, sounds, unseen voices and anonymous crowds. New Rules'
# 42 lists who is on stage, not who speaks, so "radio" lists Spike, standing by it, and "boom box" Taylor; these stay
# named lines without a portrait (SHS 15), as the smartphone versions show their loudspeaker, voice, crowd and engine
# lines. Every other name (149 across the set: "girl", "boy", "announcer", "kay and kel") is a person, animal or
# group on stage. Owner, 2026-10-24.
UNSEEN_SPEAKERS = frozenset((
    'arcade game', 'arcade machine', 'bike', 'boom box', 'doorbell', 'engine', 'horn', 'inexplicable noise!', 'loudspeaker',
    'music', 'mysterious noise', 'pants', 'phone', 'radio', 'snow machine', 'speaker', 'stereo', 'telephone', 'tv',
    'voicemail', 'wind', 'wipers', 'voice', 'mysterious voice', 'muffled voice', 'newswoman', 'crowd', 'audience',
    'all the guys in the crowd', 'centerscore high students', 'race groupies'))


# The owner's colours for named lines without a portrait (2026-11-18, TRANSLATION_AUDITS.md §4), over New Rules' own (its
# bubble takes whoever is listed on stage: the radio Spike's blue): things gray, crowds and mixed groups yellow (0), a group
# of one sex its colour (from who's listed, as before), voices by who speaks them (VOICE_LINES, else gray).
GRAY, BLUE_THEME, PINK_THEME, YELLOW = 3, 1, 2, 0
OBJECT_SPEAKERS = frozenset((
    'arcade game', 'arcade machine', 'bike', 'boom box', 'doorbell', 'engine', 'horn', 'inexplicable noise!', 'music',
    'mysterious noise', 'pants', 'phone', 'radio', 'snow machine', 'speaker', 'stereo', 'telephone', 'tv', 'voicemail',
    'wind', 'wipers'))
CROWD_SPEAKERS = frozenset(('crowd', 'audience', 'centerscore high students', 'race groupies', 'cheerleaders'))
VOICE_SPEAKERS = frozenset(('voice', 'mysterious voice', 'muffled voice'))
VOICE_LINES = {                             # a voice's line -> its speaker's colour, read from the lines around it
    'Ooooooooooooooohhh!!': BLUE_THEME,                                       # 28: Skazz, dressed as a ghost
    "The question isn't 'where you are'... The question is 'when'...": BLUE_THEME,
    'Yes. That would be Kim...': BLUE_THEME,                                  # 41: Tom Prince
    'Out of the way, losers! Who\'s in charge here?': BLUE_THEME,              # 15: Alexei
    'So this is `your` house, huh?': BLUE_THEME,                              # 15: Officer Monte
    "Hey! What's going on around here?": BLUE_THEME,                          # 23: Moondog
}
# Speakers given a portrait their episode's cast doesn't have (owner, 2026-11-18; the portrait catalogue's looks): name ->
# (sex as property 636 has it, the look's 33 slots). They speak as a character of their own (EXTRA_SPEAKER).
EXTRA_LOOKS = {
    'loudspeaker': (1, (9, 0, -1, 6, 5, -1, -1, -1, -1, -1, -1703, -1, -3301, -1606, -3804, -3706, -3910, -1214, -1217, -1113,
                        -1115, -1114, -1113, -1115, -3602, -3605, -3606, -3601, -3603, -1, -1, -1, -1)),       # sports announcer
    'newswoman': (0, (13, 1, 0, 1, -1, 2, -1, -1, -1, -1, -1709, -1, -3302, -1, -3802, -3703, -3904, -1202, -1302, -1113,
                      -1115, -1114, -1115, -1115, -3502, -3505, -3501, -3501, -3503, -1, -1, -1, -1)),           # the clerk
    "ryan's mom": (0, (13, -1, 1, 0, -1, 0, -1, -1, -1, -1, -2901, -1, -3302, -1601, -3806, -3702, -3907, -1204, -1, -1113,
                       -1113, -1114, -1113, -1115, -3502, -3504, -3501, -3503, -3506, -1401, -1, -1, -1)),      # King of Diss's
}
EXTRA_SPEAKER = 90                      # the characters EXTRA_LOOKS's speakers speak as (90, 91...: past any cast)


def named_theme(name, text, listed, sexes):
    """The owner's colour for a named line without a portrait (OBJECT_, CROWD_, VOICE_SPEAKERS), or None to keep New Rules'."""
    lowered = (name or '').lower()
    if lowered in OBJECT_SPEAKERS:
        return GRAY
    if lowered in CROWD_SPEAKERS:
        return YELLOW
    if lowered in VOICE_SPEAKERS:
        return VOICE_LINES.get(text or '', GRAY)
    return None


def shown_name(name):
    """A name as the plate shows it: never all capitals ("CROWD" -> "Crowd"; owner, 2026-11-18), but a short one is an
    abbreviation and stays (TV)."""
    return name[:1] + name[1:].lower() if name and name.isupper() and len(name) > 2 else name


def named_dialogue(rewriter, pc, argc, context):
    """41: ([mode], name, text, char[, expression]) and 42: ([mode], name, text, char, expression, ...): a line under
    a given name with the listed characters' portraits (f.java a(boolean, byte, int, boolean)). An empty name, or one
    character's own name, is that character speaking: SHS 13 with the portrait. Any other name ("girl", "boy",
    "announcer", "kay and kel") is shown on the plate over the first listed character's portrait and bubble (owner,
    2026-10-24; the smartphone versions give 165 of the 182 such lines a portrait): the character's name is kept (61),
    set to the line's (64) for SHS 13, then put back. A second listed character is the line's partner (DUET_KEYS);
    a third makes it a group, shown named without portraits. A line with no character, or spoken by no one on stage
    (UNSEEN_SPEAKERS: "radio", "crowd"), is SHS 15, named and without a portrait, in the colour New Rules gives its
    bubble (bubble_theme). So is a known character speaking off stage over whoever is listed (King of Diss's "ryan"
    telling his story over Chris), in that character's own colour (owner, 2026-10-25). Two speakers sit in the order
    the name gives them ("andy and laura": Andy on the left): the left one is SHS's primary speaker (74) for the line."""
    program = context['program']
    args = pushed_values(program, pc, argc)
    first = 2 if args[0] is not None and args[0] < 0 else 1
    name = constant_text(program, rewriter, pc, first, argc)
    character = args[first + 1] if argc > first + 1 else None
    words = argc - first - 1                                 # character (and expression) words after the text
    names, sexes = context['names'], context.get('sexes', {})
    own = words in (1, 2) and character is not None and (
        name == '' or name is not None and character in names.get(name.lower(), ()))
    prefix = args[0] if first == 2 and args[0] in (-2, -3) else None
    listed = [args[first + 1 + 2 * k] for k in range(max(1, words // 2))] if words >= 1 else []
    # Three or more listed speakers ("kim, linda, and dinah", "all") are a named line without portraits too (owner,
    # 2026-10-25: two portraits would pick two of them).
    unseen = words < 1 or words >= 6 or name is not None and name.lower() in UNSEEN_SPEAKERS
    off_stage = (not unseen and not own and words in (1, 2) and character is not None and bool(name)
                 and name.lower() in names)
    theme = (bubble_theme(sorted(names[name.lower()]), sexes, every=False) if off_stage
             else bubble_theme(listed, sexes) if unseen else 0)
    if unseen and (context.get('rid'), pc) in context.get('borrowed_themes', {}):
        theme = context['borrowed_themes'][context['rid'], pc]      # King of Diss Lite: the full story's colour
    text = constant_text(program, rewriter, pc, first + 1, argc)
    owner_theme = named_theme(name, text, listed, sexes) if unseen else None
    changed = owner_theme is not None and owner_theme != theme
    if owner_theme is not None:
        theme = owner_theme
    # Off stage, a character of the cast speaks with their own portrait (owner, 2026-11-18: New Rules showed none); a name the
    # cast lacks but EXTRA_LOOKS has speaks as a character of its own with that look.
    speaker_as = min(names[name.lower()]) if off_stage else None
    extra = None
    if name is not None and name.lower() in EXTRA_LOOKS and (unseen or not own) and name.lower() not in names:
        extra = context['extra_speaker'](name.lower())
    borrowed = borrowed_expression(context, pc) if words in (1, 2) else None
    partner_left = words in (4, 5) and name_order(name, args[first + 1], args[first + 3], names)
    plate = shown_name(name) if name and shown_name(name) != name else None
    if changed or speaker_as is not None or extra is not None or plate is not None:
        context['report'].owner_named += 1

    def build(s):
        remember_line(s, first + 1, context)
        if extra is not None:                               # (character, bank, theme): a speaker the cast lacks
            character, bank, colour = extra
            s.push(character); s.push(THEME); s.push(colour); s.call(52, 3)
            s.push(character); s.push(NO_BADGE); s.push(1); s.call(52, 3)
            s.push(character); s.push(bank); s.call(72, 2)
            s.push(character); s.arg(first); s.call(64, 2)
            s.arg(first + 1); s.push(character); s.call(13, 2)
            return
        if speaker_as is not None:
            s.arg(first + 1); s.push(speaker_as)
            if borrowed is not None:
                s.push(borrowed)
            elif words >= 2:
                s.select(first + 3, EXPRESSION, -1)
            s.call(13, 2 + (borrowed is not None or words >= 2))
            return
        if unseen or off_stage:
            if theme:
                s.push(NARRATION_KEY); s.push(theme); s.call(54, 2)
            if plate is not None:
                s.text(plate)
            else:
                s.arg(first)
            s.arg(first + 1); s.call(15, 2)
            if theme:
                s.push(NARRATION_KEY); s.push(0); s.call(54, 2)
            return
        if words >= 4:                                      # the first-named speaker on the left
            s.arg(first + 4 if partner_left else first + 2); s.call(74, 1)
        if not own:
            kept = s.rewriter.words([0] * NAME_WORDS)
            s.arg(first + 2); s.push(kept); s.call(61, 2)
            s.arg(first + 2); s.arg(first); s.call(64, 2)
        if words >= 4:                                      # a second speaker: DUET_KEYS, read by the runtime
            s.push(DUET_KEYS[0]); s.arg(first + 4); s.push(1); s.emit(0x50); s.call(54, 2)
            s.push(DUET_KEYS[1]); s.select(first + 5, EXPRESSION, 0); s.call(54, 2)
        if prefix is not None:
            s.push(prefix)
        s.arg(first + 1); s.arg(first + 2)
        if borrowed is not None:
            s.push(borrowed)
        elif words >= 2:
            s.select(first + 3, EXPRESSION, -1)
        s.call(13, (prefix is not None) + 1 + max(min(words, 2), 2 if borrowed is not None else 0))
        if words >= 4:
            s.push(DUET_KEYS[0]); s.push(0); s.call(54, 2)
            push_player(s); s.call(74, 1)                   # the player is the primary speaker again
        if not own:
            s.arg(first + 2); s.push(kept); s.call(64, 2)
    rewriter.redirect(pc, ('named', own, unseen or off_stage, theme, partner_left, prefix, first,
                           min(words, 2) if own else words, borrowed, speaker_as, extra, plate), build)


def bubble_theme(characters, sexes, every=True):
    """The SHS theme for New Rules' bubble colour (h.java d): one listed character's own colour, or the colour all the
    listed ones share; with none listed, or different colours, New Rules shows its default yellow banner, SHS's own
    named-line box (0; owner, 2026-10-26: King of Diss's "Crowd: Ouch!" is yellow). A character's colour (New Rules'
    651) follows its look's sex word: 1 blue, 0 pink, and the offscreen group (-1) gray, the TV's and phone's. With
    `every` false, the colour any of `characters` has (one person under several IDs). 0 when a character is unknown."""
    themes = {({1: 1, 0: 2, -1: 3}.get(sexes.get(c)) if c is not None else None) for c in characters}
    if not characters or None in themes:
        return 0
    if not every:
        return min(themes)
    return themes.pop() if len(themes) == 1 else 0


def name_order(name, main, partner, names):
    """Whether a two-speaker line's name gives `partner` before `main` ("andy and laura" with Laura listed first),
    by where each one's names appear in it; False when the name does not tell."""
    if not name or main is None or partner is None:
        return False
    title = name.lower()

    def place(character):
        found = [title.find(alias) for alias, ids in names.items() if character in ids and alias and alias in title]
        return min(found) if found else None

    first, second = place(main), place(partner)
    return first is not None and second is not None and second < first


def narration(rewriter, pc, argc, context):
    """43: (text), spoken by no one. An achievement beat ("handle approved!", "good answer!", NOTICE) is shown by the
    smartphone versions as a notice over the next line (88) rather than a line of its own. A line handing the player a
    character ("play as her...", announcements) makes that character the player as it is shown."""
    text = constant_text(context['program'], rewriter, pc, 1, argc)
    if text is not None and NOTICE.match(text):
        context['report'].notices += 1
        rewriter.redirect(pc, 'notice', lambda s: (s.arg(1), s.call(88, 1)))
        return
    who = context.get('announcements', {}).get(pc)

    def build(s):
        if who is not None:
            set_player(s, who)
        remember_line(s, 1, context)
        s.arg(1); s.push(NARRATOR); s.call(13, 2)
    rewriter.redirect(pc, ('narration', who), build)


def padded_limit(s, i):
    """Push argument i, a time limit in ms, padded by 30% as New Rules does (h.java: t + t * 30 / 100, in 32 bits; here
    t + t / 10 * 3, which KiWi's 16-bit words hold, the same for the downloads' whole hundreds); -1 stays -1."""
    s.arg(i); s.arg(i); s.push(10); s.emit(0x53); s.push(3); s.emit(0x52); s.emit(0x50)


def choice(rewriter, pc, argc, context):
    """11: (title, `a|b|c`, cursor interval ms, time limit ms), both -1 in every download (h.java a(String, String,
    int, int); see begin_choice). The paired smartphone stories show "Make your choice!" over the player's portrait,
    and the question underneath: New Rules' title when it is the question, else (it names the chooser, "kim" or
    `$matt.`) the last line shown, with the chooser made the player (set_player)."""
    title = constant_text(context['program'], rewriter, pc, 1, argc)
    who = chooser(title, context['names'], context['scores'])
    names_speaker = who is not None or title is not None and title.startswith('$')

    def build(s):
        if who is not None and not context.get('paired'):
            set_player(s, who)
        s.text(CHOICE_TITLE); s.arg(2)
        if names_speaker:
            s.emit(0x40, context['last_line'])
        else:
            s.arg(1)
        padded_limit(s, 4)
        s.push(TIMEOUT_OPTION)
        s.push(who if who is not None and not context.get('paired') else -2 if context.get('player', True) else NARRATOR)
        s.push(-1); s.push(1)
        s.call(1, 8)
    rewriter.redirect(pc, ('choice', names_speaker, who, context.get('player', True)), build)


def begin_choice(rewriter, pc, argc, context):
    """12: (title, cursor interval ms, time limit ms) -> SHS 2: (title, description, timer, timeout answer, character,
    portrait mode). Both times are padded by 30%. With an interval, New Rules' highlight jumps to a random option at
    every tick and the limit picks whatever it rests on (the minigame rounds: 600 and 3000, h.java); SHS has no jumping
    cursor, so the choice keeps its limit and times out to the first option shown, a random one after the shuffle.
    The title and chooser work as in choice()."""
    title = constant_text(context['program'], rewriter, pc, 1, argc)
    who = chooser(title, context['names'], context['scores'])
    names_speaker = who is not None or title is not None and title.startswith('$')

    def build(s):
        if who is not None and not context.get('paired'):
            set_player(s, who)
        s.text(CHOICE_TITLE)
        if names_speaker:
            s.emit(0x40, context['last_line'])
        else:
            s.arg(1)
        padded_limit(s, 3)
        s.push(TIMEOUT_OPTION)
        if who is None and not context.get('player', True):
            s.push(NARRATOR)                                # no player: the narrator's choice
        elif who is None or context.get('paired'):
            push_player(s)
        else:
            s.push(who)
        s.push(1)
        s.call(2, 6)
    rewriter.redirect(pc, ('begin_choice', names_speaker, who, context.get('player', True)), build)


def add_option(rewriter, pc, argc, context):
    """13: (text, value, enabled, is-timeout-default) -> SHS 3: (text, value, enabled)."""
    rewriter.redirect(pc, 'add_option', lambda s: (s.arg(1), s.arg(2), s.arg(3), s.call(3, 3)))


def show_choice(rewriter, pc, argc, context):
    rewriter.rename(pc, 4)


def text_entry(rewriter, pc, argc, context):
    """49: ([negative mode], title, prompt, default, type, max length, ...): SHS's text input (17). Both return the
    answer's string handle in R (f.java case 24, and the `$KEY` store that follows it in the scripts)."""
    mode = pushed_values(context['program'], pc, argc)[0]
    first = 2 if mode is not None and mode < 0 else 1

    def build(s):
        s.arg(first); s.arg(first + 1); s.arg(first + 2); s.call(17, 3)
    rewriter.redirect(pc, ('text_entry', first), build)


def title_card(rewriter, pc, argc, context):
    """30: (title, subtitle, location, flag) -> SHS 8 with the SHS picture chosen for this card
    (TITLE_CARD_BACKGROUNDS), else the location's own picture (-1 = none)."""
    picture = TITLE_CARD_BACKGROUNDS.get((context['episode_id'], context['rid'], pc))

    def build(s):
        s.arg(1); s.arg(2)
        if isinstance(picture, int):
            s.push(picture)
        elif picture is not None:                           # by the time of day; another mode takes the first
            s.push(MODE_KEY); s.call(55, 1)
            done = s.label()
            for mode, chosen in picture.items():
                other = s.label()
                s.push_result(); s.push(mode); s.emit(0x0a); s.jump_if_zero(other)
                s.push(chosen); s.jump(done)
                s.label(other)
            s.push(next(iter(picture.values())))
            s.label(done)
        else:
            background(s, 3)
        s.arg(4); s.call(8, 4)
    rewriter.redirect(pc, ('title_card', repr(picture)), build)


def background(s, i):
    """Push the background ID of location argument i in the current mode (MODE_KEY): BACKGROUND_BASE + MODES *
    location + mode, or -1 (keep) when the location is negative."""
    keep, done = s.label(), s.label()
    s.arg(i); s.push(0); s.emit(0x0e); s.jump_if_nonzero(keep)
    s.arg(i); s.push(MODES); s.emit(0x52); s.push(BACKGROUND_BASE); s.emit(0x50)
    s.push(MODE_KEY); s.call(55, 1); s.push_result(); s.emit(0x50); s.jump(done)
    s.label(keep); s.push(-1)
    s.label(done)


def scene_players(program, names, scores):
    """Who the player is in each scene: {location change (35) pc, or 'start': character}. A scene's player is the first
    one it shows in program order, by a choice titled with a name (chooser), before the next location change. A thought
    line is no sign: other characters think too (King of Diss's Mrs. Faulkner). Switching there, as the smartphone versions do (74 at the new character's scene), rather than
    at that first sign, keeps the scene's earlier lines on the right side."""
    signals, scenes = [], []
    for i in program.instructions:
        if i.opcode != 0x1f:
            continue
        service, argc = i.operand >> 8, i.operand & 255
        if service == 35:
            scenes.append(i.pc)
        elif service in (11, 12):
            who = chooser(constant_text(program, None, i.pc, 1, argc), names, scores)
            if who is not None:
                signals.append((i.pc, who))
    found = {}
    for start, end in zip(['start'] + scenes, scenes + [len(program.instructions)]):
        first = next((who for pc, who in signals if (start == 'start' or pc > start) and pc < end), None)
        if first is not None:
            found[start] = first
    return found


def announcements(program, names, scores, sexes=None):
    """{narration (43) pc: character} where the narrator hands the player a character: "play as dinah and find out!",
    "we'll let you play as her...", "help spike... we'll put you in his shoes!", "let's slip into mallika's brain".
    A pronoun is the character of its sex (`sexes`, from the looks) named in that line or in the narration just
    before it (ANNOUNCEMENT_CONTEXT lines),
    else the next choice titled with a name or thought line (scene_players' signs)."""
    narration, signals = [], []
    for i in program.instructions:
        if i.opcode != 0x1f:
            continue
        service, argc = i.operand >> 8, i.operand & 255
        if service == 43:
            text = constant_text(program, None, i.pc, 1, argc)
            if text is not None:
                narration.append((i.pc, text.lower()))
        elif service in (11, 12):
            who = chooser(constant_text(program, None, i.pc, 1, argc), names, scores)
            if who is not None:
                signals.append((i.pc, who))
        elif service == 40 and argc >= 3:
            args = pushed_values(program, i.pc, argc)
            if args[0] == -2 and args[2] is not None:
                signals.append((i.pc, args[2]))

    def named(text, sex):
        """The first character the text names, of the pronoun's sex if known ("howard rushes into the parking lot...
        where dinah is waiting. play as her")."""
        found = sorted((m.start(), name) for name in names for m in re.finditer(r'\b' + re.escape(name) + r'\b', text)
                       if not name.startswith('$'))
        for _, name in found:
            who = chooser(name, names, scores)
            if sex is None or (sexes or {}).get(who, sex) == sex:
                return who
        return None

    result = {}
    for index, (pc, text) in enumerate(narration):
        match = ANNOUNCEMENT.search(text)
        if match is None or ' both ' in text:
            continue
        named_as = match.group('who') or match.group('brain')
        who = chooser(named_as, names, scores) if named_as else None
        if who is None and named_as and ' ' in named_as:
            who = chooser(named_as.split()[0], names, scores)
        if who is None and named_as:
            continue                                    # "play as next", "play as a good-natured guy": no one named
        pronoun = re.search(r'\b(her|him|his)\b', match.group())
        sex = {'her': 0, 'him': 1, 'his': 1}[pronoun.group(1)] if pronoun else None
        if who is None:
            for _, earlier in [(pc, text[:match.start()])] + narration[max(0, index - ANNOUNCEMENT_CONTEXT):index][::-1]:
                who = named(earlier, sex)
                if who is not None:
                    break
        if who is None:
            who = next((w for signal, w in signals if signal > pc), None)
        if who is not None:
            result[pc] = who
    return result


# ROADMAP 4.16 (owner, 2026-12-11): a story with a smartphone twin makes the player who the twin does, where the twin
# does: each of the twin's switches (74 with a constant) goes on the New Rules line telling the same text as the twin's
# next line after it, in place of the guesses (scene_players, announcements, choosers), which stay for stories with no
# twin. The two number their casts alike (Brendan 0, Spike 1, Howard 2...). TWIN_SWITCH_SKIPS are the twins' own wrong
# switches, left out (the smartphone stories get them with ROADMAP 3.61's corrective layer): download -> the normalized
# text of the twin line the switch comes before. Best Party Ever: the twin makes Spike the player as he walks in on the
# Truth or Dare, but both of that scene's choices are Brendan's, so Brendan stays until the scene changes (owner).
TWIN_SWITCH_SKIPS = {16: frozenset(('what s his problem',))}
# Switches the twins make that no reading of their code places: download -> {how the normalized line starts: the
# character it makes the player}. Quest Rewards re-enters its own script after a choice and picks the scene from a
# saved number, so its switches to Brendizzle after Brendan's "(I should...)" (the riddle: consult Hanid Smythe, hear
# it again or stall) and "(What should I do? Should I...)" (come clean or fight) land on whichever answer comes next.
TWIN_SWITCH_LINES = {28: {'i d just like a moment to consult with my associate here': 1,
                          'well it s just that you see': 1,
                          'i ve got a small piece of fluff in my ear': 1,
                          'hanid smythe i i haven t exactly been honest with you': 1,
                          'hanid smythe i m sorry to do this to you': 1}}
SWITCH_LINE_SERVICES = frozenset((40, 41, 42, 43, 11, 12))
# The twins' services that show text (ENGINE_ABI.md): lines (13, 15, 65, 76), choices, a message; not a title card
# (8), which New Rules shows as no line.
TWIN_LINE_SERVICES = frozenset((13, 15, 65, 76, 1, 2, 33))
SWITCH_TEXT_MIN = 12
SWITCH_STOP_TEXTS = frozenset(('make your choice',))


# The text arguments (0-based) of the services twin_switches reads: New Rules' (TEXT_ARGUMENTS) and the twins' SHS
# services (ENGINE_ABI.md). A negative first word of 40-42, 13 or 15 is a mode, and the words after it move up one.
SWITCH_TEXT_ARGUMENTS = {40: (0,), 41: (1,), 42: (1,), 43: (0,), 11: (0, 1), 12: (0,),
                         13: (0,), 15: (1,), 65: (1,), 76: (1,), 8: (0, 1), 1: (0, 1), 2: (0, 1), 33: (0, 1)}


def call_texts(program, pc, argc, texts, minimum=SWITCH_TEXT_MIN):
    """The normalized texts (casing.norm) a call is given as constants in its text arguments, at least `minimum`
    letters long (long enough to tell a line by)."""
    import casing
    base = program.previous_data_count or 0
    values = pushed_values(program, pc, argc)
    positions = SWITCH_TEXT_ARGUMENTS.get(program.instructions[pc].operand >> 8, ())
    shift = 1 if program.instructions[pc].operand >> 8 in (40, 41, 42, 13, 15) and values and values[0] is not None \
        and values[0] < 0 else 0
    found = []
    for position in positions:
        if position + shift >= len(values) or values[position + shift] is None:
            continue
        value = values[position + shift]
        text = texts.get(value, texts.get(value - base))
        if text is None:
            continue
        key = casing.norm(text)
        if len(key) >= max(minimum, 1) and key not in SWITCH_STOP_TEXTS:
            found.append(key)
    return found


def shown_next(program, pc, texts, steps=400, switch_stops=True, services=TWIN_LINE_SERVICES,
               minimum=SWITCH_TEXT_MIN):
    """The pc of the first call showing text (call_texts) that runs from `pc` on: straight on, through unconditional
    jumps, into called code (SAVE_RETURN, then a jump) and back out after it, taking a branch's fall-through; None at
    the script's return or end, or (with `switch_stops`) another switch (74) first."""
    instructions, seen, returns = program.instructions, set(), []
    while 0 <= pc < len(instructions) and steps and (pc, len(returns)) not in seen:
        seen.add((pc, len(returns)))
        steps -= 1
        i = instructions[pc]
        if i.opcode == 0x1f:
            if i.operand >> 8 == 74 and switch_stops:
                return None
            if i.operand >> 8 in services and call_texts(program, pc, i.operand & 255, texts, minimum):
                return pc
        if i.opcode == 0x29:
            pc = i.operand
        elif i.opcode == 0x28:
            pc = (pc + (i.operand - 0x10000 if i.operand > 0x7fff else i.operand)) & 0xffff
        elif i.opcode == 0x42:                              # SAVE_RETURN: a call, which resumes at pc + 2
            returns.append(pc + 2)
            pc += 1
        elif i.opcode == 0x43:                              # RETURN: back after the call, if it was followed in
            if not returns:
                return None
            pc = returns.pop()
        elif i.opcode == 0x33:
            return None
        else:
            pc += 1
    return None


def shown_first(program, pc, texts, steps=3000):
    """The pcs of the first lines (call_texts, TWIN_LINE_SERVICES) every path from `pc` reaches: both ways at each
    branch, through jumps and calls; a path stops at its first line, another switch (74), a return or the end."""
    instructions, found, seen = program.instructions, set(), set()
    stack = [(pc, ())]
    while stack and steps:
        pc, returns = stack.pop()
        while 0 <= pc < len(instructions) and steps and (pc, returns) not in seen:
            seen.add((pc, returns))
            steps -= 1
            i = instructions[pc]
            if i.opcode == 0x1f:
                if i.operand >> 8 == 74:
                    break
                if i.operand >> 8 in TWIN_LINE_SERVICES and call_texts(program, pc, i.operand & 255, texts, 1):
                    found.add(pc)                           # a short line too ("What the...?!"): it comes first
                    break
            if i.opcode == 0x29:
                pc = i.operand
            elif i.opcode == 0x28:
                pc = (pc + (i.operand - 0x10000 if i.operand > 0x7fff else i.operand)) & 0xffff
            elif 0x2a <= i.opcode <= 0x2e:                  # a branch: both ways
                stack.append(((pc + (i.operand - 0x10000 if i.operand > 0x7fff else i.operand)) & 0xffff, returns))
                pc += 1
            elif i.opcode == 0x42:
                returns = returns + (pc + 2,)
                pc += 1
            elif i.opcode == 0x43:
                if not returns:
                    break
                pc, returns = returns[-1], returns[:-1]
            elif i.opcode == 0x33:
                break
            else:
                pc += 1
    return sorted(found)


SWITCH_CONTEXT = 3                      # twin_switches: the lines after a switch's line that must tell the same


def following(program, pc, texts, count=SWITCH_CONTEXT, services=TWIN_LINE_SERVICES):
    """The normalized texts of the `count` lines shown after the one at `pc` (one shown twice counted once)."""
    found, visited = [], {pc}
    first = call_texts(program, pc, program.instructions[pc].operand & 255, texts)[:1]
    while len(found) < count:
        pc = shown_next(program, pc + 1, texts, switch_stops=False, services=services)
        if pc is None or pc in visited:                     # the end, or a loop back to a line already seen
            break
        visited.add(pc)
        key = call_texts(program, pc, program.instructions[pc].operand & 255, texts)[0]
        if key not in first + found:
            found.append(key)
    return found


def alike(a, b):
    """Two normalized lines tell the same: equal, one starts the other (New Rules splits some of the twins' lines), or
    one ends the other but for a word or two (New Rules drops an opening "Ha!")."""
    return a == b or min(len(a), len(b)) >= 20 and (a.startswith(b) or b.startswith(a)
                                                     or abs(len(a) - len(b)) <= 6 and (a.endswith(b) or b.endswith(a)))


TWIN_SPOKEN = frozenset((13, 15, 65, 76))                # the twins' lines (not title cards or choices)


def speakers(program, services, texts):
    """{normalized line: character} for a program's spoken lines naming their character by a constant: New Rules' 40
    ([mode], text, character...) or the twins' 13 (text, character...) and 65 (character, text...)."""
    found = {}
    for i in program.instructions:
        if i.opcode != 0x1f or i.operand >> 8 not in services:
            continue
        service, argc = i.operand >> 8, i.operand & 255
        values = pushed_values(program, i.pc, argc)
        keys = call_texts(program, i.pc, argc, texts)
        if not keys or len(values) < 2:
            continue
        if service == 65:
            who = values[0]
        elif service == 40 and values[0] is not None and values[0] < 0:
            who = values[2] if len(values) > 2 else None
        else:
            who = values[1]
        if who is not None and 0 <= who < 200:
            found[keys[0]] = who
    return found


def twin_cast(twin_programs, episode):
    """{twin character: New Rules character}, by which of ours most often speaks the lines a twin character does."""
    import casing
    ours = {}
    for program in episode.scripts.values():
        ours.update(speakers(program, (40,), dict(casing.strings(program))))
    votes = {}
    for programs in twin_programs:
        for program in programs:
            for key, who in speakers(program, (13, 65), dict(casing.strings(program))).items():
                if key in ours:
                    votes.setdefault(who, {}).setdefault(ours[key], 0)
                    votes[who][ours[key]] += 1
    return {who: max(counts, key=counts.get) for who, counts in votes.items()}


def line_before(program, pc, texts):
    """The pc of the line (SWITCH_LINE_SERVICES, call_texts) shown before the one at `pc` in code order, or None."""
    for at in range(pc - 1, -1, -1):
        i = program.instructions[at]
        if i.opcode == 0x1f and i.operand >> 8 in SWITCH_LINE_SERVICES and call_texts(program, at, i.operand & 255,
                                                                                         texts, 1):
            return at
    return None


def lines_between(program, pc, key, texts):
    """How many lines (any length) run from the one at `pc` to the next line telling `key`: 1 for the line right
    before it."""
    count = 0
    while pc is not None and count < 10:
        count += 1
        pc = shown_next(program, pc + 1, texts, switch_stops=False, minimum=1)
        if pc is not None and key in call_texts(program, pc, program.instructions[pc].operand & 255, texts):
            return count
    return 1


def twin_switches(twin_programs, episode, skips=frozenset()):
    """({(rid, pc): character} for the New Rules lines (SWITCH_LINE_SERVICES) the twins' switches go on, the player at
    the start (the twin's switch before its first line, else None), and the twins' switches no line matched).
    `twin_programs`: each twin's scripts in order. A switch's line is the first one the twin shows after it; it goes on
    the New Rules lines telling the same (alike) whose next lines (SWITCH_CONTEXT) tell the same as the twin's next
    ones, the best-matching copies where a line is told in several places (a short line in two scenes, a scene copied
    per branch)."""
    import casing
    ours = {}                                               # normalized text -> [(rid, pc)]
    our_texts = {}
    for rid, program in sorted(episode.scripts.items()):
        texts = our_texts[rid] = dict(casing.strings(program))
        for i in program.instructions:
            if i.opcode == 0x1f and i.operand >> 8 in SWITCH_LINE_SERVICES:
                for key in call_texts(program, i.pc, i.operand & 255, texts):
                    ours.setdefault(key, []).append((rid, i.pc))
    keys = sorted(ours)

    def places(key, after):
        candidates = [place for line in keys if alike(key, line) for place in ours[line]]
        scored = []
        for rid, pc in candidates:
            theirs = following(episode.scripts[rid], pc, our_texts[rid], SWITCH_CONTEXT + 1, SWITCH_LINE_SERVICES)
            scored.append((sum(any(alike(a, b) for b in theirs) for a in after), (rid, pc)))
        if not scored:
            return []
        best = max(score for score, _ in scored)
        if best == 0 and len(scored) > 1 and len(key) < 30:
            return []                                       # a short line in several places, none followed alike
        return [(score, place) for score, place in scored if score == best]

    cast = twin_cast(twin_programs, episode)
    result, scores, start, unmatched = {}, {}, None, 0
    first_program = True
    for programs in twin_programs:
        for program in programs:
            texts = dict(casing.strings(program))
            if first_program:                               # the switch before the twin's first line: the start
                for i in program.instructions:
                    if i.opcode != 0x1f:
                        continue
                    if i.operand >> 8 == 74:
                        value = pushed_values(program, i.pc, 1)[0]
                        if value is not None and value >= 0:
                            start = cast.get(value, value)
                    elif i.operand >> 8 in TWIN_SPOKEN and call_texts(program, i.pc, i.operand & 255, texts):
                        break
            for i in program.instructions:
                if i.opcode != 0x1f or i.operand >> 8 != 74:
                    continue
                value = pushed_values(program, i.pc, 1)[0]
                if value is None or value < 0:
                    continue
                firsts = shown_first(program, i.pc + 1, texts)
                if not firsts:
                    unmatched += 1
                    continue
                value = cast.get(value, value)
                for at in firsts:                           # each path's first line (a branch right after it)
                    line_keys = call_texts(program, at, program.instructions[at].operand & 255, texts)
                    if any(key in skips for key in line_keys):
                        continue
                    after = following(program, at, texts)
                    found = next((p for key in line_keys for p in [places(key, after)] if p), [])
                    if not found and after:                 # reworded here ("barkeep" for "barmaid"): the line
                        found = []                          # before the copy of the twin's next line found here,
                        short = call_texts(program, at, program.instructions[at].operand & 255, texts, 1)
                        for n, line in enumerate(after):    # as many lines before it as the twin has
                            back = lines_between(program, at, line, texts)
                            if not line_keys and back > 1 and not short:
                                break
                            for score, (rid, pc) in places(line, after[n + 1:]):
                                for _ in range(back):
                                    pc = line_before(episode.scripts[rid], pc, our_texts[rid]) if pc is not None \
                                        else None
                                if pc is None:
                                    continue
                                here = call_texts(episode.scripts[rid], pc, episode.scripts[rid].instructions[pc].operand
                                                  & 255, our_texts[rid], 1)
                                # a short line (under SWITCH_TEXT_MIN) must be the same here; a reworded one is the
                                # line right before (back 1) and long
                                if (short and not line_keys and short[0] not in here) or \
                                        (line_keys and (back != 1 or not any(len(k) >= SWITCH_TEXT_MIN for k in here))):
                                    continue
                                found.append((score, (rid, pc)))
                            if found:
                                break
                    unmatched += not found
                    for score, place in found:                  # a copy two switches reach: the better followed
                        if place not in scores or score > scores[place]:
                            result[place], scores[place] = value, score
            first_program = False
    return result, start, unmatched


def location(rewriter, pc, argc, context):
    """35: (mode, location[, label]) -> SHS 11: (0, background). The mode (time of day: the sky behind windows and
    outdoors, nr_art.SKY_MODES) picks the picture; a negative mode keeps the current one (h.java c(short, short)), and
    it is kept in MODE_KEY for title cards. The label isn't shown by New Rules either. A scene with a player of its own
    (scene_players) switches to it here."""
    who = context['scene_players'].get(pc)

    def build(s):
        if who is not None:
            set_player(s, who)
        keep = s.label()
        s.arg(1); s.push(0); s.emit(0x0e); s.jump_if_nonzero(keep)
        s.push(MODE_KEY); s.arg(1); s.call(54, 2)
        s.label(keep)
        s.push(0)
        background(s, 2)
        s.call(11, 2)
    rewriter.redirect(pc, ('location', who), build)


def music(rewriter, pc, argc, context):
    """7: (index, mode) -> SHS 80 (MUSIC_BASE + index, no repeat), or SHS 79 (a sound effect) for SOUND_TRACKS. New
    Rules plays every track once: the Java player never changes MIDP's loop count of 1 (j.c). Mode 1 only preloads the
    track; modes 0 and 2 play it when the scene is next drawn (h.java). Without rendered music (decision 4), the call
    only returns."""
    if context['music'] is None:
        rewriter.redirect(pc, 'drop', lambda s: s.result(0))
        return

    def build(s):
        done = s.label()
        s.result(0)
        s.arg(2); s.push(MUSIC_PRELOAD); s.emit(0x0a); s.jump_if_nonzero(done)
        play_track(s, index_arg=1)
        s.label(done)
    rewriter.redirect(pc, 'music', build)


def look(rewriter, pc, argc, context):
    """25: (character, address of the look record) -> SHS 72 with the look's portrait bank. The record's first word
    (property 636) is the character's sex, 1 male and 0 female; SHS's bubble theme (651) is 1 male, 2 female, which
    the smartphone versions set for every character. New Rules has no relationship values, so the SHS relationship
    badge is hidden (629 = 1), as the smartphone versions do too."""
    table = {address: bank for (rid, address), bank in context['bank_of'].items() if rid == context['rid']}
    if not table:
        context['report'].unknown_look_sites += 1

    def build(s):
        s.arg(1); s.push(THEME); s.push(2); s.arg(2); s.push(2); s.emit(0x50); s.emit(0x3f); s.emit(0x51)  # 2 - sex
        s.call(52, 3)
        s.arg(1); s.push(NO_BADGE); s.push(1); s.call(52, 3)
        s.arg(1); s.select(2, table, -1); s.call(72, 2)
    rewriter.redirect(pc, ('look', context['rid']), build)


def owned_number(rewriter, pc, argc, context):
    """20-23: owned bits and numbers (owner, key[, ...]) -> SHS 50-53, with New Rules' own keys (OWN_KEYS) moved."""
    service = PROPERTY[context['service']]
    key = pushed_values(context['program'], pc, argc)[1] if argc >= 2 else None
    if key is not None and key not in OWN_KEYS:
        rewriter.rename(pc, service)
        return

    def build(s):
        s.arg(1)
        if key is not None:
            s.push(key + PRIVATE_KEYS)
        else:
            own, done = s.label(), s.label()
            s.arg(2); s.push(OWN_KEYS.start); s.emit(0x0d)                   # key >= 651
            s.arg(2); s.push(OWN_KEYS.stop); s.emit(0x0e); s.emit(0x12)      # and key < 655
            s.jump_if_nonzero(own)
            s.arg(2); s.jump(done)
            s.label(own); s.arg(2); s.push(PRIVATE_KEYS); s.emit(0x50)
            s.label(done)
        for i in range(3, argc + 1):
            s.arg(i)
        s.call(service, argc)
    rewriter.redirect(pc, ('owned', service, key), build)


def copy_look(rewriter, pc, argc, context):
    """26: (from, to) -> SHS 72(to, art of from), with the bubble theme and hidden badge (look())."""
    def build(s):
        s.arg(2); s.push(THEME); s.arg(1); s.push(THEME); s.call(53, 2); s.push_result(); s.call(52, 3)
        s.arg(2); s.push(NO_BADGE); s.push(1); s.call(52, 3)
        s.arg(2); s.arg(1); s.call(73, 1); s.push_result(); s.call(72, 2)
    rewriter.redirect(pc, 'copy_look', build)


def default_expression(rewriter, pc, argc, context):
    """24: (character, expression) -> SHS 5 with the expression mapped."""
    rewriter.redirect(pc, 'default_expression', lambda s: (s.arg(1), s.select(2, DEFAULT_EXPRESSION, 0), s.call(5, 2)))


def format_text(rewriter, pc, argc, context):
    """5: ([negative slot], format, values...) -> SHS 0. New Rules' -k selects slot k-1; SHS's -k slot 1+k, and its
    slot 0 has no selector: -1 drops the selector, -k (k >= 3) becomes 2-k. Slot 1 (-2) is formatted into slot 2,
    then copied there through a stored text (46, 47)."""
    def build(s):
        plain, slot0, slot1, done = s.label(), s.label(), s.label(), s.label()
        s.arg(1); s.push(0); s.emit(0x0d); s.jump_if_nonzero(plain)
        s.arg(1); s.push(-1); s.emit(0x0a); s.jump_if_nonzero(slot0)
        s.arg(1); s.push(-2); s.emit(0x0a); s.jump_if_nonzero(slot1)
        s.arg(1); s.push(2); s.emit(0x50)
        for i in range(2, argc + 1): s.arg(i)
        s.call(0, argc); s.jump(done)
        s.label(plain)
        for i in range(1, argc + 1): s.arg(i)
        s.call(0, argc); s.jump(done)
        s.label(slot0)
        for i in range(2, argc + 1): s.arg(i)
        s.call(0, argc - 1); s.jump(done)
        s.label(slot1)
        s.push(-1)
        for i in range(2, argc + 1): s.arg(i)
        s.call(0, argc)
        s.text('\x01translated slot 1'); s.push_result(); s.call(46, 2)
        s.text('\x01translated slot 1'); s.text(''); s.push(-2); s.call(47, 3)
        s.label(done)
    rewriter.redirect(pc, ('format', argc), build)


def keyboard_guards(program):
    """The pcs of selector-1 build queries (32(1)) that guard keyboard name entry: a text entry (49) follows within
    KEYBOARD_WINDOW instructions. Selector 1 names the platform, and the stories branch on it: 1 plays each minigame-arena
    round as New Rules' own timed choices (the smartphone versions' word games use their words), announces "you'll be
    playing as..." and offers the survey, but picks a name from a list where 2 types one. The smartphone versions follow
    platform 1 except that they type the name, so these queries answer 2 and every other answers 1."""
    instructions = program.instructions
    return {i.pc for i in instructions
            if i.opcode == 0x1f and i.operand >> 8 == 32 and pushed_values(program, i.pc, 1)[0] == 1
            and any(j.opcode == 0x1f and j.operand >> 8 == 49 for j in instructions[i.pc:i.pc + KEYBOARD_WINDOW])}


def functions(program):
    """{caller's function: {callee starts}} and the sorted function starts: every SAVE_RETURN + JUMP target in the
    program's own code is a function, which runs to the next one (New Rules lays them out one after another). The
    code before the first belongs to None."""
    instructions = program.instructions
    end = len(instructions)
    calls = [(i.pc, instructions[i.pc + 1].operand) for i in instructions[:-1]
             if i.opcode == 0x42 and instructions[i.pc + 1].opcode == 0x29 and instructions[i.pc + 1].operand < end]
    starts = sorted({target for _, target in calls})
    edges = {}
    for pc, target in calls:
        edges.setdefault(function_of(starts, pc), set()).add(target)
    return edges, starts


def function_of(starts, pc):
    k = bisect.bisect_right(starts, pc)
    return starts[k - 1] if k else None


def arena_code(program):
    """(pcs, guards) of a download's own copy of the arena game (SHS_NEW_RULES_ENGINE.md §6): `pcs`, the code of every
    function the game reaches from the one opening the panel (50), whose New Rules arena services are renamed to the
    player's (ARENA_SERVICES); `guards`, the platform queries (32(1)) that choose between the game and its round
    function: a query followed within ARENA_GUARD_WINDOW instructions by a call to a function that reaches the game."""
    pcs, guards, _ = _arena_parts(program)
    return pcs, guards


def arena_calls(program):
    """The JUMPs (after a SAVE_RETURN) by which a download's story enters its arena game: those following a guard
    (arena_code) within ARENA_GUARD_WINDOW instructions, to a function that reaches the game, as {PC: target}."""
    return _arena_parts(program)[2]


def _arena_parts(program):
    instructions = program.instructions
    edges, starts = functions(program)
    roots = {function_of(starts, i.pc) for i in instructions if i.opcode == 0x1f and i.operand >> 8 == 50}
    roots.discard(None)
    game, todo = set(), list(roots)
    while todo:
        start = todo.pop()
        if start not in game:
            game.add(start)
            todo.extend(edges.get(start, ()))
    reaching, grew = set(roots), True
    while grew:
        grew = False
        for caller, callees in edges.items():
            if caller is not None and caller not in reaching and callees & reaching:
                reaching.add(caller)
                grew = True
    pcs = frozenset(i.pc for i in instructions if function_of(starts, i.pc) in game)
    guards, calls = set(), {}
    for i in instructions:
        if i.opcode == 0x1f and i.operand >> 8 == 32 and i.pc not in pcs and pushed_values(program, i.pc, 1)[0] == 1:
            entries = [instructions[j.pc + 1] for j in instructions[i.pc:i.pc + ARENA_GUARD_WINDOW]
                       if j.opcode == 0x42 and j.pc + 1 < len(instructions) and instructions[j.pc + 1].opcode == 0x29
                       and instructions[j.pc + 1].operand in reaching]
            if entries:
                guards.add(i.pc)
                calls[entries[0].pc] = entries[0].operand
    return frozenset(pcs), frozenset(guards), calls


@dataclass
class WordGame:
    """A minigame round New Rules plays as timed choices: `rounds` jumping-cursor choices under `title`, returning
    (in B) how many good options were picked."""
    rounds: int
    title: int
    good: list
    bad: list


def word_games(program):
    """{function start: WordGame} for each round function: a function whose incremental choice (12) has a jumping
    cursor. Each one runs alone in a VM once per option value (every answer the same), which tells which answers it
    counts and how many rounds it plays, whatever its shape; one that doesn't count answers all-or-nothing is left as
    choices. The smartphone versions play these rounds as SHS word games (71) with the same words."""
    instructions = program.instructions
    starts = sorted(i.pc for i in instructions if i.opcode == 0x48)
    halts = [i.pc for i in instructions if i.opcode == 0x33]
    found = {}
    for i in instructions:
        if i.opcode != 0x1f or i.operand >> 8 != 12 or i.operand & 255 != 3 or not halts:
            continue
        title, interval, _ = pushed_values(program, i.pc, 3)
        start = max((s for s in starts if s <= i.pc), default=None)
        if title is None or interval is None or interval <= 0 or start is None or start in found:
            continue
        first = _play_round(program, start, halts[0], 0)
        if first is None:
            continue
        options = first[1]
        results = {value: _play_round(program, start, halts[0], value) for _, value in options}
        if any(r is None or r[0] is None for r in results.values()):
            continue                                    # (a menu that leaves no score is not a round: Dancing Queen's)
        count = max(r[0] for r in results.values())
        if count <= 0 or any(r[0] not in (0, count) for r in results.values()):
            continue
        found[start] = WordGame(count, title, [text for text, value in options if results[value][0] == count],
                                [text for text, value in options if results[value][0] == 0])
    return found


def _play_round(program, start, halt, answer):
    """(B, options of the first choice) after running the function at `start` with every choice answered `answer`."""
    vm = KiwiVM(replace(program, main_words=program.main_words + (0,) * program.gap_count, gap_count=0))
    vm._push(halt - 1)                                  # its RETURN resumes one past the saved pc: the halt
    vm.pc = start
    options = []
    for _ in range(400):
        try:
            stop = vm.run(100000)
        except VMError:
            return None
        if stop.kind == StopKind.HALT:
            return vm.b, options
        if stop.kind != StopKind.YIELD:
            return None
        if stop.yield_id == 13 and len(stop.args) >= 2 and len(options) < 8 and not any(
                value == stop.args[1] for _, value in options):
            options.append((stop.args[0], stop.args[1]))
        vm.resume(answer if stop.yield_id == 14 else 0)
    return None


def word_lists(program, game, twin_games=()):
    """The good and bad words for SHS 71: the round's own options, then any extra words of the smartphone twin's word
    game for the same round (one sharing a word), as EA filled them out. SHS deals one good and two different bad
    words plus a fourth of either kind, so it needs at least two good and three bad entries (MINIGAMES.md); a list
    still short repeats its words."""
    key = lambda word: re.sub(r'[^a-z0-9]+', '', word.lower())
    good = [text_at(program, a) for a in game.good]
    bad = [text_at(program, a) for a in game.bad]
    ours = {key(w) for w in good + bad}
    for twin_good, twin_bad in twin_games:
        if ours & {key(w) for w in twin_good + twin_bad}:
            good += [w for w in twin_good if key(w) not in ours]
            bad += [w for w in twin_bad if key(w) not in ours]
            break
    pad = lambda words, least: (words * least)[:max(least, len(words))]
    return pad(good, WORD_GAME_GOOD), pad(bad, WORD_GAME_BAD)


def word_game(s, program, game, twin_games=(), player=True):
    """The body replacing a round function: SHS 71 (title, description, good words, bad words, duration, character,
    portrait mode, refresh) as the smartphone versions call it, then B = good answers: all `rounds` at the twins' pass
    score, else in proportion, so a story's tiers still read the result. New Rules' own rounds are four or five picks
    of 3 s each; the owner kept SHS's 20 s quiz for consistency (2026-10-26, after trying New Rules' timing)."""
    full, done = s.label(), s.label()
    good, bad = word_lists(program, game, twin_games)
    s.text(CHOICE_TITLE); s.push(game.title); s.text('|'.join(good)); s.text('|'.join(bad))
    s.push(WORD_GAME_MS)
    if player:
        push_player(s)
    else:
        s.push(NARRATOR)
    s.push(1); s.push(WORD_GAME_REFRESH_MS)
    s.call(71, 8)
    s.push_result(); s.push(WORD_GAME_PASS); s.emit(0x0d); s.jump_if_nonzero(full)
    s.push_result(); s.push(game.rounds); s.emit(0x52); s.push(WORD_GAME_PASS); s.emit(0x53); s.jump(done)
    s.label(full); s.push(game.rounds)
    s.label(done); s.emit(0x04)                         # B, which the caller reads


# -- Built-in stories (King of Diss) ----------------------------------------------------------------------------------
KING_OF_DISS = range(25001, 25008)      # its scripts in res_large.pud (and in the full Java builds)
LIBRARY = 25200                         # the minigame library a built-in story calls into (linked, never translated)
STREAM = 48                             # the compact dialogue stream (expand_streams)
# The library's games that King of Diss calls, by entry PC (its calls pass their intro text, a target score and 40 s):
# the Rhyme battle ("match words that rhyme, son!"), the Rhythm game ("don't hit the wrong notes..."), the team battle's
# beat boxing, and the face picker ("select your face.").
LIBRARY_ENTRIES = {32611: 'rhyme', 31473: 'rhythm', 28903: 'beat boxing', 28201: 'faces'}
# Dancing Queen, the other built-in story (the smartphone Homecoming Queen), calls the same library: its rhyming and
# Rhythm, the face picker, the sequences game King of Diss beat-boxes to as "dance steps!!!", and DJ Fever ("keep the
# music flowing and don't stop!"), which King of Diss never plays. They are played as King of Diss's are (owner,
# 2026-10-24: one adaptation across New Rules, not Homecoming Queen's word grids). The story passes its target in and
# reads the score against it: 5 for the steps, 6 for Rhythm, 7 for rhyming, and for DJ Fever the larger of 3 and the
# dancer level + 2 in practice, 7 - the level at the dance-off.
DANCING_QUEEN = range(25101, 25107)
DANCING_QUEEN_ENTRIES = {**LIBRARY_ENTRIES, 28903: 'dance steps', 30244: 'dj fever'}
# New Rules' arena (docs/NEW_RULES.md): its services and the other New Rules services the minigame library calls, as
# shshd-runtime's New Rules arena services (200-212), which the runtime answers as New Rules' engine does. Random and
# the global numbers are SHS's own.
ARENA_SERVICES = {50: 200, 51: 201, 52: 202, 53: 203, 54: 204, 55: 205, 56: 206, 57: 207,
                  29: 208, 5: 209, 9: 210, 10: 211, 32: 212}
LIBRARY_RENAME = {**ARENA_SERVICES, 6: 27, 15: 54, 16: 55}
ARENA_QUERY = 200                       # SHS service 70 selector: 1 when the player has the arena
ARENA_SKIP = 213                        # shshd-runtime: before an arena game, -1 plays it, else its result (arena_skip)


def arena_skip(s, play, out):
    """Ask to Skip Mini-Games before an arena game: shshd-runtime's 213 answers -1 to play it (on to `play`), or the
    result the story reads instead, which goes in B as the game would leave it (on to `out`)."""
    s.call(ARENA_SKIP, 0); s.push_result(); s.push(-1); s.emit(0x0a); s.jump_if_nonzero(play)
    s.push_result(); s.emit(0x04); s.jump(out)


def arena_entry(s, target):
    """The body replacing a download story's call into its arena game (arena_calls): arena_skip, then the game: the
    shim drops its frame, so the stack holds the return address as the call left it, and jumps there."""
    play, out = s.label(), s.label()
    arena_skip(s, play, out)
    s.label(play)
    s.emit(0x22); s.jump(target)
    s.label(out)
LIBRARY_GAME_MS = 30000                 # the library plays 40 s; a KiWi word holds 32,767 ms at most
# What the word game asks where the arena asks a grade (owner, 2026-11-02; docs/NEW_RULES.md): the story reads the
# library's 0-10 grade against its target, and raw hits read that way were far too easy. Rhythm's: the straight run that
# scores each grade in 40 s, n(n + 1) / 2 points, at three quarters for 30 s, up to the owner's cap. The first Rhythm a story
# plays has the arena's +2 first-play handicap. The games that score otherwise ask at least SHS's own pace: 6 in 20 s.
RHYTHM_HITS = {1: 8, 2: 8, 3: 8, 4: 10, 5: 13, 6: 16}
RHYTHM_FIRST_HITS = {**RHYTHM_HITS, 6: 10}
RHYTHM_MOST_HITS = 19
LIBRARY_GAME_HITS = 9
RHYME_PROMPT = '`%s` rhymes with...'    # the library string before its rhyme pairs' words
RHYME_END = 'rhyming'                   # and the one after them
# The arena games without words of their own, played as SHS word games: (banner, good words, bad words). Rhythm's
# good and bent notes, and beat boxing's sounds, as the story's lines write them.
# The library's sequences game (beat boxing, dance steps) is called with a banner and numbers, no intro text, so its
# word game shows a description of its own (owner's, 2026-10-25); the others show the intro text their call passes.
GAME_DESCRIPTIONS = {
    'beat boxing': "Lay down a beat! Don't break your flow with the wrong sounds...",
    'dance steps': "Bust out the right moves! Don't trip over your own feet...",
}
WORDLESS_GAMES = {
    'rhythm': ('Rhythm!', ('beat', 'groove', 'flow', 'bass', 'tempo', 'rhythm'),
               ('bent note', 'off-key', 'screech', 'clunk', 'sour note', 'static')),
    'beat boxing': ('Beat boxing!', ('ba-dum', 'wicky', 'boots', 'cats', 'boom', 'tss'),
                    ('la la la', 'achoo', 'meow', 'hiccup', 'shh', 'moo')),
    # Dancing Queen's: the moves the story teaches, and the stumbles it writes; DJ Fever's flowing music and its stops.
    'dance steps': ('Dance steps!', ('two-step', 'funky chicken', 'moonwalk', 'the twist', 'spin', 'shimmy'),
                    ('stumble', 'trip', 'faceplant', 'flail', 'stomp', 'freeze')),
    'dj fever': ('DJ Fever!', ('groove', 'beat', 'bass', 'remix', 'spin', 'fever'),
                 ('record scratch', 'silence', 'skip', 'static', 'feedback', 'unplug')),
}
RHYME_BANNER = 'Speed diss!'
# Rhyme words left out of the speed disses: Arial Rounded's capital I reads as an l ("Ill"; owner, 2026-10-25).
UNREADABLE_RHYMES = {'ill'}
# The speed disses play as the Lite builds' (King of Diss Lite, script 25001's loop): a timed choice per round under
# their prompt, ten hits to finish, three misses to lose, 3 s a round padded 30% as New Rules pads its limits.
SPEED_DISS_PROMPT = 'Flow: %d/10\nMiss: %d/3\nRhymes with { %s {'      # a menu's description shows no emphasis
SPEED_DISS_HITS, SPEED_DISS_MISSES = 10, 3
SPEED_DISS_ROUNDS = SPEED_DISS_HITS + SPEED_DISS_MISSES - 1
SPEED_DISS_MS = 3900
RIGHT_TRACK, WRONG_TRACK = 13, 1                         # FEEDBACK_TRACKS: New Rules' right and wrong jingles


def play_track(s, index_arg=None, index=None):
    """SHS 79 (a sound effect, SOUND_TRACKS) or 80 (music, once) for New Rules music index argument `index_arg` or
    the constant `index`, as `music` plays service 7's modes 0 and 2."""
    def push_index():
        s.arg(index_arg) if index_arg is not None else s.push(index)
    if index is not None:
        if index in SOUND_TRACKS:
            s.push(MUSIC_BASE + index); s.call(79, 1)
        else:
            s.push(MUSIC_BASE + index); s.push(0); s.call(80, 2)
        return
    sound, done = s.label(), s.label()
    for track in sorted(SOUND_TRACKS):
        push_index(); s.push(track); s.emit(0x0a); s.jump_if_nonzero(sound)
    push_index(); s.push(MUSIC_BASE); s.emit(0x50); s.push(0); s.call(80, 2)
    s.jump(done)
    s.label(sound)
    push_index(); s.push(MUSIC_BASE); s.emit(0x50); s.call(79, 1)
    s.label(done)


# The minigame library's sound hooks, empty in its WinMo copy (PUSH_FP, SET_FP, LEAVE, RETURN), which its games call
# where the downloads' own copies of the arena games call their filled-in twins (owner, 2026-10-31: the downloads'
# games had sounds, the library's none). PRELOAD (index) only loads a track (service 7 mode 1) and stays empty.
LIBRARY_PRELOAD, LIBRARY_PLAY, LIBRARY_GAME_MUSIC = 28189, 28193, 28197
# The track the downloads' arena games start (their twin of LIBRARY_GAME_MUSIC plays the word left on the stack where
# build query 32(270) would have put 8; the player answers 270 with 0, and the round starts track 14).
GAME_MUSIC_TRACK = 14
# Where the hooks' and additions' shims go: the library's code already ends at the KiWi limit (32767), so they
# overwrite functions nothing reaches (no jump to them, their addresses never pushed, no story calls them): a list
# helper and a table reset of the Java copy's.
LIBRARY_ROOM = ((29997, 30042), (27221, 27243))
# shshd-runtime's additions to the arena games (owner, 2026-10-31), in the library and in every download's own copy.
# Each site is found by the shape of its code (arena_shape) from 2 instructions before it to 10 after; the library's
# site is given. The copies are the same games compiled into each download, so only their addresses differ: every
# shape matches once in each copy holding that game (all 47 downloads, 2026-10-31).
#   (name, library site, shape, addition: a track played as a sound effect, or SHAKE for 500 ms)
SWAP_TRACK = 11                         # a swap item, in Rhythm and DJ Fever: Fever's bonus noise (owner, 2026-10-31,
                                        # after trying #06)
ARENA_ADDITIONS = (
    ('rhythm good note', 30998, '29:* 28:73 1a:708 5b 1f:13314 62 40:* 3e 15 40:* 1a:* 53', 13),
    ('rhythm swap', 30941, '5c:27393 28:130 5f 5a 3e 15 5f 3f 1a:* 0e 2b:46 60', SWAP_TRACK),
    ('fever good note', 29671, '2e:231 28:274 1a:708 5b 1f:13314 1a:* 05 3f 25 15 1a:692 1a:*', 13),
    ('fever swap', 29851, '15 28:94 5f 5a 3e 15 5f 3f 40:* 0e 2b:38 23:65533', SWAP_TRACK),
    ('sequences wrong picture', 29297, '1f:14341 28:39 1a:* 5b 3e 15 40:* 41:5 50 3f 1a:* 0d', 1),
    ('sequences empty slot', 29451, '15 28:32 1a:* 5b 3e 15 41:5 1a:748 1a:* 1a:* 1f:14340 23:6', 1),
    ('sequences time out', 29150, '0d 2b:26 40:* 2b:15 1a:* 05 3f 26 15 40:* 5a 0e', 1),
    ('rhyme wrong answer', 32010, '15 28:19 1a:708 1a:* 1f:13314 5b 42 29:* 15 61 1a:* 3e', 'shake'),
)
ARENA_SHAKE_MS = 500                    # as Rhythm shakes on a bent note


def arena_shape(instruction):
    """An instruction as ARENA_ADDITIONS writes it, hex opcode and operand, the operand '*' where copies differ:
    addresses (jumps, loads, pushed data and text addresses) and pushed constants other than arena properties
    (690-780) and negative numbers."""
    op, arg = instruction.opcode, instruction.operand
    if arg is None:
        return f'{op:02x}'
    if op in (0x29, 0x40) or (op in (0x1a, 0x1b) and not (690 <= arg <= 780 or arg >= 0xF000)):
        return f'{op:02x}:*'
    return f'{op:02x}:{arg}'


def arena_additions(rewriter, program, pcs=None, music=True):
    """Make ARENA_ADDITIONS where their shapes match in `program` (New Rules' code: the library, or a download's script
    with `pcs` its arena code), before the renames; the sounds only with `music`. Returns (name, PC) of each made."""
    shapes = [arena_shape(i) for i in program.instructions]
    made = []
    for name, _, shape, addition in ARENA_ADDITIONS:
        if addition != 'shake' and not music:
            continue
        tokens = shape.split()
        for k in range(2, len(shapes) - len(tokens) + 3):
            pc = program.instructions[k].pc
            if (pcs is None or pc in pcs) and shapes[k - 2:k - 2 + len(tokens)] == tokens:
                if addition == 'shake':
                    build = lambda s: (s.push(SHAKE), s.push(ARENA_SHAKE_MS), s.call(ARENA_SERVICES[52], 2))
                else:
                    build = lambda s, track=addition: (s.push(MUSIC_BASE + track), s.call(79, 1))
                rewriter.insert(pc, build)
                made.append((name, pc))
    return made


def translate_library(library, music=False):
    """New Rules' minigame library (25200, a linked segment) for shshd-runtime: every host call renamed to the service
    that answers it (LIBRARY_RENAME), its code and data left where New Rules' stories expect them, with
    ARENA_ADDITIONS; with `music` (the addon holds the tracks) its sound hooks play New Rules' tracks as the downloads'
    copies do. Raises TranslateError for a service with no counterpart."""
    rewriter = Rewriter(library, zero_gap=True, room=LIBRARY_ROOM)
    for pc, service, argc in rewriter.calls():
        if service not in LIBRARY_RENAME:
            raise TranslateError(f'the minigame library calls New Rules service {service}, which has no counterpart')
        rewriter.rename(pc, LIBRARY_RENAME[service])
    sites = {name: site for name, site, _, _ in ARENA_ADDITIONS}
    for name, pc in arena_additions(rewriter, library, music=music):
        if pc != sites[name]:
            raise TranslateError(f'the minigame library has its {name} at {pc}, not {sites[name]}')
    if music:
        # Every track the library plays is one of New Rules' sound effects (its right/wrong jingles, time's up, Fever's
        # bonus), so the play hook's shim is short: SHS 79 with MUSIC_BASE + the index.
        constants = {0x5a: 0, 0x5b: 1}
        for i in library.instructions:
            if i.opcode == 0x29 and i.operand == LIBRARY_PLAY:
                push = library.instructions[i.pc - library.previous_instruction_count - 2]
                track = constants.get(push.opcode, push.operand if push.opcode == 0x1a else None)
                if track not in SOUND_TRACKS:
                    raise TranslateError(f'the minigame library plays track {track} at {i.pc}, not a sound effect')

        def play(s):
            s.arg(1); s.push(MUSIC_BASE); s.emit(0x50); s.call(79, 1)
        rewriter.replace_function(LIBRARY_PLAY, 'play', play, argc=1)
        rewriter.replace_function(LIBRARY_GAME_MUSIC, 'game music', lambda s: play_track(s, index=GAME_MUSIC_TRACK))
    return rewriter.finish()


def read_builtin(source, scripts=KING_OF_DISS, title='King of Diss', download_id=1, entries=LIBRARY_ENTRIES,
                 linked=False):
    """A built-in story from New Rules' res_large.pud (`source`: resources by ID, nr_art.load) as an Episode, its compact
    dialogue streams written out (expand_streams) and the minigame library it calls kept beside it, with its games by
    entry (`entries`). `linked`: the episode runs beside the library (an arena build, whose addon links it), so its
    reads of the library's data stay: the sequence games' tables (King of Diss's beat boxing passes 32427, 32423
    and 32424, Dancing Queen's dance steps 32426, 32423 and 32424). Otherwise they read 0."""
    library = decode_program(source[LIBRARY]) if LIBRARY in source else None
    boundary = library.previous_data_count if library is not None and not linked else None
    return Episode(download_id, title, {rid: expand_streams(decode_program(source[rid]), boundary)
                                        for rid in scripts}, library, entries)


def read_dancing_queen(source, linked=False):
    """Dancing Queen, built into res_large.pud beside King of Diss: episode 101 of the translated pack (the downloads
    are 2-48, King of Diss 1, its Lite version 100)."""
    episode = read_builtin(source, DANCING_QUEEN, 'Dancing Queen', 101, DANCING_QUEEN_ENTRIES, linked)
    episode.script_offset = DANCING_QUEEN[0] - 25001
    return episode


# The Lite Java builds' condensed King of Diss: one script, its text in a string table (script ID + 50) that scripts
# address by index (r.java b(int)), the number of strings in its header. Its data keeps text indices in two tables, found
# through pointer words: the character records (36 words, the name in word 1) and the speed-diss rounds (6 words: the
# number of options, the target word, the options).
LITE_SCRIPT, LITE_TEXT = 25001, 25051
LITE_TABLES = {958: (36, 21, lambda record: (1,)),
               961: (6, 30, lambda record: range(1, 2 + record[0]))}
# Where each service takes text: argument positions, or a rule for a leading negative mode word (dialogue, names,
# formats, text entry).
TEXT_ARGUMENTS = {43: (1,), 11: (1, 2), 12: (1,), 13: (1,), 30: (1, 2), 10: (1,), 66: (1,), 17: (1, 2), 18: (1, 2),
                  19: (2,), 28: (1, 2), 9: (1, 2), 1: (2,), 2: (1, 2), 3: (1,), 4: (1,),
                  40: 'mode', 41: 'mode', 42: 'mode', 5: 'mode', 49: 'mode'}
STACK_EFFECTS = {0x1a: (0, 1), 0x1b: (0, 2), 0x5a: (0, 1), 0x5b: (0, 1), 0x40: (0, 1), 0x41: (0, 1), 0x23: (0, 1),
                 0x5f: (0, 1), 0x60: (0, 1), 0x61: (0, 1), 0x62: (0, 1), 0x21: (0, 1), 0x07: (0, 1), 0x08: (0, 1),
                 0x3f: (1, 1), **{op: (2, 1) for op in (0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f, 0x11, 0x12,
                                                       0x50, 0x51, 0x52, 0x53, 0x54)}}


def read_lite(source, title='King of Diss Lite', download_id=100, tables=LITE_TABLES):
    """The Lite builds' King of Diss (`source`: a Lite jar's resources, nr_art.load) as an Episode whose text lives in
    its data, as New Rules' own scripts keep it: the strings are appended after the extra bank, and each index that
    reaches a text argument becomes that string's address (constant pushes, traced through the stack, and LITE_TABLES'
    fields). Dynamic strings (32757 and up) and -1 stay as they are."""
    from exp_runtime.decode.bytecode import BytecodeInstruction
    from kiwi_rewrite import word
    program = decode_program(source[LITE_SCRIPT])
    table = source[LITE_TEXT]
    count = struct.unpack_from('>h', table, 2)[0]
    strings = [s.decode('cp1252') for s in table[6:].split(b'\0')[:count]]
    extra = list(program.extra_words)
    base = len(program.main_words) + program.gap_count
    address = []
    for text in strings:
        data = text.encode('latin-1', 'replace') + b'\0'
        data += b'\0' * (len(data) % 2)
        address.append(base + len(extra))
        extra.extend(data[i] << 8 | data[i + 1] for i in range(0, len(data), 2))
    if base + len(extra) >= 0x7bf5:
        raise TranslateError('the Lite text reaches the VM stack')
    code = [(i.opcode, i.operand) for i in program.instructions]
    packed = {}                                             # a PUSH2's pc -> its two values, those that are text moved
    for i in program.instructions:
        if i.opcode != 0x1f or (i.operand >> 8) not in TEXT_ARGUMENTS:
            continue
        service, argc = i.operand >> 8, i.operand & 255
        producers = argument_producers(program, i.pc, argc)
        positions = TEXT_ARGUMENTS[service]
        if positions == 'mode':
            first = 2 if producers[0] is not None and signed(producers[0][1]) < 0 else 1
            positions = {40: (first,), 41: (first, first + 1), 42: (first, first + 1), 5: (first,),
                         49: (first, first + 1, first + 2)}[service]
        for k in positions:
            if k > argc or producers[k - 1] is None:
                continue
            pc, value, half = producers[k - 1]
            if 0 <= value < count:
                if code[pc][0] == 0x1b:
                    # Two bytes in one word: it can't hold an address, so it becomes a jump to two full pushes.
                    operand = program.instructions[pc].operand
                    pair = packed.setdefault(pc, [signed(operand & 255 | (0xff00 if operand & 128 else 0)),
                                                  signed(operand >> 8 | (0xff00 if operand & 0x8000 else 0))])
                    pair[half] = address[value]
                else:
                    code[pc] = (0x1a, word(address[value]))
    for pc, (low, high) in packed.items():
        code[pc] = (0x29, len(code))
        code.extend([(0x1a, word(low)), (0x1a, word(high)), (0x29, pc + 1)])
    words = list(program.main_words)
    for pointer, (stride, records, fields) in tables.items():
        start = (words + [0] * program.gap_count + list(program.extra_words))[pointer]
        for r in range(records):
            record = words[start + r * stride:start + (r + 1) * stride]
            for f in fields(record):
                if 0 <= record[f] < count:
                    words[start + r * stride + f] = address[record[f]]
    instructions = tuple(BytecodeInstruction(pc, 0, op, operand) for pc, (op, operand) in enumerate(code))
    # Without a gap, the extra bank follows the main one directly: as main data the strings keep their addresses and
    # are cased with the rest (casing.recase_program reads the main bank).
    if program.gap_count:
        raise TranslateError('the Lite script has a gap between its data banks')
    program = decode_program(replace(program, main_words=tuple(words + extra), extra_words=(),
                                     instructions=instructions).to_bytes())
    return Episode(download_id, title, {LITE_SCRIPT: program}, text_addresses={LITE_SCRIPT: set(address)})


# King of Diss Lite retells the built-in story with its lines' expressions left out (40 takes no expression word) and
# its crowds and voices listed as the offscreen group, which colours them gray. Its lines that the full story also has
# borrow the full story's expressions, and its named voices the colour the full story gives that name (owner,
# 2026-10-26). Lite has no Kim: Hector says her lines.
LITE_STAND_INS = {'hector': {'kim'}}
LITE_CLOSE_MATCH = .85                 # how alike two lines must read to pair up where the stories differ


def spoken_lines(episode):
    """[(rid, pc, name or None, text, [(character, expression or None)])] for the episode's 40/41/42 lines whose text is a
    constant, in script order."""
    lines = []
    for rid, program in sorted(episode.scripts.items()):
        for i in program.instructions:
            if i.opcode != 0x1f or i.operand >> 8 not in (40, 41, 42):
                continue
            service, argc = i.operand >> 8, i.operand & 255
            args = pushed_values(program, i.pc, argc)
            first = 2 if args[0] is not None and args[0] < 0 else 1
            if service == 40:
                name, text = None, constant_text(program, None, i.pc, first, argc)
                listed = [(args[first], args[first + 1] if argc > first + 1 else None)] if argc > first else []
            else:
                name, text = constant_text(program, None, i.pc, first, argc), constant_text(program, None, i.pc, first + 1, argc)
                rest = args[first + 1:]
                listed = [(rest[k], rest[k + 1] if k + 1 < len(rest) else None) for k in range(0, len(rest), 2)]
            if text is not None and any(c.isalpha() for c in text):
                lines.append((rid, i.pc, name, text, listed))
    return lines


def borrowed_presentation(lite, full):
    """What King of Diss Lite (`lite`) takes from the full King of Diss (`full`): ({(rid, pc): the full story's
    expression for that Lite line's speaker}, {(rid, pc): the theme of a Lite voice's line (UNSEEN_SPEAKERS) in the full
    story}). Lines pair up
    in story order (difflib over their text), then by the same text anywhere, a pair only when the speakers are the same
    person by name (LITE_STAND_INS)."""
    import difflib
    lite_sexes, full_sexes = {}, {}
    _, lite_names = discover(lite, sexes=lite_sexes)
    _, full_names = discover(full, sexes=full_sexes)

    def names_of(names, character):
        return {alias for alias, ids in names.items() if character in ids}

    def key(text):
        return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()

    mine, theirs = spoken_lines(lite), spoken_lines(full)
    lite_keys, full_keys = [key(line[3]) for line in mine], [key(line[3]) for line in theirs]

    def expression(i, j):
        """The full line j's expression for the Lite line i's speaker, or None when j is someone else's line."""
        speaker = mine[i][4][0][0] if mine[i][4] else None
        if speaker is None:
            return None
        wanted = set(names_of(lite_names, speaker))
        for alias in list(wanted):
            wanted |= LITE_STAND_INS.get(alias, set())
        for character, value in theirs[j][4]:
            if character is not None and wanted & names_of(full_names, character):
                return value
        return None

    def voice(lines, i):
        name = lines[i][2]
        return name.lower() if name and name.lower() in UNSEEN_SPEAKERS else None

    def same(i, j):
        """Whether the Lite line i and the full line j are one speaker's: the same person, or the same voice."""
        return expression(i, j) is not None or voice(mine, i) is not None and voice(mine, i) == voice(theirs, j)

    pairs = {}
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, lite_keys, full_keys, autojunk=False).get_opcodes():
        if op == 'equal':
            pairs.update((i1 + k, j1 + k) for k in range(i2 - i1) if same(i1 + k, j1 + k))
        elif op == 'replace':
            j = j1
            for i in range(i1, i2):
                scored = [(difflib.SequenceMatcher(None, lite_keys[i], full_keys[jj]).ratio(), jj) for jj in range(j, j2)]
                score, best = max(scored, default=(0, None))
                if score >= LITE_CLOSE_MATCH and same(i, best):
                    pairs[i] = best
                    j = best + 1
    found = {i: expression(i, j) for i, j in pairs.items()}
    by_text = {}
    for j, text in enumerate(full_keys):
        by_text.setdefault(text, []).append(j)
    for i, text in enumerate(lite_keys):
        if found.get(i) is None:
            values = {expression(i, j) for j in by_text.get(text, ())} - {None}
            if len(values) == 1:
                found[i] = values.pop()
    expressions = {(mine[i][0], mine[i][1]): value for i, value in found.items() if value is not None}
    # A voice's colour: its full line's, else the one the full story gives that name most.
    usual = {}
    for j in range(len(theirs)):
        if voice(theirs, j):
            usual.setdefault(voice(theirs, j), Counter())[bubble_theme([c for c, _ in theirs[j][4]], full_sexes)] += 1
    themes = {}
    for i in range(len(mine)):
        name = voice(mine, i)
        if name is not None and (i in pairs or name in usual):
            themes[mine[i][0], mine[i][1]] = (bubble_theme([c for c, _ in theirs[pairs[i]][4]], full_sexes)
                                              if i in pairs else usual[name].most_common(1)[0][0])
    return expressions, themes


def signed(value):
    return value - 0x10000 if value > 0x7fff else value


def formatted_title(program, pc, argc):
    """The format string's address when the call's first argument is a format's result (5 then PUSH_R, "%s morning."
    for King of Diss's day cards), else None."""
    producer = argument_producers(program, pc, argc, every=True)[0]
    if producer is None or program.instructions[producer[0]].opcode != 0x21 or producer[0] == 0:
        return None
    call = program.instructions[producer[0] - 1]
    if call.opcode != 0x1f or call.operand >> 8 != 5:
        return None
    arguments = argument_producers(program, call.pc, call.operand & 255)
    first = arguments[0]
    if first is not None and first[1] is not None and signed(first[1]) < 0:   # a leading dynamic slot
        first = arguments[1] if len(arguments) > 1 else None
    return first[1] if first is not None else None


def argument_producers(program, pc, argc, every=False):
    """For each argument of the call at `pc`: (instruction index, value, which byte of a PUSH2 or None) when a constant
    push made it, else None; with `every`, (instruction index, None, None) for any other single push that made it.
    Traced back through the stack effects of straight-line code (STACK_EFFECTS), so a constant pushed before other
    arguments' arithmetic is still found; anything else ends the trace."""
    pending = list(range(1, argc + 1))                      # what the stack holds, bottom to top: argument numbers
    found = [None] * argc
    position = pc - 1
    while pending and position >= 0:
        instruction = program.instructions[position]
        effect = STACK_EFFECTS.get(instruction.opcode)
        if instruction.opcode == 0x1f:                      # a host call takes its arguments and pushes nothing
            effect = (instruction.operand & 255, 0)
        if effect is None:
            break
        pops, pushes = effect
        # A PUSH2 may also push a value below the arguments ("0, 40" before a title card's 40, 41, 25, 0).
        produced = [None] * max(0, pushes - len(pending)) + pending[max(0, len(pending) - pushes):]
        del pending[max(0, len(pending) - pushes):]
        if instruction.opcode == 0x1a and produced[0] is not None:
            found[produced[0] - 1] = (position, instruction.operand, None)
        elif instruction.opcode in (0x5a, 0x5b) and produced[0] is not None:
            found[produced[0] - 1] = (position, instruction.opcode - 0x5a, None)
        elif instruction.opcode == 0x1b:
            for half, (value, number) in enumerate(zip((instruction.operand & 255, instruction.operand >> 8), produced)):
                if number is not None:
                    found[number - 1] = (position, value - 256 if value > 127 else value, half)
        elif every and pushes == 1 and produced[0] is not None:
            found[produced[0] - 1] = (position, None, None)
        pending.extend([None] * pops)
        position -= 1
    return found


def expand_streams(program, library_data=None):
    """`program` with each compact dialogue stream (48: a data address; SHS_NEW_RULES_ENGINE.md section 7.1) written
    out as the New Rules calls it stands for, in a block after the code: the call becomes a jump there, and the block
    drops the call's argument, makes the calls and jumps back after it. The streams are static data, so this is exact.
    New instructions only follow the code, so no address moves. A read of the linked library's data (an address from
    `library_data`, its first word, on: the team battle passes three of its variables to the library) reads 0; with
    no `library_data` (the library runs beside the story) it stays."""
    from exp_runtime.decode.bytecode import BytecodeInstruction
    from kiwi_rewrite import word
    code = [(0x1a, 0) if library_data is not None and i.opcode == 0x40 and i.operand >= library_data
            else (i.opcode, i.operand) for i in program.instructions]
    for i in program.instructions:
        if i.opcode != 0x1f or i.operand >> 8 != STREAM:
            continue
        address = pushed_values(program, i.pc, 1)[0]
        if address is None:
            raise TranslateError(f'a dialogue stream at {i.pc} has no constant address')
        block = [(0x15, None)] + [(op, None if operand is None else word(operand))
                                  for op, operand in stream_calls(program.main_words, address)] + [(0x29, i.pc + 1)]
        code[i.pc] = (0x29, len(code))
        code.extend(block)
    if code == [(i.opcode, i.operand) for i in program.instructions]:
        return program
    instructions = tuple(BytecodeInstruction(pc, 0, op, operand) for pc, (op, operand) in enumerate(code))
    return decode_program(replace(program, instructions=instructions).to_bytes())


def stream_calls(words, address):
    """The New Rules calls (opcode, operand) one dialogue stream stands for (f.java a(): the commands, low nibble):
    0-5 a character speaks with that expression (40; box mode -4 or below is narration, 43), 6 narration (43) or a
    line under a name (41), 7 several characters under a name (42), 8 the stage (44/45), 9 a default expression (24),
    10 character property 630 (22), 11 the location (35), 12 engine mode 11 (47), 13 music (7), 14 a character's bounce
    (no SHS counterpart, left out), 15 the end."""
    out = []

    def push(*values):
        out.extend((0x1a, v) for v in values)

    def call(service, argc):
        out.append((0x1f, service << 8 | argc))

    def who(value):                                         # f.java b(): 0xFF is nobody
        return -1 if value & 0xff == 0xff else value & 0xff

    o = address
    while True:
        w = words[o]
        o += 1
        command = w & 15
        if command <= 5:
            mode, character, text = -(w >> 4 & 7), w >> 7 & 0xff, words[o]
            o += 1
            if mode <= -4:
                push(text); call(43, 1)
            elif mode in (-2, -3):
                push(mode, text, character, command); call(40, 4)
            else:
                push(text, character, command); call(40, 3)
        elif command == 6:
            if w >> 4 & 1:
                mode, character, name, text = -(w >> 5 & 7), who(w >> 8), words[o], words[o + 1]
                o += 2
                prefix = (mode,) if mode in (-2, -3) else ()
                push(*prefix, name, text, character); call(41, len(prefix) + 3)
            else:
                push(words[o]); call(43, 1)
                o += 1
        elif command == 7:
            count = w >> 7 & 7
            people = words[o:o + count]
            name, text = words[o + count], words[o + count + 1]
            o += count + 2
            push(name, text)
            for person in people:
                push(who(person), person >> 8 & 7)
            call(42, 2 + 2 * count)
        elif command == 8:
            count = 3 if w >> 4 & 1 else 2
            people = [who(part) for value in words[o:o + count] for part in (value, value >> 8)]
            o += count
            push(*people); call(44 if count == 2 else 45, len(people))
        elif command == 9:
            push(w >> 7 & 0xff, w >> 4 & 7); call(24, 2)
        elif command == 10:
            push(w >> 6 & 0xff, 630, w >> 4 & 3); call(22, 3)
        elif command == 11:
            push(w >> 4 & 7, w >> 7 & 63); call(35, 2)
        elif command == 12:
            push(11); call(47, 1)
        elif command == 13:
            push(w >> 4 & 15, 0); call(7, 2)
        elif command == 14:
            o += 1
        else:
            return out


def rhyme_families(library):
    """The library's rhyme pairs (its word table: pairs of string addresses from cat/fat to the RHYME_END string),
    grouped into families that rhyme: pairs sharing a word, and words alike once their first consonants go ("chat"
    and "rat", "school" and "tool"). Largest first, each in the table's order."""
    import casing
    base = library.previous_data_count
    texts = {address + base: text for address, text in casing.strings(library)}
    start = next(a for a, t in texts.items() if t == RHYME_PROMPT)
    words = library.main_words
    table = words.index(min(a for a in texts if a > start))          # the table starts with the first word's address
    pairs = []
    while texts.get(words[table]) != RHYME_END:
        pairs.append((texts[words[table]], texts[words[table + 1]]))
        table += 2
    return readable_families(rhyme_groups(pairs))


def readable_families(families):
    """The rhyme families without UNREADABLE_RHYMES' words, and without a family left with fewer than two."""
    families = [[w for w in family if w not in UNREADABLE_RHYMES] for family in families]
    return [family for family in families if len(family) >= 2]


def rhyme_groups(pairs):
    """Rhyming pairs grouped into families: pairs sharing a word, and words alike once their first consonants go.
    Largest first, each in the pairs' order."""
    rhyme = lambda word: re.sub(r'^[^aeiou]*(?=[aeiouy])', '', word.split('-')[-1]) or word
    family = {}
    order = []
    for pair in pairs:
        for word in pair:
            if word not in order:
                order.append(word)
    parent = {word: word for word in order}

    def root(word):
        while parent[word] != word:
            word = parent[word]
        return word
    for a, b in pairs:
        parent[root(b)] = root(a)
    for word in order:
        family.setdefault(rhyme(word), word)
        parent[root(word)] = root(family[rhyme(word)])
    groups = {}
    for word in order:
        groups.setdefault(root(word), []).append(word)
    return sorted(groups.values(), key=lambda group: -len(group))


def library_game(s, kind, index, library, player=True, music=False, entry=None):
    """The body replacing a call into the minigame library, then B = the result, as the library leaves it (a score, or
    the face's index): the speed disses as the Lite builds play theirs (speed_diss), Rhythm and beat boxing as SHS's
    word game (71), the face picker as SHS's portrait picker (78). With `entry`, a player that has the arena (SHS
    70(ARENA_QUERY)) plays the library's own game instead, unless the player skips it (arena_skip): the shim drops its
    frame, so the stack holds the story's arguments and return address as the call left them, and jumps to the entry
    in the linked library."""
    out = s.label()
    if entry is not None:
        own, play = s.label(), s.label()
        s.push(ARENA_QUERY); s.call(70, 1); s.push_result(); s.jump_if_zero(own)
        arena_skip(s, play, out)
        s.label(play)
        s.emit(0x22); s.jump(entry)
        s.label(own)
    if kind == 'rhyme':
        speed_diss(s, rhyme_rounds(library, index), player, music)
        s.label(out)
        return
    if kind == 'faces':
        # (title, subtitle, prompt, count, candidate characters, flag): the candidates' looks are the faces offered.
        # SHS's picker shows one line, so it takes the short prompt ("select your face.").
        s.arg(3); s.arg(4); s.arg(5); s.call(78, 3)
    else:
        banner, good, bad = WORDLESS_GAMES[kind]
        s.text(banner)
        if kind in GAME_DESCRIPTIONS:
            s.text(GAME_DESCRIPTIONS[kind])
        else:
            s.arg(s.argc - 1)                               # its intro text
        s.text('|'.join(good)); s.text('|'.join(bad)); s.push(LIBRARY_GAME_MS)
        if player:
            push_player(s)
        else:
            s.push(NARRATOR)
        s.push(1); s.push(WORD_GAME_REFRESH_MS)
        s.call(71, 8)
        # The result the story's own comparison wants, its target (the call's first argument) or short of it.
        reached = s.label()
        s.push_result()
        if kind == 'rhythm':
            s.select(1, RHYTHM_FIRST_HITS if index == 0 else RHYTHM_HITS, RHYTHM_MOST_HITS)
        else:
            s.push(LIBRARY_GAME_HITS)
        s.emit(0x0d); s.jump_if_nonzero(reached)
        s.arg(1); s.push(1); s.emit(0x51); s.emit(0x04); s.jump(out)
        s.label(reached)
        s.arg(1); s.emit(0x04)
        s.label(out)
        return
    s.push_result(); s.emit(0x04)                           # B, which the caller reads
    s.label(out)


def rhyme_rounds(library, index):
    """The index-th speed diss's rounds (SPEED_DISS_ROUNDS): (target, options, the rhyme's place among them). Each
    round is a target and one word of its rhyme family, among two or three words of other families; the pairs are
    dealt out in a fixed shuffle, so no two speed disses share a round."""
    import random
    families = rhyme_families(library)
    pairs = [(f[a], f[b]) for f in families for a in range(len(f)) for b in range(a + 1, len(f))]
    deal = random.Random(LIBRARY)
    deal.shuffle(pairs)
    family_of = {word: n for n, f in enumerate(families) for word in f}
    words = [word for f in families for word in f]
    rounds = []
    for target, rhyme in pairs[index * SPEED_DISS_ROUNDS:(index + 1) * SPEED_DISS_ROUNDS]:
        others = [w for w in words if family_of[w] != family_of[target]]
        options = deal.sample(others, 2 + len(rounds) % 2) + [rhyme]
        deal.shuffle(options)
        rounds.append((target, options, options.index(rhyme)))
    return rounds


def speed_diss(s, rounds, player=True, music=False):
    """A speed diss as the Lite builds play theirs: timed choices, "Flow: n/10 Miss: n/3, rhymes with `cat`", each the
    rhyme among non-rhymes, until ten hits or three misses (or the rounds run out). New Rules' right and wrong jingles
    follow each answer when the music is rendered (the answer hints know them). B = the hits, which the story reads
    against its own target (7). The rounds are written out one after another."""
    hits = s.rewriter.words([0, 0])
    misses = hits + 1
    end = s.label()

    def add(address):
        s.push(address); s.emit(0x40, address); s.push(1); s.emit(0x50); s.emit(0x3e); s.emit(0x15)

    for address in (hits, misses):
        s.push(address); s.push(0); s.emit(0x3e); s.emit(0x15)
    for target, options, answer in rounds:
        miss, done = s.label(), s.label()
        s.emit(0x40, hits); s.push(SPEED_DISS_HITS); s.emit(0x0d); s.jump_if_nonzero(end)
        s.emit(0x40, misses); s.push(SPEED_DISS_MISSES); s.emit(0x0d); s.jump_if_nonzero(end)
        s.text(SPEED_DISS_PROMPT); s.emit(0x40, hits); s.emit(0x40, misses); s.text(target.capitalize())
        s.call(0, 4)
        s.text(RHYME_BANNER); s.text('|'.join(option.capitalize() for option in options)); s.push_result()
        s.push(SPEED_DISS_MS); s.push(-1)                   # time out: no answer, a miss
        if player:
            push_player(s)
        else:
            s.push(NARRATOR)
        s.push(-1); s.push(1)
        s.call(1, 8)
        s.push_result(); s.push(answer); s.emit(0x0a); s.jump_if_zero(miss)
        add(hits)
        if music:
            s.push(MUSIC_BASE + RIGHT_TRACK); s.call(79, 1)    # SOUND_TRACKS
        s.jump(done)
        s.label(miss)
        add(misses)
        if music:
            s.push(MUSIC_BASE + WRONG_TRACK); s.call(79, 1)
        s.label(done)
    s.label(end)
    s.emit(0x40, hits); s.emit(0x04)                        # B, which the caller reads


def library_calls(program):
    """[(pc, entry, argument count)] of the program's calls into the linked library: a JUMP past its own code (after a
    SAVE_RETURN), its arguments dropped by the ADJUST_SP that follows."""
    end = len(program.instructions)
    out = []
    for k, i in enumerate(program.instructions):
        if i.opcode == 0x29 and i.operand >= end:
            after = program.instructions[k + 1] if k + 1 < end else None
            out.append((i.pc, i.operand, after.operand if after is not None and after.opcode == 0x19 else 0))
    return out


def build_query(rewriter, pc, argc, context):
    """32: (selector) -> New Rules' constants in R (R is only set by LOAD_R or a host call, so one LOAD_R each).
    Selector 1 answers 1, or 2 where it guards keyboard name entry (keyboard_guards); where it guards an arena round
    (arena_code), 2 when the player has the arena (SHS 70(ARENA_QUERY)), else 1."""
    arena = pc in context.get('arena_guards', ())
    answers = {**BUILD, **({1: 2} if pc in context['keyboard_guards'] else {})}

    def build(s):
        done = s.label()
        for selector, value in answers.items():
            other = s.label()
            s.arg(1); s.push(selector); s.emit(0x0a); s.jump_if_zero(other)
            if selector == 1 and arena:
                platform_one = s.label()
                s.push(ARENA_QUERY); s.call(70, 1); s.push_result(); s.jump_if_zero(platform_one)
                s.result(2); s.jump(done)
                s.label(platform_one)
            s.result(value); s.jump(done)
            s.label(other)
        s.result(0)
        s.label(done)
    rewriter.redirect(pc, ('build_query', 'arena' if arena else answers[1]), build)


def script_jump(rewriter, pc, offset):
    """34: (script, flag) -> SHS 10 for a story whose scripts sit `offset` above 25001, where SHS starts an episode:
    the scripts move down, and so does every script a jump names (constants, and Dancing Queen's table of 52 in
    25101's data, which only ever reach this call)."""
    rewriter.redirect(pc, ('script_jump', offset), lambda s: (
        s.arg(1), s.push(offset), s.emit(0x51), s.arg(2), s.call(RENAME[SCRIPT_JUMP], 2)))


def end_episode(rewriter, pc, argc, context):
    """28: (title, text, flag): New Rules' closing screen and end -> SHS's message panel, then the episode exit."""
    rewriter.redirect(pc, 'end', lambda s: (s.arg(1), s.arg(2), s.push(0), s.call(33, 3), s.call(7, 0)))


PANELS = {40, 41, 42, 43, 30, 11, 14, 49, 28}             # New Rules calls that put up a panel the player answers


def game_transitions(program, rounds, library):
    """The engine-mode-11 calls (47(11), SHS transition 20) whose transition would fall just before a game. SHS 16
    queues the transition for the end of the next panel, so it shows between the panel after the call and what comes
    next; where that is a word-game round (`rounds`: function starts) or a call into the linked library (`library`:
    call PCs, its games and face picker), the call is dropped (owner, 2026-10-25: no transition into a picker or a
    game). Followed along straight-line code and unconditional jumps; location changes show nothing of their own."""
    instructions = program.instructions
    index = {i.pc: k for k, i in enumerate(instructions)}
    found = set()
    for k, i in enumerate(instructions):
        if not (i.opcode == 0x1f and i.operand >> 8 == 47 and pushed_values(program, i.pc, i.operand & 255)[:1] == [11]):
            continue
        j, seen, panels = k + 1, set(), 0
        while j < len(instructions) and j not in seen:
            seen.add(j)
            x = instructions[j]
            if x.pc in library or (x.opcode == 0x29 and x.operand in rounds):
                if panels == 1:
                    found.add(i.pc)
                break
            if x.opcode == 0x29 and x.operand in index:
                j = index[x.operand]
                continue
            if x.opcode == 0x33 or (x.opcode == 0x1f and x.operand >> 8 in PANELS and panels == 1):
                break
            if x.opcode == 0x1f and x.operand >> 8 in PANELS:
                panels += 1
            j += 1
    return found


def transition(rewriter, pc, argc, context):
    """47: (engine mode). The paired stories show SHS's transition 20 where New Rules sets mode 11, except where it
    would fall just before a game or the face picker (game_transitions)."""
    if pc in context['quiet_transitions']:
        rewriter.redirect(pc, 'drop', lambda s: s.result(0))
        return

    def build(s):
        other = s.label()
        s.arg(1); s.push(11); s.emit(0x0b); s.jump_if_nonzero(other)
        s.push(20); s.call(16, 1)
        s.label(other); s.result(0)
    rewriter.redirect(pc, 'transition', build)


def pushed_values(program, pc, argc):
    """The call's arguments when each was pushed as a constant right before it (None for any that wasn't)."""
    values, position = [], pc - 1
    while len(values) < argc and position >= 0:
        instruction = program.instructions[position]
        pushes = pushes_block(program, position) if instruction.opcode == 0x29 else None
        if pushes is not None:                              # read_lite's two full pushes in place of a PUSH2
            values.extend(reversed(pushes))
        elif instruction.opcode == 0x1a:
            values.append(instruction.operand - 0x10000 if instruction.operand > 0x7fff else instruction.operand)
        elif instruction.opcode == 0x1b:
            low, high = instruction.operand & 255, instruction.operand >> 8
            values.extend([high - 256 if high > 127 else high, low - 256 if low > 127 else low])
        elif instruction.opcode in (0x5a, 0x5b):
            values.append(instruction.opcode - 0x5a)
        else:
            break
        position -= 1
    values = values[:argc]
    return [None] * (argc - len(values)) + values[::-1]


def pushes_block(program, position):
    """The values a JUMP at `position` pushes when it enters a block of constant pushes that jumps back to the next
    instruction (read_lite's replacement for a PUSH2 holding text), in push order; else None."""
    instructions = program.instructions
    target = instructions[position].operand
    if not position < target < len(instructions):
        return None
    values = []
    for instruction in instructions[target:]:
        if instruction.opcode == 0x1a:
            values.append(instruction.operand - 0x10000 if instruction.operand > 0x7fff else instruction.operand)
        elif instruction.opcode == 0x29 and instruction.operand == position + 1 and values:
            return values
        else:
            return None
    return None


def constant_text(program, rewriter, pc, index, argc):
    """The text of argument `index` when it is pushed as a constant before the call, else None."""
    address = pushed_values(program, pc, argc)[index - 1]
    if address is None:
        return None
    words = program.main_words
    if not 0 <= address < len(words):
        return None
    out = bytearray()
    for w in words[address:address + 200]:
        for byte in (w >> 8, w & 255):
            if byte == 0:
                return out.decode('latin-1')
            out.append(byte)
    return None


HANDLERS = {40: dialogue, 41: named_dialogue, 42: named_dialogue, 43: narration, 11: choice, 12: begin_choice, 13: add_option, 14: show_choice,
            49: text_entry, 30: title_card, 35: location, 7: music, 25: look, 26: copy_look, 24: default_expression,
            5: format_text, 28: end_episode, 47: transition, 32: build_query,
            20: owned_number, 21: owned_number, 22: owned_number, 23: owned_number}
