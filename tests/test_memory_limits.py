"""What the app keeps to be quick has a limit, and goes when a device is short of memory (audit PERF-1, 2, 4, 5, 6, 8, 9,
PLAT-12, IMP-8, 2026-12-28)."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
from zipfile import ZIP_DEFLATED, ZipFile

import pygame

from exp_runtime import content, episode_picker, unread
from exp_runtime.application import Application
from exp_runtime.content import ContentError, ContentLibrary, PackageReads, digest, import_game
from exp_runtime.episode_picker import PickerModel
from test_addon_management import FAKE_NATIVE, Library, make_apk, story
from test_episode_index import record
from test_episode_picker import library_with


class PreviewTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.records = [record(n, 5, n, f'Story {n}') for n in range(1, 13)]
        limit = mock.patch.object(episode_picker, 'PREVIEWS_KEPT', 5)
        limit.start()
        self.addCleanup(limit.stop)
        self.model = PickerModel(library_with(Path(temporary.name), self.records, previews={}))

    def test_only_the_last_tiles_pictures_stay(self):
        first, second = self.records[:2]
        kept = self.model.preview(first)
        self.model.preview(second)
        for entry in self.records[2:]:
            self.model.preview(entry)
            self.assertIs(self.model.preview(first), kept)              # (still in use: it stays)
            self.assertLessEqual(len(self.model._previews), 5)
        self.assertNotIn(second['id'], self.model._previews)
        self.assertEqual(self.model.preview(second).get_size(), kept.get_size())        # (read again)

    def test_pictures_asked_for_and_scrolled_past_do_not_pile_up(self):
        for entry in self.records:
            self.model.want_preview(entry)
        while self.model._decoder is not None:
            pass
        self.assertLessEqual(len(self.model._decoded), 5)
        self.assertIn(self.records[-1]['id'], self.model._decoded)
        self.model.preview(self.records[0])
        self.model.release_previews()
        self.assertEqual((len(self.model._previews), len(self.model._decoded)), (0, 0))


class PackageReadsTests(unittest.TestCase):
    def test_the_least_recently_used_go_past_the_limit(self):
        reads, asked = PackageReads(100), []

        def ask(key, size=40):
            return reads.get(key, lambda: asked.append(key) or bytes(size))
        ask('a'), ask('b'), ask('a'), ask('c')                           # c takes b's place, a being newer
        self.assertEqual((asked, reads.held), (['a', 'b', 'c'], 80))
        ask('a')
        self.assertEqual(asked, ['a', 'b', 'c'])
        self.assertEqual((len(ask('b')), asked[-1]), (40, 'b'))
        ask('big', 500)                                                  # one larger than the limit is kept, alone
        ask('big', 500)
        self.assertEqual((asked.count('big'), reads.held), (1, 500))
        reads.clear()
        self.assertEqual(reads.held, 0)

    def test_a_failed_read_is_not_kept(self):
        reads = PackageReads()

        def broken():
            raise ContentError('missing')
        for _ in range(2):
            with self.assertRaises(ContentError):
                reads.get(1, broken)
        self.assertEqual(reads.get(1, lambda: b'x'), b'x')


class CountTests(unittest.TestCase):
    def test_every_count_is_kept_packed_and_only_a_few_as_sets(self):
        library = SimpleNamespace(directory='nowhere')
        counts = {f'{n:064x}': unread.Count(frozenset(range(n, n + 50)), frozenset({n}), frozenset({(n, n + 1)}))
                  for n in range(100)}
        held = unread._held(library)
        for key, count in counts.items():
            held[key] = count
        self.assertLessEqual(len(held.decoded), held.DECODED)
        for key, count in counts.items():
            self.assertEqual(unread.known(library, dict(id=key)), count)
        unread.release_counts(library)
        self.assertEqual(len(held.decoded), 0)
        self.assertEqual(unread.known(library, dict(id=key)), count)


class ProgressTests(Library):
    def app(self):
        app = Application.__new__(Application)
        app.library, app.game, app.shot_cache, app.picker, app.game_view = self.library, None, {}, None, None
        app.state = SimpleNamespace(library=self.library, finished=set(), trophies=set(), played={}, name_sets={},
                                    names={}, name_set=lambda record: None, persist=lambda: None,
                                    resume_path=mock.Mock(return_value=None),
                                    remember_ended=lambda: None)
        return app

    def test_a_lists_progress_is_worked_out_again_only_when_it_changes(self):
        app, walks = self.app(), []
        real = content.progress_ids
        ids = [e['id'] for e in self.library.episodes]
        with mock.patch('exp_runtime.application.progress_ids', lambda e: walks.append(e['id']) or real(e)):
            app.state.finished.add(ids[0])
            app.state.played[ids[0]] = 5.
            for _ in range(3):
                self.assertEqual(app.finished_ids(), {ids[0]})
                self.assertEqual(app.played_times(), {ids[0]: 5.})
            count = len(walks)
            app.finished_ids().clear()                                   # (the caller's own copy)
            self.assertEqual(app.finished_ids(), {ids[0]})
            self.assertEqual(len(walks), count)
            app.state.finished.remove(ids[0])                            # as many as before, another one
            app.state.finished.add(ids[1])
            app.state.played[ids[0]] = 7.
            self.assertEqual((app.finished_ids(), app.played_times()), ({ids[1]}, {ids[0]: 7.}))
            app.state.trophies.add(ids[1])
            self.assertEqual(app.trophy_ids(), {ids[1]})
            self.add('Another.exp', story('Another'))
            app.state.finished.add(new := next(e['id'] for e in self.library.episodes if e['id'] not in ids))
            self.assertEqual(app.finished_ids(), {ids[1], new})

    def test_options_asks_for_the_names_page_without_walking_the_library_each_frame(self):
        from exp_runtime.data_scope import game_scope
        from exp_runtime.desktop_names import NamePages
        app = self.app()
        app.data_scope = mock.Mock(side_effect=lambda action: game_scope(self.library, app.game_view))
        pages = NamePages(app, SimpleNamespace(pause=None))
        first = pages.names()
        self.assertIs(pages.names(), first)
        self.assertEqual(app.data_scope.call_count, 1)
        app.game_view = dict(key='shs/nr', title='New Rules', packs=frozenset({31300}))
        pages.names()
        self.assertEqual(app.data_scope.call_count, 2)
        self.add('Another.exp', story('Another'))
        pages.names()
        self.assertEqual(app.data_scope.call_count, 3)

    def test_a_library_nobody_played_asks_for_no_save(self):
        app = self.app()
        self.assertFalse((self.folder / 'saves').exists())
        app.refresh_saves()
        app.state.resume_path.assert_not_called()
        self.assertEqual(app.saved, set())

    def test_which_add_ons_an_episode_needs_is_read_without_its_whole_file(self):
        self.library._episode_requires.clear()
        with mock.patch.object(Path, 'read_bytes', side_effect=AssertionError('read whole')):
            self.assertEqual([r['titles'][0] for r in self.library.addon_users(self.held)], ['Needs it'])

    def test_short_of_memory_everything_kept_goes_and_the_library_still_reads(self):
        app = self.app()
        app.picker = mock.Mock()
        app.shot_cache['x'] = object()
        self.library._package_reads.get('x', lambda: b'data')
        app.release_memory()
        app.picker.release_pictures.assert_called_once_with()
        self.assertEqual((app.shot_cache, self.library._package_reads.held), ({}, 0))
        app.picker = app.library = None
        app.release_memory()                                             # (the game chooser: nothing open)

    def test_a_list_another_takes_the_place_of_lets_its_pictures_go(self):
        app = self.app()
        first, second = mock.Mock(), mock.Mock()
        app.picker = first
        app.picker = first
        first.release_pictures.assert_not_called()
        app.picker = second
        first.release_pictures.assert_called_once_with()
        app.picker = None
        second.release_pictures.assert_called_once_with()

    def test_a_lists_kept_rows_go_with_its_pictures(self):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        shown = HdEpisodeList.__new__(HdEpisodeList)
        shown.model = mock.Mock()
        shown._row_store, shown._rows, shown._base = ('look', {1: 'row'}), ('key', 'rows', []), ('key', 'base')
        shown.release_pictures()
        self.assertEqual(sorted(shown.__dict__), ['_faces', 'model'])

    def test_the_menus_fonts_are_kept_for_the_library_not_the_list(self):
        import gc
        import weakref
        from exp_runtime import hd_ui

        class Screen(hd_ui.HdUi):
            def __init__(self, library):
                self.library = library
        library = mock.Mock()
        with mock.patch.object(hd_ui, 'system_font_path', return_value=None), \
                mock.patch.object(hd_ui.pygame.font, 'Font', side_effect=lambda *a: object()):
            hd_ui._font.cache_clear()
            self.addCleanup(hd_ui._font.cache_clear)
            one, two = Screen(library), Screen(library)
            self.assertIs(one.font(14), two.font(14))
        gone = weakref.ref(one)
        del one
        gc.collect()
        self.assertIsNone(gone())


class FirstImportTests(Library):
    def test_a_large_add_on_in_a_first_import_is_streamed(self):
        from exp_runtime.addons import provides_bytes
        from test_content import archive, metadata
        from test_vm import program
        big = archive({1: metadata('The Rounds (addon)'), 4: provides_bytes('rounds', 'The Rounds', 1),
                       26001: bytes(range(256)) * 64})
        apk = self.root / 'first.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        zipped = self.root / 'all.zip'
        with ZipFile(zipped, 'w', ZIP_DEFLATED) as package:
            package.writestr('Rounds.exp', big)
            package.writestr('Small.exp', self.addon)
            package.writestr('Story.exp', story('Plays', (('rounds', 1),)))
        real, sizes = content.ExpArchive, []
        with mock.patch.object(content, 'MAX_PAYLOAD', 4096), \
                mock.patch.object(content, 'ExpArchive', lambda data: sizes.append(len(data)) or real(data)):
            import_game(apk, [zipped], self.root / 'first')
        self.assertNotIn(len(big), sizes)                                # (never read whole)
        with ContentLibrary(self.root / 'first') as library:
            held = {a['addon']: a for a in library.addons}
            self.assertEqual(set(held), {'rounds', 'packs'})
            self.assertEqual((held['rounds']['sha256'], (library.directory / held['rounds']['file']).read_bytes()),
                             (digest(big), big))
            self.assertIn('Plays', [r['titles'][0] for r in library.episodes])
        huge = archive({1: metadata('Too Big'), 25001: program(0x33).to_bytes(), 26001: bytes(8192)})
        (self.root / 'Huge.exp').write_bytes(huge)
        (self.root / 'Story.exp').write_bytes(story('Plays'))
        with mock.patch.object(content, 'MAX_PAYLOAD', 4096), \
                self.assertRaisesRegex(ContentError, 'only an add-on may be larger'):
            import_game(apk, [self.root / 'Story.exp', self.root / 'Huge.exp'], self.root / 'second')
        self.assertFalse((self.root / 'second').exists())
        self.assertTrue(FAKE_NATIVE)


class FirstUseTests(unittest.TestCase):
    """Audit SPD-3 (owner, 2026-12-29): a story's screens are made when they're first drawn, and let go at the main menu."""

    def test_a_picture_is_made_when_asked_for_kept_and_made_again_once_let_go(self):
        from exp_runtime.on_first_use import let_go, on_first_use
        made = []

        class Renderer:
            canvas = on_first_use(lambda self: made.append(self.size) or [self.size])

            def __init__(self, size):
                self.size = size

        class Taller(Renderer):
            layer = on_first_use(lambda self: ['layer'])
        one = Taller(5)
        self.assertEqual((made, vars(one)), ([], {'size': 5}))
        held = one.canvas
        self.assertIs(one.canvas, held)
        self.assertEqual((one.layer, made), (['layer'], [5]))
        one.canvas = ['another']                        # (a frame of another size: the renderers assign theirs)
        self.assertEqual(one.canvas, ['another'])
        let_go(one)
        self.assertEqual(vars(one), {'size': 5})
        self.assertEqual((one.canvas, made), ([5], [5, 5]))
        for other in (None, 3, 'text', SimpleNamespace(canvas=1)):
            let_go(other)                               # (a view's other attributes)

    def test_no_storys_screen_renderer_makes_its_canvas_as_the_story_opens(self):
        from exp_runtime import (desktop_football_hd, desktop_input, desktop_loading, desktop_message, desktop_message_hd,
                                 desktop_nr_arena, desktop_picker, desktop_title)
        from exp_runtime.on_first_use import on_first_use
        for owner in (desktop_football_hd.HdFootballRenderer, desktop_input.InputRenderer, desktop_loading.LoadingRenderer,
                      desktop_loading.HdLoadingRenderer, desktop_message.MessageRenderer, desktop_message_hd.HdMessageRenderer,
                      desktop_nr_arena.NRArenaRenderer, desktop_picker.HdCharacterPickerRenderer, desktop_title.HdTitleRenderer):
            self.assertIsInstance(vars(owner)['canvas'], on_first_use, owner.__name__)


if __name__ == '__main__':
    unittest.main()
