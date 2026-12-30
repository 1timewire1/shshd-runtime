"""The test channel's on and off, its connections and its commands (the 2026-12 audit's TC findings)."""
import base64
import importlib.util
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime import channel_gate, launcher
from test_test_channel import free_port


def app(**values):
    return SimpleNamespace(**dict(dict(screen='main', shell=None, message='', busy=False, progress_text='', game=None, state=None),
                                  **values))


class GateTests(unittest.TestCase):
    """TC-3, TC-5, TC-13: who can switch it on, and one test for the channel and for dev-modules."""

    def on(self, platform='win32', android=None, variable=None, key=None):
        """The port, on `platform` (`android`: a debug build or not)."""
        env = {name: value for name, value in dict(SHSHD_TEST_CHANNEL=variable, ANDROID_ARGUMENT=None if android is None else 'x').items()
               if value is not None}
        with patch.dict(os.environ), patch.object(channel_gate.sys, 'platform', platform), \
                patch.object(channel_gate, 'debuggable', return_value=bool(android)):
            for name in ('SHSHD_TEST_CHANNEL', 'ANDROID_ARGUMENT'):
                os.environ.pop(name, None)
            os.environ.update(env)
            return channel_gate.channel_port(key), channel_gate.channel_key_port(key)

    def test_a_computer_takes_only_the_variable(self):
        for platform in ('win32', 'darwin', 'linux'):
            self.assertEqual(self.on(platform), (None, None))
            self.assertEqual(self.on(platform, key=47920), (None, None))
            self.assertEqual(self.on(platform, variable='47921', key=47920), (47921, None))

    def test_android_needs_a_debug_build_and_the_ipad_takes_the_key(self):
        self.assertEqual(self.on('linux', android=True, variable='47921'), (47921, None))
        self.assertEqual(self.on('linux', android=True, key=47920), (47920, 47920))
        self.assertEqual(self.on('linux', android=False, variable='47921', key=47920), (None, None))
        self.assertEqual(self.on('ios', key=47920), (47920, 47920))
        self.assertEqual(self.on('ios'), (None, None))

    def test_a_release_build_or_an_unknown_one_is_not_a_debug_build(self):
        with self.assertLogs(level='WARNING'):
            self.assertFalse(channel_gate.debuggable())             # (no Android here)
        for flags, debug in ((0x2, True), (0x8, False)):
            info = SimpleNamespace(flags=flags)
            activity = SimpleNamespace(mActivity=SimpleNamespace(getApplicationInfo=lambda: info))
            with patch.dict(sys.modules, jnius=SimpleNamespace(autoclass=lambda name: activity)):
                self.assertIs(channel_gate.debuggable(), debug)

    def test_a_value_that_is_no_port_leaves_it_off(self):
        for value in ('70000', '0', '80', '99999999999', '\u00b2', '-1', 'yes'):
            with self.subTest(value), self.assertLogs(level='WARNING'):
                self.assertEqual(self.on(variable=value), (None, None))
        for key in (0, 1, -5, 70000, True, '47920', None, 47920.0):
            self.assertEqual(self.on('ios', key=key), (None, None), key)

    def test_dev_modules_load_only_with_the_channels_own_key(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(launcher, 'user_data_directory', lambda: Path(folder)), \
                patch.object(sys, 'path', list(sys.path)):
            (Path(folder) / 'dev-modules').mkdir()
            for key, platform, loads in ((0, 'ios', False), (1, 'ios', False), (47920, 'win32', False), (47920, 'ios', True)):
                (Path(folder) / 'settings.json').write_text(json.dumps(dict(test_channel=key)))
                with self.subTest(key=key, platform=platform), patch.dict(os.environ), patch.object(channel_gate.sys, 'platform', platform):
                    os.environ.pop('ANDROID_ARGUMENT', None)
                    self.assertIs(launcher.install_dev_modules(), loads)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class ConnectionTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime import test_channel
        self.module = test_channel
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.port = free_port()
        self.channel = test_channel.TestChannel(self.port, self.root / 'data' / 'test-shots')
        self.addCleanup(self.channel.server.close)
        self.app = app()

    def connect(self):
        connection = socket.create_connection(('127.0.0.1', self.port), timeout=30)
        stream = connection.makefile('rw', encoding='utf-8', newline='\n')
        self.addCleanup(connection.close)
        self.addCleanup(stream.close)
        return connection, stream

    def poll_until(self, done, seconds=30):
        end = time.time() + seconds
        while not done() and time.time() < end:
            self.channel.poll(self.app)
            time.sleep(.002)
        self.assertTrue(done())

    def ask(self, stream, *lines):
        """The replies to `lines`, sent together; the app polls meanwhile."""
        replies = []

        def read():
            for _ in lines:
                replies.append(json.loads(stream.readline() or 'null'))
        for line in lines:
            stream.write(line + '\n')
        stream.flush()
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        self.poll_until(lambda: not reader.is_alive())
        return replies

    def test_a_second_app_cannot_listen_on_the_port(self):
        handlers = len(logging.getLogger().handlers)
        with self.assertRaises(OSError):
            self.module.TestChannel(self.port, self.root)
        self.assertEqual(len(logging.getLogger().handlers), handlers)

    def test_a_web_pages_request_runs_nothing(self):
        connection, stream = self.connect()
        stream.write('POST / HTTP/1.1\nHost: 127.0.0.1\nContent-Length: 5\n\nquit\n')
        stream.flush()
        self.assertEqual(stream.readline(), '')                     # (closed, without a word)
        self.assertTrue(self.channel.requests.empty())

    def test_a_line_without_an_end_and_a_crowd_are_turned_away(self):
        with patch.object(self.module, 'MAX_LINE', 64):
            connection, stream = self.connect()
            connection.sendall(b'log ' + b'x' * 200)
            self.assertEqual(connection.recv(100), b'')
        self.assertTrue(self.channel.requests.empty())
        crowd = [self.connect() for _ in range(self.module.MAX_CONNECTIONS)]
        self.poll_until(lambda: not self.channel.places._value)
        extra, _ = self.connect()
        self.assertEqual(extra.recv(100), b'')
        crowd[0][1].close()
        crowd[0][0].close()
        self.poll_until(lambda: self.channel.places._value)
        self.assertTrue(self.ask(self.connect()[1], 'ping')[0]['ok'])

    def test_cancel_ends_a_command_and_no_wait_is_endless(self):
        _, first = self.connect()
        _, second = self.connect()
        for command in ('wait nan', 'wait inf', 'wait 1e12', 'wait -1'):
            self.assertIn('a time from 0 to', self.ask(first, command)[0]['error'])
        first.write('wait 60\n')
        first.flush()
        self.poll_until(lambda: self.channel.job is not None)
        self.assertEqual(self.ask(second, 'cancel'), [dict(ok=True, cancelled=True)])
        self.poll_until(lambda: self.channel.job is None)
        self.assertEqual(json.loads(first.readline()), dict(ok=False, error='cancelled'))
        self.assertTrue(self.ask(second, 'ping')[0]['ok'])
        self.assertEqual(self.ask(second, 'cancel'), [dict(ok=True, cancelled=False)])

    def test_a_command_given_up_on_does_not_run_later(self):
        _, stream = self.connect()
        with patch.object(self.module, 'REPLY_TIMEOUT_S', .05), patch.object(self.module.Commands, 'do_quit') as quits:
            stream.write('quit\n')
            stream.flush()
            self.assertEqual(json.loads(stream.readline())['error'], 'timed out')       # (the app never took it)
            self.channel.poll(self.app)
        quits.assert_not_called()

    def test_a_hold_goes_with_its_connection(self):
        connection, stream = self.connect()
        self.assertTrue(self.ask(stream, 'hold on')[0]['held'])
        self.assertEqual(self.channel.elapsed(16), 0)
        _, other = self.connect()
        self.ask(other, 'ping')
        other.close()
        self.assertTrue(self.channel.held)
        stream.close()
        connection.shutdown(socket.SHUT_RDWR)
        self.poll_until(lambda: not self.channel.held)
        self.assertEqual(self.channel.elapsed(16), 16)

    def test_files_stay_in_the_data_folder(self):
        import cProfile
        data = self.root / 'data'
        data.mkdir(exist_ok=True)
        commands = self.module.Commands(self.channel, self.app)
        word = base64.b64encode(b'x').decode()
        with patch.object(launcher, 'user_data_directory', lambda: data):
            for name in ('.', '', 'test-shots'):
                (data / 'test-shots').mkdir(exist_ok=True)
                self.assertFalse(commands.do_put(f'{name} {word}')['ok'], name)
            self.assertTrue(commands.do_put(f'a/b.txt {word}')['ok'])
        self.channel.profiler = cProfile.Profile()
        self.channel.profiler.enable()
        saved = Path(commands.do_profile('off save ../../escaped')['path'])
        self.assertEqual(saved, data / 'test-shots' / 'escaped.prof')
        self.assertEqual([path.name for path in self.root.iterdir()], ['data'])

    def test_an_import_waits_for_the_app_to_be_free(self):
        self.app.busy, self.app.job = True, object()
        taken = []
        self.app.import_paths = lambda paths: taken.append((self.app.busy, paths))
        job = self.module.Commands(self.channel, self.app).do_import(str(self.root))
        next(job)
        self.assertEqual(taken, [])
        self.app.busy, self.app.job = False, None
        with self.assertRaises(StopIteration) as done:
            while True:
                next(job)
        self.assertEqual(taken, [(False, [self.root])])
        self.assertTrue(done.exception.value['reached'])

    def test_options_opens_only_a_page_that_can_be_drawn(self):
        opened = []

        def text_lines(page):
            if page != 'help:0':
                raise KeyError(page)
            return 'A page', 'Its words'
        pause = SimpleNamespace(open=opened.append, text_lines=text_lines, state=SimpleNamespace(screen='x'), row_pages={}, text_pages={})
        commands = self.module.Commands(self.channel, app(library=object()))
        with patch.object(commands, '_main_options', return_value=SimpleNamespace(pause=pause)), \
                patch.object(commands, '_settled', side_effect=lambda seconds: iter(())):
            for page in ('foo:bar', 'help:99', 'x:', 'option:sound', 'options:sond', 'choice:nothing'):
                with self.assertRaises(StopIteration) as done:
                    next(commands.do_options(page))
                self.assertFalse(done.exception.value['ok'], page)
            self.assertEqual(opened, [])
            for page in ('help:0', 'choice:start_in', 'options:sound'):
                with self.assertRaises((StopIteration, TypeError)):         # (the stand-in's reply)
                    next(commands.do_options(page))
            self.assertEqual(opened, ['help:0', 'choice:start_in', 'options:sound'])


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class NoteTests(unittest.TestCase):
    """TC-4: a menu says the channel is on, and the chooser's Reset Settings takes the key away."""

    def test_the_menus_say_it_is_on(self):
        import pygame
        from exp_runtime.application import Application
        pygame.font.init()
        window = pygame.Surface((768, 1024))
        shown = SimpleNamespace(window=window, test_channel=None, _channel_note=None)
        Application.channel_note(shown)
        self.assertEqual(window.get_bounding_rect().size, (768, 1024))
        self.assertEqual(window.get_at((2, 2))[:3], (0, 0, 0))
        shown.test_channel = object()
        Application.channel_note(shown)
        self.assertGreater(window.get_at((2, 2))[0], 100)
        kept = shown._channel_note
        Application.channel_note(shown)
        self.assertIs(shown._channel_note, kept)                    # (made once)

    def test_reset_settings_takes_the_key_away(self):
        from exp_runtime.settings import AppSettings
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            path.write_text(json.dumps(dict(version=1, check_for_updates=False, test_channel=47920, mini_games=True)))
            settings = AppSettings(path)
            settings.set_start_in('shs')
            self.assertEqual(json.loads(path.read_text())['test_channel'], 47920)
            settings.forget_test_channel()
            kept = json.loads(path.read_text())
            self.assertNotIn('test_channel', kept)
            self.assertEqual((kept['mini_games'], kept['start_in']), (True, 'shs'))


class ToolTests(unittest.TestCase):
    """TC-15: a failed read of the iPad's settings was written back as a fresh install's."""

    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'tools' / 'test_channel.py'
        spec = importlib.util.spec_from_file_location('channel_tool', path)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)
        self.device, self.fail = dict(version=1, start_in='cod', test_channel=1), None

    def pmd3(self, _, verb, bundle, *paths):
        if verb == 'pull':
            if self.fail is not None:
                raise subprocess.CalledProcessError(1, 'pull', output='', stderr=self.fail)
            Path(paths[1]).write_text(json.dumps(self.device))
        else:
            self.device = json.loads(Path(paths[0]).read_text())

    def test_the_settings_are_kept_and_the_key_goes_in_and_out(self):
        with patch.object(self.tool, 'pmd3', self.pmd3):
            self.tool.ios_enable('app', 47920)
            self.assertEqual(self.device, dict(version=1, start_in='cod', test_channel=47920))
            self.tool.ios_enable('app', None)
            self.assertEqual(self.device, dict(version=1, start_in='cod'))

    def test_only_a_missing_file_is_a_fresh_install(self):
        with patch.object(self.tool, 'pmd3', self.pmd3):
            self.fail = 'ConnectionTerminatedError: the cable'
            with self.assertRaises(SystemExit) as stopped:
                self.tool.ios_enable('app', 47920)
            self.assertIn('nothing was changed', str(stopped.exception))
            self.assertEqual(self.device, dict(version=1, start_in='cod', test_channel=1))
            self.fail = 'pymobiledevice3.exceptions.AfcFileNotFoundError: No such file on the device: /Documents/x'
            self.tool.ios_enable('app', 47920)
            self.assertEqual(self.device, dict(version=1, check_for_updates=True, test_channel=47920))

    def test_a_forward_it_made_is_taken_away_and_one_already_there_stays(self):
        # audit TOOL-4: left in place, a later command meant for an app on this computer reached the phone's.
        for held in ('', 'phone tcp:47920 tcp:47920\n'):
            with patch.object(self.tool, 'adb') as adb:
                adb.return_value.stdout = held
                with self.tool.adb_forward('phone', 47920):
                    pass
                removed = [call.args for call in adb.call_args_list if '--remove' in call.args]
            self.assertEqual(removed, [] if held else [('phone', 'forward', '--remove', 'tcp:47920')])

    def test_it_stops_when_another_devices_app_answers(self):
        for reply, stops in (({'ok': True, 'platform': 'android'}, True), ({'ok': True, 'platform': 'desktop'}, False),
                             ({'ok': True}, False)):                    # (an app from before v1.3.0 doesn't say)
            with patch.object(self.tool, 'send', lambda port, commands: iter([('ping', reply)])):
                if stops:
                    with self.assertRaisesRegex(SystemExit, 'is the android one, not the desktop one'):
                        self.tool.meant_for(47920, 'desktop')
                else:
                    self.tool.meant_for(47920, 'desktop')

    def test_disable_on_android_takes_the_variable_out(self):
        with patch.object(self.tool, 'adb') as adb:
            self.tool.enable('phone', None)
            self.assertNotIn('echo', adb.call_args_list[0].args[2])
            self.tool.enable('phone', 47920)
            self.assertIn('echo SHSHD_TEST_CHANNEL=47920', adb.call_args_list[3].args[2])


if __name__ == '__main__':
    unittest.main()
