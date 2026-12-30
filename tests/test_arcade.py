"""Endless mini-games (arcade.py; ROADMAP 3.81): the words, the scripts a run writes, its rounds, and what it keeps."""
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from exp_runtime import arcade, mini_games
from exp_runtime.arcade import ArcadeRun, ArcadeSession, ArcadeStore, FIRST_SCRIPT, GAMES, climb, deal
from exp_runtime.arcade_words import SYNONYMS, THEMES
from exp_runtime.hss_services import check_round
from exp_runtime.menu import MenuState
from exp_runtime.runtime import Session
from exp_runtime.skip_ahead import can_skip
from test_runtime import text_words          # noqa: F401 (sets up the package path as the other tests do)


def library(directory):
    return SimpleNamespace(directory=Path(directory), game_id='shs', kind='apk', profile='test', addons=[], app_info={},
                           base_members={}, music_members={},
                           manifest=dict(apk=dict(sha256='0' * 64)), read_asset=lambda number: b'', addon=lambda name: None)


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
            self.assertNotEqual(word, word[::-1])                   # (it would start from either end of a grid's path)

    def test_headings_fit_the_grid_and_give_nothing_away(self):
        for heading, words in THEMES:
            lines = heading.split('\n')
            self.assertLessEqual(len(lines), 2, heading)
            for line, most in zip(lines, (12, 10)):
                self.assertLessEqual(len(line), most, heading)      # (a longer one ran off the right edge)
            self.assertFalse(set(re.findall('[a-z]+', heading.lower())) & set(words), heading)


    def test_no_bubble_means_two_targets(self):
        words = [word for _, synonyms in SYNONYMS for word in synonyms]
        self.assertEqual(len(words), len(set(words)))
        self.assertFalse(set(words) & {word.lower() for word, _ in SYNONYMS})
        self.assertGreaterEqual(len(SYNONYMS), 40)
        for word, synonyms in SYNONYMS:
            self.assertGreaterEqual(len(synonyms), 6, word)
            self.assertLessEqual(max(map(len, synonyms)), 15, word)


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

    def test_a_target_climbs_through_its_marks_and_on_past_them(self):
        target = climb(((1, 10), (3, 30), (5, 100)), 5)
        self.assertEqual([target(number) for number in (1, 2, 3, 4, 5, 6)], [10, 20, 30, 65, 100, 135])

    def test_an_arenas_dial_marks_the_grade_its_round_asks_for(self):
        for key in ('rhythm', 'dj_fever', 'dance_steps', 'beat_boxing'):
            game = GAMES[key]
            for number in (1, 2, 5, 9, 30):
                run = ArcadeRun(game, seed=5, round=number, played=1)
                code = run.program(FIRST_SCRIPT).instructions
                at = next(n for n, i in enumerate(code) if i.opcode == 0x29)
                grade = code[at - len(game.arguments) - 1].operand
                if number < 9:
                    self.assertEqual(game.target(number), game.grades[grade - 1], (key, number))
                else:                                               # (past its last mark)
                    self.assertGreaterEqual(game.target(number), game.grades[grade - 1], (key, number))
                    self.assertGreaterEqual(grade, 9, key)

    def test_catch_never_outruns_its_player(self):
        """Its things come sooner and faster each round to a limit; past it nobody reached a target (2026-12-27)."""
        game = GAMES['catch']
        for mode in game.MODES:
            for settings, sign in ((game.SPEEDS, 1), (game.INTERVALS, -1)):
                first, step, last = settings[mode]
                self.assertGreater(sign * (last - first), 0)
                self.assertGreater(step, 0)

    def test_rounds_get_harder_down_to_a_floor(self):
        grid, memory = GAMES['word_grid'], GAMES['memory']
        for curve in (grid.board_ms, grid.bonus_ms, memory.letter_ms, GAMES['reflex'].flash_ms, GAMES['reflex'].hold_ms):
            values = [curve(number) for number in range(1, 60)]
            self.assertEqual(values, sorted(values, reverse=True))
            self.assertGreater(values[-1], 0)


class RunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = temporary.name

    def test_a_round_reached_leads_to_the_next(self):
        for key in ('word_grid', 'memory'):
            target = GAMES[key].target(1)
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
        finish(session, 1100)
        first = run.seed
        go_on(session)
        finish(session, 100)                                        # (round 2 asks for more)
        self.assertEqual(session.pending.name, 'choice')
        self.assertEqual(session.pending.details['options'], ['Play Again', 'Done'])
        self.assertIn(f'Round 2: 100 of {GAMES["word_grid"].target(2):,} points', session.pending.details['text'])
        self.assertIn('Total: 1,200\nA new best!', session.pending.details['text'])
        self.assertEqual(run.store.best('word_grid'), dict(round=2, total=1200))
        self.assertIsNone(run.store.run('word_grid'))
        go_on(session, 0)
        self.assertEqual(session.engine.message_panel.title, 'Round 1')
        self.assertEqual((run.round, run.total), (1, 0))
        self.assertNotEqual(run.seed, first)

    def test_every_round_asks_for_the_stories_mini_game_song(self):
        from exp_runtime.games import GAMES as TABLE
        song = TABLE['shs'].MINIGAME_MUSIC
        session, _ = session_of('word_grid', self.directory)
        self.assertEqual((session.engine.music_id, session.engine.music_flag), (song, True))
        go_on(session)
        finish(session, 900)
        self.assertEqual((session.engine.music_id, session.engine.music_flag), (song, True))

    def test_memory_has_its_add_ons_sounds_where_the_library_has_it(self):
        held = library(self.directory)
        for revision, required in ((None, []), (1, []), (3, [('shs11', 2)])):
            held.addon = lambda name: None if revision is None else (dict(revision=revision), None)
            resources = arcade.ArcadeResources(held, ArcadeRun(GAMES['memory']))
            self.assertEqual([tuple(entry) for entry in resources.required_addons], required)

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

    def test_every_word_a_board_lists_is_there_once(self):
        """Audit MINI-5: two were listed and two boards in three held one; another board was worth ten times as much."""
        for number, words in ((1, 1), (5, 2)):
            session = ArcadeSession(library(self.directory), ArcadeRun(GAMES['word_grid'], seed=11, round=number))
            session.advance()
            go_on(session)
            grid, seen = session.engine.word_grid, 0
            for _ in range(24):
                self.assertEqual(len(grid.problem.words), words)
                self.assertEqual(grid.problem.prompt.lower().split('\n'), grid.problem.words)
                self.assertEqual(len(grid.starts), words)
                for word in grid.problem.words:
                    self.assertEqual(sum(grid.find_path(start, word) is not None for start in range(len(grid.board))), 1, word)
                seen += 1
                grid.round = seen
                grid.load_board(session.engine.random)
            self.assertEqual(Session.from_snapshot(session.resources, session.snapshot()).engine.word_grid.starts, grid.starts)

    def test_memory_words_have_no_x_and_fit_their_round(self):
        session, _ = session_of('memory', self.directory)
        go_on(session)
        for cue, word, *_ in session.engine.shs11_memory.rounds:
            self.assertNotIn('X', word)
            self.assertLessEqual(len(word), 5)
            self.assertNotIn('\n', cue)

    def script_session(self, key, number=1):
        """The game round `number` opens, past its page; its add-on isn't here, so only its rules are."""
        run = ArcadeRun(GAMES[key], ArcadeStore(self.directory), seed=5, round=number)
        session = ArcadeSession(library(self.directory), run)
        session.shs11_seen_this_run = {'reflex'}
        session.advance()
        go_on(session)
        self.assertEqual(session.pending.name, GAMES[key].ENGINE)
        return session, run

    def test_reflex_rounds_are_ones_it_can_play(self):
        for number in (1, 6, 30):
            session, run = self.script_session('reflex', number)
            game = session.engine.shs11_reflex
            self.assertEqual((game.target, game.clock_ms), (GAMES['reflex'].target(number), 60000))
            for row in game.rounds:
                self.assertTrue(all(value >= 0 for value in row))
                self.assertLessEqual(sum(row[7:11]), 100)           # (its odds are out of 100)
        finish(session, GAMES['reflex'].target(30))
        self.assertEqual((run.round, run.over), (31, False))

    def test_catch_can_reach_its_target_in_every_round(self):
        modes = set()
        for number in (1, 2, 3, 12, 40):
            session, run = self.script_session('catch', number)
            game = session.engine.brew_catch
            modes.add(game.mode)
            self.assertEqual(game.target, GAMES['catch'].target(number))
            self.assertGreater(sum(max(0, t[0]) * t[2] for t in game.templates), 1.3 * game.target)
            self.assertIn(GAMES['catch'].PAIRS[(number - 1) % 9][2], GAMES['catch'].goal(number))
        self.assertEqual(modes, set(GAMES['catch'].MODES))

    def test_bubble_rounds_are_ones_it_can_play(self):
        for number in (1, 5, 40):
            session, run = self.script_session('bubbles', number)
            spec = session.engine.hss_bubbles.spec
            check_round(spec)
            self.assertEqual(spec['stars'][0], GAMES['bubbles'].target(number))
            self.assertEqual(spec['num_targets'], 2 if number < 5 else 3)
            self.assertLess(spec['bubble_warning_time'], spec['bubble_expiration_time'])
        first = [pack['word'] for pack in spec['word_packs']]
        finish(session, 1000)
        go_on(session)
        self.assertFalse(set(first) & {pack['word'] for pack in session.engine.hss_bubbles.spec['word_packs']})

    def test_diss_practice_plays_without_its_tutorial(self):
        session, run = self.script_session('diss_practice')
        self.assertFalse(session.engine.x360_diss.tutorial)
        finish(session, 5000)
        self.assertEqual(run.round, 2)

    def test_a_library_game_is_called_as_the_stories_call_it(self):
        run = ArcadeRun(GAMES['dance_steps'], seed=5)
        code = [(i.opcode, i.operand) for i in run.program(FIRST_SCRIPT).instructions]
        at = code.index((0x29, 28903))
        self.assertEqual(code[at - 1], (0x42, None))                # the return kept, then into the library
        self.assertEqual(code[at + 1], (0x19, 12))                  # its twelve arguments dropped
        self.assertEqual(code[at - 13], (0x1a, 4))                  # grade 2, and 2 for a session's first game
        self.assertEqual([arg for op, arg in code[at - 13:at] if op == 0x40], [32426, 32423, 32424])
        run.finished(SimpleNamespace(score=85))
        self.assertIn((0x1a, 3), [(i.opcode, i.operand) for i in run.program(FIRST_SCRIPT + 1).instructions])

    def test_an_arena_round_ends_as_its_panel_closes(self):
        session, run = session_of('rhythm', self.directory)
        go_on_to = SimpleNamespace(score=60, leave=lambda elapsed: False)
        session.engine.nr_arena, session.pending = go_on_to, SimpleNamespace(name='arena_exit', details={})
        for _ in range(3):
            session.tick(33)
        self.assertEqual((run.round, run.total, run.last), (2, 60, 60))     # (heard once)

    def test_later_arena_rounds_pass_over_the_tutorial_and_intro(self):
        session, run = session_of('rhythm', self.directory)
        answers = []
        menu = SimpleNamespace(name='arena_menu', details=dict(options=['yes', 'no']))
        for number, expected in ((1, []), (2, [1])):
            run.round, session.pending = number, menu
            with patch.object(Session, 'advance', lambda s: s.pending), \
                    patch.object(ArcadeSession, 'answer', lambda s, value=None: answers.append(value)):
                session.advance()
            self.assertEqual(answers, expected)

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

    def test_thought_bubbles_shows_only_with_its_add_on(self):
        self.assertNotIn('bubbles', self.rows())
        with patch.object(GAMES['bubbles'], 'ready', lambda library: True, create=True):
            self.assertEqual(self.rows()['bubbles']['needs'], '')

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


class LogTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(mini_games.offer, None)
        mini_games.offer(True)
        self.path = self.directory / arcade.LOG

    def lines(self):
        return [json.loads(line) for line in self.path.read_text('utf-8').splitlines() if line]

    def test_every_round_is_logged_whether_reached_or_not(self):
        session, run = session_of('word_grid', self.directory)
        seed = run.seed                                             # (Play Again's page has the next one's)
        go_on(session)
        finish(session, 1100)
        go_on(session)
        finish(session, 100)
        goal = GAMES['word_grid'].target
        self.assertEqual([(one['game'], one['round'], one['score'], one['target'], one['reached']) for one in self.lines()],
                         [('word_grid', 1, 1100, goal(1), True), ('word_grid', 2, 100, goal(2), False)])
        self.assertEqual({one['seed'] for one in self.lines()}, {seed})

    def test_the_log_outlives_a_reset_a_restore_and_a_torn_line(self):
        store = ArcadeStore(self.directory)
        store.log(dict(score=1))
        with open(self.path, 'a', encoding='utf-8') as stream:
            stream.write('\n{"sco')
        store.keep_best('memory', 1, 5)
        store.reset()
        store.take({}, merge=False)
        store.log(dict(score=2))
        import sys
        tools = str(Path(__file__).resolve().parents[1] / 'tools')
        sys.path.insert(0, tools)
        self.addCleanup(sys.path.remove, tools)
        import round_scores
        self.assertEqual([one['score'] for one in round_scores.read(self.path.read_text('utf-8'))], [1, 2])

    def test_nothing_is_logged_unless_settings_ask(self):
        for value in (None, False):
            mini_games.offer(value)
            self.assertEqual(mini_games.offered(), value is None)
            ArcadeStore(self.directory).log(dict(score=1))
            self.assertFalse(self.path.exists())

    def test_a_round_with_the_test_channel_on_is_marked(self):
        with patch.object(mini_games, 'channel', True):
            ArcadeStore(self.directory).log(dict(score=1))
        self.assertTrue(self.lines()[0]['channel'])


class StoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_a_damaged_file_starts_afresh(self):
        path = self.directory / arcade.FILE
        for text in ('not json', '[]', '{"version": "x", "games": {}}', '{"version": 1, "games": []}'):
            path.write_text(text, 'utf-8')
            with self.subTest(text), self.assertLogs(level='WARNING'):
                store = ArcadeStore(self.directory)
                self.assertEqual(store.games, {})
                self.assertEqual(path.with_name(arcade.FILE + '.corrupt').read_text('utf-8'), text)      # (set aside)
                self.assertTrue(store.keep_best('memory', 1, 5))

    def test_a_file_that_cant_be_read_now_or_is_newer_is_left_alone(self):
        """Audit MINI-8: the next score was written over it, every other game's lost."""
        path = self.directory / arcade.FILE
        store = ArcadeStore(self.directory)
        store.keep_best('memory', 3, 500)
        kept, read = path.read_bytes(), Path.read_text
        run = dict(seed=1, round=2, total=160, dealt=9)

        def busy(self, *args, **options):
            if self == path:
                raise PermissionError(13, 'in use')
            return read(self, *args, **options)
        with patch.object(Path, 'read_text', busy), self.assertLogs(level='WARNING'):
            store.keep_run('jewels', run)
            self.assertFalse(store.keep_best('jewels', 2, 90))
            ArcadeStore(self.directory).take(dict(jewels=dict(best=dict(round=2, total=90))), merge=False)
        self.assertEqual(path.read_bytes(), kept)
        store.keep_run('jewels', run)                               # (readable again: kept again)
        again = ArcadeStore(self.directory)
        self.assertEqual((again.best('memory')['total'], again.run('jewels')), (500, run))
        newer = '{"version": 2, "games": {"memory": {"best": {"round": 3, "total": 500}}}}'
        path.write_text(newer, 'utf-8')
        with self.assertLogs(level='WARNING'):
            self.assertFalse(ArcadeStore(self.directory).keep_best('memory', 9, 900))
        self.assertEqual(path.read_text('utf-8'), newer)

    def test_scores_never_make_a_librarys_folder(self):
        """Audit MINI-6: Reset Scores on a device without SHS made its folder, and SHS could not be set up."""
        gone = self.directory / 'shs'
        ArcadeStore(gone).reset()
        with self.assertLogs(level='WARNING'):
            ArcadeStore(gone).keep_best('memory', 3, 500)
        self.assertFalse(gone.exists())

    def test_damaged_entries_are_left_out(self):
        (self.directory / arcade.FILE).write_text(json.dumps(dict(version=1, games=dict(
            word_grid=dict(best=dict(round='x', total=5), run=dict(seed=1, round=1, total=0, dealt=0)), other=dict(best=3)))), 'utf-8')
        store = ArcadeStore(self.directory)
        self.assertIsNone(store.best('word_grid'))
        self.assertIsNone(store.run('word_grid'))

    def test_reset_forgets_every_best_and_run(self):
        store = ArcadeStore(self.directory)
        store.keep_best('memory', 3, 500)
        store.keep_run('memory', dict(seed=1, round=2, total=160, dealt=9))
        store.reset()
        self.assertEqual(ArcadeStore(self.directory).games, {})

    def test_the_best_is_the_highest_total(self):
        store = ArcadeStore(self.directory)
        self.assertTrue(store.keep_best('memory', 3, 500))
        self.assertFalse(store.keep_best('memory', 4, 400))
        self.assertTrue(store.keep_best('memory', 3, 600))
        self.assertFalse(store.keep_best('jewels', 1, 0))
        self.assertEqual(ArcadeStore(self.directory).best('memory'), dict(round=3, total=600))


if __name__ == '__main__':
    unittest.main()
