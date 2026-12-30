"""Data Management's Edit Names (ROADMAP 3.86): its rows, its field, and the names a story shows before any was stored."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame

from exp_runtime.engine import EngineState


class DefaultNameTests(unittest.TestCase):
    def engine(self):
        engine = EngineState()
        engine.game_key = 'shs'
        return engine

    def test_a_name_no_episode_stored_shows_the_games_own(self):
        engine = self.engine()
        self.assertEqual(engine.substitute('Hi, $ZOE and $USR! $ALLISON?'), 'Hi, Zoe and John! Allison?')
        engine.strings['$ZOE'] = 'Ann'
        self.assertEqual(engine.substitute('$ZOE'), 'Ann')                      # a stored name wins
        self.assertEqual(engine.substitute('$ZOE_2 $NOBODY $5'), 'Ann_2 $NOBODY $5')

    def test_only_what_is_shown_and_only_with_story_corrections(self):
        engine = self.engine()
        self.assertEqual(engine.substitute('$ZOE', display=False), '$ZOE')      # what scripts and saves compare
        self.assertEqual(engine.substitute('$USR_M'), '$USR_M')                 # (another key, not $USR)
        engine.corrections_on = False
        self.assertEqual(engine.substitute('$ZOE'), '$ZOE')
        engine.corrections_on, engine.game_key = True, 'cod'
        self.assertEqual(engine.substitute('$ZOE'), '$ZOE')                     # (CoD keeps no such names)


class EditNamesTests(unittest.TestCase):
    PACKS = {None: None, 'new_rules': 31300, 'brew07': 31100, 'hss': 31650}

    def setUp(self):
        from exp_runtime.data_scope import game_scope
        from exp_runtime.desktop_app_hd import AppOptionsMenu
        from exp_runtime.desktop_names import NamePages
        pygame.init()
        pygame.display.set_mode((8, 8))
        self.saved = 0
        library = SimpleNamespace(game_id='shs', hd_asset=lambda _id: None,
                                  episodes=[dict(id=str(pack), pack_id=pack) for pack in self.PACKS.values()])
        state = SimpleNamespace(names={'$ZOE': 'Ann', '$Scott': 'Scott'}, name_sets={'new_rules': {'$Emily': 'Em'}},
                                library=library, persist=self.persist,
                                name_set=lambda record: {pack: key for key, pack in self.PACKS.items()}[record['pack_id']])
        self.view = None
        app = SimpleNamespace(library=library, state=state, screen='main', _attempt=lambda work: work(),
                              data_scope=lambda _action: game_scope(library, self.view))
        self.notices = []
        shell = SimpleNamespace(pause=AppOptionsMenu(), pause_open=True, stack=SimpleNamespace(stack=[]))
        shell.notify = lambda title, text: (self.notices.append((title, text)), shell.stack.stack.append('notice'))
        app.shell = shell
        self.pages, self.state, self.pause, self.shell = NamePages(app, shell), state, shell.pause, shell
        metrics = patch.object(NamePages, 'metrics', lambda _self: dict(font=None, cursor_width=0, hd=False, allow_space=False))
        metrics.start()
        self.addCleanup(metrics.stop)

    def persist(self):
        self.saved += 1

    def open(self, set_key, pack, key):
        self.view = None if pack is None else dict(key='shs/x', title='X', packs=frozenset({pack}))
        self.pages.open()
        self.pages.command(f'name:{set_key or ""}:{key}')
        return self.pages.entry

    def key(self, key, controller=None):
        extra = {} if controller is None else dict(controller=controller)
        return self.pages.event(SimpleNamespace(type=pygame.KEYDOWN, key=key, **extra))

    def type(self, text):
        return self.pages.event(SimpleNamespace(type=pygame.TEXTINPUT, text=text))

    def test_each_game_lists_its_own_names_as_they_are_now(self):
        self.pages.open()
        rows = {key: (label, value) for key, label, _kind, value in self.pause.row_pages['data:names'][1]}
        self.assertEqual(rows['name::$ZOE'], ('The New Girl', 'Ann'))
        self.assertEqual(rows['name::$USR'], ('Football Star', 'John'))         # (none stored: the game's own)
        self.assertNotIn('name::$Scott', rows)                                  # (the game's, never asked for)
        self.view = dict(key='shs/nr', title='New Rules', packs=frozenset({31300}))
        self.assertEqual(self.pages.rows(), [('name:new_rules:$Emily', 'Dancing Queen', 'named', 'Em')])
        self.view = dict(key='shs/brew07', title="SHS '07", packs=frozenset({31100}))
        self.assertEqual([row[3] for row in self.pages.rows()], ['Not named yet'] * 2)

    def test_a_typed_name_goes_into_the_table_the_stories_share(self):
        table = self.state.names                                                # (a story kept for Resume has this one)
        entry = self.open(None, None, '$ZOE')
        self.assertEqual((entry.title, entry.draft), ('The New Girl', 'Ann'))
        for _ in 'Ann':
            self.key(pygame.K_BACKSPACE)
        self.type('BeLLa')
        self.assertEqual(entry.draft, 'Bella')                                  # (Android's case rule, as name entry's)
        self.key(pygame.K_RETURN)
        self.assertEqual((table['$ZOE'], table['$Scott'], self.saved), ('Bella', 'Scott', 1))
        self.assertIs(self.state.names, table)
        self.assertEqual(self.pause.state.screen, 'data:names')
        self.assertIn(('name::$ZOE', 'The New Girl', 'named', 'Bella'), self.pause.row_pages['data:names'][1])
        self.assertIsNone(self.pages.entry)

    def test_back_asks_before_a_changed_name_goes(self):
        asked = []
        self.shell.confirm = lambda title, text, verb, action, cancel, decline: asked.append((title, text, verb, decline, action, cancel))
        self.assertFalse(self.pages.leaving())                                  # (no name page up)
        entry = self.open(None, None, '$ZOE')
        self.assertFalse(self.pages.leaving())                                  # as it was
        entry.draft = 'Bella'
        self.assertTrue(self.pages.leaving())
        self.assertEqual(asked[0][:4], ('Save Name?', 'You changed this name to Bella.', 'Save', "Don't Save"))
        self.assertEqual((self.pause.state.screen, self.saved), ('data:name', 0))
        asked[0][5]()                                                           # Don't Save
        self.assertEqual((self.pause.state.screen, self.state.names['$ZOE'], self.saved), ('data:names', 'Ann', 0))
        self.open(None, None, '$ZOE').draft = 'Bella'
        self.assertTrue(self.pages.leaving())
        asked[1][4]()                                                           # Save
        self.assertEqual((self.pause.state.screen, self.state.names['$ZOE'], self.saved), ('data:names', 'Bella', 1))

    def test_the_back_key_and_the_back_button_both_ask(self):
        # (TEST-22: through the shell, as they come)
        from exp_runtime.application_hd import HdShell
        shell = object.__new__(HdShell)
        shell.__dict__.update(fade=None, stack=SimpleNamespace(stack=[]), pause_open=True, pause=self.pause,
                              name_pages=lambda: self.pages, app=self.pages.app)
        self.pages.shell = self.pages.app.shell = shell
        asked = []
        shell.confirm = lambda title, *_, **__: asked.append(title)
        self.open(None, None, '$ZOE').draft = 'Bella'
        with patch.object(HdShell, 'sound', Mock(), create=True), patch.object(HdShell, '_sound', Mock(), create=True):
            self.assertTrue(shell.back())
            shell.activate(('pause_back',))
        self.assertEqual(asked, ['Save Name?'] * 2)
        self.assertEqual((self.pause.state.screen, shell.pause_open), ('data:name', True))

    def test_an_add_on_games_name_leaves_the_librarys_alone(self):
        self.open('new_rules', 31300, '$Emily')
        self.type('my')
        self.key(pygame.K_RETURN)
        self.assertEqual((self.state.name_sets['new_rules'], '$Emily' in self.state.names), ({'$Emily': 'Emmy'}, False))

    def test_an_empty_name_is_the_games_own_or_refused(self):
        entry = self.open(None, None, '$ZOE')
        entry.draft = ''
        self.key(pygame.K_RETURN)
        self.assertEqual(self.state.names['$ZOE'], 'Zoe')           # (stored, never cleared: a script adds to an empty one)
        entry = self.open('hss', 31650, '$HSS_YOU')
        self.key(pygame.K_RETURN)
        self.assertEqual((self.notices, self.pause.state.screen, self.state.name_sets.get('hss')),
                         ([('Alert', 'Type a name first.')], 'data:name', None))

    def test_a_refused_character_opens_the_storys_alert(self):
        from exp_runtime.text_input import NAME_ENTRY_ERROR
        entry = self.open(None, None, '$ZOE')
        with patch('pygame.key.start_text_input') as start, patch('pygame.key.stop_text_input') as stop:
            self.pages.tick()
            self.type('!x')                                     # (the rest of a paste goes with it)
            self.assertEqual((self.notices, entry.draft), ([('Alert', NAME_ENTRY_ERROR)], 'Ann'))
            self.assertEqual((start.call_count, stop.call_count), (1, 1))       # (no keyboard under the window)
            self.assertFalse(self.type('b'))
            self.shell.stack.stack.clear()                      # OK
            self.pages.tick()
            self.assertEqual(start.call_count, 2)
        self.type('a')
        self.assertEqual((entry.draft, len(self.notices)), ('Anna', 1))
        self.type('b' * 20)
        self.assertEqual((len(entry.draft), self.notices[1:]), (16, [('Alert', 'That\'s as long as this name can be.')]))

    def test_text_input_follows_the_page_and_a_controller_brings_its_keys(self):
        from exp_runtime import graphics
        with patch('pygame.key.start_text_input') as start, patch('pygame.key.stop_text_input') as stop:
            entry = self.open(None, None, '$ZOE')
            with patch.object(graphics, 'controller_connected', lambda: False):
                self.pages.tick()
                self.pages.tick()
            self.assertEqual((start.call_count, entry.keyboard), (1, None))
            with patch.object(graphics, 'controller_connected', lambda: True):
                self.pages.tick()
                self.assertIsNotNone(entry.keyboard)
                self.assertEqual(stop.call_count, 0)                            # (a computer's keyboard still types)
                with patch.object(graphics, 'touch_screen', True):
                    self.pages.tick()
                self.assertEqual(stop.call_count, 1)                            # (a phone's would cover the drawn keys)
            self.key(pygame.K_RETURN, controller=0)                             # q, the first highlighted
            self.assertEqual(entry.draft, 'Annq')
            done = next(i for i, (key, _) in enumerate(entry.keyboard.keys) if key == 'done')
            self.pages.press(done)
            self.assertEqual(self.state.names['$ZOE'], 'Annq')

    def test_the_field_takes_nothing_under_a_window_or_off_the_menu(self):
        self.open(None, None, '$ZOE')
        self.shell.stack.stack = [1]
        self.assertFalse(self.type('x'))
        self.shell.stack.stack, self.shell.pause_open = [], False
        self.assertFalse(self.key(pygame.K_RETURN))

    def test_the_page_draws_its_field_save_and_keys(self):
        from exp_runtime.onscreen_keyboard import Keyboard
        entry = self.open(None, None, '$ZOE')
        self.pause.slide = None
        _layer, buttons = self.pause.layout({})
        commands = [command for _, command in buttons]
        self.assertEqual(commands, [('name_field',), ('pause_back',), ('pause_action', 'name_save')])
        entry.keyboard = Keyboard(entry.metrics, entry.draft)
        _layer, buttons = self.pause.layout({})
        keys = [rect for rect, command in buttons if command[0] == 'name_key']
        self.assertEqual(len(keys), len(entry.keyboard.keys))
        card = next(rect for rect, command in buttons if command == ('pause_back',))
        self.assertTrue(all(rect.top > card.bottom and rect.bottom < 1024 for rect in keys))
        self.assertFalse(self.pause.back())
        self.assertEqual(self.pause.state.screen, 'data:names')


if __name__ == '__main__':
    unittest.main()
