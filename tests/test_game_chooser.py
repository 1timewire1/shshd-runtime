"""The game chooser's add-on games (owner, 2026-11-28; reference/C2_DECISIONS.md P1-P5): which an add-on library holds,
their order, Start In and Last Played keeping them, and a library opened as one."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from exp_runtime.game_chooser import ICONS, library_games, ordered, short_title, split


class Library(SimpleNamespace):
    def addon_resource(self, addon, resource):
        return self.resources.get((addon, resource))


def library(addons, episodes, game='shs', directory=None):
    """A library holding `addons` ({id: icon spec or None}) and episodes of the packs in `episodes`."""
    resources = {(addon, ICONS): json.dumps(spec).encode() for addon, spec in addons.items() if spec is not None}
    resources.update({(addon, 26951): b'PNG' for addon in addons})
    return Library(game_id=game, directory=directory or Path(tempfile.gettempdir()),
                   addons=[dict(addon=addon, file=f'content/{addon}.exp') for addon in addons],
                   episodes=[dict(id=f'{pack}-{n}', pack_id=pack) for n, pack in enumerate(episodes)],
                   resources=resources)


def icons(*games):
    return {'version': 1, 'games': [dict(key=key, title=title, icon=26951 + n, smooth=True)
                                    for n, (key, title) in enumerate(games)]}


class KeyTests(unittest.TestCase):
    def test_a_chooser_key_is_a_base_game_or_one_of_its_add_on_games(self):
        self.assertEqual([split(k) for k in ('shs', 'cod', 'shs/nr', 'cod/chc')],
                         [('shs', None), ('cod', None), ('shs', 'nr'), ('cod', 'chc')])
        for bad in ('games', 'auto', 'xyz/nr', 'shs/', 'shs/NR', None, 3):
            self.assertIsNone(split(bad))

    def test_a_tile_drops_the_library_s_own_name(self):
        self.assertEqual([short_title(t) for t in ("Surviving High School '07", 'Surviving High School: New Rules',
                                                   'Surviving High School (Xbox 360 prototype)', 'Surviving Hollywood',
                                                   'Claire Hart Classic', 'Claire Hart: Secret in the Shadows')],
                         ["SHS '07", 'New Rules', 'Xbox 360 prototype', 'Surviving Hollywood', 'Claire Hart Classic',
                          'Secret in the Shadows'])


class LibraryGamesTests(unittest.TestCase):
    def test_a_game_shows_with_its_add_on_with_or_without_episodes(self):
        held = library({'shsnr': icons(('nr', 'Surviving High School: New Rules')),
                        'shsbrew': icons(('brew07', "Surviving High School '07"), ('brew08', "Surviving High School '08")),
                        'shsx360': icons(('x360', 'X360')),          # no X360 episode: listed, to open empty
                        'shsdsi': None},                             # no icon spec: not a game
                       [31300, 31300, 31100, 31200, 31000, 101])
        games = {game['key']: game for game in library_games(held, pictures=True)}
        self.assertEqual(sorted(games), ['shs/brew07', 'shs/brew08', 'shs/nr', 'shs/x360'])
        self.assertEqual(games['shs/x360']['count'], 0)
        self.assertEqual((games['shs/nr']['count'], games['shs/nr']['short'], games['shs/nr']['packs']),
                         (2, 'New Rules', frozenset({31300})))
        self.assertEqual(games['shs/brew07']['packs'], frozenset({31100, 31200}))   # '07: Classic and Fall '06
        self.assertEqual(games['shs/brew07']['count'], 2)
        self.assertEqual(games['shs/nr']['picture'], b'PNG')

    def test_a_game_whose_add_on_is_missing_is_known_by_its_episodes(self):
        held = library({}, [31300, 31300, 101], directory=None)
        held.episodes.append(dict(id='ust', pack_id=31950, legacy='UST', category='User Test'))     # a made add-on's
        held.episodes[0]['category'] = 'New Rules'
        from exp_runtime.game_chooser import addon_packs, is_addon_episode
        games = {game['key']: game for game in library_games(held)}
        self.assertTrue(all(game['missing'] for game in games.values()))
        self.assertEqual((games['shs/nr']['count'], games['shs/nr']['title']), (2, 'New Rules'))
        self.assertEqual((games['shs/ust']['count'], games['shs/ust']['records']), (1, ['ust']))
        packs = addon_packs('shs')
        self.assertEqual([is_addon_episode(r, packs) for r in held.episodes], [True, True, False, True])

    def test_claire_harts_games_come_from_the_built_in_manifests(self):
        held = library({'chc': icons(('chc', 'Claire Hart Classic')), 'ch2': icons(('ch2', 'Secret'))},
                       [31500, 31900, 31900], game='cod')
        self.assertEqual([(g['key'], g['count']) for g in library_games(held)], [('cod/chc', 1), ('cod/ch2', 2)])

    def test_an_add_on_from_before_the_icons_is_still_its_game(self):
        # The g54, 2026-11-29: Claire Hart Classic revision 2 and the sequel's 3 carry no icon spec; their games were
        # listed as missing, with their 165 episodes locked, although both add-ons were there.
        held = library({'chc': None, 'ch2': None, 'shsdsi': None}, [31500, 31900, 31900], game='cod')
        held.addons[0]['title'] = 'Claire Hart Classic'
        games = library_games(held, pictures=True)
        self.assertEqual([(g['key'], g['count'], g['short'], g.get('missing', False), g['picture']) for g in games],
                         [('cod/chc', 1, 'Claire Hart Classic', False, None), ('cod/ch2', 2, 'ch2', False, None)])

    def test_the_last_played_comes_first_then_the_newest_import(self):
        games = [dict(key='shs/a', imported=1.0), dict(key='shs/b', imported=5.0), dict(key='shs/c', imported=3.0),
                 dict(key='shs/d', imported=9.0)]
        order = [g['key'] for g in ordered(games, {'shs/c': 100.0, 'shs/a': 200.0})]
        self.assertEqual(order, ['shs/a', 'shs/c', 'shs/d', 'shs/b'])


class RowsTests(unittest.TestCase):
    """An add-on game's grid and Now Airing (owner, 2026-11-28; C2_DECISIONS.md second pass 3, 4)."""

    def records(self, *episodes, pack=31000):
        return [dict(id=f'{pack}-{e}', pack_id=pack, episode_id=e) for e in episodes]

    def test_a_game_s_grid_wraps_three_a_row_and_08_keeps_a_row_per_chapter(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.game_chooser import game_grid_rows
        records = self.records(101, 102, 201, 202, 203, 9001, 9101)
        rows = [PickerRow('category:x', "SHS '08", tuple(records))]
        wrapped = game_grid_rows(rows, 'nr')
        self.assertEqual([len(r.episodes) for r in wrapped], [3, 3, 1])
        self.assertEqual([r.title for r in wrapped], ['', '', ''])      # (no categories in an add-on game: third pass 1)
        chapters = game_grid_rows(rows, 'brew08')
        self.assertEqual([(r.title, len(r.episodes)) for r in chapters],
                         [('Chapter 1', 2), ('Chapter 2', 3), ('Quizzes', 1), ('Specials', 1)])

    def test_08_airs_by_its_dates_and_a_game_without_dates_has_none(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.game_chooser import air_dates, airing_rows
        records = self.records(101, 209, 9001, 904)
        dates = air_dates('shs', frozenset({31000}), records)
        self.assertEqual(dates['31000-209'], '2008-01-04')
        rows = airing_rows([PickerRow('k', 't', tuple(records))], dates)
        self.assertEqual([(r.title, [x['episode_id'] for x in r.episodes]) for r in rows],
                         [('2007', [101]), ('2008', [209, 9001, 904])])
        self.assertEqual(air_dates('shs', frozenset({31300}), self.records(1, 2, pack=31300)), {})
        # Claire Hart's, researched (CLAIRE_HART_DATES.md): Classic's first case on Soul Searcher's launch, the sequel's
        # split cases' second halves on their own part's day
        cases = air_dates('cod', frozenset({31500, 31900}), self.records(10, pack=31500) + self.records(70, 185, pack=31900))
        self.assertEqual(cases, {'31500-10': '2011-10-27', '31900-70': '2018-08-22', '31900-185': '2019-09-11'})


class SettingsTests(unittest.TestCase):
    def settings(self):
        from exp_runtime.settings import AppSettings
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'settings.json'
        AppSettings(path).set_update_check(True)
        return path

    def test_start_in_and_last_played_keep_an_add_on_game(self):
        from exp_runtime.settings import AppSettings
        path = self.settings()
        settings = AppSettings(path)
        settings.set_start_in('shs/nr')
        settings.set_last_game('shs', also=('shs/nr',), when=50.0)
        again = AppSettings(path)
        self.assertEqual((again.start_in, again.last_game, again.played), ('shs/nr', 'shs', {'shs': 50.0, 'shs/nr': 50.0}))
        self.assertEqual(again.boot_game(lambda base: base == 'shs'), 'shs/nr')
        self.assertIsNone(again.boot_game(lambda base: False))
        with self.assertRaises(ValueError):
            settings.set_start_in('shs/NR')
        with self.assertRaises(ValueError):
            settings.set_last_game('games')


class PerGameTests(unittest.TestCase):
    """Settings each game keeps its own value of, and the rows each game's Options show (owner, 2026-11-28;
    C2_DECISIONS.md second pass 5)."""

    def test_each_game_keeps_its_own_values_and_a_new_one_takes_todays(self):
        from exp_runtime.menu import MenuState
        from exp_runtime.settings import AppSettings
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        settings = AppSettings(Path(folder.name) / 'settings.json')
        settings.set_update_check(True)
        settings.set_preferences(dict(arena_minigames=True, ch_dialogue='auto', title_music='auto', dim_backdrops=True))
        state = SimpleNamespace(shared=settings, arena_minigames=True, ch_dialogue='auto', title_music='auto',
                                dim_backdrops=True, ch_43=True, claire_powerups='once', claire_round_style='own',
                                hd_backdrop=True, ch_backdrop='classic', game_key=None)
        MenuState.use_game(state, 'cod/ch2', 'shadows', 'shadows')      # (its own Backdrop: third pass 3a)
        self.assertEqual(state.ch_backdrop, 'shadows')
        MenuState.use_game(state, 'cod/chc', 'classic')
        self.assertEqual((state.ch_dialogue, state.title_music, state.arena_minigames), ('classic', 'default', True))
        self.assertEqual(state.ch_backdrop, 'classic')                  # (the shared one, not the sequel's opened before)
        state.arena_minigames = False
        settings.set_game_preferences('cod/chc', {'arena_minigames': False, 'ch_dialogue': 'classic'})
        state.arena_minigames, state.ch_dialogue, state.title_music = True, 'auto', 'auto'   # (a library opened afresh)
        MenuState.use_game(state, 'cod', None)                  # CoD itself: today's, Story UI Off (no skin of its own)
        self.assertEqual((state.ch_dialogue, state.title_music), ('off', 'default'))
        MenuState.use_game(state, 'cod/chc', 'classic')
        self.assertFalse(state.arena_minigames)                 # its own, kept
        # A game opened for the first time after a skinned one: Story UI Off, not the shared value the last game left
        # (smoke test 2026-12-02: CoD after Claire Hart Classic wore Classic's skin)
        settings.set_preferences(dict(settings.preferences, ch_dialogue='classic'))
        MenuState.use_game(state, 'shs/nr', None)
        self.assertEqual(state.ch_dialogue, 'off')
        again = AppSettings(Path(folder.name) / 'settings.json')
        self.assertEqual(again.per_game['cod/chc']['arena_minigames'], False)

    def test_each_games_options_offer_its_own_add_on_rows(self):
        from exp_runtime.game_chooser import addon_rows
        self.assertEqual(addon_rows('shs', 'nr') & {'hires_portraits', 'arena_skin', 'java_look', 'dsi_backgrounds'},
                         {'hires_portraits', 'arena_skin'})
        self.assertIn('arena_minigames', addon_rows('shs', 'nr'))
        self.assertEqual(addon_rows('shs', None), {'dsi_backgrounds', 'sd_portraits', 'sd_tints', 'grids_as_memory'})
        self.assertIn('arena_minigames', addon_rows('shs', None, creator_minigames=True))
        cod = addon_rows('cod', None)
        self.assertTrue({'ch_portraits', 'ch_dialogue'} <= cod and 'dim_backdrops' not in cod)
        self.assertNotIn('ch_backdrop', cod | addon_rows('cod', 'ch2'))     # (General's one Backdrop: third pass 3)
        classic = addon_rows('cod', 'chc')
        self.assertTrue({'dim_backdrops', 'ch_43', 'ch_dialogue', 'claire_powerups', 'arena_minigames'} <= classic)
        self.assertNotIn('ch_portraits', classic)
        # (Secret in the Shadows' rounds ask Use Translated Mini-Games too: its switch, missing until V120_PLAN.md H2)
        self.assertIn('arena_minigames', addon_rows('cod', 'ch2'))


class PickerTests(unittest.TestCase):
    def test_a_library_opened_as_an_add_on_game_lists_its_episodes_alone(self):
        from exp_runtime.episode_picker import PickerModel
        from test_episode_index import record
        from test_episode_picker import library_with
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        own, translated = record(1, 101, 1, 'Making Some Dough'), record(2, 31300, 1, 'Lovers Lane')
        held = library_with(folder.name, [own, translated])
        self.assertEqual(len(PickerModel(held).records), 2)
        self.assertEqual([r['id'] for r in PickerModel(held, keep=lambda r: r.get('pack_id') == 31300).records], [translated['id']])


if __name__ == '__main__':
    unittest.main()


class SingleEpisodeTests(unittest.TestCase):
    """An add-on game of one episode (User Test; owner, 2026-11-28): Play/Resume alone on its main menu."""

    def app(self, packs, *episodes):
        from exp_runtime.application import Application
        library = SimpleNamespace(game_id='cod', episodes=[dict(id=f'e{n}', pack_id=pack) for n, pack in episodes])
        app = SimpleNamespace(library=library, game_view=dict(sub='usertest', packs=frozenset(packs)))
        for name in ('single_episode', 'episode_filter'):
            setattr(app, name, getattr(Application, name).__get__(app))
        return app

    def test_only_a_game_of_one_episode_has_one(self):
        self.assertEqual(self.app({31950}, (1, 31950), (2, 31500)).single_episode()['id'], 'e1')
        self.assertIsNone(self.app({31500}, (1, 31500), (2, 31500)).single_episode())
        app = self.app({31950}, (1, 31950))
        app.game_view = None                                    # (CoD itself: never)
        self.assertIsNone(app.single_episode())

    def test_data_managements_tick_lists_list_the_one_episode(self):
        """Mark as Finished and the other tick lists show the list even in a one-episode game, not its New Game /
        Continue popup (v1.2.2 stress test)."""
        from exp_runtime.application import Application
        app = self.app({31950}, (1, 31950))
        calls = []
        app.play_single = lambda record: calls.append(('single', record['id']))
        app.refresh_saves = lambda: None
        app.picker = SimpleNamespace(enter=lambda *_: calls.append(('list',)))
        app.ensure_picker = lambda *a: app.picker
        app.show = lambda screen: None
        app.state, app.shell, app.screen = SimpleNamespace(selected=None), None, 'main'
        Application.open_picker(app, restore=False, style='list', sorted_list=False, single=False)
        Application.open_picker(app)
        self.assertEqual(calls, [('list',), ('single', 'e1')])

    def test_08_airs_by_year_not_by_chapter(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.game_chooser import air_dates, airing_rows
        records = [dict(id=f'31000-{e}', pack_id=31000, episode_id=e) for e in (310, 9001, 401, 101)]
        rows = airing_rows([PickerRow('k', 't', tuple(records))], air_dates('shs', frozenset({31000}), records))
        self.assertEqual([(r.title, [x['episode_id'] for x in r.episodes]) for r in rows],
                         [('2007', [101]), ('2008', [9001, 310, 401])])


class PlayAidsPerGameTests(unittest.TestCase):
    """Choice Hints and Ask to Skip Mini-Games, each game's own (owner's settings survey, 2026-11-28)."""

    def test_each_game_keeps_its_own_hints_and_skip_prompt(self):
        from exp_runtime.desktop_app_hd import ONE_GAME_OPTIONS
        from exp_runtime.menu import PER_GAME_PREFERENCES, MenuState
        from exp_runtime.settings import AppSettings
        self.assertTrue({'choice_hints', 'skip_minigames'} <= set(PER_GAME_PREFERENCES) & set(ONE_GAME_OPTIONS))
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        settings = AppSettings(Path(folder.name) / 'settings.json')
        settings.set_update_check(True)
        settings.set_preferences(dict(choice_hints=False, skip_minigames=True))
        settings.set_game_preferences('cod/chc', dict(choice_hints=True, skip_minigames=False))
        state = SimpleNamespace(shared=settings, choice_hints=False, skip_minigames=True, game_key=None)
        MenuState.use_game(state, 'cod/chc')
        self.assertEqual((state.choice_hints, state.skip_minigames), (True, False))
        MenuState.use_game(state, 'shs')                        # (first opened: the shared values)
        self.assertEqual((state.choice_hints, state.skip_minigames), (False, True))


class AirDateTests(unittest.TestCase):
    def test_the_translated_games_air_dates_are_their_own_not_the_smartphones(self):
        # OG/docs/ADDON_GAME_DATES.md (2026-11-29): '11's five came out with it on 2010-08-10 and Hollywood's Chapter 1
        # the week of 2007-08-06; Foreign Exchange's smartphone twin (2010-09-17) must not leak in.
        from exp_runtime.game_chooser import air_dates
        records = [dict(id='fe', pack_id=31600, episode_id=3, legacy='SHS11'), dict(id='bl', pack_id=31700, episode_id=1),
                   dict(id='lite', pack_id=31700, episode_id=2), dict(id='x', pack_id=31400, episode_id=1)]
        self.assertEqual(air_dates('shs', {31600, 31700, 31400}, records), {'fe': '2010-08-10', 'bl': '2007-08-06'})
