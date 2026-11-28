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
    def test_a_game_shows_with_its_add_on_and_at_least_one_episode(self):
        held = library({'shsnr': icons(('nr', 'Surviving High School: New Rules')),
                        'shsbrew': icons(('brew07', "Surviving High School '07"), ('brew08', "Surviving High School '08")),
                        'shsx360': icons(('x360', 'X360')),          # no X360 episode: not listed
                        'shsdsi': None},                             # no icon spec: not a game
                       [31300, 31300, 31100, 31200, 31000, 101])
        games = {game['key']: game for game in library_games(held, pictures=True)}
        self.assertEqual(sorted(games), ['shs/brew07', 'shs/brew08', 'shs/nr'])
        self.assertEqual((games['shs/nr']['count'], games['shs/nr']['short'], games['shs/nr']['packs']),
                         (2, 'New Rules', frozenset({31300})))
        self.assertEqual(games['shs/brew07']['packs'], frozenset({31100, 31200}))   # '07: Classic and Fall '06
        self.assertEqual(games['shs/brew07']['count'], 2)
        self.assertEqual(games['shs/nr']['picture'], b'PNG')

    def test_claire_harts_games_come_from_the_built_in_manifests(self):
        held = library({'chc': icons(('chc', 'Claire Hart Classic')), 'ch2': icons(('ch2', 'Secret'))},
                       [31500, 31900, 31900], game='cod')
        self.assertEqual([(g['key'], g['count']) for g in library_games(held)], [('cod/chc', 1), ('cod/ch2', 2)])

    def test_the_last_played_comes_first_then_the_newest_import(self):
        games = [dict(key='shs/a', imported=1.0), dict(key='shs/b', imported=5.0), dict(key='shs/c', imported=3.0),
                 dict(key='shs/d', imported=9.0)]
        order = [g['key'] for g in ordered(games, {'shs/c': 100.0, 'shs/a': 200.0})]
        self.assertEqual(order, ['shs/a', 'shs/c', 'shs/d', 'shs/b'])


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


class PickerTests(unittest.TestCase):
    def test_a_library_opened_as_an_add_on_game_lists_its_episodes_alone(self):
        from exp_runtime.episode_picker import PickerModel
        from test_episode_index import record
        from test_episode_picker import library_with
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        own, translated = record(1, 101, 1, 'Making Some Dough'), record(2, 31300, 1, 'Lovers Lane')
        held = library_with(folder.name, [own, translated])
        self.assertEqual(len(PickerModel(held).records), 2)
        self.assertEqual([r['id'] for r in PickerModel(held, packs=frozenset({31300})).records], [translated['id']])


if __name__ == '__main__':
    unittest.main()
