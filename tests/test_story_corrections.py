"""Story Corrections (story_corrections.py): the shipped data's shape, and fixes applied per episode."""
import json
import unittest
from types import SimpleNamespace

from exp_runtime import story_corrections as corrections
from exp_runtime import story_corrections_data
from exp_runtime.engine import EngineState
from exp_runtime.runtime import Session
from exp_runtime.story_corrections import apply_edits, correct, digest, table
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program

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


SLIP, FIXED = 'Wait... Right here, Mrs. Lee.', 'Wait... right here, Ms. Lee.'
EDITS = ((8, 9, 'r'), (21, 22, ''))
THOUGHT = '(I shoud go.)'


def session(*lines, episode='authored.exp', on=True):
    """Dialogue lines in order in an episode whose table fixes SLIP and THOUGHT."""
    corrections._tables[('shs', 'authored.exp')] = {digest(SLIP): EDITS, digest(THOUGHT): ((7, 7, 'l'),)}
    words, refs = text_words(*lines)
    calls = [call for ref in refs for call in host_call(13, ref, 0)]
    resources = Resources(program(*calls, 0x33, words=words))
    resources.record['name'] = episode
    played = Session(resources)
    played.story_corrections = on
    return played


def shown(played, switch_after=None):
    seen = []
    while True:
        action = played.advance()
        if action.name == 'finished':
            return seen
        seen.append(action.details['text'])
        if switch_after is not None and len(seen) == switch_after:
            played.story_corrections = not played.story_corrections
        answer_screen(played)


class ShownTest(unittest.TestCase):
    def tearDown(self):
        corrections._tables.pop(('shs', 'authored.exp'), None)

    def test_the_edits_make_the_fixed_line(self):
        self.assertEqual(apply_edits(SLIP, EDITS), FIXED)

    def test_a_listed_line_shows_fixed_and_the_switch_shows_it_as_written(self):
        self.assertEqual(shown(session('Hello.', SLIP)), ['Hello.', FIXED])
        self.assertEqual(shown(session('Hello.', SLIP, on=False)), ['Hello.', SLIP])
        self.assertEqual(shown(session(SLIP, episode='other.exp')), [SLIP])     # (another episode: no table)

    def test_the_switch_takes_effect_from_the_next_line(self):
        self.assertEqual(shown(session(SLIP, SLIP), switch_after=1), [FIXED, SLIP])
        self.assertEqual(shown(session(SLIP, SLIP, on=False), switch_after=1), [SLIP, FIXED])

    def test_the_script_and_the_records_keep_the_native_text(self):
        played = session(SLIP)
        action = played.advance()
        self.assertEqual(action.details['raw_text'], SLIP)
        self.assertEqual(played.engine.substitute(SLIP, display=False), SLIP)

    def test_a_save_shown_either_way_matches(self):
        for on in (True, False):
            played = session(SLIP, on=on)
            self.assertLessEqual({SLIP, FIXED}, played.engine.shown_forms(SLIP))

    def test_a_thought_and_choices_are_fixed_as_their_script_text(self):
        engine = EngineState()
        engine.correction_table = {digest(THOUGHT): ((7, 7, 'l'),), digest('Yes|No way|Mabye'): ((13, 15, 'yb'),)}
        self.assertEqual(engine.present_dialogue(-1, 0, 'I shoud go.', -2)['text'], '(I should go.)')
        self.assertEqual(engine.substitute('Yes|No way|Mabye').split('|'), ['Yes', 'No way', 'Maybe'])
        engine.corrections_on = False
        self.assertEqual(engine.substitute('Yes|No way|Mabye'), 'Yes|No way|Mabye')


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
