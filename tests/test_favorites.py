"""Favorites and My Stats (ROADMAP 3.84; owner, 2026-12-28): a star on each episode's row, a sort that lists the starred
first, kept in player.json with the time it was tapped so a sync takes the later tap, and a page of the game's numbers."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import pygame

from test_shared_settings import library


def rec(key, title=None, **more):
    return dict(id=key, titles=[title or key], **more)


def rows():
    from exp_runtime.episode_index import PickerRow
    return [PickerRow('a', 'Season 1', (rec('1', 'One'), rec('2', 'Two'))), PickerRow('b', 'Season 2', (rec('3', 'Three'),))]


class KeptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def state(self, shelf):
        from exp_runtime.menu import MenuState
        from exp_runtime.settings import AppSettings
        return MenuState(shelf, shared=AppSettings(self.root / 'settings.json'))

    def test_the_library_keeps_them_and_leaves_out_what_it_cannot_read(self):
        shelf = library(self.root, 'shs', music_volume=50)
        state = self.state(shelf)
        self.assertEqual(state.favorites, {})
        state.favorites.update(b=20.5, a=-10.)
        state.persist()
        path = shelf.directory / 'favorites.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['favorites'], {'a': -10., 'b': 20.5})
        self.assertNotIn('favorites', json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8')))
        data['favorites'].update(c='yes', d=True, e=0, f=1e300)
        path.write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(self.state(shelf).favorites, {'a': -10., 'b': 20.5})

    def test_an_older_version_run_on_the_library_does_not_lose_them(self):
        # Audit NEW-1: v1.2.2 writes player.json with the keys it knows alone.
        shelf = library(self.root, 'shs', music_volume=50)
        state = self.state(shelf)
        state.favorites['a'] = 30.
        state.persist()
        path = shelf.directory / 'player.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        path.write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(self.state(shelf).favorites, {'a': 30.})
        # ...and a build that kept them in player.json hands them over, the later tap of each.
        path.write_text(json.dumps(dict(data, favorites={'a': -40., 'b': 5.})), encoding='utf-8')
        state = self.state(shelf)
        self.assertEqual(state.favorites, {'a': -40., 'b': 5.})
        state.persist()
        self.assertEqual(self.state(shelf).favorites, {'a': -40., 'b': 5.})

    def test_a_damaged_file_is_set_aside_and_one_in_use_is_never_written_over(self):
        from exp_runtime.runtime import FileInUse
        shelf = library(self.root, 'shs', music_volume=50)
        state = self.state(shelf)
        state.favorites['a'] = 30.
        state.persist()
        path = shelf.directory / 'favorites.json'
        good = path.read_bytes()
        with patch('exp_runtime.menu.read_patiently', side_effect=lambda p: (_ for _ in ()).throw(PermissionError('in use'))
                   if Path(p).name == 'favorites.json' else Path(p).read_bytes()), self.assertLogs(level='WARNING'):
            with self.assertRaisesRegex(FileInUse, 'favorites.json'):
                self.state(shelf)
        self.assertEqual(path.read_bytes(), good)
        for raw in (b'{"favorites": {"a"', b'[]', b'\xff\xfe'):
            path.write_bytes(raw)
            with self.assertLogs(level='WARNING'):
                self.assertEqual(self.state(shelf).favorites, {})
            self.assertEqual(path.with_name('favorites.json.corrupt').read_bytes(), raw)

    def test_a_star_is_the_last_tap_a_newer_copys_or_the_one_it_replaced(self):
        from exp_runtime.application import Application
        state = SimpleNamespace(favorites={'old': 5., 'gone': 9.})
        app = SimpleNamespace(state=state, library=SimpleNamespace(episodes=[rec('new', carries=['old']), rec('other')]))
        self.assertEqual(Application.favorite_ids(app), {'new'})
        Application.star(state, 'new', False)                   # taken off the newer copy: the old one's doesn't show through
        self.assertEqual(Application.favorite_ids(app), set())
        Application.star(state, 'new', True)
        self.assertEqual(Application.favorite_ids(app), {'new'})
        state.favorites['other'] = 9e10                         # (another device's clock, far ahead)
        Application.star(state, 'other', False)
        self.assertEqual(Application.favorite_ids(app), {'new'})

    def test_a_sync_takes_the_later_tap_of_the_two(self):
        from exp_runtime.menu import merge_favorites
        ours = dict(a=10., b=-30., c=5.)
        merge_favorites(ours, dict(a=-20., b=25., d=1.))
        self.assertEqual(ours, dict(a=-20., b=-30., c=5., d=1.))

    def test_backups_and_a_games_part_carry_them(self):
        from exp_runtime.application import Application
        from exp_runtime.progress_bundle import NAMES, PLAYER_KEYS
        self.assertIn('favorites', PLAYER_KEYS)
        self.assertNotIn('favorites', NAMES)                    # (undoing a sync takes no star away)
        shelf = library(self.root, 'shs', music_volume=50)
        state = self.state(shelf)
        state.favorites = dict(a=1., b=2.)
        app = SimpleNamespace(state=state)
        self.assertEqual(Application.player_data(app)['favorites'], dict(a=1., b=2.))
        scope = SimpleNamespace(whole=False, base=False, owns_id=lambda key: key == 'a', name_keys=lambda state: set(),
                                store_keys=lambda state: set())
        self.assertEqual(Application.player_data(app, scope=scope)['favorites'], dict(a=1.))
        Application.restore_player_part(state, dict(favorites=dict(a=-5., b=9.)), scope)
        self.assertEqual(state.favorites, dict(a=-5., b=2.))
        Application.restore_player_part(state, dict(finished=[]), scope)            # (a backup from before them)
        self.assertEqual(state.favorites, dict(a=-5., b=2.))
        Application.restore_player(state, dict(favorites=dict(c=3.)))
        self.assertEqual(state.favorites, dict(c=3.))

    def test_a_split_packs_stories_take_its_star(self):
        from exp_runtime.menu import MenuState
        state = self.state(library(self.root, 'shs', music_volume=50))
        state.favorites = dict(pack=7.)
        self.assertTrue(MenuState.adopt_split(state, [(rec('pack'), rec('one'), [1], 'part'),
                                                      (rec('pack'), rec('two'), [2], 'part')]))
        self.assertEqual(state.favorites, dict(pack=7., one=7., two=7.))


class SortTests(unittest.TestCase):
    def test_the_starred_come_first_in_the_games_order(self):
        from exp_runtime.episode_sorting import favorite_rows
        got = favorite_rows(rows(), {'3', '1'})
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in got],
                         [('Favorites', ['1', '3']), ('Everything Else', ['2'])])
        self.assertEqual([(row.title, len(row.episodes)) for row in favorite_rows(rows(), set())], [('No Favorites Yet', 3)])
        self.assertEqual([row.title for row in favorite_rows(rows(), {'1', '2', '3'})], ['Favorites'])

    def test_a_tap_stars_an_episode_and_keeps_it_at_once(self):
        from exp_runtime.application import Application
        state = SimpleNamespace(favorites={}, persist=Mock())
        app = SimpleNamespace(state=state, picker=object(), favorites=set(), _attempt=lambda work: work(),
                              library=SimpleNamespace(episodes=[rec('1'), rec('2')]))
        Application.picker_command(app, ('star', '2'))
        self.assertEqual(app.favorites, {'2'})
        Application.picker_command(app, ('star', '2'))
        self.assertEqual((app.favorites, state.persist.call_count), (set(), 2))

    def test_all_episodes_stars_one_in_its_own_library(self):
        from exp_runtime.application import Application
        from exp_runtime.desktop_app_hd import AllEpisodesList
        shows = AllEpisodesList.__new__(AllEpisodesList)
        shows.libraries = {base: SimpleNamespace(episodes=[rec(base)]) for base in ('shs', 'cod')}
        shows.states = {base: SimpleNamespace(favorites={}, persist=Mock()) for base in ('shs', 'cod')}
        shows.model = SimpleNamespace(game=lambda key: key + '/x')
        shows.picker = SimpleNamespace(favorites=set())
        shows.app = SimpleNamespace(star=Application.star, _attempt=lambda work: work(),
                                    favorite_ids=lambda library, state: Application.favorite_ids(shows.app, library, state))
        shows.star('cod')
        self.assertEqual(shows.picker.favorites, {'cod'})
        self.assertEqual((shows.states['shs'].persist.called, shows.states['cod'].persist.called), (False, True))
        shows.star('cod')
        self.assertEqual(shows.picker.favorites, set())


class KeyTests(unittest.TestCase):
    def lister(self):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        lister = HdEpisodeList.__new__(HdEpisodeList)
        lister.model = SimpleNamespace(rows=rows(), sort='az')
        lister.keyboard, lister.selected, lister.expanded = True, '1', {'a', 'b'}
        lister.reveal = lambda key: None
        lister.popup = lister.alert = None
        return lister

    def test_left_goes_to_the_rows_star_and_enter_taps_it(self):
        lister = self.lister()
        self.assertEqual(lister.key(pygame.K_RETURN), ('tile', '1'))
        self.assertIsNone(lister.key(pygame.K_LEFT))
        self.assertEqual(lister.key(pygame.K_RETURN), ('star', '1'))
        lister.key(pygame.K_DOWN)
        self.assertEqual(lister.key(pygame.K_RETURN), ('star', '2'))       # (down the stars, to give several)
        lister.key(pygame.K_RIGHT)
        self.assertEqual(lister.key(pygame.K_RETURN), ('tile', '2'))

    def test_a_tick_list_has_no_stars(self):
        lister = self.lister()
        lister.choosing = SimpleNamespace(toggle=Mock())
        lister.key(pygame.K_LEFT)
        self.assertFalse(lister.star_focus or lister.starring())


class PlaceTests(unittest.TestCase):
    """Favorites opens at its top: a list opens at the episode played last, which would hide the starred above it."""

    def lister(self, sort, starred=frozenset()):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        from exp_runtime.episode_index import PickerRow
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        ids = [str(n) for n in range(40)]
        shown = [PickerRow('all', 'All', tuple(rec(key) for key in ids))]
        lister = HdEpisodeList(None, SimpleNamespace(rows=shown, position={key: (0, n) for n, key in enumerate(ids)}, sort=sort,
                                                     starred=starred), None)
        lister.popup = lister.alert = None
        lister.revealed = []
        lister.reveal = lister.revealed.append
        lister.scroll_y = 500
        lister.enter('30')
        return lister

    def test_opened_with_the_last_one_played_not_starred(self):
        lister = self.lister('favorites', {'1'})
        self.assertEqual((lister.selected, lister.scroll_y, lister.revealed), (None, 0, []))

    def test_the_last_one_played_is_shown_when_it_is_starred_or_in_another_sort(self):
        for lister in (self.lister('favorites', {'30'}), self.lister('az')):
            self.assertEqual((lister.selected, lister.revealed), ('30', ['30']))

    def test_picking_the_sort_goes_to_the_top_too(self):
        from unittest.mock import patch
        from exp_runtime import application
        made = []

        class List:
            def __init__(self, library, model, shots):
                self.model, self.selected, self.revealed = model, None, []
                made.append(self)

            def reveal(self, key):
                self.revealed.append(key)

        for starred, expected in (({'1'}, (None, [])), ({'30'}, ('30', ['30']))):
            old = SimpleNamespace(model=SimpleNamespace(sort='az', promos_hidden=False), selected='30')
            app = Mock(picker=old, picker_style='list', picker_sorted=True, screen='picker', game_view=None, shell=None,
                       library=SimpleNamespace(episodes=[rec('1'), rec('30')], game_id='shs'),
                       state=SimpleNamespace(skip_promos=(), title_language='en', favorites=dict.fromkeys(starred, 5.), read_lines={}))
            app.episode_sort.return_value, app.menu_wide.return_value = 'favorites', False
            app.airing_shown.return_value = True
            app.renderer.strings = {82: 'Mega Packs', 302: 'Novels'}
            app.picker_classes.return_value = (List, List)
            with patch.object(application, 'PickerModel', lambda *args, **more: SimpleNamespace(sort=more['sort'])):
                application.Application.ensure_picker(app, 'list')
            self.assertEqual((made[-1].selected, made[-1].revealed), expected)


class StatsTests(unittest.TestCase):
    def test_the_page_counts_what_the_lists_show(self):
        from exp_runtime import my_stats
        from exp_runtime.unread import Count
        counts = {'1': Count(frozenset({1, 2}), frozenset({9})), '2': Count(frozenset({3, 4}), frozenset())}
        stats = my_stats.tally(rows(), finished={'1', 'elsewhere'}, started={'2'}, trophies=(1, 2), favorites={'3', 'gone'},
                               lines={'1': {'7:1', '7:2', '7:9'}, '2': {'7:3'}, '3': {'7:5', '7:6'}},
                               played={'1': 86400. * 365, '2': 86400. * 370, 'gone': 1e10}, count=lambda r: counts.get(r['id']))
        self.assertEqual((stats['episodes'], stats['finished'], stats['playing'], stats['favorites'], stats['lines'],
                          stats['whole'], stats['last'][0]['id']), (3, 1, 1, 1, 5, 1, '2'))
        text = my_stats.page_text(stats, lambda record: record['titles'][0])
        for line in ('Episodes finished: 1 of 3 (33%)', 'Being played: 1', 'Lines read: 5 (counting...)',
                     'Episodes read in full: 1 (counting...)',
                     'Trophies: 1 of 3 (33%)', 'Favorites: 1', 'Season 1: 1 of 2', 'Season 2: 0 of 1'):
            self.assertIn(line, text.split('\n'))
        self.assertIn('Last played: Two, ', text)
        self.assertNotIn('Trophies', my_stats.page_text(stats, lambda record: '', show_trophies=False))

    def test_it_counts_the_stories_not_counted_yet_and_says_so_meanwhile(self):
        # (audit FXP-3: after an update the totals only came right as the lists were scrolled)
        from exp_runtime import application, my_stats, unread
        with patch.object(unread, 'counted', return_value=True):
            stats = my_stats.tally(rows(), finished=set(), started=set(), trophies=(0, 0), favorites=set(), played={},
                                   lines={'1': {'7:1'}}, count=lambda record: None)
        self.assertEqual(stats['uncounted'], 1)
        self.assertIn('Episodes read in full: 0 (counting...)', my_stats.page_text(stats, lambda record: '').split('\n'))
        pause = SimpleNamespace(state=SimpleNamespace(screen='extras:stats'), text_pages={'extras:stats': ('My Stats', 'old', 'p')})
        app = SimpleNamespace(library=object(), shell=SimpleNamespace(pause=pause, pause_open=True), stats_counted=(3, -10.),
                              my_stats_text=lambda: 'new')
        with patch.object(unread, 'made', return_value=3):
            application.Application.refresh_my_stats(app)
            self.assertEqual(pause.text_pages['extras:stats'][1], 'old')
        with patch.object(unread, 'made', return_value=4):
            application.Application.refresh_my_stats(app)
            self.assertEqual(pause.text_pages['extras:stats'], ('My Stats', 'new', 'p'))
            pause.state.screen = 'options:marks'
            application.Application.refresh_my_stats(app)
        self.assertIsNone(app.stats_counted[1])                     # (closed: no more of it)

    def test_a_little_is_never_none_nor_nearly_all_the_lot(self):
        from exp_runtime.my_stats import of
        self.assertEqual([of(1, 283), of(282, 283), of(283, 283), of(0, 5), of(0, 0), of(1200, 2400)],
                         ['1 of 283 (1%)', '282 of 283 (99%)', '283 of 283 (100%)', '0 of 5 (0%)', '0 of 0', '1,200 of 2,400 (50%)'])

    def test_marks_opens_it(self):
        from exp_runtime.desktop_pause_hd import ACTION_ROWS, OPTION_PAGE_KEYS
        self.assertEqual(OPTION_PAGE_KEYS['marks'][0], 'my_stats')
        self.assertIn('my_stats', ACTION_ROWS)


if __name__ == '__main__':
    unittest.main()
