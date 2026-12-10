"""shshd-runtime: another game's library's add-ons, read only (neighbour_addons; CROSS_GAME_SKINS_PLAN.md S1)."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from exp_runtime import addon_features as features
from exp_runtime.games import COD_IOS, SHS_ANDROID
from exp_runtime.neighbour_addons import NeighbourAddons
from test_addon_manifest import manifest_bytes
from test_content import archive, metadata


def write_library(root, profile, addons):
    """A library folder holding only what the reader reads: library.json's add-on list and the add-ons' files."""
    records = []
    (root / 'content').mkdir(parents=True)
    for addon_id, resources in addons.items():
        data = archive({1: metadata(addon_id), **resources})
        sha = hashlib.sha256(data).hexdigest()
        (root / 'content' / f'{sha}.exp').write_bytes(data)
        records.append(dict(id=sha, sha256=sha, file=f'content/{sha}.exp', name=f'{addon_id}.exp', title=addon_id,
                            addon=addon_id, revision=1))
    (root / 'library.json').write_text(json.dumps(dict(profile=profile, addons=records)), encoding='utf-8')


def snapshot(root):
    return {path: path.stat().st_mtime_ns for path in root.rglob('*')}


class NeighbourAddonsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)

    def test_it_reads_the_other_librarys_add_ons_and_writes_nothing(self):
        write_library(self.root / 'shs', SHS_ANDROID, {'hss': {29100: b'{"version": 1}', 29101: b'ring'}})
        before = snapshot(self.root)
        reader = NeighbourAddons(self.root / 'shs')
        self.assertEqual(reader.game_id, 'shs')
        self.assertEqual([a['addon'] for a in reader.addons], ['hss'])
        self.assertTrue(reader.addon_has('hss', 29101))
        self.assertFalse(reader.addon_has('hss', 29102))
        self.assertFalse(reader.addon_has('chc', 29101))
        self.assertEqual(reader.addon_resource('hss', 29101), b'ring')
        self.assertIsNone(reader.addon_resource('hss', 29102))
        self.assertEqual(reader.addon_json('hss', 29100), {'version': 1})
        self.assertIs(reader.addon_json('hss', 29100), reader.addon_json('hss', 29100))
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(features._active, {})            # (its game's tables are left as they were)

    def test_its_manifests_are_read_as_its_own_games(self):
        write_library(self.root / 'shs', SHS_ANDROID, {
            'hssx': {features.FEATURES: manifest_bytes(game='shs')},
            'codx': {features.FEATURES: manifest_bytes()}})         # (a CoD manifest in SHS's library: not used)
        reader = NeighbourAddons(self.root / 'shs')
        self.assertEqual([addon for addon, _ in features.manifests(reader)], ['hssx'])

    def test_a_missing_or_broken_library_has_no_add_ons(self):
        with self.assertNoLogs(level='WARNING'):
            self.assertIsNone(NeighbourAddons(self.root / 'none').game_id)
            self.assertEqual(NeighbourAddons(self.root / 'none').addons, [])
            self.assertIsNone(NeighbourAddons(self.root / 'none').addon_resource('hss', 1))
        (self.root / 'bad').mkdir()
        (self.root / 'bad' / 'library.json').write_text('{not json', encoding='utf-8')
        with self.assertLogs(level='WARNING'):
            self.assertEqual(NeighbourAddons(self.root / 'bad').addons, [])

    def test_malformed_records_and_a_missing_file_are_left_out(self):
        write_library(self.root / 'cod', COD_IOS, {'chc': {29101: b'ring'}})
        manifest = json.loads((self.root / 'cod' / 'library.json').read_text(encoding='utf-8'))
        good = manifest['addons'][0]
        manifest['addons'] += [dict(good, addon='Bad Id'), dict(good, addon='gone', sha256='0' * 64, id='0' * 64,
                                                             file=f"content/{'0' * 64}.exp"),
                               dict(good, addon='path', file='../library.json'), 'junk']
        (self.root / 'cod' / 'library.json').write_text(json.dumps(manifest), encoding='utf-8')
        reader = NeighbourAddons(self.root / 'cod')
        self.assertEqual([a['addon'] for a in reader.addons], ['chc', 'gone'])
        self.assertIsNone(reader.addon_resource('gone', 29101))       # (listed, but its file isn't there)
        self.assertFalse(reader.addon_has('gone', 29101))
        self.assertIsNone(reader.addon_json('gone', 29101))


class OpenLibrary:
    """The open library as Story UI asks it: its game, its add-ons (none here), its readers and its Story UI choice."""

    def __init__(self, game, neighbours, choice='auto'):
        self.game_id, self.neighbours, self.ch_dialogue, self.addons = game, tuple(neighbours), choice, []

    def addon_has(self, addon, resource):
        return False

    def addon_json(self, addon, resource):
        return None


class CrossGameSkinTests(unittest.TestCase):
    """CROSS_GAME_SKINS_PLAN.md S2 (owner, 2026-12-09): Story UI offers the other game's library's skins too."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)
        spec = json.dumps({'version': 1, 'name_colour': [255, 255, 255]}).encode()
        write_library(self.root / 'shs', SHS_ANDROID, {'hss': {
            features.FEATURES: manifest_bytes(game='shs', pack=31960,
                                              skin={'key': 'hss', 'name': 'High School Story', 'spec': 29100,
                                                    'font_prefix': 'HSSFresh'}),
            29100: spec}})
        self.library = OpenLibrary('cod', [NeighbourAddons(self.root / 'shs')])
        features.activate(self.library)

    def test_the_other_games_skins_come_after_this_games_and_never_on_auto(self):
        from exp_runtime.content import skin_entry
        skins = features.story_ui_skins('cod')
        self.assertEqual(list(skins)[:2], ['classic', 'shadows'])               # (CoD's own built-in ones first)
        self.assertEqual(skins['hss'], ('hss', 29100, (), 'HSSFresh', 'shs'))
        self.assertIs(features.story_ui_skins('cod'), skins)                    # (kept: vector_text keys on it)
        self.assertIsNone(skin_entry('cod', 'auto', 31960))                     # (Auto: only by name)
        self.assertEqual(skin_entry('cod', 'hss', None)[4], 'shs')
        self.assertEqual(features.held_skins(self.library), ['hss'])            # (Claire Hart's add-ons aren't here)

    def test_its_art_is_read_from_the_other_library(self):
        from exp_runtime.content import ContentLibrary
        self.assertIs(features.skin_source(self.library, None), self.library)
        self.assertIs(features.skin_source(self.library, 'cod'), self.library)
        self.assertIs(features.skin_source(self.library, 'shs'), self.library.neighbours[0])
        self.library.ch_dialogue = 'hss'
        skin = ContentLibrary.menu_skin(self.library)
        self.assertEqual((skin['addon'], skin['game'], skin['name_colour']), ('hss', 'shs', [255, 255, 255]))

    def test_story_ui_names_them_past_a_divider(self):
        from exp_runtime.desktop_pause_hd import CHOICE_DIVIDER, HdPauseMenu, offered_names
        names = offered_names('ch_dialogue', 'cod', ['off', 'classic', 'hss'])
        self.assertEqual(list(names), ['off', 'classic', CHOICE_DIVIDER, 'hss'])
        self.assertEqual(names['hss'], 'High School Story')
        self.assertNotIn(CHOICE_DIVIDER, offered_names('ch_dialogue', 'cod', ['off', 'classic']))
        rows = HdPauseMenu.option_rows(HdPauseMenu.__new__(HdPauseMenu), 'choice:ch_dialogue',
                                       {'ch_dialogue': 'Off', 'ch_dialogue_names': names}, {})
        self.assertEqual([kind for kind, _, _ in rows], ['pick', 'pick', 'divider', 'pick'])

    def test_without_the_other_library_nothing_changes(self):
        lone = OpenLibrary('cod', [])
        features.activate(lone)
        self.assertNotIn('hss', features.story_ui_skins('cod'))
        self.assertEqual(features.held_skins(lone), [])


class ApplicationNeighboursTests(unittest.TestCase):
    def test_the_open_library_gets_every_other_games_library(self):
        from exp_runtime.application import Application

        class App:
            library_path = staticmethod(lambda key: Path('/libraries') / key)
            games_with_libraries = staticmethod(lambda: ['shs', 'cod'])
        found = Application.neighbour_addons(App(), 'cod')
        self.assertEqual([reader.directory for reader in found], [Path('/libraries') / 'shs'])
        self.assertEqual(Application.neighbour_addons(App(), 'shs')[0].directory, Path('/libraries') / 'cod')


if __name__ == '__main__':
    unittest.main()
