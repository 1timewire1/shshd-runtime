"""Progress bundles (Data Management's Back Up / Restore Progress, owner 2026-10-30)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from exp_runtime.progress_bundle import (MANIFEST, PLAYER, BundleError, read_manifest, restore_bundle, write_bundle)


def library_folder(root, saves, *, tree=True):
    directory = Path(root)
    (directory / 'saves').mkdir(parents=True)
    for name, text in saves.items():
        (directory / 'saves' / name).write_text(text)
    if tree:
        (directory / 'dtview_tree.json').write_text('{"tree": 1}')
        (directory / 'dtsaves' / 'k').mkdir(parents=True)
        (directory / 'dtsaves' / '1.json.gz').write_bytes(b'scene')
        (directory / 'dtsaves' / 'k' / '2.json.gz').write_bytes(b'other scene')
    (directory / 'content').mkdir()
    (directory / 'content' / 'a.exp').write_bytes(b'episode')          # never in a bundle
    return directory


class BundleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_two_backups_in_one_second_still_list_newest_first(self):
        # (v1.1.1 CI, 2026-11-22: a backup and the restore's "(before restore)" one, made in one second, tied on a
        # second-precision `created` and on Windows' file times, and listed either way round.)
        source = library_folder(self.root / 'one', {'a.shs-auto.json': 'A'})
        first = write_bundle(source, 'shs', {}, {}, self.root / 'first.zip')
        second = write_bundle(source, 'shs', {}, {}, self.root / 'second.zip', note='before restore')
        self.assertLess(first['created'], second['created'])

    def test_the_newest_ten_automatic_backups_of_each_game_are_kept(self):
        # (owner, 2026-12-29: each sync and restore made one, and nothing ever removed them)
        from exp_runtime.progress_bundle import AUTOMATIC_KEPT, drop_old_backups
        source = library_folder(self.root / 'one', {'a.shs-auto.json': 'A'})
        folder = self.root / 'Backups'
        scope = dict(key='brew07', title='SHS 07', packs=[31000])

        def make(name, note='before sync', game='shs', **more):
            path = folder / f'{name}.zip'
            return path, write_bundle(source, game, {}, {}, path, note=note, **{'library': 'mine', **more})
        own = [make(f'SHS 2026-12-01 1000{n:02}', note='')[0] for n in range(12)]
        renamed = make('Keep this one')[0]
        # (another library's of the same game, and those from before a backup said whose it is: audit FX3-2)
        other = [make(f'SHS 2026-11-0{n} 110000 (before sync)', library=whose)[0] for n, whose in enumerate(('theirs', None), 1)]
        other += [make('CoD 2026-12-01 110000 (before sync)', game='cod')[0],
                 make('SHS 07 2026-12-01 110000 (before sync)', keep=lambda name: True, scope=scope)[0]]
        damaged = folder / 'SHS 2026-01-01 110000 (before sync).zip'
        damaged.write_bytes(b'not a zip')
        made = [make(f'SHS 2026-12-02 1000{n:02} ({note})', note=note)
                for n in range(13) for note in (('before sync', 'before restore')[n % 2],)]
        path, manifest = made[-1]
        drop_old_backups(path, manifest, restoring=made[1][0])
        left = {p for p in folder.iterdir()}
        kept = {p for p, _ in made[-AUTOMATIC_KEPT:]} | {made[1][0]}
        self.assertEqual(left, {*own, renamed, *other, damaged, *kept})
        for n in range(12):
            unnamed = make(f'SHS 2026-12-03 1000{n:02} (before sync)', library=None)
            drop_old_backups(*unnamed)
        self.assertEqual(len(list(folder.iterdir())), len(left) + 12)

    def test_a_whole_restore_puts_the_new_in_before_the_old_go(self):
        # Audit WIP-8: ended in between, the library had neither the old progress nor the backup's.
        import exp_runtime.progress_bundle as bundles
        source = library_folder(self.root / 'from', {'a.shs-auto.json': 'then', 'b.shs-auto.json': 'then'})
        path = self.root / 'one.zip'
        write_bundle(source, 'shs', {}, {}, path)
        mine = library_folder(self.root / 'mine', {'a.shs-auto.json': 'now', 'c.shs-auto.json': 'now'})
        (mine / 'saves' / 'a.shs-undo').mkdir()
        (mine / 'saves' / 'a.shs-undo' / '1.json.gz').write_bytes(b'undo')
        real, seen = Path.replace, []

        def replace(self, target):
            seen.append({p.name for p in (mine / 'saves').glob('*.json')})
            return real(self, target)
        with patch.object(bundles.Path, 'replace', replace):
            restore_bundle(mine, path, 'shs')
        self.assertTrue(all('a.shs-auto.json' in names for names in seen))
        self.assertEqual({p.name: p.read_text() for p in (mine / 'saves').iterdir()},
                         {'a.shs-auto.json': 'then', 'b.shs-auto.json': 'then'})

    def test_a_library_has_an_id_of_its_own_and_a_copy_another(self):
        import shutil
        from exp_runtime.progress_bundle import LIBRARY_ID, library_id, progress_files
        first, second = (library_folder(self.root / name, {'a.shs-auto.json': 'A'}) for name in ('one', 'two'))
        mine = library_id(first)
        self.assertEqual(library_id(first), mine)
        self.assertNotEqual(library_id(second), mine)
        self.assertNotIn(LIBRARY_ID, [name for name, _ in progress_files(first)])       # (never synced or restored)
        copy = self.root / 'copy'
        shutil.copytree(first, copy)
        copied = library_id(copy)
        self.assertNotEqual(copied, mine)
        self.assertEqual((library_id(first), library_id(copy)), (mine, copied))
        moved = self.root / 'moved'
        first.rename(moved)
        now = library_id(moved)             # (moved, or a copy whose first is gone since: they can't be told apart, FX3-7)
        self.assertNotIn(now, (mine, copied))
        self.assertEqual(library_id(moved), now)
        with patch('sys.platform', 'ios'):  # (an iPad's own folder has another path after each update)
            shutil.move(moved, moved.with_name('updated'))
            moved = moved.with_name('updated')
            self.assertEqual(library_id(moved), now)
        for damaged in ('{', '[]', '{"id": 5}'):
            (moved / LIBRARY_ID).write_text(damaged)
            made = library_id(moved)
            self.assertTrue(made and made != mine)
        self.assertEqual([p.name for p in moved.iterdir() if p.name.startswith('.')], [])
        with self.assertLogs(level='WARNING'):
            self.assertIsNone(library_id(self.root / 'none'))

    def test_a_save_dated_before_1980_is_bundled_as_of_1980(self):
        # (g54, 2026-11-24: restored saves dated 1970 made every Back Up Progress and sync from it fail, "ZIP does not support
        # timestamps before 1980".)
        import os
        from exp_runtime.progress_bundle import write_set
        source = library_folder(self.root / 'one', {'a.shs-auto.json': 'A', 'a.shs-shot.jpg': 'pic'})
        for path in (source / 'saves').iterdir():
            os.utime(path, (0, 0))
        target = self.root / 'old.zip'
        write_bundle(source, 'shs', {}, {}, target)
        with ZipFile(target) as bundle:
            self.assertEqual(bundle.getinfo('saves/a.shs-auto.json').date_time[0], 1980)
            self.assertEqual(bundle.read('saves/a.shs-auto.json'), b'A')
        os.utime(target, (0, 0))                             # ...and a set holding a bundle so dated
        write_set(self.root / 'set.zip', {'shs': target})
        with ZipFile(self.root / 'set.zip') as bundle:
            self.assertIn('shs.zip', bundle.namelist())

    def test_restored_and_synced_saves_keep_their_dates_so_continue_opens_the_newer(self):
        # (2026-12-27: written fresh in name order, the Save Progress slot always looked newer than the autosave)
        import os
        import time
        from types import SimpleNamespace
        from exp_runtime.menu import MenuState
        from exp_runtime.progress_bundle import merge_bundle, restore_part
        hour = int(time.time()) - 3600
        for newer, older in (('a.shs-auto.json', 'a.shs-save.json'), ('a.shs-save.json', 'a.shs-auto.json')):
            source = library_folder(self.root / newer / 'from', {newer: '{"at": "new"}', older: '{"at": "old"}'})
            os.utime(source / 'saves' / older, (hour, hour))
            os.utime(source / 'saves' / newer, (hour + 600, hour + 600))
            bundle = self.root / newer / 'one.zip'
            write_bundle(source, 'shs', {}, {}, bundle)
            for how in (restore_bundle, merge_bundle, lambda *args: restore_part(*args, lambda name: True)):
                for refuses in (False, True):                           # (a phone's storage may not take a date)
                    target = library_folder(tempfile.mkdtemp(dir=self.root) + '/to', {})
                    with patch('os.utime', side_effect=PermissionError) if refuses else patch('time.gmtime', time.gmtime):
                        how(target, bundle, 'shs')
                    state = MenuState(SimpleNamespace(directory=target, episodes=[dict(id='a', titles=['A'])], game_id='shs',
                                                      select=lambda key: dict(id=key)))
                    dates = {name: (target / 'saves' / name).stat().st_mtime_ns for name in (newer, older)}
                    with self.subTest(newer=newer, refuses=refuses):
                        if refuses:
                            self.assertGreaterEqual(dates[newer], dates[older])
                        else:
                            self.assertAlmostEqual(dates[newer] / 1e9, hour + 600, delta=2)
                            self.assertEqual(state.resume_path('a').name, newer)

    def test_a_date_no_calendar_has_is_left_out(self):
        from datetime import datetime
        from exp_runtime.progress_bundle import OLDEST, _dates
        none, real = (type('Info', (), {'date_time': when, 'filename': 'saves/a'})()
                      for when in ((1980, 0, 0, 0, 0, 0), (2026, 12, 27, 1, 2, 4)))
        self.assertEqual(_dates([none, real]), {none: OLDEST, real: int(datetime(2026, 12, 27, 1, 2, 4).timestamp()) * 10 ** 9})

    def test_a_bundle_carries_the_progress_files_and_names_and_restores_them_whole(self):
        source = library_folder(self.root / 'one', {'a.shs-auto.json': 'A', 'a.shs-shot.jpg': 'pic', 'b.shs-save.json': 'B'})
        player = dict(names={'$USR': 'Zoe'}, name_sets={'nr': {'$Emily': 'Em'}}, warp_unlocked=True, music=False)
        target = self.root / 'backups' / 'one.zip'
        manifest = write_bundle(source, 'shs', player, {'a': 'Episode A'}, target)
        self.assertEqual([entry['id'] for entry in manifest['saved']], ['a', 'b'])
        self.assertEqual((manifest['saved'][0]['title'], manifest['trees'], manifest['names']), ('Episode A', 2, 2))
        with ZipFile(target) as bundle:
            self.assertEqual(sorted(bundle.namelist()), sorted([MANIFEST, PLAYER, 'dtview_tree.json', 'dtsaves/1.json.gz',
                                                                'dtsaves/k/2.json.gz', 'saves/a.shs-auto.json',
                                                                'saves/a.shs-shot.jpg', 'saves/b.shs-save.json']))
            self.assertNotIn('music', json.loads(bundle.read(PLAYER)))      # options are not progress
        self.assertEqual(read_manifest(target)['game'], 'shs')
        other = library_folder(self.root / 'two', {'c.shs-auto.json': 'C'}, tree=False)
        (other / 'dtview').mkdir()
        (other / 'dtview' / 'x.json').write_text('{}')
        restored, names = restore_bundle(other, target, 'shs')
        self.assertEqual(names, {'names': {'$USR': 'Zoe'}, 'name_sets': {'nr': {'$Emily': 'Em'}}, 'warp_unlocked': True})
        self.assertEqual(sorted(p.name for p in (other / 'saves').iterdir()),
                         ['a.shs-auto.json', 'a.shs-shot.jpg', 'b.shs-save.json'])     # replaced, not merged
        self.assertFalse((other / 'dtview').exists())
        self.assertEqual((other / 'dtsaves' / 'k' / '2.json.gz').read_bytes(), b'other scene')
        self.assertTrue((other / 'content' / 'a.exp').exists())
        self.assertEqual([p.name for p in other.iterdir() if p.name.startswith('.')], [])   # no stage left behind

    def test_a_syncs_backup_restores_by_merging_and_leaves_the_other_episodes(self):
        # Owner, 2026-11-19 (roadmap 9.13): a "before sync" backup holds only what the sync replaced, so restoring it
        # gives those episodes their progress back and leaves every other episode's alone.
        from exp_runtime.progress_bundle import merge_bundle, overwritten, partial
        receiver = library_folder(self.root / 'receiver', {'a.shs-auto.json': 'A before', 'b.shs-auto.json': 'B'})
        incoming = library_folder(self.root / 'sender', {'a.shs-auto.json': 'A sent'}, tree=False)
        sent = self.root / 'sent.zip'
        write_bundle(incoming, 'shs', {}, {}, sent)
        backup = self.root / 'before sync.zip'
        manifest = write_bundle(receiver, 'shs', {'names': {'$USR': 'Zoe'}}, {}, backup, note='before sync',
                                keep=overwritten(sent))
        self.assertTrue(manifest['partial'] and partial(manifest))
        self.assertEqual([entry['id'] for entry in manifest['saved']], ['a'])
        merge_bundle(receiver, sent, 'shs')                                   # the sync
        (receiver / 'saves' / 'c.shs-auto.json').write_text('C played after')
        restored, names = restore_bundle(receiver, backup, 'shs')
        saves = receiver / 'saves'
        self.assertEqual({p.name: p.read_text() for p in saves.iterdir()},
                         {'a.shs-auto.json': 'A before', 'b.shs-auto.json': 'B', 'c.shs-auto.json': 'C played after'})
        self.assertEqual((receiver / 'dtview_tree.json').read_text(), '{"tree": 1}')      # untouched by either
        self.assertEqual(names, {'names': {'$USR': 'Zoe'}})
        # A sync backup from before the flag is known by its note; an ordinary backup still replaces whole.
        self.assertTrue(partial({'note': 'before sync'}))
        self.assertFalse(partial({'note': 'before restore'}) or partial({}))
        self.assertNotIn('partial', write_bundle(receiver, 'shs', {}, {}, self.root / 'whole.zip'))

    def test_a_bundle_of_the_other_game_or_with_a_stray_file_changes_nothing(self):
        source = library_folder(self.root / 'one', {'a.shs-auto.json': 'A'})
        target = self.root / 'one.zip'
        write_bundle(source, 'shs', {}, {}, target)
        other = library_folder(self.root / 'two', {'c.shs-auto.json': 'C'}, tree=False)
        with self.assertRaises(BundleError):
            restore_bundle(other, target, 'cod')
        bad = self.root / 'bad.zip'
        with ZipFile(target) as bundle, ZipFile(bad, 'w') as copy:
            for name in bundle.namelist():
                copy.writestr(name, bundle.read(name))
            copy.writestr('saves/../content/a.exp', b'replaced')
        with self.assertRaises(BundleError):
            restore_bundle(other, bad, 'shs')
        not_a_bundle = self.root / 'x.zip'
        with ZipFile(not_a_bundle, 'w') as copy:
            copy.writestr('hello.txt', 'hi')
        with self.assertRaises(BundleError):
            read_manifest(not_a_bundle)
        self.assertEqual([p.name for p in (other / 'saves').iterdir()], ['c.shs-auto.json'])
        self.assertEqual((other / 'content' / 'a.exp').read_bytes(), b'episode')

    def test_a_merge_replaces_only_the_episodes_it_holds_and_a_backup_can_take_just_those(self):
        from exp_runtime.progress_bundle import bundle_options, merge_bundle, overwritten
        sender = library_folder(self.root / 'sender', {'a.shs-auto.json': 'A new'}, tree=False)
        (sender / 'dtview').mkdir()
        (sender / 'dtview' / 'k.json').write_text('new tree')
        (sender / 'dtsaves' / 'k').mkdir(parents=True)
        (sender / 'dtsaves' / 'k' / '9.json.gz').write_bytes(b'new scene')
        sent = self.root / 'sent.zip'
        write_bundle(sender, 'shs', {'names': {'$USR': 'Zoe'}}, {}, sent, options={'autoplay': True})
        receiver = library_folder(self.root / 'receiver', {'a.shs-auto.json': 'A old', 'a.shs-save.json': 'A slot',
                                                           'c.shs-auto.json': 'C'})
        (receiver / 'dtview').mkdir()
        (receiver / 'dtview' / 'k.json').write_text('old tree')
        # What the merge would replace, backed up first (owner: the sender's "back up the receiver" switch).
        backup = self.root / 'before.zip'
        write_bundle(receiver, 'shs', {}, {}, backup, keep=overwritten(sent))
        with ZipFile(backup) as bundle:
            self.assertEqual(sorted(n for n in bundle.namelist() if '/' in n),
                             ['dtsaves/k/2.json.gz', 'dtview/k.json', 'saves/a.shs-auto.json', 'saves/a.shs-save.json'])
        manifest, player = merge_bundle(receiver, sent, 'shs')
        self.assertEqual(player, {'names': {'$USR': 'Zoe'}})
        self.assertEqual(bundle_options(sent), {'autoplay': True})
        self.assertIsNone(bundle_options(backup))
        saves = {p.name: p.read_text() for p in (receiver / 'saves').iterdir()}
        self.assertEqual(saves, {'a.shs-auto.json': 'A new', 'c.shs-auto.json': 'C'})   # a's slot went with its saves
        self.assertEqual((receiver / 'dtview' / 'k.json').read_text(), 'new tree')
        self.assertEqual(sorted(p.name for p in (receiver / 'dtsaves' / 'k').iterdir()), ['9.json.gz'])
        self.assertEqual((receiver / 'dtview_tree.json').read_text(), '{"tree": 1}')    # Football Star's: not sent
        self.assertTrue((receiver / 'dtsaves' / '1.json.gz').exists())
        self.assertEqual([p.name for p in receiver.iterdir() if p.name.startswith('.')], [])

    def test_a_set_holds_each_games_bundle_and_reads_as_either_kind_of_backup(self):
        from exp_runtime.progress_bundle import SET_FORMAT, read_backup, set_member, write_set
        shs = library_folder(self.root / 'shs', {'a.shs-auto.json': 'A', 'b.shs-save.json': 'B'})
        cod = library_folder(self.root / 'cod', {'c.shs-auto.json': 'C'}, tree=False)
        parts = {'shs': self.root / 'shs.zip', 'cod': self.root / 'cod.zip'}
        write_bundle(shs, 'shs', {}, {}, parts['shs'])
        write_bundle(cod, 'cod', {}, {}, parts['cod'])
        target = self.root / 'both.zip'
        manifest = write_set(target, parts)
        self.assertEqual((manifest['format'], manifest['games'], manifest['saved']),
                         (SET_FORMAT, ['cod', 'shs'], {'cod': 1, 'shs': 2}))
        self.assertEqual(read_backup(target)['games'], ['cod', 'shs'])
        self.assertEqual(read_backup(parts['shs'])['games'], ['shs'])           # a game's own backup reads the same way
        self.assertEqual(read_backup(parts['shs'])['saved'], {'shs': 2})
        unpacked = set_member(target, 'cod', self.root)
        restored = library_folder(self.root / 'restored', {})
        restore_bundle(restored, unpacked, 'cod')
        self.assertEqual([p.name for p in (restored / 'saves').iterdir()], ['c.shs-auto.json'])
        self.assertEqual(set_member(parts['shs'], 'shs', self.root), parts['shs'])
        with self.assertRaises(BundleError):
            set_member(target, '../x', self.root)

    def test_a_swap_that_fails_puts_the_librarys_own_progress_back(self):
        source = library_folder(self.root / 'one', {'a.shs-auto.json': 'A'})
        target = self.root / 'one.zip'
        write_bundle(source, 'shs', {}, {}, target)
        other = library_folder(self.root / 'two', {'c.shs-auto.json': 'C'})
        real_replace = Path.replace
        calls = []

        def failing(self, destination):
            calls.append(self.name)
            if len(calls) == 5:                     # partway through moving the bundle's files in
                raise OSError('disk full')
            return real_replace(self, destination)
        with patch.object(Path, 'replace', failing), self.assertRaises(OSError):
            restore_bundle(other, target, 'shs')
        self.assertEqual([p.name for p in (other / 'saves').iterdir()], ['c.shs-auto.json'])
        self.assertEqual((other / 'dtview_tree.json').read_text(), '{"tree": 1}')
        self.assertTrue((other / 'dtsaves' / 'k' / '2.json.gz').exists())


if __name__ == '__main__':
    unittest.main()
