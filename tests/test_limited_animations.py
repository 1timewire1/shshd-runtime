"""General's Limited Animations (2026-12-04, for an e-ink display; motion.py, reference/LIMITED_ANIMATIONS_PLAN.md): one
switch, off by default, that shows each element in its final state at once, while the clocks a script or a player
depends on keep running."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from exp_runtime import emoticon_effects, motion
from exp_runtime.dialogue_animation import CONTINUE_MS, DialogueAnimation, DialoguePortrait
from exp_runtime.hd_choice import SELECT_MS, fly_off, fly_on, panel_alpha
from exp_runtime.menu import SHARED_PREFERENCES, accepted_preferences, preference_defaults, shared_preference
from exp_runtime.runtime import Session
from exp_runtime.ui_assets import Rect
from test_runtime import Resources, host_call, text_words
from test_vm import program


class HelperTests(unittest.TestCase):
    def test_off_by_default_and_switched_for_a_block(self):
        self.assertFalse(motion.reduced())
        self.assertEqual(motion.settled(.25), .25)
        with motion.limited():
            self.assertTrue(motion.reduced())
            self.assertEqual(motion.settled(.25), 1.)
            self.assertEqual(motion.settled(.25, final=0.), 0.)
            with motion.limited(False):
                self.assertFalse(motion.reduced())
            self.assertTrue(motion.reduced())
        self.assertFalse(motion.reduced())

    def test_set_reduced_says_whether_it_changed(self):
        self.addCleanup(motion.set_reduced, False)
        self.assertTrue(motion.set_reduced(True))
        self.assertFalse(motion.set_reduced(True))
        self.assertTrue(motion.set_reduced(0))
        self.assertFalse(motion.reduced())


class SettingTests(unittest.TestCase):
    def test_a_shared_switch_off_by_default_and_kept_per_device(self):
        self.assertIs(SHARED_PREFERENCES['limited_animations'], bool)
        self.assertIs(preference_defaults()['limited_animations'], False)
        self.assertTrue(shared_preference('limited_animations', True))
        self.assertFalse(shared_preference('limited_animations', 'on'))
        self.assertEqual(accepted_preferences(dict(limited_animations=True)), dict(limited_animations=True))

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_displays_row_and_the_sync_leaves_it_on_its_device(self):
        from exp_runtime.desktop_pause_hd import LIMITED_ANIMATIONS_LABEL, HdPauseMenu
        from exp_runtime.sync_flow import DEVICE_OPTIONS
        self.assertIn('limited_animations', DEVICE_OPTIONS)
        rows = HdPauseMenu.option_rows(SimpleNamespace(SWITCH_LABELS=HdPauseMenu.SWITCH_LABELS), 'display',
                                       dict(autoplay=False, limited_animations=False, text_animation='Letters'), {})
        self.assertIn(('switch', LIMITED_ANIMATIONS_LABEL, 'limited_animations'), rows)     # (Display's since 3.70)
        self.assertEqual([key for *_, key in rows], ['limited_animations', 'text_animation'])

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_the_app_follows_its_state_or_its_preferences(self):
        from exp_runtime.application import Application
        self.addCleanup(motion.set_reduced, False)
        app = Application.__new__(Application)
        app.state = None
        app.settings = SimpleNamespace(preferences=dict(limited_animations=True))
        app.sync_motion()
        self.assertTrue(motion.reduced())               # the chooser: the app's preferences
        app.state = SimpleNamespace(limited_animations=False)
        app.apply_limited_animations()
        self.assertFalse(motion.reduced())              # a library open: its state


def portrait_line(expression=0, initial=0, mode=1, wobble=False, relationship=None):
    return dict(text='Hello there, this is the line.', page_start=0, visible_character_id=0, presentation_mode=mode,
                theme=1, expression=expression, initial_expression=initial, box_wobble=wobble,
                relationship=relationship)


VARIANTS = {0: [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]}


class DialogueTests(unittest.TestCase):
    def test_reduce_leaves_a_new_speakers_line_final_from_its_first_frame(self):
        for wobble in (False, True):
            motion_ = DialogueAnimation.start(portrait_line(wobble=wobble), VARIANTS).set_text('letters').reduce()
            motion_.validate()
            box = Rect(10, 300, 300, 120)
            self.assertEqual(motion_.portrait_scale, 1.)                # the ring is in
            self.assertEqual(motion_.previous_scale, 0.)                # nobody leaving
            self.assertEqual(motion_.box_rect(box, Rect(0, 200, 80, 80)), box)     # no travel, no expand
            self.assertEqual((motion_.box_scale, motion_.box_rotation, motion_.box_alpha), (1., 0., 255))
            self.assertEqual(motion_.name_alpha, 255)
            self.assertTrue(motion_.complete)                            # the text is out
            self.assertEqual(motion_.revealed, motion_.text_length)
            self.assertEqual(motion_.continue_scale, 1.)
            # ...and its clock runs on from where the text would have started, so Autoplay still waits the letters' time
            self.assertEqual(motion_.text_mode, 'instant')
            self.assertLess(motion_.elapsed_ms, motion_.letters_end_ms)
            motion_.tick(16)
            self.assertEqual((motion_.portrait_scale, motion_.name_alpha, motion_.continue_scale), (1., 255, 1.))

    def test_an_expression_change_is_already_crossfaded_and_its_effects_over(self):
        motion_ = DialogueAnimation.start(portrait_line(expression=6, initial=0), VARIANTS).reduce()
        motion_.validate()
        self.assertEqual(motion_.displayed_portrait, motion_.portrait)
        self.assertEqual(motion_.expression_alphas, (0, 255))
        from exp_runtime.portrait_effects import ball_alpha, starburst
        self.assertIsNone(starburst(motion_.expression_changed_ms))
        self.assertEqual(ball_alpha(6, motion_.expression_changed_ms), 0.)
        motion_.tick(16)                                                # (no transition starts later either)
        self.assertEqual(motion_.expression_alphas, (0, 255))

    def test_a_page_turn_is_final_at_once_too(self):
        motion_ = DialogueAnimation.start(portrait_line(), VARIANTS).reduce()
        motion_.next_page(12)
        self.assertFalse(motion_.complete)
        motion_.set_text('wipe', [300]).reduce()
        self.assertTrue(motion_.complete)
        self.assertIsNone(motion_.wipe_edges())
        self.assertEqual(motion_.continue_ms, CONTINUE_MS)
        motion_.validate()

    def session(self):
        words, (first, second) = text_words('The first line of the page.', 'Next.')
        resources = Resources(program(*host_call(13, first, 0), *host_call(13, second, 0), 0x33, words=words))
        session = Session(resources)
        session.advance()
        return session

    def test_the_session_reduces_each_page_and_a_tap_moves_on(self):
        with motion.limited():
            session = self.session()
            line = session.pending
            animation = session.engine.dialogue_animation
            self.assertTrue(animation.complete)                          # out before any tick
            self.assertEqual(animation.text_mode, 'instant')
            session.answer()                                             # one tap: the next line, not "finish"
            self.assertIsNot(session.pending, line)
            self.assertTrue(session.engine.dialogue_animation.complete)
        plain = self.session()
        self.assertFalse(plain.engine.dialogue_animation.complete)       # off: as before

    def test_a_reduced_page_saves_and_loads(self):
        with motion.limited():
            session = self.session()
        restored = Session.from_snapshot(session.resources, session.snapshot())
        self.assertTrue(restored.engine.dialogue_animation.complete)


    def test_a_line_saved_before_its_first_tick_loads_with_its_expression(self):
        # (2026-12-27: an Undo save, or leaving the app, in the first frame of a line with an expression made a save that
        # refused to load: "Dialogue expression does not match its portrait history")
        from test_dialogue_lifecycle import story
        with motion.limited():
            session = story(lambda ref, *_: host_call(13, ref, 1, 2))
        self.assertEqual(session.engine.dialogue_history.expressions, {1: 2})
        self.assertEqual(Session.from_snapshot(session.resources, session.snapshot()).snapshot(), session.snapshot())
        # one saved by v1.2.1 or v1.2.2 loads too
        old = session.snapshot()
        old['engine']['dialogue_history']['expressions'] = {'1': 0}
        restored = Session.from_snapshot(session.resources, json.loads(json.dumps(old)))
        self.assertEqual(restored.engine.dialogue_history.expressions, {1: 2})


class ChoiceAndEmoticonTests(unittest.TestCase):
    def test_choice_labels_are_home_and_the_panel_whole_then_gone(self):
        with motion.limited():
            self.assertEqual((fly_on(3, 0.), fly_off(0, 1, 0.)), (1., 1.))
            self.assertEqual(panel_alpha(0), 1.)
            self.assertEqual(panel_alpha(0, SELECT_MS - 1), 1.)          # the tapped row's highlight
            self.assertEqual(panel_alpha(0, SELECT_MS), 0.)
        self.assertLess(fly_on(3, 0.), 1.)
        self.assertLess(panel_alpha(0), 1.)

    def test_each_emoticon_has_one_still_picture(self):
        for effect in emoticon_effects.EFFECTS:
            still = emoticon_effects.still(effect)
            self.assertTrue(still, effect)
            self.assertTrue(all(sprite.effect == effect and sprite.alpha == 1 for sprite in still))
        self.assertEqual(emoticon_effects.still(99), [])


class NothingWaitsUnseenTests(unittest.TestCase):
    """What isn't drawn holds no tap back (audit SCR-6, 8, 9, MNU-4, 2026-12-30)."""

    def test_the_word_quizs_new_words_take_a_tap_as_soon_as_they_show(self):
        from exp_runtime.minigames import WordGame
        from exp_runtime.randomness import Random48
        for limited, taken in ((False, -1), (True, 0)):
            random = Random48()
            game = WordGame(['a', 'b'], ['c', 'd', 'e'], 20000, 0, 20000, 0, hd=True, entry_ms=0)
            game.deal(random)
            with motion.limited(limited):
                game.pick(0, random)
                for ms in (100, 300):
                    game.tick(ms, random)
                game.pick(1, random)
                self.assertEqual(game.selected, -1)                      # (the old words are gone: nothing to tap yet)
                game.tick(200, random)
                game.pick(0, random)
                self.assertEqual(game.selected, taken)
                game.validate()
                if limited:
                    game.tick(100, random)
                    self.assertEqual((game.selected, game.fly_off_ms, game.round), (-1, 500, 2))    # and it counts as any

    def test_a_title_card_drawn_whole_closes_at_the_first_tap(self):
        from exp_runtime.title_screen import TitleScreen
        for limited in (False, True):
            card = TitleScreen()
            with motion.limited(limited):
                card.tick(40)
                self.assertIs(card.acknowledge(), limited)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_the_hd_menus_windows_and_fades(self):
        from unittest.mock import Mock
        from exp_runtime.application_hd import HdShell
        from exp_runtime.desktop_pause import PAUSE_OPEN_MS

        def shell(**more):
            made = HdShell.__new__(HdShell)
            made.stage, made.age, made.fade, made.pause_open, made.was_covered = 'main', 0.0, None, False, False
            made.stack, made.windows = SimpleNamespace(stack=[]), SimpleNamespace(hits=['button'], up_next=None)
            made.main = SimpleNamespace(hits=['menu'], ready=True, tick=lambda seconds: None, start=lambda **_: None)
            made.app = SimpleNamespace(screen='main', _attempt=lambda then: then())
            made.__dict__.update(more)
            return made
        for limited in (False, True):
            with motion.limited(limited):
                window = shell(stack=SimpleNamespace(stack=[1], current=1), window_ms=0)
                window.tick(.016)
                self.assertEqual(window.hits(), ['button'] if limited else [])
                closed = shell(leaving=(None, 0.0))
                closed.tick(.016)
                self.assertEqual(closed.hits(), ['menu'] if limited else [])
                # Cause of Death's way in: its first screen stays its second, then the menu, and no black between.
                then = Mock()
                leaving = shell(fade=('out', -1.0, then, 1.0))
                leaving.tick(.05)
                self.assertEqual(leaving.fade_level(), 0.0)
                for _ in range(20):
                    leaving.tick(.05)
                self.assertEqual(then.call_count, int(limited))
                arrived = shell(fade=('in', -.2, None, 1.0))
                self.assertEqual(arrived.fade_level(), 1.0)
                for _ in range(5):
                    arrived.tick(.05)
                self.assertEqual(arrived.hits(), ['menu'] if limited else [])
        self.assertEqual(PAUSE_OPEN_MS, 400)


class SceneAndLoadingTests(unittest.TestCase):
    def test_the_location_pan_is_at_its_goal_at_once(self):
        from exp_runtime.location_pan import LocationPan, center_x
        pan = LocationPan()
        pan.x(1, 960, 0)
        with motion.limited():
            self.assertEqual(pan.x(3, 960, 10), center_x(3, 960))
        moving = LocationPan()
        moving.x(1, 960, 0)
        self.assertNotEqual(moving.x(3, 960, 10), center_x(3, 960))      # off: it glides

    def test_the_loading_figure_holds_one_frame(self):
        from exp_runtime.loading import LoadingScreen
        screen = LoadingScreen(blocking=True, elapsed_ms=1500)
        self.assertNotEqual(screen.animation_frame(), 23)
        with motion.limited():
            self.assertEqual({LoadingScreen(blocking=True, elapsed_ms=ms).animation_frame(ios=ios)
                              for ms in range(0, 3000, 70) for ios in (False, True)}, {23})
            screen.tick(500)                                            # (its wait still counts)
        self.assertEqual(screen.elapsed_ms, 2000)


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class ScrollAndWindowTests(unittest.TestCase):
    def test_a_flick_stops_where_the_finger_left_it(self):
        from unittest.mock import patch
        from exp_runtime import momentum
        with patch.object(momentum, 'ENABLED', True):
            def flicked():
                fling = momentum.Fling()
                for ms, value in ((0, 0.0), (20, 20.0), (40, 40.0)):
                    fling.track(value, now=ms)
                fling.release(now=40)
                return fling
            self.assertTrue(flicked().moving)
            with motion.limited():
                self.assertFalse(flicked().moving)

    def test_windows_open_whole(self):
        from exp_runtime.desktop_pause import PAUSE_OPEN_MS, pause_scale
        self.assertLess(pause_scale(0), .01)
        with motion.limited():
            self.assertEqual({pause_scale(ms) for ms in (0, PAUSE_OPEN_MS // 2, PAUSE_OPEN_MS)}, {1.})


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.desktop import Desktop
        self.addCleanup(pygame.quit)
        self.addCleanup(motion.set_reduced, False)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        words, (first, second) = text_words('Hi there, this is a longer line.', 'Next.')
        resources = Resources(program(*host_call(13, first, 0), *host_call(13, second, 0), 0x33, words=words))
        resources.library.directory = Path(temporary.name)
        self.ui = Desktop(Session(resources), audio=False)

    def test_the_pause_menus_switch_flips_it_and_shows_it(self):
        saved = []
        self.ui.on_settings = lambda: saved.append(motion.reduced())
        self.assertIs(self.ui._pause_settings()['limited_animations'], False)
        self.ui.command(('pause_toggle', 'limited_animations'))
        self.assertTrue(motion.reduced())
        self.assertEqual(saved, [True])
        self.assertIs(self.ui._pause_settings()['limited_animations'], True)

    def test_its_menus_take_a_tap_as_soon_as_they_show(self):
        from exp_runtime.desktop_pause import PAUSE_OPEN_MS
        self.ui.active = True
        for limited in (False, True):
            with motion.limited(limited):
                self.ui.open_pause(sound=False)
                self.ui.tick(16)
                self.assertEqual(self.ui.pause_elapsed_ms, PAUSE_OPEN_MS if limited else 16)
                self.ui.menu_open = False
                self.ui.notice_stack, self.ui.notice_ms = SimpleNamespace(stack=[1], current=1), 0
                self.ui.tick(16)
                self.assertEqual(self.ui.notice_ms, PAUSE_OPEN_MS if limited else 16)
                self.ui.notice_stack = None

    def test_the_continue_pill_is_expanded_at_once(self):
        renderer = self.ui.dialogue_renderer
        self.assertLess(renderer.continue_progress(self.ui.session), 1.)
        with motion.limited():
            self.assertEqual(renderer.continue_progress(self.ui.session), 1.)


if __name__ == '__main__':
    unittest.main()
