"""shshd-runtime: Story UI's other game's own look (game_look; CROSS_GAME_SKINS_PLAN.md S3, owner 2026-12-09)."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from exp_runtime import addon_features as features
from exp_runtime import game_look
from exp_runtime.content import ContentError
from exp_runtime.games import COD_IOS, game_id
from exp_runtime.neighbour_addons import NeighbourAddons
from test_neighbour_addons import OpenLibrary, write_library


class Part:
    """A library or episode resources answering every read with its own name."""

    def __init__(self, name, game):
        self.name, self.game_id = name, game

    def read_ui_resource(self, role):
        return self.name

    def hd_asset(self, resource_id):
        return self.name

    def android_asset(self, resource_id):
        return self.name

    def read_asset(self, resource_id):
        return self.name

    def dialogue_skin(self):
        return {'box': 'speaker'}


class OtherLibrary:
    """ContentLibrary as look_library opens it: registers itself as its game's, as the real one does."""
    opened = []

    def __init__(self, directory):
        self.directory, self.game_id = Path(directory), 'cod'
        OtherLibrary.opened.append(self)
        features.activate(self)

    def close(self):
        self.closed = True


class LookTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        write_library(self.root / 'cod', COD_IOS, {})
        self.library = OpenLibrary('shs', [NeighbourAddons(self.root / 'cod')], choice='cod')
        features.activate(self.library)
        OtherLibrary.opened = []
        patcher = mock.patch('exp_runtime.content.ContentLibrary', OtherLibrary)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_shs_offers_cause_of_deaths_look_where_its_library_is(self):
        self.assertEqual(game_look.offered_looks(self.library), ['cod'])
        self.assertEqual(game_look.offered_looks(OpenLibrary('shs', [])), [])
        self.assertEqual(game_look.offered_looks(OpenLibrary('cod', [])), [])     # (S4, CoD in SHS's, is held)
        self.assertEqual(game_look.look_choice(self.library), 'cod')
        self.assertIsNone(game_look.look_choice(OpenLibrary('shs', [], choice='classic')))
        self.assertIsNone(game_look.look_choice(OpenLibrary('cod', [], choice='cod')))

    def test_the_other_library_opens_once_and_stays_out_of_the_tables(self):
        earlier = OpenLibrary('cod', [])
        features.activate(earlier)
        other = game_look.look_library(self.library)
        self.assertEqual(other.directory, self.root / 'cod')
        self.assertIs(game_look.look_library(self.library), other)
        self.assertEqual(len(OtherLibrary.opened), 1)
        self.assertIs(features._active['cod'](), earlier)       # (as registered before)
        self.assertIs(features._active['shs'](), self.library)
        features._active.pop('cod')
        lone = OpenLibrary('shs', [NeighbourAddons(self.root / 'cod')], choice='cod')
        game_look.look_library(lone)
        self.assertNotIn('cod', features._active)

    def test_an_unreadable_library_is_no_look(self):
        with mock.patch('exp_runtime.content.ContentLibrary', side_effect=ContentError('broken')):
            with self.assertLogs(level='WARNING'):
                self.assertIsNone(game_look.look_library(self.library))
        self.assertIsNone(game_look.look_library(OpenLibrary('shs', [], choice='cod')))
        self.assertIsNone(game_look.look_library(OpenLibrary('shs', [NeighbourAddons(self.root / 'cod')])))

    def test_the_look_is_no_skin_and_auto_without_its_library(self):
        from exp_runtime.content import skin_entry
        hss = ('hss', 29100, (31960,), 'HSSFresh')
        with mock.patch.object(features, 'story_ui_skins', return_value={'hss': hss}):
            self.assertIsNone(skin_entry('shs', 'cod', 31960))
            features.activate(OpenLibrary('shs', [], choice='cod'))
            self.assertEqual(skin_entry('shs', 'cod', 31960), hss)      # (Auto: the pack's own skin)
            self.assertIsNone(skin_entry('shs', 'cod', None))

    def test_interface_reads_go_to_the_other_game_and_content_stays(self):
        content = Part('shs episode', 'shs')
        content.library = Part('shs', 'shs')
        content.library.ch_dialogue = 'cod'
        content.record = {'pack_id': 1}
        look = game_look.LookResources(content, Part('cod', 'cod'))
        self.assertEqual(game_id(look), 'cod')
        self.assertEqual(look.read_ui_resource(155), 'cod')
        self.assertEqual(look.hd_asset(155), 'cod')
        self.assertEqual(look.android_asset(204), 'cod')                 # (an interface pack)
        self.assertEqual(look.android_asset(26001), 'shs episode')       # (a portrait's own art)
        self.assertEqual(look.read_asset(26001), 'shs episode')          # (backgrounds, portraits, scripts)
        self.assertEqual(look.record, {'pack_id': 1})
        self.assertIsNone(look.dialogue_skin())
        self.assertIs(look.look_content, content)
        self.assertEqual(look.library.read_asset(291), 'cod')            # (its faces: CoD's name font)
        self.assertEqual(look.library.ch_dialogue, 'cod')
        look.library.title_look = 'x'
        self.assertEqual(content.library.title_look, 'x')                # (settings stay this library's)
        with mock.patch('exp_runtime.dialogue.DialogueLayout') as layout:
            self.assertIs(look.dialogue_layout(), look.dialogue_layout())       # (its own, kept)
        layout.assert_called_once_with(look)

    def test_resources_take_the_look_only_when_chosen(self):
        content = Part('shs episode', 'shs')
        content.library = self.library
        look = game_look.look_resources(content)
        self.assertIsInstance(look, game_look.LookResources)
        self.assertIs(game_look.look_resources(content), look)
        self.library.ch_dialogue = 'auto'
        self.assertIs(game_look.look_resources(content), content)

    def test_pink_speakers_take_cause_of_deaths_one_type(self):
        content = Part('shs episode', 'shs')
        content.library = Part('shs', 'shs')
        look = game_look.LookResources(content, Part('cod', 'cod'))
        details = {'theme': 2, 'emphasis_theme': 2, 'text': 'Hi'}
        self.assertEqual(game_look.look_details(look, details), {'theme': 1, 'emphasis_theme': 1, 'text': 'Hi'})
        self.assertEqual(details['theme'], 2)
        plain = {'theme': 1, 'emphasis_theme': 1}
        self.assertIs(game_look.look_details(look, plain), plain)
        self.assertIs(game_look.look_details(content, details), details)
        self.assertEqual([game_look.look_theme(look, theme) for theme in (1, 2, 3, -1)], [1, 1, 3, -1])
        self.assertEqual(game_look.look_theme(content, 2), 2)


class StoryUiListTests(unittest.TestCase):
    def test_the_look_comes_first_past_the_divider(self):
        from exp_runtime.application import Application
        from exp_runtime.desktop_pause_hd import CHOICE_DIVIDER, offered_names
        skins = {'hss': ('hss', 29100, (31960,), 'HSSFresh'), 'classic': ('chc', 29100, (), 'CHRomic', 'cod')}

        class App:
            library = OpenLibrary('shs', [mock.Mock(game_id='cod')])
        with mock.patch.object(features, 'held_skins', return_value=['hss', 'classic']), \
                mock.patch.object(features, 'story_ui_skins', return_value=skins), \
                mock.patch.object(features, 'choice_names', return_value={'hss': 'High School Story'}), \
                mock.patch.object(features, 'neighbour_choice_names', return_value={'classic': 'Claire Hart Classic'}):
            offered = Application.ch_dialogue_choices(App())
            self.assertEqual(offered, ['off', 'hss', 'cod', 'classic'])
            names = offered_names('ch_dialogue', 'shs', offered)
            self.assertEqual(list(names), ['off', 'hss', CHOICE_DIVIDER, 'cod', 'classic'])
            self.assertEqual(names['cod'], 'Cause of Death')
            self.assertNotIn('cod', offered_names('ch_dialogue', 'cod'))


if __name__ == '__main__':
    unittest.main()
