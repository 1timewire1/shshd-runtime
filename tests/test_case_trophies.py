"""Claire Hart's case trophy from the rounds (owner, 2026-12-02; reference/V120_PLAN.md I1): a case finished in one play
with its rounds averaging four stars or more earns its trophy; a skipped round counts 0; the half-stars ride in the
engine's numbers (saves carry them); only Claire Hart's packs, and only with the game's rounds add-on."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime import claire_rounds as cr
from exp_runtime import score_lines as sl
from exp_runtime.engine import EngineState
from exp_runtime.runtime import Session
from test_claire_round_story import source, story


class FakeEngine:
    number_key = staticmethod(EngineState.number_key)

    def __init__(self):
        self.numbers = {}


def case(pack=31500):
    s = story()
    s.record = dict(s.record, pack_id=pack, name='CH_001.exp')
    return s


def to_end(session):
    for _ in range(50):
        if session.episode_ended:
            return
        action = session.pending
        if action is not None and action.name == 'dialogue':
            if not session.engine.dialogue_animation.complete:
                session.answer()
                session.tick(2000)
            session.answer()
        else:
            session.advance()
    raise AssertionError('the story did not end')


class RuleTests(unittest.TestCase):
    def test_the_average_of_the_rounds_half_stars_decides(self):
        record = {'pack_id': 31900}
        for stars, earned in (([8, 8, 9], True), ([10, 10, 0], False), ([10, 6], True), ([0], False), ([], False)):
            with self.subTest(stars=stars):
                engine = FakeEngine()
                for half in stars:
                    sl.note_round(engine, record, half)
                self.assertEqual(sl.round_stars(engine), stars)
                self.assertEqual(sl.case_trophy(engine, record), earned)

    def test_only_claire_harts_packs_and_with_their_rounds_add_on(self):
        engine = FakeEngine()
        sl.note_round(engine, {'pack_id': 31950}, 10)               # (an add-on's own rounds: no part)
        self.assertEqual(sl.round_stars(engine), [])
        self.assertFalse(sl.case_trophy(engine, {'pack_id': 31950}))
        self.assertTrue(sl.case_trophy_eligible({'pack_id': 31500}, ['chc', 'chcrounds']))
        self.assertFalse(sl.case_trophy_eligible({'pack_id': 31500}, ['chc']))       # (no rounds add-on: rounds are lines)
        self.assertTrue(sl.case_trophy_eligible({'pack_id': 31900}, ['ch2rounds']))
        self.assertFalse(sl.case_trophy_eligible({'pack_id': 1}, ['chcrounds', 'ch2rounds']))


class SessionTests(unittest.TestCase):
    def opened(self, pack=31500):
        session = Session(case(pack))
        session.engine.claire_round_source = source
        session.advance()
        return session

    def play_round(self, session):
        game = session.engine.claire_round
        while not game.over:
            target = next((o for o in game.listed if o not in game.found), None)
            if target is not None:
                session.claire_tap([target])
            session.tick(cr.FOUND_MS + cr.NAME_HIDE_MS)
        return game.summary()['half_stars']

    def test_a_played_round_counts_its_half_stars_and_the_end_decides(self):
        session = self.opened()
        half = self.play_round(session)
        session.claire_continue()
        self.assertEqual(sl.round_stars(session.engine), [half])
        state = json.loads(json.dumps(session.snapshot()))          # (the stars ride in the save)
        restored = Session.from_snapshot(case(), state)
        self.assertEqual(sl.round_stars(restored.engine), [half])
        to_end(restored)
        restored.note_case_trophy()
        self.assertEqual(sl.WHOLE in restored.trophies, half >= sl.CASE_AVERAGE_HALF_STARS)

    def test_four_stars_earn_it_and_the_menu_keeps_it(self):
        from exp_runtime.menu import MenuState
        session = self.opened()
        self.play_round(session)
        session.claire_continue()
        session.engine.numbers[session.engine.number_key(sl.ROUND_STARS_OWNER, 0)] = 8     # (a four-star round)
        to_end(session)
        state = SimpleNamespace(trophies=set(), chapter_trophies={})
        session.resources.record['id'] = 'case1'
        self.assertTrue(MenuState.keep_trophies(state, session))
        self.assertEqual(state.trophies, {'case1'})

    def test_the_exit_clearing_the_engines_numbers_keeps_it(self):
        """Smoke test 2026-12-02: a case's exit (service 7/63) clears the engine's numbers, the round stars with them,
        before the end is asked; the session's copy decides."""
        session = self.opened()
        self.play_round(session)
        session.claire_continue()
        session.engine.numbers[session.engine.number_key(sl.ROUND_STARS_OWNER, 0)] = 9
        to_end(session)
        session._remember_round_stars()                             # (as advance does before each script runs)
        session.engine.close_episode()                              # (the exit's clear)
        self.assertEqual(sl.round_stars(session.engine), [])
        session.note_case_trophy()
        self.assertIn(sl.WHOLE, session.trophies)

    def test_the_app_keeps_it_when_nothing_else_was_earned(self):
        """Smoke test 2026-12-02: Application.keep_trophies left at once while the session had earned nothing, so a case
        (no other trophy line) never reached the note; it notes the case first now."""
        from exp_runtime.application import Application
        from exp_runtime.menu import MenuState
        session = self.opened()
        self.play_round(session)
        session.claire_continue()
        session.engine.numbers[session.engine.number_key(sl.ROUND_STARS_OWNER, 0)] = 8
        to_end(session)
        session.resources.record['id'] = 'case1'
        self.assertFalse(session.trophies)                          # (nothing earned before the end)
        state = SimpleNamespace(trophies=set(), chapter_trophies={}, persist=lambda: None)
        state.keep_trophies = lambda s: MenuState.keep_trophies(state, s)
        app = SimpleNamespace(game=SimpleNamespace(session=session), state=state, _attempt=lambda f: f(),
                              library=None)
        app.trophies = None
        try:
            Application.keep_trophies(app)
        except AttributeError:
            pass                                                    # (trophy_ids reads a library this stand-in lacks)
        self.assertEqual(state.trophies, {'case1'})

    def test_a_round_played_again_from_the_mini_games_page_earns_nothing(self):
        """Audit MINI-1: its save is the story's, so a good replay gave the whole case's trophy, the case unfinished."""
        from exp_runtime import mini_games, replays
        from exp_runtime.application import Application
        from exp_runtime.menu import MenuState
        self.addCleanup(mini_games.offer, False)
        mini_games.offer(True)
        with tempfile.TemporaryDirectory() as folder, patch('exp_runtime.runtime.claire_round_source', lambda _: source):
            resources = case()
            resources.record['id'] = 'case1'
            resources.library = SimpleNamespace(directory=Path(folder), episodes=[resources.record],
                                                open_episode=lambda _: resources)
            resources.check_addons = lambda: None
            session = Session(resources)
            session.advance()
            self.assertTrue(replays.ReplayKeeper().look(session))
            store = replays.ReplayStore(folder)
            key = next(iter(store.games))
            again = replays.ReplaySession.opened(resources, replays.Replay(store, key, store.state(key)))
            half = self.play_round(again)
            self.assertGreaterEqual(half, sl.CASE_AVERAGE_HALF_STARS)
            again.claire_continue()
            for _ in range(50):
                if again.episode_ended:
                    break
                again.answer(1) if again.choice_ready else again.tick(50)       # (Done)
            self.assertTrue(again.episode_ended)
            state = SimpleNamespace(trophies=set(), chapter_trophies={}, persist=Mock())
            state.keep_trophies = lambda s: MenuState.keep_trophies(state, s)
            app = SimpleNamespace(game=SimpleNamespace(session=again), state=state, _attempt=lambda f: f(), library=None)
            Application.keep_trophies(app)
            self.assertFalse(state.keep_trophies(again))
            self.assertEqual((state.trophies, state.persist.called), (set(), False))
            self.assertIsNotNone(replays.ReplayStore(folder).games[key]['best'])        # (its own best is kept)

    def test_a_skipped_round_counts_zero(self):
        session = self.opened()
        session.skip_minigame(True)
        self.assertEqual(sl.round_stars(session.engine), [0])
        to_end(session)
        session.note_case_trophy()
        self.assertNotIn(sl.WHOLE, session.trophies)

    def test_no_trophy_before_the_end_nor_outside_claire_hart(self):
        session = self.opened()
        self.play_round(session)
        session.claire_continue()
        session.engine.numbers[session.engine.number_key(sl.ROUND_STARS_OWNER, 0)] = 10
        session.note_case_trophy()                                  # (not ended yet)
        self.assertNotIn(sl.WHOLE, session.trophies)
        other = self.opened(pack=1)
        self.play_round(other)
        other.claire_continue()
        self.assertEqual(sl.round_stars(other.engine), [])


if __name__ == '__main__':
    unittest.main()
