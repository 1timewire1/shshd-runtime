"""LAN sync's pages and the app's side of it (Data Management's Sync Devices, owner 2026-10-30).

lan_sync.py finds the other device and moves the files; this decides what is sent and what a receiver does with it:

- **Sender** (Send to Another Device): a page of switches for what goes (SYNC_CATEGORIES),
  then Find Receiver, a page of the receivers heard on the network. Choosing one connects. In a game, that game is
  sent; from the game chooser's Options, both games (or the one chosen on the page's Games row).
- **Receiver** (Receive from Another Device): a page saying it waits, with this device's name and address. It takes
  each sent game it has a library of, whether that game is open or not (or no game is: the chooser).
- Both: once connected, each asks its person "Send to X? / Receive from X?" with the same four-digit code; then the
  busy card shows the transfer, and a notice how it went (or the short reason it failed).

What goes is a progress bundle per game (progress_bundle.py: the saved games and trees when Saved Games & Trees is on,
the names when Names is, the shared options but those that stay per device when Options is) and the episodes the
receiver lacks. The receiver merges each bundle: each episode it holds replaces that episode's saves and tree there,
every other episode's stay. What would be replaced (and the options, the names) goes
first into the receiver's backups folder, as a "before sync" backup Restore Progress can bring back.

A sent game the receiver has no library of (owner, 2026-10-30) is named after the sync, and both people are asked
again: yes sends the sender's whole library of it (LIBRARY_PARTS), installed where that game's library belongs.
"""
from contextlib import contextmanager, nullcontext
import logging
import os
from pathlib import Path
import shutil
import socket
import tempfile
import time

from . import lan_sync
from .games import GAMES
from .menu import SHARED_PREFERENCES

SYNC_CATEGORIES = (('progress', 'Saved Games & Trees'), ('names', 'Names'), ('options', 'Options'),
                   ('episodes', 'Episodes & Add-Ons'))
GAMES_LABEL = 'Games'
# Options that stay per device (owner, 2026-10-30): the vibration switches, the controller's own settings, and
# how this screen is read: Limited Animations, Dark Mode and the text sizes. (Start In and the chosen folders are app settings,
# never in a bundle.)
DEVICE_OPTIONS = ('vibration', 'device_vibration', 'controller_confirm', 'grid_controls', 'limited_animations', 'dark_mode',
                  'text_size', 'menu_text_size')
SEND_PAGE, FIND_PAGE, RECEIVE_PAGE, SYNC_PAGE = 'data:send', 'data:find', 'data:receive', 'data:sync'
HINT_S = 15         # Find Receiver looking this long with none found says what to check (owner, 2026-12-29)
FIND_HINT = ('Still looking. Open Receive on the other device, and put both on the same Wi-Fi. Guest networks often keep devices '
             'from finding each other.')
QUESTIONS = ('confirm', 'confirm_full')         # a session's statuses while its people are asked


def device_name():
    """This device's name, as the other device shows it (SHSHD_DEVICE_NAME names it instead: two copies on one
    computer, play-sync-test.ps1)."""
    from . import graphics
    name = os.environ.get('SHSHD_DEVICE_NAME')
    if not name:
        name = getattr(graphics, 'device_name', None)
        name = name() if callable(name) else None
    return (name or socket.gethostname() or 'This device')[:40]


def hold_multicast(held):
    """While the sender listens for beacons, a phone must keep its Wi-Fi taking broadcasts (Android drops them to save
    power without a multicast lock): the host's `graphics.hold_multicast`, where it has one."""
    from . import graphics
    hold = getattr(graphics, 'hold_multicast', None)
    if callable(hold):
        try:
            hold(held)
        except Exception as error:              # a phone without it still finds receivers it is told of
            logging.warning('Sync: multicast lock: %s', error)


def titles(games):
    """Games as a sentence names them ("Surviving High School and Cause of Death")."""
    return ' and '.join(GAMES[game].TITLE for game in games)


def open_library(app, game):
    """A game's library and its menu state: the open one's own, else opened for the job (closed after)."""
    if app.library is not None and app.library.game_id == game:
        return nullcontext((app.library, app.state))
    return app.opened_library(game)


# SHSHD_SYNC_LOOPBACK=1 keeps sync to this computer's loopback: two copies of the app syncing with each other, with no
# firewall question (play-sync-test.ps1).
LOOPBACK = os.environ.get('SHSHD_SYNC_LOOPBACK') == '1'


class ShellPages:
    """Sync's pages and windows in a game's menus: the HD shell's pause menu."""

    def __init__(self, app):
        self.app = app

    @property
    def menu(self):
        return self.app.shell.pause

    def screen(self):
        shell = self.app.shell
        return shell.pause.state.screen if shell is not None and shell.pause_open else None

    def notify(self, title, text):
        self.app.shell.notify(title, text)

    def confirm(self, title, text, verb, action):
        self.app.shell.confirm(title, text, verb, action)

    def asking(self):
        shell = self.app.shell
        return shell is not None and bool(shell.stack.stack) and shell.stack.current == shell.CONFIRM_MENU

    def close(self):
        if self.asking():
            self.app.shell.close_window()


class ChooserPages:
    """Sync's pages and windows in the game chooser's Options (desktop_app_hd.AppOptions): no library is open there."""

    def __init__(self, app):
        self.app = app
        self.window = None              # the question this flow put up

    @property
    def options(self):
        return self.app.app_screens.options

    @property
    def menu(self):
        return self.options.menu

    def screen(self):
        return self.menu.state.screen if self.app.screen == 'options' else None

    def notify(self, title, text):
        self.options.notice(title, text)

    def confirm(self, title, text, verb, action):
        self.window = self.options.ask = (title, text, ('No', verb), (None, action))

    def asking(self):
        return self.window is not None and self.options.ask is self.window

    def close(self):
        if self.asking():
            self.options.ask = None


class SyncFlow:
    # The network the sessions use (a test on one machine keeps them to its loopback).
    BIND, BEACON_ADDRESSES = ('127.0.0.1', ['127.0.0.1']) if LOOPBACK else ('0.0.0.0', None)
    DISCOVERY_PORT, PORT = lan_sync.DISCOVERY_PORT, lan_sync.PORT
    # The sender also probes each address of its network (lan_sync.probe): iOS can't send or hear beacons. Not on the
    # loopback, where both copies' beacons are heard.
    SCAN = not LOOPBACK

    def scan_addresses(self):
        return lan_sync.scan_addresses() if self.SCAN else None

    def __init__(self, app):
        self.app = app
        self.choices = {key: True for key, _ in SYNC_CATEGORIES}
        self.game = None                # the chooser's Games row: one game, or None for every game with a library
        self.ui = None                  # ShellPages or ChooserPages: where this flow's pages are
        self.finder = self.receiver = self.session = None
        self.devices = []
        self.asked = None               # the question (a QUESTIONS status) put to this person for this session
        self.stage = None               # the receiver's folder for what arrives
        self.provider = None            # the sender's SendProvider (its folder holds the bundles it packed)
        self.pending = {}               # game -> (names data, options) for the UI thread to apply, from the receiver
        self.came = []                  # what the receiver has synced so far, as sentences
        self.finding_since = 0.         # when Find Receiver began to look (time.monotonic)
        self.stale = None               # a stage still being read when the app closed
        self.result = None              # (title, message) of the last sync's notice (the test channel's `sync status`)

    # -- pages --------------------------------------------------------------------------------------------------

    def pages(self):
        """Where this flow's pages go: the open game's menus, or the chooser's Options."""
        self.ui = ChooserPages(self.app) if self.app.library is None else ShellPages(self.app)
        return self.ui

    def games(self):
        """What a send takes: the open game, or (the chooser) the Games row's choice of those with a library."""
        if self.app.library is not None:
            return [self.app.library.game_id]
        have = self.app.games_with_libraries()
        return [self.game] if self.game in have else have

    def switches(self):
        """The send page's switch values (and the chooser's Games value), for the menu's settings."""
        values = {f'sync_{key}': value for key, value in self.choices.items()}
        values['sync_games'] = 'Both' if self.game is None else GAMES[self.game].TITLE
        return values

    def toggle(self, key):
        key = key[len('sync_'):]
        self.choices[key] = not self.choices[key]
        self.show_send_page(reopen=False)

    def cycle_games(self):
        """The chooser's Games row: both, then each game."""
        order = [None] + self.app.games_with_libraries()
        self.game = order[(order.index(self.game) + 1) % len(order)] if self.game in order else None

    def show_send_page(self, reopen=True):
        ui = self.ui if not reopen else self.pages()
        rows = []
        if self.app.library is None and len(self.app.games_with_libraries()) > 1:
            rows.append(('sync_games', GAMES_LABEL, 'cycle'))
        rows += [(f'sync_{key}', label, 'switch') for key, label in SYNC_CATEGORIES]
        rows += [('sync_find', 'Find Receiver')]
        if reopen:
            ui.menu.show_rows(SEND_PAGE, 'Send', rows, SYNC_PAGE)
        else:
            ui.menu.row_pages = dict(ui.menu.row_pages, **{SEND_PAGE: ('Send', tuple(rows), SYNC_PAGE)})

    def find(self):
        """Find Receiver: listen for receivers' beacons and probe the network for them, and list them on a page as they
        are found."""
        ui = self.ui or self.pages()
        if not any(self.choices[key] for key, _ in SYNC_CATEGORIES):
            ui.notify('Nothing to Send', 'Turn on at least one of the things to send.')
            return
        self.stop()
        hold_multicast(True)
        try:
            self.finder = lan_sync.Finder(port=self.DISCOVERY_PORT, bind=self.BIND, scan=self.scan_addresses(),
                                          scan_port=self.PORT)
        except OSError as error:
            hold_multicast(False)
            logging.warning('Sync: cannot listen for receivers: %s', error)
            ui.notify('Cannot Search', 'This device cannot listen on the network right now. Close any other copy of '
                      'SHSHD Runtime and try again.')
            return
        self.devices, self.finding_since = [], time.monotonic()
        ui.menu.show_rows(FIND_PAGE, 'Choose Receiver', self.device_rows(), SEND_PAGE)

    def device_rows(self):
        if not self.devices:
            return [('sync_none', 'Looking for receivers...')]
        return [(f'sync_device:{index}', device.name) for index, device in enumerate(self.devices)]

    def choose(self, key):
        """A receiver's row: connect, and send once both people have said yes."""
        index = int(key.split(':', 1)[1])
        if index >= len(self.devices) or self.finder is None:
            return          # (no finder: a row pressed again while the first press connects)
        device = self.devices[index]
        self.finder.stop()
        self.finder = None
        hold_multicast(False)
        categories = [key for key, _ in SYNC_CATEGORIES if self.choices[key]]
        games = self.games()
        self.asked = None
        # From inside a game, that game alone (owner, 2026-12-09; ROADMAP 3.69); the chooser sends whole libraries.
        scope = self.app.data_scope('sync_send') if self.app.library is not None else None
        from .data_scope import scope_hello
        self.provider = SendProvider(self.app, categories, games, scope)
        self.session = lan_sync.SendSession(
            device.address, device.port, name=device_name(), app_version=self.app_version(), games=games,
            categories=categories, backup=True, provider=self.provider,
            scope=scope_hello(scope)).start()

    def receive(self):
        """Receive from Another Device: wait for a sender, on a page saying how to be found."""
        self.stop()
        ui, app = self.pages(), self.app
        # The stage sits by the libraries (a whole library sent is moved from it into its place).
        home = app.library.directory if app.library is not None else app.library_path(next(iter(GAMES))).parent
        home.mkdir(parents=True, exist_ok=True)
        clear_stale_stages(home)
        self.stage = Path(tempfile.mkdtemp(prefix='.sync-', dir=home))
        try:
            self.receiver = lan_sync.Receiver(
                self.stage, name=device_name(), app_version=self.app_version(),
                game=app.library.game_id if app.library is not None else '', host=ReceiveHost(self), port=self.PORT,
                bind=self.BIND, beacon_addresses=self.BEACON_ADDRESSES, discovery_port=self.DISCOVERY_PORT)
        except OSError as error:
            logging.warning('Sync: cannot wait for a sender: %s', error)
            self.stop()
            ui.notify('Cannot Receive', 'This device cannot listen on the network right now.')
            return
        body = (f'This device is waiting for a sender.\n\nOn the other device, choose Send to Another Device, then '
                f'Find Receiver, and pick "{device_name()}" ({self.receiver.address}).\n\nOn a computer, allow SHSHD '
                f'Runtime on private networks if Windows asks.')
        ui.menu.show_text(RECEIVE_PAGE, 'Receive', body, SYNC_PAGE)

    @staticmethod
    def app_version():
        try:
            from .app_info import runtime_version
            return runtime_version()
        except Exception:
            return ''

    # -- each frame -----------------------------------------------------------------------------------------------

    @property
    def active(self):
        return self.finder is not None or self.receiver is not None or self.session is not None

    def tick(self):
        if not self.active or self.ui is None:
            return
        ui = self.ui
        screen = ui.screen()
        session = self.current()
        if self.finder is not None:
            if screen != FIND_PAGE:
                self.stop()                     # the page was left
                return
            # Every receiver is listed: one takes any game, opened for the sync or installed whole.
            devices = self.finder.devices()
            if [d.key for d in devices] != [d.key for d in self.devices]:
                self.devices = devices
                ui.menu.row_texts = dict(ui.menu.row_texts, **{FIND_PAGE: None})
                ui.menu.row_pages = dict(ui.menu.row_pages, **{FIND_PAGE: ('Choose Receiver', tuple(self.device_rows()),
                                                                           SEND_PAGE)})
            elif not devices and ui.menu.row_texts.get(FIND_PAGE) is None and time.monotonic() - self.finding_since >= HINT_S:
                ui.menu.row_texts = dict(ui.menu.row_texts, **{FIND_PAGE: FIND_HINT})
        if self.receiver is not None and session is None and screen != RECEIVE_PAGE:
            self.stop()
            return
        if session is None or self.app.busy:
            return
        if session.status in QUESTIONS:
            if self.asked != session.status:
                self.asked = session.status
                self.ask(session)
            elif not ui.asking() and session._answer is None:
                session.confirm(False)          # No, or the window closed
            elif session._answer:
                self.start_job(session)         # this person said yes: wait for the other under the busy card
            return
        if self.asked is not None:
            ui.close()                          # the other person said no first
        if session.status == 'transfer':
            self.start_job(session)
        elif session.finished:
            self.finished(session)

    def ask(self, session):
        sending = isinstance(session, lan_sync.SendSession)
        verb = 'Send' if sending else 'Receive'
        if session.status == 'confirm':
            title = f'{"Send to" if sending else "Receive from"} {session.peer}?'
            message = f'Check that {session.peer} shows the code {session.code}, then press {verb}.'
            if not sending:
                message += ' What it replaces here is backed up first.'
        else:
            from .application import size_text
            games, size = session.full
            named = titles(games)
            title = f'{verb} {named} Too?'
            lacks = (f'{session.peer} has no {named} library' if sending else f'This device has no {named} library')
            message = (f'{lacks}. {"Send" if sending else session.peer + " can send"} the whole library '
                       f'({size_text(size)}): the game, its episodes, saved games, Decision Trees and names.')
        self.ui.confirm(title, message, verb, lambda: session.confirm(True))

    def start_job(self, session):
        title = 'Sending' if isinstance(session, lan_sync.SendSession) else 'Receiving'
        self.app.start_data_job(title, lambda library: self.wait(session), self.job_done)

    def job_done(self, session):
        if session.finished:
            self.finished(session)
        # Else a question came (a whole library): tick puts it to this person.

    def current(self):
        if self.session is not None:
            return self.session
        return self.receiver.session if self.receiver is not None else None

    def wait(self, session):
        """The busy card's job: the session's own progress until it ends, or until a question this person has not
        answered comes (a whole library: the job ends, so the window can show)."""
        while not session.finished and not (session.status == 'confirm_full' and session._answer is None):
            self.app.progress_text = ('Cancelling...' if session.cancelled and not session.changing else
                                      (session.progress if session.status == 'transfer' else '') or
                                      f'Waiting for {session.peer or "the other device"}...')
            time.sleep(0.1)
        return session

    def cancellable(self):
        """Whether the busy card offers Cancel: not while this device's library is being changed (audit SYNC-5)."""
        session = self.current()
        return session is not None and not (session.finished or session.changing or session.cancelled)

    def cancel(self):
        self.current().cancel()

    def finished(self, session):
        """How it went: the receiver applies the names and options on this thread, then both show a notice."""
        ui = self.ui
        ui.close()                              # the other person said no first
        received = isinstance(session, lan_sync.ReceiveSession)
        left_out = getattr(self.provider, 'left_out', 0)
        partly = ' '.join(self.came) or session.partly or ('The saved games were synced.' if self.pending else '')
        self.came = []
        self.stop()
        if ui.screen() in (FIND_PAGE, RECEIVE_PAGE):
            # Its search or waiting room closed with the session: the page before it (the g54 and the PC, 2026-11-19:
            # a receiver listed after a send did nothing, and Receive said "waiting" while nothing listened).
            ui.menu.back()
        app, done = self.app, session.status == 'done'
        # Whatever became of the rest, the names and marks of saved games that are in go in with them, and a story left for
        # the main menu goes (it would hide what came, and its next save replace it: see delete_save) (audit SYNC-6).
        changed = done or bool(partly)
        trouble = self.settle()
        if app.library is not None and changed:
            if received:
                app.drop_game()
            app.refresh_saves()
            app.picker = None
        message = session.message or ('Done.' if done else lan_sync.LOST)
        if left_out:
            trouble.append(f'{left_out} damaged file{"s" if left_out != 1 else ""} on this device could not be sent: Verify '
                           f'Library, in Data Management, finds {"them" if left_out != 1 else "it"}.')
        if done:
            self.result = ('Sync Complete', ' '.join([message, *trouble]))
        elif partly:
            self.result = ('Sync Not Finished', ' '.join([partly, f'The rest was not: {message}', *trouble]))
        else:
            self.result = ('Sync Failed', message)
        ui.notify(*self.result)
        if received and changed and app.library is not None:
            app.prepare_previews()              # the episodes that came (the picker's previews)

    def settle(self):
        """The names, marks and options that came with saved games now in place, put in (on the UI thread); what couldn't be,
        as sentences. The app closing calls it too: a sync being applied then is finished first."""
        from .application import ERRORS
        from .data_scope import sent_scope
        pending, self.pending = self.pending, {}
        trouble = []
        for game, (player, options, sent) in pending.items():
            try:
                with open_library(self.app, game) as (library, state):
                    self.apply(player, options, state, sent_scope(library, sent))
            except ERRORS as error:
                logging.warning('Sync: the names and marks could not be saved: %s', error)
                trouble.append(f'The names and marks could not be saved: {error}')
        stale, self.stale = self.stale, None
        if stale is not None:
            shutil.rmtree(stale, ignore_errors=True)
        return trouble

    def apply(self, player, options, state=None, scope=None):
        """A received bundle's names (merged: the sender's win, the receiver's others stay), warp lock, finished episodes
        (added to the receiver's) and options (those this app knows, outside DEVICE_OPTIONS), into `state` (the open
        library's by default). With a game's `scope` (a sync sent from inside a game; ROADMAP 3.69), that game's part
        alone: its names tables and stores, its episodes' marks, its own settings for its options."""
        from .menu import kept_names, kept_store, kept_tables
        app = self.app
        state = state if state is not None else app.state
        if scope is not None and not scope.whole:
            player = self.scoped(player, state, scope)
        names, name_sets = player.get('names'), player.get('name_sets')
        if isinstance(names, dict):
            state.names.update(kept_names(names)[0])     # (what the app can read back: audit SYNC-15)
        if isinstance(name_sets, dict):
            for key, table in kept_tables(name_sets).items():
                state.name_sets.setdefault(key, {}).update(table)
        if isinstance(player.get('stores'), dict) and hasattr(state, 'stores'):
            for key, table in kept_tables(player['stores'], kept_store).items():       # (the sender's values win, as names do)
                state.stores.setdefault(key, {}).update(table)
        if hasattr(state, 'split_names'):
            state.split_names()             # (an older sender's case journals go to their game's table: ROADMAP 3.69)
        if player.get('warp_unlocked'):
            state.warp_unlocked = True
        if isinstance(player.get('finished'), list):        # (finished on either device: finished on both)
            state.finished.update(key for key in player['finished'] if isinstance(key, str))
        if 'trophies' in player or 'chapter_trophies' in player:  # (C4: earned on either device: on both)
            from .menu import read_trophies
            trophies, chapters = read_trophies(player)
            state.trophies |= trophies
            for key, scripts in chapters.items():
                state.chapter_trophies.setdefault(key, set()).update(scripts)
            state.settle_trophies()
        if isinstance(player.get('played'), dict) and hasattr(state, 'played'):    # (F3: the later time of the two)
            from .menu import merge_played, read_played
            merge_played(state.played, read_played(player))
        if isinstance(player.get('favorites'), dict) and hasattr(state, 'favorites'):   # (3.84: the later tap of the two)
            from .menu import merge_favorites, read_favorites
            merge_favorites(state.favorites, read_favorites(player))
        if isinstance(player.get('read_lines'), dict) and hasattr(state, 'read_lines'):  # (F4: read on either: on both)
            from .menu import read_lines
            for key, lines in read_lines(player).items():
                state.read_lines.setdefault(key, set()).update(lines)
        if hasattr(state, 'adopt_older'):
            state.adopt_older()             # (an older build's, for the copy here that took its place)
        # Saved before the options: persist also writes `state`'s shared preferences, read when it was opened, so after
        # them it put the old ones back (the chooser, or another game's bundle; the PC from the g54, 2026-11-19).
        state.persist()
        if isinstance(options, dict) and scope is not None and not scope.whole:
            self.apply_game_settings(options, scope)
        elif isinstance(options, dict):
            options = {key: value for key, value in options.items() if key not in DEVICE_OPTIONS}
            if app.state is not None:
                app.apply_options(options)      # shared: the open game's, whichever game's bundle they came in
            else:
                # The chooser: the shared copy (settings.json), as its Options sets them; the next game opened takes it.
                from .languages import with_preferred
                from .menu import accepted_preferences
                app.settings.set_preferences(accepted_preferences(with_preferred(options)))

    @staticmethod
    def scoped(player, state, scope):
        """A received player.json's part that is `scope`'s game's (its names tables and stores, its episodes' marks,
        Football Star's warp lock for SHS itself): the sender sent no more, but this device decides what is its."""
        keys, owned = scope.name_keys(state), scope.owns_id
        out = {}
        if isinstance(player.get('names'), dict) and None in keys:
            out['names'] = player['names']
        if isinstance(player.get('name_sets'), dict):
            out['name_sets'] = {key: table for key, table in player['name_sets'].items() if key in keys}
        if isinstance(player.get('stores'), dict):
            out['stores'] = {key: table for key, table in player['stores'].items() if key in scope.store_keys(state)}
        if scope.base and 'warp_unlocked' in player:
            out['warp_unlocked'] = player['warp_unlocked']
        if isinstance(player.get('finished'), list):
            out['finished'] = [key for key in player['finished'] if isinstance(key, str) and owned(key)]
        if 'trophies' in player or 'chapter_trophies' in player:
            from .menu import read_trophies, write_trophies
            trophies, chapters = read_trophies(player)
            out.update(write_trophies({key for key in trophies if owned(key)},
                                      {key: value for key, value in chapters.items() if owned(key)}))
        if isinstance(player.get('played'), dict):
            out['played'] = {key: value for key, value in player['played'].items() if owned(key)}
        if isinstance(player.get('favorites'), dict):
            out['favorites'] = {key: value for key, value in player['favorites'].items() if owned(key)}
        if isinstance(player.get('read_lines'), dict):
            out['read_lines'] = {key: value for key, value in player['read_lines'].items() if owned(key)}
        return out

    def apply_game_settings(self, options, scope):
        """A game's own settings sent with its sync (its Options category: menu.PER_GAME_PREFERENCES), kept as that
        game's on this device (settings.json `per_game`); the game, open here, takes them at once."""
        from .menu import PER_GAME_PREFERENCES, accepted_preferences
        app = self.app
        values = {key: value for key, value in accepted_preferences(options).items() if key in PER_GAME_PREFERENCES}
        if not values or not hasattr(app.settings, 'set_game_preferences'):
            return
        app._attempt(lambda: app.settings.set_game_preferences(scope.key, values))
        if app.library is not None and getattr(app, 'chooser_key', None) == scope.key:
            app.use_game_preferences()
            app.apply_every_option()

    def stop(self):
        """Leave sync: the ear, the waiting room and any session closed, the receiver's stage removed."""
        if self.finder is not None:
            self.finder.stop()
            hold_multicast(False)
        if self.receiver is not None:
            self.receiver.stop()
            if self.receiver.session is not None and self.receiver.session.changing:
                self.stage, self.stale = None, self.stage   # (the app closing as they're applied: `settle` removes it)
        if self.session is not None and not self.session.finished:
            self.session.cancel()
        self.finder = self.receiver = self.session = None
        self.devices, self.asked = [], None
        for folder in (self.stage, getattr(self.provider, 'folder', None)):
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
        self.stage = self.provider = None


def clear_stale_stages(folder):
    """Remove the stages (`.sync-...`, `.sync-send-...`) a sync left in `folder` when its app was closed or killed mid-way:
    the app runs one sync at a time and removes its own as it ends, so any found as a new one starts is stale. A cut-off
    transfer of Claire Hart's add-ons left 348 MB this way on the PC (2026-11-24), and nothing but Delete Library took it."""
    try:
        stale = [path for path in Path(folder).iterdir() if path.is_dir() and path.name.startswith('.sync-')]
    except OSError:
        return
    for path in stale:
        shutil.rmtree(path, ignore_errors=True)


def library_files(directory):
    """A library's own files (application.LIBRARY_PARTS: not a job's stage, nor anything else of the player's in its
    folder), as [(path in the library, file)]: what a whole library sent carries."""
    from .application import LIBRARY_PARTS
    directory, files = Path(directory), []
    for name in LIBRARY_PARTS:
        path = directory / name
        if path.is_file():
            files.append((name, path))
        elif path.is_dir():
            files += [(file.relative_to(directory).as_posix(), file) for file in sorted(path.rglob('*')) if file.is_file()]
    return files


MINI_GAMES = 'mini_games'       # the Mini-Games page's scores and replays (minigame_progress.py): v1.2.2 refuses a bundle with them


class SendProvider:
    """What the sender sends (lan_sync.SendSession's provider), from each game's library."""

    scope = None                        # (a game's: data_scope.DataScope; set by __init__)
    receiver_takes = frozenset()        # what the receiver says it takes beyond v1.2.2 (ReceiveHost.TAKES; SendSession sets it)

    receiver_holds = {}                 # {game: the marks of the replays it holds} (lan_sync.HELD; SendSession sets it)

    left_out = 0                        # files of this library that are damaged or gone, so not sent

    def __init__(self, app, categories, games=None, scope=None):
        self.app, self.categories = app, set(categories)
        self.games = list(games) if games is not None else [app.library.game_id]
        self.scope = scope if scope is not None and not scope.whole else None   # a game's alone (ROADMAP 3.69)
        self.folder = None              # where items() packs the bundles (SyncFlow.stop removes it)
        # The open library's state is read now, on the UI thread; another game's when its library is opened.
        self.player = self.player_data(app.state) if app.state is not None else {}
        self.options = ((self.game_settings() if self.scope is not None else self.shared_options())
                        if 'options' in self.categories else None)

    def player_data(self, state):
        if getattr(self, 'scope', None) is not None:
            # A game's part (Application.player_data's), of the categories chosen.
            data = self.app.player_data(state, self.scope)
            names = {key: data[key] for key in ('names', 'name_sets', 'stores') if key in data}
            progress = {key: value for key, value in data.items() if key not in names and key != 'names_split'}
            return dict(**(names if 'names' in self.categories else {}),
                        **(progress if 'progress' in self.categories else {}))
        player = {}
        if 'names' in self.categories:
            from .application import stores_data
            player.update(names=dict(state.names), name_sets={k: dict(v) for k, v in state.name_sets.items()},
                          stores=stores_data(getattr(state, 'stores', {})))
        if 'progress' in self.categories:
            player['warp_unlocked'] = state.warp_unlocked
            player['finished'] = sorted(state.finished)
            from .menu import write_trophies
            player.update(write_trophies(state.trophies, state.chapter_trophies))
            player['played'] = dict(getattr(state, 'played', {}))
            player['favorites'] = dict(getattr(state, 'favorites', {}))
            from .menu import write_lines
            player.update(write_lines(getattr(state, 'read_lines', {})))
        return player

    def shared_options(self):
        """The shared options but those that stay per device: the open game's, else the shared copy the chooser's
        Options shows (settings.json, over the defaults)."""
        from .languages import with_language_settings, with_preferred
        app = self.app
        from .menu import accepted_preferences, preference_defaults
        if app.state is not None:
            # (with the four languages Preferred Language replaced, which a device from before it takes; a preference newer
            # than the state's copy goes at its default)
            defaults = preference_defaults()
            return with_language_settings({key: getattr(app.state, key, defaults[key]) for key in SHARED_PREFERENCES
                                           if key not in DEVICE_OPTIONS})
        saved = with_preferred(app.settings.preferences)
        values = dict(preference_defaults(), **accepted_preferences(saved))
        return with_language_settings({key: value for key, value in values.items()
                                       if key in SHARED_PREFERENCES and key not in DEVICE_OPTIONS})

    def game_settings(self):
        """A game's own settings (menu.PER_GAME_PREFERENCES), the Options a sync from inside it sends: the shared ones
        go from the game chooser's sync (owner, 2026-12-09; ROADMAP 3.69)."""
        from .menu import PER_GAME_PREFERENCES
        state = self.app.state
        return {key: getattr(state, key) for key in PER_GAME_PREFERENCES if hasattr(state, key)}

    def keeps(self, library, record):
        """Whether an episode goes with this sync: every one, or the game's (its scope's)."""
        return self.scope is None or self.scope.keep(record)

    def addon_kept(self, library):
        """Which of a library's add-ons go with this sync: all of them; from inside an add-on game, its own and those its
        episodes declare; from SHS or CoD itself, all but the add-on games' own (game_chooser.library_games)."""
        if self.scope is None:
            return lambda addon: True
        if not self.scope.base:
            names = {name for record in self.scope.records for name, _ in library.episode_requires(record)}
            ids = {found[0]['id'] for found in map(library.addon, names) if found is not None}
            return lambda addon: addon['id'] in ids or addon.get('addon') == self.scope.addon
        from .game_chooser import library_games
        others = {game.get('addon') for game in library_games(library)}
        return lambda addon: addon.get('addon') not in others

    @contextmanager
    def library(self, game):
        with open_library(self.app, game) as (library, state):
            yield library, (self.player if state is self.app.state else self.player_data(state))

    def offer(self, games):
        """Each game's episodes it can send: imported ones (not built in, not inside the game's package)."""
        offer = {}
        for game in games:
            with self.library(game) as (library, _):
                offer[game] = [record['id'] for record in library.episodes
                               if 'file' in record and not record.get('builtin') and self.keeps(library, record)]
        return offer

    def offer_addons(self, games):
        """Each game's addons: every one the receiver lacks or holds older goes (owner, 2026-11-02), since optional ones aren't
        declared by any episode."""
        offer = {}
        for game in games:
            with self.library(game) as (library, _):
                kept = self.addon_kept(library)
                offer[game] = [dict(id=addon['id'], addon=addon['addon'], revision=addon['revision'])
                               for addon in library.addons if kept(addon)]
        return offer

    def items(self, games, wanted, addons=None):
        from .minigame_progress import everyone
        from .progress_bundle import write_bundle
        clear_stale_stages(self.app.library_path(games[0]))
        folder = self.folder = Path(tempfile.mkdtemp(prefix='.sync-send-', dir=self.app.library_path(games[0])))
        progress = 'progress' in self.categories
        items = []
        for game in games:
            with self.library(game) as (library, player):
                bundle = folder / f'{game}.zip'
                titles = {record['id']: record['titles'][0] for record in library.episodes}
                owns = self.scope.owns if self.scope is not None else (lambda name: True)
                write_bundle(library.directory, game, player, titles, bundle, note='sync',
                             keep=lambda name: progress and owns(name), options=self.options,
                             mini_games=((everyone if self.scope is None else self.scope.owns_mini_game)
                                         if progress and MINI_GAMES in self.receiver_takes else None),
                             held=self.receiver_holds.get(game, ()))
                items.append(('progress', f'{game}/progress.zip', bundle))
                records = {record['id']: record for record in library.episodes}
                for index, key in enumerate(wanted.get(game) or ()):
                    record = records[key]
                    if not self.sound(library, record):
                        continue
                    name = Path(record.get('name') or key + '.exp').name
                    items.append(('episode', f'{game}/{index}/{name if name.lower().endswith(".exp") else name + ".exp"}',
                                  library.directory / record['file']))
                # In with the episodes: the receiver's import tells them apart, in any order.
                held = {addon['id']: addon for addon in library.addons}
                for index, key in enumerate((addons or {}).get(game) or (), len(wanted.get(game) or ())):
                    addon = held[key]
                    if not self.sound(library, addon):
                        continue
                    items.append(('episode', f'{game}/{index}/{Path(addon.get("name") or key + ".exp").name}',
                                  library.directory / addon['file']))
        return items

    def sound(self, library, record):
        """Whether an episode's or add-on's file is what was imported: the receiver refused every one sent for a damaged
        one, at every sync (audit SYNC-22, 2026-12-28)."""
        from .content import file_digest
        try:
            if file_digest(library.directory / record['file']) == record.get('sha256', record['id']):
                return True
        except OSError as error:
            logging.warning('Sync: %s', error)
        self.left_out += 1
        return False

    def library_items(self, game):
        return library_files(self.app.library_path(game))

    def library_size(self, game):
        return sum(file.stat().st_size for _, file in self.library_items(game))


# What a player did in a library, in its folder: the saves with what goes by them, and the files that stand alone.
SAVE_PARTS = ('saves', 'dtsaves', 'dtview', 'dtview_tree.json')
OWN_PARTS = ('player.json', 'player.json.corrupt', 'player.json.newer', 'favorites.json', 'favorites.json.corrupt', 'library_id.json',
             'arcade.json', 'arcade.json.corrupt', 'arcade-log.jsonl', 'replays')


class ReceiveHost:
    """What the receiver does with a sync (lan_sync.ReceiveSession's host)."""

    TAKES = (MINI_GAMES, lan_sync.HELD)

    def __init__(self, flow):
        self.flow, self.app = flow, flow.app

    def check(self, hello):
        if not any(game in GAMES for game in hello.get('games', ())):
            return 'The sending device sent no game this app knows.'
        return None

    def games(self, hello):
        """The sent games this device has a library of (taken), and those it lacks (offered whole after)."""
        have = self.app.games_with_libraries()
        sent = [game for game in hello.get('games', ()) if game in GAMES]
        return [game for game in sent if game in have], [game for game in sent if game not in have]

    def want(self, game, offered):
        with open_library(self.app, game) as (library, _):
            from .content import progress_ids
            have = {key for record in library.episodes for key in (record['id'], *progress_ids(record))}     # (older builds too)
        return [key for key in offered if key not in have]

    def held(self, game):
        from .replays import ReplayStore
        with open_library(self.app, game) as (library, _):
            return ReplayStore(library.directory).marks()

    def want_addons(self, game, offered):
        """The offered addons this library lacks or holds older. A same-revision rebuild stays: neither side can tell which is
        newer. `addon` follows superseding, so a pack that stands in for one offered counts as holding it. The split art
        add-on (split_art.py) is wanted whenever the two differ: an import merges it with the one held, piece by piece."""
        from .split_art import ADDON as SPLIT_ART
        with open_library(self.app, game) as (library, _):
            wanted = []
            for entry in offered:
                held = library.addon(entry['addon'])
                if (held is None or held[0]['revision'] < entry['revision']
                        or (entry['addon'] == SPLIT_ART and held[0]['id'] != entry['id'])):
                    wanted.append(entry['id'])
        return wanted

    def apply(self, hello, stage, games):
        messages = self.flow.came = []
        for game in games:
            with open_library(self.app, game) as (library, state):
                parts, notes = self.apply_game(hello, stage / game, library, state)
            if not parts:
                listed = 'nothing needed to change.'
            else:
                # Shown on both devices, so it names neither side.
                listed = ', '.join(parts[:-1]) + ' and ' + parts[-1] if len(parts) > 1 else parts[0]
                listed += f' {"were" if len(parts) > 1 or not parts[0].startswith("1 ") else "was"} synced.'
            listed = ' '.join([listed, *notes])
            sent = hello.get('scope') if isinstance(hello.get('scope'), dict) else {}
            if sent.get('title') and str(sent.get('key', '')).startswith(game):
                messages.append(f'{sent["title"]}: {listed}')      # (a game's sync names the game: ROADMAP 3.69)
            else:
                messages.append(f'{GAMES[game].TITLE}: {listed}' if len(games) > 1 else listed[0].upper() + listed[1:])
        return ' '.join(messages)

    @staticmethod
    def take_episodes(library, folder, saved):
        """The episodes and add-ons sent, imported: (how many episodes, how many add-ons, the older copies replaced, the
        sent ones older than those here, those that couldn't be read). One the importer refuses is left out, not the rest
        with it (audit SYNC-22)."""
        from .content import ContentError
        came = [0, 0, [], [], 0]

        def take(paths):
            # (a newer version replaces an older copy, except one with a game in progress, here or in the bundle: nobody's
            # there to ask)
            added = library.add_episodes(paths, replace_saved=False, saved=saved)
            addons = getattr(library, 'last_addons_added', 0) if added else 0
            came[0] += added - addons
            came[1] += addons
            came[2].extend(getattr(library, 'last_replaced', ()))
            came[3].extend(getattr(library, 'last_older', ()))
        try:
            take([folder])
        except ContentError as error:
            files = sorted(path for path in folder.rglob('*') if path.is_file())
            if len(files) < 2:
                raise
            logging.warning('Sync: %s; taking the files one by one', error)
            for path in files:
                try:
                    take([path])
                except ContentError as reason:
                    logging.warning('Sync: left out %s: %s', path.name, reason)
                    came[4] += 1
        return came

    def apply_game(self, hello, stage, library, state):
        """One game's bundle and episodes, from `stage`; what was synced, as phrases, and sentences on what was not."""
        from .data_scope import sent_scope
        from .progress_bundle import (bundle_options, bundle_owners, bundle_saved_games, check_bundle, merge_bundle,
                                      newer_copies, overwritten, restore_part)
        app = self.app
        parts, notes = [], []
        bundle = stage / 'progress.zip'
        if bundle.is_file():
            check_bundle(bundle, library.game_id)           # (read through before anything here changes)
        sent = hello.get('scope')                           # a sync from inside a game: that game's alone (3.69)
        if isinstance(sent, dict):
            # Its episodes may not be here yet, and their saves are the game's too: until
            # 2026-12-27 they were dropped, and counted as synced.
            sent = dict(sent, owners=bundle_owners(bundle) if bundle.is_file() else [])
        scope = sent_scope(library, sent)
        # The episodes first: a newer build of one held here takes the old copy's saves over (move_episode_files), so the
        # sent ones must come after, and the backup see what they replace. (After the merge, until 2026-12-27, the device's
        # own older save took the place of the one just sent, and the message said it was synced.)
        episodes, came, replaced = stage / 'episodes', [], ()
        if episodes.is_dir() and any(episodes.rglob('*.exp')):
            added, addons, replaced, older, bad = self.take_episodes(
                library, episodes, bundle_saved_games(bundle) if bundle.is_file() else ())
            if added or not (addons or older or bad):
                came.append(f'{added} episode{"s" if added != 1 else ""}')
            if addons:
                came.append(f'{addons} add-on{"s" if addons != 1 else ""}')
            if older:
                notes.append(f'{len(older)} episode{"s were" if len(older) != 1 else " was"} older than the receiving '
                             f"device's and left out.")
            if bad:
                notes.append(f'{bad} damaged file{"s were" if bad != 1 else " was"} left out.')
        into = newer_copies(library.episodes)               # (an older build's saves go to the copy here that carries it)
        if bundle.is_file():
            options = bundle_options(bundle)
            # What the merge replaces, kept first in this device's backups folder, whatever the sender asks (its hello's
            # `backup`, a switch until v1.2.2: audit SYNC-4); a game's sync keeps the game's (a backup of its own) and no
            # options (its own settings stay in Options).
            if scope is not None:
                app.back_up_progress(library, app.player_data(state, scope), note='before sync',
                                     keep=overwritten(bundle, into), scope=scope)
            else:
                kept = {key: getattr(state, key) for key in (options or {}) if hasattr(state, key)}
                app.back_up_progress(library, app.player_data(state), note='before sync', keep=overwritten(bundle, into),
                                     options=kept or None)
            if scope is not None:
                manifest, player = restore_part(library.directory, bundle, library.game_id, scope.owns,
                                                scope.owns_mini_game, merge=True, into=into)
            else:
                manifest, player = merge_bundle(library.directory, bundle, library.game_id, into)
            for record in replaced:                             # (an older copy the import took out: nothing of it stays)
                library.forget_episode_files(record)
            self.flow.pending[library.game_id] = (player, options, sent)
            if 'progress' in hello.get('categories', ()):
                count = sum(1 for entry in manifest.get('saved', ()) if scope is None or scope.owns_id(entry['id']))
                parts.append(f'{count} saved game{"s" if count != 1 else ""}')
                if manifest.get('mini_games'):
                    parts.append('the mini-game scores')
            if 'names' in hello.get('categories', ()):
                parts.append('the names')
            if options:
                parts.append('the options')
        return parts + came, notes

    def install(self, game, folder):
        """A whole library sent: its parts moved where this game's library belongs (library.json last, so one cut
        short is never a library the app would open). Where this game's own list was lost (content.read_manifest), what the
        player did here stays, as the app said it would (audit FXE-1): their saves, or the sent ones where there are none."""
        from .application import LIBRARY_PARTS
        target = self.app.library_path(game)
        if (target / 'library.json').is_file():
            raise OSError(f'This device has a {GAMES[game].TITLE} library already.')
        if not (folder / 'library.json').is_file():
            raise OSError(f'The {GAMES[game].TITLE} library sent has no library.json.')
        target.mkdir(parents=True, exist_ok=True)
        lost = target / 'library.json.corrupt'
        kept = {name for name in OWN_PARTS if (target / name).is_file()} if lost.is_file() else set()
        saves = lost.is_file() and any((target / name).is_file() or any((target / name).glob('**/*.*')) for name in SAVE_PARTS)
        if saves:
            kept.update(SAVE_PARTS)                 # (all of them together: a story's tree and Undo belong to its save)
        # (the mark of the lost list goes last of all: one cut short keeps the saves the next time too)
        for name in sorted(LIBRARY_PARTS, key=lambda name: ('library.json', lost.name).index(name)
                           if name in ('library.json', lost.name) else -1):
            if name in kept:
                continue
            source, place = folder / name, target / name
            if place.is_dir():
                shutil.rmtree(place)            # a deleted library's leftovers (its previews would be another's)
            elif place.exists():
                place.unlink()
            if source.exists():
                shutil.move(str(source), str(place))
        return (f'The whole {GAMES[game].TITLE} library was copied.'
                + (" This device's own saved games were kept. Sync again to add the other device's." if saves else ''))
