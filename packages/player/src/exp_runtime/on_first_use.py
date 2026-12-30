"""Pictures a renderer draws into, made when it first draws (shshd-runtime; audit SPD-3, 2026-12-29).

A story's view makes every kind of screen's renderer as it opens, and each made its canvas then: 5 to 25 MB for each screen
most stories never show, and all of them stayed at the main menu, where the story waits for Resume."""
from functools import cached_property


STILL = ('_shown', '_rest_drawn')       # what a renderer's canvas holds, by the renderers that leave a still page as it is


class on_first_use(cached_property):
    """A renderer's picture: made the first time it's asked for, then kept until `let_go` (or until another takes its place:
    it can be assigned)."""


def let_go(renderer):
    """Drop `renderer`'s pictures of this kind. It makes them again, empty, as it next draws; so what it noted as drawn on
    them goes too (a message page came back blank after Main Menu and Continue: audit FX3-3, 2026-12-30)."""
    held = getattr(renderer, '__dict__', None)
    if not held:
        return
    names = [name for owner in type(renderer).__mro__ for name, value in vars(owner).items() if isinstance(value, on_first_use)]
    if any([held.pop(name, None) is not None for name in names]):
        for name in STILL:
            held.pop(name, None)
