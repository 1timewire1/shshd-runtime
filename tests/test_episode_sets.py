"""The missing episodes (owner, 2026-12-31; ROADMAP 3.90): episode_sets, its list, and its ways in."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
import types
import unittest
from unittest import mock

import pygame

from exp_runtime import episode_sets, episode_sets_data
from exp_runtime.application import Application
from exp_runtime.desktop_episode_list_hd import CHOICE_ACT, RESTORE, HdEpisodeList
from exp_runtime.episode_sets import NEWER, Group, Missing, MissingModel, missing


def held(pack, number, title, **more):
    return dict(id=f'{pack}:{number}:{title}', pack_id=pack, episode_id=number, titles=[title], **more)


SETS = {'game': (('SEASON 1', ((1, 1, 'One'), (1, 2, 'Two'), (1, 3, 'Same Number'), (1, 3, 'Another'))),
                 ('PACKS', ((9, 1, 'The Pack', 0, ((8, 1, 'Part A'), (8, 2, 'Part B'), (8, 3, 'Part C'))),)),
                 ('TRANSLATED', ((5, 1, 'Told Again', 4),)))}
BUNDLES = {'game': {(9, 1): ((8, 1), (8, 2), (8, 3))}}
PACK = held(9, 1, 'The Pack')
SEASON = [held(1, 1, 'One'), held(1, 2, 'Two'), held(1, 3, 'Same Number'), held(1, 3, 'Another')]
TOLD = held(5, 1, 'Told Again', revision=4)


@mock.patch.object(episode_sets_data, 'SETS', SETS)
@mock.patch.object(episode_sets_data, 'BUNDLES', BUNDLES)
class MissingTests(unittest.TestCase):
    def found(self, *records):
        return [(group.title, group.whole, [(e.title, e.note) for e in group.episodes]) for group in missing(records, 'game')]

    def test_a_full_library_lacks_nothing(self):
        self.assertEqual(self.found(*SEASON, PACK, TOLD), [])

    def test_a_game_without_a_list_has_no_answer(self):
        self.assertIsNone(missing(SEASON, 'another'))

    def test_an_episode_and_a_whole_set(self):
        self.assertEqual(self.found(*SEASON[1:], PACK), [('SEASON 1', False, [('One', '')]),
                                                         ('TRANSLATED', True, [('Told Again', '')])])

    def test_two_with_the_same_number_are_told_apart_by_title(self):
        self.assertEqual(self.found(*SEASON[:3], PACK, TOLD), [('SEASON 1', False, [('Another', '')])])

    def test_split_episodes_are_the_pack(self):
        parts = [held(8, n, t, split='s') for n, t in ((1, 'Part A'), (2, 'Part B'), (3, 'Part C'))]
        self.assertEqual(self.found(*SEASON, *parts, TOLD), [])
        [(title, _, [(pack, note)])] = self.found(*SEASON, *parts[1:], TOLD)
        self.assertEqual((title, pack, note), ('PACKS', 'The Pack', 'Its Part A is missing'))
        [(_, _, [(_, note)])] = self.found(*SEASON, parts[0], TOLD)
        self.assertEqual(note, '2 of its 3 stories are missing')

    def test_an_older_version_is_pointed_out_last_and_never_a_newer_one(self):
        old = dict(TOLD, revision=2)
        self.assertEqual(self.found(*SEASON[1:], PACK, old), [
            ('SEASON 1', False, [('One', '')]), (NEWER, False, [('Told Again', 'Yours is version 2. Version 4 is out.')])])
        self.assertEqual(self.found(*SEASON, PACK, old, TOLD), [])
        self.assertEqual(self.found(*SEASON, PACK, dict(TOLD, revision=7)), [])
        self.assertIn('Yours is version 1.', self.found(*SEASON, PACK, held(5, 1, 'Told Again'))[0][2][0][1])


class TableTests(unittest.TestCase):
    def test_each_games_sets_hold_only_its_own(self):
        """SHS and CoD never name an add-on game's episodes (owner, 2026-12-31): each is asked about as its own game."""
        self.assertEqual(sorted(k for k in episode_sets_data.SETS if '/' not in k), ['cod', 'shs'])
        for game in ('shs', 'cod'):
            own = {(e[0], e[1], e[2]) for _, episodes in episode_sets_data.SETS[game] for e in episodes}
            for other, sets in episode_sets_data.SETS.items():
                if '/' in other:
                    self.assertFalse(own & {(e[0], e[1], e[2]) for _, episodes in sets for e in episodes}, (game, other))

    def test_every_list_reads_and_an_empty_library_lacks_it_all(self):
        for game, sets in episode_sets_data.SETS.items():
            groups = missing([], game)
            self.assertEqual([g.title for g in groups], [title for title, _ in sets])
            self.assertTrue(all(g.whole for g in groups), game)

    def test_a_library_with_every_listed_episode_lacks_none(self):
        for game, sets in episode_sets_data.SETS.items():
            records = [held(e[0], e[1], e[2], revision=e[3] if len(e) > 3 else 0) for _, episodes in sets for e in episodes]
            self.assertEqual(missing(records, game), [], game)


def groups(*counts):
    return [Group(f'SET {n}', count + n % 2, [Missing(f'E{n}.{i}') for i in range(count)]) for n, count in enumerate(counts)]


def listed(*counts, game=''):
    model = MissingModel([(game, groups(*counts))], types.SimpleNamespace(dsi_look=False, game_id='shs'))
    shown = HdEpisodeList(types.SimpleNamespace(dsi_look=False, game_id='shs'), model, lambda record: None)
    shown.show_missing()
    return shown


class MissingListTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))

    def test_few_are_shown_and_many_start_folded(self):
        self.assertEqual(len(listed(2, 3).entries()[0]), 7)
        self.assertEqual([record for _, _, _, record in listed(9, 9).entries()[0]], [None, None])

    def test_the_headers_name_a_whole_set_and_the_game(self):
        self.assertEqual([row.title for row in listed(2, 3).model.rows], ['SET 0 (All)', 'SET 1'])
        self.assertEqual([row.title for row in listed(2, 3, game='CoD').model.rows], ['CoD: SET 0 (All)', 'CoD: SET 1'])

    def test_the_keys_reach_the_headers_an_episode_and_add_content(self):
        shown = listed(9, 9)
        down, enter = (lambda: shown.key(pygame.K_DOWN)), (lambda: shown.key(pygame.K_RETURN))
        down()
        self.assertEqual(shown.selected, 'set:0')
        self.assertIsNone(enter())
        self.assertIn('set:0', shown.expanded)
        down()
        self.assertEqual(enter(), ('locked', 'missing:0'))
        shown.selected = 'set:1'
        down()
        self.assertTrue(shown.act_focus)
        self.assertEqual(enter(), CHOICE_ACT)
        shown.key(pygame.K_UP)
        self.assertFalse(shown.act_focus)

    def test_only_newer_versions_are_titled_so(self):
        library = types.SimpleNamespace(dsi_look=False, game_id='shs')
        newer = Group(NEWER, 0, [Missing('T', 'n', 3)])
        self.assertEqual(MissingModel([('', [newer])], library).list_title, NEWER)
        self.assertEqual(MissingModel([('', groups(1) + [newer])], library).list_title, episode_sets.TITLE)
        self.assertIn('version 3', MissingModel([('', [newer])], library).message('missing:0'))


class WayInTests(unittest.TestCase):
    """Application.open_missing and back, with the lists' parts stood in for."""

    def app(self, key='shs'):
        app = Application.__new__(Application)
        app.library = types.SimpleNamespace(game_id=key, dsi_look=False, episodes=[])
        app.game_view, app.saved_shot, app.shell = None, lambda record: None, None
        app._picker, app.picker_style, app.missing_from = None, 'tile', None
        app.picker = types.SimpleNamespace(alert=None, restore_alert=lambda: ('Restore Not Necessary', '...'))
        app.picker_classes = lambda library=None: (None, HdEpisodeList)
        return app

    def test_with_none_missing_restore_answers_as_it_did(self):
        app = self.app()
        with mock.patch('exp_runtime.episode_sets.missing', return_value=[]):
            app.open_missing()
        self.assertEqual(app.picker.alert[0], 'Restore Not Necessary')
        with mock.patch('exp_runtime.episode_sets.missing', return_value=None):       # (a game with no list)
            app.picker.alert = None
            app.open_missing()
        self.assertEqual(app.picker.alert[0], 'Restore Not Necessary')

    def test_restore_opens_the_list_and_back_returns_to_the_one_it_was_tapped_in(self):
        app = self.app()
        grid = app.picker
        app.open_missing()
        self.assertEqual(app.picker_style, 'missing')
        self.assertTrue(app.picker.absent)
        self.assertIs(app.ensure_picker('missing'), app.picker)
        app.leave_missing()
        self.assertIs(app.picker, grid)
        self.assertEqual(app.picker_style, 'tile')

    def test_an_add_on_games_episodes_are_asked_about_as_that_game(self):
        app = self.app()
        self.assertEqual(app.sets_key(), 'shs')
        app.game_view = {'key': 'shs/nr'}
        self.assertEqual(app.sets_key(), 'shs/nr')

    def test_the_keys_that_ask(self):
        shown = listed(1)
        shown.absent, shown.show_restore = False, True
        self.assertEqual(shown.key(pygame.K_r), RESTORE)
        shown.show_restore = False
        self.assertIsNone(shown.key(pygame.K_r))


if __name__ == '__main__':
    unittest.main()
