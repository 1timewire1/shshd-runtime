"""Show Picked Choices (owner, 2026-11-29): a tick on a story choice's answers picked before, in any playthrough (this
one too). The answers picked are kept in the read-lines record (F4), so it is backed up, synced and cleared with it."""
import os
import unittest

from exp_runtime.runtime import Session
from test_choice import timed_resources
from test_choice_hints import choice_session
from test_runtime import answer_screen, host_call


def story():
    return choice_session(lambda refs: host_call(13, refs[3], 0))


class PickedInTheSession(unittest.TestCase):
    def pick(self, record, index):
        session = story()
        session.read_lines = record
        self.assertEqual(session.pending.name, 'choice')
        marks = session.picked_marks()
        session.tick(250)
        session.answer(index)
        return marks

    def test_an_answer_picked_is_marked_the_next_time(self):
        record = set()
        self.assertEqual(self.pick(record, 1), {})
        self.assertEqual(self.pick(record, 0), {1: 'picked'})
        self.assertEqual(self.pick(record, 1), {0: 'picked', 1: 'picked'})

    def test_its_keys_are_apart_from_the_lines(self):
        record = set()
        self.pick(record, 1)
        session = story()
        line_keys = set()
        session.read_lines = line_keys
        session.tick(250)
        session.answer(0)
        for _ in range(20):
            if session.pending is None or session.pending.name != 'dialogue':
                break
            line_keys.add(session.line_key(session.pending))
            answer_screen(session)
        self.assertFalse(record & {key for key in line_keys if key not in record})

    def test_without_a_record_or_in_a_skip_nothing_is_kept(self):
        session = story()
        session.tick(250)
        session.answer(1)                                  # (no record: a copy that isn't the player's)
        self.assertEqual(session.picked_marks(), {})
        record = set()
        session = story()
        session.read_lines, session.noting_lines = record, False
        session.tick(250)
        session.answer(1)
        self.assertEqual(record, set())

    def test_every_choice_keeps_its_answers_timed_ones_too(self):
        # (owner, 2026-11-29: quizzes too; nothing in the scripts tells one from a story choice)
        for default in (1000, -1, 1):
            with self.subTest(default=default):
                session = Session(timed_resources(1, default=default))
                session.read_lines = record = set()
                session.advance()
                session.tick(250)
                session.answer(0)
                self.assertEqual(len(record), 1)


class PickedInThePlayer(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)

    def test_the_switch_puts_the_ticks_on_the_choice(self):
        from exp_runtime.desktop import Desktop
        record = set()
        first = story()
        first.read_lines = record
        first.tick(250)
        first.answer(1)
        session = story()
        ui = Desktop(session, audio=False)
        ui.use_read_lines(record)
        self.assertFalse(ui.show_picked_choices)
        self.assertIsNone(ui.choice_renderer.row_marks(session))
        ui.show_picked_choices = True
        self.assertEqual(ui.choice_renderer.row_marks(session), {1: 'picked'})
        self.assertTrue(ui._pause_settings()['show_picked_choices'])
        ui.command(('pause_toggle', 'show_picked_choices'))
        self.assertFalse(ui.show_picked_choices)

    def test_the_menu_keeps_the_switch(self):
        from exp_runtime.menu import SHARED_PREFERENCES
        self.assertIs(SHARED_PREFERENCES['show_picked_choices'], bool)


if __name__ == '__main__':
    unittest.main()
