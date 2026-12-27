"""shshd-runtime: a mini-game's board as the player sees it, and a move on it, for the test channel's real play (`board`,
`hold`, `step`, `move`) and tools/endless_players.py, whose scripted players tune the Endless targets (ROADMAP 3.81).

Only what's on the screen goes in: Memory's boxes read `?` once they've turned over, Reflex's icons are missing until they're
all the way in, and nothing says what comes next. So a player that reads this plays the game, rather than its insides."""
import copy

from .minigame_report import ARENA, describe
from .shs11_games import BAD_BOX, DEAL, HIDDEN, PLAY, RIGHT, WRONG

# Pictures on New Rules' ring that are good, bad, the swap (good for bad and back) and the boost (straight to top speed, where a
# note is worth most), as the player tells them apart (nr_arena.GOOD_NOTES).
RING_GOOD, RING_BAD, RING_SWAP, RING_BOOST = (17, 19, 20), (18, 27), 28, 12
STRIP_PICTURE = 8000                    # a sequence's strip shows its steps as pictures: 8018 + the item


def board(session):
    """What the open mini-game shows, as a dict of plain values with its `kind`; None where there's none."""
    action = session.pending
    name = action.name if action is not None else None
    if name in ARENA | {'arena_entrance', 'arena_exit'}:
        return _arena(session, name)
    draw = BOARDS.get(name)
    game = getattr(session.engine, name, None) if draw is not None else None
    if game is None:
        return describe(session)
    return dict(kind=name, **draw(game))


def _grid(game):
    problem, ready = game.problem, bool(game.input_enabled and not game.transition)
    width = problem.width
    letters = ''.join(game.board).upper()
    return dict(ready=ready, tutorial=bool(game.tutorial), score=game.score, target=game.target, time_left_ms=game.remaining_ms,
                heading=problem.heading, hint=problem.prompt, rows=[letters[i:i + width] for i in range(0, len(letters), width)],
                lit=sorted(game.starts) if problem.highlight else [])


def _memory(game):
    cells = ['.'] * len(game.cells)
    if game.phase == DEAL:                          # the letters dealt so far
        for letter, cell in zip(game.word[:len(game.landing)], game.order):
            cells[cell] = letter
    else:
        for cell, show in enumerate(game.shows):
            if show != 0:
                cells[cell] = {HIDDEN: '?', WRONG: 'x', RIGHT: game.cells[cell]}[show]
                if show == RIGHT and game.cells[cell] == BAD_BOX:
                    cells[cell] = 'x'
    return dict(phase=game.phase, ready=game.phase == PLAY, tutorial=game.tutorial, score=game.score, target=game.target,
                time_left_ms=game.clock_ms, cue=game.cue if game.word else '', cells=cells)


def _reflex(game):
    cells = []
    for cell, icon in enumerate(game.cells):
        shown = icon and game.revealed(cell) and game.shows[cell] == 0
        cells.append([('right', 'wrong', 'skull')[icon[0]], icon[2]] if shown else None)
    return dict(phase=game.phase, ready=game.phase == PLAY and game.guard_ms >= 750, tutorial=game.tutorial, score=game.score,
                target=game.target, time_left_ms=game.clock_ms, gauge=game.marker_at, cells=cells)


def _jewels(game):
    return dict(phase=game.phase, ready=game.phase == 'running' and game.moving_ms <= 0 and not game.check_falling
                and not game.button, score=game.score, time_left_ms=game.total_time * 1000, chain=game.in_chain,
                rows=[''.join(str(c['index']) if c['state'] == 0 else '-' if c['index'] > 0 else '.' for c in row)
                      for row in game.board])


def _diss(game):
    from .x360_diss import BAD, BLANK, REMIX
    notes = []
    for index, element in enumerate(game.elements):
        if element['shown'] != BLANK:
            x, z = game.element_at(index)
            what = {BAD: 'bad', REMIX: 'swap'}.get(element['shown'], 'good')
            notes.append([what, round(x, 3), round(z, 3)])
    return dict(phase=game.phase, ready=game.phase == 'running' and game.block_ms <= 0, score=game.score,
                time_left_ms=game.total_time * 1000, streak=game.streak, turning=game.velocity,
                arm_out=game.arm_ms < 0, notes=notes)


def _catch(game):
    items = [['good' if game.templates[t][0] > 0 else 'bad', x >> 8, y >> 8, *game.templates[t][3:5]]
             for x, y, _, _, t in game.objects]
    return dict(ready=not game.over, way={0: 'round', 1: 'across', 2: 'up and down'}.get(_way(game), ''), score=game.score,
                target=game.target, count=game.digit, runner=[game.x >> 8, game.y >> 8, game.width, game.height], items=items)


def _way(game):
    from .brew_services import ANGLED, ORBIT
    return 0 if game.mode == ORBIT else 1 if game.mode == ANGLED else 2


def _bubbles(game):
    from .hss_bubbles import PTM
    targets = []
    for target in game.targets:
        pack = game.pack_of(target)
        if pack is not None:
            targets.append(dict(corner=target['corner'], word=pack['word'], colour=target['colour'], open=target['timer'] <= 0))
    bubbles = [dict(id=b['id'], word=b['word'], colour=b['hint'] if b['warned'] else -1,
                    at=[round(b['x'] * PTM), round(b['y'] * PTM)]) for b in game.bubbles if not b.get('gone')]
    return dict(phase=game.phase, ready=game.phase == 'play', score=game.score, time_left_ms=game.time_shown * 1000,
                targets=targets, bubbles=bubbles)


def _arena(session, name):
    arena = session.engine.nr_arena
    if arena is None:
        return dict(kind='nr_arena', screen=name, options=None, ready=False, said=[], score=0)
    details = session.pending.details
    said = [b[0] if isinstance(b, (list, tuple)) else b for b in arena.bubbles if b]
    strip = sorted((p.index, p.value) for p in arena.popups if p.kind == 3 and p.count > 0)
    ring = copy.copy(arena)                         # (`get` reads some things once: not this one, but the panel stays untouched)
    return dict(kind='nr_arena', screen=name, options=details.get('options'), ready=name == 'arena_frame' and not said
                and not arena.time_up, said=said, score=arena.score, time_left_ms=arena.timer_ms,
                ring=[_ring(item) for item in arena.slots], raw_ring=list(arena.slots), front=ring.get(726), angle=arena.angle, turning=arena.direction,
                period_ms=arena.period_ms, keypad=arena.keypad,
                strip=[value - STRIP_PICTURE - 18 if value > STRIP_PICTURE else value for _, value in strip])


def _ring(item):
    return ('good' if item in RING_GOOD else 'bad' if item in RING_BAD else 'swap' if item == RING_SWAP
            else 'boost' if item == RING_BOOST else '' if item < 0 else item)


BOARDS = dict(word_grid=_grid, shs11_memory=_memory, shs11_reflex=_reflex, x360_puzzle=_jewels, x360_diss=_diss,
              brew_catch=_catch, hss_bubbles=_bubbles)


def move(session, verb, *args):
    """One move, at once: `press [N]` (OK, a cell, an arena key code or a row of its question), the grid's `cells A B C...`
    (or `down A`, `over B`, `up`, a finger at its own pace), the puzzle's `grab I J`, `to I J`, `let_go`, a bubble's
    `drop ID CORNER`. Raises ValueError where it isn't one."""
    action = session.pending
    name = action.name if action is not None else None
    numbers = [int(a) for a in args]
    game = getattr(session.engine, name, None) if name in BOARDS else None
    if name == 'arena_frame' and verb == 'press':
        session.arena_press(numbers[0] if numbers else -5)
    elif name == 'word_grid' and verb in ('cells', 'down', 'over', 'up', 'press'):
        if verb == 'press':
            numbers = [None]
        if verb in ('cells', 'press', 'down'):
            session.grid_pointer('down', numbers[0])
        for cell in numbers[1:] if verb == 'cells' else numbers if verb == 'over' else ():
            session.grid_pointer('move', cell)
        if verb in ('cells', 'press', 'up'):
            session.grid_pointer('up', numbers[-1] if numbers else None)
    elif name == 'x360_puzzle' and verb in ('grab', 'to', 'let_go'):
        dict(grab=game.grab, to=game.drag, let_go=game.let_go)[verb](*numbers)
    elif name == 'hss_bubbles':
        _bubble_move(session, game, verb, numbers)
    elif verb == 'press' and (name in BOARDS or name in ('arena_menu', 'arena_info', 'message_panel')):
        session.answer(numbers[0] if numbers else 0 if name == 'arena_menu' else None)
    else:
        raise ValueError(f'{verb} is no move here ({name})')


def _bubble_move(session, game, verb, numbers):
    from .hss_bubbles import PTM
    if verb == 'press':
        session.hss_bubbles_move(*(('answer', True) if game.phase in ('ask', 'ready') else ('tap',)))
        return
    bubble = next((b for b in game.bubbles if b['id'] == numbers[0] and not b.get('gone')), None) if verb == 'drop' else None
    if bubble is None:
        raise ValueError('no such bubble')
    x, y = game.target_place(numbers[1])
    session.hss_bubbles_move('grab', bubble['id'])
    session.hss_bubbles_move('drag', bubble['id'], x - bubble['x'] * PTM, y - bubble['y'] * PTM)
    session.hss_bubbles_move('release', bubble['id'])
