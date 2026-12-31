"""F3 (owner, 2026-11-29; ROADMAP 3.47): Recently Played in an add-on game without air dates, and the last-played times
behind it (player.json `played`), backed up, restored, synced and cleared with the saves."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class RecentlyPlayedRowsTests(unittest.TestCase):
    def test_the_played_come_first_latest_first_then_not_played_yet_in_the_games_order(self):
        from exp_runtime.episode_index import PickerRow
        from exp_runtime.game_chooser import NOT_PLAYED, recently_played_rows
        rows = [PickerRow('all', '', tuple(dict(id=k) for k in 'abcde'))]
        out = recently_played_rows(rows, {'d': 10.0, 'b': 30.0, 'x': 99.0})
        self.assertEqual([(row.key, row.title, [r['id'] for r in row.episodes]) for row in out],
                         [('played', '', ['b', 'd']), ('played:none', NOT_PLAYED, ['a', 'c', 'e'])])
        self.assertEqual([row.key for row in recently_played_rows(rows, {})], ['played:none'])
        self.assertEqual([row.key for row in recently_played_rows(rows, dict.fromkeys('abcde', 1.0))], ['played'])


class PlayedTimesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_player_json_keeps_them_and_ignores_what_it_cant_read(self):
        from exp_runtime.menu import MenuState, read_played
        from test_shared_settings import library
        shelf = library(self.root, 'shs', music_volume=50)
        state = MenuState(shelf)
        self.assertEqual(state.played, {})
        state.played = {'b': 20.5, 'a': 10.0}
        state.persist()
        saved = json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['played'], {'a': 10.0, 'b': 20.5})
        self.assertEqual(MenuState(shelf).played, {'a': 10.0, 'b': 20.5})
        self.assertEqual(read_played(dict(played={'a': 'x', 'b': -1, 'c': 3, 4: 5.0, 'd': True})), {'c': 3.0})
        self.assertEqual(read_played(dict(played=[1])), {})

    def test_starting_an_episode_notes_it_and_a_newer_copy_has_its_old_copys(self):
        from exp_runtime.application import Application
        state = SimpleNamespace(played={}, persist=Mock())
        app = SimpleNamespace(state=state, _attempt=lambda work: work(),
                              library=SimpleNamespace(episodes=[{'id': 'a'}, {'id': 'new', 'carries': ['old']},
                                                                {'id': 'c'}]))
        Application.note_played(app, 'a')
        state.persist.assert_called_once()
        self.assertGreater(state.played['a'], 1.7e9)
        state.played['old'] = 50.0                          # played before a newer copy replaced it
        self.assertEqual(set(Application.played_times(app)), {'a', 'new'})
        self.assertEqual(Application.played_times(app)['new'], 50.0)

    def test_back_up_restore_and_sync_carry_them_with_the_trophies(self):
        from exp_runtime.application import Application
        from exp_runtime.progress_bundle import PLAYER_KEYS
        from exp_runtime.sync_flow import SyncFlow
        self.assertIn('played', PLAYER_KEYS)
        state = SimpleNamespace(names={}, name_sets={}, warp_unlocked=False, finished={'a'}, persist=Mock(),
                                trophies={'a'}, chapter_trophies={'s': {25001}}, played={'a': 10.0, 'b': 40.0},
                                settle_trophies=lambda: None)
        backup = Application.player_data(SimpleNamespace(state=state))
        # (C4's trophies were left out of a backup: only names, the warp lock and the finished went)
        self.assertEqual((backup['trophies'], backup['chapter_trophies']), (['a'], {'s': [25001]}))
        self.assertEqual(backup['played'], {'a': 10.0, 'b': 40.0})
        Application.restore_player(state, {'played': {'c': 5.0}})
        self.assertEqual(state.played, {'c': 5.0})                     # a restore puts back the backup's
        SyncFlow(SimpleNamespace(state=state)).apply({'played': {'c': 1.0, 'd': 7.0}}, None, state)
        self.assertEqual(state.played, {'c': 5.0, 'd': 7.0})           # a sync keeps the later of the two
        from exp_runtime.sync_flow import SendProvider
        sent = SendProvider.player_data(SimpleNamespace(categories={'progress'}), state)
        self.assertEqual(sent['played'], {'c': 5.0, 'd': 7.0})


class RecentlyPlayedScreenTests(unittest.TestCase):
    def test_the_list_is_titled_recently_played_and_each_row_says_when(self):
        import time
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        from exp_runtime.episode_picker import PickerModel
        when = time.mktime((2026, 11, 29, 12, 0, 0, 0, 0, -1))
        model = SimpleNamespace(recent={'a': when}, chronological=True)
        lister = SimpleNamespace(choosing=None, locked=None, model=model)
        self.assertEqual(HdEpisodeList.title_text(lister), 'Recently Played')
        picker = SimpleNamespace(recent={'a': when})
        self.assertEqual(PickerModel.subtitle(picker, {'id': 'a'}), 'Played 11/29/2026')
        self.assertEqual(PickerModel.subtitle(picker, {'id': 'b'}), '')

    def test_the_info_card_says_when_it_was_last_played(self):
        # G4 (owner, 2026-11-29): on episodes that have a card (a description or a store listing); none gain one by it
        import time
        from types import SimpleNamespace
        from exp_runtime.episode_picker import EpisodeInfo, PickerModel
        when = time.mktime((2026, 11, 29, 12, 0, 0, 0, 0, -1))
        model = SimpleNamespace(played_times=lambda: {'a': when}, lines_seen=lambda record: None, has_rounds=lambda record: False)
        model.card_info = lambda record: EpisodeInfo('A', 'Text.', None, None) if record['id'] != 'none' else None
        self.assertEqual(PickerModel.info(model, {'id': 'a'}).played, 'Last played: 11/29/2026')
        self.assertIsNone(PickerModel.info(model, {'id': 'b'}).played)
        self.assertIsNone(PickerModel.info(model, {'id': 'none'}))

    def test_the_info_card_says_how_much_of_it_is_read(self):
        # ROADMAP 3.59 (brainstorm, 2026-11-29): "Lines seen: 62%", by the count the row's percentage uses
        from types import SimpleNamespace
        from zlib import crc32
        from exp_runtime import unread
        from exp_runtime.episode_picker import EpisodeInfo, PickerModel
        texts = [f'Line {n}.' for n in range(8)]
        count = unread.Count(frozenset(crc32(t.encode()) for t in texts), frozenset())
        keys = {f'25001:{(n << 32) | crc32(t.encode())}' for n, t in enumerate(texts[:5])}
        model = SimpleNamespace(played_times=lambda: {}, count=lambda record: count, has_rounds=lambda record: False,
                                read_lines=lambda: {'a': keys, 'all': {f'25001:{crc32(t.encode())}' for t in texts}})
        model.lines_seen = lambda record: PickerModel.lines_seen(model, record)
        model.card_info = lambda record: EpisodeInfo('A', 'Text.', None, None)
        self.assertEqual(PickerModel.info(model, {'id': 'a'}).seen, 'Lines seen: 62%')
        self.assertEqual(PickerModel.info(model, {'id': 'all'}).seen, 'Lines seen: 100%')
        self.assertIsNone(PickerModel.info(model, {'id': 'b'}).seen)                    # nothing read yet
        from unittest import mock
        with mock.patch.object(unread, 'UNCOUNTED_PACKS', frozenset({31700})):
            self.assertIsNone(PickerModel.info(model, {'id': 'a', 'pack_id': 31700}).seen)  # a pack not counted
        model.count = lambda record: None
        self.assertIsNone(PickerModel.info(model, {'id': 'a'}).seen)                    # not counted yet

    def test_the_main_menu_button_is_recently_played_only_in_an_undated_add_on_game(self):
        from exp_runtime.application import Application
        records = [dict(id='nr', pack_id=31300, episode_id=1), dict(id='fe', pack_id=31600, episode_id=3)]
        app = SimpleNamespace(library=SimpleNamespace(game_id='shs', episodes=records), game_view=None)
        self.assertFalse(Application.recently_played(app))            # SHS itself
        app.game_view = dict(packs={31300})
        self.assertTrue(Application.recently_played(app))             # New Rules: no air dates
        app.game_view = dict(packs={31600})
        self.assertFalse(Application.recently_played(app))            # '11: its own dates (Now Airing)
        self.assertTrue(Application.airing_shown(app))


if __name__ == '__main__':
    unittest.main()
