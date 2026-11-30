"""The game chooser's row of games slides sideways (owner, 2026-11-30): every game in one row, the next one peeking in at
the right edge, dragged, wheeled or brought in by a controller's focus; a drag isn't a tap. All Games still lists all."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame


def addon_games(base, count):
    return [dict(key=f'{base}/g{index}', sub=f'g{index}', short=f'Game {index}', base=base, picture=None, smooth=True,
                 imported=float(index)) for index in range(count)]


def app(root, games=4, **values):
    extra = addon_games('shs', games)
    defaults = dict(screen='games', pressed=None, busy=False, message='', update_prompt=None, file_picker=None,
                    selected_game='shs', game_title='SHSHD Runtime', can_quit=True, job_kind=None, progress_text='',
                    focus=None, focus_index=0, transition_direction=1, fixed_window=False,
                    library_path=lambda key: Path(root) / key, settings=SimpleNamespace(played={}),
                    chooser_games=lambda base: extra if base == 'shs' else [])
    defaults.update(values)
    return SimpleNamespace(**defaults)


class ChooserRowTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((1, 1))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        from exp_runtime.desktop_app_hd import AppScreens
        self.screens = AppScreens()

    def draw(self, state):
        self.screens.slide = self.screens.last = None
        self.screens.draw(state)
        return self.screens.buttons

    def tiles(self, buttons):
        return [(rect, command) for rect, command in buttons if command[0] == 'choose_game']

    def test_every_game_is_in_the_row_and_the_next_peeks_in(self):
        buttons = self.draw(app(self.root, games=4))                    # SHS, CoD and four add-on games
        tiles = self.tiles(buttons)
        self.assertEqual(len(tiles), 6)
        area = self.screens.row_area
        shown = [rect for rect, _ in tiles if rect.width > 0]
        self.assertEqual(len(shown), 5)                                 # four whole and the fifth's edge
        self.assertTrue(all(area.contains(rect) for rect in shown))
        self.assertLess(shown[-1].width, shown[0].width / 2)
        self.assertGreater(self.screens.row_max, 0)
        self.assertIn(('all_games',), [command for _, command in buttons])
        # (the buttons under one row, however many games: g54, 2026-11-30, three grid lines' worth lower, off the card)
        first_action = next(rect for rect, command in buttons if command == ('all_games',))
        self.assertLess(first_action.top - area.bottom, 20)

    def test_four_games_fill_the_row_and_nothing_slides(self):
        buttons = self.draw(app(self.root, games=2))
        widths = [rect.width for rect, _ in self.tiles(buttons)]
        self.assertEqual(len(widths), 4)
        self.assertEqual(self.screens.row_max, 0)
        self.assertNotIn(('all_games',), [command for _, command in buttons])
        self.assertFalse(self.screens.row_wheel(0, -1, self.screens.row_area.center))

    def test_a_drag_slides_the_row_to_its_end_and_is_no_tap(self):
        self.draw(app(self.root, games=4))
        area = self.screens.row_area
        start = (area.right - 40, area.centery)
        self.assertFalse(self.screens.row_down(start))                  # (a press: a tap unless it moves)
        self.assertFalse(self.screens.row_move((start[0] - 5, start[1])))   # (under the threshold: still a tap)
        self.assertTrue(self.screens.row_move((start[0] - 400, start[1])))
        self.assertTrue(self.screens.row_up())
        self.assertEqual(self.screens.row_x, self.screens.row_max)      # (stopped at the end)
        self.screens.draw(app(self.root, games=4))                      # (the chooser still: drawn slid)
        tiles = self.tiles(self.screens.buttons)
        self.assertEqual(tiles[-1][0].right, area.right)                # the last game whole at the right edge
        self.assertEqual(tiles[0][0].width, 0)                          # SHS slid out

    def test_a_press_off_the_row_and_a_still_press_are_taps(self):
        self.draw(app(self.root, games=4))
        self.assertFalse(self.screens.row_down((10, 10)))
        self.assertFalse(self.screens.row_up())
        point = self.screens.row_area.center
        self.screens.row_down(point)
        self.assertFalse(self.screens.row_up())

    def test_the_wheel_slides_it_and_focus_brings_a_game_in(self):
        self.draw(app(self.root, games=4))
        self.assertTrue(self.screens.row_wheel(0, -2, self.screens.row_area.center))
        self.assertGreater(self.screens.row_x, 0)
        self.screens.row_x = 0.
        self.screens.draw(app(self.root, games=4, focus='buttons', focus_index=5))
        tiles = self.tiles(self.screens.buttons)
        self.assertEqual(tiles[5][0].right, self.screens.row_area.right)   # the sixth game, focused, in view

    def test_the_row_starts_over_each_time_the_chooser_opens(self):
        self.draw(app(self.root, games=4))
        self.screens.row_x = self.screens.row_max
        self.screens.draw(app(self.root, games=4))                      # (still the chooser: it stays slid)
        self.assertEqual(self.screens.row_x, self.screens.row_max)
        self.screens.draw(app(self.root, games=4, screen='bulk'))
        self.screens.draw(app(self.root, games=4))                      # (back from Bulk Import: from the start)
        self.assertEqual(self.screens.row_x, 0)

    def test_the_app_gives_the_row_its_drags_and_not_the_tap(self):
        from exp_runtime.application import Application
        screens = SimpleNamespace(row_down=mock.Mock(return_value=False), row_move=mock.Mock(return_value=True),
                                  row_up=mock.Mock(return_value=True))
        host = SimpleNamespace(screen='games', app_screens=screens, busy=False, message='', update_prompt=None)
        self.assertFalse(Application._chooser_row(host, 'down', (1, 2)))
        self.assertTrue(Application._chooser_row(host, 'move', (1, 2)))
        self.assertTrue(Application._chooser_row(host, 'up', (1, 2)))
        host.message = 'Added 3 episodes.'
        self.assertFalse(Application._chooser_row(host, 'move', (1, 2)))  # (a card over it: its OK takes the tap)
        host.message, host.screen = '', 'bulk'
        self.assertFalse(Application._chooser_row(host, 'up', (1, 2)))


if __name__ == '__main__':
    unittest.main()
