"""Saves that failed, were lost or could not be read again (the 2026-12 audit's save findings)."""
import gzip
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime import unread
from exp_runtime.content import ContentLibrary, digest, finished_save, import_game
from exp_runtime.dtview_faceplace import DTView
from exp_runtime.menu import SPARE_COPIES, MenuState
from exp_runtime.replays import ReplayStore
from exp_runtime.runtime import SaveError, Session, read_packed_save
from exp_runtime.shs.word_grid import GridTransition
from exp_runtime.undo import UndoChain
from exp_runtime.vm import VMError
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_minigames import word_resources
from test_runtime import Resources, answer_screen, branching_program, host_call, text_words
from test_tree_warp import ADD_NODE
from test_undo import two_choices
from test_vm import program


def again(session, snapshot=None):
    return Session.from_snapshot(session.resources, json.loads(json.dumps(snapshot or session.snapshot())))


def short_grid(duration_s, round_ms):
    """A word grid without feedback whose two clocks can end on one frame."""
    words, refs = text_words('Find a word', 'CAT', 'cat', 'catx', 'cat\ncat', 'Learn', 'Trace the letters', 'Correct', 'Try again')
    table = len(words)
    words += [3, 2, *refs[:4], 1, 0, 1, -1]
    args = [duration_s, 200, round_ms, 500, 0, -1, -1, 0, -1, 0, 0, 1, table, 0, refs[7], refs[8], 0, 0, 0, 0]
    return Resources(program(*host_call(96, *args), 0x21, (0x1f, 0xfe01), words=[word & 0xffff for word in words]))


class MinigameClocks(unittest.TestCase):
    def test_a_quiz_that_ends_by_its_clock_before_a_scene_change_saves(self):
        for game in ('shs', 'cod'):
            for frame in (16, 33):
                with self.subTest(game=game, frame=frame):
                    resources = word_resources()
                    resources.library.game_id = game
                    session = Session(resources)
                    session.advance()
                    session.engine.scene_value = 1
                    for _ in range(3000):
                        session.tick(frame)
                        if session.transitioning:
                            break
                    self.assertTrue(session.transitioning)
                    loaded = again(session)
                    self.assertEqual(loaded.engine.word_game.score, session.engine.word_game.score)
                    older = session.snapshot()                  # (as v1.2.2 wrote it)
                    older['engine']['word_game'].update(remaining_ms=-frame, refresh_remaining_ms=-17000 - frame)
                    self.assertEqual(again(session, older).engine.word_game.remaining_ms, 0)

    def test_a_grid_whose_clocks_end_together_saves(self):
        for duration, round_ms, frame in ((2, 1000, 16), (2, 1000, 17), (2, 2000, 16), (3, 1000, 33)):
            with self.subTest(duration=duration, round_ms=round_ms, frame=frame):
                session, phases = Session(short_grid(duration, round_ms)), set()
                session.advance()
                for _ in range(4000):
                    session.tick(frame)
                    grid = session.engine.word_grid
                    if grid is None:
                        break
                    if grid.phase in (5, 7) and grid.phase not in phases:
                        phases.add(grid.phase)
                        self.assertEqual(again(session).engine.word_grid.phase, grid.phase)
                        # (as v1.2.2 wrote it, a next board coming in under "Time's up": audit TEST-10)
                        grid.transition = GridTransition(grid.problem, grid.board.copy(), grid.starts.copy(), grid.tutorial)
                        with self.assertRaisesRegex(ValueError, 'Invalid departing grid'):
                            grid.validate()
                        older = again(session)
                        self.assertEqual((older.engine.word_grid.phase, older.engine.word_grid.transition), (grid.phase, None))
                        grid.transition = None
                self.assertEqual(phases, {5, 7})


class DamagedFiles(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def damaged(self):
        """A packed save, damaged each way one can be."""
        whole = gzip.compress(json.dumps(dict(save={}, filler=list(range(400)))).encode())
        flipped = bytearray(whole)
        flipped[len(whole) // 2] ^= 0xFF
        return dict(cut=whole[:len(whole) // 2], flipped=bytes(flipped), empty=b'', text=b'not a save',
                    a_list=gzip.compress(b'[1, 2]'))

    def test_every_packed_save_that_cannot_be_read_says_so(self):
        for name, data in self.damaged().items():
            with self.subTest(name):
                (self.root / 'x.json.gz').write_bytes(data)
                with self.assertRaises(SaveError):
                    read_packed_save(self.root / 'x.json.gz')
                store = ReplayStore(self.root)
                store.folder.mkdir(parents=True, exist_ok=True)
                store.path('k').write_bytes(data)
                with self.assertRaises(SaveError):
                    store.state('k')
        with self.assertRaises(SaveError):
            read_packed_save(self.root / 'gone.json.gz')

    def test_a_damaged_undo_save_or_a_stray_file_leaves_the_others(self):
        chain = UndoChain(self.root / 'x.shs-undo')
        session = Session(Resources(two_choices()))
        session.advance()
        chain.record(session)
        (chain.folder / 'copy of 3.json.gz').write_bytes(b'')
        self.assertEqual(UndoChain(chain.folder).numbers(), [1])
        for name, data in self.damaged().items():
            with self.subTest(name):
                (chain.folder / '2.json.gz').write_bytes(data)
                chain = UndoChain(chain.folder)
                self.assertEqual(sorted(chain.points()), [1])
                chain.settle(session)                           # (the story just opened: what isn't its past goes)
                self.assertEqual(chain.numbers(), [1])

    def tree_story(self):
        words, (title, options, *spoken) = text_words('Choose', 'Left|Right', 'A fork.', 'Another.')
        calls = [host_call(1, title, options, text, 0, 1, -1, -1, 0) for text in spoken]
        resources = Resources(program(*ADD_NODE, *calls[0], *ADD_NODE, *calls[1], 0x33, words=words, gap=2))
        resources.library.directory, resources.record = self.root, dict(resources.record, id='x')
        return resources

    def test_a_damaged_story_tree_is_set_aside_and_the_story_plays(self):
        resources = self.tree_story()
        path = Session.tree_files(resources)[0]
        path.parent.mkdir(parents=True, exist_ok=True)
        node = dict(node_type=1203, lower_label='', exw=0)
        for name, text in dict(wrong_key=json.dumps(dict(root=dict(node, children={'first': node}))),
                               a_list='[]', cut='{"root": {', deep='[' * 200_000).items():
            with self.subTest(name):
                path.write_text(text, encoding='utf-8')
                with self.assertLogs(level='WARNING'):
                    session = Session(resources)
                self.assertIsNone(session.engine.dt_view.root)
                self.assertEqual(path.with_name(path.name + '.corrupt').read_text(encoding='utf-8'), text)
                session.advance()
                self.assertTrue(path.exists())                  # (its first scene wrote a new one)
                self.assertEqual(again(session).pending.name, 'choice')
                path.unlink()

    def test_a_scenes_save_that_cannot_be_written_leaves_nothing_behind(self):
        resources = self.tree_story()
        with patch.object(Path, 'replace', side_effect=PermissionError('in use')), self.assertLogs(level='WARNING'):
            Session(resources).advance()
        self.assertEqual([path.name for path in self.root.rglob('*') if path.is_file()], [])


class StoryTree(unittest.TestCase):
    def test_a_tree_deeper_than_pythons_stack_is_written_read_and_searched(self):
        self.addCleanup(sys.setrecursionlimit, sys.getrecursionlimit())     # (dt_layout raises it)
        sys.setrecursionlimit(1000)
        view, depth = DTView(), 1500
        for number in range(depth):
            view.add_node(1203, '', 0, uid=number, script=1)
        view.sweep_forward(view.root)
        self.assertEqual(view.find(depth - 1, 1).serial, view.current.serial)
        from exp_runtime.dtview_faceplace import DTNode
        copy, count = DTNode.from_dict(view.root.to_dict()), 0
        while copy is not None:
            count, copy = count + 1, next(iter(copy.children.values()), None)
        self.assertEqual(count, depth)

    def test_a_script_adding_to_the_tree_for_ever_is_stopped(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        resources = Resources(program(*ADD_NODE * 30, 0x33))
        resources.library.directory = Path(temporary.name)
        session = Session(resources)
        session.durable = False
        with patch("exp_runtime.runtime.MOST_TREE_CALLS", 20), self.assertRaisesRegex(VMError, "story tree over and over"):
            session.advance()


class Names(unittest.TestCase):
    def test_a_line_naming_a_player_never_stored_loads_with_the_corrections_switch_either_way(self):
        words, (name, line) = text_words('Ann', 'Hi, $USR.')
        # (a named line's text is checked as it loads, an ordinary one's isn't: audit FXD-8)
        for saved, call in ((True, host_call(13, line, 0)), (False, host_call(13, line, 0)),
                            (True, host_call(15, name, line)), (False, host_call(15, name, line))):
            with self.subTest(saved=saved, call=len(call)):
                session = Session(Resources(program(*call, 0x33, words=words)))
                session.engine.corrections_on = saved
                session.advance()
                real = Session._set_corrections

                def other(self):
                    real(self)
                    self.engine.corrections_on = not saved
                with patch.object(Session, '_set_corrections', other):
                    self.assertEqual(again(session).pending.name, session.pending.name)


class Counts(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.record = dict(id='e' * 64, name='Story.exp', pack_id=101)

    def library(self, **extra):
        return SimpleNamespace(directory=self.root, remember_checks=True,
                               open_episode=lambda key: SimpleNamespace(programs={25001: branching_program()}), **extra)

    def test_a_count_that_failed_is_made_again_another_time(self):
        library = self.library()
        library.open_episode = Mock(side_effect=OSError('closed'))
        with self.assertLogs(level='WARNING'):
            self.assertEqual(unread.measure(library, self.record).total, 0)
        self.assertEqual(unread.known(library, self.record).total, 0)       # (not tried over and over meanwhile)
        self.assertEqual(list(self.root.rglob('*.bin')), [])
        unread._path(library, self.record).parent.mkdir(exist_ok=True)      # (kept as a count by v1.2.2 and before)
        unread._path(library, self.record).write_bytes(unread.encode(unread.Count(frozenset(), frozenset())))
        later = self.library()
        self.assertIsNone(unread.known(later, self.record))
        self.assertEqual(unread.measure(later, self.record).total, 4)

    def test_a_closed_library_counts_no_more(self):
        library = self.library(closed=True)
        library.open_episode = Mock()
        self.assertIsNone(unread.measure(library, self.record))
        state = unread._work_state(library)
        state['wanted'][self.record['id']] = self.record
        unread._count_wanted(library, state)
        self.assertEqual((state['wanted'], state['worker']), ({}, None))
        library.open_episode.assert_not_called()


class InALibrary(unittest.TestCase):
    """Against an authored game and its real menu state (and application)."""

    def make(self, code, words=()):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        native = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        native.start()
        self.addCleanup(native.stop)
        make_apk(self.root / 'a.apk', archive({1: metadata(), 25001: program(*code, words=words, gap=2).to_bytes()}))
        import_game(self.root / 'a.apk', [], self.root / 'library')
        library = ContentLibrary(self.root / 'library')
        self.addCleanup(library.close)
        return library

    def forks(self, *, tree=False):
        words, (title, options, *spoken) = text_words('Choose', 'Left|Right', 'One.', 'Two.', 'Three.')
        code = []
        for text in spoken:
            code += [*(ADD_NODE if tree else ()), *host_call(1, title, options, text, 0, 1, -1, -1, 0)]
        return self.make((*code, 0x33), words)

    def test_a_one_script_story_played_to_its_end_offers_no_continue(self):
        library = self.make((0x32, 0x33))
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        path = state.checkpoint(session)
        self.assertEqual(state.resume_path(state.selected), path)               # (under way: it does)
        self.assertNotIn('ended', session.snapshot())
        session.answer()
        self.assertTrue(session.episode_ended)
        path = state.checkpoint(session)
        for opened in (state, MenuState(library)):
            self.assertIsNone(opened.resume_path(state.selected))
        self.assertFalse(library.has_saved_game(library.select(state.selected)))
        self.assertTrue(Session.load(library.open_episode(state.selected), path).episode_ended)

    def test_an_older_builds_end_is_told_by_its_history_and_a_story_never_played_is_kept(self):
        save = dict(pending=dict(name='finished'), scene_loads=0, history=[['line', 'A', 'Hi']])
        self.assertTrue(finished_save(json.dumps(save)))
        self.assertFalse(finished_save(json.dumps(dict(save, history=[]))))
        self.assertFalse(finished_save(json.dumps(dict(save, pending=dict(name='dialogue')))))

    def test_an_end_an_older_build_took_for_a_game_under_way_is_worked_out_again(self):
        library = self.make((0x32, 0x33))
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance(), session.answer()
        path = state.checkpoint(session)
        stat = path.stat()
        for held, resumes in (([False], False), ([True], False)):
            fresh = MenuState(library)
            fresh._ended_known = {path.name: [stat.st_mtime_ns, stat.st_size, *held]}
            self.assertEqual(fresh.resume_path(state.selected) is not None, resumes)

    def test_a_save_that_would_not_load_again_never_replaces_the_last_one(self):
        library = self.forks()
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        path = state.checkpoint(session)
        good = path.read_bytes()
        session.scene_loads = -1                                # (whatever a later fault might write)
        with self.assertLogs(level='ERROR'):
            self.assertEqual(state.checkpoint(session), path)
        self.assertEqual(path.read_bytes(), good)
        self.assertTrue(path.with_name(path.name + '.corrupt').exists())
        session.scene_loads = 0
        state.checkpoint(session)
        self.assertEqual(state.session(state.selected, resume=True).pending.name, 'choice')

    def test_a_refused_save_says_what_is_left(self):
        library = self.forks()
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        path = state.checkpoint(session)
        self.assertIsNone(state.save_refused)
        os.utime(path, (time.time() - 7300,) * 2)
        with patch.object(type(session), 'save_fault', return_value=RuntimeError('of another kind')), self.assertLogs(level='ERROR'):
            state.checkpoint(session)
            self.assertIn('last good save, made 2 hours ago', state.save_refused)
            path.write_text('{', encoding='utf-8')
            state.checkpoint(session)
            self.assertIn('you may lose your place', state.save_refused)
        state.checkpoint(session)
        self.assertIsNone(state.save_refused)

    def test_a_check_that_fails_in_any_way_keeps_the_last_save(self):
        library = self.forks()
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        with patch('exp_runtime.runtime._SaveCheck.from_snapshot', side_effect=IndexError('a kind no one named')):
            self.assertIsInstance(session.save_fault(), IndexError)

    def spoil(self, path):
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding='utf-8')), scene=65000)), encoding='utf-8')

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_a_damaged_autosave_opens_the_newest_other_copy_and_says_so(self):
        # Audit WIP-9 (owner, 2026-12-29): the story began again with an hour-old good save beside it.
        # ('undo alone': an episode without a Decision Tree, never saved with Save Progress; audit TEST-17)
        for kind in ('save', 'undo', 'scene', 'undo alone'):
            with self.subTest(kind=kind):
                library = self.forks(tree=kind != 'undo alone')
                kind = kind.split()[0]
                app = self.app(library)
                self.addCleanup(setattr, app, 'library', None)
                session = app.game.session
                session.answer(0)
                slot = app.state.save_path(app.selected)
                chain = UndoChain(library.directory / 'saves' / f'{app.selected}.shs-undo')
                if kind == 'save':
                    session.save(slot)
                elif kind == 'undo':
                    chain.record(session, force=True)
                spoken = session.pending.details
                autosave = app.state.checkpoint(session)
                self.spoil(autosave)
                if kind != 'scene':                                 # (the scene's own saves are the older ones)
                    for scene in (library.directory / 'dtsaves').rglob('*.json.gz'):
                        os.utime(scene, (1e9, 1e9))
                app.drop_game()
                app.start()
                self.assertEqual((app.screen, app.message), ('game', ''))
                self.assertEqual(app.game.session.pending.details, spoken)
                self.assertEqual(app.game.message if app.game.notice_stack is None else '', SPARE_COPIES[kind])
                self.assertTrue(autosave.with_name(autosave.name + '.corrupt').exists())
                self.assertIsNotNone(Session.load(library.open_episode(app.selected), autosave).pending)

    def test_continue_opens_the_later_of_two_saves_in_a_folder_copied_without_its_dates(self):
        library = self.forks()                                          # (audit WIP-10)
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        auto, slot = (state.save_path(state.selected, automatic=auto) for auto in (True, False))
        for first, then in ((slot, auto), (auto, slot)):
            with patch('exp_runtime.runtime.time.time_ns', side_effect=(2 * 10 ** 18, 10 ** 18)):    # (the clock set back)
                session.save(first)
                session.save(then)
            self.assertIsNotNone(Session.load(library.open_episode(state.selected), then).pending)
            for at, path in ((2e9, first), (1e9, then)):                # (the copy's dates the wrong way round)
                os.utime(path, (at, at))
            self.assertEqual(MenuState(library).resume_path(state.selected), then)
        plain = json.loads(slot.read_text(encoding='utf-8'))            # (one of an earlier version's: by their dates)
        del plain['saved_at']
        slot.write_text(json.dumps(plain), encoding='utf-8')
        for at in (3e9, 1e9):
            os.utime(slot, (at, at))
            os.utime(auto, (2e9, 2e9))
            self.assertEqual(MenuState(library).resume_path(state.selected), slot if at == 3e9 else auto)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_a_damaged_autosave_opens_the_furthest_copy_of_the_playthrough_whatever_the_dates(self):
        # Audit FX3-1 (2026-12-30): with a clock set back, the older Save Progress opened and Undo's later saves were dropped.
        for dates in ('true', 'slot newest', 'all one', 'undo reversed'):
            with self.subTest(dates=dates):
                library = self.forks(tree=True)
                app = self.app(library)
                self.addCleanup(setattr, app, 'library', None)
                app.game.undo = True
                session = app.game.session
                chain = UndoChain(library.directory / 'saves' / f'{app.selected}.shs-undo')
                chain.record(session, force=True)
                slot = app.state.save_path(app.selected)
                session.save(slot)
                for _ in range(2):
                    session.answer(0)
                    chain.record(session, force=True)
                spoken, numbers = session.pending.details, chain.numbers()
                self.spoil(app.state.checkpoint(session))
                files = [chain.folder / f'{number}.json.gz' for number in numbers]
                scenes = list((library.directory / 'dtsaves').rglob('*.json.gz'))
                for at, path in enumerate([*scenes, slot, *files]):
                    os.utime(path, (1.7e9 + (at if dates == 'true' else 0),) * 2)
                if dates == 'slot newest':
                    os.utime(slot, (1.75e9,) * 2)
                elif dates == 'undo reversed':
                    for at, path in enumerate(files):
                        os.utime(path, (1.75e9 - at,) * 2)
                app.drop_game()
                app.start()
                self.assertEqual(app.game.session.pending.details, spoken)
                UndoChain(chain.folder).settle(app.game.session)                 # (as the story's first frame does)
                self.assertEqual(UndoChain(chain.folder).numbers(), numbers)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_a_story_left_unsaved_tells_the_player_on_the_main_menu(self):
        library = self.forks()
        app = self.app(library)
        self.addCleanup(setattr, app, 'library', None)
        app.state.checkpoint(app.game.session)
        app.game.session.answer(0)
        with patch.object(type(app.game.session), 'save_fault', return_value=SaveError('no')), self.assertLogs(level='ERROR'):
            app.return_to_menu()
        self.assertIn("can't be saved", app.save_notice_due or app.message)
        app.shell = SimpleNamespace(stage='main', overlay_active=False, pause_open=False, fading=False, notify=Mock())
        app.save_notice_due, app.screen = 'why', 'main'
        Application = type(app)
        with patch.object(Application, 'show_warp_notice') as warp, patch.object(Application, 'show_save_notice') as save:
            try:
                app.tick(16)
            except AttributeError:
                pass                                            # (the stand-in shell has no more)
        warp.assert_not_called()
        save.assert_called_once_with()
        app.show_save_notice()
        app.shell.notify.assert_called_once_with('Not Saved', 'why')
        self.assertIsNone(app.save_notice_due)
        app.shell = None

    def test_checking_a_save_writes_nothing_and_leaves_the_story_as_it_was(self):
        library = self.forks(tree=True)
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        files = {path: path.read_bytes() for path in library.directory.rglob('*') if path.is_file()}
        held = session.snapshot()
        self.assertIsNone(session.save_fault())
        self.assertEqual(session.snapshot(), held)
        self.assertEqual({path: path.read_bytes() for path in library.directory.rglob('*') if path.is_file()}, files)

    def test_nothing_is_saved_of_a_story_with_no_screen(self):
        library = self.forks()
        state = MenuState(library)
        self.assertIsNone(state.checkpoint(state.session(state.selected)))
        self.assertFalse((library.directory / 'saves').exists())

    # -- the application ---------------------------------------------------------------------------------------------

    def app(self, library):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.application import Application
        self.addCleanup(pygame.quit)
        app = Application(self.root / 'empty', audio=False, check_updates=False, settings_path=self.root / 'settings.json')
        app.library, app.directory, app.state = library, library.directory, MenuState(library)
        app.selected = app.state.selected
        app.start(resume=False)
        app.game.session.tick(300)
        return app

    def saved(self, library):
        return list((library.directory / 'saves').glob('*.shs-auto.json'))

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_closing_on_a_page_of_the_pause_menu_saves(self):
        library = self.forks()
        app = self.app(library)
        app.game.session.answer(0)
        app.game.command(('menu',))
        app.game.command(('pause_page', 'options'))
        self.assertEqual((app.screen, app.paused_menu, self.saved(library)), ('options', True, []))
        self.assertTrue(app.saves_on_leaving)
        app.library = None                                      # (closed by the test)
        app.close()
        self.assertEqual(len(self.saved(library)), 1)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_a_story_left_for_the_menu_is_not_saved_over_a_restore(self):
        library = self.forks()
        app = self.app(library)
        self.addCleanup(setattr, app, 'library', None)
        app.return_to_menu()
        self.assertTrue(app.game is not None and app.saves_on_leaving)
        app.job = Mock()
        self.assertFalse(app.saves_on_leaving)
        app.job, app.sync = None, Mock()
        self.assertFalse(app.saves_on_leaving)
        app.sync = None

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_resetting_the_tree_of_a_story_left_for_the_menu_lets_it_go(self):
        library = self.forks(tree=True)
        app = self.app(library)
        self.addCleanup(setattr, app, 'library', None)
        app.game.session.answer(0)
        app.return_to_menu()
        app.shell = SimpleNamespace(confirm=lambda title, text, button, run: run(), notify=Mock())
        app.start_data_job = lambda title, work, done: done(work(library))
        app.picker = Mock(choosing=SimpleNamespace(kind='reset_trees', chosen={app.selected}))
        held = app.game
        app.reset_trees(library, {app.selected})
        self.assertIs(app.game, held)                           # (the job itself touches no story; what follows it does)
        app.choice_done_for('reset_trees', {'another'}, ('Trees Reset', ''))
        self.assertIs(app.game, held)
        app.choice_done_for('reset_trees', {app.selected}, ('Trees Reset', ''))
        self.assertIsNone(app.game)
        app.start()                                             # Continue: from the save, its tree begun again
        app.game.session.tick(300)
        app.game.session.answer(0)
        tree = json.loads(app.game.session.dt_view_path.read_text(encoding='utf-8'))
        self.assertEqual(tree['root'].get('children') or {}, {})
        app.shell = None


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class UndoSaveThatFails(unittest.TestCase):
    def test_the_story_goes_on_and_the_next_stop_is_kept(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop import Desktop
        from exp_runtime.undo import directory
        self.addCleanup(pygame.quit)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        resources = Resources(two_choices())
        resources.library.directory, resources.record = Path(temporary.name), dict(resources.record, id='x')
        session = Session(resources)
        session.advance()
        ui = Desktop(session, audio=False)
        ui.undo = True
        with patch.object(Path, 'replace', side_effect=PermissionError('in use')), self.assertLogs(level='WARNING'):
            ui.tick(0)
        self.assertFalse(ui.error)
        chain = UndoChain(directory(temporary.name, 'x'))
        self.assertEqual((chain.numbers(), [path.name for path in chain.folder.iterdir()]), ([], []))
        answer_screen(ui.session, 0)
        answer_screen(ui.session)
        ui.tick(0)
        self.assertEqual(UndoChain(chain.folder).numbers(), [1])


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class ShellFades(unittest.TestCase):
    def test_what_follows_a_fade_reports_its_failure_on_the_menu(self):
        from exp_runtime.application import Application
        from exp_runtime.application_hd import HdShell
        app = SimpleNamespace(message='', game=None)
        app._attempt = lambda work: Application._attempt(app, work)
        shell = object.__new__(HdShell)
        shell.app, shell.pressed, shell.drag, shell.stage = app, None, None, 'main'
        shell.fade = ('out', 1, Mock(side_effect=OSError('disk full')), 1)
        with self.assertLogs(level='WARNING'):
            shell.tick(0.1)
        self.assertEqual((app.message, shell.fade), ('disk full', None))


if __name__ == '__main__':
    unittest.main()
