"""Data Management for the open game (owner, 2026-12-09; ROADMAP 3.69, DATA_MANAGEMENT_PLAN.md stage 1): what a game's
scope holds, and the texts naming it."""
from types import SimpleNamespace
import unittest

from exp_runtime.data_scope import DataScope, file_title, game_scope, whole_scope
from exp_runtime.menu import MenuState
from exp_runtime.progress_bundle import SHARED_TREE

SHS = [dict(id='fs', builtin='football-star', pack_id=0),
       dict(id='ep1', pack_id=10, carries=['ep1-old']),
       dict(id='nr1', pack_id=31300, legacy=True, follows=['nr1-old']),
       dict(id='x1', pack_id=31400, legacy=True),
       dict(id='b8', pack_id=31000, legacy=True),
       dict(id='b7', pack_id=31100, legacy=True),
       dict(id='hss1', pack_id=31650, legacy=True)]
COD = [dict(id='c1', pack_id=20), dict(id='chc1', pack_id=31500, legacy=True), dict(id='ch2a', pack_id=31900, legacy=True)]


def view(base, sub, title, *packs):
    return dict(key=f'{base}/{sub}', base=base, sub=sub, title=title, packs=frozenset(packs))


def library(game, episodes):
    return SimpleNamespace(game_id=game, episodes=episodes)


def state_of(library, name_sets=(), stores=()):
    state = SimpleNamespace(library=library, name_sets={key: {} for key in name_sets},
                            stores={key: {} for key in stores})
    state.name_set = lambda record, resources=None: MenuState.name_set(state, record, resources)
    return state


class ScopeTests(unittest.TestCase):
    def test_the_base_game_keeps_its_own_episodes_and_football_stars_tree(self):
        shs = library('shs', SHS)
        scope = game_scope(shs)
        self.assertEqual((scope.key, scope.title, scope.whole, scope.base), ('shs', 'Surviving High School', False, True))
        self.assertEqual([record['id'] for record in scope.records], ['fs', 'ep1'])
        self.assertEqual(scope.ids, {'fs', 'ep1', 'ep1-old', SHARED_TREE})      # an older copy's progress is its too
        self.assertTrue(scope.owns('saves/ep1.shs-save.json'))
        self.assertTrue(scope.owns('saves/ep1-old.shs-auto.json'))
        self.assertTrue(scope.owns('dtview_tree.json'))                          # Football Star's tree
        self.assertTrue(scope.owns('dtsaves/scene1.json.gz'))
        self.assertTrue(scope.owns('dtsaves/ep1/3.json.gz'))
        self.assertFalse(scope.owns('saves/nr1.shs-save.json'))                  # New Rules' is New Rules'
        self.assertFalse(scope.owns('dtview/x1.json'))
        self.assertFalse(scope.owns('saves/waiting.shs-save.json'))              # no episode here: the chooser's alone
        self.assertFalse(scope.owns('player.json'))

    def test_an_add_on_game_keeps_its_packs_and_their_older_copies(self):
        shs = library('shs', SHS)
        nr = game_scope(shs, view('shs', 'nr', 'New Rules', 31300))
        self.assertEqual((nr.key, nr.title, nr.base, nr.packs), ('shs/nr', 'New Rules', False, {31300}))
        self.assertEqual(nr.ids, {'nr1', 'nr1-old'})
        self.assertTrue(nr.owns_id('nr1-old'))
        self.assertFalse(nr.owns_id('ep1'))
        self.assertFalse(nr.owns('dtview_tree.json'))                            # Football Star's tree is SHS's
        brew07 = game_scope(shs, view('shs', 'brew07', 'SHS \'07', 31100, 31200))
        self.assertEqual(brew07.ids, {'b7'})

    def test_the_whole_library_holds_everything_even_progress_waiting_for_an_episode(self):
        scope = whole_scope(library('shs', SHS))
        self.assertTrue(scope.whole)
        self.assertEqual(len(scope.records), len(SHS))
        self.assertTrue(scope.owns('saves/waiting.shs-save.json'))
        self.assertTrue(scope.owns_id('waiting'))
        self.assertEqual(scope.title, 'Surviving High School')

    def test_names_tables_and_stores_follow_the_games_episodes(self):
        shs = library('shs', SHS)
        state = state_of(shs, name_sets=('new_rules', 'brew', 'brew07', 'creator', 'hss'), stores=('', 'hss'))
        self.assertEqual(game_scope(shs).name_keys(state), {None, 'creator'})
        self.assertEqual(game_scope(shs, view('shs', 'nr', 'New Rules', 31300)).name_keys(state), {'new_rules'})
        self.assertEqual(game_scope(shs, view('shs', 'brew08', 'SHS \'08', 31000)).name_keys(state), {'brew'})
        self.assertEqual(game_scope(shs, view('shs', 'hss', 'High School Story', 31650)).store_keys(state), {'hss'})
        # (today the X360's names are the library's own table: stage 3 gives it its own)
        self.assertEqual(game_scope(shs, view('shs', 'x360', 'X360', 31400)).name_keys(state), {None})
        whole = whole_scope(shs)
        self.assertEqual(whole.name_keys(state), {None, 'new_rules', 'brew', 'brew07', 'creator', 'hss'})
        self.assertEqual(whole.store_keys(state), {'', 'new_rules', 'brew', 'brew07', 'creator', 'hss'})

    def test_cause_of_death_and_its_add_on_games(self):
        cod = library('cod', COD)
        state = state_of(cod)
        base = game_scope(cod)
        self.assertEqual((base.title, [record['id'] for record in base.records]), ('Cause of Death', ['c1']))
        self.assertEqual(base.name_keys(state), {None})                          # CoD has no Creator table of its own
        shadows = game_scope(cod, view('cod', 'ch2', 'Claire Hart: Secret in the Shadows', 31900))
        self.assertEqual((shadows.ids, shadows.file_title), ({'ch2a'}, 'Claire Hart - Secret in the Shadows'))

    def test_a_title_as_a_file_name(self):
        self.assertEqual(file_title('Claire Hart: Secret in the Shadows'), 'Claire Hart - Secret in the Shadows')
        self.assertEqual(file_title('What? <Now>/"Then"|*.'), 'What Now Then')
        self.assertEqual(file_title('...'), 'Game')


class AppScopeTests(unittest.TestCase):
    def app(self, game_view=None):
        from exp_runtime.application import Application
        app = Application.__new__(Application)
        app.library, app.selected_game, app.game_view = library('shs', SHS), 'shs', game_view
        return app

    def test_an_action_not_yet_scoped_acts_on_the_whole_library_and_says_so(self):
        from exp_runtime import application
        app = self.app(view('shs', 'nr', 'New Rules', 31300))
        self.assertEqual(application.SCOPED_ACTIONS, frozenset())               # (each stage adds its actions)
        self.assertTrue(app.data_scope('delete_saves').whole)
        self.assertEqual(app.data_title('delete_saves'), 'Surviving High School')
        self.assertEqual(app.title_of(None, 'delete_saves'), 'Surviving High School')
        self.assertEqual(app.title_of(None), 'Surviving High School')

    def test_a_scoped_action_names_the_open_game(self):
        from unittest.mock import patch
        from exp_runtime import application
        app = self.app(view('shs', 'nr', 'New Rules', 31300))
        with patch.object(application, 'SCOPED_ACTIONS', frozenset({'delete_saves'})):
            scope = app.data_scope('delete_saves')
            self.assertEqual((scope.key, scope.whole), ('shs/nr', False))
            self.assertEqual(app.data_title('delete_saves'), 'New Rules')
            self.assertEqual(app.title_of(None, 'delete_saves'), 'New Rules')
            self.assertEqual(app.title_of(None), 'Surviving High School')         # (other texts keep the game's)
            self.assertEqual(self.app().data_title('delete_saves'), 'Surviving High School')
        self.assertEqual(app.data_scope().key, 'shs/nr')                         # no action: the open game

    def test_the_confirmation_names_what_the_action_acts_on(self):
        from unittest.mock import patch
        from exp_runtime import application
        from exp_runtime.application_hd import HdShell
        shell = HdShell.__new__(HdShell)
        shell.app = self.app(view('shs', 'nr', 'New Rules', 31300))
        shell.app.delete_saves = lambda: ('Saves Deleted', '')
        asked = []
        shell.confirm = lambda title, message, verb, run: asked.append(message)
        HdShell.activate(shell, ('pause_action', 'delete_saves'))
        with patch.object(application, 'SCOPED_ACTIONS', frozenset({'delete_saves'})):
            HdShell.activate(shell, ('pause_action', 'delete_saves'))
        self.assertIn('Every saved game of Surviving High School', asked[0])     # not scoped yet: the whole library
        self.assertIn('Every saved game of New Rules', asked[1])

if __name__ == '__main__':
    unittest.main()
