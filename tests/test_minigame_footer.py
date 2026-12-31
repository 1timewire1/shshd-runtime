"""The bottom bar's line of instructions in the translated mini-games (minigame_footer)."""
import unittest
from types import SimpleNamespace as NS

from exp_runtime.minigame_footer import LINES, footer
from exp_runtime.nr_arena import NRArena, PICTURE, TEXT
from exp_runtime.shs11_games import MemoryGame, PLAY, TIME_UP
from exp_runtime.x360_puzzle import SHOWING_SCORE, JewelPuzzle


class Draw:
    @staticmethod
    def below(n):
        return 0


def line(name, game=None, kind='mouse', **action):
    key = 'nr_arena' if name.startswith('arena_') else name
    return footer(NS(**{key: game}), NS(name=name, **action), kind)


class MinigameFooterTests(unittest.TestCase):
    def test_each_input_has_its_words(self):
        for name in LINES:
            said = {kind: line(name, NS(phase=''), kind) for kind in ('touch', 'mouse', 'controller')}
            for kind, text in said.items():
                self.assertTrue(text and not set(text) & set('{|}'), (name, kind, text))
                self.assertLessEqual(len(text), 46, text)          # (one line of the bar)
        self.assertEqual(line('brew_catch', NS(), 'touch'), 'Tap to change direction')
        self.assertEqual(line('brew_catch', NS(), 'mouse'), 'Click to change direction')
        self.assertTrue(line('brew_catch', NS(), 'controller').startswith('Press '))

    def test_a_game_that_is_gone_or_has_no_line_has_none(self):
        self.assertEqual(line('x360_slot'), '')
        self.assertEqual(line('claire_round', NS()), '')
        self.assertEqual(line('hss_bubbles', NS()), '')

    def test_jewel_puzzle_asks_to_go_on_at_its_score(self):
        game = JewelPuzzle.dealt(Draw)
        self.assertIn('join 4', line('x360_puzzle', game))
        game.phase = SHOWING_SCORE
        self.assertEqual(line('x360_puzzle', game), 'Click to continue')

    def test_new_rules_games_by_what_their_ring_holds(self):
        arena = NRArena.opened(False, True)
        self.assertEqual(line('arena_entrance', arena), '')
        self.assertEqual(line('arena_frame', arena), '')            # nothing dealt yet
        arena.slots = [1, 2, 3, 4]
        arena.item_kind = TEXT
        self.assertEqual(line('arena_frame', arena), 'Click when the right one passes')
        arena.item_kind = PICTURE
        self.assertEqual(line('arena_frame', arena), 'Click when a good one passes')
        arena.keypad = True
        self.assertEqual(line('arena_frame', arena), 'Click the items in the order shown')
        self.assertEqual(line('arena_menu', arena), 'Click an option')
        arena.time_up = 1
        self.assertEqual(line('arena_frame', arena), '')

    def test_new_rules_page_says_continue_once_it_can(self):
        arena = NRArena.opened(False, True)
        arena.open_info()
        self.assertEqual(line('arena_info', arena), '')
        arena.info_ms = 60000
        self.assertTrue(arena.info_ready)
        self.assertEqual(line('arena_info', arena), 'Click to continue')

    def test_memory_follows_its_round(self):
        rounds = [['car', 'CAR', 30, 10, 400, 9000]]
        game = MemoryGame.opened(rounds, 60, 100, tutorial=True)
        self.assertEqual(line('shs11_memory', game), 'Click to continue')
        game = MemoryGame.opened(rounds, 60, 100)
        game._begin_round(Draw)
        self.assertEqual(line('shs11_memory', game), 'Remember where the letters go')
        game.phase = PLAY
        self.assertEqual(line('shs11_memory', game), 'Click the boxes that hid the letters')
        game.phase = TIME_UP
        self.assertEqual(line('shs11_memory', game), '')

    def test_reflex_waits_for_its_marker_in_the_tutorial(self):
        for tutorial, wait, phase, want in ((True, 0, '', 'Click to continue'), (True, 5, '', ''),
                                            (False, 0, PLAY, 'Click the good icons and avoid the bad'), (False, 0, TIME_UP, '')):
            self.assertEqual(line('shs11_reflex', NS(tutorial=tutorial, wait_ms=wait, phase=phase)), want)


if __name__ == '__main__':
    unittest.main()
