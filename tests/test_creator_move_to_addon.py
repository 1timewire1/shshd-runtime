"""shshd-runtime: Move to add-on (creator/move_to_addon.py; CREATOR_ADDON_MAKER_PLAN.md stage 4)."""
import io
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from exp_runtime.creator.addon_folder import AddonFolder
from exp_runtime.creator.model import Character, Node, Project, validate_structure
from exp_runtime.creator.move_to_addon import move_to_addon, movable

MP3 = b'ID3\x03\x00\x00\x00\x00\x00\x00' + b'\xff\xfb\x90\x00' + b'\x00' * 400


def png(colour):
    out = io.BytesIO()
    Image.new('RGB', (16, 16), colour).save(out, 'PNG')
    return out.getvalue()


def story(colour=(10, 20, 30)):
    """A CoD project: a background, a character with one portrait, a music track and an emoticon picture."""
    project = Project(title='Case', game='cod')
    beach = project.add_image('Beach', png(colour))
    ann = project.add_image('Ann', png((200, 0, 0)))
    theme = project.add_audio('Theme', MP3)
    shine = project.add_image('Shine', png((0, 200, 0)))
    project.characters.append(Character('ann', 'Ann', ann.id))
    project.emoticons[0] = shine.id
    project.nodes = [Node('start', 'background', asset=beach.id, next='music'),
                     Node('music', 'music', params={'resource': theme.id, 'loop': True, 'then_loop': -1}, next='line'),
                     Node('line', character='ann', text='Hello.', next='end'),
                     Node('end', 'end')]
    return project, dict(beach=beach.id, ann=ann.id, theme=theme.id, shine=shine.id)


class MoveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = AddonFolder.create(Path(temporary.name) / 'made', 'made', 'Made', 'cod')

    def test_files_move_and_keep_their_numbers(self):
        project, n = story()
        self.assertEqual({asset.id: kind for asset, kind in movable(project)},
                         {n['beach']: 'backdrop', n['ann']: 'portrait', n['theme']: 'music', n['shine']: 'picture'})
        report = move_to_addon(project, self.folder)
        self.assertEqual(sorted(old for old, new, _ in report['moved']), sorted(n.values()))
        self.assertTrue(all(old == new for old, new, _ in report['moved']))
        self.assertEqual(report['kept'], [])
        self.assertTrue(all(asset.data is None and asset.addon == 'made' for asset in project.assets))
        self.assertEqual(project.addons, [{'id': 'made', 'revision': 1}])
        self.assertEqual(self.folder.entry(n['beach']).kind, 'backdrop')
        self.assertEqual(self.folder.read(n['ann']), png((200, 0, 0)))
        validate_structure(project)
        self.assertEqual(self.folder.check(), [])

    def test_a_second_episode_s_files_take_free_numbers(self):
        first, _ = story((10, 20, 30))
        move_to_addon(first, self.folder)
        second, n = story((90, 90, 90))                     # (its beach differs; Ann, the theme and Shine are the same)
        report = move_to_addon(second, self.folder)
        moved = {old: new for old, new, _ in report['moved']}
        self.assertNotEqual(moved[n['beach']], n['beach'])
        self.assertEqual(second.nodes[0].asset, moved[n['beach']])       # (the background follows)
        self.assertEqual(moved[n['ann']], n['ann'])                       # (the very same file: shared)
        self.assertEqual(self.folder.read(moved[n['beach']]), png((90, 90, 90)))
        validate_structure(second)

    def test_a_portrait_renumbered_takes_a_block_of_five(self):
        first, n = story()
        move_to_addon(first, self.folder)
        second, n2 = story()
        second.assets[1].data = png((1, 2, 3))              # (a different Ann)
        report = move_to_addon(second, self.folder)
        new = {old: new for old, new, _ in report['moved']}[n2['ann']]
        self.assertEqual(new % 5, 0)
        self.assertTrue(28000 <= new < 29000)
        self.assertEqual(second.characters[0].portrait, new)

    def test_a_number_used_elsewhere_stays(self):
        move_to_addon(story()[0], self.folder)
        second, n = story((90, 90, 90))
        second.nodes.insert(0, Node('check', 'branch', variable='x', value=n['beach'], next='start', otherwise='start'))
        second.start = 'check'
        report = move_to_addon(second, self.folder)
        self.assertIn(n['beach'], [number for number, _ in report['kept']])
        self.assertIsNotNone(next(a for a in second.assets if a.id == n['beach']).data)

    def test_a_character_s_five_faces_become_a_look(self):
        project, n = story()
        faces = [project.add_image(f'Ann {k}', png((k * 40, 0, 0))).id for k in range(4)]
        project.characters[0].expressions = faces + [faces[0]]              # (a face may repeat)
        report = move_to_addon(project, self.folder)
        self.assertEqual(report['kept'], [])
        (name, look, placed), = report['looks']
        self.assertEqual((name, look), ('Ann', 30000))
        self.assertEqual(len(set(placed)), 4)
        self.assertEqual(self.folder.looks, [{'name': 'Ann', 'faces': placed}])
        self.assertEqual(self.folder.read(placed[1]), png((40, 0, 0)))
        ann = project.characters[0]
        self.assertEqual((ann.portrait, ann.expressions), (30000, []))
        held = {a.id: a for a in project.assets}
        self.assertEqual((held[30000].data, held[30000].addon), (None, 'made'))
        self.assertTrue(all(face not in held for face in faces))              # (nothing else used them)
        validate_structure(project)
        self.assertEqual(self.folder.check(), [])


if __name__ == '__main__':
    unittest.main()
