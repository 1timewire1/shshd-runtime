"""The game store (HSS_HU_PLAN.md H2): owner STORE_OWNER's properties, kept across a game's episodes as the names table
is: shared by its sessions, in player.json `stores` by the game's name set, never changed by loading a save (owner,
2026-11-30: the latest values stay), emptied by Reset Names & Choices, carried by backups and syncs."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from exp_runtime.engine import STORE_OWNER
from exp_runtime.menu import MenuState
from exp_runtime.runtime import Session
from test_runtime import Resources, host_call
from test_vm import program


def episode(*calls):
    body = [item for call in calls for item in host_call(*call)]
    return Session(Resources(program(*body, 0x33)))


class GameStoreTests(unittest.TestCase):
    def test_the_owner_writes_the_store_and_every_other_owner_its_properties(self):
        session = episode((52, STORE_OWNER, 7, 2), (52, 0, 7, 5), (50, STORE_OWNER, 8, 3, 1))
        session.share_store({})
        session.advance()
        engine = session.engine
        self.assertEqual(engine.store, {7: 2, 8: 8})
        self.assertEqual(engine.numbers[engine.number_key(0, 7)], 5)
        self.assertNotIn(engine.number_key(STORE_OWNER, 7), engine.numbers)

    def test_a_value_one_episode_stores_is_the_one_the_next_reads(self):
        table = {}
        first = episode((52, STORE_OWNER, 7, 2))
        first.share_store(table)
        first.advance()
        self.assertEqual(table, {7: 2})
        second = episode((53, STORE_OWNER, 7))
        second.share_store(table)
        second.advance()
        self.assertIs(second.engine.store, table)
        table_key, address = second.engine.number_table(STORE_OWNER, 7)
        self.assertEqual((table_key[address], table), (2, {7: 2}))     # (what service 53 read: the first's value)

    def test_saves_record_the_store_but_loading_one_keeps_the_latest_values(self):
        table = {}
        session = episode((52, STORE_OWNER, 7, 2))
        session.share_store(table)
        session.advance()
        saved = session.snapshot()
        self.assertEqual((saved['version'], saved['engine']['store']), (53, {7: 2}))
        table[7] = 1                                                    # a later episode changed it
        saved = json.loads(json.dumps(saved))                           # (as a save file reads back: string keys)
        saved['engine']['store']['9'] = 4                               # a key only the save holds
        restored = Session.from_snapshot(session.resources, saved)
        restored.share_store(table)
        self.assertIs(restored.engine.store, table)
        self.assertEqual(table, {7: 1, 9: 4})

    def test_an_older_save_loads_with_an_empty_store(self):
        session = episode((52, 0, 7, 5))
        session.advance()
        saved = json.loads(json.dumps(session.snapshot()))
        saved['version'] = 51
        del saved['engine']['store']
        restored = Session.from_snapshot(session.resources, saved)
        self.assertEqual(restored.engine.store, {})


class CreatorStoreTests(unittest.TestCase):
    def test_a_creator_episode_stores_a_value_the_next_one_branches_on(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
        import playthrough
        from exp_runtime.creator import compile_project
        from exp_runtime.creator.model import Node, Project
        first = Project(title='one', game='shs', pack_id=30000, episode_id=1, start='s', nodes=[
            Node('s', 'score', params={'owner': STORE_OWNER, 'key': 7, 'operation': 'set', 'value': 2,
                                       'notification': '', 'result': 'kept'}, next='e'), Node('e', 'end')])
        second = Project(title='two', game='shs', pack_id=30000, episode_id=2, start='b', nodes=[
            Node('b', 'branch', params={'expression': f'prop({STORE_OWNER}, 7) == 2'}, next='y', otherwise='n'),
            Node('y', 'dialogue', text='Remembered.', next='e'), Node('n', 'dialogue', text='Forgotten.', next='e'),
            Node('e', 'end')])
        table, said = {}, []
        for project in (first, second):
            session = playthrough.session(compile_project(project))
            session.share_store(table)
            record = []
            playthrough.steps(session, [], 'Sam', 200, record)
            said += [e['text'] for e in record if e['kind'] == 'line']
        self.assertEqual((table, said), ({7: 2}, ['Remembered.']))


    def test_a_score_node_stores_a_value_worked_out_as_the_story_runs(self):
        # (a menu's answer kept for the next episode: a value from an expression, not a fixed one)
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
        import playthrough
        from exp_runtime.creator import compile_project
        from exp_runtime.creator.model import Choice, Node, Project
        first = Project(title='one', game='shs', pack_id=30000, episode_id=1, start='c', nodes=[
            Node('c', 'choice', text='Pick', options=[Choice('A', 'a'), Choice('B', 'b'), Choice('C', 'z')]),
            Node('a', 'set', variable='pick', params={'expression': '0'}, next='s'),
            Node('b', 'set', variable='pick', params={'expression': '1'}, next='s'),
            Node('z', 'set', variable='pick', params={'expression': '2'}, next='s'),
            Node('s', 'score', params={'owner': STORE_OWNER, 'key': 3, 'operation': 'set', 'value': 0,
                                       'notification': '', 'result': 'kept', 'expression': 'pick + 10'}, next='e'),
            Node('e', 'end')])
        for answer in (0, 2):
            table = {}
            session = playthrough.session(compile_project(first))
            session.share_store(table)
            playthrough.steps(session, [answer], 'Sam', 200, [])
            self.assertEqual(table, {3: 10 + answer})


class StoreFileTests(unittest.TestCase):
    def library(self, directory, *records):
        return SimpleNamespace(directory=Path(directory), episodes=list(records), game_id='shs',
                               select=lambda selector: records[0], open_episode=None)

    def test_each_game_keeps_its_own_store_in_player_json(self):
        with tempfile.TemporaryDirectory() as directory:
            smartphone = dict(id='a' * 64, pack_id=5, episode_id=10, titles=['t'] * 5, name='x.exp')
            hss = dict(id='b' * 64, pack_id=31300, episode_id=1, titles=['t'] * 5, name='y.exp')    # (a translated game's)
            library = self.library(directory, smartphone, hss)
            state = MenuState(library)
            self.assertIsNot(state.store_for(hss), state.store_for(smartphone))
            state.store_for(hss)[7] = 2
            state.store_for(smartphone)[7] = -3
            state.persist()
            data = json.loads((Path(directory) / 'player.json').read_text(encoding='utf-8'))
            self.assertEqual(data['stores'], {'new_rules': {'7': 2}, '': {'7': -3}})
            again = MenuState(library)
            self.assertEqual((again.store_for(hss), again.store_for(smartphone)), ({7: 2}, {7: -3}))
            data['stores'] = {'new_rules': {'seven': 2}}
            (Path(directory) / 'player.json').write_text(json.dumps(data), encoding='utf-8')
            self.assertIn('1 damaged entry', MenuState(library).warning)

    def test_reset_names_and_choices_empties_the_stores_in_place(self):
        from exp_runtime.application import Application
        with tempfile.TemporaryDirectory() as directory:
            hss = dict(id='b' * 64, pack_id=31300, episode_id=1, titles=['t'] * 5, name='y.exp')
            state = MenuState(self.library(directory, hss))
            live = state.store_for(hss)
            live[7] = 2
            state.names['$USR'] = 'Sam'
            from exp_runtime.data_scope import whole_scope
            host = SimpleNamespace(state=state, scope_of=lambda library, action: whole_scope(library))
            title, text = Application.reset_names(host, state)
            self.assertEqual(title, 'Names Reset')
            self.assertEqual((live, state.names), ({}, {}))             # (the live session's table, emptied)
            self.assertIn('choices', text)

    def test_backups_and_syncs_carry_the_stores(self):
        from exp_runtime.application import stores_data
        from exp_runtime.menu import kept_store, kept_tables
        stores_from = lambda data: kept_tables(data, kept_store)
        stores = {'hss': {7: 2, -4: 1}, '': {}}
        data = stores_data(stores)
        self.assertEqual(data, {'hss': {'7': 2, '-4': 1}})              # (empty tables left out)
        self.assertEqual(stores_from(json.loads(json.dumps(data))), {'hss': {7: 2, -4: 1}})
        self.assertEqual(stores_from({'hss': {'x': 1, '3': 'two', '5': 6}}), {'hss': {5: 6}})
        from exp_runtime.progress_bundle import PLAYER_KEYS
        self.assertIn('stores', PLAYER_KEYS)


if __name__ == '__main__':
    unittest.main()
