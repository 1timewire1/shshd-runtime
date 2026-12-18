"""The on-screen keyboard for typed answers and names with a controller (ROADMAP 3.74 stage 2, owner 2026-12-17:
reference/CONTROLLER_PLAN.md G1/G8): it offers only what the field accepts."""
import importlib.util
import os
import unittest
from unittest.mock import patch

from exp_runtime.onscreen_keyboard import DONE, ERASE, SHIFT, SPACE, Keyboard
from exp_runtime.text_input import MAX_NAME_LENGTH

ANDROID = dict(hd=False, allow_space=False)       # SHS's Android rule: a later capital is lowercased
IOS = dict(hd=True, allow_space=False)            # SHS HD's and CoD's: the first letter capitalized, later ones as typed


def shown(keyboard, draft):
    return {key: label for (key, _), label in zip(keyboard.keys, keyboard.labels(draft))}


def index(keyboard, name):
    return next(i for i, (key, _) in enumerate(keyboard.keys) if key == name)


class KeyboardTests(unittest.TestCase):
    def test_only_letters_and_digits_and_no_space_where_the_field_takes_none(self):
        keys = [key for key, _ in Keyboard(ANDROID).keys]
        self.assertEqual(sorted(k for k in keys if len(k) == 1), sorted('abcdefghijklmnopqrstuvwxyz0123456789'))
        self.assertNotIn(SPACE, keys)
        self.assertIn(SPACE, [key for key, _ in Keyboard(dict(ANDROID, allow_space=True)).keys])

    def test_android_rule_offers_shift_for_the_first_letter_only(self):
        keyboard = Keyboard(ANDROID)
        self.assertEqual((shown(keyboard, '')['q'], shown(keyboard, '')[SHIFT]), (('Q', True), ('Shift', True)))
        keyboard.shift = False
        self.assertEqual(shown(keyboard, '')['q'], ('q', True))                     # (a lowercase first letter is kept)
        keyboard.shift = True
        self.assertEqual((shown(keyboard, 'Al')['q'], shown(keyboard, 'Al')[SHIFT]), (('q', True), ('Shift', False)))

    def test_ios_rule_capitalizes_the_first_letter_and_offers_shift_after_it(self):
        keyboard = Keyboard(IOS)
        self.assertEqual((shown(keyboard, '')['q'], shown(keyboard, '')[SHIFT]), (('Q', True), ('Shift', False)))
        keyboard = Keyboard(IOS, 'Ip')                                              # (a prefilled field: no capital)
        self.assertEqual((shown(keyboard, 'Ip')['c'], shown(keyboard, 'Ip')[SHIFT]), (('c', True), ('Shift', True)))
        keyboard.press(index(keyboard, SHIFT), 'Ip')
        self.assertEqual(keyboard.press(index(keyboard, 'c'), 'Ip'), ('type', 'C'))   # ("EA", "MerrittBurke")
        self.assertEqual(keyboard.press(index(keyboard, 'c'), 'IpC'), ('type', 'c'))  # (Shift is one letter's)

    def test_a_full_field_dims_its_letters_and_erasing_to_empty_brings_the_capital_back(self):
        keyboard = Keyboard(ANDROID, 'x')
        full = 'a' * MAX_NAME_LENGTH
        labels = shown(keyboard, full)
        self.assertFalse(labels['q'][1] or labels['1'][1])
        self.assertTrue(labels[ERASE][1] and labels[DONE][1])
        self.assertIsNone(keyboard.press(index(keyboard, 'q'), full))
        self.assertFalse(shown(keyboard, '')[ERASE][1])
        self.assertFalse(keyboard.shift)
        self.assertEqual(keyboard.press(index(keyboard, ERASE), 'x'), (ERASE,))
        self.assertTrue(keyboard.shift)

    def test_the_highlight_wraps_across_a_row_and_steps_to_the_nearest_key_up_and_down(self):
        keyboard = Keyboard(ANDROID)
        name = lambda: keyboard.keys[keyboard.focus][0]
        self.assertEqual(name(), 'q')
        keyboard.move(-1, 0)
        self.assertEqual(name(), 'p')                                               # (wrapped)
        keyboard.move(0, -1)
        self.assertEqual(name(), '0')
        keyboard.move(0, -1)
        self.assertEqual(name(), '0')                                               # (no row above)
        keyboard.move(0, 1); keyboard.move(0, 1)
        self.assertEqual(name(), 'l')
        keyboard.move(0, 1)
        self.assertEqual(name(), ERASE)
        keyboard.move(0, 1)
        self.assertEqual(name(), DONE)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class DesktopKeyboardTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime import graphics
        self.addCleanup(pygame.quit)
        connected = patch.object(graphics, 'controller_connected', lambda: True)
        connected.start()
        self.addCleanup(connected.stop)

    def desktop(self, default=''):
        from test_text_input import DesktopInputTests
        maker = DesktopInputTests()
        maker.addCleanup = self.addCleanup
        return maker.desktop(default)

    def pad(self, ui, key):
        import pygame
        from exp_runtime.gamepad import key_event
        ui.handle_event(key_event(key, 'a'))

    def test_a_controller_types_erases_and_sends_with_the_keyboard(self):
        import pygame
        ui = self.desktop()
        ui.render()
        self.assertTrue(any(command[0] == 'osk' for _, command in ui.buttons))
        self.pad(ui, pygame.K_RETURN)                                                # Q, with the first letter's capital
        self.pad(ui, pygame.K_RIGHT)
        self.pad(ui, pygame.K_RETURN)                                                # w
        self.assertEqual(ui.session.pending.details['draft'], 'Qw')
        self.pad(ui, pygame.K_BACKSPACE)                                             # (X: erase, as ever)
        self.assertEqual(ui.session.pending.details['draft'], 'Q')
        ui.render()
        done = next(command for _, command in ui.buttons if command[0] == 'osk'
                    and ui.osk.keys[command[1]][0] == DONE)
        ui.command(done)                                                             # a tap on Done sends it
        self.assertEqual(ui.session.engine.last_input, 'Q')

    def test_the_keyboards_own_keys_still_type_and_send(self):
        import pygame
        ui = self.desktop()
        ui.render()
        ui.handle_event(pygame.event.Event(pygame.TEXTINPUT, text='Zed'))
        ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))     # (no controller: Enter sends)
        self.assertEqual(ui.session.engine.last_input, 'Zed')

    def test_a_phone_with_a_controller_keeps_its_own_keyboard_closed(self):
        from exp_runtime import graphics
        ui = self.desktop()
        with patch.object(graphics, 'touch_screen', False):                       # (another test may leave a phone's)
            ui.render()
        self.assertTrue(ui.text_input_started)                                       # (a computer: its keyboard types too)
        with patch.object(graphics, 'touch_screen', True):
            ui.render()
            self.assertFalse(ui.text_input_started)                                  # (SDL's text input = Android's keyboard)
            self.assertTrue(any(command[0] == 'osk' for _, command in ui.buttons))
            with patch.object(graphics, 'controller_connected', lambda: False):
                ui.render()
                self.assertTrue(ui.text_input_started)                               # (unplugged: the phone's keyboard again)

    def test_no_keyboard_without_a_controller_or_over_the_alert(self):
        import pygame
        from exp_runtime import graphics
        ui = self.desktop()
        ui.render()
        ui.handle_event(pygame.event.Event(pygame.TEXTINPUT, text='!'))
        ui.render()
        self.assertFalse(any(command[0] == 'osk' for _, command in ui.buttons))
        self.pad(ui, pygame.K_RETURN)                                                # confirm closes the alert
        self.assertIsNone(ui.input_error)
        with patch.object(graphics, 'controller_connected', lambda: False):
            ui.render()
        self.assertFalse(any(command[0] == 'osk' for _, command in ui.buttons))


if __name__ == '__main__':
    unittest.main()
