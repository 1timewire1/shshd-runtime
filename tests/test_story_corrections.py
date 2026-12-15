"""Story Corrections (story_corrections.py): the shipped data's shape, and fixes applied per episode."""
import json
import unittest
from types import SimpleNamespace

from exp_runtime import story_corrections as corrections
from exp_runtime import story_corrections_data
from exp_runtime.story_corrections import apply_edits, correct, digest, table

LINE = 'Hey, here\'s a thought. Mrs. Lee is holding an `academic challenge`... Right here.'


def data(*rows, episodes=(('shs', 'one.exp'), ('shs', 'two.exp'), ('cod', 'one.exp'))):
    return SimpleNamespace(EPISODES=episodes, LINES=json.dumps([list(row) for row in rows]))


class EditsTest(unittest.TestCase):
    def test_edits_rebuild_the_fixed_line(self):
        edits = ((24, 25, ''), (70, 71, "r"))
        self.assertEqual(apply_edits(LINE, edits),
                         "Hey, here's a thought. Ms. Lee is holding an `academic challenge`... right here.")
        self.assertEqual(apply_edits(LINE, ()), LINE)

    def test_a_line_is_fixed_only_in_its_episodes(self):
        rows = data(['shs', digest(LINE), [[24, 25, '']], [0]])
        one, two = table('shs', 'one.exp', rows), table('shs', 'two.exp', rows)
        self.assertIn("Ms. Lee", correct(one, LINE))
        self.assertEqual(correct(two, LINE), LINE)                      # (not listed for it)
        self.assertEqual(correct(table('cod', 'one.exp', rows), LINE), LINE)    # (another game's same name)
        self.assertEqual(correct(table('shs', 'unknown.exp', rows), LINE), LINE)
        self.assertEqual(correct(one, LINE + ' '), LINE + ' ')          # (the exact text only)
        self.assertEqual(correct(one, ''), '')


class ShippedDataTest(unittest.TestCase):
    def test_every_fix_is_well_formed(self):
        episodes = story_corrections_data.EPISODES
        self.assertTrue(all(game in ('shs', 'cod') and name.endswith('.exp') for game, name in episodes))
        self.assertEqual(len(set(episodes)), len(episodes))
        rows = json.loads(story_corrections_data.LINES)
        self.assertGreater(len(rows), 19000)
        seen = set()
        for game, line, edits, indexes in rows:
            self.assertIn(game, ('shs', 'cod'))
            self.assertRegex(line, r'^[0-9a-f]{16}$')
            self.assertNotIn((game, line), seen)
            seen.add((game, line))
            self.assertTrue(edits and indexes)
            at = 0
            for start, end, replacement in edits:
                self.assertTrue(at <= start <= end, (line, edits))
                self.assertIsInstance(replacement, str)
                self.assertTrue(start < end or replacement, (line, edits))
                at = end
            self.assertTrue(all(0 <= index < len(episodes) and episodes[index][0] == game for index in indexes))

    def test_the_tables_hold_no_story_text(self):
        """Only digests and the corrected pieces (no piece longer than a short phrase)."""
        rows = json.loads(story_corrections_data.LINES)
        self.assertLess(max(len(replacement) for *_, edits, _ in rows for _, _, replacement in edits), 60)

    def test_an_episodes_table_is_kept(self):
        corrections._tables.pop(('shs', 'none.exp'), None)
        self.assertEqual(table('shs', 'none.exp'), {})
        self.assertIs(table('shs', 'none.exp'), table('shs', 'none.exp'))


if __name__ == '__main__':
    unittest.main()
