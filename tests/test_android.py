"""Android host contracts tested without a device or Java runtime."""
import importlib.util
from pathlib import Path
from queue import Queue
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime.platforms.android import Host


class LinkTests(unittest.TestCase):
    def test_a_link_nothing_opens_is_logged_and_said_so(self):
        host = Host.__new__(Host)
        host.intent, host.uri, host.activity, host.autoclass = Mock(), Mock(), Mock(), Mock()
        self.assertTrue(host.open_url('https://example.invalid/'))
        host.activity.startActivity.side_effect = RuntimeError('ActivityNotFoundException')
        with self.assertLogs(level='WARNING'):
            self.assertIs(host.open_url('https://example.invalid/'), False)


class ImportTests(unittest.TestCase):
    def host(self):
        host = Host.__new__(Host)
        host.pending = True
        host.closed = False
        host.results = Queue()
        host.imported = []
        host.app = SimpleNamespace(busy=False, import_asked=False, message='', import_paths=Mock(), job=None, job_kind=None,
                                   report_progress=Mock(), progress_text='')
        host.app._attempt = lambda operation: operation()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        host.staging = Path(temporary.name)
        return host

    def test_picker_cancellation_does_not_import_or_replace_progress(self):
        host = self.host()
        host.on_result(Host.REQUEST, 0, None)
        host.poll()
        self.assertFalse(host.pending)
        host.app.import_paths.assert_not_called()

    def test_the_busy_screen_says_how_much_of_the_picked_files_has_copied(self):
        host = self.host()
        host.results.put(('copying', None))
        host.poll()
        host.app.busy = True
        host.next_copy_report = 0.0
        host.poll()
        host.app.report_progress.assert_not_called()        # nothing has landed yet
        (host.staging / 'one').mkdir()
        (host.staging / 'one' / 'games.zip').write_bytes(b'x' * 2_500_000)
        host.next_copy_report = 0.0
        host.poll()
        host.app.report_progress.assert_called_once_with('Copied 2.5 MB')
        host.poll()                                         # not again within the half second
        host.app.report_progress.assert_called_once()
        host.results.put(('paths', [Path('picked.zip')]))
        host.app.progress_text = 'Copied 2.5 MB'
        host.poll()
        self.assertEqual(host.app.progress_text, '')        # the import's own lines follow

    def test_the_busy_screen_shows_while_picked_files_copy(self):
        """A 1 GB zip takes a while to copy into the app: the busy screen shows from the pick until the copy's result,
        which then starts the import."""
        host = self.host()
        host.results.put(('copying', None))
        host.poll()
        self.assertEqual(host.app.job_kind, 'copying')
        host.app.busy = True                                # Application.busy: a job is set
        host.results.put(('paths', [Path('picked.zip')]))
        host.poll()
        self.assertEqual((host.app.job, host.app.job_kind), (None, None))
        host.app.import_paths.assert_called_once_with([Path('picked.zip')])

    def test_unrelated_activity_result_is_ignored(self):
        host = self.host()
        host.on_result(99, -1, Mock())
        self.assertTrue(host.results.empty())

    def test_sources_survive_until_async_import_finishes(self):
        host = self.host()
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / 'selected'
            directory.mkdir()
            source = directory / 'episode.exp'
            source.write_bytes(b'authored test data')
            host.results.put(('paths', [source]))
            host.poll()
            host.app.import_paths.assert_called_once_with([source])
            host.app.busy = True
            host.poll()
            self.assertTrue(source.exists())
            host.app.busy = False
            host.poll()
            self.assertFalse(directory.exists())

    def test_sources_survive_while_the_import_asks_a_question(self):
        """"Replace Saved Episodes?" reads the picked files again on either answer."""
        host = self.host()
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / 'selected'
            directory.mkdir()
            source = directory / 'episode.exp'
            source.write_bytes(b'authored test data')
            host.results.put(('paths', [source]))
            host.poll()
            host.app.import_asked = True                    # the first pass stopped to ask
            host.poll()
            self.assertTrue(source.exists())
            host.app.busy, host.app.import_asked = True, False      # answered: the second pass reads it
            host.poll()
            self.assertTrue(source.exists())
            host.app.busy = False
            host.poll()
            self.assertFalse(directory.exists())

    def test_a_backups_copy_goes_where_the_player_says(self):
        import os
        host = self.host()                              # (owner, 2026-12-29: the app's own folder goes with the app)
        host.pending = False
        host.intent, host.uri, host.activity, host.autoclass = Mock(), Mock(), Mock(), Mock()
        host.copier = SimpleNamespace(submit=lambda work, *args: work(*args))
        held, place = host.staging / 'SHS 2026.zip', host.staging / 'copy.zip'
        held.write_bytes(b'a backup')
        host.give_copy(held)
        host.give_copy(held)                            # (Android's page is up: once)
        host.activity.startActivityForResult.assert_called_once()
        # (never `putExtra`: pyjnius sends a str through it as a char[], which the page drops)
        host.intent.return_value.putExtra.assert_not_called()
        named = host.autoclass.return_value.return_value
        named.putString.assert_called_once_with(host.intent.EXTRA_TITLE, 'SHS 2026.zip')
        host.intent.return_value.putExtras.assert_called_once_with(named)
        opened = host.activity.getContentResolver.return_value.openFileDescriptor.return_value
        opened.detachFd.side_effect = lambda: os.open(place, os.O_WRONLY | os.O_CREAT | getattr(os, 'O_BINARY', 0))
        host.on_result(Host.COPY_REQUEST, -1, Mock())
        host.poll()
        self.assertEqual((place.read_bytes(), host.pending), (b'a backup', False))
        self.assertIn('The copy was saved', host.app.message)
        host.app.import_paths.assert_not_called()
        opened.detachFd.side_effect = OSError('full')
        host.give_copy(held)
        with self.assertLogs(level='WARNING'):
            host.on_result(Host.COPY_REQUEST, -1, Mock())
        host.poll()
        self.assertIn("couldn't be saved", host.app.message)
        host.app.message = ''
        host.give_copy(held)
        host.on_result(Host.COPY_REQUEST, 0, None)      # Back
        host.poll()
        self.assertEqual((host.pending, host.app.message), (False, ''))

    def test_provider_error_is_visible_and_picker_can_be_retried(self):
        host = self.host()
        host.results.put(('error', 'document unavailable'))
        host.poll()
        self.assertIn('document unavailable', host.app.message)
        self.assertFalse(host.pending)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra required')
class FontTests(unittest.TestCase):
    def test_supplied_faces_are_found_by_style_then_roboto(self):
        """Android has none of the HD faces: the player's files (Windows names here) are found by face and style, so
        Trebuchet's bold and italic are told apart; anything missing falls back to Roboto."""
        from exp_runtime.platforms import android
        with tempfile.TemporaryDirectory() as root:
            fonts, system = Path(root) / 'fonts', Path(root) / 'system'
            fonts.mkdir()
            system.mkdir()
            for name in ('arial.ttf', 'ARIALBD.TTF', 'arialroundedmtbold.ttf', 'trebucbd.ttf', 'trebucit.ttf'):
                (fonts / name).write_bytes(b'authored stand-in')
            (system / 'Roboto-Regular.ttf').write_bytes(b'authored stand-in')
            match = android.font_finder(lambda: [Path(root) / 'missing', fonts])
            with patch.object(android, 'SYSTEM_FONTS', system):
                self.assertEqual(Path(match('arial')).name, 'arial.ttf')
                self.assertEqual(Path(match('arial', bold=True)).name, 'ARIALBD.TTF')
                self.assertEqual(Path(match('Arial Rounded MT Bold,Arial Rounded', bold=True)).name,
                                 'arialroundedmtbold.ttf')
                self.assertEqual(Path(match('trebuchetms', bold=True)).name, 'trebucbd.ttf')
                self.assertEqual(Path(match('trebuchetms', italic=True)).name, 'trebucit.ttf')
                self.assertEqual(Path(match('arial', italic=True)).name, 'Roboto-Regular.ttf')
                self.assertEqual(Path(match('liberationsans')).name, 'Roboto-Regular.ttf')
            with patch.object(android, 'SYSTEM_FONTS', Path(root) / 'none'):
                self.assertIsNone(match('verdana'))

    def test_the_font_folders_are_listed_once_a_few_seconds_not_every_call(self):
        """The time badge asks for Arial every frame: a fresh listing each call cost ~28 ms on a Moto g54. The listing is
        kept FONT_RESCAN_S, so a face a bulk import adds is still found soon after."""
        from exp_runtime.platforms import android
        with tempfile.TemporaryDirectory() as root:
            fonts, scans, now = Path(root) / 'fonts', [], [100.0]
            fonts.mkdir()
            (fonts / 'arial.ttf').write_bytes(b'authored stand-in')

            def directories():
                scans.append(1)
                return [fonts]
            match = android.font_finder(directories)
            with patch.object(android.time, 'monotonic', lambda: now[0]), \
                    patch.object(android, 'SYSTEM_FONTS', Path(root) / 'none'):
                for _ in range(50):
                    self.assertEqual(Path(match('arial')).name, 'arial.ttf')
                (fonts / 'verdana.ttf').write_bytes(b'authored stand-in')
                self.assertIsNone(match('verdana'))
                self.assertEqual(len(scans), 1)
                now[0] += android.FONT_RESCAN_S
                self.assertEqual(Path(match('verdana')).name, 'verdana.ttf')
                self.assertEqual(len(scans), 2)


class SidePanelTests(unittest.TestCase):
    def test_side_panels_no_longer_turn_the_app(self):
        """Owner, 2026-11-12: the panels open beside the game where there's room (landscape) and over the whole screen
        behind a button where there isn't, so the app is never turned for them; a turn still held is let go."""
        host = Host.__new__(Host)
        host.activity, host.panels_view = 'activity', None
        host.orientation = Mock()
        game = SimpleNamespace(panels_open=True)
        host.app = SimpleNamespace(game=game, screen='game', window=SimpleNamespace(get_size=lambda: (1080, 2400)))
        host.panels_orientation(16)
        host.orientation.requestLandscape.assert_not_called()
        host.orientation.release.assert_not_called()
        host.panels_view = [game, 'asked', 0]
        host.panels_orientation(16)
        host.orientation.release.assert_called_once_with('activity')
        self.assertIsNone(host.panels_view)

    def _retired_side_panels_turn_the_app_to_landscape_and_go_off_in_portrait(self):
        """(Retired 2026-11-12, kept for the record.) The owner's earlier rule: panels turned on in portrait ask once
        for landscape, without locking rotation; turned back to portrait (or never turned), they switch off."""
        from exp_runtime.desktop import Desktop
        from exp_runtime.platforms.android import PANELS_PORTRAIT_MS, PANELS_ROTATE_MS
        Desktop._widen_for_panels(SimpleNamespace(fixed_window=True))      # the window is the screen's
        host = Host.__new__(Host)
        host.activity, host.panels_view = 'activity', None
        host.orientation = Mock()
        game = SimpleNamespace(panels_open=True)
        game.toggle_panels = lambda: setattr(game, 'panels_open', not game.panels_open)
        size = [1080, 2400]
        host.app = SimpleNamespace(game=game, screen='game',
                                   window=SimpleNamespace(get_size=lambda: tuple(size)))
        host.panels_orientation(16)
        host.panels_orientation(16)
        host.orientation.requestLandscape.assert_called_once_with('activity')
        size[:] = [2400, 1080]
        host.panels_orientation(16)
        self.assertTrue(game.panels_open)
        size[:] = [1080, 2400]
        host.panels_orientation(16)
        self.assertTrue(game.panels_open)                                    # a moment's flip: still on
        size[:] = [2400, 1080]
        host.panels_orientation(16)
        size[:] = [1080, 2400]
        host.panels_orientation(16)
        host.panels_orientation(PANELS_PORTRAIT_MS)
        self.assertFalse(game.panels_open)                                   # turned back: off
        host.orientation.release.assert_called_once_with('activity')
        game.panels_open = True
        host.panels_orientation(16)
        host.panels_orientation(PANELS_ROTATE_MS)
        self.assertFalse(game.panels_open)                                   # never turned: off
        game.panels_open, size[:] = True, [2400, 1080]
        host.panels_orientation(16)
        game.panels_open = False                                             # switched off in Options
        host.panels_orientation(16)
        self.assertEqual(host.orientation.release.call_count, 3)
        # A near-square screen (a foldable's inner one) is no portrait screen: no turn asked, the panels stay.
        game.panels_open, size[:] = True, [1800, 2000]
        host.panels_orientation(16)
        host.panels_orientation(PANELS_ROTATE_MS)
        self.assertTrue(game.panels_open)
        self.assertEqual(host.orientation.requestLandscape.call_count, 2)


class PinchTests(unittest.TestCase):
    def pinch_host(self, size=30.0):
        """A host over a game whose story tree panel is SidePanels' own (its zoom arithmetic, no drawing): 1000 px
        square window, the panel at scale 0.5, last drawn at `size`."""
        import pygame
        from exp_runtime.desktop_side_panels import SidePanels
        host = Host.__new__(Host)
        panels = object.__new__(SidePanels)
        panels.tree_rect, panels._origin, panels.tree_scale = pygame.Rect(0, 0, 400, 1000), (0, 0), 0.5
        panels.tree_sz_now, panels.tree_scroll, panels.tree_scroll_x = size, 300.0, 40.0
        game = SimpleNamespace(side_panels=panels, tree_drag=['down'], tree_fling=Mock())
        handled = []
        host.app = SimpleNamespace(screen='game', game=game, window=SimpleNamespace(get_size=lambda: (1000, 1000)),
                                   handle_event=handled.append, active=True)
        return host, panels, game, handled

    @staticmethod
    def touch(kind, finger, x, y):
        import pygame
        return pygame.event.Event(kind, finger_id=finger, x=x, y=y, dx=0, dy=0, touch_id=0)

    @staticmethod
    def under(panels, point):
        """The tree point (in icon sizes) under a window point, as the panel stands."""
        px, py = panels._tree_view_point(point)
        size = panels._zoom_size()
        return (panels.tree_scroll_x + px) / size, (panels.tree_scroll + py) / size

    def test_two_fingers_zoom_the_story_tree_and_keep_the_point_between_them_there(self):
        """The owner's request: pinch zooms the tree panel about the point between the fingers, and that point carries
        the tree along (UIScrollView's pinch); the first finger's mouse events stop meanwhile, so a pinch is never a tap
        or a drag. Owner, 2026-11-12 (g54): it felt rough. Each move built on the size last *drawn*, so of several
        moves between two frames all but the last were lost while the scroll still moved for each: the size lagged
        the fingers and the tree slid out from under them. Now every move is worked out from the pinch's start."""
        import pygame
        host, panels, game, handled = self.pinch_host()
        touch = self.touch
        host.event(touch(pygame.FINGERDOWN, 1, .1, .5))
        host.event(touch(pygame.FINGERDOWN, 2, .3, .5))                 # 200 px apart, about (200, 500)
        self.assertIsNone(game.tree_drag)
        game.tree_fling.stop.assert_called_once_with()                  # a gliding tree stops under the fingers
        self.assertTrue(panels.tree_pinching)
        anchor = self.under(panels, (200, 500))
        host.event(pygame.event.Event(pygame.MOUSEMOTION, pos=(100, 500), rel=(0, 0), buttons=(1, 0, 0)))
        self.assertEqual(handled, [])                                   # swallowed while pinching
        # Three moves with no frame drawn between them (tree_sz_now stays 30).
        for finger, x, span, centre in ((2, .35, 250, (225, 500)), (1, .05, 300, (200, 500)), (2, .40, 350, (225, 500))):
            host.event(touch(pygame.FINGERMOTION, finger, x, .5))
            self.assertAlmostEqual(panels.tree_sz, 30.0 * span / 200)
            for got, want in zip(self.under(panels, centre), anchor):
                self.assertAlmostEqual(got, want)
        host.event(touch(pygame.FINGERUP, 1, .05, .5))
        self.assertFalse(panels.tree_pinching)                          # (one finger: the tree is painted in full)
        host.event(touch(pygame.FINGERUP, 2, .40, .5))
        host.event(pygame.event.Event(pygame.MOUSEMOTION, pos=(100, 500), rel=(0, 0), buttons=(0, 0, 0)))
        self.assertEqual(len(handled), 1)                               # back to ordinary input

    def test_a_finger_put_down_again_carries_the_pinch_on_from_there(self):
        """2 -> 1 -> 2 fingers: the pinch picks up where it was, about the new pair's middle, with no jump."""
        import pygame
        host, panels, _game, handled = self.pinch_host()
        touch = self.touch
        host.event(touch(pygame.FINGERDOWN, 1, .1, .5))
        host.event(touch(pygame.FINGERDOWN, 2, .3, .5))
        host.event(touch(pygame.FINGERMOTION, 2, .5, .5))               # twice as far apart: size 60 (the limit)
        self.assertAlmostEqual(panels.tree_sz, 60.0)
        host.event(touch(pygame.FINGERUP, 2, .5, .5))
        before = (panels.tree_sz, panels.tree_scroll, panels.tree_scroll_x)
        host.event(touch(pygame.FINGERDOWN, 3, .1, .9))                 # elsewhere: nothing moves yet
        self.assertEqual((panels.tree_sz, panels.tree_scroll, panels.tree_scroll_x), before)
        anchor = self.under(panels, (100, 700))
        host.event(touch(pygame.FINGERMOTION, 3, .1, .7))               # 400 -> 200 px apart, about (100, 600)
        self.assertAlmostEqual(panels.tree_sz, 30.0)
        for got, want in zip(self.under(panels, (100, 600)), anchor):
            self.assertAlmostEqual(got, want)
        self.assertEqual(handled, [])

    def test_a_lost_finger_up_never_counts_as_touching(self):
        """A FINGERUP the one-input-per-frame rule used to drop left a finger behind, and the next two-finger pinch
        counted three: SDL's own list of fingers down wins."""
        import pygame
        from unittest.mock import patch
        from pygame._sdl2 import touch
        host = Host.__new__(Host)
        host.app = SimpleNamespace(screen='menu', game=None, window=SimpleNamespace(get_size=lambda: (100, 100)))
        host.fingers = {7: (5, 5)}                                      # lifted long ago
        with patch.object(touch, 'get_num_fingers', return_value=2),                 patch.object(touch, 'get_finger', side_effect=lambda device, i: {'id': (1, 2)[i]}):
            host.event(pygame.event.Event(pygame.FINGERDOWN, finger_id=1, x=.1, y=.1, dx=0, dy=0, touch_id=0))
            host.event(pygame.event.Event(pygame.FINGERDOWN, finger_id=2, x=.2, y=.1, dx=0, dy=0, touch_id=0))
        self.assertEqual(set(host.fingers), {1, 2})
        self.assertTrue(host.pinching)


class StoryLinkTests(unittest.TestCase):
    def test_a_storys_link_goes_to_the_host(self):
        """A script link (a novel's "Yes, please!") and the Faceplace wall's open through the app's opener (the
        Android host's ACTION_VIEW intent): Python's webbrowser has no Android browser."""
        from exp_runtime.desktop import Desktop
        opened = []
        Desktop._open_link(SimpleNamespace(url_opener=opened.append), 'https://example.com/story')
        self.assertEqual(opened, ['https://example.com/story'])


class LoopTests(unittest.TestCase):
    """The host's own loop (audit TEST-9, TEST-23; decision 15), a few frames of it."""

    def frames(self, app, count=1):
        import pygame
        host = Host.__new__(Host)
        host.app, host.closed, host.crash_watch, host.staging = app, False, Mock(), Path('no such folder')
        host.resize, host.poll, host.panels_orientation = Mock(), Mock(), Mock()
        host.event = Mock(return_value=True)
        host.activity_api, host.copier, host.on_result = Mock(), Mock(), None
        turns = iter(range(count))
        app.deliver = Mock(side_effect=lambda *a, **k: next(turns, None) is not None)
        with patch('exp_runtime.gamepad.Gamepads.start', return_value=None), patch.object(pygame.event, 'get', return_value=[]), \
                patch.object(pygame.display, 'set_allow_screensaver'):
            host.run()
        return host

    def app(self, **more):
        called = []
        return SimpleNamespace(**dict(
            dict(active=True, skip_elapsed=False, test_channel=None, busy=False, sync=None, keeps_awake=lambda: False, called=called, tick=Mock(), render=Mock(),
                 sync_controller=Mock(), close=Mock(), input_token=lambda: 0, guarded=lambda name, work, *args: called.append(name),
                 _frame_log_place=lambda: ()), **more))

    def test_every_call_goes_through_the_safety_net(self):
        app = self.app()
        self.frames(app)
        self.assertEqual(app.called, ['files', 'tick', 'render', 'files'])
        app.tick.assert_not_called()
        app.render.assert_not_called()

    def test_the_screen_is_held_on_only_while_something_runs(self):
        import pygame
        host = Host.__new__(Host)
        host.app = Mock()
        with patch.object(pygame.display, 'set_allow_screensaver') as allow:
            for awake in (False, False, True, True, False):
                host.app.keeps_awake.return_value = awake
                host.stay_awake()
        # (the first lets go of what SDL holds from its start)
        self.assertEqual([call.args for call in allow.call_args_list], [(True,), (False,), (True,)])

    def test_what_holds_the_screen_on(self):
        from exp_runtime.application import Application
        from exp_runtime.desktop import Desktop
        app = SimpleNamespace(busy=False, sync=None, game=None)
        awake = lambda: Application.keeps_awake(app)
        self.assertFalse(awake())
        app.busy = True
        self.assertTrue(awake())
        app.busy, app.sync = False, SimpleNamespace(active=True, session=None)      # (looking, or waiting for a sender)
        self.assertTrue(awake())
        app.sync.active = False
        game = app.game = SimpleNamespace(autoplay=False, menu_open=False, session=SimpleNamespace(pending=SimpleNamespace(name='dialogue')))
        game.reads_itself = lambda: Desktop.reads_itself(game)
        self.assertFalse(awake())
        game.autoplay = True
        self.assertTrue(awake())
        game.menu_open = True
        self.assertFalse(awake())
        game.menu_open, game.session.pending = False, SimpleNamespace(name='choice')
        self.assertFalse(awake())

    def test_the_loop_asks_it_each_frame(self):
        with patch.object(Host, 'stay_awake') as asked:
            self.frames(self.app(), 2)
        self.assertEqual(asked.call_count, 3)

    def test_low_memory_lets_the_kept_pictures_go(self):
        import pygame
        host = Host.__new__(Host)                       # (audit WID-3)
        host.app = SimpleNamespace(guarded=lambda _name, work: work(), release_memory=Mock(), handle_event=Mock())
        with self.assertLogs(level='WARNING'):
            self.assertTrue(host.event(pygame.event.Event(pygame.APP_LOWMEMORY)))
        host.app.release_memory.assert_called_once_with()
        host.app.handle_event.assert_not_called()

    def test_the_app_is_made_to_open_the_release_page(self):
        import ast
        import inspect
        import textwrap
        made = [node for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(Host.__init__))))
                if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'Application']
        given = {word.arg: getattr(word.value, 'value', None) for word in made[0].keywords}
        self.assertEqual((given['update_page'], given['can_quit']), (True, False))


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        import pygame
        self.pg = pygame
        self.host = Host.__new__(Host)
        self.host.app = SimpleNamespace(active=True, game=SimpleNamespace(session=object()),
                                        state=SimpleNamespace(checkpoint=Mock()), saves_on_leaving=True)
        def handle(event):
            if event.type in (pygame.WINDOWFOCUSGAINED, pygame.WINDOWFOCUSLOST):
                self.host.app.active = event.type == pygame.WINDOWFOCUSGAINED
            return True
        self.host.app.handle_event = Mock(side_effect=handle)
        self.host.app._attempt = lambda operation: operation()

    def test_background_checkpoints_once_and_foreground_reactivates(self):
        for kind in (self.pg.APP_WILLENTERBACKGROUND, self.pg.APP_DIDENTERBACKGROUND):
            self.assertTrue(self.host.event(self.pg.event.Event(kind)))
        self.host.app.state.checkpoint.assert_called_once_with(self.host.app.game.session)
        self.assertFalse(self.host.app.active)
        self.host.event(self.pg.event.Event(self.pg.APP_WILLENTERFOREGROUND))
        self.assertFalse(self.host.app.active)
        self.host.event(self.pg.event.Event(self.pg.APP_DIDENTERFOREGROUND))
        self.assertTrue(self.host.app.active)

    def test_the_run_is_marked_away_before_anything_else_happens(self):
        calls = Mock()
        self.host.crash_watch = calls.watch
        self.host.app.state.checkpoint = calls.checkpoint
        self.host.event(self.pg.event.Event(self.pg.APP_WILLENTERBACKGROUND))
        self.host.event(self.pg.event.Event(self.pg.APP_DIDENTERFOREGROUND))
        self.assertEqual([call[0] for call in calls.mock_calls], ['watch.away', 'checkpoint', 'watch.back'])

    def test_android_back_uses_existing_escape_navigation(self):
        event = self.pg.event.Event(self.pg.KEYDOWN, key=self.pg.K_AC_BACK, unicode='', mod=0)
        self.host.event(event)
        translated = self.host.app.handle_event.call_args.args[0]
        self.assertEqual(translated.key, self.pg.K_ESCAPE)
        self.assertEqual(translated.mod, 0)

    def test_focus_loss_before_background_does_not_skip_checkpoint(self):
        self.host.app.active = False
        self.host.event(self.pg.event.Event(self.pg.APP_WILLENTERBACKGROUND))
        self.host.event(self.pg.event.Event(self.pg.APP_DIDENTERBACKGROUND))
        self.host.app.state.checkpoint.assert_called_once_with(self.host.app.game.session)


class NoticesTests(unittest.TestCase):
    """tools/mobile_notices.py (audit BLD-7): the phone apps carried no licence notices."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location('mobile_notices', Path(__file__).resolve().parents[1]
                                                       / 'tools/mobile_notices.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_every_library_of_the_apk_is_named(self):
        from zipfile import ZipFile
        text = self.module.ANDROID.read_text(encoding='utf-8')
        for name, *_ in self.module.COMPONENTS:
            self.assertIn('=' * 78 + f'\n{name}\nLicence: ', text)
        # What the v1.2.2 APK holds, and one more.
        libraries = ('SDL2 SDL2_image SDL2_mixer SDL2_ttf archive bz2 crypto ffi freetype jpeg lzma main png16 pybundle '
                     'python3.14 pythonbin sqlite3 ssl turbojpeg').split()
        with tempfile.TemporaryDirectory() as root:
            apk = Path(root) / 'a.apk'
            with ZipFile(apk, 'w') as archive:
                for library in (*libraries, 'mystery'):
                    archive.writestr(f'lib/arm64-v8a/lib{library}.so', b'')
            self.assertEqual(self.module.unnamed(apk), ['mystery'])

    def test_the_ios_apps_come_from_what_its_bundle_carries(self):
        with tempfile.TemporaryDirectory() as root:
            bundle = Path(root)
            with self.assertRaises(FileNotFoundError):
                self.module.ios_notices(bundle)
            for path, text in (('python/lib/python3.14/LICENSE.txt', 'PSF terms'),
                               ('app_packages/pillow-12.3.0.dist-info/licenses/LICENSE', 'Pillow terms')):
                (bundle / path).parent.mkdir(parents=True)
                (bundle / path).write_text(text)
            text = self.module.ios_notices(bundle)
            for part in ('PSF terms', 'Pillow terms'):
                self.assertIn(part, text)
            for heading in ('Python 3.14', 'Pillow 12.3.0, with the libraries it bundles'):     # (was "12.3.0.dist": TOOL-1)
                self.assertIn(heading, text.splitlines())


class StagingTests(unittest.TestCase):
    def test_build_contains_only_owned_sources_and_licenses(self):
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        (module.ROOT / 'build/android').mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=module.ROOT / 'build/android') as root, \
                patch.object(module, 'libarchive_notices', return_value='libarchive notices'):
            destination = module.stage(Path(root) / 'source')
            self.assertEqual((destination / 'licenses/libarchive-LICENSE.txt').read_text(), 'libarchive notices')
            self.assertIn('LGPL', (destination / 'THIRD_PARTY_NOTICES.txt').read_text(encoding='utf-8'))
            self.assertTrue((destination / 'exp_runtime/platforms/android.py').is_file())
            self.assertTrue((destination / 'exp_runtime/cod/profile.py').is_file())
            self.assertFalse((destination / 'exp_runtime/__init__.py').exists())
            self.assertTrue((destination / 'source-manifest.json').is_file())
            forbidden = {'.apk', '.ipa', '.exp', '.sav', '.ttf', '.zip', '.rar'}
            self.assertFalse(any(p.suffix.lower() in forbidden for p in destination.rglob('*')))

    def test_staging_refuses_to_clear_a_path_outside_owned_build_directory(self):
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / 'keep.txt'
            source.write_text('keep')
            with self.assertRaises(ValueError):
                module.stage(Path(root))
            self.assertEqual(source.read_text(), 'keep')


class VibrationTests(unittest.TestCase):
    def test_the_phones_vibrator_is_found_with_the_permission_and_asked_for_the_duration(self):
        """General's Vibration on Android: the system Vibrator (VIBRATE in the APK), a one-shot effect from Android
        8 and vibrate(ms) before it; no permission or no vibrator: not offered."""
        import sys
        host = Host.__new__(Host)
        vibrator = Mock(**{'hasVibrator.return_value': True})
        effect = Mock(DEFAULT_AMPLITUDE=-1)
        classes = {'android.content.Context': Mock(VIBRATOR_SERVICE='vibrator'),
                   'android.content.pm.PackageManager': Mock(PERMISSION_GRANTED=0),
                   'android.os.VibrationEffect': effect, 'android.os.Build$VERSION': Mock(SDK_INT=35)}
        host.activity = Mock(**{'checkSelfPermission.return_value': 0})
        jnius = SimpleNamespace(cast=lambda name, value: vibrator)
        with patch.dict(sys.modules, {'jnius': jnius}):
            self.assertIs(host.find_vibrator(classes.__getitem__), vibrator)
            host.vibrator = vibrator
            host.vibrate(1000)
            effect.createOneShot.assert_called_once_with(1000, -1)
            vibrator.vibrate.assert_called_once_with(effect.createOneShot.return_value)
            classes['android.os.Build$VERSION'] = Mock(SDK_INT=25)              # Android 7: vibrate(ms)
            host.find_vibrator(classes.__getitem__)
            vibrator.reset_mock()
            host.vibrate(1000)
            vibrator.vibrate.assert_called_once_with(1000)
            host.activity.checkSelfPermission.return_value = -1                  # an APK without VIBRATE
            self.assertIsNone(host.find_vibrator(classes.__getitem__))
            host.activity.checkSelfPermission.return_value = 0
            vibrator.hasVibrator.return_value = False                            # a device without one
            self.assertIsNone(host.find_vibrator(classes.__getitem__))
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIn('--permission=VIBRATE', module.build_command(Path('source'), Path('sdk'), Path('ndk')))


class RarTests(unittest.TestCase):
    def test_the_apk_builds_libarchive_and_rar_import_loads_it_by_name(self):
        """RAR import on Android: the APK's own libarchive (android/recipes/libarchive), loaded by its unversioned
        name, as the desktop downloads bundle theirs (tools/build_rar.py) and Apple platforms use the OS's."""
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        command = module.build_command(Path('source'), Path('sdk'), Path('ndk'))
        # Android's own number for a build (audit BLD-1): v1.2.2's was 102410202, and it may only grow.
        self.assertEqual([module.version_code(v) for v in ('1.2.2', '1.2.3', '1.10.0', '2.0.0')],
                         [102410202, 102410203, 102411000, 102420000])
        self.assertIn(f'--numeric-version={module.version_code(module.project_version())}', command)
        for version in ('1.2', '1.2.3rc1', '1.2.100'):
            with self.assertRaises(ValueError):
                module.version_code(version)
        requirements = next(a for a in command if a.startswith('--requirements=')).split('=', 1)[1].split(',')
        self.assertIn('libarchive', requirements)
        recipe = (Path(__file__).resolve().parents[1] / 'android/recipes/libarchive/__init__.py').read_text()
        self.assertIn("version = '3.8.9'", recipe)                 # tools/build_rar.py's pinned release
        from exp_runtime import rar
        with patch.object(rar.sys, 'platform', 'android'):
            self.assertEqual(list(rar._library_candidates()), ['libarchive.so'])


class SigningTests(unittest.TestCase):
    def test_release_builds_and_resigned_debug_builds_use_the_one_release_key(self):
        """Every APK a tester installs carries the release key (a properties file beside the keystore): a release
        build signed by python-for-android from its P4A_RELEASE_* environment, a debug build re-signed by apksigner
        with the passwords in the environment, never on the command line."""
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIn('--debug', module.build_command(Path('source'), Path('sdk'), Path('ndk')))
        command = module.build_command(Path('source'), Path('sdk'), Path('ndk'), release=True)
        self.assertIn('--release', command)
        self.assertIn('--sign', command)
        self.assertNotIn('--debug', command)
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            (root / 'release.jks').write_bytes(b'keystore')
            properties = root / 'signing.properties'
            properties.write_text('# the key\nkeystore=release.jks\nalias=shshd\nstore_password=secret\n')
            signing = module.read_signing(properties)
            self.assertEqual(signing['keystore'], (root / 'release.jks').resolve())
            self.assertEqual(signing['key_password'], 'secret')           # the store's when absent
            self.assertEqual(module.signing_env(signing), {
                'P4A_RELEASE_KEYSTORE': str((root / 'release.jks').resolve()), 'P4A_RELEASE_KEYALIAS': 'shshd',
                'P4A_RELEASE_KEYSTORE_PASSWD': 'secret', 'P4A_RELEASE_KEYALIAS_PASSWD': 'secret'})
            for version in ('9.0.0', '35.0.0', '34.0.0'):
                tool = root / 'sdk/build-tools' / version / 'apksigner'
                tool.parent.mkdir(parents=True)
                tool.write_text('')
            with patch.object(module.subprocess, 'run') as run:
                module.resign(root / 'app.apk', signing, root / 'sdk')
            sign, verify = (call.args[0] for call in run.call_args_list)
            self.assertEqual(sign[0], str(root / 'sdk/build-tools/35.0.0/apksigner'))
            self.assertNotIn('secret', sign)
            self.assertEqual(run.call_args_list[0].kwargs['env']['SHSHD_STORE_PASSWORD'], 'secret')
            self.assertEqual(verify[1:], ['verify', str(root / 'app.apk')])
            properties.write_text('keystore=release.jks\nalias=shshd\n')
            with self.assertRaises(ValueError):
                module.read_signing(properties)
            properties.write_text('keystore=missing.jks\nalias=shshd\nstore_password=secret\n')
            with self.assertRaises(ValueError):
                module.read_signing(properties)
        for wrong in (['--release'],                            # an unsigned release APK does not install
                      ['--unsigned'], ['--release', '--unsigned', '--signing', 'x'], ['--sign', 'x.apk'],
                      ['--sign', 'x.apk', '--signing', 'x', '--build']):
            with self.subTest(wrong), patch('sys.stderr'), self.assertRaises(SystemExit):
                module.main(wrong)

    def test_the_release_key_signs_apart_from_the_build(self):
        """The workflow's two steps (audit BLD-4): a build without the key, then only its APK signed, and refused with any
        certificate but the one earlier builds carry."""
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        command = module.build_command(Path('source'), Path('sdk'), Path('ndk'), release=True, sign=False)
        self.assertIn('--release', command)
        self.assertNotIn('--sign', command)
        ours = module.CERTIFICATE.read_text().strip()
        self.assertRegex(ours, r'\A[0-9a-f]{64}\Z')
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            (root / 'sdk/build-tools/35.0.0').mkdir(parents=True)
            (root / 'sdk/build-tools/35.0.0/apksigner').write_text('')
            unsigned = root / 'shshd-release-unsigned-1.2.3.apk'
            signing = dict(keystore=root / 'release.jks', alias='a', store_password='secret', key_password='secret')

            def files():
                return sorted(path.name for path in root.glob('*.apk*'))
            for found in ('0' * 64, ''):
                unsigned.write_bytes(b'apk')
                module.checksum(unsigned)
                printed = SimpleNamespace(stdout=f'Signer #1 certificate SHA-256 digest: {found}\n')
                with self.subTest(found), patch.object(module.subprocess, 'run', return_value=printed), \
                        self.assertRaisesRegex(ValueError, 'could not install over'):
                    module.sign_release(unsigned, signing, root / 'sdk')
                self.assertEqual(files(), [unsigned.name, unsigned.name + '.sha256'])
            printed = SimpleNamespace(stdout=f'Signer #1 certificate SHA-256 digest: {ours}\n')
            with patch.object(module.subprocess, 'run', return_value=printed):
                signed = module.sign_release(unsigned, signing, root / 'sdk')
            self.assertEqual(files(), ['shshd-release-1.2.3.apk', 'shshd-release-1.2.3.apk.sha256'])
            with self.assertRaisesRegex(ValueError, 'not an unsigned'):
                module.sign_release(signed, signing, root / 'sdk')

    def test_only_the_signing_job_sees_the_key_and_actions_are_pinned(self):
        root = Path(__file__).resolve().parents[1]
        workflows = {path.name: path.read_text(encoding='utf-8') for path in (root / '.github/workflows').glob('*.yml')}
        for name, text in workflows.items():
            for line in text.splitlines():
                if 'uses:' in line and './.github/' not in line:
                    with self.subTest(name, line=line.strip()):
                        self.assertRegex(line, r'uses: [\w./-]+@[0-9a-f]{40} # v')
        before, sign = workflows['android-builds.yml'].split('\n  apk:\n')
        key, build = before.split('\n  build:\n')
        self.assertEqual([line.strip() for line in key.splitlines() if 'secrets.' in line],
                         ["HELD: ${{ secrets.ANDROID_KEYSTORE_BASE64 != '' }}"])
        self.assertNotIn('uses:', key)                                  # (nothing of anyone else's runs beside it)
        self.assertNotIn('secrets.', build)                             # (audit FXT-2)
        self.assertNotIn('secrets: inherit', workflows['desktop-builds.yml'])
        self.assertRegex(sign, r"download-artifact@[^\n]*\n(?: .*\n)*? +path: \$\{\{ runner\.temp \}\}/")   # (not over the script: FXF-3)
        for thirds in ('pip ', 'setup-', 'cache/', '--build'):
            self.assertNotIn(thirds, sign)
        for line in (root / 'android/build-requirements.txt').read_text().splitlines():
            if line and not line.startswith('#'):
                self.assertRegex(line, r'==[\d.]+$|@[0-9a-f]{40}$')


class RecipeCacheTests(unittest.TestCase):
    def test_recipe_edits_preserve_other_compiled_dependencies(self):
        spec = importlib.util.spec_from_file_location('build_android', Path(__file__).resolve().parents[1]
                                                       / 'tools/build_android.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            for name in ('android', 'pygame_ce'):
                path = root / 'android/recipes' / name / '__init__.py'
                path.parent.mkdir(parents=True)
                path.write_text('initial recipe')
            storage = root / 'cache'
            with patch.object(module, 'ROOT', root):
                module.prepare_recipe_cache(storage)
                files = {}
                for name in ('android-sdl2', 'pygame_ce', 'png', 'android_support'):
                    path = storage / 'build/other_builds' / name / 'compiled'
                    path.parent.mkdir(parents=True)
                    path.write_text('compiled')
                    files[name] = path
                installed = storage / 'build/python-installs/shshd/arm64-v8a/pygame'
                installed.mkdir(parents=True)
                (installed / 'surface.so').write_bytes(b'compiled fixture')
                module.prepare_recipe_cache(storage)
                self.assertTrue(all(p.exists() for p in files.values()))
                (root / 'android/recipes/pygame_ce/__init__.py').write_text('edited recipe')
                module.prepare_recipe_cache(storage)
                self.assertFalse(files['pygame_ce'].exists())
                self.assertFalse(installed.exists())
                for name in ('android-sdl2', 'png', 'android_support'):
                    self.assertTrue(files[name].exists())
