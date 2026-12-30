"""shshd-runtime: Search in the episode lists (ROADMAP 3.79; the idea list, owner 2026-12-25 and 2026-12-28): the chooser's All
Episodes, and each game's Episodes On Demand and Now Airing (desktop_episode_list_hd.HdEpisodeList, in every look).

The magnifier in the list's footer opens a field over the rows. What's typed there leaves the episodes whose title holds every
word of it, in the list's own order and under their own headers, folded groups included. The field's x, Back and Escape close
it, and the list is as it was. A finger scrolling the list (or Enter) puts a phone's keyboard away, a tap on the field brings
it back. A controller opens it with Back / View / Share and types on the on-screen keyboard (onscreen_keyboard.py), drawn over
the list's lower part. The search isn't kept: a list opens whole."""
import functools
import unicodedata

from . import graphics as pygame
from .episode_index import PickerRow
from .onscreen_keyboard import DONE, Keyboard, geometry

SEARCH = ('search',)                    # the footer's magnifier, and a tap on the field
CLOSE = ('search_close',)               # the field's x
KEY = 'search_key'                      # (KEY, index): a key of the on-screen keyboard
LONGEST = 40                            # characters
HINT, NONE_FOUND = 'Search titles', 'No episodes found.'


PLAIN = {code: None if chr(code) in "'`" else chr(code).lower() if chr(code).isalnum() else ' ' for code in range(128)}


@functools.lru_cache(maxsize=8192)
def plain(text):
    """`text` as titles are compared: no case, accents or punctuation ("Men's" is "mens", "Pre-Season" "pre season").
    Kept: All Episodes compares over a thousand titles at each letter (60-90 ms of a g54's frame before, 2026-12-28)."""
    text = str(text)
    if text.isascii():
        return ' '.join(text.translate(PLAIN).split())
    text = unicodedata.normalize('NFKD', text).casefold()
    text = ''.join(c for c in text if not unicodedata.combining(c) and c not in "'’‘`")
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in text).split())


def matches(words, titles):
    """Whether one of an episode's `titles` holds every one of the typed `words` (each anywhere in it: "ball" is in
    "Football")."""
    return holds(words, map(plain, titles))


def holds(words, titles):
    """`matches`, for titles that are `plain` already."""
    return any(all(word in title for word in words) for title in titles)


class SearchKeyboard(Keyboard):
    """The on-screen keyboard for the search field: letters, digits and spaces, with no case and so no Shift."""

    def __init__(self, draft=''):
        super().__init__({'allow_space': True}, draft)
        self.keys, self.shift = geometry(True, shift=False), False
        self.focus = next(i for i, (key, _) in enumerate(self.keys) if key == 'q')

    def typed(self, draft, char):
        return accepted(draft, char.lower()) or None


def accepted(query, text):
    """What of `text` the field takes after `query`: printable characters, no second space, up to LONGEST."""
    out = ''
    for char in text:
        now = query + out
        if len(now) >= LONGEST:
            break
        if char.isprintable() and not (char.isspace() and (not now or now.endswith(' '))):
            out += ' ' if char.isspace() else char
    return out


class EpisodeSearch:
    """An open search: what's typed, whether typing goes to it, and a controller's keys while it types with them."""

    def __init__(self, scroll=0, pad=False):
        self.query, self.typing, self.scroll = '', True, scroll      # (`scroll`: the whole list's, to go back to)
        self.keyboard = SearchKeyboard() if pad else None

    def look(self):
        keys = self.keyboard if self.typing else None
        return self.query, None if keys is None else keys.focus

    def words(self):
        return plain(self.query).split()


class SearchableList:
    """The search of an episode list (a mixin of HdEpisodeList): its rows, its input and its text input."""
    search = None                       # the open EpisodeSearch
    from_pad = False                    # whether the last key was a controller's
    _found = None                       # (the model's rows, the words, the rows they leave)
    _titles = None                      # (the model's rows, {record id: its titles as they're compared}), while a search is open

    def searchable(self):
        """Whether the footer has the magnifier: a list on the menu card, not a tick list, a locked game's or the Restore
        list."""
        return self.card is not None and self.choosing is None and self.locked is None and not self.show_restore

    def shown_rows(self):
        """The model's rows, or while something is typed those episodes of theirs that match."""
        rows = self.model.rows
        words = self.search.words() if self.search is not None else []
        if self.search is None:
            self._titles = None
        if not words:
            return rows
        kept = self._found
        if kept is None or kept[0] is not rows or kept[1] != words:
            found = []
            # (kept with the list, not in `plain`'s cache: past its size every letter prepared every title again; NEW-3)
            if self._titles is None or self._titles[0] is not rows:
                self._titles = rows, {}
            titles = self._titles[1]

            def of(r):
                key = r['id'], self.model.label(r)
                if key not in titles:
                    titles[key] = tuple({plain(title) for title in (key[1], *r.get('titles', ()), *r.get('aliases', ()))})
                return titles[key]
            for row in rows:
                episodes = tuple(r for r in row.episodes if holds(words, of(r)))
                if episodes:
                    found.append(PickerRow(row.key, row.title, episodes))
            kept = self._found = (rows, words, found)
        return kept[2]

    def finding(self):
        return self.search is not None and bool(self.search.words())

    def is_open(self, row):
        """Whether a group shows its episodes: not folded, untitled, or searched."""
        return row.key in self.expanded or not row.title or self.finding()

    def enter(self, selected):
        self.search = self._found = None
        super().enter(selected)

    # -- opening, typing, closing ---------------------------------------------------------------------------------

    def open_search(self):
        """The magnifier, or a tap on the field: typing goes to it."""
        if self.search is None:
            if not self.searchable():
                return
            self.search = EpisodeSearch(self.scroll_y, self.from_pad)
            self.fling.stop()
        else:
            self.search.typing = True
            if self.from_pad and self.search.keyboard is None:
                self.search.keyboard = SearchKeyboard(self.search.query)
            elif not self.from_pad:
                self.search.keyboard = None
        self.act_focus = False

    def close_search(self):
        """Whether there was one to close: the whole list again, where it was."""
        if self.search is None:
            return False
        self.scroll_y, self.search, self._found = self.search.scroll, None, None
        self.fling.stop()
        self.clamp()
        return True

    def set_query(self, query):
        """What's typed changed: the list from its top, nothing highlighted."""
        if query != self.search.query:
            self.search.query = query
            self.scroll_y, self.selected, self.keyboard = 0, None, False
            self.fling.stop()

    def stop_typing(self, highlight):
        """Enter, or the on-screen keyboard's Done: the keys go to the list, its first row highlighted (`highlight`)."""
        self.search.typing = False
        if highlight and not self.keyboard and self.shown_rows():
            self.key(pygame.K_DOWN)

    def search_command(self, command):
        if command == SEARCH:
            self.open_search()
        elif command == CLOSE:
            self.close_search()
        elif command[0] == KEY and self.search is not None and self.search.keyboard is not None:
            self.press_key(command[1])

    def press_key(self, index):
        search = self.search
        if not 0 <= index < len(search.keyboard.keys):
            return
        search.keyboard.focus = index
        result = search.keyboard.press(index, search.query)
        if result is None:
            return
        if result[0] == 'type':
            self.set_query(search.query + result[1])
        elif result[0] == 'erase':
            self.set_query(search.query[:-1])
        elif result[0] == DONE:
            self.stop_typing(True)

    def search_event(self, event):
        """Whether `event` was the field's: typed text, erasing, Enter, a controller on the drawn keys. The arrows go on to
        the list (not under those keys), and Enter with a row highlighted opens it."""
        if event.type == pygame.KEYDOWN:
            self.from_pad = getattr(event, 'controller', None) is not None
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.from_pad = False
        search = self.search
        if search is None or not search.typing or self.popup or self.alert:
            return False
        if event.type == pygame.TEXTINPUT:
            self.set_query(search.query + accepted(search.query, event.text))
            return True
        if event.type != pygame.KEYDOWN:
            return False
        steps = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        confirm = event.key in (pygame.K_RETURN, getattr(pygame, 'K_KP_ENTER', None))
        if event.key == pygame.K_BACKSPACE:
            self.set_query(search.query[:-1])
        elif search.keyboard is not None and event.key in steps:
            search.keyboard.move(*steps[event.key])
        elif search.keyboard is not None and self.from_pad and confirm:
            self.press_key(search.keyboard.focus)
        elif event.key in (pygame.K_UP, pygame.K_DOWN):
            return False
        elif confirm:
            if self.keyboard and self.selected is not None:
                return False
            self.stop_typing(not pygame.touch_screen or self.from_pad)
        return True                         # (a letter's key: its text comes as TEXTINPUT, and it is no shortcut here)

    def wants_text(self):
        """Whether text input should be on (a phone's keyboard with it, unless a controller types on the drawn keys)."""
        search = self.search
        return (search is not None and search.typing and not self.popup and not self.alert
                and not (pygame.touch_screen and search.keyboard is not None))


class SearchInput:
    """Text input on while the open list's field takes it: once a frame from Application.tick."""

    def __init__(self):
        self.on = False

    def tick(self, picker, blocked=False):
        """`picker`: the list on screen, or None; `blocked`: a message or window covers it."""
        wanted = picker is not None and not blocked and getattr(picker, 'search', None) is not None and picker.wants_text()
        if wanted != self.on:
            self.on = wanted
            if wanted:
                pygame.key.start_text_input()
            elif picker is not None:        # (another screen: Application.show has turned it off, and a story may want it)
                pygame.key.stop_text_input()

    def again(self):
        """The field tapped: a phone's keyboard put away with the phone's own Back comes again."""
        if self.on:
            pygame.key.start_text_input()
