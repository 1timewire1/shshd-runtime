"""Favorites and My Stats (ROADMAP 3.84; owner, 2026-12-28): a star on each episode's row, a sort that lists the starred
first, kept in player.json with the time it was tapped so a sync takes the later tap, and a page of the game's numbers."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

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
        path = shelf.directory / 'player.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(data['favorites'], {'a': -10., 'b': 20.5})
        data['favorites'].update(c='yes', d=True, e=0, f=1e300)
        path.write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(self.state(shelf).favorites, {'a': -10., 'b': 20.5})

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
        for line in ('Episodes finished: 1 of 3 (33%)', 'Being played: 1', 'Lines read: 5', 'Episodes read in full: 1',
                     'Trophies: 1 of 3 (33%)', 'Favorites: 1', 'Season 1: 1 of 2', 'Season 2: 0 of 1'):
            self.assertIn(line, text.split('\n'))
        self.assertIn('Last played: Two, ', text)
        self.assertNotIn('Trophies', my_stats.page_text(stats, lambda record: '', show_trophies=False))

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
