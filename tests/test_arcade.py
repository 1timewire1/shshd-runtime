"""Endless mini-games (arcade.py; ROADMAP 3.81): the words, the scripts a run writes, its rounds, and what it keeps."""
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest

from exp_runtime import arcade
from exp_runtime.arcade import ArcadeRun, ArcadeSession, ArcadeStore, FIRST_SCRIPT, GAMES, deal
from exp_runtime.arcade_words import THEMES
from exp_runtime.menu import MenuState
from exp_runtime.runtime import Session
from exp_runtime.skip_ahead import can_skip
from test_runtime import text_words          # noqa: F401 (sets up the package path as the other tests do)


def library(directory):
    return SimpleNamespace(directory=Path(directory), game_id='shs', kind='apk', profile='test', addons=[], app_info={},
                           base_members={}, music_members={},
                           manifest=dict(apk=dict(sha256='0' * 64)), read_asset=lambda number: b'')


def session_of(key, directory, seed=7, **options):
    """A run's session with no art behind it: only its scripts and the engine."""
    run = ArcadeRun.begin(GAMES[key], ArcadeStore(directory), seed, **options)
    session = ArcadeSession(library(directory), run)
    session.shs11_seen_this_run = {'memory'}
    session.advance()
    return session, run


def go_on(session, value=None):
    """Answer what's up, letting the time it waits for pass."""
    action = session.pending
    for _ in range(400):
        session.answer(value)
        if session.pending is not action:
            return
        session.tick(50)
        if session.pending is not action:
            return
    raise AssertionError(f'{action.name} never went on')


def finish(session, score):
    """The round's game ends with this score."""
    game = getattr(session.engine, session.pending.name)
    game.score = score
    session._complete_minigame()


class WordTests(unittest.TestCase):
    def test_each_word_fits_and_is_in_one_theme(self):
        words = [word for _, theme in THEMES for word in theme]
        self.assertEqual(len(words), len(set(words)))
        self.assertGreater(len(words), 600)
        for word in words:
            self.assertRegex(word, r'\A[a-z]{3,8}\Z')

    def test_headings_fit_the_grid_and_give_nothing_away(self):
        for heading, words in THEMES:
            lines = heading.split('\n')
            self.assertLessEqual(len(lines), 2, heading)
            for line, most in zip(lines, (12, 10)):
                self.assertLessEqual(len(line), most, heading)      # (a longer one ran off the right edge)
            self.assertFalse(set(re.findall('[a-z]+', heading.lower())) & set(words), heading)


class DealTests(unittest.TestCase):
    def test_every_group_is_two_words_of_one_theme_and_none_comes_twice(self):
        themes = dict(THEMES)
        groups = deal(3, size=2)
        dealt = [word for _, words in groups for word in words]
        self.assertEqual(len(dealt), len(set(dealt)))
        self.assertGreater(len(groups), 300)
        for heading, (a, b) in groups:
            self.assertIn(a, themes[heading])
            self.assertIn(b, themes[heading])
            self.assertFalse(a in b or b in a)

    def test_a_seed_deals_the_same_and_another_differs(self):
        self.assertEqual(deal(3, size=2), deal(3, size=2))
        self.assertNotEqual(deal(3, size=2), deal(4, size=2))


class CurveTests(unittest.TestCase):
    def test_each_round_asks_for_more(self):
        for game in GAMES.values():
            targets = [game.target(number) for number in range(1, 60)]
            self.assertEqual(targets, sorted(set(targets)), game.key)

    def test_rounds_get_harder_down_to_a_floor(self):
        grid, memory = GAMES['word_grid'], GAMES['memory']
        for curve in (grid.board_ms, grid.bonus_ms, memory.letter_ms):
            values = [curve(number) for number in range(1, 60)]
            self.assertEqual(values, sorted(values, reverse=True))
            self.assertGreater(values[-1], 0)


class RunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = temporary.name

    def test_a_round_reached_leads_to_the_next(self):
        for key, target in (('word_grid', 800), ('memory', 150)):
            session, run = session_of(key, self.directory)
            self.assertEqual(session.pending.name, 'message_panel')
            self.assertEqual(session.engine.message_panel.title, 'Round 1')
            self.assertIn(str(target), session.engine.message_panel.text)
            go_on(session)
            self.assertEqual(session.pending.name, GAMES[key].ENGINE)
            self.assertEqual(getattr(session.engine, GAMES[key].ENGINE).target, target)
            finish(session, target)
            self.assertEqual((run.round, run.total, run.over), (2, target, False))
            self.assertEqual(session.engine.message_panel.title, 'Round 2')
            self.assertIn(f'Total so far: {target}', session.engine.message_panel.text)

    def test_a_target_missed_ends_the_run_and_play_again_starts_another(self):
        session, run = session_of('word_grid', self.directory)
        go_on(session)
        finish(session, 900)
        first = run.seed
        go_on(session)
        finish(session, 900)                                        # (round 2 asks for 1,000)
        self.assertEqual(session.pending.name, 'choice')
        self.assertEqual(session.pending.details['options'], ['Play Again', 'Done'])
        self.assertIn('Round 2: 900 of 1,000 points', session.pending.details['text'])
        self.assertIn('Total: 1,800\nA new best!', session.pending.details['text'])
        self.assertEqual(run.store.best('word_grid'), dict(round=2, total=1800))
        self.assertIsNone(run.store.run('word_grid'))
        go_on(session, 0)
        self.assertEqual(session.engine.message_panel.title, 'Round 1')
        self.assertEqual((run.round, run.total), (1, 0))
        self.assertNotEqual(run.seed, first)

    def test_done_ends_the_episode(self):
        session, _ = session_of('memory', self.directory)
        go_on(session)
        finish(session, 0)
        go_on(session, 1)
        self.assertTrue(session.episode_ended)

    def test_a_lower_run_leaves_the_best_and_shows_it(self):
        ArcadeStore(self.directory).keep_best('word_grid', 6, 9000)
        session, run = session_of('word_grid', self.directory)
        go_on(session)
        finish(session, 100)
        self.assertIn('Best: 9,000 (round 6)', session.pending.details['text'])
        self.assertEqual(run.store.best('word_grid'), dict(round=6, total=9000))

    def test_a_run_left_partway_comes_back_at_its_rounds_start(self):
        session, run = session_of('word_grid', self.directory)
        go_on(session)
        finish(session, 1200)
        go_on(session)                                              # (into round 2's game, then away)
        again, kept = session_of('word_grid', self.directory, seed=99)
        self.assertEqual((kept.round, kept.total, kept.seed, kept.dealt), (2, 1200, run.seed, run.dealt))
        self.assertEqual(again.engine.message_panel.title, 'Round 2')
        _, fresh = session_of('word_grid', self.directory, seed=99, fresh=True)
        self.assertEqual((fresh.round, fresh.total, fresh.seed), (1, 0, 99))

    def test_the_same_script_asked_for_twice_is_the_same(self):
        run = ArcadeRun(GAMES['word_grid'], seed=5)
        self.assertIs(run.program(FIRST_SCRIPT), run.program(FIRST_SCRIPT))

    def test_script_numbers_go_round(self):
        run = ArcadeRun(GAMES['word_grid'], seed=5)
        self.assertIn(FIRST_SCRIPT, [arg for _, arg in self._pushes(run.program(arcade.LAST_SCRIPT))])

    @staticmethod
    def _pushes(program):
        return [(i.opcode, i.operand) for i in program.instructions if i.opcode == 0x1a]

    def test_no_board_repeats_within_a_round_and_the_next_goes_on(self):
        session, run = session_of('word_grid', self.directory)
        go_on(session)
        first = [tuple(p.words) for p in session.engine.word_grid.problems]
        self.assertEqual(len(first), len(set(first)))
        session.engine.word_grid.round = 5
        finish(session, 5000)
        go_on(session)
        self.assertEqual(tuple(session.engine.word_grid.problems[0].words), first[5])

    def test_boards_grow(self):
        run = ArcadeRun(GAMES['word_grid'], ArcadeStore(self.directory), seed=5, round=5)
        session = ArcadeSession(library(self.directory), run)
        session.advance()
        go_on(session)
        self.assertEqual(session.engine.word_grid.problem.width, 5)

    def test_memory_words_have_no_x_and_fit_their_round(self):
        session, _ = session_of('memory', self.directory)
        go_on(session)
        for cue, word, *_ in session.engine.shs11_memory.rounds:
            self.assertNotIn('X', word)
            self.assertLessEqual(len(word), 5)
            self.assertNotIn('\n', cue)

    def test_the_jewel_puzzle_needs_its_add_on(self):
        self.assertEqual(arcade.missing_addons(library(self.directory), GAMES['jewels'])[0][0], 'shsx360')
        self.assertEqual(arcade.missing_addons(library(self.directory), GAMES['memory']), [])


class ListingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.library = library(temporary.name)
        self.library.addon = lambda name: None

    def rows(self):
        return {row['key']: row for row in arcade.listing(self.library)}

    def test_each_game_says_what_it_needs(self):
        self.assertEqual(self.rows()['word_grid']['needs'], '')
        self.assertIn('X360', self.rows()['jewels']['needs'])
        self.assertIn('SHS HD', self.rows()['memory']['needs'])
        self.library.hd_ipa = object()                              # (SHS HD's word game art draws Memory)
        self.assertEqual(self.rows()['memory']['needs'], '')
        self.library.hd_ipa, self.library.addon = None, lambda name: ({}, None) if name == 'shs11' else None
        self.assertEqual(self.rows()['memory']['needs'], '')

    def test_the_best_and_the_run_left_partway_are_listed(self):
        store = ArcadeStore(self.library.directory)
        store.keep_best('memory', 3, 500)
        store.keep_run('memory', dict(seed=1, round=2, total=160, dealt=9))
        row = self.rows()['memory']
        self.assertEqual((row['best'], row['run']['round']), (dict(round=3, total=500), 2))
        self.assertEqual((self.rows()['word_grid']['best'], self.rows()['word_grid']['run']), (None, None))


class ApartFromStoriesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = temporary.name

    def test_the_switches_that_skip_or_swap_games_dont_apply(self):
        session, _ = session_of('word_grid', self.directory)
        session.grids_as_memory = session.skip_arena = True
        self.assertFalse(session.grids_as_memory or session.skip_arena)
        self.assertFalse(can_skip(session))
        go_on(session)
        self.assertEqual(session.pending.name, 'word_grid')

    def test_no_save_is_made_of_a_run(self):
        session, _ = session_of('word_grid', self.directory)
        self.assertIsNone(MenuState.checkpoint(SimpleNamespace(), session))
        self.assertTrue(session.ephemeral)
        self.assertIsNone(Session.arcade)               # (an ordinary story's)


class StoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_a_damaged_file_starts_afresh(self):
        for text in ('not json', '[]', '{"version": 9, "games": {}}', '{"version": 1, "games": []}'):
            (self.directory / arcade.FILE).write_text(text, 'utf-8')
            with self.assertLogs(level='WARNING') if 'version": 9' not in text else self.subTest(text):
                self.assertEqual(ArcadeStore(self.directory).games, {})

    def test_damaged_entries_are_left_out(self):
        (self.directory / arcade.FILE).write_text(json.dumps(dict(version=1, games=dict(
            word_grid=dict(best=dict(round='x', total=5), run=dict(seed=1, round=1, total=0, dealt=0)), other=dict(best=3)))), 'utf-8')
        store = ArcadeStore(self.directory)
        self.assertIsNone(store.best('word_grid'))
        self.assertIsNone(store.run('word_grid'))

    def test_the_best_is_the_highest_total(self):
        store = ArcadeStore(self.directory)
        self.assertTrue(store.keep_best('memory', 3, 500))
        self.assertFalse(store.keep_best('memory', 4, 400))
        self.assertTrue(store.keep_best('memory', 3, 600))
        self.assertFalse(store.keep_best('jewels', 1, 0))
        self.assertEqual(ArcadeStore(self.directory).best('memory'), dict(round=3, total=600))


if __name__ == '__main__':
    unittest.main()
