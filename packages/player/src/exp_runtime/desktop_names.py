"""shshd-runtime: Data Management's Edit Names (ROADMAP 3.86; owner, 2026-12-25): the names the player typed that the open
game keeps for its other episodes (the game profile's PLAYER_NAMES, mapped from every script), each open to change without
replaying the episode that asks for it. The main menu's only.

The list is a page of rows, each the story that asks and the name it has; a row opens a page with one field (HdPauseMenu
draws it: name_page), typed as a story's name entry is, by the same rules (text_input.py), with the on-screen keyboard while
a controller is connected. A name goes into the table the game's episodes share (MenuState.name_sets), which a story kept for
Resume shares too, so its next line has it. Left empty, a name goes back to the game's own (where it has one)."""
from dataclasses import dataclass, field
from types import SimpleNamespace

from . import graphics as pygame
from .text_input import NAME_ENTRY_ERROR, accept_name_character, validate_name

LIST_PAGE, NAME_PAGE = 'data:names', 'data:name'
ROW, SAVE = 'name:', 'name_save'
INTRO = ('These names show in every episode that uses them. Playing an episode that asks for a name again replaces it.')
NOT_NAMED = 'Not named yet'
ALERT = 'Alert'                         # (a story's name entry's own title: Desktop.input_alert)
EMPTY = 'Type a name first.'
FULL = 'That\'s as long as this name can be.'


@dataclass
class NameEntry:
    """The name page's field."""
    set: str                            # its names table (None: the library's own)
    key: str
    title: str
    default: str                        # the game's own name, '' for none
    draft: str
    metrics: dict = field(repr=False)   # the game's typing rules (Session.name_input_metrics)
    keyboard: object = None             # the on-screen keyboard, while a controller is connected

    def look(self):
        """What the page is drawn from (HdShell.options_page's key)."""
        keys = self.keyboard
        return self.key, self.draft, None if keys is None else (keys.focus, keys.shift)

    def type(self, text):
        """Type `text`; what the alert says of a character it refuses, which stops the rest, else None."""
        for char in text:
            self.draft, refused = accept_name_character(self.draft, char, **self.metrics)
            if refused:
                return FULL if char.isascii() and char.isalnum() else NAME_ENTRY_ERROR
        return None

    def erase(self):
        self.draft = self.draft[:-1]


def offered(library, scope, state):
    """[(set, key, default, label)] of the names the page lists for `scope`'s game, in the profile's order."""
    from .games import GAMES
    names = getattr(GAMES.get(getattr(library, 'game_id', None)), 'PLAYER_NAMES', {})
    keys = scope.name_keys(state)
    return [(set_key, *name) for set_key, listed in names.items() if set_key in keys for name in listed]


def stored(state, set_key, key):
    table = state.names if set_key is None else state.name_sets.get(set_key, {})
    return table.get(key) or ''


class NamePages:
    def __init__(self, app, shell):
        self.app, self.shell = app, shell
        self._names = None                      # (key, names)
        self.typing = False                     # whether this page turned text input on

    @property
    def pause(self):
        return self.shell.pause

    def names(self):
        """The names listed, kept while the episodes, the game open and the names' tables stay the same: Options asks each
        frame whether there are any, and the scope walks every episode."""
        library, state, view = self.app.library, self.app.state, getattr(self.app, 'game_view', None)
        key = None
        if hasattr(library, 'episodes_key'):
            key = id(library), library.episodes_key(), view and view['key'], id(state), tuple(state.name_sets)
        if key is None or self._names is None or self._names[0] != key:
            self._names = key, offered(library, self.app.data_scope('edit_names'), state)
        return self._names[1]

    def rows(self):
        return [(ROW + f'{set_key or ""}:{key}', label, 'named', stored(self.app.state, set_key, key) or default or NOT_NAMED)
                for set_key, key, default, label in self.names()]

    def open(self):
        self.pause.show_rows(LIST_PAGE, 'Edit Names', self.rows(), 'data:progress', text=INTRO)

    def command(self, key):
        if key == SAVE:
            self.save()
            return
        for set_key, name, default, label in self.names():
            if key == ROW + f'{set_key or ""}:{name}':
                now = stored(self.app.state, set_key, name) or default
                self.pause.entry = NameEntry(set_key, name, label, default, now, self.metrics())
                self.pause.show_rows(NAME_PAGE, label, (), LIST_PAGE)

    def metrics(self):
        """The game's rules for a typed name, as its stories have them (Session.name_input_metrics)."""
        from .fonts import load_font
        from .runtime import Session
        library = self.app.library
        fonts = SimpleNamespace(font=lambda name: load_font(library, name))
        resources = SimpleNamespace(library=library, hd_asset=library.hd_asset, dialogue_layout=lambda: fonts)
        return Session.name_input_metrics(SimpleNamespace(resources=resources))

    # -- the field ----------------------------------------------------------------------------------------------

    @property
    def entry(self):
        """The field while its page is up and takes input (not under a window), else None."""
        shell = self.shell
        if (self.app.screen != 'main' or self.app.shell is not shell or not shell.pause_open or shell.stack.stack
                or self.pause.state.screen != NAME_PAGE):
            return None
        return self.pause.entry

    def tick(self):
        """Text input on while the field takes it (a phone's keyboard with it, unless a controller types on the keys the
        page draws, as in a story: Desktop._sync_text_input), and those keys while a controller is connected."""
        entry = self.entry
        pad = pygame.controller_connected()
        if entry is not None:
            if pad and entry.keyboard is None:
                from .onscreen_keyboard import Keyboard
                entry.keyboard = Keyboard(entry.metrics, entry.draft)
            elif not pad:
                entry.keyboard = None
        wanted = entry is not None and not (pygame.touch_screen and pad)
        if wanted != self.typing:
            (pygame.key.start_text_input if wanted else pygame.key.stop_text_input)()
            self.typing = wanted

    def type(self, text):
        """Typed text into the field; a refused character opens the alert a story's name entry does (owner, 2026-12-26: it was
        a line under the field, wider than the card)."""
        refused = self.entry.type(text)
        if refused:
            self.refuse(refused)

    def refuse(self, message):
        self.shell.notify(ALERT, message)
        self.tick()                             # (the phone's keyboard goes down under the window, and comes back after it)

    def event(self, event):
        """Whether `event` was the field's (typing, erasing, Enter, a controller on the drawn keys)."""
        entry = self.entry
        if entry is None:
            return False
        if event.type == pygame.TEXTINPUT:
            self.type(event.text)
            return True
        if event.type != pygame.KEYDOWN:
            return False
        if event.key == pygame.K_BACKSPACE:
            entry.erase()
            return True
        keys, from_pad = entry.keyboard, getattr(event, 'controller', None) is not None
        steps = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        confirm = event.key in (pygame.K_RETURN, getattr(pygame, 'K_KP_ENTER', None))
        if keys is not None and event.key in steps:
            keys.move(*steps[event.key])
        elif keys is not None and from_pad and (confirm or event.key == pygame.K_SPACE):
            self.press(keys.focus)
        elif keys is not None and from_pad and event.key == getattr(pygame, 'K_i', None):
            self.press(next(i for i, (key, _) in enumerate(keys.keys) if key == 'shift'))
        elif confirm and self.pause.state.focus is None:
            self.save()
        elif event.key == pygame.K_SPACE:
            pass                                # (typed text too, which the field refuses: not a press of the lit button)
        else:
            return False
        return True

    def press(self, index):
        """A key of the drawn keyboard, by the highlight or a tap."""
        entry = self.entry
        if entry is None or entry.keyboard is None or not 0 <= index < len(entry.keyboard.keys):
            return
        entry.keyboard.focus = index
        result = entry.keyboard.press(index, entry.draft)
        if result is None:
            return
        if result[0] == 'type':
            self.type(result[1])
        elif result[0] == 'erase':
            entry.erase()
        else:
            self.save()

    def tapped(self):
        """A tap on the field: a phone's keyboard put away with Back comes again."""
        if self.typing:
            pygame.key.start_text_input()

    def leaving(self):
        """Back from the name page: whether it stays up to ask, as a name changed there would go without a word (owner,
        2026-12-29). One left as it was, or emptied where there's no name to go back to, just goes."""
        entry = self.entry
        if entry is None:
            return False
        value = entry.draft or entry.default
        if not value or value == (stored(self.app.state, entry.set, entry.key) or entry.default):
            return False

        def leave():
            self.pause.back()
            self.tick()
        self.shell.confirm('Save Name?', f'You changed this name to {value}.', 'Save', self.save, cancel=leave,
                           decline="Don't Save")
        self.tick()                             # (the phone's keyboard goes down under the window)
        return True

    def save(self):
        entry, state = self.pause.entry, self.app.state
        value = entry.draft or entry.default
        if not value:
            self.refuse(EMPTY)
            return
        if value != entry.default:
            try:
                validate_name(value, **entry.metrics)
            except ValueError:
                self.refuse(NAME_ENTRY_ERROR)   # (an older name typed by other rules, left as it was)
                return
        table = state.names if entry.set is None else state.name_sets.setdefault(entry.set, {})
        table[entry.key] = value                # (in place: a live session shares its game's table)
        self.app._attempt(state.persist)
        self.pause.row_pages = dict(self.pause.row_pages, **{LIST_PAGE: ('Edit Names', tuple(self.rows()), 'data:progress')})
        self.pause.back()
        self.tick()
