"""Unread marks (ROADMAP 3.65; owner, 2026-12-06, from a tester's idea): how much of an episode the player has read.

The read-lines record (F4, Session.line_key / option_key) keeps each line shown and each answer picked as
`script:(pc << 32 | crc32)`, the crc32 of the line's text as written (before names go in) or of b'picked:' and the
answer. An episode's whole is found without playing it: a pass over each of its scripts follows every text to the calls
that show a line (services 13, 15, 37, 65, 76; a message panel, 33) or make an answer (1's `a|b|c`, 3), through a
routine's parameters, the KiWi rewriter's trampolines and shims (a jump carries the stack), and words stored in memory.
The two are matched by text, not by call: a text shown from two places counts once.

What the pass can't see, the count leaves out: a line built while playing (the score lines' "You have earned 50 out
of 100 Points", a survey's answers), and an answer with a name in it ($USR: the record keeps it with the name put in).
Those are read without counting. Nor are the survey offer, its thank-you and the link questions that plug another game
(Skip Promos' Surveys & Link Questions answers them; ROADMAP 3.51) counted: none is needed to read an episode whole. Every line can be counted, including the other branches' and a bonus scene's, so an
episode is fully read only once all of it has been seen, over as many playthroughs as that takes.

The translated stories count too (ROADMAP 3.66, 2026-12-09): their lines go through say routines, trampolines and shims
the pass follows, and BREW's ('07, '08) long lines are counted as the pieces they're shown as (split_long). Played
against explored runs, every line read of 16 '07, '08, New Rules and '11 episodes is counted but '11's quiz questions
and money lines (built while playing). Fall '06 and Surviving Hollywood, calendar sims that build much of their text while
playing, count too (2026-12-09): only their whole lines (BUILT_PACKS), BREW's bracketed lines as shown (bare), its speech
with asides as its parts and its event openers with or without their dots; 75-80% of the lines read in 12 explored runs
of each are counted, the rest built while playing (scores, grades, dates, results). Checked against the g54's record
(2026-12-06): all 2,078 read lines of 18 High School Story, Cause of Death, X360 and Claire Hart episodes are in their
counts.

A count takes about 70 ms on a PC, most of it reading the episode, so it is made once on a background thread and kept
in the library's `derived` folder by the episode's id (its file's hash)."""
import bisect
import logging
import re
import struct
import threading
from collections import OrderedDict
from pathlib import Path
from typing import NamedTuple
from zlib import crc32

from .brew_services import BREW_MINIGAMES_QUERY
from .cutscene_spec import CUTSCENE_QUERY
from .hss_services import CAST_COUPLES_QUERY, DATE_SALVAGE_QUERY, HSS_BUBBLES_QUERY
from .shs11_services import SHS11_MINIGAMES_QUERY
from .story_object_services import STORY_OBJECT_QUERY
from .x360_services import X360_BATTLE_QUERY, X360_MINIGAMES_QUERY

COUNT_VERSION = 16          # the pass's version: a new one counts every episode again (2: ROADMAP 3.66's pass; 3: 3.51's
                            # survey offers and link questions left out; 4: BREW's and Hollywood's bracketed twins, the sims;
                            # 5: a split episode's pack menus left out; 6: scripts nothing schedules left out; 7: the
                            # writers' debug lines left out; 8: more of them; 9: a survey's
                            # failed connection left out; 10: speakers' numbers taken for texts,
                            # templates and code nothing reaches left out; 11: answers never shown left out, the bubble
                            # game counted as the other mini-games are; 12: the second menu of High School Story's ad;
                            # 13: a test menu, a tutorial and an unused text of three SHS stories, UNSHOWN;
                            # 14: parts whose number is never given, never_given;
                            # 15: the panel that stands in for Claire Hart's story pictures;
                            # 16: scenes of Battle of the Schools, Volume One and Volume 4 nothing starts, UNSHOWN)
# Packs whose lines aren't counted: none since 2026-12-09 (Fall '06 and Surviving Hollywood count with BUILT_PACKS' rule).
# Kept so that one can be switched off again.
UNCOUNTED_PACKS = frozenset()
PICKED_SALT = b'picked:'    # runtime.PICKED_SALT
# BREW's stories ('08, '07, Fall '06) show a line longer than LONGEST_LINE as several, split at sentence ends while playing:
# tools/translate/brew.py's split_long, whose rule this repeats (a whole line that long is never shown).
PAGED_PACKS = frozenset({31000, 31100, 31200})
LONGEST_LINE = 190
# A BREW story's narration that opens an event, short and ending in one stop, is shown ending in three (brew.py's dots:
# `After class.` as `After class...`, only while the event's badge is up): either form reads the line. 60 characters is
# dots' limit (OPENER_WORDS); a few more only add aliases that never come.
OPENER_DOTS = 64
# BREW's stories show a line wholly in brackets bare (narration loses them, a thought gets SHS's own: tools/translate/brew.py's
# say): their data holds both `(X)` and `X`, and only `X` is ever shown, so the bracketed twin isn't counted (it would keep
# the episode from being fully read). Surviving Hollywood shows the player's bracketed page bare and the narrator's as it
# is (shw_full.py's page), so either can show: neither twin counts there.
BRACKET_PACKS = frozenset({31000, 31100, 31200})
# Claire Hart's cases tell a hidden-object round played with the real rounds off as one line (claire_hart.py's round_line).
# With them on, as they start, it never shows, so it isn't counted: every case stopped at 99% (the walks, 2026-12-29).
# Service 70's selectors that ask whether the player has a translated game's own mini-games (all follow the one switch,
# Session.nr_arena); the ones about High School Story's Cast Couples and Date Salvage, which are off unless turned on; and
# the opcodes from the answer to the test where X360's and High School Story's scripts keep it in a word first.
MINIGAME_QUERIES = frozenset({200, X360_MINIGAMES_QUERY, CUTSCENE_QUERY, SHS11_MINIGAMES_QUERY, BREW_MINIGAMES_QUERY,
                              X360_BATTLE_QUERY, HSS_BUBBLES_QUERY})        # (200: engine.NR_ARENA_QUERY)
OFF_BY_DEFAULT = frozenset({CAST_COUPLES_QUERY, DATE_SALVAGE_QUERY})
# ...and what one game's player always answers yes: whether it draws story-object pictures, which Cause of Death's does
# (cod/services.py). The message panels for one that can't held 153 of Claire Hart's 158 cases one line short (the walks, 2026-12-31).
ALWAYS_THERE = {'cod': frozenset({STORY_OBJECT_QUERY})}
KEPT_ANSWER = [0x21, 0x03, 0x1A, 0x07, 0x3E, 0x15, 0x29, 0x40, 0x1A]
ROUND_LINE_PACKS = frozenset({31500, 31900})
ROUND_LINE = re.compile(r'I searched (?:(?:the )?[A-Z0-9][^,!?]*?|the [a-z]{8,}|(?:my|our) [^,.!?]{1,40}?)(?: and found the [^!?]+)?\.')
EITHER_BRACKET_PACKS = frozenset({31700})
# '07's Chapter 1 captions (a time and a place, 1.1 to 1.3), by checksum: shown as the next message's time badge
# (tools/translate/brew.py's caption_badge), so never as a line, which held the three at 95% (the walks, 2026-12-29).
CAPTIONS = frozenset({
    0x02f9a3a5, 0x051a2f95, 0x0f99a7f9, 0x10eb3c58, 0x1e14952b, 0x2030cd43, 0x229a0aec, 0x24db7c0b, 0x279cc875,
    0x3305d0e3, 0x3c2d9a35, 0x4377daef, 0x4876d5d9, 0x49aae425, 0x4f2d9365, 0x564d7906, 0x58615f58, 0x7c1b593f,
    0x81c854c5, 0x8387a6da, 0x8dda43d3, 0x9aacfe32, 0xa833785f, 0xacd934ee, 0xad051c7c, 0xbb96912c, 0xc260cd4f,
    0xcf9159e6, 0xd9af07f5, 0xdbb43b34, 0xde0ed71b, 0xde8b0671, 0xef837ec5, 0xf2438aad, 0xf784c724,
})
# SHS '11 (31600), by checksum: whole texts whose address is also a speaker's number (32, 37, 38), which its say routine
# passes in the same place as a text: never shown, in Foreign Exchange and Lost Recipe (the walks, 2026-12-29).
# ...and by story, (pack, episode), where another one of its pack may show the same text: '08's MASH 4 (a speaker's number
# again), New Rules' From Europe With Love (a line for the game's other build) and Ballot Breakup, whose script never
# gives a grade low enough for its line (audit WLK-5 to 7, 2026-12-30).
# ...the 100% walk's (2026-12-31): Fall '06's text at a speaker's number (2) and the weekday it plans a party by,
# and 13 of its lines for a taste, a girlfriend or a grudge nobody has (its three girls like horror films 20 or 80, never the
# 50 eight lines at the movies ask for, and never think less of the player's clothes than 20, which three at the mall do);
# The Bright Lights' job tutorial, offered only while the quest journal's own hasn't been given, which the first morning
# always gives, before any job; and
# Invisible Man's menu for its makers' tests of the minigames, a scene nothing starts. An answer's checksum has its
# PICKED_SALT, as in the read-lines record.
# ...and what 10 stories keep for a third outcome of a choice of two that has no clock (the rows from 101 on: `Spencer
# freezes, wordless...`): no answer gives it, and no time runs out.
# ...and the last such scenes (2026-12-31): the days Battle of the Schools' timetable, one list its first script keeps,
# never gives (Girl: parts 23, 25 and 102; Guy: 23, 25 and 98); Volume 4's `else` after three questions, one of which is
# always still to ask; and Volume One's note of where a scene goes, for a part 9 its scripts never set.
UNSHOWN = {31600: frozenset({0x553e41c4, 0x67c8f2b9, 0xac6b09e1}), (31100, 79): frozenset({0x972ec510}),
           (31300, 12): frozenset({0x3a9c780b}), (1101, 7): frozenset({0x77d02d08}),
           (31200, 1): frozenset({0xba262f0e, 0x59f1ea6c, 0x441af89a, 0xd0c7dbb0, 0xc90a50d4, 0xaf74994a, 0xc4eaeaad,
                                  0x4566c46f, 0xd1a7289a, 0x86e3dbd7, 0x1792f8e0, 0x3a8ced41, 0x60734617, 0x9a6d81c2,
                                  0x9001c471}),
           (31700, 1): frozenset({0x213f2435, 0x139b5a10, 0xe8fd5235, 0x5b740fd1, 0xd6aa88fa}),
           (31100, 22): frozenset({0x37301ea7, 0x49780dd9, 0x0c9aa7bc, 0xcae0c87f, 0x028df70d, 0xed904b20, 0x1810a4bd,
                                   0x26eb65ff, 0xaaf95f4b, 0x7287db2d, 0x8fd409ed, 0x024af376}),
           101: frozenset({0x393b3cc0, 0xaf1d7dfe, 0xe550e214, 0x28b7adc5, 0x1d9de8d0, 0xab9bfda9, 0x352b5eee,
                           0x3641a5bf, 0x6ec9bdf7, 0x2775414e,
                           0x2100f6d9, 0x32156103, 0x42e1b607, 0x43bd6f78, 0x684e6909, 0x6b3a75d3, 0x7005ba46,
                           0xa8a51cf3, 0x2324d7d3, 0xd7669ede}),
           1501: frozenset({0x56cef3ce, 0xd701d484, 0xbcdc87b7}), (20000, 4): frozenset({0x2d410743, 0x11d88691}),
           (2001, 40): frozenset({0xa52b13c2, 0xd056ec85, 0x849b1da3}), (7, 2004): frozenset({0xad90fb50}),
           (7, 2012): frozenset({0xec9a6dc6, 0xdfaac393, 0x15858496}),
           (7, 9003): frozenset({0xa4feccd1, 0x77f2ca71, 0x0c018dbd}),
           (300, 314): frozenset({0xb84553a6, 0x97bf7ef8, 0x1e32e856, 0x0f2146f7, 0xa0c797de, 0xf894788a, 0x3d10261b,
                                  0x281068a9, 0x31c675aa, 0x34267728, 0x34eee3b4, 0x4e06f846, 0x51882dd9, 0x55e2b1d5,
                                  0x61aeee32, 0x6dd6799d, 0x6f143597, 0x7372ca19, 0x755dd2e5, 0x7ddb8dc2, 0x82808089,
                                  0x8d4204fa, 0x905442bb, 0xa40fc65e, 0xa903d178, 0xc5f553cb, 0xc72ee2e0, 0xc7986446,
                                  0xdbec2630, 0xddf36038, 0xeb774f20, 0xf6ecc473}),
           (300, 315): frozenset({0x046d3dae, 0x281068a9, 0x31c675aa, 0x34267728, 0x34eee3b4, 0x389cb308, 0x47d64682,
                                  0x5940c8b2, 0x5d145bd4, 0x61aeee32, 0x6dd6799d, 0x6f143597, 0x7372ca19, 0x7ddb8dc2,
                                  0x7f62c834, 0x82808089, 0x905442bb, 0xa490bab7, 0xa903d178, 0xc5f553cb, 0xc72ee2e0,
                                  0xc7986446, 0xdbec2630, 0xeb774f20, 0xf6ecc473})}
# Fall '06 and Surviving Hollywood, calendar sims that build much of their text while playing (ROADMAP 3.66): their scripts
# hand the pass format templates (`%s seems to be trying to get my attention.`, filled in as shown) and pieces of other lines
# cut from inside them (`es and gentlemen!`, `, right?`), which never show as written. Only a text that reads as a whole
# line counts there (_whole); one left out is still read, uncounted.
BUILT_PACKS = frozenset({31200, 31700})
FORMAT_CODE = re.compile(r'%\d*[sdcu]')
WHOLE_START = re.compile(r"[A-Z0-9(\"'$*]|\.\.\.")
SENTENCE_END = re.compile(r'(?<!Mr\.)(?<!Ms\.)(?<!Mrs\.)(?<!Dr\.)(?<=[.!?])\s+')
LINES = frozenset({13, 15, 37, 65, 76})
SPEAKERS = 128              # a line call's second word under this is its speaker's number, not a text's address (line_refs)
PANEL, MENU, OPTION = 33, 1, 3
SCHEDULE = 10               # service 10 (script, flag): schedules the next script (ENGINE_ABI)
START_SCRIPT = 25001        # runtime.Session's first script
NUMBER_GET, NUMBER_SET = (45, 55), (44, 54)     # the services that read and set a story's numbers (never_given)
PART_NUMBERS = 1000, 9999   # the numbers a story keeps its parts and its scores in, less those the engine writes itself:
ENGINE_NUMBERS = 3000, 3001
OPTION_DETAIL = '\x1f'      # engine.OPTION_DETAIL
MAX_DEPTH = 8               # how many hops (a parameter, a stored word) a text is followed back
MAX_PASSES = 4              # passes over a script while jumps back carry new stacks (_Script.scan)
MAX_ANY = 64                # a merged word keeps at most this many alternatives, else it's unknown
MAX_CARRIED = 256           # different stacks kept for one jump target; past that, more are merged into one
MAX_STACK = 256             # words of the stack the pass keeps, from the top: calls and services read near the top, and a
                            # script that never clears it (a user's test story, 2026-12-12: 2,750 words at 3,100 jump targets) ran
                            # the count past 5 GB


class Count(NamedTuple):
    """An episode's countable lines and answers, each a frozenset of the crc32s its read-lines keys end in; `aliases`,
    (crc32, crc32) pairs: a line read in another form that counts as its line (BREW's event openers: OPENER_DOTS)."""
    lines: frozenset
    answers: frozenset
    aliases: frozenset = frozenset()

    @property
    def total(self):
        return len(self.lines) + len(self.answers)


def counted(record):
    """Whether an episode's lines are counted (not one of UNCOUNTED_PACKS')."""
    return (record.get('pack_id') or 0) not in UNCOUNTED_PACKS


def _s16(value):
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def _merged(stacks, shared=None):
    """The stack code reached by several jumps (or a jump and the code above it) starts with, matched from the top (a call
    takes its arguments from there) as deep as the shallowest that isn't empty (an empty one is a path the pass lost track
    of): their word where they all agree, else ('any', {words}), any of them. New Rules' say call is reached from one
    branch per style word, each carrying the same text; '11's lines go through a shim many call sites jump to, each with
    its own text (ROADMAP 3.66). (Not as deep as the deepest: a loop's stack would grow with every pass.)
    `shared`: one copy of each ('any', {words}) value for a script's pass, so the stacks kept at every jump target hold
    that copy (iPad, 2026-12-20: HSS's Matchmaker 1 kept 12,234 stacks holding 1.12 million copies of 9,685 values, about
    1.6 GB while it was counted, and iOS closed the app)."""
    stacks = [stack for stack in stacks if stack] or stacks
    depth = min(len(stack) for stack in stacks)
    tops = [stack[len(stack) - depth:] for stack in stacks]
    merged = []
    for index, word in enumerate(tops[0]):
        if all(top[index] == word for top in tops[1:]):
            merged.append(word)
            continue
        words = set()
        for top in tops:
            other = top[index]
            words.update(other[1] if other and other[0] == 'any' else (other,))
            if len(words) > MAX_ANY:
                break
        words.discard(None)
        if words and len(words) <= MAX_ANY:
            value = ('any', frozenset(words))
            merged.append(value if shared is None else shared.setdefault(value, value))
        else:
            merged.append(None)
    return merged


def starts_text(program, address, blank=False):
    """Whether a text of the script's data starts at `address`: the end of another before it, and (unless `blank`) something
    to read there."""
    data = program.main_words
    return 0 < address < len(data) and (blank or bool(data[address] >> 8 & 0xFF)) and not data[address - 1] & 0xFF


def never_given(programs):
    """{script: {pc}} of the tests and cases that wait for a value the episode never gives the number they ask. When Howard
    Met's part 6 (the Winter Formal), a day of Crosstown Races 2 and most of Homecoming, The Dance (147 lines) wait so: their
    scripts set the number to other values, or only to 0 (the 100% walk, 2026-12-31). Only for a number every script sets
    with plain values and hands to nothing else but a line, where the same word is a text's address; 0 is what one starts at."""
    given, other = {}, set(ENGINE_NUMBERS)
    word = lambda i: (_s16(i.operand) if i.opcode == 0x1A else 0 if i.opcode == 0x5A else 1 if i.opcode == 0x5B
                      else None)
    service = lambda i: i.operand >> 8 if i.opcode == 0x1F else None
    for program in programs.values():
        code = program.instructions
        for at, pushed in enumerate(code):
            if pushed.opcode != 0x1A or not PART_NUMBERS[0] <= pushed.operand <= PART_NUMBERS[1]:
                continue
            number, after = pushed.operand, code[at + 1:at + 7]
            if after and service(after[0]) in NUMBER_GET:
                continue
            if len(after) > 1 and service(after[1]) in NUMBER_SET and word(after[0]) is not None:
                given.setdefault(number, {0}).add(word(after[0]))
                continue
            called = next((i for i in after if i.opcode not in (0x1A, 0x1B, 0x5A, 0x5B)), None)
            if called is None or not (service(called) in LINES or called.opcode == 0x29 and starts_text(program, number)):
                other.add(number)       # (New Rules says its lines through a routine of its own)
    shut = {}
    for script, program in programs.items():
        code, found = program.instructions, set()
        for at in range(1, len(code) - 4):
            number = code[at - 1].operand
            if (service(code[at]) not in NUMBER_GET or code[at - 1].opcode != 0x1A or number in other
                    or number not in given or code[at + 1].opcode != 0x21):
                continue
            test = code[at + 2:]
            if test[0].opcode == 0x03:          # a table of cases
                for case in test[1:]:
                    if case.opcode != 0x5C:
                        break
                    if case.operand & 0xFF not in given[number]:
                        found.add(case.pc)
            elif (word(test[0]) is not None and word(test[0]) not in given[number]
                  and (test[1].opcode, test[2].opcode) == (0x0A, 0x2B)):        # (== value, else jump)
                found.add(test[2].pc)
        if found:
            shut[script] = found
    return shut


def reachable(program, shut=frozenset(), there=frozenset()):
    """The pcs of a script's instructions that some way through it can come to: past a jump, only its target; past a test,
    both ways unless the word it tests is a constant pushed right above it. A call's return address counts as come to
    whether 0x42 puts it there or a trampoline's push of the site that jumped to it (tools/translate's rewriter). The New Rules
    stories keep the first form of their mini-games' menus behind the jump to the ones that replaced them, and a few
    stories keep a test menu or a line behind `if (0)`: counted, 53 episodes couldn't be read whole (2026-12-29). Four of
    the originals have `if (answer = 1)` for `==`, whose other way never plays: The Reluctant Matchmaker, Holiday
    Interlude, Far From Home 2 and Volume 10.
    The add-on games' own mini-games (MINIGAME_QUERIES) count as there, as they are unless Per-Game Settings has them off: the
    choices that stand in for them, King of Diss's and Dancing Queen's 121 rhymes to pick, say, don't count. Neither does what only High School Story's own switches add.
    `shut`: the tests and cases never_given found, which never go their way; `there`: ALWAYS_THERE's for the game."""
    code = {i.pc: i for i in program.instructions}
    targets = set()
    for i in program.instructions:
        if i.opcode in (0x28, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E):
            targets.add(i.pc + _s16(i.operand))
        elif i.opcode == 0x29:
            targets.add(i.operand)
        elif i.opcode == 0x5C:
            targets.add(i.pc + (i.operand >> 8))

    def answer(pc):
        """What the service 70 call pushed at `pc` answers by default (True or False), or None where that isn't settled."""
        asked, call = code.get(pc), code.get(pc + 1)
        if asked and call and asked.opcode == 0x1A and (call.opcode, call.operand) == (0x1F, 70 << 8 | 1):
            return True if asked.operand in MINIGAME_QUERIES | there else False if asked.operand in OFF_BY_DEFAULT else None
        return None

    def tested(pc):
        """The truth of the constant the test at `pc` takes, or None when it isn't one."""
        negated = False
        while pc not in targets:
            pushed = code.get(pc - 1)
            if pushed is None:
                return None
            if pushed.opcode == 0x1A:
                return bool(pushed.operand) != negated
            if pushed.opcode == 0x21:       # a service's answer
                truth = answer(pc - 3) if not targets & {pc - 2, pc - 1} else None
                return truth if truth is None else truth != negated
            if pushed.opcode in (0x0A, 0x0C) and [
                    code[at].opcode if at in code else None for at in range(pc - 10, pc - 1)] == KEPT_ANSWER:
                truth, asked = answer(pc - 12), code[pc - 2].operand
                if truth is None or (pushed.opcode, asked) not in ((0x0A, 1), (0x0C, 0)):       # (== 1, > 0)
                    return None
                return truth != negated
            if pushed.opcode in (0x5A, 0x5B):
                return (pushed.opcode == 0x5B) != negated
            if pushed.opcode not in (0x13, 0x3E):       # (not; a store, which leaves the word it wrote)
                return None
            negated = negated != (pushed.opcode == 0x13)
            pc = pushed.pc
        return None

    reached, todo = set(), [0]
    while todo:
        pc = todo.pop()
        while pc in code and pc not in reached:
            reached.add(pc)
            op, arg, following = code[pc].opcode, code[pc].operand, pc + 1
            if op == 0x28:
                following = pc + _s16(arg)
            elif op == 0x29:
                following = arg
            elif op == 0x42:
                todo.append(pc + 2)
            elif op == 0x1A and arg in code and code[arg].opcode == 0x29 and code[arg].operand == pc:
                todo.append(arg + 1)        # (a trampoline names the site that jumped to it)
            elif op in (0x33, 0x43):
                break
            elif op in (0x2A, 0x2B, 0x2C, 0x2D, 0x2E):
                target, truth = pc + _s16(arg), False if pc in shut else tested(pc) if op != 0x2E else None
                if truth is None:
                    todo.append(target)
                elif truth == (op in (0x2A, 0x2C)):
                    following = target
            elif op == 0x5C and pc not in shut:
                todo.append(pc + (arg >> 8))
            pc = following
    return reached


class _Script:
    """One script's pass. A value on the symbolic stack is ('c', n) a constant, ('l', k, r) word k of routine r's frame (a
    parameter when k <= -3), ('m', a) the word at data address a, ('any', {values}) one of those (paths merged), or None.
    A frame word keeps the routine it was read in: a jump carries the stack on to code past another routine's start (the
    KiWi rewriter's trampolines), where the frame is still the first routine's (ROADMAP 3.66: '07's say routine gets its
    text so, from routine 146 through 6886)."""

    def __init__(self, program, sim=False, shut=frozenset(), there=frozenset()):
        self.program = program
        # (a calendar sim's routines are entered in ways `reachable` doesn't follow, and see line_refs)
        self.speakers = 0 if sim else SPEAKERS
        self.reached = {i.pc for i in program.instructions} if sim else reachable(program, shut, there)
        self.entries = {}               # pc -> {stack (a tuple): None} that jumps carry there, kept across passes
        self.calls = {}                 # a routine's first pc -> [its callers' stacks, without the return address]
        self.stores = {}                # data address -> {(value, pc)}
        self.yields = []                # (pc, service, args, or None when the count of them isn't known)
        self.routines = sorted(i.pc for i in program.instructions if i.opcode == 0x48)
        self.memo = {}
        self.shared = {}                # _merged's one copy of each ('any', ...) value
        self._data = None

    def text(self, address):
        """The text at a data address (main words, the gap, the extra bank: KiwiVM._segment_data), or None."""
        if self._data is None:
            p = self.program
            self._data = list(p.main_words) + [None] * p.gap_count + list(p.extra_words)
        data = self._data
        if not 0 <= address < len(data):
            return None
        out = bytearray()
        for index in range(address, len(data)):
            word = data[index]
            if word is None:
                return None
            for byte in (word >> 8 & 0xFF, word & 0xFF):
                if byte == 0:
                    return out.decode('latin-1')
                out.append(byte)
        return None

    def bracketed(self):
        """Every text in the script's data that is wholly in brackets, without them."""
        p = self.program
        raw = b''.join(struct.pack(f'>{len(words)}H', *(word & 0xFFFF for word in words)) + b'\0\0'
                       for words in (p.main_words, p.extra_words))
        return {text.decode('latin-1') for text in BRACKETED.findall(raw)}

    def scan(self):
        """Pass over the script again while a jump back to code already passed carries it a stack it hadn't (ROADMAP
        3.66: '11's lines go through a shim near the start that sites further on jump back to)."""
        for _ in range(MAX_PASSES):
            self.calls, self.stores, self.yields, self.memo = {}, {}, [], {}
            self._again = False
            self._pass()
            if not self._again:
                return

    def _carry(self, target, stack, pc):
        """A jump at `pc` carries `stack` to `target`."""
        carried = self.entries.setdefault(target, {})
        stack = tuple(stack[-MAX_STACK:])
        if stack not in carried:
            if len(carried) >= MAX_CARRIED:
                return                  # (bounded: what's carried there already stands for the rest)
            carried[stack] = None
            if target <= pc:
                self._again = True

    def _pass(self):
        stack, a, b, result, stopped = [], None, None, None, False
        by_pc = {i.pc: i for i in self.program.instructions}
        for instruction in self.program.instructions:
            op, arg, pc = instruction.opcode, instruction.operand, instruction.pc
            if pc not in self.reached:
                stopped = True
                continue
            if len(stack) > 2 * MAX_STACK:
                del stack[:-MAX_STACK]
            if pc in self.entries:
                stack = _merged([list(carried) for carried in self.entries[pc]] + ([] if stopped else [stack]), self.shared)
            elif stopped:
                stack = []
            stopped = False
            if op == 0x01:
                a = ('c', _s16(arg))
            elif op in (0x03, 0x04):
                value = stack.pop() if stack else None
                a, b = (value, b) if op == 0x03 else (a, value)
            elif op == 0x05:
                a = stack[-1] if stack else None
            elif op in (0x07, 0x08):
                stack.append(a if op == 0x07 else b)
            elif op in (0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x11, 0x12, 0x50, 0x51, 0x52, 0x53, 0x54):
                del stack[-2:]
                stack.append(None)
            elif op == 0x13:
                del stack[-1:]
                stack.append(None)
            elif op == 0x24:
                value = stack.pop() if stack else None
                stack.append(('c', -value[1]) if value and value[0] == 'c' else None)
            elif 0x15 <= op <= 0x19:
                count = arg if op == 0x19 else op - 0x14
                del stack[max(0, len(stack) - count):]
            elif op == 0x1A:
                stack.append(('c', _s16(arg)))
            elif op == 0x1B:
                stack.extend(('c', byte - 0x100 if byte > 0x7F else byte) for byte in (arg & 0xFF, arg >> 8))
            elif op == 0x1C:
                stack.append(stack[-1] if stack else None)
            elif op in (0x1E, 0x1F):
                count = (arg & 0xFF) if op == 0x1F else (result[1] if result and result[0] == 'c' else None)
                known = count is not None and 0 <= count <= len(stack)
                self.yields.append((pc, arg >> 8 if op == 0x1F else arg,
                                    tuple(stack[len(stack) - count:]) if known else None))
                if count:
                    del stack[max(0, len(stack) - count):]      # (KiwiVM.resume takes them off)
                result = None
            elif op == 0x20:
                result = ('c', _s16(arg))
            elif op == 0x21:
                stack.append(result)
            elif op in (0x22, 0x46):
                stack = []
            elif op == 0x23 or 0x5F <= op <= 0x62:
                stack.append(None)          # (a frame word's address)
            elif op in (0x2A, 0x2B, 0x2E):
                del stack[-1:]
                self._carry(pc + _s16(arg), stack, pc)          # (a branch: a jump by `arg`)
            elif op in (0x2C, 0x2D):
                self._carry(pc + _s16(arg), stack, pc)          # (...that keeps the word it tests)
            elif op == 0x28:
                self._carry(pc + _s16(arg), stack, pc)
                stopped = True
            elif op == 0x29:
                target = by_pc.get(arg)
                if target is not None and target.opcode == 0x48:
                    # A call: the return address on top (0x42's, or a trampoline's site), the arguments under it. A
                    # trampoline's never falls through to the next instruction (the next trampoline).
                    self.calls.setdefault(arg, []).append(stack[:-1])
                    returns = stack.pop() if stack else None
                    stopped = not (returns and returns[0] == 'ret')
                else:
                    self._carry(arg, stack, pc)
                    stopped = True
            elif op == 0x3E:
                value = stack.pop() if stack else None
                address = stack.pop() if stack else None
                if address and address[0] == 'c':
                    self.stores.setdefault(address[1], set()).add((value, pc))
                stack.append(value)
            elif op == 0x3F:
                if stack:
                    value = stack[-1]
                    stack[-1] = ('m', value[1]) if value and value[0] == 'c' else None
            elif op == 0x40:
                stack.append(('m', arg))
            elif op == 0x41:
                stack.append(('l', _s16(arg), self.routine(pc)))
            elif op == 0x42:
                stack.append(('ret', pc + 1))
            elif op == 0x43:
                del stack[-1:]
                stopped = True
            elif op == 0x48:
                stack.append(None)
            elif op in (0x5A, 0x5B):
                stack.append(('c', op - 0x5A))
            elif op in (0x32, 0x33):
                stopped = True

    def routine(self, pc):
        index = bisect.bisect_right(self.routines, pc) - 1
        return self.routines[index] if index >= 0 else None

    def values(self, value, pc, depth=0):
        """Every constant `value` can hold at `pc`: a parameter's over its routine's calls, a memory word's over every
        store to it (anywhere in the script). A cycle adds nothing past what's found."""
        if value is None or depth > MAX_DEPTH:
            return frozenset()
        kind = value[0]
        if kind == 'c':
            return frozenset((value[1],))
        if kind == 'any':
            return frozenset().union(*(self.values(word, pc, depth) for word in value[1]))
        if kind not in ('m', 'l') or (kind == 'l' and value[1] > -3):
            return frozenset()
        key = (value, value[2] if kind == 'l' else None)
        if key in self.memo:
            return self.memo[key]
        self.memo[key] = frozenset()
        found = set()
        if kind == 'm':
            for stored, at in self.stores.get(value[1], ()):
                found |= self.values(stored, at, depth + 1)
        else:
            entry = key[1]
            for stack in self.calls.get(entry, ()) if entry is not None else ():
                index = len(stack) + value[1] + 2       # (frame word -3 is the last argument)
                if 0 <= index < len(stack):
                    found |= self.values(stack[index], entry, depth + 1)
        self.memo[key] = found = frozenset(found)
        return found

    def never(self, value, pc, depth=0):
        """Whether `value` is the constant 0 wherever it comes from. `values` leaves out what is worked out, so a word set to 0
        once and by a comparison elsewhere looked the same (audit FXE-7)."""
        if value is None or depth > MAX_DEPTH:
            return False
        if value[0] == 'c':
            return value[1] == 0
        if value[0] == 'any':
            return bool(value[1]) and all(self.never(word, pc, depth + 1) for word in value[1])
        if value[0] == 'm':
            stores = self.stores.get(value[1], ())
            return bool(stores) and all(self.never(stored, at, depth + 1) for stored, at in stores)
        if value[0] == 'l' and value[1] <= -3 and value[2] is not None:
            calls = [(stack, len(stack) + value[1] + 2) for stack in self.calls.get(value[2], ())]
            return bool(calls) and all(0 <= at < len(stack) and self.never(stack[at], value[2], depth + 1) for stack, at in calls)
        return False

    def texts(self, value, pc, keep=lambda address: True):
        return {text for address in self.values(value, pc) if keep(address)
                for text in (self.text(address),) if text is not None}

    def line_refs(self, service, args, pc):
        """The texts a line call can show (engine.py's reading of each service's arguments)."""
        if service == 37:
            return self.texts(args[0], pc) if args else set()
        if service in (15, 76):
            # (title, text), or past a -2 / -3 style marker in a 5-word call (engine.hd_named_refs)
            first = args[0] if args else None
            marked = len(args) >= 5 and first is not None and first[0] == 'c' and first[1] in (-2, -3)
            ref = args[2] if marked else args[1] if len(args) > 1 else None
            return self.texts(ref, pc)
        if service == 65:
            return self.texts(args[1], pc) if len(args) > 1 else set()
        # 13: the text first, or second after a negative first word (a style marker, or -1)
        if not args:
            return set()
        # SHS '11's say routine is handed the speaker in either place: a number that lands in the middle of a text (32, 37,
        # 41...) made a line of the rest of it, 96 of them that never showed (the walks, 2026-12-31).
        stands = lambda address: (address >= self.speakers or address == 0
                                  or address > 0 and starts_text(self.program, address, blank=True))
        texts = self.texts(args[0], pc, keep=stands)
        if len(args) > 1 and any(v < 0 for v in self.values(args[0], pc)):
            # Where the first word can be either, the second is a speaker's number under a text (BREW's say routines pass
            # who speaks there: read as addresses, 0 to 8 made lines of `You`, `u` and `%s` that never show).
            # Not in a calendar sim (`sim`): the paths merged there leave a text's own address in that place, and
            # its rule for whole lines (_whole) already drops such pieces.
            texts |= self.texts(args[1], pc, keep=lambda address: address >= self.speakers or not texts and stands(address))
        return texts


BRACKETED = re.compile(rb'(?:(?<=\0)|^)\(([^\0]+)\)(?=\0)')
MIXED_PART = re.compile(r'\s*(?:"([^"]*)"|\(([^()]*)\))\s*')


def shown_parts(text):
    """tools/translate/brew.py's shown_parts: the lines a BREW line is shown as. One made only of quoted speech and
    bracketed asides, led by speech (`"What?!" (Is she for real?)`), is each part bare, in turn; any other is itself."""
    parts, at = [], 0
    while at < len(text):
        match = MIXED_PART.match(text, at)
        if match is None or match.end() == at:
            return [text]
        parts.append((match.group(1), False) if match.group(1) is not None else (match.group(2), True))
        at = match.end()
    if not parts or parts[0][1] or all(not aside for _, aside in parts):
        return [text]
    return [part for part, _ in parts]


def split_long(text):
    """tools/translate/brew.py's split_long: a line longer than LONGEST_LINE as the lines BREW's stories show, split at
    sentence ends (a sentence longer than that stays whole)."""
    if len(text) <= LONGEST_LINE:
        return [text]
    lines, current = [], ''
    for sentence in SENTENCE_END.split(text):
        if current and len(current) + 1 + len(sentence) > LONGEST_LINE:
            lines.append(current)
            current = sentence
        else:
            current = f'{current} {sentence}'.strip()
    lines.append(current)
    return lines


# A survey's thank-you (shs.survey.SURVEY_TEXT), shown only to a player who takes it: left out with the offer's answers.
SURVEY_THANKS = 'Thanks for taking the survey!'
# What the script says instead when the answers couldn't be sent (shs.survey.CONNECTION_ERROR): this player shows its own
# thank-you there, so the line never shows. Counted, it held 232 episodes at 99% (the walks, 2026-12-29).
SURVEY_FAILED = 'Connection failed. Please try again later.'
# The writers' own error checks: a script that finds itself scheduled wrongly, or a variable unset, shows `Error! Error! ...
# Investigate this bug or explode!` (The Graduation List, in Season 2 and the Mega Pack). No route of play reaches one, so
# counted they held the episode at 99% (Story Corrections rule 8, owner 2026-12-12; found 2026-12-13). The same kind of
# check, found 2026-12-14: Surviving Pet Society's battle (`ERROR! RESOLVE COMBAT!`, past its five rounds) and Magic
# School: Book 3's (`Error! SMA5, LINE 2046`, `` `ERROR!!!` Check doActionSceneDeath1``). '08's stories
# check who a relationship score is for (`Hey!  Invalid atrribute for BETH!`: the walks, 2026-12-29).
DEBUG_LINE = re.compile(r'Error! Error! .*Investigate this bug or explode!|ERROR! [A-Z ]+!|Error! [A-Z0-9]+, LINE \d+'
                        r'|`ERROR!!!` Check \w+|Hey! +Invalid (atrribute|attribute|likons) for \w+!'
                        r'|`?Error!`?|Error! Error! Error!|Coding Error\. This path should not be seen\.'
                        r'|Warning: This text should not be displayed\..*')
# Cause of Death's game over shows this or `You have died.`: ten chapters only ever call it for a death, so counted, it held
# them at 99% (the walks, 2026-12-29). Where it does show, reading it just doesn't count.
GAME_OVER = 'You have failed.'


def _promo_choice(labels, questions):
    """Whether a choice (its `labels`, its possible `questions`) is one Skip Promos' Surveys & Link Questions answers:
    the survey offer, a plug for another game or the novel (survey_lines_data). Its answers aren't counted, so neither
    taking a survey nor following a link is needed to read an episode whole (ROADMAP 3.51)."""
    from .promo_lines import digest, options_digest
    from . import survey_lines_data as surveys
    return (options_digest(labels) in surveys.BY_OPTIONS
            or any(digest(question) in surveys.BY_QUESTION for question in questions))


def _cut_tails(lines, any_case=False):
    """The texts that are another line's tail cut mid-word ('11's 'uperstore, where the manager...', a value the pass
    mixed up: ROADMAP 3.66). No line starts so, and one that never shows would keep its episode from being fully read.
    `any_case`: a tail starting with a capital too (Fall '06's `SR...` from `$USR...`), cut after a letter, digit or `$`."""
    ends = {}
    for other in lines:
        ends.setdefault(other[-2:], []).append(other)       # (a tail ends as its line does: only those are compared)
    cut = set()
    for text in lines:
        if not text or not (text[:1].islower() or any_case):
            continue
        for other in ends.get(text[-2:], ()):
            if len(other) > len(text) and other.endswith(text) and (other[-len(text) - 1].isalnum()
                                                                     or any_case and other[-len(text) - 1] == '$'):
                cut.add(text)
                break
    return cut


def bracket_rule(pack):
    """count_programs' `bracketed` for an episode of `pack`."""
    return 'bare' if pack in BRACKET_PACKS else 'either' if pack in EITHER_BRACKET_PACKS else None


def _whole(text):
    """Whether a text of BUILT_PACKS' reads as a whole line: no format code, not a piece starting mid-sentence (a space,
    a small letter, a comma, a lone mark), not one letter, not a menu's `a|b|c`."""
    return (len(text) > 1 and WHOLE_START.match(text) is not None and FORMAT_CODE.search(text) is None
            and '|' not in text)


def unscheduled(scripts):
    """The scripts ({id: scanned _Script}) no script reached from the first schedules (service 10), when every schedule's
    script is known; none otherwise, so an episode whose schedules can't all be read counts every script as before. The
    Wrong Side of Town carries a test script nothing loads ("Test2."): counted, it held the episode at 99% (owner,
    2026-12-12)."""
    if START_SCRIPT not in scripts:
        return set()
    reached, todo = set(), [START_SCRIPT]
    while todo:
        number = todo.pop()
        if number in reached or number not in scripts:
            continue
        reached.add(number)
        script = scripts[number]
        for pc, service, args in script.yields:
            if service != SCHEDULE:
                continue
            targets = script.values(args[0], pc) if args else frozenset()
            if not targets:
                return set()
            todo.extend(targets)
    return set(scripts) - reached


def count_programs(programs, paged=False, built=False, bracketed=None, split=None, rounds=False,
                   unshown=frozenset(), there=frozenset()):
    """The Count of an episode's scripts ({id: KiwiProgram}); `paged`: a BREW story's, its long lines split as it shows
    them (PAGED_PACKS); `built`: a calendar sim's, only its whole lines (BUILT_PACKS, _whole); `bracketed`: 'bare' for a
    story that shows its bracketed lines bare (BRACKET_PACKS), 'either' for one that may show them either way
    (EITHER_BRACKET_PACKS); `split`: a split episode's record (episode_split.py), whose pack menus it passes unseen;
    `rounds`: a story whose rounds' stand-in lines aren't counted (ROUND_LINE_PACKS); `unshown`: checksums of
    texts taken for lines or answers that no player sees (UNSHOWN); `there`: ALWAYS_THERE's for the game."""
    lines, answers = set(), set()
    # A split episode plays only its own scripts (`scripts`: loading another ends it) after answering its pack's menus for
    # the player, the lines before them passed unseen (runtime._split_prelude). Neither those menus' answers nor a script
    # it never plays is counted, or the episode could never be read whole (a tester's report, 2026-12-11: Volume 8
    # Preview stuck at 90%, Valentine's welcome and its story menu counted).
    kept = set(split['scripts']) if split and 'scripts' in split else None
    if kept is not None:
        from .episode_split import menu_only_scripts
        kept -= set(menu_only_scripts(split))
    answered = {(scene, pc) for scene, pc, _ in split['answers']} if split else set()
    scripts, shut = {}, {} if built else never_given(programs)
    for number, program in programs.items():
        if kept is not None and number not in kept:
            continue
        scripts[number] = script = _Script(program, sim=built, shut=shut.get(number, frozenset()),
                                           there=there)
        script.scan()
    if kept is None:
        for number in unscheduled(scripts):
            del scripts[number]
    for number, script in scripts.items():
        for pc, service, args in script.yields:
            if service == PANEL:
                lines.add('')               # (a message panel's key has no text: Session.line_key)
            elif args is None:
                continue
            elif service in LINES:
                lines |= script.line_refs(service, args, pc)
            elif service in (MENU, OPTION) and len(args) >= 2:
                questions = (script.texts(args[2], pc) if service == MENU and len(args) > 2 and args[2] is not None
                             else ())
                if service == OPTION and len(args) > 2 and script.never(args[2], pc):
                    # (never shown: where High School Story's timers land. Nobody can pick it, so it held 188 stories under
                    # 100%; what follows it are lines, read by waiting: the owner, 2026-12-29)
                    continue
                for text in script.texts(args[1] if service == MENU else args[0], pc):
                    labels = text.split('|') if service == MENU else [text.partition(OPTION_DETAIL)[0]]
                    if service == MENU and (_promo_choice(labels, questions) or (number, pc) in answered):
                        continue
                    answers.update(label.replace('`', '').strip() for label in labels)
    answers = {answer for answer in answers if answer and '$' not in answer}
    lines -= _cut_tails(lines, any_case=built)
    lines -= {SURVEY_THANKS, SURVEY_FAILED, GAME_OVER}
    # (A template, `You scored %d out of %d`, shows filled in, so never as written.)
    lines = {text for text in lines if not DEBUG_LINE.fullmatch(text) and not FORMAT_CODE.search(text)}
    # A line of dots or marks alone (`...`, `!`) says nothing to read, and is often a check's last way out, never taken
    # ('', a message panel's one key, stays)
    lines = {text for text in lines if not text or any(c.isalnum() for c in text)}
    if rounds:
        lines = {text for text in lines if not ROUND_LINE.fullmatch(text)}
    if bracketed:
        twins = {text for text in lines if text[:1] == '(' and text[-1:] == ')' and text[1:-1] in lines}
        if bracketed == 'bare' and not built:       # (a sim's say isn't followed that closely)
            # The table that drops the brackets (brew.py) has every bracketed text of the data, a mini-game's captions
            # and an event's title too (`(Grab!)`): one no line call says never shows bare either (the walks, 2026-12-29).
            for script in scripts.values():
                lines -= {text for text in script.bracketed() if f'({text})' not in lines}
        lines -= twins | ({text[1:-1] for text in twins} if bracketed == 'either' else set())
    if built:
        lines = {text for text in lines if text == '' or _whole(text)}      # ('': a message panel's key)
        answers = {answer for answer in answers if _whole(answer)}
    aliases = set()
    if paged:
        lines = {piece for text in lines for part in shown_parts(text) for piece in split_long(part)}
        aliases = {(crc32((text + '..').encode('utf-8')), crc32(text.encode('utf-8'))) for text in lines
                   if len(text) <= OPENER_DOTS and text.endswith('.') and not text.endswith('..')}
    lines = {crc32(text.encode('utf-8')) for text in lines}
    if paged:
        lines -= CAPTIONS
    lines -= unshown
    return Count(frozenset(lines),
                 frozenset(crc32(PICKED_SALT + answer.encode('utf-8')) for answer in answers) - unshown, frozenset(aliases))


def progress(count, keys):
    """(read, total): how many of `count`'s lines and answers the read-lines `keys` hold."""
    seen = set()
    for key in keys or ():
        _, _, number = str(key).rpartition(':')
        if number.lstrip('-').isdigit():
            seen.add(int(number) & 0xFFFFFFFF)
    seen |= {line for alias, line in count.aliases if alias in seen}
    return len(seen & count.lines) + len(seen & count.answers), count.total


def percent(read, total):
    """A row's whole percentage: 1 to 99 while some is left (never rounded up to 100, nor down to 0 once a line is
    read), 100 once all of it is."""
    if total <= 0 or read >= total:
        return 100
    return min(99, max(1 if read else 0, read * 100 // total))


# -- the library's record of counts ------------------------------------------------------------------------------

_lock = threading.Lock()
_MAGIC = b'UNRD'


def _path(library, record):
    return Path(library.directory) / 'derived' / f'unread-{COUNT_VERSION}-{record["id"]}.bin'


class _Counts:
    """A library's counts, {record id: Count}: each kept as its file has it (`encode`: 7-17 KB), the last DECODED asked for
    as their sets too (about 0.2 MB each). Its users hold `_lock`."""
    DECODED = 32

    def __init__(self):
        self.packed, self.decoded = {}, OrderedDict()

    def __contains__(self, record_id):
        return record_id in self.packed

    def __setitem__(self, record_id, count):
        self.packed[record_id] = encode(count)
        self._keep(record_id, count)

    def get(self, record_id):
        count = self.decoded.get(record_id)
        if count is None and record_id in self.packed:
            count = decode(self.packed[record_id])
        if count is not None:
            self._keep(record_id, count)
        return count

    def _keep(self, record_id, count):
        self.decoded[record_id] = count
        self.decoded.move_to_end(record_id)
        while len(self.decoded) > self.DECODED:
            self.decoded.popitem(last=False)


def release_counts(library):
    """Let the counts' sets go (a device short of memory): their packed form makes one again."""
    with _lock:
        _held(library).decoded.clear()


def _held(library):
    held = getattr(library, '_unread_counts', None)
    if held is None:
        held = _Counts()
        try:
            library._unread_counts = held
        except AttributeError:
            pass
    return held


def _drop_old_counts(library, folder):
    """Remove the counts other versions of the pass kept (about 10 MB for a full library, each), once an opening."""
    if getattr(library, '_old_counts_dropped', False):
        return
    library._old_counts_dropped = True
    current = f'unread-{COUNT_VERSION}-'
    for path in folder.glob('unread-*-*.bin'):
        if not path.name.startswith(current):
            path.unlink(missing_ok=True)


def encode(count):
    lines, answers = sorted(count.lines), sorted(count.answers)
    aliases = [word for pair in sorted(count.aliases) for word in pair]
    return _MAGIC + struct.pack(f'>III{len(lines)}I{len(answers)}I{len(aliases)}I', len(lines), len(answers),
                                len(aliases) // 2, *lines, *answers, *aliases)


def decode(data):
    if data[:4] != _MAGIC or len(data) < 16:
        raise ValueError('not an unread count')
    lines, answers, aliases = struct.unpack_from('>III', data, 4)
    if len(data) != 16 + 4 * (lines + answers + 2 * aliases):
        raise ValueError('a truncated unread count')
    words = struct.unpack_from(f'>{lines + answers + 2 * aliases}I', data, 16)
    pairs = words[lines + answers:]
    return Count(frozenset(words[:lines]), frozenset(words[lines:lines + answers]),
                 frozenset(zip(pairs[::2], pairs[1::2])))


def known(library, record):
    """An episode's Count if it was made (in memory, or kept in the library's `derived` folder), else None; also None
    for an episode whose lines aren't counted (`counted`)."""
    if not counted(record):
        return None
    held = _held(library)
    with _lock:
        found = held.get(record['id'])
    if found is not None:
        return found
    try:
        found = decode(_path(library, record).read_bytes())
    except (OSError, ValueError):
        return None
    if not found.lines:
        return None             # (a count that failed once, kept as one by earlier builds: it is made again)
    with _lock:
        held[record['id']] = found
    return found


def _work_state(library):
    """The library's background counting: the episodes waiting, its worker thread (None while idle), and how many counts
    it has made (`made`)."""
    state = getattr(library, '_unread_work', None)
    if state is None:
        state = dict(wanted={}, worker=None, made=0, busy=None)
        try:
            library._unread_work = state
        except AttributeError:
            pass
    return state


def request(library, record):
    """Have an episode counted on the library's one background worker, and kept (`known` finds it then). Each episode
    is counted once however many lists ask: each list used to start its own thread, and on the g54 (2026-12-09) a few
    sorts in High School Story's 426 episodes had 18 counting at once, the same episodes in several, the menu stalled
    13-23 s a tap."""
    if not counted(record):
        return
    with _lock:
        state = _work_state(library)
        if record['id'] in _held(library) or record['id'] in state['wanted'] or record['id'] == state.get('busy'):
            return                          # (busy: being counted now, not yet held; CI, 2026-12-11: counted twice)
        state['wanted'][record['id']] = record
        if state['worker'] is None:
            state['worker'] = threading.Thread(target=_count_wanted, args=(library, state), name='episode-unread',
                                               daemon=True)
            state['worker'].start()


def _count_wanted(library, state):
    while True:
        with _lock:
            if getattr(library, 'closed', False):
                state['wanted'].clear()             # (its game was left: an episode in its package can't be read now)
            if not state['wanted']:
                state['worker'] = None
                return
            _, record = state['wanted'].popitem()
            state['busy'] = record['id']
        measure(library, record)
        with _lock:
            state['made'] += 1
            state['busy'] = None


def made(library):
    """How many counts the library's worker has made (a list's kept rows draw again when it changes)."""
    with _lock:
        return _work_state(library)['made']


def measure(library, record):
    """Count an episode (on a background thread: about 70 ms on a PC) and keep it. An episode that can't be read counts
    as nothing, which no row shows."""
    if not counted(record) or getattr(library, 'closed', False):
        return None
    try:
        pack = record.get('pack_id') or 0
        from .runtime import split_of
        resources = library.open_episode(record['id'])
        found = count_programs(resources.programs, paged=pack in PAGED_PACKS, built=pack in BUILT_PACKS,
                               bracketed=bracket_rule(pack), split=split_of(resources), rounds=pack in ROUND_LINE_PACKS,
                               unshown=UNSHOWN.get(pack, frozenset())
                               | UNSHOWN.get((pack, record.get('episode_id')), frozenset()),
                               there=ALWAYS_THERE.get(getattr(library, 'game_id', None), frozenset()))
    except Exception as error:      # (a damaged or missing file: no mark)
        logging.warning('Unread: %s not counted: %s', record.get('name'), error)
        found = Count(frozenset(), frozenset())         # (held, so it isn't tried over and over, but never kept)
    with _lock:
        _held(library)[record['id']] = found
    if found.lines and getattr(library, 'remember_checks', False):
        path = _path(library, record)
        try:
            path.parent.mkdir(exist_ok=True)
            staged = path.with_name(f'{path.name}.{threading.get_ident()}.part')
            staged.write_bytes(encode(found))
            staged.replace(path)
            _drop_old_counts(library, path.parent)
        except OSError as error:
            logging.warning('Unread: the count of %s is not kept: %s', record.get('name'), error)
    return found


# ROADMAP 3.65 (2), owner 2026-12-09: Extras' Show Unseen Counts, a number under a picked answer's tick: the lines past it,
# up to the next thing the player decides (or the end), not yet read. Exact for that stretch: the answer is played on an
# isolated copy of the session, as Choice Hints' previews are, and every line it would show is looked up in the read-lines
# record. Nothing further: past the next decision the way on depends on what's picked there (the owner chose this stretch
# over a static estimate of the rest). UNSEEN_STEPS / UNSEEN_PANELS bound a stretch; one cut short counts what it saw and
# says so (`whole` False: drawn with a +).
UNSEEN_STEPS = 400_000
UNSEEN_PANELS = 400
LINE_ACTIONS = ('dialogue', 'message_panel')        # runtime.LINE_KINDS


class Unseen(NamedTuple):
    count: int          # lines past the answer, to the next decision, not in the record
    whole: bool         # the stretch was played to its end (else cut by its budget: at least `count`)


def unseen_past(session, indices, known, *, max_steps=UNSEEN_STEPS, max_panels=UNSEEN_PANELS, pause=None):
    """{index: Unseen or None} for the pending choice's answers `indices`, against the read-lines record `known` (a set of
    Session.line_key). `session` is a copy the caller may spend (its own read_lines left None); each answer runs on a copy
    of it. None for an answer whose stretch can't be followed (an unknown service, a script error)."""
    from copy import deepcopy
    from .choice_hints import PANELS, PREVIEW_STOPS
    from .content import ContentError
    from .vm import BudgetExceeded, VMError
    action = session.pending
    if action is None or action.name != 'choice':
        return {}
    values = action.details.get('values') or ()
    found = {}
    for index in indices:
        if not 0 <= index < len(values):
            continue
        if pause is not None:
            pause()
        preview = deepcopy(session, {id(session.resources): session.resources, id(session.vm.program): session.vm.program})
        preview.vm.step_hook = pause
        preview.ephemeral, preview.read_lines = True, None
        deadline = preview.vm.steps_executed + max_steps
        seen, panels, whole = set(), 0, False
        try:
            preview._complete_choice(values[index])
            while preview.vm.steps_executed < deadline:
                if preview.transitioning and preview.engine.scene_transition.phase == 4:
                    preview._finish_transition(advance=False)
                shown = preview.advance(max_steps=deadline - preview.vm.steps_executed, max_events=2000)
                if preview.transitioning and preview.engine.scene_transition.phase == 3:
                    preview.engine.scene_transition.clear()
                if shown.name in PREVIEW_STOPS:
                    whole = True
                    break
                if shown.name not in PANELS:
                    break                               # (a stop the preview can't pass: what it saw so far, cut)
                if shown.name in LINE_ACTIONS and shown.request is not None:
                    key = preview.line_key(shown)
                    if key not in known:
                        seen.add(key)
                if panels == max_panels:
                    break
                panels += 1
                if shown.name == 'vm_pause':
                    preview.vm.continue_after_pause()
                    preview.pending = None
                elif shown.name == 'loading':
                    if preview.engine.loading.blocking:
                        preview.vm.resume(0)
                    preview.engine.loading = preview.pending = None
                elif shown.name == 'survey_confirmation':
                    preview._complete_survey(shown)
                else:
                    preview._complete_panel()
                    preview.engine.title_screen = preview.engine.message_panel = None
        except BudgetExceeded:
            pass
        except (ContentError, VMError, OSError, ValueError):
            found[index] = None
            continue
        found[index] = Unseen(len(seen), whole)
    return found


def unseen_for_choice(session, pause=None):
    """The pending choice's picked answers (Session.picked_marks) with their unseen counts: {index: Unseen or None}. Takes
    its own copy of `session` (the player's, or Disable Choice Timer's stand-in's real one) and of its record, so it may run
    on a worker thread while the player's session goes on."""
    from copy import deepcopy
    real = getattr(session, 'real_session', session)
    known = real.read_lines
    if known is None:
        return {}
    picked = sorted(real.picked_marks())
    if not picked:
        return {}
    copy = deepcopy(real, {id(real.resources): real.resources, id(real.vm.program): real.vm.program,
                           id(known): None})
    copy.ephemeral, copy.read_lines = True, None
    return unseen_past(copy, picked, frozenset(known), pause=pause)
