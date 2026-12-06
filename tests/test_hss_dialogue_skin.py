"""High School Story's Story UI skin (HSS_HU_PLAN.md H4d; owner, 2026-11-30: look B, the ring for every portrait): an SHS
add-on's manifest skin dresses its episodes on Auto as Claire Hart's does CoD's; its names sit at the box's left end
(`tab.align`), in a face with its own fill and white edge (`outlines`); its Continue has its own size (`pill_size`).
On made-up art (no High School Story content)."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from exp_runtime import addon_features as features
from exp_runtime.dialogue import DialogueLayout
from exp_runtime.ui_assets import Rect

HAS_NUMPY = importlib.util.find_spec('numpy') is not None  # (tools/translate's art work; CI has none)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
import hss_dialogue_skin  # noqa: E402

MANIFEST = {'version': 1, 'game': 'shs', 'pack': 31650, 'skin': hss_dialogue_skin.MANIFEST_SKIN}


class Library:
    def __init__(self, resources, game='shs'):
        self.game_id, self.kind = game, 'apk'
        self.resources = resources
        self.addons = [dict(addon=addon) for addon in resources]

    def addon_resource(self, addon, resource):
        return self.resources[addon].get(resource)


def png(size):
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGBA', size, (238, 232, 203, 255)).save(out, 'PNG')
    return out.getvalue()


def built():
    """The skin's resources from a made-up APK folder (a box picture, a font file, a button)."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as folder:
        assets = Path(folder) / 'assets'
        assets.mkdir()
        (assets / 'dialog_background-hd.png').write_bytes(png((48, 48)))
        (assets / 'Freshman.ttf').write_bytes(b'a face')
        atlas = {'button_generic03.png': Image.new('RGBA', (154, 68), (40, 170, 60, 255)),
                 'button_generic07.png': Image.new('RGBA', (574, 87), (40, 50, 140, 255)),
                 'button_close.png': Image.new('RGBA', (74, 75), (200, 40, 40, 255))}
        for piece in ('body', 'face', 'hand'):
            atlas[f'dialogue_timer_{piece}.png'] = Image.new('RGBA', (174, 214), (220, 220, 220, 255))
        label = Image.new('RGBA', (90, 30), (255, 255, 255, 255))               # (HSS's bitmap NEXT)
        with patch.object(hss_dialogue_skin, 'interface', return_value=atlas), \
                patch.object(hss_dialogue_skin, 'bitmap_text', return_value=label):
            return hss_dialogue_skin.build(folder)


class HssSkinTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        self.resources = built()
        held = {**self.resources, features.FEATURES: json.dumps(MANIFEST).encode()}
        self.library = Library({'shshss': held})
        features.activate(self.library)
        self.spec = json.loads(self.resources[hss_dialogue_skin.SPEC])

    def test_the_spec_is_whole_and_names_only_what_the_add_on_holds(self):
        from exp_runtime.creator.addon_skin import problems
        self.assertEqual(problems(self.spec, set(self.resources), hss_dialogue_skin.FONT_PREFIX), [])
        self.assertEqual(self.spec['font_names']['body'], 'ArialRoundedMTBold16')       # (SHS's own text face)
        # (NEXT is baked into the dialogue's button, in HSS's bitmap Arial Black; the screens' buttons are plain)
        self.assertEqual((self.spec['tab']['align'], self.spec['pill_label']), ('start', ''))
        ui = self.spec['ui']                    # (the other screens: HSS's story menu)
        self.assertNotEqual(ui['pill'], self.spec['pill'])
        self.assertEqual((ui['panel']['title_face'], ui['panel']['text_as_title'], ui['text_shadow']), ('bold', True, False))
        self.assertEqual(ui['clock']['pivot'], list(hss_dialogue_skin.DIAL_PIVOT))
        from exp_runtime.creator.addon_skin import pictures_of
        self.assertLessEqual({resource for _, resource in pictures_of(self.spec)}, set(self.resources))

    def test_an_shs_add_ons_skin_dresses_its_episodes_on_auto(self):
        from exp_runtime.content import skin_entry
        self.assertEqual(features.game_table('shs', 'DIALOGUE_SKINS')['hss'],
                         ('shshss', 29100, (31650,), 'HSSFreshman'))
        self.assertEqual(skin_entry('shs', 'auto', 31650)[0], 'shshss')
        self.assertIsNone(skin_entry('shs', 'auto', 1))                     # SHS's own episodes: only by name
        self.assertEqual(skin_entry('shs', 'hss', 1)[0], 'shshss')
        self.assertIsNone(skin_entry('shs', 'off', 31650))

    def test_the_name_sits_at_the_box_left_and_past_a_left_ring(self):
        box, ring = Rect(60, 320, 250, 80), Rect(230, 250, 128, 128)
        name = SimpleNamespace(width=60, ink_bounds=(0, 2, 60, 14))
        k, outset = self.spec['density'], self.spec['speaker']['outset']
        left_ring = Rect(-10, 250, 128, 128)
        # (the player's ring on the left would cover the box's left end: the name sits past it; owner, 2026-12-01)
        for mode, portrait, x in ((2, ring, box.x - outset[0] + 12), (1, left_ring, left_ring.x + left_ring.width - 6),
                                  (3, None, box.x - outset[0] + 12)):
            tab, origin, scale = DialogueLayout.skin_tab(self.spec, box, portrait, mode, name)
            self.assertEqual((tab.x, scale), (x, 1), mode)
            self.assertAlmostEqual(tab.y + self.spec['tab']['base'] / k, box.y - outset[1])   # (on the box's top edge)
        long = SimpleNamespace(width=260, ink_bounds=(0, 2, 260, 14))      # (within NAME_FIT's floor)
        tab, _, scale = DialogueLayout.skin_tab(self.spec, box, ring, 2, long)
        self.assertLess(scale, 1)
        self.assertLessEqual(tab.x + tab.width, ring.x + 6 + 1e-9)          # (shrunk to keep off the ring)

    def test_the_name_face_takes_its_fill_and_white_edge(self):
        try:
            from exp_runtime import vector_text
        except ImportError as error:                    # (the player's pygame)
            self.skipTest(str(error))
        with patch.object(vector_text, 'load_font', return_value='base'), \
                patch.object(vector_text, 'vector_font', return_value='face') as made:
            self.assertEqual(vector_text.skin_font(self.library, 'HSSFreshmanBold18'), 'face')
        kwargs = made.call_args.kwargs
        self.assertEqual((kwargs['fill'], kwargs['stroke']), (hss_dialogue_skin.NAME, hss_dialogue_skin.NAME_STROKE))
        self.assertEqual(made.call_args.args[2], 18.0)


class HssAddonTests(unittest.TestCase):
    """The HSS add-on's manifest (hss_addon.py, H4e): its title look, music and skin keyed `hss`, its pack 31650 the game's."""

    def test_the_manifest_makes_pack_31650_a_game_of_its_own(self):
        import hss_addon
        data = json.dumps(hss_addon.manifest()).encode()
        parsed = features.parse(data, 'shs')
        out = features.contributions('shshss', parsed)
        self.assertEqual(out['TITLE_LOOK_PACKS'], {31650: 'hss'})
        self.assertEqual(out['TITLE_MUSIC']['hss'][:2], ('shshss', hss_addon.TITLE_MUSIC))
        self.assertEqual(out['DIALOGUE_SKINS']['hss'][0], 'shshss')

    def test_the_icon_is_keyed_as_the_title_look(self):
        import hss_addon
        from exp_runtime.addon_pack import read_icon_spec
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            icon = Path(folder) / 'res' / 'drawable-xxxhdpi'
            icon.mkdir(parents=True)
            Image.new('RGBA', (192, 192), (200, 80, 120, 255)).save(icon / 'ic_launcher.png')
            resources = hss_addon.icon(folder)
        games = read_icon_spec(resources[hss_addon.ICON_SPEC])
        self.assertEqual([(g['key'], g['icon']) for g in games], [('hss', hss_addon.ICON)])

    def test_the_music_is_each_tracks_latest_mp3(self):
        import hss_addon
        import hss_music
        original = hss_addon.ipa_track
        # (HSS's own `ipa:` tracks come from its IPA through ffmpeg: stood in for here)
        hss_addon.ipa_track = lambda ipa, name: b'ipa ' + name.encode()
        try:
            with tempfile.TemporaryDirectory() as folder:
                for name in hss_music.MUSIC_TRACKS:
                    (Path(folder) / f'{name}-v01.mp3').write_bytes(b'old ' + name.encode())
                    (Path(folder) / f'{name}-v02.mp3').write_bytes(b'new ' + name.encode())
                out = hss_addon.music(folder)
        finally:
            hss_addon.ipa_track = original
        self.assertEqual(out, {hss_music.MUSIC_BASE + k: (b'ipa ' + name[4:].encode() if name.startswith('ipa:')
                                                          else b'new ' + name.encode())
                               for k, name in enumerate(hss_music.MUSIC_TRACKS)})

    @unittest.skipUnless(HAS_NUMPY, 'tools/translate/hss_addon.campus needs numpy')
    def test_the_campus_loses_both_logos(self):
        # two copies of a made-up campus, the same outside the band, each with a red "logo" on its own side
        import hss_addon
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as folder:
            for name, box in (('0139.png', (20, 250, 300, 390)), ('0140.png', (180, 250, 470, 390))):
                image = Image.new('RGB', (480, 720), (50, 110, 200))
                ImageDraw.Draw(image).rectangle((0, 500, 479, 719), fill=(60, 160, 60))      # (the grass)
                ImageDraw.Draw(image).rectangle(box, fill=(180, 20, 30))
                image.save(Path(folder) / name)
            campus = hss_addon.campus(folder)
        pixels = [campus.getpixel((x, y)) for x in range(0, 480, 4) for y in range(215, 440, 4)]
        self.assertFalse([p for p in pixels if p[0] > 150 and p[1] < 60])                  # (no logo red left)
        self.assertEqual(campus.getpixel((240, 600)), (60, 160, 60))                         # (the rest as it was)

    def test_a_framed_panorama_keeps_its_columns_and_only_stretches_its_sky(self):
        # (Hearst's front, owner 2026-12-03: 1860 columns from 496 show its sign whole on a tall phone; the rows that leaves
        # it short come from the sky)
        import hss_addon
        from PIL import Image
        picture = Image.new('RGB', (3376, 2048), (0, 0, 200))
        picture.paste((200, 0, 0), (0, 330, 3376, 2048))            # blue sky, red below it
        picture.paste((0, 200, 0), (0, 1500, 496, 2048))            # green left of the columns kept
        out = hss_addon.framed(picture, 496, 1860, 330)
        self.assertEqual(out.size, (1688, 2048))
        sky = round((330 + 1860 / 1688 * 2048 - 2048) / 1860 * 1688)            # stretched, then scaled
        self.assertEqual(out.getpixel((800, sky - 6)), (0, 0, 200))
        self.assertEqual(out.getpixel((800, sky + 6)), (200, 0, 0))
        self.assertEqual((out.getpixel((2, 2)), out.getpixel((2, 2040))), ((0, 0, 200), (200, 0, 0)))
        # every letter of the sign fits the 922 columns a 9:20 phone shows for a left speaker
        for name, (left, width, _) in hss_addon.CHOICES_FRAMINGS.items():
            self.assertLess(left, 521)
            self.assertGreater(left + 922 * width / 1688, 1493)
            self.assertIn('ch:' + name, __import__('hss_backgrounds').ADDON_BACKGROUNDS)

    def test_each_background_comes_from_its_own_catalogue(self):
        import hss_addon
        import hss_backgrounds
        from PIL import Image
        # (made-up pictures in each source's colour; Choices' named NAME-vNN.jpg, its latest taken, a panorama's middle)
        colours = {'hd': (200, 0, 0), 'sd': (0, 200, 0), 'ch': (0, 0, 200)}
        with tempfile.TemporaryDirectory() as root:
            folders = {}
            for source in colours:
                folders[source] = Path(root) / source
                folders[source].mkdir()
            wide = None
            for picture in hss_backgrounds.ADDON_BACKGROUNDS:
                source, _, number = picture.partition(':') if ':' in picture else ('hd', '', picture)
                if source == 'ch':
                    Image.new('RGB', (80, 96), (90, 90, 90)).save(folders['ch'] / f'{number}-v01.jpg')
                    if wide is None:               # (the first a panorama: red, blue in its middle screen, red)
                        wide = Image.new('RGB', (2 * 1688, 2048), (200, 0, 0))
                        wide.paste((0, 0, 200), (844, 0, 844 + 1688, 2048))
                        wide.save(folders['ch'] / f'{number}-v02.jpg', quality=95)
                    else:
                        Image.new('RGB', (1688, 2048), colours['ch']).save(folders['ch'] / f'{number}-v02.jpg')
                else:
                    Image.new('RGB', (48, 72), colours[source]).save(folders[source] / f'{number}.png')
            out = hss_addon.backgrounds(folders['hd'], folders['sd'], folders['ch'])
        self.assertEqual(sorted(out), sorted(hss_backgrounds.addon_backgrounds()))
        for resource, picture in hss_backgrounds.addon_backgrounds().items():
            image = Image.open(io.BytesIO(out[resource]))
            source = picture.partition(':')[0] if ':' in picture else 'hd'
            r, g, b = image.convert('RGB').getpixel((image.width // 2, image.height // 2))
            self.assertEqual(max(range(3), key=lambda i: (r, g, b)[i]), ('hd', 'sd', 'ch').index(source), picture)
            if source == 'ch':
                self.assertEqual(image.size, (1688, 2048), picture)               # (the latest; a panorama's middle)
                self.assertLess(image.convert('RGB').getpixel((4, 1024))[0], 60, picture)


if __name__ == '__main__':
    unittest.main()
