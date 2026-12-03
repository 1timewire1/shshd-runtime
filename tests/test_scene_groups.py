"""tools/translate/scene_groups.py: a story too long for one native script cut into scene groups at its translator's
cut points, the fewest groups that fit (owner, 2026-12-02: Secret in the Shadows' long cases whole, then Choices)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))

import scene_groups  # noqa: E402
from exp_runtime.creator import Project, compile_project  # noqa: E402
from exp_runtime.creator.model import Node, ProjectError  # noqa: E402
from exp_runtime.exp import ExpArchive  # noqa: E402


def story(pieces, words=1):
    """A straight story of `pieces` parts, each a title card and `words` dialogue lines of 120 letters; the cut ids."""
    nodes, cuts = [], []
    for p in range(pieces):
        nodes.append(Node(f't{p}', 'title', text=f'Part {p + 1}', params={'subtitle': 'Case', 'background': -1, 'flag': 0}))
        cuts.append(f't{p}')
        for w in range(words):
            nodes.append(Node(f'd{p}_{w}', 'dialogue', text=f'{p} {w} ' + 'x' * 120))
    nodes.append(Node('end', 'end'))
    for a, b in zip(nodes, nodes[1:]):
        a.next = b.id
    return Project(title='Long', nodes=nodes, start=nodes[0].id), cuts


class SceneGroupTests(unittest.TestCase):
    def test_a_story_that_fits_stays_one_script(self):
        project, cuts = story(3)
        self.assertEqual(scene_groups.assign(project, cuts), 1)
        self.assertEqual({node.scene for node in project.nodes}, {25001})

    def test_pieces_are_packed_into_the_fewest_groups_that_fit(self):
        project, cuts = story(6)
        # (a script holds three pieces' worth: a group of more doesn't fit)
        def fits(p):
            counts = {}
            for node in p.nodes:
                counts[node.scene] = counts.get(node.scene, 0) + (node.kind == 'title')
            return max(counts.values()) <= 3
        self.assertEqual(scene_groups.assign(project, cuts, fits), 2)
        self.assertEqual([node.scene for node in project.nodes if node.kind == 'title'],
                         [25001, 25001, 25001, 25002, 25002, 25002])
        self.assertEqual(project.nodes[-1].scene, 25002)               # (the end goes with the last piece)

    def test_a_real_long_story_compiles_in_groups_and_each_script_fits(self):
        project, cuts = story(6, words=100)                            # (6 x 100 x 125 letters: past 0x7000 words)
        with self.assertRaises(ProjectError):
            compile_project(project)
        groups = scene_groups.assign(project, cuts)
        self.assertGreater(groups, 1)
        archive = ExpArchive(compile_project(project))
        scripts = [ident for ident in archive.entries if 25001 <= ident < 25001 + 999]
        self.assertEqual(len(scripts), groups + 1)                     # (25001 boots, 25002 on are the groups)

    def test_choice_hints_read_outcomes_past_a_scene_switch(self):
        # (the answers' effects in the next scene group: the preview follows the switch as play does, so the hints are
        # those of the same story in one script)
        from exp_runtime.creator import Choice
        from test_choice_hints_wider import kinds, session_for
        looks, stress = 32001, 32003

        def project(split):
            def score(node_id, key, value):
                return Node(node_id, 'score', params=dict(owner=0, key=key, operation='add', value=value,
                                                          notification='', result='r'), next='end')
            nodes = [Node('ask', 'choice', text='?', options=[Choice('One', 'a'), Choice('Two', 'b')]),
                     score('a', looks, 2), score('b', stress, 2), Node('end', 'end')]
            if split:
                for node in nodes[1:]:
                    node.scene = 25002
            return Project(title='Stats', start='ask', pack_id=31700, nodes=nodes)
        self.assertEqual(kinds(session_for(project(False))), ['gain', 'loss'])
        self.assertEqual(kinds(session_for(project(True))), ['gain', 'loss'])

    def test_a_piece_too_long_alone_is_named_as_an_error(self):
        project, cuts = story(2)
        with self.assertRaisesRegex(ProjectError, 'too long for one script even alone'):
            scene_groups.assign(project, cuts, fits=lambda p: False)


if __name__ == '__main__':
    unittest.main()
