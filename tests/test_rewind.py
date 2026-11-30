"""Rewind from History (owner, 2026-11-29): a "You chose" entry on the History page goes back to its choice, through the
Undo save taken there (Allow Undo on), asked first; the saves after it go, as Undo's do."""
import os
import tempfile
import unittest
from pathlib import Path

from exp_runtime.runtime import SaveError, Session
from exp_runtime.undo import UndoChain, directory
from test_runtime import Resources, answer_screen
from test_undo import two_choices


def to_choice(session):
    while session.pending is not None and session.pending.name != 'choice' and not session.episode_ended:
        answer_screen(session)


class RewindInTheEngine(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.chain = UndoChain(Path(self.temporary.name) / 'saves' / 'x.shs-undo')
        self.session = Session(Resources(two_choices()))
        self.session.advance()

    def play_both(self):
        """Both forks answered (0, then 1), each saved as it came up."""
        self.chain.record(self.session)
        answer_screen(self.session, 0)
        to_choice(self.session)
        self.chain.record(self.session)
        answer_screen(self.session, 1)
        return [entry for entry in self.session.history if entry[0] == 'answer']

    def test_an_answer_keeps_its_choices_point(self):
        answers = self.play_both()
        self.assertEqual([entry[2] for entry in answers], ['Left', 'Right'])
        self.assertEqual(sorted(map(tuple, self.chain.points().values())), sorted(tuple(entry[3]) for entry in answers))

    def test_rewind_goes_back_to_the_first_fork_and_drops_the_saves_after(self):
        first, _ = self.play_both()
        back = self.chain.rewind(self.session, first[3])
        self.assertEqual((back.pending.name, back.pending.details['text']), ('choice', 'A fork.'))
        self.assertEqual(self.chain.numbers(), [1])                     # it stays, as the chain's end
        self.assertEqual([entry[0] for entry in back.history if entry[0] == 'answer'], [])
        self.assertIsNone(self.chain.rewind(back, [1, 'choice', 0, 0]))  # (a point no save has)

    def test_saves_keep_the_point_and_refuse_a_bad_one(self):
        first, _ = self.play_both()
        state = self.session.snapshot()
        self.assertEqual(Session.from_snapshot(self.session.resources, state).history, self.session.history)
        for bad in (['answer', '', 'x', [1, 'choice', 2]], ['line', '', 'x', [1, 'choice', 2, 3]],
                    ['answer', '', 'x', [1, 2, 3, 4]]):
            with self.subTest(bad=bad), self.assertRaises(SaveError):
                Session.from_snapshot(self.session.resources, dict(state, history=[bad]))


class RewindInThePlayer(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        from exp_runtime.desktop import Desktop
        resources = Resources(two_choices())
        resources.library.directory = Path(self.temporary.name)
        resources.record = dict(resources.record, id='x')
        session = Session(resources)
        session.advance()
        self.ui = Desktop(session, audio=False)

    def test_only_answers_with_a_save_are_links_and_only_with_undo_on(self):
        from exp_runtime.desktop import history_text
        history = [['line', 'Zoe', 'Hi.'], ['answer', '', 'Wave', [25001, 'choice', 4, 9]],
                   ['answer', '', 'Run [fast]', [25001, 'choice', 8, 20]], ['answer', '', 'Old', ]]
        text = history_text(history, [[25001, 'choice', 8, 20]])
        self.assertIn('You chose: "Wave"', text)
        self.assertNotIn('[You chose: "Wave"]', text)
        self.assertIn('[You chose: "Run (fast)"](rewind:2)', text)
        self.assertEqual(self.ui._rewind_points(), ())                  # Allow Undo off: no links

    def test_the_link_asks_then_goes_back(self):
        self.ui.undo = True
        self.ui.tick(0)                                                 # the first fork comes up: kept
        answer_screen(self.ui.session, 0)
        to_choice(self.ui.session)
        self.ui.tick(0)                                                 # the second: kept
        answer_screen(self.ui.session, 1)
        index = max(i for i, entry in enumerate(self.ui.session.history) if entry[0] == 'answer' and entry[2] == 'Left')
        self.assertEqual(len(self.ui._rewind_points()), 2)
        asked = []
        self.ui._ask = lambda menu, title, message, verb, action: asked.append((title, verb, action))
        self.ui.command(('pause_link', f'rewind:{index}'))
        self.assertEqual([(title, verb) for title, verb, _ in asked], [('Go Back to This Choice?', 'Go Back')])
        asked[0][2]()                                                   # Go Back
        self.assertEqual((self.ui.session.pending.name, self.ui.session.pending.details['text']), ('choice', 'A fork.'))
        self.assertEqual(UndoChain(directory(self.temporary.name, 'x')).numbers(), [1])
        self.assertEqual(self.ui.fade['phase'], 'in')


if __name__ == '__main__':
    unittest.main()
