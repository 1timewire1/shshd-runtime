"""shshd-runtime: a crash or a freeze is offered as a report at the next start (crash_watch.py; owner, 2026-12-28)."""
import base64
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import pygame

from exp_runtime import crash_watch, problem_report
from exp_runtime.crash_watch import CRASHED, ENDED, FROZE, CrashWatch, how_it_ended

SOURCE = os.pathsep.join(path for path in sys.path if path)


def run(**more):
    return dict(dict(state='running', version='1', boot=1000.0, sign_in=5, pid=7), **more)


def ended(dump='', reason=None, **more):
    return how_it_ended(run(**more), dump, boot=1003.0, sign=5, version='1', exit_reason=reason)


class HowTests(unittest.TestCase):
    def test_a_run_left_running_ended_by_itself(self):
        self.assertEqual(ended(), ENDED)
        self.assertEqual(ended('Windows fatal exception: access violation'), CRASHED)
        self.assertEqual(ended('Fatal Python error: Segmentation fault'), CRASHED)
        self.assertEqual(ended('Timeout (0:00:10)!\nThread 1'), FROZE)
        self.assertEqual(ended(state='failed'), CRASHED)

    def test_the_system_or_an_update_closing_it_is_nothing(self):
        for more in (dict(state='away'), dict(boot=10.0), dict(sign_in=4), dict(version='0')):
            self.assertIsNone(ended('Timeout (0:00:10)!', **more), more)

    def test_androids_word_decides_unless_it_stood_still(self):
        self.assertIsNone(ended(reason=(10, 'closed by the user')))
        self.assertEqual(ended('Timeout (0:00:10)!', reason=(10, 'closed by the user')), FROZE)
        self.assertEqual(ended(reason=(5, 'native crash')), CRASHED)
        self.assertEqual(ended(reason=(3, 'low memory')), ENDED)


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.watches = []
        self.addCleanup(lambda: [watch.end() for watch in self.watches])

    def watch(self, **more):
        self.watches.append(CrashWatch(self.folder, **more))
        return self.watches[-1]

    def lost(self, watch):
        """`watch`'s process gone, its files as they were."""
        watch._disarm()
        crash_watch.faulthandler.disable()
        watch.stream.close()
        watch.stream = None
        self.watches.remove(watch)

    def test_a_usual_close_leaves_nothing(self):
        self.watch().end()
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertIsNone(self.watch().stopped)

    def test_a_lost_run_is_asked_about_until_answered(self):
        app = SimpleNamespace(screen='game', game_title='Surviving High School', shell=None, library=SimpleNamespace(directory='L', game_id='shs'),
                              game=SimpleNamespace(session=SimpleNamespace(scene=25002, pending=SimpleNamespace(name='choice'), resources=SimpleNamespace(
                                  record=dict(id='ab' * 32, titles=['My Story'], pack_id=9)))))
        watch = self.watch()
        watch.beat(app)
        self.lost(watch)
        with self.assertLogs(level='WARNING'):
            watch = self.watch()
        self.assertEqual((watch.stopped['ended'], watch.stopped['place']['episode'], watch.stopped['place']['step']), (ENDED, 'My Story', 'choice'))
        watch.end()                                         # (closed without an answer: it asks again)
        watch = self.watch()
        self.assertIsNotNone(watch.stopped)
        watch.answered()
        watch.end()
        self.assertIsNone(self.watch().stopped)

    def test_not_now_is_quiet_for_a_day(self):
        self.lost(self.watch())
        with self.assertLogs(level='WARNING'):
            self.watch().answered(declined=True)
        for hours, asked in ((1, False), (25, True)):
            self.lost(self.watches[-1])
            with mock.patch.object(crash_watch.time, 'time', return_value=time.time() + hours * 3600), \
                    mock.patch.object(crash_watch, 'boot_time', return_value=None), self.assertLogs(level='WARNING'):
                self.assertEqual(self.watch().stopped is not None, asked, hours)

    def test_away_is_never_a_crash_and_back_is_watched_again(self):
        watch = self.watch()
        watch.away()
        self.lost(watch)
        watch = self.watch()
        self.assertIsNone(watch.stopped)
        watch.away()
        watch.back()
        self.lost(watch)
        with self.assertLogs(level='WARNING'):
            self.assertIsNotNone(self.watch().stopped)

    def test_a_folder_that_cannot_be_written_never_stops_the_app(self):
        (self.folder / 'file').write_text('x')
        with self.assertLogs(level='WARNING'):
            watch = CrashWatch(self.folder / 'file')
        watch.beat(SimpleNamespace())
        watch.away()
        watch.back()
        watch.end()

    def in_a_process(self, code):
        script = ('import sys; sys.path[:0] = sys.argv[2].split(";"); from exp_runtime import crash_watch as c, test_channel; '
                  'from types import SimpleNamespace as N; c.STILL_S = 1; w = c.CrashWatch(sys.argv[1]); '
                  'app = N(tick=lambda elapsed: None); import time; ' + code)
        return subprocess.run([sys.executable, '-c', script, str(self.folder), SOURCE.replace(os.pathsep, ';')], timeout=60,
                              capture_output=True, text=True, env=dict(os.environ, SDL_VIDEODRIVER='dummy'))

    def test_a_real_crash_and_a_real_freeze_leave_their_record(self):
        poke = 'test_channel.Commands(None, app).do_poke({!r}); time.sleep(.6); '
        for words, after, kind in (('crash', 'app.tick(0)', CRASHED),
                                   ('freeze 2.5', 'app.tick(0); import os; os._exit(3)', FROZE)):
            result = self.in_a_process(poke.format(words) + after)
            self.assertNotEqual(result.returncode, 0, result.stderr)
            with self.assertLogs(level='WARNING'):
                watch = self.watch()
            self.assertEqual(watch.stopped['ended'], kind, result.stderr[-500:])
            self.assertIn('test_channel.py', watch.stopped['dump'])
            watch.answered()
            watch.end()

    def test_standing_still_and_going_on_is_only_logged(self):
        result = self.in_a_process('time.sleep(1.6); w.beat(N(screen="main")); print(c.DUMP_NAME, w.dump_path.stat().st_size, flush=True); '
                                   'import os; os._exit(3)')
        self.assertIn('last-crash.txt 0', result.stdout)
        self.assertIn('drew nothing', result.stderr)
        with self.assertLogs(level='WARNING'):
            self.assertEqual(self.watch().stopped['ended'], ENDED)


class ReportTests(unittest.TestCase):
    def test_the_report_has_the_last_place_the_record_and_the_save_without_names(self):
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder) / 'lib'
            (library / 'saves').mkdir(parents=True)
            (library / 'player.json').write_text(json.dumps(dict(names={'$USR': 'Patricia'})), encoding='utf-8')
            (library / 'saves' / ('ab' * 32 + '.shs-auto.json')).write_text(
                json.dumps(dict(engine=dict(strings={'$USR': 'Patricia'}, last_input=''), vm={}, history=[])), encoding='utf-8')
            (Path(folder) / 'shshd-runtime.log').write_text('Patricia was here\n', encoding='utf-8')
            stopped = dict(ended=FROZE, dump='Timeout (0:00:10)!\n  File "C:\\Users\\someone\\x.py"', error=r'Denied: C:\Users\someone\x.py',
                           reason=r'closed by D:\Users\someone\y.exe', version='1.2',
                           place=dict(library=str(library), record='ab' * 32, episode='My Story', scene=3, game='Cause of Death', screen='game'))
            with self.assertLogs(level='WARNING'):
                report = problem_report.build_stopped(SimpleNamespace(game=None, library=None, screen='main'), folder, stopped, 'It hung')
        self.assertEqual((report['game'], report['comment'], report['story']['episode'], report['story']['scene']),
                         ('Cause of Death', 'It hung', 'My Story', 3))
        self.assertEqual((report['story']['error'], report['story']['system_says']),
                         ('The app froze (Denied: <folder>/x.py)', 'closed by <folder>/y.exe'))
        self.assertEqual(report['story']['save'], 'the last autosave')
        self.assertIn('Timeout', report['log'].split('--- the log ---')[0])
        self.assertIn('$USR was here', report['log'])
        text = json.dumps(report) + gzip.decompress(base64.b64decode(report['save'])).decode()
        for private in ('Patricia', 'someone'):
            self.assertNotIn(private, text)

    def test_a_long_record_still_fits(self):
        stopped = dict(ended=CRASHED, dump='x' * crash_watch.DUMP_MOST)
        with tempfile.TemporaryDirectory() as folder, self.assertLogs(level='WARNING'):
            (Path(folder) / 'shshd-runtime.log').write_text('line\n' * 20_000, encoding='utf-8')
            report = problem_report.build_stopped(SimpleNamespace(game=None, library=None), folder, stopped)
        self.assertLessEqual(len(report['log']), problem_report.LOG_MOST)


class OfferTests(unittest.TestCase):
    def setUp(self):
        from exp_runtime.application import Application
        pygame.display.init()
        pygame.font.init()
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.app = Application(audio=False, check_updates=False, library_root=Path(self.folder) / 'libraries',
                               settings_path=Path(self.folder) / 'settings.json')
        self.addCleanup(self.app.close)
        self.app.data_folder = self.folder
        self.watch = SimpleNamespace(stopped=dict(ended=FROZE, place=dict(episode='My Story')), beat=lambda app: None, answers=[])

        def answered(declined=False):
            self.watch.stopped = None
            self.watch.answers.append(declined)
        self.watch.answered = answered
        self.app.crash_watch = self.watch

    def page(self):
        for _ in range(40):
            self.app.tick(16)
            self.app.render()
        return self.app.report

    def test_the_offer_opens_once_and_not_now_is_kept(self):
        page = self.page()
        self.assertEqual(page.stage, 'offer')
        self.assertIn('stopped responding last time, in "My Story"', page.text)
        self.assertEqual([command for _, command in page.buttons], [('later',), ('start',)])
        page.command(('later',))
        self.assertEqual(self.watch.answers, [True])
        self.assertIsNone(self.page())

    def test_it_waits_while_something_else_asks_and_escape_is_not_now(self):
        self.app.message = 'Something'
        self.assertIsNone(self.page())
        self.app.message = ''
        self.app.report_transport = None
        self.page().event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode=''))
        self.assertEqual(self.watch.answers, [True])

    def test_it_goes_as_a_report_without_a_picture(self):
        sent = []
        page = self.page()
        page.outbox = SimpleNamespace(address='x', submit=lambda report, files: sent.append((report, list(files))), outcomes={})
        page.command(('start',))
        self.page()
        self.assertEqual((page.stage, page.picture), ('write', None))
        self.assertNotIn(('shot',), [command for _, command in page.buttons])
        page.command(('back',))
        self.assertEqual(page.stage, 'offer')
        page.command(('start',))
        page.command(('send',))
        self.assertEqual((page.stage, self.watch.answers), ('sending', [False]))
        report, files = sent[0]
        self.assertEqual((report['story']['episode'], files, 'picture' in report), ('My Story', [], False))


if __name__ == '__main__':
    unittest.main()
