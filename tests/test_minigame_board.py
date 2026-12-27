"""Playing the mini-games from what they show (minigame_board.py), over the test channel and by the scripted players."""
import importlib.util
import os
from pathlib import Path
import queue
import tempfile
from types import SimpleNamespace
import unittest

from exp_runtime.minigame_board import board, move
from test_arcade import go_on, session_of

SPEC = importlib.util.spec_from_file_location('endless_players', Path(__file__).parents[1] / 'tools' / 'endless_players.py')
players = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(players)


class BoardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def round_of(self, key):
        """A round's session, its opening page answered."""
        session, run = session_of(key, self.folder)
        players.deal(session, 3)
        while session.pending.name == 'message_panel':
            go_on(session)
        return session, run

    def test_a_grid_shows_its_letters_and_a_word_traced_scores(self):
        session, _ = self.round_of('word_grid')
        for _ in range(100):
            shown = board(session)
            if shown['ready'] and not shown['tutorial']:
                break
            if shown['tutorial']:
                move(session, 'press')
            session.tick(50)
        self.assertEqual((shown['kind'], [len(row) for row in shown['rows']]), ('word_grid', [4] * 4))
        words = [word.strip().upper() for word in shown['hint'].replace('|', '\n').split('\n') if word.strip()]
        path = next(path for path in (players.trace(shown['rows'], word, shown['lit']) for word in words) if path)
        move(session, 'cells', *path)
        session.tick(50)
        self.assertGreater(board(session)['score'], shown['score'])

    def test_memorys_letters_are_hidden_once_theyre_turned_over(self):
        session, _ = self.round_of('memory')
        seen = set()
        for _ in range(400):
            cells = board(session)['cells']
            letters = [cell for cell in cells if cell not in '.?x']
            seen.add('?' if '?' in cells else 'letter' if letters else '')
            if '?' in cells:
                self.assertEqual(letters, [])           # (a player has to remember them)
                break
            session.tick(33)
        self.assertLessEqual({'letter', '?'}, seen)

    def test_nothing_up_is_nothing_to_play(self):
        self.assertIsNone(board(SimpleNamespace(pending=None, engine=SimpleNamespace(nr_arena=None))))
        session, _ = session_of('memory', self.folder)
        self.assertIsNone(board(session))               # (the round's page is still to be answered)
        with self.assertRaises(ValueError):
            move(session, 'no such move')


class PlayerTests(unittest.TestCase):
    def test_a_better_player_scores_more(self):
        """Whole rounds, no art behind them; the same seeds, so the same result every time."""
        def total(key, level):
            score = 0
            for seed in range(3):
                with tempfile.TemporaryDirectory() as folder:
                    session, run = session_of(key, folder)
                    players.deal(session, seed)
                    game = players.Direct.__new__(players.Direct)
                    game.session, game.run = session, run
                    (_, points, _), = players.play(game, key, level, seed, 1)
                    score += points
            return score
        for key in ('memory', 'reflex', 'word_grid'):
            with self.subTest(game=key):
                self.assertGreater(total(key, 'expert'), total(key, 'casual'))


class HeldTests(unittest.TestCase):
    """`hold on` and `step`: the app's clock waits for a scripted player."""

    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime import test_channel
        self.channel = test_channel.TestChannel.__new__(test_channel.TestChannel)
        self.channel.requests, self.channel.held = queue.Queue(), False
        self.channel.job = self.channel.frames = None
        self.commands = test_channel.Commands
        self.ticks = []
        session = SimpleNamespace(pending=None, engine=SimpleNamespace(nr_arena=None))
        self.app = SimpleNamespace(tick=self.ticks.append, screen='game', game=SimpleNamespace(host_prompt=None, session=session))

    def ask(self, line):
        result = self.commands(self.channel, self.app).run(line)
        if hasattr(result, '__next__'):
            while True:
                try:
                    next(result)
                except StopIteration as done:
                    return done.value
        return result

    def test_time_stands_still_until_a_step(self):
        self.assertEqual(self.channel.elapsed(16), 16)
        self.assertFalse(self.ask('step 100')['ok'])        # (not held: the app's own clock runs)
        self.assertTrue(self.ask('hold on')['held'])
        self.assertEqual(self.channel.elapsed(16), 0)
        self.assertTrue(self.ask('step 100')['ok'])
        self.assertEqual((sum(self.ticks), max(self.ticks)), (100, 17))
        self.assertFalse(self.ask('step 0')['ok'])
        self.assertFalse(self.ask('hold off')['held'])
        self.assertEqual(self.channel.elapsed(16), 16)

    def test_a_move_that_cant_be_made_says_why(self):
        self.assertFalse(self.ask('move')['ok'])
        reply = self.ask('move press')
        self.assertFalse(reply['moved'])
        self.assertTrue(reply['why'])


if __name__ == '__main__':
    unittest.main()
