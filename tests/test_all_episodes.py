"""The game chooser's All Episodes list (ROADMAP 3.68; owner, 2026-12-09): every game's episodes in one list, sorted by
Reading Order (SHS and CoD read together as the owner's spreadsheet reads them), Release Date (sourced dates only, the
rest last under their game), By Game or A-Z; a tap opens the episode in its game as that game's picker would."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

from exp_runtime.all_episodes import (AllEpisodesModel, Source, az_rows, game_rows, own_dates, own_reading, reading_rows,
                                      release_rows)
from exp_runtime.cod.reading_order import READING_ORDER as COD_ORDER
from exp_runtime.episode_index import PickerRow
from exp_runtime.episode_reading_order import READING_ORDER as SHS_ORDER
from exp_runtime.episode_sorting import ALL_EPISODES_SORTS, BY_GAME, READING, RELEASE, ALPHABETICAL, sort_name
from exp_runtime.joint_reading_order import JOINT


def record(id_, title, **values):
    return dict(dict(id=id_, titles=[title], name=id_, pack_id=200, episode_id=int(id_[1:])), **values)


def model(records, rows):
    """A game's own On Demand model, as All Episodes reads one."""
    return SimpleNamespace(records=records, rows=rows, label=lambda r: r['titles'][0], mark=lambda r: None,
                           has_info=lambda r: 'description' in r, info=lambda r: ('card', r['description']),
                           mark_color=lambda r: None, read_percent=lambda r, keys: None, counted=0, mega_label='Mega Packs')


def shs_cod_sources():
    shs = [record('s1', '59: Bringing Home Christmas'), record('s2', "60: New Year's Date"),
           record('s3', '01: Making Some Dough'), record('s4', 'Some Mystery Episode')]
    cod = [record('c1', 'Volume One'), record('c2', 'Chapter Three: Sins of the Fathers', description='A murder.')]
    shs_model = model(shs, [PickerRow('category:a', 'Season 1', (shs[2],)),
                            PickerRow('category:b', 'Set 3: Holiday Fun', (shs[0], shs[1], shs[3]))])
    cod_model = model(cod, [PickerRow('category:v1', 'Volume One', tuple(cod))])
    sources = [Source('shs', 'Surviving High School', 'SHS', shs_model, own_dates('shs', shs), own_reading('shs', shs)),
               Source('cod', 'Cause of Death', 'CoD', cod_model, own_dates('cod', cod), own_reading('cod', cod))]
    return sources, shs, cod


def addon_source():
    episodes = [record('n1', 'King of Diss', pack_id=31300), record('n2', 'Dancing Queen', pack_id=31300)]
    return Source('shs/nr', 'New Rules', 'New Rules', model(episodes, [PickerRow('all', '', tuple(episodes))]),
                  {'n2': '2009-05-01'})


def titles(rows):
    return [r['titles'][0] for row in rows for r in row.episodes]


class JointOrderTests(unittest.TestCase):
    def test_the_joint_order_holds_every_title_of_both_games_tables_once(self):
        # (re-export with tools/export_joint_order.py after either table changes)
        self.assertEqual(len(JOINT), len(set(JOINT)))
        self.assertEqual(sorted(t for g, t in JOINT if g == 'shs'), sorted(SHS_ORDER))
        self.assertEqual(sorted(t for g, t in JOINT if g == 'cod'), sorted(COD_ORDER))

    def test_each_game_keeps_its_own_order_within_the_joint_one(self):
        self.assertEqual([t for g, t in JOINT if g == 'shs'], list(SHS_ORDER))
        self.assertEqual([t for g, t in JOINT if g == 'cod'], list(COD_ORDER))

    def test_cod_starts_beside_shs_59_as_the_sheet_pairs_them(self):
        place = {entry: index for index, entry in enumerate(JOINT)}
        self.assertLess(place[('shs', '59: Bringing Home Christmas')], place[('cod', 'Volume One')])
        self.assertLess(place[('cod', 'Volume One')], place[('shs', "60: New Year's Date")])
        self.assertLess(place[('shs', "60: New Year's Date")], place[('cod', 'Chapter Three: Sins of the Fathers')])


class SortTests(unittest.TestCase):
    def test_reading_order_reads_shs_and_cod_together_under_shs_seasons(self):
        sources, shs, cod = shs_cod_sources()
        rows = reading_rows(sources + [addon_source()])
        self.assertEqual(titles(rows)[:6], ['King of Diss', '01: Making Some Dough', '59: Bringing Home Christmas', 'Volume One',
                                            "60: New Year's Date", 'Chapter Three: Sins of the Fathers'])
        self.assertEqual(rows[0].title, 'The Classics - Season 1')
        season = next(row for row in rows if 'Volume One' in [r['titles'][0] for r in row.episodes])
        self.assertTrue(season.title.startswith('The New Girl - Season 4'))   # (CoD under the season it's read in)
        # then each game's extras (an undated episode SHS's order doesn't list), then the add-on games
        self.assertEqual([row.title for row in rows[-2:]], ['SHS: Date Unknown', 'New Rules'])
        self.assertEqual(titles(rows[-1:]), ['Dancing Queen'])

    def test_king_of_diss_is_read_where_the_classics_begin(self):
        # (New Rules' first story, which the Classics go back to; owner, 2026-12-30)
        sources, shs, cod = shs_cod_sources()
        addon = addon_source()
        rows = reading_rows(sources + [addon])
        self.assertEqual((rows[0].title, titles(rows[:1])), ('The Classics - Season 1', ['King of Diss', '01: Making Some Dough']))
        self.assertEqual(titles(rows).count('King of Diss'), 1)
        self.assertEqual(titles(game_rows([addon])), ['King of Diss', 'Dancing Queen'])         # (its own list as it was)
        # Without Making Some Dough it keeps its place, before what comes later; without SHS, its own game's row.
        fewer = [Source('shs', 'SHS', 'SHS', model(shs[:2], []), {}, own_reading('shs', shs[:2]))]
        self.assertEqual(titles(reading_rows(fewer + [addon])), ['King of Diss', *(r['titles'][0] for r in shs[:2]), 'Dancing Queen'])
        self.assertEqual([row.title for row in reading_rows([sources[1], addon])][-1], 'New Rules')
        self.assertEqual(titles(reading_rows([sources[1], addon]))[-2:], ['King of Diss', 'Dancing Queen'])

    def test_release_date_has_year_headers_and_never_guesses_a_date(self):
        sources, _, _ = shs_cod_sources()
        rows = release_rows(sources + [addon_source()])
        self.assertEqual([row.title for row in rows], ['2009', '2010', '2011', 'SHS: Date Unknown',
                                                       'New Rules: Date Unknown'])
        self.assertEqual(titles(rows[:1]), ['Dancing Queen', '01: Making Some Dough'])
        dated = [r for row in rows[:3] for r in row.episodes]
        self.assertEqual(len(dated), 6)                                     # (three SHS, two CoD, one New Rules)
        self.assertEqual(titles(rows[3:4]), ['Some Mystery Episode'])
        self.assertEqual(titles(rows[4:]), ['King of Diss'])

    def test_by_game_names_each_game_in_its_headers(self):
        sources, _, _ = shs_cod_sources()
        rows = game_rows(sources + [addon_source()])
        self.assertEqual([row.title for row in rows], ['SHS: Season 1', 'SHS: Set 3: Holiday Fun', 'CoD: Volume One',
                                                       'New Rules'])

    def test_a_to_z_leaves_out_either_games_numbering(self):
        sources, _, _ = shs_cod_sources()
        rows = az_rows(sources, lambda r: r['titles'][0])
        letters = {row.title: titles([row]) for row in rows}
        self.assertIn('Sins of the Fathers', ' '.join(letters['S']))
        self.assertIn('01: Making Some Dough', letters['M'])
        self.assertIn('Volume One', letters['V'])


class ModelTests(unittest.TestCase):
    def test_each_row_names_its_game_and_a_tap_knows_where_it_goes(self):
        sources, shs, cod = shs_cod_sources()
        all_episodes = AllEpisodesModel(sources + [addon_source()], library=None, sort='nonsense')
        self.assertEqual(all_episodes.sort, BY_GAME)                      # (an unknown sort falls back to the first)
        self.assertEqual(all_episodes.game('c1'), 'cod')
        self.assertEqual(all_episodes.game('n1'), 'shs/nr')
        self.assertTrue(all_episodes.subtitle(cod[0]).startswith('CoD - VOLUME ONE - Airdate: '))
        self.assertEqual(all_episodes.subtitle(all_episodes.by_id['n1']), 'New Rules')
        # Each episode's info card is its own game's (owner, 2026-12-09: the i button beside CoD's, Claire Hart's...).
        self.assertFalse(all_episodes.has_info(shs[0]))
        self.assertTrue(all_episodes.has_info(cod[1]))
        self.assertEqual(all_episodes.info(cod[1]), ('card', 'A murder.'))
        self.assertEqual(AllEpisodesModel(sources, library=None).sort, BY_GAME)
        for sort in ALL_EPISODES_SORTS:
            all_episodes.set_sort(sort)
            self.assertEqual(sorted(r['id'] for row in all_episodes.rows for r in row.episodes),
                             sorted(all_episodes.by_id))
            self.assertEqual(set(all_episodes.position), set(all_episodes.by_id))

    def test_the_sorts_names(self):
        self.assertEqual([sort_name(sort) for sort in ALL_EPISODES_SORTS],
                         ['Reading Order', 'Release Date', 'By Game', 'A-Z', 'Favorites'])
        self.assertEqual(ALL_EPISODES_SORTS, (READING, RELEASE, BY_GAME, ALPHABETICAL, 'favorites'))


class SettingTests(unittest.TestCase):
    def test_the_sort_is_remembered_and_a_bad_one_ignored(self):
        from exp_runtime.settings import AppSettings
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            settings = AppSettings(path)
            self.assertIsNone(settings.all_episodes_sort)
            settings.set_all_episodes_sort(RELEASE)
            self.assertEqual(AppSettings(path).all_episodes_sort, RELEASE)
            with self.assertRaises(ValueError):
                settings.set_all_episodes_sort('trophies')
            data = json.loads(path.read_text(encoding='utf-8'))
            data['all_episodes_sort'] = 'trophies'
            path.write_text(json.dumps(data), encoding='utf-8')
            self.assertIsNone(AppSettings(path).all_episodes_sort)


class TapTests(unittest.TestCase):
    def app(self, saved):
        calls = []
        library = SimpleNamespace(episodes=[{'id': 'e1'}])
        app = SimpleNamespace(library=None, state=SimpleNamespace(selected=None), saved=set(saved), selected=None,
                              app_screens=object(), picker=None, calls=calls)

        def choose_game(key):
            calls.append(('choose', key))
            app.library = library
        app.choose_game = choose_game
        app.refresh_saves = lambda: None
        app.enter_episode = lambda **options: calls.append(('enter', options))

        def open_picker(**options):
            calls.append(('picker', options))
            app.picker = SimpleNamespace(model=SimpleNamespace(by_id={'e1': {}}))
        app.open_picker = open_picker
        app.picker_command = lambda command: calls.append(('command', command))
        return app

    def test_a_new_episode_starts_in_its_game(self):
        from exp_runtime.application import Application
        app = self.app(saved=())
        Application.open_from_all_episodes(app, 'cod', 'e1')
        self.assertEqual(app.calls, [('choose', 'cod'), ('enter', {'resume': False})])
        self.assertEqual((app.selected, app.state.selected), ('e1', 'e1'))

    def test_a_saved_one_opens_its_games_list_on_its_popup(self):
        from exp_runtime.application import Application
        app = self.app(saved={'e1'})
        Application.open_from_all_episodes(app, 'shs/nr', 'e1')
        self.assertEqual(app.calls, [('choose', 'shs/nr'), ('picker', {'restore': False, 'style': 'list'}),
                                     ('command', ('tile', 'e1'))])

    def test_an_episode_gone_from_its_library_opens_only_the_game(self):
        from exp_runtime.application import Application
        app = self.app(saved=())
        Application.open_from_all_episodes(app, 'shs', 'gone')
        self.assertEqual(app.calls, [('choose', 'shs')])


class RefreshTests(unittest.TestCase):
    def test_a_save_outliving_its_episode_is_left_out(self):
        # The g54's CoD held an autosave of an episode a newer copy had replaced; looking its record up stopped the list
        # opening at all (2026-12-09). Only the library's own episodes are asked about, as the game's own list does.
        from exp_runtime.desktop_app_hd import AllEpisodesList
        library = SimpleNamespace(episodes=[dict(id='a' * 64), dict(id='b' * 64)])
        asked = []

        def resume_path(i):
            asked.append(i)
            if i not in ('a' * 64, 'b' * 64):
                raise AssertionError('looked up an episode the library lacks')
            return i == 'a' * 64
        shows = AllEpisodesList.__new__(AllEpisodesList)
        shows.libraries = {'cod': library}
        shows.states = {'cod': SimpleNamespace(resume_path=resume_path, read_lines={})}
        shows.app = SimpleNamespace(saved_episodes=lambda lib: {'a' * 64, 'gone' * 16},
                                    finished_ids=lambda lib, state: set(), trophy_ids=lambda lib, state: set(),
                                    favorite_ids=lambda lib, state: {'b' * 64})
        shows.picker = SimpleNamespace()
        shows.refresh()
        self.assertEqual((shows.picker.saved, asked), ({'a' * 64}, ['a' * 64]))
        self.assertEqual(shows.picker.favorites, {'b' * 64})

    def test_info_shows_the_card_and_only_a_tap_opens_the_episode(self):
        from exp_runtime import desktop_app_hd
        opened = []
        card = object()
        model = SimpleNamespace(by_id={'c2': {'id': 'c2'}}, info=lambda record: card, game=lambda i: 'cod')
        choice = SimpleNamespace(picker=SimpleNamespace(alert=None), model=model, close=lambda: opened.append('closed'))
        screens = desktop_app_hd.AppScreens.__new__(desktop_app_hd.AppScreens)
        screens.app = SimpleNamespace(_click_sound=lambda: None,
                                      open_from_all_episodes=lambda game, i: opened.append((game, i)))
        screens.choice = choice
        screens.all_episodes_command(('info', 'c2'))
        self.assertIs(choice.picker.alert, card)
        self.assertEqual((opened, screens.choice), ([], choice))         # (the card only: the g54 started the episode)
        screens.all_episodes_command(('tile', 'c2'))
        self.assertEqual((opened, screens.choice), (['closed', ('cod', 'c2')], None))

    def test_a_list_that_cannot_open_says_so_on_the_chooser(self):
        from exp_runtime import desktop_app_hd
        from exp_runtime.content import ContentError
        screens = desktop_app_hd.AppScreens.__new__(desktop_app_hd.AppScreens)
        screens.app, screens.card = SimpleNamespace(message=''), None
        screens.options = SimpleNamespace(notice=lambda *a: self.fail('a notice on the Options page goes unseen'))

        def broken(app, card):
            raise ContentError('No episodes.')
        real, desktop_app_hd.AllEpisodesList = desktop_app_hd.AllEpisodesList, broken
        try:
            screens.open_all_episodes()
        finally:
            desktop_app_hd.AllEpisodesList = real
        self.assertEqual(screens.app.message, 'No episodes.')


class ChooserButtonTests(unittest.TestCase):
    def test_all_episodes_is_above_bulk_import(self):
        import pygame
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((1, 1))
        from exp_runtime.desktop_app_hd import AppScreens
        with tempfile.TemporaryDirectory() as root:
            screens = AppScreens()
            state = SimpleNamespace(screen='games', pressed=None, busy=False, message='', update_prompt=None,
                                    file_picker=None, selected_game='shs', game_title='SHSHD Runtime', can_quit=True,
                                    job_kind=None, progress_text='', focus=None, focus_index=0, transition_direction=1,
                                    fixed_window=False, library_path=lambda key: Path(root) / key,
                                    settings=SimpleNamespace(played={}), chooser_games=lambda base: [])
            screens.draw(state)
            commands = [command for _, command in screens.buttons]
        self.assertEqual(commands[-4:], [('all_episodes',), ('mini_games',), ('bulk',), ('options',)])


if __name__ == '__main__':
    unittest.main()
