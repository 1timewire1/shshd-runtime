"""An app ended partway through Split Packs or an update, or one file held: the next open finishes it (audit WIP-6, WIP-11), and
Continue opens the game further on whatever the clock says (WIP-10)."""
import contextlib
import importlib.util
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

from exp_runtime import moves, pack_split, reading
from exp_runtime.content import ContentLibrary
from exp_runtime.menu import MenuState, keep_newest
from exp_runtime.runtime import FileInUse, Session, read_packed_save
import test_episode_versions as versions
import test_pack_split as packs
from test_pack_split import PackResources
from test_content import digest
from test_runtime import answer_screen
from test_save_fixes import InALibrary


class Ended(BaseException):
    """The app ended here."""


@contextlib.contextmanager
def stopped_at(step, fault):
    """The `step`th change to a file in the block fails with `fault` (0: none does). Yields what was asked for so far."""
    done, real = [], {name: getattr(Path, name) for name in ('replace', 'unlink', 'rename')}

    def change(name):
        def act(path, *args, **kwargs):
            done.append((name, path.name))
            if len(done) == step or (fault is Ended and step and len(done) > step):
                raise Ended if fault is Ended else PermissionError(13, 'Permission denied', str(path))
            return real[name](path, *args, **kwargs)
        return act
    with contextlib.ExitStack() as stack:
        for name in real:
            stack.enter_context(patch.object(Path, name, change(name)))
        stack.enter_context(patch.object(reading, 'TRIES', 1))
        yield done


class SplitPacksCutShort(unittest.TestCase):
    setUp = packs.LibraryTests.setUp

    def played(self):
        """The pack with its second story under way, and marks of every kind."""
        self.pack_id = self.pack_record['id']
        with ContentLibrary(self.target) as library:
            resources = PackResources()
            resources.identity = library.open_episode(self.pack_id).identity
            session = Session(resources)
            session.advance()
            answer_screen(session)
            answer_screen(session, 1)
            (self.target / 'saves').mkdir(exist_ok=True)
            session.save(self.target / 'saves' / (self.pack_id + '.shs-auto.json'))
            state = MenuState(library)
            state.finished.add(self.pack_id)
            state.trophies.add(self.pack_id)
            state.favorites[self.pack_id] = 1.
            state.read_lines[self.pack_id] = {'25002:10', '25003:20'}
            state.persist()
        self.base = self.root / 'base'
        shutil.copytree(self.target, self.base)

    def again(self):
        shutil.rmtree(self.target)
        shutil.copytree(self.base, self.target)

    def stories(self):
        """{title: what the player has of it}, as the library opens."""
        with ContentLibrary(self.target) as library:
            state = MenuState(library)
            waiting = moves.finish(library, state)
            self.assertFalse(moves.finish(library, state))          # (once is enough)
            state = MenuState(library)                              # (what is on the disk)
            self.assertFalse(waiting)
            return {r['titles'][0]: (library.has_saved_game(r), r['id'] in state.finished, r['id'] in state.trophies,
                                     len(state.read_lines.get(r['id'], ())), r['id'] in state.favorites)
                    for r in library.episodes if r['pack_id'] == 31000}

    SPLIT = {'One': (False, True, True, 1, True), 'Two': (True, False, False, 1, True)}
    WHOLE = {'A Pack': (True, True, True, 2, True)}

    def split(self, step, fault):
        with ContentLibrary(self.target) as library, stopped_at(step, fault) as done:
            result = pack_split.apply(library, pack_split.plan(library))
        return result, done

    def test_ended_at_any_step_the_next_start_has_all_of_it(self):
        self.played()
        _, done = self.split(0, None)
        steps = len(done)
        self.assertEqual(self.stories(), self.SPLIT)                # (the marks' hand-over never ran: split_done)
        self.assertFalse((self.target / moves.PENDING).exists())
        self.assertGreater(steps, 8)
        seen = []
        for step in range(1, steps + 1):
            self.again()
            with self.subTest(step=step), self.assertRaises(Ended):
                self.split(step, Ended)
            seen.append(self.stories())
            self.assertIn(seen[-1], (self.WHOLE, self.SPLIT), done[step - 1])
            self.assertFalse((self.target / moves.PENDING).exists())
        self.assertEqual(seen, sorted(seen, key=lambda found: found == self.SPLIT))     # (whole, then split)
        self.assertEqual(seen[-1], self.SPLIT)

    def test_a_file_held_at_any_step_is_finished_later(self):
        self.played()
        _, done = self.split(0, None)
        unfinished = 0
        for step in range(1, len(done) + 1):
            self.again()
            with self.subTest(step=step, what=done[step - 1]):
                try:
                    with patch('logging.warning'):
                        result, _ = self.split(step, PermissionError)
                except OSError:
                    self.assertEqual(self.stories(), self.WHOLE)    # (refused before anything changed)
                    continue
                unfinished += bool(result.unfinished)
                self.assertEqual([r['titles'][0] for r in result.added], ['One', 'Two'])
                self.assertEqual(self.stories(), self.SPLIT)
        self.assertGreater(unfinished, 3)

    def test_a_game_still_held_is_waited_for_and_one_begun_meanwhile_stays(self):
        self.played()
        with ContentLibrary(self.target) as library, patch.object(reading, 'TRIES', 1), patch('logging.warning'):
            state, replace = MenuState(library), Path.replace

            def held(path, target):
                if path.name == self.pack_id + '.shs-auto.json':
                    raise PermissionError(13, 'Permission denied')
                return replace(path, target)
            with patch.object(Path, 'replace', held):
                result = pack_split.apply(library, pack_split.plan(library))
                two = next(r for r in library.episodes if r['titles'][0] == 'Two')
                self.assertEqual(moves.finish(library, state), {two['id']})
                self.assertIn(two['id'], state.favorites)           # (the marks don't wait)
                state.favorites.clear()
                self.assertEqual(moves.finish(library, state), {two['id']})
                self.assertFalse(state.favorites)                   # (nor come again: a star taken away stays so)
            self.assertEqual(result.unfinished, [self.pack_record])
            own = self.target / 'saves' / (two['id'] + '.shs-auto.json')
            own.write_text('{"begun": "since"}', encoding='utf-8')
            self.assertEqual(moves.finish(library, state), set())
            self.assertEqual(own.read_text(encoding='utf-8'), '{"begun": "since"}')
            self.assertTrue((self.target / 'set_aside' / (self.pack_id + '.shs-auto.json')).is_file())

    def test_a_damaged_note_is_dropped(self):
        self.played()
        for text in ('{', '[]', '{"version": 1}', '{"version": 1, "drop": [{"id": 3}], "targets": {}, "progress": []}'):
            (self.target / moves.PENDING).write_text(text, encoding='utf-8')
            with self.assertLogs(level='WARNING'):
                self.assertEqual(self.stories(), self.WHOLE)
            self.assertFalse((self.target / moves.PENDING).exists())


class UpdatesCutShort(versions.LibraryCase):
    def played(self):
        old = versions.episode(1, text=b'one')
        self.old, self.new = digest(old), digest(versions.episode(2, text=b'one', data=b'more'))
        self.add(old)
        for name in (f'saves/{self.old}.shs-auto.json', f'saves/{self.old}.shs-save.json', f'saves/{self.old}.shs-undo/1.json.gz',
                     f'{Session.TREE_STATE_DIRECTORY}/{self.old}/1.json.gz', f'dtview/{self.old}.json'):
            path = self.target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{"pending": {"name": "choice", "details": {}}}', encoding='utf-8')
        self.base = self.root / 'base'
        shutil.copytree(self.target, self.base)

    def progress(self):
        return {path.relative_to(self.target).as_posix().replace(self.old, 'OLD').replace(self.new, 'NEW')
                for folder in ('saves', 'dtview', Session.TREE_STATE_DIRECTORY)
                for path in (self.target / folder).rglob('*') if path.is_file()}

    def update(self, step, fault):
        with stopped_at(step, fault) as done:
            self.add(versions.episode(2, text=b'one', data=b'more'))
        return done

    def test_whatever_step_it_stopped_at_the_progress_is_with_the_copy_the_library_lists(self):
        self.played()
        before = self.progress()
        after = {name.replace('OLD', 'NEW') for name in before}
        done = self.update(0, None)
        self.assertEqual(self.progress(), after)
        for fault in (Ended, PermissionError):
            for step in range(1, len(done) + 1):
                shutil.rmtree(self.target)
                shutil.copytree(self.base, self.target)
                with self.subTest(fault=fault.__name__, step=step, what=done[step - 1]), patch('logging.warning'):
                    with contextlib.suppress(Ended, OSError):
                        self.update(step, fault)
                    with ContentLibrary(self.target) as library:
                        self.assertEqual(moves.finish(library, MenuState(library)), set())
                        listed = {r['id'] for r in library.episodes}
                    self.assertEqual(self.progress(), after if self.new in listed else before)

    def test_the_new_copys_own_game_stays_and_the_old_one_is_set_aside(self):
        self.played()
        self.update(0, None)
        old, new = (self.target / 'saves' / (key + '.shs-auto.json') for key in (self.old, self.new))
        old.write_text('the old one', encoding='utf-8')
        with ContentLibrary(self.target) as library:
            moves.finish(library, MenuState(library))
        self.assertIn('pending', new.read_text(encoding='utf-8'))
        self.assertFalse(old.exists())
        self.assertEqual((self.target / 'set_aside' / old.name).read_text(encoding='utf-8'), 'the old one')


class TheLatestSave(unittest.TestCase):
    make, forks, app = InALibrary.make, InALibrary.forks, InALibrary.app

    def test_an_autosave_made_with_the_clock_set_back_is_the_one_continue_opens(self):
        self.make((0x33,))                                          # (its folder)
        auto, slot = self.root / 'auto', self.root / 'slot'
        auto.write_text('')
        keep_newest(auto, slot)                                     # (no slot: nothing to do)
        slot.write_text('')
        ahead = 2_000_000_000_000_000_000
        os.utime(slot, ns=(ahead, ahead))
        keep_newest(auto, slot)
        self.assertGreater(auto.stat().st_mtime_ns, slot.stat().st_mtime_ns)
        later = auto.stat().st_mtime_ns
        keep_newest(auto, slot)
        self.assertEqual(auto.stat().st_mtime_ns, later)            # (one dated after it keeps its date)

    def played_on(self):
        """An authored story with Save Progress used at its first choice and played on to its second."""
        library = self.forks()
        state = MenuState(library)
        session = state.session(state.selected)
        session.advance()
        slot = state.save_path(state.selected, automatic=False)
        slot.parent.mkdir(exist_ok=True)
        session.save(slot)
        ahead = 2_000_000_000_000_000_000
        os.utime(slot, ns=(ahead, ahead))
        answer_screen(session, 0)
        state.checkpoint(session)
        return library, state, session

    def test_the_menu_dates_its_autosave_so(self):
        library, state, session = self.played_on()
        for opened in (state, MenuState(library)):
            self.assertTrue(opened.resume_path(state.selected).name.endswith('.shs-auto.json'))
            self.assertEqual(opened.session(state.selected, resume=True).history, session.history)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_a_story_whose_save_has_not_moved_yet_is_not_begun_again(self):
        library, state, _ = self.played_on()
        app = self.app(library)
        self.addCleanup(setattr, app, 'library', None)
        app.game, app.saves_waiting = None, {state.selected}
        for found, words in (({state.selected}, "can't be read right now"), (set(), "It's back now")):
            with patch.object(moves, 'finish', return_value=found):
                app.start(resume=False)
            self.assertIsNone(app.game)
            self.assertIn(words, app.message)
        app.start(resume=True)
        self.assertIsNotNone(app.game)


class HeldFiles(unittest.TestCase):
    setUp = packs.LibraryTests.setUp

    def test_the_other_games_library_is_not_forgotten(self):
        """(launcher.json unreadable: it isn't written anew without the other game.)"""
        from exp_runtime import launcher
        with patch.object(launcher, 'user_data_directory', return_value=self.root), patch.object(reading, 'WAIT_S', 0):
            launcher.remember_library(self.root / 'elsewhere', 'cod')
            good = (self.root / 'launcher.json').read_bytes()
            with patch.object(Path, 'read_bytes', side_effect=PermissionError(13, 'Permission denied')), \
                    self.assertLogs(level='WARNING'):
                launcher.remember_library(self.target, 'shs')
            self.assertEqual((self.root / 'launcher.json').read_bytes(), good)
            launcher.remember_library(self.target, 'shs')
            self.assertEqual(set(launcher.library_locations()), {'shs', 'cod'})

    def test_a_moved_data_folder_finds_its_libraries(self):
        """(audit WIP-14: launcher.json names them by their path on the old computer.)"""
        from exp_runtime import launcher
        usual = self.root / 'libraries' / 'shs'
        with patch.object(launcher, 'user_data_directory', return_value=self.root):
            away = self.root / 'old' / 'libraries' / 'shs'
            launcher.remember_library(away, 'shs')
            self.assertEqual(launcher.default_library('shs'), away.resolve())       # (a drive that is away: as it was)
            usual.mkdir(parents=True)
            (usual / 'library.json').write_text('{}', encoding='utf-8')
            self.assertEqual(launcher.default_library('shs'), usual)
            self.assertEqual(launcher.library_locations()['shs'], away.resolve())   # (still known, for when it is back)
            away.mkdir(parents=True)
            (away / 'library.json').write_text('{}', encoding='utf-8')
            self.assertEqual(launcher.default_library('shs'), away.resolve())

    def test_an_undo_save_that_cannot_be_read_stays_with_the_others(self):
        from exp_runtime.undo import UndoChain
        from types import SimpleNamespace
        chain = UndoChain(self.root / 'chain')
        chain.folder.mkdir()
        for number in (1, 2, 3):
            chain._path(number).write_bytes(b'x')
        session = SimpleNamespace(history=[], scene_loads=1, nest_stack=[], vm=SimpleNamespace(steps_executed=9))
        with patch.object(chain, '_read', side_effect=FileInUse('held')), self.assertLogs(level='WARNING'):
            chain.settle(session)
        self.assertEqual(len(list(chain.folder.iterdir())), 3)

    def test_a_save_is_in_use_not_damaged(self):
        path = self.root / '1.json.gz'
        path.write_bytes(b'x')
        with patch.object(Path, 'read_bytes', side_effect=PermissionError(13, 'Permission denied')), \
                patch.object(reading, 'WAIT_S', 0), self.assertRaises(FileInUse):
            read_packed_save(path)


del InALibrary                  # (or its own tests would run here too)

if __name__ == '__main__':
    unittest.main()
