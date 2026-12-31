"""shshd-runtime: the bottom bar's one line of instructions in the translated mini-games (owner, 2026-12-31), as football and the
word quizzes have theirs there. The words are ours, after the add-ons' own Help pages, for the input in use. A game without the
bar has none: Claire Hart's rounds, Word Grid and its skin for '11's games, and High School Story's bubbles.
"""
from .addon_help import fill
from .nr_arena import TEXT
from .shs11_games import CUE, DEAL, TIME_UP
from .x360_puzzle import SHOWING_SCORE

CONTINUE = '{Tap|Click|Press A} to continue'
LINES = {
    'brew_catch': '{Tap|Click|Press A} to change direction',
    'x360_slot': '{Tap|Click|Press A} to stop on a light bulb',
    'x360_leash': '{Drag|Drag|Move} back and forth as the arrows point',
    'x360_puzzle': '{Drag a row or column|Drag a row or column|Hold A and slide a row} to join 4 or more',
    'x360_diss': '{Tap|Click|Press A} as a red note meets the needle',
    'x360_battle': '{Tap|Click|Press A} as a rhyme meets the needle',
}
REMEMBER, FIND = 'Remember where the letters go', "{Tap|Click|Pick} the boxes that hid the letters"
COLLECT = '{Tap|Click|Pick} the good icons and avoid the bad'
# New Rules' three: Sequences, a ring of words (or faces), and Rhythm and DJ Fever with all the stories make of them
IN_ORDER = '{Tap|Click|Pick} the items in the order shown'
RIGHT_ONE = '{Tap|Click|Press A} when the right one passes'
GOOD_ONES = '{Tap|Click|Press A} when a good one passes'
# Name entry, a puzzle's answer (InputRenderer): under the keyboard on a phone, so what's for once it's put away
TYPING = '{Tap the box to type|Type, then press Enter|}'


def _arena(action, arena):
    if arena is None or action.name in ('arena_entrance', 'arena_exit') or arena.time_up:
        return ''
    if action.name == 'arena_info':
        return CONTINUE if arena.info_ready else ''             # (it takes no OK before its hourglass has run out)
    if action.name == 'arena_menu':
        return '{Tap|Click|Pick} an option'
    if all(item == -1 for item in arena.slots):
        return ''                                               # (which game it is shows once its ring is dealt)
    return IN_ORDER if arena.keypad else RIGHT_ONE if arena.item_kind == TEXT else GOOD_ONES


def footer(engine, action, kind):
    """The bar's line for the mini-game `action` shows, in the words of input `kind`; '' for none."""
    name = action.name
    if name.startswith('arena_'):
        return fill(_arena(action, engine.nr_arena), kind)
    game = getattr(engine, name, None)
    if game is None:
        return ''
    if name == 'x360_puzzle' and game.phase == SHOWING_SCORE:
        return fill(CONTINUE, kind)
    if name == 'shs11_memory':
        line = (FIND if game.banner else REMEMBER if game.phase in (CUE, DEAL) else '' if game.phase == TIME_UP or not game.tutorial
                else CONTINUE)                                  # (the tutorial's pages wait for a press)
    elif name == 'shs11_reflex':
        line = '' if game.phase == TIME_UP or game.tutorial and game.wait_ms > 0 else CONTINUE if game.tutorial else COLLECT
    else:
        line = LINES.get(name, '')
    return fill(line, kind)
