"""An add-on game's lists by kind and Story Order (owner, 2026-12-05; ROADMAP 4.5b; HSS_SIDE_CONTENT_PLAN.md §3 step 4,
§5): its add-on manifest's `episode_groups` (EPISODE_GROUPS) file its episodes in lists (High School Story's Main Story,
Side Stories, Dates...), and Now Airing's button, Recently Played in a game without air dates, is Story Order instead."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

GROUPS = {'labels': ['Main Story', 'Dates'], 'story_order': 'Story Order',
          'episodes': {'10': [0, 1, 1], '11': [0, 2, 3], '20': [1, 1, 2]}}


def manifest(**extra):
    return json.dumps(dict({'version': 1, 'game': 'shs', 'pack': 31650, 'episode_groups': GROUPS}, **extra)).encode()


class ManifestTests(unittest.TestCase):
    def test_it_becomes_the_packs_episode_groups(self):
        from exp_runtime.addon_features import contributions, parse
        table = contributions('shshss', parse(manifest()))['EPISODE_GROUPS'][31650]
        self.assertEqual(table['labels'], ('Main Story', 'Dates'))
        self.assertEqual(table['story_order'], 'Story Order')
        self.assertEqual(table['episodes'][20], (1, 1, 2))

    def test_its_promos_are_kept_and_must_be_its_episodes(self):
        from exp_runtime.addon_features import ManifestError, contributions, parse
        from exp_runtime.game_chooser import promo_episodes
        groups = dict(GROUPS, promos=[20])
        table = contributions('shshss', parse(manifest(episode_groups=groups)))['EPISODE_GROUPS']
        self.assertEqual(promo_episodes(table), frozenset({(31650, 20)}))
        self.assertEqual(promo_episodes(contributions('shshss', parse(manifest()))['EPISODE_GROUPS']), frozenset())
        for promos in ([99], ['20'], 20):
            with self.subTest(promos=promos), self.assertRaises(ManifestError):
                parse(manifest(episode_groups=dict(GROUPS, promos=promos)))

    def test_a_bad_one_is_refused(self):
        from exp_runtime.addon_features import ManifestError, parse
        for groups in ({'labels': [], 'episodes': {'1': [0, 0, 0]}},
                       {'labels': ['A'], 'episodes': {'1': [1, 0, 0]}},          # no list 1
                       {'labels': ['A'], 'episodes': {'x': [0, 0, 0]}},
                       {'labels': ['A'], 'episodes': {'1': [0, -1, 0]}},
                       {'labels': ['A'], 'episodes': {'1': [0, 0]}},
                       {'labels': ['A'], 'episodes': {'1': [0, 0, 0]}, 'story_order': ''}):
            with self.subTest(groups=groups), self.assertRaises(ManifestError):
                parse(json.dumps({'version': 1, 'game': 'shs', 'pack': 31650, 'episode_groups': groups}).encode())


def records():
    return [dict(id=f'r{n}', pack_id=31650, episode_id=n) for n in (20, 11, 99, 10)]


def table():
    return {31650: dict(labels=('Main Story', 'Dates'), story_order='Story Order',
                        episodes={10: (0, 1, 1), 11: (0, 2, 3), 20: (1, 1, 2)})}


class RowsTests(unittest.TestCase):
    def test_on_demand_and_the_grid_have_a_row_per_list_in_its_places_order(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.game_chooser import MORE_EPISODES, game_grid_rows, game_list_rows
        rows = [PickerRow('all', '', tuple(records()))]
        for out in (game_list_rows(rows, 'hss', groups=table()), game_grid_rows(rows, 'hss', groups=table())):
            self.assertEqual([(row.title, [r['episode_id'] for r in row.episodes]) for row in out],
                             [('Main Story', [10, 11]), ('Dates', [20]), (MORE_EPISODES, [99])])
        self.assertEqual([row.title for row in game_list_rows(rows, 'hss')], [''])     # (no lists: one as before)

    def test_story_order_is_one_list_in_story_order_each_row_naming_its_list(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.episode_picker import PickerModel
        from exp_runtime.game_chooser import MORE_EPISODES, story_labels, story_order_name, story_order_rows
        rows = [PickerRow('a', 'Main Story', tuple(records()[:2])), PickerRow('b', 'Dates', tuple(records()[2:]))]
        out = story_order_rows(rows, table())
        self.assertEqual([(row.title, [r['episode_id'] for r in row.episodes]) for row in out], [('', [10, 20, 11, 99])])
        self.assertEqual(story_order_name(table()), 'Story Order')
        labels = story_labels(records(), table())
        self.assertEqual((labels['r20'], labels['r99']), ('Dates', MORE_EPISODES))
        model = SimpleNamespace(story_labels=labels, recent=None)
        self.assertEqual(PickerModel.subtitle(model, {'id': 'r10'}), 'Main Story')

    def test_the_list_and_its_button_are_named_story_order(self):
        from exp_runtime.application import Application
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        lister = SimpleNamespace(choosing=None, locked=None,
                                 model=SimpleNamespace(story_order='Story Order', recent=None, chronological=True))
        self.assertEqual(HdEpisodeList.title_text(lister), 'Story Order')
        app = SimpleNamespace(library=SimpleNamespace(game_id='shs', episodes=records()), game_view=dict(packs={31650}))
        with patch('exp_runtime.game_chooser.game_table', lambda game, name, default=None:
                   table() if name == 'EPISODE_GROUPS' else default):
            self.assertEqual(Application.airing_name(app), 'Story Order')
        self.assertEqual(Application.airing_name(app), 'Recently Played')              # (no lists by kind)
        app.game_view = None
        self.assertIsNone(Application.airing_name(app))                                # (SHS itself: Now Airing)


if __name__ == '__main__':
    unittest.main()
