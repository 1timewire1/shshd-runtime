"""The Decision Tree and Faceplace wall with a controller or the keyboard (ROADMAP 3.74 stage 5,
reference/CONTROLLER_PLAN.md G6): a highlight over the scenes, Rewind / Fast Forward and the wall's links."""
import os
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame


class Panels:
    """The side panels as drawn: a tree on the left with Rewind, two scenes and Fast Forward; a wall with one link."""
    def __init__(self, current, other):
        self.tree_rect, self.wall_rect = pygame.Rect(0, 0, 300, 700), pygame.Rect(1000, 0, 300, 700)
        self.tree_scale = self.wall_scale = 1.0
        self.tree_targets = [(pygame.Rect(0, 0, 300, 40), ('rewind',)),
                             (pygame.Rect(120, 200, 60, 60), ('node', current)),
                             (pygame.Rect(120, 400, 60, 60), ('node', other)),
                             (pygame.Rect(0, 660, 300, 40), ('forward',))]
        self.wall_targets = [(pygame.Rect(1010, 300, 280, 80), 'https://example.test/post')]
        self.scrolled, self.zoomed = [], []

    @staticmethod
    def available():
        return True

    def scroll_tree(self, points, across=0.0):
        self.scrolled.append(('tree', points, across))

    def scroll_wall(self, points):
        self.scrolled.append(('wall', points))

    def zoom_tree(self, notches, position):
        self.zoomed.append((notches, position))


class PanelKeysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def setUp(self):
        from exp_runtime.desktop import Desktop
        self.current, self.other = object(), object()
        ui = self.ui = Desktop.__new__(Desktop)
        ui.side_panels = self.panels = Panels(self.current, self.other)
        ui.session = SimpleNamespace(engine=SimpleNamespace(dt_view=SimpleNamespace(current=self.current)))
        ui.panels_open, ui.panels_progress, ui.panels_overlay = True, 1.0, False
        ui.menu_open, ui.error = False, None
        self.warps, self.links = [], []
        ui._tree_target, ui._wall_link = self.warps.append, self.links.append
        ui._menu_sound = lambda: None

    def key(self, key, pad=None):
        from exp_runtime.gamepad import key_event
        return self.ui._panels_beside_event(key_event(key, pad) if pad else pygame.event.Event(pygame.KEYDOWN, key=key))

    def test_back_hands_a_controller_the_panels_on_the_current_scene(self):
        self.assertFalse(self.key(pygame.K_RETURN, 'south'))          # (the story's, until Back)
        self.assertTrue(self.key(pygame.K_TAB, 'back'))
        self.assertEqual(self.ui.panel_focus[0], ('tree', ('node', self.current)))
        self.key(pygame.K_DOWN, 'down')
        self.assertEqual(self.ui.panel_focus[0], ('tree', ('node', self.other)))
        self.key(pygame.K_RETURN, 'south')
        self.assertEqual(self.warps, [('node', self.other)])
        self.assertTrue(self.key(pygame.K_ESCAPE, 'east'))            # B: the story has the keys again
        self.assertFalse(self.ui.panel_keys)

    def test_the_keyboard_tab_still_closes_them(self):
        self.assertFalse(self.key(pygame.K_TAB))
        self.assertFalse(self.ui.panel_keys)

    def test_start_still_pauses(self):
        self.key(pygame.K_TAB, 'back')
        self.assertFalse(self.key(pygame.K_ESCAPE, 'start'))
        self.assertFalse(self.ui.panel_keys)

    def test_rewind_fast_forward_and_the_wall_are_reached(self):
        self.key(pygame.K_TAB, 'back')
        self.key(pygame.K_UP, 'up')
        self.assertEqual(self.ui.panel_focus[0], ('tree', ('rewind',)))
        self.key(pygame.K_RIGHT, 'right')                              # (across to the wall's post)
        self.assertEqual(self.ui.panel_focus[0], ('wall', 'https://example.test/post'))
        self.key(pygame.K_RETURN, 'south')
        self.assertEqual(self.links, ['https://example.test/post'])
        self.ui.panel_focus = (('tree', ('node', self.other)), (150, 430))
        self.key(pygame.K_DOWN, 'down')
        self.assertEqual(self.ui.panel_focus[0], ('tree', ('forward',)))

    def test_nothing_further_scrolls_and_the_shoulders_and_triggers_work(self):
        self.key(pygame.K_TAB, 'back')
        self.key(pygame.K_LEFT, 'left')                                # (nothing left of the scene: the tree scrolls)
        self.assertEqual(self.panels.scrolled, [('tree', 0, -self.ui.PANEL_KEY_SCROLL)])
        self.key(pygame.K_PAGEDOWN, 'rb')
        self.assertEqual(self.panels.scrolled[-1], ('tree', 700 * .6, 0.0))
        self.key(pygame.K_UNKNOWN, 'rt')
        self.assertEqual(self.panels.zoomed, [(1, (150, 230))])

    def test_over_the_screen_the_panels_take_the_keys(self):
        ui = self.ui
        ui.panels_open, ui.panels_overlay, ui.overlay_progress = False, True, 1.0
        from exp_runtime.gamepad import key_event
        ui._overlay_event(key_event(pygame.K_DOWN, 'down'))            # (the first press shows the highlight)
        self.assertEqual(ui.panel_focus[0], ('tree', ('node', self.current)))
        ui._overlay_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
        ui._overlay_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        self.assertEqual(self.warps, [('node', self.other)])


if __name__ == '__main__':
    unittest.main()
