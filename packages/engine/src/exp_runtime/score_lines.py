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


def trophy_chapter(name, scene, text, tables=None):
    """The chapter a shown line earns in episode `name` (its script `scene` for a bundle, WHOLE otherwise), or None."""
    tables = _tables(tables)
    lines = tables.TROPHY.get(name)
    if not lines or digest(text) not in lines:
        return None
    return scene if name in tables.CHAPTERS else WHOLE


def complete(name, chapters, tables=None):
    """Whether a bundle's earned chapters are all of its chapters."""
    wanted = _tables(tables).CHAPTERS.get(name)
    return bool(wanted) and set(wanted) <= set(chapters)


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
