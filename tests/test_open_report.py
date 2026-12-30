"""tools/open_report.py: a report's bug told apart, its episode found and played on a copy (ROADMAP 3.82; owner, 2026-12-28)."""
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
import open_report                                                                              # noqa: E402
sys.path.remove(str(TOOLS))

CRASH = '''--- the crash record of the run before ---
Fatal Python error: Segmentation fault

Thread 0x0001 (most recent call first):
  File "/a/exp_runtime/audio.py", line 3 in play

Current thread 0x0002 (most recent call first):
  File "C:\\\\Lib\\\\pygame.py", line 9 in blit
  File "C:\\\\x\\\\exp_runtime\\\\desktop.py", line {line} in draw_panel
--- the log ---
'''
TRACE = '''2026-12-28 21:04:22,431 ERROR Caught in tick (game): KeyError: {key}
Traceback (most recent call last):
  File "/x/exp_runtime/application.py", line 5, in tick
    work()
  File "/x/exp_runtime/runtime.py", line {line}, in advance
    ~~~^^
  File "/x/exp_runtime/runtime.py", line 8, in <lambda>
KeyError: {key}
2026-12-28 21:04:23,000 WARNING after
'''


def report(number, error='', log='', **facts):
    return dict(number=number, comment='', facts=dict(facts, **({'error': error} if error else {})), log=log)


class BugTests(unittest.TestCase):
    def test_a_crash_goes_by_the_thread_that_failed(self):
        self.assertEqual(open_report.bug(report(1, 'The app crashed', CRASH.format(line=7))), 'The app crashed, in desktop.py draw_panel')
        froze = CRASH.format(line=7).replace('Current thread', 'Thread')            # (a freeze names none: the main one, told last)
        self.assertEqual(open_report.bug(report(1, 'The app froze', froze)), 'The app froze, in desktop.py draw_panel')

    def test_an_error_goes_by_its_kind_and_place(self):
        self.assertEqual(open_report.bug(report(1, "Something went wrong", TRACE.format(key=3, line=9))), 'KeyError, in runtime.py advance')
        self.assertEqual(open_report.bug(report(1, 'Resource 25103 is missing')), 'Resource # is missing')
        self.assertEqual(open_report.bug(report(1, log=TRACE.format(key=3, line=9))), '')

    def test_reports_of_one_bug_stand_together_the_commonest_first(self):
        found = open_report.grouped([report(1), report(2, 'x', TRACE.format(key=3, line=9)), report(3),
                                     report(4, 'x', TRACE.format(key=55, line=10))])
        self.assertEqual([(bool(what), [one['number'] for one in reports]) for what, reports in found],
                         [(True, [2, 4]), (False, [1]), (False, [3])])


class CopyTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library = self.folder / 'library'
        for name in ('content/a.exp', 'saves/a.shs-auto.json', 'player.json', 'library.json', 'library.json.before-x', 'thumbs/a.png'):
            path = self.library / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)

    def test_the_copy_has_the_content_and_nothing_of_the_players(self):
        copy = open_report.scratch(self.library, self.folder / 'app' / 'library')
        self.assertEqual(sorted(path.relative_to(copy).as_posix() for path in copy.rglob('*') if path.is_file()),
                         ['content/a.exp', 'library.json', 'thumbs/a.png'])
        (copy / 'library.json').write_text('changed')
        (copy / 'content/a.exp').unlink()
        open_report.scratch(self.library, copy)                     # (its own copy: made afresh)
        self.assertEqual((self.library / 'library.json').read_text(), 'library.json')
        self.assertEqual((self.library / 'content/a.exp').read_text(), 'content/a.exp')

    def test_a_folder_it_did_not_make_is_never_cleared(self):
        with self.assertRaises(SystemExit):
            open_report.scratch(self.folder / 'elsewhere', self.library)
        self.assertTrue((self.library / 'player.json').is_file())

    def test_the_index_finds_a_file_in_an_archive_and_checks_it(self):
        import hashlib
        import io
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, 'w') as archive:
            archive.writestr('b/c.exp', b'CSPUD one')
        with zipfile.ZipFile(self.folder / 'a.zip', 'w') as archive:
            archive.writestr('inner.zip', inner.getvalue())
        sha = hashlib.sha256(b'CSPUD one').hexdigest()
        place = f'{self.folder / "a.zip"}!inner.zip!b/c.exp'
        for name, wanted in ((sha, b'CSPUD one'), ('0' * 64, None)):
            with mock.patch.object(open_report, 'known', return_value={name: dict(kind='episode', places=['gone.exp', place])}):
                self.assertEqual(open_report.from_index('index', lambda found, _entry, name=name: found == name), wanted)

    def test_a_hostile_reports_text_is_plain_and_its_id_is_whole(self):
        body = '```text\nIt \x1b[2K\x1b]52;c;x\x07\u202efroze\n```\n\n```text\nepisode: A\x1b[1A\nid: a\npack_file: ' + 'ab' * 8 + '\n```'
        report = open_report.parsed(dict(number=1, body=body))      # (audit REP-11, REP-12)
        self.assertEqual((report['facts'].get('id'), report['facts']['pack_file']), (None, 'ab' * 8))
        with mock.patch('builtins.print') as shown:
            open_report.say('\n'.join(open_report.summary(report)))
        told = shown.call_args.args[0]
        self.assertIn('froze', told)
        for one in '\x1b\x07\u202e':
            self.assertNotIn(one, told)

    def test_an_oversized_save_is_refused(self):
        path = self.folder / 'save.json.gz'
        state = dict(format='shs-runtime-save', a=1)
        for junk in (b'{"a": 1}', b'[]', b'[' * 90_000, b'x'):
            path.write_bytes(gzip.compress(junk))
            with self.assertRaises(SystemExit):
                open_report.saved_state(path)
        path.write_bytes(gzip.compress(json.dumps(state).encode()))
        self.assertEqual(open_report.saved_state(path), state)
        self.assertIsNone(open_report.saved_state(self.folder / 'none.gz'))
        with mock.patch.object(open_report, 'SAVE_MOST', 3), self.assertRaises(SystemExit):
            open_report.saved_state(path)


if __name__ == '__main__':
    unittest.main()
