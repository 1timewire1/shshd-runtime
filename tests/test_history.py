"""G1 (owner, 2026-11-29): the History page: the story's last lines and the answers picked, kept in the save."""
import os
import tempfile
import unittest
from unittest import mock

from test_choice_hints import choice_session
from test_runtime import answer_screen, host_call
import test_skip_ahead


def played(directory):
    from exp_runtime.runtime import Session
    session = Session(test_skip_ahead.ReadLinesOnly.story(directory), ephemeral=True)
    session.advance()
    texts = []
    while session.pending is not None and session.pending.name == 'dialogue':
        texts.append(session.pending.details['text'])
        answer_screen(session)
    return session, texts


class HistoryInTheSession(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

    def test_each_line_shown_goes_on_it_in_order(self):
        session, texts = played(self.temporary.name)
        self.assertEqual(len(texts), 5)
        self.assertEqual([text for kind, _, text in session.history if kind == 'line'], texts)

    def test_it_keeps_only_the_last_entries(self):
        with mock.patch('exp_runtime.runtime.HISTORY_SIZE', 3):
            session, texts = played(self.temporary.name)
        self.assertEqual([text for _, _, text in session.history], texts[-3:])

    def test_lines_a_skip_passes_go_on_it_but_are_not_read(self):
        # (owner, 2026-11-30: History tells the whole story so far; Read Lines Only still treats them as unread)
        from exp_runtime.runtime import Session
        from exp_runtime.skip_ahead import skip_ahead
        _, texts = played(tempfile.mkdtemp(dir=self.temporary.name))
        session = Session(test_skip_ahead.ReadLinesOnly.story(tempfile.mkdtemp(dir=self.temporary.name)), ephemeral=True)
        session.read_lines = read = set()
        session.advance()
        self.assertTrue(skip_ahead(session))
        self.assertEqual([text for _, _, text in session.history], texts)
        self.assertEqual(len(read), 2)                      # (where it started and where it stopped)

    def test_the_answer_picked_follows_the_lines(self):
        session = choice_session(lambda refs: host_call(13, refs[3], 0))
        self.assertEqual(session.pending.name, 'choice')
        session.tick(250)                                   # (its rows come in before they take a tap)
        session.answer(1)
        self.assertEqual([entry[:3] for entry in session.history[-2:]], [['line', '', 'Question'], ['answer', '', 'Right']])
        self.assertEqual(session.history[-1][3][1], 'choice')            # (its choice's point: Rewind, test_rewind.py)

    def test_the_save_keeps_it_and_an_older_save_starts_empty(self):
        from exp_runtime.runtime import Session
        session, _ = played(self.temporary.name)
        state = session.snapshot()
        self.assertEqual(state['version'], 53)
        self.assertEqual(state['history'], session.history)
        restored = Session.from_snapshot(test_skip_ahead.ReadLinesOnly.story(self.temporary.name), state)
        self.assertEqual(restored.history, session.history)
        older = dict(state, version=50)
        del older['history']
        self.assertEqual(Session.from_snapshot(test_skip_ahead.ReadLinesOnly.story(self.temporary.name), older).history, [])

    def test_a_save_with_a_bad_history_is_refused(self):
        from exp_runtime.runtime import SaveError, Session
        session, _ = played(self.temporary.name)
        state = dict(session.snapshot(), history=[['line', 'only two']])
        with self.assertRaises(SaveError):
            Session.from_snapshot(test_skip_ahead.ReadLinesOnly.story(self.temporary.name), state)


class HistoryInThePlayer(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.pygame = pygame
        self.addCleanup(pygame.quit)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        from exp_runtime.desktop import Desktop
        from exp_runtime.runtime import Session
        session = Session(test_skip_ahead.ReadLinesOnly.story(self.temporary.name), ephemeral=True)
        session.advance()
        self.ui = Desktop(session, audio=False)

    def test_the_text_names_each_speaker_and_answer(self):
        from exp_runtime.desktop import history_text
        text = history_text([['line', 'Zoe', 'Hi.'], ['line', '', 'The bell rings.'], ['answer', '', 'Wave']])
        self.assertEqual(text, 'Zoe: Hi.\n\nThe bell rings.\n\nYou chose: "Wave"')

    def test_a_long_page_is_wrapped_once_while_it_is_open(self):
        # (V120_PLAN.md H1, owner 2026-12-01: a long History crawled, its text re-wrapped every frame)
        from exp_runtime.desktop import history_text
        font = self.pygame.font.Font(None, 30)
        body = history_text([['line', 'Zoe', 'One two three four five six seven eight nine ten. ' * 3]] * 20)
        menu = self.ui.pause_hd
        lines = menu.page_lines(body, 300, font)
        self.assertIs(menu.page_lines(body, 300, font), lines)             # (kept: the same lines, not wrapped again)
        texts = [' '.join(''.join(t for t, _ in word) for word in line) for line in lines]
        self.assertTrue(all(font.size(text)[0] / 2 <= 300 or ' ' not in text for text in texts))
        self.assertEqual(' '.join(t for t in texts if t).split(), body.split())    # (every word, in order)
        self.assertIsNot(menu.page_lines(body, 200, font), lines)          # (another width: wrapped anew)

    def test_the_pause_menu_offers_it_once_there_is_something_on_it(self):
        self.ui.session.history = []
        self.assertNotIn('history_row', self.ui._pause_settings())
        self.ui.session.history = [['line', '', 'One']]
        self.assertTrue(self.ui._pause_settings()['history_row'])

    def test_the_key_opens_the_page_at_its_end(self):
        self.ui.pause_hd.available = lambda: True           # (the fixture has no HD art; the page isn't drawn here)
        self.ui.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=self.pygame.K_h, mod=0, unicode='h'))
        self.assertTrue(self.ui.menu_open)
        self.assertEqual(self.ui.pause_hd.state.screen, 'story:history')
        title, body, parent = self.ui.pause_hd.text_pages['story:history']
        self.assertEqual((title, parent), ('History', 'pause'))
        self.assertIn(self.ui.session.history[-1][2], body)
        self.assertGreater(self.ui.pause_hd.state.scroll, 1000)


if __name__ == '__main__':
    unittest.main()
