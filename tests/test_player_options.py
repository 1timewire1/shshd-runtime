"""This player's options in HD's General page: Autoplay Dialogue and Disable Choice Timer, and the skip prompt over a
word quiz."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

from exp_runtime.runtime import Session
from test_choice import timed_resources
from test_runtime import Resources, branching_program, host_call, text_words
from test_vm import program


class ExpireChoiceTests(unittest.TestCase):
    def test_a_held_clock_waits_and_expire_runs_the_native_timeout(self):
        session = Session(timed_resources(1, timeout=2000, selection=1))
        session.advance()
        session.choice_timer = False
        session.tick(5000)
        self.assertEqual((session.pending.name, session.remaining_ms), ('choice', 2000))
        held = Session(timed_resources(1, timeout=2000, selection=1))
        held.advance()
        held.tick(2001)                                          # the clock running out by itself, for comparison
        session.expire_choice()
        self.assertEqual(session.pending.request.args, held.pending.request.args)
        self.assertFalse(session.choice_timer)                   # the hold stays as the host set it
        with self.assertRaises(ValueError):
            session.expire_choice()

    def test_an_untimed_choice_has_nothing_to_expire(self):
        session = Session(Resources(branching_program()))
        session.advance()
        with self.assertRaises(ValueError):
            session.expire_choice()


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class DesktopOptionTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop import Desktop
        self.Desktop = Desktop
        self.addCleanup(pygame.quit)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def ui(self, resources):
        resources.library.directory = self.directory
        return self.Desktop(Session(resources), audio=False)

    def test_disable_choice_timer_shows_an_untimed_choice_with_a_run_out_row(self):
        from exp_runtime.desktop import LET_TIME_RUN_OUT_LABEL
        ui = self.ui(timed_resources(1, timeout=2000, selection=1))
        ui.disable_choice_timer = True
        self.assertFalse(ui.session.choice_timer)
        source = ui._choice_source()
        self.assertIsNot(source, ui.session)
        self.assertIsNone(source.remaining_ms)
        self.assertEqual(source.pending.details['options'][-1], LET_TIME_RUN_OUT_LABEL)
        self.assertEqual(source.pending.details['timeout_ms'], 0)
        self.assertIs(ui._choice_source(), source)               # one stand-in per choice
        ui.tick(5000)
        self.assertEqual((ui.session.pending.name, ui.session.remaining_ms), ('choice', 2000))
        action = ui.session.pending
        self.assertTrue(ui._timeout_row(action, 3))
        self.assertFalse(ui._timeout_row(action, 2))
        ui._pick(action, 3)                                      # the last row: the time runs out
        self.assertIsNot(ui.session.pending, action)
        expected = Session(timed_resources(1, timeout=2000, selection=1))
        expected.advance(); expected.tick(2001)
        self.assertEqual(ui.session.pending.request.args, expected.pending.request.args)

    def test_disable_choice_timer_leaves_ordinary_picks_and_untimed_choices_alone(self):
        ui = self.ui(timed_resources(1, timeout=2000, selection=1))
        ui.disable_choice_timer = True
        action = ui.session.pending
        ui.session.tick(250)
        ui._pick(action, 0)
        expected = Session(timed_resources(1, timeout=2000, selection=1))
        expected.advance(); expected.tick(250); expected.answer(0)
        self.assertEqual(ui.session.pending.request.args, expected.pending.request.args)
        plain = self.ui(Resources(branching_program()))
        plain.disable_choice_timer = True
        self.assertIs(plain._choice_source(), plain.session)
        plain.disable_choice_timer = False
        self.assertTrue(plain.session.choice_timer)

    def test_autoplay_ignores_taps_and_advances_after_the_text_is_out(self):
        words, (first, second) = text_words('The first line.', 'The second line.')
        ui = self.ui(Resources(program(*host_call(13, first, 0), *host_call(13, second, 0), 0x33, words=words)))
        ui.autoplay = True
        first_line = ui.session.pending
        ui.command(('continue',))                                # taps do nothing, not even finish the reveal
        self.assertIs(ui.session.pending, first_line)
        self.assertFalse(ui.session.engine.dialogue_animation.complete)
        for _ in range(400):                                     # the letters, then the wait
            if ui.session.pending is not first_line:
                break
            ui.tick(16)
        self.assertEqual(ui.session.pending.details['text'], 'The second line.')

    def test_autoplay_waits_once_the_text_is_out(self):
        words, (first, second) = text_words('Hi.', 'Next.')
        ui = self.ui(Resources(program(*host_call(13, first, 0), *host_call(13, second, 0), 0x33, words=words)))
        ui.autoplay = True
        line = ui.session.pending
        while not ui.session.engine.dialogue_animation.complete:
            ui.tick(16)
        self.assertEqual(ui.AUTOPLAY_WAIT_MS, 750)
        ui.tick(ui.AUTOPLAY_WAIT_MS - 20)
        self.assertIs(ui.session.pending, line)
        ui.tick(20)
        self.assertIsNot(ui.session.pending, line)

    def test_autoplay_speed_scales_the_wait(self):
        # ROADMAP 3.60: General's Autoplay Speed, Slow / Normal / Fast (desktop.Desktop.AUTOPLAY_PACE)
        for speed, wait in (('slow', 1500), ('normal', 750), ('fast', 300)):
            words, (first, second) = text_words('Hi.', 'Next.')
            ui = self.ui(Resources(program(*host_call(13, first, 0), *host_call(13, second, 0), 0x33, words=words)))
            ui.autoplay, ui.autoplay_speed = True, speed
            line = ui.session.pending
            while not ui.session.engine.dialogue_animation.complete:
                ui.tick(16)
            ui.tick(wait - 20)
            self.assertIs(ui.session.pending, line, speed)
            ui.tick(20)
            self.assertIsNot(ui.session.pending, line, speed)

    def test_autoplay_speed_is_a_shared_preference_under_autoplay(self):
        from types import SimpleNamespace
        from exp_runtime.desktop_pause_hd import AUTOPLAY_SPEED_LABEL, HdPauseMenu
        from exp_runtime.menu import accepted_preferences, preference_defaults, shared_preference
        self.assertEqual(preference_defaults()['autoplay_speed'], 'normal')
        self.assertTrue(shared_preference('autoplay_speed', 'fast'))
        self.assertFalse(shared_preference('autoplay_speed', 'warp'))
        self.assertEqual(accepted_preferences(dict(autoplay_speed='slow', other=1)), dict(autoplay_speed='slow'))
        rows = HdPauseMenu.option_rows(SimpleNamespace(SWITCH_LABELS=HdPauseMenu.SWITCH_LABELS), 'reading',
                                       dict(autoplay=True, autoplay_speed='Fast', limited_animations=False), {})
        self.assertEqual(rows, [('switch', HdPauseMenu.SWITCH_LABELS['autoplay'], 'autoplay'),     # (Reading's, 3.70)
                                ('choice', AUTOPLAY_SPEED_LABEL, 'autoplay_speed')])

    def test_the_pause_menu_steps_or_picks_autoplay_speed(self):
        words, (first,) = text_words('Hi.')
        ui = self.ui(Resources(program(*host_call(13, first, 0), 0x33, words=words)))
        saved = []
        ui.on_settings = lambda: saved.append(ui.autoplay_speed)
        ui.pause_hd.back = lambda: saved.append('back')
        ui.command(('pause_cycle', 'autoplay_speed'))
        self.assertEqual(ui.autoplay_speed, 'fast')
        ui.command(('pause_cycle', 'autoplay_speed'))
        self.assertEqual(ui.autoplay_speed, 'slow')
        ui.command(('pause_cycle', 'autoplay_speed', 'normal'))
        self.assertEqual(saved, ['fast', 'slow', 'normal', 'back'])
        self.assertEqual(ui._pause_settings()['autoplay_speed'], 'Normal')

    def test_autoplay_gives_a_title_card_longer(self):
        words, (title, subtitle, line) = text_words('Chapter One', 'A beginning.', 'After the card.')
        ui = self.ui(Resources(program(*host_call(8, title, subtitle, 1000, 0), *host_call(13, line, 0), 0x33,
                                       words=words)))
        ui.autoplay = True
        card = ui.session.pending
        self.assertEqual(card.name, 'presentation')
        while not ui.session.engine.title_screen.ready:
            ui.tick(16)
        ui.tick(ui.AUTOPLAY_WAIT_MS)                             # a dialogue's wait is not enough
        self.assertIs(ui.session.pending, card)
        ui.tick(ui.AUTOPLAY_TITLE_WAIT_MS - ui.AUTOPLAY_WAIT_MS)
        self.assertIsNot(ui.session.pending, card)

    def test_autoplay_leaves_choices_to_the_player(self):
        ui = self.ui(Resources(branching_program()))
        ui.autoplay = True
        choice = ui.session.pending
        for _ in range(200):
            ui.tick(16)
        self.assertIs(ui.session.pending, choice)

    def test_the_skip_prompt_opens_over_a_word_quiz_and_draws_as_a_choice(self):
        words, refs = text_words('Title', 'Pick', 'yes|right', 'no|wrong|bad')
        ui = self.ui(Resources(program(*host_call(71, *refs, 20000, -1, 1, 3000), 0x33, words=words)))
        self.assertEqual(ui.session.pending.name, 'word_game')
        ui.skip_minigames = True
        ui.PROMPT_QUICK_S = 30          # (the search, not a busy computer's timing: a full run lost the 0.1 s race)
        prompt = ui._host_prompt()
        self.assertIsNotNone(prompt)
        self.assertIn('Word quiz', prompt['session'].pending.details['text'])
        self.assertIsNone(prompt['session'].engine.word_game)     # drawn as an ordinary choice
        self.assertIsNotNone(ui.session.engine.word_game)
        # Nothing follows this quiz, so its score changes nothing: one outcome, Skip, then Play.
        self.assertEqual(prompt['options'], ('Skip', 'Play'))
        prompt['resolve'](0)
        self.assertNotEqual(getattr(ui.session.pending, 'name', None), 'word_game')

    def test_the_skip_prompt_offers_each_outcome_a_quiz_has(self):
        # shshd-runtime: a quiz whose story reads its score three ways (as Football Star's movie date does) offers
        # each, best first; picking one finishes the quiz with that outcome's score.
        words, refs = text_words('Snacks!', 'Pick', 'yes|right', 'no|wrong|bad', 'Great.', 'Fine.', 'Bad.')
        title, text, good, bad, high, mid, low = refs
        ui = self.ui(Resources(program(*host_call(71, title, text, good, bad, 20000, -1, 1, 3000),
                                       0x21, (0x1a, 6), 0x0d, (0x2b, 5), *host_call(13, high, 0), (0x29, 28),
                                       0x21, (0x1a, 4), 0x0d, (0x2b, 5), *host_call(13, mid, 0), (0x29, 28),
                                       *host_call(13, low, 0), 0x33, words=words)))
        ui.skip_minigames = True
        ui.PROMPT_QUICK_S = 30          # (as above)
        prompt = ui._host_prompt()
        self.assertEqual(prompt['options'], ('Score 6 or more', 'Score 4 to 5', 'Score 0 to 3', 'Play'))
        self.assertIn('3 ways', prompt['session'].pending.details['text'])
        prompt['resolve'](1)
        self.assertEqual(ui.session.pending.details['text'], 'Fine.')

    def test_a_fade_in_finishes_under_the_skip_prompt_while_the_quiz_waits(self):
        # King of Diss (New Rules) fades to black right before a word game: the prompt must not wait under the black.
        from exp_runtime.fade_transition import FadeTransition
        words, refs = text_words('Title', 'Pick', 'yes|right', 'no|wrong|bad')
        ui = self.ui(Resources(program(*host_call(71, *refs, 20000, -1, 1, 3000), 0x33, words=words)))
        ui.skip_minigames = True
        fade = ui.session.engine.scene_transition = FadeTransition()
        fade.start(1, 0)
        fade.reveal()
        game = ui.session.engine.word_game
        clock = game.remaining_ms
        for _ in range(200):
            ui.tick(16)
        self.assertFalse(ui.session.transitioning)
        self.assertIsNotNone(ui._host_prompt())
        self.assertEqual((ui.session.pending.name, game.remaining_ms), ('word_game', clock))


if __name__ == '__main__':
    unittest.main()
