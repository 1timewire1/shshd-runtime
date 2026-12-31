"""Episodes On Demand's sorts (owner, 2026-12-05; reference/EPISODE_SORTING_PLAN.md): Categories, A-Z, Recently Played and
Reading Order, the button that switches them, its menu, and each game's remembered sort."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock, patch

import pygame


def rec(key, title, pack=101, episode=1, **extra):
    return dict(id=key, titles=[title], pack_id=pack, episode_id=episode, **extra)


class ReadingOrderDataTests(unittest.TestCase):
    def test_every_title_is_the_librarys_own_and_listed_once(self):
        from exp_runtime.episode_dates import REDUNDANT_BUNDLES, RELEASE_DATES, VOTE_PACKAGES
        from exp_runtime.episode_reading_order import READING_ORDER, STORYLINES
        self.assertEqual(len(READING_ORDER), len(set(READING_ORDER)))
        # (the novel's Extended adaptation and the Complete book that replaces it are this player's own: no release date)
        self.assertEqual([t for t in READING_ORDER if t not in RELEASE_DATES],
                         ['Surviving High School: The Novel (Extended)', 'Surviving High School: The Novel (Complete)'])
        self.assertFalse(REDUNDANT_BUNDLES & set(READING_ORDER))            # (they go last, under Mega Packs)
        self.assertLessEqual(set(STORYLINES), set(RELEASE_DATES) | set(READING_ORDER))
        # the twelve vote packages right after Homecoming Princesses (owner)
        at = READING_ORDER.index('2: Homecoming Princesses')
        self.assertEqual(set(READING_ORDER[at + 1:at + 13]), set(VOTE_PACKAGES))
        # the bundles that are their episodes' only copy, in place
        for bundle in ('Season 1: A New Start', 'Troublemakers 2: Holiday Hearts', 'Troublemakers 3: Secrets Exposed',
                       'Battle of the Schools: Guy', 'Battle of the Schools: Girl'):
            self.assertIn(bundle, READING_ORDER)
        self.assertEqual(READING_ORDER[:4], ('Football Star', '01: Summer Fling', '02: As Time Goes By',
                                             '01: Making Some Dough'))


class ReadingOrderRowsTests(unittest.TestCase):
    ORDER = ('Star', 'Summer', 'Dough', 'Sequel', 'Premium', 'Road Rules', 'Magic')
    STORYLINES = {'Star': ('Football', None), 'Sequel': ('Football', None), 'Summer': ('The Classics', 'Summer Season'),
                  'Dough': ('The Classics', 'Season 1'), 'Premium': ('The Classics', 'Premium Content'),
                  'Road Rules': ('The Classics', 'Season 2'), 'Egg': ('A New Start', 'Premium Content')}
    DATES = {'Star': '2009-11-09', 'Summer': '2009-11-22', 'Dough': '2009-11-16', 'Sequel': '2010-05-03',
             'Premium': '2010-02-01', 'Road Rules': '2010-04-01', 'Magic': '2012-12-01', 'Egg': '2010-04-15',
             'Early': '2001-01-01', 'Bundle': '2012-09-07'}

    def rows(self, records):
        from exp_runtime.episode_sorting import reading_order_rows
        return reading_order_rows(records, self.DATES, order=self.ORDER, storylines=self.STORYLINES,
                                  redundant_bundles={'Bundle'}, mega_label='Mega Packs')

    def test_headers_open_at_seasons_and_others_stay_where_the_order_has_them(self):
        records = [rec(t.lower(), t) for t in self.ORDER]
        rows, away = self.rows(records)
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in rows], [
            ('Football', ['star']), ('The Classics - Summer Season', ['summer']),
            ('The Classics - Season 1', ['dough', 'sequel', 'premium']),
            ('The Classics - Season 2', ['road rules', 'magic'])])
        # a Football sequel and a premium story name their storylines; one the wiki doesn't list has none
        self.assertEqual(away, {'sequel': 'Football', 'premium': 'The Classics - Premium Content', 'magic': None})
        self.assertEqual(len({row.key for row in rows}), len(rows))

    def test_unlisted_come_by_date_and_bundles_translations_and_the_creators_go_last(self):
        from exp_runtime.episode_index import USER_CREATED_LABEL
        records = [rec(t.lower(), t) for t in self.ORDER] + [
            rec('egg', 'Egg'), rec('early', 'Early'), rec('bundle', 'Bundle'), rec('nodate', 'No Date'),
            rec('nr', 'Dough', pack=31300, legacy='SHSNR', category='New Rules'),
            rec('mine', 'Mine', pack=60000, category=USER_CREATED_LABEL)]
        rows, away = self.rows(records)
        flat = [r['id'] for row in rows for r in row.episodes]
        # Egg (2010-04-15) after Road Rules (2010-04-01, the latest listed date not after it); Early before them all
        self.assertEqual(flat[:2], ['early', 'star'])
        self.assertEqual(flat[flat.index('road rules') + 1], 'egg')
        self.assertEqual(away['egg'], 'A New Start - Premium Content')
        self.assertEqual([(row.key, [r['id'] for r in row.episodes]) for row in rows[-4:]], [
            ('extra:bundles', ['bundle']), ('extra:legacy', ['nr']), ('extra:unknown', ['nodate']),
            ('extra:created', ['mine'])])
        self.assertEqual(rows[-4].title, 'Mega Packs')

    def test_the_real_order_gives_each_season_one_header(self):
        from exp_runtime.episode_dates import RELEASE_DATES
        from exp_runtime.episode_reading_order import READING_ORDER
        from exp_runtime.episode_sorting import reading_order_rows
        rows, away = reading_order_rows([rec(str(i), t) for i, t in enumerate(READING_ORDER)], RELEASE_DATES)
        titles = [row.title for row in rows]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(titles[:4], ['Football', 'The Classics - Summer Season', 'The Classics - Season 1',
                                      'The Classics - Season 2'])
        self.assertEqual(titles[-1], 'Troublemakers - Season 4: Troublemakers')
        self.assertEqual(away[str(READING_ORDER.index('Football: Big Man On Campus'))], 'Football')


class AlphabeticalTests(unittest.TestCase):
    def test_letters_ignore_the_numbering_and_keep_the(self):
        from exp_runtime.episode_sorting import alphabetical_key, alphabetical_rows
        self.assertEqual(alphabetical_key('Set 9: Colt, Reformed'), ('C', 'colt, reformed'))
        self.assertEqual(alphabetical_key('Season 1: A New Start')[0], 'A')
        self.assertEqual(alphabetical_key('The Outcast')[0], 'T')
        self.assertEqual(alphabetical_key("O.M.G.! It's St. Patrick's Day!")[0], 'O')
        self.assertEqual(alphabetical_key("300's A Crowd")[0], '#')
        records = [rec('a', 'The Outcast'), rec('b', 'Break A Leg'), rec('c', "300's A Crowd"), rec('d', 'beta'),
                   rec('e', 'Set 9: Colt, Reformed')]
        rows = alphabetical_rows(records, lambda r: r['titles'][0])
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in rows],
                         [('#', ['c']), ('B', ['d', 'b']), ('C', ['e']), ('T', ['a'])])

    def test_shs_08s_chapter_numbers_are_ignored_and_only_its_own(self):
        # ("2.10" is a chapter and part, no part of the title; owner, 2026-12-30)
        from exp_runtime.episode_sorting import alphabetical_rows
        old = lambda id_, title: dict(rec(id_, title), legacy='SHS08')
        records = [old('a', '2.10 Another Catastrophe'), old('b', '2.2 Mama Drama'), old('c', '5.11 Blake and... Lulu?'),
                   old('d', 'Quiz 1: Cliques'), old('e', 'Special 1 Halloween'), old('f', '4.1 Brian Goes Down'),
                   rec('g', '2.5 Friends'), rec('h', "300's A Crowd")]
        rows = alphabetical_rows(records, lambda r: r['titles'][0])
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in rows],
                         [('#', ['g', 'h']), ('A', ['a']), ('B', ['c', 'f']), ('M', ['b']), ('Q', ['d']), ('S', ['e'])])


class ModelTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        from test_episode_index import record
        self.records = [record(1, 101, 1, '01: Making Some Dough', variant='hd'),
                        record(2, 101, 2, 'Football: Halloween', variant='hd'),
                        record(3, 102, 1, '21: Road Rules', variant='hd')]

    def model(self, sort, **options):
        from exp_runtime.episode_catalog import CatalogEntry, EpisodeCatalog
        from exp_runtime.episode_picker import PickerModel
        from test_episode_picker import library_with
        catalog = EpisodeCatalog([CatalogEntry(101, 1, '01: Making Some Dough', 'SEASON 1', '', 'hd'),
                                  CatalogEntry(101, 2, 'Football: Halloween', 'SEASON 1', '', 'hd'),
                                  CatalogEntry(102, 1, '21: Road Rules', 'SEASON 2', '', 'hd')])
        dates = {'01: Making Some Dough': '2009-11-16', 'Football: Halloween': '2010-10-15', '21: Road Rules': '2010-04-01'}
        patcher = patch('exp_runtime.episode_picker.RELEASE_DATES', dates)
        patcher.start()
        self.addCleanup(patcher.stop)
        return PickerModel(library_with(self.root, self.records, catalog, previews={}), sort=sort, **options)

    def ids(self, model):
        return [(row.title, [r['titles'][0] for r in row.episodes]) for row in model.rows]

    def test_categories_are_as_before_and_the_others_resort_the_same_episodes(self):
        self.assertEqual(self.ids(self.model('categories')), self.ids(self.model(None)))
        self.assertEqual(self.model(None).sort, None)
        self.assertEqual(self.model('categories').sort, 'categories')
        self.assertEqual(self.ids(self.model('az')), [
            ('F', ['Football: Halloween']), ('M', ['01: Making Some Dough']), ('R', ['21: Road Rules'])])
        reading = self.model('reading')
        self.assertEqual(self.ids(reading), [
            ('The Classics - Season 1', ['01: Making Some Dough']),
            ('The Classics - Season 2', ['21: Road Rules', 'Football: Halloween'])])
        # the Football episode names its storyline and airdate; the season's own their airdate
        self.assertEqual(reading.subtitle(self.records[1]), 'FOOTBALL - Airdate: 10/15/2010')
        self.assertEqual(reading.subtitle(self.records[2]), 'Airdate: 04/01/2010')
        self.assertEqual(self.model('az').subtitle(self.records[2]), 'SEASON 2 - Airdate: 04/01/2010')

    def test_recently_played_lists_the_played_first_and_says_when(self):
        model = self.model('recent', played={self.records[2]['id']: 1.8e9})
        self.assertEqual(self.ids(model), [('', ['21: Road Rules']),
                                           ('Not Played Yet', ['01: Making Some Dough', 'Football: Halloween'])])
        self.assertTrue(model.subtitle(self.records[2]).startswith('Played '))
        self.assertEqual(model.position[self.records[0]['id']], (1, 0))

    def test_trophies_groups_by_what_is_won_and_winnable(self):
        model = self.model('trophies', trophies=({self.records[2]['id']}, {self.records[0]['id'], self.records[2]['id']}))
        self.assertEqual(self.ids(model), [('Trophy Still to Earn', ['01: Making Some Dough']),
                                           ('Trophy Earned', ['21: Road Rules']),
                                           ('No Trophy', ['Football: Halloween'])])
        self.assertEqual(model.subtitle(self.records[2]), 'SEASON 2 - Airdate: 04/01/2010')

    def test_unread_groups_by_count_and_rows_show_the_percentage(self):
        from exp_runtime import unread
        dough, halloween, road = (r['id'] for r in self.records)
        count = unread.Count(frozenset({1, 2, 3, 4}), frozenset())
        key = lambda n: f'25001:{(5 << 32) | n}'
        reading = ({dough: {key(1)}, halloween: {key(n) for n in (1, 2, 3, 4)}}, frozenset({dough, halloween, road}))
        with patch('exp_runtime.unread.known', lambda library, record: count):
            model = self.model('unread', reading=reading)
            self.assertEqual(self.ids(model), [('Partly Read', ['01: Making Some Dough']), ('Started', ['21: Road Rules']),
                                               ('Fully Read', ['Football: Halloween'])])
            self.assertEqual(model.read_percent(self.records[0], {key(1)}), 25)
            self.assertEqual(model.read_percent(self.records[0], {key(1), key(9)}), 25)      # (a line not counted)
            self.assertIsNone(model.read_percent(self.records[1], reading[0][halloween]))    # (all of it read)
            self.assertIsNone(model.read_percent(self.records[2], None))                     # (none of it read)
            self.assertEqual(model.subtitle(self.records[2]), 'SEASON 2 - Airdate: 04/01/2010')
            self.assertTrue(model.unread_settled())

    def test_an_episode_not_counted_yet_waits_in_partly_read(self):
        from exp_runtime import unread
        dough = self.records[0]['id']
        counts = {}
        with patch('exp_runtime.unread.known', lambda library, record: counts.get(record['id'])),                 patch('exp_runtime.unread.measure', lambda library, record: None):
            model = self.model('unread', reading=({dough: {'25001:5'}}, frozenset({dough})))
            self.assertEqual(self.ids(model)[0], ('Partly Read', ['01: Making Some Dough']))
            self.assertIsNone(model.read_percent(self.records[0], {'25001:5'}))
            self.assertFalse(model.unread_settled())
            with patch.object(type(model), 'counted', 7):
                self.assertFalse(model.unread_due())
                with patch.object(model, 'unread_settled', side_effect=AssertionError('asked each frame')):
                    self.assertFalse(model.unread_due())                    # (nothing counted since)
            counts[dough] = unread.Count(frozenset({5}), frozenset())
            self.assertTrue(model.unread_settled())
            with patch.object(type(model), 'counted', 8):
                self.assertTrue(model.unread_due())
            again = self.model('unread', reading=({dough: {'25001:5'}}, frozenset({dough})))
            self.assertFalse(again.unread_due())                            # (built with every count: that's the last time)
            # (each count made in the background is told to the list, whose kept rows then draw again: g54, 2026-12-06)
            for _ in range(200):
                if model.counted:
                    break
                time.sleep(0.01)
            self.assertGreaterEqual(model.counted, 1)

    def test_now_airing_and_an_add_on_games_grid_take_no_sort(self):
        self.assertIsNone(self.model('az', chronological=True).sort)
        self.assertIsNone(self.model('az', grid=lambda rows: rows).sort)

    def test_an_add_on_games_list_takes_the_sort_and_names_its_own_lists(self):
        # (owner, 2026-12-06: the translated games' lists, and High School Story's, sorted too)
        from exp_runtime.episode_index import PickerRow
        flat = lambda rows: [PickerRow('all', '', tuple(r for row in rows for r in row.episodes))]
        model = self.model('categories', grid=flat, grid_sorts=True)
        self.assertEqual((model.sort, model.flat_list), ('categories', True))
        az = self.model('az', grid=flat, grid_sorts=True)
        self.assertEqual([row.title for row in az.rows], ['F', 'M', 'R'])
        self.assertEqual(az.subtitle(self.records[1]), az.airdate(self.records[1]))     # (no category to name)
        kinds = lambda rows: [PickerRow('dates', 'Dates', (self.records[1],)),
                              PickerRow('main', 'Main Story', (self.records[0], self.records[2]))]
        self.assertFalse(self.model('categories', grid=kinds, grid_sorts=True).flat_list)
        az = self.model('az', grid=kinds, grid_sorts=True)
        self.assertTrue(az.subtitle(self.records[1]).startswith('DATES'))


SIX = ('categories', 'az', 'recent', 'reading', 'trophies', 'unread')      # (the menu's sorts before Favorites)


class ListTests(unittest.TestCase):
    def lister(self, sort='reading', **extra):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        lister = HdEpisodeList.__new__(HdEpisodeList)
        lister.model = SimpleNamespace(sort=sort)
        lister.choosing = lister.locked = lister.alert = lister.popup = None
        lister.show_restore, lister.keyboard = False, False
        lister.__dict__.update(extra)
        return lister

    def test_the_button_shows_on_demand_only(self):
        self.assertTrue(self.lister().sortable())
        self.assertFalse(self.lister(sort=None).sortable())                  # (CoD, Now Airing, an add-on game)
        self.assertFalse(self.lister(choosing=object()).sortable())          # (Data Management's tick lists)
        self.assertFalse(self.lister(show_restore=True).sortable())

    def test_the_menu_keys_move_pick_and_close(self):
        from exp_runtime.desktop_episode_list_hd import SORT_MENU, SortMenu
        lister = self.lister()
        self.assertEqual(lister.key(pygame.K_s), SORT_MENU)
        lister.alert = SortMenu('reading')
        self.assertEqual(lister.alert.focus, 3)
        self.assertIsNone(lister.key(pygame.K_UP))                           # (the first press shows the highlight)
        self.assertEqual(lister.key(pygame.K_RETURN), ('sort', 'reading'))
        lister.key(pygame.K_UP)
        lister.key(pygame.K_UP)
        self.assertEqual(lister.key(pygame.K_RETURN), ('sort', 'az'))
        self.assertEqual(lister.key(pygame.K_ESCAPE), ('dismiss',))

    def test_the_menu_ticks_the_current_sort_in_any_look(self):
        # (a Story UI skin's pills have no orange: the tick marks the current sort there, g54 2026-12-05)
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList, SortMenu
        lister = self.lister()
        ticks, buttons = [], []
        lister.draw_card = lambda layer: None
        lister.font = lambda points: pygame.font.Font(None, points)
        lister.draw_button = lambda layer, x, y, **options: buttons.append(options)
        lister.draw_tick_mark = lambda layer, x, y: ticks.append((x, y))
        lister.width, lister.hits, lister.pressed = 768, [], None
        pygame.font.init()
        HdEpisodeList.draw_sort_menu(lister, pygame.Surface((10, 10)), SortMenu('az'))
        self.assertEqual(len(ticks), 1)
        self.assertEqual([b['orange'] for b in buttons[:4]], [False, True, False, False])
        self.assertEqual([command for _, command in lister.hits][1:6],
                         [('sort', 'categories'), ('sort', 'az'), ('sort', 'recent'), ('sort', 'reading'),
                          ('sort', 'trophies')])

    @staticmethod
    def sort_rects(lister, menu):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        lister.draw_card = lister.draw_tick_mark = lambda *args: None
        lister.font = lambda points: pygame.font.Font(None, points)
        lister.draw_button = lambda *args, **options: None
        lister.width, lister.hits, lister.pressed = 768, [], None
        HdEpisodeList.draw_sort_menu(lister, pygame.Surface((10, 10)), menu)
        left, top = lister.card_top_left
        return [rect.move(-left, -top) for rect, _ in lister.hits[1:]]

    def test_five_sorts_keep_the_back_button_on_the_card_and_four_keep_their_places(self):
        from exp_runtime.desktop_episode_list_hd import SortMenu
        from exp_runtime.desktop_episode_picker import CARD
        from exp_runtime.episode_sorting import FAVORITES, SORTS, TROPHIES, UNREAD
        pygame.font.init()
        five = self.sort_rects(self.lister(), SortMenu('az', tuple(s for s in SORTS if s not in (UNREAD, FAVORITES))))
        self.assertEqual(len(five), 6)
        self.assertLessEqual(five[-1].bottom, CARD[1])
        self.assertTrue(all(a.bottom <= b.top for a, b in zip(five, five[1:])))     # (none overlap)
        four = self.sort_rects(self.lister(), SortMenu('az', tuple(s for s in SORTS if s not in (TROPHIES, UNREAD, FAVORITES))))
        self.assertEqual([(r.y, r.height) for r in four][0], (86, 58))
        self.assertEqual(four[-1].y, 359)

    def test_six_sorts_take_two_columns_on_the_card(self):
        # (with Unread, ROADMAP 3.65: a sixth button doesn't fit the card's one column)
        from exp_runtime.desktop_episode_list_hd import SortMenu
        from exp_runtime.desktop_episode_picker import CARD
        pygame.font.init()
        lister = self.lister()
        rects = self.sort_rects(lister, SortMenu('unread', SIX))
        sorts, back = rects[:6], rects[6]
        self.assertEqual([command for _, command in lister.hits[1:7]],
                         [('sort', s) for s in ('categories', 'az', 'recent', 'reading', 'trophies', 'unread')])
        self.assertEqual(len({r.x for r in sorts}), 2)
        self.assertTrue(all(0 <= r.x and r.right <= CARD[0] for r in sorts))
        self.assertFalse(any(a.colliderect(b) for i, a in enumerate(rects) for b in rects[i + 1:]))
        self.assertLessEqual(back.bottom, CARD[1])

    def test_seven_sorts_take_two_columns_of_four_on_the_card(self):
        # (with Favorites, ROADMAP 3.84)
        from exp_runtime.desktop_episode_list_hd import SortMenu
        from exp_runtime.desktop_episode_picker import CARD
        from exp_runtime.episode_sorting import SORTS
        pygame.font.init()
        rects = self.sort_rects(self.lister(), SortMenu('favorites'))
        self.assertEqual((len(SORTS), SORTS[-1], len(rects)), (7, 'favorites', 8))
        self.assertEqual(len({r.y for r in rects[:7]}), 4)
        self.assertTrue(all(0 <= r.x and r.right <= CARD[0] for r in rects[:7]))
        self.assertFalse(any(a.colliderect(b) for i, a in enumerate(rects) for b in rects[i + 1:]))
        self.assertLessEqual(rects[7].bottom, CARD[1])

    def test_left_and_right_cross_the_two_columns(self):
        from exp_runtime.desktop_episode_list_hd import SortMenu
        lister = self.lister(keyboard=True)
        lister.alert = SortMenu('az', SIX)                   # (focus 1: the left column's second)
        lister.key(pygame.K_RIGHT)
        self.assertEqual(lister.key(pygame.K_RETURN), ('sort', 'trophies'))
        lister.key(pygame.K_RIGHT)                      # (past the last column: stays)
        lister.key(pygame.K_DOWN)
        self.assertEqual(lister.key(pygame.K_RETURN), ('sort', 'unread'))
        lister.key(pygame.K_LEFT)                       # (the left column: Categories, A-Z, Recently Played)
        self.assertEqual(lister.key(pygame.K_RETURN), ('sort', 'recent'))
        lister.alert = SortMenu('az', ('categories', 'az', 'recent'))
        lister.key(pygame.K_RIGHT)                      # (one column: no sideways move)
        self.assertEqual(lister.key(pygame.K_RETURN), ('sort', 'az'))


class UnreadTests(unittest.TestCase):
    def test_partly_read_then_started_then_not_started_then_fully_read(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.episode_sorting import unread_rows
        rows = [PickerRow('a', 'Season 1', (rec('1', 'One'), rec('2', 'Two'))),
                PickerRow('b', 'Season 2', (rec('3', 'Three'), rec('4', 'Four'), rec('5', 'Five')))]
        status = {'1': 'none', '2': 'fully', '3': 'partly', '4': 'started', '5': 'partly'}
        got = unread_rows(rows, lambda r: status[r['id']])
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in got],
                         [('Partly Read', ['3', '5']), ('Started', ['4']), ('Not Started', ['1']), ('Fully Read', ['2'])])
        self.assertEqual([row.title for row in unread_rows(rows, lambda r: 'none')], ['Not Started'])

    def test_unread_is_offered_whatever_trophies_show(self):
        from exp_runtime.application import Application
        from exp_runtime.episode_sorting import UNREAD
        app = SimpleNamespace(state=SimpleNamespace(episode_sorts={'shs': UNREAD}, show_trophies='off'),
                              library=SimpleNamespace(game_id='shs'), game_view=None)
        self.assertIn(UNREAD, Application.episode_sorts_offered(app))
        self.assertEqual(Application.episode_sort(app), UNREAD)

    def test_the_reading_counts_whats_read_and_played_for_a_rebuild(self):
        from exp_runtime.application import Application
        library = SimpleNamespace(episodes=[dict(id='a'), dict(id='b', carries=['old']), dict(id='c')])
        state = SimpleNamespace(read_lines={'a': {'1:2', '1:3'}}, played={'old': 5.0}, finished={'c'})
        app = SimpleNamespace(library=library, state=state, saved={'d'})
        lines, played, signature = Application.unread_reading(app)
        self.assertEqual((lines, played, signature), ({'a': {'1:2', '1:3'}}, {'b', 'c', 'd'}, (1, 2, 3)))
        state.read_lines['a'].add('1:4')
        self.assertNotEqual(Application.unread_reading(app)[2], signature)


class TrophyTests(unittest.TestCase):
    def test_still_to_earn_then_earned_then_none_each_in_the_games_order(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.episode_sorting import trophy_rows
        rows = [PickerRow('a', 'Season 1', (rec('1', 'One'), rec('2', 'Two'))), PickerRow('b', 'Season 2',
                                                                                     (rec('3', 'Three'), rec('4', 'Four')))]
        got = trophy_rows(rows, earned={'2'}, eligible={'2', '3', '4'})
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in got],
                         [('Trophy Still to Earn', ['3', '4']), ('Trophy Earned', ['2']), ('No Trophy', ['1'])])
        self.assertEqual([row.title for row in trophy_rows(rows, set(), set())], ['No Trophy'])

    def test_the_sort_is_offered_only_while_trophies_show(self):
        from exp_runtime.application import Application
        from exp_runtime.episode_sorting import TROPHIES
        app = SimpleNamespace(state=SimpleNamespace(episode_sorts={'shs': TROPHIES}, show_trophies='all'),
                              library=SimpleNamespace(game_id='shs'), game_view=None)
        self.assertIn(TROPHIES, Application.episode_sorts_offered(app))
        self.assertEqual(Application.episode_sort(app), TROPHIES)
        app.state.show_trophies = 'off'
        self.assertNotIn(TROPHIES, Application.episode_sorts_offered(app))
        self.assertEqual(Application.episode_sort(app), 'categories')


class StateAndAppTests(unittest.TestCase):
    def test_player_json_keeps_each_games_sort(self):
        from exp_runtime.menu import MenuState
        from test_shared_settings import library
        with tempfile.TemporaryDirectory() as folder:
            shelf = library(Path(folder), 'shs', music_volume=50)
            state = MenuState(shelf)
            self.assertEqual(state.episode_sorts, {})
            state.episode_sorts['shs'] = 'reading'
            state.persist()
            saved = json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['episode_sorts'], {'shs': 'reading'})
            self.assertEqual(MenuState(shelf).episode_sorts, {'shs': 'reading'})

    def app(self, game='shs', sorts=None, game_view=None):
        state = SimpleNamespace(episode_sorts=dict(sorts or {}), persist=Mock())
        return SimpleNamespace(state=state, library=SimpleNamespace(game_id=game), game_view=game_view,
                               _attempt=lambda work: work(), picker=None, picker_style=None)

    def test_each_game_has_its_own_sort_categories_until_another_is_picked(self):
        from exp_runtime.application import Application
        self.assertEqual(Application.episode_sort(self.app()), 'categories')
        self.assertEqual(Application.episode_sort(self.app(sorts={'shs': 'az'})), 'az')
        self.assertEqual(Application.episode_sort(self.app(sorts={'shs': 'nonsense'})), 'categories')
        # (Cause of Death's since COD_SPLIT_SORT_PLAN.md: its own, apart from SHS's)
        self.assertEqual(Application.episode_sort(self.app(game='cod', sorts={'shs': 'az'})), 'categories')
        self.assertEqual(Application.episode_sort(self.app(game='cod', sorts={'cod': 'reading'})), 'reading')
        self.assertIsNone(Application.episode_sort(self.app(game='other')))

    def addon_app(self, records, sorts=None, airing='Story Order', eligible=(), show_trophies='all'):
        app = self.app(sorts=sorts, game_view=dict(key='shs/nr', packs={31300}))
        app.library.episodes = records
        app.state.show_trophies = show_trophies
        app.airing_name = lambda: airing
        app.episode_filter = lambda: (lambda record: True)
        app.trophy_eligible = lambda: frozenset(eligible)
        return app

    def test_an_add_on_game_keeps_its_own_sort_among_those_that_suit_it(self):
        # (owner, 2026-12-06): never Reading Order; Recently Played unless Now Airing is that already; Trophies only
        # with a trophy episode; Unread only with a counted one (New Rules since ROADMAP 3.66, Surviving Hollywood since its rest)
        from exp_runtime.application import Application
        from exp_runtime.game_chooser import RECENTLY_PLAYED
        translated = [dict(id='nr1', pack_id=31300, episode_id=1)]
        self.assertEqual(Application.episode_sorts_offered(self.addon_app(translated, airing=RECENTLY_PLAYED)),
                         ('categories', 'az', 'unread', 'favorites'))
        self.assertEqual(Application.episode_sorts_offered(self.addon_app(translated)),
                         ('categories', 'az', 'recent', 'unread', 'favorites'))
        from unittest import mock
        from exp_runtime import unread
        uncounted = [dict(id='shw1', pack_id=31700, episode_id=1)]
        self.assertEqual(Application.episode_sorts_offered(self.addon_app(uncounted, airing=RECENTLY_PLAYED)),
                         ('categories', 'az', 'unread', 'favorites'))
        with mock.patch.object(unread, 'UNCOUNTED_PACKS', frozenset({31700})):        # (a pack switched off)
            self.assertEqual(Application.episode_sorts_offered(self.addon_app(uncounted, airing=RECENTLY_PLAYED)),
                             ('categories', 'az', 'favorites'))
        counted = [dict(id='hss1', pack_id=31650, episode_id=1)]
        self.assertEqual(Application.episode_sorts_offered(self.addon_app(counted, eligible={'hss1'})),
                         ('categories', 'az', 'recent', 'trophies', 'unread', 'favorites'))
        self.assertEqual(Application.episode_sorts_offered(self.addon_app(counted, eligible={'hss1'},
                                                                          show_trophies='off')),
                         ('categories', 'az', 'recent', 'unread', 'favorites'))
        self.assertEqual(Application.episode_sort(self.addon_app(translated, sorts={'shs': 'az'})), 'categories')
        self.assertEqual(Application.episode_sort(self.addon_app(translated, sorts={'shs/nr': 'az'})), 'az')
        self.assertEqual(Application.episode_sort(self.addon_app(translated, sorts={'shs/nr': 'reading'})),
                         'categories')

    def test_picking_a_sort_remembers_it_and_builds_the_list_again(self):
        from exp_runtime.application import Application
        app = self.app()
        app.episode_sort = lambda: Application.episode_sort(app)
        app.picker, app.picker_style = SimpleNamespace(alert=object()), 'list'
        app.ensure_picker = Mock()
        Application.set_episode_sort(app, 'recent')
        self.assertEqual(app.state.episode_sorts, {'shs': 'recent'})
        app.state.persist.assert_called_once()
        self.assertIsNone(app.picker.alert)
        app.ensure_picker.assert_called_once_with('list')
        Application.set_episode_sort(app, 'bogus')
        self.assertEqual(app.state.episode_sorts, {'shs': 'recent'})


if __name__ == '__main__':
    unittest.main()
