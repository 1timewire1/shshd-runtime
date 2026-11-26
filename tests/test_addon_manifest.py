"""shshd-runtime: an add-on's manifest (addon_features; CUSTOM_ADDONS_PLAN.md A1): what it declares becomes entries of the
game profile's tables, while its library is the game's, without changing a built-in game."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from exp_runtime import addon_features as features
from exp_runtime.addons import provides_bytes
from exp_runtime.content import ContentError, ContentLibrary, digest, import_game, legacy_fields, pack_setting
from exp_runtime.games import GAMES
from test_addons import episode
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_vm import program

MANIFEST = {
    'version': 1, 'game': 'cod', 'pack': 31950,
    'tag': {'code': 'UST', 'badge': 'UST', 'colour': [40, 90, 160], 'category': 'User Test'},
    'primary': True, 'narration_portraits': True, 'backdrop_dim': 96, 'story_photo': True,
    'look_banks': {'spec': 26998, 'base': 30000}, 'backdrop_slices': {'spec': 26998}, 'frame_backdrop': 26999,
    'side_backdrop': {'key': 'usertest', 'name': 'User Test', 'resource': 26999},
    'title_look': {'key': 'usertest', 'name': 'User Test', 'spec': 26960},
    'title_music': {'key': 'usertest', 'name': 'User Test', 'resource': 26990},
    'skin': {'key': 'usertest', 'name': 'User Test', 'spec': 29100, 'font_prefix': 'USERTEST'},
    'rounds': {'spec': 26000, 'key_base': 31000, 'key_count': 100, 'rules': 'shadows'},
}


class Library:
    """What addon_features reads of a library: its game, its add-on list and an add-on's resource."""

    def __init__(self, resources, game='cod'):
        self.game_id = game
        self.resources = resources                      # {add-on id: {resource: bytes}}
        self.addons = [dict(addon=addon) for addon in resources]

    def addon_resource(self, addon, resource):
        return self.resources[addon].get(resource)


def manifest_bytes(**changes):
    return json.dumps(dict(MANIFEST, **changes)).encode('utf-8')


class ManifestTests(unittest.TestCase):
    def tearDown(self):
        features._active.clear()
        features._merged.clear()

    def library(self, **addons):
        self.open_library = Library(addons)         # (held, as the app holds its library: the registry's ref is weak)
        features.activate(self.open_library)
        return self.open_library

    def test_a_manifest_is_checked(self):
        self.assertEqual(features.parse(manifest_bytes(), 'cod')['pack'], 31950)
        for bad in (dict(version=2), dict(game='shs'), dict(pack=0),
                    dict(tag=dict(MANIFEST['tag'], code='usertest')), dict(backdrop_dim=300),
                    dict(skin=dict(MANIFEST['skin'], key='User Test!')),
                    dict(rounds=dict(MANIFEST['rounds'], key_base=30000)),         # (the sequel's keys)
                    dict(rounds=dict(MANIFEST['rounds'], key_base=32700)),         # (past the word's end)
                    dict(rounds=dict(MANIFEST['rounds'], rules='own'))):
            with self.subTest(bad=bad), self.assertRaises(features.ManifestError):
                features.parse(manifest_bytes(**bad), 'cod')
        with self.assertRaises(features.ManifestError):
            features.parse(b'not json')

    def test_each_declaration_becomes_its_tables_entry(self):
        out = features.contributions('ust', features.parse(manifest_bytes()))
        self.assertEqual(out['LOOK_BANKS'], {31950: ('ust', 26998, 30000)})
        self.assertEqual(out['DIALOGUE_SKINS'], {'usertest': ('ust', 29100, (31950,), 'USERTEST')})
        self.assertEqual(out['TITLE_LOOK_PACKS'], {31950: 'usertest'})
        self.assertEqual(out['STORY_OBJECT_PHOTO'], (31950,))
        self.assertEqual(out['ADDON_FEATURE_PACKS'], {('ust', ''): 31950})
        self.assertEqual(out['LEGACY_GAMES']['UST'], dict(badge='UST', color=(40, 90, 160), category='User Test'))
        self.assertEqual(out['ROUND_SOURCES'], {'ust': (31000, 100, 26000, 'shadows')})

    def test_without_manifests_the_profile_table_is_returned_itself(self):
        self.library(chc={})                                                     # an add-on without one
        self.assertIs(features.game_table('cod', 'LOOK_BANKS'), GAMES['cod'].LOOK_BANKS)
        self.assertEqual(features.game_table('cod', 'NO_SUCH_TABLE', 'fallback'), 'fallback')

    def test_the_active_librarys_manifests_join_the_tables_and_built_ins_win(self):
        clash = manifest_bytes(skin=dict(MANIFEST['skin'], key='classic'))         # Claire Hart Classic's key
        self.library(ust={features.FEATURES: manifest_bytes()}, other={features.FEATURES: clash})
        banks = features.game_table('cod', 'LOOK_BANKS')
        self.assertEqual(banks[31950][0], 'other')                                 # (the later add-on's, same pack)
        self.assertEqual(banks[31500], GAMES['cod'].LOOK_BANKS[31500])            # Classic's untouched
        skins = features.game_table('cod', 'DIALOGUE_SKINS')
        self.assertEqual(skins['classic'], GAMES['cod'].DIALOGUE_SKINS['classic'])
        self.assertEqual(skins['usertest'][0], 'ust')
        self.assertIn(31950, features.game_table('cod', 'STORY_OBJECT_PHOTO'))
        self.assertIn(31900, features.game_table('cod', 'STORY_OBJECT_PHOTO'))
        self.assertEqual(features.choice_names('cod', 'skin'), {'usertest': 'User Test', 'classic': 'User Test'})

    def test_a_broken_manifest_is_skipped_and_others_still_count(self):
        with self.assertLogs(level='WARNING'):
            self.library(broken={features.FEATURES: b'{"version": 1}'}, ust={features.FEATURES: manifest_bytes()})
            self.assertIn(31950, features.game_table('cod', 'LOOK_BANKS'))

    def test_importing_or_removing_an_add_on_takes_effect_at_once(self):
        library = self.library(chc={})
        self.assertNotIn(31950, features.game_table('cod', 'LOOK_BANKS'))
        library.resources['ust'] = {features.FEATURES: manifest_bytes()}
        library.addons = [*library.addons, dict(addon='ust')]                      # (the library replaces its list)
        self.assertIn(31950, features.game_table('cod', 'LOOK_BANKS'))
        library.addons = [dict(addon='chc')]
        self.assertNotIn(31950, features.game_table('cod', 'LOOK_BANKS'))

    def test_only_the_open_library_of_that_game_counts(self):
        library = self.library(ust={features.FEATURES: manifest_bytes()})
        self.assertNotIn(31950, features.game_table('shs', 'LOOK_BANKS', {}))      # another game
        features.deactivate(library)
        self.assertNotIn(31950, features.game_table('cod', 'LOOK_BANKS'))

    def test_an_episode_of_the_pack_takes_the_settings(self):
        library = self.library(ust={features.FEATURES: manifest_bytes()})
        episode = SimpleNamespace(library=library, record=dict(pack_id=31950), presentation={})
        self.assertEqual(pack_setting(episode, 'LOOK_BANKS'), ('ust', 26998, 30000))
        self.assertEqual(pack_setting(episode, 'TRANSLATED_BACKDROP_DIM'), 96)
        self.assertTrue(pack_setting(episode, 'STORY_OBJECT_PHOTO', False))
        made = SimpleNamespace(library=library, record=dict(pack_id=30000), presentation={'addons': ['ust', '']})
        self.assertEqual(pack_setting(made, 'LOOK_BANKS'), ('ust', 26998, 30000))   # a Creator episode, ust its primary

    def test_its_tag_files_the_episodes_in_their_own_category(self):
        self.library(ust={features.FEATURES: manifest_bytes()})
        fields = legacy_fields(['The Wedding (UST)'] * 5, 'cod')
        self.assertEqual((fields['titles'][0], fields['legacy'], fields['category']), ('The Wedding', 'UST', 'User Test'))


class ManifestChoiceTests(unittest.TestCase):
    """The settings that name a game offer the add-ons' games too (A1's settings; Story UI, decision 2)."""

    def setUp(self):
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        self.library = Library({'ust': {features.FEATURES: manifest_bytes()}})
        features.activate(self.library)

    def test_its_choices_are_kept_and_named_after_the_built_in_ones(self):
        from exp_runtime.desktop_pause_hd import CH_DIALOGUE_LABEL, current_name, offered_names
        from exp_runtime.menu import accepted_preferences, shared_preference
        self.assertEqual(CH_DIALOGUE_LABEL, 'Story UI')
        names = offered_names('ch_dialogue', 'cod')
        self.assertEqual(list(names)[-1:], ['usertest'])
        self.assertEqual(names['usertest'], 'User Test')
        self.assertEqual(offered_names('ch_dialogue', 'cod', ['auto', 'off', 'usertest']),
                         {'auto': 'Auto', 'off': 'Off', 'usertest': 'User Test'})
        self.assertEqual(offered_names('title_look', 'cod')['usertest'], 'User Test')
        self.assertEqual(offered_names('ch_backdrop', 'cod')['usertest'], 'User Test')
        self.assertEqual(current_name(offered_names('title_music', 'cod', ['default', 'auto']), 'usertest'), 'Default')
        for key in ('title_music', 'last_title_game', 'title_look', 'last_title_look', 'ch_dialogue', 'ch_backdrop'):
            self.assertTrue(shared_preference(key, 'usertest'), key)
            self.assertFalse(shared_preference(key, 'User Test!'), key)
        self.assertFalse(shared_preference('claire_round_style', 'usertest'))        # (rules, not games)
        self.assertEqual(accepted_preferences({'ch_dialogue': 'usertest', 'title_look': 7}), {'ch_dialogue': 'usertest'})

    def test_story_ui_dresses_its_episodes_on_auto_and_everything_by_name(self):
        from exp_runtime.content import skin_entry
        self.assertEqual(skin_entry('cod', 'auto', 31950)[0], 'ust')
        self.assertEqual(skin_entry('cod', 'usertest', None)[0], 'ust')               # (the menus too)
        self.assertEqual(skin_entry('cod', 'auto', 31500)[0], 'chc')              # Claire Hart's own as before
        features.deactivate(self.library)
        self.assertIsNone(skin_entry('cod', 'usertest', 1))                           # its add-on gone: Auto, none here


class AddonRoundTests(unittest.TestCase):
    """An add-on's rounds (A2): keys in its declared range, in the sequel's format, under the rule set it declares."""
    SPEC = {'rounds': {'31005': ['den', [1], 'The Den', 0]},
            'scenes': {'den': {'objects': [[f'Thing {i}', 'o', 1, 2, [0, 0]] for i in range(14)]}}}

    def setUp(self):
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)

    def library(self, rules='shadows', held=('ch2rounds',), spec=None):
        self.held = Library({'ust': {features.FEATURES: manifest_bytes(rounds=dict(MANIFEST['rounds'], rules=rules)),
                                     26000: json.dumps(spec or self.SPEC).encode()},
                             **{addon: {} for addon in held}})
        self.held.addon_json = lambda addon, resource: json.loads(self.held.addon_resource(addon, resource) or 'null')
        features.activate(self.held)
        return self.held

    def test_a_key_in_its_range_is_its_scene(self):
        from exp_runtime.claire_round_services import is_addon_key, is_shadows_key
        from exp_runtime.runtime import claire_round_source
        source = claire_round_source(SimpleNamespace(library=self.library()))
        data = source(31005)
        self.assertEqual((data.addon, data.scene, data.title, data.rules, data.story), ('ust', 'den', 'The Den', 'shadows', [1]))
        self.assertEqual(len(data.names), 14)
        self.assertIsNone(source(31006))                        # in its range, but no such round
        self.assertIsNone(source(31200))                        # nobody's range
        self.assertEqual((is_shadows_key(23145), is_shadows_key(31005), is_addon_key(31005)), (True, False, True))
        self.assertEqual(features.round_source('cod', 31099), ('ust', 26000, 'shadows'))
        self.assertIsNone(features.round_source('cod', 31100))

    def test_it_plays_under_its_rules_and_its_state_checks(self):
        from exp_runtime.claire_round_style import open_round
        from exp_runtime.randomness import Random48
        from exp_runtime.claire_rounds import ClaireRound
        from exp_runtime.runtime import claire_round_source
        from exp_runtime.shadows_rounds import ShadowsRound
        data = claire_round_source(SimpleNamespace(library=self.library()))(31005)
        game = open_round(data, Random48(1), 'once')
        self.assertIsInstance(game, ShadowsRound)
        self.assertEqual(game.source, 'ust')
        game.validate()                                         # (a saved round of an add-on's loads again)
        classic = open_round(data, Random48(1), 'once', 'classic')     # Round Style still chooses
        self.assertIsInstance(classic, ClaireRound)
        self.assertEqual(classic.source, 'ust')
        classic.validate()
        features._merged.clear()
        own = claire_round_source(SimpleNamespace(library=self.library('classic', ('chcrounds',))))(31005)
        self.assertIsInstance(open_round(own, Random48(1), 'once'), ClaireRound)

    def test_it_is_ready_with_its_screen_or_its_own_hud(self):
        from exp_runtime.runtime import addon_rounds_ready
        self.assertTrue(addon_rounds_ready(self.library()))
        features._merged.clear()
        self.assertFalse(addon_rounds_ready(self.library(held=())))                     # no ch2rounds, no HUD of its own
        features._merged.clear()
        self.assertTrue(addon_rounds_ready(self.library(held=(), spec=dict(self.SPEC, hud={'frame': 1}))))
        features._merged.clear()
        self.assertFalse(addon_rounds_ready(self.library('classic')))                  # Classic's screen: chcrounds

    def test_the_creator_asks_for_an_add_ons_rounds(self):
        from exp_runtime.claire_round_services import ADDON_ROUNDS_QUERY
        from exp_runtime.creator.compiler import MINIGAME_QUERIES, QUERY_NAMES
        self.assertEqual(MINIGAME_QUERIES['addon_round'], ADDON_ROUNDS_QUERY)
        self.assertEqual(QUERY_NAMES['addon_round'], "an add-on's rounds")


class ManifestImportTests(unittest.TestCase):
    """A made add-on in a real library: its tag files its episodes however they come in."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        self.target = self.root / 'library'
        import_game(apk, [], self.target)
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def pack(self, manifest=None):
        data = manifest_bytes(game='shs', rounds=dict(MANIFEST['rounds'])) if manifest is None else manifest
        return self.write('usertest.exp', archive({1: metadata('User Test'), 4: provides_bytes('ust', 'User Test', 1),
                                                features.FEATURES: data, 26999: b'usertest backdrop'}))

    def story(self, name='wedding.exp'):
        return self.write(name, episode('The Wedding (UST)', requires=(('ust', 1),), own={26002: name.encode()}))

    def filed(self, library, name='wedding.exp'):
        record = next(e for e in library.episodes if e['name'] == name)
        return record['titles'][0], record.get('legacy'), record.get('category')

    def test_its_episodes_are_filed_in_one_import_whatever_the_order(self):
        with ContentLibrary(self.target) as library:
            library.add_episodes([self.story(), self.pack()])
            self.assertEqual(self.filed(library), ('The Wedding', 'UST', 'User Test'))
            self.assertIn('UST', features.game_table('shs', 'LEGACY_GAMES'))
        with ContentLibrary(self.target) as reopened:                                # kept, and the tag known again
            self.assertEqual(self.filed(reopened), ('The Wedding', 'UST', 'User Test'))
            self.assertEqual(features.game_table('shs', 'LEGACY_GAMES')['UST']['badge'], 'UST')

    def test_episodes_imported_before_their_add_on_are_filed_when_it_comes(self):
        with ContentLibrary(self.target) as library:
            library.add_episodes([self.story()])
            self.assertEqual(self.filed(library), ('The Wedding (UST)', None, None))
            library.add_episodes([self.pack()])
            self.assertEqual(self.filed(library), ('The Wedding', 'UST', 'User Test'))
            library.add_episodes([self.story('later.exp')])                         # and those after it
            self.assertEqual(self.filed(library, 'later.exp'), ('The Wedding', 'UST', 'User Test'))

    def test_a_broken_manifest_is_refused_at_import_and_says_why(self):
        with ContentLibrary(self.target) as library:
            with self.assertRaisesRegex(ContentError, 'features .* not valid: game must be'):
                library.add_episodes([self.pack(manifest_bytes(game='cod'))])
            self.assertEqual(library.addons, [])


if __name__ == '__main__':
    unittest.main()
