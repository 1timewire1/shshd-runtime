"""The maintainer's tools: what they refuse to write (audit TOOL-2, 5, 8) and the desktop builds' version details (BLD-12)."""
import importlib.util
import io
import plistlib
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'


def tool(name):
    """A tool, loaded as `python tools/NAME.py` finds its neighbours."""
    spec = importlib.util.spec_from_file_location(f'tool_{name}', TOOLS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, 'path', [str(TOOLS), *sys.path]):
        spec.loader.exec_module(module)
    return module


class TableTests(unittest.TestCase):
    def test_check_compares_and_writes_nothing(self):
        table = tool('_table')
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as said:
            path = Path(folder) / 'lines_data.py'
            with self.assertRaisesRegex(SystemExit, 'out of date'):
                table.write(path, 'A = 1\n', check=True)
            self.assertFalse(path.exists())
            table.write(path, 'A = 1\nB = 2\n')
            table.write(path, 'A = 1\nB = 2\n', check=True)
            for text in ('A = 1\nB = 3\n', 'A = 1\n'):
                with self.assertRaisesRegex(SystemExit, 'lines_data.py is out of date'):
                    table.write(path, text, check=True)
            self.assertIn('held 2: B = 2', said.getvalue())
            self.assertEqual(path.read_text(), 'A = 1\nB = 2\n')

    def test_a_tool_that_writes_what_ships_takes_this_checkouts_packages(self):
        for path in TOOLS.glob('*.py'):
            text = path.read_text(encoding='utf-8')
            if re.search(r'^OUTPUT = .*packages/|encode_exp|\bstore\.(clear|add|write|mark)', text, re.M) and 'exp_runtime' in text:
                first = re.search(r'^ *from exp_runtime|^from export_art_catalog', text, re.M)
                before = text[:first.start()] if first else text
                with self.subTest(path.name):
                    self.assertRegex(before, r'import _checkout|sys\.path')


class TwinMapTests(unittest.TestCase):
    HELD = "TWINS = {'a': ('h', 1, 2, ('E',)), 'b': ('i', 1, 2)}\nCOVERAGE = {'e': (1,)}\nSD_OF = {'h': ('a',)}\n"

    def test_a_map_that_lost_rows_is_told(self):
        try:
            losses = tool('export_hd_twin_map').losses
        except ImportError as error:
            self.skipTest(str(error))
        self.assertEqual(losses(self.HELD, self.HELD), [])
        self.assertEqual(losses(self.HELD, self.HELD.replace("'b'", "'b': ('i', 1, 2), 'c'")), [])
        self.assertEqual(losses(self.HELD, self.HELD.replace(", ('E',)", '')), ['TWINS: 1 pairs lost their effect, a first'])
        self.assertEqual(losses(self.HELD, self.HELD.replace("SD_OF = {'h': ('a',)}\n", '').replace("{'e': (1,)}", '{}')),
                         ['COVERAGE: 1 of 1 rows gone, e first', 'SD_OF: 1 of 1 rows gone, h first'])


class DesktopVersionTests(unittest.TestCase):
    def test_the_mac_app_says_its_version_and_is_signed_again(self):
        build = tool('build_desktop')
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build.subprocess, 'run') as run:
            app = Path(folder) / 'SHSHD Runtime.app'
            (app / 'Contents').mkdir(parents=True)
            path = app / 'Contents/Info.plist'
            path.write_bytes(plistlib.dumps(dict(CFBundleShortVersionString='0.0.0', CFBundleIdentifier='x')))
            build.set_bundle_version(app, '1.3.0')
            info = plistlib.loads(path.read_bytes())
        self.assertEqual((info['CFBundleShortVersionString'], info['CFBundleVersion'], info['CFBundleIdentifier']),
                         ('1.3.0', '1.3.0', 'x'))
        self.assertEqual(run.call_args.args[0][:4], ['codesign', '--force', '--deep', '--sign'])

    @unittest.skipUnless(sys.platform == 'win32' and importlib.util.find_spec('PyInstaller'), 'needs PyInstaller on Windows')
    def test_the_windows_details_are_ones_pyinstaller_reads(self):
        from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file
        build = tool('build_desktop')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'version_info.txt'
            path.write_text(build.version_info('1.3.0', 'SHSHD Runtime'), encoding='utf-8')
            info = load_version_info_from_text_file(str(path))
        self.assertEqual((info.ffi.fileVersionMS, info.ffi.fileVersionLS), (1 << 16 | 3, 0))
        self.assertIn("StringStruct('ProductVersion', '1.3.0')", str(info).replace('u\'', "'"))


if __name__ == '__main__':
    unittest.main()
