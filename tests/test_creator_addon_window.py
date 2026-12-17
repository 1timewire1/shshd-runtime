"""shshd-runtime: the Creator's add-on window (creator/addon_window.py; CREATOR_ADDON_MAKER_PLAN.md stage 2)."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

HAS_QT = importlib.util.find_spec('PySide6') is not None


def picture(path, size=(1024, 768), colour=(30, 90, 140)):
    Image.new('RGB', size, colour).save(path)
    return path


@unittest.skipUnless(HAS_QT, 'the creator extra (PySide6) is required')
class AddonWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
        from PySide6.QtWidgets import QApplication
        from qt_app import qt_app
        cls.app = qt_app()

    def setUp(self):
        from exp_runtime.creator.addon_folder import AddonFolder
        from exp_runtime.creator.addon_window import AddonWindow
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = AddonFolder.create(self.root / 'made', 'made', 'A Made Game', 'cod')
        self.window = AddonWindow(self.folder)
        self.addCleanup(self.window.close)

    def go(self, page):
        from exp_runtime.creator.addon_window import PAGES
        self.window.pages.setCurrentRow([key for key, _ in PAGES].index(page))

    def test_files_go_in_by_page(self):
        w = self.window
        self.go('backdrop')
        w.add_paths('backdrop', [picture(self.root / 'Beach.png'), picture(self.root / 'Hall.jpg')])
        self.assertEqual(w.items.count(), 2)
        self.assertEqual(w.items.currentItem().text(), '26001 · Hall')       # (the last one added is shown)
        (self.root / 'Theme.mp3').write_bytes(b'ID3 theme')
        self.go('music')
        w.add_paths('music', [self.root / 'Theme.mp3'])
        self.assertEqual([e.name for e in self.folder.of_kind('music')], ['Theme'])
        with patch('exp_runtime.creator.addon_window.QMessageBox.warning') as warned:
            w.add_paths('music', [self.root / 'Beach.png'])                   # (a picture isn't music)
        warned.assert_called_once()
        self.assertEqual(w.check(), [])
        self.assertIn('ready to pack', w.status.text())

    def test_a_backdrop_s_slice_and_loop(self):
        w = self.window
        (self.root / 'Waves.mp3').write_bytes(b'ID3 waves')
        w.add_paths('sound', [self.root / 'Waves.mp3'])
        self.go('backdrop')
        w.add_paths('backdrop', [picture(self.root / 'Beach.png')])
        from PySide6.QtWidgets import QCheckBox, QComboBox, QSlider
        detail = w.detail_area.widget()
        detail.findChild(QCheckBox).setChecked(True)                         # (centred: 512)
        slider = detail.findChild(QSlider)
        slider.setValue(400)
        slider.sliderReleased.emit()
        self.assertEqual(self.folder.slices, {26000: 400})
        loop = [box for box in detail.findChildren(QComboBox)][0]
        loop.setCurrentIndex(loop.findData(26900))
        self.assertEqual(self.folder.manifest['ambience'], {'loops': {'26000': [26900, 0.5]}})

    def test_looks_and_settings(self):
        w = self.window
        w.add_paths('portrait', [picture(self.root / f'Ann {n}.png', (256, 256), (n * 50, 0, 0)) for n in range(2)])
        self.go('looks')
        with patch('exp_runtime.creator.addon_window.QInputDialog.getText', return_value=('Ann', True)):
            w.add_files()
        self.assertEqual(self.folder.looks, [{'name': 'Ann', 'faces': [28000] * 5}])
        from PySide6.QtWidgets import QComboBox
        faces = w.detail_area.widget().findChildren(QComboBox)
        faces[1].setCurrentIndex(faces[1].findData(28001))                    # Angry
        self.assertEqual(self.folder.looks[0]['faces'], [28000, 28001, 28000, 28000, 28000])
        self.go('backdrop')
        w.add_paths('backdrop', [picture(self.root / 'Felt.png', (768, 1024))])
        self.go('settings')
        frame = w.detail_area.widget().findChildren(QComboBox)[0]           # (the frame backdrop's)
        frame.setCurrentIndex(frame.findData(26000))
        self.assertEqual(self.folder.manifest['frame_backdrop'], 26000)
        data, manifest, _ = self.folder.pack()
        self.assertEqual(manifest['look_banks'], {'spec': 26998, 'base': 30000})
        self.assertEqual(w.check(), [])

    def test_the_speakers_page_and_a_look_s_speaker_type(self):
        # G3 (GENDER_KEY_PLAN.md, owner 2026-12-10): who its people are, for SHS HD's look over Cause of Death.
        from PySide6.QtWidgets import QComboBox, QPushButton
        w = self.window
        w.add_paths('portrait', [picture(self.root / f'Ann {n}.png', (256, 256), (n * 50, 0, 0)) for n in range(2)])
        self.go('looks')
        with patch('exp_runtime.creator.addon_window.QInputDialog.getText', return_value=('Ann', True)):
            w.add_files()
        kind = w.detail_area.widget().findChildren(QComboBox)[-1]           # (after the five faces)
        kind.setCurrentIndex(kind.findData('pink'))
        self.assertEqual(self.folder.look_type(0), 'pink')
        self.go('speakers')
        with patch('exp_runtime.creator.addon_window.QInputDialog.getText', return_value=('Radio', True)):
            w.add_speaker_name()
        self.assertEqual(self.folder.speakers['names'], {'Radio': 'person'})
        boxes = w.detail_area.widget().findChildren(QComboBox)
        self.assertEqual([box.currentData() for box in boxes], ['pink', 'person'])
        boxes[1].setCurrentIndex(boxes[1].findData('gray'))
        self.assertEqual(self.folder.speakers['names'], {'Radio': 'gray'})
        remove = [b for b in w.detail_area.widget().findChildren(QPushButton) if b.text() == 'Remove'][0]
        remove.click()
        self.assertEqual(self.folder.speakers, {'looks': {'Ann': 'pink'}})
        self.go('portrait')                                                 # (a portrait in a look takes the look's)
        self.assertEqual(len(w.detail_area.widget().findChildren(QComboBox)), 0)
        w.items.setCurrentRow(1)
        alone = w.detail_area.widget().findChildren(QComboBox)
        alone[0].setCurrentIndex(alone[0].findData('gray'))
        self.assertEqual(self.folder.speakers['pictures'], {'28001': 'gray'})
        self.assertEqual(w.check(), [])

    def test_the_skin_page_starts_a_skin(self):
        from PySide6.QtWidgets import QLabel, QPushButton
        w = self.window
        self.go('skin')
        start = next(b for b in w.detail_area.widget().findChildren(QPushButton) if b.text() == 'Start a skin')
        start.click()
        self.assertTrue(self.folder.skin)
        self.assertIsNotNone(w.skin_preview.pixmap())                       # (the sketch of a line)
        self.assertFalse(w.skin_preview.pixmap().isNull())
        w.skin_set(('pill_label',), 'Next')
        self.assertEqual(self.folder.skin['pill_label'], 'Next')
        self.assertIn('the skin\'s ring', w.uses(self.folder.skin['ring']))
        self.assertEqual(w.check(), [])
        project = w.skin_test_episode.__func__                               # (needs a library: made in skin_e2e)
        self.assertTrue(callable(project))

    def test_the_rounds_page(self):
        from PySide6.QtWidgets import QPushButton
        w = self.window
        self.go('rounds')
        next(b for b in w.detail_area.widget().findChildren(QPushButton) if b.text() == 'Start rounds').click()
        page = w.rounds_page
        page.new_scene(str(picture(self.root / 'Hall.png')), 'Hall')
        Image.new('RGBA', (30, 20), (200, 0, 0, 255)).save(self.root / 'Cup.png')
        Image.new('RGBA', (20, 30), (0, 200, 0, 255)).save(self.root / 'Pen.png')
        page.add_objects([str(self.root / 'Cup.png'), str(self.root / 'Pen.png')])
        self.assertEqual(page.objects.count(), 2)
        self.assertEqual(len(page.items), 2)
        page.items[0].setPos(100, 120)
        page.moved(0, page.items[0].pos())
        self.assertEqual(self.folder.rounds['scenes']['Hall']['objects'][0]['at'], [100, 120])
        page.new_round('The Hall')
        self.assertEqual(page.rounds.count(), 1)
        from PySide6.QtCore import Qt
        page.always.item(1).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(self.folder.rounds['rounds'][0]['always'], [1])
        self.folder.set_rules(list_size=2, to_find=2)
        self.assertEqual(w.check(), [])
        self.assertIn('Hall\'s Cup', w.uses(self.folder.rounds['scenes']['Hall']['objects'][0]['picture']))

    def test_the_help_page(self):
        """Help pages (ADDON_HELP_PLAN.md stage 6): starter drafts, typing kept on switching pages, the input preview."""
        from PySide6.QtWidgets import QPushButton
        from exp_runtime.creator.addon_help_page import HelpPage
        w = self.window
        self.go('help')
        page = w.detail_area.widget()
        self.assertIsInstance(page, HelpPage)
        next(b for b in page.findChildren(QPushButton) if b.text() == 'Start with the usual pages').click()
        self.assertEqual(page.list.count(), 3)
        page.body.setPlainText('{Tap} the ~game~ logo, then {glow}.')
        page.input.setCurrentIndex(2)                                       # (a controller)
        self.assertTrue(page.shown.text().startswith('Press A the A Made Game logo, then {glow}.'))
        self.assertIn('Not read: {glow}', page.shown.text())
        page.list.setCurrentRow(1)                                          # (the text typed on page 0 is kept)
        self.assertEqual(self.folder.help[0]['body'], '{Tap} the ~game~ logo, then {glow}.')
        page.title.setText('Buttons')
        page.title.editingFinished.emit()
        self.assertEqual(self.folder.help[1]['title'], 'Buttons')
        self.assertEqual(page.list.item(1).text(), 'Buttons')
        next(b for b in page.findChildren(QPushButton) if b.text() == 'Up').click()
        self.assertEqual([p['title'] for p in self.folder.help], ['Buttons', 'How to Play', 'About'])
        page.body.setPlainText('Typed before packing.')
        w.save_typing()
        self.assertEqual(self.folder.help[0]['body'], 'Typed before packing.')

    def test_removing_asks_and_says_what_goes(self):
        w = self.window
        self.go('backdrop')
        w.add_paths('backdrop', [picture(self.root / 'Felt.png', (768, 1024))])
        self.folder.set_frame_backdrop(26000)
        from PySide6.QtWidgets import QMessageBox
        with patch('exp_runtime.creator.addon_window.QMessageBox.question',
                   return_value=QMessageBox.StandardButton.Yes) as asked:
            w.remove_item()
        self.assertIn('the frame backdrop', asked.call_args[0][2])
        self.assertEqual(self.folder.entries, {})
        self.assertNotIn('frame_backdrop', self.folder.manifest)

    def test_the_editor_opens_it(self):
        from exp_runtime.creator.ui import Editor
        editor = Editor(discover_library=False)
        self.addCleanup(editor.close)
        from PySide6.QtGui import QAction
        texts = [action.text() for action in editor.findChildren(QAction)]
        self.assertIn('New add-on…', texts)
        self.assertIn('Open add-on…', texts)
        with patch('exp_runtime.creator.ui.QFileDialog.getExistingDirectory', return_value=str(self.root / 'made')):
            editor.open_addon()
        self.assertEqual(len(editor.addon_windows), 1)
        self.assertEqual(editor.addon_windows[0].folder.addon_id, 'made')
        editor.addon_windows[0].close()

    def test_the_editor_moves_an_episode_s_files(self):
        from PySide6.QtWidgets import QMessageBox
        from exp_runtime.creator.ui import Editor
        from test_creator_move_to_addon import story
        project, n = story()
        editor = Editor(project, discover_library=False)
        self.addCleanup(lambda: (setattr(editor, 'dirty', False), editor.close()))   # (no "save changes?" prompt)
        with patch('exp_runtime.creator.ui.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes),                 patch('exp_runtime.creator.ui.QMessageBox.information') as told:
            report = editor.move_to_addon(str(self.root / 'made'))
        self.assertEqual(len(report['moved']), 4)
        self.assertIn('Moved 4 file(s)', told.call_args[0][2])
        self.assertTrue(all(asset.addon == 'made' for asset in editor.project.assets))
        editor.undo()                                                        # (the episode's files come back)
        self.assertTrue(all(asset.data is not None for asset in editor.project.assets))


if __name__ == '__main__':
    unittest.main()
