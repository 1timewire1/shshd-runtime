"""What a sync or a restored backup leaves behind when something is wrong with it (the audit's SYNC-1 to SYNC-22, REL-7,
MINI-2 and MINI-3; 2026-12-28)."""
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZIP_DEFLATED, ZipFile

from exp_runtime import lan_sync, mini_games
from exp_runtime.arcade import ArcadeStore
from exp_runtime.content import ContentLibrary, digest
from exp_runtime.lan_sync import Channel, Receiver, SendSession, SyncError, peer_words
from exp_runtime.menu import MenuState, read_played
from exp_runtime.progress_bundle import (MANIFEST, PLAYER, BundleError, check_bundle, merge_bundle, newer_copies, overwritten,
                                         read_backup, read_manifest, restore_bundle, restore_part, restored_player, write_bundle,
                                         write_set)
from exp_runtime.sync_flow import ReceiveHost, SendProvider, SyncFlow
from test_episode_versions import LibraryCase, episode
from test_lan_sync import Host, Provider, free_port, wait


def folder(root, **files):
    """A library folder with progress files: `a_auto='x'` is saves/a.shs-auto.json."""
    (Path(root) / 'saves').mkdir(parents=True)
    for name, text in files.items():
        (Path(root) / 'saves' / (name.replace('_', '.shs-') + '.json')).write_text(text)
    return Path(root)


def saves(root):
    return {path.name.replace('.shs-', '_')[:-5]: path.read_text() for path in sorted((Path(root) / 'saves').glob('*.json'))}


def rewrite(path, **members):
    """The bundle at `path` with members (by their name up to the dot) changed: bytes, or a function of their JSON."""
    with ZipFile(path) as bundle:
        held = {name: bundle.read(name) for name in bundle.namelist()}
    for key, value in members.items():
        name = next(name for name in held if name.split('.')[0] == key)
        held[name] = value if isinstance(value, bytes) else json.dumps(value(json.loads(held[name]))).encode()
    with ZipFile(path, 'w', ZIP_DEFLATED) as bundle:
        for name, data in held.items():
            bundle.writestr(name, data)


class Temporary(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)


class BundleTests(Temporary):
    def bundle(self, name='one', player=None, **files):
        path = self.root / f'{name}.zip'
        write_bundle(folder(self.root / f'{name}-from', **files), 'shs', player or {}, {}, path)
        return path

    def test_a_damaged_member_is_a_message_and_changes_nothing(self):
        path = self.bundle(a_auto=json.dumps(dict(text='a saved game ' * 50, n=list(range(400)))))
        data = bytearray(path.read_bytes())
        with ZipFile(path) as bundle:
            info = bundle.getinfo('saves/a.shs-auto.json')
        start = info.header_offset + 30 + len(info.filename) + 20
        for index in range(start, start + 8):
            data[index] ^= 0xff
        path.write_bytes(data)
        self.assertEqual(read_manifest(path)['game'], 'shs')                # (its listing still reads)
        mine = folder(self.root / 'mine', a_auto='mine', b_auto='b')
        for how in (restore_bundle, merge_bundle, lambda *args: restore_part(*args, lambda name: True)):
            with self.assertRaisesRegex(BundleError, 'damaged'):
                how(mine, path, 'shs')
            self.assertEqual(saves(mine), dict(a_auto='mine', b_auto='b'))
            self.assertEqual([p.name for p in mine.iterdir()], ['saves'])    # no stage left
        with self.assertRaises(BundleError):
            check_bundle(path, 'shs')

    def test_a_manifest_with_odd_values_is_no_backup(self):
        for change in (dict(created=5), dict(note=[]), dict(saved=5), dict(saved=[5]), dict(saved=[dict(id=5)]), dict(scope=[])):
            path = self.bundle(f'odd{len(list(self.root.iterdir()))}', a_auto='a')
            rewrite(path, manifest=lambda data: dict(data, **change))
            with self.subTest(change=change):
                for read in (read_manifest, read_backup, lambda p: check_bundle(p, 'shs')):
                    self.assertRaises(BundleError, read, path)
        path = self.bundle('deep', a_auto='a')
        rewrite(path, manifest=b'[' * 100000 + b']' * 100000)
        self.assertRaises(BundleError, read_manifest, path)
        both = self.root / 'both.zip'
        write_set(both, {'shs': self.bundle('part', a_auto='a')})
        for change in (dict(games=[5]), dict(saved=dict(shs='2')), dict(created=5)):
            rewrite(both, manifest=lambda data: dict(data, **change))
            self.assertRaises(BundleError, read_backup, both)

    def test_a_members_size_is_checked_before_it_is_read(self):
        path = self.bundle(a_auto='a')
        with patch('exp_runtime.progress_bundle.MAX_FILE', 0), self.assertRaisesRegex(BundleError, 'too large'):
            check_bundle(path, 'shs')
        with patch('exp_runtime.progress_bundle.shutil.disk_usage', return_value=SimpleNamespace(free=0)):
            mine = folder(self.root / 'mine', a_auto='mine')
            with self.assertRaisesRegex(BundleError, 'free space'):
                merge_bundle(mine, path, 'shs')
            self.assertEqual(saves(mine), dict(a_auto='mine'))

    def test_a_time_no_float_holds_is_left_out(self):
        self.assertEqual(read_played(dict(played=dict(a=10 ** 400, b=5, c=float('inf'), d=-1))), dict(b=5.0))

    def test_a_merge_that_fails_part_way_leaves_every_save_as_it_was(self):
        path = self.bundle(a_auto='new', a_save='new', b_auto='new')
        real = Path.replace
        for how in (merge_bundle, lambda *args: restore_part(*args, lambda name: True), restore_bundle):
            for fails_at in range(1, 5):
                mine = folder(tempfile.mkdtemp(dir=self.root) + '/mine', a_auto='mine', b_auto='mine', b_save='mine', c_auto='c')
                before, moves = saves(mine), []

                def replace(self, target):
                    moves.append(self)
                    if len(moves) == fails_at:
                        raise OSError('No space left on device')
                    return real(self, target)
                with self.subTest(fails_at=fails_at), patch.object(Path, 'replace', replace):
                    try:
                        how(mine, path, 'shs')
                    except OSError:
                        self.assertEqual(saves(mine), before)
                    else:
                        self.assertLess(len(moves), fails_at)

    def test_a_merge_cut_short_leaves_every_episode_a_save(self):
        """Killed between two files (no way back is run): what isn't replaced yet is still there."""
        path = self.bundle(a_auto='new', b_auto='new')
        mine = folder(self.root / 'mine', a_auto='mine', a_save='mine', b_auto='mine')
        real, seen = Path.replace, []

        def replace(self, target):
            seen.append(saves(mine))
            return real(self, target)
        with patch.object(Path, 'replace', replace):
            merge_bundle(mine, path, 'shs')
        self.assertTrue(all({'a_auto', 'b_auto'} <= set(held) for held in seen))
        self.assertEqual(saves(mine), dict(a_auto='new', b_auto='new'))     # (the slot the sender lacks goes, last)

    def test_the_saves_own_times_travel_not_the_zips(self):
        """The night the clocks go back: the slot at 01:50, the autosave twenty minutes later at 01:10."""
        source = folder(self.root / 'from', a_auto='later', a_save='earlier')
        now = time.time_ns()
        for name, when in (('save', now - 2 * 10 ** 9), ('auto', now - 10 ** 9)):
            os.utime(source / 'saves' / f'a.shs-{name}.json', ns=(when, when))
        path = self.root / 'one.zip'
        write_bundle(source, 'shs', {}, {}, path)
        with ZipFile(path) as bundle:
            held = {name: bundle.read(name) for name in bundle.namelist()}
        with ZipFile(path, 'w') as bundle:
            from zipfile import ZipInfo
            for name, data in held.items():
                bundle.writestr(ZipInfo(name, (2026, 11, 1, 1, 50 if 'save.' in name else 10, 0)), data)
        mine = folder(self.root / 'mine')
        merge_bundle(mine, path, 'shs')
        times = {name: (mine / 'saves' / f'a.shs-{name}.json').stat().st_mtime_ns for name in ('auto', 'save')}
        self.assertGreater(times['auto'], times['save'])

    def test_saves_from_a_clock_ahead_keep_their_order_and_one_without_a_date_is_oldest(self):
        from exp_runtime.progress_bundle import _dates
        ahead = time.time_ns() + 3600 * 10 ** 9
        infos = [type('Info', (), dict(filename=name, date_time=(1980, 0, 0, 0, 0, 0)))() for name in ('new', 'old', 'same', 'none')]
        kept = _dates(infos, dict(new=ahead + 5, old=ahead, same=ahead, none='x'))
        new, old, same, none = (kept[info] for info in infos)
        self.assertLessEqual(new, time.time_ns())
        self.assertTrue(none < old == same < new)

    def test_a_syncs_backup_gives_the_names_back_and_leaves_the_marks(self):
        """Owner, 2026-12-28 (SYNC-16): what was earned since the sync stays."""
        player = dict(names={'$USR': 'Zoe'}, stores={}, finished=['a'], trophies=['a'], played=dict(a=1), read_lines={},
                      warp_unlocked=False)
        self.assertEqual(restored_player(dict(partial=True), player), dict(names={'$USR': 'Zoe'}, stores={}))
        self.assertEqual(restored_player(dict(note='before sync'), player), dict(names={'$USR': 'Zoe'}, stores={}))
        self.assertEqual(restored_player({}, player), player)

    def test_a_game_restores_only_the_marks_an_old_backup_holds(self):
        from exp_runtime.application import Application
        from exp_runtime.data_scope import DataScope
        scope = DataScope(key='shs', title='SHS', whole=False, keep=lambda record: True, records=(),
                          ids=frozenset('ab'), packs=frozenset())
        def state():
            library = SimpleNamespace(directory=folder(tempfile.mkdtemp(dir=self.root) + '/x'), episodes=[dict(id='a')], game_id='shs',
                                      select=lambda key: dict(id=key))
            made = MenuState(library)
            made.finished, made.trophies, made.played = {'a', 'b'}, {'a', 'b'}, {'a': 10., 'b': 20.}
            made.read_lines, made.names = {'a': {'1:1'}}, {'$USR': 'Max'}
            return made
        old = dict(names={'$USR': 'Zoe'}, name_sets={}, finished=['a'], warp_unlocked=False)
        part, whole = state(), state()
        Application.restore_player_part(part, old, scope)
        Application.restore_player(whole, old)
        for held in (part, whole):
            self.assertEqual((held.finished, held.trophies, held.played, held.read_lines, held.names),
                             ({'a'}, whole.trophies, {'a': 10., 'b': 20.}, {'a': {'1:1'}}, {'$USR': 'Zoe'}))
        self.assertTrue(part.trophies)

    def test_a_sync_merges_whatever_its_bundle_says(self):
        """SYNC-19: a bundle without the `partial` mark emptied the game on the receiver."""
        empty = self.bundle('empty')
        mine = folder(self.root / 'mine', a_auto='mine', b_auto='mine')
        restore_part(mine, empty, 'shs', lambda name: True, merge=True)
        self.assertEqual(saves(mine), dict(a_auto='mine', b_auto='mine'))
        restore_part(mine, empty, 'shs', lambda name: True)                 # (Restore Progress of a whole backup)
        self.assertEqual(saves(mine), {})

    def test_an_older_builds_saves_go_to_the_copy_that_carries_it(self):
        episodes = [dict(id='new', carries=['old', 'older', 'held']), dict(id='held')]
        into = newer_copies(episodes)
        self.assertEqual(into, dict(old='new', older='new'))
        path = self.bundle(old_auto='theirs', held_auto='h')
        for how in (merge_bundle, restore_bundle):
            mine = folder(tempfile.mkdtemp(dir=self.root) + '/mine', new_auto='mine', new_save='mine')
            self.assertTrue(overwritten(path, into)('saves/new.shs-save.json'))
            how(mine, path, 'shs', into)
            self.assertEqual(saves(mine), dict(new_auto='theirs', held_auto='h'))
        both = self.bundle('both', old_auto='theirs', new_auto='newer')     # (the sender has the newer copy too)
        mine = folder(self.root / 'last')
        merge_bundle(mine, both, 'shs', into)
        self.assertEqual(saves(mine)['new_auto'], 'newer')

    def test_a_both_games_backup_is_checked_whole_before_the_first_game_changes(self):
        """SYNC-18, through the chooser's own Restore."""
        from contextlib import contextmanager
        from exp_runtime.desktop_app_hd import AppOptions
        path = self.root / 'both.zip'
        for game in ('shs', 'cod'):
            write_bundle(folder(self.root / f'{game}-from', a_auto='then'), game, {}, {}, self.root / f'{game}.zip')
        for broken in (True, False):
            here = {game: folder(self.root / f'{game}{broken}', a_auto='now') for game in ('shs', 'cod')}
            write_set(path, {'shs': self.root / 'shs.zip', 'cod': self.root / 'cod.zip'})
            if broken:
                with ZipFile(path) as bundle:
                    held = {name: bundle.read(name) for name in bundle.namelist()}
                held['cod.zip'] = held['shs.zip']
                with ZipFile(path, 'w') as bundle:
                    for name, data in held.items():
                        bundle.writestr(name, data)

            @contextmanager
            def opened(game):
                if game == 'cod' and not broken:
                    raise OSError('The drive has gone')
                yield SimpleNamespace(directory=here[game], episodes=[dict(id='a')]), None
            app = SimpleNamespace(games_with_libraries=lambda: ['shs', 'cod'], opened_library=opened, player_data=lambda state: {},
                                  back_up_progress=Mock(), restore_player=Mock(), backup_when=lambda manifest: 'then',
                                  start_data_job=lambda title, job, done: done(job(None)), settings=Mock())
            options = AppOptions.__new__(AppOptions)
            options.app, options.values = app, dict
            options.restore_choices = dict(row=(path, read_backup(path)))
            options.confirm, options.notice = lambda title, text, verb, run: run(), Mock()
            if broken:
                self.assertRaises(BundleError, options.restore_backup, 'row')
                app.back_up_progress.assert_not_called()
                self.assertEqual(saves(here['shs']), dict(a_auto='now'))
            else:
                options.restore_backup('row')
                title, text = options.notice.call_args.args
                self.assertEqual(title, 'Restore Not Finished')
                self.assertIn('Surviving High School: 1 saved game restored.', text)
                self.assertIn('Cause of Death was not restored: The drive has gone', text)


class MiniGameTests(Temporary):
    def setUp(self):
        super().setUp()
        mini_games.offer(True)
        self.addCleanup(mini_games.offer, False)

    def test_a_wrong_shaped_kept_game_is_dropped_and_the_restore_goes_on(self):
        source = folder(self.root / 'from', a_auto='theirs')
        ArcadeStore(source).keep_best('reflex', 3, 100)
        path = self.root / 'one.zip'
        write_bundle(source, 'shs', {}, {}, path)
        entry = dict(kind=[], record=[], place='p', name='n', best=None)
        rewrite(path, mini_games=lambda data: dict(data, replays=dict(abc=entry, other=5)))
        with ZipFile(path, 'a') as bundle:      # (its save too, or its entry isn't looked at: audit FXD-8)
            bundle.writestr('replays/abc.json.gz', b'x')
        for how in (merge_bundle, restore_bundle):
            mine = folder(tempfile.mkdtemp(dir=self.root) + '/mine', a_auto='mine')
            how(mine, path, 'shs')
            self.assertEqual(saves(mine), dict(a_auto='theirs'))
            self.assertEqual(ArcadeStore(mine).best('reflex'), dict(round=3, total=100))

    def test_a_run_played_out_on_one_device_does_not_come_back_from_the_other(self):
        a, b = ArcadeStore(self.root), ArcadeStore(folder(self.root / 'b'))
        run = dict(seed=7, round=5, total=3000, dealt=0)
        a.keep_run('reflex', run)
        b.take(a.games, merge=True)
        self.assertEqual(b.run('reflex'), run)
        b.keep_best('reflex', 6, 3500)
        b.keep_run('reflex', None)                                          # played to its end on b
        b.take(a.games, merge=True)
        self.assertIsNone(b.run('reflex'))
        a.take(b.games, merge=True)
        self.assertIsNone(a.run('reflex'))
        fresh = dict(seed=8, round=2, total=200, dealt=0)                   # a new one, lower than the best, still travels
        a.keep_run('reflex', fresh)
        b.take(a.games, merge=True)
        self.assertEqual(b.run('reflex'), fresh)
        again = ArcadeStore(self.root)
        self.assertEqual((again.run('reflex'), again.ended('reflex')), (fresh, [7]))


class ConnectionTests(Temporary):
    def setUp(self):
        super().setUp()
        self.host, self.provider = Host(), Provider(self.root, ['b'])
        self.provider.receiver_takes = frozenset()

    def receiver(self):
        receiver = Receiver(self.root / 'stage', name='Phone', app_version='', game='shs', host=self.host, port=0,
                            bind='127.0.0.1', beacon_addresses=['127.0.0.1'], discovery_port=free_port())
        self.addCleanup(receiver.stop)
        return receiver

    def pair(self, **options):
        receiver = self.receiver()
        sender = SendSession('127.0.0.1', receiver.port, name='PC', app_version='', backup=False, provider=self.provider,
                             **dict(dict(games=('shs',), categories=('progress', 'episodes')), **options)).start()
        self.addCleanup(sender.cancel)
        self.assertTrue(wait(self, lambda: sender.status == 'confirm' and receiver.session is not None
                             and receiver.session.status == 'confirm'))
        return sender, receiver.session

    def yes(self, *sessions):
        for session in sessions:
            session.confirm(True)

    def test_a_strangers_frames_do_not_end_the_wait(self):
        receiver = self.receiver()
        deep = b'[' * 30000 + b']' * 30000
        frames = [struct.pack('>I', len(deep)) + deep, struct.pack('>I', 1 << 19) + b' ' * 10]
        frames += [struct.pack('>I', len(data)) + data for data in (
            json.dumps(dict(type=kind, message='Send money')).encode() for kind in ('cancel', 'item', 'confirm'))]
        for frame in frames:
            with socket.create_connection(('127.0.0.1', receiver.port)) as stranger:
                stranger.sendall(frame)
                stranger.settimeout(5)
                try:
                    self.assertEqual(stranger.recv(1), b'')                 # let go, unanswered
                except ConnectionError:
                    pass
            self.assertIsNotNone(lan_sync.probe('127.0.0.1', receiver.port))
        self.assertIsNone(receiver.session)

    def test_the_receiver_says_which_replays_it_holds_only_once_both_agreed(self):
        """Audit MINI-7. Two that know the frame use it; a sync with one that doesn't goes on as before."""
        self.host.TAKES, self.host.held = (lan_sync.HELD,), Mock(return_value=['m1', 5, 'm2'])
        sender, receiver = self.pair()
        self.host.held.assert_not_called()                                  # (nothing before the person here agreed)
        self.yes(sender, receiver)
        self.assertTrue(wait(self, lambda: sender.status == 'done' and receiver.status == 'done'), (sender.message, receiver.message))
        self.assertEqual(self.provider.receiver_holds, dict(shs=frozenset(('m1', 'm2'))))
        self.host.TAKES, self.provider.receiver_holds = (), None            # (one from before it)
        sender, receiver = self.pair()
        self.yes(sender, receiver)
        self.assertTrue(wait(self, lambda: sender.status == 'done' and receiver.status == 'done'), (sender.message, receiver.message))
        self.assertIsNone(self.provider.receiver_holds)

    def test_a_dripping_first_frame_is_cut_off_in_time(self):
        receiver = self.receiver()
        with patch('exp_runtime.lan_sync.PROBE_REPLY_S', .5), socket.create_connection(('127.0.0.1', receiver.port)) as drip:
            drip.sendall(struct.pack('>I', 1000))
            ended = threading.Event()

            def dripping():
                try:
                    while not ended.wait(.1):
                        drip.sendall(b' ')
                except OSError:
                    pass
            thread = threading.Thread(target=dripping)
            thread.start()
            try:
                self.assertIsNotNone(lan_sync.probe('127.0.0.1', receiver.port, reply_timeout=3))
            finally:
                ended.set()
                thread.join()

    def test_what_a_peer_sends_to_be_shown_is_one_short_line(self):
        self.assertEqual(peer_words('a\nb\x07 \u202ec'), 'a b c')
        self.assertEqual(len(peer_words('x' * 10 ** 6)), 400)
        self.assertEqual(peer_words(5), '5')
        sender, incoming = self.pair()
        self.host.fail = 'word ' * 5000
        self.yes(sender, incoming)
        self.assertTrue(wait(self, lambda: sender.finished))
        self.assertLessEqual(len(sender.message), 400)

    def test_a_cancel_reaches_the_other_side_whatever_it_is_doing(self):
        big = self.root / 'big.exp'
        with big.open('wb') as stream:
            stream.truncate(400 << 20)
        self.provider.items = lambda games, wanted, addons=None: [('progress', 'shs/progress.zip', b'x'),
                                                                  ('episode', 'shs/0/b.exp', big)]
        real = Channel._recv

        def slow(channel, *args):                                          # (so the file is still going)
            time.sleep(.002)
            return real(channel, *args)
        for role in ('receiver', 'sender'):
            with self.subTest(role=role), patch.object(Channel, '_recv', slow):
                sender, incoming = self.pair()
                self.yes(sender, incoming)
                self.assertTrue(wait(self, lambda: incoming.progress == 'Receiving 2 of 2'))
                mine, other = (incoming, sender) if role == 'receiver' else (sender, incoming)
                began = time.monotonic()
                mine.cancel()
                self.assertTrue(wait(self, lambda: mine.finished and other.finished, 5))
                self.assertLess(time.monotonic() - began, 4)
                self.assertEqual((mine.status, mine.message), ('failed', lan_sync.CANCELLED))
                self.assertEqual((other.status, other.message),
                                 ('failed', lan_sync.CANCELLED_THERE if role == 'receiver' else lan_sync.LOST))
                self.assertIsNone(self.host.applied)

    def test_a_cancel_while_the_sender_packs_is_told_as_one(self):
        packing, go = threading.Event(), threading.Event()
        items = self.provider.items
        self.provider.items = lambda *args: (packing.set(), go.wait(10), items(*args))[-1]
        with patch('exp_runtime.lan_sync.PART_S', .2):
            sender, incoming = self.pair()
            self.yes(sender, incoming)
            self.assertTrue(packing.wait(5))
            incoming.cancel()
            self.assertTrue(wait(self, lambda: incoming.finished))
            time.sleep(.3)                                                  # (its side of the connection is closed)
            go.set()
            self.assertTrue(wait(self, lambda: sender.finished))
        self.assertEqual((sender.status, sender.message), ('failed', lan_sync.CANCELLED_THERE))

    def silent_receiver(self, takes):
        """A receiver that takes everything, then says nothing."""
        server = socket.create_server(('127.0.0.1', 0))
        held = []

        def run():
            sock, _ = server.accept()
            held.append(sock)
            channel = Channel(sock)
            channel.header()
            channel.send(dict(type='hello', protocol=lan_sync.PROTOCOL, name='Phone', nonce='1', games=['shs'], takes=takes))
            channel.send(dict(type='confirm', ok=True))
            while (header := channel.header())['type'] != 'end':
                if header.get('size'):
                    channel.payload(header)
        threading.Thread(target=run, daemon=True).start()
        self.addCleanup(lambda: [thing.close() for thing in (server, *held)])
        sender = SendSession('127.0.0.1', server.getsockname()[1], name='PC', app_version='', games=('shs',),
                             categories=('progress',), backup=False, provider=self.provider).start()
        self.addCleanup(sender.cancel)
        self.assertTrue(wait(self, lambda: sender.status == 'confirm'))
        sender.confirm(True)
        self.assertTrue(wait(self, lambda: sender.progress.startswith('Waiting')))
        return sender

    def test_a_sender_waiting_for_a_receiver_gone_silent_can_be_cancelled(self):
        sender = self.silent_receiver(takes=[])                             # (one from before 2026-12-28)
        time.sleep(.3)
        self.assertFalse(sender.finished)
        sender.cancel()
        sender.thread.join(5)                                               # (Windows never woke it: the app hung as it closed)
        self.assertFalse(sender.thread.is_alive())
        self.assertEqual((sender.status, sender.message), ('failed', lan_sync.STOPPED_WAITING))

    def test_a_sender_gives_up_on_a_receiver_that_stops_saying_it_works(self):
        with patch('exp_runtime.lan_sync.IDLE_S', .5):
            sender = self.silent_receiver(takes=[lan_sync.WORKING])
            self.assertTrue(wait(self, lambda: sender.finished, 5))
        self.assertEqual(sender.message, lan_sync.NO_ANSWER)

    def test_a_receiver_applying_for_long_keeps_its_sender(self):
        apply = self.host.apply
        self.host.apply = lambda *args: time.sleep(1.5) or apply(*args)
        with patch('exp_runtime.lan_sync.IDLE_S', .6), patch('exp_runtime.lan_sync.WORKING_S', .1):
            sender, incoming = self.pair()
            self.yes(sender, incoming)
            self.assertTrue(wait(self, lambda: incoming.changing))
            incoming.cancel()                                               # (too late: it's going in)
            self.assertTrue(wait(self, lambda: sender.finished and incoming.finished))
        self.assertEqual((sender.status, incoming.status), ('done', 'done'))

    def test_a_receiver_without_room_says_so_on_both(self):
        sender, incoming = self.pair()
        with patch('exp_runtime.lan_sync.shutil.disk_usage', return_value=SimpleNamespace(free=0)):
            self.yes(sender, incoming)
            self.assertTrue(wait(self, lambda: sender.finished and incoming.finished))
        self.assertEqual((sender.message, incoming.message), (lan_sync.NO_SPACE, lan_sync.NO_SPACE))

    def test_what_came_before_a_library_that_fails_is_told(self):
        for how in ('cut', 'nobody answers'):
            with self.subTest(how=how), patch('exp_runtime.lan_sync.CONFIRM_S', 300 if how == 'cut' else 1.5):
                sender, incoming = self.pair(games=('shs', 'cod'))
                self.yes(sender, incoming)
                self.assertTrue(wait(self, lambda: sender.status == incoming.status == 'confirm_full'))
                if how == 'cut':
                    sender.cancel()
                self.assertTrue(wait(self, lambda: sender.finished and incoming.finished))
                if how == 'cut':
                    self.assertEqual((incoming.status, incoming.message), ('failed', lan_sync.CANCELLED_THERE))
                    self.assertEqual((sender.partly, incoming.partly), ('Received 1 episode.',) * 2)
                else:
                    self.assertEqual((sender.status, incoming.status), ('done', 'done'))
                    self.assertEqual(incoming.message, 'Received 1 episode.')


class FlowTests(LibraryCase):
    """The app's own two sides of a sync between two libraries (LibraryCase's and another)."""

    def app(self, library, **player):
        state = MenuState(library)
        for key, value in player.items():
            setattr(state, key, value)
        app = SimpleNamespace(library=library, state=state, shell=None, drop_game=Mock(), refresh_saves=Mock(), picker=1,
                              prepare_previews=Mock(), games_with_libraries=lambda: ['shs'], library_path=lambda game: self.root,
                              player_data=lambda state, scope=None: {}, back_up_progress=Mock(), apply_options=Mock(), busy=False)
        app.sync = SyncFlow(app)
        app.sync.ui = Mock()
        return app

    def staged(self, bundle, *episodes):
        stage = Path(tempfile.mkdtemp(dir=self.root))
        (stage / 'shs' / 'episodes').mkdir(parents=True)
        for index, data in enumerate(episodes):
            (stage / 'shs' / 'episodes' / str(index)).mkdir()
            (stage / 'shs' / 'episodes' / str(index) / f'{index}.exp').write_bytes(data)
        if bundle is not None:
            (stage / 'shs' / 'progress.zip').write_bytes(bundle.read_bytes())
        return stage

    def bundle(self, name, player=None, **files):
        path = self.root / f'{name}.zip'
        write_bundle(folder(self.root / f'{name}-from', **files), 'shs', player or {}, {}, path, keep=lambda name: True)
        return path

    HELLO = dict(categories=['progress', 'names', 'episodes'])

    def test_a_save_from_an_older_build_with_the_same_scripts_opens_in_the_newer(self):
        old, new = episode(1, data=b'was'), episode(2, data=b'is')
        self.add(new)
        bundle = self.bundle('one', dict(finished=[digest(old)], read_lines={digest(old): {'1': [5]}}),
                             **{digest(old) + '_auto': '{"theirs": 1}'})
        with ContentLibrary(self.target) as library:
            app = self.app(library)
            host = ReceiveHost(app.sync)
            self.assertEqual(host.want('shs', [digest(old)]), [digest(old)])
            words = host.apply(self.HELLO, self.staged(bundle, old), ['shs'])
            self.assertEqual(words, "1 saved game and the names were synced. 1 episode was older than the receiving device's and "
                             'left out.')
            self.assertEqual(saves(self.target), {digest(new) + '_auto': '{"theirs": 1}'})
            app.sync.settle()
            self.assertIn(digest(new), app.state.read_lines)
            self.assertEqual(host.want('shs', [digest(old)]), [])           # not sent again
            self.assertEqual([r['carries'] for r in library.episodes if r['id'] == digest(new)], [[digest(old)]])

    def test_an_older_build_with_other_scripts_gives_its_marks_alone(self):
        old, new = episode(1, text=b'one'), episode(2, text=b'two')
        self.add(new)
        _, library = self.add(old)
        record = next(r for r in library.episodes if r['id'] == digest(new))
        self.assertEqual((record.get('carries'), record['follows']), (None, [digest(old)]))

    def test_an_older_builds_saves_waiting_here_move_when_it_is_known(self):
        old, new = episode(1, data=b'was'), episode(2, data=b'is')
        self.add(new)
        folder_ = self.target / 'saves'
        folder_.mkdir(exist_ok=True)
        (folder_ / f'{digest(old)}.shs-auto.json').write_text('{}')
        self.add(old)
        self.assertEqual(saves(self.target), {digest(new) + '_auto': '{}'})
        # Both in one batch, the older last, then one newer still: nothing is left over, and the chain of ids is whole.
        last = episode(3, data=b'will be')
        self.add(episode(2, number=9, data=b'x'), episode(1, number=9, data=b'y'), last)
        with ContentLibrary(self.target) as library:
            held = {r['episode_id']: r for r in library.episodes if r['pack_id'] == 31000}
        self.assertEqual(held[206]['carries'], sorted([digest(old), digest(new)]))
        self.assertEqual(held[9]['carries'], [digest(episode(1, number=9, data=b'y'))])
        self.assertEqual(saves(self.target), {digest(last) + '_auto': '{}'})

    def test_one_damaged_episode_is_left_out_not_the_batch(self):
        good, bad = episode(1), episode(1, number=207)
        bundle = self.bundle('one', a_auto='{}')
        with ContentLibrary(self.target) as library:
            app = self.app(library)
            words = ReceiveHost(app.sync).apply(self.HELLO, self.staged(bundle, bad[:len(bad) // 2], good), ['shs'])
        self.assertEqual(words, '1 saved game, the names and 1 episode were synced. 1 damaged file was left out.')
        self.assertEqual(list(self.ids()), [digest(good)])

    def test_the_sender_leaves_out_a_file_that_is_not_what_was_imported(self):
        good, bad = episode(1), episode(1, number=207)
        self.add(good, bad)
        (self.target / 'content' / f'{digest(bad)}.exp').write_bytes(bad[:-5])
        with ContentLibrary(self.target) as library:
            app = self.app(library)
            provider = SendProvider(app, ['progress', 'episodes'], ['shs'])
            items = provider.items(['shs'], {'shs': [digest(good), digest(bad)]})
            self.assertEqual(([name.split('/')[1] for kind, name, _ in items if kind == 'episode'], provider.left_out),
                             (['0'], 1))
            app.sync.provider = provider
            app.sync.finished(SimpleNamespace(status='done', message='All synced.', partly=''))
        title, text = app.sync.ui.notify.call_args.args
        self.assertEqual(title, 'Sync Complete')
        self.assertIn('1 damaged file on this device could not be sent: Verify Library', text)

    def test_a_damaged_bundle_changes_nothing_not_even_the_episodes(self):
        bundle = self.bundle('one', a_auto='{}')
        rewrite(bundle, player=b'nope')
        with ContentLibrary(self.target) as library:
            app = self.app(library)
            self.assertRaises(BundleError, ReceiveHost(app.sync).apply, self.HELLO, self.staged(bundle, episode(1)), ['shs'])
        self.assertEqual((self.ids(), app.sync.pending), ({}, {}))

    def test_names_and_marks_go_in_with_saves_that_are_in_though_the_rest_failed(self):
        """SYNC-6: a whole library that failed after them left the new saves with the old names and marks."""
        with ContentLibrary(self.target) as library:
            app = self.app(library, names={'$USR': 'Max'})
            bundle = self.bundle('one', dict(names={'$USR': 'Zoe'}, finished=['a']), a_auto='{}')
            ReceiveHost(app.sync).apply(self.HELLO, self.staged(bundle), ['shs'])
            session = lan_sync.ReceiveSession(None, self.root, name='', app_version='', host=None)
            session.status, session.message = 'failed', lan_sync.LOST
            app.sync.finished(session)
        self.assertEqual((app.state.names['$USR'], app.state.finished), ('Zoe', {'a'}))
        app.drop_game.assert_called_once()                                  # (its next save would replace what came)
        title, text = app.sync.ui.notify.call_args.args
        self.assertEqual(title, 'Sync Not Finished')
        self.assertEqual(text, '1 saved game and the names were synced. The rest was not: ' + lan_sync.LOST)

    def test_a_sync_that_failed_before_anything_came_leaves_all_as_it_was(self):
        with ContentLibrary(self.target) as library:
            app = self.app(library, names={'$USR': 'Max'})
            session = lan_sync.ReceiveSession(None, self.root, name='', app_version='', host=None)
            session.status, session.message = 'failed', lan_sync.CANCELLED
            app.sync.finished(session)
        app.drop_game.assert_not_called()
        app.sync.ui.notify.assert_called_with('Sync Failed', lan_sync.CANCELLED)


class CancelButtonTests(unittest.TestCase):
    def test_the_busy_card_cancels_a_sync_by_its_button_or_escape_and_nothing_else(self):
        import pygame
        from exp_runtime.application import Application
        app = Application.__new__(Application)
        session = lan_sync.Session('PC', '')
        flow = SyncFlow.__new__(SyncFlow)
        flow.session, flow.receiver = session, None
        app.job, app.sync, app.screen, app.shell = object(), flow, 'main', object()
        app.shell_prompt = [(pygame.Rect(100, 100, 50, 20), ('cancel_job',))]
        app.picker_point, app._click_sound, app.cancel_pointer = lambda pos: pos, Mock(), Mock()
        up = lambda pos: pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos)
        key = lambda code: pygame.event.Event(pygame.KEYDOWN, key=code)
        self.assertTrue(app.busy)
        for event in (up((10, 10)), key(pygame.K_RETURN)):
            app.busy_event(event)
        self.assertFalse(session.cancelled)
        session.changing = True                                             # (this library is being changed: no Cancel)
        app.busy_event(up((110, 110)))
        self.assertFalse(session.cancelled)
        session.changing = False
        app.busy_event(up((110, 110)))
        self.assertTrue(session.cancelled)
        self.assertFalse(app.can_cancel_job())
        flow.session = session = lan_sync.Session('PC', '')
        app.busy_event(key(pygame.K_ESCAPE))
        self.assertTrue(session.cancelled)
        app.sync = None                                                     # (an import's busy card)
        self.assertFalse(app.can_cancel_job())


if __name__ == '__main__':
    unittest.main()
