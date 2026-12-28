"""Display's Menu Text Size (owner, 2026-12-28; menu_text.py): the menus' text smaller or larger, apart from a story's."""
import os
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame

from exp_runtime import menu_text, text_size
from exp_runtime.desktop_episode_list_hd import TITLE_SIZE
import test_app_hd
import test_episode_list_hd
import test_pause_hd


class ScaleTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(menu_text.set_size, 'normal')

    def test_normal_hands_back_what_it_was_given(self):
        menu_text.set_size('normal')
        for points in (20, 25.5, 90):
            self.assertEqual((menu_text.px(points), menu_text.small(points), menu_text.tall(points)), (points,) * 3)
        self.assertEqual(menu_text.steps(), (1,))

    def test_small_keeps_the_small_print_and_rows_grow_less_than_their_text(self):
        menu_text.set_size('small')
        self.assertEqual(menu_text.small(18), 18)
        self.assertLess(menu_text.px(30), 30)
        self.assertTrue(menu_text.px(100) < menu_text.tall(100) < 100)
        menu_text.set_size('extra_large')
        self.assertGreater(menu_text.small(18), 18)
        self.assertTrue(100 < menu_text.tall(100) < menu_text.px(100))

    def test_a_page_too_tall_is_laid_out_smaller_and_the_setting_stays(self):
        menu_text.set_size('extra_large')
        self.assertEqual(menu_text.largest(lambda: True), 1.4)
        found = menu_text.largest(lambda: menu_text.scale() <= 1.22)
        self.assertTrue(1.1 < found <= 1.22)
        self.assertEqual(menu_text.largest(lambda: False), 1)
        self.assertEqual(menu_text.scale(), 1.4)
        with self.assertRaises(ValueError):
            with menu_text.at(1):
                raise ValueError
        self.assertEqual(menu_text.scale(), 1.4)
        self.assertTrue(menu_text.set_size('huge'))                 # (an unknown size is Normal)
        self.assertEqual(menu_text.size(), 'normal')

    def test_the_setting_is_kept_beside_text_size_and_never_synced(self):
        from exp_runtime.desktop_pause_hd import CHOICE_NAMES, OPTION_PAGE_KEYS
        from exp_runtime.menu import accepted_preferences, preference_defaults
        from exp_runtime.sync_flow import DEVICE_OPTIONS
        self.assertEqual(preference_defaults()['menu_text_size'], 'normal')
        self.assertEqual(accepted_preferences(dict(menu_text_size='large')), dict(menu_text_size='large'))
        self.assertEqual(accepted_preferences(dict(menu_text_size='huge')), {})
        self.assertIn('menu_text_size', DEVICE_OPTIONS)
        keys = OPTION_PAGE_KEYS['display']
        self.assertEqual(keys.index('menu_text_size'), keys.index('text_size') + 1)
        self.assertEqual(CHOICE_NAMES['menu_text_size'], text_size.NAMES)


class PageTests(unittest.TestCase):
    """The pause menu's pages, with the pause tests' stand-in art."""
    setUp = test_pause_hd.HdPauseTests.setUp
    commands = test_pause_hd.HdPauseTests.commands

    def layouts(self, screen):
        out = {}
        self.addCleanup(menu_text.set_size, 'normal')
        for size in text_size.SIZES:
            menu_text.set_size(size)
            self.menu.state = self.module.PauseState()
            self.menu.state.screen, self.menu.slide = screen, None
            self.settings['menu_text_size'] = menu_text.name()
            out[size] = self.commands()
        return out

    def test_every_page_keeps_its_rows_on_the_frame_at_each_size(self):
        for screen in ('pause', 'options', 'options:display', 'options:reading', 'options:sound', 'help'):
            shown = self.layouts(screen)
            normal = [command[:2] for _, command in shown['normal']]     # (a slider's has its track too)
            self.assertTrue(normal, screen)
            for size, buttons in shown.items():
                self.assertEqual([command[:2] for _, command in buttons], normal, (screen, size))
                for rect, command in buttons:
                    self.assertTrue(0 <= rect.top and rect.bottom <= 1024, (screen, size, command, rect))
        heights = {size: next(rect.height for rect, command in buttons if command[0] != 'pause_back')
                   for size, buttons in self.layouts('options').items()}
        self.assertTrue(heights['small'] < heights['normal'] < heights['large'] <= heights['extra_large'], heights)

    def test_a_line_is_drawn_once_while_it_shows(self):
        self.menu.scale = self.module.S
        renders = []
        font = SimpleNamespace(render=lambda text, _smooth, color: renders.append((text, color)) or pygame.Surface((4, 4)))
        first = self.menu.kept_line(font, 'A line', (1, 2, 3))
        self.assertIs(self.menu.kept_line(font, 'A line', (1, 2, 3)), first)
        self.assertIsNot(self.menu.kept_line(font, 'A line', (9, 9, 9)), first)       # (another colour: Dark Mode)
        for n in range(self.menu.LINES_KEPT):
            self.menu.kept_line(font, str(n), (1, 2, 3))
        self.assertEqual(len(self.menu._lines), self.menu.LINES_KEPT)
        self.assertIsNot(self.menu.kept_line(font, 'A line', (1, 2, 3)), first)       # (dropped: drawn again)

    def test_a_word_wider_than_its_line_is_broken_and_keeps_its_link(self):
        font = SimpleNamespace(size=lambda text: (len(text) * 10 * self.module.S, 20))
        address = 'www.example.com/' + 'a' * 40
        parts = self.menu.word_parts([(address, address)], 200, font)
        self.assertGreater(len(parts), 1)
        self.assertEqual(''.join(text for part in parts for text, _ in part), address)
        self.assertTrue(all(url == address for part in parts for _, url in part))
        self.assertTrue(all(sum(len(text) for text, _ in part) * 10 <= 200 for part in parts))
        short = [('short', None)]
        self.assertEqual(self.menu.word_parts(short, 200, font), [short])


class EpisodeListTests(unittest.TestCase):
    setUp = test_episode_list_hd.ListTests.setUp

    def test_a_long_title_takes_two_lines_at_every_size_and_none_is_cut(self):
        self.addCleanup(menu_text.set_size, 'normal')
        title = 'Side Stories: Fallon And Yeong Meet Again, Part 1'
        for size in text_size.SIZES:
            menu_text.set_size(size)
            points, lines = self.list.title_lines(title, 430)
            self.assertEqual(' '.join(lines), title, size)
            self.assertLessEqual(len(lines), 2)
            self.assertTrue(all(self.list.measure(line, points) <= 430 for line in lines))
            self.assertEqual(self.list.title_lines('Prom Night', 430)[1], ['Prom Night'])
        size = menu_text.px(TITLE_SIZE)                  # (one just too long shrinks by what it needs, on one line)
        points, lines = self.list.title_lines('Prom Night', self.list.measure('Prom Night', size) - 4)
        self.assertEqual(lines, ['Prom Night'])
        self.assertTrue(size - 3 <= points < size, points)

    def test_a_new_size_lays_the_list_out_afresh(self):
        self.addCleanup(menu_text.set_size, 'normal')
        entries, total = self.list.entries()
        menu_text.set_size('extra_large')
        larger, taller = self.list.entries()
        self.assertGreater(taller, total)
        self.assertEqual([entry[2:] for entry in larger], [entry[2:] for entry in entries])
        menu_text.set_size('normal')
        self.assertEqual(self.list.entries()[1], total)


class ChooserTests(unittest.TestCase):
    setUp = test_app_hd.AppScreenTests.setUp
    commands = test_app_hd.AppScreenTests.commands

    def test_the_choosers_pages_fit_at_every_size_with_a_gap_under_them(self):
        from exp_runtime import mini_games
        self.addCleanup(menu_text.set_size, 'normal')
        self.addCleanup(mini_games.offer, False)
        mini_games.offer(True)
        for screen in ('games', 'bulk', 'setup'):
            menu_text.set_size('normal')
            normal = self.commands(test_app_hd.app(self.root, screen=screen))
            for size in text_size.SIZES:
                menu_text.set_size(size)
                self.assertEqual(self.commands(test_app_hd.app(self.root, screen=screen)), normal, (screen, size))
                bottom = max(rect.bottom for rect, _ in self.screens.buttons)
                self.assertLessEqual(bottom, 1024 - (0 if size in ('small', 'normal') else 10), (screen, size))
                self.assertGreaterEqual(min(rect.height for rect, _ in self.screens.buttons), 44, (screen, size))

    def test_a_question_is_whole_at_every_size(self):
        self.addCleanup(menu_text.set_size, 'normal')
        layer = pygame.Surface((768 * self.screens.card.scale, 1024 * self.screens.card.scale), pygame.SRCALPHA)
        for size in text_size.SIZES:
            menu_text.set_size(size)
            self.screens.buttons = []
            self.screens.window(layer, 'Delete All Saves?', 'Every saved game is deleted. ' * 14, ['No', 'Delete'],
                                [('ask', 0), ('ask', 1)])
            self.assertEqual([command for _, command in self.screens.buttons], [('ask', 0), ('ask', 1)])
            self.assertTrue(all(0 <= rect.top and rect.bottom <= 1024 for rect, _ in self.screens.buttons), size)


if __name__ == '__main__':
    unittest.main()
