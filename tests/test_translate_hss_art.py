"""tools/translate hss_art.py on authored parts (no High School Story art): a pose layer's matrix places its part, the
outfit's piece goes over the skin's, a face frame comes from the skin's set, and a bust is mirrored."""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))

HAS_PIL = importlib.util.find_spec('PIL') is not None


@unittest.skipUnless(HAS_PIL, 'Pillow')
class HssArtTests(unittest.TestCase):
    def rig(self, layers, atlases):
        import hss_art

        class FakeRig(hss_art.Rig):
            def __init__(self):
                self._atlases, self._symbols, self._objects = dict(atlases), {}, []

            def symbol(self, name):
                return layers

            def atlas(self, png_name):
                return self._atlases.get(png_name[:-4], {})
        return FakeRig()

    @staticmethod
    def square(colour, size=10):
        from PIL import Image
        return Image.new('RGBA', (size, size), colour)

    def test_a_layer_places_its_part_and_the_outfit_goes_over_the_skin(self):
        layers = [dict(layer_name='Customize_Front_Torso', layer_index=1, child_library_item_name_bitmap='_assets/T.png',
                       child_matrix=dict(tx=0.0, ty=10.0), matrix=dict(tx=20.0, ty=30.0)),
                  dict(layer_name='Front_Torso', layer_index=2, child_library_item_name_bitmap='_assets/T.png',
                       child_matrix=dict(tx=0.0, ty=10.0), matrix=dict(tx=20.0, ty=30.0)),
                  dict(layer_name='Shadow', layer_index=3)]
        rig = self.rig(layers, {'skin': {'T.png': self.square((255, 0, 0, 255))},
                                'outfit': {'T.png': self.square((0, 0, 255, 255))}})
        look = ('skin.png', 'face.png', 'outfit.png', 'hair.png', 'black')
        picture = rig.compose(look, size=(100, 100), origin=(10, 90))
        # top-left at symbol (20, 40) y-up -> picture (10 + 20, 90 - 40) = (30, 50); the outfit (blue) on top
        self.assertEqual(picture.getpixel((32, 52)), (0, 0, 255, 255))
        self.assertEqual(picture.getpixel((28, 48))[3], 0)
        self.assertEqual(picture.getbbox(), (30, 50, 40, 60))

    def test_the_face_comes_from_the_skins_set_and_a_bust_is_mirrored(self):
        import hss_art
        layers = [dict(layer_name='Front_Face01', layer_index=1, child_library_item_name_bitmap='_assets/Front_Face01.png',
                       child_matrix=dict(tx=-70.0, ty=300.0), matrix={})]
        rig = self.rig(layers, {'face': {'tan/Front_Face09.png': self.square((0, 200, 0, 255), 20)}})
        look = ('tan.png', 'face.png', 'outfit.png', 'hair.png', 'black')
        plain = rig.bust(look, face=9, mirror=False)
        mirrored = rig.bust(look, face=9)
        self.assertEqual(plain.size, hss_art.BUST)
        box, flipped = plain.getbbox(), mirrored.getbbox()
        self.assertIsNotNone(box)
        self.assertEqual((flipped[0], flipped[2]), (hss_art.BUST[0] - box[2], hss_art.BUST[0] - box[0]))
        self.assertIsNone(rig.bust(look, face=1).getbbox())             # (a face frame the set lacks: nothing)

    def test_the_expressions_are_the_chosen_face_frames(self):
        import hss_art
        self.assertEqual(hss_art.FACES, (1, 13, 9, 12, 14))
        self.assertEqual(hss_art.look_of(dict(skin='s.png', face='f.png', outfit='o.png', hair_style='h.png',
                                              hair_color='red')), ('s.png', 'f.png', 'o.png', 'h.png', 'red'))


if __name__ == '__main__':
    unittest.main()
