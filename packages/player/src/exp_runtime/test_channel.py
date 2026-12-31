"""A test channel (shshd-runtime; owner, 2026-11-06): drive the running app from a script, by state rather than by screen taps.

Off unless the environment variable SHSHD_TEST_CHANNEL names a port, or, on a phone or an iPad, the hidden `test_channel`
key of the app's settings.json does (channel_gate.py; owner, 2026-12-28: a computer's app takes only the variable).
On Android both need a debug build: the variable comes from the app's `p4a_env_vars.txt`, which only `run-as` can write.
On iOS an app gets no environment from its launch, so the settings key switches it on: the file is in the app's
Documents, which a computer writes over the cable (File Sharing) and the Files app shows too. While it's on, every menu
says so (Application.channel_note), and the game chooser's Reset Settings takes the key away. It listens on 127.0.0.1
only; from a PC, `adb forward tcp:PORT tcp:PORT` (Android) or usbmux's
forwarding (iOS: pymobiledevice3) reaches it over the cable (tools/test_channel.py is the client, `--adb` / `--ios`).
A `hold on` lasts as long as the connection that sent it.
With the channel switched on, the app also loads modules from its data folder's `dev-modules` first
(launcher.install_dev_modules): a changed module tried without a new build.

One command a line, one JSON reply a line; a connection whose first line is no command is closed. Commands run on the
app's own thread, between frames, as input would, so nothing here races the game. `cancel` (from any connection) ends
the command still running. A command that takes time (`run-until`, `wait`) is stepped once a frame and replies when
it's done, so real clocks (fades, timers) run as in play.

    ping                        the app is up
    state                       what's showing: screen, pending story screen and its text/options, prompt, switches;
                                `minigame` for an open mini-game (minigame_report: its score, time, what it waits for;
                                a Claire Hart round's listed names, hint, power-ups and view); `window` for the window
                                on top (its source: story, message, update, picker, options or menu); `panels` where
                                an episode has a Decision Tree or Faceplace wall; `hints` at a choice (Choice hints:
                                ready, working, each option's kind, the preview's ms), `unseen` with Show Unseen
                                Counts (each picked answer's [count, whole], "working", or {} with none picked) and
                                `timer` at a timed one (its
                                remaining_ms of of_ms, running); `picker` (the look picker's portraits),
                                `input_error`, `page` (an Options page, in a story too), `games` (the chooser's), `job`
                                `music` in a story (its track's id, position_ms, loops, length_ms), `ambience`
    continue                    a tap on a line or panel (Enter)
    answer N                    pick choice or prompt row N (0 first); on the look picker, bring portrait N to the front
    type TEXT                   type into name entry (or a screen's field: a search, the browser's path), then Enter
    key NAME [MS]               a key press: return, escape, up, down, left, right, space, n, u, ... (the menus' keys);
                                held MS milliseconds if given
    panels open|close           the side panels, as Tab (beside the game where there's room, else over the screen)
    tree                        the Decision Tree's scenes: serial, label, current, which a warp reaches, Rewind and
                                Fast Forward's scenes; `tree warp SERIAL|LABEL`, `tree rewind`, `tree forward` tap them
                                (the panels open first; locked, its "Locked" window)
    wall                        the Faceplace wall's posts (sender, text, links); `wall link N` taps post N's link
                                (its "Exit Game?" window: `window no`)
    picker                      the episode picker's rows and tiles (id, title, saved, finished, info) and its popup;
                                `picker tile TITLE|ID`, `picker new|continue|load|delete|close` (the popup), `picker info
                                TITLE|ID`, `picker restore`, `picker back`; on the chooser's All Episodes (`press All
                                Episodes` there) each row's game and line, `picker sort [reading|release|games|az]`,
                                `picker tile TITLE|ID` (its game opens), `picker info TITLE|ID`, `picker back`
    data scope [ACTION]         what Data Management acts on in the open game (ACTION: a row's key, delete_saves...;
                                the whole library for an action not yet scoped): key, title, whole, episodes, ids,
                                packs, names and stores tables
    ticks                      the open episode tick list (Data Management's, or the chooser's): each episode, ticked
    buttons / button WORDS      a screen outside a story and the HD menus (the chooser, Setup, Bulk Import, the file
                                browser, a game's menus without HD art): its buttons by their command's words, and a
                                tap on one (`button file NAME`, `button up`, `button folder`, `button episode TITLE`)
    pinch FACTOR [MS] [MOVES]   two fingers on the open story tree (or a Claire Hart round) part to FACTOR times as far
                                apart over MS (default 800) and lift, MOVES moves a frame (default 3); replies with the
                                tree's size (the round's zoom) before and after
    play press [N]              the open mini-game's go-ahead or button; a cell 0-8 in SHS '11's games; a key code on
                                New Rules' arena (-5 OK, -1 to -4 the joystick, 48-57 numbers), a row on its menu;
                                football's tap, or a play 0-8; the word game's option N
    play word [WORD|miss]       the word grid: one of its words found on the board and dragged through a cell at a time
                                (`miss`: two neighbours that start no word); '11's Memory: `play next`, `play wrong`;
                                the word game: `play right`, `play wrong`
    play cells A B C...         the word grid: a drag through those cells (0 first, row by row); `play press` a tap off
                                the board
    play find NAME|SLOT         a Claire Hart round: a real tap on that listed object, where nothing listed covers it
                                (the view centred on it first if it's off screen); `play miss` taps an empty spot
    play round SCENE [| OBJ]    a Claire Hart round swapped for a fresh one on SCENE (same add-on and Round Style), each
                                named OBJ listed: `play round NursesStation | Blood Pressure Monitor`
    play hint | pick SLOT | continue | powerup NAME   a round's hint orb, a name for the Psychic Locator, the Level
                                Summary's Continue, or focus / locator / clairvoyance / time_warp
    back                        Android's Back (Escape)
    skip / undo                 Skip Ahead / Undo
    pause / resume              the pause menu
    menu                        the pause menu's Main Menu: the story saved and kept for Resume, the main menu shown
    main BUTTON                 a main menu button: play (the tiles), airing, demand, options, help, more; `back` returns
    set KEY on|off              a switch, as Options does (undo, skip_ahead, java_look, arena_minigames, ...;
                                skip_ahead also off|all|read: Read Lines Only);
                                `set dsi_pixels sharp|smooth` (Extras' DSi Backgrounds is these two: `set dsi_backgrounds
                                on` with the pixels), `set preferred_language en|fr|it|de|es` (the titles,
                                and the DSi's, '11's and the Creator's stories where they have it), any choice
                                option (title_look, title_music...), `set start_in auto|games|shs|cod`,
                                `set music_volume|sound_volume 0-100`
    options [PAGE]              Options at PAGE: general, display, reading, sound, aids, marks, look, addons, per_game,
                                controller, data, library,
                                episodes, progress, sync, or a screen name (choice:start_in...): the main menu's, the
                                game chooser's (no game open), or in a story the pause menu's (opened first)
    rows                        the open menu page's rows: label, kind, key, value (the pause menu itself too: Resume,
                                Skip Ahead, Undo, Options, Help, Main Menu; Help & About's pages); a text page (a Help
                                page, Library Info, a Quest Journal entry) gives its title and text, its links as rows
    press LABEL                 a row of the open Options page, as a tap (its label or key): pages open, switches flip,
                                choices open their page, picks choose, actions run (their question shows as `window`);
                                with a window open, one of its buttons by its words, as `window` does
    do ACTION                   a Data Management action by its key, as its row (verify_library, back_up, mark_read...)
    pick TITLE|ID               tick or untick an episode in Data Management's tick list (Mark as Finished, Delete...)
    act                         the tick list's verb button (Save, Delete, Export, Reset)
    aspect 3:4|2:3|9:16|fit|default   General's Aspect Ratio (default: the device's own)
    resize W H                  a computer's window resized to W x H pixels, as a drag would (with `aspect fit`, any
                                shape: 9:20 is `resize 540 1200`); not on a phone, whose window is its screen
    game shs|cod|chooser|KEY    pick a game, as the game picker does (`open` needs one picked); KEY an add-on game the
                                chooser lists (chc, ch2, nr...: `shs/nr` also works); a story held for
                                Resume is saved and let go, as the main menu's switch button does; `chooser` shows the
                                game chooser, as Switch Game does where the other game has no library
    import PATH                 Add Content with that file (Android: one in the app's files folder); waits for it
    window yes|no|ok|LABEL|N    press a button of the window on top (`state` shows it: a story's own "Exit Game?" or
                                "Locked", the app's message card or Update Available, the picker's info card, the
                                chooser's question, the menus' windows) by its words, its id, or the Nth
    reopen TITLE                as `open`, continuing the story from its autosave
    endless GAME [new]          an Endless mini-game (word_grid, memory, jewels): its run left partway, or a new one
    replays [GAME [KEY|TEXT]]   Episode Rounds: how many of each kind; with a game (shs, cod), its rounds, or those whose
                                episode's title has TEXT; with a KEY, plays that one
    open TITLE                  start the episode whose title contains TITLE (or whose id starts with TITLE), from the
                                beginning; of several copies, the newest import
    run-until KIND [SECONDS]    advance lines until KIND shows (choice, brew_catch, word_game, text_input, prompt, notice,
                                stop = anything Skip Ahead stops at), or SECONDS (default 60) pass
    wait SECONDS                let the app run
    timing on|off               frame times since `on`: fps, median, p90, worst, and the slowest (100 ms+) with
                                the command running and what showed after each; `timing off groups` adds them by
                                what each frame showed (its screen) and whether a sound started in it, and on iOS
                                Python's and the host's drawing time per frame
    episodes [TEXT]             the library's episodes (title containing TEXT, or id starting with it): id, title,
                                pack, episode, version, whether a saved game holds it
    addons                      the library's add-ons: name, revision, id
    trophies [TEXT]             C4's best-score trophies: the earned ones (id, title), a bundle's earned chapters, how
                                many can be earned, Show Trophies and Bonus Scenes; in a story, this play's (`story`:
                                its earned chapter keys, whether a bonus the setting opened plays, the script's bonus
                                tests). `picker` rows carry `trophy` (earned, unearned or none, as drawn), `read` (the
                                percentage read a list row draws, ROADMAP 3.65; null for none) and `state`
                                a bundle's chapter menu's `marks`
    poke tutorials              the story's mini-game tutorials as unseen (the word grid's, '11's Memory and Reflex)
    poke crash | poke freeze [SECONDS]    the app dies, or stands still: its next start offers a report (crash_watch.py)
    poke stop                             the open story breaks at its next step ("Playback paused")
    poke number KEY [VALUE [CHARACTER]] | poke word ADDRESS [VALUE]   read or set a story's number (SHS/CoD's score is
                                key 2000) or script data word ('07/'08's story counters), to reach a score's ending
    delete ID|TITLE             Delete Episodes for one episode, as Data Management does (its saves, screenshots,
                                previews and Decision Tree too); an id prefix (6+) or a title only one matches
    delete-addon NAME|ID        Delete for one add-on, as Data Management's Add-Ons page does
    report                      Report a Problem's page opened over the screen; `report type TEXT` into its field, `report name
                                TEXT` into the name's, `report
                                send|include|without|picture|copy|ok|back|start|later` its buttons (it sends for real, unless settings.json's hidden
                                `report_address` says where: "" nowhere); its look shows as `state`'s `report`
    memory                      the app process's memory in MB: resident now and its peak (iOS: Jetsam's footprint)
    controllers                 what SDL sees (each joystick, whether a game controller) and the app's controllers:
                                connected pads, confirm button, buttons held, the last key presses handed on
    profile on|off              profile the app's thread (cProfile) between the two; `off` replies with the costliest
                                calls by their own time and by their total (`profile off WORD`: only those whose
                                file or function name contains WORD; `profile off callers NAME`: the callers
                                of the functions named NAME, e.g. fill or blit, by their time in it; `profile off save
                                NAME`: the whole profile as NAME.prof in the shots' folder, for `get` and pstats)
    music [seek S [play|set_pos]]  the mixer's stream and the story's cue; `seek`: how long moving the loaded cue to S
                                seconds takes (ms), as Resume does (play) or with set_pos (not on iOS: its own mixer)
    shot NAME [inline]          save the window as NAME.png in the app's data folder; replies with its path, and with
                                `inline` its PNG too (base64 `png`), for a device whose files a computer can't read
    log [N]                     the app's last N log lines (default 50), kept since the channel opened
    tap X Y                     a tap at window pixel X, Y (as a shot shows it): press and release a frame apart
    drag X1 Y1 X2 Y2 [MS]       press at X1, Y1, move to X2, Y2 over MS (default 300), release
    files [PATH]                what's in the app's data folder (or a folder in it): name, size, whether a folder
    get PATH                    a file in the app's data folder (base64 `data`)
    put PATH BASE64             write a file in the app's data folder (dev-modules/exp_runtime/NAME.py: a module the
                                app loads first, from its next start)
    quit                        close the app, as its window's close does
    sync receive                Data Management's Sync Devices, Receive (the open game's menus, or the chooser's
                                Options), as the rows do
    sync send [shs|cod|both] [noepisodes]   Send with every switch on (the chooser's Games row as named), then Find Receiver
    sync devices [SECONDS]      the receivers found so far (waits up to SECONDS for one)
    sync choose NAME|N          connect to that receiver (the name as listed, or its position)
    sync answer yes|no          this device's answer to the open question (the code, or a whole library)
    sync wait [SECONDS]         until the sync ends or asks this device something; replies with `sync status`
    sync status                 the page, the session (status, peer, code, progress), the open question, the last result
    sync ok / sync stop         close the result's notice / leave Sync (its search or waiting closed)
"""
import base64
import collections
import json
import logging
import math
import os
from pathlib import Path
import queue
import socket
import statistics
import threading
import time

from . import graphics as pygame
from . import mini_games

def _keys():
    """`key`'s names: the keys this platform's drawing backend knows (iOS's knows the few its host sends and the menus
    read, not every letter)."""
    wanted = {name.lower(): 'K_' + name for name in
              ('RETURN', 'ESCAPE', 'UP', 'DOWN', 'LEFT', 'RIGHT', 'SPACE', 'BACKSPACE', 'TAB')}
    wanted.update({chr(c): 'K_' + chr(c) for c in range(ord('a'), ord('z') + 1)})
    wanted.update({str(d): f'K_{d}' for d in range(10)})
    wanted.update({'enter': 'K_RETURN', 'back': 'K_ESCAPE', 'f5': 'K_F5', 'f9': 'K_F9',
                   'pageup': 'K_PAGEUP', 'pagedown': 'K_PAGEDOWN',      # (a scrolling page's own keys)
                   'f11': 'K_F11'})                                     # (the desktop's full screen)
    keys = {}
    for name, constant in wanted.items():
        code = getattr(pygame, constant, None)
        if code is not None:
            keys[name] = keys[name.upper()] = code
    return keys


KEYS = _keys()
REPLY_TIMEOUT_S = 300
LONGEST_WAIT_S = 3600           # `wait`, `run-until`...: an hour (`cancel` ends one sooner)
HANG_S = 15                     # the app's thread silent this long: its stacks are written (_watch)
SLOW_MS = 100
# `set` switches the open story keeps under another name ({settings key: story attribute}; smoke test, 2026-12-12)
MINI_GAMES_OFF = 'Mini-Games is off: settings.json\'s "mini_games": false (mini_games.py)'
GAME_SWITCHES = {'side_panels': 'side_panels_enabled'}
TEXT_KEYS = ('text', 'title', 'prompt', 'speaker', 'options', 'story_photo', 'story_photo_leaving')   # (the sequel's photo: its resource)


LOG_LINES = 1000
MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_LINE = MAX_FILE_BYTES * 4 // 3 + 4096       # a command's longest line: the largest `put` (TC-11)
MAX_CONNECTIONS = 8


def from_environment(directory, port=None):
    """The channel the environment asks for (SHSHD_TEST_CHANNEL=port), else the hidden settings key's `port`, or None.
    `directory` is where shots go."""
    from .channel_gate import channel_port
    port = channel_port(port)
    if port is None:
        return None
    try:
        channel = TestChannel(port, Path(directory))
        mini_games.channel = True
        return channel
    except OSError as error:
        logging.warning('Test channel could not start: %s', error)
        return None


class _LogLines(logging.Handler):
    """The app's log lines into a deque (the channel's `log`), never raising into the code that logged."""

    def __init__(self, lines):
        super().__init__()
        self.lines = lines

    def emit(self, record):
        try:
            self.lines.append(f'{record.levelname} {record.name}: {record.getMessage()}')
        except Exception:               # noqa: BLE001 -- a test aid must not break logging
            pass


def _log_host_errors():
    """iOS: a request that raises stops the runtime in Swift ("Runtime stopped"), with nothing in the app's log; with
    the channel on, its traceback is logged first (the bridge reads `request` from the module at each call)."""
    import sys
    module = sys.modules.get('exp_runtime.platforms.ios')
    request = getattr(module, 'request', None)
    if request is None or getattr(request, 'logs_errors', False):
        return

    def logged(payload, directory):
        try:
            return request(payload, directory)
        except Exception:
            logging.exception('iOS request failed')
            raise
    logged.logs_errors = True
    module.request = logged


class TestChannel:
    cancelled = None                    # the job `cancel` ended, until `poll` lets it go
    holder = None                       # the connection whose `hold on` it is

    def __init__(self, port, directory):
        self.directory = directory
        self.held = False                                   # the app's clock waits for `step` (`hold on`)
        self.requests = queue.Queue()
        self.places = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.job = None                 # (generator, reply queue) of a command still running
        self.frames = None              # frame times (ms) since `timing on`, or None
        self.slow = []                  # frames of SLOW_MS or more since `timing on`: (ms, command, what showed after)
        self.tags = []                  # each frame since `timing on`: (ms, what showed, a sound started, python, render)
        self.sounds = None              # the sound counters at the frame before (_frame_tag)
        self.command = None             # the latest command, for `slow`
        self.profiler = None            # a cProfile.Profile while `profile on`
        self.last = time.perf_counter()
        self.log = collections.deque(maxlen=LOG_LINES)     # the app's log lines since the channel opened (`log`)
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # On Windows SO_REUSEADDR lets a second program listen on a port in use, and SO_EXCLUSIVEADDRUSE lets none (TC-9).
        self.server.setsockopt(socket.SOL_SOCKET, getattr(socket, 'SO_EXCLUSIVEADDRUSE', socket.SO_REUSEADDR), 1)
        try:
            self.server.bind(('127.0.0.1', port))
            self.server.listen(2)
        except OSError:
            self.server.close()
            raise
        logging.getLogger().addHandler(_LogLines(self.log))
        threading.Thread(target=self._serve, daemon=True, name='test-channel').start()
        threading.Thread(target=self._watch, daemon=True, name='test-channel-watchdog').start()
        _log_host_errors()
        logging.warning('Test channel listening on 127.0.0.1:%s', port)

    def _watch(self):
        """A hang's Python stacks: when the app's thread stops polling for HANG_S, every thread's stack goes to the log
        and to hang-stacks.txt in the channel's folder, once a stall (the iPad's arena entrance stopped the app, its
        window black, with nothing in the log, 2026-11-12)."""
        import sys
        import traceback
        dumped = None
        while True:
            time.sleep(HANG_S / 3)
            last = self.last
            if time.perf_counter() - last < HANG_S or dumped == last:
                continue
            dumped = last
            names = {thread.ident: thread.name for thread in threading.enumerate()}
            text = '\n'.join(f'--- {names.get(ident, ident)}\n' + ''.join(traceback.format_stack(frame))
                             for ident, frame in sys._current_frames().items())
            try:
                Path(self.directory, 'hang-stacks.txt').write_text(text, encoding='utf-8')
            except OSError:
                pass
            logging.warning('App thread silent for %.0f s; stacks:\n%s', time.perf_counter() - last, text)

    # -- the network side (its own thread): lines in, replies out ------------------------------------------------------

    def _serve(self):
        while True:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return
            if not self.places.acquire(blocking=False):
                connection.close()
                continue
            threading.Thread(target=self._talk, args=(connection,), daemon=True).start()

    def _talk(self, connection):
        try:
            with connection, connection.makefile('rw', encoding='utf-8', newline='\n') as stream:
                known = False
                for line in iter(lambda: stream.readline(MAX_LINE), ''):
                    if len(line) == MAX_LINE:
                        return                          # (no end to it: never held whole; TC-11)
                    line = line.strip()
                    if not line:
                        continue
                    if not known and not Commands.known(line):
                        return                          # (not a script of ours: a web page's request, say; TC-2)
                    known = True
                    if line == 'cancel':
                        self.cancelled = self.job       # (`poll` lets it go: it takes no other command meanwhile)
                        answer = dict(ok=True, cancelled=self.cancelled is not None)
                    else:
                        answer = self._ask(line, connection)
                    stream.write(json.dumps(answer, ensure_ascii=False, default=str) + '\n')
                    stream.flush()
        except (OSError, ValueError):                   # (it went away mid-line, or sent no text)
            pass
        finally:
            self.places.release()
            if self.holder is connection:               # (its `hold on` goes with it: TC-12)
                self.holder, self.held = None, False

    def _ask(self, line, connection):
        reply = queue.Queue()
        self.requests.put((line, reply))
        try:
            answer = reply.get(timeout=REPLY_TIMEOUT_S)
        except queue.Empty:
            reply.late = True                           # (one not begun yet is let go: it ran minutes later)
            return dict(ok=False, error='timed out')
        if line.split()[0] == 'hold' and answer.get('ok'):
            self.holder = connection if answer.get('held') else None
        return answer

    # -- the app's side (its own thread, once a frame) ----------------------------------------------------------------

    HELD_WORK_S = .012                  # how long the requests of a held app are taken for before it draws again

    def elapsed(self, ms):
        """How much of a frame's time the app gets: none while it's held."""
        return 0 if self.held else ms

    def poll(self, app):
        now = time.perf_counter()
        if self.frames is not None:
            ms = (now - self.last) * 1000
            self.frames.append(ms)
            try:
                self.tags.append(_frame_tag(self, app, ms))
            except Exception:                           # (a tag is for `timing off groups` only: never the frame)
                self.tags.append((ms, '?', False, None, None))
            if ms >= SLOW_MS:                           # (what the slow frame ended on, to find what made it slow)
                self.slow.append((ms, self.command, _label(app)))
        self.last = now
        if self.job is not None:
            generator, reply = self.job
            if self.cancelled is self.job:
                self.job = self.cancelled = None
                generator.close()
                reply.put(dict(ok=False, error='cancelled'))
                return
            try:
                next(generator)
            except StopIteration as done:
                self.job = None
                reply.put(done.value)
            except Exception as error:                  # a test command must never take the app down
                self.job = None
                reply.put(dict(ok=False, error=f'{type(error).__name__}: {error}'))
            return
        end = now + self.HELD_WORK_S
        while True:
            try:
                # (held, a player's next move comes within a moment of the last reply: several are taken between two frames)
                line, reply = (self.requests.get(timeout=max(.001, end - time.perf_counter())) if self.held
                               else self.requests.get_nowait())
            except queue.Empty:
                return
            if getattr(reply, 'late', False):
                continue
            self.command = line[:80]                    # (`timing` keeps it with each slow frame)
            try:
                result = Commands(self, app).run(line)
                if self.held and hasattr(result, '__next__') and line.startswith('step'):
                    try:                                # (a short step is over in one go)
                        next(result)
                    except StopIteration as done:
                        result = done.value
            except Exception as error:
                reply.put(dict(ok=False, error=f'{type(error).__name__}: {error}'))
                return
            if hasattr(result, '__next__'):
                self.job = (result, reply)
                return
            reply.put(result)
            if not self.held or time.perf_counter() >= end:
                return


def _label(app):
    """A few words on what's showing, for a slow frame."""
    game = app.game if app.screen == 'game' else None
    if game is None:
        stage = getattr(getattr(app, 'shell', None), 'stage', None)
        return f'{app.screen} ({stage})' if stage and stage != app.screen else app.screen   # (the launch: loading, flash)
    action = game.session.pending
    words = [f'scene {game.session.scene}', action.name if action is not None else 'running']
    if game.host_prompt is not None:
        words.append('prompt')
    if game.fade:
        words.append('fade')
    return ', '.join(str(word) for word in words)


def _sound_counters(app):
    """The counters a started sound moves: the open story's engine's, and the drawing backend's mixer's (iOS)."""
    game = app.game if app.screen == 'game' else None
    engine = game.session.engine if game is not None else None
    mixer = getattr(pygame, 'mixer', None)
    return getattr(engine, 'sound_serial', None), getattr(mixer, 'sound_serial', None)


def _host_times():
    """iOS: Python's time on the frame before and the host's CoreGraphics drawing of the one before that (ms), from
    the frame stats the iOS module keeps (platforms.ios.FrameStats); (None, None) elsewhere."""
    import sys
    module = sys.modules.get('exp_runtime.platforms.ios')
    rows = getattr(getattr(getattr(module, '_host', None), 'frame_stats', None), 'rows', None)
    if not rows:
        return None, None
    return rows[-1][1], rows[-1][3]


def _frame_tag(channel, app, ms):
    """One frame for `timing off groups`: (ms, what showed, whether a sound started, python ms, render ms)."""
    counters = _sound_counters(app)
    sound = channel.sounds is not None and any(now is not None and before is not None and now != before
                                               for now, before in zip(counters, channel.sounds))
    channel.sounds = counters
    game = app.game if app.screen == 'game' else None
    if game is None:
        what = app.screen
    elif game.menu_open:
        what = 'pause'
    elif game.host_prompt is not None:
        what = 'prompt'
    else:
        action = game.session.pending
        what = action.name if action is not None else 'running'
    return (ms, what, sound) + _host_times()


def _group_frames(tags):
    """`timing off groups`: the frames by what showed and whether a sound started, each with its count, median, p90,
    worst and how many took over 20 ms (iOS: Python's and the host's median and worst too), most frames first."""
    groups = collections.defaultdict(list)
    for tag in tags:
        groups[(tag[1], tag[2])].append(tag)
    out = []
    for (what, sound), rows in sorted(groups.items(), key=lambda item: -len(item[1])):
        times = sorted(row[0] for row in rows)
        entry = dict(showed=what, sound=sound, frames=len(times), median_ms=round(statistics.median(times), 1),
                     p90_ms=round(times[math.ceil(.9 * len(times)) - 1], 1), worst_ms=round(times[-1], 1),
                     over_20ms=sum(1 for t in times if t > 20))
        for index, name in ((3, 'python'), (4, 'render')):
            values = [row[index] for row in rows if row[index] is not None]
            if values:
                entry[name + '_median_ms'] = round(statistics.median(values), 1)
                entry[name + '_worst_ms'] = round(max(values), 1)
        out.append(entry)
    return out


def _held_bytes(value, depth, seen):
    """Bytes of the pygame surfaces (their own pixels, not a subsurface's) and byte strings in `value`, `depth` levels into
    its dicts, lists, tuples and sets; each object once (`seen`)."""
    import pygame
    if id(value) in seen:
        return 0
    seen.add(id(value))
    if isinstance(value, pygame.Surface):
        return 0 if value.get_parent() is not None else value.get_pitch() * value.get_height()
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    if depth <= 0:
        return 0
    if isinstance(value, dict):
        items = value.values()
    elif isinstance(value, (list, tuple, set, frozenset)):
        items = value
    else:
        return 0
    return sum(_held_bytes(item, depth - 1, seen) for item in list(items))


def _maps():
    """Linux and Android: resident memory by kind (/proc/self/status: anonymous, files, shared) and the mappings holding
    the most (/proc/self/smaps, by name: [anon:scudo:...] is the heap, a path a mapped file such as an add-on), MB; else {}."""
    status, smaps = Path('/proc/self/status'), Path('/proc/self/smaps')
    if not status.exists():
        return {}
    out = {}
    for line in status.read_text().splitlines():
        key, _, value = line.partition(':')
        if key in ('RssAnon', 'RssFile', 'RssShmem'):
            out[key] = round(int(value.split()[0]) / 1024, 1)
    named, name = {}, None
    try:
        for line in smaps.read_text().splitlines():
            first = line.split(None, 1)[0]
            if '-' in first and not first.endswith(':'):
                parts = line.split(None, 5)
                name = parts[5].strip() if len(parts) > 5 else '[anon]'
            elif first == 'Rss:':
                named[name] = named.get(name, 0) + int(line.split()[1])
    except OSError:
        pass
    out['largest'] = [(n, round(kb / 1024, 1)) for n, kb in sorted(named.items(), key=lambda item: -item[1])[:10]]
    return out


def _holders(app):
    """memory holders: [(path, MB)] of the attributes holding the most, the app's, its story's, their renderers' (an
    attribute that is itself an object with attributes, one level down), the library's and the story's resources'."""
    seen, rows = set(), []
    game = getattr(app, 'game', None)
    session = getattr(game, 'session', None)
    roots = [('app', app), ('game', game), ('library', getattr(app, 'library', None)),
             ('resources', getattr(session, 'resources', None)), ('session', session)]
    seen.update(id(obj) for _, obj in roots if obj is not None)

    def visit(path, obj, down):
        for name, value in list(getattr(obj, '__dict__', {}).items()):
            if down and hasattr(value, '__dict__') and not isinstance(value, type) and id(value) not in seen:
                seen.add(id(value))
                visit(f'{path}.{name}', value, False)
                continue
            size = _held_bytes(value, 4, seen)
            if size >= 2 ** 20:
                rows.append((f'{path}.{name}', round(size / 2 ** 20, 1)))
    for path, obj in roots:
        if obj is not None:
            visit(path, obj, True)
    return sorted(rows, key=lambda row: -row[1])[:20]


def _referrer_chains(type_name, depth=8, limit=6):
    """`gc referrers TYPE`: what keeps the first live object of that type: chains of referrers upwards (an attribute's
    owner and name, a list's or dict's slot, a function's frame or closure), each up to `depth` steps, `limit` chains."""
    import gc
    import inspect
    import types
    target = next((o for o in gc.get_objects() if type(o).__name__ == type_name), None)
    if target is None:
        return []
    seen_ids = {id(target)}
    skip = {id(seen_ids)}

    def owner_of(mapping):
        for holder in gc.get_referrers(mapping):
            if getattr(holder, '__dict__', None) is mapping:
                return holder
        return None

    def describe(holder, child):
        if isinstance(holder, dict):
            key = next((k for k, v in holder.items() if v is child), '?')
            owner = owner_of(holder)
            if owner is not None:
                return owner, f'{type(owner).__name__}.{key}'
            return holder, f'dict[{key!r}]'
        if isinstance(holder, (list, tuple, set, frozenset, collections.deque)):
            return holder, f'{type(holder).__name__}'
        if inspect.isframe(holder):
            return holder, f'frame {holder.f_code.co_name}'
        if isinstance(holder, types.CellType):
            return holder, 'closure cell'
        if isinstance(holder, types.MethodType):
            return holder, f'bound method {holder.__func__.__name__}'
        try:                                    # (an instance's attributes, kept inline without a __dict__ referrer)
            key = next((k for k, v in vars(holder).items() if v is child), None)
        except TypeError:
            key = None
        return holder, type(holder).__name__ + (f'.{key}' if key else '')

    chains = []

    def climb(obj, path):
        if len(chains) >= limit:
            return
        if len(path) >= depth or isinstance(obj, types.ModuleType):
            chains.append(' <- '.join(path))
            return
        holders = [h for h in gc.get_referrers(obj) if id(h) not in skip and h is not path and type(h).__name__ != "list_iterator"
                   and not (inspect.isframe(h) and h.f_code.co_name in ('climb', '_referrer_chains'))]
        holders = holders[:4]
        skip.add(id(holders))                   # (this search's own list of them)
        grew = False
        for holder in holders:
            shown, word = describe(holder, obj)
            if id(shown) in seen_ids:
                continue
            seen_ids.add(id(shown))
            grew = True
            climb(shown, path + [word])
        if not grew:
            chains.append(' <- '.join(path) + ' (no new referrer)')

    climb(target, [type_name])
    return chains


def _file_name(word):
    """A file's name from a command's word: no folder in it (TC-10)."""
    return ''.join(c for c in word if c.isalnum() or c in '-_') or 'shot'


class Commands:
    def __init__(self, channel, app):
        self.channel, self.app = channel, app

    @property
    def game(self):
        return self.app.game if getattr(self.app, 'screen', None) == 'game' else None

    @classmethod
    def known(cls, line):
        name = line.split()[0]
        return name == 'cancel' or hasattr(cls, 'do_' + name.replace('-', '_'))

    def run(self, line):
        name, _, rest = line.partition(' ')
        method = getattr(self, 'do_' + name.replace('-', '_'), None)
        if method is None:
            return dict(ok=False, error=f'unknown command {name!r}')
        return method(rest.strip())

    # -- reading ------------------------------------------------------------------------------------------------------

    def do_ping(self, _):
        import sys
        from .launcher import DEV_MODULES
        dev = next((path for path in sys.path if Path(path).name == DEV_MODULES), None)
        platform = 'android' if 'ANDROID_ARGUMENT' in os.environ else 'ios' if sys.platform == 'ios' else 'desktop'
        return dict(ok=True, screen=self.app.screen, dev_modules=dev, platform=platform)

    def do_state(self, _=''):
        app, game = self.app, self.game
        out = dict(ok=True, screen=app.screen, stage=getattr(app.shell, 'stage', None) if app.shell else None,
                   message=getattr(app, 'message', None), busy=bool(app.busy),
                   progress=getattr(app, 'progress_text', '') or None, game=getattr(app, 'selected_game', None))
        if app.busy and getattr(app, 'job_kind', None) == 'data':
            out['job'] = app.job_title                          # a Data Management job's busy card
        if app.shell is not None and getattr(app.shell, 'pause_open', False):
            out['page'] = app.shell.pause.state.screen          # the Options page showing over the main menu
        opened = getattr(app, 'app_options_open', None)
        if opened is not None and opened():
            out['page'] = app.app_screens.options.menu.state.screen     # the chooser's Options
        if app.screen == 'games' and hasattr(app, 'games_with_libraries'):
            out['games'] = list(app.games_with_libraries())     # the chooser's games that have a library
        if getattr(app, 'report', None) is not None:
            out['report'] = self._report_look()
        picker = getattr(app, 'picker', None)
        if app.screen == 'picker' and picker is not None:
            out['picker'] = dict(style=getattr(app, 'picker_style', None), selected=picker.selected,
                                 popup=picker.popup['id'][:12] if picker.popup else None,
                                 ticks=getattr(picker, 'choosing', None) is not None,
                                 sort=getattr(picker.model, 'sort', None))
        window = self._window()
        if window is not None:
            out['window'] = self._window_words(window)
        if getattr(app, 'caught', 0):
            out['caught'] = app.caught                          # errors the safety net caught (safety.py): look in `log`
        if game is None:
            return out
        session = game.session
        record = getattr(session.resources, 'record', None) or {}
        # The story's toast ("Progress saved") while it shows: it goes after 3.5 s (Desktop.message_until).
        toast = game.message if game.message and pygame.time.get_ticks() < getattr(game, 'message_until', 0) else None
        out.update(episode=(record.get('titles') or [''])[0], scene=session.scene, paused=game.menu_open,
                   fading=bool(game.fade), notice=toast, error=game.error, ended=session.episode_ended)
        if game.menu_open:
            out['page'] = game.pause_hd.state.screen            # the pause menu's page (`rows` reads it)
        action = session.pending
        if action is not None:
            out['pending'] = action.name
            out.update({key: action.details[key] for key in TEXT_KEYS if key in action.details})
            if action.name == 'text_input' and getattr(game, 'input_error', None):
                out['input_error'] = str(game.input_error)      # a name the game turned down, as its alert says
            motion = getattr(session.engine, 'dialogue_animation', None)
            if action.name == 'dialogue' and motion is not None:
                # The page's Text Animation and how far it is out (dialogue_animation.TEXT_ANIMATIONS).
                out['reveal'] = dict(mode=getattr(motion, 'text_mode', 'letters'), complete=motion.complete,
                                     revealed=motion.revealed, length=motion.text_length)
            picker = getattr(session.engine, 'character_picker', None)
            if action.name == 'character_picker' and picker is not None:
                # The portraits by their original place (`answer N` brings one to the front, `continue` confirms).
                out['picker'] = dict(characters=list(picker.characters), selected=picker.selected,
                                     moving=bool(picker.moving))
        if game.host_prompt is not None and game.host_prompt.get('loading'):
            out['prompt'] = dict(loading=True)             # its outcomes still being worked out (the loading band)
        elif game.host_prompt is not None:
            out['prompt'] = dict(title=game.host_prompt['session'].pending.details['title'],
                                 text=game.host_prompt['session'].pending.details['text'],
                                 options=list(game.host_prompt['options']))
        out['switches'] = {key: getattr(game, key) for key in ('undo', 'skip_ahead', 'show_read_lines', 'story_corrections', 'restore_sd_scenes', 'show_picked_choices', 'show_unseen_counts', 'java_look', 'hollywood_art', 'dsi_backgrounds', 'dsi_pixels', 'preferred_language', 'dsi_language', 'shs11_language', 'story_language', 'skip_minigames',
                                                                'choice_hints', 'autoplay', 'autoplay_speed') if hasattr(game, key)}
        panels = self._panels_state(game)
        if panels is not None:
            out['panels'] = panels
        if getattr(game, 'notebook', None) is not None:
            out['notebook'] = game.notebook.report()        # (the journal's notebook: V120_PLAN.md I3)
        hints = self._hints_state(game)
        if hints is not None:
            out['hints'] = hints
        if action is not None and action.name == 'choice':
            from .score_lines import chapter_marks
            marks = chapter_marks(session)
            if marks:
                out['marks'] = {str(k): v for k, v in sorted(marks.items())}    # (C4: a bundle's chapter menu's trophies)
            renderer = getattr(game, 'choice_renderer', None)
            if getattr(renderer, 'show_unseen', False):
                # Show Unseen Counts (3.65 (2)): each picked answer's count, once worked out ([count, whole] or None)
                # (a choice not drawn yet has no cached page: v1.2.1 smoke test, New Rules' arena test's first choice)
                ready = renderer.unseen_key is not None and renderer.unseen_key == getattr(renderer, 'cached_key', None)
                details = getattr(renderer, 'cached_details', None) or {}
                picked = any(mark == 'picked' for mark in (details.get('marks') or {}).values())
                out['unseen'] = ({str(k): (list(v) if v is not None else None) for k, v in sorted(renderer.unseen.items())}
                                 if ready else 'working' if picked else {})     # ({}: no answer picked before here)
        if action is not None and action.name == 'choice' and session.remaining_ms is not None:
            # A timed choice's clock: what's left, out of its whole time, and whether it runs (Disable Choice Timer).
            out['timer'] = dict(remaining_ms=session.remaining_ms, of_ms=action.details.get('timeout_ms'),
                                running=bool(session.choice_timer))
        chain = game._undo_for(session)
        out['undo_saves'] = chain.numbers() if chain is not None else None
        out['can_undo'] = game._undo_ready()
        ambience = getattr(game, 'ambience', None)
        if ambience is not None and ambience.playing is not None:
            out['ambience'] = dict(loop=ambience.playing, level=round(ambience.level, 2))     # an add-on's scene loop
        stream = getattr(game, 'music_stream', None)
        current = getattr(stream, 'current', None)
        if isinstance(current, dict):
            # the story's track: its resource, where it is (ms, a looping one counted round) and whether it loops
            out['music'] = dict(id=current.get('id'), position_ms=round(stream.position() * 1000), loops=bool(current.get('flag')),
                                length_ms=None if current.get('length') is None else round(current['length'] * 1000))
        badge = getattr(session.engine, 'scene_badge', None)
        if badge is not None:
            out['badge'] = dict(text=badge.text, asset=badge.asset_id)     # the scene's location/time badge (service 90)
        catch = getattr(session.engine, 'brew_catch', None)
        if catch is not None:
            out['catch'] = dict(score=catch.score, target=catch.target, remaining=catch.remaining, over=catch.over)
        from .minigame_report import describe
        minigame = describe(session, skippable=game.host_prompt is not None)
        if minigame is not None:
            out['minigame'] = minigame
            view = getattr(getattr(game, 'claire_round_renderer', None), 'view', None)
            if minigame['kind'] == 'claire_round' and view is not None:
                minigame['view'] = dict(zoom=round(view.zoom, 3), centre=[round(view.cx), round(view.cy)])
        return out

    @staticmethod
    def _hints_state(game):
        """An open choice's Choice hints (desktop_choice's preview): the switch, whether the page on show has them
        worked out, the preview still running (on the worker), each option's kind (choice_hints: gain, loss, no_gain,
        mixed, track, unknown), and the preview's milliseconds from the choice's first frame (so far, while it runs).
        None off a choice."""
        renderer = getattr(game, 'choice_renderer', None)
        action = game.session.pending
        if renderer is None or action is None or action.name != 'choice':
            return None
        ready = renderer.hint_key is not None and renderer.hint_key == renderer.cached_key
        job, since = renderer.hint_job, getattr(renderer, 'hint_since', None)
        if ready:
            ms = getattr(renderer, 'hint_took_ms', None)
        else:
            ms = pygame.time.get_ticks() - since if since is not None else None
        return dict(on=bool(getattr(game, 'choice_hints', False)), ready=ready,
                    working=job is not None and not job[1].done(),
                    kinds=[hint.kind for hint in renderer.hints] if ready else [], ms=ms)

    @staticmethod
    def _panels_state(game):
        """The side panels where an episode uses them (the Decision Tree, the Faceplace wall): beside the game or over
        the screen, the corner button, the Faceplace alert, the warp lock; None in an episode with neither."""
        try:
            tree, wall = game.panels_used()
        except AttributeError:
            return None
        if not (tree or wall):
            return None
        engine = game.session.engine
        toast = getattr(engine, 'faceplace_toast', None)
        return dict(tree=tree, wall=wall, enabled=game.side_panels_enabled, beside=bool(game.panels_open),
                    over=bool(game.panels_overlay), ready=game._panels_ready(), button=game._panels_button_shown(),
                    alert=toast.message.text if toast is not None else None,
                    warp_unlocked=bool(getattr(game, 'warp_unlocked', False)),
                    posts=len(engine.faceplace.messages) if wall else 0)

    # -- acting -------------------------------------------------------------------------------------------------------

    def _need_game(self):
        if self.game is None:
            raise ValueError('no story is open')
        return self.game

    def _calm(self):
        game = self.game
        return game is not None and not game.fade and not game.session.transitioning

    def _act(self, act, check=None):
        """A job: wait (3 s at most) for a fade or transition to end, as a player would before tapping; then `act()`
        (or reply with `check()`'s refusal); then wait for what it starts to settle."""
        self._need_game()
        end = time.perf_counter() + 3
        while not self._calm() and time.perf_counter() < end:
            yield
        refusal = check() if check is not None else None
        if refusal is not None:
            return dict(ok=False, error=refusal, state=self.do_state())
        error_before = self.game.error
        act()
        end = time.perf_counter() + 0.4
        while time.perf_counter() < end:
            yield
        end = time.perf_counter() + 3
        while not self._calm() and time.perf_counter() < end:
            yield
        state = self.do_state()
        if self.game is not None and self.game.error and self.game.error != error_before:
            state['ok'] = False                             # (what it did ended in the game's error: say so)
        return dict(state, reached=True)

    def do_continue(self, _):
        return self._act(lambda: self.game.command(('continue',)))

    def do_answer(self, rest):
        index = int(rest)

        def act():
            game = self.game
            action = game.session.pending
            if game.host_prompt is None and action is not None and action.name == 'choice' and not game.session.choice_ready:
                game.session.tick(250)                      # (the choice's entrance: a tap waits for it too)
            game.command(('choose', index))

        def check():
            """A row a player couldn't tap is refused here, not handed to the game (where it would be an error)."""
            game = self.game
            if game.host_prompt is not None:
                count, enabled = len(game.host_prompt['options']), None
            else:
                action = game.session.pending
                if action is None or action.name != 'choice':
                    return None                                 # (other screens' rows: the game decides)
                count, enabled = len(action.details['values']), action.details['enabled']
            if not 0 <= index < count or (enabled is not None and not enabled[index]):
                return f'no option {index} to pick (0 to {count - 1}, enabled ones only)'
            return None
        return self._act(act, check)

    def do_type(self, rest):
        """Typing, then Enter: a story's name entry, or a screen's own field (the file browser's path, a list's
        search)."""
        for character in rest:
            pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=character))
        return self._then_key('return')

    def do_key(self, rest):
        """`key NAME [MS]`: a key pressed and released, or held MS milliseconds (the X360 puzzle's and leash's held
        arrows)."""
        parts = rest.split()
        if len(parts) > 1:
            return self._held_key(parts[0], float(parts[1]))
        return self._then_key(rest.strip())

    def do_pad(self, rest):
        """`pad BUTTON`: a controller's button pressed, by gamepad.BUTTONS' names (south, east, west, north, start, back, lb,
        rb, up, down, left, right): the key it stands for, marked a controller's."""
        from .gamepad import FACE_KEYS, OTHER_KEYS, key_event, menu_key
        button = rest.strip().lower()
        if button not in FACE_KEYS['south'] and button not in OTHER_KEYS:
            return dict(ok=False, error=f'a button is one of {", ".join((*FACE_KEYS["south"], *OTHER_KEYS))}')
        pygame.event.post(key_event(menu_key(button), button))
        return self._settled(0.2)

    def _held_key(self, name, ms):
        code = KEYS.get(name)
        if code is None:
            return dict(ok=False, error=f'unknown key {name!r}')
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode=''))
        end = time.perf_counter() + ms / 1000
        while time.perf_counter() < end:
            yield
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=code, mod=0, unicode=''))
        result = yield from self._settled(0.2)
        return result

    def do_pinch(self, rest):
        """`pinch FACTOR [MS] [MOVES]`: two fingers on the open story tree, a quarter of its width apart about its middle,
        part to FACTOR times that over MS (default 800) and lift, moving MOVES times a frame (default 3: a touch screen
        reports more often than a phone draws). They go through Android's own pinch (Host.finger); on a desktop, which
        has no pinch of its own, through a stand-in of it."""
        parts = rest.split()
        factor = float(parts[0]) if parts else 2.0
        ms = float(parts[1]) if len(parts) > 1 else 800.0
        moves = max(1, int(parts[2])) if len(parts) > 2 else 3
        finger = getattr(self.app, 'finger_input', None)
        if finger is None:
            from .platforms.android import Host
            host = Host.__new__(Host)
            host.app = self.app
            finger = host.finger
        game = self.game
        if game is not None and game._claire_ready():
            # A Claire Hart round (owner, 2026-11-21): the fingers about the frame's middle, zooming the scene (1x to 2x).
            frame = game.bg_viewport
            view = game.claire_round_renderer.view
            return self._pinch(finger, frame.center, frame.width, lambda: view.zoom, factor, ms, moves, 'zoom')
        panels = getattr(game, 'side_panels', None)
        if panels is None or panels.tree_rect is None:
            return dict(ok=False, error='the story tree is not showing (key tab opens the panels), nor a Claire Hart round')
        return self._pinch(finger, panels.tree_rect.center, panels.tree_rect.width, panels._zoom_size, factor, ms, moves,
                           'tree_size')

    def _pinch(self, finger, centre, span, size, factor, ms, moves, reported):
        from types import SimpleNamespace
        width, height = self.app.window.get_size()
        cx, cy = centre
        half = span / 8

        def touch(kind, finger_id, x):
            finger(SimpleNamespace(type=kind, finger_id=finger_id, x=x / width, y=cy / height, dx=0, dy=0, touch_id=0),
                   check_sdl=False)
        touch(pygame.FINGERDOWN, 9001, cx - half)
        touch(pygame.FINGERDOWN, 9002, cx + half)
        before, began, last, done = size(), time.perf_counter(), half, False
        while not done:
            yield
            progress = min(1.0, (time.perf_counter() - began) * 1000 / ms)
            done = progress >= 1.0
            target = half * (1 + (factor - 1) * progress)
            for step in range(1, moves + 1):
                at = last + (target - last) * step / moves
                touch(pygame.FINGERMOTION, 9001, cx - at)
                touch(pygame.FINGERMOTION, 9002, cx + at)
            last = target
        yield
        touch(pygame.FINGERUP, 9001, cx - last)
        touch(pygame.FINGERUP, 9002, cx + last)
        result = yield from self._settled(0.3)
        return dict(result, **{reported: [round(before, 2), round(size(), 2)]})

    def do_panels(self, rest):
        """`panels open|close`: the side panels, as Tab (or the corner button, or a tap on the Faceplace alert) opens
        them: beside the game where there's room, else over the screen; `close` as Tab, the close strip or Escape."""
        game = self._need_game()
        wanted = rest.strip().lower()
        if wanted not in ('open', 'close'):
            return dict(ok=False, error='panels open|close')
        if not any(game.panels_used()):
            return dict(ok=False, error='this episode has no Decision Tree or Faceplace wall')
        if not game.side_panels_enabled:
            return dict(ok=False, error='Side Panels is off (`set side_panels on`)')
        room = game.panels_room()
        is_open = game.panels_open if room else game.panels_overlay
        if (wanted == 'open') != bool(is_open):
            if room:
                game.toggle_panels()
            elif wanted == 'open':
                game.open_panels_overlay()
            else:
                game.close_panels_overlay()
        return self._settled(0.5)

    def _tree_ready(self):
        game = self._need_game()
        if not game.panels_used()[0]:
            raise ValueError('this episode has no Decision Tree')
        if not game._panels_ready():
            raise ValueError('the Decision Tree is not showing (`panels open`)')
        if game.notice_stack is not None and game.notice_stack.stack:
            raise ValueError('a window is open over it (`window`)')
        return game

    def _tree_listing(self, game):
        """The Decision Tree's scenes as `tree` lists them."""
        from .dtview_faceplace import NOT_WARPABLE
        session = game.session
        view = session.engine.dt_view
        nodes = []
        for node in view.nodes():
            reachable = (node.active and node.node_type not in NOT_WARPABLE and session.has_tree_state(node)
                         and node is not view.current)
            nodes.append(dict(serial=node.serial, label=node.lower_label or node.exit_label, type=node.node_type,
                              current=node is view.current, active=bool(node.active), warp=bool(reachable)))
        back = view.real_parent(view.current) if view.current is not None else None
        ahead = view.real_child(view.current) if view.current is not None else None
        return dict(nodes=nodes, rewind=back.serial if back is not None and session.has_tree_state(back) else None,
                    forward=ahead.serial if ahead is not None and session.has_tree_state(ahead) else None,
                    current=view.current.serial if view.current is not None else None,
                    unlocked=bool(game.warp_unlocked))

    def do_tree(self, rest):
        """`tree`: the Decision Tree's scenes (serial, label, the current one, those a warp reaches); `tree warp
        SERIAL|LABEL`, `tree rewind`, `tree forward`: a tap on that scene, Rewind or Fast Forward, as the tree takes it
        (locked: its "Locked" notice, which `state` shows as `window`)."""
        game = self._need_game()
        if not game.panels_used()[0]:
            return dict(ok=False, error='this episode has no Decision Tree')
        view = game.session.engine.dt_view
        words = rest.split(None, 1)
        verb = words[0].lower() if words else ''
        if not verb:
            return dict(ok=True, **self._tree_listing(game))
        self._tree_ready()
        if verb in ('rewind', 'forward'):
            target = (verb,)
        elif verb == 'warp' and len(words) > 1:
            wanted = words[1].strip()
            nodes = list(view.nodes())
            node = (next((n for n in nodes if str(n.serial) == wanted), None) if wanted.isdigit()
                    else next((n for n in nodes if (n.lower_label or '').lower() == wanted.lower()), None))
            if node is None:
                return dict(ok=False, error=f'no scene {wanted!r} on the tree (`tree` lists them)')
            target = ('node', node)
        else:
            return dict(ok=False, error='tree, tree warp SERIAL|LABEL, tree rewind, tree forward')
        return self._tree_tap(game, target)

    def _tree_tap(self, game, target):
        view = game.session.engine.dt_view
        before = view.current
        result = yield from self._act(lambda: game._tree_target(target))
        return dict(result, warped=view.current is not before, tree=self._tree_listing(game))

    def do_wall(self, rest):
        """`wall`: the Faceplace wall's posts, oldest first (sender, text, links); `wall link N`: a tap on post N's link
        (the "Exit Game?" window first where the game has it: `window no` declines)."""
        game = self._need_game()
        if not game.panels_used()[1]:
            return dict(ok=False, error='this episode has no Faceplace wall')
        posts = []
        for index, message in enumerate(game.session.engine.faceplace.messages):
            parts = [message] + list(message.continuations)
            posts.append(dict(index=index, sender=message.from_id, text='\n'.join(p.text for p in parts if p.text),
                              links=[p.url for p in parts if p.url]))
        words = rest.split()
        if not words:
            return dict(ok=True, posts=posts)
        if words[0] != 'link' or len(words) < 2 or not words[1].isdigit() or int(words[1]) >= len(posts):
            return dict(ok=False, error=f'wall link N (0 to {len(posts) - 1}, a post with a link)')
        if not game._panels_ready():
            return dict(ok=False, error='the wall is not showing (`panels open`)')
        links = posts[int(words[1])]['links']
        if not links:
            return dict(ok=False, error=f'post {words[1]} has no link')
        game._wall_link(links[0])
        return self._settled(0.6)

    def do_back(self, _):
        return self._then_key('escape')

    def _then_key(self, name):
        code = KEYS.get(name)
        if code is None:
            return dict(ok=False, error=f'unknown key {name!r}')
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode=''))
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=code, mod=0, unicode=''))
        return self._settled(0.3)

    def do_skip(self, _):
        return self._act(lambda: self.game.command(('skip_ahead',)),
                         lambda: None if self.game.skip_ahead_on else 'Allow Skip Ahead is off')

    def do_undo(self, _):
        return self._act(lambda: self.game.command(('undo',)),
                         lambda: None if self.game._undo_ready() else 'nothing to undo')

    def do_pause(self, _):
        self._need_game().command(('menu',))
        return self._settled(0.6)

    def do_resume(self, _):
        self._need_game().command(('resume',))
        return self._settled(0.6)

    def do_menu(self, _):
        """The pause menu's Main Menu row: the story saved and kept for Resume, the main menu showing."""
        self._need_game().command(('main_menu',))
        return self._settled(1.0)

    MAIN_BUTTONS = ('play', 'airing', 'demand', 'more', 'options', 'help')

    def do_main(self, rest):
        """`main play|airing|demand|options|help|more`: a button of the HD main menu, as a tap on it (the picker's tiles,
        Now Airing, Episodes On Demand, Options...); `back` returns."""
        button = rest.strip().lower()
        shell = self.app.shell
        if button not in self.MAIN_BUTTONS:
            return dict(ok=False, error=f'main is one of {", ".join(self.MAIN_BUTTONS)}')
        if shell is None or self.app.screen != 'main' or getattr(shell, 'stage', None) != 'main':
            return dict(ok=False, error='the main menu is not showing')
        shell.activate((button,))
        return self._settled(1.2)

    # -- the main menu's Options and Data Management, by name (owner, 2026-11-21: no screenshot-and-tap) -----------------
    # (ROADMAP 3.70: General and Extras split; `extras` names Play Aids, the old page's first rows)
    PAGE_NAMES = {'general': 'options:general', 'display': 'options:display', 'reading': 'options:reading',
                  'sound': 'options:sound', 'aids': 'options:aids', 'play_aids': 'options:aids', 'extras': 'options:aids',
                  'marks': 'options:marks', 'look': 'options:look',
                  'addons': 'options:addons', 'add-ons': 'options:addons', 'per_game': 'options:addons',
                  'per-game': 'options:addons', 'controller': 'options:controller', 'data': 'options:data',
                  'library': 'data:library', 'episodes': 'data:episodes', 'progress': 'data:progress',
                  'sync': 'data:sync'}

    def _main_options(self):
        app = self.app
        if app.shell is None or app.library is None:
            raise ValueError('no game is open (`game shs` or `game cod` first)')
        if app.screen == 'game':
            raise ValueError('a story is open: leave it first (`menu`)')
        if app.screen != 'main':
            app.show('main', remember=False)
        if not app.shell.pause_open:
            app.shell.activate(('options',))
        return app.shell

    def _menu(self):
        """The menu `rows` and `press` drive: (its HdPauseMenu, its settings, how a row's command is sent). In a story,
        the story's pause menu (Desktop.pause_hd, sent through Desktop.command); else the main menu's Options."""
        game = self.game
        if game is not None:
            if not game.menu_open:
                raise ValueError('the pause menu is not open (`pause` or `options` first)')
            return game.pause_hd, game._pause_settings(), game.command
        opened = getattr(self.app, 'app_options_open', None)
        if opened is not None and opened():
            # The chooser's Options (no game open): the shared Options and Data Management for both games.
            options = self.app.app_screens.options
            return options.menu, options.settings(), options.activate
        shell = self.app.shell
        if shell is None or not getattr(shell, 'pause_open', False):
            raise ValueError('no Options page is open (`options` first)')
        return shell.pause, shell.settings(), shell.activate

    def do_options(self, rest):
        """`options [PAGE]`: Options at PAGE: general, sound, extras, addons, per_game, controller, data, library,
        episodes, progress, sync, or a screen name (options:marks, data:episodes, choice:start_in). On the main menu,
        its Options; in a story, the pause menu's (it opens first; Data Management is the main menu's only)."""
        page = rest.strip().lower()
        from .desktop_pause_hd import CHOICE_LABELS, DATA_TITLES, OPTION_CATEGORIES, PAGES
        if page and page not in self.PAGE_NAMES and page not in PAGES and page not in ('options', 'pause', 'help', 'player') \
                and ':' not in page:
            # (iPad, 2026-12-11: `options back` opened a page named "back", and drawing it stopped the app)
            return dict(ok=False, error=f'no page {page!r}: {", ".join(self.PAGE_NAMES)} or a screen name')
        game = self.game
        if game is not None:
            if not game.menu_open:
                game.command(('menu',))
                yield from self._settled(0.6)
            pause = game.pause_hd
        elif self.app.library is None:
            # The game chooser's Options (no game open), as its Options button opens them.
            app = self.app
            if not app.app_options_open():
                app.history = ['games']
                app.show('options', remember=False)
                yield from self._settled(0.3)       # (its first frame sets it up: AppOptions.enter)
            pause = app.app_screens.options.menu
        else:
            pause = self._main_options().pause
        target = self.PAGE_NAMES.get(page, page) if page and page != 'options' else 'options'
        kind, _, name = target.partition(':')
        if (kind == 'options' and name and name not in dict(OPTION_CATEGORIES)
                or kind == 'choice' and name not in CHOICE_LABELS):
            return dict(ok=False, error=f'no page {target!r}')
        if ':' in target and kind not in ('options', 'choice', 'data'):
            try:                                            # (a page with no text of its own stopped the app as it was drawn; TC-7)
                pause.text_lines(target)
            except (KeyError, IndexError, ValueError):
                return dict(ok=False, error=f'no page {target!r}')
        if target.startswith('data:') and not any(target in pages for pages in (
                DATA_TITLES, getattr(pause, 'row_pages', ()), getattr(pause, 'text_pages', ()))):
            # (Edit Names, Restore Progress: their own row fills them in; drawn without, they stopped the app)
            return dict(ok=False, error=f'{target} opens from its own row: `options data:progress`, then `press` it')
        pause.open(target)
        result = yield from self._settled(0.5)
        return dict(result, page=pause.state.screen)

    def _menu_rows(self):
        """The open menu page's rows as a player reads them: [dict(label, kind, key, value, command)]: the commands
        its rows send when tapped (desktop_pause_hd.screen_layout)."""
        from .desktop_pause_hd import (DATA_TITLES, HISTORY_LABEL, JOURNAL_LABEL, LOAD_PROGRESS_LABEL, OPTION_CATEGORIES,
                                       REPORT_ROW, SAVE_PROGRESS_LABEL, SKIP_AHEAD_LABEL, UNDO_LABEL)
        pause, settings, _ = self._menu()
        report = [dict(label=REPORT_ROW[0], kind='action', key='report', command=REPORT_ROW[1])]
        strings, screen = pause.strings(), pause.state.screen
        rows = []
        if screen == 'pause':
            # A story's pause menu itself: Resume, (Skip Ahead, Undo, Save / Load Progress, History, Quest Journal,) Options, Help,
            # Main Menu, as desktop_pause_hd lays them out.
            entries = [(strings[20], ('resume',))]
            for flag, label, command in (('skip_ahead_row', SKIP_AHEAD_LABEL, ('skip_ahead',)), ('undo_row', UNDO_LABEL, ('undo',)),
                                         ('save_row', SAVE_PROGRESS_LABEL, ('save',)), ('load_row', LOAD_PROGRESS_LABEL, ('load',)),
                                         ('history_row', HISTORY_LABEL, ('history',)),
                                         ('journal_row', getattr(pause, 'journal_label', JOURNAL_LABEL), ('journal',))):
                if settings.get(flag):
                    entries.append((label, command))
            entries += [(strings[10], ('pause_open', 'options')), (strings[120], ('pause_open', 'help')),
                        *([REPORT_ROW] if settings.get('report_row') else []),
                        (settings.get('leave_label') or strings[9], ('main_menu',))]
            return [dict(label=str(label), kind='action', key=command[-1], command=command) for label, command in entries]
        if screen == 'help':
            # Help & About's list (the main menu's has Push Notifications and the legal page too).
            for page in pause.help_order():
                label = pause.help_label(page, strings)
                rows.append(dict(label=str(label), kind='page', key=page, command=('pause_open', page)))
            return rows + (report if settings.get('report_help') else [])
        text = self._page_text(pause, screen)
        if text is not None:
            # A text page (a Help page, Library Info, a Quest Journal entry): its links are its rows.
            return [dict(label=label, kind='link', key=url, command=('pause_link', url)) for label, url in text[2]]
        if screen == 'options':
            for category, label in OPTION_CATEGORIES:
                if pause.option_rows(category, settings, strings):
                    rows.append(dict(label=label, kind='page', key='options:' + category,
                                     command=('pause_open', 'options:' + category)))
            return rows + (report if settings.get('report_options') else [])
        category = (screen if screen in DATA_TITLES or screen in pause.row_pages or screen.startswith('choice:')
                    else screen.split(':', 1)[1])
        for kind, label, key in pause.option_rows(category, settings, strings):
            row = dict(label=str(label), kind=kind, key=key if isinstance(key, str) else list(key))
            if kind == 'slider':
                row.update(value=settings.get(key + '_volume'), command=None)       # (`set music_volume N`)
            elif kind == 'divider':
                row.update(command=None)                                            # (Story UI's line: nothing to press)
            elif kind == 'pick':
                option, value = key
                chosen, checked = settings.get(option), settings.get(option + '_checked')
                # (a page of several picks, Skip Promos', keeps a list: a row is ticked when its value is in it; the main
                # menu's Options hold the summary there instead, and the ticked rows' labels beside it)
                if isinstance(checked, (list, tuple, set, frozenset)):
                    ticked = label in checked
                elif isinstance(chosen, (list, tuple, set, frozenset)):
                    ticked = value in chosen
                else:
                    ticked = label == chosen
                row.update(value=ticked, command=('pause_cycle', option, value))
            elif kind == 'off':
                row.update(value=next(r[3] for r in pause.row_pages[category][1] if r[:2] == (key, label)), off=True,
                           command=('pause_action', key))
            elif kind == 'named':
                row.update(value=next(r[3] for r in pause.row_pages[category][1] if r[0] == key), command=('pause_action', key))
            elif kind == 'folder':
                row.update(value=settings.get(key), command=('pause_cycle', key))
            elif kind == 'choice':
                row.update(value=settings.get(key), command=('pause_open', 'choice:' + key))
            elif kind == 'switch':
                row.update(value=bool(settings.get(key, False)), command=('pause_toggle', key))
            elif kind == 'cycle':
                row.update(value=settings.get(key), command=('pause_cycle', key))
            else:
                row.update(command=('pause_open' if kind == 'page' else 'pause_action', key))
            rows.append(row)
        return rows

    @staticmethod
    def _page_text(pause, screen):
        """A text page's (title, body, [(link words, url)]), or None for a page of rows."""
        from .desktop_pause_hd import DATA_TITLES, link_words
        if (screen in ('pause', 'options', 'help') or screen.startswith(('options:', 'choice:')) or screen in DATA_TITLES
                or screen in pause.row_pages):
            return None
        try:
            title, body = pause.text_lines(screen)
        except (KeyError, IndexError):
            return None
        links = []
        for paragraph in body.split('\n'):
            current = None
            for word in link_words(paragraph):
                for piece, url in word:
                    if url is None:
                        current = None
                    elif current is not None and current[1] == url:
                        current[0].append(piece)
                    else:
                        current = ([piece], url)
                        links.append(current)
        return str(title), str(body), [(' '.join(words), url) for words, url in links]

    def do_rows(self, _):
        """The open Options page's rows: label, kind (switch, choice, pick, page, action, folder, cycle, slider, link),
        key, value (a switch's on/off, a choice's current value, a pick's tick); a text page (a Help page, Library Info,
        a Quest Journal entry) also gives its title and text, its links as rows."""
        rows = self._menu_rows()
        pause = self._menu()[0]
        out = dict(ok=True, page=pause.state.screen,
                   rows=[{k: v for k, v in row.items() if k != 'command'} for row in rows])
        if getattr(pause, 'scroll_area', None) is not None:
            # A page that scrolls (a text page; rows too many for the frame): where it is, in points.
            out['scroll'] = dict(at=round(pause.state.scroll, 1), most=round(pause.state.max_scroll, 1))
        text = self._page_text(pause, pause.state.screen)
        if text is not None:
            out.update(title=text[0], text=text[1])
        return out

    def do_press(self, rest):
        """`press LABEL`: a row of the open Options page, as a tap on it (its label, without case, or its key): a page
        opens, a switch flips, a choice's page opens, a pick is chosen, an action runs (its question shows as `window`)."""
        wanted = rest.strip().lower()
        try:
            window = self._window()
        except AttributeError:
            window = None                                   # (a stand-in host without windows: a test's)
        if window is not None and (any(word.lower() == wanted for word in window.buttons)
                                   or any(str(key).lower() == wanted for key in window.ids)):
            # (g54 round, 2026-11-30: `press Load` on "Load Saved Game?" fell through to the pause rows under it)
            pressed = self.do_window(rest)
            return (yield from pressed) if hasattr(pressed, 'send') else pressed
        if getattr(self.app, 'screen', None) == 'games':
            # The game chooser's own rows (install guide pictures, 2026-11-30: `press Bulk Import` there read the
            # Options rows of a game that isn't open).
            command = {'all games': ('all_games',), 'bulk import': ('bulk',),
                       'all episodes': ('all_episodes',),
                       **({'mini-games': ('mini_games',)} if mini_games.offered() else {})}.get(wanted)
            if command is None:
                return dict(ok=False, error=f'no row {rest!r}: All Games, All Episodes, Mini-Games or Bulk Import (`options` opens '
                                            f'Options, `game KEY` a game)')
            self.app.command(command)
            result = yield from self._settled(0.6)
            return dict(result, pressed=rest.strip())
        if getattr(self.app, 'screen', None) == 'minigames':
            games = {title.lower(): command for command, title, _, _ in self.app.app_screens.minigame_page()[2]}
            if wanted == 'reset scores':
                self.app.command(('reset_mini_games',))
                return (yield from self._settled(0.6))
            if wanted not in games:
                return dict(ok=False, error=f'no row {rest!r}: {sorted(games)}')
            self.app.command(games[wanted])
            result = yield from self._settled(0.6)
            return dict(result, pressed=rest.strip())
        rows = self._menu_rows()
        row = next((r for r in rows if r['label'].lower() == wanted), None)
        row = row or next((r for r in rows if str(r['key']).lower() == wanted), None)
        if row is None or row['command'] is None:
            return dict(ok=False, error=f'no row {rest!r}: {[r["label"] for r in rows]}')
        self._menu()[2](row['command'])
        result = yield from self._settled(0.6)
        return dict(result, pressed=row['label'])

    def do_do(self, rest):
        """`do ACTION`: a Data Management action by its key, as its row does (verify_library, rebuild_previews,
        back_up, mark_read, delete_episodes, add_episodes...): `rows` on a data page lists the keys."""
        key = rest.strip()
        shell = self._main_options()
        from .desktop_pause_hd import DATA_ACTIONS, DATA_PAGES
        if key not in {k for k, _ in DATA_ACTIONS}:
            return dict(ok=False, error=f'do is one of {", ".join(k for k, _ in DATA_ACTIONS)}')
        page = next((screen for screen, _, rows in DATA_PAGES if any(k == key for k, _ in rows)), 'options:data')
        shell.pause.open(page)
        yield from self._settled(0.4)
        shell.activate(('pause_action', key))
        result = yield from self._settled(0.8)
        return result

    def _choosing(self):
        """The open episode tick list: (its picker, its EpisodeChoice, its library, its verb button's act): a game's
        Data Management list, or the chooser's (its Episodes page, a library opened for it)."""
        app = self.app
        chooser = getattr(app.app_screens, 'choice', None) if getattr(app, 'app_screens', None) is not None else None
        if app.screen == 'choice' and chooser is not None:
            return chooser.picker, chooser.picker.choosing, chooser.library, app.app_screens.choice_act
        picker = app.picker
        choosing = getattr(picker, 'choosing', None)
        if choosing is None or app.screen != 'picker':
            raise ValueError('no episode tick list is open (`press Mark as Finished`, `press Delete Episodes`...)')
        from .desktop_episode_list_hd import CHOICE_ACT
        return picker, choosing, app.library, lambda: app.picker_command(CHOICE_ACT)

    def do_ticks(self, _):
        """The open tick list: its title and verb, each episode offered (id, title, ticked)."""
        picker, choosing, library, _ = self._choosing()
        episodes = [dict(id=r['id'][:12], title=(r.get('titles') or [''])[0], ticked=r['id'] in choosing.chosen)
                    for r in library.episodes if r['id'] in choosing.allowed]
        return dict(ok=True, title=getattr(choosing, 'title', None), verb=getattr(choosing, 'verb', None),
                    chosen=len(choosing.chosen), episodes=episodes)

    def do_pick(self, rest):
        """`pick TITLE|ID`: tick or untick an episode in Data Management's tick list (Mark as Finished, Delete, Export,
        Reset Decision Tree): its title contains TITLE, or its id starts with ID."""
        picker, choosing, library, _ = self._choosing()
        wanted = rest.strip().lower()
        records = [r for r in library.episodes if r['id'] in choosing.allowed]
        found = [r for r in records if r['id'].startswith(wanted) and len(wanted) >= 6] or \
                [r for r in records if any(wanted in (t or '').lower() for t in r.get('titles', ()))]
        if not found:
            return dict(ok=False, error=f'no episode {rest!r} in this list')
        choosing.toggle(found[-1]['id'])
        return dict(ok=True, episode=(found[-1].get('titles') or [''])[0], ticked=found[-1]['id'] in choosing.chosen,
                    chosen=len(choosing.chosen))

    def do_act(self, _):
        """The tick list's verb button (Save, Delete, Export, Reset): its question shows as `window`."""
        picker, choosing, _, act = self._choosing()
        if not choosing.can_act():
            return dict(ok=False, error='nothing is ticked')
        act()
        return self._settled(0.8)

    def do_set(self, rest):
        key, _, value = rest.partition(' ')
        if key == 'skip_ahead' and value.strip() in ('on', 'off', 'true', 'false', '1', '0'):
            value = 'all' if value.strip() in ('on', 'true', '1') else 'off'      # (a switch before F4: on is All Lines)
        wanted = value.strip() in ('on', 'true', '1')
        state = self.app.state
        from .menu import SHARED_PREFERENCES, shared_preference
        choices = {k: v for k, v in SHARED_PREFERENCES.items() if isinstance(v, tuple)}
        if state is not None and key in choices:
            # An option that is one of a few values (DSi Pixels, DSi Language, Title Screen Look...): as its choice page sets it
            # (an add-on's choice too, by its manifest key: Story UI's `usertest`)
            if not shared_preference(key, value.strip()):
                return dict(ok=False, error=f'{key} is one of {", ".join(choices[key])}')
            setattr(state, key, value.strip())
            state.persist()
            if key.startswith('dsi_') or key == 'preferred_language':
                self.app.apply_dsi()
            elif self.app.game is not None and hasattr(self.app.game, key):
                setattr(self.app.game, key, value.strip())     # (the open story's too, as its pause menu's page sets it)
            if key == 'ch_dialogue':
                self.app.apply_ch_dialogue()
            if key == 'sd_portraits':
                self.app.apply_sd_portraits()
            if key == 'claire_powerups':
                self.app.apply_claire_powerups()
            if key == 'claire_round_style':
                self.app.apply_claire_round_style()
            return dict(ok=True, key=key, value=getattr(state, key))
        if key == 'start_in':
            # General's Start In (settings.json, the app's own): auto, games, shs or cod, or an add-on game (shs/nr)
            from .settings import START_IN, valid_start
            if not valid_start(value.strip()):
                return dict(ok=False, error=f'start_in is one of {", ".join(START_IN)}, or an add-on game (shs/nr)')
            self.app.settings.set_start_in(value.strip())
            return dict(ok=True, key=key, value=self.app.settings.start_in)
        if state is not None and key in ('music_volume', 'sound_volume'):
            # Sound's sliders: 0-100, as the slider sets them.
            if not value.strip().isdigit() or not 0 <= int(value) <= 100:
                return dict(ok=False, error=f'{key} is 0 to 100')
            if self.app.shell is not None:
                self.app.shell.set_volume(key.split('_')[0], int(value) / 100)     # as the slider does
            else:
                setattr(state, key, int(value))
                state.persist()
            return dict(ok=True, key=key, value=getattr(state, key))
        if state is None or type(getattr(state, key, None)) is not bool:
            return dict(ok=False, error=f'unknown switch {key!r}')
        setattr(state, key, wanted)                                 # as Options' toggle does: kept, then passed on
        state.persist()
        apply = getattr(self.app, 'apply_' + key, None)
        # (the open story's switch, as its pause menu's toggle flips it: Side Panels is `side_panels_enabled`, since the
        # story's `side_panels` are the panels themselves; only ever a switch, never what a story keeps under that name)
        game_key = GAME_SWITCHES.get(key, key)
        if apply is not None:
            apply()
        elif self.app.game is not None and type(getattr(self.app.game, game_key, None)) is bool:
            setattr(self.app.game, game_key, wanted)
        return dict(ok=True, key=key, value=getattr(state, key))

    def do_aspect(self, rest):
        """General's Aspect Ratio (frame_shape.CHOICES, or `default`), as its choice page sets it."""
        from .frame_shape import CHOICES
        choice = rest.strip().lower()
        if choice not in (*CHOICES, 'default'):
            return dict(ok=False, error=f'aspect is one of {", ".join(CHOICES)} or default')
        self.app.set_aspect_ratio(None if choice == 'default' else choice)
        return dict(ok=True, aspect=self.app.settings.aspect(self.app.fixed_window))

    def do_resize(self, rest):
        """A computer's window at W x H, as a user's drag leaves it: the app and the open story draw into it from the next
        frame (they read its size each frame). For shapes past the Aspect Ratio choices (2026-11-18: 9:20)."""
        try:
            width, height = (int(value) for value in rest.split())
        except ValueError:
            return dict(ok=False, error='resize W H')
        if getattr(self.app, 'fixed_window', False) or not (100 <= width <= 8192 and 100 <= height <= 8192):
            return dict(ok=False, error="a phone's window is its screen" if getattr(self.app, 'fixed_window', False)
                        else 'W and H are 100 to 8192')
        self.app.window = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        if self.app.game is not None:
            self.app.game.window = self.app.window
        return dict(ok=True, window=list(self.app.window.get_size()))

    def do_orient(self, rest):
        """`orient landscape|free`, Android: the app turns to landscape and stays there while the phone lies flat
        (Host.hold_landscape), or rotation goes back to the user's setting. The turn takes a moment: `orient` alone, a little later,
        reports the window's size (and whether landscape is held). A computer's window takes `resize` instead."""
        word = rest.strip().lower()
        host = getattr(getattr(self.app, 'finger_input', None), '__self__', None)
        if word and not hasattr(host, 'hold_landscape'):
            return dict(ok=False, error='orient is for Android; a computer window takes `resize W H`')
        if word not in ('', 'landscape', 'free'):
            return dict(ok=False, error='orient landscape|free')
        if word:
            host.hold_landscape(word == 'landscape')
        return dict(ok=True, held=bool(getattr(host, 'held_landscape', False)),
                    window=list(self.app.window.get_size()) if self.app.window is not None else None)

    def _screen_buttons(self):
        """The buttons of a screen outside a story and the HD menus (the chooser, Setup, Bulk Import, the file browser,
        the menus of a game without HD art): [(words, command)], as the screen drew them."""
        app = self.app
        if app.screen == 'game' or (app.screen == 'main' and app.shell is not None) or app.screen == 'picker':
            return []

        titles = {}
        if app.library is not None:
            titles = {r['id']: (r.get('titles') or [''])[0] for r in app.library.episodes}

        def words(command):
            if len(command) == 2 and command[1] in titles:        # an episode's row: its title, then its id's start
                return f'{command[0]} {titles[command[1]]} [{command[1][:8]}]'
            return ' '.join(part.name if isinstance(part, Path) else str(part) for part in command)
        return [(words(command), command) for _, command in getattr(app, 'buttons', ()) or ()]

    def do_buttons(self, _):
        """The buttons on a screen outside a story and the HD menus, by their command's words (`button` presses one); in
        the file browser, its folder and kind too."""
        app = self.app
        out = dict(ok=True, screen=app.screen, buttons=[label for label, _ in self._screen_buttons()])
        if app.screen == 'browser':
            out.update(folder=str(getattr(app, 'folder', '')), kind=getattr(app, 'browser_kind', None),
                       files=[p.name + ('/' if p.is_dir() else '') for p in getattr(app, 'files', ())])
        return out

    def do_button(self, rest):
        """`button WORDS`: a button of that screen, as a tap on it (`buttons` lists them: `file NAME` opens a folder or
        imports a file in the browser, `up`, `folder` (Use This Folder, Open Library), `browse library`...)."""
        wanted = rest.strip().lower()
        buttons = self._screen_buttons()
        if self.app.screen == 'browser' and wanted.startswith('file '):
            # Any file of the folder, not only those scrolled into view (a player scrolls to it).
            name = wanted[5:].strip().rstrip('/')
            buttons = buttons + [('file ' + p.name, ('file', p)) for p in getattr(self.app, 'files', ())
                                 if p.name.lower() == name]
        found = (next((command for label, command in buttons if label.lower() == wanted), None)
                 or next((command for label, command in buttons if label.lower().startswith(wanted)), None))
        if not wanted or found is None:
            return dict(ok=False, error=f'no button {rest!r}: {[label for label, _ in buttons][:60]}')
        if self._window() is not None:
            return dict(ok=False, error='a window is open (`window`)')
        self.app.command(found)
        return self._idle(600) if found[0] in ('file', 'folder') else self._settled(0.6)

    PICKER_VERBS = ('tile', 'new', 'continue', 'load', 'delete', 'close', 'info', 'restore', 'back', 'sort', 'search', 'star')

    def do_picker(self, rest):
        """`picker`: the episode picker on screen (the tiles, Now Airing or On Demand): its rows, each episode's id,
        title, whether a saved game holds it and whether it's finished, and the open popup. `picker tile TITLE|ID` taps
        an episode (a new one starts; one with a save opens its New Game / Continue popup), `picker new|continue|load|
        delete|close` presses the popup's New Game, Continue, Load Save (F6), Delete Save or back, `picker info TITLE|ID` its info
        button, `picker star TITLE|ID` its star (put on or taken off), `picker restore` the Restore button (on On Demand its arrow; with episodes missing, their
        list, whose rows `picker` then gives: ROADMAP 3.90), `picker back` Back. `picker sort` presses On Demand's sort button
        (its menu opens: `window`), `picker sort categories|az|recent|reading|trophies|unread|favorites` picks that sort as the menu does (owner,
        2026-12-05); the rows report each header's title, and `sort` names the list's sort. `picker search TEXT` types TEXT in
        the list's search (opened if it isn't) in place of what's there, `picker search` closes it: the rows are then those found."""
        app = self.app
        chooser = getattr(getattr(app, 'app_screens', None), 'choice', None)
        if app.screen == 'choice' and getattr(chooser, 'kind', None) == 'all':
            return (yield from self._all_episodes(chooser, rest))
        picker = getattr(app, 'picker', None)
        if app.screen == 'choice' and getattr(chooser, 'kind', None) == 'missing' and not rest.strip():
            picker = chooser.picker                 # (the chooser's Missing Episodes, ROADMAP 3.90: its rows)
        elif app.screen != 'picker' or picker is None:
            return dict(ok=False, error='the episode picker is not showing (`main play`, `main airing`, `main demand`)')
        model = picker.model
        words = rest.split(None, 1)
        verb = words[0].lower() if words else ''
        if not verb:
            from .trophy_icon import shown
            mode = getattr(picker, 'show_trophies', 'earned')
            trophies, eligible = getattr(picker, 'trophies', set()), getattr(picker, 'eligible', frozenset())
            lines, percent = getattr(picker, 'read_lines', None) or {}, getattr(model, 'read_percent', None)
            rows = [dict(title=row.title, episodes=[
                dict(id=r['id'][:12], title=model.label(r), saved=r['id'] in app.saved,
                     finished=r['id'] in getattr(app, 'finished', ()), info=bool(model.has_info(r)),
                     favorite=r['id'] in getattr(picker, 'favorites', ()),
                     trophy=shown(mode, r['id'], trophies, eligible),     # (C4: what the row or tile draws)
                     read=percent(r, lines.get(r['id'])) if percent and app.picker_style != 'tile' else None)
                for r in row.episodes]) for row in self._list_rows(picker)]
            for row, shown_row in zip(rows, self._list_rows(picker) if hasattr(model, 'subtitle') else ()):
                for entry, record in zip(row['episodes'], shown_row.episodes):
                    entry['line'] = model.subtitle(record)          # (the row's second line: a sort's storyline...)
            return dict(ok=True, style=app.picker_style, rows=rows, selected=picker.selected,
                        popup=picker.popup['id'][:12] if picker.popup else None, sort=getattr(model, 'sort', None),
                        search=self._search_look(picker))
        if verb not in self.PICKER_VERBS:
            return dict(ok=False, error=f'picker is one of {", ".join(self.PICKER_VERBS)}')
        if verb == 'sort':
            if getattr(model, 'sort', None) is None or not picker.sortable():
                return dict(ok=False, error='this list has no sort button (Episodes On Demand of a game with sorts)')
            wanted = (words[1] if len(words) > 1 else '').strip().lower()
            offered = app.episode_sorts_offered()
            if wanted and wanted not in offered:
                return dict(ok=False, error=f'a sort is one of {", ".join(offered)}')
            app.picker_command(('sort', wanted) if wanted else ('sort_menu',))
            result = yield from self._settled(0.8)
            return dict(result, sort=getattr(app.picker.model, 'sort', None))
        if self._window() is not None:
            return dict(ok=False, error='a window is open (`window`)')
        if verb == 'search':
            return (yield from self._search_list(picker, words[1] if len(words) > 1 else ''))
        if verb in ('new', 'continue', 'load', 'delete', 'close'):
            if not picker.popup:
                return dict(ok=False, error='no New Game / Continue popup is open (`picker tile` on a saved episode)')
            record_id = picker.popup['id']
            if verb == 'load' and not picker.has_manual_save(record_id):
                return dict(ok=False, error='no game saved by Save Progress: the popup has no Load Save')
            command = {'close': ('close',), 'delete': ('delete_save', record_id),
                       'load': ('load_save', record_id)}.get(verb, (verb, record_id))
        elif verb in ('restore', 'back'):
            command = (verb,)
        else:
            if picker.popup:
                return dict(ok=False, error='the popup is open (`picker close`)')
            wanted = (words[1] if len(words) > 1 else '').strip().lower()
            shown = [r for row in model.rows for r in row.episodes]
            found = ([r for r in shown if len(wanted) >= 6 and r['id'].startswith(wanted)]
                     or [r for r in shown if wanted and wanted in model.label(r).lower()])
            if not found:
                return dict(ok=False, error=f'no episode {wanted!r} in the picker')
            if verb == 'star' and not getattr(picker, 'starring', bool)():
                return dict(ok=False, error='these episodes have no star here (Now Airing, On Demand or All Episodes)')
            if verb == 'info' and not model.has_info(found[0]):
                return dict(ok=False, error=f'{model.label(found[0])} has no info card')
            command = (verb, found[0]['id'])
        app.picker_command(command)
        result = yield from self._settled(0.8)
        return dict(result, pressed=list(command[:1]))

    @staticmethod
    def _list_rows(picker):
        return picker.shown_rows() if hasattr(picker, 'shown_rows') else picker.model.rows

    @staticmethod
    def _search_look(picker):
        search = getattr(picker, 'search', None)
        return None if search is None else dict(text=search.query, typing=search.typing, keys=search.keyboard is not None)

    def _search_list(self, picker, text):
        """`picker search [TEXT]`, on a game's list or All Episodes."""
        if not hasattr(picker, 'searchable') or not picker.searchable():
            return dict(ok=False, error='this list has no search (All Episodes, Episodes On Demand or Now Airing)')
        self.app.search_command(('search',) if text else ('search_close',))
        if text:
            picker.set_query('')
            pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=text))
        result = yield from self._settled(0.4)
        return dict(result, search=self._search_look(picker),
                    found=sum(len(row.episodes) for row in self._list_rows(picker)))

    def _report_look(self):
        page = self.app.report
        return dict(stage=page.stage, text=page.text or None, comment=page.draft, name=page.name, picture=page.with_picture, typing=page.typing,
                    keys=page.keyboard is not None, buttons=[command[0] for _, command in page.buttons if command[0] != 'key'],
                    waiting=len(self.app.outbox.waiting()), files=len(self.app.outbox.waiting_files()))

    def do_report(self, rest):
        """`report [type TEXT | name TEXT | send | include | without | picture | copy | ok | back]`: Report a Problem's page (desktop_report.py)."""
        word, _, text = rest.strip().partition(' ')
        if self.app.report is None:
            if word:
                return dict(ok=False, error='the page is not open: `report` opens it')
            self.app.open_report()
            if self.app.report is None:
                return dict(ok=False, error='the app is busy')
        elif word in ('type', 'name'):
            field = 'field' if word == 'type' else 'name'
            if not self.app.report.typing or self.app.report.field != field:
                self.app.report.command((field,))           # (a phone's field waits for a tap)
            self.app.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=text))
        elif word:
            command = {'picture': 'shot'}.get(word, word)
            if command not in [name[0] for _, name in self.app.report.buttons if name[0] != 'key']:
                return dict(ok=False, error=f'no such button now: {word}')
            self.app.report.command((command,))
        result = yield from self._settled(0.5)
        return dict(result, report=self._report_look() if self.app.report is not None else None)

    def _all_episodes(self, chooser, rest):
        """`picker` on the chooser's All Episodes (`press All Episodes`; ROADMAP 3.68): its rows (each episode's game and
        second line too), `picker sort [reading|release|games|az]`, `picker search [TEXT]`, `picker info TITLE|ID` (its card), `picker tile TITLE|ID` (its game opens, the episode
        starts or its popup opens), `picker back`."""
        app, picker, model = self.app, chooser.picker, chooser.model
        screens = app.app_screens
        words = rest.split(None, 1)
        verb = words[0].lower() if words else ''
        wanted = (words[1] if len(words) > 1 else '').strip().lower()
        if not verb:
            rows = [dict(title=row.title, episodes=[
                dict(id=r['id'][:12], title=model.label(r), game=model.game(r['id']), line=model.subtitle(r),
                     saved=r['id'] in picker.saved, finished=r['id'] in picker.finished,
                     favorite=r['id'] in picker.favorites,
                     info=bool(model.has_info(r))) for r in row.episodes])
                for row in self._list_rows(picker)]
            return dict(ok=True, list='all_episodes', rows=rows, sort=model.sort, search=self._search_look(picker),
                        menu=list(getattr(picker.alert, 'sorts', ()) or ()) or None)
        if verb == 'sort':
            if wanted and wanted not in model.sorts:
                return dict(ok=False, error=f'a sort is one of {", ".join(model.sorts)}')
            screens.all_episodes_command(('sort', wanted) if wanted else ('sort_menu',))
            result = yield from self._settled(0.8)
            return dict(result, sort=screens.choice.model.sort if screens.choice is not None else None)
        if verb == 'back':
            screens.leave_choice()
            return (yield from self._settled(0.6))
        if verb == 'search':
            return (yield from self._search_list(picker, words[1] if len(words) > 1 else ''))
        if verb not in ('tile', 'info', 'star'):
            return dict(ok=False, error='on All Episodes, picker is one of sort, search, tile, info, star, back')
        shown = [r for row in model.rows for r in row.episodes]
        found = ([r for r in shown if len(wanted) >= 6 and r['id'].startswith(wanted)]
                 or [r for r in shown if wanted and wanted in model.label(r).lower()])
        if not found:
            return dict(ok=False, error=f'no episode {wanted!r} in All Episodes')
        if verb == 'star':
            screens.all_episodes_command(('star', found[0]['id']))
            result = yield from self._settled(0.3)
            return dict(result, favorite=found[0]['id'] in picker.favorites)
        if verb == 'info':
            if not model.has_info(found[0]):
                return dict(ok=False, error=f'{model.label(found[0])} has no info card')
            screens.all_episodes_command(('info', found[0]['id']))
            result = yield from self._settled(0.5)
            alert = picker.alert
            return dict(result, card=None if alert is None else {
                key: getattr(alert, key, None) for key in ('title', 'airdate', 'played', 'seen', 'price', 'description')})
        screens.all_episodes_command(('tile', found[0]['id']))
        result = yield from self._settled(1.2)
        return dict(result, opened=model.game(found[0]['id']))

    def do_game(self, rest):
        key = rest.strip().lower()
        if self.app.game is not None and self.app.screen == 'game':
            return dict(ok=False, error='a story is open: leave it first')
        # (A story held for Resume behind the main menu is let go with its library, saved first, as the main menu's
        # switch button does: test channel wish, 2026-11-20.)
        if key in ('chooser', 'games'):
            # The game chooser, as Switch Game shows it where the other game has no library (and Start In's Choose a
            # Game at launch): this game's library let go.
            self.app.show_game_chooser()
            return self._settled(0.5)
        if key not in ('shs', 'cod') and '/' not in key:
            # An add-on game by its own key (`game chc`, `game nr`), as the chooser lists it under SHS's or CoD's library
            # (g54 round, 2026-11-30); `shs/chc`-style keys still work as they are.
            base = next((base for base in ('shs', 'cod')
                         if any(game.get('sub') == key for game in self.app.chooser_games(base))), None)
            if base is None:
                known = [game.get('sub') for base in ('shs', 'cod') for game in self.app.chooser_games(base)]
                return dict(ok=False, error=f'no game {key!r}: shs, cod, chooser or one of {known}')
            key = f'{base}/{key}'
        # (Compared with the game as opened, add-on included: from Claire Hart, `game cod` read as already open, since
        # both share CoD's library, guide pictures 2026-11-30.)
        opened = getattr(self.app, 'chooser_key', getattr(self.app, 'selected_game', None))
        if opened != key or self.app.library is None:
            self.app.choose_game(key)
        return self._settled(0.5)

    def do_reopen(self, rest):
        """`open`, but continuing the story from its autosave, as the menu's Continue does."""
        result = yield from self.do_open(rest, resume=True)
        return result

    def do_open(self, rest, resume=False):
        library, state = self.app.library, self.app.state
        if library is None or state is None:
            return dict(ok=False, error='no library is open')
        wanted = rest.lower()
        found = [record for record in library.episodes if record['id'].startswith(wanted) and len(wanted) >= 6]
        found = found or [record for record in library.episodes
                          if any(wanted in (title or '').lower() for title in record.get('titles', ()))]
        if not found:
            return dict(ok=False, error=f'no episode titled {rest!r}')
        # Several copies (an episode imported again after a rebuild keeps both): the newest import, the library's
        # last; an id prefix picks another. The reply says which, and how many matched.
        record = found[-1]
        result = yield from self._open(record['id'], resume)
        return dict(result, opened=record['id'][:12], copies=len(found))

    def _open(self, record_id, resume=False):
        """A job: wait for the app to be free (first boot builds previews), start the episode, wait for its first screen."""
        end = time.perf_counter() + 600
        while self.app.busy and time.perf_counter() < end:
            yield
        before = self.app.game
        self.app.state.selected = self.app.selected = record_id
        self.app.enter_episode(resume=resume)

        def shown():
            # The requested story's first screen: not the one open before (whose screen would answer at once,
            # 2026-11-18: `open` from Dating Beth replied with Dating Beth), unless it is that story resumed.
            game = self.game
            return (game is not None and game.session.pending is not None
                    and game.session.resources.record['id'] == record_id and (game is not before or resume))
        result = yield from self._until(shown, 60)
        return result

    def do_replays(self, rest):
        """Episode Rounds: `replays` counts them, `replays GAME [TEXT]` lists them, `replays GAME KEY` plays one."""
        if not mini_games.offered():
            return dict(ok=False, error=MINI_GAMES_OFF)
        words = rest.split()
        rows = self.app.replay_rows()
        if not words:
            from collections import Counter
            return dict(ok=True, count=len(rows), kinds=dict(Counter(row['kind'] for row in rows)))
        row = next((row for row in rows if [row['game'], row['key']] == words), None)
        if row is None:
            text = ' '.join(words[1:]).lower()
            found = [row for row in rows if row['game'] == words[0] and text in row['episode'].lower()]
            return dict(ok=bool(found), replays=found, **({} if found else dict(error='no such rounds')))
        before = self.app.game
        self.app.start_replay(row['game'], row['key'])
        import time
        began = time.monotonic()
        result = yield from self._until(lambda: self.game is not None and self.game is not before
                                        and self.game.session.pending is not None or self.app.message, 180)
        return dict(result, kind=row['kind'], episode=row['episode'], screens=row['screens'],
                    took=round(time.monotonic() - began, 2), message=self.app.message)

    # -- playing a mini-game for real: its board as it shows, moves made at once, and a clock that waits (2026-12-27) ----------
    def do_board(self, _=''):
        """What the open mini-game shows a player (minigame_board.board): never what's hidden or still to come. With an
        Endless run, how it stands."""
        from .minigame_board import board
        game = self._need_game()
        session = game.session
        reply = dict(ok=True, held=self.channel.held, pending=session.pending.name if session.pending is not None else None,
                     board=None if game.host_prompt is not None and not self._arena_offer() else board(session))
        run = getattr(session, 'arcade', None)
        if getattr(run, 'game', None) is None:
            if run is not None:             # (an episode's round, replays.Replay)
                reply['run'] = dict(kind=run.kind, over=run.over, value=run.value, text=run.text)
        else:
            reply['run'] = dict(round=run.round, total=run.total, last=run.last, played=run.played, over=run.over,
                                target=run.game.target(run.round))
        return reply

    def _arena_offer(self):
        """New Rules' own question over its arena ("View tutorial?") is up, as the app's prompt."""
        action = self.game.session.pending
        return self.game.host_prompt is not None and action is not None and action.name == 'arena_menu'

    def do_hold(self, rest):
        """`hold on`: the app draws and takes input, but its clock stands still until `step MS`, so a move can be thought
        about, and a scripted player is as quick as it means to be whatever the machine is doing. `hold off`: it runs again."""
        if rest.strip() not in ('on', 'off'):
            return dict(ok=False, error='hold on or hold off')
        self.channel.held = rest.strip() == 'on'
        return dict(ok=True, held=self.channel.held)

    STEP_MS, STEP_WORK_S = 17, .012     # a step's frames, and how long it works at them before the app draws again

    def do_step(self, rest):
        """`step [MS]` (17): that long of the app's time while it's held, a frame at a time, then the board."""
        left = int(rest) if rest.strip() else self.STEP_MS
        if not self.channel.held or not 0 < left <= 60000:
            return dict(ok=False, error='hold on first, then step 1 to 60000 ms')

        def run(left):
            while left > 0:
                end = time.perf_counter() + self.STEP_WORK_S
                while left > 0 and time.perf_counter() < end:
                    self.app.tick(min(left, self.STEP_MS))
                    left -= self.STEP_MS
                if left > 0:
                    yield
            return self.do_board()
        return run(left)

    def do_move(self, rest):
        """`move VERB [N...]`: a move made at once (minigame_board.move: press, cells, down, over, up, grab, to, let_go,
        drop), then the board. Nothing is waited for, as `play` does."""
        from .minigame_board import move
        words = rest.split()
        if not words:
            return dict(ok=False, error='move what?')
        game = self._need_game()
        try:
            if self._arena_offer():                         # (the app asks it in its own choice, which fades out once picked)
                if game.choice_closing is None:
                    game.command(('choose', int(words[1])))
            elif game.host_prompt is not None:
                return dict(ok=False, error='a skip prompt is up: answer it first')
            else:
                move(game.session, *words)
        except (ValueError, IndexError, TypeError) as error:
            return dict(self.do_board(), moved=False, why=str(error))
        return dict(self.do_board(), moved=True)

    def do_endless(self, rest):
        from .arcade import GAMES
        if not mini_games.offered():
            return dict(ok=False, error=MINI_GAMES_OFF)
        words = rest.split()
        if self.app.library is None or not words or words[0] not in GAMES:
            return dict(ok=False, error=f'open a library first, then endless {"|".join(GAMES)} [new]')
        before = self.app.game
        self.app.start(resume='new' not in words[1:], arcade=words[0])
        result = yield from self._until(lambda: self.game is not None and self.game is not before
                                        and self.game.session.pending is not None, 60)
        run = self.game.session.arcade
        return dict(result, round=run.round, total=run.total)

    def _window(self):
        """The window on top, as a player meets it: a story's own notice ("Exit Game?", the Decision Tree's "Locked",
        Connection Error), the app's Update Available or its message card ("Added 3 episodes."), the episode picker's
        alert (an info card, Restore's answer), the chooser's Options' question, or the menus' confirmation or notice.
        A SimpleNamespace(source, title, text, buttons, ids, press(index)), or None (owner, 2026-11-21: `state` saw only
        the menus' windows)."""
        from types import SimpleNamespace
        app, game = self.app, self.game

        def window(source, title, text, buttons, press, ids=None):
            buttons = [str(b) for b in buttons]
            return SimpleNamespace(source=source, title=str(title or ''), text=str(text or '')[:400], buttons=buttons,
                                   ids=ids or list(buttons), press=press)
        if game is not None:
            stack = game.notice_stack
            if stack is not None and stack.stack:
                items = self._shown_items(game.notice_windows, game.notice_data, stack.current)
                return self._menu_window('story', game.notice_data.menu(stack.current), items, game.notice_windows,
                                         None, lambda i: stack.press(items[i]), window)
            return None
        if getattr(app, 'busy', False):
            return None
        if getattr(app, 'message', None):
            return window('message', app.game_title, app.message, ['OK'], lambda i: app.command(('dismiss',)))
        if getattr(app, 'update_prompt', None) is not None:
            from .updates import UPDATE_TITLE, update_offer
            text, labels, commands = update_offer(app)
            return window('update', UPDATE_TITLE, text, list(labels), lambda i: app.command(commands[i]))
        picker = getattr(app, 'picker', None)
        choice, perform = getattr(getattr(app, 'app_screens', None), 'choice', None), getattr(app, 'picker_command', None)
        shown = getattr(app, 'screen', None) == 'picker' and picker is not None
        if getattr(app, 'screen', None) == 'choice' and getattr(choice, 'kind', None) == 'all':
            # All Episodes' info cards (its sort menu is `picker sort`'s)
            picker, perform = choice.picker, app.app_screens.all_episodes_command
            shown = hasattr(picker.alert, 'description') or hasattr(picker.alert, 'under')
        if shown and picker.alert:
            alert = picker.alert
            from .desktop_episode_list_hd import SORT_TITLE, SortMenu
            if isinstance(alert, SortMenu):
                # On Demand's sort menu: a button per sort (the current one named), then Back
                from .episode_sorting import sort_name
                flat = getattr(picker.model, 'flat_list', False)
                return window('picker', SORT_TITLE, f'Now: {sort_name(alert.current, flat)}',
                              [sort_name(sort, flat) for sort in alert.sorts] + ['Back'],
                              lambda i: app.picker_command(('sort', alert.sorts[i]) if i < len(alert.sorts)
                                                           else ('dismiss',)))
            from .desktop_rounds_card import RoundsCard
            if isinstance(alert, RoundsCard):
                # An info card's Mini-Games: a button per round, then Back
                commands = [row[0] for row in alert.rows] + [('dismiss',)]
                return window('picker', alert.title, ' '.join([alert.episode, *(row[2] for row in alert.rows)]),
                              [row[1] for row in alert.rows] + ['Back'], lambda i: perform(commands[i]))
            title, text = ((alert.title, ' '.join(t for t in (alert.airdate, alert.price, getattr(alert, 'played', None),
                                                          getattr(alert, 'seen', None), alert.description) if t))
                           if hasattr(alert, 'description') else alert)
            rounds = getattr(alert, 'rounds', None)
            commands = ([('episode_rounds', rounds)] if rounds else []) + [('dismiss',)]
            return window('picker', title, text, (['Mini-Games'] if rounds else []) + ['OK'],
                          lambda i: perform(commands[i]))
        opened = getattr(app, 'app_options_open', None)
        if opened is not None and opened() and app.app_screens.options.ask is not None:
            options = app.app_screens.options
            title, text, labels, actions = options.ask

            def press(i):
                options.ask = None
                if actions[i] is not None:
                    actions[i]()
            return window('options', title, text, labels, press)
        screens = getattr(app, 'app_screens', None)
        question = screens.minigame_question() if getattr(app, 'screen', None) == 'minigames' else None
        if question is not None:
            title, text, labels, commands = question
            return window('minigames', title, text, labels, lambda i: app.command(commands[i]))
        shell = app.shell
        stack = getattr(shell, 'stack', None)
        if stack is None or not stack.stack or getattr(shell, 'data', None) is None:
            return None
        try:
            variables = shell.variables()
        except Exception:                               # (a shell without a game's variables: the ids' own words)
            variables = None
        items = self._shown_items(getattr(shell, 'windows', None), shell.data, stack.current)
        return self._menu_window('menu', shell.data.menu(stack.current), items, getattr(shell, 'windows', None),
                                 variables, lambda i: stack.press(items[i]), window)

    @staticmethod
    def _shown_items(windows, data, menu_id):
        """A window's buttons as drawn: its renderer leaves out the ones a game's conditions rule out."""
        items = getattr(windows, 'items', None)
        return list(items(menu_id)) if callable(items) else list(data.items(menu_id))

    @staticmethod
    def _menu_window(source, menu, items, windows, variables, press, window):
        """A menu engine's window as a player reads it: a game's own window carries string ids (its title '5', buttons
        '25' / '24'), shown as the words they draw (test channel wish, 2026-11-20)."""
        def words(string_id):
            try:
                return windows.text_for(string_id, variables) if windows is not None else str(string_id)
            except (KeyError, IndexError, TypeError, AttributeError):
                return str(string_id)

        def notice():
            try:
                return windows.kind_of(menu) == 'notice'
            except (AttributeError, TypeError):
                return False

        def label(action):
            try:
                if windows is not None and notice():
                    # A notice draws its one button as OK, whatever its item says (the "Locked" notice's item is
                    # string 0, the credits: v1.1.1 check, 2026-11-22).
                    return str(windows.strings()[154])
                return windows.item_label(action, variables) if windows is not None else str(action.label)
            except (KeyError, IndexError, TypeError, AttributeError):
                return str(action.label)
        return window(source, words(menu.title), words(menu.message), [label(b) for b in items], press,
                      ids=[str(b.label) for b in items])

    @staticmethod
    def _window_words(window):
        return dict(source=window.source, title=window.title, text=window.text, buttons=window.buttons, ids=window.ids)

    def do_window(self, rest):
        """Press a button of the open window: its words (`no`, `ok`, `play with sound`), its id, its position (0
        first), or `yes` (its verb, the last)."""
        window = self._window()
        if window is None:
            return dict(ok=False, error='no window is open')
        wanted = rest.strip().lower()
        # Its words first ("no", "play with sound": a game's own window draws them from string ids), then a label as an
        # id ('25', '24'), which a position never reached (iPad, 2026-11-19: `window 24` found no button '24').
        index = next((i for i, word in enumerate(window.buttons) if word.lower() == wanted), None)
        if index is None:
            index = next((i for i, key in enumerate(window.ids) if key.lower() == wanted), None)
        if index is None and wanted.isdigit() and int(wanted) < len(window.buttons):
            index = int(wanted)
        if index is None and wanted in ('yes', 'ok') and window.buttons:
            index = len(window.buttons) - 1
        if index is None:
            return dict(ok=False, error=f'no button {rest!r}: {window.buttons}')
        window.press(index)
        if window.source == 'story':
            return self._settled(0.6)
        return self._idle(60)

    # -- Sync Devices (owner, 2026-11-19: the device passes drove it by taps, shots and coordinates) ---------------
    def _sync_pages(self, page):
        """Show Data Management's Sync Devices `page` where a player reaches it: the open game's Options over its main
        menu, or the chooser's Options."""
        app = self.app
        if app.library is None:
            app.history = ['games']
            app.app_screens.options.next_screen = page
            app.show('options', remember=False)
        else:
            if app.game is not None and app.screen == 'game':
                raise ValueError('a story is open: leave it first')
            app.show('main', remember=False)
            if not app.shell.pause_open:
                app.shell.activate(('options',))
            app.shell.pause.open(page)
        # (A frame first: the chooser's Options take their opening page as they are first drawn, and a page opened
        # before that was replaced, closing Receive's waiting at once.)
        yield from self._settled(0.3)
        return app.sync_flow()

    def do_sync(self, rest):
        from .sync_flow import ChooserPages, SYNC_PAGE
        words = rest.split()
        verb, args = (words[0] if words else 'status'), words[1:]
        app = self.app
        if verb in ('receive', 'send') and getattr(app, 'update_prompt', None) is not None:
            return self._in_the_way(self._window())
        if verb == 'receive':
            flow = yield from self._sync_pages(SYNC_PAGE)
            flow.result = None
            flow.receive()
            result = yield from self._settled(1.0)
            return dict(result, sync=self._sync_status())
        if verb == 'send':
            flow = yield from self._sync_pages(SYNC_PAGE)
            flow.result = None
            for key in flow.choices:
                flow.choices[key] = f'no{key}' not in args      # (`noepisodes`: progress alone, on a device whose
                # episodes should stay as they are)
            named = next((word for word in args if word in ('shs', 'cod', 'both')), None)
            if app.library is None and named is not None:
                flow.game = None if named == 'both' else named
            flow.show_send_page()
            flow.find()
            result = yield from self._settled(1.0)
            return dict(result, sync=self._sync_status())
        flow = getattr(app, 'sync', None)
        if flow is None:
            return dict(ok=False, error='Sync has not been used')
        if verb == 'devices':
            seconds = float(args[0]) if args else 0.
            yield from self._until(lambda: bool(flow.devices), seconds, quiet=True)
            return dict(ok=True, devices=[device.name for device in flow.devices])
        if verb == 'choose':
            wanted = ' '.join(args)
            names = [device.name for device in flow.devices]
            index = (int(wanted) if wanted.isdigit() and int(wanted) < len(names)
                     else names.index(wanted) if wanted in names else None)
            if index is None:
                return dict(ok=False, error=f'no receiver {wanted!r}: {names}')
            flow.choose(f'sync_device:{index}')
            yield from self._until(lambda: flow.ui is not None and flow.ui.asking(), 15)
            return dict(ok=True, sync=self._sync_status())
        if verb == 'answer':
            ui = flow.ui
            yes = (args[:1] or ['yes'])[0].lower() in ('yes', 'y', 'send', 'receive')
            if ui is None or not ui.asking():
                return dict(ok=False, error='no Sync question is open', sync=self._sync_status())
            if isinstance(ui, ChooserPages):
                window, ui.options.ask = ui.window, None
                if yes:
                    window[3][-1]()
            else:
                window = self._window()
                if window is None or window.source != 'menu':
                    return self._in_the_way(window)
                window.press(len(window.buttons) - 1 if yes else 0)
            yield from self._settled(0.5)
            return dict(ok=True, sync=self._sync_status())
        if verb == 'wait':
            seconds = float(args[0]) if args else 120.

            def waiting():
                session = flow.current()
                return flow.result is not None or (session is not None and session.status in ('confirm', 'confirm_full')
                                                   and flow.ui is not None and flow.ui.asking())
            result = yield from self._until(waiting, seconds)
            return dict(ok=True, reached=result.get('reached'), sync=self._sync_status())
        if verb == 'ok':
            ui = flow.ui
            if isinstance(ui, ChooserPages):
                if ui.options.ask is None:
                    return dict(ok=False, error='no notice is open')
                ui.options.ask = None
            else:
                window = self._window()
                if window is None:
                    return dict(ok=False, error='no notice is open')
                if window.source != 'menu':
                    return self._in_the_way(window)
                window.press(len(window.buttons) - 1)
            yield from self._settled(0.5)
            return dict(ok=True, sync=self._sync_status())
        if verb == 'cancel':
            if not app.can_cancel_job():
                return dict(ok=False, error='the busy card has no Cancel now', sync=self._sync_status())
            app.command(('cancel_job',))
            yield from self._until(lambda: flow.result is not None, 10, quiet=True)
            return dict(ok=True, sync=self._sync_status())
        if verb == 'stop':
            flow.stop()
            return dict(ok=True, sync=self._sync_status())
        if verb == 'status':
            return dict(ok=True, sync=self._sync_status())
        return dict(ok=False, error='sync is one of receive, send, devices, choose, answer, wait, status, ok, cancel, stop')

    @staticmethod
    def _in_the_way(window):
        """Another window lies over Sync's, and a player would have to answer it first. `sync answer yes` pressed whatever
        was on top: with Update Available there (its answer came just after the launch), its Yes, which opens the release
        page and closes the app (2026-12-25: 'a player closed in the middle of a sync, with no error')."""
        if window is None:
            return dict(ok=False, error='no window to press')
        return dict(ok=False, error=f'{window.title or window.source} is open over it: answer it with `window` first')

    def _sync_status(self):
        flow = getattr(self.app, 'sync', None)
        if flow is None:
            return dict(active=False)
        session, ui = flow.current(), flow.ui
        out = dict(active=flow.active, page=ui.screen() if ui is not None else None,
                   devices=[device.name for device in flow.devices], asking=bool(ui is not None and ui.asking()),
                   result=list(flow.result) if flow.result else None)
        if session is not None:
            out.update(status=session.status, peer=session.peer, code=getattr(session, 'code', None),
                       progress=getattr(session, 'progress', None))
        return out

    def do_import(self, rest):
        """Add Episodes with a file the app can read (on Android, one in its own files folder): replies once the import
        is done, with its message, or with a window if it asks something."""
        path = Path(rest.strip())
        if not path.exists():
            return dict(ok=False, error=f'no file {rest!r}')
        def run():
            # (one asked for while the app is busy was dropped, and the reply read as if it had been done; TC-8)
            waited = yield from self._idle(600)
            if self.app.busy:
                return dict(waited, ok=False, error='the app is busy')
            self.app.import_paths([path])
            return (yield from self._idle(600))
        return run()

    def _idle(self, seconds):
        """A job: until the app is free (no import or other work) or a window asks something; then the state."""
        return self._until(lambda: not self.app.busy and getattr(self.app, 'job', None) is None, seconds, quiet=True)

    def do_wait(self, rest):
        return self._settled(float(rest or 1))

    def do_run_until(self, rest):
        parts = rest.split()
        kind, seconds = (parts[0] if parts else 'stop'), float(parts[1]) if len(parts) > 1 else 60.0
        from .skip_ahead import PASSES
        from .undo import is_stop

        def reached():
            game = self.game
            if game is None:
                # The story ended (its end card shows over the main menu) or was left: nothing more to run (test channel
                # wish, 2026-11-20: run-until choice in Easter Egg Hunt waited out its time after the end).
                return self.app.screen != 'game'
            action = game.session.pending
            if kind == 'notice' and getattr(game.session.engine, 'notice_ms', 0):
                return True                                 # a letter notice ("Objective Complete") is showing
            if game.host_prompt is not None:                # a mini-game's skip prompt: that game (or a stop it can't pass)
                return not game.host_prompt.get('loading')  # (once its outcomes are worked out)
            if action is None or game.session.episode_ended:
                return True
            if kind == 'stop':
                return is_stop(action)
            if action.name == kind:
                return True
            # Another stop it can't pass (a choice on the way to a game): reply now, with it, rather than wait it out.
            return self._calm() and is_stop(action) and not (action.name == 'presentation' and kind != 'presentation')

        def step():
            game = self.game
            if game is None or game.fade or game.menu_open or game.session.transitioning:
                return
            action = game.session.pending
            if action is not None and action.name in PASSES and game.host_prompt is None:
                game.command(('continue',))
            elif action is not None and action.name == 'presentation' and kind != 'presentation':
                game.command(('continue',))
        result = yield from self._until(reached, seconds, step, every=0.12)
        if self.game is None:
            return dict(result, reached=False, ended=True)
        action = self.game.session.pending if self.game is not None else None
        result['reached'] = bool(result.get('reached')) and (kind in ('stop', 'any', 'notice') or (action is not None and action.name == kind)
                                                               or (kind == 'prompt' and self.game.host_prompt is not None
                                                                   and not self.game.host_prompt.get('loading')))
        return result

    def do_timing(self, rest):
        channel = self.channel
        words = rest.split()
        if words[:1] == ['on']:
            channel.frames, channel.slow, channel.tags, channel.sounds = [], [], [], None
            return dict(ok=True)
        frames, tags = channel.frames or [], channel.tags
        if words[:1] == ['off']:
            channel.frames = None
        if not frames:
            return dict(ok=True, frames=0)
        ordered = sorted(frames)
        out = dict(ok=True, frames=len(frames), fps=round(1000 * len(frames) / sum(frames), 1),
                   median_ms=round(statistics.median(frames), 1), p90_ms=round(ordered[int(.9 * (len(ordered) - 1))], 1),
                   worst_ms=round(ordered[-1], 1),
                   slow=[dict(ms=round(ms, 1), command=command, after=label)
                         for ms, command, label in sorted(channel.slow, reverse=True)[:8]])
        if 'groups' in words[1:]:
            out['groups'] = _group_frames(tags)
        return out

    def do_music(self, rest):
        """The mixer's stream: `music` says whether it plays and where the story's cue is; `music seek S [play|set_pos]`
        times moving the loaded cue to S seconds as Resume does (play(start=S), the default) or with set_pos, ms, and
        whether the call let other Python threads run meanwhile (`threads_ran`: the interpreter lock was released).
        The cue keeps playing from there: put it back with Resume or the next scene's cue."""
        import threading
        import pygame
        music = pygame.mixer.music
        words = rest.split()
        out = dict(ok=True, busy=bool(music.get_busy()))
        stream = getattr(self.game, 'music_stream', None)
        current = getattr(stream, 'current', None)
        if isinstance(current, dict):
            out.update(id=current.get('id'), position_ms=round(stream.position() * 1000))
        if words[:1] != ['seek']:
            return out
        if len(words) < 2:
            return dict(ok=False, error='music seek SECONDS [play|set_pos]')
        seconds, how = float(words[1]), (words[2] if len(words) > 2 else 'play')
        ran, stop = [0], [False]

        def count():
            while not stop[0]:
                ran[0] += 1
                time.sleep(0)

        spinner = threading.Thread(target=count, daemon=True)
        spinner.start()
        time.sleep(0.02)
        before = ran[0]
        started = time.perf_counter()
        try:
            if how == 'set_pos':
                music.set_pos(seconds)
            else:
                music.play(loops=-1, start=seconds)
        except pygame.error as error:
            stop[0] = True
            return dict(ok=False, error=str(error))
        out['ms'] = round((time.perf_counter() - started) * 1000, 1)
        out['threads_ran'] = ran[0] - before
        stop[0] = True
        spinner.join(1)
        return out

    def do_memory(self, rest):
        """The process's memory; `memory holders`: which of the app's objects hold the most pictures and bytes (each
        attribute of the app, its story, their renderers, the library and the story's resources: pygame surfaces and
        byte strings a few levels into its dicts and lists, each counted once), MB, the 20 largest."""
        from .process_memory import process_memory
        out = dict(ok=True, **process_memory())
        if rest.strip() == 'holders':
            out['holders'] = _holders(self.app)
            out['maps'] = _maps()
        return out

    def do_layers(self, rest):
        """The open story's last frame as layers (2026-12-10, for profiling): the window, the frame, and each layer's
        size beside the area it fills, with whether it has an alpha channel. A layer not its area's size is resampled
        every frame, and one with alpha is blended rather than copied."""
        game = self._need_game()

        def surface(name):
            found = getattr(game, name, None)
            if found is None or not hasattr(found, 'get_size'):
                return None
            return dict(size=list(found.get_size()), alpha=bool(found.get_masks()[3]))
        frame = getattr(game, 'bg_viewport', None)
        picture = getattr(game, 'picture_frame', None)
        return dict(ok=True, window=list(game.window.get_size()), frame=list(frame) if frame is not None else None,
                    picture_frame=list(picture) if picture is not None else None,
                    viewport=list(game.viewport) if getattr(game, 'viewport', None) is not None else None,
                    **{name: surface(name) for name in ('canvas', 'story_layer', 'under_layer', 'edge_layer')},
                    story_fills_frame=bool(getattr(game, 'story_fills_frame', False)),
                    under_fills_frame=bool(game.__dict__.get('under_fills_frame')),
                    story_below=bool(getattr(game, 'story_below', False)),
                    covered=bool(game._frame_covered(None)) if hasattr(game, '_frame_covered') else None,
                    canvas_empty=bool(game._canvas_empty()) if hasattr(game, '_canvas_empty') else None,
                    canvas_drawn=list(game.canvas.get_bounding_rect()) if getattr(game, 'canvas', None) is not None
                    else None)

    def do_gc(self, rest):
        """Live Python objects by type after a full collection (`gc nocollect` only counts): `types` gives the story's
        big objects (sessions, VMs, renderers, surfaces), so a copy kept by mistake shows as a count above one."""
        import gc
        def census():
            objects = gc.get_objects()
            return len(objects), collections.Counter(type(o).__name__ for o in objects)
        words = rest.split()
        if words[:1] == ['referrers']:
            if len(words) < 2:
                return dict(ok=False, error='gc referrers TYPE')
            gc.collect()
            return dict(ok=True, type=words[1], chains=_referrer_chains(words[1]))
        before, _ = census()
        freed = 0 if rest.strip() == 'nocollect' else gc.collect()
        after, counts = census()
        wanted = ('Session', 'RuntimeProcess', 'KiwiVM', 'Engine', 'EpisodeResources', 'Desktop', 'Surface')
        return dict(ok=True, enabled=gc.isenabled(), before=before, freed=freed, after=after,
                    types={name: counts.get(name, 0) for name in wanted}, top=counts.most_common(10))

    # -- the library --------------------------------------------------------------------------------------------------

    def _library(self):
        if self.app.library is None:
            raise ValueError('no library is open (`game shs` opens one)')
        return self.app.library

    def do_data(self, rest):
        verb, _, arg = rest.partition(' ')
        if verb != 'scope':
            return dict(ok=False, error='data scope [ACTION]')
        app = self.app
        if app.library is None:
            return dict(ok=False, error='no game open')
        scope, state = app.data_scope(arg.strip() or None), app.state
        return dict(ok=True, key=scope.key, title=scope.title, whole=scope.whole, episodes=len(scope.records),
                    ids=len(scope.ids), packs=sorted(scope.packs),
                    names=sorted(scope.name_keys(state), key=lambda key: (key is not None, key or '')),
                    stores=sorted(scope.store_keys(state)))

    def do_episodes(self, rest):
        library, wanted = self._library(), rest.strip().lower()
        saved = getattr(self.app, 'saved', None) or set()
        rows = []
        for record in library.episodes:
            titles = record.get('titles') or ['']
            if wanted and not record['id'].startswith(wanted) and not any(wanted in (t or '').lower() for t in titles):
                continue
            rows.append(dict(id=record['id'][:12], title=titles[0], pack=record.get('pack_id'),
                             episode=record.get('episode_id'), revision=record.get('revision'),
                             category=record.get('category'), builtin=bool(record.get('builtin')) or 'file' not in record,
                             saved=record['id'] in saved))
        return dict(ok=True, count=len(rows), episodes=rows)

    def do_trophies(self, rest):
        """C4: the library's best-score trophies (each earned one's id and title, a bundle's earned chapters), how many
        episodes can earn one, the Show Trophies and Bonus Scenes settings, and in a story what this play has earned so
        far, whether a bonus the setting opened is playing, and its bonus tests in the running script."""
        library, state, wanted = self._library(), self.app.state, rest.strip().lower()
        titles = {r['id']: (r.get('titles') or [''])[0] for r in library.episodes}
        names = {r['id']: r.get('name') for r in library.episodes}
        earned = sorted(getattr(self.app, 'trophies', ()) or ())
        chapters = getattr(state, 'chapter_trophies', {}) or {}
        out = dict(ok=True, show_trophies=getattr(state, 'show_trophies', None),
                   bonus_scenes=getattr(state, 'bonus_scenes', None),
                   eligible=len(self.app.trophy_eligible()) if hasattr(self.app, 'trophy_eligible') else None,
                   earned=[dict(id=i[:12], title=titles.get(i, '')) for i in earned
                           if not wanted or i.startswith(wanted) or wanted in titles.get(i, '').lower()],
                   chapters={i[:12]: sorted(s) for i, s in chapters.items()
                             if not wanted or i.startswith(wanted) or wanted in titles.get(i, '').lower()})
        game = self.game
        if game is not None:
            session = game.session
            record = getattr(session.resources, 'record', None) or {}
            from .score_lines import gates_for
            from .episode_split import table_name
            out['story'] = dict(episode=titles.get(record.get('id'), ''), name=names.get(record.get('id')),
                                scene=session.scene, earned=sorted(session.trophies),
                                bonus_forced=bool(session.bonus_forced), bonus_scenes=session.bonus_scenes,
                                gates=sorted((gates_for(table_name(record), session.scene, program=session.vm.program) or {}).items()))
        return out

    def _end_badly(self, words):
        """`poke crash`: the process dies as on a bug in a library. `poke freeze [SECONDS]`: the app stands still, Python and all,
        for good or that long. Both a moment later, so the answer gets out. For the report its next start offers (crash_watch.py)."""
        import ctypes
        seconds = float(words[1]) if len(words) > 1 else 24 * 3600

        def crash(_elapsed):
            import faulthandler
            faulthandler._sigsegv()             # (on Windows a bad read through ctypes is only an OSError)

        def freeze(_elapsed):
            self.app.tick = tick
            # (a call that keeps Python's lock, as one stuck in a library does)
            if hasattr(ctypes, 'WinDLL'):
                ctypes.PyDLL('kernel32').Sleep(int(seconds * 1000))
            else:
                ctypes.PyDLL(None).usleep(int(min(seconds, 2000) * 1_000_000))
        tick, started = self.app.tick, time.monotonic()

        def soon(elapsed):
            tick(elapsed)
            if time.monotonic() - started > 0.5:
                (crash if words[0] == 'crash' else freeze)(elapsed)
        self.app.tick = soon
        return dict(ok=True)

    def do_poke(self, rest):
        """`poke number KEY VALUE [CHARACTER]` sets a story's number (service 44's store: SHS/CoD's score is key 2000,
        a fifth of the points), `poke word ADDRESS VALUE` a script data word ('07/'08's story counters); `poke number
        KEY` / `poke word ADDRESS` read one. For testing a score's ending without playing for it."""
        if rest.split()[:1] in (['crash'], ['freeze']):
            return self._end_badly(rest.split())
        game = self.game
        if game is None:
            return dict(ok=False, error='no story is open')
        words = rest.split()
        if words[:1] == ['stop']:
            # (2026-12-28) The story's next step fails, as a bug of the app's would: for "Playback paused" and its report.
            session = game.session

            def fail(*_args, **_named):
                del session.tick
                raise RuntimeError('stopped for a test')
            session.tick = fail
            return dict(ok=True)
        if words == ['tutorials']:
            # (2026-12-10) The story's mini-game tutorials as never seen: the word grid's (shown once a session) and SHS
            # '11's Memory and Reflex, so the next one opens with its rules pages.
            engine = game.session.engine
            flags = ('grid_tutorials_seen', 'shs11_tutorial_seen', 'shs11_reflex_tutorial_seen')
            before = {flag: getattr(engine, flag, None) for flag in flags}
            for flag in flags:
                if hasattr(engine, flag):
                    setattr(engine, flag, False)
            return dict(ok=True, before=before)
        if len(words) < 2 or words[0] not in ('number', 'word') or not all(w.lstrip('-').isdigit() for w in words[1:]):
            return dict(ok=False, error='poke number KEY [VALUE [CHARACTER]] | poke word ADDRESS [VALUE]')
        session, values = game.session, [int(w) for w in words[1:]]
        if words[0] == 'number':
            key = session.engine.number_key(values[2] if len(values) > 2 else 0, values[0])
            before = session.engine.numbers.get(key, 0)
            if len(values) > 1:
                session.engine.numbers[key] = values[1]
            return dict(ok=True, before=before, value=session.engine.numbers.get(key, 0))
        before = session.vm.read_word(values[0])
        if len(values) > 1:
            session.vm.write_word(values[0], values[1])
        return dict(ok=True, before=before, value=session.vm.read_word(values[0]))

    def do_addons(self, _):
        library = self._library()
        return dict(ok=True, addons=[dict(name=addon.get('addon'), title=addon.get('title'), revision=addon.get('revision'),
                                          id=addon['id'][:12]) for addon in getattr(library, 'addons', ())])

    @staticmethod
    def _one(records, rest, what):
        """The one record an id prefix (6+) or a title names (exactly, else containing it); a ValueError naming the
        matches otherwise."""
        wanted = rest.strip().lower()
        if not wanted:
            raise ValueError(f'which {what}?')

        def names(record):
            return [(name or '').lower() for name in (record.get('titles') or [record.get('title')]) + [record.get('addon')]]
        found = [r for r in records if len(wanted) >= 6 and r['id'].startswith(wanted)]
        found = found or [r for r in records if wanted in names(r)]
        found = found or [r for r in records if any(wanted in name for name in names(r))]
        if len(found) != 1:
            listed = [f"{r['id'][:12]} {(r.get('titles') or [r.get('title')])[0]}" for r in found[:10]]
            raise ValueError(f'{len(found)} {what}s match {rest!r}' + (f': {listed} (use an id)' if found else ''))
        return found[0]

    def _data_job(self, title, work, done):
        """A job: Data Management's background work (app.start_data_job), until its result is back on the app's thread
        and `done(result)` has made the reply."""
        end = time.perf_counter() + 600
        while self.app.busy and time.perf_counter() < end:
            yield
        box = []
        self.app.start_data_job(title, work, lambda result: box.append(done(result)))
        end = time.perf_counter() + 600
        while not box and time.perf_counter() < end:
            yield
        return box[0] if box else dict(ok=False, error=f'{title}: not done in 600 s')

    def do_delete(self, rest):
        """Delete Episodes for one episode (its saves, screenshots, previews, Decision Tree), as Data Management's list
        does. Not one being played: a story on screen is refused; one kept for Resume behind the menu is let go first."""
        library = self._library()
        record = self._one(library.episodes, rest, 'episode')
        if record.get('builtin') or 'file' not in record:
            return dict(ok=False, error='a built-in episode is extracted again: not deleted')
        held = self.app.game
        if held is not None and held.session.resources.record['id'] == record['id']:
            if self.app.screen == 'game':
                return dict(ok=False, error='that episode is open: leave it first (`menu`)')
            self.app.game = None                            # (held for Resume: its saves go with it)

        def done(result):
            self.app.refresh_saves()
            self.app.picker = None
            return dict(ok=True, deleted=record['id'][:12], title=(record.get('titles') or [''])[0], notice=list(result))
        result = yield from self._data_job('Deleting episodes',
                                           lambda lib: self.app.delete_episodes(lib, [record['id']]), done)
        return result

    def do_delete_addon(self, rest):
        """Delete for one add-on, as Data Management's Add-Ons page does (the episodes that need it say so until it's
        imported again)."""
        library = self._library()
        addon = self._one(getattr(library, 'listed_addons', getattr(library, 'addons', [])), rest, 'add-on')

        def done(count):
            self.app.addon_deleted()
            return dict(ok=bool(count), deleted=addon['id'][:12], name=addon.get('addon'), title=addon.get('title'))
        result = yield from self._data_job('Deleting add-on', lambda lib: lib.remove_addons([addon['id']]), done)
        return result

    def do_profile(self, rest):
        import cProfile
        import pstats
        channel = self.channel
        if rest == 'on':
            if channel.profiler is None:
                channel.profiler = cProfile.Profile()
                channel.profiler.enable()                   # (this is the app's thread: poll runs on it)
            return dict(ok=True)
        if channel.profiler is None:
            return dict(ok=False, error='profile is off')
        only = rest.partition(' ')[2].strip()              # `profile off WORD`: only calls whose file or name has WORD
        channel.profiler.disable()
        stats, channel.profiler = pstats.Stats(channel.profiler), None
        if only.startswith('save '):
            # `profile off save NAME`: the whole profile as NAME.prof beside the shots (pstats' own file), for `get` and
            # a computer's pstats: every caller and callee, not only the costliest rows
            path = channel.directory / f'{_file_name(only.split()[1])}.prof'
            path.parent.mkdir(parents=True, exist_ok=True)
            stats.dump_stats(str(path))
            return dict(ok=True, path=str(path), get=f'{path.parent.name}/{path.name}')
        if only.startswith('callers '):
            # `profile off callers NAME`: who calls the functions named NAME (e.g. fill, blit, or a part of a built-in's
            # name: openssl_sha256), costliest first
            name = only.split()[1]
            out = []
            for func, row in stats.stats.items():
                if func[2] == name or func[2].endswith(f"'{name}' of 'pygame.surface.Surface' objects>") \
                        or func[2].endswith(f' {name}>') or (func[2].startswith('<built-in') and name in func[2]):
                    for caller, (_, calls, own, _total) in sorted(row[4].items(), key=lambda c: -c[1][2])[:20]:
                        out.append(dict(callee=func[2][:60], call=f'{Path(caller[0]).name}:{caller[1]} {caller[2]}',
                                        calls=calls, own_ms=round(own * 1000, 1)))
            return dict(ok=True, callers=out)

        def top(key, count=15):
            rows = [item for item in stats.stats.items() if not only or any(only in str(part) for part in item[0])]
            rows = sorted(rows, key=lambda item: item[1][key], reverse=True)[:count]
            return [dict(call=f'{Path(name[0]).name}:{name[1]} {name[2]}', calls=row[1], own_ms=round(row[2] * 1000, 1),
                         total_ms=round(row[3] * 1000, 1)) for name, row in rows]
        return dict(ok=True, own=top(2), total=top(3))

    def do_shot(self, rest):
        words = rest.split()
        inline = 'inline' in words[1:]
        name = _file_name(words[0] if words else 'shot')
        path = self.channel.directory / f'{name}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        window = self._window_picture()
        pygame.image.save(window, str(path))
        out = dict(ok=True, path=str(path), size=list(window.get_size()))
        if inline:
            out['png'] = base64.b64encode(path.read_bytes()).decode('ascii')
        return out

    def _window_picture(self):
        """The window as a surface: the host's own picture of it where it draws natively (iOS: `snapshot`), else the
        display surface."""
        snapshot = getattr(self.app, 'host_snapshot', None)
        picture = snapshot() if snapshot is not None else None
        return picture if picture is not None else pygame.display.get_surface()

    def do_log(self, rest):
        count = int(rest) if rest.strip().isdigit() else 50
        return dict(ok=True, lines=list(self.channel.log)[-count:])

    # -- pointer ------------------------------------------------------------------------------------------------------

    def _pointer(self, kind, pos, **extra):
        self.app.handle_event(pygame.event.Event(kind, pos=(round(pos[0]), round(pos[1])), **extra))

    def do_tap(self, rest):
        x, y = (float(v) for v in rest.split()[:2])
        self._pointer(pygame.MOUSEBUTTONDOWN, (x, y), button=1)
        yield
        self._pointer(pygame.MOUSEBUTTONUP, (x, y), button=1)
        result = yield from self._settled(0.3)
        return result

    def do_drag(self, rest):
        values = [float(v) for v in rest.split()]
        (x1, y1, x2, y2), ms = values[:4], (values[4] if len(values) > 4 else 300.)
        self._pointer(pygame.MOUSEBUTTONDOWN, (x1, y1), button=1)
        began = time.perf_counter()
        last = (x1, y1)
        while True:
            yield
            k = min(1., (time.perf_counter() - began) * 1000 / max(1., ms))
            here = (x1 + (x2 - x1) * k, y1 + (y2 - y1) * k)
            self._pointer(pygame.MOUSEMOTION, here, rel=(round(here[0] - last[0]), round(here[1] - last[1])),
                          buttons=(1, 0, 0))
            last = here
            if k >= 1:
                break
        self._pointer(pygame.MOUSEBUTTONUP, (x2, y2), button=1)
        result = yield from self._settled(0.3)
        return result

    # -- the mini-games (owner, 2026-11-21) ---------------------------------------------------------------------------
    # `state`'s `minigame` says what's open and what it waits for (minigame_report.describe); `play` gives it a player's
    # input. The translated mini-games take the calls the desktop's own handlers make for a tap or key; Claire Hart's rounds
    # take real taps, at the place the round draws what's tapped, so its hit-testing, panning and buttons are exercised.

    def do_play(self, rest):
        """`play press [N]` (the go-ahead or the game's button; a cell 0-8 for SHS '11's games; a key code on New Rules'
        arena, a row on its menu; football's tap, or a play 0-8; the word game's option N); `play cells A B C` (the word
        grid: a drag through those cells; `play press` a tap off its board); the HSS bubble game: `play press`, `play no`,
        `play drop [ID]`; Claire Hart's rounds: `play find NAME|SLOT`, `play miss`, `play hint`,
        `play powerup focus|locator|clairvoyance|time_warp`, `play pick SLOT` (the Psychic Locator), `play continue`; the
        X360 jewel puzzle: `play drag I J I2 J2` (a finger down on row I column J, moved to I2 J2 and lifted, 1-8)."""
        game = self._need_game()
        words = rest.split(None, 1)
        if not words:
            return dict(ok=False, error='play what? (press, find, miss, hint, powerup, pick, continue)')
        verb, arg = words[0], words[1].strip() if len(words) > 1 else ''
        session = game.session
        action = session.pending
        name = action.name if action is not None else None
        if game.host_prompt is not None:
            return dict(ok=False, error='a skip prompt is up: answer it first (`answer N`, Play to play)')
        if name == 'claire_round':
            return self._claire_play(verb, arg)
        if name == 'hss_bubbles':
            return self._bubbles_play(verb, arg)
        if name == 'x360_puzzle' and verb == 'drag':
            return self._puzzle_drag(session, arg)
        if name == 'word_grid' and verb == 'word':
            return self._grid_word(session, arg)
        if name == 'shs11_memory' and verb in ('next', 'wrong'):
            # (2026-12-10, profiling) The next right box of the word ('11's `order`), or a box that isn't one of its letters.
            live = session.engine.shs11_memory
            if live is None or not live.order or live.next_letter >= len(live.order):
                return dict(ok=False, error='no letter to find yet (the deal, or between words)')
            if verb == 'next':
                value = live.order[live.next_letter]
            else:
                value = next((i for i in range(len(live.cells)) if i not in live.order), None)
                if value is None:
                    return dict(ok=False, error='every box holds a letter of the word')
            return self._act(lambda: game._attempt(lambda: session.answer(value)))
        if name == 'word_game' and verb in ('right', 'wrong'):
            # (2026-12-10, profiling) An option that is one of its right words (`good`), or one that isn't.
            live = session.engine.word_game
            pick = next((i for i, word in enumerate(live.options if live is not None else [])
                         if (word in live.good) == (verb == 'right')), None)
            if pick is None:
                return dict(ok=False, error=f'no {verb} option showing')
            return self._act(lambda: game.command(('choose', pick)))
        if name == 'word_grid' and verb in ('press', 'cells'):
            # (v1.1.1 check, 2026-11-22) The word grid: a drag through cells (`play cells 0 1 2`, down on the first,
            # through the rest, up on the last), or `play press`, a tap off the board (its rules pages, its results).
            cells = [int(c) for c in arg.split()] if verb == 'cells' else []
            if verb == 'cells' and not cells:
                return dict(ok=False, error='play cells A B C... (the board\'s cells, 0 first, row by row)')
            def drag():
                if not cells:
                    session.grid_pointer('down', None)
                    session.grid_pointer('up', None)
                    return
                session.grid_pointer('down', cells[0])
                for cell in cells[1:]:
                    session.grid_pointer('move', cell)
                session.grid_pointer('up', cells[-1])
            return self._act(lambda: game._attempt(drag))
        if verb != 'press':
            return dict(ok=False, error=f'{verb} is for Claire Hart rounds; this is {name}')
        from .minigame_report import CELL_GAMES, PRESS_GAMES
        value = int(arg) if arg.lstrip('-').isdigit() else None
        if name == 'arena_frame':
            if value is None:
                return dict(ok=False, error='the arena takes a key code (-5 OK, -1 to -4 the joystick, 48-57 the number keys)')
            return self._act(lambda: game.command(('arena_key', value)))
        if name in ('arena_menu', 'arena_info'):
            return self._act(lambda: game.command(('arena_answer', value if value is not None else 0)))
        if name in CELL_GAMES:
            if value is not None and not 0 <= value < 9:
                return dict(ok=False, error='a cell is 0-8 (none for an OK)')
            return self._act(lambda: game._attempt(lambda: session.answer(value)))
        if name in PRESS_GAMES:
            return self._act(lambda: game._attempt(lambda: session.answer(None)))
        if name == 'football':
            # (v1.1.1 check, 2026-11-22) A tap goes on from a rules page; a play is one of the nine targets (0-8), as a
            # tap on it or keys 1-9.
            if value is not None and not 0 <= value < 9:
                return dict(ok=False, error='a play is 0-8 (none for a tap)')
            return self._act(lambda: game._attempt(lambda: session.answer(value)))
        if name == 'word_game':
            # The word game's options by number (0 first), as a tap on a row or keys 1-9.
            options = session.engine.word_game.options if session.engine.word_game is not None else []
            if value is None or not 0 <= value < len(options):
                return dict(ok=False, error=f'the word game takes an option, 0 to {len(options) - 1}')
            return self._act(lambda: game.command(('choose', value)))
        return dict(ok=False, error=f'no mini-game is open ({name})')

    GRID_STEP = 0.07            # s a finger takes from one of the word grid's cells to the next (`play word`)

    def _grid_word(self, session, arg):
        """The word grid's finger (2026-12-10, for profiling its matches): `play word` finds one of the puzzle's words on
        the board from a cell it may start from (`find_path`, the game's own search) and drags through it a cell every
        GRID_STEP, as the desktop's pointer does (down, a move a cell, up), so the selection, the breaking tiles and the
        score fly as in play; `play word WORD` that word; `play word miss` two neighbouring cells that start no word."""
        live = session.engine.word_grid
        if live is None or not live.input_enabled:
            return dict(ok=False, error='the grid is not taking cells now (its rules, a deal or its results)')
        board, width = live.board, live.problem.width
        if live.tutorial and live.problem.tap_to_advance:
            return dict(ok=False, error='a tutorial page that a tap moves on from: play press')
        if arg == 'miss':
            words = live.problem.words
            path = None
            for cell in range(len(board)):
                for other in range(len(board)):
                    if (other != cell and max(abs(other % width - cell % width), abs(other // width - cell // width)) == 1
                            and not any(w.startswith(board[cell] + board[other]) for w in words)):
                        path = [cell, other]
                        break
                if path:
                    break
            if path is None:
                return dict(ok=False, error='every pair of neighbours starts a word')
        else:
            words = [arg.lower()] if arg else list(live.problem.words)
            path = next((found for word in words for start in list(live.starts)
                         for found in [live.find_path(start, word)] if found), None)
            if path is None:
                return dict(ok=False, error=f'none of {words[:8]} is on the board from a start still open')
        game = self.game
        serial = getattr(live, 'found_serial', 0)

        def finger():
            game._attempt(lambda: session.grid_pointer('down', path[0]))
            for cell in path[1:]:
                end = time.perf_counter() + self.GRID_STEP
                while time.perf_counter() < end:
                    yield
                game._attempt(lambda cell=cell: session.grid_pointer('move', cell))
            yield
            game._attempt(lambda: session.grid_pointer('up', path[-1]))
            result = yield from self._until(lambda: False, 0.3, quiet=True)
            return dict(result, word=''.join(board[i] for i in path), path=path,
                        found=getattr(live, 'found_serial', 0) > serial)
        return finger()

    def _puzzle_drag(self, session, arg):
        """The jewel puzzle's finger (2026-12-10, for profiling its matches): down on a jewel, over to another cell in its
        row or column, held until the cursor gets there (tick steps it after the finger), then lifted."""
        try:
            i, j, i2, j2 = (int(word) for word in arg.split())
        except ValueError:
            return dict(ok=False, error='play drag takes a row and column, then the row and column to drag to (1-8)')
        from .x360_games import RUNNING
        game = session.engine.x360_puzzle
        if game is None or game.phase != RUNNING:
            return dict(ok=False, error='the puzzle is not running')
        game.grab(i, j)
        game.drag(i2, j2)
        result = yield from self._until(lambda: (game.cursor_i, game.cursor_j) == (game.target or [i2, j2]) or
                                        game.target is None, 2.0, quiet=True)
        game.let_go()
        return dict(result, cursor=[game.cursor_i, game.cursor_j])

    def _bubbles_play(self, verb, arg):
        """High School Story's bubble game: `play press` (yes to a question, the next slide, the goals' OK), `play no`, or
        `play drop [ID]` (a bubble, by default the oldest whose target is open, dragged onto its own target by the
        desktop's pointer, as a finger would: down on it, along, up on the target)."""
        game = self.game
        live = game.session.engine.hss_bubbles
        move = game.session.hss_bubbles_move
        if verb == 'press' or verb == 'no':
            if live.phase in ('ask', 'ready'):
                return (yield from self._act(lambda: game._attempt(lambda: move('answer', verb == 'press'))))
            if live.phase in ('slide', 'goals') and verb == 'press':
                return (yield from self._act(lambda: game._attempt(lambda: move('tap'))))
            return dict(ok=False, error=f'nothing to {verb} in the bubble game now ({live.phase})')
        if verb != 'drop':
            return dict(ok=False, error='the bubble game takes play press, play no or play drop [ID]')
        if live.phase != 'play':
            return dict(ok=False, error=f'no bubbles to drop yet ({live.phase})')
        from exp_runtime.hss_bubbles import PTM
        bubbles = [b for b in live.bubbles if not b.get('gone')]
        if arg:
            bubble = next((b for b in bubbles if str(b['id']) == arg), None)
            if bubble is None:
                return dict(ok=False, error=f'no bubble {arg}')
        else:
            # (the oldest whose target takes it now: one dropped on a target still opening counts as a wrong drop when
            # the target opens with its next word, as HSS's did)
            bubble = next((b for b in bubbles if (live._answer(b['word']) or {}).get('timer', 1) <= 0), None)
            if bubble is None:
                return dict(ok=False, error='no bubble whose target is open' if bubbles else 'no bubble on screen')
        target = live._answer(bubble['word'])
        if target is None:
            return dict(ok=False, error=f"{bubble['word']}'s target isn't out")
        frame, renderer = game.bg_viewport, game.hss_bubbles_renderer
        width, height = renderer.canvas_size()

        def window(x, y):                                   # (the canvas covers the frame: fills_frame)
            px, py = renderer.to_frame(x, y, live)
            return frame.x + px * frame.width / width, frame.y + py * frame.height / height
        start, end = window(bubble['x'] * PTM, bubble['y'] * PTM), window(*live.target_place(target['corner']))
        result = yield from self.do_drag(f'{start[0]} {start[1]} {end[0]} {end[1]} 250')
        return dict(result, word=bubble['word'], target=self._shown_word(target, live))

    @staticmethod
    def _shown_word(target, live):
        pack = live.pack_of(target)
        return pack['word'] if pack else None

    def _claire_swap(self, arg):
        """`play round SCENE [| OBJECT | OBJECT...]` (owner, 2026-11-30: the g54's check of the smallest round names): the
        open round swapped for a fresh one on SCENE of the same rounds add-on, with each named OBJECT listed (as a
        story's own objects are), under the same Round Style; or `play round KEY`, the round a story's KEY opens. The story
        is untouched: the round's end goes on as the round it replaced would have."""
        import json
        from exp_runtime.claire_round_style import RoundData, open_round
        from exp_runtime.shadows_rounds import ORDINARY
        game = self.game
        engine = game.session.engine
        if arg.strip().isdigit():
            # `play round KEY` (H8c, 2026-12-02): the round a story's key opens, as the story would open it (an add-on's
            # rules and all), for a check of a round its branches may not reach
            data = engine.claire_round_source(int(arg)) if engine.claire_round_source is not None else None
            if data is None:
                return dict(ok=False, error=f'no rounds add-on has round {arg.strip()}')
            names, scene = data.names, data.scene
        else:
            scene_name, *wanted = [part.strip() for part in arg.split('|')]
            addon = getattr(engine.claire_round, 'source', None) or 'chcrounds'
            raw = game.session.resources.library.addon_resource(addon, 26000)
            if raw is None:
                return dict(ok=False, error=f'the {addon} add-on has no round spec')
            scenes = json.loads(raw)['scenes']
            scene = next((name for name in scenes if name.lower() == scene_name.lower()), None)
            if scene is None:
                return dict(ok=False, error=f'no scene {scene_name!r} in {addon} ({len(scenes)} scenes)')
            entry = scenes[scene]
            names = [o[0] for o in entry['objects']]
            story = []
            for want in wanted:
                index = next((i for i, name in enumerate(names) if name.lower() == want.lower()), None)
                if index is None:
                    return dict(ok=False, error=f'no object {want!r} in {scene}')
                story.append(index)
            kinds = [o[1] if len(o) == 5 else ORDINARY for o in entry['objects']]
            # (its plate: the scene's name with spaces, as Classic's font has no '_')
            data = RoundData(addon, scene, names, story, scene.replace('_', ' '), kinds,
                             {int(w): list(parts) for w, parts in entry.get('parts', {}).items()})
        style = engine.claire_round_style
        if (style == 'shadows' and not engine.claire2_rounds_ready) or (style == 'classic' and not engine.claire_rounds_ready):
            style = 'own'
        engine.claire_round = open_round(data, engine.random, engine.claire_powerups, style, engine.unlimited_hints)
        for renderer in (getattr(game, 'classic_round_renderer', None), getattr(game, 'shadows_round_renderer', None)):
            if renderer is not None and hasattr(renderer, 'drop_images'):
                renderer.drop_images()
        result = yield from self._settled(1.0)
        listed = [names[o] for o in engine.claire_round.slots if o >= 0]
        return dict(result, scene=scene, listed=listed)

    def _claire_window(self, x, y):
        """A point on the round's canvas, in window pixels (desktop._claire_point's inverse)."""
        game = self.game
        frame = game.bg_viewport
        width, height = game.claire_round_renderer.canvas.get_size()
        return frame.x + x * frame.width / width, frame.y + y * frame.height / height

    def _claire_tap(self, x, y):
        """A real tap at canvas (x, y): press and release a frame apart, then the state."""
        point = self._claire_window(x, y)
        self._pointer(pygame.MOUSEBUTTONDOWN, point, button=1)
        yield
        self._pointer(pygame.MOUSEBUTTONUP, point, button=1)
        result = yield from self._settled(0.3)
        return dict(result, tapped=[round(point[0]), round(point[1])])

    def _claire_spot(self, renderer, game, obj):
        """Canvas (x, y) of an opaque pixel of `obj` where it is the first listed, unfound object a tap hits (the round's
        own rule), nearest its middle; the view centred on it first when that pixel is off the play area. None if no
        such pixel."""
        from .claire_rounds import pixel_hit
        normal = renderer.objects(game)[obj][0]
        number, w, h, left, top = normal
        sprite = renderer.sprite(game, number)
        step = max(1, min(w, h) // 12)
        # The object's own opaque pixels first, then those the hit test's 9 x 9 window still reaches: a point at that
        # window's edge (the g54, 2026-11-25: a necklace's beads) can round to a window pixel just outside it.
        points = sorted(((px, py) for py in range(0, h, step) for px in range(0, w, step)
                         if pixel_hit(lambda ax, ay: sprite.get_at((ax, ay))[3], w, h, px, py)),
                        key=lambda p: (sprite.get_at(p)[3] < 128, (p[0] - w / 2) ** 2 + (p[1] - h / 2) ** 2))
        wanted = [o for o in game.listed if o not in game.found] + [obj]     # (the sequel's parts and Gold Key too)
        top_bar, bar_top = renderer.top_bar_bottom(), renderer.bar_top()
        for recentred in (False, True):
            if recentred:
                renderer.view.centre_on(left + w / 2, top + h / 2)    # (as the hint's marker brings an object into view)
            for px, py in points:
                place = getattr(renderer, 'to_canvas', None)         # (the sequel's: a close-up's objects in it)
                x, y = place(game, obj, left + px, top + py) if place else renderer.view.to_canvas(left + px, top + py)
                # Judged where the tap will land: the window pixel it rounds to, read back as the round reads a tap
                # (_claire_window, then Desktop._claire_point). An object showing only a sliver at the frame's edge gave
                # a spot whose pixel fell just off the canvas, a miss every time (the g54, 2026-11-29: User Test's Beaker in a
                # 20:9 frame); such a spot fails here and the view is centred on the object instead.
                wx, wy = self._claire_window(x, y)
                x, y = self.game._claire_point((round(wx), round(wy)))
                if not (0 <= x < renderer.canvas.get_width() and top_bar + 4 <= y < bar_top - 24):
                    continue
                if renderer.hit(game, x, y) != ('scene', renderer.objects_at(game, x, y)):
                    continue
                hits = [o for o in renderer.objects_at(game, x, y) if o in wanted]
                if hits and hits[0] == obj:
                    return x, y
        return None

    def _claire_play(self, verb, arg):
        game = self.game
        if not game._claire_ready():
            return dict(ok=False, error='the round is not ready to play (opening, paused or a window over it)')
        if verb == 'round':
            return self._claire_swap(arg)
        renderer, round_ = game.claire_round_renderer, game.session.engine.claire_round
        if renderer is getattr(game, 'shadows_round_renderer', None):
            return self._shadows_play(game, renderer, round_, verb, arg)
        if getattr(renderer, 'tutorial', None) is not None and verb not in ('next', 'help'):
            return dict(ok=False, error='How To Play is showing: `play next` turns its pages')
        if verb == 'next':                      # (How To Play, V120_PLAN.md I2)
            if getattr(renderer, 'tutorial', None) is None:
                return dict(ok=False, error='How To Play is not showing: `play help`')
            return self._claire_tap(renderer.canvas.get_width() / 2, renderer.canvas.get_height() / 2)
        if verb == 'help':
            return self._claire_tap(*renderer.help_rect().center)
        if verb == 'continue':
            if not round_.over:
                return dict(ok=False, error='the round is still being played')
            button = renderer.summary_rects()[2]
            return self._claire_tap(*button.center)
        if round_.over:
            return dict(ok=False, error='the round is over: `play continue`')
        if verb == 'find':
            listed = [(slot, o) for slot, o in enumerate(round_.slots) if o >= 0 and o not in round_.found]
            if arg.isdigit():
                match = [o for slot, o in listed if slot == int(arg)]
            else:
                match = [o for _, o in listed if round_.names[o].lower() == arg.lower()]
            if not match:
                names = [round_.names[o] for _, o in listed]
                return dict(ok=False, error=f'{arg!r} is not listed to find; listed: {names}')
            spot = self._claire_spot(renderer, round_, match[0])
            if spot is None:
                return dict(ok=False, error=f'no spot on {round_.names[match[0]]} a tap reaches first')
            return self._claire_tap(*spot)
        if verb == 'miss':
            # The emptiest point of the play area: where no object's sprite is under the tap.
            width = renderer.canvas.get_width()
            for y in range(round(renderer.top_bar_bottom() + 10), round(renderer.bar_top() - 10), 23):
                for x in range(10, width - 10, 37):
                    if renderer.hit(round_, x, y) == ('scene', []):
                        return self._claire_tap(x, y)
            return dict(ok=False, error='no empty spot in view')
        if verb == 'hint':
            return self._claire_tap(*renderer.orb_rect().center)
        if verb == 'powerup':
            rects = renderer.segment_rects()
            if arg not in rects:
                return dict(ok=False, error=f'a power-up is one of {sorted(rects)}')
            return self._claire_tap(*rects[arg].center)
        if verb == 'pick':
            if not arg.isdigit() or not 0 <= int(arg) < len(round_.slots):
                return dict(ok=False, error=f'a slot is 0-{len(round_.slots) - 1}')
            return self._claire_tap(*renderer.label_rect(int(arg)).center)
        return dict(ok=False, error=f'a round takes find, miss, hint, powerup, pick, help, next or continue, not {verb!r}')

    def _shadows_play(self, game, renderer, round_, verb, arg):
        """A round under Secret in the Shadows' rules: find NAME|SLOT (a close-up object needs `open` first; a multi-part
        object taps its next part), key (the Gold Key), miss, sensor, powerup hint|time_warp|clairvoyance, open / close (the
        close-up), help / next (How To Play and its pages), continue."""
        from . import shadows_rounds as sr
        if renderer.tutorial is not None and verb not in ('next', 'help'):
            return dict(ok=False, error='How To Play is showing: `play next` turns its pages')
        if verb == 'next':
            if renderer.tutorial is None:
                return dict(ok=False, error='How To Play is not showing: `play help`')
            return self._claire_tap(renderer.canvas.get_width() / 2, renderer.canvas.get_height() / 2)
        if verb == 'help':
            return self._claire_tap(*renderer.help_rect().center)
        if verb == 'continue':
            if not round_.over:
                return dict(ok=False, error='the round is still being played')
            def after_cleared():
                yield from self._settled(1.6)          # ("Scene Cleared!" first)
                return (yield from self._claire_tap(*renderer.continue_rect().center))
            return after_cleared()
        if round_.over:
            return dict(ok=False, error='the round is over: `play continue`')
        if verb in ('find', 'key'):
            if verb == 'key':
                if round_.key == sr.NO_OBJECT or round_.key_found_ms >= 0:
                    return dict(ok=False, error='no Gold Key to find')
                target = round_.key
            else:
                listed = [(slot, o) for slot, o in enumerate(round_.slots) if o >= 0 and o not in round_.found]
                match = ([o for slot, o in listed if slot == int(arg)] if arg.isdigit()
                         else [o for _, o in listed if round_.names[o].lower() == arg.lower()])
                if not match:
                    return dict(ok=False, error=f'{arg!r} is not listed to find; listed: {[round_.names[o] for _, o in listed]}')
                target = match[0]
                if round_.kinds[target] == sr.WHOLE:        # (a counted object's: a part not yet gathered)
                    got = set(round_.collecting) | set(round_.gathered.get(target, ()))
                    target = next(p for p in round_.parts[target] if p not in got)
                if round_.kinds[target] == sr.CLOSE_UP and not round_.pip_open:
                    return dict(ok=False, error=f'{round_.names[target]} is in the close-up: `play open` first')
            spot = self._claire_spot(renderer, round_, target)
            if spot is None:
                return dict(ok=False, error=f'no spot on {round_.names[target]} a tap reaches first')
            return self._claire_tap(*spot)
        if verb == 'miss':
            width = renderer.canvas.get_width()
            for y in range(round(renderer.top_bar_bottom() + 10), round(renderer.bar_top() - 10), 23):
                for x in range(10, width - 10, 37):
                    if renderer.hit(round_, x, y) == ('scene', []):
                        return self._claire_tap(x, y)
            return dict(ok=False, error='no empty spot in view')
        if verb == 'sensor':
            return self._claire_tap(*renderer.sensor_rect().center)
        if verb == 'powerup':
            rects = {sr.HINT: renderer.hint_rect(round_), sr.CLAIRVOYANCE: renderer.small_rect((359.3, 28)),
                     sr.TIME_WARP: renderer.stopwatch_rect()}
            if round_.hint_only:                    # (an add-on's hint-only power-ups: the Hint alone)
                rects = {sr.HINT: rects[sr.HINT]}
            if arg not in rects:
                return dict(ok=False, error=f'a power-up is one of {sorted(rects)}')
            return self._claire_tap(*rects[arg].center)
        if verb == 'open':
            close_up = renderer.close_up(round_)
            if close_up is None or round_.pip_open:
                return dict(ok=False, error='no closed close-up in this scene')
            number, w, h, left, top = close_up['cutout']
            renderer.view.centre_on(left + w / 2, top + h / 2)
            # The hotspot's own opaque pixels nearest its middle first (a point at the hit test's edge can round to a
            # window pixel just outside it: the g54, 2026-11-25, a chair's edge over the desk drawer)
            sprite = renderer.sprite(round_, number)
            step_x, step_y = max(1, w // 16), max(1, h // 16)
            points = sorted(((dx, dy) for dy in range(0, h, step_y) for dx in range(0, w, step_x)),
                            key=lambda p: (sprite.get_at(p)[3] < 128, (p[0] - w / 2) ** 2 + (p[1] - h / 2) ** 2))
            for dx, dy in points:
                x, y = renderer.view.to_canvas(left + dx, top + dy)
                if renderer.hit(round_, x, y) == ('open_pip',):
                    return self._claire_tap(x, y)
            return dict(ok=False, error='no spot on the close-up a tap reaches')
        if verb == 'close':
            if not round_.pip_open:
                return dict(ok=False, error='the close-up is not open')
            return self._claire_tap(*renderer.close_rect(round_).center)
        return dict(ok=False, error='a sequel round takes find, key, miss, sensor, powerup, open, close, help, next or '
                                    f'continue, not {verb!r}')

    # -- the app's data folder ----------------------------------------------------------------------------------------

    def _data_path(self, rest):
        """A path within the app's data folder (no way out of it)."""
        from .launcher import user_data_directory
        base = user_data_directory().resolve()
        path = (base / rest.strip().lstrip('/\\')).resolve() if rest.strip() else base
        if path != base and base not in path.parents:
            raise ValueError('outside the app\'s data folder')
        return path

    def do_files(self, rest):
        path = self._data_path(rest)
        if not path.is_dir():
            return dict(ok=False, error=f'not a folder: {rest}')
        entries = [dict(name=entry.name, folder=entry.is_dir(), size=None if entry.is_dir() else entry.stat().st_size)
                   for entry in sorted(path.iterdir(), key=lambda entry: entry.name.lower())]
        return dict(ok=True, path=str(path), entries=entries)

    def do_get(self, rest):
        path = self._data_path(rest)
        if not path.is_file():
            return dict(ok=False, error=f'no file: {rest}')
        if path.stat().st_size > MAX_FILE_BYTES:
            return dict(ok=False, error='too large')
        return dict(ok=True, path=str(path), data=base64.b64encode(path.read_bytes()).decode('ascii'))

    def do_put(self, rest):
        name, _, data = rest.partition(' ')
        path = self._data_path(name)
        if not name or path.is_dir():
            return dict(ok=False, error=f'a file to write, not a folder: {name!r}')
        payload = base64.b64decode(data.strip(), validate=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + '.part')
        part.write_bytes(payload)
        part.replace(path)
        return dict(ok=True, path=str(path), size=len(payload))

    def do_controllers(self, _):
        """`controllers`: what SDL sees (each joystick, and whether it is a game controller), the app's controllers
        (gamepad.Gamepads: connected pads, the confirm button, buttons held) and the last key presses it handed on."""
        from . import graphics
        pads = graphics.gamepads()
        sdl = dict(ok=False)
        try:
            import pygame as real
            from .gamepad import controller_module
            controller = controller_module()
            real.joystick.init()
            count = real.joystick.get_count()
            sdl = dict(ok=True, module=controller.__name__.rsplit('.', 1)[-1],
                       joysticks=[dict(index=i, name=real.joystick.Joystick(i).get_name(),
                                       controller=bool(controller.is_controller(i))) for i in range(count)])
        except Exception as error:                  # (no SDL controller support in this build)
            sdl = dict(ok=False, error=repr(error))
        mine = None
        if pads is not None:
            mine = dict(connected=pads.connected, confirm=pads.confirm,
                        pads=[pad.name for pad in pads.pads.values()],
                        down=sorted(button for _, button in pads.down), steering=pads.steering(),
                        triggers=sorted(trigger for _, trigger in pads.triggers),
                        recent=[list(press) for press in pads.recent])
        return dict(ok=True, sdl=sdl, gamepads=mine, input_kind=graphics.input_kind())

    def do_quit(self, _):
        self.app.quit_requested = True
        return dict(ok=True)

    # -- helpers ------------------------------------------------------------------------------------------------------

    def _settled(self, seconds=0.5):
        """Let the app run `seconds` (a fade, a transition), then reply with the state."""
        return self._until(lambda: False, seconds, quiet=True)

    def _until(self, done, seconds, step=None, every=0.0, quiet=False):
        """A job: a frame at a time until `done()` or `seconds` pass (calling `step()` at most every `every` s), then the
        state."""
        if not 0 <= seconds <= LONGEST_WAIT_S:              # (`nan` too: it never passed, and held the channel; TC-6)
            raise ValueError(f'a time from 0 to {LONGEST_WAIT_S} seconds')
        end, last_step = time.perf_counter() + seconds, 0.0
        while True:
            if done():
                return dict(self.do_state(), reached=True)
            now = time.perf_counter()
            if now >= end:
                return dict(self.do_state(), reached=quiet)
            if step is not None and now - last_step >= every:
                last_step = now
                step()
            yield
