"""The desktop app opens once for each data folder (single_copy.py)."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from exp_runtime import single_copy
from exp_runtime.single_copy import AlreadyOpen, LOCK_NAME, hold

HOLDER = ('import sys\nfrom exp_runtime.single_copy import hold\nlock = hold(sys.argv[1])\n'
          'print("held", flush=True)\nsys.stdin.readline()\n')


class SingleCopyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def other_copy(self):
        process = subprocess.Popen([sys.executable, '-c', HOLDER, str(self.root)], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, text=True,
                                   env=dict(os.environ, PYTHONPATH=os.pathsep.join(path for path in sys.path if path)))

        def ended():
            process.kill()
            process.wait()
            process.stdin.close()
            process.stdout.close()
        self.addCleanup(ended)
        self.assertEqual(process.stdout.readline().strip(), 'held')
        return process

    def test_a_second_copy_is_refused_and_a_crash_leaves_nothing_behind(self):
        other = self.other_copy()
        with self.assertRaises(AlreadyOpen):
            hold(self.root, wait_s=0)
        other.kill()                                    # (as a crash, or Task Manager)
        lock = hold(self.root)
        self.assertIsNotNone(lock)
        lock.close()

    def test_a_copy_still_closing_is_waited_for(self):
        import threading
        lock = hold(self.root)
        threading.Timer(0.3, lock.close).start()
        begun = time.monotonic()
        again = hold(self.root, wait_s=30)
        self.assertLess(time.monotonic() - begun, 9)
        again.close()

    def test_another_data_folder_is_another_app(self):
        first, second = hold(self.root / 'a', wait_s=0), hold(self.root / 'b', wait_s=0)
        self.assertTrue(first and second)
        first.close(), second.close()

    def test_a_folder_that_cannot_be_locked_does_not_keep_the_app_shut(self):
        (self.root / 'file').write_text('')
        with self.assertLogs(level='WARNING'):
            self.assertIsNone(hold(self.root / 'file' / 'inside', wait_s=0))
        with patch.object(single_copy, '_lock', side_effect=OSError(95, 'not supported')), self.assertLogs(level='WARNING'):
            self.assertIsNone(hold(self.root, wait_s=0))

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_the_app_says_so_and_never_opens(self):
        from exp_runtime import application, launcher
        lock = hold(self.root)
        with (patch.object(launcher, 'user_data_directory', return_value=self.root), patch.object(launcher, 'install_dev_modules'),
              patch.object(application.safety, 'install_log'),
              patch.object(application.safety, 'install_hooks'), patch.object(application, 'Application') as app,
              patch.object(single_copy.hold, '__kwdefaults__', dict(wait_s=0)), patch.object(single_copy, 'tell', Mock()) as tell):
            application.main([])
            app.assert_not_called()
            tell.assert_called_once_with()
            lock.close()
            application.main([])
            app.return_value.run.assert_called_once_with()
            hold(self.root, wait_s=0).close()           # (let go as the app ended)

    def test_the_message_uses_the_systems_box_and_a_run_without_a_screen_only_logs(self):
        windows, pygame = Mock(), Mock()
        with (patch('ctypes.windll', windows, create=True), patch.dict(sys.modules, pygame=pygame),
              self.assertLogs(level='WARNING')):
            with patch.dict(os.environ, SDL_VIDEODRIVER='dummy'):
                single_copy.tell()
            windows.user32.MessageBoxW.assert_not_called()
            pygame.display.message_box.assert_not_called()
            with patch.dict(os.environ):
                os.environ.pop('SDL_VIDEODRIVER', None)
                single_copy.tell()
        box = windows.user32.MessageBoxW if os.name == 'nt' else pygame.display.message_box
        self.assertIn(single_copy.MESSAGE, box.call_args.args)


if __name__ == '__main__':
    unittest.main()
