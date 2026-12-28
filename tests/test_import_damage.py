"""Imports of damaged or misplaced files, and what an unfinished import leaves (audit, 2026-12-28: IMP-2, 5, 7, 9, 11, 15,
17, 18, REL-8, MENU-7, PLAT-03)."""
from io import BytesIO
import json
import os
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZIP_DEFLATED, ZipFile

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from exp_runtime import addon_features, cutscene_spec, episode_split, split_art
from exp_runtime.addons import requires_bytes
from exp_runtime.content import ContentError, ContentLibrary, ExpArchive, ReplaceSavedEpisodes, digest, import_game
from exp_runtime.content_routing import archive_game, held_addons, sort_content
from exp_runtime.staged_import import copy_fonts, is_font
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_content_routing import addon, episode as plain_episode, metadata as titled
from test_episode_versions import LibraryCase, episode
from test_vm import program

FONT = next((path for path in (Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts/arial.ttf',
                               Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
                               Path('/System/Library/Fonts/Supplemental/Arial.ttf')) if path.is_file()), None)
DEEP = b'[' * 200_000


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)


class BundledEpisodeTests(LibraryCase):
    def test_a_version_never_replaces_an_episode_inside_the_games_own_apk(self):
        """It has no file in the library: replacing it was an error, and nothing brings it back."""
        with ContentLibrary(self.target) as library:
            bundled = next(r for r in library.episodes if 'apk_member' in r)
            own = ExpArchive(library._episode_bytes(bundled) if hasattr(library, '_episode_bytes')
                             else library.open_episode(bundled['id']).archive.data)
        meta = own.metadata()
        for text in (b'other scripts', None):
            with self.subTest(same_scripts=text is None):
                records = {rid: own.read(rid) for rid in own.entries}
                if text is not None:
                    records[25001] = program(0x33, words=list(text)).to_bytes()
                from exp_runtime.episode_version import version_bytes
                records[5] = version_bytes(7)
                self.add(archive(records))
                with ContentLibrary(self.target) as library:
                    same = [r for r in library.episodes if (r['pack_id'], r['episode_id']) == (meta.pack_id, meta.episode_id)]
                    self.assertIn(bundled['id'], [r['id'] for r in same])
                    self.assertIn(7, [r.get('revision') for r in same])


class RoutingTests(Folder):
    PIECES = {'shs': {50000: b'shs 0', 50001: b'shs 1', 50002: b'shs 2'}, 'cod': {50000: b'cod 0', 50001: b'cod 1',
                                                                               50003: b'cod 3'}}

    def setUp(self):
        super().setUp()
        tables = {game: ({f'{game}.exp': ('0' * 16, ())}, {n: digest(data)[:16] for n, data in pieces.items()})
                  for game, pieces in self.PIECES.items()}
        patcher = patch.object(split_art, 'table', tables.get)
        patcher.start()
        self.addCleanup(patcher.stop)

    def split(self, game):
        record = dict(pack=dict(sha256='c' * 64, name=f'{game}.exp', pack_id=1, episode_id=1), answers=[[25001, 4, 0]],
                      art=dict(addon='split-art', map=[[26000, 50000]]))
        return archive({1: titled('A split story'), 25001: program(0x33).to_bytes(),
                        4: requires_bytes([(split_art.ADDON, 1)]), 9: episode_split.split_bytes(record)})

    def test_both_games_split_episodes_and_art_go_to_their_own_game(self):
        """Both games' Split Packs Art has one id: a library holding CoD's sent SHS's there."""
        for game in ('shs', 'cod'):
            library = self.root / game
            library.mkdir()
            (library / 'library.json').write_text(json.dumps(dict(addons=[dict(addon=split_art.ADDON)])), encoding='utf-8')
            (self.root / f'{game}_art.exp').write_bytes(split_art.store_bytes(self.PIECES[game]))
            (self.root / f'{game}_story.exp').write_bytes(self.split(game))
        held = held_addons({game: self.root / game for game in ('shs', 'cod')})
        self.assertNotIn(split_art.ADDON, held)
        (self.root / 'stage').mkdir()
        found = sort_content(sorted(self.root.glob('*.exp')), self.root / 'stage', held)
        self.assertEqual({game: sorted(p.name for p in paths) for game, paths in found.items()},
                         {game: [f'{game}_art.exp', f'{game}_story.exp'] for game in ('shs', 'cod')})

    def test_only_a_games_own_pieces_join_its_art(self):
        pieces = lambda data: {n: ExpArchive(data).read(n) for n in ExpArchive(data).entries if n >= split_art.FIRST}
        store = lambda table: ExpArchive(split_art.store_bytes(table))
        mine, theirs = self.PIECES['shs'], self.PIECES['cod']
        held = store({50000: mine[50000]})
        self.assertIsNone(split_art.merged(held, store(theirs), 'shs'))
        self.assertIs(split_art.checked(store(theirs), 'shs'), False)
        self.assertIsNone(split_art.checked(store(mine), 'shs'))
        self.assertEqual(pieces(split_art.checked(store({**theirs, 50002: mine[50002]}), 'shs')), {50002: mine[50002]})
        self.assertEqual(pieces(split_art.merged(held, store({50001: mine[50001], 50003: theirs[50003], 50009: b'newer'}),
                                                 'shs')), {50000: mine[50000], 50001: mine[50001], 50009: b'newer'})
        # an add-on that took the other game's pieces before gets its own back, and loses them
        mixed = store({50000: mine[50000], 50001: theirs[50001], 50003: theirs[50003]})
        self.assertEqual(pieces(split_art.merged(mixed, store(mine), 'shs')), mine)

    def test_a_damaged_manifest_is_no_games(self):
        from exp_runtime.addon_features import FEATURES
        self.assertIsNone(archive_game(ExpArchive(addon('mine', features=dict(version=1, game=['shs'])))))
        from exp_runtime.addons import provides_bytes
        deep = archive({1: titled('An add-on'), 4: provides_bytes('mine', 'An add-on', 1), FEATURES: DEEP})
        self.assertIsNone(archive_game(ExpArchive(deep)))
        with self.assertRaises(addon_features.ManifestError):
            addon_features.parse(DEEP)


class CutsceneTests(unittest.TestCase):
    def spec(self, **shot):
        return json.dumps(dict(format=cutscene_spec.FORMAT, version=1, size=[40, 40], hold=10, skip=0, shots=[dict(dict(
            image=26000, start=0, end=5, **{'from': [0, 0, 20, 40], 'to': [0, 0, 20, 40]}), **shot)])).encode()

    def test_a_box_no_screen_can_show_is_refused(self):
        cutscene_spec.read_spec(self.spec())
        for box in ([1e300, 0, 20, 40], [0, 0, 20, float('inf')], [float('nan'), 0, 20, 40], [0, -1e9, 20, 40]):
            with self.subTest(box=box), self.assertRaises(ValueError):
                cutscene_spec.read_spec(self.spec(**{'from': box}))
        with self.assertRaises(ValueError):
            cutscene_spec.read_spec(DEEP)


@unittest.skipIf(FONT is None, 'no system font to test with')
class FontTests(Folder):
    def test_a_file_that_is_no_whole_font_is_left_out_of_an_import(self):
        whole = FONT.read_bytes()
        for name, data in (('Arial.ttf', whole), ('text.ttf', b'not a font'), ('half.ttf', whole[:len(whole) // 2]),
                           ('empty.otf', b'')):
            (self.root / name).write_bytes(data)
        files = sorted(self.root.glob('*.?tf'))
        self.assertEqual([path.name for path in files if is_font(path)], ['Arial.ttf'])
        library = self.root / 'library'
        library.mkdir()
        self.assertEqual(copy_fonts(files, library), ['empty.otf', 'half.ttf', 'text.ttf'])
        self.assertEqual([path.name for path in (library / 'fonts').iterdir()], ['Arial.ttf'])

    def test_a_bad_font_in_a_library_is_passed_over(self):
        """pygame's Font of one opens, and asking its line size ends the program: so in a program of its own."""
        whole = FONT.read_bytes()
        fonts = self.root / 'fonts'
        fonts.mkdir()
        code = '''if True:
            import sys
            from types import SimpleNamespace
            import pygame
            pygame.init()
            from exp_runtime import vector_text
            from exp_runtime.vector_text import FaceSource, addon_face, system_font_path
            path = system_font_path('arial', SimpleNamespace(directory=sys.argv[1]))
            assert path is None or sys.argv[1] not in path, path
            data = open(sys.argv[2], 'rb').read()
            assert addon_face(data, 20).get_linesize() > 0
            assert addon_face(None, 20).get_height() > 0
            try:
                FaceSource(data=data).reference().get_ascent()
            except (pygame.error, ValueError):
                pass
            print('passed')
        '''
        for number, data in enumerate((b'not a font', whole[:2000], whole[:len(whole) // 2])):
            with self.subTest(number):
                (fonts / 'arial.ttf').write_bytes(data)
                done = subprocess.run([sys.executable, '-c', code, str(self.root), str(fonts / 'arial.ttf')],
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual((done.returncode, done.stdout.strip().splitlines()[-1:]), (0, ['passed']), done.stderr)


class StoreListingTests(unittest.TestCase):
    def read(self, change=None, pack=None):
        from exp_runtime.cod.store import read_store
        from test_cod_store import mtxprods
        data = mtxprods({'1': dict(title='A Case', desc='d', itemPrice='0.99', freeItem='0',
                                   contents=('A Case', 'SIDE STORIES', [('Case.exp', 20000, 1, 'A Case')]))})
        plist = plistlib.loads(data)
        if pack is not None:
            for thing in plist['$objects']:
                if isinstance(thing, dict) and 'NS.data' in thing:
                    thing['NS.data'] = pack
        if change is not None:
            change(plist['$objects'])
        return read_store(plistlib.dumps(plist, fmt=plistlib.FMT_BINARY))

    def test_damaged_listings_are_refused_with_a_message(self):
        self.assertEqual(list(self.read()['products']), ['1'])
        bomb = BytesIO()
        with ZipFile(bomb, 'w', ZIP_DEFLATED) as package:
            package.writestr('contents.bin', bytes(64 * 1024 * 1024))
        with self.assertRaisesRegex(ContentError, 'too large'):
            self.read(pack=bomb.getvalue())
        broken = BytesIO()
        with ZipFile(broken, 'w', ZIP_DEFLATED) as package:
            package.writestr('contents.bin', b'DownloadContents' * 40)
        data = bytearray(broken.getvalue())
        at = data.index(b'contents.bin') + len('contents.bin')
        data[at:at + 8] = b'\xff' * 8
        with self.assertRaises(ContentError):
            self.read(pack=bytes(data))
        method = bytearray(broken.getvalue())
        method[8:10] = struct.pack('<H', 97)                                   # (a compression no reader here has)
        method[method.rindex(b'PK\1\2') + 10:][:2] = struct.pack('<H', 97)
        with self.assertRaises(ContentError):
            self.read(pack=bytes(method))

        def unhashable(objects):
            for thing in objects:
                if isinstance(thing, dict) and 'NS.keys' in thing:
                    objects.append({'NS.objects': [], '$class': thing['$class']})
                    thing['NS.keys'] = [plistlib.UID(len(objects) - 1)] * len(thing['NS.keys'])
                    return

        def raw(objects):
            for thing in objects:
                if isinstance(thing, dict) and 'itemPrice' in thing:
                    objects.append(b'bytes')
                    thing['itemPrice'] = plistlib.UID(len(objects) - 1)
                    return
        for change in (unhashable, raw):
            with self.subTest(change.__name__), self.assertRaises(ContentError):
                self.read(change)


class LeftoverTests(Folder):
    def test_what_an_unfinished_import_left_goes_at_the_next_start(self):
        from exp_runtime.application import remove_stages, stale_stages
        library = self.root / 'shs'
        (library / 'content').mkdir(parents=True)
        (library / 'library.json').write_text('{}')
        old = [self.root / '.exp-bulk-a', self.root / '.exp-import-b', library / '.exp-import-c', library / '.merge-d']
        for path in old:
            path.mkdir()
            (path / 'big.apk').write_bytes(b'x')
        half = library / '.library-e'
        half.write_bytes(b'{')
        long_ago = time.time() - 7200
        for path in (*old, half, library / 'content'):
            os.utime(path, (long_ago, long_ago))
        fresh = self.root / '.exp-bulk-new'
        fresh.mkdir()
        self.assertEqual(sorted(stale_stages([library, self.root / 'cod'])), sorted([*old, half]))
        self.assertIn(fresh, stale_stages([library], 0))                        # (a phone: the app alone is there)
        remove_stages(stale_stages([library]))
        self.assertEqual(sorted(path.name for path in library.iterdir()), ['content', 'library.json'])
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ['.exp-bulk-new', 'shs'])

    def test_the_app_removes_them_as_it_starts(self):
        from exp_runtime.application import Application
        left = self.root / 'libraries' / '.exp-bulk-x'
        left.mkdir(parents=True)
        (left / 'games.apk').write_bytes(b'x')
        os.utime(left, (1, 1))
        app = Application(audio=False, check_updates=False, library_root=self.root / 'libraries',
                          settings_path=self.root / 'settings.json')
        self.addCleanup(app.close)
        app.executor.submit(lambda: None).result(timeout=20)
        self.assertFalse(left.exists())


class AddContentTests(Folder):
    def app(self, **fields):
        from exp_runtime.application import Application
        app = Application(audio=False, check_updates=False, library_root=self.root / 'libraries',
                          settings_path=self.root / 'settings.json', **fields)
        self.addCleanup(app.close)
        return app

    def test_a_cancelled_phone_picker_doesnt_choose_where_the_next_import_goes(self):
        asked = []
        app = self.app(file_picker=asked.append)
        app.command(('browse', 'episodes', 'shs'))
        self.assertEqual((asked, app.import_target), (['episodes'], 'shs'))
        app.selected_game = 'cod'                                               # (cancelled: the phone says nothing)
        app.command(('browse', 'apk'))
        self.assertIsNone(app.import_target)

    def test_a_missing_games_add_content_keeps_an_older_copy_with_a_saved_game(self):
        app = self.app()
        library = SimpleNamespace(add_episodes=Mock(return_value=2), last_kept=[{}])
        app.opened_library = lambda game: __import__('contextlib').nullcontext((library, None))
        app.import_target, app.library = 'shs', None
        app.import_paths([self.root / 'a.exp'])
        app.job.result(timeout=20)
        for _ in range(3):
            app.tick(16)
        self.assertEqual(library.add_episodes.call_args[1], dict(replace_saved=False))
        self.assertEqual(app.message, 'Added 2 files to Surviving High School. 1 older copy with a saved game kept beside the new.')

    def test_back_on_replace_saved_episodes_is_its_no(self):
        from exp_runtime.application_hd import HdShell
        ran = []
        shell = SimpleNamespace(stage='main', CONFIRM_MENU=HdShell.CONFIRM_MENU, CONFIRM_ACTION=HdShell.CONFIRM_ACTION,
                                DECLINE_ACTION=HdShell.DECLINE_ACTION, fade=None, pause_open=False, body_scroll=0,
                                confirmed=Mock(), declined=lambda: ran.append('no'),
                                app=SimpleNamespace(state=None, _attempt=lambda action: action()))
        menus = [HdShell.CONFIRM_MENU]

        class Stack:
            stack, clear, pop = menus, menus.clear, menus.pop
            current = property(lambda self: menus[-1] if menus else None)
        shell.stack = Stack()
        shell.perform = lambda number: HdShell.perform(shell, number)
        shell.close_window = lambda: HdShell.close_window(shell)
        self.assertTrue(HdShell.back(shell))
        self.assertEqual((ran, menus, shell.declined), (['no'], [], None))
        menus.append(HdShell.CONFIRM_MENU)                                      # one whose No only closes
        self.assertTrue(HdShell.back(shell))
        self.assertEqual((ran, menus), (['no'], []))


class UnpackingLimitTests(unittest.TestCase):
    def test_an_apple_png_unpacks_no_further_than_a_picture_can(self):
        """Audit IMP-14: a small file could ask for gigabytes."""
        import zlib
        from exp_runtime import cgbi
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        image = packer.compress(bytes(9000)) + packer.flush()

        def png(data):
            return (b'\x89PNG\r\n\x1a\n' + cgbi._chunk(b'CgBI', bytes(4)) + cgbi._chunk(b'IHDR', bytes(13))
                    + cgbi._chunk(b'IDAT', data[:7]) + cgbi._chunk(b'IDAT', data[7:]) + cgbi._chunk(b'IEND', b''))
        self.assertTrue(cgbi.to_standard_png(png(image))[1])
        with patch.object(cgbi, 'MAX_PIXELS', 8000), self.assertRaisesRegex(cgbi.CgBIError, 'too large'):
            cgbi.to_standard_png(png(image))
        with self.assertRaisesRegex(cgbi.CgBIError, 'cut short'):
            cgbi.to_standard_png(png(image[:-4]))


if __name__ == '__main__':
    unittest.main()
