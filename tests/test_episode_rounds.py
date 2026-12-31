"""Episode Rounds (ROADMAP 3.81; owner, 2026-12-30): the rounds' table, an episode's Mini-Games on its info card, and the app
playing a story up to a round behind a card with Cancel."""
from concurrent.futures import Future
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame

from exp_runtime import episode_rounds, mini_games, replays, rounds
from exp_runtime.application import Application
from exp_runtime.content import ContentError
from exp_runtime.desktop_episode_picker import HdEpisodePicker

WAY = ['aa', None, 1, '0', 40]


class Library:
    def __init__(self, directory, *records):
        self.directory, self.episodes = Path(directory), list(records)


def record(number, **values):
    return dict(dict(id=f'{number:02x}' * 32, sha256=f'{number:02x}' * 32, titles=[f'{number}: A Story']), **values)


class Case(unittest.TestCase):
    def setUp(self):
        mini_games.offer(None)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def table(self, stories):
        lines = {rounds.episode_key(item): json.dumps([[], entries]) for item, entries in stories}
        patched = patch.multiple(rounds, _lines=lines, _stories={})
        patched.start()
        self.addCleanup(patched.stop)


class TableTests(unittest.TestCase):
    def test_the_shipped_table_reads_and_names_no_episode_twice(self):
        from exp_runtime.rounds_data import STORIES
        seen, count = set(), 0
        for line in STORIES.splitlines():
            if not line:
                continue
            keys, _tab, rest = line.partition('\t')
            for key in keys.split(' '):
                self.assertRegex(key, r'^[0-9a-f]{16}(:-?\w+:-?\w+)?$')
                self.assertNotIn(key, seen)
                seen.add(key)
            story = rounds.Story(rest)
            self.assertEqual(len({place for entry in story.rounds for place in (entry.place, *entry.also)}),
                             sum(1 + len(entry.also) for entry in story.rounds))
            for entry in story.rounds:
                count += 1
                self.assertIn(entry.kind, replays.KINDS)
                self.assertLessEqual(set(entry.picks), set(rounds.CODES) | {rounds.TIMED_OUT})
                self.assertLess(entry.screens, rounds.MOST_SCREENS)
        self.assertGreater(count, 2000)


class CardTests(Case):
    def test_an_episode_offers_its_kinds_unless_mini_games_is_off(self):
        one, two = record(1), record(2)
        library = Library(self.folder, one, two)
        self.table([(one, [['football', *WAY], ['word_game', 'bb', None, 1, '', 1]])])
        self.assertEqual((episode_rounds.has_rounds(library, one), episode_rounds.has_rounds(library, two)), (True, False))
        self.assertEqual(episode_rounds.described_rounds(library, one), 'Mini-games: Word Quizzes, Football.')
        self.assertEqual(episode_rounds.described_rounds(library, two), '')
        self.addCleanup(mini_games.offer, None)
        mini_games.offer(False)
        self.assertFalse(episode_rounds.has_rounds(library, one))

    def test_a_card_with_no_description_says_which_and_has_the_button(self):
        from exp_runtime.episode_picker import PickerModel
        one = record(1)
        self.table([(one, [['football', *WAY]])])
        model = PickerModel.__new__(PickerModel)
        model.library, model.store, model.cod, model.title_language, model.airdates = Library(self.folder, one), None, None, 'en', None
        model._has_info, model._has_rounds, model.label = {}, {}, lambda item: item['titles'][0]
        model.lines_seen, model.played_times = lambda item: None, dict
        self.assertTrue(model.has_info(one))
        card = model.info(one)
        self.assertEqual((card.description, card.rounds), ('Mini-games: Football.', one['id']))
        self.assertIsNone(model.info(record(2)))

    def test_the_arrows_go_between_the_cards_two_buttons(self):
        picker = SimpleNamespace(alert=SimpleNamespace(rounds='one'), alert_focus=None)

        def key(which):
            return HdEpisodePicker.alert_key(picker, which)
        self.assertEqual(key(pygame.K_RETURN), ('dismiss',))
        self.assertIsNone(key(pygame.K_LEFT))
        self.assertEqual(key(pygame.K_RETURN), ('episode_rounds', 'one'))
        key(pygame.K_LEFT)
        key(pygame.K_RIGHT)
        self.assertEqual(picker.alert_focus, ('dismiss',))
        key(pygame.K_LEFT)
        self.assertEqual(key(pygame.K_ESCAPE), ('dismiss',))
        picker.alert = SimpleNamespace(rounds=None)
        self.assertIsNone(key(pygame.K_LEFT))
        self.assertEqual(key(pygame.K_SPACE), ('dismiss',))

    def test_the_page_lists_the_table_and_the_hidden_copies_are_left_out(self):
        one, two = record(1), record(2)
        self.table([(one, [['football', *WAY]]), (two, [['football', *WAY]])])
        library = Library(self.folder, two, one)
        with patch('exp_runtime.episode_picker.library_variants', return_value=({}, {two['id']})), \
                patch.object(episode_rounds, 'in_order', side_effect=lambda _library, _game, records: records):
            rows = episode_rounds.round_rows(library, 'shs')
        self.assertEqual([(row['record'], row['game'], row['episode'], row['short']) for row in rows],
                         [(one['id'], 'shs', '1: A Story', '')])


class OpeningTests(Case):
    def app(self):
        self.one = record(1)
        self.table([(self.one, [['football', *WAY]])])
        app = Application.__new__(Application)
        app.library, app.game, app.state, app.sync, app.message = None, None, None, None, ''
        app.job, app.job_kind, app.press, app.focus = None, None, Mock(), None
        app.library_path = lambda game: Path(self.folder)
        app._start_arcade, app.report_progress = Mock(), Mock()
        app.executor = SimpleNamespace(submit=self.submit)
        self.key = replays.key_of(self.one['id'], WAY[0])
        opened = patch('exp_runtime.application.ContentLibrary')
        opened.start().return_value.__enter__.return_value = Library(self.folder, self.one)
        self.addCleanup(opened.stop)
        return app

    def submit(self, work, *args):
        self.work, future = lambda: work(*args), Future()
        future.set_running_or_notify_cancel()
        return future

    def test_the_story_is_played_up_to_the_round_then_it_opens(self):
        app = self.app()

        def reach(library, key, stop):
            self.assertFalse(stop(10, 40))
            return dict(state=1)
        with patch.object(replays, 'reach', side_effect=reach):
            app.start_replay('shs', self.key)
            self.assertTrue(app.can_cancel_job())
            self.assertFalse(app.busy_shown())                  # (no card at first: most open in a moment)
            app.round_shown = 0
            self.assertTrue(app.busy_shown())
            app.job_done(self.work())
        app.report_progress.assert_called_with('Playing up to it: 25%')
        app._start_arcade.assert_called_once_with('shs', ('replay', self.key, dict(state=1), ''))

    def test_random_picks_any_episode_then_any_of_its_rounds_and_not_the_same_twice(self):
        rows = [dict(kind='football', game='shs', record=record, episode=record.title(), key=f'{record}{n}')
                for record, count in (('one', 9), ('two', 1)) for n in range(count)]
        app = Application.__new__(Application)
        app.job, app.start_replay = None, Mock()
        app.app_screens = SimpleNamespace(rounds_read=lambda: [*rows, dict(rows[0], kind='word_game', key='other')])
        for _ in range(400):
            app.start_random_round('football')
        picked = [call.args for call in app.start_replay.call_args_list]
        self.assertEqual({key for _game, key, _title in picked}, {row['key'] for row in rows})
        self.assertIn(('shs', 'two0', 'Two'), picked)
        self.assertFalse(any(one == two for one, two in zip(picked, picked[1:])))
        self.assertGreater(sum(key == 'two0' for _game, key, _title in picked), 80)     # (by episode: not 1 in 10)
        self.assertIs(episode_rounds.random_round(rows[:1], ('shs', 'one0')), rows[0])

    def test_cancel_gives_up_and_nothing_opens(self):
        app = self.app()

        def reach(library, key, stop):
            app.command(('cancel_job',))
            self.assertTrue(stop(10, 40))
            raise rounds.LostWay('Given up')
        with patch.object(replays, 'reach', side_effect=reach):
            app.start_replay('shs', self.key)
            app.job_done(self.work())
        app._start_arcade.assert_not_called()
        self.assertFalse(app.can_cancel_job())

    def test_a_way_that_is_lost_says_so_in_plain_words(self):
        app = self.app()
        with patch.object(replays, 'reach', side_effect=rounds.LostWay('The story stopped at x')):
            app.start_replay('shs', self.key)
            with self.assertRaisesRegex(ContentError, 'still play it in the story'):
                self.work()

    def test_back_leads_to_the_list_the_card_was_on(self):
        app = self.app()
        app.selected_game, app.app_screens, app.state = 'shs', Mock(), SimpleNamespace(selected=None)
        app.show_minigames, app.choose_game, app.show_game_chooser = Mock(), Mock(), Mock()
        app.picker_available, app.open_picker = lambda: True, Mock()
        with patch.object(Application, 'chooser_key', 'cod/chc', create=True):
            app.rounds_list = dict(style='list', restore=False)
            app.open_episode_rounds('one')
        app.app_screens.open_minigames.assert_called_once_with(app.app_screens.EPISODE, 'cod', 'one')
        app.library = object()
        app.leave_episode_rounds()
        app.choose_game.assert_called_once_with('cod/chc', played=False)
        app.open_picker.assert_called_once_with(style='list', restore=False)
        self.assertEqual((app.state.selected, app.rounds_from), ('one', None))
        # From All Episodes: that list again.
        app.open_episode_rounds('one', 'shs')
        app.app_screens.choice.model.by_id = dict(one=1)
        app.leave_episode_rounds()
        app.app_screens.open_all_episodes.assert_called_once_with()
        app.app_screens.choice.picker.enter.assert_called_once_with('one')


if __name__ == '__main__':
    unittest.main()
