"""shshd-runtime: an add-on made in the Creator (creator/addon_folder.py; CREATOR_ADDON_MAKER_PLAN.md stage 1)."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from exp_runtime import addon_features as features
from exp_runtime.addon_pack import PackError
from exp_runtime.content import ContentLibrary, digest, import_game
from exp_runtime.creator.addon_folder import (KINDS, LOOK_BASE, LOOKS_SPEC, TITLE_SPEC, AddonFolder, AddonFolderError,
                                              default_pack)
from exp_runtime.exp import ExpArchive
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_vm import program


def picture(size=(40, 30), colour=(10, 20, 30), kind='PNG'):
    out = io.BytesIO()
    Image.new('RGB', size, colour).save(out, kind)
    return out.getvalue()


class AddonFolderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = AddonFolder.create(self.root / 'made', 'made', 'A Made Game', 'cod')

    def filled(self):
        f = self.folder
        beach = f.add('backdrop', picture((1024, 768)), '.jpg', 'Beach')
        felt = f.add('backdrop', picture((768, 1024)), '.png', 'Felt')
        theme = f.add('music', b'ID3 theme', '.mp3', 'Theme')
        waves = f.add('sound', b'ID3 waves', '.mp3', 'Waves')
        faces = [f.add('portrait', picture((256, 256), (n * 40, 0, 0)), '.png', f'Ann {n}') for n in range(3)]
        logo = f.add('picture', picture((300, 100)), '.png', 'Logo')
        return dict(beach=beach, felt=felt, theme=theme, waves=waves, faces=faces, logo=logo)

    def test_a_new_folder(self):
        about = json.loads((self.root / 'made/addon.json').read_text())
        self.assertEqual(about, {'id': 'made', 'title': 'A Made Game', 'revision': 1, 'game': 'cod'})
        self.assertEqual(self.folder.manifest, {'version': 1, 'game': 'cod', 'pack': default_pack('made')})
        self.assertTrue(32300 <= default_pack('made') < 32700)
        with self.assertRaises(AddonFolderError):
            AddonFolder.create(self.root / 'made', 'made', 'Again', 'cod')       # (not empty)
        for bad in (('Made', 'x', 'cod'), ('made', '', 'cod'), ('made', 'x', 'gba'), ('my_made', 'x', 'cod')):  # (_: the packer's ids have none)
            with self.subTest(bad=bad), self.assertRaises(AddonFolderError):
                AddonFolder.create(self.root / 'other', *bad)

    def test_files_take_their_kind_s_numbers(self):
        n = self.filled()
        for kind, number in (('backdrop', n['beach']), ('music', n['theme']), ('sound', n['waves']),
                             ('portrait', n['faces'][0]), ('picture', n['logo'])):
            self.assertTrue(any(low <= number <= high for low, high in KINDS[kind][0]), (kind, number))
        self.assertEqual(n['felt'], n['beach'] + 1)
        self.assertTrue((self.root / 'made' / f'{n["beach"]} Beach.jpg').exists())
        with self.assertRaises(AddonFolderError):
            self.folder.add('music', b'x', '.png', 'Not music')
        self.folder.rename(n['beach'], 'Sunny: beach')
        self.assertEqual(self.folder.entry(n['beach']).file, f'{n["beach"]} Sunny  beach.jpg')
        kept = self.folder.add('file', b'{"version": 1}', '.json', 'skin', number=29150)
        self.assertEqual(self.folder.entry(kept).kind, 'file')
        with self.assertRaises(AddonFolderError):
            self.folder.add('file', b'{}', '.json', 'clash', number=LOOKS_SPEC)

    def test_what_it_declares_packs_and_reads_back(self):
        f, n = self.folder, self.filled()
        f.set_tag('MADE', category='A Made Game')
        f.set_flag('primary', True)
        f.set_frame_backdrop(n['felt'])
        f.set_side_backdrop(n['felt'])
        f.set_title_music(n['theme'])
        f.set_title_look(n['felt'], n['logo'], centre=(200, 180), scale=1.2)
        f.set_ambience(n['beach'], n['waves'], 0.4)
        f.set_slice(n['beach'], 600)
        a, b, c = n['faces']
        look = f.add_look('Ann', [a, b, c, a, a])
        self.assertEqual(look, LOOK_BASE)
        self.assertEqual(f.check(), [])
        data, manifest, numbers = f.pack(write_to=self.root / 'made.exp')
        for part in ('tag', 'primary', 'frame_backdrop', 'side_backdrop', 'title_music', 'title_look', 'ambience',
                     'look_banks', 'backdrop_slices'):
            self.assertIn(part, manifest)
        self.assertEqual(manifest['ambience'], {'loops': {str(n['beach']): [n['waves'], 0.4]}})
        packed = ExpArchive(data)
        spec = json.loads(packed.read(LOOKS_SPEC))
        self.assertEqual(spec['looks'], [[a, b, c, a, a]])
        self.assertEqual(spec['look_names'], ['Ann'])
        self.assertEqual(spec['scenes'], {'Beach': [n['beach'], 600]})
        self.assertEqual(json.loads(packed.read(TITLE_SPEC))['title']['centre'], [200, 180])
        again = AddonFolder.open(self.root / 'made')                     # (as saved)
        self.assertEqual(again.looks, f.looks)
        self.assertEqual(again.slices, {n['beach']: 600})
        self.assertEqual(again.title_look, f.title_look)
        self.assertEqual({k: (e.kind, e.name) for k, e in again.entries.items()},
                         {k: (e.kind, e.name) for k, e in f.entries.items()})

    def test_the_icon_and_mirroring(self):
        f, n = self.folder, self.filled()
        f.set_icon(n['logo'], smooth=False)
        data, _, _ = f.pack()
        spec = json.loads(ExpArchive(data).read(26950))
        self.assertEqual(spec['games'], [{'key': 'made', 'title': 'A Made Game', 'icon': n['logo'], 'smooth': False}])
        self.assertEqual(AddonFolder.open(self.root / 'made').icon, {'picture': n['logo'], 'smooth': False})
        half = Image.new('RGB', (4, 2), (0, 0, 0))
        half.paste((255, 255, 255), (0, 0, 2, 2))                       # (white on the left)
        out = io.BytesIO()
        half.save(out, 'PNG')
        face = f.add('portrait', out.getvalue(), '.png', 'Half')
        f.mirror(face)
        with Image.open(io.BytesIO(f.read(face))) as flipped:
            self.assertEqual(flipped.getpixel((3, 0))[:3], (255, 255, 255))
        f.remove(n['logo'])
        self.assertEqual(f.icon, {})

    def test_help_pages_are_written_checked_and_packed(self):
        """Its game's Help pages (ADDON_HELP_PLAN.md stage 6): starter drafts, edits, a token the player can't read."""
        from exp_runtime.addon_help import HELP, TOUCH, fill, parse
        f, n = self.folder, self.filled()
        self.assertEqual(f.starter_help(), [0, 1, 2])                      # (no rounds: no Rounds page)
        self.assertEqual([page['title'] for page in f.help], ['How to Play', 'Controls', 'About'])
        self.assertIn('its Help pages show only in an add-on game', ' '.join(f.check()))
        f.set_icon(n['logo'])
        f.set_title_look(n['felt'], n['logo'])
        self.assertEqual(f.check(), [])
        f.add_help_page('Secrets', 'Find the {Tap|Click|Press A} star.', at=1)
        f.move_help_page(1, 0)
        f.set_help_page(0, title='Stars')
        again = AddonFolder.open(self.root / 'made')
        self.assertEqual([page['title'] for page in again.help], ['Stars', 'How to Play', 'Controls', 'About'])
        data, _, _ = again.pack()
        pages = parse(ExpArchive(data).read(HELP))['made']
        self.assertIs(json.loads(ExpArchive(data).read(HELP))['phone_original'], False)  # (made here)
        self.assertEqual(fill(pages[0][1], TOUCH), 'Find the Tap star.')
        self.assertIn('tap the gear icon', fill(pages[2][1], TOUCH))
        again.set_help_page(0, body='Find the {glow} star.')
        self.assertIn("{glow} is neither a named phrase", ' '.join(again.check()))
        with self.assertRaises(PackError):
            again.pack()
        again.remove_help_page(0)
        self.assertEqual(again.check(), [])
        with self.assertRaises(AddonFolderError):
            again.set_help_page(9, body='')
        with self.assertRaises(AddonFolderError):
            again.add_help_page('  ')

    def test_help_filed_under_a_script_folder_s_own_game_key(self):
        """A folder a script made may name its game otherwise (User Test's `usertest` in add-on `ust`): its pages are that
        game's, and pages for other games are kept."""
        (self.root / 'made/features.json').write_text(json.dumps(
            {'version': 1, 'game': 'cod', 'title_look': {'key': 'other', 'name': 'Other', 'spec': TITLE_SPEC}}))
        (self.root / 'made/26947 help.json').write_text(json.dumps(
            {'version': 1, 'games': {'other': [{'title': 'A', 'body': 'a'}], 'nr': [{'title': 'N', 'body': 'n'}]}}))
        f = AddonFolder.open(self.root / 'made')
        self.assertEqual(f.game_key, 'other')
        self.assertEqual(f.help, [{'title': 'A', 'body': 'a'}])
        f.add_help_page('B', 'b')
        record = json.loads((self.root / 'made/26947 help.json').read_text())
        self.assertNotIn('phone_original', record)                     # (a script's phone translation stays one)
        self.assertEqual(record['games'], {'nr': [{'title': 'N', 'body': 'n'}],
                                           'other': [{'title': 'A', 'body': 'a'}, {'title': 'B', 'body': 'b'}]})

    def test_a_skin_starts_checks_and_packs(self):
        f = self.folder
        numbers = f.new_skin()
        self.assertEqual(set(numbers), {'speaker', 'narrator', 'tab', 'ring', 'disc', 'slot', 'pill', 'pill_pressed'})
        self.assertTrue(all(f.entry(n).kind == 'picture' for n in numbers.values()))
        self.assertEqual(f.check(), [])
        data, manifest, _ = f.pack()
        self.assertEqual(manifest['skin'], {'key': 'made', 'name': 'A Made Game', 'font_prefix': 'MADE', 'spec': 29100})
        spec = json.loads(ExpArchive(data).read(29100))
        self.assertEqual(spec['speaker']['picture'], numbers['speaker'])
        self.assertEqual(spec['font_names']['name'], 'ArialRoundedMTBold16')
        with self.assertRaises(AddonFolderError):
            f.new_skin()                                                    # (one skin an add-on)
        again = AddonFolder.open(self.root / 'made')
        self.assertEqual(again.skin, f.skin)
        f.set_font_prefix('MADEFONT')
        self.assertEqual(f.full_manifest()['skin']['font_prefix'], 'MADEFONT')
        spec = dict(f.skin, font_names=dict(f.skin['font_names'], body='MADEFONT15', name='ArialRoundedMTBold18'))
        f.set_skin(spec)
        problems = f.check()
        self.assertEqual(len(problems), 1)                                   # (MADEFONT15 is the skin's own; 18 no size)
        self.assertIn("name face 'ArialRoundedMTBold18'", problems[0])
        f.remove(numbers['ring'])
        self.assertTrue(any('ring names resource' in p for p in f.check()))
        f.set_skin(None)
        self.assertNotIn('skin', f.full_manifest())

    def test_removing_a_file_takes_what_named_it(self):
        f, n = self.folder, self.filled()
        f.set_frame_backdrop(n['beach'])
        f.set_ambience(n['beach'], n['waves'])
        f.set_slice(n['beach'], 500)
        f.add_look('Ann', [n['faces'][0]] * 5)
        f.remove(n['beach'])
        self.assertNotIn('frame_backdrop', f.manifest)
        self.assertNotIn('ambience', f.manifest)
        self.assertEqual(f.slices, {})
        f.remove(n['faces'][0])
        self.assertEqual(f.looks[0]['faces'], [None] * 5)
        problems = f.check()
        self.assertEqual(len(problems), 1)
        self.assertIn('look Ann has no Normal', problems[0])
        self.assertNotIn('look_banks', f.full_manifest())                    # (a look without its faces is left out)

    def test_speaker_types_follow_the_looks_and_pack_as_the_key(self):
        # G3 (GENDER_KEY_PLAN.md, owner 2026-12-10): who its people are, for SHS HD's look over Cause of Death.
        from exp_runtime import game_look
        from exp_runtime.hd_twins import fingerprint
        f, made = self.folder, self.filled()
        ann = made['faces']
        f.add_look('Ann', [ann[0]] * 5)
        f.add_look('Bo', [ann[1]] * 5)
        f.set_speaker_type('pink', look=0)
        f.set_speaker_type('gray', picture=ann[2])
        f.set_speaker_type('person', name='  The   Voice ')
        self.assertEqual(f.check(), ['no speaker type for Bo: gray in SHS HD\'s look'])
        f.set_speaker_type('blue', look=1)
        f.set_look(0, name='Annie')                                     # (its type goes with it)
        self.assertEqual(f.speakers, {'looks': {'Annie': 'pink', 'Bo': 'blue'}, 'pictures': {str(ann[2]): 'gray'},
                                      'names': {'The Voice': 'person'}})
        again = AddonFolder.open(f.path)
        self.assertEqual((again.speakers, again.look_type(0)), (f.speakers, 'pink'))
        self.assertEqual(f.check(), [])
        data, _, _ = f.pack()
        key = game_look.parse_speaker_types(json.loads(ExpArchive(data).read(26949)))
        mark = lambda number: fingerprint(f.read(number))
        self.assertEqual(key, ({mark(ann[0]): 2, mark(ann[1]): 1, mark(ann[2]): 3}, {'The Voice': 0}))
        for wrong in (dict(look=0, value='person'), dict(look=5, value='blue'), dict(name=' ', value='blue'),
                      dict(picture=made['beach'], value='blue'), dict(look=0, name='X', value='blue')):
            value = wrong.pop('value')
            with self.subTest(wrong=wrong), self.assertRaises(AddonFolderError):
                f.set_speaker_type(value, **wrong)
        f.remove(ann[2])                                                # (its picture's type goes)
        f.remove_look(1)                                                # (and a look's)
        f.set_speaker_type(None, name='The Voice')
        f.set_speaker_type(None, look=0)
        self.assertEqual(f.speakers, {})
        self.assertFalse((f.path / 'speaker_types.json').exists())
        self.assertNotIn(26949, ExpArchive(f.pack()[0]).entries)

    def test_a_look_missing_a_face_leaves_its_type_out_until_it_has_one(self):
        f, made = self.folder, self.filled()
        f.add_look('Ann', [made['faces'][0]] * 5)
        f.set_speaker_type('pink', look=0)
        f.remove(made['faces'][0])
        problems = f.check()
        self.assertTrue(any('has no' in problem for problem in problems), problems)
        self.assertFalse(any('speaker' in problem for problem in problems), problems)   # (it packs, without that look)

    def test_a_problem_the_packer_finds(self):
        n = self.filled()
        self.folder.add('file', b'not json', '.json', 'broken', number=29150)
        self.assertIn('not JSON', self.folder.check()[0])
        with self.assertRaises(PackError):
            self.folder.pack()
        self.folder.remove(29150)
        self.folder.set_slice(n['beach'], 5000)
        self.assertEqual(self.folder.check(), ['Beach: its 4:3 slice is centred outside the picture'])

    def test_a_folder_made_elsewhere_opens(self):
        other = self.root / 'other'
        other.mkdir()
        (other / 'addon.json').write_text(json.dumps({'id': 'oth', 'title': 'Other', 'revision': 3}))
        (other / 'features.json').write_text(json.dumps({'version': 1, 'game': 'cod', 'pack': 31950,
                                                         'frame_backdrop': 26999}))
        (other / '26000 hall.jpg').write_bytes(picture((1024, 768), kind='JPEG'))
        (other / '26999 felt.jpg').write_bytes(picture(kind='JPEG'))
        (other / '29150 skin.json').write_text('{}')
        (other / f'{LOOKS_SPEC} looks.json').write_text(json.dumps({'version': 1, 'scenes': {'hall': [26000, 300]}}))
        opened = AddonFolder.open(other)
        self.assertEqual({k: e.kind for k, e in opened.entries.items()}, {26000: 'backdrop', 26999: 'file', 29150: 'file'})
        self.assertEqual(opened.slices, {26000: 300})
        self.assertEqual(opened.check(), [])
        self.assertEqual(opened.full_manifest()['backdrop_slices'], {'spec': LOOKS_SPEC})

    def test_it_installs_into_a_library(self):
        f = AddonFolder.create(self.root / 'made_shs', 'made', 'A Made Game', 'shs')   # (the library's game)
        felt = f.add('backdrop', picture((768, 1024)), '.png', 'Felt')
        n = {'felt': felt}
        f.set_frame_backdrop(n['felt'])
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        import_game(apk, [], self.root / 'library')
        out = f.install(self.root / 'library')
        self.assertTrue(out.exists())
        f.set_identity(title='A Made Game, Again')                       # (a rebuild at the same revision replaces it)
        f.install(self.root / 'library')
        with ContentLibrary(self.root / 'library') as library:
            self.assertEqual([(a['addon'], a['revision']) for a in library.addons], [('made', 1)])


if __name__ == '__main__':
    unittest.main()
