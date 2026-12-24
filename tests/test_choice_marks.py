"""ROADMAP 3.77 (reference/ORIGINAL_MARKS_PLAN.md): authored answer marks for the original SHS and Cause of Death episodes,
found by the script place asking the question and each answer's words (choice_marks.py, choice_marks_data.py)."""
import json
import re
import unittest
from types import SimpleNamespace
from unittest import mock

from exp_runtime import choice_marks
from exp_runtime.choice_marks import digest, marks

from test_choice_hints_wider import Choice, Node, Project, kinds, session_for, to_choice


def data(*rows):
    return SimpleNamespace(MARKS=json.dumps([list(row) for row in rows]))


class ChoiceMarksTests(unittest.TestCase):
    def test_an_answer_is_keyed_by_its_words_folded(self):
        self.assertEqual(digest('Keep it `together!`'), digest('keep it  together!'))
        self.assertEqual(digest("I can\x19t"), digest("I can't"))
        self.assertNotEqual(digest('Run!'), digest('Trip!'))

    def test_marks_follow_each_answers_words_at_the_place(self):
        table = data(['shs', 'Volume_3.exp', 0, 25009, 2017, [[digest('Stop!'), 'r'], [digest('Step!'), 'w']]],
                     ['shs', 'Volume_3.exp', 1, 25009, 2017, [[digest('Stop!'), 'w']]])
        record = {'name': 'Volume_3.exp', 'variant': 'standard'}
        # (a timed prompt shuffles its answers; duplicates share a mark)
        self.assertEqual(marks('shs', record, 25009, 2017, ['Step!', 'Stop!', 'Step!'], data=table), {0: 'wrong', 1: 'right', 2: 'wrong'})
        self.assertEqual(marks('shs', record, 25009, 2017, ['Stop!', 'Step!', 'Step!'], data=table), {0: 'right', 1: 'wrong', 2: 'wrong'})
        # an answer it doesn't name, another place, another game, the HD copy: as the data says
        self.assertEqual(marks('shs', record, 25009, 2017, ['Stop!', 'History.'], data=table), {0: 'right'})
        self.assertEqual(marks('shs', record, 25009, 2018, ['Stop!'], data=table), {})
        self.assertEqual(marks('cod', record, 25009, 2017, ['Stop!'], data=table), {})
        self.assertEqual(marks('shs', dict(record, variant='hd'), 25009, 2017, ['Stop!'], data=table), {0: 'wrong'})
        self.assertEqual(marks('shs', None, 25009, 2017, ['Stop!'], data=table), {})

    def test_a_split_episode_takes_its_packs_marks(self):
        table = data(['shs', 'Set_10.exp', 0, 25015, 2163, [[digest('Shoot!'), 'b']]])
        split = {'name': 'Set_10_03.exp', 'split': {'name': 'Set_10.exp'}}
        self.assertEqual(marks('shs', split, 25015, 2163, ['Slip!', 'Shoot!'], data=table), {1: 'better'})

    def test_the_scripts_own_words_match_with_corrections_or_a_language(self):
        table = data(['shs', 'A.exp', 0, 25001, 10, [[digest('Three hot girls.'), 'r'], [digest('Three hots girls.'), 'r'],
                                                     [digest('A kitten.'), 'w']]])
        record = {'name': 'A.exp'}
        # shown corrected, shown as the script has it (corrections off), shown in Italian (the script's words key it)
        for shown, native in ((['Three hot girls.', 'A kitten.'], None), (['Three hots girls.', 'A kitten.'], None),
                              (['Tre ragazze.', 'Un gattino.'], ['Three hots girls.', 'A kitten.'])):
            with self.subTest(shown=shown):
                self.assertEqual(marks('shs', record, 25001, 10, shown, native, data=table), {0: 'right', 1: 'wrong'})

    def test_the_shipped_data_is_digests_only(self):
        from exp_runtime import choice_marks_data
        rows = json.loads(choice_marks_data.MARKS)
        self.assertGreater(len(rows), 700)
        for game, episode, hd, script, pc, answers in rows:
            self.assertIn(game, ('shs', 'cod'))
            self.assertTrue(episode.endswith('.exp') and hd in (0, 1) and script >= 25000 and pc >= 0)
            for answer, mark in answers:
                self.assertRegex(answer, r'^[0-9a-f]{16}$')
                self.assertIn(mark, choice_marks.KINDS)
        self.assertFalse(re.search(r'[A-Za-z]{3,} [A-Za-z]{3,}', choice_marks_data.MARKS))   # (no words, only digests)

    def test_choice_hints_show_them_over_the_preview(self):
        session = session_for(Project(title='Marks', start='ask', nodes=[
            Node('ask', 'choice', text='Which?', options=[Choice('Play it humble.', 'end'), Choice('Heck yes!', 'end'),
                                                          Choice('Shrug', 'end')]),
            Node('end', 'end')]))
        to_choice(session)
        session.resources.record['name'] = 'Test.exp'
        place = (session.scene, session.pending.request.pc)
        table = {('shs', 'Test.exp', False) + place: {digest('Heck yes!'): 'right', digest('Shrug'): 'worse'}}
        with mock.patch.object(choice_marks, 'table', lambda data=None: table):
            self.assertEqual(kinds(session)[1:], ['gain', 'loss'])
        moved = {('shs', 'Test.exp', False, place[0], place[1] + 1): table[('shs', 'Test.exp', False) + place]}
        with mock.patch.object(choice_marks, 'table', lambda data=None: moved):
            self.assertNotIn('gain', kinds(session)[1:2])

    def test_a_no_colour_mark_clears_the_preview_and_an_add_ons_marks(self):
        # ROADMAP 5.16 (Spud the Stud's activities): the right answer depends on what was picked before
        session = session_for(Project(title='Marks', start='ask', nodes=[
            Node('ask', 'choice', text='Which?', options=[Choice('Looks.', 'end'), Choice('Game.', 'end')]),
            Node('end', 'end')]))
        to_choice(session)
        session.resources.record.update(name='Test.exp', episode_id=18)
        key = ('shs', 'Test.exp', False, session.scene, session.pending.request.pc)
        addon = {18: ({'options': ['Looks.', 'Game.'], 'marks': {'0': 'wrong', '1': 'right'}},)}
        with mock.patch('exp_runtime.content.pack_setting',
                        lambda resources, name, default=None: addon if name == 'TRANSLATED_CHOICE_MARKS' else default):
            with mock.patch.object(choice_marks, 'table', lambda data=None: {}):
                self.assertEqual(kinds(session), ['loss', 'gain'])
            none = {key: {digest('Looks.'): 'none', digest('Game.'): 'none'}}
            with mock.patch.object(choice_marks, 'table', lambda data=None: none):
                self.assertEqual(kinds(session), ['unknown', 'unknown'])

    def test_spuds_activities_are_unmarked_in_both_versions(self):
        table = choice_marks.table()
        for episode, hd, places in (('14_Spud_The_Stud.exp', True, ((25001, 384), (25005, 18))),
                                    ('NR_18_17__Spud_the_Stud.exp', False, ((25001, 1223), (25005, 366)))):
            for place in places:
                self.assertEqual(set(table[('shs', episode, hd) + place].values()), {'none'})


if __name__ == '__main__':
    unittest.main()
