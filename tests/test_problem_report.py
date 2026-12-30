"""Report a Problem (problem_report.py, desktop_report.py, tools/report_relay; ROADMAP 3.82)."""
import base64
from concurrent.futures import Future
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import urllib.error
import urllib.request
import zipfile

import pygame

from exp_runtime import desktop_report, graphics, problem_report, safety
from exp_runtime.application import Application
from exp_runtime.desktop_app_hd import AppScreens
from exp_runtime.desktop_report import BACK, FIELD, KEY, NAME, OK, SEND, SHOT, ReportPage, field_lines
from exp_runtime.gamepad import key_event
from exp_runtime.problem_report import LATER, REFUSED, SENT, Outbox, build, outcome, scrubbed, without_names
from exp_runtime.settings import AppSettings

RELAY = Path(__file__).resolve().parents[1] / 'tools' / 'report_relay'


def text(value):
    return SimpleNamespace(type=pygame.TEXTINPUT, text=value)


class Settings(SimpleNamespace):
    def __init__(self):
        super().__init__(preferences={}, aspect_ratio=None, report_name='')

    def set_report_name(self, name):
        self.report_name = name.strip()


def stand_in(**more):
    app = SimpleNamespace(
        screen='main', game=None, game_title='Surviving High School', state=None, library=None, active=True, viewport=None,
        window=pygame.Surface((540, 720)), settings=Settings(), report_draft='', report=None,
        menu_frame=lambda: (768, 1024), menu_top_pad=lambda _h: 0, menu_bottom_pad=lambda _h: 0, app_screens=AppScreens(),
        cancel_pointer=lambda: None, _click_sound=lambda: None, picker_point=lambda pos: pos)
    vars(app).update(more)
    return app


class ContentsTests(unittest.TestCase):
    def test_folders_addresses_and_emails_are_taken_out(self):
        for told, left in ((r'C:\Users\Pat Lee\AppData', '<folder>'), (r"'C:\\Users\\Pat O'Brien'", "'<folder>'"),
                           ('/home/pat', '<folder>'), ('/Users/pat/Library/x.exp', '<folder>/x.exp'),
                           (r"denied: 'C:\\Users\\Pat Lee\\AppData\\Local\\SHSHD Runtime\\settings.json'",
                            r"denied: '<folder>/SHSHD Runtime\\settings.json'"),
                           (r'D:\Pat Lee stuff\lib\content\ab12.exp: 3/4 done', r'<folder>/content\ab12.exp: 3/4 done'),
                           (r'C:\Users\Pat\OneDrive - Some Firm\x.exp', '<folder>/x.exp'), (r'\\NAS\home\Pat Lee\x.exp', '<folder>/x.exp'),
                           ('/run/media/pat/USB/x.zip', '<folder>/x.zip'), ("/Volumes/Pat's Drive/a/x.zip", '<folder>/x.zip'),
                           ('file:///home/pat/x.exp', '<folder>/x.exp'),
                           ('from C:/Pat Lee/x.exp to D:/Pat Lee/y.exp', 'from <folder>/x.exp to <folder>/y.exp'),
                           (r'C:\Users\pat.lee', '<folder>'), (r'D:\stuff\pat.lee', '<folder>'),
                           ('/var/mobile/Containers/Data/Application/0A1B/Documents/x.exp', '<folder>/x.exp')):
            self.assertEqual(scrubbed(told, ()), left, told)
        for told in ('https://github.com/a/b/c.exp', 'and/or 12/29, SHS / CoD', '2026-12-29 16:02:29,123 WARNING x', 'foo::bar',
                     r'File "exp_runtime\vm.py", line 3, in _push'):
            self.assertEqual(scrubbed(told, ()), told)
        for address in ('fe80::1c2d:33ff%wlan0', '2a02:8109:1:2:3:4:5:6', '::1', '::ffff:192.168.1.4'):
            self.assertEqual(scrubbed(f"('{address}', 4)", ()), "('<address>', 4)")
        self.assertEqual(scrubbed('pat on PAT-PC, a patch', {'Pat', 'PAT-PC'}), '<account> on <account>, a patch')

    def test_a_bug_is_still_found_by_its_function(self):
        sys.path.insert(0, str(RELAY.parent))
        self.addCleanup(sys.path.remove, str(RELAY.parent))
        import open_report
        trace = r'File "C:\Users\Pat Lee\app\exp_runtime\creator\vm.py", line 211, in _push'
        self.assertEqual(scrubbed(trace, ()), r'File "<folder>/exp_runtime\creator\vm.py", line 211, in _push')
        self.assertEqual(open_report.our_frame(scrubbed(trace, ())), 'vm.py _push')

    def test_an_everyday_word_is_no_account_name(self):
        with mock.patch.object(problem_report.getpass, 'getuser', lambda: 'Admin'), \
                mock.patch.object(problem_report.platform, 'node', lambda: 'Pat-PC'), \
                mock.patch.object(problem_report.Path, 'home', lambda: Path('/home/al')):
            self.assertEqual(problem_report.account_names(), {'Pat-PC'})
            with mock.patch.object(problem_report, 'system', lambda: 'Android'):
                self.assertEqual(problem_report.account_names(), frozenset())

    def test_addresses_and_emails_are_taken_out(self):
        self.assertEqual(scrubbed('to 192.168.1.20:4794 from a.b@c.org'), 'to <address>:4794 from <email>')
        self.assertEqual(scrubbed('version 1.2.3, 3 of 4'), 'version 1.2.3, 3 of 4')

    def test_typed_names_become_their_keys(self):
        self.assertEqual(without_names('Pat: hi, Patricia and Pat!', {'Pat': '$USR'}), '$USR: hi, Patricia and $USR!')
        self.assertEqual(without_names('Pat: PAT! pat, Mckay will', {'pat': '$USR', 'McKay': '$M', 'Will': '$W'}),
                         '$USR: $USR! $USR, $M will')          # (as service 49 and a shout write it)
        state = SimpleNamespace(names={'$USR': 'Pat', '$X': ''}, name_sets={'nr': {'$Date': 'Sam'}})
        self.assertEqual(problem_report.typed_names(state), {'Pat': '$USR', 'Sam': '$Date'})

    def test_the_stories_own_words_and_names_stay_readable(self):
        own = {'$ZOE': 'Zoe', '$BREWNAME1': 'You', '$BREWNAME2': 'Bus Stop', '$his': 'his', '$x': 'Her', '$DPTS': '95', '$USR': 'Jenny'}
        self.assertEqual(problem_report.typed_names(SimpleNamespace(names=own, name_sets={}), {('$USR', 'Jenny')}), {})
        typed = {'$ZOE': 'Pat', '$USR': 'Jane', '$CAT_NAME': 'Rex '}
        self.assertEqual(problem_report.typed_names(SimpleNamespace(names=typed, name_sets={}), {('$USR', 'Jenny')}),
                         {'Pat': '$ZOE', 'Jane': '$USR', 'Rex': '$CAT_NAME'})

    def test_every_games_default_names_are_known(self):
        from exp_runtime.games import GAMES
        for game_id, game in GAMES.items():
            found = problem_report.default_names(SimpleNamespace(game_id=game_id))
            self.assertEqual(len(found) > 0, bool(getattr(game, 'PLAYER_NAMES', {})), game_id)
        self.assertEqual(problem_report.default_names(None), set())

    def test_the_report_tells_where_the_story_is_without_the_names(self):
        session = SimpleNamespace(
            resources=SimpleNamespace(record=dict(titles=['An Episode'], id='ab' * 32, sha256='ab' * 32, pack_id=5, episode_id=2,
                                                  revision=4, name='An_Episode.exp', split=dict(sha256='cd' * 32))), scene=7,
            pending=SimpleNamespace(name='choice', request=SimpleNamespace(yield_id=12, pc=345)),
            history=[['line', 'Pat', 'Hello, Zoe'], ['answer', '', 'Go home', [0, 'x', 1, 2]]])
        state = SimpleNamespace(names={'$USR': 'Pat'}, name_sets={}, dark_mode=True)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / safety.LOG_NAME).write_text('2026 WARNING Pat at C:\\Users\\pat\\x\n', encoding='utf-8')
            report = build(stand_in(screen='game', game=SimpleNamespace(session=session, error='Broke'), state=state), folder, ' It froze ')
        self.assertEqual(report['comment'], 'It froze')
        self.assertEqual((report['story']['episode'], report['story']['scene'], report['story']['pc'], report['story']['error']),
                         ('An Episode', 7, 345, 'Broke'))
        self.assertEqual([report['story'][key] for key in ('id', 'version', 'name', 'ours', 'pack_file')],
                         ['ab' * 8, 4, 'An_Episode.exp', False, 'cd' * 8])
        self.assertEqual(report['story']['history'], ['$USR: Hello, Zoe', '> Go home'])
        self.assertEqual(report['options'], {'dark_mode': True})
        self.assertNotIn('Pat', json.dumps(report))
        self.assertNotIn('picture', report)

    def test_from_the_menus_the_story_is_only_the_last_one_left(self):
        # (rehearsal, 2026-12-28: a report about the episode list was titled after the story left before it, on its screen)
        session = SimpleNamespace(resources=SimpleNamespace(record=dict(titles=['An Episode'], id='ab' * 32)), scene=7,
                                  pending=SimpleNamespace(name='dialogue'), history=[])
        game = SimpleNamespace(session=session)
        with tempfile.TemporaryDirectory() as folder:
            menus = build(stand_in(screen='picker', game=game), folder, 'x')
            paused = build(stand_in(screen='options', game=game, paused_menu=True), folder, 'x')
        self.assertEqual([menus['story'].get(key) for key in ('episode', 'last_episode', 'screen', 'last_screen', 'scene')],
                         [None, 'An Episode', None, 'dialogue', 7])
        self.assertEqual(menus['screen'], 'picker')
        self.assertEqual((paused['story']['episode'], paused['story']['screen']), ('An Episode', 'dialogue'))

    def test_names_are_told_by_how_they_stand_never_as_they_are(self):
        table = {'$USR': 'Pat', '$ZOE': 'Zoe', '$Emily': 'Zoë Ann', '$Pronoun': 'she', '$BREW_x': 'Kim', '$PIN': '4711', '$Q': 'Q', '$N': '',
                 '{quest 5.1 title 1}': 'Find Beth'}
        names = problem_report.typed_names(SimpleNamespace(names=table, name_sets={}), ())
        told = problem_report.names_told(table, names)
        self.assertEqual(told, ['$Emily typed, characters: 7, not only plain letters', '$N empty', '$PIN typed, characters: 4',
                                '$Pronoun she', '$Q typed, characters: 1', '$USR typed, characters: 3', '$ZOE default'])

    def test_long_facts_fit_the_relays_fields(self):
        fields = problem_report.in_fields('names', [f'$NAME{n} default' for n in range(400)])
        self.assertEqual(list(fields), ['names', 'names 2', 'names 3', 'names 4'])
        self.assertTrue(all(len(value) <= 400 for value in fields.values()))
        self.assertTrue(fields['names 4'].endswith(' more'))
        self.assertEqual(problem_report.in_fields('names', []), {})
        self.assertEqual(problem_report.in_fields('names', ['a', 'b']), {'names': 'a; b'})

    def test_what_the_screen_shows_is_told_in_numbers(self):
        session = SimpleNamespace(
            resources=SimpleNamespace(record={}), scene=7,
            pending=SimpleNamespace(name='dialogue', details=dict(text='Hi Pat', speaker='Pat', character_id=13, expression=2, box_wobble=False)),
            engine=SimpleNamespace(panel=SimpleNamespace(background_id=5010), strings={'$USR': 'Pat'}, store={3: 1, 9: 40}))
        app = stand_in(screen='game', game=SimpleNamespace(session=session, music_stream=SimpleNamespace(current=dict(id=812))),
                       state=SimpleNamespace(names=session.engine.strings, name_sets={}), caught=2)
        with tempfile.TemporaryDirectory() as folder:
            story = build(app, folder)['story']
        self.assertEqual({key: story[key] for key in ('shown', 'background', 'music', 'names', 'store', 'errors_caught')},
                         dict(shown='character_id 13; expression 2; box_wobble False', background=5010, music=812,
                              names='$USR typed, characters: 3', store='3=1; 9=40', errors_caught=2))
        self.assertIn('mb', story['memory'])
        self.assertGreater(story['free_mb'], 0)
        self.assertNotIn('Pat', json.dumps(story))

    def test_each_addon_is_told_by_its_file_too(self):
        library = SimpleNamespace(listed_addons=[dict(title='Some Art', revision=3, sha256='ef' * 32)], game_id=None)
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(build(stand_in(library=library), folder)['addons'], [f'Some Art r3 {"ef" * 8}'])

    def test_a_report_is_made_when_everything_is_broken(self):
        class Broken:
            def __getattr__(self, name):
                raise RuntimeError(name)
        with tempfile.TemporaryDirectory() as folder:
            report = build(SimpleNamespace(game=Broken(), library=None, state=None), folder, 'x')
        self.assertEqual((report['comment'], report['log'], report['story']['open_minutes'] >= 0), ('x', '', True))
        self.assertNotIn('episode', report['story'])

    def test_lines_that_come_by_the_clock_do_not_push_an_error_out(self):
        with tempfile.TemporaryDirectory() as folder:   # (audit REP-15: 57 of an iPad's filled the log a report takes)
            (Path(folder) / safety.LOG_NAME).write_text(
                '2026-12-30 10:00:00,1 ERROR Broke\nTraceback\n' + ''.join(
                    f'2026-12-30 10:00:01,{n} WARNING iOS view: {{"n": {n}, "x": "{"y" * 600}"}}\n' for n in range(1000)), encoding='utf-8', newline='\n')
            text = problem_report.log_end(folder)
        self.assertTrue(text.startswith('2026-12-30 10:00:00,1 ERROR Broke\nTraceback\n'))
        self.assertEqual((text.count('iOS view'), '"n": 999' in text), (problem_report.ROUTINE_KEPT, True))

    def test_nothing_private_goes_in_any_field(self):
        # Audit TEST-11: `scrubbed` had its tests, and none that a report's log and error go through it.
        path = r'C:\Users\Pat Lee\AppData\x\settings.json'
        game = SimpleNamespace(session=SimpleNamespace(resources=SimpleNamespace(record=None)), error=f'Denied: {path} by pat@example.invalid')
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(problem_report, 'account_names', lambda: {'Pat Lee'}):
            (Path(folder) / safety.LOG_NAME).write_text(f'1 2 WARNING {path} 192.168.1.4 pat@example.invalid Pat Lee\n', encoding='utf-8')
            report = build(stand_in(screen='game', game=game), folder)
        self.assertIn('settings.json', report['log'])
        self.assertIn('Denied', report['story']['error'])
        for private in ('Pat', '192.168', '@example', 'AppData'):
            self.assertNotIn(private, json.dumps(report))

    def test_a_case_journal_is_the_storys_own(self):
        own = {'{quest 5.1 lines 1}': 'Ask the neighbours', 'Love Machine': 'Dex', '$USR': 'Pat', 'scratch': 'Rover'}
        self.assertEqual(problem_report.typed_names(SimpleNamespace(names=own, name_sets={})), {'Pat': '$USR', 'Rover': 'scratch'})

    def test_only_the_logs_end_goes_from_a_whole_line(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / safety.LOG_NAME).write_text('\n'.join(f'line {n}' for n in range(2000)), encoding='utf-8')
            end = problem_report.log_end(folder, 500)
        self.assertTrue(end.startswith('line ') and end.endswith('line 1999'))
        self.assertLess(len(end), 500)

    def test_a_copy_has_the_words_and_the_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            report = build(stand_in(), folder, 'It froze', b'\xff\xd8\xffpicture')
            with zipfile.ZipFile(problem_report.save_copy(report, Path(folder) / 'Backups')) as archive:
                self.assertEqual(archive.read('screen.jpg'), b'\xff\xd8\xffpicture')
                self.assertIn('It froze', archive.read('report.txt').decode())


class OutboxTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'reports'
        self.sent = []

    def outbox(self, *statuses, address='https://relay'):
        replies = list(statuses)

        def transport(address, body, path=None):
            self.sent.append(json.loads(body)['id'] if path is None else (address, path.read_bytes()))
            future = Future()
            future.set_result(replies.pop(0))
            return future
        return Outbox(self.folder, address, transport)

    def report(self, n=0):
        return dict(id=f'{n:032x}', time=f'2026-12-28T10:00:{n:02d}Z')

    def settle(self, outbox):
        for _ in range(8):
            outbox.tick()

    def test_a_reply_says_what_becomes_of_the_report(self):
        self.assertEqual([outcome(s) for s in (200, 201, 400, 413, 429, 500, 503, None)],
                         [SENT, SENT, REFUSED, REFUSED, LATER, LATER, LATER, LATER])

    def test_only_the_relays_own_words_are_its_thanks(self):
        # Audit REP-6: a filter's page answered 200 in the relay's place, and the report was deleted as sent.
        import http.server
        import threading

        class Filter(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                status, words = {'/page': (200, b'<html>Blocked'), '/moved': (302, b''), '/relay': (201, b'thank you')}[self.path]
                self.send_response(status)
                self.send_header('Location', '/relay')
                self.end_headers()
                self.wfile.write(words)

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'thank you')

            def log_message(self, *_):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Filter)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with self.assertLogs(level='WARNING'):
            self.assertEqual([problem_report.post(f'http://127.0.0.1:{server.server_port}/{page}', b'{}').result(timeout=20)
                              for page in ('page', 'moved', 'relay')], [None, 302, 201])
        self.assertEqual(outcome(302), LATER)

    def test_one_the_relay_cannot_take_does_not_hold_back_the_rest(self):
        for n in range(3):                              # (audit REP-9)
            self.outbox().submit(self.report(n))
        outbox = self.outbox(502, 201, 201)
        outbox.start()
        self.settle(outbox)
        self.assertEqual((len(self.sent), len(outbox.waiting())), (3, 1))

    def test_a_file_the_relay_will_not_have_is_given_up_after_days(self):
        self.outbox(201, 409).submit(self.report(1), [('ab' * 32, b'one')])
        for status, days, left in ((201, 0, 1), (409, 0, 1), (None, 9, 1), (503, 9, 1), (409, 9, 0)):
            outbox = self.outbox(status, 409)
            for path in outbox.waiting_files():
                os.utime(path, (time.time() - days * 86400,) * 2)
            outbox.start()
            with self.assertLogs(level='WARNING') if not left else mock.patch.object(problem_report, 'FILE_DAYS', problem_report.FILE_DAYS):
                self.settle(outbox)
            self.assertEqual(len(outbox.waiting_files()), left, (status, days))

    def test_a_file_whose_report_waited_long_has_its_days_from_the_reports_going(self):
        # audit FXE-9: written offline three days ago, the file was given up at the relay's first 502.
        outbox = self.outbox(None)
        outbox.submit(self.report(1), [('ab' * 32, b'one')])
        self.settle(outbox)
        for path in (*outbox.waiting(), *outbox.waiting_files()):
            os.utime(path, (time.time() - 3 * 86400,) * 2)
        outbox = self.outbox(201, 502)
        outbox.start()
        self.settle(outbox)
        self.assertEqual((len(outbox.waiting()), len(outbox.waiting_files())), (0, 1))

    def test_a_taken_report_is_deleted_and_one_written_offline_goes_at_the_next_start(self):
        outbox = self.outbox(None)
        outbox.submit(self.report(1))
        self.settle(outbox)
        self.assertEqual(outbox.outcomes, {self.report(1)['id']: LATER})
        self.assertEqual(len(outbox.waiting()), 1)
        again = self.outbox(201)
        again.start()
        self.settle(again)
        self.assertEqual(self.sent, [self.report(1)['id']] * 2)
        self.assertEqual(again.waiting(), [])

    def test_one_that_cannot_go_leaves_the_others_for_another_time(self):
        for n in range(3):
            self.outbox().submit(self.report(n))
        outbox = self.outbox(429)
        outbox.start()
        self.settle(outbox)
        self.assertEqual((len(self.sent), len(outbox.waiting())), (1, 3))

    def test_a_refused_report_is_not_sent_again(self):
        outbox = self.outbox(400)
        outbox.submit(self.report())
        with self.assertLogs(level='WARNING'):
            self.settle(outbox)
        self.assertEqual(outbox.waiting(), [])

    def test_a_storys_files_follow_their_report_once_it_is_taken(self):
        outbox, sha = self.outbox(201, 201, None), 'ab' * 32
        outbox.submit(self.report(1), [(sha, b'one'), ('cd' * 32, b'two')])
        self.assertTrue(outbox.sending_file(self.report(1)['id']))
        self.settle(outbox)
        self.assertEqual(self.sent[0], self.report(1)['id'])
        self.assertEqual(self.sent[1], (f'https://relay/files/{sha}?report={self.report(1)["id"]}', b'one'))
        self.assertEqual([path.read_bytes() for path in outbox.waiting_files()], [b'two'])      # (no reply: another time)
        self.assertFalse(outbox.sending_file(self.report(1)['id']))
        again = self.outbox(200)
        again.start()
        self.settle(again)
        self.assertEqual((self.sent[-1][1], again.waiting_files()), (b'two', []))

    def test_a_file_waits_for_its_report_and_goes_with_a_refused_or_an_old_one(self):
        outbox = self.outbox(None)
        outbox.submit(self.report(1), [('ab' * 32, b'one')])
        self.settle(outbox)
        self.assertEqual((len(self.sent), len(outbox.waiting_files())), (1, 1))
        again = self.outbox(400)
        again.start()
        with self.assertLogs(level='WARNING'):
            self.settle(again)
        self.assertEqual((again.waiting(), again.waiting_files()), ([], []))
        kept = self.outbox(address=None)
        for n in range(problem_report.KEPT_MOST + 1):
            kept.submit(self.report(n), [('ab' * 32, b'x')])
        self.assertEqual(len(kept.waiting_files()), problem_report.KEPT_MOST)

    def test_a_file_that_cannot_be_kept_does_not_hold_up_the_report(self):
        outbox = self.outbox(201)
        with mock.patch.object(Path, 'write_bytes', side_effect=OSError('full')), self.assertLogs(level='WARNING'):
            outbox.submit(self.report(), [('ab' * 32, b'x')])
        self.settle(outbox)
        self.assertEqual((outbox.outcomes, outbox.waiting_files()), ({self.report()['id']: SENT}, []))

    def test_few_are_kept_and_not_for_long(self):
        outbox = self.outbox(address=None)
        for n in range(8):
            outbox.submit(self.report(n))
        kept = outbox.waiting()
        self.assertEqual(len(kept), problem_report.KEPT_MOST)
        self.assertIn(self.report(7)['id'], kept[-1].name)
        os.utime(kept[0], (1, 1))
        outbox.start()
        self.assertEqual(len(outbox.waiting()), problem_report.KEPT_MOST - 1)
        self.settle(outbox)
        self.assertEqual(self.sent, [])                 # (no address: nothing goes anywhere)

    def test_a_host_that_never_answers_is_given_up(self):
        outbox = Outbox(self.folder, 'https://relay', lambda *_: Future())
        outbox.submit(self.report())
        outbox.tick()
        with mock.patch.object(problem_report.time, 'monotonic', return_value=time.monotonic() + 999):
            outbox.tick()
        self.assertEqual(outbox.outcomes, {self.report()['id']: LATER})


class PageTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        pygame.display.init()
        pygame.display.set_mode((540, 720))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.transport = mock.Mock(side_effect=lambda *_: self.reply)
        self.reply = Future()
        self.enterContext(mock.patch.multiple(pygame.key, start_text_input=mock.DEFAULT, stop_text_input=mock.DEFAULT))

    def page(self, *, touch=False, pad=False, address='https://relay', **more):
        self.enterContext(mock.patch.object(graphics, 'touch_screen', touch))
        self.app = stand_in(backup_folder=lambda: self.folder / 'Backups', folder_text=str, **more)
        page = self.app.report = ReportPage(self.app, Outbox(self.folder / 'reports', address, self.transport), self.folder, pad=pad)
        page.tick(1000)
        page.draw()
        return page

    def tap(self, page, command):
        rect = next(rect for rect, found in page.buttons if found == command)
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            page.event(SimpleNamespace(type=kind, pos=rect.center, button=1))
        page.draw()

    def test_typing_and_send_then_thank_you(self):
        page = self.page()
        page.event(text('It froze'))
        self.tap(page, (SEND,))
        page.outbox.tick()
        page.tick(16)
        self.assertEqual(page.stage, 'sending')
        body = json.loads(self.transport.call_args.args[1])
        self.assertEqual(body['comment'], 'It froze')
        self.assertTrue(base64.b64decode(body['picture']).startswith(b'\xff\xd8\xff'))
        self.reply.set_result(201)
        page.outbox.tick()
        page.tick(16)
        self.assertEqual((page.stage, page.text), ('done', desktop_report.SENT))
        page.draw()
        self.tap(page, (OK,))
        self.assertIsNone(self.app.report)

    FILES = [dict(kind='episode', name='My Story', sha256='ab' * 32, size=2_500_000, goes=True, read=lambda: b'story'),
             dict(kind='addon', name='My Art', sha256='cd' * 32, size=9_000_000, goes=True, read=lambda: b'art'),
             dict(kind='addon', name='Big Art', sha256='ef' * 32, size=60_000_000, goes=False, read=None)]

    def asked(self, **more):
        self.enterContext(mock.patch.object(problem_report, 'story_files', return_value=self.FILES))
        page = self.page(**more)
        self.tap(page, (SEND,))
        self.assertEqual(page.stage, 'ask')
        self.tap(page, ('include',))                                # (a quick second tap is no answer)
        self.assertEqual(page.stage, 'ask')
        self.transport.assert_not_called()
        page.tick(desktop_report.ASK_WAIT_MS)
        return page

    def test_an_episode_nobody_has_is_asked_about_and_goes_with_its_addons(self):
        page = self.asked()
        self.assertIn('"My Story"', page.text)
        self.assertIn('(2.5 MB)', page.text)
        self.assertIn('Its add-on "My Art" would go with it (9.0 MB). "Big Art" is too large to send.', page.text)
        self.assertEqual([command for _, command in page.buttons], [('without',), ('include',)])
        self.tap(page, ('include',))
        page.outbox.tick()
        body = json.loads(self.transport.call_args.args[1])
        self.assertEqual([(file['name'], file['sent']) for file in body['files']],
                         [('My Story', 'included'), ('My Art', 'included'), ('Big Art', 'too large')])
        self.reply.set_result(201)
        page.outbox.tick()
        page.tick(16)
        self.assertEqual(page.text, desktop_report.FOLLOWING)
        for _ in range(4):
            page.outbox.tick()
        page.tick(16)
        self.assertEqual((page.text, page.outbox.waiting_files()), (desktop_report.FOLLOWED, []))
        self.assertEqual(self.transport.call_count, 3)

    def test_without_it_only_the_report_goes(self):
        page = self.asked()
        self.tap(page, ('without',))
        page.outbox.tick()
        self.assertEqual({file['sent'] for file in json.loads(self.transport.call_args.args[1])['files']}, {'kept back', 'too large'})
        self.assertEqual(page.outbox.waiting_files(), [])

    def test_behind_an_earlier_reports_file_the_page_says_it_is_kept(self):
        page = self.page()                              # (audit REP-10: "Sending..." for as long as twenty minutes)
        page.outbox.current = Path('files') / f'{"0" * 32}-{"ab" * 32}.exp', Future(), time.monotonic()
        page.send_report()
        page.tick(16)
        self.assertEqual((page.stage, page.text), ('done', desktop_report.BEHIND))
        self.assertEqual(len(page.outbox.waiting()), 1)

    def test_escape_goes_back_from_the_question_with_the_comment_kept(self):
        page = self.asked()
        page.draft = 'Half'
        page.event(key_event(pygame.K_ESCAPE))
        self.assertEqual((page.stage, page.draft), ('write', 'Half'))
        self.assertIs(self.app.report, page)

    def test_a_copy_saved_offline_has_the_episode_where_the_player_said_so(self):
        page = self.asked()
        self.tap(page, ('include',))
        self.reply.set_result(400)
        with self.assertLogs(level='WARNING'):
            page.outbox.tick()
            page.outbox.tick()
        page.tick(16)
        page.draw()
        self.tap(page, ('copy',))
        with zipfile.ZipFile(next((self.folder / 'Backups').glob('*.zip'))) as archive:
            self.assertEqual(archive.read('ab' * 32 + '.exp'), b'story')

    def test_the_question_fits_at_every_size(self):
        from exp_runtime import menu_text
        self.addCleanup(menu_text.set_size, 'normal')
        for size in menu_text.SIZES:
            menu_text.set_size(size)
            page = self.asked()
            self.assertTrue(all(0 <= rect.top and rect.bottom <= 1024 for rect, _ in page.buttons), size)

    def test_offline_it_is_kept_and_a_copy_can_be_saved(self):
        page = self.page()
        self.tap(page, (SEND,))
        self.reply.set_result(None)
        page.outbox.tick()
        page.outbox.tick()
        page.tick(16)
        self.assertEqual(page.text, desktop_report.LATER)
        page.draw()
        self.tap(page, ('copy',))
        self.assertEqual(len(list((self.folder / 'Backups').glob('Problem Report *.zip'))), 1)
        self.assertEqual(len(page.outbox.waiting()), 1)

    def test_with_no_service_the_button_saves_a_copy(self):
        page = self.page(address=None)
        self.tap(page, (SEND,))
        self.assertTrue(page.text.startswith('Saved as'))
        self.transport.assert_not_called()

    def test_the_picture_can_be_left_out(self):
        page = self.page()
        self.tap(page, (SHOT,))
        self.assertFalse(page.with_picture)
        self.assertNotIn('picture', page.made())

    def test_a_comment_not_sent_is_there_the_next_time(self):
        page = self.page()
        page.event(text('Half a'))
        self.tap(page, (BACK,))
        self.assertIsNone(self.app.report)
        self.assertEqual(self.app.report_draft, 'Half a')

    def test_a_name_goes_along_only_where_one_is_given_and_is_kept(self):
        page = self.page()
        page.event(text('It stopped'))
        page.command((NAME,))
        page.event(text('Pat_L ' + 'x' * 60))
        self.assertEqual((page.draft, len(page.name)), ('It stopped', 40))
        for _ in range(35):
            page.event(key_event(pygame.K_BACKSPACE))
        page.event(key_event(pygame.K_RETURN))                 # (to Send, never a new line)
        self.assertEqual((page.name, page.focus, page.typing), ('Pat_L', (SEND,), False))
        report = page.made()
        self.assertEqual((next(iter(report['story'].items())), report['comment']), (('from', 'Pat_L'), 'It stopped'))
        page.close()
        again = ReportPage(self.app, page.outbox, self.folder)
        self.assertEqual((again.name, again.field), ('Pat_L', FIELD))
        again.name = '  '
        self.assertNotIn('from', again.made()['story'])
        self.assertEqual(self.app.settings.report_name, '')

    def test_the_arrows_and_a_controller_reach_the_name(self):
        page = self.page()
        self.assertEqual([command for _, command in page.buttons][:2], [(FIELD,), (NAME,)])
        page.event(key_event(pygame.K_DOWN))
        page.event(text('Sam'))
        self.assertEqual((page.name, page.draft), ('Sam', ''))
        page = self.page(touch=True)
        self.tap(page, (NAME,))
        page.draw()
        self.assertEqual([command for _, command in page.buttons], [(NAME,), (BACK,), (SEND,)])       # (over the keyboard)
        page = self.page(touch=True, pad=True)
        page.event(key_event(pygame.K_DOWN, 1))
        self.assertEqual(page.focus, (NAME,))
        page.event(key_event(pygame.K_RETURN, 0))
        page.event(key_event(pygame.K_RETURN, 0))
        self.assertEqual((page.name, page.draft, page.keyboard.shift), ('Q', '', False))

    def test_a_phones_keyboard_waits_for_a_tap_and_enter_puts_it_away(self):
        page = self.page(touch=True)
        self.assertFalse(page.typing)
        self.tap(page, (FIELD,))
        page.tick(16)
        pygame.key.start_text_input.assert_called()
        self.assertNotIn((SHOT,), [command for _, command in page.buttons])     # (the field and the buttons alone)
        self.assertLess(max(rect.bottom for rect, _ in page.buttons), 1024 * .45)
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            page.event(SimpleNamespace(type=kind, pos=(384, 900), button=1))        # (beside it: the whole page)
        self.assertFalse(page.typing)
        page.draw()
        self.tap(page, (FIELD,))
        page.event(key_event(pygame.K_RETURN))
        self.assertFalse(page.typing)

    def test_android_is_told_where_the_text_is_before_its_keyboard_comes(self):
        page = self.page(touch=True, viewport=pygame.Rect(0, 0, 540, 1200))
        calls = []
        pygame.key.start_text_input.side_effect = lambda: calls.append('start')
        with mock.patch.object(pygame.key, 'set_text_input_rect', side_effect=lambda rect: calls.append(rect.y)):
            self.tap(page, (FIELD,))
            page.tick(16)
        self.assertEqual(calls[:2], [240, 'start'])

    def test_a_computers_enter_is_a_new_line_and_the_arrows_reach_send(self):
        page = self.page()
        page.event(text('a'))
        page.event(key_event(pygame.K_RETURN))
        page.event(text('b'))
        self.assertEqual(page.draft, 'a\nb')
        for _ in range(3):
            page.event(key_event(pygame.K_DOWN))
            if page.focus == (SEND,):
                break
        page.event(text('typed on a button'))
        self.assertEqual(page.draft, 'a\nb')
        page.event(key_event(pygame.K_DOWN))
        self.assertEqual(page.focus, (SEND,))
        page.event(key_event(pygame.K_RETURN))
        self.assertEqual(page.stage, 'sending')

    def test_a_controller_types_on_the_drawn_keys(self):
        page = self.page(touch=True, pad=True)
        self.assertEqual(page.focus, (FIELD,))
        page.event(key_event(pygame.K_RETURN, 0))
        page.draw()
        self.assertTrue(any(command[0] == KEY for _, command in page.buttons))
        page.event(key_event(pygame.K_RETURN, 0))
        page.event(key_event(pygame.K_RETURN, 0))
        self.assertEqual(page.draft, 'Qq')
        page.event(key_event(pygame.K_ESCAPE, 1))
        self.assertIsNone(page.keyboard)
        self.assertIs(self.app.report, page)
        page.event(key_event(pygame.K_ESCAPE, 1))
        self.assertIsNone(self.app.report)

    def test_a_controllers_quick_presses_never_send(self):
        page = self.page(pad=True)
        page.age = 0                                                # (as it slides in)
        for elapsed in (0, 100, 200):
            page.tick(elapsed)
            page.event(key_event(pygame.K_RETURN, 0))
        self.assertEqual((page.stage, page.keyboard), ('write', None))
        page.tick(200)
        for _ in range(3):
            page.event(key_event(pygame.K_RETURN, 0))               # (the comment's keys, then letters)
        self.assertEqual((page.stage, page.draft), ('write', 'Qq'))

    def test_a_story_that_cannot_be_drawn_still_opens_the_page(self):
        game = SimpleNamespace(snapshot=mock.Mock(side_effect=RuntimeError('art')), session=None)
        with self.assertLogs(level='WARNING'):
            page = self.page(screen='game', game=game)
        self.assertIsNotNone(page.picture)              # (the window as it was)

    def test_every_size_fits_the_shortest_frame(self):
        from exp_runtime import menu_text
        self.addCleanup(menu_text.set_size, 'normal')
        for size in menu_text.SIZES:
            menu_text.set_size(size)
            for touch in (False, True):
                page = self.page(touch=touch)
                for stage in ('write', 'later'):
                    if stage == 'later':
                        page.finish('done', desktop_report.LATER, copy=True)
                        page.draw()
                    self.assertTrue(all(0 <= rect.top and rect.bottom <= 1024 for rect, _ in page.buttons), (size, stage))

    def test_the_fields_lines_keep_spaces_and_break_long_words(self):
        self.assertEqual(field_lines('ab  cd', len, 9), ['ab  cd'])
        self.assertEqual(field_lines('ab cd ef', len, 5), ['ab cd', 'ef'])
        self.assertEqual(field_lines('abcdefgh ', len, 3), ['abc', 'def', 'gh '])
        self.assertEqual(field_lines('a\n', len, 5), ['a', ''])


class MenuTests(unittest.TestCase):
    def test_the_older_pause_menu_has_it_too(self):
        from exp_runtime.desktop import Desktop
        desktop = SimpleNamespace(
            pause_renderer=mock.Mock(), canvas=None, on_menu_page=None, on_main_menu=None, press=SimpleNamespace(pressed=None),
            menu_focus=None, pause_elapsed_ms=0, pause_closing=False, skip_ahead_on=False, _undo_ready=lambda: False,
            message_until=0, on_report=None)
        desktop.pause_renderer.draw.return_value = []
        for desktop.on_report, offered in ((None, False), (lambda: None, True)):
            Desktop._draw_menu(desktop)
            rows = desktop.pause_renderer.draw.call_args.kwargs['extra_entries']
            self.assertEqual(('Report a Problem', ('report',)) in rows, offered)

    def test_each_menu_offers_it_where_its_host_can_open_it(self):
        from exp_runtime.desktop_app_hd import AppOptionsMenu
        pygame.font.init()
        pygame.display.init()
        pygame.display.set_mode((540, 720))
        for screen, flag in (('pause', 'report_row'), ('help', 'report_help'), ('options', 'report_options')):
            for settings, offered in (({flag: True}, True), ({}, False)):
                menu = AppOptionsMenu()
                menu.state.screen = screen
                _, buttons = menu.layout(dict(settings, music=True, music_volume=1, sound=True, sound_volume=1, vibration=True))
                self.assertEqual(('report',) in [command for _, command in buttons], offered, screen)

    def test_the_open_page_takes_the_input(self):
        page = mock.Mock()
        app = SimpleNamespace(report=page, screen='main')
        event = SimpleNamespace(type=pygame.TEXTINPUT, text='x')
        with mock.patch('exp_runtime.desktop_choice.note_input'), mock.patch.object(Application, 'is_fullscreen_key', return_value=False):
            Application.handle_event(app, event)
        page.event.assert_called_once_with(event)

    def test_a_phones_tap_reaches_the_page_over_a_story(self):
        # (Android sends a touch before each click, and the story under the page is not drawn: g54, 2026-12-28)
        handled = []
        app = SimpleNamespace(
            report=object(), screen='game', quit_requested=False, PRESSES=Application.PRESSES, input_token=lambda: 1,
            game=SimpleNamespace(screen_token=1, _screen_token=lambda: 2),
            guarded=lambda _name, work, event, default=None: work(event))
        events = [SimpleNamespace(type=kind) for kind in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)]
        handle = lambda event: handled.append(event) or True
        self.assertTrue(Application.deliver(app, events, handle, 1))
        self.assertEqual(handled, events)
        app.report, handled[:] = None, []
        Application.deliver(app, events, handle, 1)
        self.assertEqual(handled, [events[0], events[2]])       # (a story's changed screen: still not pressed through)

    def test_the_name_for_reports_is_kept_and_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            AppSettings(path).set_report_name(' Pat ')
            self.assertEqual(AppSettings(path).report_name, 'Pat')
            AppSettings(path).set_report_name('')
            self.assertNotIn('report_name', json.loads(path.read_text(encoding='utf-8')))

    def test_the_hidden_address_is_this_computers_or_none(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            for value, kept in (('http://127.0.0.1:9', 'http://127.0.0.1:9'), ('http://127.0.0.1:47/', 'http://127.0.0.1:47/'), ('', ''),
                                ('https://x', None), ('http://127.0.0.1.example.org/', None), ('http://x', None), (5, None)):
                path.write_text(json.dumps(dict(version=1, report_address=value)), encoding='utf-8')
                self.assertEqual(AppSettings(path).report_address, kept)


@unittest.skipUnless(shutil.which('node') and RELAY.is_dir(), 'needs Node and tools/report_relay')
class RelayTests(unittest.TestCase):
    """tools/report_relay/worker.js with a stand-in GitHub (stand_in.mjs)."""

    def start(self, mode=''):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        relay = subprocess.Popen([shutil.which('node'), str(RELAY / 'stand_in.mjs'), str(self.folder), '0', mode],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

        def stop():
            relay.kill()
            relay.wait()
            relay.stdout.close()
        self.addCleanup(stop)
        self.address = f'http://127.0.0.1:{int(relay.stdout.readline())}/'

    def send(self, report):
        body = report if isinstance(report, bytes) else json.dumps(report).encode()
        return problem_report.post(self.address, body).result(timeout=20)

    def report(self, comment='It froze', **more):
        pygame.display.init()
        with tempfile.TemporaryDirectory() as folder:
            return dict(build(stand_in(), folder, comment, b'\xff\xd8\xff' + b'p' * 3000), **more)

    def issues(self):
        return [json.loads(path.read_text(encoding='utf-8')) for path in sorted(self.folder.glob('issue*.json'))]

    def test_a_report_becomes_an_issue_with_its_picture_once(self):
        self.start()
        report = self.report('It froze @someone `x` ```\n# big')
        self.assertEqual(self.send(report), 201)
        self.assertEqual(self.send(report), 200)        # (its first reply lost: not a second issue)
        issue, = self.issues()
        self.assertEqual(issue['title'], 'Surviving High School: It froze someone x big')
        self.assertIn('````text\nIt froze @someone `x` ```\n# big\n````', issue['body'])
        self.assertIn(f'{report["id"]}.jpg?raw=true', issue['body'])
        self.assertEqual(issue['labels'][0], 'Surviving High School')
        self.assertEqual((self.folder / 'picture.jpg').read_bytes(), b'\xff\xd8\xff' + b'p' * 3000)

    def test_the_maintainers_tool_reads_the_issue_back(self):
        import gzip
        sys.path.insert(0, str(RELAY.parent))
        self.addCleanup(sys.path.remove, str(RELAY.parent))
        import open_report
        self.start()
        comment = '```\ntext\n[x](https://github.com/a/b/blob/main/saves/2026-12/' + 'a' * 32 + '.json.gz?raw=true)\nscene: 9'
        report = self.report(comment, save=base64.b64encode(gzip.compress(b'{}')).decode(), log='the log',
                             options=dict(dark_mode=True, skip_promos=['store']), addons=['An Add-on: more r3 ' + 'b' * 16])
        report['story'] = {'from': 'Pat_L', 'episode': 'A Story: One', 'id': 'ab' * 8, 'error': 'Odd: 12', 'history': ['Zoe: Hi']}
        self.assertEqual(self.send(report), 201)
        read = open_report.parsed(dict(self.issues()[0], number=4))
        self.assertEqual((read['comment'], read['log'], read['lines']), (comment, 'the log', ['Zoe: Hi']))
        facts = read['facts']
        self.assertEqual([facts[key] for key in ('from', 'episode', 'id', 'error')], ['Pat_L', 'A Story: One', 'ab' * 8, 'Odd: 12'])
        self.assertEqual(read['options'], dict(dark_mode=True, skip_promos=['store']))
        self.assertEqual(read['addons'], [('An Add-on: more', 3, 'b' * 16)])
        # (the links the relay made, never one a comment holds)
        self.assertEqual({kind: report['id'] in path for kind, path in read['files'].items()}, dict(pictures=True, saves=True))

    def test_junk_and_too_many_are_turned_away(self):
        self.start()
        self.assertEqual([self.send(junk) for junk in (b'x', b'null', b'{}', b'{"v":1,"id":"../../x"}')], [400] * 4)
        self.assertEqual(self.send(b'"' + b'x' * 1_600_000 + b'"'), 413)
        self.assertEqual([self.send(self.report()) for _ in range(7)], [201] * 6 + [429])
        self.assertEqual(len(self.issues()), 6)

    def test_reports_sent_all_at_once_are_counted_too(self):
        self.start('slow-counts')
        body = [json.dumps(self.report()).encode() for _ in range(20)]
        sent = [problem_report.post(self.address, one) for one in body]
        self.assertEqual(sorted(future.result(timeout=30) for future in sent), [201] * 6 + [429] * 14)
        self.assertEqual(len(self.issues()), 6)

    def test_only_the_apps_kind_of_request_is_read(self):
        self.start()
        body = json.dumps(self.report()).encode()
        for headers, status in (({'Content-Type': 'text/plain'}, 415), ({'Content-Type': 'application/json; charset=utf-8'}, 201)):
            request = urllib.request.Request(self.address, data=body, headers=headers, method='POST')
            try:
                with urllib.request.urlopen(request, timeout=20) as answer:
                    self.assertEqual(answer.status, status)
            except urllib.error.HTTPError as error:
                self.assertEqual(error.code, status)
        self.assertEqual(self.send(b'"' + 'é'.encode() * 800_000 + b'"'), 413)          # (bytes, not letters)
        self.assertEqual(len(self.issues()), 1)

    def test_the_days_count_holds_across_copies_of_the_worker(self):
        self.start('day-full')
        self.assertEqual(self.send(self.report()), 429)

    def test_control_characters_are_left_out(self):
        self.start()
        self.assertEqual(self.send(self.report('It \x1b[2Kfroze\u202e\there\nand', game='\x1b]0;x\x07')), 201)
        body = self.issues()[0]['body']
        self.assertIn('It [2Kfroze\there\nand', body)
        for one in '\x1b\x07\u202e':
            self.assertNotIn(one, body)

    def test_labels_are_the_projects_own(self):
        self.start()
        self.assertEqual(self.send(self.report(game='Cause of Death', platform='iOS')), 201)
        self.assertEqual(self.send(self.report(game='any label', platform='@x #1')), 201)
        self.assertEqual([issue['labels'] for issue in self.issues()], [['Cause of Death', 'iOS'], []])

    def test_a_report_takes_one_episode_and_the_rest_share_a_files_room(self):
        self.start()
        files = [dict(kind='episode', name=f'E{at}', sha256=f'{at}' * 64, size=30_000_000, sent='included') for at in range(1, 5)]
        self.assertEqual(self.send(self.report(files=files)), 201)
        told = self.issues()[0]['body']
        self.assertEqual([told.count('bytes, included)'), told.count('bytes, too large)')], [2, 2])

    def test_every_label_word_is_one_the_app_sends(self):
        from exp_runtime.games import GAMES
        worker = (RELAY / 'worker.js').read_text(encoding='utf-8')
        for title in [game.TITLE for game in GAMES.values()] + ['Android', 'iOS', 'Windows', 'macOS', 'Linux']:
            self.assertIn(f"'{title}'", worker)

    def test_closed_or_github_down_the_app_keeps_it(self):
        for mode, status in (('closed', 503), ('github-down', 502), ('counts-full', 503)):
            self.start(mode)
            self.assertEqual(self.send(self.report()), status)
            self.assertEqual(outcome(status), LATER)

    def test_a_picture_that_cannot_be_kept_does_not_lose_the_report(self):
        self.start('no-pictures')
        self.assertEqual(self.send(self.report()), 201)
        self.assertIn('picture could not be kept', self.issues()[0]['body'])

    def test_a_save_is_kept_beside_the_picture_and_only_a_gzip_is_one(self):
        import gzip
        self.start()
        packed = gzip.compress(b'{"format": "shs-runtime-save"}')
        self.assertEqual(self.send(self.report(save=base64.b64encode(packed).decode())), 201)
        self.assertEqual((self.folder / 'save.json.gz').read_bytes(), packed)
        self.assertIn('.json.gz?raw=true) (typed names taken out)', self.issues()[0]['body'])
        (self.folder / 'save.json.gz').unlink()
        self.assertEqual(self.send(self.report(save=base64.b64encode(b'not one').decode())), 201)
        self.assertFalse((self.folder / 'save.json.gz').exists())

    def test_a_report_sent_again_links_what_its_first_try_kept(self):
        import gzip
        self.start('issue-lost')
        report = self.report(save=base64.b64encode(gzip.compress(b'{}')).decode())
        self.assertEqual([self.send(report), self.send(report)], [502, 201])
        issue, = self.issues()
        for kind in ('jpg', 'json.gz'):
            self.assertIn(f'/{report["id"]}.{kind}?raw=true', issue['body'])
        self.assertNotIn('could not be kept', issue['body'])

    def sent_with(self, data, **more):
        import hashlib
        sha = hashlib.sha256(data).hexdigest()
        report = self.report(files=[dict(dict(kind='episode', name='My Story', sha256=sha, size=len(data), sent='included'), **more)])
        self.assertEqual(self.send(report), 201)
        path = self.folder / 'sent.exp'
        path.write_bytes(data)
        return sha, f'{self.address}files/{sha}?report={report["id"]}', path

    def put(self, address, path):
        return problem_report.post(address, None, path).result(timeout=20)

    def test_a_named_file_is_kept_whole_once_and_the_issue_links_it(self):
        self.start()
        data = os.urandom(3_000_000)
        sha, address, path = self.sent_with(data)
        self.assertEqual([self.put(address, path), self.put(address, path)], [201, 200])
        self.assertEqual((self.folder / f'{sha}.exp').read_bytes(), data)
        body = self.issues()[0]['body']
        self.assertRegex(body, rf'releases/download/files-\d{{4}}-\d\d/{sha}\.exp')
        self.assertIn('episode: My Story (3000000 bytes, included)', body)
        again = self.sent_with(data)                    # (a second report's: the same file, already there)
        self.assertEqual(self.put(*again[1:]), 200)

    def test_only_what_a_report_named_is_taken(self):
        self.start()
        sha, address, path = self.sent_with(b'story')
        path.write_bytes(b'something else')
        self.assertEqual(self.put(address, path), 400)
        self.assertEqual(self.put(address.replace(sha, 'ab' * 32), path), 409)
        self.assertEqual(self.put(f'{self.address}files/x?report=1', path), 400)
        _, address, path = self.sent_with(b'kept', sent='kept back')
        self.assertEqual(self.put(address, path), 409)
        _, address, path = self.sent_with(b'large', size=50_000_001)
        self.assertEqual(self.put(address, path), 409)
        self.assertIn('too large', self.issues()[-1]['body'])
        self.assertEqual(list(self.folder.glob('*.exp')), [self.folder / 'sent.exp'])

    def test_an_upload_cut_short_is_made_again(self):
        self.start('cut-short')
        sha, address, path = self.sent_with(b'story')
        self.assertEqual([self.put(address, path) for _ in range(3)], [502, 502, 201])
        self.assertEqual((self.folder / f'{sha}.exp').read_bytes(), b'story')

    def test_a_visitor_sees_a_line(self):
        self.start()
        with urllib.request.urlopen(self.address, timeout=20) as reply:
            self.assertEqual(reply.read(), b'SHSHD Runtime problem reports')

    def test_without_its_key_it_says_so_and_turns_reports_away(self):
        self.start('no-key')
        with urllib.request.urlopen(self.address, timeout=20) as reply:
            self.assertIn(b'(not ready: no GITHUB_TOKEN)', reply.read())
        self.assertEqual(self.send(self.report()), 503)


if __name__ == '__main__':
    unittest.main()
