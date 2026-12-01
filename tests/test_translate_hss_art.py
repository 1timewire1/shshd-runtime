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


class HssLookTableTests(unittest.TestCase):
    """The add-on's banks (H4e): a fixed order, the dates' companions sharing a pool, every bank inside pack 31650's span."""

    def table(self, generics=('_JOCK_', 'FIRST_CLASSMATE')):
        import hss_art
        looks = hss_art.Looks(HssLooksTests.CONFIG)
        cast = {'AUTUMN': dict(skin='s.png', face='f.png', outfit='o.png', hair_style='h.png', hair_color='red'),
                'NOBODY': dict(name='Nobody')}                     # (not dressed: no bank)
        return hss_art.LookTable(looks, cast, list(generics), lambda reference: 'female')

    def test_the_banks_keep_their_order(self):
        import hss_art
        table = self.table()
        base = hss_art.PORTRAIT_BASE
        self.assertEqual((table.bank('preset/0'), table.bank('preset/29')), (base, base + 5 * 29))
        self.assertEqual((table.bank('AUTUMN'), table.bank('_JOCK_'), table.bank('FIRST_CLASSMATE')),
                         (base + 150, base + 155, base + 160))
        self.assertIsNone(table.bank('NOBODY'))
        self.assertEqual(table.bank('date/female/0'), base + 165)
        self.assertEqual(len(table.entries), 30 + 1 + 2 + 2 * hss_art.DATE_POOL)
        # a later generic goes after the others: those before keep their banks
        self.assertEqual(self.table(('_JOCK_', 'FIRST_CLASSMATE', '_ZEBRA_')).bank('_JOCK_'), base + 155)

    def test_a_dates_companion_takes_a_pool_look_the_same_every_build(self):
        import hss_art
        table = self.table()
        key = table.date_key('_DATE1_PRIM_0005_NISHAN_5_', 'male')
        self.assertEqual(key, table.date_key('_DATE1_PRIM_0005_NISHAN_5_', 'male'))
        self.assertIsNotNone(table.bank(key))
        self.assertTrue(hss_art.DATE.fullmatch('_DATE2_SEC_EMO_2_'))
        self.assertFalse(hss_art.DATE.fullmatch('_JOCK_'))

    def test_one_direction_joins_the_cast_dressed(self):
        # (owner, 2026-11-30: no config defines them; rebuilt from the game's own parts after the promo and the wiki)
        import hss
        import hss_art
        self.assertEqual(sorted(hss_art.EXTRA_CAST), ['HARRY', 'LIAM', 'LOUIS', 'NIALL', 'ZAYN'])
        self.assertTrue(all(all(hss_art.look_of(entry)) for entry in hss_art.EXTRA_CAST.values()))
        self.assertEqual(hss_art.look_of(hss_art.EXTRA_CAST['HARRY'])[1:4],
                         ('male_face_styles.png', 'male_outfit_cybersmile_01.png', 'male_hair_styles.png'))
        game = hss.Game(Path('.'), dict(game_maker_character_list=[dict(reference_name='AUTUMN', name='Autumn')]))
        self.assertEqual(list(game.cast())[:2], ['AUTUMN', 'HARRY'])          # (after the config's own)

    def test_the_banks_fit_pack_31650s_spans(self):
        import hss_art
        from exp_runtime.addon_features import FEATURES
        self.assertLessEqual(hss_art.PORTRAIT_END, FEATURES)            # (no bank reaches the add-on's manifest)
        from exp_runtime.shs.profile import TRANSLATED_PORTRAIT_ART
        self.assertEqual(TRANSLATED_PORTRAIT_ART[31650],
                         tuple((first, end, hss_art.HIRES_OFFSET) for first, end in hss_art.PORTRAIT_SPANS))
        # (past the first range's 189 banks, the second's; past both, too many)
        self.assertEqual((hss_art.bank_number(188), hss_art.bank_number(189), hss_art.bank_number(190)),
                         (26940, 30000, 30005))
        self.assertLess(hss_art.PORTRAIT_SPANS[1][1] + hss_art.HIRES_OFFSET, 32768)
        self.table([f'_TYPE{n}_' for n in range(200)])
        with self.assertRaises(ValueError):
            self.table([f'_TYPE{n}_' for n in range(400)])

    def test_a_typed_pick_takes_a_look_of_its_own_gender(self):
        import hss_art
        looks = hss_art.Looks(HssLooksTests.CONFIG)
        genders = {'_JOCK_': 'female', '_NERD_': 'male'}
        table = hss_art.LookTable(looks, {}, ['_JOCK_', '_NERD_'], genders.get,
                                  ['JOCK/male/0', 'JOCK/female/0', 'NERD/female/0'])
        # (the clique classmate's own look where it's the pick's gender, then the pick looks)
        self.assertEqual(table.pick_options('JOCK', 'female'), ['_JOCK_', 'pick/JOCK/female/0'])
        self.assertEqual(table.pick_options('JOCK', 'male'), ['pick/JOCK/male/0'])
        self.assertEqual(table.pick_options('NERD', 'female'), ['pick/NERD/female/0'])
        self.assertEqual(table.pick_options('EMO', 'male'), [])
        self.assertIsNotNone(table.bank('pick/NERD/female/0'))

    def test_the_store_keys_add_the_pick_looks_the_picks_need(self):
        import hss
        import hss_art
        keys = hss.StoreKeys(dict(generics=['_JOCK_']))
        own = hss.generic_gender('_JOCK_')
        other = 'male' if own == 'female' else 'female'
        many = [(f'q{n}', 'JOCK', own) for n in range(hss_art.PICK_VARIETY_AT)] + [('q0', 'JOCK', other),
                                                                                   ('q0', 'EMO', 'male')]
        self.assertEqual(keys.add_pick_looks(many), 4)
        # (Jock, picked often: two looks a gender, its classmate's one of its own gender's; Emo: one)
        jock = {own: [f'JOCK/{own}/0'], other: [f'JOCK/{other}/0', f'JOCK/{other}/1']}
        self.assertEqual(keys.pick_looks, ['EMO/male/0'] + jock['female'] + jock['male'])    # (sorted: clique, gender)
        self.assertEqual(keys.add_pick_looks(many), 0)                   # (kept: nothing new)
        # (a quest picking three Emo guys: as many looks, the new ones after the others)
        self.assertEqual(keys.add_pick_looks(many + [('q9', 'EMO', 'male')] * 3), 2)
        self.assertEqual(keys.pick_looks[-2:], ['EMO/male/1', 'EMO/male/2'])

    def test_a_cliques_pick_looks_mix_their_skin_tones(self):
        import hss_art
        looks = hss_art.Looks(dict(character=dict(male_customization_config=dict(
            skins=['male_skin_a.png', 'male_skin_b.png', 'male_skin_c.png'], faces=['male_face_x.png'],
            hair_styles=['male_hair_y.png']))))
        table = hss_art.LookTable(looks, {}, [], lambda _: 'male', [f'JOCK/male/{n}' for n in range(3)])
        skins = [look[0] for key, _, look in table.entries if key.startswith('pick/')]
        self.assertEqual(sorted(skins), ['male_skin_a.png', 'male_skin_b.png', 'male_skin_c.png'])


class HssLooksTests(unittest.TestCase):
    """The presets and a generic classmate's look, from a made-up customisation config."""
    CONFIG = dict(character=dict(
        female_customization_config=dict(skins=['female_skin_a.png'], faces=['female_face_lea.png', 'female_face_b.png'],
                                         hair_styles=['female_hair_bald.png', 'female_hair_costume_wolf.png',
                                                      'female_hair_long.png', 'female_hair_dipdye.png']),
        male_customization_config=dict(skins=[], faces=[], hair_styles=[]),
        type_configs=dict(types=[dict(type='JOCK', female_config=dict(outfit='female_outfit_jock.png')),
                                 dict(type='NERD', female_config=dict(outfit='female_outfit_nerd.png'))])))

    def test_thirty_presets_each_row_all_different(self):
        import hss_art
        self.assertEqual(sorted(hss_art.PRESETS), sorted((g, t) for g in hss_art.GENDERS for t in hss_art.PLAYER_TYPES))
        for (gender, _), row in hss_art.PRESETS.items():
            self.assertEqual(len(row), 5)
            for part in range(3):                       # (skin, face, hair: never twice in a row; a guys' colour may be)
                self.assertEqual(len({look[part] for look in row}), 5)
            self.assertFalse(gender == 'male' and any(look[3] == 'pink' for look in row))
        for gender in hss_art.GENDERS:                  # (no hair style twice in a gender's fifteen)
            hairs = [look[2] for (g, _), row in hss_art.PRESETS.items() if g == gender for look in row]
            self.assertEqual(len(set(hairs)), 15)
        looks = hss_art.Looks(self.CONFIG)
        self.assertEqual(hss_art.preset_index('female', 'NERD', 2), 7)
        self.assertEqual(looks.preset(7), ('female_skin_darktan.png', 'female_face_asian_blue.png', 'female_outfit_nerd.png',
                                           'female_hair_pinkstreaks.png', 'black'))
        self.assertEqual(hss_art.preset_index('male', 'PREP', 4), 29)

    def test_a_generic_classmate_leaves_the_oddities_out(self):
        import hss_art
        looks = hss_art.Looks(self.CONFIG)
        for reference in ('_JOCK_', '_PROM_', 'FIRST_CLASSMATE'):
            skin, face, outfit, hair, colour = looks.generic(reference, 'female', reference.strip('_'))
            self.assertEqual((face, hair), ('female_face_b.png', 'female_hair_long.png'))
            self.assertIn(colour, hss_art.NATURAL)
        self.assertEqual(looks.generic('_PROM_', 'female', 'PROM')[2], 'female_outfit_jock.png')     # (no outfit: Jock's)
        self.assertIsNone(looks.generic('_JOCK_', 'male', 'JOCK'))         # (nothing to wear: no look)


if __name__ == '__main__':
    unittest.main()
