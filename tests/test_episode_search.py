"""Search in the episode lists (desktop_episode_search.py; ROADMAP 3.79)."""
import unittest
from types import SimpleNamespace
from unittest import mock

import pygame

from exp_runtime import graphics
from exp_runtime.application import Application
from exp_runtime.desktop_app_hd import AppCard
from exp_runtime.desktop_episode_list_hd import EpisodeChoice, SortMenu
from exp_runtime.desktop_episode_search import CLOSE, KEY, LONGEST, SEARCH, SearchInput, SearchKeyboard, accepted, matches, plain
from exp_runtime.gamepad import key_event
import test_episode_list_hd


def text(value):
    return SimpleNamespace(type=pygame.TEXTINPUT, text=value)


def key(code, button=None):
    return key_event(code, button)


class MatchingTests(unittest.TestCase):
    def test_case_accents_and_punctuation_do_not_matter(self):
        self.assertEqual(plain("Pre-Season: Emma's  CAFÉ"), 'pre season emmas cafe')
        for typed in ("emma's", 'EMMAS', 'cafe', 'season emma', 'café pre'):
            self.assertTrue(matches(plain(typed).split(), ["Pre-Season: Emma's Café"]), typed)
        self.assertFalse(matches(['emma', 'zoe'], ["Emma's Café", 'Zoe']))     # (one title holds them all)
        self.assertTrue(matches(['ball'], ['Football Season']))

    def test_plain_ascii_goes_the_short_way_to_the_same_words(self):
        for title in ("Pre-Season: Emma's `Big` Day (Part 2)!", '  A_B/c\t9 ', ''):
            self.assertEqual(plain(title), plain(title + ' \u2014'))

    def test_the_field_takes_no_double_space_and_a_line_of_text(self):
        self.assertEqual(accepted('', '  ab\n  c'), 'ab c')
        self.assertEqual(accepted('ab ', ' c'), 'c')
        self.assertEqual(len(accepted('', 'x' * 99)), LONGEST)


class SearchTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        test_episode_list_hd.ListTests.setUp(self)
        self.model.list_title = 'Episodes'
        self.list.card = AppCard()
        self.list.strings, self.list.draw_button = (lambda: {}), (lambda *_args, **_options: None)
        self.list.show_restore = False

    def titles(self):
        return [r['titles'][0] for row in self.list.shown_rows() for r in row.episodes]

    def search(self, typed):
        self.list.search_command(SEARCH)
        self.assertTrue(self.list.search_event(text(typed)))

    def test_typing_leaves_what_matches_under_its_headers_folded_or_not(self):
        whole = self.titles()
        self.list.expanded.clear()
        self.list.scroll_y = 20
        self.search('e2')
        found = [t for t in whole if 'E2' in t]
        self.assertEqual(self.titles(), found)
        entries = self.list.entries()[0]
        self.assertEqual([e[3]['titles'][0] for e in entries if e[3] is not None], found)
        self.assertEqual(len([e for e in entries if e[3] is None]), 1)
        self.assertEqual(self.list.scroll_y, 0)
        self.assertTrue(self.list.close_search())
        self.assertEqual((self.titles(), self.list.search), (whole, None))
        self.assertFalse(self.list.close_search())

    def test_a_long_list_prepares_its_titles_once(self):
        # (audit NEW-3: past `plain`'s cache every letter prepared all of them again)
        from exp_runtime import desktop_episode_search as search
        self.search('p')
        self.titles()
        plain.cache_clear()
        with mock.patch.object(search, 'plain', side_effect=plain) as prepared:
            self.assertTrue(self.list.search_event(text('a')))
            self.titles()
        self.assertEqual({call.args[0] for call in prepared.call_args_list} - {'p', 'pa'}, set())

    def test_erasing_and_nothing_found(self):
        self.search('zz')
        self.assertEqual(self.titles(), [])
        self.list.draw(backdrop=False)
        self.assertIsNone(self.list.key(pygame.K_DOWN))
        for _ in range(3):
            self.assertTrue(self.list.search_event(key(pygame.K_BACKSPACE)))
        self.assertEqual(self.list.search.query, '')
        self.assertEqual(len(self.titles()), len(self.model.by_id))

    def test_keys_type_until_enter_and_then_are_the_lists_again(self):
        self.search('e1')
        for code in (self.list.SORT_KEY, self.list.INFO_KEY, pygame.K_f, pygame.K_SPACE):
            self.assertTrue(self.list.search_event(key(code)))      # (letters, not shortcuts)
        self.assertTrue(self.list.search_event(key(pygame.K_RETURN)))
        self.assertFalse(self.list.search.typing)
        first = self.list.shown_rows()[0].episodes[0]['id']
        self.assertEqual((self.list.keyboard, self.list.selected), (True, first))
        self.assertFalse(self.list.search_event(key(pygame.K_RETURN)))
        self.assertEqual(self.list.key(pygame.K_RETURN), ('tile', first))
        self.assertEqual(self.list.key(pygame.K_f), SEARCH)         # (back to the field)

    def test_the_arrows_pick_a_row_while_typing(self):
        self.search('e1')
        self.assertFalse(self.list.search_event(key(pygame.K_DOWN)))
        self.list.key(pygame.K_DOWN)
        self.assertFalse(self.list.search_event(key(pygame.K_RETURN)))
        self.assertEqual(self.list.key(pygame.K_RETURN)[0], 'tile')

    def test_the_magnifier_the_field_and_its_x_are_buttons(self):
        self.list.draw(backdrop=False)
        at = {command: rect.center for rect, command in self.list.hits}

        def tap(command):
            self.list.pointer_down(at[command])
            return self.list.pointer_up(at[command])
        self.assertEqual(tap(SEARCH), SEARCH)
        whole = self.list.list_area()
        self.list.search_command(SEARCH)
        self.assertEqual(self.list.list_area().bottom, whole.bottom)
        self.assertEqual(self.list.list_area().top, whole.top + self.list.search_height())
        self.list.draw(backdrop=False)
        at = {command: rect.center for rect, command in self.list.hits}
        self.assertEqual(tap(CLOSE), CLOSE)
        self.list.search_command(CLOSE)
        self.assertIsNone(self.list.search)

    def test_a_gliding_list_is_caught_by_its_rows_but_its_buttons_answer(self):
        self.list.draw(backdrop=False)
        for at, answer in ((next(rect.center for rect, command in self.list.hits if command == SEARCH), SEARCH),
                           (next(rect.center for rect, command in self.list.hits if command[0] == 'tile'), None)):
            self.list.fling.velocity = (1.,)
            self.list.pointer_down(at)
            self.assertFalse(self.list.fling.moving)
            self.assertEqual(self.list.pointer_up(at), answer)

    def test_a_found_group_does_not_fold(self):
        self.search('e1')
        self.list.draw(backdrop=False)
        rect, command = next(hit for hit in self.list.hits if hit[1][0] == 'toggle')
        before = set(self.list.expanded)
        self.list.pointer_down(rect.center)
        self.assertIsNone(self.list.pointer_up(rect.center))
        self.assertEqual(self.list.expanded, before)

    def test_a_controller_types_on_drawn_keys(self):
        self.assertFalse(self.list.search_event(key(pygame.K_TAB, 'back')))
        self.list.search_command(self.list.key(pygame.K_TAB))
        whole = self.list.list_area().height
        keys = self.list.search.keyboard
        self.assertNotIn('shift', [name for name, _ in keys.keys])
        for button, code in (('south', pygame.K_RETURN), ('right', pygame.K_RIGHT), ('south', pygame.K_RETURN)):
            self.assertTrue(self.list.search_event(key(code, button)))
        self.assertEqual(self.list.search.query, 'qw')
        self.assertTrue(self.list.search_event(key(pygame.K_BACKSPACE, 'west')))
        self.assertEqual(self.list.search.query, 'q')
        self.list.draw(backdrop=False)
        self.assertEqual(len([1 for _, command in self.list.hits if command[0] == KEY]), len(keys.keys))
        self.list.set_query('')
        done = next(i for i, (name, _) in enumerate(keys.keys) if name == 'done')
        self.list.search_command((KEY, done))
        self.assertFalse(self.list.search.typing)
        self.assertTrue(self.list.keyboard)
        self.assertGreater(self.list.list_area().height, whole)     # (the keys gone, the rows have their room)

    def test_a_finger_on_the_list_puts_the_keyboard_away(self):
        self.search('e')
        self.list.draw(backdrop=False)
        area = self.list.list_area()
        with mock.patch.object(graphics, 'touch_screen', True):
            self.assertTrue(self.list.wants_text())
            self.list.pointer_down(area.center)
            self.list.pointer_move((area.centerx, area.centery - 60))
            self.list.pointer_up((area.centerx, area.centery - 60))
            self.assertFalse(self.list.wants_text())
            self.list.search_command(SEARCH)
            self.assertTrue(self.list.wants_text())
        self.list.alert = SortMenu(None)
        self.assertFalse(self.list.wants_text())
        self.assertFalse(self.list.search_event(text('x')))

    def test_tick_lists_locked_lists_and_the_restore_list_have_none(self):
        self.assertTrue(self.list.searchable())
        self.list.choosing = EpisodeChoice('Delete Episodes', 'Delete', ())
        self.assertFalse(self.list.searchable())
        self.list.search_command(SEARCH)
        self.assertIsNone(self.list.search)
        self.list.choosing, self.list.locked = None, {}
        self.assertFalse(self.list.searchable())
        self.list.locked, self.list.show_restore = None, True
        self.assertFalse(self.list.searchable())

    def test_entering_the_list_again_shows_it_whole(self):
        self.search('e1')
        self.list.enter(None)
        self.assertIsNone(self.list.search)

    def test_text_input_follows_the_field(self):
        calls, taker = [], SearchInput()
        with mock.patch.object(pygame.key, 'start_text_input', lambda: calls.append('on')), \
                mock.patch.object(pygame.key, 'stop_text_input', lambda: calls.append('off')):
            taker.tick(self.list)
            self.search('e')
            taker.tick(self.list)
            taker.tick(self.list)
            taker.tick(self.list, blocked=True)
            taker.tick(self.list)
            taker.again()
            taker.tick(None)                # (another screen, which turned it off itself: a story may want it on)
        self.assertEqual(calls, ['on', 'off', 'on', 'on'])

    def test_the_field_is_placed_below_a_status_bar(self):
        placed = []
        app = SimpleNamespace(screen='picker', picker=self.list, app_screens=None, viewport=pygame.Rect(0, 0, 1080, 2400))
        with mock.patch.object(pygame.key, 'set_text_input_rect', placed.append):
            Application.place_text_input(app)
            self.assertEqual(placed, [])
            self.search('e')
            Application.place_text_input(app)
            self.list.close_search()
            Application.place_text_input(app, SimpleNamespace(entry=object()))      # (Edit Names' field)
        self.assertEqual(placed, [pygame.Rect(108, 480, 864, 120)] * 2)

    def test_back_closes_the_search_before_the_list(self):
        left = []
        app = SimpleNamespace(message='', screen='picker', picker=self.list, choice_kind=None, shell=None,
                              app_options_open=lambda: False, app_screens=None, history=['main'], library=object(),
                              show=lambda screen, remember: left.append(screen), browser_return=None)
        app.picker_covered = lambda: Application.picker_covered(app)
        self.search('e')
        Application.back(app)
        self.assertEqual((self.list.search, left), (None, []))
        Application.back(app)
        self.assertEqual(left, ['main'])


if __name__ == '__main__':
    unittest.main()
