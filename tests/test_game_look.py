"""shshd-runtime: Story UI's other game's own look (game_look; CROSS_GAME_SKINS_PLAN.md S3, owner 2026-12-09)."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from exp_runtime import addon_features as features
from exp_runtime import game_look
from exp_runtime.content import ContentError
from exp_runtime.games import COD_IOS, SHS_IOS, game_id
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

    def test_shs_hd_s_look_reads_its_own_relationship_icons(self):
        # (2026-12-10) The HD meter draws SHS's 3010-3018 for a Cause of Death story's heart, skull and smile
        # (relationships.HD_ICONS), so they're read from SHS's library; Cause of Death's look keeps the story's own.
        content = Part('cod episode', 'cod')
        content.library = Part('cod', 'cod')
        look = game_look.LookResources(content, Part('shs', 'shs'))
        for icon in (3010, 3012, 3013, 3018):
            self.assertEqual((look.read_asset(icon), look.android_asset(icon)), ('shs', 'shs'))
        self.assertEqual(look.read_asset(3002), 'cod episode')
        self.assertEqual(look.read_asset(26001), 'cod episode')
        other = game_look.LookResources(Part('shs episode', 'shs'), Part('cod', 'cod'))
        self.assertEqual((other.read_asset(3000), other.read_asset(3012)), ('shs episode', 'shs episode'))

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


class Bytes(Part):
    """Episode resources whose pictures are their own id's bytes (raw_asset)."""

    def raw_asset(self, resource_id):
        return b'picture %d' % resource_id


class KeyedLibrary(Part):
    """A Cause of Death library holding add-ons with (or without) a speaker key."""

    def __init__(self, keys):
        super().__init__('cod', 'cod')
        self.keys = keys
        self.addons = [{'addon': name} for name in keys]

    def addon_json(self, addon, resource):
        assert resource == game_look.SPEAKER_TYPES
        if isinstance(self.keys[addon], Exception):
            raise self.keys[addon]
        return self.keys[addon]


class Engine:
    def __init__(self, variants):
        self.character_art_variants, self.numbers = variants, {}

    def number_key(self, character, key):
        return (character, key)


def mark(resource_id):
    from exp_runtime.hd_twins import fingerprint
    return fingerprint(b'picture %d' % resource_id)


class SpeakerKeyTests(unittest.TestCase):
    """S4: SHS HD's look in Cause of Death colours each speaker by the speaker key (owner, 2026-12-10)."""

    def look(self, keys=None, table=None, own=None):
        content = Bytes('cod episode', 'cod')
        if own is not None:                     # the episode's own resources: its key (resource 10), as an archive holds it
            import json
            from exp_runtime.episode_speakers import MAGIC, RESOURCE
            data = own if isinstance(own, bytes) else MAGIC + json.dumps(own).encode()
            content.archive = mock.Mock(entries={RESOURCE: 0, 30: 0}, read=lambda number: data)
        content.library = KeyedLibrary(keys or {})
        table = table or mock.Mock(FACES={mark(10): 2, mark(11): 1}, NAMES={'Television': 3, 'Voice': 0, 'Figure': 2})
        patcher = mock.patch.object(game_look.GAMES['cod'], 'speaker_types', lambda: table, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        return game_look.LookResources(content, Part('shs', 'shs'))

    def test_cause_of_death_offers_shs_hds_look_only_with_its_bundle(self):
        with_hd = mock.Mock(game_id='shs', has_hd_ipa=True)
        without = mock.Mock(game_id='shs', has_hd_ipa=False)
        self.assertEqual(game_look.offered_looks(OpenLibrary('cod', [with_hd])), ['shs'])
        self.assertEqual(game_look.offered_looks(OpenLibrary('cod', [without])), [])
        self.assertEqual(game_look.look_choice(OpenLibrary('cod', [with_hd], choice='shs')), 'shs')
        self.assertEqual(game_look.LOOK_NAMES['shs'], 'Surviving High School')

    def test_the_hd_bundle_is_read_from_the_other_librarys_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_library(root / 'shs', SHS_IOS, {})
            self.assertFalse(NeighbourAddons(root / 'shs').has_hd_ipa)
            manifest = root / 'shs' / 'library.json'
            import json
            data = json.loads(manifest.read_text(encoding='utf-8'))
            manifest.write_text(json.dumps(dict(data, hd_ipa={'sha256': 'x'})), encoding='utf-8')
            self.assertTrue(NeighbourAddons(root / 'shs').has_hd_ipa)

    def test_a_pictures_type_comes_from_the_key_and_an_unknown_one_is_gray(self):
        look = self.look()
        self.assertEqual([game_look.speaker_type(look, n) for n in (10, 11, 12)], [2, 1, 3])
        self.assertIsNone(game_look.speaker_type(look, None))
        content = Bytes('cod episode', 'cod')
        content.library = Part('cod', 'cod')
        self.assertIsNone(game_look.speaker_type(content, 10))           # (no look: the line's own type)
        shs_over_cod = game_look.LookResources(Bytes('shs episode', 'shs'), Part('cod', 'cod'))
        shs_over_cod.look_content.library = Part('shs', 'shs')
        self.assertIsNone(game_look.speaker_key(shs_over_cod))           # (S3's look keeps its own rule)

    def test_an_addons_key_adds_to_cause_of_deaths_and_wins(self):
        keys = {'chc': {'version': 1, 'faces': {mark(12): 2, mark(10): 1}, 'names': {'Voice': 3}},
                'old': None, 'bad': {'version': 2, 'faces': {mark(13): 1}},
                'broken': ValueError('torn')}
        with self.assertLogs(level='WARNING'):
            look = self.look(keys)
            self.assertEqual([game_look.speaker_type(look, n) for n in (10, 11, 12, 13)], [1, 1, 2, 3])
        self.assertEqual(game_look.speaker_key(look)[1]['Voice'], 3)

    def test_a_key_keeps_only_well_formed_entries(self):
        parse = game_look.parse_speaker_types
        self.assertEqual(parse({'version': 1, 'faces': {'a': 1, 'b': 4, 'c': True, 'd': '2'}, 'names': {'X': 0, 'Y': 5}}),
                         ({'a': 1}, {'X': 0}))
        self.assertEqual(parse({'version': 1}), ({}, {}))
        for bad in (None, [], {'version': 2}, {'version': 1, 'faces': ['x']}):
            self.assertIsNone(parse(bad))

    def test_a_line_takes_its_pictures_type_and_a_portraitless_one_its_names(self):
        look = self.look()
        engine = Engine({4: [11, 10, 11, 11, 11]})
        line = lambda mode, **more: dict({'presentation_mode': mode, 'theme': 1, 'emphasis_theme': 1,
                                          'visible_character_id': 4, 'expression': 0, 'speaker': ''}, **more)
        details, narration = game_look.look_line(look, engine, line(1))
        self.assertEqual((details['theme'], details['emphasis_theme'], narration), (1, 1, None))
        details, _ = game_look.look_line(look, engine, line(2, expression=1))       # (her other picture: pink)
        self.assertEqual((details['theme'], details['emphasis_theme']), (2, 2))
        details, narration = game_look.look_line(look, engine, line(3, speaker='Television'), emphasis=2)
        self.assertEqual((details['theme'], details['emphasis_theme'], narration), (-1, 2, 3))   # (gray box, SHS text)
        details, narration = game_look.look_line(look, engine, line(3, speaker=' Figure '))
        self.assertEqual((details['emphasis_theme'], narration), (2, 2))
        for name in ('Voice', 'Somebody'):                                  # (yellow: SHS's named-line box)
            details, narration = game_look.look_line(look, engine, line(3, speaker=name), emphasis=2)
            self.assertEqual((details['theme'], details['emphasis_theme'], narration), (-1, 2, None))
        self.assertIsNone(game_look.look_line(look, engine, line(4)))       # (narration as it is)
        content = Bytes('cod episode', 'cod')
        content.library = Part('cod', 'cod')
        self.assertIsNone(game_look.look_line(content, engine, line(1)))

    def test_a_choice_takes_its_characters_first_picture(self):
        look = self.look()
        engine = Engine({4: [10, 11], 5: [12]})
        self.assertEqual([game_look.character_type(look, engine, c) for c in (4, 5)], [2, 3])


class EpisodeKeyTests(unittest.TestCase):
    """G1 (GENDER_KEY_PLAN.md, owner 2026-12-10): a story's own episode carries a key too, with its characters by number
    (a Creator episode's own people, whatever picture shows), winning over the add-ons' and Cause of Death's."""

    look = SpeakerKeyTests.look

    def test_the_episodes_characters_names_and_faces_win(self):
        own = {'format': 'shshd-speakers', 'version': 1, 'faces': {mark(11): 2}, 'names': {'Voice': 1},
               'characters': {'4': 2, '5': 1}}
        keys = {'chc': {'version': 1, 'faces': {mark(11): 3}, 'names': {'Voice': 3}}}
        look = self.look(keys, own=own)
        faces, names, characters = game_look.speaker_key(look)
        self.assertEqual((faces[mark(11)], faces[mark(10)], names['Voice'], characters), (2, 2, 1, {4: 2, 5: 1}))
        engine = Engine({4: [11], 5: [10], 6: [12]})
        line = lambda character, **more: dict({'presentation_mode': 1, 'theme': 1, 'emphasis_theme': 1,
                                               'visible_character_id': character, 'expression': 0, 'speaker': ''}, **more)
        self.assertEqual([game_look.look_line(look, engine, line(c))[0]['theme'] for c in (4, 5, 6)], [2, 1, 3])
        self.assertEqual([game_look.character_type(look, engine, c) for c in (4, 5, 6)], [2, 1, 3])
        self.assertEqual(game_look.look_line(look, engine, line(-1, presentation_mode=3, speaker='Voice'))[1], 1)

    def test_an_episode_without_a_key_or_with_a_broken_one_adds_nothing(self):
        self.assertEqual(game_look.speaker_key(self.look())[2], {})
        with self.assertLogs(level='WARNING'):
            self.assertEqual(game_look.speaker_key(self.look(own=b'\xff not json'))[2], {})
        for bad in ({'format': 'shshd-speakers', 'version': 2, 'characters': {'4': 1}},
                    {'format': 'shshd-speakers', 'version': 1, 'characters': {'4': 7}},
                    {'format': 'shshd-speakers', 'version': 1, 'characters': {'x': 1}}):
            with self.assertLogs(level='WARNING'):              # (a bad key: none of it, never part of one)
                self.assertEqual(game_look.speaker_key(self.look(own=bad))[2], {})
        self.assertIsNone(game_look.episode_speaker_types(mock.Mock(archive=mock.Mock(entries={30: 0}))))

    def test_the_record_round_trips_and_refuses_a_type_that_isnt_one(self):
        from exp_runtime import episode_speakers as record
        data = record.speakers_bytes(characters={4: 2, 12: 1}, names={'Radio': 3, 'Voice': 0})
        archive = mock.Mock(entries={record.RESOURCE: 0}, read=lambda number: data)
        self.assertEqual(record.episode_speakers(archive), ({}, {'Radio': 3, 'Voice': 0}, {4: 2, 12: 1}))
        for bad in (dict(characters={4: 0}), dict(names={'X': 4}), dict(faces={'ab': 0})):
            with self.assertRaises(ValueError):
                record.speakers_bytes(**bad)


class CauseOfDeathKeyTests(unittest.TestCase):
    """The reviewed key (cod/speaker_types.py, owner 2026-12-10): fingerprints and names only."""

    def test_the_key_is_well_formed(self):
        from exp_runtime.cod import speaker_types as key
        self.assertEqual(len(key.FACES), 1343)
        self.assertTrue(all(len(mark) == 20 and int(mark, 16) >= 0 for mark in key.FACES))
        self.assertEqual(sorted(set(key.FACES.values())), [1, 2, 3])
        self.assertEqual(sum(value == 3 for value in key.FACES.values()), 2)          # (the bear, the cult crowd)
        self.assertEqual(len(key.NAMES), 40)
        self.assertEqual((key.NAMES['Television'], key.NAMES['Voice'], key.NAMES['Figure'], key.NAMES['BULLY']),
                         (3, 0, 2, 1))
        self.assertEqual(game_look.parse_speaker_types({'version': 1, 'faces': key.FACES, 'names': key.NAMES}),
                         (key.FACES, key.NAMES))


class ClaireHartKeyTests(unittest.TestCase):
    """tools/translate/ch_speaker_key.py: an add-on's key from its spec's pictures and the reviewed folders."""

    def test_a_reviewed_folders_pictures_take_its_type(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
        import ch_speaker_key
        types = ch_speaker_key.folder_types('chc')
        self.assertEqual((types['ClaireHart'], sum(v == 1 for v in types.values()), sum(v == 2 for v in types.values())),
                         (2, 38, 34))
        self.assertEqual(sum(v == 2 for v in ch_speaker_key.folder_types('ch2').values()), 45)
        pictures = {f'references/characters/{folder}/{folder}_{face}': [0, n, 28000 + i * 5 + n]
                    for i, folder in enumerate(sorted(types)) for n, face in enumerate(('Normal', 'Angry'))}
        pictures['references/characters/Unused/Unused_Normal'] = [0, 0, 29999]
        key = ch_speaker_key.speaker_key({'pictures': pictures}, lambda ident: b'picture %d' % ident, 'chc')
        self.assertEqual(len(key['faces']), 2 * len(types))
        claire = sorted(types).index('ClaireHart')
        self.assertEqual(key['faces'][mark(28000 + claire * 5)], 2)
        self.assertNotIn(mark(29999), key['faces'])
        self.assertEqual(game_look.parse_speaker_types(key), (key['faces'], {}))
        del pictures[next(path for path in pictures if '/ClaireHart/' in path)]
        del pictures[next(path for path in pictures if '/ClaireHart/' in path)]
        with self.assertRaises(SystemExit):
            ch_speaker_key.speaker_key({'pictures': pictures}, lambda ident: b'picture %d' % ident, 'chc')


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
