"""F6 (owner, 2026-11-29; ROADMAP 3.15): Save Progress and Load Progress in the story's pause menu, under Undo, and Load
Save on the picker's New Game / Continue popup: the episode's own slot, beside the autosave."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from exp_runtime.runtime import Session
from test_runtime import Resources, branching_program


class SaveProgressInTheStory(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        from exp_runtime.desktop import Desktop
        resources = Resources(branching_program())
        resources.library.directory = Path(temporary.name)
        self.ui = Desktop(Session(resources), audio=False)
        self.ui.session.tick(250)

    def test_save_is_offered_and_load_once_a_game_is_saved(self):
        settings = self.ui._pause_settings()
        self.assertTrue(settings['save_row'])
        self.assertNotIn('load_row', settings)
        self.ui.command(('save',))
        self.assertTrue(self.ui.session.save_path.is_file())
        self.assertEqual(self.ui.message, 'Progress saved')
        self.assertTrue(self.ui._pause_settings()['load_row'])

    def test_load_goes_back_to_the_slot_fades_in_and_closes_the_menu(self):
        saved = self.ui.session.snapshot()
        self.ui.command(('save',))
        self.ui.session.answer(1)
        self.assertNotEqual(self.ui.session.snapshot(), saved)
        self.ui.menu_open = True
        self.ui.command(('load',))
        self.assertEqual(self.ui.session.snapshot(), saved)
        self.assertFalse(self.ui.menu_open)
        self.assertEqual((self.ui.fade['phase'], self.ui.message), ('in', 'Progress loaded'))

    def test_the_menu_asks_before_loading_and_before_replacing_a_save(self):
        # G3 (owner, 2026-11-29): in the game's window where there is one; F5 / F9 (no menu open) act at once
        asked = []
        self.ui._ask = lambda menu, title, message, verb, action: asked.append((title, verb, action))
        self.ui.menu_open = True
        self.ui.command(('save',))                          # nothing kept yet: saves at once
        self.assertEqual((asked, self.ui.message), ([], 'Progress saved'))
        self.ui.command(('save',))
        self.assertEqual(asked[-1][:2], ('Replace Saved Game?', 'Save'))
        self.ui.command(('load',))
        self.assertEqual(asked[-1][:2], ('Load Saved Game?', 'Load'))
        self.assertTrue(self.ui.menu_open)                  # (nothing loaded until Yes)
        asked[-1][2]()
        self.assertFalse(self.ui.menu_open)

    def test_load_starts_the_undo_chain_again(self):
        self.ui.command(('save',))
        self.ui.undo = True
        chain = Mock()
        self.ui._undo_chain = (self.ui.session.resources.record.get('id'), chain)
        self.ui.command(('load',))
        chain.clear.assert_called_once()


class LoadSaveOnThePopup(unittest.TestCase):
    def test_the_popup_offers_it_only_with_a_saved_game(self):
        from exp_runtime.desktop_episode_picker import HdEpisodePicker
        picker = HdEpisodePicker.__new__(HdEpisodePicker)
        picker.popup = {'id': 'e'}
        picker.manual_save = lambda record_id: None
        self.assertEqual([c[0] for c in picker.popup_commands()], ['new', 'continue', 'close', 'delete_save'])
        picker._manual = (None, False)
        picker.manual_save = lambda record_id: Path('slot')
        self.assertEqual([c[0] for c in picker.popup_commands()],
                         ['new', 'continue', 'close', 'load_save', 'delete_save'])

    def test_a_popup_opened_again_asks_again(self):
        # (found on User Test, 2026-11-29: the picker lives on, and a popup opened before Save Progress kept its "no")
        from exp_runtime.application import Application
        from exp_runtime.desktop_episode_picker import HdEpisodePicker
        picker = HdEpisodePicker.__new__(HdEpisodePicker)
        kept = []
        picker.manual_save = lambda record_id: bool(kept)
        picker.popup = {'id': 'e'}
        self.assertFalse(picker.has_manual_save('e'))
        kept.append(1)                                      # Save Progress, with the popup closed between
        app = SimpleNamespace(saved={'e'}, picker=picker, enter_episode=Mock())
        picker.model = SimpleNamespace(by_id={'e': {'id': 'e'}})
        picker.keyboard = False
        Application.picker_command(app, ('tile', 'e'))     # opened again from its tile
        self.assertTrue(picker.has_manual_save('e'))

    def test_load_save_opens_the_slot(self):
        from exp_runtime.application import Application
        with tempfile.TemporaryDirectory() as temporary:
            slot = Path(temporary) / 'e.shs-save.json'
            slot.write_text('{}', encoding='utf-8')
            asked = []
            app = SimpleNamespace(state=SimpleNamespace(save_path=lambda record_id: slot), enter_episode=Mock(),
                                  picker=SimpleNamespace(popup={'id': 'e'}), selected=None,
                                  shell=SimpleNamespace(confirm=lambda *args: asked.append(args)))
            app.manual_save = lambda record_id: Application.manual_save(app, record_id)
            Application.picker_command(app, ('load_save', 'e'))
            # (G3: asked first, as the pause menu's Load Progress is: the autosave's progress goes)
            title, message, verb, action = asked[0]
            self.assertEqual((title, verb), ('Load Saved Game?', 'Load'))
            app.enter_episode.assert_not_called()
            action()
            app.enter_episode.assert_called_once_with(load_path=slot)
            self.assertEqual((app.selected, app.picker.popup), ('e', None))
            slot.unlink()
            self.assertIsNone(Application.manual_save(app, 'e'))


if __name__ == '__main__':
    unittest.main()
