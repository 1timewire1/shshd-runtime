"""shshd-runtime: a Creator Cause of Death episode's own speaker key (GENDER_KEY_PLAN.md G4; owner, 2026-12-10).

Story UI's Surviving High School look over a Cause of Death story colours each speaker blue, pink or gray; Cause of
Death doesn't say who is which, so a Creator episode writes its own key (resource 10, exp_runtime.episode_speakers):
its characters by script number, its portrait-less speakers by name in every language it carries."""
import importlib.util
import os
import unittest
from unittest.mock import patch

from exp_runtime.creator import Character, Node, Project
from exp_runtime.creator.compiler import compile_project
from exp_runtime.creator.model import ProjectError, project_from_record, project_record, validate_structure
from exp_runtime.episode_speakers import RESOURCE, episode_speakers
from exp_runtime.exp import ExpArchive
from test_creator import image_bytes, session_for
from test_creator_features import sequence
from test_runtime import answer_screen


def story():
    p = sequence(Node('mara', text='Mara speaks.', character='mara'),
                 Node('tom', text='Tom speaks.', character='tom'),
                 Node('officer', text='The officer speaks.', character='officer'),
                 Node('radio', text='Static.', character='radio'),
                 Node('guard', text='A guard speaks.', speaker='Guard'),
                 Node('voice', text='A voice speaks.', speaker='Voice'),
                 game='cod')
    face = p.add_image('Face', image_bytes())
    p.node('guard').portrait = face.id
    p.characters = [Character('mara', 'Mara', face.id, 1, speaker_type='pink'),
                    Character('tom', 'Tom', face.id, 1, speaker_type='blue'),
                    Character('officer', 'Officer', face.id, 1),
                    Character('radio', 'Radio', None, 1, speaker_type='gray')]
    p.speaker_names = {'Guard': 'blue', 'Voice': 'person'}
    p.locales = {'fr': {'node.voice.speaker': 'La Voix', 'character.radio.name': 'La Radio'}}
    return p


def lines(project):
    """[(visible character, speaker, presentation mode)] of each line, in order."""
    session, out = session_for(project), []
    screen = session.advance()
    for _ in range(20):                              # (a story of six lines; never run away)
        if screen.name == 'episode_exit':
            return out
        d = screen.details
        out.append((d.get('visible_character_id'), d.get('speaker'), d.get('presentation_mode')))
        screen = answer_screen(session)
    raise AssertionError(f'the story never ended: {out}')


class SpeakerKeyTests(unittest.TestCase):
    def test_each_speaker_is_keyed_as_the_look_reads_them(self):
        p = story()
        faces, names, characters = episode_speakers(ExpArchive(compile_project(p)))
        self.assertEqual(faces, {})
        self.assertEqual(names, {'Radio': 3, 'La Radio': 3, 'Guard': 1, 'Voice': 0, 'La Voix': 0})
        types = []
        for visible, speaker, mode in lines(p):
            types.append(names.get(speaker) if mode == 3 else characters.get(visible))   # (game_look.look_line's order)
        #       Mara Tom Officer (unset) Radio (named line) Guard (one-off portrait) Voice (named line: SHS's yellow box)
        self.assertEqual(types, [2, 1, None, 3, 1, 0])

    def test_no_key_without_types_or_in_shs(self):
        p = story()
        for c in p.characters:
            c.speaker_type = None
        p.speaker_names = {}
        self.assertNotIn(RESOURCE, ExpArchive(compile_project(p)).entries)
        p = story()
        p.game = 'shs'
        self.assertNotIn(RESOURCE, ExpArchive(compile_project(p)).entries)

    def test_it_saves_and_older_projects_open_unset(self):
        p = story()
        again = project_from_record(project_record(p))
        self.assertEqual((again.speaker_names, [c.speaker_type for c in again.characters]),
                         (p.speaker_names, ['pink', 'blue', None, 'gray']))
        old = project_record(p)
        del old['speaker_names']
        for c in old['characters']:
            del c['speaker_type']
        opened = project_from_record(old)
        self.assertEqual((opened.speaker_names, {c.speaker_type for c in opened.characters}), ({}, {None}))

    def test_wrong_types_and_names_are_refused(self):
        for change in (lambda p: setattr(p.characters[0], 'speaker_type', 'person'),
                       lambda p: setattr(p.characters[0], 'speaker_type', 'green'),
                       lambda p: p.speaker_names.update({'Radio': 'teal'}),
                       lambda p: p.speaker_names.update({' Radio': 'gray'}),
                       lambda p: p.speaker_names.update({'': 'gray'})):
            p = story()
            change(p)
            with self.subTest(change=change), self.assertRaises(ProjectError):
                validate_structure(p)

    def test_the_project_edit_and_the_unset_warning(self):
        from exp_runtime.creator import operations
        from exp_runtime.creator.diagnostics import diagnose
        p = story()
        operations.apply(None, p, dict(op='project', changes=dict(speaker_names={'Radio Host': 'pink'})))
        operations.apply(None, p, dict(op='character', id='officer', changes=dict(speaker_type='blue')))
        self.assertEqual((p.speaker_names, p.characters[2].speaker_type), ({'Radio Host': 'pink'}, 'blue'))
        p.characters[0].speaker_type = None
        unset = [i for i in diagnose(p)['issues'] if i['code'] == 'speaker_type_unset']
        self.assertEqual([i['message'] for i in unset], ['No speaker type for Mara'])
        p.characters[0].speaker_type = 'pink'
        self.assertFalse(any(i['code'] == 'speaker_type_unset' for i in diagnose(p)['issues']))


HAS_QT = importlib.util.find_spec('PySide6') is not None


@unittest.skipUnless(HAS_QT, 'Install the creator extra to test the optional Qt editor')
class SpeakerDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from qt_app import qt_app
        cls.app = qt_app()

    def test_a_character_s_speaker_type_shows_in_cause_of_death_only(self):
        from PySide6.QtWidgets import QComboBox
        from exp_runtime.creator.panels import RecordDialog
        record = dict(id='mara', name='Mara', portrait=None, theme=1, expressions=[], speaker_type='pink')
        dialog = RecordDialog(record)
        box = dialog.findChild(QComboBox, 'speaker_type')
        self.assertEqual(box.currentData(), 'pink')
        box.setCurrentIndex(box.findData(None))
        dialog.accept()
        self.assertIsNone(dialog.value['speaker_type'])
        hidden = RecordDialog(record, hidden=('speaker_type',))            # (an SHS project's)
        self.assertIsNone(hidden.findChild(QComboBox, 'speaker_type'))
        hidden.accept()
        self.assertEqual(hidden.value, record)

    def test_speaker_names_dialog(self):
        from exp_runtime.creator.panels import SpeakerNamesDialog
        dialog = SpeakerNamesDialog({'Radio': 'gray'}, ['Guard', 'Radio', 'Voice'])
        dialog.add_found()                                                 # (the story's speakers not yet listed)
        dialog.table.cellWidget(1, 1).setCurrentIndex(dialog.table.cellWidget(1, 1).findData('blue'))
        dialog.accept()
        self.assertEqual(dialog.value, {'Radio': 'gray', 'Guard': 'blue', 'Voice': 'person'})
        from exp_runtime.creator.ui import Editor
        seen = {}

        class Chosen:                                                       # (the dialog, answered)
            def __init__(self, names, found, parent):
                seen.update(names=dict(names), found=found)
                self.value = {'Guard': 'pink'}

            def exec(self):
                return 1
        editor = Editor(discover_library=False)
        try:
            editor.project = story()
            with patch('exp_runtime.creator.ui.SpeakerNamesDialog', Chosen), \
                    patch('exp_runtime.creator.ui.QMessageBox.warning', side_effect=AssertionError('an error box')):
                editor.speaker_names()
            self.assertEqual(seen, {'names': {'Guard': 'blue', 'Voice': 'person'}, 'found': ['Guard', 'Voice']})
            self.assertEqual(editor.project.speaker_names, {'Guard': 'pink'})
        finally:
            editor.dirty = False                                            # (no save prompt)
            editor.close()


if __name__ == '__main__':
    unittest.main()
