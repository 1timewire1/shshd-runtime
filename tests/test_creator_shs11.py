"""SHS '11's Memory and Reflex as creator nodes: what they compile to, what they refuse, and that the player plays them."""
from copy import deepcopy
import struct
import unittest

from exp_runtime.creator.addons import mechanics
from exp_runtime.creator.compiler import compile_project
from exp_runtime.creator.features import DEFAULTS
from exp_runtime.creator.model import Node, Project, ProjectError
from exp_runtime.decode.bytecode import decode_program
from exp_runtime.exp import ExpArchive
from exp_runtime.shs11_services import SHS11_MEMORY, SHS11_REFLEX


def project(kind, params=None, game='shs'):
    # Its game plays from '11's add-on, so the project declares it (owner, 2026-11-09), behind '11's own question (203).
    return Project(title='Games', game=game, start='q', nodes=[
        Node('q', 'minigames_available', params={'for': 'shs11', 'result': 'real'}, next='a'),
        Node('a', kind, params=params if params is not None else {}, next='b'),
        Node('b', 'end')], addons=[dict(id='shs11', revision=2)])


def compiled(kind, params=None):
    exp = compile_project(project(kind, params))
    return decode_program(ExpArchive(exp).read(25001))


def host_calls(program):
    return [i.operand >> 8 if i.operand is not None else None for i in program.instructions if i.opcode == 0x1f]


class CreatorShs11(unittest.TestCase):
    def test_each_node_calls_its_service(self):
        self.assertIn(SHS11_MEMORY, host_calls(compiled('shs11_memory')))
        self.assertIn(SHS11_REFLEX, host_calls(compiled('shs11_reflex')))

    def test_each_game_asks_its_own_question_and_a_game_without_it_is_refused(self):
        # An SHSHD Runtime with the X360 games answers 201 but would stop at '11's services (219, 220) or the catch game's
        # (221): each asks its own (203, 204), as the translations do (owner, 2026-11-17).
        from exp_runtime.creator.compiler import MINIGAME_QUERIES
        self.assertEqual(MINIGAME_QUERIES, {'': 201, 'x360_battle': 205, 'shs11': 203, 'brew_catch': 204, 'claire_round': 207,
                                            'claire2_round': 208, 'addon_round': 209,
                                            'cast_couples': 210, 'date_salvage': 211,     # (HSS's switches: not mini-games)
                                            'hss_bubbles': 212})
        program = compiled('shs11_memory')
        calls = [k for k, i in enumerate(program.instructions) if i.opcode == 0x1f and i.operand >> 8 == 70]
        self.assertEqual([program.instructions[k - 1].operand for k in calls], [203])
        wrong = project('shs11_reflex')
        wrong.nodes[0].params['for'] = ''                                   # the X360 games' question
        with self.assertRaisesRegex(ProjectError, r"Real minigames\? node asking about SHS '11's games"):
            compile_project(wrong)
        bare = project('shs11_memory')
        bare.start, bare.nodes = 'a', bare.nodes[1:]                        # no question at all
        with self.assertRaisesRegex(ProjectError, 'Real minigames'):
            compile_project(bare)

    def test_memory_needs_no_add_on_and_reflex_does(self):
        # Memory without '11's add-on is drawn from SHS HD's art, as Memory in a grid's place is; Reflex's icons are the
        # add-on's (owner, 2026-11-17).
        memory, reflex = project('shs11_memory'), project('shs11_reflex')
        memory.addons = reflex.addons = []
        compile_project(memory)
        with self.assertRaisesRegex(ProjectError, 'shs11 add-on'):
            compile_project(reflex)

    def test_reflex_with_the_authors_own_icons_needs_no_add_on(self):
        # Decision A's second half (owner, 2026-11-17): right, wrong and skull from the project's own pictures.
        from io import BytesIO
        from PIL import Image
        from exp_runtime.creator.addons import node_addon, require_node_addon
        from types import SimpleNamespace
        reflex = project('shs11_reflex')
        reflex.addons = []
        data = BytesIO(); Image.new('RGB', (8, 8)).save(data, format='PNG')
        ids = [reflex.add_image(name, data.getvalue()).id for name in ('Right', 'Wrong', 'Skull')]
        params = deepcopy(DEFAULTS['shs11_reflex'])
        for r in params['rounds']:
            r.update(right=ids[0], wrong=ids[1], skull=ids[2])
        reflex.nodes[1].params = params
        self.assertIsNone(node_addon(reflex, 'shs11_reflex'))
        compile_project(reflex)                                         # no add-on asked for
        require_node_addon(reflex, SimpleNamespace(addon=lambda addon_id: None), 'shs11_reflex')
        self.assertEqual(reflex.addons, [])
        params['rounds'][0]['skull'] = 8                                # one of '11's own again: its add-on is needed
        with self.assertRaisesRegex(ProjectError, 'shs11 add-on'):
            compile_project(reflex)
        reflex.addons = [dict(id='shs11', revision=2)]
        for bad in (14, 26999):                                         # not a sheet icon; not one of the project's pictures
            params['rounds'][0]['skull'] = bad
            with self.assertRaisesRegex(ProjectError, "sheet"):
                compile_project(reflex)

    def test_memory_takes_the_add_on_when_the_library_has_it_and_keeps_it(self):
        from types import SimpleNamespace
        from exp_runtime.creator.addons import drop_unused_addons, require_node_addon
        with_it = SimpleNamespace(addon=lambda addon_id: ({'addon': addon_id, 'revision': 3}, None))
        without = SimpleNamespace(addon=lambda addon_id: None)
        memory = project('shs11_memory')
        memory.addons = []
        require_node_addon(memory, without, 'shs11_memory')               # none in the library: none needed
        self.assertEqual(memory.addons, [])
        require_node_addon(memory, with_it, 'shs11_memory')               # there: '11's own look
        self.assertEqual([entry['id'] for entry in memory.addons], ['shs11'])
        drop_unused_addons(memory)                                        # kept while Memory plays from it
        self.assertEqual([entry['id'] for entry in memory.addons], ['shs11'])
        memory.nodes = [node for node in memory.nodes if node.kind != 'shs11_memory']
        drop_unused_addons(memory)
        self.assertEqual(memory.addons, [])

    def test_a_word_must_fit_the_nine_tiles(self):
        for word in ('TOOLONGWORD', 'lower', 'TWO WORD', ''):
            params = deepcopy(DEFAULTS['shs11_memory'])
            params['rounds'][0]['word'] = word
            with self.assertRaises(ProjectError, msg=word):
                compiled('shs11_memory', params)

    def test_a_memory_round_needs_every_field(self):
        params = deepcopy(DEFAULTS['shs11_memory'])
        del params['rounds'][0]['bonus']
        with self.assertRaises(ProjectError):
            compiled('shs11_memory', params)

    def test_reflex_odds_are_out_of_100(self):
        params = deepcopy(DEFAULTS['shs11_reflex'])
        params['rounds'][0]['skulls'] = 60
        with self.assertRaises(ProjectError):
            compiled('shs11_reflex', params)

    def test_the_target_cannot_be_zero(self):
        for kind in ('shs11_memory', 'shs11_reflex'):
            params = deepcopy(DEFAULTS[kind])
            params['target'] = 0
            with self.assertRaises(ProjectError):
                compiled(kind, params)

    def test_cause_of_death_refuses_them(self):
        for kind in ('shs11_memory', 'shs11_reflex'):
            with self.assertRaises(ProjectError):
                compile_project(project(kind, game='cod'))

    def test_they_count_as_this_runtimes_mechanics(self):
        self.assertTrue(any('Memory' in name for name in mechanics(project('shs11_memory'))))
        self.assertTrue(any('Reflex' in name for name in mechanics(project('shs11_reflex'))))
        for service in (SHS11_MEMORY, SHS11_REFLEX):
            native = project('end')
            native.nodes.append(Node('n', 'native', params={'instructions': [[0x1a, 1], [0x1f, service << 8 | 5]]}))
            self.assertTrue(any("'11" in name for name in mechanics(native)), service)


class PlayedInTheEngine(unittest.TestCase):
    def session(self, kind, params=None):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from exp_runtime.runtime import Session
        exp = compile_project(project(kind, params))
        archive = ExpArchive(exp)
        resources = SimpleNamespace(library=SimpleNamespace(game_id='shs', directory=Path(tempfile.gettempdir())),
                                    record={'titles': ['T'] * 5, 'id': 'x'}, identity=dict(profile='test', episode_sha256='0' * 64),
                                    program=archive.programs().__getitem__, linked_program=lambda: None,
                                    exists=lambda key: key in archive.entries, read_asset=archive.read)
        session = Session(resources, ephemeral=True)
        session.advance()
        return session

    def test_memory_opens_with_the_authored_rounds(self):
        session = self.session('shs11_memory')
        self.assertEqual(session.pending.name, 'shs11_memory')
        game = session.engine.shs11_memory
        self.assertEqual((game.target, game.total_ms), (200, 60000))
        self.assertEqual(game.rounds[0], ['A word for a small, mischievous helper.', 'ELF', 20, 10, 200, 2000])
        self.assertEqual(session.pending.details['right_character'], -1)

    def test_reflex_opens_with_the_authored_rounds(self):
        session = self.session('shs11_reflex')
        self.assertEqual(session.pending.name, 'shs11_reflex')
        game = session.engine.shs11_reflex
        self.assertEqual(game.rounds[0], [5, 10, 20, 5, 13, 3, 8, 25, 40, 20, 15, 300, 2100])

    def test_its_result_reaches_the_variable(self):
        session = self.session('shs11_memory')
        session._complete_minigame(result=2)
        self.assertNotEqual(session.pending and session.pending.name, 'shs11_memory')


if __name__ == '__main__':
    unittest.main()
