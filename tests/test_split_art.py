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

    def test_the_library_takes_only_its_own_games_pieces(self):
        # (audit TEST-21: through the library itself, which says whose game it is)
        other = {50000: b'cod art'}
        with patch.object(split_art, 'checked', side_effect=split_art.checked) as checked, \
                patch.object(split_art, 'merged', side_effect=split_art.merged) as merged:
            self.split('pack.exp')
            with ContentLibrary(self.target) as library:
                (self.root / 'other.exp').write_bytes(split_art.store_bytes(other))
                library.add_episodes([self.root / 'other.exp'])
                self.assertEqual(self.store(library), {50000: b'art', 50001: b'shared'})
        self.assertTrue(checked.call_args_list and merged.call_args_list)
        self.assertEqual({call.args[-1] for call in checked.call_args_list + merged.call_args_list}, {'shs'})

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
            path.write_bytes(split_art.store_bytes({split_art.FIRST + n: b'piece %d' % n for n in range(3, 1403)}))
            library.add_episodes([path])
            self.assertEqual(len(self.store(library)), 1400)

    def test_a_split_made_with_whole_copies_is_made_again_as_a_fresh_split_and_carries_its_saves(self):
        # (owner, 2026-12-05: the g54's SHS splits were made before SHS shared their art)
        fresh = self.root / 'fresh'
        make_apk(self.root / 'fresh.apk', archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        import_game(self.root / 'fresh.apk', [], fresh)
        target, self.target = self.target, fresh
        self.split('pack.exp')
        with ContentLibrary(fresh) as library:
            want = sorted(r['sha256'] for r in library.episodes if r.get('split'))
        self.target = target
        with patch.object(split_art, 'table', lambda game: None):
            self.split('pack.exp')
        with ContentLibrary(self.target) as library:
            old = sorted((r for r in library.episodes if r.get('split')), key=lambda r: r['titles'][0])
            self.assertEqual(library.addons, [])
            (self.target / 'saves').mkdir(exist_ok=True)
            (self.target / 'saves' / (old[1]['id'] + '.shs-auto.json')).write_text('{}', encoding='utf-8')
            (self.target / 'thumbs').mkdir(exist_ok=True)
            (self.target / 'thumbs' / (old[1]['id'] + '.jpg')).write_bytes(b'preview')
            library.twin_store().mark_source('map1', [old[0]['id'], 'other'])
            library.twin_store().write_coverage({old[0]['id']: dict(total=3, matched=2)})
        with patch.object(split_art, 'table', lambda game: None), ContentLibrary(self.target) as library:
            self.assertEqual(pack_split.unshared(library), [])          # (no numbering: nothing to share)
        with ContentLibrary(self.target) as library:
            self.assertEqual({r['id'] for r in pack_split.unshared(library)}, {r['id'] for r in old})
            carried = pack_split.share_art(library)
            self.assertEqual([(a['id'], b['carries']) for a, b in carried],
                             [(r['id'], [r['sha256']]) for r in old])
        with ContentLibrary(self.target) as library:
            self.assertEqual(sorted(r['sha256'] for r in library.episodes if r.get('split')), want)
            self.assertEqual(self.store(library), {50000: b'art', 50001: b'shared'})
            for title in ('pack.exp one', 'pack.exp two'):
                self.assertEqual(self.art_of(library, title), ART['pack.exp'])
            two = next(r for r in library.episodes if r['titles'][0] == 'pack.exp two')
            self.assertTrue((self.target / 'saves' / (two['id'] + '.shs-auto.json')).is_file())
            self.assertFalse((self.target / 'saves' / (old[1]['id'] + '.shs-auto.json')).exists())
            self.assertEqual((self.target / 'thumbs' / (two['id'] + '.jpg')).read_bytes(), b'preview')
            one = next(r for r in library.episodes if r['titles'][0] == 'pack.exp one')
            self.assertEqual(library.twin_store().source(), dict(map='map1', episodes=sorted([one['id'], 'other'])))
            self.assertEqual(library.twin_store().coverage(one['id']), (3, 2))
            self.assertEqual([r for r in old if (self.target / r['file']).exists()], [])
            self.assertEqual(pack_split.unshared(library), [])
            self.assertEqual(pack_split.share_art(library), [])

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

    def test_the_art_names_its_release_which_the_episode_is_filed_by(self):
        # (an SHS split's own pictures are gone: its HD twins and SD Portraits go by the release its record names)
        from exp_runtime.content import episode_index_fields
        art = dict(addon='split-art', map=[[26000, 50000]], variant='standard')
        data = episode_split.split_bytes(self.record(art=art))
        found = ExpArchive(archive({episode_split.RESOURCE: data}))
        self.assertEqual(episode_split.split_record(found)['art'], art)
        self.assertEqual(episode_index_fields(found, {})['variant'], 'standard')

    def test_a_malformed_art_map_is_refused(self):
        for art in (dict(addon='split-art', map=[]), dict(addon='Split Art', map=[[26000, 50000]]),
                    dict(addon='split-art', map=[[26000, 50001], [26000, 50002]]),
                    dict(addon='split-art', map=[[25001, 50000]]), dict(map=[[26000, 50000]]),
                    dict(addon='split-art', map=[[26000, 26948]]),           # (an add-on's own record's id)
                    dict(addon='split-art', map=[[26000, 50000]], variant='HD')):
            with self.assertRaises(ValueError):
                episode_split.normalize(dict(self.record(art=art), format=episode_split.FORMAT,
                                             version=episode_split.VERSION))


if __name__ == '__main__':
    unittest.main()
