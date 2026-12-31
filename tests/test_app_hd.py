"""This player's own screens in HD (desktop_app_hd.py, owner 2026-10-30): drawn without any game's art, with the SD
screens' commands as buttons in frame points."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame

from exp_runtime import mini_games


def app(root, **values):
    defaults = dict(screen='games', pressed=None, busy=False, message='', update_prompt=None, file_picker=None,
                    selected_game='shs', game_title='SHSHD Runtime', can_quit=True, job_kind=None, progress_text='',
                    focus=None, focus_index=0, transition_direction=1, fixed_window=False,
                    library_path=lambda key: Path(root) / key)
    defaults.update(values)
    return SimpleNamespace(**defaults)


class AppScreenTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((1, 1))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        from exp_runtime.desktop_app_hd import AppScreens
        self.screens = AppScreens()

    def commands(self, state):
        self.screens.slide = self.screens.last = None             # no slide from the screen drawn before
        canvas = self.screens.draw(state)
        self.assertEqual(canvas.get_size(), (768 * self.screens.card.scale, 1024 * self.screens.card.scale))
        return [command for _, command in self.screens.buttons]

    def test_each_screen_offers_the_sd_screens_commands(self):
        # (with the HD chooser's own All Episodes: ROADMAP 3.68, and Mini-Games: 3.81)
        self.assertEqual(self.commands(app(self.root)), [('choose_game', 'shs'), ('choose_game', 'cod'),
                                                         ('all_episodes',), ('mini_games',), ('bulk',), ('options',)])
        mini_games.offer(False)                         # (settings.json's hidden switch: mini_games.py)
        self.addCleanup(mini_games.offer, None)
        self.assertEqual(self.commands(app(self.root))[2:], [('all_episodes',), ('bulk',), ('options',)])
        self.assertEqual(self.commands(app(self.root, screen='bulk')), [('back',), ('browse', 'bulk')])
        self.assertEqual(self.commands(app(self.root, screen='setup')), [('back',), ('browse', 'apk'),
                                                                         ('browse', 'library')])
        rects = [rect for rect, _ in self.screens.buttons]
        self.assertTrue(all(0 <= r.left and r.right <= 768 and 0 <= r.top and r.bottom <= 1024 for r in rects))

    def test_the_backup_question_names_mini_game_scores_only_while_they_are_offered(self):
        from exp_runtime.desktop_app_hd import AppOptions
        options = object.__new__(AppOptions)
        options.app = SimpleNamespace(games_with_libraries=lambda: ['shs', 'cod'])
        options.back_up()
        self.assertIn('Decision Trees, mini-game scores and names of', options.ask[1])
        mini_games.offer(False)
        self.addCleanup(mini_games.offer, None)
        options.back_up()
        self.assertNotIn('mini-game', options.ask[1])

    def minigames(self, *rows, view=('endless',), **values):
        """The Mini-Games page, on its Endless list unless `view` says."""
        self.screens.minigame_view = view
        values.setdefault('replay_rows', lambda: [])
        values.setdefault('round_names', lambda game, record: {})
        self.screens.app = state = app(self.root, screen='minigames', library=None, shell=None, focus_command=None,
                   start_minigame=lambda key: self.started.append(key),
                   minigame_rows=lambda: [dict(dict(title=row['key'].title(), needs='', best=None, run=None), **row)
                                          for row in rows], **values)
        return state

    def test_the_mini_games_page_is_kept_between_frames(self):
        from unittest import mock
        from exp_runtime.desktop_app_hd import AppCard
        state = self.minigames(*(dict(key=f'g{n}') for n in range(14)), dict(key='run', run=dict(round=2, total=90)))
        draw = lambda: self.screens.draw(state).copy()
        first = draw()
        with mock.patch.object(AppCard, 'row', side_effect=AssertionError('a row drawn again')), \
                mock.patch.object(AppCard, 'panel', side_effect=AssertionError('the card drawn again')):
            self.assertEqual(draw().get_buffer().raw, first.get_buffer().raw)
        buttons = list(self.screens.buttons)
        self.screens.minigame_list.at = 60.
        moved = draw()                                          # (scrolled: the rows, and their buttons, with it)
        self.assertNotEqual(moved.get_buffer().raw, first.get_buffer().raw)
        self.assertEqual(self.screens.buttons[3][0].y, buttons[3][0].y - 60)
        self.screens.minigame_list.at = 0.
        self.assertEqual(draw().get_buffer().raw, first.get_buffer().raw)
        state.pressed = ('mini_game', 'g1')
        self.assertNotEqual(draw().get_buffer().raw, first.get_buffer().raw)
        state.pressed, self.screens.minigame_ask = None, 'run'
        asked = draw()
        self.assertEqual([command[0] for _, command in self.screens.buttons], ['play_mini_game'] * 2)
        self.assertEqual(draw().get_buffer().raw, asked.get_buffer().raw)       # (dimmed once, not again each frame)
        self.screens.minigame_ask = None
        self.assertEqual(draw().get_buffer().raw, first.get_buffer().raw)

    def test_a_long_mini_games_list_fills_a_tall_screen(self):
        from exp_runtime.desktop_app_hd import ROW
        height, bar = 1700, 60
        tall = dict(menu_frame=lambda: (768, height), menu_top_pad=lambda h: bar, menu_bottom_pad=lambda h: 0)

        def shown(count):
            self.screens.slide = self.screens.last = None
            self.screens.draw(self.minigames(*(dict(key=f'g{n}') for n in range(count)), **tall))
            return self.screens.minigame_kept['area']
        area = shown(20)
        margin = height - area.bottom                       # (the buttons under a full one)
        self.assertGreater(area.bottom, height - 120)
        self.assertGreaterEqual(area.height, 11 * ROW)
        self.assertAlmostEqual(self.screens.dy - self.screens.lift, bar)        # (up to the status bar, no further)
        few = shown(3)
        self.assertEqual((few.height, self.screens.lift), (3 * ROW, 0))         # (a short one stays in the middle)
        for count in range(6, 20):
            area = shown(count)
            if self.screens.lift and self.screens.dy - self.screens.lift > bar + 1:     # (all shown: as far from both ends)
                self.assertEqual(area.height, count * ROW)
                self.assertAlmostEqual(self.screens.dy - self.screens.lift - bar, height - area.bottom - margin, delta=2)
            self.assertTrue(area.height == count * ROW or self.screens.dy - self.screens.lift == bar)
        # The page before it had the kiwi lower: back there once it's left.
        self.screens.draw(app(self.root, **tall))
        self.assertEqual(self.screens.lift, 0)

    def test_mini_games_lists_each_game_and_a_tap_plays_it(self):
        self.started = []
        state = self.minigames(dict(key='a', best=dict(round=9, total=12000)), dict(key='b', needs='Needs the X360 add-on'))
        self.screens.app = state
        self.assertEqual(self.commands(state), [('back',), ('mini_game', 'a'), ('mini_game', 'b'), ('reset_mini_games',)])
        self.screens.press_minigame('a')
        self.screens.press_minigame('b')                                    # (says what it needs, and doesn't start)
        self.screens.press_minigame('c')
        self.assertEqual(self.started, ['a'])
        self.assertIn('Needs the X360 add-on', state.message)

    def rounds(self, *rows, view=(), **values):
        return self.minigames(dict(key='a'), view=view, replay_rows=lambda: [
            dict(dict(game='shs', record='one', episode='One', key=f'k{index}', place=f'p{index}', name='', best=None, short=''), **row)
            for index, row in enumerate(rows)], **values)

    def after_slide(self, state):
        """The page's commands once it has slid in."""
        from exp_runtime.desktop_app_hd import SLIDE_MS
        self.screens.draw(state)
        self.screens.slide = (*self.screens.slide[:2], self.screens.slide[2] - SLIDE_MS)
        self.screens.draw(state)
        return [command for _, command in self.screens.buttons]

    def test_its_pages_slide_in_and_back_as_the_apps_do(self):
        # (one screen to the app, so they changed at once; owner, 2026-12-30)
        state = self.rounds(dict(kind='football'), dict(kind='football'), view=('rounds',))
        self.commands(state)
        steps = [(lambda: self.screens.open_minigames('rounds', 'football'), 1),
                 (lambda: self.screens.open_minigames('rounds', 'football', 'shs', 'one'), 1),
                 (self.screens.leave_minigames, -1), (self.screens.leave_minigames, -1), (self.screens.leave_minigames, -1)]
        for step, direction in steps:
            page, look = self.screens.last[1], pygame.image.tobytes(self.screens.last[1], 'RGBA')
            step()
            self.screens.draw(state)
            self.assertEqual((self.screens.slide[0], self.screens.buttons), (direction, []))
            self.assertIs(self.screens.slide[1], page)                      # (the page left, as it was)
            self.assertEqual(pygame.image.tobytes(page, 'RGBA'), look)
            self.assertTrue(self.after_slide(state))
            self.assertIsNone(self.screens.slide)
            self.screens.draw(state)
            self.assertIsNone(self.screens.slide)                           # (standing still: none)

    def test_the_page_offers_endless_and_episode_rounds(self):
        state = self.rounds(dict(kind='football'))
        self.assertEqual(self.commands(state), [('back',), ('mini_page', 'endless'), ('mini_page', 'rounds')])
        self.assertIsNone(self.screens.replay_rows)                         # (the stories' are read as their list opens)
        self.screens.open_minigames('endless')
        self.assertEqual(self.after_slide(state), [('back',), ('mini_game', 'a')])
        self.screens.leave_minigames()
        self.assertEqual(self.screens.minigame_view, ())

    def test_episode_rounds_go_by_game_then_episode_then_round(self):
        state = self.rounds(dict(kind='football'), dict(kind='football', best=dict(value=7, text='7-0')),
                            dict(kind='football', record='two', episode='Two', short='New Rules'), dict(kind='word_game', name='Pick!'),
                            view=('rounds',))
        self.assertEqual(self.commands(state), [('back',), ('mini_page', 'rounds', 'word_game'), ('mini_page', 'rounds', 'football'),
                                                ('reset_mini_games',)])
        self.assertEqual([row[2] for row in self.screens.minigame_page()[2]], ['1 round in 1 episode', '3 rounds in 2 episodes'])
        self.screens.open_minigames('rounds', 'football')
        # An episode with one round plays it; one with more has a page of them.
        self.assertEqual(self.after_slide(state),
                         [('back',), ('random_round', 'football'), ('mini_page', 'rounds', 'football', 'shs', 'one'),
                          ('play_replay', 'shs', 'k2')])
        self.assertEqual([row[2] for row in self.screens.minigame_page()[2]], ['Any round of any episode', '2 rounds', 'New Rules \u00b7 Not played yet'])
        self.screens.open_minigames('rounds', 'word_game')
        self.assertEqual([row[0] for row in self.screens.minigame_page()[2]], [('play_replay', 'shs', 'k3')])  # (one: no Random)
        self.screens.open_minigames('rounds', 'football', 'shs', 'one')
        self.assertEqual(self.screens.minigame_page(),
                         ('Football', 'One', [(('play_replay', 'shs', 'k0'), 'Game 1', 'Not played yet', False),
                                              (('play_replay', 'shs', 'k1'), 'Game 2', 'Best: 7-0', False)]))
        self.screens.leave_minigames()
        self.assertEqual(self.screens.minigame_view, ('rounds', 'football'))
        self.screens.leave_minigames()
        self.assertEqual(self.screens.minigame_view, ('rounds',))

    def test_back_finds_a_list_where_it_was(self):
        state = self.rounds(*(dict(kind='football', record=str(n), episode=str(n)) for n in range(30)), view=('rounds', 'football'))
        self.commands(state)
        self.screens.minigame_list.at = 300.
        self.screens.open_minigames('rounds', 'football', 'shs', '3')
        self.screens.leave_minigames()
        self.assertEqual((self.screens.minigame_view, self.screens.minigame_list.at), (('rounds', 'football'), 300.))

    def test_a_replay_list_whose_games_have_gone_gives_way_to_the_page(self):
        state = self.rounds(dict(kind='football'), view=('rounds', 'football', 'shs', 'gone'))
        self.assertIn(('play_replay', 'shs', 'k0'), self.commands(state))
        self.assertEqual(self.screens.minigame_view, ('rounds', 'football'))

    def test_a_long_name_is_cut_to_its_line(self):
        shown = self.screens.one_line('Which of these ' * 12)
        self.assertTrue(shown.endswith('...') and len(shown) < 60)
        self.assertEqual(self.screens.one_line('Pick!'), 'Pick!')

    def test_a_run_left_partway_is_asked_about_first(self):
        self.started = []
        state = self.minigames(dict(key='a', run=dict(round=4, total=5200)))
        self.screens.app = state
        self.commands(state)
        self.screens.press_minigame('a')
        self.screens.draw(state)
        self.assertEqual([command for _, command in self.screens.buttons],
                         [('play_mini_game', 'a', True), ('play_mini_game', 'a', False)])
        self.assertEqual((self.started, state.focus_command), ([], ('play_mini_game', 'a', False)))
        self.commands(state)                                                # (the page opened again: no question)
        self.assertIsNone(self.screens.minigame_ask)

    def test_a_mini_game_opens_shs_without_counting_it_as_played_and_one_that_cant_start_comes_back(self):
        from unittest.mock import Mock
        from exp_runtime.application import Application
        from exp_runtime.content import ContentError
        host = Mock(library=object(), screen='main', message='It needs an add-on.')
        host._start_arcade = lambda *args, **options: Application._start_arcade(host, *args, **options)
        host.leave_round = lambda message='': Application.leave_round(host, message)
        Application.start_minigame(host, 'a', fresh=True)
        host.choose_game.assert_called_once_with('shs', played=False)
        host.enter_episode.assert_called_once_with(arcade='a', resume=False)
        Application._enter_loaded(host, dict(arcade='a', resume=False))
        host.show_minigames.assert_called_once_with('It needs an add-on.')
        host.shell.enter_main.assert_not_called()
        host.reset_mock()
        host.choose_game.side_effect = ContentError('damaged')
        Application.start_minigame(host, 'a')
        host.show_minigames.assert_called_once_with('damaged')
        host.enter_episode.assert_not_called()

    def test_the_list_scrolls_past_the_frame_and_the_highlight_brings_a_row_in(self):
        state = self.minigames(*(dict(key=str(i)) for i in range(11)))
        self.screens.app = state
        self.commands(state)
        scroll = self.screens.minigame_list
        rects = {command[1]: rect for rect, command in self.screens.buttons if command[0] == 'mini_game'}
        self.assertEqual(len(rects), 11)                                    # (every row, those out of view untappable)
        self.assertEqual(rects['10'].height, 0)
        self.assertTrue(0 < min(r.height for r in rects.values() if r.height) < 88)     # (the next one peeks in)
        self.assertTrue(all(rect.bottom <= 1024 for rect in rects.values() if rect.height))
        middle = scroll.area.center
        self.assertFalse(scroll.down(middle))
        self.assertFalse(scroll.move((middle[0], middle[1] - 5)))           # (still a tap)
        self.assertTrue(scroll.move((middle[0], middle[1] - 105)))
        self.assertTrue(scroll.up())
        self.assertGreater(scroll.at, 90)
        scroll.wheel(100)
        self.assertEqual(scroll.at, 0)
        state.focus, state.focus_command, state.focus_index = 'buttons', ('mini_game', '10'), 11
        self.screens.draw(state)
        self.assertEqual(scroll.at, scroll.most)
        scroll.wheel(1)                                                     # (it stays where the wheel puts it)
        self.screens.draw(state)
        self.assertEqual(scroll.at, scroll.most - 40)

    def test_reset_scores_asks_and_is_there_only_with_scores(self):
        self.assertNotIn(('reset_mini_games',), self.commands(self.minigames(dict(key='a'))))
        state = self.minigames(dict(key='a', best=dict(round=2, total=50)))
        self.screens.app = state
        self.assertIn(('reset_mini_games',), self.commands(state))
        self.screens.ask_minigame('reset')
        self.screens.draw(state)
        self.assertEqual([command for _, command in self.screens.buttons], [('back',), ('reset_mini_games', True)])
        self.assertEqual(state.focus_command, ('back',))

    def test_mini_games_before_surviving_high_school_is_set_up(self):
        self.assertEqual(self.commands(self.minigames()), [('back',)])

    def test_the_chooser_and_its_mini_games_fit_the_frame(self):
        self.started = []
        games = [dict(key=f'cod/g{i}', base='cod', short=f'Game {i}', imported=i, icon=None) for i in range(4)]
        for state in (app(self.root, chooser_games=lambda base: games if base == 'cod' else []),
                      self.minigames(*(dict(key=str(i)) for i in range(6)))):
            commands = self.commands(state)
            self.assertIn(commands[-1], (('options',), ('mini_game', '5')))
            for rect, _ in self.screens.buttons:
                self.assertTrue(rect.top >= 0 and rect.bottom <= 1024, rect)

    def test_a_card_takes_the_buttons_the_screen_had(self):
        self.assertEqual(self.commands(app(self.root, message='Added 53 episodes.')), [('dismiss',)])
        self.assertEqual(self.commands(app(self.root, update_prompt=SimpleNamespace(version='1.0.3'))),
                         [('update_no',), ('update_yes',)])
        self.assertEqual(self.commands(app(self.root, update_prompt=SimpleNamespace(version='1.0.3'), can_quit=False)),
                         [('update_no',)])
        self.assertEqual(self.commands(app(self.root, busy=True, job_kind='bulk')), [])     # nothing to press

    def test_the_busy_card_warns_that_importing_takes_a_while_but_not_its_other_jobs(self):
        from exp_runtime.desktop_app_hd import IMPORT_NOTE
        notes = []
        original = self.screens.window

        def window(layer, title, text, labels, commands, *, note=None, spinner=False):
            notes.append((title, text, note))
            return original(layer, title, text, labels, commands, note=note, spinner=spinner)
        self.screens.window = window
        self.commands(app(self.root, busy=True, job_kind='bulk'))
        self.commands(app(self.root, busy=True, job_kind='data', job_title='Verifying library', progress_text='1 of 3'))
        self.assertEqual(notes, [('Importing content', 'Checking and copying your files...', IMPORT_NOTE),
                                 ('Verifying library', '1 of 3', None)])

    def test_a_page_change_slides_and_takes_no_taps_meanwhile(self):
        self.commands(app(self.root))
        self.screens.draw(app(self.root, screen='bulk'))
        self.assertIsNotNone(self.screens.slide)
        self.assertEqual(self.screens.buttons, [])

    def test_a_page_is_drawn_on_the_frames_kept_and_looks_the_same(self):
        # (audit speed I-4: a new canvas and clear layer each frame was most of a page standing still)
        from exp_runtime.desktop_app_hd import AppScreens
        clock = [100.]
        with patch('exp_runtime.desktop_app_hd.time.monotonic', lambda: clock[0]):
            kept, seen = self.screens, set()
            fresh = AppScreens()
            steps = [('games', .5), ('bulk', .05), ('bulk', .05), ('games', .05), ('bulk', .05), ('bulk', 1.), ('bulk', .1)]
            for screen, passed in steps:                    # (pages changed in the middle of a slide too)
                fresh._canvas, fresh._layers = None, ()     # what it drew on before is never drawn on again
                shown = [pygame.image.tobytes(s.draw(app(self.root, screen=screen)), 'RGB') for s in (kept, fresh)]
                self.assertEqual(shown[0], shown[1], (screen, clock[0]))
                seen.add(id(kept._canvas))
                clock[0] += passed
        self.assertEqual(len(seen), 1)
        self.assertLessEqual(len(kept._layers), 3)
        kept.let_go()
        self.assertEqual((kept._canvas, kept._layers, kept.last, kept.slide), (None, (), None, None))

    def test_the_choosers_options_change_the_shared_settings_and_reset_them(self):
        from unittest.mock import Mock
        from exp_runtime.desktop_app_hd import AppOptions
        from exp_runtime.menu import preference_defaults
        from exp_runtime.settings import AppSettings
        settings = AppSettings(Path(self.root) / 'settings.json')
        host = SimpleNamespace(settings=settings, file_picker=Mock(), back=Mock(), _click_sound=Mock(), fixed_window=False,
                               sync_controller=Mock(), choose_folder=Mock(), games_with_libraries=lambda: [],
                               set_update_check=lambda on: settings.set_update_check(on))
        options = AppOptions(host)
        options.enter()
        layer = pygame.Surface((768 * options.menu.scale, 1024 * options.menu.scale), pygame.SRCALPHA)
        options.draw(layer)
        self.assertEqual([c for _, c in options.buttons][:-1], [('pause_open', f'options:{page}') for page in
                                                                ('general', 'display', 'reading', 'sound', 'aids', 'marks', 'data')]
                         + [('report',)])
        options.activate(('pause_toggle', 'autoplay'))
        options.activate(('pause_cycle', 'start_in'))
        options.set_volume('music', .25)
        stored = AppSettings(Path(self.root) / 'settings.json')
        self.assertEqual((stored.preferences['autoplay'], stored.start_in, stored.preferences['music_volume']),
                         (True, 'games', 25))
        options.menu.open('options:general')
        options.menu.slide = None
        options.draw(layer)                                                 # every General row has its control
        general = [c for _, c in options.buttons]
        for page in ('display', 'reading'):                                 # (ROADMAP 3.70: General's old rows)
            options.menu.open('options:' + page)
            options.menu.slide = None
            options.draw(layer)
            general += [c for _, c in options.buttons]
        options.menu.open('options:general')
        options.menu.slide = None
        self.assertIn(('pause_open', 'choice:start_in'), general)
        options.activate(('pause_open', 'choice:start_in'))
        options.menu.slide = None
        options.activate(('pause_cycle', 'start_in', 'cod'))                # a value from Start In's page...
        self.assertEqual((AppSettings(Path(self.root) / 'settings.json').start_in, options.menu.state.screen),
                         ('cod', 'options:general'))                        # ...set, and back on General
        options.menu.slide = None
        self.assertIn(('pause_open', 'choice:aspect_ratio'), general)          # Aspect Ratio: this computer's own
        options.activate(('pause_open', 'choice:aspect_ratio'))
        options.menu.slide = None
        options.activate(('pause_cycle', 'aspect_ratio', '9:16'))
        options.menu.slide = None
        self.assertEqual(AppSettings(Path(self.root) / 'settings.json').aspect_ratio, '9:16')
        for key in ('skip_ad_intros', 'hires_portraits'):                   # only SHS offers them
            self.assertNotIn(('pause_toggle', key), general)
        self.assertIn(('pause_open', 'choice:skip_promos'), general)          # both games' promos
        options.activate(('pause_open', 'choice:skip_promos'))
        options.menu.slide = None
        options.activate(('pause_cycle', 'skip_promos', 'store'))           # a kind switched: the page stays
        self.assertEqual(AppSettings(Path(self.root) / 'settings.json').preferences['skip_promos'], ['store'])
        self.assertEqual(options.menu.state.screen, 'choice:skip_promos')
        options.menu.back()
        options.menu.slide = None
        self.assertNotIn(('pause_open', 'choice:preferred_language'), general)
        self.assertTrue(options.step_back())                                # up a page...
        self.assertEqual(options.menu.state.screen, 'options')
        self.assertFalse(options.step_back())                               # ...then out of Options
        options.activate(('pause_action', 'reset_settings'))
        title, _, labels, actions = options.ask
        self.assertEqual((title, labels), ('Reset Settings?', ('No', 'Reset')))
        actions[1]()
        stored = AppSettings(Path(self.root) / 'settings.json')
        self.assertEqual({key: stored.preferences[key] for key in preference_defaults()}, preference_defaults())
        self.assertEqual((stored.start_in, stored.aspect_ratio, options.ask[0]), ('auto', None, 'Settings Reset'))

    def test_the_file_browser_lists_the_folder_and_each_kind_its_buttons(self):
        folder = Path(self.root) / 'files'
        (folder / 'Episodes').mkdir(parents=True)
        files = [folder / 'Episodes'] + [folder / f'{n:02d}.exp' for n in range(30)]
        for path in files[1:]:
            path.write_bytes(b'')
        state = dict(screen='browser', library=None, folder=folder, files=files, path_text=str(folder))
        commands = self.commands(app(self.root, browser_kind='episodes', **state))
        self.assertEqual(commands[:2], [('path',), ('up',)])
        self.assertEqual(commands[2:4], [('file', files[0]), ('file', files[1])])
        self.assertEqual(commands[-2:], [('back',), ('folder',)])             # Back, Use This Folder
        rows = [c for c in commands if c[0] == 'file']
        self.assertLess(len(rows), len(files))                               # only the rows in view
        backups = self.commands(app(self.root, browser_kind='backups', **state))
        self.assertIn(('default_folder',), backups)
        apk = self.commands(app(self.root, browser_kind='apk', **state))
        self.assertNotIn(('folder',), apk)                                   # a game's files are chosen, not a folder
        self.assertNotIn(('default_folder',), apk)
        self.screens.scroll_browser(10_000)
        self.assertEqual(self.screens.browser_scroll, self.screens.browser_max)
        self.commands(app(self.root, browser_kind='episodes', **state))
        self.assertIn(('file', files[-1]), [c for _, c in self.screens.buttons])    # the last row, at the end
        self.screens.scroll_browser(-10_000)
        self.assertEqual(self.screens.browser_scroll, 0)

    def test_the_choosers_library_page_acts_on_the_games_that_have_libraries(self):
        from unittest.mock import Mock
        from exp_runtime.desktop_app_hd import AppOptions
        from exp_runtime.settings import AppSettings
        root = Path(self.root)
        for game in ('shs', 'cod'):
            (root / game).mkdir()
            (root / game / 'library.json').write_text('{}')
            (root / game / 'saves').mkdir()
        (root / 'cod' / 'notes.txt').write_text('mine')                     # the player's own: it stays
        host = SimpleNamespace(settings=AppSettings(root / 'settings.json'), file_picker=Mock(), fixed_window=False,
                               library_path=lambda key: root / key,
                               games_with_libraries=lambda: [k for k in ('shs', 'cod')
                                                             if (root / k / 'library.json').is_file()])
        options = AppOptions(host)
        rows = options.settings()
        self.assertTrue(all(rows.get(key) for key in ('library_info', 'storage', 'verify_library', 'rebuild_previews',
                                                      'rebuild_hd_art', 'delete_library_shs', 'delete_library_cod',
                                                      'delete_libraries')))
        self.assertNotIn('open_library', rows)                              # per game only: not here
        options.activate(('pause_action', 'delete_library_cod'))
        self.assertEqual(options.ask[0], 'Delete Library?')
        options.ask[3][1]()
        self.assertEqual(options.ask[0], 'Delete Everything?')
        options.ask[3][1]()
        self.assertEqual(options.ask[0], 'Library Deleted')
        self.assertEqual([p.name for p in (root / 'cod').iterdir()], ['notes.txt'])
        self.assertTrue((root / 'shs' / 'library.json').exists())
        rows = options.settings()
        self.assertNotIn('delete_library_cod', rows)
        self.assertNotIn('delete_libraries', rows)                          # one library left: no "both" row

    def test_long_text_wraps_inside_the_card(self):
        lines = self.screens.card.wrap('word ' * 60, 26, 300)
        self.assertGreater(len(lines), 3)
        font = self.screens.card.font(26)
        self.assertTrue(all(font.size(line)[0] / self.screens.card.scale <= 300 for line in lines))


if __name__ == '__main__':
    unittest.main()
