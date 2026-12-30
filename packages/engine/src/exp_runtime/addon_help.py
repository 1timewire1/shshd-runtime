"""shshd-runtime: each game's own Help pages, and Help text that names the player's input (ADDON_HELP_PLAN.md, ROADMAP 3.72;
owner, 2026-12-17).

**The input token.** Help text and the app's own prompts say "tap" on a touch screen, "click" with a mouse and "press A"
with a controller (decision 2). A phrase in braces holds the three forms in that order, `{Touch the screen|Click|Press A}`,
and `fill` keeps the one for the input in use. A few phrases come up often enough to have names, `{tap}`, `{Tap}`, `{pause}`
and so on (WORDS). Text without braces passes through unchanged, so a string with none is already input-neutral. "A" is the
confirm button, and is shown as the pad in use has it marked (`confirm_source`: A or B, Cross or Circle), by Options' Confirm
Button.

**The Help record.** An add-on may carry one resource, HELP, a JSON document of the Help pages of the games it belongs to:

    {"version": 1,
     "games": {"nr": [{"title": "Instructions", "body": "..."}, {"title": "Controls", "body": "... {tap} ..."}],
               "brew07": [...]},
     "phone_original": false}            optional: a game not translated from a phone game (one made in the Creator,
                                         User Test); this player's own page then leaves out what it says about a phone
                                         original's keys and translated stories (stage 6)

A game key is an add-on game's (game_chooser.game_of: brew07, brew08, nr, x360, shs11, shw, chc, ch2...). Bodies take the
input token and the pause menu's paragraph breaks (blank lines). The pages are the original game's help, adapted and filled
out to the smartphone Help's coverage (decision 6); they're the game's own content, so they ride in its add-on, built from
the player's files, never in this project. A game whose add-on has none shows this player's own page and a short About
instead (`help_text_overrides.ADDON_GAME_HELP`).
"""
import json
import logging
import re

HELP = 26947                         # the Help record's resource in an add-on (beside the manifest, FEATURES 26948)
VERSION = 1

TOUCH, MOUSE, CONTROLLER = 'touch', 'mouse', 'controller'
INPUTS = (TOUCH, MOUSE, CONTROLLER)
# Named phrases: touch, mouse, controller.
WORDS = {
    'tap': ('tap', 'click', 'press A'),
    'Tap': ('Tap', 'Click', 'Press A'),
    'tapping': ('tapping', 'clicking', 'pressing A'),
    'Tapping': ('Tapping', 'Clicking', 'Pressing A'),
    'taps': ('taps', 'clicks', 'presses'),
    'touch': ('touch', 'click', 'choose'),
    'pick': ('tap', 'click', 'pick'),
    'Pick': ('Tap', 'Click', 'Pick'),
    'Touch': ('Touch', 'Click', 'Choose'),
    'pause': ('tap the gear icon in the lower left corner of the screen',
              'press Escape or click the gear icon in the lower left corner',
              'press Start'),
    'Pause': ('Tap the gear icon in the lower left corner of the screen',
              'Press Escape or click the gear icon in the lower left corner',
              'Press Start'),
}
_TOKEN = re.compile(r'\{([^{}]*)\}')
_PRESS_A = re.compile(r'\b([Pp]ress(?:ing)?) A\b')
# What the confirm button is marked on the controller in use ('A', 'B', 'Cross', 'Circle'): graphics sets it; without it, 'A'.
confirm_source = None
# The app's own touch-only prompts (the smartphone apps' string banks, and this player's mini-game screens), as the input
# token has them: `prompt` shows each in the input's words, and any other text as it is.
PROMPTS = {
    'Touch the screen to continue': '{Touch the screen|Click|Press A} to continue',
    'Touch screen to continue': '{Touch the screen|Click|Press A} to continue',
    'Touch the best choice': '{Touch|Click|Choose} the best choice',
    'Touch choice before time runs out': '{Touch choice|Click a choice|Choose} before time runs out',
    'Touch icons that maximize yardage': '{Touch|Click|Pick} icons that maximize yardage',
    'Touch icons that minimize yards lost': '{Touch|Click|Pick} icons that minimize yards lost',
    'Press OK to start': '{Tap|Click|Press A} to start',
    'Press OK to continue': '{Tap|Click|Press A} to continue',
}


# Story text's token (stage 4): a translator writes a story's instruction lines with `$[Tap|Click|Press A]` or `$[tap]`, which
# the engine fills as the line is shown (`story`, from Engine.substitute). Not `{...}`: a story's own braces are its font's
# button pictures. `input_source` gives the input in use: the player sets it to graphics.input_kind; a tool or test without
# one reads as the mouse.
_STORY_TOKEN = re.compile(r'\$\[([^\[\]]*)\]')
input_source = None


def current_input():
    """The input in use (TOUCH, MOUSE or CONTROLLER), by `input_source`."""
    try:
        return input_source() if input_source is not None else MOUSE
    except Exception:                                       # (no display yet: the mouse's words)
        return MOUSE


def story(text, kind=None, confirm=None):
    """A story line with its `$[...]` tokens filled for input `kind` (by default the one in use), as `fill` fills braces."""
    if not text or '$[' not in text:
        return text
    return _STORY_TOKEN.sub(lambda match: fill('{' + match.group(1) + '}', kind or current_input(), confirm), text)


CONFIRM_LABELS = ('A', 'B', 'Cross', 'Circle')              # (what a controller's confirm button is marked: gamepad.LABELS)


def story_forms(text):
    """Every way `story` can have shown `text`, by input and by the controller's confirm button: a save keeps a line as
    shown, and is loaded with another input (made with the mouse, synced to a phone)."""
    if not text or '$[' not in text:
        return {text}
    return {story(text, TOUCH), story(text, MOUSE), *(story(text, CONTROLLER, label) for label in CONFIRM_LABELS)}


# New Rules' minigame library names the phone's keys in lines that a story's own copy has reworded (newrules.INPUT_EDITS).
# King of Diss, Dancing Queen and the Endless games run beside the library itself, so its lines are put the same way as they
# show (2026-12-25). Only they show the library's tutorials, so those lines are here alone (the smoke test of 2026-12-26).
LIBRARY_LINES = (
    ('press ok', '$[tap]'),                     # (to start, to continue, to finish tutorial, now!)
    ('you select an item by pressing the number key that corresponds to the item.',
     'you select an item by $[tapping it|clicking it or pressing its number key|moving to it with the d-pad and pressing A].'),
    ("you'd select the heart by pressing '2'.", "you'd select the heart by $[tapping it|clicking it or pressing '2'|moving to it and pressing A]."),
    ("you'd press '2', '1', '3'.  (or '2', '3', '1')", "you'd $[tap|click|pick] the heart, then each skull."),
    ('use the number keys 1 to 6 to select the items in the sequences shown up top.',
     '$[tap|click|pick] the items on the ring to match the sequences up top.'),
)


def library_line(text, kind=None):
    """A line the arena shows, with LIBRARY_LINES' wording for input `kind` (by default the one in use)."""
    for old, new in LIBRARY_LINES:
        if text and old in text:
            text = story(text.replace(old, new), kind)
    return text


class HelpError(ValueError):
    """A Help record that can't be used: it's skipped with a warning."""


def fill(text, kind=MOUSE, confirm=None):
    """`text` with each `{...}` replaced by its form for `kind` (TOUCH, MOUSE or CONTROLLER). A brace pair that is neither
    a named phrase nor three forms is left as written. `confirm`: the controller's confirm button (by default the one in
    use's)."""
    if not text or '{' not in text:
        return text
    index = INPUTS.index(kind) if kind in INPUTS else 1

    def form(match):
        inner = match.group(1)
        parts = WORDS.get(inner) or inner.split('|')
        if len(parts) != 3:
            return match.group(0)
        if kind == CONTROLLER and (confirm is not None or confirm_source is not None):
            label = confirm if confirm is not None else confirm_source()
            return _PRESS_A.sub(lambda press: f'{press.group(1)} {label}', parts[index])
        return parts[index]
    return _TOKEN.sub(form, text)


def unknown_tokens(text):
    """The `{...}` phrases in `text` that `fill` can't read (neither a named phrase nor three forms), in order: a Help
    body's mistakes, which would show as written (the Creator and the packer report them; ADDON_HELP_PLAN.md stage 6)."""
    return [match.group(0) for match in _TOKEN.finditer(text or '')
            if match.group(1) not in WORDS and len(match.group(1).split('|')) != 3]


def problems(data):
    """What's wrong with a Help record's bytes, as messages ([] when it can be used)."""
    try:
        games = parse(data)
    except HelpError as error:
        return [str(error)]
    out = []
    for game, pages in games.items():
        for number, (title, body) in enumerate(pages, 1):
            for token in dict.fromkeys(unknown_tokens(title) + unknown_tokens(body)):
                out.append(f'game {game!r}, page {number} ({title}): {token} is neither a named phrase '
                           f'({", ".join("{" + w + "}" for w in WORDS)}) nor three forms {{touch|mouse|controller}}')
    return out


def prompt(text, kind=MOUSE):
    """One of the app's own prompts (PROMPTS) in the words of input `kind`; other text unchanged."""
    return fill(PROMPTS.get(text, text), kind) if isinstance(text, str) else text


def parse(data):
    """{game key: ((title, body), ...)} from a Help record's bytes; HelpError when it can't be used."""
    try:
        record = json.loads(data)
    except (ValueError, UnicodeDecodeError) as error:
        raise HelpError(f'not JSON: {error}') from None
    if not isinstance(record, dict) or record.get('version') != VERSION:
        raise HelpError('not a version 1 Help record')
    games = record.get('games')
    if not isinstance(games, dict) or not games:
        raise HelpError('no games')
    out = {}
    for key, pages in games.items():
        if not isinstance(key, str) or not isinstance(pages, list) or not pages:
            raise HelpError(f'game {key!r}: no pages')
        found = []
        for page in pages:
            title, body = (page.get('title'), page.get('body')) if isinstance(page, dict) else (None, None)
            if not isinstance(title, str) or not title.strip() or not isinstance(body, str):
                raise HelpError(f'game {key!r}: a page needs a title and a body')
            found.append((title, body))
        out[key] = tuple(found)
    return out


def phone_original(data):
    """Whether a Help record's games are translated from a phone game (its `phone_original`, true unless it says
    false)."""
    try:
        return json.loads(data).get('phone_original', True) is not False
    except (ValueError, UnicodeDecodeError, AttributeError):
        return True


def game_pages(library, game):
    """The Help pages ((title, body), ...) an add-on in `library` carries for add-on game `game`, or None. The first add-on
    (in the library's order) that has them wins; a broken record is skipped with a warning. Kept until the library's
    add-on list changes."""
    if library is None or not game:
        return None
    addons = getattr(library, 'addons', None) or ()
    kept = library.__dict__.get('_addon_help') if hasattr(library, '__dict__') else None
    if kept is None or kept[0] is not addons:
        tables = []
        for record in addons:
            try:
                data = library.addon_resource(record['addon'], HELP)
            except Exception as error:                              # (the content checks' business)
                logging.warning('Add-on %s: its Help could not be read: %s', record.get('addon'), error)
                continue
            if not data:
                continue
            try:
                tables.append((parse(data), phone_original(data)))
            except HelpError as error:
                logging.warning('Add-on %s: its Help is not used: %s', record.get('addon'), error)
        kept = (addons, tables)
        if hasattr(library, '__dict__'):
            library.__dict__['_addon_help'] = kept
    return next((table[game] for table, _ in kept[1] if game in table), None)


def from_phone(library, game):
    """Whether add-on game `game` is translated from a phone game: true unless the add-on carrying its pages says
    otherwise (a game made in the Creator, User Test); true when there are none."""
    if game_pages(library, game) is None:
        return True
    kept = library.__dict__.get('_addon_help') if hasattr(library, '__dict__') else None
    return next((flag for table, flag in (kept[1] if kept else ()) if game in table), True)
