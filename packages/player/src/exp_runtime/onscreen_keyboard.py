"""The on-screen keyboard for a typed answer or a name with a controller (ROADMAP 3.74 stage 2, owner 2026-12-17:
reference/CONTROLLER_PLAN.md G1/G8). A controller has no letters, so a prompt that wants typing (CoD's puzzle answers, two
SHS prompts, User Test's book safe, every name entry) showed nothing it could press.

It offers only what the field accepts (owner, 2026-12-17): each key is tried with the same rule typing uses
(text_input.accept_name_character, with the game's Session.name_input_metrics), so the letters show in the case they
would go in (SHS's Android rule lowercases a later capital; HD's and CoD's capitalize the first letter), Shift is offered
only where it would change a letter, a key the field would refuse (a full field) is dimmed, and Space appears only for a
field that takes spaces (none in this fork: Session.name_input_metrics).

Laid out in the 320 x 480-unit column the name entry draws in, under its box (every look's box ends by 240 units) and
above the gear (422)."""
from .text_input import accept_name_character

SHIFT, ERASE, DONE, SPACE = 'shift', 'erase', 'done', 'space'
LABELS = {SHIFT: 'Shift', ERASE: 'Erase', DONE: 'Done', SPACE: 'Space'}
TOP, BOTTOM, LEFT, WIDTH = 246, 414, 8, 304     # the panel, in column units
PAD, GAP = 7, 4


def rows(allow_space=False, shift=True):
    """The keys, row by row: QWERTY, as a console's keyboard (each row's width in key units: 10)."""
    return [list('1234567890'), list('qwertyuiop'), list('asdfghjkl'), [*([SHIFT] if shift else []), *'zxcvbnm', ERASE],
            [SPACE, DONE] if allow_space else [DONE]]


def widths(row):
    """Each key's width in key units: Shift and Erase take one and a half; Done four, Space six."""
    return [{SHIFT: 1.5, ERASE: 1.5, DONE: 4, SPACE: 6}.get(key, 1) for key in row]


def geometry(allow_space=False, shift=True):
    """[(key, (x, y, w, h))] in column units, rows centred in the panel."""
    grid = rows(allow_space, shift)
    unit = (WIDTH - 2 * PAD) / 10
    tall = (BOTTOM - TOP - 2 * PAD) / len(grid)
    keys = []
    for r, row in enumerate(grid):
        sizes = widths(row)
        x = LEFT + PAD + (10 - sum(sizes)) * unit / 2
        y = TOP + PAD + r * tall
        for key, size in zip(row, sizes):
            keys.append((key, (x + GAP / 2, y + GAP / 2, size * unit - GAP, tall - GAP)))
            x += size * unit
    return keys


class Keyboard:
    """What each key types for `draft` under the game's `metrics` (Session.name_input_metrics), and the highlight."""

    def __init__(self, metrics, draft=''):
        self.metrics = dict(metrics)
        self.keys = geometry(self.metrics.get('allow_space', False))
        self.focus = next(i for i, (key, _) in enumerate(self.keys) if key == 'q')
        self.shift = not draft                      # (a phone keyboard's capital for the first letter)

    def typed(self, draft, char):
        """What `char` adds to `draft`, or None where the field refuses it."""
        new, error = accept_name_character(draft, char, **self.metrics)
        return None if error else new[len(draft):]

    def shift_useful(self, draft):
        """Whether Shift changes any letter now (SHS's Android rule: only the first; HD and CoD: all but the first)."""
        for c in 'abcdefghijklmnopqrstuvwxyz':
            low, high = self.typed(draft, c), self.typed(draft, c.upper())
            if low is not None and high is not None and low != high:
                return True
        return False

    def labels(self, draft):
        """[(text, enabled)] for every key, in `keys` order."""
        useful = self.shift_useful(draft)
        out = []
        for key, _ in self.keys:
            if key in LABELS:
                enabled = {SHIFT: useful, ERASE: bool(draft), DONE: True,
                           SPACE: self.typed(draft, ' ') is not None}[key]
                out.append((LABELS[key], enabled))
                continue
            char = key.upper() if self.shift and useful else key
            text = self.typed(draft, char)
            # (refused, as in a full field: shown dim, a capital where it would have been the first letter)
            out.append((text, True) if text is not None else (char if draft else char.upper(), False))
        return out

    def move(self, dx, dy):
        """The highlight one key across (wrapping in its row) or one row up or down (to the key nearest above or below)."""
        _, (x, y, w, h) = self.keys[self.focus]
        if dx:
            row = [i for i, (_, rect) in enumerate(self.keys) if rect[1] == y]
            self.focus = row[(row.index(self.focus) + dx) % len(row)]
            return
        ys = sorted({rect[1] for _, rect in self.keys})
        target = ys.index(y) + dy
        if not 0 <= target < len(ys):
            return
        centre = x + w / 2
        row = [i for i, (_, rect) in enumerate(self.keys) if rect[1] == ys[target]]
        self.focus = min(row, key=lambda i: abs(self.keys[i][1][0] + self.keys[i][1][2] / 2 - centre))

    def press(self, index, draft):
        """('type', text) | ('erase',) | ('done',) | None for the key at `index`; Shift turns itself on and off, and a
        typed letter turns it off (a phone keyboard's one-shot Shift)."""
        key = self.keys[index][0]
        text, enabled = self.labels(draft)[index]
        if not enabled:
            return None
        if key == SHIFT:
            self.shift = not self.shift
            return None
        if key == ERASE and len(draft) <= 1:
            self.shift = True                       # (empty again: the first letter's capital, as at the start)
        if key in (ERASE, DONE):
            return (key,)
        self.shift = False
        return 'type', ' ' if key == SPACE else text
