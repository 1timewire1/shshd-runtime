"""shshd-runtime: an add-on's hidden-object rounds made in the Creator (creator/addon_rounds.py, AddonFolder's rounds;
CREATOR_ADDON_MAKER_PLAN.md stage 7): layered pictures packed into the sequel's round spec and sprite packs."""
import io
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from exp_runtime.creator.addon_folder import AddonFolder, AddonFolderError
from exp_runtime.creator.addon_rounds import ROUNDS_JSON, ROUNDS_SPEC, default_key_base
from exp_runtime.exp import ExpArchive


def png(size, colour=(200, 40, 40, 255), mode='RGBA'):
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, 'PNG')
    return out.getvalue()


class RoundTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = AddonFolder.create(self.root / 'made', 'made', 'Made', 'cod')

    def scene(self, objects=8):
        f = self.folder
        name = f.add_scene('Office', png((1024, 768), (40, 60, 80, 255), 'RGB'), '.png')
        for n in range(objects):
            f.add_object(name, png((40, 30), (n * 20, 100, 50, 255)), '.png', f'Thing {n}', at=(50 + 90 * n, 400))
        return name

    def test_a_scene_and_a_round_pack(self):
        f = self.folder
        name = self.scene()
        f.group_objects(name, 'Bird', [5, 6, 7])
        key = f.add_round(name, 'The Office', always=[0, 6])
        self.assertEqual(key, default_key_base('made') + 1)
        f.set_rules(list_size=6, to_find=6, scoring=False, powerups='hint', spam=False)
        self.assertEqual(f.check(), [])
        data, manifest, _ = f.pack()
        self.assertEqual(manifest['rounds'], {'spec': ROUNDS_SPEC, 'key_base': default_key_base('made'), 'key_count': 100,
                                              'rules': 'shadows'})
        self.assertIs(manifest.get('hint_setting'), True)            # (one recharging Hint: Unlimited Hints offered)
        f.set_rules(powerups='sequel')
        self.assertNotIn('hint_setting', f.pack()[1])
        f.set_rules(powerups='hint')
        archive = ExpArchive(data)
        spec = json.loads(archive.read(ROUNDS_SPEC))
        scene = spec['scenes']['Office']
        self.assertEqual(scene['size'], [1024, 768])
        self.assertEqual([o[0] for o in scene['objects']], ['Thing 0', 'Thing 1', 'Thing 2', 'Thing 3', 'Thing 4',
                                                            'Bird', 'Bird', 'Bird', 'Bird'])
        self.assertEqual([o[1] for o in scene['objects']][5:], ['c', 'c', 'c', 'w'])
        self.assertEqual(scene['parts'], {'8': [5, 6, 7]})
        self.assertEqual(scene['counted'], [8])
        self.assertEqual(scene['objects'][2][2][3:], [230, 400])
        self.assertEqual(spec['rounds'][str(key)], ['Office', [0, 8], 'The Office', 0])     # (a Bird: the group's whole)
        self.assertEqual(spec['rules'], {'list_size': 6, 'to_find': 6, 'scoring': False, 'powerups': 'hint',
                                         'hint_refill_s': 45, 'spam': False})
        self.assertIn(ROUNDS_SPEC + 1, archive.entries)                                       # (its sprite pack)
        again = AddonFolder.open(self.root / 'made')
        self.assertEqual(again.rounds, f.rounds)
        self.assertTrue((self.root / 'made' / ROUNDS_JSON).exists())

    def test_the_round_opens_in_the_engine(self):
        from exp_runtime import shadows_rounds as sr
        from exp_runtime.claire_round_style import RoundData, open_round
        from exp_runtime.randomness import Random48
        f = self.folder
        name = self.scene(10)
        key = f.add_round(name, always=[1])
        spec = json.loads(f.round_resources()[ROUNDS_SPEC])
        scene, story, title, spotlight = spec['rounds'][str(key)]
        entry = spec['scenes'][scene]
        data = RoundData('made', scene, [o[0] for o in entry['objects']], story, title, [o[1] for o in entry['objects']],
                         {}, bool(spotlight), 'shadows', dict(list_size=6, scoring=True, counted=[]))
        game = open_round(data, Random48(1), 'once')
        self.assertIsInstance(game, sr.ShadowsRound)
        self.assertIn(1, game.slots)                                                          # (always listed)
        game.validate()

    def test_removing_an_object_follows_through(self):
        f = self.folder
        name = self.scene()
        f.group_objects(name, 'Pair', [3, 4])
        f.add_round(name, always=[2, 6])
        f.remove_object(name, 3)
        self.assertEqual(f.rounds['scenes'][name]['groups'], [])          # (one left: no group)
        self.assertEqual(f.rounds['rounds'][0]['always'], [2, 5])
        f.remove_scene(name)
        self.assertEqual(f.rounds['rounds'], [])

    def test_what_the_check_finds(self):
        f = self.folder
        name = self.scene(3)
        self.assertIn('the scenes have no rounds yet', ' '.join(f.check()))
        f.add_round(name)
        f.set_rules(to_find=12)
        self.assertIn('asks for 12 finds but has 3', ' '.join(f.check()))
        f.set_scene(name, to_find=3)
        self.assertEqual(f.check(), [])
        with self.assertRaises(AddonFolderError):
            f.group_objects(name, 'Lone', [0])
        f.set_scene(name, rename='Den')
        self.assertEqual(f.rounds['rounds'][0]['scene'], 'Den')

    def test_rounds_made_elsewhere_stay_files(self):
        other = self.root / 'other'
        other.mkdir()
        (other / 'addon.json').write_text(json.dumps({'id': 'oth', 'title': 'Other', 'revision': 1}))
        (other / '27000 rounds.json').write_text('{}')
        opened = AddonFolder.open(other)
        with self.assertRaises(AddonFolderError):
            opened.start_rounds()


if __name__ == '__main__':
    unittest.main()
