"""The best-score trophy's and the bonus setting's exported lists (score_lines_data.py, tools/export_score_lines.py)."""
import re
import unittest

from exp_runtime import score_lines_data as data

DIGEST = re.compile('[0-9a-f]{16}')


class ListTests(unittest.TestCase):
    def test_every_trophy_entry_is_an_episode_file_with_digests_only(self):
        self.assertGreater(len(data.TROPHY), 350)
        for name, digests in data.TROPHY.items():
            self.assertTrue(name.endswith('.exp'), name)
            self.assertIsInstance(digests, frozenset)
            self.assertTrue(digests and all(DIGEST.fullmatch(d) for d in digests), name)

    def test_a_bundles_chapters_are_scripts_with_trophy_lines(self):
        for name, scripts in data.CHAPTERS.items():
            self.assertIn(name, data.TROPHY)
            self.assertGreater(len(scripts), 0)
            self.assertTrue(all(isinstance(s, int) and 25000 <= s < 26000 for s in scripts), name)
            self.assertEqual(list(scripts), sorted(set(scripts)))

    def test_a_gate_is_a_script_a_jump_its_test_and_its_side(self):
        self.assertGreater(len(data.GATES), 300)
        sides = set()
        for name, gates in data.GATES.items():
            for script, jump, test, on_true in gates:
                self.assertIsInstance(script, int)
                self.assertIsInstance(jump, int)
                self.assertTrue(test and test.split()[-1] in ('==', '!=', '>=', '>', '<=', '<', '&&', '||'), (name, test))
                sides.add(on_true)
        self.assertEqual(sides, {True, False})          # (64: The Kim-Provised First Date's bonus is on its false side)

    def test_verdicts_skip_or_keep_from_a_character_only_where_a_gate_is(self):
        for name, lines in data.VERDICTS.items():
            self.assertIn(name, data.GATES)
            for key, start in lines.items():
                self.assertTrue(DIGEST.fullmatch(key))
                self.assertTrue(start == -1 or start > 0, (name, key, start))


if __name__ == '__main__':
    unittest.main()
