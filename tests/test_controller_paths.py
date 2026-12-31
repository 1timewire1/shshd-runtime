"""ROADMAP 3.74 stage 1 (reference/CONTROLLER_PLAN.md, 2026-12-17): the windows and menus a controller couldn't work.
A controller arrives as keys (gamepad.py): confirm Enter, B Escape, the left button Backspace, the D-pad the arrows."""
import os
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame


def key(code):
    return pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode='')


class ChooserWindowTests(unittest.TestCase):
    """G4: the chooser's Options windows (Reset Settings, Delete Library, Which Game?...): Enter pressed the first
    button, so a key could never press the second."""

    def options(self, ask):
        from exp_runtime.desktop_app_hd import AppOptions
        options = AppOptions.__new__(AppOptions)
        options.app = SimpleNamespace(_click_sound=lambda: None)
        options.ask, options.ask_focus = ask, (None, None)
        return options

    def test_the_arrows_reach_the_second_button_and_enter_presses_it(self):
        done = []
        options = self.options(('Reset Settings?', 'Text', ('No', 'Reset'), (None, lambda: done.append('reset'))))
        options.ask_event(key(pygame.K_RETURN), None)                 # nothing highlighted: shows the first
        self.assertEqual((options.ask_focused(), done), (0, []))
        options.ask_event(key(pygame.K_RIGHT), None)
        self.assertEqual(options.ask_focused(), 1)
        options.ask_event(key(pygame.K_RIGHT), None)                  # (stays on the last)
        options.ask_event(key(pygame.K_RETURN), None)
        self.assertEqual((done, options.ask), (['reset'], None))

    def test_a_window_with_one_button_takes_enter_at_once(self):
        options = self.options(('Settings Reset', 'Text', ('OK',), (None,)))
        options.ask_event(key(pygame.K_RETURN), None)
        self.assertIsNone(options.ask)

    def test_the_highlight_belongs_to_its_window(self):
        options = self.options(('A?', 'Text', ('No', 'Yes'), (None, None)))
        options.ask_event(key(pygame.K_LEFT), None)                   # (Left first: the last button)
        self.assertEqual(options.ask_focused(), 1)
        options.ask = ('B?', 'Text', ('No', 'Yes'), (None, None))      # a new window: nothing highlighted
        self.assertIsNone(options.ask_focused())

    def test_escape_presses_only_a_first_button_that_declines(self):
        done = []
        options = self.options(('Which Game?', 'Text', ('Skip', 'Cause of Death'),
                                (lambda: done.append('skip'), lambda: done.append('cod'))))
        options.ask_event(key(pygame.K_ESCAPE), None)
        self.assertEqual((done, options.ask), (['skip'], None))         # (Skip still adds the rest)
        options.ask = ('Back Up Progress', 'Text', ('Combined', 'Separate'),
                       (lambda: done.append('combined'), lambda: done.append('separate')))
        options.menu = SimpleNamespace(back=lambda: self.fail('the page stays'))
        self.assertTrue(options.step_back())                           # (Escape reaches it as Back)
        self.assertEqual((done, options.ask), (['skip'], None))         # closed, nothing backed up


class UpdatePromptTests(unittest.TestCase):
    """G7: the HD main menu's Update Available: every key meant No."""

    def app(self):
        from exp_runtime.application import Application
        done = []
        app = SimpleNamespace(screen='main', main_exit_ms=None, update_prompt=SimpleNamespace(version='9.9'),
                              shell=object(), prompt_focus=None, command=done.append,
                              shell_prompt=[(pygame.Rect(0, 0, 10, 10), ('update_no',)),
                                            (pygame.Rect(20, 0, 10, 10), ('update_yes',))])
        return app, done, lambda code: Application.handle_event(app, key(code))

    def test_right_then_enter_says_yes(self):
        app, done, press = self.app()
        press(pygame.K_RIGHT)
        self.assertEqual(app.prompt_focus, ('update_no',))              # the first press shows the first
        press(pygame.K_RIGHT)
        press(pygame.K_RETURN)
        self.assertEqual(done, [('update_yes',)])

    def test_enter_with_nothing_highlighted_and_escape_say_no(self):
        app, done, press = self.app()
        press(pygame.K_RETURN)
        press(pygame.K_ESCAPE)
        self.assertEqual(done, [('update_no',), ('update_no',)])


class EpisodeListTests(unittest.TestCase):
    """G5 (X opens Sort), G10 (a locked game's Add Content and rows), G11 (B closes the card or menu first)."""

    def lister(self, **extra):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        lister = HdEpisodeList.__new__(HdEpisodeList)
        lister.model = SimpleNamespace(sort='reading', rows=[SimpleNamespace(key='all', title='')])
        lister.choosing = lister.locked = lister.alert = lister.popup = None
        lister.show_restore, lister.keyboard, lister.expanded, lister.act_focus = False, False, set(), False
        lister.selected = None
        lister.row_episodes = lambda row: [{'id': 'a'}, {'id': 'b'}]
        lister.reveal = lambda record_id: None
        lister.__dict__.update(extra)
        return lister

    def test_the_left_button_opens_and_closes_the_sort_menu(self):
        from exp_runtime.desktop_episode_list_hd import SORT_MENU, SortMenu
        lister = self.lister()
        self.assertEqual(lister.key(pygame.K_BACKSPACE), SORT_MENU)
        lister.alert = SortMenu('reading')
        self.assertEqual(lister.key(pygame.K_BACKSPACE), ('dismiss',))

    def test_a_locked_games_add_content_is_below_its_last_row(self):
        from exp_runtime.desktop_episode_list_hd import CHOICE_ACT
        lister = self.lister(locked={'a': 'Needs the add-on.', 'b': 'Needs the add-on.'}, model=SimpleNamespace(
            sort=None, rows=[SimpleNamespace(key='all', title='')]))
        lister.key(pygame.K_DOWN)                                       # (the first press shows the first row)
        self.assertEqual(lister.key(pygame.K_RETURN), ('tile', 'a'))
        lister.key(pygame.K_DOWN)
        lister.key(pygame.K_DOWN)                                       # past the last row
        self.assertTrue(lister.act_focus)
        self.assertEqual(lister.key(pygame.K_RETURN), CHOICE_ACT)
        lister.key(pygame.K_UP)
        self.assertFalse(lister.act_focus)

    def test_enter_on_a_locked_row_says_what_it_needs(self):
        from exp_runtime import desktop_app_hd
        screens = desktop_app_hd.AppScreens.__new__(desktop_app_hd.AppScreens)
        picker = SimpleNamespace(key=lambda code: ('tile', 'a'), locked={'a': 'Needs the add-on.'}, alert=None)
        screens.app = SimpleNamespace(_click_sound=lambda: None, message='')
        screens.choice = SimpleNamespace(picker=picker, kind=None, missing={'key': 'x'})
        screens.choice_event(key(pygame.K_RETURN))
        self.assertEqual(screens.app.message, 'Needs the add-on.')

    def test_back_closes_an_info_card_before_the_list(self):
        from exp_runtime.application import Application
        left = []
        from exp_runtime.desktop_episode_picker import HdEpisodePicker
        info = SimpleNamespace(under=None)
        picker = SimpleNamespace(alert=SimpleNamespace(under=info), popup=None, pressed=None)    # (its mini-games, over it)
        picker.close_alert = lambda: HdEpisodePicker.close_alert(picker)
        app = SimpleNamespace(message='', screen='choice', shell=None, choice_kind=None,
                              app_options_open=lambda: False,
                              app_screens=SimpleNamespace(choice=SimpleNamespace(picker=picker),
                                                          leave_choice=lambda: left.append(True)))
        Application.back(app)
        self.assertEqual((picker.alert, left), (info, []))
        Application.back(app)
        self.assertEqual((picker.alert, left), (None, []))
        Application.back(app)
        self.assertEqual(left, [True])


class PauseLinkTests(unittest.TestCase):
    """G13: Help & About's links and History's choices took only a tap."""

    def test_left_and_right_reach_a_pages_links(self):
        from exp_runtime.desktop_pause_hd import HdPauseMenu, PauseState
        menu = HdPauseMenu.__new__(HdPauseMenu)
        menu.state, menu.scroll_rows = PauseState(), False
        menu.buttons = [(pygame.Rect(0, 0, 1, 1), ('pause_back',)), (pygame.Rect(0, 0, 1, 1), ('pause_scroll',)),
                        (pygame.Rect(0, 0, 1, 1), ('pause_link', 'https://example.invalid/'))]
        menu.key(pygame.K_RIGHT)
        menu.key(pygame.K_RIGHT)
        self.assertEqual(menu.key(pygame.K_RETURN), ('pause_link', 'https://example.invalid/'))
        menu.state.max_scroll = 100
        menu.key(pygame.K_DOWN)                                         # Down still scrolls the page
        self.assertEqual(menu.state.scroll, 40)


if __name__ == '__main__':
    unittest.main()
