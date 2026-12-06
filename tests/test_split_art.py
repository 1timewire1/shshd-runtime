"""shshd-runtime: the art add-on split packs share (split_art.py; reference/COD_SPLIT_SORT_PLAN.md, decision 4). Two
authored packs (test_pack_split's) with art the game numbers: their split episodes keep only their scripts and read
their art from one add-on the library makes, which grows and merges piece by piece."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from exp_runtime import episode_split, pack_split, split_art
from exp_runtime.content import ContentLibrary, digest, import_game
from exp_runtime.exp import ExpArchive, Metadata
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_pack_split import PROGRAMS, pcs
from test_vm import program

ART = {'pack.exp': {26000: b'art', 26001: b'shared'}, 'pack2.exp': {26000: b'shared', 26001: b'new'}}
NUMBERS = {'pack.exp': ((26000, 50000), (26001, 50001)), 'pack2.exp': ((26000, 50001), (26001, 50002))}
PIECES = {number: hashlib.sha256(data).hexdigest()[:16]
          for number, data in ((50000, b'art'), (50001, b'shared'), (50002, b'new'))}


def pack_bytes(name, episode):
    return archive({1: Metadata(31000 + episode, 1, (name,) * 5).to_bytes(),
                    **{key: make().to_bytes() for key, make in PROGRAMS.items()}, **ART[name]})


class SharedArtTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for patcher in (patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE)),
                        patch.object(split_art, 'table', self.table)):
            patcher.start()
            self.addCleanup(patcher.stop)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        self.target = self.root / 'library'
        import_game(apk, [], self.target)
        menu, end = pcs()
        self.menus, packs = {}, {}
        for number, name in enumerate(ART):
            data = pack_bytes(name, number)
            self.menus[name] = pack_split.menu_digest(ExpArchive(data))
            packs[name] = pack_split.Pack(name, self.menus[name], 'side', (
                pack_split.Story(f'{name} one', 31000 + number, 1, name, (25002,), ((25001, menu, 0),),
                                 ((25002, end),), 'main'),
                pack_split.Story(f'{name} two', 31000 + number, 2, f'two{number}.exp', (25003,), ((25001, menu, 1),),
                                 role='side')))
            (self.root / name).write_bytes(data)
        table = patch.dict(pack_split.PACKS, packs)
        table.start()
        self.addCleanup(table.stop)
        self.pieces = dict(PIECES)

    def table(self, game):
        return {name: (self.menus[name], NUMBERS[name]) for name in ART}, self.pieces

    def split(self, name):
        with ContentLibrary(self.target) as library:
            library.add_episodes([self.root / name])
            record = next(r for r in library.episodes if r['name'] == name)
            return pack_split.apply(library, pack_split.plan(library, only={record['id']}))

    def art_of(self, library, title):
        record = next(r for r in library.episodes if r['titles'][0] == title)
        resources = library.open_episode(record['id'])
        self.assertEqual(resources.missing_addons(), [])
        own = ExpArchive((self.target / record['file']).read_bytes())
        self.assertFalse([resource for resource in own.entries if resource >= 26000])
        return {resource: resources.raw_asset(resource) for resource in (26000, 26001)}

    def store(self, library):
        found = library.addon(split_art.ADDON)
        return {resource: found[1].read(resource) for resource in found[1].entries if resource >= split_art.FIRST}

    def test_split_episodes_keep_their_scripts_and_read_their_art_from_the_shared_add_on(self):
        result = self.split('pack.exp')
        self.assertEqual(len(result.added), 2)
        with ContentLibrary(self.target) as library:
            self.assertEqual([a['addon'] for a in library.addons], [split_art.ADDON])
            self.assertEqual(self.store(library), {50000: b'art', 50001: b'shared'})
            for title in ('pack.exp one', 'pack.exp two'):
                self.assertEqual(self.art_of(library, title), ART['pack.exp'])

    def test_the_add_on_is_part_of_the_game_not_one_data_management_lists(self):
        # (owner, 2026-12-05: base episodes need it, so it can't be deleted like an add-on; Library Info says so)
        from types import SimpleNamespace
        from exp_runtime.desktop_addons import AddonPages
        self.split('pack.exp')
        with ContentLibrary(self.target) as library:
            self.assertEqual(library.listed_addons, [])
            self.assertEqual(AddonPages(SimpleNamespace(progress_text=''), None)._read(library), {})

    def test_a_later_split_adds_only_the_pieces_the_add_on_lacks(self):
        self.split('pack.exp')
        self.split('pack2.exp')
        with ContentLibrary(self.target) as library:
            self.assertEqual(len(library.addons), 1)
            self.assertEqual(self.store(library), {50000: b'art', 50001: b'shared', 50002: b'new'})
            self.assertEqual(self.art_of(library, 'pack.exp two'), ART['pack.exp'])
            self.assertEqual(self.art_of(library, 'pack2.exp one'), ART['pack2.exp'])
            self.assertEqual(len(list((self.target / 'content').glob('*.exp'))),          # (the old add-on's file went)
                             len([r for r in library.episodes if 'file' in r]) + 1)

    def test_an_imported_add_on_merges_into_the_one_held(self):
        self.split('pack.exp')
        other = self.root / 'other' / split_art.FILE
        other.parent.mkdir()
        other.write_bytes(split_art.store_bytes({50001: b'shared', 50002: b'new'}))
        older = self.root / 'older' / split_art.FILE
        older.parent.mkdir()
        older.write_bytes(split_art.store_bytes({50000: b'art'}))
        with ContentLibrary(self.target) as library:
            self.assertEqual(library.add_episodes([older]), 0)          # nothing it lacks: kept as it is
            self.assertEqual(self.store(library), {50000: b'art', 50001: b'shared'})
            library.add_episodes([other])
            self.assertEqual(len(library.addons), 1)
            self.assertEqual(self.store(library), {50000: b'art', 50001: b'shared', 50002: b'new'})
            self.assertEqual(self.art_of(library, 'pack.exp one'), ART['pack.exp'])

    def test_a_store_as_large_as_cause_of_deaths_installs(self):
        # (its numbers once began at 26000 and met 26948, an add-on's features record: the add-on was refused)
        with ContentLibrary(self.target) as library:
            path = self.root / split_art.FILE
            path.write_bytes(split_art.store_bytes({split_art.FIRST + n: b'piece %d' % n for n in range(1400)}))
            library.add_episodes([path])
            self.assertEqual(len(self.store(library)), 1400)

    def test_a_pack_of_other_bytes_keeps_whole_copies(self):
        self.pieces[50001] = '0' * 16
        self.split('pack.exp')
        with ContentLibrary(self.target) as library:
            self.assertEqual(library.addons, [])
            record = next(r for r in library.episodes if r['titles'][0] == 'pack.exp two')
            self.assertEqual(ExpArchive((self.target / record['file']).read_bytes()).read(26001), b'shared')


class RecordTests(unittest.TestCase):
    def record(self, **extra):
        return dict(pack=dict(sha256='c' * 64, name='pack.exp', pack_id=1, episode_id=1), answers=[[25001, 4, 0]],
                    **extra)

    def test_the_art_map_is_kept_in_order(self):
        data = episode_split.split_bytes(self.record(art=dict(addon='split-art', map=[[26001, 50005], [26000, 50004]])))
        record = episode_split.split_record(ExpArchive(archive({episode_split.RESOURCE: data})))
        self.assertEqual(record['art'], dict(addon='split-art', map=[[26000, 50004], [26001, 50005]]))

    def test_a_malformed_art_map_is_refused(self):
        for art in (dict(addon='split-art', map=[]), dict(addon='Split Art', map=[[26000, 50000]]),
                    dict(addon='split-art', map=[[26000, 50001], [26000, 50002]]),
                    dict(addon='split-art', map=[[25001, 50000]]), dict(map=[[26000, 50000]]),
                    dict(addon='split-art', map=[[26000, 26948]])):          # (an add-on's own record's id)
            with self.assertRaises(ValueError):
                episode_split.normalize(dict(self.record(art=art), format=episode_split.FORMAT,
                                             version=episode_split.VERSION))


if __name__ == '__main__':
    unittest.main()
