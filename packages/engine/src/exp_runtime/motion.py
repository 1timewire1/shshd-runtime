"""shshd-runtime: General's Limited Animations (owner request 2026-12-04, reference/LIMITED_ANIMATIONS_PLAN.md).

One app-wide switch, off by default, for a tester on an e-ink display, where motion ghosts and each in-between frame is
another slow refresh. On, the UI shows each element in its final state at once: a portrait already in its ring, the
dialogue box already open, the page's text already out, a fade already over. Gameplay's own clocks (a mini-game's timer,
a moving target, a choice's countdown) keep running: only decoration stops.

Every animation site asks `reduced()`; nothing else keeps its own copy of the switch. The player sets it from the
shared preference (`limited_animations`, menu.SHARED_PREFERENCES) whenever that changes (Application.apply_limited_
animations) and once a frame from the open state, so desktop, Android and iOS follow the same Python code. Headless
sessions (the engine alone) leave it off unless a caller sets it.

`reduced()` never changes what a script sees: the engine's script-visible clocks (timers, waits, the dialogue's input
gates) run as before. Where a dialogue line's entrance is skipped, it is skipped the way a tap skips it
(DialogueAnimation.reduce), and a title card's likewise. A wait that only covered an animation goes with it: menus, windows,
notices and the HD word quiz's new words take a tap as soon as they show (audit SCR-6, 8, 9, MNU-4, 2026-12-30).
"""
from contextlib import contextmanager

_reduced = False


def reduced():
    """Whether Limited Animations is on: show final states, skip in-between frames."""
    return _reduced


def set_reduced(on):
    """Switch Limited Animations (the player's setting); returns whether it changed."""
    global _reduced
    on = bool(on)
    changed = on != _reduced
    _reduced = on
    return changed


def settled(value, final=1.0):
    """`value` (an animation's progress, alpha, scale...) as drawn: `final` when Limited Animations is on."""
    return final if _reduced else value


@contextmanager
def limited(on=True):
    """Limited Animations switched to `on` for a block (tests, a headless check), then back to what it was."""
    global _reduced
    was = _reduced
    _reduced = bool(on)
    try:
        yield
    finally:
        _reduced = was
