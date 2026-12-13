"""Cross-game links (ROADMAP 3.67; owner, 2026-12-09): a story's or Faceplace's store link to a game this runtime plays
opens it here, behind an "Open <game>?" prompt, instead of the store."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from exp_runtime.game_links import store_id, target
from exp_runtime.runtime import Session
from test_runtime import Resources, host_call, text_words
from test_vm import program

HSS = 'itms://itunes.apple.com/us/app/high-school-story/id631658837'
COD = 'http://itunes.apple.com/us/app/cause-of-death-free-can-you/id404195897?mt=8'
SHS = 'http://itunes.apple.com/us/app/surviving-high-school-free/id338277745?mt=8'
NOVEL = 'https://itunes.apple.com/book/id514075411?mt=11'
POGO = 'http://itunes.apple.com/us/app/id373416293?mt=8'
SIMS = 'http://itunes.apple.com/app/the-sims-3/id317904170?mt=8'


class TableTests(unittest.TestCase):
    def test_each_surveyed_link_opens_its_game(self):
        self.assertEqual(target(HSS), ('shs/hss', ()))
        self.assertEqual(target('https://itunes.apple.com/au/app/high-school-story/id631658837?mt=8'), ('shs/hss', ()))
        self.assertEqual(target(COD), ('cod', ()))
        self.assertEqual(target(COD, 'What_Happened_To_Colt_1.exp'), ('cod', ('What_Happened_To_Colt_Part_2.exp',)))
        self.assertEqual(target(SHS, 'What_Happened_To_Colt_Part_2.exp'), ('shs', ('What_Happened_To_Colt_1.exp',)))
        self.assertEqual(target(NOVEL)[1], ('Surviving_High_School_The_Novel_Complete.exp', 'Surviving_High_School_The_Novel_Extended.exp',
                                                  '13_3_Novel.exp'))
        self.assertEqual(target(POGO), ('cod/chc', ()))         # (Pogo Games: Claire Hart Classic, owner's pick)

    def test_other_games_keep_their_store_page(self):
        for link in (SIMS, 'http://itunes.apple.com/us/app/ghost-harvest/id417335298?mt=8', 'ghostharvest://crosspromotion',
                     'https://itunes.apple.com/us/book/how-to-be-a-star/id551101993?mt=11', ''):
            self.assertIsNone(target(link), link)
        self.assertEqual(store_id(HSS), '631658837')


def library(folder, episodes):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'library.json').write_text(json.dumps(dict(episodes=[
        dict(id=name * 2, name=name, titles=[name.removesuffix('.exp').replace('_', ' ')] * 5) for name in episodes])))
    return folder


class LinkedGameTests(unittest.TestCase):
    def setUp(self):
        from exp_runtime.application import Application
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        paths = dict(shs=library(root / 'shs', ['What_Happened_To_Colt_1.exp', '13_3_Novel.exp']),
                     cod=library(root / 'cod', ['What_Happened_To_Colt_Part_2.exp']))
        self.app = Application.__new__(Application)
        self.app.library_path = lambda key: paths.get(key, root / 'none')
        self.app.chooser_games = lambda base: [dict(sub='chc', title='Claire Hart Classic')] if base == 'cod' else []
        self.app.state = SimpleNamespace(title=lambda record: record['titles'][0])
        self.app.selected_game, self.app.game_view = 'shs', None

    def test_a_link_names_the_game_and_its_plugged_episode(self):
        self.assertEqual(self.app.linked_game(COD, 'What_Happened_To_Colt_1.exp'),
                         dict(key='cod', title='Cause of Death', episode='What_Happened_To_Colt_Part_2.exp',
                              episode_title='What Happened To Colt Part 2'))
        self.assertEqual(self.app.linked_game(COD, 'Football_Star.exp'),
                         dict(key='cod', title='Cause of Death', episode=None, episode_title=None))
        self.assertEqual(self.app.linked_game(POGO)['title'], 'Claire Hart Classic')

    def test_the_novel_falls_back_to_the_short_version(self):
        self.assertEqual(self.app.linked_game(NOVEL)['episode'], '13_3_Novel.exp')

    def test_a_game_not_set_up_here_or_already_open_keeps_the_store(self):
        self.assertIsNone(self.app.linked_game(HSS))                    # (no High School Story add-on)
        self.assertIsNone(self.app.linked_game(SHS))                    # (SHS is open, and no episode to start)
        self.assertIsNone(self.app.linked_game(SIMS))
        self.app.library_path = lambda key: Path('nowhere')
        self.assertIsNone(self.app.linked_game(COD))


class OpenTests(unittest.TestCase):
    def test_the_plugged_episode_starts_as_one_arrived_from_the_link(self):
        from types import SimpleNamespace
        from exp_runtime.application import Application
        started = []
        app = SimpleNamespace(chooser_key='cod', shell=None, screen='main', selected=None,
                              library=SimpleNamespace(episodes=[dict(id='part-2', name='What_Happened_To_Colt_Part_2.exp')]),
                              state=SimpleNamespace(arriving=None, selected=None))
        app.enter_episode = lambda **options: started.append((app.state.arriving, app.selected, options))
        Application._open_linked(app, dict(key='cod', episode='What_Happened_To_Colt_Part_2.exp'))
        self.assertEqual(started, [('part-2', 'part-2', dict(resume=True))])


class PromptTests(unittest.TestCase):
    FOUND = dict(key='cod', title='Cause of Death', episode='What_Happened_To_Colt_Part_2.exp',
                 episode_title='What Happened To Colt, Part 2')

    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        from exp_runtime.desktop import Desktop
        words, (title, options, prompt, link, after) = text_words('Choose', 'Yes|No', 'Check it out?', COD, 'After.')
        resources = Resources(program(*host_call(1, title, options, prompt, 0, -1, -1, -1, 0), *host_call(100, link),
                                      *host_call(13, after, 0), 0x33, words=words))
        resources.record['name'] = 'What_Happened_To_Colt_1.exp'
        self.ui = Desktop(Session(resources), audio=False)
        self.ui.session.tick(250)
        self.places = []
        self.ui.link_target = lambda link, source: self.places.append((link, source)) or dict(self.FOUND)
        self.ui.on_open_game = Mock()

    def test_the_games_window_asks_and_open_answers_the_choice_then_opens_the_game(self):
        asked = []
        self.ui.notice_stack = Mock(stack=[])
        self.ui._ask = lambda menu, title, message, verb, action: asked.append((title, message, verb, action))
        self.ui._answer(0)
        self.assertEqual(self.places, [(COD, 'What_Happened_To_Colt_1.exp')])
        (title, message, verb, action), = asked
        self.assertEqual((title, verb), ('Open Cause of Death?', 'Open'))
        self.assertEqual(message, 'This opens What Happened To Colt, Part 2 in Cause of Death. '
                                  'Your progress in this episode will be saved.')
        self.assertEqual(self.ui.session.pending.name, 'choice')       # (held until the window's answer)
        action()
        self.assertEqual(self.ui.session.pending.details['text'], 'After.')
        self.ui.on_open_game.assert_called_once_with(self.FOUND)
        self.assertIsNone(self.ui.link_answer)

    def test_no_leaves_the_choice_to_be_answered_once_the_window_closes(self):
        self.ui.notice_stack = Mock(stack=[])
        self.ui._ask = Mock()
        self.ui._answer(0)
        self.assertEqual(self.ui.link_answer, (0,))
        self.ui.on_open_game.assert_not_called()

    def test_without_the_games_windows_a_prompt_asks(self):
        self.assertIsNone(self.ui.notice_stack)
        self.ui._answer(0)
        prompt = self.ui.host_prompt
        self.assertEqual(prompt['options'], ('Open', 'Not Now'))
        prompt['resolve'](1)
        self.ui.on_open_game.assert_not_called()
        self.assertEqual(self.ui.session.pending.details['text'], 'After.')

    def test_a_wall_posts_link_asks_too(self):
        asked = []
        self.ui.notice_stack = Mock(stack=[])
        self.ui._ask = lambda menu, title, message, verb, action: asked.append(action)
        self.ui._wall_link(COD)
        asked[0]()
        self.ui.on_open_game.assert_called_once_with(self.FOUND)
        self.assertEqual(self.ui.session.pending.name, 'choice')      # (no choice offered it: the story stays as it was)

    def test_without_a_target_the_store_prompt_stays(self):
        self.ui.link_target = lambda link, source: None
        self.ui._offer_link = Mock()
        self.ui._answer(0)
        self.ui._offer_link.assert_called_once_with(COD)


if __name__ == '__main__':
    unittest.main()
