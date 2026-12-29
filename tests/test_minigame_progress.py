"""The Mini-Games page's scores and kept games in backups and Sync (minigame_progress.py; ROADMAP 3.81 stage 6)."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from exp_runtime import mini_games, minigame_progress
from exp_runtime.arcade import ArcadeStore
from exp_runtime.data_scope import DataScope
from exp_runtime.minigame_progress import DATA, ENDLESS, everyone
from exp_runtime.progress_bundle import (MANIFEST, BundleError, merge_bundle, read_backup, read_manifest, restore_bundle,
                                         restore_part, write_bundle, write_set)
from exp_runtime.replays import FOLDER, ReplayStore


def scope(ids, key='shs/nr'):
    return DataScope(key=key, title='New Rules', whole=False, keep=lambda record: True, records=(), ids=frozenset(ids),
                     packs=frozenset({31300}))


def setUpModule():
    mini_games.offer(True)          # (off in the app: mini_games.py)


def tearDownModule():
    mini_games.offer(False)


class OffTests(unittest.TestCase):
    def test_while_off_nothing_is_collected_and_what_is_kept_stays(self):
        """v1.3.0 goes out without Mini-Games (owner, 2026-12-26): its backups are ones v1.2.2 still restores."""
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(minigame_progress, 'ArcadeStore', lambda _folder: SimpleNamespace(games=dict(memory={}))):
                self.assertEqual(minigame_progress.collect(folder)[0]['endless'], dict(memory={}))
                mini_games.offer(False)
                self.addCleanup(mini_games.offer, True)
                self.assertEqual(minigame_progress.collect(folder), (None, []))


class MiniGameProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / 'bundle.zip'

    def library(self, name, *, endless=None, run=None, games=()):
        """A library with a best at Reflex, a run left partway and kept quizzes: [(episode, place, best)]."""
        directory = self.root / name
        directory.mkdir()
        if endless:
            ArcadeStore(directory).keep_best('reflex', *endless)
        if run:
            ArcadeStore(directory).keep_run('reflex', dict(seed=1, round=2, total=run, dealt=0))
        for record, place, best in games:
            ReplayStore(directory).keep(record, place, dict(saved=name), kind='word_game', name='Quiz')
            if best is not None:
                store = ReplayStore(directory)
                key = next(key for key, entry in store.games.items() if (entry['record'], entry['place']) == (record, place))
                store.keep_best(key, best, f'Score {best}')
        return directory

    def games(self, directory):
        """{(episode, place): (its best's value, whose save it has)}"""
        store = ReplayStore(directory)
        return {(entry['record'], entry['place']): (entry['best'] and entry['best']['value'], store.state(key)['saved'])
                for key, entry in store.games.items()}

    def write(self, directory, **options):
        return write_bundle(directory, 'shs', {}, {}, self.bundle, **options)

    def sync(self, sender, receiver):
        self.write(sender, note='sync', keep=lambda name: True, mini_games=everyone)
        merge_bundle(receiver, self.bundle, 'shs')

    def test_a_backup_brings_the_scores_and_games_back_as_they_were(self):
        library = self.library('here', endless=(3, 40), games=[('one', 'a', 5)])
        manifest = self.write(library)
        self.assertEqual((manifest['version'], manifest['mini_games']), (3, 2))
        ArcadeStore(library).keep_best('reflex', 9, 900)
        ReplayStore(library).keep('two', 'b', {}, kind='word_game')
        restore_bundle(library, self.bundle, 'shs')
        self.assertEqual(ArcadeStore(library).best('reflex'), dict(round=3, total=40))
        self.assertEqual(self.games(library), {('one', 'a'): (5, 'here')})
        self.assertEqual(len(list((library / FOLDER).glob('*.gz'))), 1)

    def test_a_backup_without_mini_games_is_as_before_and_leaves_them_alone(self):
        manifest = self.write(self.library('empty'))
        self.assertEqual(manifest['version'], 1)
        self.assertNotIn('mini_games', manifest)
        library = self.library('here', endless=(3, 40), games=[('one', 'a', 5)])
        restore_bundle(library, self.bundle, 'shs')
        self.assertEqual(ArcadeStore(library).best('reflex')['total'], 40)
        self.assertEqual(self.games(library), {('one', 'a'): (5, 'here')})

    def test_a_sync_keeps_the_better_best_of_each_and_both_sides_games(self):
        sender = self.library('sender', endless=(3, 40), run=10, games=[('one', 'a', 5), ('one', 'b', 1), ('two', 'c', None)])
        receiver = self.library('receiver', endless=(5, 90), run=30, games=[('one', 'a', 2), ('one', 'b', 8), ('six', 'd', 7)])
        self.sync(sender, receiver)
        store = ArcadeStore(receiver)
        self.assertEqual((store.best('reflex')['total'], store.run('reflex')['total']), (90, 30))
        both = {('one', 'a'): (5, 'receiver'), ('one', 'b'): (8, 'receiver'), ('two', 'c'): (None, 'sender'),
                ('six', 'd'): (7, 'receiver')}
        self.assertEqual(self.games(receiver), both)
        self.sync(receiver, sender)                             # and back
        store = ArcadeStore(sender)
        self.assertEqual((store.best('reflex')['total'], store.run('reflex')['total']), (90, 30))
        self.assertEqual({key: best for key, (best, _) in self.games(sender).items()},
                         {key: best for key, (best, _) in both.items()})

    def test_a_game_moved_to_a_newer_episode_and_the_older_ones_both_stay(self):
        sender, receiver = (self.library(name, games=[('old', 'a', None)]) for name in ('sender', 'receiver'))
        ReplayStore(receiver).move('old', 'new')
        self.sync(sender, receiver)
        self.assertEqual(self.games(receiver), {('new', 'a'): (None, 'receiver'), ('old', 'a'): (None, 'sender')})

    def test_a_sync_to_an_app_from_before_them_leaves_them_out(self):
        self.write(self.library('here', endless=(3, 40)), note='sync', keep=lambda name: True)
        with ZipFile(self.bundle) as bundle:
            self.assertNotIn(DATA, bundle.namelist())
        self.assertEqual(read_manifest(self.bundle)['version'], 1)

    def test_a_games_backup_holds_and_replaces_its_own_alone(self):
        library = self.library('here', endless=(3, 40), games=[('nr', 'a', 5), ('shs', 'b', 6)])
        own = scope({'nr'})
        self.assertFalse(own.owns_mini_game(ENDLESS))
        self.assertTrue(scope({'shs'}, key='shs').owns_mini_game(ENDLESS))
        self.write(library, keep=own.owns, scope=dict(key=own.key, title=own.title, packs=own.packs),
                   mini_games=own.owns_mini_game)
        store = ReplayStore(library)
        store.reset_bests()
        store.keep('nr', 'z', dict(saved='later'), kind='word_game')
        ArcadeStore(library).keep_best('reflex', 9, 900)
        restore_part(library, self.bundle, 'shs', own.owns, own.owns_mini_game)
        self.assertEqual(self.games(library), {('nr', 'a'): (5, 'here'), ('shs', 'b'): (None, 'here')})
        self.assertEqual(ArcadeStore(library).best('reflex')['total'], 900)

    def test_a_damaged_one_changes_nothing(self):
        library = self.library('here', endless=(3, 40))
        self.write(library)
        with ZipFile(self.bundle) as bundle:
            parts = {name: bundle.read(name) for name in bundle.namelist()}
        parts[DATA] = b'{"endless": []}'
        with ZipFile(self.bundle, 'w') as bundle:
            for name, data in parts.items():
                bundle.writestr(name, data)
        with self.assertRaises(BundleError):
            restore_bundle(library, self.bundle, 'shs')
        self.assertEqual(ArcadeStore(library).best('reflex')['total'], 40)

    def test_a_game_with_no_save_in_the_bundle_is_left_out(self):
        self.write(self.library('sender', games=[('one', 'a', 5)]))
        with ZipFile(self.bundle) as bundle:
            parts = {name: bundle.read(name) for name in bundle.namelist() if not name.startswith(FOLDER)}
        with ZipFile(self.bundle, 'w') as bundle:
            for name, data in parts.items():
                bundle.writestr(name, data)
        receiver = self.library('receiver')
        merge_bundle(receiver, self.bundle, 'shs')
        self.assertEqual(self.games(receiver), {})

    def test_both_games_in_one_file(self):
        self.write(self.library('shs', endless=(3, 40)))
        target = self.root / 'set.zip'
        write_set(target, {'shs': self.bundle})
        manifest = read_backup(target)
        self.assertEqual((manifest['version'], manifest['mini_games']), (3, 1))
        with ZipFile(target) as bundle:
            self.assertEqual(json.loads(bundle.read(MANIFEST))['saved'], {'shs': 0})

    def test_a_run_on_screen_keeps_what_a_sync_brought_in(self):
        receiver = self.library('receiver')
        playing = ArcadeStore(receiver)
        self.sync(self.library('sender', endless=(5, 90)), receiver)
        self.assertFalse(playing.keep_best('reflex', 2, 20))
        self.assertEqual(ArcadeStore(receiver).best('reflex')['total'], 90)

    def test_a_sync_leaves_the_saves_the_receiver_holds_behind_and_their_bests_still_go(self):
        """Audit MINI-7: every sync sent every kept game's save again."""
        sender = self.library('sender', games=[('one', 'a', 5), ('two', 'c', 3)])
        receiver = self.library('receiver', games=[('one', 'a', 2)])
        held = ReplayStore(receiver).marks()
        write_bundle(sender, 'shs', {}, {}, self.bundle, note='sync', keep=lambda name: True, mini_games=everyone, held=held)
        with ZipFile(self.bundle) as bundle:
            self.assertEqual(sum(name.startswith(FOLDER) for name in bundle.namelist()), 1)
        merge_bundle(receiver, self.bundle, 'shs')
        self.assertEqual(self.games(receiver), {('one', 'a'): (5, 'receiver'), ('two', 'c'): (3, 'sender')})
        lacking = self.library('lacking')                       # (one that lost its copy meanwhile lists nothing it can't play)
        merge_bundle(lacking, self.bundle, 'shs')
        self.assertEqual(self.games(lacking), {('two', 'c'): (3, 'sender')})


class ReceiverTests(unittest.TestCase):
    def test_the_receiver_says_it_takes_them(self):
        from exp_runtime.sync_flow import MINI_GAMES, ReceiveHost, SendProvider
        self.assertIn(MINI_GAMES, ReceiveHost(SimpleNamespace(app=None)).TAKES)
        self.assertNotIn(MINI_GAMES, SendProvider.receiver_takes)            # (one that says nothing is v1.2.2)


if __name__ == '__main__':
    unittest.main()
