"""Exercise the optional GUI using authored text and images, without a display."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
HAS_QT = importlib.util.find_spec('PySide6') is not None


@unittest.skipUnless(HAS_QT, 'Install the creator extra to test the optional Qt editor')
class CreatorUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from qt_app import qt_app
        cls.app = qt_app()

    def test_validate_lists_what_to_check_and_export_asks_nothing(self):
        from exp_runtime.creator.model import Node, Project
        from exp_runtime.creator.ui import Editor, QMessageBox
        project = Project(title='T', start='a', nodes=[
            Node('a', text='Right.', next='b'), Node('b', text='Right!', next='end'), Node('end', 'end')])
        editor = Editor(project, discover_library=False)
        try:
            with patch.object(QMessageBox, 'information') as shown, patch.object(QMessageBox, 'warning') as errors:
                editor.check()
                shown.assert_not_called()
                project.locales['fr'] = {'node.a.text': 'A droite.', 'node.b.text': 'Exact !'}
                editor.check()
                self.assertIn("b: fr: 'Right!'", shown.call_args.args[2])
                self.assertTrue(editor.validate())
                shown.assert_called_once()                  # (Export and Preview only need it to compile)
                errors.assert_not_called()
                project.nodes[0].next = 'nowhere'
                editor.check()
                errors.assert_called_once()
                shown.assert_called_once()
        finally:
            editor.dirty = False
            editor.close()

    def test_edit_connect_undo_save_export_and_reopen_without_changing_literal_text(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLineEdit, QTextEdit
        from exp_runtime.creator import compile_project, load_project
        from exp_runtime.creator.ui import Editor
        from exp_runtime.exp import ExpArchive
        editor = Editor(discover_library=False)
        editor.show()
        try:
            self.app.processEvents()
            field = editor.inspector.findChild(QTextEdit, 'story_text')
            field.setPlainText('<b>This is literal episode text.</b>')
            self.assertEqual(editor.project.node('start').text, '<b>This is literal episode text.</b>')
            editor.show_properties()
            self.assertEqual(editor.inspector.findChild(QTextEdit, 'story_text').toPlainText(),
                             '<b>This is literal episode text.</b>')
            editor.add_node('choice')
            choice = editor.selected
            editor.set_node('text', 'Choose your route.')
            editor.set_option(0, 'target', 'start')
            editor.set_option(1, 'target', 'end')
            editor.set_project('start', choice)
            self.assertEqual(editor.project.start, choice)
            self.assertTrue(compile_project(editor.project))
            editor.undo()
            self.assertEqual(editor.project.start, 'start')
            editor.redo()
            self.assertEqual(editor.project.start, choice)
            # User interaction reaches the same model used by the compiler.
            label = editor.inspector.findChild(QLineEdit, 'node_label')
            label.selectAll()
            QTest.keyClicks(label, 'Fork in the road')
            self.assertEqual(editor.project.node(choice).label, 'Fork in the road')
            temporary = tempfile.TemporaryDirectory()
            # Close the editor before deleting its owned project directory;
            # Windows keeps the session's lock file open until close.
            self.addCleanup(temporary.cleanup)
            path = Path(temporary.name) / 'episode.expproj'
            editor.path = path
            self.assertTrue(editor.save())
            self.assertFalse(editor.dirty)
            project = load_project(path)
            self.assertEqual(project, editor.project)
            export = Path(temporary.name) / 'episode.exp'
            with patch('exp_runtime.creator.ui.QFileDialog.getSaveFileName', return_value=(str(export), '')):
                editor.export()
            self.assertEqual(export.read_bytes(), compile_project(project))
            self.assertEqual(ExpArchive(export.read_bytes()).metadata().title, project.title)
            self.assertFalse(editor.grab().isNull())
        finally:
            editor.dirty = False
            editor.close()
            self.app.processEvents()

    def test_unsaved_cancel_keeps_the_editor_and_project_open(self):
        from PySide6.QtWidgets import QMessageBox
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        editor.show()
        editor.set_node('text', 'Unsaved work')
        with patch('exp_runtime.creator.ui.QMessageBox.question', return_value=QMessageBox.StandardButton.Cancel):
            editor.close()
        self.assertTrue(editor.isVisible())
        self.assertEqual(editor.project.node('start').text, 'Unsaved work')
        editor.dirty = False
        editor.close()

    def test_failed_preview_removes_temporary_export_and_reports_error(self):
        from PySide6.QtTest import QTest
        from exp_runtime.creator import export_project
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        try:
            with tempfile.TemporaryDirectory() as temporary:
                editor.project.library = temporary
                missing = str(Path(temporary) / 'missing-python')
                with patch('exp_runtime.creator.ui.sys.executable', missing), patch.object(editor, 'error') as error, \
                        patch('exp_runtime.creator.ui.export_project', wraps=export_project) as export:
                    editor.preview()
                    export.assert_called_once()
                    # FailedToStart may clean up synchronously on Windows.
                    staging = Path(export.call_args.args[1]).parent
                    for _ in range(100):
                        if editor.preview_process is None:
                            break
                        QTest.qWait(20)
                    self.assertIsNone(editor.preview_process)
                    self.assertIsNone(editor.preview_directory)
                    self.assertFalse(staging.exists())
                    error.assert_called_once()
        finally:
            editor.close()

    def test_export_does_not_overwrite_after_adding_an_extension_without_confirmation(self):
        from PySide6.QtWidgets import QMessageBox
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        try:
            with tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary) / 'existing.exp'
                path.write_bytes(b'keep previous export')
                with patch('exp_runtime.creator.ui.QFileDialog.getSaveFileName',
                           return_value=(str(path.with_suffix('')), '')), patch(
                        'exp_runtime.creator.ui.QMessageBox.question', return_value=QMessageBox.StandardButton.No):
                    editor.export()
                self.assertEqual(path.read_bytes(), b'keep previous export')
        finally:
            editor.close()


@unittest.skipUnless(HAS_QT, 'Install the creator extra to test the optional Qt editor')
class CreatorInspectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from qt_app import qt_app
        cls.app = qt_app()

    def test_every_node_kind_opens_in_the_inspector_with_its_fields(self):
        from PySide6.QtWidgets import QTextEdit
        from exp_runtime.creator.model import KINDS
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        editor.show()
        try:
            for kind in KINDS:
                if kind == 'native':
                    continue
                with self.subTest(kind=kind):
                    editor.add_node(kind)
                    self.app.processEvents()
                    self.assertEqual(editor.project.node(editor.selected).kind, kind)
                    text = editor.inspector.findChild(QTextEdit, 'story_text')
                    wanted = kind in ('dialogue', 'choice', 'title', 'message', 'notice', 'scene_label', 'word_game',
                                      'set_text', 'text_default', 'character_name', 'picker', 'faceplace',
                                      'faceplace_post', 'faceplace_link', 'tree_node', 'tree_result', 'append_text',
                                      'quest', 'journal_updated', 'story_object')
                    self.assertEqual(text is not None, wanted)
        finally:
            editor.dirty = False
            editor.close()

    def test_an_answer_takes_a_detail_line(self):
        # Creator catch-up Stage 2 (2026-11-17): a smaller line under an answer, as Where to?'s opening hours.
        from PySide6.QtWidgets import QLineEdit
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        editor.show()
        try:
            editor.add_node('choice')
            self.app.processEvents()
            detail = editor.inspector.findChild(QLineEdit, 'detail_0')
            self.assertIsNotNone(detail)
            detail.setText('Open 9 to 9'); detail.textEdited.emit('Open 9 to 9')
            self.assertEqual(editor.project.node(editor.selected).options[0].detail, 'Open 9 to 9')
        finally:
            editor.dirty = False
            editor.close()

    def test_the_stat_changes_preset_fills_a_message(self):
        from unittest import mock
        from PySide6.QtWidgets import QDialog, QPushButton
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        editor.show()
        try:
            editor.project.journal = [dict(label='Looks', key=501, prefix='')]
            editor.add_node('message')
            self.app.processEvents()
            button = next(b for b in editor.inspector.findChildren(QPushButton) if b.text() == 'Fill with stat changes…')
            with mock.patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
                button.click()
            node = editor.project.node(editor.selected)
            self.assertEqual((node.params['title'], node.text), ('Stat changes', 'Looks: {+prop(0, 501)}'))
        finally:
            editor.dirty = False
            editor.close()

    def test_optional_art_keeps_a_mapping_whose_add_on_isnt_here(self):
        from unittest import mock
        from io import BytesIO
        from PIL import Image
        from PySide6.QtWidgets import QDialog
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        editor.show()
        try:
            data = BytesIO(); Image.new('RGB', (8, 8)).save(data, format='PNG')
            picture = editor.project.add_image('Beach', data.getvalue())
            editor.project.optional_art = {'shsdsi': {str(picture.id): 26001}}
            with mock.patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
                editor.optional_art()
            self.assertEqual(editor.project.optional_art, {'shsdsi': {str(picture.id): 26001}})
        finally:
            editor.dirty = False
            editor.close()

    def test_the_calendar_panel_makes_a_term_with_free_time(self):
        # Creator catch-up Stage 3 (owner, 2026-11-17): calendars, their events and the Free time preset.
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).parent))
        from test_creator_calendar import story
        from exp_runtime.creator.calendar_panel import CalendarDialog
        from exp_runtime.creator.compiler import compile_project
        project = story()
        project.calendars = []
        dialog = CalendarDialog(project)
        dialog.show()
        try:
            dialog.add_calendar()
            dialog.after.setCurrentIndex(dialog.after.findData('after'))
            dialog.add_event()
            dialog.table.cellWidget(0, 0).setText('Class')
            dialog.table.cellWidget(0, 1).setCurrentIndex(dialog.table.cellWidget(0, 1).findData('class'))
            dialog.free_time()
            self.app.processEvents()
            self.assertTrue(dialog.save_current(), dialog.error.text())
            self.assertEqual([e['name'] for e in dialog.value[0]['events']], ['Class', 'Free time'])
            self.assertEqual(len(dialog.nodes), 4)
            project.calendars, project.nodes = dialog.value, project.nodes + dialog.nodes
            compile_project(project)                                    # the panel's term and preset compile
            dialog.table.cellWidget(0, 3).setText('13/45')
            self.assertFalse(dialog.save_current())
            self.assertIn('date', dialog.error.text())
        finally:
            dialog.close()

    def test_the_quest_journal_dialog_keeps_its_stats(self):
        from unittest import mock
        from PySide6.QtWidgets import QDialog
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        editor.show()
        try:
            editor.project.journal = [dict(label='Money', key=500, prefix='$')]
            with mock.patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
                editor.quest_journal()
            self.assertEqual(editor.project.journal, [dict(label='Money', key=500, prefix='$')])
        finally:
            editor.dirty = False
            editor.close()


if __name__ == '__main__':
    unittest.main()

@unittest.skipUnless(HAS_QT, 'Install the creator extra to test the optional Qt editor')
class CreatorExpandedUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from qt_app import qt_app
        cls.app = qt_app()

    def test_all_node_inspectors_and_structured_settings_render(self):
        from exp_runtime.creator.ui import Editor
        from exp_runtime.creator.features import DEFAULTS
        from exp_runtime.creator.panels import RecordDialog, TranslationsDialog
        editor = Editor(discover_library=False)
        try:
            for kind, defaults in DEFAULTS.items():
                if kind == 'native': continue
                editor.add_node(kind)
                self.app.processEvents()
                self.assertIsNotNone(editor.inspector.widget())
                dialog = RecordDialog(defaults, editor)
                dialog.accept()
                self.assertEqual(dialog.value, defaults)
            translation = TranslationsDialog(editor.project, editor)
            self.assertGreater(translation.table.rowCount(), 10)
            translation.reject()
        finally:
            editor.dirty = False; editor.close()

    def test_story_corrections_dialog_keeps_the_line_as_written_beside_its_fix(self):
        # (owner, 2026-12-17: an episode's own Story Corrections, resource 11)
        from exp_runtime.creator.ui import Editor
        from exp_runtime.creator.panels import CorrectionsDialog
        editor = Editor(discover_library=False)
        try:
            editor.set_node('text', 'Hello their.')
            key = f'node.{editor.selected}.text'
            editor.project.corrections = {'node.gone.text': ['Old.', 'New.']}
            dialog = CorrectionsDialog(editor.project, editor)
            row = list(dialog.fields).index(key)
            self.assertEqual(dialog.table.item(row, 1).text(), 'Hello their.')
            dialog.table.item(row, 2).setText('Hello there.')
            dialog.accept()
            self.assertEqual(dialog.corrections, {'node.gone.text': ['Old.', 'New.'], key: ['Hello their.', 'Hello there.']})
            editor.project.corrections = dialog.corrections
            again = CorrectionsDialog(editor.project, editor)
            self.assertEqual(again.table.item(row, 2).text(), 'Hello there.')
            again.reject()
        finally:
            editor.dirty = False; editor.close()

    def test_continue_a_series_takes_an_earlier_parts_numbers_and_name(self):
        from exp_runtime.creator import compile_project
        from exp_runtime.creator.model import Project, save_project
        from exp_runtime.creator.ui import Editor, QFileDialog, QMessageBox
        editor = Editor(Project(title='Next', pack_id=17000), discover_library=False)
        first = Project(title='First', pack_id=14321, episode_id=3, series='Night School')
        with tempfile.TemporaryDirectory() as directory:
            saved, exported, other = (Path(directory) / name for name in ('a.expproj', 'a.exp', 'cod.expproj'))
            save_project(first, saved)
            exported.write_bytes(compile_project(first))
            save_project(Project(pack_id=14000, game='cod'), other)
            numbers = lambda: (editor.project.pack_id, editor.project.episode_id, editor.project.series, editor.project.title)
            try:
                for path in (saved, exported):
                    with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path), '')):
                        editor.continue_series()
                    self.assertEqual(numbers(), (14321, 4, 'Night School', 'Next'))
                    self.assertEqual(editor.series.text(), 'Night School')
                    editor.undo()
                    self.assertEqual(numbers(), (17000, 1, '', 'Next'))
                    self.assertEqual(editor.series.text(), '')
                with (patch.object(QFileDialog, 'getOpenFileName', return_value=(str(other), '')),
                      patch.object(QMessageBox, 'warning') as shown):
                    editor.continue_series()
                    self.assertIn('same game', shown.call_args.args[2])
                self.assertEqual(numbers(), (17000, 1, '', 'Next'))
            finally:
                editor.dirty = False; editor.close()

    def test_autosave_copy_paste_layout_and_search_preserve_work(self):
        from exp_runtime.creator.ui import Editor
        from exp_runtime.creator.editing import Recovery
        editor = Editor(discover_library=False)
        with tempfile.TemporaryDirectory() as directory:
            editor.recovery = Recovery(Path(directory) / 'nested')
            try:
                editor.set_node('text', 'Find this dialogue')
                editor.autosave()
                self.assertEqual(Recovery.read(editor.recovery.path)[0], editor.project)
                editor.copy(); editor.paste()
                self.assertEqual(len(editor.project.nodes), 3)
                editor.arrange(); editor.search('Find this')
                self.assertEqual(editor.project.node(editor.selected).text, 'Find this dialogue')
            finally:
                editor.dirty = False; editor.close()
            self.assertFalse(editor.recovery.path.exists())
