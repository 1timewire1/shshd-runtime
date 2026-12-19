"""The game chooser's Add Content (content_routing.py; owner, 2026-11-28, reference/C2_DECISIONS.md third pass 4): which
game's library each .exp goes to."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
from zipfile import ZipFile

from exp_runtime.addons import provides_bytes, requires_bytes
from exp_runtime.content import ExpArchive
from exp_runtime.content_routing import archive_game, held_addons, sort_content
from test_content import archive
from test_vm import program


def metadata(title, pack=7, number=2):
    result = struct.pack('>HH', pack, number)
    for text in (title, 'a', 'b', 'c', 'd'):
        data = text.encode('utf-8')
        result += struct.pack('>H', len(data)) + data
    return result


def episode(title='A Creator story', pack=7, requires=()):
    records = {1: metadata(title, pack), 25001: program(0x33).to_bytes()}
    if requires:
        records[4] = requires_bytes(requires)
    return archive(records)


def addon(addon_id, features=None):
    records = {1: metadata('An add-on'), 4: provides_bytes(addon_id, 'An add-on', 1), 26000: b'art'}
    if features is not None:
        from exp_runtime.addon_features import FEATURES
        records[FEATURES] = json.dumps(features).encode()
    return archive(records)


class ArchiveGameTests(unittest.TestCase):
    def game(self, data, held=None):
        return archive_game(ExpArchive(data), held)

    def test_an_add_on_goes_by_its_id_or_its_manifests_game(self):
        self.assertEqual(self.game(addon('shsnr')), 'shs')
        self.assertEqual(self.game(addon('ch2rounds')), 'cod')
        self.assertEqual(self.game(addon('ust', features=dict(version=1, game='cod'))), 'cod')
        self.assertEqual(self.game(addon('mine'), held={'mine': 'shs'}), 'shs')    # (a library holds it already)
        self.assertIsNone(self.game(addon('mine')))

    def test_an_episode_goes_by_its_add_ons_then_its_pack_then_its_title(self):
        self.assertEqual(self.game(episode(requires=(('shsbrew', 1),))), 'shs')
        self.assertEqual(self.game(episode(requires=(('ust', 1),)), held={'ust': 'cod'}), 'cod')
        self.assertEqual(self.game(episode(pack=31500)), 'cod')                     # (Claire Hart Classic's)
        self.assertEqual(self.game(episode(pack=31000)), 'shs')                     # (SHS '08's)
        self.assertEqual(self.game(episode('Surviving High School: The Novel (Extended)', pack=32000)), 'shs')   # (smoke)
        self.assertEqual(self.game(episode('01: Making Some Dough', pack=101)), 'shs')
        self.assertEqual(self.game(episode('Volume One', pack=101)), 'cod')
        self.assertIsNone(self.game(episode()))                                     # (a Creator story: asked)


class SortTests(unittest.TestCase):
    def test_files_and_zipped_ones_are_staged_by_game(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / 'nr.exp').write_bytes(addon('shsnr'))
        with ZipFile(root / 'cases.zip', 'w') as package:
            package.writestr('cases/case.exp', episode(pack=31500))
            package.writestr('cases/mine.exp', episode())
        (root / 'stage').mkdir()
        found = sort_content([root / 'nr.exp', root / 'cases.zip'], root / 'stage')
        self.assertEqual({game: sorted(p.name for p in paths) for game, paths in found.items()},
                         {'shs': ['nr.exp'], 'cod': ['case.exp'], None: ['mine.exp']})
        self.assertTrue(all(p.is_file() for paths in found.values() for p in paths))

    def test_an_episode_goes_with_an_add_on_of_the_same_import(self):
        """A new add-on game's zip (its add-on and the episodes that require it) on a device whose libraries don't hold
        the add-on yet: the episodes follow the add-on, before or after it in the zip (v1.2.2 stress test)."""
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        with ZipFile(root / 'game.zip', 'w') as package:
            package.writestr('game/01.exp', episode(requires=(('newgame', 1),)))
            package.writestr('game/addon.exp', addon('newgame', features=dict(version=1, game='cod')))
            package.writestr('game/02.exp', episode(requires=(('newgame', 1),)))
            package.writestr('game/mine.exp', episode(requires=(('other', 1),)))
        (root / 'stage').mkdir()
        found = sort_content([root / 'game.zip'], root / 'stage')
        self.assertEqual({game: sorted(p.name for p in paths) for game, paths in found.items()},
                         {'cod': ['01.exp', '02.exp', 'addon.exp'], None: ['mine.exp']})
        (root / 'stage2').mkdir()
        with ZipFile(root / 'only.zip', 'w') as package:
            package.writestr('game/01.exp', episode(requires=(('newgame', 1),)))
            package.writestr('game/addon.exp', addon('newgame', features=dict(version=1, game='cod')))
        found = sort_content([root / 'only.zip'], root / 'stage2')
        self.assertNotIn(None, found)                               # (none left to ask about)
        self.assertEqual(archive_game(ExpArchive(addon('shshss'))), 'shs')

    def test_the_libraries_held_add_ons_are_read_from_their_manifests(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        library = Path(folder.name) / 'cod'
        library.mkdir()
        (library / 'library.json').write_text(json.dumps(dict(addons=[dict(addon='ust', supersedes={'ustold': 1})])))
        self.assertEqual(held_addons({'cod': library, 'shs': Path(folder.name) / 'none'}), {'ust': 'cod', 'ustold': 'cod'})


if __name__ == '__main__':
    unittest.main()
