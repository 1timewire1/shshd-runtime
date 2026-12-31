"""Episode versions (episode_version.py, SCHEMA.md "Episode version extension"; owner, 2026-11-06): a newer import
replaces the library's older copies of the episode; a copy with a saved game is asked about first."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from exp_runtime.content import ContentLibrary, ExpArchive, ReplaceSavedEpisodes, digest, import_game
from exp_runtime.episode_version import episode_revision, normalize, version_bytes
from exp_runtime.exp import ContentError, Metadata
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_vm import program


def episode(version=None, *, pack=31000, number=206, text=b'one', title='2.6 Wendy vs. Lenny', data=None):
    """`text` is in its script too, so two texts are two builds; `data` changes only its picture (a data-only rebuild)."""
    records = {1: Metadata(pack, number, (title,) * 5).to_bytes(), 25001: program(0x33, words=list(text)).to_bytes(),
               26000: text if data is None else data}
    if version is not None:
        records[5] = version_bytes(version)
    return archive(records)


class RecordTests(unittest.TestCase):
    def test_the_record_holds_a_version_from_1_to_65535(self):
        self.assertEqual(episode_revision(ExpArchive(episode(3))), 3)
        self.assertIsNone(episode_revision(ExpArchive(episode())))
        base = dict(format='shshd-episode', version=1)
        for bad in (dict(base, revision=0), dict(base, revision=65536), dict(base, revision='2'), dict(base, version=2, revision=1),
                    dict(base, revision=1, extra=1), base):
            with self.subTest(record=bad), self.assertRaises(ValueError):
                normalize(bad)
        with self.assertRaisesRegex(ContentError, 'Invalid episode version'):
            episode_revision(ExpArchive(archive({1: metadata(), 25001: program(0x33).to_bytes(),
                                                 5: b'SHSHD-EPISODE\0{nope'})))


class LibraryCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        self.target = self.root / 'library'
        import_game(apk, [], self.target)
        self.files = 0

    def add(self, *datas, **options):
        paths = []
        for data in datas:
            self.files += 1
            path = self.root / f'{self.files}.exp'
            path.write_bytes(data)
            paths.append(path)
        with ContentLibrary(self.target) as library:
            count = library.add_episodes(paths, **options)
            return count, library

    def ids(self):
        with ContentLibrary(self.target) as library:
            return {e['id']: e.get('revision') for e in library.episodes if e['pack_id'] == 31000}


class ImportTests(LibraryCase):
    def test_a_copy_without_a_version_keeps_the_old_behaviour(self):
        self.add(episode(text=b'one'))
        self.add(episode(text=b'two'))
        self.assertEqual(len(self.ids()), 2)                             # (official releases: both stay)

    def test_a_versioned_import_replaces_an_unversioned_or_older_copy_and_its_files(self):
        old = digest(episode(text=b'one'))
        self.add(episode(text=b'one'))
        (self.target / 'thumbs').mkdir(exist_ok=True)
        (self.target / 'thumbs' / f'{old}.jpg').write_bytes(b'a preview')
        count, library = self.add(episode(1, text=b'two'))
        self.assertEqual((count, [r['id'] for r in library.last_replaced]), (1, [old]))
        self.assertEqual(list(self.ids().values()), [1])
        self.assertFalse((self.target / 'content' / f'{old}.exp').exists())
        self.assertFalse((self.target / 'thumbs' / f'{old}.jpg').exists())
        self.add(episode(2, text=b'three'))
        self.assertEqual(list(self.ids().values()), [2])

    def test_a_rebuild_at_the_same_version_replaces_and_an_older_one_is_left_out(self):
        self.add(episode(2, text=b'one'))
        self.add(episode(2, text=b'two'))
        self.assertEqual(list(self.ids()), [digest(episode(2, text=b'two'))])
        count, library = self.add(episode(1, text=b'old'))
        self.assertEqual((count, len(library.last_older)), (0, 1))
        self.assertEqual(list(self.ids()), [digest(episode(2, text=b'two'))])

    def test_two_versions_in_one_batch_leave_the_newer(self):
        count, _ = self.add(episode(1, text=b'one'), episode(3, text=b'three'), episode(2, text=b'two'))
        self.assertEqual(list(self.ids().values()), [3])

    def test_other_episodes_and_releases_are_left_alone(self):
        self.add(episode(text=b'one'), episode(number=207, text=b'other'))
        self.add(episode(1, text=b'two'))
        self.assertEqual(len(self.ids()), 2)

    def test_a_creator_story_of_the_number_they_all_shared_replaces_one_of_its_title_alone(self):
        # Audit FXD-7 (owner, 2026-12-29): every Creator story of before v1.3.0 is pack 30000's episode 1.
        def story(version, text, title, number=1):
            return episode(version, pack=30000, number=number, text=text, title=title)

        def titles():
            with ContentLibrary(self.target) as library:
                return sorted((e['titles'][0], e.get('revision')) for e in library.episodes if e['pack_id'] == 30000)
        self.add(story(1, b'one', 'The Big Day'))
        self.add(story(2, b'two', 'Another Story'))
        self.assertEqual(titles(), [('Another Story', 2), ('The Big Day', 1)])
        self.add(story(3, b'three', 'the  big day'))
        self.assertEqual(titles(), [('Another Story', 2), ('the  big day', 3)])
        self.add(story(1, b'four', 'Mine', number=7))
        self.add(story(2, b'five', 'Mine, Renamed', number=7))          # (a number of its own: as every other episode)
        self.assertEqual(titles(), [('Another Story', 2), ('Mine, Renamed', 2), ('the  big day', 3)])

    def test_a_copy_with_a_saved_game_is_asked_about(self):
        old = digest(episode(text=b'one'))
        self.add(episode(text=b'one'))
        saves = self.target / 'saves'
        saves.mkdir(exist_ok=True)
        (saves / f'{old}.shs-auto.json').write_text('{}', encoding='utf-8')
        with self.assertRaises(ReplaceSavedEpisodes) as raised:
            self.add(episode(1, text=b'two'))
        self.assertEqual([r['id'] for r in raised.exception.records], [old])
        self.assertEqual(list(self.ids()), [old])                       # nothing was written
        count, library = self.add(episode(1, text=b'two'), replace_saved=False)
        self.assertEqual(([r['id'] for r in library.last_kept], len(self.ids())), ([old], 2))
        self.add(episode(1, text=b'three'), replace_saved=True)
        self.assertEqual(list(self.ids()), [digest(episode(1, text=b'three'))])
        self.assertFalse((saves / f'{old}.shs-auto.json').exists())

    def test_a_save_made_at_the_end_is_not_a_game_in_progress(self):
        # The menu offers no Continue for a finished episode's save, so its replacement isn't asked about (owner, 2026-11-07).
        old = digest(episode(text=b'one'))
        self.add(episode(text=b'one'))
        saves = self.target / 'saves'
        saves.mkdir(exist_ok=True)
        auto, manual = saves / f'{old}.shs-auto.json', saves / f'{old}.shs-save.json'
        auto.write_text('{"pending": {"name": "episode_exit", "details": {}}, "scene_loads": 2}', encoding='utf-8')
        self.add(episode(1, text=b'two'))
        self.assertEqual(list(self.ids()), [digest(episode(1, text=b'two'))])
        self.assertFalse(auto.exists())
        # A halt before any scene loads is still resumable; a manual slot with progress beside a finished autosave counts.
        old = digest(episode(1, text=b'two'))
        auto = saves / f'{old}.shs-auto.json'
        auto.write_text('{"pending": {"name": "finished", "details": {}}, "scene_loads": 0}', encoding='utf-8')
        with self.assertRaises(ReplaceSavedEpisodes):
            self.add(episode(1, text=b'three'))
        auto.write_text('{"pending": {"name": "episode_exit", "details": {}}, "scene_loads": 2}', encoding='utf-8')
        (saves / f'{old}.shs-save.json').write_text('{"pending": {"name": "choice", "details": {}}}', encoding='utf-8')
        with self.assertRaises(ReplaceSavedEpisodes):
            self.add(episode(1, text=b'three'))

    def test_a_rebuild_with_the_same_scripts_keeps_the_saves_tree_and_undo_chain(self):
        # Owner, 2026-11-17 (SHS '11's Italian, resource 6): nothing to ask, the progress moves to the new copy.
        from exp_runtime.runtime import Session
        old = digest(episode(1, text=b'one'))
        self.add(episode(1, text=b'one'))
        saves = self.target / 'saves'
        saves.mkdir(exist_ok=True)
        (saves / f'{old}.shs-auto.json').write_text('{"pending": {"name": "choice", "details": {}}}', encoding='utf-8')
        (saves / f'{old}.shs-shot.jpg').write_bytes(b'shot')
        (saves / f'{old}.shs-undo').mkdir()
        (saves / f'{old}.shs-undo' / '1.json.gz').write_bytes(b'undo')
        scenes = self.target / Session.TREE_STATE_DIRECTORY / old
        scenes.mkdir(parents=True)
        (scenes / '1.json.gz').write_bytes(b'scene')
        (self.target / 'dtview').mkdir()
        (self.target / 'dtview' / f'{old}.json').write_text('{}', encoding='utf-8')
        count, library = self.add(episode(2, text=b'one', data=b'italian too'))
        new = digest(episode(2, text=b'one', data=b'italian too'))
        self.assertEqual((count, [(a['id'], b['id']) for a, b in library.last_carried], library.last_replaced), (1, [(old, new)], []))
        self.assertEqual(list(self.ids()), [new])
        self.assertEqual((saves / f'{new}.shs-auto.json').read_text(encoding='utf-8')[:12], '{"pending": ')
        self.assertTrue((saves / f'{new}.shs-shot.jpg').exists() and (saves / f'{new}.shs-undo' / '1.json.gz').exists())
        self.assertTrue((self.target / Session.TREE_STATE_DIRECTORY / new / '1.json.gz').exists())
        self.assertTrue((self.target / 'dtview' / f'{new}.json').exists())
        self.assertFalse(any(path.name.startswith(old) for path in saves.iterdir()))
        self.assertFalse((self.target / 'content' / f'{old}.exp').exists())
        record = next(e for e in ContentLibrary(self.target).episodes if e['id'] == new)
        self.assertEqual(record['carries'], [old])
        # A later data-only rebuild carries both older builds.
        self.add(episode(3, text=b'one', data=b'more'))
        record = next(e for e in ContentLibrary(self.target).episodes if e['pack_id'] == 31000)
        self.assertEqual(record['carries'], sorted([old, new]))

    def test_its_read_lines_and_chapter_trophies_follow_the_carried_copy(self):
        """Owner, 2026-12-02 (an update on the g54): the lines read and a bundle's chapters earned, kept in player.json
        under the old copy's id, go to the copy that carries it; the others stay."""
        from exp_runtime.menu import MenuState
        old = digest(episode(1, text=b'one'))
        self.add(episode(1, text=b'one'))
        with ContentLibrary(self.target) as library:
            state = MenuState(library)
            state.read_lines = {old: {'25001:4'}, 'other': {'1:2'}}
            state.chapter_trophies = {old: {7}}
            state.persist()
        _, library = self.add(episode(2, text=b'one', data=b'again'))
        new = digest(episode(2, text=b'one', data=b'again'))
        with ContentLibrary(self.target) as library:
            state = MenuState(library)
            record = next(e for e in library.episodes if e['id'] == new)
            self.assertTrue(state.adopt_carried(record))
            self.assertEqual((state.read_lines, state.chapter_trophies), ({new: {'25001:4'}, 'other': {'1:2'}}, {new: {7}}))
            self.assertFalse(state.adopt_carried(record))       # (once)

    def test_a_replaced_copy_hands_its_marks_but_not_its_saves_to_the_new_version(self):
        """Owner, 2026-12-08 (HSS r40 on the g54): a newer version with other scripts replaced 31 played episodes and their
        finished marks, play times and lines read stayed under the old ids. They follow it now (`follows`); a save of the
        old scripts doesn't, as it can't load in the new ones."""
        from types import SimpleNamespace
        from exp_runtime.content import EpisodeResources, progress_ids
        from exp_runtime.menu import MenuState
        first, second = digest(episode(1, text=b'one')), digest(episode(2, text=b'one', data=b'again'))
        self.add(episode(1, text=b'one'))
        self.add(episode(2, text=b'one', data=b'again'))                # (carried: same scripts)
        with ContentLibrary(self.target) as library:
            state = MenuState(library)
            state.finished, state.trophies = {first, 'other'}, {second}
            state.played = {second: 5.0}
            state.read_lines = {first: {'25001:4'}, second: {'25001:9'}, 'other': {'1:2'}}
            state.persist()
        count, library = self.add(episode(3, text=b'two'))
        new = digest(episode(3, text=b'two'))
        self.assertEqual(([(a['id'], b['id']) for a, b in library.last_followed], library.last_carried),
                         ([(second, new)], []))
        with ContentLibrary(self.target) as library:
            record = next(e for e in library.episodes if e['id'] == new)
            self.assertEqual((record.get('carries'), record['follows']), (None, sorted([first, second])))
            self.assertEqual(sorted(progress_ids(record)), sorted([first, second]))
            state = MenuState(library)
            self.assertTrue(state.adopt_carried(record))
            self.assertEqual(state.read_lines, {new: {'25001:4', '25001:9'}, 'other': {'1:2'}})
            app = SimpleNamespace(library=library, state=state)
            self.assertEqual(self.Application_ids(app), ({new}, {new}, {new: 5.0}))
        resources = SimpleNamespace(record=record, library=SimpleNamespace(profile='shs'),
                                    identity=dict(profile='shs', apk_sha256='p' * 64, episode_sha256=new))
        self.assertFalse(EpisodeResources.same_content(resources, dict(resources.identity, episode_sha256=second)))
        # A later data-only rebuild of the new version carries it and still follows the older two.
        self.add(episode(4, text=b'two', data=b'more'))
        record = next(e for e in ContentLibrary(self.target).episodes if e['pack_id'] == 31000)
        self.assertEqual((record['carries'], record['follows']), ([new], sorted([first, second])))

    @staticmethod
    def Application_ids(app):
        import os
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
        from exp_runtime.application import Application
        return (Application.finished_ids(app, app.library, app.state), Application.trophy_ids(app, app.library, app.state),
                Application.played_times(app, app.library, app.state))

    def test_a_save_from_a_carried_build_loads(self):
        from types import SimpleNamespace
        from exp_runtime.content import EpisodeResources
        identity = dict(profile='shs', apk_sha256='p' * 64, episode_sha256='b' * 64)
        resources = SimpleNamespace(record=dict(carries=['a' * 64]), library=SimpleNamespace(profile='shs'),
                                    identity=identity)
        same = lambda content: EpisodeResources.same_content(resources, content)
        self.assertTrue(same(dict(identity, episode_sha256='a' * 64)))
        self.assertFalse(same(dict(identity, episode_sha256='c' * 64)))
        self.assertFalse(same(dict(identity, apk_sha256='q' * 64, episode_sha256='a' * 64)))

    def test_the_episode_being_played_stays(self):
        old = digest(episode(text=b'one'))
        self.add(episode(text=b'one'))
        _, library = self.add(episode(1, text=b'two'), keep=(old,))
        self.assertEqual(([r['id'] for r in library.last_kept], len(self.ids())), ([old], 2))


class SyncTests(LibraryCase):
    """A sync that brings a build of an episode this device holds in another (sync_flow.ReceiveHost.apply_game)."""

    def receive(self, held, held_save, sent, saves):
        """This device's library with `held` and its save, after a sync of `sent` and `saves` ({EXP: save text}).
        Returns (the saves by their episode's EXP, what the backup made first would hold, the phrases)."""
        from types import SimpleNamespace
        from exp_runtime.progress_bundle import progress_files, write_bundle
        from exp_runtime.sync_flow import ReceiveHost
        self.add(held)
        mine = self.target / 'saves'
        mine.mkdir(exist_ok=True)
        if held_save is not None:
            (mine / f'{digest(held)}.shs-auto.json').write_text(held_save, encoding='utf-8')
        sender, stage, backup = self.root / 'sender', self.root / 'stage', {}
        (sender / 'saves').mkdir(parents=True)
        for data, text in saves.items():
            (sender / 'saves' / f'{digest(data)}.shs-auto.json').write_text(text, encoding='utf-8')
        write_bundle(sender, 'shs', {}, {}, stage / 'progress.zip')
        (stage / 'episodes' / '0').mkdir(parents=True)
        (stage / 'episodes' / '0' / 'sent.exp').write_bytes(sent)

        def back_up(library, player, *, keep, **_):
            backup.update({name: path.read_text(encoding='utf-8') for name, path in progress_files(library.directory) if keep(name)})
        app = SimpleNamespace(back_up_progress=back_up, player_data=lambda state: {})
        with ContentLibrary(self.target) as library:
            parts = ReceiveHost(SimpleNamespace(app=app, pending={})).apply_game(
                dict(categories=['progress', 'episodes'], backup=True), stage, library, SimpleNamespace())
        return {path.name.split('.')[0]: path.read_text(encoding='utf-8') for path in mine.glob('*.json')}, backup, parts

    def test_the_sent_save_stays_over_the_one_a_newer_build_carries(self):
        """The device's own older save took the place of the sent one, which the message counted (2026-12-27)."""
        old, new = episode(1), episode(2, data=b'a new picture')
        saves, backup, parts = self.receive(old, '{"at": 3}', new, {new: '{"at": 5}'})
        self.assertEqual(saves, {digest(new): '{"at": 5}'})
        self.assertEqual(backup, {f'saves/{digest(new)}.shs-auto.json': '{"at": 3}'})
        self.assertEqual(parts, (['1 saved game', '1 episode'], []))
        self.assertEqual(list(self.ids()), [digest(new)])

    def test_an_older_copy_stays_for_a_save_the_sync_brings(self):
        old, new = episode(1), episode(2, text=b'two')
        saves, _, parts = self.receive(old, None, new, {old: '{"at": 5}'})
        self.assertEqual((saves, set(self.ids())), ({digest(old): '{"at": 5}'}, {digest(old), digest(new)}))

    def test_an_older_copy_goes_with_its_finished_save(self):
        old, new = episode(1), episode(2, text=b'two')
        done = '{"pending": {"name": "episode_exit"}, "scene_loads": 2}'
        saves, _, parts = self.receive(old, None, new, {old: done, new: '{"at": 1}'})
        self.assertEqual((saves, list(self.ids())), ({digest(new): '{"at": 1}'}, [digest(new)]))


class AppQuestionTests(unittest.TestCase):
    def setUp(self):
        import os
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime.application import Application
        self.Application = Application
        self.app = Mock(import_paths_pending=['a.exp'])
        self.error = ReplaceSavedEpisodes([dict(id='x', name='x.exp', titles=['2.6 Wendy vs. Lenny'])])

    def test_the_menu_asks_and_either_answer_finishes_the_import(self):
        self.Application.ask_replace_saved(self.app, self.error)
        title, text, verb, yes = self.app.shell.confirm.call_args[0]
        self.assertEqual((title, verb), ('Replace Saved Episodes?', 'Replace'))
        self.assertIn('2.6 Wendy vs. Lenny', text)
        yes()
        self.app.add_episode_files.assert_called_with(['a.exp'], replace_saved=True)
        self.app.shell.confirm.call_args[1]['cancel']()
        self.app.add_episode_files.assert_called_with(['a.exp'], replace_saved=False)

    def test_the_question_is_asked_on_the_menu_not_behind_the_file_browser(self):
        self.app.screen = 'browser'
        self.Application.ask_replace_saved(self.app, self.error)
        self.app.show.assert_called_once_with('main', remember=False)
        self.app.shell.confirm.assert_called_once()
        self.app.show.reset_mock()
        self.app.screen = 'picker'                          # (a file dropped on a list: the window draws over it)
        self.Application.ask_replace_saved(self.app, self.error)
        self.app.show.assert_not_called()

    def test_the_import_counts_as_asking_until_its_window_goes(self):
        """The phones keep their copies of the picked files that long."""
        from types import SimpleNamespace
        asked = self.Application.import_asked.fget
        shell = SimpleNamespace(CONFIRM_MENU=1000, stack=SimpleNamespace(stack=[]), declined=None)

        def confirm(title, text, verb, action, cancel=None):
            shell.declined = cancel
            shell.stack.stack.append(shell.CONFIRM_MENU)
        shell.confirm = confirm
        app = SimpleNamespace(shell=shell, import_question=None, import_paths_pending=['a.exp'], add_episode_files=Mock())
        self.assertFalse(asked(app))
        self.Application.ask_replace_saved(app, self.error)
        self.assertTrue(asked(app))
        shell.stack.stack.clear()                           # closed without an answer
        self.assertFalse(asked(app))
        confirm('Delete?', '', 'Delete', None, cancel=Mock())       # another question is not the import's
        self.assertFalse(asked(app))
        app.shell = None
        self.assertFalse(asked(app))

    def test_a_stranger_add_on_is_asked_about_and_its_answer_kept_for_the_next_question(self):
        # Audit IMP-4.
        from exp_runtime.content import ReplaceAddons
        held = dict(title='Music Pack')
        error = ReplaceAddons([(held, dict(title='Art Pack')), (held, dict(title='music pack'))])
        self.Application.ask_replace_addons(self.app, error)
        title, text, verb, yes = self.app.shell.confirm.call_args[0]
        self.assertEqual((title, verb), ('Replace Add-On?', 'Replace'))
        self.assertIn('"Music Pack" with "Art Pack", "Music Pack" with a much smaller file', text)
        yes()
        self.app.add_episode_files.assert_called_with(['a.exp'], replace_addons=True)
        self.app.shell.confirm.call_args[1]['cancel']()
        self.app.add_episode_files.assert_called_with(['a.exp'], replace_addons=False)
        self.app.addons_answer = False                      # (what add_episode_files kept)
        self.Application.ask_replace_saved(self.app, self.error)
        self.app.shell.confirm.call_args[0][3]()
        self.app.add_episode_files.assert_called_with(['a.exp'], replace_saved=True, replace_addons=False)
        self.app.shell = None
        self.Application.ask_replace_addons(self.app, error)
        self.app.add_episode_files.assert_called_with(['a.exp'], replace_addons=False)

    def test_a_menu_without_a_confirmation_window_keeps_them(self):
        self.app.shell = None
        self.Application.ask_replace_saved(self.app, self.error)
        self.app.add_episode_files.assert_called_once_with(['a.exp'], replace_saved=False)

    def test_the_result_says_what_was_replaced_kept_and_left_out(self):
        self.app.library = Mock(last_addons_added=0, last_store_added=False, last_addons_left=[], last_addons_replaced=[dict(title='Art Pack')], last_replaced=[1, 2], last_kept=[1], last_older=[1], last_carried=[])
        self.assertEqual(self.Application.added_text(self.app, 3),
                         'Added 3 episodes. 2 older copies were replaced. 1 older copy with a saved game was kept. '
                         '1 older version was left out: a newer one is here. Replaced: Art Pack.')
        self.app.library = Mock(last_addons_added=0, last_store_added=False, last_addons_left=[], last_addons_replaced=[], last_replaced=[], last_kept=[], last_older=[], last_carried=[1])
        self.assertEqual(self.Application.added_text(self.app, 1),
                         'Added 1 episode. 1 older copy was updated; its saved games carry on.')


class CreatorTests(unittest.TestCase):
    def test_a_project_carries_its_version_through_export_and_import(self):
        from exp_runtime.creator.compiler import compile_project
        from exp_runtime.creator.model import Project, project_from_record, project_record
        from exp_runtime.creator.native import import_exp
        project = Project(episode_version=4)
        self.assertEqual(project_from_record(project_record(project)).episode_version, 4)
        data = compile_project(project)
        self.assertEqual(episode_revision(ExpArchive(data)), 4)
        self.assertEqual(import_exp(data).episode_version, 4)
        self.assertIsNone(episode_revision(ExpArchive(compile_project(Project()))))
        record = project_record(Project())
        del record['episode_version']                                   # (a project saved before versions)
        self.assertIsNone(project_from_record(record).episode_version)


if __name__ == '__main__':
    unittest.main()
