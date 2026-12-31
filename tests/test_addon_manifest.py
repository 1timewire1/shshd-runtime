"""shshd-runtime: an add-on's manifest (addon_features; CUSTOM_ADDONS_PLAN.md A1): what it declares becomes entries of the
game profile's tables, while its library is the game's, without changing a built-in game."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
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
                    dict(title_music=dict(MANIFEST['title_music'], key='cod')),       # (a built-in choice: reserved)
                    dict(side_backdrop=dict(MANIFEST['side_backdrop'], key='hd')),
                    dict(rounds=dict(MANIFEST['rounds'], key_base=30000)),         # (the sequel's keys)
                    dict(rounds=dict(MANIFEST['rounds'], key_base=32700)),         # (past the word's end)
                    dict(rounds=dict(MANIFEST['rounds'], rules='own'))):
            with self.subTest(bad=bad), self.assertRaises(features.ManifestError):
                features.parse(manifest_bytes(**bad), 'cod')
        with self.assertRaises(features.ManifestError):
            features.parse(b'not json')

    def test_a_manifest_sets_nothing_for_packs_that_are_not_its_own(self):
        # Audit IMP-13: `pack` could name the game's own pack, or another maker's.
        marks = {key: [{'options': ['A'], 'marks': {'0': 'right'}}] for key in ('1', '31950:2', '7:3', '9:4')}
        library = Library({'ust': {features.FEATURES: manifest_bytes(choice_marks=marks)}})
        library.episodes = [dict(pack_id=31950, id='own'), dict(pack_id=7, id='game'), dict(pack_id=7, id='game2')]
        library.episode_requires = lambda record: (('ust', 1),) if record['id'] == 'own' else ()
        with self.assertLogs(level='WARNING'):
            (_, found), = features.manifests(library)
        self.assertEqual(list(found['choice_marks']), ['1', '31950:2', '9:4'])      # (pack 9: no episodes here)
        library.episodes = [dict(pack_id=31950, id='theirs')]                       # (another list: read again)
        with self.assertLogs(level='WARNING'):
            self.assertEqual(features.manifests(library), [])
        library.addons = [dict(addon='ust', supersedes={'old': 1})]
        library.episode_requires = lambda record: (('old', 1),)
        self.assertEqual(len(features.manifests(library)), 1)                       # (what it stands in for)

    def test_each_declaration_becomes_its_tables_entry(self):
        out = features.contributions('ust', features.parse(manifest_bytes()))
        self.assertEqual(out['LOOK_BANKS'], {31950: ('ust', 26998, 30000)})
        self.assertEqual(out['DIALOGUE_SKINS'], {'usertest': ('ust', 29100, (31950,), 'USERTEST')})
        self.assertEqual(out['TITLE_LOOK_PACKS'], {31950: 'usertest'})
        self.assertEqual(out['STORY_OBJECT_PHOTO'], (31950,))
        self.assertEqual(out['ADDON_FEATURE_PACKS'], {('ust', ''): 31950})
        self.assertEqual(out['LEGACY_GAMES']['UST'], dict(badge='UST', color=(40, 90, 160), category='User Test'))
        self.assertEqual(out['ROUND_SOURCES'], {'ust': (31000, 100, 26000, 'shadows')})

    def test_upright_slices_fill_and_pan_with_no_43_layout(self):
        # (High School Story's Choices pictures, owner 2026-12-01: Claire Hart's filling and panning, not its 4:3 Layout)
        from exp_runtime.game_chooser import addon_rows, wide_scene_packs
        hss = dict(MANIFEST, game='shs', pack=31650, backdrop_slices={'spec': 26998, 'upright': True},
                   title_look={'key': 'hss', 'name': 'High School Story', 'spec': 26960})
        for key in ('tag', 'primary', 'look_banks', 'side_backdrop', 'title_music', 'skin', 'rounds'):
            hss.pop(key)
        out = features.contributions('shshss', features.parse(json.dumps(hss).encode(), 'shs'))
        self.assertEqual((out['BACKDROP_SLICES'], out['UPRIGHT_SLICES']), ({31650: ('shshss', 26998)}, (31650,)))
        self.assertNotIn('UPRIGHT_SLICES', features.contributions('ust', features.parse(manifest_bytes())))
        with self.assertRaises(features.ManifestError):
            features.parse(json.dumps(dict(hss, backdrop_slices={'spec': 26998, 'upright': 'yes'})).encode(), 'shs')
        self.library(ust={features.FEATURES: manifest_bytes()})
        self.assertIn(31950, wide_scene_packs('cod'))                       # (a 4:3 pack's: 4:3 Layout)
        for upright, wide in ((True, False), (False, True)):
            with self.subTest(upright=upright):
                manifest = dict(hss, backdrop_slices={'spec': 26998, 'upright': upright})
                self.open_library = Library({'shshss': {features.FEATURES: json.dumps(manifest).encode()}}, game='shs')
                features.activate(self.open_library)
                self.assertIn(31650, features.game_table('shs', 'BACKDROP_SLICES'))       # (its scenes sliced)
                self.assertEqual(31650 in wide_scene_packs('shs'), wide)
                self.assertEqual('ch_43' in addon_rows('shs', 'hss'), wide)                # (no 4:3 Layout row)
                episode = SimpleNamespace(library=self.open_library, record=dict(pack_id=31650), presentation={})
                self.assertEqual(bool(pack_setting(episode, 'UPRIGHT_SLICES', False)), upright)

    def test_without_manifests_the_profile_table_is_returned_itself(self):
        self.library(chc={})                                                     # an add-on without one
        self.assertIs(features.game_table('cod', 'UI_SHIFTS'), GAMES['cod'].UI_SHIFTS)     # (a table no manifest names)
        self.assertEqual(features.game_table('cod', 'NO_SUCH_TABLE', 'fallback'), 'fallback')

    def test_claire_harts_built_in_manifests_are_valid_and_always_take_part(self):
        # V120_PLAN.md C1 (owner, 2026-11-28): Claire Hart's games are declared as manifests in cod/profile.py, part of the
        # tables whatever library is open, as their rows were; their panels keep their own way (no frame fill).
        for addon, manifest in GAMES['cod'].ADDON_MANIFESTS.items():
            with self.subTest(addon=addon):
                self.assertEqual(features.parse(json.dumps(manifest).encode(), 'cod'), manifest)
        self.assertEqual(features.game_table('cod', 'LOOK_BANKS')[31500], ('chc', 26998, 30000))
        # (both games' rounds ask Use Translated Mini-Games; the sequel's switch was missing: V120_PLAN.md H2)
        self.assertEqual(features.game_table('cod', 'TRANSLATED_MINIGAMES'), {31500: None, 31900: None})
        from exp_runtime.games import has_translated_minigames             # (what the switches ask: games.py)
        self.assertTrue(has_translated_minigames(GAMES['cod'], {'pack_id': 31500}))
        self.assertFalse(has_translated_minigames(GAMES['cod'], {'pack_id': 30000}))
        self.assertEqual(features.game_table('cod', 'LEGACY_GAMES')['CH2']['category'], 'Claire Hart: Secret in the Shadows')
        self.assertNotIn(31500, features.game_table('cod', 'FRAME_BACKDROP_FILLS', ()))
        self.assertNotIn(31900, features.game_table('cod', 'FRAME_BACKDROP_FILLS', ()))

    def test_an_add_ons_own_manifest_replaces_its_built_in_one(self):
        own = dict(GAMES['cod'].ADDON_MANIFESTS['chc'], backdrop_dim=80)          # a later chc revision, say
        self.library(chc={features.FEATURES: json.dumps(own).encode()})
        self.assertEqual(features.game_table('cod', 'TRANSLATED_BACKDROP_DIM'), {31500: 80, 31900: 102})

    def test_the_active_librarys_manifests_join_the_tables_and_built_ins_win(self):
        clash = manifest_bytes(skin=dict(MANIFEST['skin'], key='classic'))         # Claire Hart Classic's key
        self.library(ust={features.FEATURES: manifest_bytes()}, other={features.FEATURES: clash})
        banks = features.game_table('cod', 'LOOK_BANKS')
        self.assertEqual(banks[31950][0], 'other')                                 # (the later add-on's, same pack)
        self.assertEqual(banks[31500], ('chc', 26998, 30000))                     # Classic's untouched
        skins = features.game_table('cod', 'DIALOGUE_SKINS')
        self.assertEqual(skins['classic'], ('chc', 29100, (31500,), 'CHRomic'))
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
        from exp_runtime.game_look import LOOKS
        self.assertEqual([value for value in names if value not in LOOKS['cod']][-1:], ['usertest'])   # (S4's look aside)
        self.assertEqual(names['usertest'], 'User Test')
        self.assertEqual(offered_names('ch_dialogue', 'cod', ['off', 'usertest']), {'off': 'Off', 'usertest': 'User Test'})
        self.assertEqual(offered_names('title_look', 'cod')['usertest'], 'User Test')
        self.assertEqual(offered_names('backdrop', 'cod')['usertest'], 'User Test')
        self.assertEqual(current_name(offered_names('title_music', 'cod', ['cod']), 'usertest'), 'Cause of Death')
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

    def test_its_skins_fonts_are_its_own_faces(self):
        """A manifest skin's `font_prefix` names its faces as Classic's CHRomic does (`font_names`: USERTEST16...), and
        they come from its spec's `fonts`."""
        from unittest.mock import patch as patched
        from exp_runtime import vector_text
        self.library.kind = 'apk'
        self.assertEqual(vector_text.skin_prefix(self.library, 'USERTESTBold18'), 'USERTEST')
        self.assertEqual(vector_text.skin_prefix(self.library, 'USERTESTItalic15.5'), 'USERTEST')
        self.assertEqual(vector_text.skin_prefix(self.library, 'CHRomicBold16'), 'CHRomic')
        for other in ('USERTEST', 'USERTESTIC16', 'PajamaHip26', 'ArialRoundedMTBold16'):
            self.assertIsNone(vector_text.skin_prefix(self.library, other), other)
        with patched.object(vector_text, 'skin_font', return_value='face') as face:
            self.assertEqual(vector_text.load_font(self.library, 'USERTEST16'), 'face')
            face.assert_called_once_with(self.library, 'USERTEST16')
        features.deactivate(self.library)
        self.assertIsNone(vector_text.skin_prefix(self.library, 'USERTEST16'))         # (its add-on gone)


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
        self.assertFalse(addon_rounds_ready(self.library(held=(), spec=dict(self.SPEC, hud={'frame': 1}))))  # (no fonts)
        features._merged.clear()
        self.assertTrue(addon_rounds_ready(self.library(held=(), spec=dict(self.SPEC, hud={'frame': 1}, fonts={'a': 2}))))
        features._merged.clear()
        self.assertFalse(addon_rounds_ready(self.library('classic')))                  # Classic's screen: chcrounds

    def test_the_creator_asks_for_an_add_ons_rounds(self):
        from exp_runtime.claire_round_services import ADDON_ROUNDS_QUERY
        from exp_runtime.creator.compiler import MINIGAME_QUERIES, QUERY_NAMES
        self.assertEqual(MINIGAME_QUERIES['addon_round'], ADDON_ROUNDS_QUERY)
        self.assertEqual(QUERY_NAMES['addon_round'], "an add-on's rounds")

    def test_a_cod_story_plays_an_add_ons_round_behind_its_query(self):
        """(B1's converter, 2026-11-26: the CoD check knew only Claire Hart's two queries)"""
        from exp_runtime.creator import Node, Project, compile_project
        nodes = [Node('a', 'minigames_available', next='b', params={'result': 'real', 'for': 'addon_round'}),
                 Node('b', 'branch', next='c', otherwise='d', params={'expression': '(real == 1)'}),
                 Node('c', 'claire_round', next='d', params={'round': 31005, 'result': 'score'}),
                 Node('d', 'end')]
        self.assertTrue(compile_project(Project(title='Made', game='cod', nodes=nodes, start='a')))
        nodes[0].params['for'] = 'claire_round'                   # (a round asks its own range's question)
        with self.assertRaisesRegex(Exception, "an add-on's rounds"):
            compile_project(Project(title='Made', game='cod', nodes=nodes, start='a'))


class RoundOptionsTests(unittest.TestCase):
    """An add-on's generic options under the sequel's rules (A2: list_size, scoring false, counted objects, list pictures),
    on test_shadows_round_renderer's made-up scene: 10 ordinary objects, the Gold Key, 2 close-up ones, parts 13 and 14 of 15."""

    def opened(self, **options):
        from exp_runtime import shadows_rounds as sr
        from exp_runtime.randomness import Random48
        from test_shadows_round_renderer import KINDS
        return sr.ShadowsRound.opened('Bedroom', [f'Thing {i}' for i in range(len(KINDS))], KINDS, {15: [13, 14]}, [15],
                                      Random48(1), source='ust', **options)

    def test_a_longer_list_and_no_score(self):
        from exp_runtime import shadows_rounds as sr
        game = self.opened(list_size=9, scoring=False)
        self.assertEqual(len(game.slots), 9)
        game.validate()
        listed = next(o for o in game.slots if game.kinds[o] == sr.ORDINARY)
        self.assertEqual(game.tap([listed]), listed)
        self.assertEqual((game.find_points, game.multiplier, game.combo_running), (0, 1, False))
        self.assertFalse(game.can_use(sr.TIME_WARP))
        s = game.summary()
        self.assertEqual((s['total'], s['half_stars'], s['scoring']), (0, 0, False))
        self.assertEqual(self.opened().summary()['scoring'], True)               # (the sequel's own: as before)

    def test_a_round_may_ask_for_just_its_list(self):
        """User Test's (rules.to_find 9): nine finds, all listed at once, rather than the sequel's twelve and their extras."""
        game = self.opened(list_size=9, to_find=9)
        self.assertEqual((len(game.picked), game.sol_size, len(game.slots)), (9, 9, 9))
        game.validate()
        self.assertEqual(len(self.opened(list_size=9).picked), 12)               # (the sequel's own: as before)

    def test_a_counted_objects_parts_are_found_in_any_order_and_stay_found(self):
        from exp_runtime import shadows_rounds as sr
        game = self.opened(counted=[15])
        self.assertIn(15, game.slots)                                            # (a story object: listed first)
        self.assertEqual(game.left_of(15), 2)
        self.assertEqual(game.tap([14]), sr.PART)
        self.assertEqual((game.left_of(15), game.collecting), (1, []))            # (no back-to-back collecting)
        listed = next(o for o in game.slots if game.kinds[o] == sr.ORDINARY)
        self.assertEqual(game.tap([listed]), listed)                             # another find between...
        self.assertIsNone(game.tap([14]))                                        # ...keeps it found
        self.assertEqual(game.tap([13]), 15)
        self.assertIn(15, game.found)
        self.assertIsNone(self.opened().left_of(15))                             # (a sequel multi-part object: no count)

    def test_its_options_survive_a_save(self):
        from dataclasses import asdict
        from exp_runtime import shadows_rounds as sr
        game = self.opened(list_size=8, scoring=False, counted=[15])
        game.tap([13])
        saved = json.loads(json.dumps(asdict(game)))
        again = sr.ShadowsRound(**saved)
        again.validate()
        self.assertEqual((again.list_size, again.scoring, again.gathered), (8, False, {15: [13]}))
        saved['gathered'] = {'15': [99]}
        with self.assertRaises(ValueError):
            sr.ShadowsRound(**saved).validate()

    def test_the_spec_gives_them_to_its_rounds(self):
        from exp_runtime.runtime import claire_round_source
        features.activate(lib := Library({'ust': {features.FEATURES: manifest_bytes(), 26000: json.dumps(dict(
            AddonRoundTests.SPEC, rules=dict(list_size=9, scoring=False),
            scenes={'den': dict(AddonRoundTests.SPEC['scenes']['den'], counted=[3])})).encode()}, 'ch2rounds': {}}))
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        data = claire_round_source(SimpleNamespace(library=lib))(31005)
        self.assertEqual(data.options, dict(list_size=9, scoring=False, counted=[3]))
        # (a scene's own list_size and to_find win: User Test's silhouette rounds list 6 at a time)
        features.activate(lib := Library({'ust': {features.FEATURES: manifest_bytes(), 26000: json.dumps(dict(
            AddonRoundTests.SPEC, rules=dict(list_size=9, to_find=9, scoring=False),
            scenes={'den': dict(AddonRoundTests.SPEC['scenes']['den'], list_size=6, to_find=2)})).encode()}, 'ch2rounds': {}}))
        data = claire_round_source(SimpleNamespace(library=lib))(31005)
        self.assertEqual(data.options, dict(list_size=6, scoring=False, counted=[], to_find=2))

    def test_the_screen_draws_them(self):
        import pygame
        from exp_runtime import shadows_rounds as sr
        from exp_runtime.desktop_shadows_round import ShadowsRoundRenderer
        from test_shadows_round_renderer import an_addon, png
        pygame.init()
        pygame.display.set_mode((1, 1))
        resources, spec, _ = an_addon()
        resources[28990] = png((30, 60), (0, 0, 0, 255))                          # a silhouette
        own = json.loads(json.dumps(spec, default=dict))
        own['scenes']['Bedroom']['list_pictures'] = {'0': 28990}
        own.pop('hud')                                                           # (its HUD: ch2rounds')
        library = SimpleNamespace(addon_resource=lambda addon, resource: resources.get(resource))
        r = ShadowsRoundRenderer(SimpleNamespace(library=library))
        r._specs['ch2rounds'], r._specs['ust'] = spec, own
        game = self.opened(list_size=9, scoring=False, counted=[15])
        r.draw_game(game, 16)
        self.assertEqual(len({r.label_point(slot)[1] for slot in range(9)}), 3)  # three rows
        self.assertEqual(r.hud_entry('cmp_backing_Top')[0], 'ch2rounds')
        if 0 in game.slots:
            self.assertIsNotNone(r.list_picture(game, 0))
        game.tap([13])
        r.draw_game(game, 16)
        self.assertTrue(r._part_flights)                                          # the part flies to "Thing 15"
        while not game.over:
            open_ = [o for o in game.slots if o != sr.NO_OBJECT and o not in game.found]
            if not open_:
                game.tick(5000)
                continue
            target = open_[0]
            game.pip_open = game.kinds[target] == sr.CLOSE_UP
            game.tap(list(game.parts.get(target, [target])[:1]) if target in game.counted else [target])
            if target in game.counted and target not in game.found:
                game.tap([p for p in game.parts[target] if p not in game.gathered.get(target, ())][:1])
            game.tick(5000)
        r.draw_game(game, 5000)
        r.draw_game(game, 5000)                                                   # (the plain summary: no stars or total)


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
            with self.assertRaisesRegex(ContentError, 'is an add-on for Cause of Death. Open Cause of Death and'):
                library.add_episodes([self.pack(manifest_bytes(game='cod'))])
            with self.assertRaisesRegex(ContentError, 'features .* not valid: game must be'):
                library.add_episodes([self.pack(manifest_bytes(game='chess'))])
            self.assertEqual(library.addons, [])


if __name__ == '__main__':
    unittest.main()
