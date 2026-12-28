"""Explicit minigame cheats retain the real VM callback and input boundaries."""
import copy
import importlib.util
import json
import os
import unittest
from unittest.mock import Mock

from exp_runtime.runtime import SaveError, Session
from test_football import resources as football_resources
from test_minigames import word_resources
from test_runtime import Resources, branching_program, host_call, text_words
from test_vm import program
from test_word_grid import resources as grid_resources


FACTORIES = (football_resources, grid_resources, word_resources)


class MinigameSkipTests(unittest.TestCase):
    def test_word_selection_returns_score_and_result_cell_for_both_games(self):
        for game in ('shs', 'cod'):
            for success in (False, True):
                with self.subTest(game=game, success=success):
                    resources = word_resources()
                    resources.library.game_id = game
                    session = Session(resources); session.advance()
                    session.engine.result_cells[1:] = [2, 3, 4]
                    random = copy.deepcopy((session.engine.random, session.engine.random48))
                    result = session.skip_minigame(success)
                    score = 16 if success else 0            # (a perfect 20 s quiz at HD's pace: WordGame.best_score)
                    self.assertEqual(result.request.args, (score,))
                    self.assertEqual(session.engine.result_cells, [score, 2, 3, 4])
                    self.assertIsNone(session.engine.word_game)
                    self.assertEqual((session.engine.random, session.engine.random48), random)

    def test_a_quiz_with_three_outcomes_offers_each_and_finishes_with_its_score(self):
        # shshd-runtime: Football Star's movie date reads the score three ways (6 or more, 4-5, 0-3); the skip prompt
        # finds them on preview copies (choice_hints.word_game_outcomes) and offers each, best first.
        from exp_runtime.choice_hints import word_game_outcomes
        from exp_runtime.desktop import word_game_options
        words, refs = text_words('Snacks!', 'Pick the right word', 'yes|right', 'no|wrong|bad',
                                 'Great movie.', 'Fine movie.', 'Bad movie.')
        title, text, good, bad, high, mid, low = refs
        source = program(*host_call(71, title, text, good, bad, 20000, -1, 1, 3000),
                         0x21, (0x1a, 6), 0x0d, (0x2b, 5),       # 9-12: score >= 6, else to 17
                         *host_call(13, high, 0), (0x29, 28),
                         0x21, (0x1a, 4), 0x0d, (0x2b, 5),       # 17-20: score >= 4, else to 25
                         *host_call(13, mid, 0), (0x29, 28),
                         *host_call(13, low, 0), 0x33, words=words)
        session = Session(Resources(source))
        session.advance()
        before = session.snapshot()
        outcomes = word_game_outcomes(session)
        self.assertEqual(outcomes, [(0, 3), (4, 5), (6, None)])
        self.assertEqual(session.snapshot(), before)                # previews leave the session alone
        self.assertEqual(word_game_options(outcomes),
                         (('Score 6 or more', 'Score 4 to 5', 'Score 0 to 3', 'Play'), (32767, 4, 0)))
        self.assertEqual(word_game_options([(0, 5), (6, None)]), (('Win', 'Lose', 'Play'), (32767, 0)))
        self.assertEqual(word_game_options(None), (('Win', 'Lose', 'Play'), (32767, 0)))
        self.assertEqual(word_game_options([(0, None)]), (('Skip', 'Play'), (32767,)))
        action = session.skip_word_game(4)
        self.assertEqual((action.name, action.details['text']), ('dialogue', 'Fine movie.'))
        with self.assertRaises(ValueError):
            session.skip_word_game(4)                               # no quiz is pending now

    def test_a_skipped_quiz_scores_a_perfect_game_not_32767(self):
        # ROADMAP 3.30 (owner, 2026-11-29): a Creator story that shows the score printed 32767. A win now scores every
        # pick in the quiz's time at HD's pace, never under its best outcome's threshold (or 15 when unknown).
        from exp_runtime.choice_hints import word_game_options
        from exp_runtime.minigames import WordGame
        quiz = lambda ms: WordGame(['a', 'b'], ['c', 'd'], ms, 0, ms, 0)
        self.assertEqual([quiz(ms).best_score() for ms in (20000, 10000, 1300, 500)], [16, 8, 1, 1])
        self.assertEqual((quiz(20000).skip_score(), quiz(10000).skip_score(), quiz(10000).skip_score(6),
                          quiz(10000).skip_score(12)), (16, 15, 8, 12))
        self.assertEqual(word_game_options([(0, 5), (6, None)], quiz(20000)), (('Win', 'Lose', 'Play'), (16, 0)))
        self.assertEqual(word_game_options([(0, 3), (4, 5), (6, None)], quiz(10000)),
                         (('Score 6 or more', 'Score 4 to 5', 'Score 0 to 3', 'Play'), (8, 4, 0)))
        self.assertEqual(word_game_options(None, quiz(10000)), (('Win', 'Lose', 'Play'), (15, 0)))
        self.assertEqual(word_game_options([(0, None)], quiz(30000)), (('Skip', 'Play'), (24,)))

    def test_football_winner_matches_both_score_queries_without_overflow(self):
        for home, away in ((0, 0), (5, 3), (21, 28), (32767, 32767)):
            for success in (False, True):
                with self.subTest(scores=(home, away), success=success):
                    session = Session(football_resources(home=home, away=away)); session.advance()
                    session.engine.result_cells[0] = 37
                    random = copy.deepcopy(session.engine.random)
                    result = session.skip_minigame(success)
                    difference, final_home, final_away = result.request.args
                    self.assertEqual(difference, final_home - final_away)
                    self.assertEqual(difference > 0, success)
                    self.assertGreaterEqual(abs(difference), 7)
                    self.assertTrue(all(0 <= value <= 32767 for value in (final_home, final_away)))
                    self.assertEqual(session.engine.football_scores, [final_home, final_away])
                    self.assertEqual(session.engine.result_cells[0], 37)
                    self.assertIsNone(session.engine.football)
                    self.assertEqual(session.engine.random, random)

    def test_grid_returns_success_or_failure_even_for_zero_target_tutorials(self):
        for tutorial in (False, True):
            for target in (0, 200):
                for success in (False, True):
                    session = Session(grid_resources(tutorial=tutorial)); session.advance()
                    session.engine.word_grid.target = target
                    session.engine.result_cells[0] = 37
                    random = copy.deepcopy(session.engine.random)
                    result = session.skip_minigame(success)
                    self.assertEqual(result.request.args, (int(success),))
                    self.assertEqual(session.engine.result_cells[0], 37)
                    self.assertIsNone(session.engine.word_grid)
                    self.assertEqual(session.engine.random, random)

    def test_hold_freezes_before_entry_and_play_decision_survives_save(self):
        for factory in FACTORIES:
            with self.subTest(factory=factory):
                session = Session(factory()); session.advance()
                self.assertTrue(session.minigame_unstarted)
                frozen = session.snapshot()
                session.tick(60000, pause_minigame=True)
                self.assertEqual(session.snapshot(), frozen)
                session = Session.from_snapshot(session.resources, json.loads(json.dumps(frozen)))
                self.assertTrue(session.minigame_unstarted)
                session.start_minigame()
                self.assertFalse(session.minigame_unstarted)
                session = Session.from_snapshot(session.resources, session.snapshot())
                self.assertFalse(session.minigame_unstarted)
                before = session.snapshot()
                session.tick(250)
                self.assertNotEqual(session.snapshot(), before)
                # Old saves already in play must not acquire an entry prompt.
                session.pending.details.pop('minigame_started')
                self.assertFalse(Session.from_snapshot(session.resources, session.snapshot()).minigame_unstarted)

    def test_invalid_started_marker_and_skip_arguments_leave_live_state_intact(self):
        for factory in FACTORIES:
            session = Session(factory()); session.advance()
            frozen = session.snapshot()
            for invalid in (None, 0, 1, 'true'):
                with self.assertRaises(ValueError):
                    session.skip_minigame(invalid)
                self.assertEqual(session.snapshot(), frozen)
                bad = copy.deepcopy(frozen)
                bad['pending']['details']['minigame_started'] = invalid
                with self.assertRaises(SaveError):
                    Session.from_snapshot(session.resources, bad)

    def test_story_choices_and_unknown_services_are_never_skippable(self):
        scripts = [branching_program(timeout) for timeout in (0, 1000)]
        scripts += [program(*host_call(254, 123))]
        for script in scripts:
            session = Session(Resources(script)); session.advance()
            frozen = session.snapshot()
            self.assertFalse(session.minigame_unstarted)
            for success in (False, True):
                with self.assertRaises(ValueError):
                    session.skip_minigame(success)
                self.assertEqual(session.snapshot(), frozen)
            if session.pending.name == 'choice' and session.remaining_ms:
                session.tick(1001, pause_minigame=True)
                self.assertEqual(session.pending.details['raw_text'], 'Went right.')

    def test_skipped_word_callback_survives_native_fade_and_save(self):
        for game in ('shs', 'cod'):
            session = Session(word_resources()); session.resources.library.game_id = game
            session = Session(session.resources); session.advance()
            session.engine.scene_value = 1
            held = session.vm.snapshot()
            session.skip_minigame(True)
            self.assertTrue(session.transitioning)
            self.assertEqual(session.vm.snapshot(), held)
            session = Session.from_snapshot(session.resources, session.snapshot())
            self.assertFalse(session.minigame_unstarted)
            while session.transitioning:
                session.tick(1800)
            self.assertEqual(session.pending.request.args, (16,))
            self.assertEqual(session.engine.result_cells[0], 16)
            finished = session.snapshot()
            session.tick(1000)
            self.assertEqual(session.snapshot(), finished)

    def test_incoming_fade_finishes_while_new_game_remains_frozen(self):
        words, refs = text_words('Before.', 'Title', 'Pick', 'yes|right', 'no|wrong|bad')
        resources = Resources(program(*host_call(16, 1), *host_call(13, refs[0], 0),
            *host_call(71, *refs[1:], 20000, -1, 1, 3000), 0x33, words=words))
        resources.library.game_id = 'cod'
        session = Session(resources); session.advance(); session.tick(4000); session.answer()
        session.tick(1800)
        self.assertEqual(session.pending.name, 'word_game')
        self.assertTrue(session.transitioning)
        initial = copy.deepcopy(session.engine.word_game)
        session.tick(1800, pause_minigame=True)
        self.assertFalse(session.transitioning)
        self.assertEqual(session.engine.word_game, initial)
        # (CoD's quiz is the iOS action menu in this fork, with its own entry clocks, so exp-runtime's
        # `minigame_unstarted` test of the Android ones does not apply.)
