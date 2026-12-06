"""shshd-runtime: Cause of Death's Split Packs (cod/split_table.py, pack_split.py; reference/COD_SPLIT_SORT_PLAN.md,
owner 2026-12-05): the table's shape, the stories another game's library keeps (the Christmas Curse stays with SHS),
the descriptions split episodes carry, and a set's copy of a collection's story giving way to the collection's."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from exp_runtime import episode_split, pack_split
from exp_runtime.cod import episodes as cod_episodes, split_art_data
from exp_runtime.content import ContentLibrary, digest, import_game
from exp_runtime.exp import ExpArchive, Metadata
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_pack_split import PROGRAMS, pcs, split
from test_vm import program


class TableTests(unittest.TestCase):
    def test_every_split_art_pack_is_split_with_the_scripts_it_was_numbered_from(self):
        packs, removable = pack_split.tables('cod')
        self.assertEqual(removable, {})
        self.assertEqual(set(packs), set(split_art_data.PACKS))
        for name, pack in packs.items():
            self.assertEqual(pack.menu, split_art_data.PACKS[name][0], name)

    def test_stories_start_and_end_once_and_are_dated(self):
        keys = {}
        for pack in pack_split.tables('cod')[0].values():
            starts = [story.answers for story in pack.stories]
            self.assertEqual(len(starts), len(set(starts)), pack.name)
            scripts = [s for story in pack.stories for s in story.scripts]
            self.assertEqual(len(scripts), len(set(scripts)), pack.name)
            self.assertFalse(set(scripts) & set(pack.menus), pack.name)
            for story in pack.stories:
                episode_split.normalize(dict(split(story.answers, story.ends, story.scripts), format='shshd-split',
                                             version=1))
                if pack.kind == 'set' and 25018 not in story.scripts:
                    # (a chapter ends at its "Chapter select menu" choice; Volumes 9 and 10's interludes, and the
                    # collections' stories, when they load their menu again)
                    self.assertTrue(story.ends, story.title)
                self.assertIn(story.title, cod_episodes.RELEASE_DATES)
                keys.setdefault(story.key, []).append(story)
        for key, stories in keys.items():       # (one story per key, but for Volume 15's copies of Holiday Stories')
            self.assertEqual(len([s for s in stories if s.role != 'copy']), 1, key)

    def test_the_chapters_keep_their_sets_rows_and_the_collections_stories_have_descriptions(self):
        packs = pack_split.tables('cod')[0]
        self.assertEqual({s.category for s in packs['Volume_2.exp'].stories}, {'VOLUME TWO'})
        self.assertEqual({s.category for s in packs['Volume_9.exp'].stories}, {'Season 9'})
        self.assertEqual(len(packs['Volume_9.exp'].stories), 9)                     # (8 chapters and the interlude)
        for name in ('MTX_Love_And_Bullets.exp', 'Valentine_Stories.exp', 'MTX_Holiday_Stories_Past_and_Presents.exp'):
            for story in packs[name].stories:
                if story.title != 'Now Airing Special':                             # (the store's own text)
                    self.assertTrue(story.description, story.title)
        curse = next(s for s in packs['12_Fallon_Family_Christmas.exp'].stories if s.key == (7, 9011))
        self.assertEqual((curse.shared_with, curse.title), ('shs', 'The Christmas Curse'))


class LibraryTests(unittest.TestCase):
    """Authored packs (test_pack_split's) under CoD's rules: a story another game's library holds, a description, a
    copy in a second pack."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        self.target = self.root / 'library'
        import_game(apk, [], self.target)
        menu, end = pcs()
        self.packs = {}
        for number, (name, role) in enumerate((('pack.exp', 'side'), ('set.exp', 'copy'))):
            data = archive({1: Metadata(31000 + number, 1, (name,) * 5).to_bytes(),
                            **{key: make().to_bytes() for key, make in PROGRAMS.items()}})
            (self.root / name).write_bytes(data)
            self.packs[name] = pack_split.Pack(name, pack_split.menu_digest(ExpArchive(data)), 'side', (
                pack_split.Story('One', 31000 + number, 1, name, (25002,), ((25001, menu, 0),), ((25002, end),),
                                 'main', shared_with='cod'),
                pack_split.Story('Two', 31000, 2, 'two.exp', (25003,), ((25001, menu, 1),), role=role,
                                 description='The second story.')))
        table = patch.dict(pack_split.PACKS, self.packs)
        table.start()
        self.addCleanup(table.stop)

    def add(self, *names):
        with ContentLibrary(self.target) as library:
            library.add_episodes([self.root / name for name in names])

    def test_a_story_another_games_library_holds_goes_with_its_pack(self):
        self.add('pack.exp')
        other = self.root / 'other'
        other.mkdir()
        (other / 'library.json').write_text(json.dumps(dict(episodes=[
            dict(file='content/x.exp', name='pack.exp', pack_id=1, episode_id=1)])), encoding='utf-8')
        held = pack_split.held_keys(other, 'shs')
        self.assertIn((31000, 1), held)                 # (the pack's stories, as the table names them)
        self.assertEqual(pack_split.held_keys(self.root / 'none', 'shs'), frozenset())
        with ContentLibrary(self.target) as library:
            self.assertEqual([r.title for r in pack_split.plan(library).rows], ['One', 'Two'])
            plan = pack_split.plan(library, elsewhere={'cod': held})
            self.assertEqual([r.title for r in plan.rows], ['Two'])
            result = pack_split.apply(library, plan)
            self.assertEqual([r['titles'][0] for r in result.added], ['Two'])
            two = result.added[0]
            self.assertEqual(two['description'], 'The second story.')
            archive_ = ExpArchive((self.target / two['file']).read_bytes())
            self.assertNotIn(25002, archive_.entries)

    def test_a_sets_copy_gives_way_to_the_collections(self):
        self.add('set.exp', 'pack.exp')                 # (the set first: the library's order is not the pick's)
        with ContentLibrary(self.target) as library:
            row = next(r for r in pack_split.plan(library).rows if r.title == 'Two')
            self.assertEqual([c.record['name'] for c in row.copies], ['pack.exp', 'set.exp'])
            self.assertEqual(row.pick, 0)


if __name__ == '__main__':
    unittest.main()
