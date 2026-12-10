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


class UnseenCounts(unittest.TestCase):
    """Show Unseen Counts (ROADMAP 3.65 (2), owner 2026-12-09): under a picked answer's tick, the lines past it, to the
    next decision, not yet read."""

    def played(self, record, index):
        session = story()
        session.read_lines = record
        session.tick(250)
        session.answer(index)
        for _ in range(20):
            if session.pending is None or session.pending.name != 'dialogue':
                break
            answer_screen(session)

    def test_a_picked_answer_counts_the_lines_past_it_not_yet_read(self):
        from exp_runtime.unread import Unseen, unseen_for_choice
        session = story()
        record = {session.option_key(session.pending, 0)}   # (picked, its Reply line never read: a skip passed it)
        session.read_lines = record
        self.assertEqual(unseen_for_choice(session), {0: Unseen(1, True)})
        self.played(record, 0)                              # its line read
        self.played(record, 1)                              # the other answer: nothing past it
        session = story()
        session.read_lines = record
        self.assertEqual(unseen_for_choice(session), {0: Unseen(0, True), 1: Unseen(0, True)})

    def test_the_count_leaves_the_session_and_its_record_alone(self):
        from exp_runtime.unread import unseen_for_choice
        record = set()
        self.played(record, 1)
        session = story()
        session.read_lines = record
        before = set(record), session.vm.steps_executed, session.pending
        unseen_for_choice(session)
        self.assertEqual((set(record), session.vm.steps_executed, session.pending), before)
        self.assertIs(session.read_lines, record)

    def test_a_stretch_cut_by_its_budget_says_so(self):
        from exp_runtime.unread import unseen_past
        record = set()
        self.played(record, 1)
        session = story()
        found = unseen_past(session, [0], frozenset(record), max_panels=0)
        self.assertFalse(found[0].whole)
        self.assertEqual(found[0].count, 1)

    def test_the_switch_ticks_the_picked_answers_and_counts_them(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        from exp_runtime import desktop_choice
        from exp_runtime.desktop import Desktop
        from exp_runtime.unread import Unseen
        session = story()
        record = {session.option_key(session.pending, 0)}
        ui = Desktop(session, audio=False)
        ui.use_read_lines(record)
        ui.show_unseen_counts = True                        # (Show Picked Choices off: the counts bring their ticks)
        self.assertEqual(ui.choice_renderer.row_marks(session), {0: 'picked'})
        self.assertTrue(ui._pause_settings()['show_unseen_counts'])
        held = desktop_choice.BACKGROUND_HINTS
        desktop_choice.BACKGROUND_HINTS = False
        self.addCleanup(setattr, desktop_choice, 'BACKGROUND_HINTS', held)
        renderer = ui.choice_renderer
        renderer.cached_key, renderer.cached_details = 'page', {'marks': {0: 'picked'}}     # (as draw's page() leaves them)
        renderer._update_unseen(session)
        self.assertEqual(renderer.unseen, {0: Unseen(1, True)})
        self.assertEqual(renderer.unseen_key, renderer.cached_key)
        ui.command(('pause_toggle', 'show_unseen_counts'))
        self.assertFalse(ui.show_unseen_counts)

    def test_on_a_dark_row_the_tick_and_count_turn_light(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        from exp_runtime.desktop_choice import ChoiceRenderer
        renderer = ChoiceRenderer.__new__(ChoiceRenderer)
        renderer.canvas = pygame.Surface((40, 40))
        renderer.canvas.fill((80, 40, 40))                  # (the Claire Hart skins' rows)
        self.assertEqual(renderer.mark_colours(20, 20), (ChoiceRenderer.PICKED_TICK_DARK, ChoiceRenderer.PICKED_EDGE_DARK))
        renderer.canvas.fill((250, 250, 245))
        self.assertEqual(renderer.mark_colours(20, 20), (ChoiceRenderer.PICKED_TICK, (255, 255, 255)))

    def test_the_menu_and_extras_keep_the_switch(self):
        from exp_runtime.menu import SHARED_PREFERENCES
        from exp_runtime.desktop_pause_hd import EXTRAS_KEYS
        self.assertIs(SHARED_PREFERENCES['show_unseen_counts'], bool)
        self.assertEqual(EXTRAS_KEYS.index('show_unseen_counts'), EXTRAS_KEYS.index('show_picked_choices') + 1)


if __name__ == '__main__':
    unittest.main()
