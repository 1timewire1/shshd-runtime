"""The episode screens in a Story UI skin (desktop_skin_lists): CoD's Classic teal for a dark skin, the skin's own page for
a light one (High School Story's), a skin's `list` colours over either, and SHS HD's screens taking the mixins."""
import unittest
from types import SimpleNamespace

from exp_runtime.desktop_skin_lists import StorySkinList, light, shs_classes


def ui(**colours):
    return SimpleNamespace(ui={'colours': colours}, TEXT=(60, 30, 20), GOLD=(120, 20, 30), LIT=(255, 255, 255))


class SkinListsTest(unittest.TestCase):
    def test_a_dark_skin_keeps_classics_teal_rows(self):
        style = StorySkinList().skin_style(ui(page=[9, 40, 36]))
        self.assertEqual(style['ROW_COLORS'], StorySkinList.SKIN_STYLE['ROW_COLORS'])
        self.assertEqual(style['FOCUS_TEXT_COLOR'], (255, 255, 255))

    def test_a_light_skin_lists_on_its_page_with_its_title_colour_bands(self):
        skin = ui(page=[247, 243, 226], rule=[180, 150, 100], title=[120, 20, 30], teal=[40, 150, 60])
        self.assertTrue(light(skin))
        style = StorySkinList().skin_style(skin)
        self.assertEqual(style['ROW_COLORS'][1], (247, 243, 226))
        self.assertEqual(style['SEPARATOR_COLOR'], (180, 150, 100))
        self.assertEqual(style['HEADER_COLOR'], (120, 20, 30))
        self.assertEqual(style['PLAY_COLOR'], (40, 150, 60))         # (no red of its own: the teal)
        self.assertEqual(style['TICK_COLOR'], (40, 150, 60))
        self.assertEqual(style['TEXT_COLOR'], (60, 30, 20))
        self.assertEqual(style['FOCUS_TEXT_COLOR'], (120, 20, 30))

    def test_a_light_skins_unfinished_episodes_are_its_red_and_its_ticks_its_teal(self):
        # (owner, 2026-12-06: High School Story's teal is a green, like a finished episode's)
        style = StorySkinList().skin_style(ui(page=[247, 243, 226], teal=[40, 150, 60], wrong=[200, 40, 40]))
        self.assertEqual((style['ICON_RING_COLOR'], style['PLAY_COLOR']), ((200, 40, 40), (200, 40, 40)))
        self.assertEqual(style['PAUSE_COLOR'], (160, 32, 32))
        self.assertEqual(style['TICK_COLOR'], (40, 150, 60))
        self.assertIsNone(StorySkinList().skin_style(ui(page=[9, 40, 36]))['TICK_COLOR'])

    def test_a_skins_list_colours_win(self):
        style = StorySkinList().skin_style(ui(page=[247, 243, 226], list={'HEADER_COLOR': [1, 2, 3],
                                                                           'ROW_COLORS': [[4, 5, 6], [7, 8, 9]]}))
        self.assertEqual(style['HEADER_COLOR'], (1, 2, 3))
        self.assertEqual(style['ROW_COLORS'], ((4, 5, 6), (7, 8, 9)))

    def test_shs_hds_screens_take_the_mixins(self):
        from exp_runtime.desktop_episode_list_hd import HdEpisodeList
        from exp_runtime.desktop_episode_picker import HdEpisodePicker
        picker, listing = shs_classes()
        self.assertTrue(issubclass(picker, HdEpisodePicker) and issubclass(listing, HdEpisodeList))
        self.assertTrue(issubclass(listing, StorySkinList))
        self.assertIsNone(listing.ui)


if __name__ == '__main__':
    unittest.main()
