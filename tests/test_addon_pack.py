"""shshd-runtime: tools/addon_pack.py (CUSTOM_ADDONS_PLAN.md A3): a maker's folder packed into an add-on, checked first, read
back as the player reads it. A made-up add-on only: nothing of any game's."""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from exp_runtime import addon_features as features
from exp_runtime.addons import addon_record
from exp_runtime.content import ContentLibrary, digest, import_game
from exp_runtime.exp import ExpArchive
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_vm import program

from exp_runtime import addon_pack

_spec = importlib.util.spec_from_file_location('addon_pack_tool', Path(__file__).resolve().parents[1] / 'tools' / 'addon_pack.py')
addon_pack_tool = importlib.util.module_from_spec(_spec)                 # (its command line)
_spec.loader.exec_module(addon_pack_tool)


def png(colour=(10, 20, 30)):
    out = io.BytesIO()
    Image.new('RGB', (8, 8), colour).save(out, 'PNG')
    return out.getvalue()


ROUNDS = {'rules': {'list_size': 9, 'scoring': False},
          'rounds': {'31005': ['den', [], 'The Den', 0]},
          'scenes': {'den': {'objects': [['Bird', 'w', None, 1, [0, 0]], ['Bird', 'c', 2, 3, [0, 0]]],
                             'parts': {'0': [1]}, 'counted': [0], 'list_pictures': {'1': 26100}}}}


class PackTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / 'made'
        self.folder.mkdir()
        self.write('addon.json', json.dumps(dict(id='made', title='A Made Game', revision=2)))
        self.write('features.json', json.dumps(dict(
            version=1, game='shs', pack=31950, tag=dict(code='MADE', badge='MG', colour=[1, 2, 3], category='A Made Game'),
            frame_backdrop=26999, skin=dict(key='made', name='A Made Game', spec=29100, font_prefix='MADE'),
            rounds=dict(spec=26000, key_base=31000, key_count=100, rules='shadows'))))
        self.write('26999 frame.png', png())
        self.write('26100-silhouette.png', png((0, 0, 0)))
        self.write('29100.json', json.dumps({'colours': {}}))
        self.write('26000-rounds.json', json.dumps(ROUNDS))
        self.write('_notes.txt', 'left out')
        self.write('README.md', 'left out')

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.write_bytes if isinstance(data, bytes) else path.write_text)(data)
        return path

    def test_a_folder_packs_and_reads_back_as_the_player_reads_it(self):
        out = self.root / 'made.exp'
        self.assertEqual(addon_pack_tool.main([str(self.folder), str(out)]), 0)
        packed = ExpArchive(out.read_bytes())
        self.assertEqual(addon_record(packed), ('provides', dict(id='made', title='A Made Game', revision=2)))
        self.assertEqual(sorted(packed.entries), [1, 4, 26000, 26100, 26948, 26999, 29100])
        manifest = features.parse(packed.read(features.FEATURES), 'shs')
        self.assertEqual((manifest['pack'], manifest['skin']['key']), (31950, 'made'))
        self.assertEqual(packed.metadata().pack_id, 31950)
        self.assertEqual(addon_pack_tool.main([str(self.folder), '--check']), 0)

    def test_each_mistake_is_named_before_anything_is_written(self):
        out = self.root / 'never.exp'
        cases = (
            ('3.png', png(), 'resource numbers are 10'),
            ('frame.png', png(), 'name it by its resource number'),
            ('26999-again.png', png(), 'given twice'),
            ('26200.png', b'not a picture', 'not a picture'),
            ('26201.json', b'{nope', 'not JSON'),
        )
        for name, data, message in cases:
            with self.subTest(name=name):
                path = self.write(name, data)
                with self.assertRaisesRegex(addon_pack.PackError, message):
                    addon_pack.pack(self.folder, write_to=out)
                path.unlink()
        (self.folder / '29100.json').unlink()
        with self.assertRaisesRegex(addon_pack.PackError, 'skin.spec names resource 29100'):
            addon_pack.pack(self.folder)
        self.write('29100.json', '{}')
        self.write('26000-rounds.json', json.dumps(dict(ROUNDS, rounds={'32005': ['den', [], '', 0]})))
        with self.assertRaisesRegex(addon_pack.PackError, 'outside the declared range 31000-31099'):
            addon_pack.pack(self.folder)
        for rules, message in (({'powerups': 'eye'}, 'rules.powerups'), ({'powerups': 'hint', 'hint_refill_s': 0},
                                                                          'hint_refill_s'), ({'spam': 'no'}, 'rules.spam'),
                              ({'scene_between_bars': 1}, 'rules.scene_between_bars')):
            self.write('26000-rounds.json', json.dumps(dict(ROUNDS, rules=rules)))
            with self.assertRaisesRegex(addon_pack.PackError, message):
                addon_pack.pack(self.folder)
        from exp_runtime.claire_rounds import encode_sprite_pack
        (self.folder / '26101-den.pack').write_bytes(encode_sprite_pack([b'one']))
        den = dict(ROUNDS['scenes']['den'], sprites=26101, close_up={'backing': [3, 10, 10, 0, 0]})
        self.write('26000-rounds.json', json.dumps(dict(ROUNDS, scenes={'den': den})))
        with self.assertRaisesRegex(addon_pack.PackError, 'sprite 3 is not in its pack 26101'):
            addon_pack.pack(self.folder)
        (self.folder / '26101-den.pack').unlink()
        self.write('26000-rounds.json', json.dumps(dict(ROUNDS, rules={'list_size': 12})))
        with self.assertRaisesRegex(addon_pack.PackError, 'list_size'):
            addon_pack.pack(self.folder)
        self.write('26000-rounds.json', json.dumps(ROUNDS))
        self.write('features.json', json.dumps(dict(version=1, game='shs', rounds=dict(
            spec=26000, key_base=30000, key_count=10, rules='shadows'))))
        with self.assertRaisesRegex(addon_pack.PackError, 'key_base'):
            addon_pack.pack(self.folder)
        self.write('addon.json', json.dumps(dict(id='Made It', title='x', revision=1)))
        with self.assertRaisesRegex(addon_pack.PackError, 'addon.json'):
            addon_pack.pack(self.folder)
        self.assertFalse(out.exists())

    def test_the_packed_add_on_imports_and_its_manifest_counts(self):
        out = self.root / 'made.exp'
        addon_pack.pack(self.folder, write_to=out)
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        import_game(apk, [], self.root / 'library')
        with ContentLibrary(self.root / 'library') as library:
            library.add_episodes([out])
            self.assertEqual([a['addon'] for a in library.addons], ['made'])
            self.assertEqual(features.game_table('shs', 'LEGACY_GAMES')['MADE']['category'], 'A Made Game')
            self.assertEqual(features.round_source('shs', 31005), ('made', 26000, 'shadows'))


class SpeakerTypesTests(unittest.TestCase):
    """G2 (GENDER_KEY_PLAN.md, owner 2026-12-10): speaker_types.json packed as the add-on's speaker key (26949), which
    SHS HD's look over Cause of Death reads (game_look.addon_speaker_types). A made-up add-on only."""

    setUp = PackTests.setUp
    write = PackTests.write

    def looks(self):
        faces = {28000 + n: png((n * 20, 40, 90)) for n in range(10)}
        for number, data in faces.items():
            self.write(f'{number}.png', data)
        self.write('26998.json', json.dumps({'looks': [list(range(28000, 28005)), list(range(28005, 28010))],
                                             'look_names': ['Mara', 'Tom']}))
        self.write('29300.png', png((200, 0, 0)))
        return faces

    def key(self):
        data, _, _ = addon_pack.pack(self.folder)
        return json.loads(ExpArchive(data).read(addon_pack.SPEAKER_KEY))

    def test_looks_pictures_and_names_become_the_key_the_look_reads(self):
        from exp_runtime import game_look
        from exp_runtime.hd_twins import fingerprint
        faces = self.looks()
        self.write('speaker_types.json', json.dumps({'looks': {'Mara': 'pink', 'Tom': 'blue'}, 'pictures': {'29300': 'gray'},
                                                     'names': {'Radio': 'gray', ' Voice ': 'person', 'Ann': 'pink'}}))
        key = self.key()
        parsed = game_look.parse_speaker_types(key)
        expected = {fingerprint(data): 2 if number < 28005 else 1 for number, data in faces.items()}
        expected[fingerprint((self.folder / '29300.png').read_bytes())] = 3
        self.assertEqual(parsed, (expected, {'Radio': 3, 'Voice': 0, 'Ann': 2}))
        self.assertNotIn(addon_pack.SPEAKER_KEY, addon_pack._resource_files(self.folder))   # (the file isn't a resource)
        self.assertEqual(addon_pack_tool.main([str(self.folder), '--check']), 0)

    def test_a_characters_several_looks_all_take_its_type(self):
        from exp_runtime import game_look
        from exp_runtime.hd_twins import fingerprint
        faces = self.looks()
        self.write('26998.json', json.dumps({'looks': [list(range(28000, 28005)), list(range(28005, 28010))],
                                             'look_names': ['Mara', 'Mara']}))
        self.write('speaker_types.json', json.dumps({'looks': {'Mara': 'pink'}}))
        parsed = game_look.parse_speaker_types(self.key())
        self.assertEqual(parsed[0], {fingerprint(data): 2 for data in faces.values()})

    def test_without_the_file_there_is_no_key(self):
        self.looks()
        data, _, _ = addon_pack.pack(self.folder)
        self.assertNotIn(addon_pack.SPEAKER_KEY, ExpArchive(data).entries)

    def test_each_mistake_is_named(self):
        self.looks()
        for spec, says in ((({'looks': {'Nobody': 'blue'}}), 'Nobody'),
                           ({'looks': {'Mara': 'green'}}, 'green'),
                           ({'pictures': {'29999': 'blue'}}, '29999'),
                           ({'names': {'Ann': 'blue', '': 'pink'}}, 'empty'),
                           ({'names': {'Ann': 'man'}}, 'person'),
                           ({'colours': {}}, 'looks'),
                           ({'looks': {'Mara': 'pink'}, 'pictures': {'28001': 'blue'}}, 'share a picture')):
            self.write('speaker_types.json', json.dumps(spec))
            with self.subTest(spec=spec):
                with self.assertRaises(addon_pack.PackError) as caught:
                    addon_pack.pack(self.folder)
                self.assertIn(says, str(caught.exception))
        self.write('speaker_types.json', json.dumps({'looks': {'Mara': 'pink'}}))
        self.write('26949.json', json.dumps({'version': 1, 'faces': {}, 'names': {}}))
        with self.assertRaises(addon_pack.PackError) as caught:
            addon_pack.pack(self.folder)
        self.assertIn('one or the other', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
