"""Serial JSON bridge between UIKit and the shared application/presentation.

Swift owns device services only. Imports, menus, hit testing, clocks, game
sessions, layout and saves all run through the desktop application's code.
"""
import json
import logging
import os
from concurrent.futures import Future
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace

from ..launcher import APP_NAME, install_dev_modules
from ..safety import install_log

# With the test channel's hidden settings key, the data folder's dev-modules load first (test_channel.py): before the
# drawing backend, so it can be one of them (this module itself is the only one that can't).
install_dev_modules()

from .drawing import Backend, FrameEncoder  # noqa: E402 -- after dev-modules

_host = None
_verifying = False


def device_name(machine=None):
    """This device's name for Sync Devices: its kind ("iPad", "iPhone"). iOS gives an app the owner's own name for the
    device only with an entitlement, and the socket's host name is "localhost" (iPad, 2026-11-19)."""
    if machine is None:             # 'iPad11,1', 'iPhone14,2' (no os.uname where the tests build the Host on Windows)
        machine = os.uname().machine if hasattr(os, 'uname') else ''
    for kind in ('iPad', 'iPhone', 'iPod'):
        if machine.startswith(kind):
            return kind
    return 'iOS device'


def hd_scale_for(view_size):
    """The HD menus' layer scale for a view of `view_size` pixels (either way up): 2 when the HD frame is shown at
    more than 1.25 times its 768 x 1024 points, else 1."""
    if not view_size:
        return 1
    width, height = view_size
    fit = max(min(width / 768, height / 1024), min(height / 768, width / 1024))
    return 2 if fit > 1.25 else 1


class Host:
    def __init__(self, directory, *, backend=None, library_root=None, check_updates=True, view_size=None):
        from .. import graphics
        if backend is None:
            import exp_platform
            def font(request):
                return json.loads(exp_platform.font(json.dumps(request)))
            backend = Backend(font, Path(__file__).resolve().parents[3] / 'kiwi.png')
        self.backend = backend
        graphics.install(backend)
        # The HD menus at the window's own scale (hd_scale), set before they are imported: the window is the view's
        # pixel size (Swift's first frame sends it), so 2x on a Retina iPad (1536 x 2048) or a phone, where the 768 x
        # 1024 point frame is shown at well over its size; 1x where it is not (the self-test's small window). At 1x
        # the owner's iPad looked soft: SHS HD drew it all at the screen's resolution.
        os.environ.setdefault('SHSHD_HD_SCALE', '2' if hd_scale_for(view_size) == 2 else '1')
        # Import after installing the backend: pygame is not bundled on iOS.
        from ..application import Application
        from .. import momentum
        momentum.ENABLED = True                     # flicked lists, the wall and the tree glide on (as Android)
        # The episode picker's tiles load behind the scene with the placeholder meanwhile, as on Android (which draws
        # its menus at 1x and so had it from desktop_episode_picker's own test): at 2x the iPad decoded each tile on
        # the drawing thread, and the picker held 17-28 fps while it filled (iPad, 2026-11-19).
        from .. import desktop_episode_picker
        desktop_episode_picker.BACKGROUND_PREVIEWS = True
        graphics.native_controls = []               # the options' switches and sliders are UIKit's (controls)
        graphics.device_name = device_name          # Sync Devices' name for this device (not the socket's "localhost")
        graphics.touch_screen = True                # (Help says "tap": addon_help.fill)
        self.directory = Path(directory)
        # Swift's copies of picked files, which go once their import is done: what is here now was left as the app was
        # closed in the middle of one (audit PLAT-03). Never a player's original.
        shutil.rmtree(self.directory / 'Imports', ignore_errors=True)
        # Backups (Back Up Progress, a sync's "before sync" one) and exported episodes in the app's Documents, which
        # the Files app shows: the default (home's Downloads, else home) is the app's container on iOS, where the app
        # may not write (iPad, 2026-11-19: Sync Devices' backup before it failed, "Operation not permitted").
        Application.USER_FOLDER_ROOT = str(self.directory)
        # (the Files app shows the Documents as the app's own folder; a notice named the container's id, iPad 2026-12-03)
        Application.USER_FOLDER_SHOWN = f'On My {device_name()} / {APP_NAME}'
        install_log(self.directory)
        from ..crash_watch import CrashWatch
        self.crash_watch = CrashWatch(self.directory / APP_NAME)      # (how the app closed last time)
        self.update_future = None
        self.update_request = None
        self.report_future = self.report_request = None
        self.last_view = None                           # (note_view)
        settings = (Path(library_root).parent if library_root is not None else self.directory / APP_NAME) / 'settings.json'
        # can_quit=False: an iOS app cannot quit or update itself, so the update offer only informs (an OK).
        self.app = Application(file_picker=self.pick, library_root=library_root, url_opener=self.open_url,
                               can_quit=False, settings_path=settings, update_fetcher=self.fetch_release,
                               check_updates=check_updates)
        self.app.crash_watch = self.crash_watch
        self.app.copy_out, self.export = self.give_copy, None
        self.app.data_folder, self.app.report_transport = self.directory, self.post_report
        self.encoder = FrameEncoder()
        self.picker = None
        self.url = None
        self.staging = []
        self.last_active = True
        self.view_size = None           # the view's pixel size, as Swift last sent it
        self.clock_offset = None        # pygame's ticks less Swift's clock (touch times), from the last frame
        self.pinch_at = None            # the pinch's last midpoint while it zooms the story tree, else None
        self.app.fixed_window = True    # the window is the view: the side panels never widen it (landscape holds them)
        self.app.render()
        self.input_stamp = self._input_stamp()
        self.generation = 0
        self.frame_stats = FrameStats()      # slow frames, summarised in the runtime log (request)

    def _input_stamp(self):
        game = self.app.game if self.app.screen == 'game' else None
        action = game.session.pending if game else None
        session = game.session if game else None
        return (self.app.input_token(), id(game.session) if game else None, game.menu_open if game else False,
                id(action), action.details.get('page_start') if action else None,
                (session.scene, session.vm.steps_executed) if session else None,
                game.host_prompt is not None if game else False)

    def handle_events(self, events):
        screen = self.app.screen
        token = self.app.input_token()
        entry = self.app.game.session.pending if screen == 'game' else None
        for event in events:
            if event.get('generation', self.generation) != self.generation:
                if not self._stale_drag(event):
                    continue  # A touch begun on an expired timed choice cannot answer its successor.
            self._event(event)
            if self.app.report is not None and self.app.input_token() == token:
                continue                            # (its field takes every queued letter)
            if self.app.input_token() != token:
                break
            if screen == 'game' and self.app.game.screen_token != self.app.game._screen_token():
                # Keep all queued characters for this same text field. The
                # one-input gate still applies when it submits or raises an alert.
                editing = (entry is not None and entry.name == 'text_input'
                           and self.app.game.session.pending is entry and not self.app.game.input_error
                           and (event['kind'] == 'text' or event.get('key') == 'backspace'))
                if not editing:
                    break

    def _stale_drag(self, event):
        """Whether a touch from before the screen changed still goes on: a finger dragging the story tree or the wall
        (Desktop.tree_drag / wall_drag) answers nothing, and the story moving on under it (a line of narration, a
        scene) must not leave it stuck. Its lift ends the drag when it moved; one that never moved would be a tap on
        the changed screen, so it is let go instead."""
        game = self.app.game if self.app.screen == 'game' else None
        drag = (game.tree_drag or game.wall_drag) if game is not None else None
        if drag is None or event['kind'] not in ('move', 'up'):
            return False
        if event['kind'] == 'up' and not drag[2]:
            game.tree_drag = game.wall_drag = None
            self.app.cancel_pointer()
            return False
        return True

    def pick(self, kind):
        self.picker = kind

    def give_copy(self, path):
        """Back Up Progress's Save a Copy: Swift asks where the file goes (iOS's own page: Files, iCloud Drive)."""
        self.export = str(path)

    def resize(self, size):
        """The app's window at the view's pixel size (Swift sends it with each frame), as a desktop window resized
        by the player: the shared app fits its frames to whatever window it has, so the iPad gets the HD frame at
        its own resolution. The running game shares the window."""
        width, height = (max(320, min(4096, int(value))) for value in size)
        self.view_size = width, height
        if self.app.window is not None and self.app.window.get_size() == (width, height):
            return
        window = self.backend.display.set_mode((width, height))
        self.app.window = window
        if self.app.game is not None:
            self.app.game.window = window

    def _end_copying(self):
        """The copy of picked files is over (import_copying): the app is free again for the import itself."""
        if self.app.job_kind == 'copying':
            self.app.job = self.app.job_kind = None
            self.app.progress_text = ''

    def open_url(self, url):
        self.url = url

    def fetch_release(self):
        # The host handles HTTPS with URLSession/system certificate trust.
        # Shared Python still owns versions, settings and the Yes/No prompt.
        from ..updates import RELEASE_API, REQUEST_HEADERS, TIMEOUT, MAX_RESPONSE
        self.update_future = Future()
        self.update_request = dict(url=RELEASE_API, headers=REQUEST_HEADERS,
                                   timeout=TIMEOUT, max_bytes=MAX_RESPONSE)
        return self.update_future

    def note_view(self, report):
        """Swift's report goes to the log until the first picture has shown, then only where the view is another: every five
        seconds, it filled the log a player's report takes the end of (audit REP-15)."""
        root = report.get('root')
        view = {key: value for key, value in report.items()
                if key not in ('since_launch', 'frames', 'first_frame', 'first_shown', 'frame_layer_sublayers', 'root')}
        view['root'] = {key: value for key, value in root.items() if key != 'sublayers'} if isinstance(root, dict) else None
        if report.get('first_shown') is None or view != self.last_view:
            logging.warning('iOS view: %s', json.dumps(report, sort_keys=True))
        self.last_view = view

    def post_report(self, address, body, path=None):
        """Report a Problem's sending (problem_report.post's part): the host's URLSession, a Future of the reply's status. A
        story's file goes by its path, so it is never in memory whole."""
        from ..problem_report import FILE_HEADERS, FILE_TIMEOUT, HEADERS, TIMEOUT
        self.report_future = Future()
        self.report_request = (dict(url=address, headers=HEADERS, timeout=TIMEOUT, body=body.decode('utf-8')) if path is None
                               else dict(url=address, headers=FILE_HEADERS, timeout=FILE_TIMEOUT, file=str(path)))
        return self.report_future

    def _event(self, event):
        b = self.backend
        kind = event['kind']
        if kind in ('down', 'up', 'move') and 'time' in event and self.clock_offset is not None:
            from .. import momentum
            momentum.EVENT_TIME = min(b.ticks, float(event['time']) + self.clock_offset)
            try:
                return self._event({key: value for key, value in event.items() if key != 'time'})
            finally:
                momentum.EVENT_TIME = None
        if kind in ('down', 'up', 'move'):
            position = tuple(event['point'])
            b.pointer = position if kind != 'up' else (-1, -1)
            # pygame's mouse events also carry `buttons` (held during a drag: the HD picker's rows scroll by it).
            event = SimpleNamespace(type={'down': b.MOUSEBUTTONDOWN, 'up': b.MOUSEBUTTONUP,
                                          'move': b.MOUSEMOTION}[kind], pos=position, button=1,
                                    buttons=(0, 0, 0) if kind == 'up' else (1, 0, 0))
        elif kind == 'scroll':
            event = SimpleNamespace(type=b.MOUSEWHEEL, x=0, y=event['delta'])
        elif kind == 'text':
            event = SimpleNamespace(type=b.TEXTINPUT, text=event['text'])
        elif kind == 'key':
            event = SimpleNamespace(type=b.KEYDOWN, key={'return': b.K_RETURN, 'backspace': b.K_BACKSPACE,
                                                        'escape': b.K_ESCAPE}[event['key']])
        elif kind == 'cancel':
            b.pointer = (-1, -1)
            self.app.cancel_pointer()
            return
        elif kind == 'pinch':
            self.pinch(event)
            return
        elif kind == 'switch':
            self.flip_switch(event['key'], bool(event['on']))
            return
        elif kind == 'alert':
            # The name entry's UIAlertController was dismissed: as a tap on the drawn alert's OK.
            game = self.app.game if self.app.screen == 'game' else None
            if game is not None and game.input_error:
                game.command(('input_dismiss',))
            return
        elif kind == 'slider':
            self.slide_volume(event['key'], min(1.0, max(0.0, float(event['value']))))
            return
        else:
            raise ValueError(f'Unsupported iOS input: {kind}')
        self.app.handle_event(event)

    def _control_page(self):
        """Who takes a UIKit control's change: the story's pause card (while it is not closing), the main menu's
        Options, the game chooser's Options (no library open: AppScreens.options, which places them too; they went
        nowhere before 2026-11-22), or nobody (its page has gone: the next frame puts the control back, or hides it)."""
        game = self.app.game if self.app.screen == 'game' else None
        if game is not None and game.menu_open and not game.pause_closing:
            return game
        if self.app.screen == 'main' and self.app.shell is not None and self.app.shell.pause_open:
            return self.app.shell
        screens = getattr(self.app, 'app_screens', None)
        if (self.app.screen == 'options' and self.app.library is None and screens is not None
                and screens.options is not None and screens.options.ask is None):
            return screens.options
        return None

    def flip_switch(self, key, on):
        """A UISwitch the player flipped (Swift's `switch` event): the same toggle a tap on its row makes, unless the
        setting already is `on`."""
        shown = {placed['key']: placed['on'] for placed in self.controls_shown if placed['kind'] == 'switch'}
        page = self._control_page()
        if shown.get(key, on) == on or page is None:
            return
        if page is self.app.shell or not hasattr(page, 'command'):      # (the shell, or the chooser's Options)
            page.activate(('pause_toggle', key))
        else:
            page.command(('pause_toggle', key))

    def slide_volume(self, key, value):
        """A UISlider the player moved (Swift's `slider` event, while it moves): that volume, as dragging the drawn
        slider sets it (its preview sound included)."""
        page = self._control_page()
        if key not in ('music', 'sound') or page is None:
            return
        if page is self.app.shell or not hasattr(page, '_set_volume'):  # (the shell, or the chooser's Options)
            page.set_volume(key, value)
        else:
            page._set_volume(key, value)

    def typed_text(self):
        """The name typed so far while the name entry is up (Swift's keyboard greys its Done key while it is empty,
        as SHS HD's UITextView did with `enablesReturnKeyAutomatically`), else None."""
        report = getattr(self.app, 'report', None)
        if report is not None:
            return report.draft                         # (Report a Problem's field)
        game = self.app.game if self.app.screen == 'game' else None
        action = game.session.pending if game is not None else None
        pages = getattr(getattr(self.app, 'shell', None), '__dict__', {}).get('_name_pages')
        if game is None and pages is not None and pages.entry is not None:
            return pages.entry.draft                    # (Edit Names' field, in the menus)
        if action is None or action.name != 'text_input':
            return None
        return action.details.get('draft', action.details.get('default', ''))

    controls_shown = ()             # the controls the last frame placed (controls)

    def controls(self):
        """This frame's option switches and volume sliders for Swift's UISwitches and UISliders, in the window's
        pixels (desktop_pause_hd.place_controls): the main menu's are in its frame's points, mapped by the frame's
        viewport, and give way to whatever the app draws over its menus (the busy card, a message, the update
        prompt)."""
        from .. import graphics
        from ..desktop_pause_hd import FRAME as HD_FRAME
        placed, graphics.native_controls = graphics.native_controls, []
        app, shown = self.app, []
        covered = app.busy or app.message or app.update_prompt is not None
        for control in placed:
            if control['space'] == 'frame':
                # (the main menu's Options, and the app's own on the chooser: desktop_app_hd.AppScreens)
                if app.screen not in ('main', 'options') or covered or getattr(app, 'viewport', None) is None:
                    continue
                v, k = app.viewport, app.viewport.width / HD_FRAME[0]
                control = dict(control, middle=v.y + control['middle'] * k, scale=control['scale'] * k,
                               **{edge: v.x + control[edge] * k for edge in ('left', 'right') if edge in control})
            shown.append({key: value for key, value in control.items() if key != 'space'})
        self.controls_shown = shown
        return shown

    def pinch(self, event):
        """UIKit's pinch (Swift's recognizer; HD's story tree is a UIScrollView zoomed by one): begun on the tree, beside
        the game or in the panels over the screen, it zooms by how far the fingers have parted since they landed, with
        the point that was between them then kept under them (SidePanels.pinch_tree, as Android's pinch does). Swift
        sends each step's own factor (it sets the recognizer's back to 1), so they are multiplied here. In the portrait
        overlay it did nothing: only the panels beside the game were asked (owner, 2026-11-13)."""
        game = self.app.game if self.app.screen == 'game' else None
        panels = (getattr(game, 'side_panels', None)
                  if game is not None and (game.panels_open or game.panels_overlay) else None)
        centre = tuple(event['point'])
        # shshd-runtime: on a Claire Hart round (not over the tree), the scene zooms (Desktop.claire_pinch_start).
        if event['phase'] == 'began':
            self.pinch_round = None
            if (game is not None and hasattr(game, 'claire_pinch_start')
                    and not (panels is not None and panels.tree_rect is not None and panels.tree_rect.collidepoint(centre))):
                start = game.claire_pinch_start(centre)
                if start is not None:
                    self.pinch_round = [start, 1.0]
                    return
        elif getattr(self, 'pinch_round', None) is not None:
            if event['phase'] == 'ended' or game is None:
                self.pinch_round = None
                return
            scale = float(event['scale'])
            if scale > 0:
                self.pinch_round[1] *= scale
            game.claire_pinch(self.pinch_round[0], self.pinch_round[1], centre)
            return
        if event['phase'] == 'began':
            self.pinch_at = None
            if panels is not None and panels.tree_rect is not None and panels.tree_rect.collidepoint(centre):
                game.tree_drag = None           # the first finger's drag ends once the second lands
                game.tree_fling.stop()
                self.pinch_at = [panels.pinch_anchor(centre), 1.0]
                panels.tree_pinching = True
            return
        if event['phase'] == 'ended' or self.pinch_at is None or panels is None or panels.tree_rect is None:
            self.pinch_at = None
            if panels is not None:
                panels.tree_pinching = False    # (the tree is painted in full again: SidePanels.draw_tree)
            return
        scale = float(event['scale'])
        if scale > 0:
            self.pinch_at[1] *= scale
        panels.pinch_tree(self.pinch_at[0], self.pinch_at[1], centre)

    def active(self, value):
        if value == self.last_active:
            return
        self.last_active = value
        (self.crash_watch.back if value else self.crash_watch.away)()       # (first: iOS may close it any time now)
        b = self.backend
        self.app.handle_event(SimpleNamespace(type=b.WINDOWFOCUSGAINED if value else b.WINDOWFOCUSLOST))
        if not value:
            b.mixer.stop()
            if self.app.saves_on_leaving:
                def checkpoint():
                    self.app.game.capture_audio()
                    return self.app.state.checkpoint(self.app.game.session)
                self.app._attempt(checkpoint)

    def set_insets(self, insets):
        """The status bar's and the home indicator's share of the window's height (Swift's safe area: the game view runs
        under both, edge to edge as Android's does), so what hangs from the frame's top stays below the one and the side
        panels' close strip above the other (Desktop.top_inset / bottom_inset)."""
        def share(key):
            value = insets.get(key)
            return min(.25, max(0., float(value))) if isinstance(value, (int, float)) else 0.
        self.app.top_inset, self.app.bottom_inset = share('top'), share('bottom')
        if self.app.game is not None:
            self.app.game.top_inset = self.app.top_inset
            self.app.game.bottom_inset = self.app.bottom_inset

    def request(self, message):
        operation = message.get('operation', 'frame')
        if message.get('size'):
            self.resize(message['size'])
        if isinstance(message.get('insets'), dict):
            self.set_insets(message['insets'])
        if isinstance(message.get('pixels_per_point'), (int, float)) and message['pixels_per_point'] > 0:
            # (the panels over the screen are drawn no bigger than a point a point: Desktop._overlay_geometry)
            self.app.pixels_per_point = float(message['pixels_per_point'])
            if self.app.game is not None:
                self.app.game.pixels_per_point = self.app.pixels_per_point
        if isinstance(message.get('view_report'), dict):
            # Swift's view and layers as they are (the black screen after a launch, 2026-11-13): a few at launch, one
            # every five seconds, one at each activation change.
            self.note_view(message['view_report'])
        for text in message.get('skipped_sounds') or ():
            # Swift could not play these: silent, as on the other platforms, with a line in the log (audit PLAT-02).
            logging.warning('Sound skipped: %s', text)
        if 'vibration_available' in message:
            self.backend.vibration_available = message['vibration_available'] is True
        if 'audio_playing' in message:
            self.backend.mixer.playing = dict(message['audio_playing'])
        if 'audio_positions' in message:
            self.backend.mixer.positions = dict(message['audio_positions'])
        verification = {}
        if operation in ('verify_start', 'verify_next'):
            import exp_ios_probe
            if operation == 'verify_start':
                self.test_steps = exp_ios_probe.presentation_steps(self)
                verification['drawing_test'] = exp_ios_probe.drawing_fixture()
                verification['composite_test'] = exp_ios_probe.composite_fixture()
                verification['audio_test'] = exp_ios_probe.audio_fixture()
                verification['vibration_test'] = True
            try:
                verification['verification_check'] = next(self.test_steps)
            except StopIteration:
                verification['verification_done'] = True
            except Exception as error:
                # AssertionError can have an empty message. Keep the failed
                # authored check's location in the simulator report.
                import traceback
                raise RuntimeError(''.join(traceback.format_exception(error))) from error
            message = dict(message, elapsed=50)
        elif operation == 'import_copying':
            # Swift is copying the picked files into the app (a 1 GB zip takes a while): the busy screen says so,
            # and nothing else can start meanwhile. 'import' or 'message' ends it.
            names = [str(name) for name in message.get('names', ())]
            self.app.job, self.app.job_kind = Future(), 'copying'
            self.app.progress_text = f'Copying {names[0]} into the app...' if len(names) == 1 else (
                f'Copying {len(names)} files into the app...')
        elif operation == 'import':
            self._end_copying()
            kind = message['kind']
            paths = [Path(path) for path in message['paths']]
            if kind == 'library':
                if len(paths) != 1 or not paths[0].is_dir():
                    raise ValueError(f'Choose one {APP_NAME} library folder')
                self.app._attempt(lambda: self.app.open_library(paths[0], remember=True))
            else:
                self.staging.extend(paths)
                self.app.guarded('import', self.app._attempt, lambda: self.app.import_paths(paths))
        elif operation == 'message':
            self._end_copying()
            logging.warning('iOS host: %s', message['text'])
            self.app.message = message['text']
        elif operation == 'update_result':
            if self.update_future is not None and not self.update_future.done():
                self.update_future.set_result(message.get('payload'))
            self.update_future = None
        elif operation == 'report_result':
            if self.report_future is not None and not self.report_future.done():
                from ..problem_report import relays
                status = message.get('status')
                self.report_future.set_result(relays(status, message['text']) if 'text' in message else status)
            self.report_future = None
        elif operation == 'memory':
            # iOS says memory is short, before it closes the app (it did three times: previews, skins, line counts).
            logging.warning('iOS memory warning: the kept pictures are let go')
            self.encoder.release_kept()
            self.backend.image.release_kept()
            self.app.guarded('memory', self.app.release_memory)
        elif operation == 'active':
            self.active(bool(message['active']))
        elif operation == 'close':
            self.app.close()
            self.crash_watch.end()
            return {'status': 'closed'}
        elif operation != 'frame':
            raise ValueError(f'Unsupported iOS operation: {operation}')
        elapsed = max(0, int(message.get('elapsed', 0))) if self.last_active else 0
        self.backend.ticks += elapsed
        if self.app.skip_elapsed:               # Application.run's: the picker's Continue, a long load
            elapsed, self.app.skip_elapsed = 0, False
        if 'now' in message:
            # Touch times (Swift's clock) to pygame's: this frame's ticks are Swift's `now`.
            self.clock_offset = self.backend.ticks - float(message['now'])
        self.app.raise_errors = _verifying or operation.startswith('verify')       # (its self-test fails on an error)
        self.app.guarded('events', self.handle_events, message.get('events', ()))
        for event in self.backend.take_posted():    # (events the app posted itself: the test channel's keys)
            self.app.guarded('events', self.app.handle_event, event)
        if self.app.test_channel is not None:
            elapsed = self.app.test_channel.elapsed(elapsed)            # (none while it holds the app)
        self.app.guarded('tick', self.app.tick, elapsed)
        if self.app.test_channel is not None:        # (test_channel.py: the hidden settings key)
            self.app.test_channel.poll(self.app)
        if self.staging and not self.app.busy and not self.app.import_asked:
            # Swift copied imports into a disposable, app-owned directory.
            # Never remove a selected original or a library being played.
            imports = (self.directory / 'Imports').resolve()
            for path in self.staging:
                if path.resolve().is_relative_to(imports):
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink(missing_ok=True)
                    parent = path.parent.resolve()
                    while parent != imports and parent.is_relative_to(imports):
                        try:
                            parent.rmdir()
                        except OSError:
                            break
                        parent = parent.parent
            self.staging.clear()
        from .. import graphics
        graphics.native_controls = []        # this frame's controls only (controls)
        self.app.guarded('render', self.app.render)
        stamp = self._input_stamp()
        if stamp != self.input_stamp:
            self.input_stamp = stamp
            self.generation += 1
        frame = self.encoder.encode(self.backend.window)
        audio, self.backend.mixer.commands = self.backend.mixer.commands, []
        vibrations, self.backend.vibrations = self.backend.vibrations, 0
        if not self.last_active or not self.backend.vibration_available:
            vibrations = 0
        picker, self.picker = self.picker, None
        url, self.url = self.url, None
        export, self.export = self.export, None
        update_request, self.update_request = self.update_request, None
        if self.update_future is None or self.update_future.cancelled():
            update_request = None
        report_request, self.report_request = self.report_request, None
        game = self.app.game if self.app.screen == 'game' else None
        pending = game.session.pending if game else None
        if (operation.startswith('verify_') and verification.get('verification_check')
                and self.app.screen == 'main' and self.app.menu_music_loaded):
            verification['verify_menu_audio'] = True
        if (operation.startswith('verify_')
                and str(verification.get('verification_check', '')).endswith('menu click')):
            verification['verify_click_audio'] = True
        if (operation.startswith('verify_') and game
                and str(verification.get('verification_check', '')).endswith('stat-increase sound')):
            verification['verify_effect_audio'] = game.sound_players[-1][1].channel
        return dict(verification, status='ok', frame=frame, audio=audio, keyboard=self.backend.keyboard, picker=picker, open_url=url,
                    export=export,
                    vibrations=vibrations,
                    update_request=update_request, report_request=report_request,
                    generation=self.generation,
                    scrollable=self.app.screen in ('episodes', 'browser') or bool(game and game.max_scroll),
                    controls=self.controls(),
                    alert=game.input_alert() if game is not None and self.app.report is None else None,
                    text=self.typed_text(),
                    busy=self.app.keeps_awake(),            # (all Swift does with it is keep the iPad from locking)
                    screen=self.app.screen, game=self.app.selected_game,
                    pending=pending.name if pending else None, scene=game.session.scene if game else None,
                    error=game.error if game else self.app.message or None)


def request(payload, directory):
    global _host, _verifying
    message = json.loads(payload)
    if message.get('operation') == 'verify':
        _verifying = True
        import exp_ios_probe
        return exp_ios_probe.request(payload, directory)
    if _host is None:
        # Launch-argument diagnostics never open or change a player's library.
        root = None
        if _verifying:
            parent = Path(directory) / 'Verification'
            parent.mkdir(parents=True, exist_ok=True)
            root = Path(tempfile.mkdtemp(prefix='libraries-', dir=parent))
        began = time.perf_counter()
        _host = Host(directory, library_root=root, check_updates=not _verifying, view_size=message.get('size'))
        logging.warning('iOS host ready in %.2f s', time.perf_counter() - began)
    started = time.perf_counter()
    try:
        result = _host.request(message)
    except Exception:
        # Swift stops the runtime with the message in an alert; the log keeps the traceback for a report.
        logging.exception('iOS request failed')
        raise
    if message.get('operation', 'frame') == 'frame':
        _host.frame_stats.add(message, result, (time.perf_counter() - started) * 1000, _host.app.screen,
                              _host.app.window.get_size() if _host.app.window is not None else None)
    return json.dumps(result, separators=(',', ':'))


class FrameStats:
    """Where a slow device's frames go, in the runtime log (the owner's iPad is the only place they show): each
    STATS_MS of play with a frame slower than SLOW_MS writes one line. The interval is Swift's time between frames;
    python is this module's handling of one; engine is Swift's whole call (JSON both ways, Python, the lock) and
    render is CoreGraphics drawing the frame's graph, both for the frame before; png/op are the new picture and
    drawn nodes sent (KB, megapixels)."""
    STATS_MS = 5000
    SLOW_MS = 50

    def __init__(self):
        self.rows = []
        self.span = 0

    def add(self, message, result, python_ms, screen, size=None):
        nodes = (result.get('frame') or {}).get('nodes', ())
        timing = message.get('timing') or {}
        elapsed = max(0, int(message.get('elapsed', 0)))
        self.rows.append((elapsed, python_ms, float(timing.get('engine_ms', 0)), float(timing.get('render_ms', 0)),
                          sum(len(node['png']) for node in nodes if 'png' in node) * 3 / 4 / 1024,
                          sum(node['size'][0] * node['size'][1] for node in nodes if 'ops' in node) / 1e6))
        self.span += elapsed
        if self.span < self.STATS_MS:
            return
        rows, self.rows, self.span = self.rows, [], 0
        if max(row[0] for row in rows) < self.SLOW_MS:
            return
        names = ('interval', 'python', 'engine', 'render', 'png_kb', 'op_mpx')
        columns = list(zip(*rows))
        summary = ' '.join(f'{name} {sum(column) / len(column):.1f}/{max(column):.1f}'
                           for name, column in zip(names, columns))
        logging.warning('frames (%s, %s, %d, mean/max ms): %s', screen, 'x'.join(map(str, size or ())), len(rows), summary)
