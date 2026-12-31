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
from exp_runtime.desktop_rounds_card import RoundsCard
from exp_runtime.hd_scale import S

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
        app._start_arcade.assert_called_once_with('shs', ('replay', self.key, dict(state=1), ''), None)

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

    def test_a_round_picked_from_a_lists_card_opens_in_the_game_already_open(self):
        app = self.app()
        del app._start_arcade
        origin = dict(key='cod/chc', game='cod/chc', record='one', restore=False)
        app.app_screens, app.choose_game, app.enter_episode = None, Mock(), Mock()
        app._start_arcade('cod', ('replay', 'k'), origin)
        app.choose_game.assert_not_called()                     # (it would start again from its EA logo)
        app.enter_episode.assert_called_once_with(arcade=('replay', 'k'))
        # From All Episodes: its libraries close, and the episode's game opens.
        choice, app.library = Mock(), object()
        app.app_screens = SimpleNamespace(choice=choice)
        app._start_arcade('cod', ('replay', 'k'), dict(origin, key=None))
        choice.close.assert_called_once_with()
        app.choose_game.assert_called_once_with('cod/chc', played=False)
        self.assertIsNone(app.app_screens.choice)

    def test_a_round_left_comes_back_to_the_card_it_was_picked_from(self):
        app = self.app()
        app.show_minigames, app.show_game_chooser, app.show, app.refresh_saves, app.play_menu_music = (Mock() for _ in range(5))
        app.library, app.shell, app.picker_style = SimpleNamespace(game_id='shs', close=Mock()), Mock(), 'list'
        app.leave_round('No.')
        app.show_minigames.assert_called_once_with('No.')       # (the Mini-Games page's own)
        info = SimpleNamespace(title='A Story', rounds='one')
        old = RoundsCard(None, 'Football', 'A Story', [], info)
        old.list.at, old.focus = 120., ('play_replay', 'shs', 'k')
        app.picker = Mock(alert=old, model=Mock(by_id=dict(one=dict(id='one'))))
        app.picker.model.info.return_value = info
        app.picker.show_whole = lambda before: HdEpisodePicker.show_whole(app.picker, before)
        app.ensure_picker = lambda style: app.picker
        new = RoundsCard(None, 'Football', 'A Story', [('row',)], info)
        app.rounds_card = Mock(return_value=new)
        app.rounds_from = dict(key='shs', game='shs', record='one', restore=False)
        with patch('exp_runtime.application.pygame.display.set_caption'), patch.object(Application, 'game_title', 'SHS'):
            app.leave_round()
        self.assertEqual([call.args[0] for call in app.show.call_args_list], ['main', 'picker'])
        self.assertIs(app.picker.alert, new)                    # (its best scores read again, where it was scrolled to)
        self.assertEqual((new.list.at, new.focus, app.rounds_from), (120., old.focus, None))
        app.picker.enter.assert_not_called()
        app.show_game_chooser.assert_not_called()
        app.shell.main.away.assert_called_once_with()
        # From All Episodes: that list again, with the card.
        app.app_screens = Mock()
        app.app_screens.choice.model.by_id = dict(one=1)
        app.rounds_from = dict(key=None, game='shs', record='one')
        app.leave_round()
        app.app_screens.open_all_episodes.assert_called_once_with()
        app.app_screens.choice.picker.enter.assert_called_once_with('one')
        app.app_screens.open_rounds.assert_called_once_with('one')


class RoundsCardTests(Case):
    """The rounds over the list (desktop_rounds_card.py; owner, 2026-12-30)."""
    ROWS = [(('play_replay', 'shs', str(n)), f'Round {n}', 'Not played yet') for n in range(20)]

    def picker(self, rows=ROWS):
        pygame.init()
        pygame.display.set_mode((8, 8))
        from exp_runtime.desktop_app_hd import AppCard
        self.info = SimpleNamespace(title='A Story', rounds='one', under=None)
        picker = HdEpisodePicker.__new__(HdEpisodePicker)
        picker.model, picker.fling, picker.drag, picker.pressed, picker.popup = SimpleNamespace(rows=[]), Mock(), None, None, None
        picker.fling.stop.return_value = False
        picker.scroll_y, picker.hits, picker.keyboard = 0, [], False
        picker.alert = RoundsCard(AppCard(), 'Football', 'A Story', rows, self.info)
        self.draw(picker)
        return picker

    def draw(self, picker):
        picker.hits = []
        picker.alert.draw(picker, pygame.Surface((768 * S, 1024 * S)))

    def tap(self, picker, point):
        picker.pointer_down(point)
        return picker.pointer_up(point)

    def test_a_tap_plays_a_round_a_drag_scrolls_and_beside_the_card_goes_back(self):
        picker = self.picker()
        area = picker.alert.list.area
        self.assertEqual(self.tap(picker, (384, area.y + 10)), ('play_replay', 'shs', '0'))
        picker.pointer_down((384, area.y + 300))
        for y in (260, 200, 124):
            picker.pointer_move((384, area.y + y))
        self.assertIsNone(picker.pointer_up((384, area.y + 124)))
        self.assertGreater(picker.alert.list.at, 100)
        picker.alert.list.fling.stop()
        picker.alert.list.at = 176.
        self.draw(picker)
        self.assertEqual(self.tap(picker, (384, area.y + 10)), ('play_replay', 'shs', '2'))
        self.assertIsNone(self.tap(picker, (384, area.y - 5)))              # (the card itself: nothing)
        self.assertEqual(self.tap(picker, (20, 500)), ('dismiss',))
        self.assertEqual(self.tap(picker, picker.alert.back.center), ('dismiss',))
        picker.close_alert()
        self.assertIs(picker.alert, self.info)
        picker.close_alert()
        self.assertIsNone(picker.alert)

    def test_the_keys_go_down_the_rows_to_back(self):
        picker = self.picker()
        self.assertIsNone(picker.alert_key(pygame.K_RETURN))                # (the first press shows the highlight)
        self.assertEqual(picker.alert_key(pygame.K_RETURN), ('play_replay', 'shs', '0'))
        for _ in range(12):
            picker.alert_key(pygame.K_DOWN)
        self.assertEqual(picker.alert_key(pygame.K_SPACE), ('play_replay', 'shs', '12'))
        self.assertGreater(picker.alert.list.at, 0)                         # (brought into view)
        for _ in range(12):
            picker.alert_key(pygame.K_DOWN)
        self.assertEqual(picker.alert_key(pygame.K_RETURN), ('dismiss',))
        self.assertEqual(picker.alert_key(pygame.K_ESCAPE), ('dismiss',))

    def test_the_card_is_as_tall_as_its_rows_and_clear_of_a_phones_bars(self):
        short = self.picker(self.ROWS[:2])
        self.assertEqual((short.alert.list.most, short.alert.list.area.height), (0, 176))
        tall = self.picker()
        tall.top_pad, tall.bottom_pad = 90, 60
        top, _header, _lines, _area, bottom = tall.alert.layout(tall)
        self.assertGreaterEqual(top, 90)
        self.assertLessEqual(bottom, 1024 - 60)

    def test_an_episodes_rounds_are_named_by_its_story_and_by_their_game_where_it_has_more_than_one(self):
        rows = [dict(kind=kind, key=f'k{n}', place=f'p{n}', name='', best=best) for n, (kind, best) in enumerate(
            (('word_game', None), ('word_game', None), ('football', dict(text='7-0'))))]
        with patch.object(episode_rounds, 'listing', return_value=rows), \
                patch.object(rounds, 'names', return_value={'p0': 'Pick!', 'p1': 'Pick!'}):
            self.assertEqual(episode_rounds.episode_page(None, 'shs', record(1)), ('Mini-Games', [
                (('play_replay', 'shs', 'k0'), 'Pick! 1', 'Word Quizzes \u00b7 Not played yet'),
                (('play_replay', 'shs', 'k1'), 'Pick! 2', 'Word Quizzes \u00b7 Not played yet'),
                (('play_replay', 'shs', 'k2'), 'Football', 'Best: 7-0')]))
            del rows[:2]
            self.assertEqual(episode_rounds.episode_page(None, 'shs', record(1)),
                             ('Football', [(('play_replay', 'shs', 'k2'), 'Game', 'Best: 7-0')]))


if __name__ == '__main__':
    unittest.main()
