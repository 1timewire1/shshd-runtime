"""The best-score trophy's and the bonus setting's exported lists (score_lines_data.py, tools/export_score_lines.py)."""
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from exp_runtime import score_lines_data as data

DIGEST = re.compile('[0-9a-f]{16}')


class ListTests(unittest.TestCase):
    def test_every_trophy_entry_is_an_episode_file_with_digests_only(self):
        self.assertGreater(len(data.TROPHY), 350)
        for name, digests in data.TROPHY.items():
            self.assertTrue(name.endswith('.exp'), name)
            self.assertIsInstance(digests, frozenset)
            self.assertTrue(digests and all(DIGEST.fullmatch(d) for d in digests), name)

    def test_a_bundles_chapters_are_scripts_with_trophy_lines(self):
        for name, scripts in data.CHAPTERS.items():
            self.assertIn(name, data.TROPHY)
            self.assertGreater(len(scripts), 0)
            self.assertTrue(all(isinstance(s, int) and 25000 <= s < 26000 for s in scripts), name)
            self.assertEqual(list(scripts), sorted(set(scripts)))

    def test_a_gate_is_a_script_a_jump_its_test_and_its_side(self):
        self.assertGreater(len(data.GATES), 300)
        sides = set()
        for name, gates in data.GATES.items():
            for script, jump, test, on_true in gates:
                self.assertIsInstance(script, int)
                self.assertIsInstance(jump, int)
                self.assertTrue(test and test.split()[-1] in ('==', '!=', '>=', '>', '<=', '<', '&&', '||'), (name, test))
                sides.add(on_true)
        self.assertEqual(sides, {True, False})          # (64: The Kim-Provised First Date's bonus is on its false side)

    def test_verdicts_skip_or_keep_from_a_character_only_where_a_gate_is(self):
        for name, lines in data.VERDICTS.items():
            self.assertIn(name, data.GATES)
            for key, start in lines.items():
                self.assertTrue(DIGEST.fullmatch(key))
                self.assertTrue(start == -1 or start > 0, (name, key, start))


PERFECT = 'You got the authored perfect score!'
STORY = 'The authored story goes on.'


def tables(bundle=False):
    """A stand-in trophy list: PERFECT is the trophy line of 'scored.exp' (and, as a bundle, of its script 25001)."""
    from exp_runtime.promo_lines import digest
    return SimpleNamespace(TROPHY={'scored.exp': frozenset((digest(PERFECT),))},
                           CHAPTERS={'scored.exp': (25001, 25003)} if bundle else {})


def session(*texts, episode='scored.exp', bundle=False):
    from exp_runtime.runtime import Session
    from test_runtime import Resources, host_call, text_words
    from test_vm import program
    words, refs = text_words(*texts)
    calls = [call for ref in refs for call in host_call(13, ref, 0)]
    resources = Resources(program(*calls, 0x33, words=words))
    resources.record['name'] = episode
    played = Session(resources)
    played.trophy_tables = tables(bundle)
    return played


def play(played):
    from test_runtime import answer_screen
    while played.advance().name != 'finished':
        answer_screen(played)
    return played


class EarningTests(unittest.TestCase):
    def test_a_trophy_line_shown_earns_the_episode(self):
        from exp_runtime.score_lines import WHOLE
        self.assertEqual(play(session(STORY, PERFECT, STORY)).trophies, {WHOLE})
        self.assertEqual(play(session(STORY, STORY)).trophies, set())
        self.assertEqual(play(session(PERFECT, episode='elsewhere.exp')).trophies, set())     # (another episode's line)

    def test_a_bundles_line_earns_the_chapter_its_script_is(self):
        self.assertEqual(play(session(PERFECT, bundle=True)).trophies, {25001})

    def test_a_bonus_the_setting_opened_earns_nothing(self):
        played = session(PERFECT)
        played.bonus_forced = True
        self.assertEqual(play(played).trophies, set())

    def test_merge_keeps_episodes_and_a_bundle_once_all_its_chapters_are_in(self):
        from exp_runtime.score_lines import WHOLE, merge
        trophies, chapters = set(), {}
        self.assertTrue(merge(trophies, chapters, 'id', 'scored.exp', {WHOLE}, tables()))
        self.assertFalse(merge(trophies, chapters, 'id', 'scored.exp', {WHOLE}, tables()))     # (nothing new)
        self.assertEqual(trophies, {'id'})
        bundle = tables(bundle=True)
        self.assertTrue(merge(trophies, chapters, 'set', 'scored.exp', {25001}, bundle))
        self.assertNotIn('set', trophies)
        self.assertTrue(merge(trophies, chapters, 'set', 'scored.exp', {25003}, bundle))     # (a later play, the last one)
        self.assertIn('set', trophies)
        self.assertEqual(chapters, {'set': {25001, 25003}})


class KeepingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_player_json_keeps_them_and_ignores_what_it_cant_read(self):
        from exp_runtime.menu import MenuState, read_trophies
        from test_shared_settings import library
        shelf = library(self.root, 'shs', music_volume=50)
        state = MenuState(shelf)
        state.trophies, state.chapter_trophies = {'b', 'a'}, {'s': {25003, 25001}}
        state.persist()
        saved = json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))
        self.assertEqual((saved['trophies'], saved['chapter_trophies']), (['a', 'b'], {'s': [25001, 25003]}))
        again = MenuState(shelf)
        self.assertEqual((again.trophies, again.chapter_trophies), ({'a', 'b'}, {'s': {25001, 25003}}))
        self.assertEqual(read_trophies(dict(trophies='x', chapter_trophies={'s': ['1', 2], 3: [4], 't': 'u'})),
                         (set(), {'s': {2}}))

    def test_a_checkpoint_keeps_the_live_games_trophies(self):
        from exp_runtime.menu import MenuState
        from exp_runtime.score_lines import WHOLE
        from test_shared_settings import library
        shelf = library(self.root, 'shs', music_volume=50)
        state = MenuState(shelf)
        live = SimpleNamespace(trophies={WHOLE}, resources=SimpleNamespace(record={'id': 'e1', 'name': 'x.exp'}),
                               save=lambda path: path)
        state.checkpoint(live)
        self.assertEqual(json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))['trophies'], ['e1'])

    def test_the_app_keeps_them_at_once_and_a_newer_copy_has_its_old_copys(self):
        from exp_runtime.application import Application
        from exp_runtime.score_lines import WHOLE
        state = SimpleNamespace(trophies=set(), chapter_trophies={}, persist=Mock())
        state.keep_trophies = lambda session: MenuStateLike.keep(state, session)
        app = SimpleNamespace(state=state, _attempt=lambda work: work(),
                              library=SimpleNamespace(episodes=[{'id': 'old'}, {'id': 'new', 'carries': ['older']}]))
        app.trophy_ids = lambda library=None, state=None: Application.trophy_ids(app, library, state)
        app.game = SimpleNamespace(session=SimpleNamespace(trophies=set(),
                                                           resources=SimpleNamespace(record={'id': 'old', 'name': 'o.exp'})))
        Application.keep_trophies(app)
        state.persist.assert_not_called()                               # nothing earned yet
        app.game.session.trophies.add(WHOLE)
        Application.keep_trophies(app)
        Application.keep_trophies(app)
        state.persist.assert_called_once()                              # kept once, not every frame after
        self.assertEqual(app.trophies, {'old'})
        state.trophies.add('older')                                     # earned before a newer copy replaced it
        self.assertEqual(app.trophy_ids(), {'old', 'new'})

    def test_back_up_restore_and_sync_carry_them(self):
        from exp_runtime.application import Application
        from exp_runtime.progress_bundle import PLAYER_KEYS
        from exp_runtime.sync_flow import SyncFlow
        self.assertTrue({'trophies', 'chapter_trophies'} <= set(PLAYER_KEYS))
        bundle = tables(bundle=True)
        state = SimpleNamespace(names={}, name_sets={}, warp_unlocked=False, finished=set(), persist=Mock(),
                                trophies={'z'}, chapter_trophies={'s': {25001}})
        state.settle_trophies = lambda: MenuStateLike.settle(state, bundle)
        Application.restore_player(state, {'trophies': ['a'], 'chapter_trophies': {'s': [25003]}})
        self.assertEqual((state.trophies, state.chapter_trophies), ({'a'}, {'s': {25003}}))   # a restore puts back the backup's
        SyncFlow(SimpleNamespace(state=state)).apply({'trophies': ['b'], 'chapter_trophies': {'s': [25001]}}, None, state)
        self.assertEqual(state.trophies, {'a', 'b', 's'})              # a sync adds the sender's, and completes the bundle
        self.assertEqual(state.chapter_trophies, {'s': {25001, 25003}})


class MenuStateLike:
    """The two MenuState methods the stand-in states above borrow (they take the library from a stub)."""
    @staticmethod
    def keep(state, session):
        from exp_runtime.menu import MenuState
        return MenuState.keep_trophies(state, session)

    @staticmethod
    def settle(state, bundle):
        from exp_runtime import score_lines
        for record_id, chapters in state.chapter_trophies.items():
            if score_lines.complete('scored.exp', chapters, bundle):
                state.trophies.add(record_id)


if __name__ == '__main__':
    unittest.main()
