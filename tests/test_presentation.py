"""shshd-runtime: an episode's opt-in to the translated games' presentation (resource 3) and the creator's options."""
from copy import deepcopy
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from exp_runtime.content import EpisodeResources, digest, presentation_feature
from exp_runtime.creator import Character, Node, Project, ProjectError, compile_project
from exp_runtime.creator.compiler import BUBBLE_KEY, DUET_KEYS, EMOTICON_KEY, compile_details
from exp_runtime.creator.model import EMOTICONS, project_from_record, project_record
from exp_runtime.creator.schema import node_schema
from exp_runtime.creator.workspace import Workspace
from exp_runtime.exp import ContentError, ExpArchive, encode_exp
from exp_runtime.presentation import MAGIC, RESOURCE, presentation_bytes, presentation_record
from exp_runtime.runtime import Session
from test_creator import image_bytes
from test_runtime import answer_screen

AUDIO = b'ID3' + bytes(64)


def with_resource_3(data, payload):
    archive = ExpArchive(data)
    entries = {key: archive.read(key) for key in archive.entries}
    entries[RESOURCE] = payload
    return encode_exp(entries)


def session(data, game='shs', pack_id=30000):
    """A session over an export, with the episode record and declaration the library's EpisodeResources gives."""
    archive = ExpArchive(data)
    resources = SimpleNamespace(library=SimpleNamespace(game_id=game, directory=Path('.')),
                                identity=dict(profile='authored', episode_sha256=digest(data)),
                                program=archive.programs().__getitem__, exists=lambda key: key in archive.entries,
                                record=dict(pack_id=pack_id), presentation=presentation_record(archive) or {})
    return Session(resources)


def cast():
    """A project with two reusable characters, each with a portrait (authored images)."""
    project = Project(title='Presentation', nodes=[Node('end', 'end')], start='end')
    alex, jo = project.add_image('Alex', image_bytes()), project.add_image('Jo', image_bytes())
    project.characters = [Character('alex', 'Alex', alex.id, 1), Character('jo', 'Jo', jo.id, 2)]
    return project


def line(project, *nodes):
    nodes = list(nodes)
    for left, right in zip(nodes, nodes[1:] + [project.node('end')]):
        left.next = right.id
    project.nodes[:0] = nodes
    project.start = nodes[0].id
    return project


class PresentationRecordTests(unittest.TestCase):
    def test_the_record_round_trips_and_rejects_what_it_does_not_know(self):
        data = presentation_bytes(dict(duet=[31310, 31311], narration_theme=31312,
                                       portrait_effects=dict(key=31410, images=[26000, None, None, 26005, None, None]),
                                       music_loops={26010: 26015}))
        self.assertTrue(data.startswith(MAGIC))
        archive = ExpArchive(encode_exp({1: b'meta', RESOURCE: data}))
        self.assertEqual(presentation_record(archive), dict(
            duet=(31310, 31311), narration_theme=31312,
            portrait_effects=(31410, (26000, None, None, 26005, None, None)), music_loops={26010: 26015}))
        self.assertIsNone(presentation_record(ExpArchive(encode_exp({1: b'meta'}))))
        self.assertIsNone(presentation_record(ExpArchive(encode_exp({1: b'meta', RESOURCE: b'\x89PNG'}))))
        for bad in (b'{"format":"shshd-presentation","version":2}',
                    b'{"format":"shshd-presentation","version":1,"sparkles":1}',
                    b'{"format":"shshd-presentation","version":1,"portrait_effects":{"key":1,"images":[1,2]}}',
                    b'{"format":"shshd-presentation","version":1,"duet":[1,-2]}', b'{'):
            with self.subTest(bad=bad), self.assertRaises(ContentError):
                presentation_record(ExpArchive(encode_exp({1: b'meta', RESOURCE: MAGIC + bad})))

    def test_name_keys_map_one_dollar_key_to_another(self):
        data = presentation_bytes(dict(name_keys={'$USR': '$USR_M'}))
        self.assertEqual(presentation_record(ExpArchive(encode_exp({1: b'meta', RESOURCE: data}))),
                         dict(name_keys={'$USR': '$USR_M'}))
        for bad in ({'$USR': '$USR'}, {'USR': '$USR_M'}, {'$USR': 'USR_M'}, {'$': '$USR_M'}, {'$USR': 7}, ['$USR']):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                presentation_bytes(dict(name_keys=bad))

    def test_a_malformed_record_is_set_aside_and_the_episode_plays(self):
        data = with_resource_3(compile_project(line(cast(), Node('a', text='Hi'))), MAGIC + b'{')
        resources = EpisodeResources(SimpleNamespace(game_id='shs'), dict(pack_id=30000, name='a.exp'),
                                     ExpArchive(data))
        with self.assertLogs(level='WARNING'):
            self.assertEqual(resources.presentation, {})
        self.assertIsNone(presentation_feature(resources, 'duet'))

    def test_the_translated_packs_keep_their_tables_and_other_episodes_use_their_own(self):
        declared = dict(duet=(1, 2), narration_theme=3, portrait_effects=(4, (5,) * 6), music_loops={6: 7})
        resources = SimpleNamespace(record=dict(pack_id=31300), library=SimpleNamespace(game_id='shs'),
                                    presentation=declared)
        self.assertEqual(presentation_feature(resources, 'duet'), (31310, 31311))       # the profile wins
        self.assertEqual(presentation_feature(resources, 'narration_theme'), 31312)
        self.assertEqual(presentation_feature(resources, 'portrait_effects'), (4, (5,) * 6))  # no 31300 entry
        resources.record = dict(pack_id=31400)
        self.assertEqual(presentation_feature(resources, 'portrait_effects'), (31410, tuple(range(26990, 26996))))
        self.assertEqual(presentation_feature(resources, 'music_loops'), {26900: 26901})
        resources.record = dict(pack_id=30000)
        for name, value in declared.items():
            self.assertEqual(presentation_feature(resources, name), value)
        resources.presentation = {}
        self.assertIsNone(presentation_feature(resources, 'duet'))
        resources.presentation, resources.library = declared, SimpleNamespace(game_id='cod')
        self.assertIsNone(presentation_feature(resources, 'duet'))                     # CoD has no opt-in

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_the_desktop_chains_a_declared_intro_into_its_loop(self):
        from exp_runtime.desktop import Desktop
        resources = SimpleNamespace(record=dict(pack_id=30000), library=SimpleNamespace(game_id='shs'),
                                    presentation=dict(music_loops={26005: 26010}),
                                    read_asset=lambda resource: b'loop %d' % resource)
        desktop = SimpleNamespace(session=SimpleNamespace(resources=resources))
        self.assertEqual(Desktop._music_loop(desktop, 26005), b'loop 26010')
        self.assertIsNone(Desktop._music_loop(desktop, 26010))
        resources.presentation = {}
        self.assertIsNone(Desktop._music_loop(desktop, 26005))


class QuestJournalTests(unittest.TestCase):
    """shshd-runtime: the pause menu's Quest Journal reads a translated pack's journal (profile TRANSLATED_JOURNALS)."""

    def session(self, pack_id, count, texts, fixes=None):
        engine = SimpleNamespace(numbers={(0, 31728): count}, number_key=lambda owner, key: (owner, key), strings=texts,
                                 substitute=lambda text: text.replace('$USR', 'Kate'),
                                 shown_raw=lambda text: (fixes or {}).get(text, text))
        resources = SimpleNamespace(record=dict(pack_id=pack_id), library=SimpleNamespace(game_id='shs'), presentation={})
        return SimpleNamespace(resources=resources, engine=engine)

    def test_surviving_hollywood_lists_its_quests_with_their_lines(self):
        from exp_runtime import quest_journal
        texts = {'$SHWQT0': 'Find an agent', '$SHWQL0': 'Day 2 of 29\nGo to All-Star Agents, $USR.',
                 '$SHWQT1': 'Headshots', '$SHWQL1': ''}
        self.assertEqual(quest_journal.quests(self.session(31700, 2, texts)),
                         [('Find an agent', 'Day 2 of 29\nGo to All-Star Agents, Kate.'), ('Headshots', '')])
        self.assertEqual(quest_journal.quests(self.session(31700, 1, texts)), [('Find an agent', texts['$SHWQL0'].replace('$USR', 'Kate'))])

    def test_story_corrections_fix_the_journal_and_each_of_its_paragraphs(self):
        # (2026-12-17: Secret in the Shadows' case notes; the page joins notes listed on their own, the stored text stays)
        from exp_runtime import quest_journal
        texts = {'$SHWQT0': 'Find an agnet', '$SHWQL0': 'Alright, $USR.\n\nLater.\n\nmom called.'}
        fixes = {'Find an agnet': 'Find an agent', 'Alright, $USR.': 'All right, $USR.', 'mom called.': 'Mom called.'}
        self.assertEqual(quest_journal.quests(self.session(31700, 1, texts, fixes)),
                         [('Find an agent', 'All right, Kate.\n\nLater.\n\nMom called.')])
        self.assertEqual(texts['$SHWQL0'], 'Alright, $USR.\n\nLater.\n\nmom called.')
        whole = dict(fixes, **{texts['$SHWQL0']: 'Alright, $USR.\n\nLater!\n\nmom called.'})
        self.assertEqual(quest_journal.quests(self.session(31700, 1, texts, whole))[0][1],
                         'All right, Kate.\n\nLater!\n\nMom called.')

    def test_the_journal_shows_the_stats_as_they_stand(self):
        from exp_runtime import quest_journal
        session = self.session(31700, 1, {'$SHWQT0': 'Find an agent'})
        session.engine.numbers.update({(0, 32000): 55, (0, 32001): 15, (0, 32002): 12, (0, 32003): -2})
        self.assertEqual(quest_journal.stats(session), 'Money: $55\nLooks: 15\nBody: 12\nStress: -2')
        session.engine.numbers[(0, 32000)] = 0xfffb                     # a 16-bit -5, as a story can leave it
        self.assertTrue(quest_journal.stats(session).startswith('Money: -$5\n'))
        self.assertIsNone(quest_journal.stats(self.session(31300, 1, {})))

    def test_no_journal_without_a_quest_or_outside_the_pack(self):
        from exp_runtime import quest_journal
        self.assertEqual(quest_journal.quests(self.session(31700, 0, {})), [])     # the lite: its count is never set
        self.assertEqual(quest_journal.quests(self.session(31300, 3, {'$SHWQT0': 'x'})), [])
        self.assertEqual(quest_journal.quests(None), [])


class CreatorPresentationTests(unittest.TestCase):
    def test_a_second_speaker_joins_the_line_and_leaves_after_it(self):
        project = line(cast(), Node('a', character='alex', text='Both of us!',
                                    params=dict(partner='jo', partner_expression=2)), Node('b', text='Later.'))
        details = compile_details(project)
        jo = details.characters['jo']
        archive = ExpArchive(details.data)
        self.assertEqual(presentation_record(archive), dict(duet=DUET_KEYS, creator=True))
        s = session(details.data)
        action = s.advance()
        self.assertEqual(action.details['text'], 'Both of us!')
        duet = s.dialogue_duet()
        self.assertEqual((duet.character_id, duet.expression), (jo, 2))
        self.assertEqual(duet.mode, 3 - action.details['presentation_mode'])
        answer_screen(s)
        self.assertEqual(s.engine.numbers[s.engine.number_key(0, DUET_KEYS[0])], 0)
        self.assertIsNone(s.dialogue_duet())
        # Without the declaration (another app's view of the same globals), the line has one speaker.
        bare = session(with_resource_3(details.data, b'not a record'))
        bare.advance()
        self.assertIsNone(bare.dialogue_duet())

    def test_a_named_line_takes_its_bubble_colour(self):
        project = line(cast(), Node('a', speaker='TV', text='Breaking news.', params=dict(bubble=3)),
                       Node('b', speaker='Radio', text='Static.'))
        data = compile_project(project)
        self.assertEqual(presentation_record(ExpArchive(data)), dict(narration_theme=BUBBLE_KEY, creator=True))
        s = session(data)
        self.assertEqual(s.advance().details['presentation_mode'], 3)
        self.assertEqual(s.narration_theme(), 3)
        answer_screen(s)
        self.assertIsNone(s.narration_theme())

    def test_a_translated_pack_colours_its_named_lines_by_speaker(self):
        # Owner, 2026-11-18 (TRANSLATION_AUDITS.md §4): the profile's TRANSLATED_NAMED_LINE_THEMES, a speaker's own colour
        # first, then the pack's ('*'): BREW's things gray and its Tutorial the yellow box; Hollywood's Instructions yellow.
        project = line(cast(), Node('a', speaker='Book', text='A page.'), Node('b', speaker='Tutorial', text='Tap.'),
                       Node('c', speaker='Instructions', text='Go.'))
        data = compile_project(project)
        for pack, themes in ((31100, [3, None, 3]), (31000, [3, None, 3]), (31700, [None, None, None]),
                             (31600, [3, 3, 3]), (30000, [None, None, None])):
            s = session(data, pack_id=pack)
            seen = []
            for _ in themes:
                self.assertEqual(s.advance().details['presentation_mode'], 3)
                seen.append(s.narration_theme())
                answer_screen(s)
            self.assertEqual(seen, themes, pack)

    def test_brews_phone_and_tv_speak_with_the_picture_other_stories_give_them(self):
        # The profile's TRANSLATED_OBJECT_PORTRAITS (owner, 2026-11-18): a named line under the name shows that bank on a
        # character of its own; elsewhere the name stays a named line without a portrait.
        from exp_runtime.engine import OBJECT_CHARACTERS
        project = line(cast(), Node('a', speaker='Phone', text='Ring!'), Node('b', speaker='TV', text='News.'))
        data = compile_project(project)
        s = session(data, pack_id=31100)
        details = s.advance().details
        self.assertEqual((details['presentation_mode'], details['speaker']), (2, 'Phone'))
        self.assertEqual(s.engine.character_art_variants[OBJECT_CHARACTERS], [27075] * 5)
        answer_screen(s)
        s.advance()
        self.assertEqual(s.engine.character_art_variants[OBJECT_CHARACTERS + 1], [27275] * 5)
        other = session(data, pack_id=31300)
        self.assertEqual(other.advance().details['presentation_mode'], 3)

    def test_an_emoticon_shows_its_project_image_over_the_speaker(self):
        project = cast()
        heart = project.add_image('Heart', image_bytes())
        project.emoticons[3] = heart.id
        line(project, Node('a', character='jo', text='Aww.', params=dict(emoticon=4)), Node('b', character='jo', text='Ok.'))
        data = compile_project(project)
        self.assertEqual(presentation_record(ExpArchive(data)),
                         dict(portrait_effects=(EMOTICON_KEY, (None, None, None, heart.id, None, None)), creator=True))
        s = session(data)
        s.advance()
        self.assertEqual(s.portrait_effect(), (4, heart.id))
        answer_screen(s)
        self.assertIsNone(s.portrait_effect())

    def test_music_names_the_loop_its_intro_runs_into(self):
        project = cast()
        intro, loop = project.add_audio('intro.mp3', AUDIO), project.add_audio('loop.mp3', AUDIO + b'\1')
        line(project, Node('m', 'music', params=dict(resource=intro.id, then_loop=loop.id)), Node('a', text='Hi'))
        data = compile_project(project)
        self.assertEqual(presentation_record(ExpArchive(data)), dict(music_loops={intro.id: loop.id}, creator=True))
        s = session(data)
        s.advance()
        self.assertEqual(s.engine.music_id, intro.id)

    def test_an_episode_without_the_options_is_only_marked_as_the_creators(self):
        # Every episode made in the Creator keeps the Creator's own names table (owner, 2026-11-09).
        archive = ExpArchive(compile_project(line(cast(), Node('a', character='alex', text='Hi'))))
        self.assertEqual(presentation_record(archive), dict(creator=True))

    def test_each_option_is_checked(self):
        def fails(project, message):
            with self.assertRaisesRegex(ProjectError, message):
                compile_project(project)
        fails(line(cast(), Node('a', text='Narration', params=dict(partner='jo'))), 'with a portrait')
        fails(line(cast(), Node('a', character='alex', text='Hi', params=dict(partner='alex'))), 'another character')
        fails(line(cast(), Node('a', character='alex', text='Hi', params=dict(partner='nobody'))), 'unknown second')
        fails(line(cast(), Node('a', character='alex', text='Hi', params=dict(partner='jo', partner_expression=5))),
              'expression 0 to 4')
        fails(line(cast(), Node('a', character='alex', text='Hi', params=dict(bubble=1))), 'without a portrait')
        fails(line(cast(), Node('a', speaker='TV', text='Hi', params=dict(bubble=4))), '1 \\(blue\\)')
        fails(line(cast(), Node('a', character='alex', text='Hi', params=dict(emoticon=2))), 'Sweat emoticon')
        fails(line(cast(), Node('a', text='Hi', params=dict(emoticon=1))), "speaker's portrait")
        cod = line(cast(), Node('a', character='alex', text='Hi', params=dict(partner='jo')))
        cod.game = 'cod'
        fails(cod, 'CoD has none')
        project = cast()
        intro = project.add_audio('intro.mp3', AUDIO)
        fails(line(deepcopy(project), Node('m', 'music', params=dict(resource=intro.id, then_loop=8201))),
              'embedded MP3 or WAV')
        fails(line(deepcopy(project), Node('m', 'music', params=dict(resource=intro.id, then_loop=intro.id))),
              'another track')
        loop = project.add_audio('loop.mp3', AUDIO)
        fails(line(deepcopy(project), Node('m', 'music', params=dict(resource=intro.id, then_loop=loop.id)),
                   Node('n', 'music', params=dict(resource=intro.id))), 'same way')
        project = cast()
        project.emoticons[0] = 29999
        fails(line(project, Node('a', text='Hi')), 'Lightning emoticon needs an imported image')

    def test_a_score_may_set_a_presentation_key_only_while_no_line_owns_it(self):
        # The X360 translation sets the emoticon number with score nodes of its own (tools/translate x360.py).
        score = Node('s', 'score', params=dict(owner=0, key=EMOTICON_KEY, operation='set', value=4))
        compile_project(line(cast(), deepcopy(score), Node('a', character='alex', text='Hi')))
        project = cast()
        project.emoticons[3] = project.assets[0].id
        with self.assertRaisesRegex(ProjectError, 'use another key'):
            compile_project(line(project, deepcopy(score), Node('a', character='alex', text='Hi',
                                                                params=dict(emoticon=4))))
        flag = Node('f', 'flag', params=dict(owner=0, key=DUET_KEYS[0], bit=1, value=True))
        with self.assertRaisesRegex(ProjectError, 'use another key'):
            compile_project(line(cast(), flag, Node('a', character='alex', text='Hi', params=dict(partner='jo'))))

    def test_projects_upgrade_to_version_3_and_keep_their_emoticons(self):
        project = cast()
        record = project_record(project)
        self.assertEqual((record['version'], record['emoticons']), (3, [None] * len(EMOTICONS)))
        old = dict(record, version=2)
        del old['emoticons']
        self.assertEqual(project_from_record(old).emoticons, [None] * 6)
        project.emoticons[5] = project.assets[0].id
        self.assertEqual(project_from_record(project_record(project)).emoticons[5], project.assets[0].id)
        bad = dict(project_record(project), emoticons=[None] * 5)
        with self.assertRaisesRegex(ProjectError, 'six|6'):
            project_from_record(bad)

    def test_the_schema_and_workspace_expose_the_options(self):
        dialogue = node_schema('dialogue')
        params = dialogue['schema']['properties']['params']['properties']
        self.assertEqual((params['emoticon']['minimum'], params['emoticon']['maximum']), (0, 6))
        self.assertEqual(params['bubble']['maximum'], 3)
        self.assertIn('partner', params)
        self.assertIn('emoticons', dialogue['notes'])
        self.assertEqual(node_schema('music')['schema']['properties']['params']['properties']['then_loop']['minimum'], -1)
        with tempfile.TemporaryDirectory() as directory:
            w = Workspace(directory)
            first = w.create('story.expproj')
            (Path(directory) / 'heart.png').write_bytes(image_bytes())
            second = w.import_image('story.expproj', first['revision'], 'heart.png')
            image = w.describe('story.expproj')['assets'][0]['id']
            third = w.update('story.expproj', second['revision'], {'emoticons': [None, None, None, image, None, None]})
            self.assertEqual(w.describe('story.expproj')['emoticons'][3], image)
            w.node('story.expproj', third['revision'], 'start', {'speaker': 'TV', 'params': {'bubble': 2}})


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Install the creator extra to test the optional Qt editor')
class CreatorPresentationUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from qt_app import qt_app
        cls.app = qt_app()

    def test_the_inspector_offers_each_option_where_it_applies(self):
        from PySide6.QtWidgets import QComboBox, QLabel
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        try:
            editor.project = cast()
            editor.project.nodes.insert(0, Node('start', text='Hello', next='end'))
            editor.project.start = editor.selected = 'start'
            editor.refresh()

            def row(label):
                form = editor.inspector.widget().layout()
                for i in range(form.rowCount()):
                    item = form.itemAt(i, form.ItemRole.LabelRole)
                    if item is not None and isinstance(item.widget(), QLabel) and item.widget().text() == label:
                        return form.itemAt(i, form.ItemRole.FieldRole).widget()
                return None
            editor.show_properties()
            self.assertFalse(row('Second speaker').isEnabled())       # narration: no portrait
            self.assertTrue(row('Bubble color').isEnabled())
            editor.set_node('character', 'alex')
            self.assertTrue(row('Second speaker').isEnabled())
            self.assertFalse(row('Bubble color').isEnabled())
            partner = row('Second speaker')
            partner.setCurrentIndex(partner.findData('jo'))
            self.assertEqual(editor.project.node('start').params['partner'], 'jo')
            self.assertTrue(row('Their expression').isEnabled())
            self.assertIn('(no image yet)', row('Emoticon').itemText(1))
            editor.set_project('emoticons', [editor.project.assets[0].id] + [None] * 5)
            editor.show_properties()
            emoticon = row('Emoticon')
            self.assertEqual(emoticon.itemText(1), 'Lightning')
            emoticon.setCurrentIndex(emoticon.findData(1))
            self.assertTrue(compile_project(editor.project))
            editor.add_node('music')
            self.assertIsInstance(row('Then loop'), QComboBox)
            editor.project.game = 'cod'
            editor.show_properties()
            self.assertIsNone(row('Then loop'))
        finally:
            editor.dirty = False
            editor.close()


if __name__ == '__main__':
    unittest.main()
