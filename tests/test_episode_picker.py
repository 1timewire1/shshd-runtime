import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
from io import BytesIO
import json
from collections import defaultdict
from types import SimpleNamespace
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import pygame

from exp_runtime.hd_scale import S

from exp_runtime import episode_thumbnails
from exp_runtime.content import ContentLibrary, digest, import_game
from exp_runtime.desktop_episode_picker import HdEpisodePicker, ROW_HEIGHT, TILE_STEP, TILE_X
from exp_runtime.episode_catalog import CatalogEntry, EpisodeCatalog
from exp_runtime.episode_picker import PickerModel, TILE_PIXELS
from test_content import FAKE_NATIVE, archive, make_apk
from test_episode_index import png, record
from test_vm import program

BUNDLE = 'Payload/Surviving_HS.app/'


def picture(size, color):
    surface = pygame.Surface(size)
    surface.fill(color)
    stream = BytesIO()
    pygame.image.save(surface, stream, 'x.png')
    return stream.getvalue()


def meta(pack, episode, title):
    result = struct.pack('>HH', pack, episode)
    for _ in range(5):
        data = title.encode()
        result += struct.pack('>H', len(data)) + data
    return result


class FakeLibrary:
    def __init__(self, directory, episodes, catalog=None, ipa=None):
        self.directory, self.episodes = Path(directory), episodes
        self.catalog = catalog or EpisodeCatalog()
        self.hd_ipa = ipa
        self.hd_members = {}
        self.hd_art_mode = 'off'
        self._twins = None

    def twin_store(self):
        from exp_runtime.hd_twins import TwinStore
        if self._twins is None:
            self._twins = TwinStore(self.directory)
        return self._twins


def library_with(root, episodes, catalog=None, previews=None):
    ipa = None
    if previews is not None:
        stream = BytesIO()
        with ZipFile(stream, 'w') as archive_:
            for name, data in previews.items():
                archive_.writestr(BUNDLE + name, data)
        ipa = ZipFile(stream)          # in memory: nothing to keep open on disk
    return FakeLibrary(root, episodes, catalog, ipa)



class ModelTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_duplicates_are_hidden_in_favour_of_the_hd_release_and_standard_episodes_are_marked(self):
        hd = record(1, 101, 1, 'Making Some Dough', variant='hd')
        twin = record(2, 101, 1, 'Making Some Dough', variant='standard')
        lone = record(3, 101, 2, 'Only Standard', variant='standard')
        catalog = EpisodeCatalog([CatalogEntry(101, 1, 'Making Some Dough', 'SEASON 1', '', 'hd')])
        model = PickerModel(library_with(self.root, [hd, twin, lone], catalog, previews={}))
        self.assertEqual({r['id'] for r in model.records}, {hd['id'], lone['id']})
        self.assertEqual([row.title for row in model.rows], ['Season 1'])
        self.assertFalse(model.is_standard(hd))
        self.assertTrue(model.is_standard(lone))
        self.assertEqual(model.position[lone['id']], (0, 1))

    def test_a_translated_episode_shows_its_games_tag_beside_its_twin(self):
        # shs profile LEGACY_GAMES: a New Rules translation (tagged on import) shows "NR" in New Rules' blue in place
        # of "SD", under its own category, and beside its smartphone twin rather than hidden as its copy.
        from exp_runtime.shs.profile import LEGACY_GAMES
        hd = record(1, 101, 1, 'Making Some Dough', variant='hd')
        lone = record(3, 101, 2, 'Only Standard', variant='standard')
        translated = dict(record(4, 31300, 2, 'Making Some Dough', variant='standard'), legacy='SHSNR',
                          category='New Rules')
        catalog = EpisodeCatalog([CatalogEntry(101, 1, 'Making Some Dough', 'SEASON 1', '', 'hd')])
        model = PickerModel(library_with(self.root, [hd, lone, translated], catalog, previews={}))
        self.assertIn(translated['id'], {r['id'] for r in model.records})
        self.assertEqual([model.mark(r) for r in (hd, lone, translated)], [None, 'SD', 'NR'])
        self.assertEqual([model.mark_color(r) for r in (lone, translated)], [None, LEGACY_GAMES['SHSNR']['color']])
        self.assertIn('New Rules', [row.title for row in model.rows])

    def test_chronological_mode_groups_by_year_instead_of_category(self):
        early = record(1, 101, 1, 'Early One', variant='hd')
        later = record(2, 201, 1, 'Later One', variant='hd')
        bundle = record(3, 1401, 1, 'A Redundant Bundle', variant='hd')
        catalog = EpisodeCatalog([CatalogEntry(101, 1, 'Early One', 'SEASON 1', '', 'hd'),
                                  CatalogEntry(201, 1, 'Later One', 'SEASON 2', '', 'hd')])
        dates = {'Early One': '2010-01-01', 'Later One': '2011-06-01', 'A Redundant Bundle': '2011-01-01'}
        with patch('exp_runtime.episode_picker.RELEASE_DATES', dates), \
             patch('exp_runtime.episode_picker.REDUNDANT_BUNDLES', frozenset({'A Redundant Bundle'})), \
             patch('exp_runtime.episode_picker.VOTE_PACKAGES', frozenset()):
            model = PickerModel(library_with(self.root, [early, later, bundle], catalog, previews={}),
                                chronological=True)
        self.assertTrue(model.chronological)
        self.assertEqual([row.title for row in model.rows], ['2010', '2011', 'Season Bundles'])

    def test_subtitle_names_the_category_only_in_chronological_mode(self):
        early = record(1, 101, 1, 'Early One', variant='hd')
        undated = record(2, 201, 1, 'No Date Yet', variant='hd')
        catalog = EpisodeCatalog([CatalogEntry(101, 1, 'Early One', 'SEASON 1', '', 'hd'),
                                  CatalogEntry(201, 1, 'No Date Yet', 'SEASON 2', '', 'hd')])
        dates = {'Early One': '2010-01-22'}
        library = library_with(self.root, [early, undated], catalog, previews={})
        with patch('exp_runtime.episode_picker.RELEASE_DATES', dates), \
             patch('exp_runtime.episode_picker.REDUNDANT_BUNDLES', frozenset()), \
             patch('exp_runtime.episode_picker.VOTE_PACKAGES', frozenset()):
            chronological = PickerModel(library, chronological=True)
            self.assertEqual(chronological.subtitle(early), 'SEASON 1 - Airdate: 01/22/2010')
            self.assertEqual(chronological.subtitle(undated), 'SEASON 2')     # no date: category alone
        categorized = PickerModel(library)
        with patch('exp_runtime.episode_picker.RELEASE_DATES', dates):
            self.assertEqual(categorized.subtitle(early), 'Airdate: 01/22/2010')     # no category, redundant
            self.assertIsNone(categorized.subtitle(undated))                         # no date at all

    def test_without_an_hd_bundle_the_standard_release_shows_and_nothing_is_marked(self):
        hd = record(1, 101, 1, 'Making Some Dough', variant='hd')
        twin = record(2, 101, 1, 'Making Some Dough', variant='standard')
        model = PickerModel(library_with(self.root, [hd, twin]))
        self.assertEqual([r['id'] for r in model.records], [twin['id']])
        self.assertFalse(model.is_standard(twin))

    def test_only_standard_episodes_next_to_an_hd_bundle_get_no_marker(self):
        only = record(1, 101, 1, 'Plain', variant='standard')
        model = PickerModel(library_with(self.root, [only], previews={}))
        self.assertFalse(model.is_standard(only))

    def test_with_hd_art_on_full_coverage_drops_the_marker_but_partial_or_unmeasured_keeps_it(self):
        hd = record(1, 101, 1, 'Making Some Dough', variant='hd')
        full = record(2, 101, 2, 'Fully Covered', variant='standard')
        partial = record(3, 101, 3, 'Partially Covered', variant='standard')
        unmeasured = record(4, 101, 4, 'Unmeasured', variant='standard')
        library = library_with(self.root, [hd, full, partial, unmeasured], previews={})
        library.hd_art_mode = 'twins'
        library.twin_store().write_coverage({
            full['id']: {'total': 5, 'matched': 5},
            partial['id']: {'total': 5, 'matched': 4},
        })
        model = PickerModel(library)
        self.assertFalse(model.is_standard(full))
        self.assertTrue(model.is_standard(partial))
        self.assertTrue(model.is_standard(unmeasured))

    def test_apk_bundled_episodes_are_never_marked_standard(self):
        bundled = dict(record(1, 5, 9, 'Football Star', variant='standard'), builtin='football-star', file='content/x.exp')
        hd = record(2, 101, 1, 'HD one', variant='hd')
        model = PickerModel(library_with(self.root, [bundled, hd], previews={}))
        self.assertFalse(model.is_standard(bundled))

    def test_preview_prefers_the_bundle_then_the_generated_card_then_the_placeholder(self):
        episode = record(1, 401, 24, 'Typo id')
        library = library_with(self.root, [episode], previews={
            'preview_401_64.jpg': picture((216, 290), (200, 0, 0)),
            episode_thumbnails.MISSING: picture((216, 290), (0, 0, 200))})
        model = PickerModel(library)
        self.assertEqual(model.preview(episode).get_size(), TILE_PIXELS)
        self.assertEqual(model.preview(episode).get_at((5, 5))[:3], (200, 0, 0))
        # Without a bundled preview a cached card wins, and without that the placeholder.
        other = record(2, 5, 5, 'Nothing bundled')
        model = PickerModel(library_with(self.root, [other], previews={episode_thumbnails.MISSING: picture((216, 290), (0, 0, 200))}))
        self.assertEqual(model.preview(other).get_at((5, 5))[:3], (0, 0, 200))
        path = episode_thumbnails.thumbnail_path(model.library, other)
        path.parent.mkdir(parents=True)
        path.write_bytes(picture((432, 580), (0, 200, 0)))
        model.forget_preview(other['id'])
        self.assertEqual(model.preview(other).get_at((5, 5))[:3], (0, 200, 0))

    def wait_for_decoder(self, model):
        import time
        deadline = time.monotonic() + 5
        while model._decoder is not None and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertIsNone(model._decoder)

    def test_a_preview_soon_comes_from_a_thread_that_then_ends(self):
        episode = record(1, 5, 5, 'Soon')
        library = library_with(self.root, [episode], previews={
            episode_thumbnails.preview_names(episode)[0]: picture((432, 580), (200, 0, 0))})
        model = PickerModel(library)
        self.assertIsNone(model.preview_soon(episode))
        self.wait_for_decoder(model)
        image = model.preview_soon(episode)
        self.assertEqual(image.get_size(), TILE_PIXELS)
        self.assertEqual(image.get_at((5, 5))[:3], (200, 0, 0))
        self.assertIs(model.preview(episode), image)        # the same one, kept
        self.assertIs(model.preview_soon(episode), image)
        model.want_preview(episode)                         # nothing to do
        self.assertIsNone(model._decoder)

    def test_tiles_wait_on_the_apps_placeholder_decoded_once_else_the_flat_card(self):
        episode = record(1, 5, 5, 'Soon')
        model = PickerModel(library_with(self.root, [episode], previews={
            episode_thumbnails.MISSING: picture((216, 290), (0, 0, 200))}))
        with patch.object(episode_thumbnails, 'missing_preview', wraps=episode_thumbnails.missing_preview) as read:
            image = model.waiting_preview()
            self.assertIs(model.waiting_preview(), image)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(image.get_size(), TILE_PIXELS)
        self.assertEqual(image.get_at((5, 5))[:3], (0, 0, 200))
        model = PickerModel(library_with(self.root, [episode]))
        self.assertEqual(model.waiting_preview().get_at((5, 5))[:3], (70, 78, 100))
        # Cause of Death keeps the flat card, whatever its art source holds.
        model = PickerModel(library_with(self.root, [episode], previews={
            episode_thumbnails.MISSING: picture((216, 290), (0, 0, 200))}))
        model.cod = object()
        self.assertEqual(model.waiting_preview().get_at((5, 5))[:3], (70, 78, 100))

    def test_nothing_to_show_or_a_library_gone_is_the_flat_card_not_a_stuck_tile(self):
        lone = record(1, 5, 5, 'Nothing')
        model = PickerModel(library_with(self.root, [lone]))
        self.assertIsNone(model.preview_soon(lone))
        self.wait_for_decoder(model)
        self.assertEqual(model.preview_soon(lone).get_at((5, 5))[:3], (70, 78, 100))
        model = PickerModel(library_with(self.root, [lone]))
        with patch.object(model, '_decode_preview', side_effect=ValueError('closed')), self.assertLogs(level='WARNING'):
            self.assertIsNone(model.preview_soon(lone))
            self.wait_for_decoder(model)
        self.assertEqual(model.preview_soon(lone).get_at((5, 5))[:3], (70, 78, 100))

    def test_the_newest_asked_for_goes_first_and_a_forgotten_one_is_not_kept(self):
        import threading
        first, second, third = (record(i, 5, i, f'T{i}') for i in (1, 2, 3))
        model = PickerModel(library_with(self.root, [first, second, third]))
        hold, taken, order = threading.Event(), threading.Event(), []

        def decode(entry):
            taken.set()
            hold.wait(5)
            order.append(entry['id'])

        with patch.object(model, '_decode_preview', side_effect=decode):
            model.want_preview(first)
            # In hand before the others are asked for: a decoder thread that started late took `third` first (Android CI,
            # 2026-11-19).
            self.assertTrue(taken.wait(5))
            model.want_preview(second)
            model.want_preview(third)
            model.want_preview(second)
            model.forget_preview(first['id'])
            hold.set()
            self.wait_for_decoder(model)
        self.assertEqual(order[-2:], [second['id'], third['id']])
        self.assertNotIn(first['id'], model._decoded)
        self.assertEqual(set(model._decoded), {second['id'], third['id']})

    def test_a_flat_card_stands_in_when_nothing_else_exists(self):
        lone = record(1, 5, 5, 'Nothing')
        model = PickerModel(library_with(self.root, [lone]))
        self.assertEqual(model.preview(lone).get_size(), TILE_PIXELS)

    def test_missing_records_skips_bundled_cached_and_already_failed_episodes(self):
        bundled, cached, failed, todo = (record(i, 101, i, f'T{i}') for i in range(1, 5))
        library = library_with(self.root, [bundled, cached, failed, todo], previews={'preview_101_1.jpg': picture((4, 4), (1, 1, 1))})
        thumbs = self.root / 'thumbs'
        thumbs.mkdir()
        (thumbs / f'{cached["id"]}.jpg').write_bytes(b'x')
        (thumbs / f'{failed["id"]}.none').write_bytes(episode_thumbnails.MARKER)
        self.assertEqual(episode_thumbnails.missing_records(library, library.episodes), [todo])

    def test_a_render_that_fails_is_tried_again_and_only_no_card_is_remembered(self):
        """The g54's CoD grid stayed blank: its first setup failed every preview and each failure was marked `.none`
        ("no title card") for good (owner, 2026-11-21). A failure is left for the next launch, or Rebuild Previews."""
        broken, cardless = (record(i, 101, i, f'T{i}') for i in range(1, 3))
        library = library_with(self.root, [broken, cardless])
        self.addCleanup(episode_thumbnails.FAILED.clear)

        def capture(library, record):
            if record['id'] == broken['id']:
                raise OSError('font missing')
            return None                                             # no title card
        with patch.object(episode_thumbnails, 'capture_title_card', capture), \
                patch.object(episode_thumbnails, 'release_episode_caches', lambda: None):
            self.assertEqual(episode_thumbnails.ensure(library, library.episodes), 0)
        thumbs = self.root / 'thumbs'
        self.assertFalse((thumbs / f'{broken["id"]}.none').exists())
        self.assertTrue(episode_thumbnails.marked(thumbs / f'{cardless["id"]}.none'))
        self.assertEqual(episode_thumbnails.missing_records(library, library.episodes), [])       # not again this run
        episode_thumbnails.forget_failures(library)                                               # Rebuild Previews
        self.assertEqual(episode_thumbnails.missing_records(library, library.episodes), [broken])
        episode_thumbnails.FAILED.clear()                                                         # the next launch
        self.assertEqual(episode_thumbnails.missing_records(library, library.episodes), [broken])


    def test_a_previews_job_stops_after_its_episode_before_its_library_closes(self):
        """The iPad, 2026-12-02: a game switched right after a sync closed the library under the job drawing the
        episodes that came; three failed ("Attempt to use ZIP archive that was already closed") until relaunch.
        release_library now has the job stop after the episode it is on, and waits, before closing anything."""
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from exp_runtime.application import Application
        records = [record(i, 101, i, f'T{i}') for i in range(1, 5)]
        library = library_with(self.root, records)
        events, drawing, go_on = [], threading.Event(), threading.Event()
        self.addCleanup(episode_thumbnails.FAILED.clear)

        def capture(library, record):
            events.append(('draw', record['id']))
            drawing.set()
            go_on.wait(5)
            if events[-1] == ('closed',):
                raise ValueError('Attempt to use ZIP archive that was already closed')
            return None
        library.close = lambda: events.append(('closed',))
        app = Application.__new__(Application)
        executor = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(executor.shutdown)
        with patch.object(episode_thumbnails, 'capture_title_card', capture), \
                patch.object(episode_thumbnails, 'release_episode_caches', lambda: None), \
                patch.object(episode_thumbnails, 'release_game_caches', lambda: None):
            app.job = executor.submit(episode_thumbnails.ensure, library, records)
            app.job_kind, app.progress_text = 'previews', '1 of 4'
            app.library, app.game, app.audio = library, None, False
            self.assertTrue(drawing.wait(5))
            threading.Timer(0.2, go_on.set).start()             # the episode being drawn finishes a moment later
            Application.release_library(app)
        self.assertEqual(events, [('draw', records[0]['id']), ('closed',)])     # one drawn, then closed: never under it
        self.assertEqual((app.job, app.job_kind, app.progress_text, app.library), (None, None, '', None))
        self.assertFalse(episode_thumbnails.STOP.is_set())
        self.assertEqual(episode_thumbnails.FAILED, set())                       # nothing marked failed
        self.assertEqual(len(episode_thumbnails.missing_records(library, records)), 3)   # the rest wait for next time


class FakeSession:
    """Serves a fixed list of pending actions; each answer moves to the next one."""
    transitioning = False

    def __init__(self, *names):
        self.queue = [SimpleNamespace(name=name, details=dict(enabled=[False, True, True])) for name in names]
        self.pending = None
        self.answers, self.ticks, self.skips = [], [], []
        self.engine = SimpleNamespace(dialogue_animation=SimpleNamespace(complete=True))

    def advance(self):
        self.pending = self.queue.pop(0) if self.queue else None

    def answer(self, value=None):
        self.answers.append(value)
        self.advance()

    def skip_minigame(self, success):
        self.skips.append((self.pending.name, success))
        self.advance()

    def tick(self, milliseconds):
        self.ticks.append(milliseconds)
        if self.pending.name == 'loading':
            self.advance()


class PreviewMemoryTests(unittest.TestCase):
    def test_each_preview_leaves_the_renderers_method_caches(self):
        """A preview runs a whole episode view; a class-level method cache keeps every renderer it saw with that
        episode's art (~40 MB an episode, until Android stopped the first-time setup at ~3 GB). Their instance
        methods' caches empty after each preview; a static method's or a module function's stay."""
        import functools
        import sys
        import types
        module = types.ModuleType('exp_runtime.preview_memory_probe')

        class Renderer:
            @functools.lru_cache(maxsize=None)
            def art(self, key):
                return bytearray(16)

            @staticmethod
            @functools.lru_cache(maxsize=None)
            def font(size):
                return size

        Renderer.__module__ = module.__name__
        module.Renderer = Renderer
        module.table = functools.lru_cache(maxsize=None)(lambda key: key)
        sys.modules[module.__name__] = module
        self.addCleanup(sys.modules.pop, module.__name__)
        Renderer().art(1)
        Renderer.font(12)
        module.table(3)
        kept = types.ModuleType('exp_runtime.platforms.test_host')

        class Fonts:
            @functools.lru_cache(maxsize=None)
            def measure(self, text):
                return len(text)

        Fonts.__module__ = kept.__name__
        kept.Fonts = Fonts
        sys.modules[kept.__name__] = kept
        self.addCleanup(sys.modules.pop, kept.__name__)
        Fonts().measure('Mg')
        episode_thumbnails.release_episode_caches()
        self.assertEqual(Renderer.art.cache_info().currsize, 0)
        self.assertEqual((Renderer.font.cache_info().currsize, module.table.cache_info().currsize), (1, 1))
        # The drawing hosts' text and the menus' art stay (on iOS each is a CoreText call or a picture again).
        self.assertEqual(Fonts.measure.cache_info().currsize, 1)
        self.assertIn('exp_runtime.hd_ui', episode_thumbnails.KEPT_CACHES)

    def test_a_let_go_episode_views_cycle_is_freed_at_once(self):
        """A Desktop and its renderers are a cycle (each keeps `Desktop._image`); the collector counts Python objects,
        not a view's images, so on the owner's g54 nine previews' views (1.6 GB) waited for it. Releasing a view's
        caches collects: the cycle goes then, with automatic collection off."""
        import gc
        import weakref

        class View:
            def __init__(self):
                self.renderer = type('Renderer', (), {})()
                self.renderer.image = self._image           # the cycle: view -> renderer -> bound method -> view

            def _image(self):
                return None

        enabled = gc.isenabled()
        gc.disable()
        self.addCleanup(lambda: gc.enable() if enabled else None)
        view = View()
        gone = weakref.ref(view)
        del view
        self.assertIsNotNone(gone())                        # left for the collector
        episode_thumbnails.release_episode_caches()
        self.assertIsNone(gone())

    def test_letting_a_games_library_go_empties_the_menus_caches_too(self):
        """A switched-away game's menus are keyed into their own methods' caches and module functions' (the CoD
        menu's title_layer takes the library): every one empties when the library goes, but the drawing hosts'."""
        import functools
        import sys
        import types
        modules = {}
        for name in ('exp_runtime.hd_ui_release_probe', 'exp_runtime.platforms.release_probe'):
            module = types.ModuleType(name)

            class Menu:
                @functools.lru_cache(maxsize=None)
                def layers(self, key):
                    return key

            Menu.__module__ = name
            module.Menu = Menu
            module.title_layer = functools.lru_cache(maxsize=2)(lambda library: library)
            module.title_layer.__module__ = name
            sys.modules[name] = module
            self.addCleanup(sys.modules.pop, name)
            Menu().layers(1)
            module.title_layer('library')
            modules[name] = module
        episode_thumbnails.release_game_caches()
        menu = modules['exp_runtime.hd_ui_release_probe']
        self.assertEqual((menu.Menu.layers.cache_info().currsize, menu.title_layer.cache_info().currsize), (0, 0))
        host = modules['exp_runtime.platforms.release_probe']
        self.assertEqual((host.Menu.layers.cache_info().currsize, host.title_layer.cache_info().currsize), (1, 1))


class TitleCardRunTests(unittest.TestCase):
    def test_answers_what_an_episode_asks_before_its_title_card(self):
        session = FakeSession('dialogue', 'choice', 'character_picker', 'text_input', 'loading', 'presentation')
        self.assertTrue(episode_thumbnails.run_to_title_card(session))
        # The first enabled choice option; the character picker confirmed as it stands (None: an index only brings a
        # portrait to the front, and High School Story's every episode asked for the look again and again).
        self.assertEqual(session.answers, [None, 1, None, 'Player'])
        self.assertEqual(session.ticks, [episode_thumbnails.CHOICE_PACE_MS, 3001])
        self.assertEqual(session.pending.name, 'presentation')

    def test_minigames_are_skipped_and_choices_are_answered_at_a_persons_pace(self):
        # CoD's Sunset (16.7): its "Squeeze!" fight repeats until its clock runs out.
        session = FakeSession('word_game', 'choice', 'presentation')
        self.assertTrue(episode_thumbnails.run_to_title_card(session))
        self.assertEqual(session.skips, [('word_game', True)])
        self.assertEqual((session.answers, session.ticks), ([1], [episode_thumbnails.CHOICE_PACE_MS]))

    def test_fourth_of_july_part_two_borrows_part_ones_card_with_its_own_subtitle(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        self.addCleanup(pygame.display.quit)
        part1 = dict(id='one', pack_id=20000, episode_id=13)
        part2 = dict(id='two', pack_id=20000, episode_id=14)
        opened = []
        library = SimpleNamespace(game_id='cod', episodes=[part1, part2], open_episode=lambda key: opened.append(key))
        details = dict(title='Side Stories', subtitle='Fourth of July Special, Part 1')
        session = SimpleNamespace(pending=SimpleNamespace(details=details), engine=SimpleNamespace(title_screen=None))
        view = SimpleNamespace(tick=lambda ms: None, render=lambda: None, error=None)
        with patch.object(episode_thumbnails, 'Session', return_value=session), \
                patch.object(episode_thumbnails, 'run_to_title_card', return_value=True), \
                patch('exp_runtime.desktop.Desktop', return_value=view):
            self.assertIsNotNone(episode_thumbnails.capture_title_card(library, part2))
        self.assertEqual(opened, ['one'])
        self.assertEqual(details['subtitle'], 'Fourth of July Special, Part 2')

    def test_an_episode_with_no_title_card_or_an_unhandled_stop_is_given_up_on(self):
        self.assertFalse(episode_thumbnails.run_to_title_card(FakeSession('dialogue')))
        self.assertFalse(episode_thumbnails.run_to_title_card(FakeSession('episode_exit')))


class ScreenTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        records = []
        for season in (1, 2, 3, 4):
            for episode in range(1, 7 if season == 1 else 3):
                records.append(record(season * 100 + episode, season * 100 + 1, season * 10 + episode, f'E{season}{episode}', variant='hd'))
        catalog = EpisodeCatalog(CatalogEntry(r['pack_id'], r['episode_id'], r['titles'][0], f'SEASON {r["pack_id"] // 100}', '', 'hd')
                                 for r in records)
        library = library_with(self.temporary.name, records, catalog, previews={})
        self.model = PickerModel(library)
        self.picker = HdEpisodePicker(library, self.model, lambda r: None)
        self.first = self.model.rows[0].episodes[0]['id']

    def test_on_a_phone_a_tile_waits_on_its_card_and_those_just_out_of_sight_are_asked_for_too(self):
        import time
        from exp_runtime import desktop_episode_picker
        picker = self.picker
        record_ = self.model.rows[0].episodes[0]
        with patch.object(desktop_episode_picker, 'BACKGROUND_PREVIEWS', True):
            with patch.object(self.model, 'want_preview') as want:
                picker.want_nearby()
            asked = {call.args[0]['id'] for call in want.call_args_list}
            self.assertIn(record_['id'], asked)
            # Season 1's row runs on past the frame: a tile past the edge is asked for, and one further on isn't.
            row = self.model.rows[0].episodes
            first_out = next(i for i, r in enumerate(row)
                             if desktop_episode_picker.TILE_X + i * desktop_episode_picker.TILE_STEP
                             >= desktop_episode_picker.FRAME[0])
            self.assertIn(row[first_out]['id'], asked)
            self.assertIs(picker.tile_image(record_), self.model.waiting_preview())
            deadline = time.monotonic() + 5
            while self.model._decoder is not None and time.monotonic() < deadline:
                time.sleep(.005)
            self.assertIsNot(picker.tile_image(record_), self.model.waiting_preview())
            self.assertIs(picker.tile_image(record_), self.model.preview(record_))

    def test_a_saved_tiles_face_is_made_once_until_its_shot_changes(self):
        record_ = self.model.rows[0].episodes[0]
        picker = self.picker
        picker.saved = {record_['id']}
        shot = pygame.Surface((216 * S, 400 * S)).convert()
        picker.shots = lambda r: shot
        picker.mask = lambda name: pygame.Surface((216 * S, 20 * S), pygame.SRCALPHA)
        face = picker.tile_image(record_)
        self.assertIs(picker.tile_image(record_), face)
        shot = pygame.Surface((216 * S, 400 * S)).convert()
        self.assertIsNot(picker.tile_image(record_), face)

    def test_on_native_drawing_a_tile_is_a_kept_picture_until_it_looks_different(self):
        """iOS: each tile drawn into a picture of its own and kept, so the grid's layer is a few dozen steps the host
        composites on the GPU (about 100 a frame were redrawn on the CPU: 16-30 fps scrolling on the iPad)."""
        class NativeLayer:                      # (a native layer: draw sees `native`, and its blits are counted)
            native = True

            def __init__(self, size):
                self.size, self.blits = size, []

            def get_size(self):
                return self.size

            def blit(self, source, at, *args, **kwargs):
                self.blits.append((source, at))
        picker = self.picker
        layer = NativeLayer(picker.canvas.get_size())
        picker.begin_layer = lambda backdrop=True, dim=True: layer
        # (What the fake library cannot draw, around the tiles: the menu's strings, buttons, labels and captions.)
        picker.strings = lambda: defaultdict(str)
        picker.draw_button = picker.draw_overlay = picker.draw_row_label = picker.caption = lambda *a, **k: None
        picker.divider = lambda width: pygame.Surface((width, 4))
        with patch.object(picker, 'draw_tile', wraps=picker.draw_tile) as draw_tile:
            picker.draw()
            drawn = draw_tile.call_count
            self.assertGreater(drawn, 0)
            self.assertTrue(all(isinstance(call.args[0], pygame.Surface) for call in draw_tile.call_args_list))
            first_frame = list(layer.blits)
            layer.blits.clear()
            picker.draw()                                       # the same look: the same pictures again
            self.assertEqual(draw_tile.call_count, drawn)
            pieces = lambda blits: [source for source, _at in blits if source.get_size() == tuple(
                length * S for length in picker.PIECE_SIZE)]
            self.assertEqual(len(pieces(first_frame)), drawn)
            self.assertEqual(pieces(layer.blits), pieces(first_frame))
            picker.keyboard, picker.selected = True, self.first  # the selection ring: that one tile drawn again
            picker.draw()
            self.assertEqual(draw_tile.call_count, drawn + 1)
        self.assertLess(len(layer.blits), 64)

    def test_keys_move_between_tiles_and_rows_and_enter_opens(self):
        picker = self.picker
        self.assertIsNone(picker.key(pygame.K_RIGHT))          # the first key press only shows the focus
        self.assertEqual(picker.selected, self.first)
        picker.key(pygame.K_RIGHT)
        picker.key(pygame.K_RIGHT)
        self.assertEqual(self.model.position[picker.selected], (0, 2))
        picker.key(pygame.K_DOWN)
        self.assertEqual(self.model.position[picker.selected], (1, 1))          # row 2 has two tiles
        picker.key(pygame.K_UP)
        self.assertEqual(self.model.position[picker.selected], (0, 1))
        picker.key(pygame.K_LEFT)
        self.assertEqual(self.model.position[picker.selected], (0, 0))
        self.assertEqual(picker.key(pygame.K_RETURN), ('tile', picker.selected))
        self.assertIsNone(picker.key(pygame.K_a))

    def test_navigation_scrolls_the_selection_into_view(self):
        picker = self.picker
        picker.enter(self.model.rows[0].episodes[5]['id'])
        self.assertGreater(picker.row_x[self.model.rows[0].key], 0)
        picker.enter(self.first)
        self.assertEqual(picker.row_x.get(self.model.rows[0].key, 0), 0)
        picker.key(pygame.K_DOWN)
        picker.key(pygame.K_DOWN)
        picker.key(pygame.K_DOWN)
        self.assertGreaterEqual(picker.scroll_y, 0)

    def test_wheel_scrolls_within_bounds(self):
        picker = self.picker
        picker.wheel(0, -50, (100, 100))
        self.assertEqual(picker.scroll_y, picker.max_scroll_y())
        picker.wheel(0, 200, (100, 100))
        self.assertEqual(picker.scroll_y, 0)
        picker.wheel(-30, 0, (100, 100))
        self.assertEqual(picker.row_x[self.model.rows[0].key], picker.max_scroll_x(self.model.rows[0]))
        self.assertNotIn(self.model.rows[1].key, picker.row_x)

    def test_a_click_is_a_command_and_a_drag_is_not(self):
        picker = self.picker
        rect = pygame.Rect(TILE_X, 15, 216, 290)
        picker.hits = [(rect, ('tile', self.first))]
        picker.pointer_down((50, 50))
        self.assertEqual(picker.pointer_up((52, 51)), ('tile', self.first))
        picker.pointer_down((50, 50))
        picker.pointer_move((10, 55))
        picker.pointer_move((-100, 55))
        self.assertIsNone(picker.pointer_up((-100, 55)))
        self.assertGreater(picker.row_x[self.model.rows[0].key], 0)
        self.assertEqual(picker.scroll_y, 0)
        picker.pointer_down((50, 50))
        self.assertIsNone(picker.pointer_up((300, 50)))        # released elsewhere

    def test_a_vertical_drag_scrolls_the_rows(self):
        picker = self.picker
        picker.pointer_down((300, 500))
        picker.pointer_move((302, 300))
        picker.pointer_up((302, 300))
        self.assertGreater(picker.scroll_y, 0)
        self.assertEqual(picker.row_x, {})

    def test_a_flicked_picker_glides_on_and_a_touch_catches_it(self):
        """The owner's report: on a touch screen the rows' column (and a row) glides on after the finger lifts, as
        HD's UIScrollViews do; the touch that stops it is not a tap on the tile that slid under it."""
        from exp_runtime import momentum
        clock = [0]
        picker = self.picker
        picker.hits = [(pygame.Rect(0, 0, 768, 1024), ('tile', self.first))]
        with patch.object(momentum, 'ENABLED', True), patch.object(momentum, '_now', lambda: clock[0]):
            picker.pointer_down((300, 500))
            for clock[0], y in ((20, 480), (40, 460), (60, 440)):
                picker.pointer_move((302, y))
            picker.pointer_up((302, 440))
            released = picker.scroll_y
            clock[0] = 100
            picker.coast()
            self.assertGreater(picker.scroll_y, released)
            picker.pointer_down((300, 500))
            self.assertIsNone(picker.pointer_up((300, 500)))
            caught = picker.scroll_y
            clock[0] = 200
            picker.coast()
            self.assertEqual(picker.scroll_y, caught)
            picker.pointer_down((300, 900))                             # a hard flick stops at the last row
            for clock[0], y in ((210, 700), (220, 500), (230, 300)):
                picker.pointer_move((302, y))
            picker.pointer_up((302, 300))
            for clock[0] in range(246, 2000, 16):
                picker.coast()
            self.assertEqual(picker.scroll_y, picker.max_scroll_y())
            self.assertFalse(picker.fling.moving)
            # A row flicked sideways glides too.
            picker.scroll_y = 0
            picker.pointer_down((500, 100))
            for clock[0], x in ((2010, 480), (2020, 460), (2030, 440)):
                picker.pointer_move((x, 102))
            picker.pointer_up((440, 102))
            key = self.model.rows[0].key
            released = picker.row_x[key]
            clock[0] = 2060
            picker.coast()
            self.assertGreater(picker.row_x[key], released)

    def test_popup_and_alert_capture_keys_and_pointer_scrolling(self):
        picker = self.picker
        picker.popup = self.model.records[0]
        self.assertEqual(picker.key(pygame.K_ESCAPE), ('close',))
        self.assertIsNone(picker.key(pygame.K_RIGHT))
        picker.wheel(0, -5, (10, 10))
        picker.pointer_down((300, 500))
        picker.pointer_move((302, 300))
        self.assertEqual(picker.scroll_y, 0)
        picker.popup, picker.alert = None, ('Title', 'Text')
        self.assertEqual(picker.key(pygame.K_RETURN), ('dismiss',))

    def test_the_grid_under_a_resting_popup_is_kept_until_something_moves(self):
        """The tiles under an open popup aren't drawn again each frame (24-30 ms on the g54), and the kept frame is the
        drawn one; a scroll, another popup or HELD_MS draws them afresh."""
        from exp_runtime import desktop_episode_picker
        picker, clock = self.picker, [1000]
        picker.strings = lambda: defaultdict(str)
        picker.begin_layer = lambda backdrop=True, dim=True: (picker.canvas.fill((40, 60, 90)), picker.canvas)[1]
        picker.draw_button = picker.draw_row_label = lambda *a, **k: None
        picker.divider = lambda width: pygame.Surface((width, 4))
        picker.draw_overlay_card = lambda layer, strings: (layer.fill((250, 250, 250), (100, 100, 60, 60)),
                                                           picker.hits.append((pygame.Rect(1, 2, 3, 4), ('close',))))
        with patch.object(desktop_episode_picker.pygame.time, 'get_ticks', lambda: clock[0]), \
                patch.object(picker, 'draw_tile', side_effect=lambda layer, r, x, y: layer.fill(
                    (200, 90, 30), (x * S, y * S, 50, 50))) as tile:
            def frame(ms=16):
                clock[0] += ms
                count = tile.call_count
                picture = pygame.image.tobytes(picker.draw(), 'RGB')
                return picture, tile.call_count > count, list(picker.hits)
            picker.popup = self.model.records[0]
            frame()
            opened = frame(1000)
            frame()
            kept = frame()
            self.assertEqual((opened[1], kept[1]), (True, False))
            self.assertEqual((kept[0], kept[2]), (opened[0], opened[2]))
            picker.scroll_y = 40
            moved = frame()
            self.assertTrue(moved[1])
            self.assertNotEqual(moved[0], kept[0])
            frame(), frame()
            self.assertFalse(frame()[1])
            self.assertTrue(frame(picker.HELD_MS)[1])           # (a preview may have loaded since)
            frame(), frame()
            picker.popup = None
            self.assertTrue(frame()[1])
            self.assertIsNone(picker._held)

    def test_geometry_constants_match_the_native_row_layout(self):
        self.assertEqual((ROW_HEIGHT, TILE_STEP, TILE_X), (320, 236, 20))
        self.assertEqual(self.picker.max_scroll_y(), 4 * ROW_HEIGHT - 965)


class IndexingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        words = (0x6162,) * 12
        self.data = archive({1: meta(7, 2, 'Indexed'), 25001: program(0x33, words=words).to_bytes(),
                             26000: png(256), 26001: png(256), 26002: png(128)})
        self.apk = self.root / 'user.apk'
        make_apk(self.apk, self.data)

    def test_import_records_the_release_and_a_script_signature(self):
        manifest = import_game(self.apk, [], self.root / 'library')
        record_ = next(e for e in manifest['episodes'] if e['name'] == 'Test.exp')
        self.assertEqual(record_['variant'], 'hd')
        self.assertIn('signature', record_)

    def test_an_older_library_is_indexed_once_and_atomically(self):
        target = self.root / 'library'
        import_game(self.apk, [], target)
        manifest = json.loads((target / 'library.json').read_text(encoding='utf-8'))
        for episode in manifest['episodes']:
            episode.pop('signature'), episode.pop('variant')
        (target / 'library.json').write_text(json.dumps(manifest), encoding='utf-8')
        with ContentLibrary(target) as library:
            self.assertEqual(library.index_missing(), len(manifest['episodes']))
            self.assertTrue(all('signature' in e for e in library.episodes))
            self.assertEqual(library.index_missing(), 0)
        saved = json.loads((target / 'library.json').read_text(encoding='utf-8'))
        self.assertTrue(all('signature' in e for e in saved['episodes']))
        self.assertFalse(list(target.glob('.shs-import-*')))

    def test_a_release_older_rules_left_undecided_is_read_again_once(self):
        target = self.root / 'library'
        import_game(self.apk, [], target)
        manifest = json.loads((target / 'library.json').read_text(encoding='utf-8'))
        for episode in manifest['episodes']:
            episode.pop('index')
            if episode['name'] == 'Test.exp':
                episode['variant'] = None                 # what widths-only detection left some HD episodes with
        (target / 'library.json').write_text(json.dumps(manifest), encoding='utf-8')
        with ContentLibrary(target) as library:
            undecided = [e['name'] for e in manifest['episodes'] if e['variant'] is None]
            self.assertEqual(sorted(e['name'] for e in library.unindexed()), sorted(undecided))
            library.index_missing()
            self.assertEqual(next(e for e in library.episodes if e['name'] == 'Test.exp')['variant'], 'hd')
            self.assertEqual(library.unindexed(), [])      # art-less ones stay undecided, but are not read again


if __name__ == '__main__':
    unittest.main()
