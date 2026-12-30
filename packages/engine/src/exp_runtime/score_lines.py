"""shshd-runtime (C4, reference/C4_PLAN.md; owner, 2026-11-28): the best-score trophy.

An episode earns its trophy when it shows one of its own trophy lines (score_lines_data.TROPHY, from the owner's review
of every episode's verdicts): "You got the perfect score!", "In fact, you were perfect!", '08's "(Whoa! A perfect
score!...)", Day of Diss's "You completed 3 out of 3 objectives."... A bundle's chapters each earn their own (keyed by
the script the line is in); the bundle's trophy needs all of them (CHAPTERS). A line shown in a bonus the bonus setting
opened (Session.bonus_forced) earns nothing. Trophies are kept for good (MenuState.trophies, player.json), carried by
Sync and backups, and earned only by plays after this landed (decision 9).
"""
from .promo_lines import digest

WHOLE = 0           # the chapter key of an episode that isn't a bundle


def _tables(tables=None):
    if tables is not None:
        return tables
    from . import score_lines_data
    return score_lines_data


# Original files under another listed story's name: 'The Super New Girl' (pack 7) and '2: Christmas Exchange' (pack 901) are
# both MTX_Super_New_Girl.exp, and the lists are the second's, so the first showed a trophy nothing in it can earn.
NAMESAKES = frozenset(('b88d1ad2e71ca8b067cacdac586e66f83c5c62f25997820333d2fad1d9e04b8f',))


def listed(record, table, name=None):
    """Whether library episode `record` is one of a list's (TROPHY, GATES), which go by file name."""
    return record.get('id') not in NAMESAKES and (record.get('name') if name is None else name) in table


def trophy_chapter(name, scene, text, tables=None):
    """The chapter a shown line earns in episode `name` (its script `scene` for a bundle, WHOLE otherwise), or None. An
    episode in ALL_LINES earns nothing from one line alone (note_all_line)."""
    tables = _tables(tables)
    lines = tables.TROPHY.get(name)
    if not lines or digest(text) not in lines or name in getattr(tables, 'ALL_LINES', {}):
        return None
    return scene if name in tables.CHAPTERS else WHOLE


# --- ROADMAP 3.52 (owner, 2026-12-19; reference/TROPHIES_352_REVIEW.md): a trophy that needs several lines in one play ---
# ALL_LINES {episode: ((digest, times), ...)}: Fun with Science's first place with Lucas's verdict, a story's chapter
# score line shown once per chapter. Each line's showings are counted in the engine's numbers under LINE_COUNTS_OWNER
# (key: the line's place in the tuple), so saves, Undo and Skip Ahead carry them with no new save field. The episode's
# lines are also in TROPHY (Show Trophies and Data Management read eligibility there).
LINE_COUNTS_OWNER = -30003


def note_all_line(engine, name, text, tables=None):
    """A shown line of an ALL_LINES episode counted; returns whether every line has now been shown its times."""
    wanted = getattr(_tables(tables), 'ALL_LINES', {}).get(name)
    if not wanted:
        return False
    key = digest(text)
    for index, (line, _times) in enumerate(wanted):
        if line == key:
            number = engine.number_key(LINE_COUNTS_OWNER, index)
            engine.numbers[number] = engine.numbers.get(number, 0) + 1
            break
    else:
        return False
    return all(engine.numbers.get(engine.number_key(LINE_COUNTS_OWNER, index), 0) >= times
               for index, (_line, times) in enumerate(wanted))


def complete(name, chapters, tables=None):
    """Whether a bundle's earned chapters are all of its chapters."""
    wanted = _tables(tables).CHAPTERS.get(name)
    return bool(wanted) and set(wanted) <= set(chapters)


SHOW_MODES = ('off', 'earned', 'all')        # Extras' Show Trophies (owner, 2026-11-28); 'earned' is the default
BONUS_MODES = ('off', 'ask', 'always')       # Extras' Bonus Scenes, each game its own (decisions 4 and 6); 'off' default


JUMPS = {0x2B: 'jz', 0x2D: 'jzk'}
# The opcodes a bonus test's expression is written with (GATES' and HINTS' `test`; the owner's sheet has the same).
NAMES = {0x01: 'lda', 0x03: 'popa', 0x04: 'popb', 0x05: 'topa', 0x07: 'pusha', 0x08: 'pushb', 0x0A: '==', 0x0B: '!=',
         0x0C: '>', 0x0D: '>=', 0x0E: '<', 0x0F: '<=', 0x11: '||', 0x12: '&&', 0x50: '+', 0x51: '-', 0x52: '*',
         0x53: '/', 0x54: '%', 0x13: '!', 0x19: 'drop', 0x1A: 'push', 0x1B: 'push2b', 0x1C: 'dup', 0x1E: 'yield*',
         0x1F: 'call', 0x20: 'ldr', 0x21: 'pushr', 0x22: 'leave', 0x23: 'lea', 0x24: 'neg', 0x25: 'inc', 0x26: 'dec',
         0x28: 'jmp', 0x29: 'goto', 0x2A: 'jnz', 0x2B: 'jz', 0x2C: 'jnzk', 0x2D: 'jzk', 0x2E: 'jeqa', 0x32: 'pause',
         0x33: 'halt', 0x3E: 'store', 0x3F: 'load', 0x40: 'ldg', 0x41: 'ldl', 0x42: 'pushpc', 0x43: 'ret', 0x46: 'setsp',
         0x48: 'pushfp', 0x4A: 'enter', 0x5A: 'push0', 0x5B: 'push1', 0x5C: 'casea'}
STOPS = {0x29, 0x15, 0x43, 0x22, 0x28, 0x32}            # goto, drop, ret, leave, jmp, pause: a statement's start


def expression(program, jump):
    """The test before the conditional jump at `jump`, as the lists write it (tools/export_score_lines.py
    checks the owner's sheet with this same reading)."""
    tokens, k = [], jump - 1
    instructions = program.instructions
    while k >= 0 and jump - k < 24:
        op, arg = instructions[k].opcode, instructions[k].operand
        if op in STOPS or (op == 0x1F and (arg >> 8) not in (45, 53, 55)):
            break
        if op == 0x1F:
            tokens.append(f'num{arg >> 8}')
        elif op in (0x1A, 0x40, 0x41):
            tokens.append(f'{NAMES[op]}:{arg}')
        elif op != 0x21:
            tokens.append(NAMES.get(op, f'op{op:02x}'))
        k -= 1
    return ' '.join(reversed(tokens))


def fits(program, jump, test):
    """Whether `program` has the test a list's row names: a conditional jump at `jump`, after that very test."""
    return (0 <= jump < len(program.instructions) and program.instructions[jump].opcode in JUMPS
            and expression(program, jump) == test)


def gates_for(name, scene, tables=None, program=None):
    """{jump pc: whether the bonus is its true side} of episode `name`'s bonus tests in script `scene`, or None. A pc's
    None: a later test that passes on a missed bonus and hints at it (HINTS), so not after one the setting opened.

    The lists go by instruction number, so they fit the copy of a story they were exported from: given the running
    `program`, a script one of whose tests isn't where its row says (a translated story's older or newer copy) gets none,
    rather than another "if" of the story taken for a bonus (audit TOOL-3)."""
    rows = [row for row in getattr(_tables(tables), 'GATES', {}).get(name, ()) if row[0] == scene]
    if not rows:
        return None
    hints = [row for row in getattr(_tables(tables), 'HINTS', {}).get(name, ()) if row[0] == scene]
    if program is not None and not all(fits(program, row[1], row[2]) for row in rows + hints):
        return None
    gates = {row[1]: row[3] for row in rows}
    gates.update({row[1]: None for row in hints})
    return gates


def verdict_start(name, text, tables=None):
    """A line of a bonus the setting opened (decision 10): None shows it, -1 skips it, n shows it from character n (a
    line in parentheses keeps its opening one)."""
    lines = getattr(_tables(tables), 'VERDICTS', {}).get(name)
    return lines.get(digest(text)) if lines else None
LOAD_SCRIPT = 10                            # the service a chapter menu's branch starts its chapter with
SCAN = 200                                  # instructions after the choice its branches are read in


NOT_CHAPTERS = ('replay', 'play next', 'start from', 'go to', 'select from', 'chapter select')


def chapter_options(instructions, pc, chapters):
    """A bundle's chapter menu (its own script choice at instruction `pc`): {answer value: the chapter's trophy script},
    or None when the choice isn't one. The menus test the answer against 0, 1, 2... and each branch starts its chapter's
    first script (push S; push 0; service 10); the last branch is the fall-through. A chapter is the first of
    `chapters` (its trophy scripts) at or after the script it starts with; a branch past the last has none. A menu needs
    two chapters at least, in the options' order (so "Start from the beginning / Select a chapter" and a chapter's own
    "Replay chapter / Play next chapter / Chapter select menu" aren't one); its other options (Go to previous menu)
    have no chapter, nor has a part with no trophy line of its own (Volume 15's Holiday Interludes): a branch whose
    next trophy script is past another option's start."""
    chapters = sorted(chapters)
    starts, value, end, branches = {}, None, min(len(instructions), pc + SCAN), 0
    for i in range(pc + 1, end):
        op, arg = instructions[i].opcode, instructions[i].operand
        if op == 0x43:                                  # (the menu's function returns: its branches are done)
            break
        if op in (0x1A, 0x5A, 0x5B) and i + 1 < end and instructions[i + 1].opcode == 0x0A:
            value = arg if op == 0x1A else op - 0x5A
        elif op == 0x1F and (arg >> 8) == LOAD_SCRIPT:
            start = next((instructions[j].operand for j in range(i - 1, max(pc, i - 4), -1)
                          if instructions[j].opcode == 0x1A and 25000 <= instructions[j].operand < 26000), None)
            key = value if value is not None else branches
            branches += 1
            value = None
            if start is not None and key not in starts:
                starts[key] = start
    found = {}
    for key, start in starts.items():
        chapter = next((c for c in chapters if c >= start), None)
        if chapter is not None and not any(start < other <= chapter for other in starts.values()):
            found[key] = chapter
    order = [found[key] for key in sorted(found)]
    if len(order) < 2 or any(a >= b for a, b in zip(order, order[1:])):
        return None
    return found


def chapter_marks(session, tables=None):
    """The trophy marks of the pending choice when it is a bundle's chapter menu: {option index: 'earned' or 'eligible'}
    (eligible only with Show All), or None. Read when the menu is drawn; nothing is kept."""
    mode = getattr(session, 'show_trophies', 'earned')
    action = session.pending
    if mode == 'off' or getattr(action, 'name', None) != 'choice':
        return None
    tables = _tables(tables)
    name = (getattr(session.resources, 'record', None) or {}).get('name', '')
    chapters = tables.CHAPTERS.get(name)
    request = getattr(action, 'request', None)
    if not chapters or request is None:
        return None
    options = action.details.get('options') or ()
    values = action.details.get('values') or list(range(len(options)))
    found = chapter_options(session.vm.program.instructions, request.pc, chapters)
    if not found:
        return None
    earned = set(getattr(session, 'earned_chapters', ())) | set(getattr(session, 'trophies', ()))
    marks = {}
    for index, value in enumerate(values):
        label = options[index].casefold() if index < len(options) else ''
        chapter = None if label.startswith(NOT_CHAPTERS) else found.get(value)
        if chapter in earned:
            marks[index] = 'earned'
        elif chapter is not None and mode == 'all':
            marks[index] = 'eligible'
    return marks or None


def split_trophy_eligible(record, tables=None):
    """Whether an episode split out of a pack (episode_split.py) can earn a trophy: its pack has trophy lines, in this
    split's own chapter where the pack is a bundle (one of CHAPTERS' scripts among the split's)."""
    from .episode_split import table_name
    if not isinstance(record, dict) or not record.get('split'):
        return False
    tables = _tables(tables)
    name = table_name(record)
    if name not in tables.TROPHY:
        return False
    chapters = tables.CHAPTERS.get(name)
    return not chapters or bool(set(chapters) & set(record.get('scripts') or ()))


def merge(trophies, chapter_trophies, record_id, name, earned, tables=None):
    """Add one play's `earned` chapter keys (Session.trophies) for library episode `record_id` (file `name`) to the
    player's `trophies` (a set of ids) and `chapter_trophies` ({id: set of scripts}). Returns whether anything changed."""
    changed = False
    for key in earned:
        if key == WHOLE:
            if record_id not in trophies:
                trophies.add(record_id)
                changed = True
            continue
        chapters = chapter_trophies.setdefault(record_id, set())
        if key not in chapters:
            chapters.add(key)
            changed = True
    if record_id in chapter_trophies and record_id not in trophies and complete(name, chapter_trophies[record_id], tables):
        trophies.add(record_id)
        changed = True
    return changed


# --- Claire Hart's cases: the trophy from the rounds (owner, 2026-12-02; reference/V120_PLAN.md I1) ---------------------
# A case earns its trophy when it's finished in one play with its hidden-object rounds averaging four stars or more: each
# round's half-stars (Classic's half a star per 600 points, the sequel's ten checks) as its Level Summary gives them, a
# round skipped (Ask to Skip) counting 0. Only with the game's rounds add-on (without it a round is a line); rounds with
# no score (an add-on's) take no part. The half-stars are kept in the engine's numbers under ROUND_STARS_OWNER (key -1:
# how many rounds, 0 on: each round's), so saves, Undo and Skip Ahead carry them with no new save field.
ROUND_STARS_OWNER = -30002
CASE_ROUNDS = {31500: 'chcrounds', 31900: 'ch2rounds'}     # a Claire Hart game's pack -> its rounds add-on
CASE_AVERAGE_HALF_STARS = 8                                 # four stars


def case_pack(record):
    pack = (record or {}).get('pack_id')
    return pack if pack in CASE_ROUNDS else None


def case_trophy_eligible(record, addon_ids):
    """Whether a library episode can earn the rounds trophy: a Claire Hart case, its game's rounds add-on held."""
    pack = case_pack(record)
    return pack is not None and CASE_ROUNDS[pack] in set(addon_ids)


def note_round(engine, record, half_stars):
    """One round's half-stars (0 for a skipped one), in a Claire Hart case."""
    if case_pack(record) is None:
        return
    count_key = engine.number_key(ROUND_STARS_OWNER, -1)
    count = engine.numbers.get(count_key, 0)
    engine.numbers[engine.number_key(ROUND_STARS_OWNER, count)] = max(0, min(10, int(half_stars)))
    engine.numbers[count_key] = count + 1


def round_stars(engine):
    """This play's rounds' half-stars so far, in order."""
    count = engine.numbers.get(engine.number_key(ROUND_STARS_OWNER, -1), 0)
    return [engine.numbers.get(engine.number_key(ROUND_STARS_OWNER, k), 0) for k in range(count)]


def case_trophy(engine, record, stars=None):
    """Whether this play's rounds earn the case its trophy (asked at the case's end). `stars`: the half-stars, when the
    engine's numbers are gone (Session.note_case_trophy)."""
    stars = round_stars(engine) if stars is None else stars
    return case_pack(record) is not None and bool(stars) and sum(stars) >= CASE_AVERAGE_HALF_STARS * len(stars)
