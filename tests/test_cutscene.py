"""Storyboard cutscenes: the clock, the session's part, the creator's nodes and the drawing."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from exp_runtime.creator import Asset, Node
from exp_runtime.creator.model import VERSION as PROJECT_VERSION
from exp_runtime.cutscene import CUTSCENE, Cutscene, moved, read_spec
from exp_runtime.runtime import SaveError, Session
from test_creator import session_for as authored_session
from test_creator_features import sequence
from test_runtime import host_call
from test_vm import program

SPEC_ID = 30000
RED, BLUE, STAMP, WHIP = 30001, 30002, 30003, 30004


def spec(**more):
    return {**dict(format='shshd-cutscene', version=1, size=[20, 40], hold=3000, skip=2000,
                   shots=[dict(image=RED, start=0, end=1000, **{'from': [0, 0, 20, 40], 'to': [20, 0, 20, 40]}),
                          dict(image=BLUE, start=2000, end=2000, **{'from': [0, 0, 20, 40], 'to': [0, 0, 20, 40]})],
                   overlays=[dict(image=STAMP, start=2000, end=2500, **{'from': [10, 20, 80, 80], 'to': [10, 20, 4, 4]})],
                   sounds=[dict(at=500, sound=WHIP), dict(at=2000, sound=WHIP + 1)]), **more}


def encoded(**more):
    return json.dumps(spec(**more)).encode('utf-8')


class ClockTests(unittest.TestCase):
    def test_it_runs_to_the_hold_and_stays(self):
        game = Cutscene.opened(SPEC_ID, encoded())
        game.tick(2999)
        self.assertFalse(game.held)
        game.tick(5000)
        self.assertTrue(game.held)
        self.assertEqual(game.elapsed_ms, 3000)
        self.assertFalse(game.finished)

    def test_a_press_jumps_to_the_skip_then_the_hold_then_ends(self):
        game = Cutscene.opened(SPEC_ID, encoded())
        game.tick(100)
        game.press()
        self.assertEqual(game.elapsed_ms, 2000)
        self.assertEqual(game.sounds, [WHIP + 1])       # the card's sound, not the one it jumped over
        game.press()
        self.assertTrue(game.held)
        self.assertFalse(game.finished)
        game.press()
        self.assertTrue(game.finished)

    def test_each_sound_plays_once_at_its_moment(self):
        game = Cutscene.opened(SPEC_ID, encoded())
        game.tick(499)
        self.assertEqual(game.sounds, [])
        game.tick(1)
        self.assertEqual(game.sounds, [WHIP])
        game.tick(5000)
        self.assertEqual(game.sounds, [WHIP, WHIP + 1])

    def test_the_music_keeps_the_clock_until_a_jump_and_never_replays_a_sound(self):
        game = Cutscene.opened(SPEC_ID, encoded(music=26900))
        self.assertEqual(game.music, 26900)
        game.sync(600)
        self.assertEqual((game.elapsed_ms, game.sounds), (600, [WHIP]))
        game.sync(400)                                  # it runs behind: the clock follows
        self.assertEqual(game.elapsed_ms, 400)
        game.sync(700)
        self.assertEqual(game.sounds, [WHIP])
        game.press()
        self.assertEqual(game.music, -1)                # the music plays on from where it was

    def test_a_window_moves_and_can_ease_out(self):
        shot = dict(start=1000, end=2000, **{'from': [0, 0, 10, 10], 'to': [100, 0, 10, 10]})
        self.assertEqual(moved(shot, 500)[0], 0)
        self.assertEqual(moved(shot, 1500)[0], 50)
        self.assertEqual(moved(shot, 9000)[0], 100)
        self.assertEqual(moved(dict(shot, ease='out'), 1500)[0], 75)

    def test_a_bad_spec_is_refused(self):
        read_spec(encoded())
        for bad in (b'not json', b'{}', encoded(hold=1000), json.dumps(dict(spec(), shots=[])).encode(),
                    json.dumps(dict(spec(), size=[0, 40])).encode(),
                    json.dumps(dict(spec(), sounds=[dict(at=5, sound=1), dict(at=1, sound=1)])).encode()):
            with self.subTest(bad=bad[:30]), self.assertRaises(ValueError):
                read_spec(bad)

    FADES = [{'start': 0, 'end': 400, 'from': 100, 'to': 0}, {'start': 2000, 'end': 2600, 'from': 0, 'to': 100}]

    def test_fades_put_black_over_it_one_after_another(self):
        """Owner, 2026-12-02 (User Test's opening fades out of its title shot): black's opacity in percent, the last one's
        `to` held after it."""
        from exp_runtime.cutscene import blackness
        spec = read_spec(encoded(fades=self.FADES))
        self.assertEqual([blackness(spec, ms) for ms in (0, 200, 400, 1999, 2300, 2600, 9000)],
                         [1, 0.5, 0, 0, 0.5, 1, 1])
        self.assertEqual(blackness(read_spec(encoded()), 2000), 0)
        for bad in ([{'start': 0, 'end': 10, 'from': 0, 'to': 101}], [{'start': 10, 'end': 5, 'from': 0, 'to': 100}],
                    [{'start': 0, 'end': 500, 'from': 0, 'to': 100}, {'start': 400, 'end': 600, 'from': 100, 'to': 0}],
                    [{'start': 0, 'end': 10, 'from': 0.5, 'to': 100}], {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_spec(encoded(fades=bad))
        with self.assertRaises(ValueError):
            read_spec(encoded(go_on=1))

    def test_go_on_is_read_from_the_spec_and_not_saved(self):
        self.assertTrue(Cutscene.opened(SPEC_ID, encoded(go_on=True)).goes_on)
        self.assertFalse(Cutscene.opened(SPEC_ID, encoded()).goes_on)
        from dataclasses import asdict
        self.assertNotIn('goes_on', asdict(Cutscene.opened(SPEC_ID, encoded(go_on=True))))

    def test_a_track_that_comes_round_again_lets_go_of_the_clock(self):
        """A looping track shorter than the hold would drag the clock back to its start: past a second behind, the
        clock runs on its own."""
        game = Cutscene.opened(SPEC_ID, encoded(music=26900))
        game.sync(2900)
        game.sync(2850)                                 # a little behind: followed
        self.assertEqual(game.elapsed_ms, 2850)
        game.sync(30)                                   # round again
        self.assertEqual((game.elapsed_ms, game.music), (2850, -1))
        game.tick(150)
        self.assertTrue(game.held)


def story():
    """Plays where the player draws cutscenes, fading out of its last press; otherwise goes straight on."""
    project = sequence(Node('q', 'cutscene_available', params={'result': 'shown'}),
                       Node('b', 'branch', params={'expression': '(shown == 1)'}, next='f', otherwise='after'),
                       Node('f', 'transition', params={'selector': 20}), Node('c', 'cutscene', params={'spec': SPEC_ID}, next='after'),
                       Node('after', text='After'))
    project.assets.append(Asset(SPEC_ID, 'spec', encoded()))
    project.assets += [Asset(resource, 'art', b'\x89PNG\r\n\x1a\n') for resource in (RED, BLUE, STAMP, WHIP, WHIP + 1)]
    return project


def session_for(project):
    session = authored_session(project)
    session.resources.read_asset = {SPEC_ID: encoded()}.__getitem__
    return session


class SessionTests(unittest.TestCase):
    def test_a_player_that_doesnt_draw_them_goes_straight_on(self):
        session = session_for(story())
        action = session.advance()
        self.assertEqual((action.name, action.details['text']), ('dialogue', 'After'))
        self.assertIsNone(session.engine.cutscene)

    def played(self):
        session = session_for(story())
        session.cutscenes = True
        return session, session.advance()

    def test_it_waits_for_its_presses_and_runs_a_queued_transition_under_itself(self):
        session, action = self.played()
        self.assertEqual(action.name, 'cutscene')
        session.tick(100)
        session.answer()
        session.answer()
        self.assertEqual(session.pending.name, 'cutscene')
        self.assertFalse(session.transitioning)
        session.answer()
        self.assertEqual(session.pending.name, 'cutscene')      # the card stays up as the blinds close
        self.assertTrue(session.transitioning)
        for _ in range(400):
            action = session.tick(50)
            if not session.transitioning:
                break
        self.assertEqual((action.name, action.details['text']), ('dialogue', 'After'))
        self.assertIsNone(session.engine.cutscene)

    def test_its_held_picture_is_the_episodes_title_card_for_the_picker(self):
        from exp_runtime import episode_thumbnails
        session = session_for(story())
        self.assertTrue(episode_thumbnails.run_to_title_card(session))
        self.assertEqual(session.pending.name, 'cutscene')
        self.assertTrue(session.engine.cutscene.held)
        self.assertFalse(session.transitioning)

    def test_it_takes_only_a_press(self):
        session, _ = self.played()
        with self.assertRaises(ValueError):
            session.answer(1)

    def test_its_sounds_go_through_the_engine(self):
        session, _ = self.played()
        session.tick(600)
        self.assertEqual(session.engine.sound_ids, [WHIP])
        self.assertEqual(session.engine.cutscene.sounds, [])

    def test_it_saves_where_it_is(self):
        session, _ = self.played()
        session.tick(700)
        state = session.snapshot()
        self.assertEqual(state['version'], 53)
        restored = Session.from_snapshot(session.resources, state)
        self.assertEqual(restored.pending.name, 'cutscene')
        self.assertEqual(restored.engine.cutscene.elapsed_ms, 700)
        self.assertIsInstance(restored.engine.cutscene, Cutscene)
        restored.answer()
        self.assertEqual(restored.engine.cutscene.elapsed_ms, 2000)

    def test_a_damaged_save_is_refused_and_an_older_one_never_had_one(self):
        session, _ = self.played()
        state = session.snapshot()
        state['engine']['cutscene']['elapsed_ms'] = 99999
        with self.assertRaises(SaveError):
            Session.from_snapshot(session.resources, state)
        plain = session_for(story())
        plain.advance()
        state = plain.snapshot()
        state['version'] = 34
        del state['engine']['cutscene']
        self.assertIsNone(Session.from_snapshot(plain.resources, state).engine.cutscene)

    def going_on(self):
        session = session_for(story())
        session.resources.read_asset = {SPEC_ID: encoded(go_on=True)}.__getitem__
        session.cutscenes = True
        session.advance()
        return session

    def test_one_that_goes_on_needs_no_press_at_its_hold(self):
        """Owner, 2026-12-02: User Test's opening cards go on by themselves, under the closing blinds queued before it."""
        session = self.going_on()
        session.tick(2999)
        self.assertFalse(session.transitioning)
        session.tick(1)
        self.assertEqual(session.pending.name, 'cutscene')
        self.assertTrue(session.transitioning)
        for _ in range(400):
            action = session.tick(50)
            if not session.transitioning:
                break
        self.assertEqual((action.name, action.details['text']), ('dialogue', 'After'))

    def test_a_press_still_skips_it_and_a_loaded_one_still_goes_on(self):
        session = self.going_on()
        session.answer()
        session.answer()                                # the skip, then the hold: on by itself from there
        session.tick(0)
        self.assertTrue(session.transitioning)
        session = self.going_on()
        session.tick(700)
        restored = Session.from_snapshot(session.resources, session.snapshot())
        self.assertIsNone(restored.engine.cutscene.goes_on)
        restored.tick(2300)
        self.assertTrue(restored.engine.cutscene.goes_on)
        self.assertTrue(restored.transitioning)

    def test_the_picker_shows_the_picture_before_a_fade_to_black(self):
        from exp_runtime import episode_thumbnails
        session = session_for(story())
        session.resources.read_asset = {SPEC_ID: encoded(fades=ClockTests.FADES[1:], hold=3000)}.__getitem__
        self.assertTrue(episode_thumbnails.run_to_title_card(session))
        self.assertEqual(session.engine.cutscene.elapsed_ms, 2000)


class CreatorTests(unittest.TestCase):
    def test_its_nodes_dont_change_the_project_format(self):
        self.assertEqual(PROJECT_VERSION, 3)

    def test_the_spec_must_be_a_resource_id(self):
        from exp_runtime.creator import ProjectError, compile_project
        with self.assertRaises(ProjectError):
            compile_project(sequence(Node('c', 'cutscene', params={'spec': -1})))

    def test_the_nodes_survive_a_save(self):
        from exp_runtime.creator.model import project_from_record, project_record
        again = project_from_record(project_record(story()))
        self.assertEqual({n.kind for n in again.nodes} >= {'cutscene_available', 'cutscene'}, True)
        self.assertEqual(next(n for n in again.nodes if n.kind == 'cutscene').params['spec'], SPEC_ID)


class PlayerTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        pygame.init()
        pygame.display.set_mode((64, 64))
        self.pygame = pygame

    def png(self, colour, size=(40, 40)):
        surface = self.pygame.Surface(size, self.pygame.SRCALPHA)
        surface.fill(colour)
        buffer = io.BytesIO()
        self.pygame.image.save(surface, buffer, 'x.png')
        return buffer.getvalue()

    def desktop(self, temporary, **more):
        from exp_runtime.desktop import Desktop
        from test_desktop import Resources
        assets = {SPEC_ID: encoded(**more), RED: self.png((200, 0, 0, 255)), BLUE: self.png((0, 0, 200, 255)),
                  STAMP: self.png((0, 200, 0, 255))}
        resources = Resources(program(*host_call(CUTSCENE, SPEC_ID), 0x33))
        resources.read_asset = assets.__getitem__
        resources.library.directory = Path(temporary)
        session = Session(resources, ephemeral=True)
        ui = Desktop(session, audio=False)
        session.advance()
        return ui, session

    def test_the_player_says_it_draws_them(self):
        with tempfile.TemporaryDirectory() as temporary:
            _, session = self.desktop(temporary)
            self.assertTrue(session.cutscenes)
            self.assertEqual(session.pending.name, 'cutscene')

    def test_it_draws_the_shot_then_the_overlay_where_it_lands(self):
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary)
            ui.cutscene_renderer.draw(session)
            canvas = ui.cutscene_renderer.canvas
            self.assertEqual(canvas.get_size(), (20, 40))
            self.assertEqual(canvas.get_at((5, 5))[:3], (200, 0, 0))
            session.tick(2000)
            ui.cutscene_renderer.draw(session)
            self.assertEqual(canvas.get_at((10, 20))[:3], (0, 200, 0))      # the stamp, cut to what shows, covers the frame
            self.assertEqual(canvas.get_at((1, 1))[:3], (0, 200, 0))
            session.tick(1000)
            ui.cutscene_renderer.draw(session)
            self.assertGreater(canvas.get_at((10, 20))[1], 150)             # landed: 4 x 4 at the centre
            self.assertEqual(canvas.get_at((1, 1))[:3], (0, 0, 200))

    def test_its_pictures_go_when_it_ends_or_the_story_waits_and_come_back(self):
        # audit SCR-10: they stayed for the rest of the story, and at the main menu.
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary)
            renderer = ui.cutscene_renderer
            renderer.draw(session)
            before = self.pygame.image.tobytes(renderer.canvas, 'RGB')
            ui._cutscene_drawn = ui._cutscene_started = session.engine.cutscene
            ui.release_pictures()
            self.assertEqual((renderer.canvas, renderer._images), (None, {}))
            self.assertTrue(ui._cutscene_waiting())                 # (its clock waits for them, as at first)
            renderer.draw(session)
            self.assertEqual(self.pygame.image.tobytes(renderer.canvas, 'RGB'), before)
            ui.active = True
            ui.tick(16)
            self.assertTrue(renderer._images)                       # (kept while it plays)
            from types import SimpleNamespace
            session.pending = SimpleNamespace(name='dialogue', details={})
            ui.session.tick = lambda *_, **__: None
            ui.tick(16)
            self.assertEqual((renderer.canvas, renderer._images), (None, {}))

    def test_a_click_presses_and_the_screen_has_no_buttons_of_its_own(self):
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary)
            ui.render()
            self.assertEqual([command for _, command in ui.buttons], [('continue',)])
            ui.command(('continue',))
            self.assertEqual(session.engine.cutscene.elapsed_ms, 2000)

    def test_autoplay_waits_for_the_hold_then_a_title_cards_time(self):
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary)
            ui.autoplay = True
            game = session.engine.cutscene
            session.tick(1000)
            ui._tick_autoplay(ui.AUTOPLAY_TITLE_WAIT_MS)
            self.assertEqual(game.elapsed_ms, 1000)         # it doesn't skip
            session.tick(5000)
            ui._tick_autoplay(ui.AUTOPLAY_TITLE_WAIT_MS - 1)
            self.assertFalse(game.finished)
            ui._tick_autoplay(1)
            self.assertTrue(game.finished)

    def test_the_named_track_keeps_the_clock(self):
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary, music=26900)
            stream = ui.music_stream
            stream.current = dict(id=26900, flag=True, start=1.25, played=0, length=30, loop=None)
            stream.paused = False
            ui._sync_cutscene()
            self.assertEqual(session.engine.cutscene.elapsed_ms, 1250)
            stream.current['id'] = 5
            session.engine.cutscene.tick(10)
            ui._sync_cutscene()
            self.assertEqual(session.engine.cutscene.elapsed_ms, 1260)      # another track, or Music off: its own clock
            stream.current = None

    def test_its_first_frame_warms_the_storys_fonts_once(self):
        """Owner, 2026-12-02 (g54): a story opening on cutscenes loaded its fonts on its first line, a second's hang
        with the music cut out; they load in the cutscene's first frame instead, whose time isn't counted."""
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary)
            with patch.object(type(ui), '_warm_story', autospec=True) as warm:
                ui.render()
                ui.tick(16)
                ui.render()
            self.assertEqual(warm.call_count, 1)

    def test_the_warm_up_loads_the_skins_faces_or_the_plain_ones(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from exp_runtime.dialogue import BODY_FONT, NARRATOR_FONT, DialogueLayout
        from exp_runtime.speaker_names import NAME_FONTS
        for skin, wanted in ((None, {BODY_FONT, NARRATOR_FONT}),
                             ({'font_names': {'body': 'B17', 'narration': 'N15', 'name': 'M18'}}, {'B17', 'N15', 'M18'})):
            layout = DialogueLayout.__new__(DialogueLayout)
            layout.resources = SimpleNamespace(dialogue_skin=lambda skin=skin: skin)
            with patch.object(DialogueLayout, 'font') as font:
                layout.warm_fonts()
            loaded = {call.args[0] for call in font.call_args_list}
            self.assertTrue(wanted <= loaded and set(NAME_FONTS.values()) <= loaded, (skin, loaded))

    def test_a_fade_draws_black_over_the_shot_and_its_overlays(self):
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary, fades=ClockTests.FADES)
            renderer = ui.cutscene_renderer
            renderer.draw(session)
            self.assertEqual(renderer.canvas.get_at((5, 5))[:3], (0, 0, 0))
            session.tick(200)
            renderer.draw(session)
            self.assertTrue(90 <= renderer.canvas.get_at((5, 5))[0] <= 110)
            session.tick(1000)
            renderer.draw(session)
            self.assertEqual(renderer.canvas.get_at((5, 5))[:3], (200, 0, 0))
            session.tick(1800)
            renderer.draw(session)
            self.assertEqual(renderer.canvas.get_at((10, 20))[:3], (0, 0, 0))       # the stamp too

    def test_it_waits_for_its_first_frame_on_the_screen(self):
        """Its first draw loads all its pictures (seconds on a phone, under the episode's loading screen): the clock and
        its music wait for that frame, and the time it took isn't counted (owner's g54, 2026-11-18)."""
        with tempfile.TemporaryDirectory() as temporary:
            ui, session = self.desktop(temporary)
            game = session.engine.cutscene
            ui.tick(500)                                     # not drawn yet
            self.assertEqual(game.elapsed_ms, 0)
            self.assertTrue(ui._cutscene_waiting())
            ui.snapshot()                                    # a saved game's picture isn't the screen
            ui.tick(500)
            self.assertEqual(game.elapsed_ms, 0)
            ui.render()
            ui.tick(2500)                                    # the frame that loaded it: let go, not counted
            self.assertEqual(game.elapsed_ms, 0)
            self.assertFalse(ui._cutscene_waiting())
            ui.tick(100)
            self.assertEqual(game.elapsed_ms, 100)


if __name__ == '__main__':
    unittest.main()


class Version2Tests(unittest.TestCase):
    """Spec version 2: taller frames (General's Aspect Ratio; reference/handoff_x360_storyboard_ratios_answers.md)."""

    def spec2(self, **more):
        return {**dict(format='shshd-cutscene', version=2, size=[36, 48], tallest=[36, 64], hold=3000, skip=2000,
                       shots=[dict(image=RED, start=0, end=0, **{'from': [0, 0, 36, 64], 'to': [0, 0, 36, 64]}),
                              dict(image=BLUE, start=1000, end=1000, fit='height', anchor=[28, 24],
                                   **{'from': [10, 0, 36, 48], 'to': [10, 0, 36, 48]})],
                       overlays=[dict(image=STAMP, start=1000, end=1000, follow=1,
                                      **{'from': [18, 24, 4, 4], 'to': [18, 24, 4, 4]}),
                                 dict(image=STAMP, start=1000, end=1000, **{'from': [18, 10, 4, 4], 'to': [18, 10, 4, 4]})],
                       sounds=[]), **more}

    def renderer(self, frame_units, **more):
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        import pygame
        pygame.init()
        self.addCleanup(pygame.quit)
        pygame.display.set_mode((10, 10))
        from exp_runtime.desktop_cutscene import CutsceneRenderer
        renderer = CutsceneRenderer(None)
        renderer._spec = read_spec(json.dumps(self.spec2(**more)).encode('utf-8'))
        renderer.frame_units = frame_units
        renderer.canvas = pygame.Surface(renderer.canvas_size())
        return renderer

    def test_version_1_is_still_read_and_version_2_is_checked(self):
        self.assertEqual(read_spec(encoded())['version'], 1)
        self.assertEqual(read_spec(json.dumps(self.spec2()).encode('utf-8'))['version'], 2)
        for bad in (dict(tallest=None), dict(tallest=[30, 64]), dict(tallest=[36, 40])):
            with self.subTest(bad), self.assertRaises(ValueError):
                read_spec(json.dumps(self.spec2(**bad)).encode('utf-8'))
        spec = self.spec2()
        spec['shots'][1].pop('anchor')
        with self.assertRaises(ValueError):
            read_spec(json.dumps(spec).encode('utf-8'))

    def test_the_canvas_is_the_frames_shape_within_what_the_spec_serves(self):
        self.assertEqual(self.renderer((384, 512)).canvas_size(), (36, 48))           # 3:4
        self.assertEqual(self.renderer((320, 320 * 16 / 9)).canvas_size(), (36, 64))  # 9:16
        self.assertEqual(self.renderer((320, 320 * 20 / 9)).canvas_size(), (36, 64))  # past it: 9:16, centred
        self.assertEqual(self.renderer((384, 576)).canvas_size(), (36, 54))           # 2:3

    def test_a_widest_frame_lets_a_wider_frame_show_the_picture_in_its_own_shape(self):
        """Owner, 2026-12-02 (4:3 art in a 4:3 frame): `widest`, as wide as `size` and no taller, lets the canvas take a
        frame wider than 3:4's shape down to it; crop windows are cropped about their centre, height windows widened about
        their anchor. Without it a wider frame keeps the 3:4 canvas."""
        for bad in ([30, 27], [36, 60], [36], 'wide'):
            with self.subTest(bad), self.assertRaises(ValueError):
                read_spec(json.dumps(self.spec2(widest=bad)).encode('utf-8'))
        four_three = (512 * 4 / 3, 512)
        self.assertEqual(self.renderer(four_three).canvas_size(), (36, 48))              # (none: the 3:4 canvas)
        wide = self.renderer(four_three, widest=[36, 27])
        self.assertEqual(wide.canvas_size(), (36, 27))
        self.assertEqual(self.renderer((384, 512), widest=[36, 27]).canvas_size(), (36, 48))
        self.assertEqual(self.renderer((640, 400), widest=[36, 27]).canvas_size(), (36, 27))   # (wider still: 4:3 at most)
        crop, height = wide._spec['shots']
        self.assertEqual(wide.window(crop, 0), (0, 18.5, 36, 27))
        self.assertEqual(wide.window(height, 1000), (-4.0, 0, 64.0, 48))

    def test_a_window_the_canvass_size_is_moved_inside_too(self):
        """(Found on the owner's character cards at 4:3, 2026-12-02: a window widened to exactly the canvas's size took the
        plain blit and showed black past the picture's edge.)"""
        import pygame
        r = self.renderer((512 * 4 / 3, 512), widest=[36, 27])
        shot = dict(image=BLUE, start=0, end=0, fit='height', anchor=[5, 13], **{'from': [-5, 0, 20, 27], 'to': [-5, 0, 20, 27]})
        self.assertEqual(r.window(shot, 0)[2:], (36, 27))               # (the canvas's own size)
        picture = pygame.Surface((36, 40))
        picture.fill((0, 0, 255))
        picture.fill((255, 0, 0), pygame.Rect(0, 0, 3, 40))
        r._images[BLUE] = picture
        r._shot(shot, 0)
        self.assertEqual(r.canvas.get_at((0, 10))[:3], (255, 0, 0))     # (the picture's left edge, not black)

    def test_min_width_zooms_out_a_narrow_frame_and_can_travel(self):
        """Owner, 2026-12-02 (two people side by side at 9:21): a 'height' window with `min_width` keeps that width in a
        frame narrow enough to make it narrower, growing taller about its anchor; `min_width_to` travels there with the
        window. Only for 'height' shots, a positive number."""
        for bad in (dict(min_width=0), dict(min_width='wide'), dict(min_width_to=-3)):
            spec = self.spec2()
            spec['shots'][1].update(bad)
            with self.subTest(bad), self.assertRaises(ValueError):
                read_spec(json.dumps(spec).encode('utf-8'))
        spec = self.spec2()
        spec['shots'][0]['min_width'] = 20                              # (a crop shot: refused)
        with self.assertRaises(ValueError):
            read_spec(json.dumps(spec).encode('utf-8'))
        at_9_16 = self.renderer((320, 320 * 16 / 9))
        height = at_9_16._spec['shots'][1]
        self.assertEqual(at_9_16.window(height, 1000), (14.5, 0, 27, 48))       # (no min_width: narrowed)
        height['min_width'] = 32
        x, y, w, h = at_9_16.window(height, 1000)
        self.assertEqual((w, round(h, 3)), (32, round(32 * 64 / 36, 3)))       # (32 wide, taller: zoomed out)
        self.assertAlmostEqual(x, 28 - 18 * 32 / 36)
        self.assertEqual(self.renderer((384, 512)).window(dict(height, min_width=32), 1000), (10, 0, 36, 48))  # (3:4: as is)
        travelling = dict(height, start=0, end=1000, min_width_to=32)
        travelling.pop('min_width')
        self.assertEqual(at_9_16.window(travelling, 0)[2], 27)                  # (none yet at the start)
        self.assertEqual(at_9_16.window(travelling, 1000)[2], 32)

    def test_a_widened_window_moves_back_inside_its_picture(self):
        import pygame
        r = self.renderer((512 * 4 / 3, 512), widest=[36, 27])
        picture = pygame.Surface((80, 48))
        picture.fill((0, 0, 255))
        picture.fill((255, 0, 0), pygame.Rect(0, 0, 4, 48))          # (its left edge red: a window moved in shows it)
        r._images[BLUE] = picture
        r._shot(r._spec['shots'][1], 1000)                              # (its window: x -4, 64 wide)
        red, _, blue = r.canvas.get_at((0, 13))[:3]
        self.assertGreater(red, 200)                                    # (the picture's own left edge, not stretched past)
        self.assertLess(blue, 60)

    def test_a_tall_window_is_cropped_about_its_centre_and_a_painting_zoomed_about_its_anchor(self):
        at_3_4, at_9_16 = self.renderer((384, 512)), self.renderer((320, 320 * 16 / 9))
        crop, height = at_3_4._spec['shots']
        self.assertEqual(at_3_4.window(crop, 0), (0, 8, 36, 48))
        self.assertEqual(at_9_16.window(crop, 0), (0, 0, 36, 64))
        self.assertEqual(at_3_4.window(height, 1000), (10, 0, 36, 48))
        self.assertEqual(at_9_16.window(height, 1000), (14.5, 0, 27, 48))

    def test_an_overlay_follows_its_picture_and_keeps_its_size(self):
        at_9_16 = self.renderer((320, 320 * 16 / 9))
        follow, plain = at_9_16._spec['overlays']
        self.assertEqual(at_9_16._placed(follow, 1000), (18, 32, 4, 4))   # the anchor's place: (28, 24) in the picture
        self.assertEqual(at_9_16._placed(plain, 1000), (18, 18, 4, 4))    # as far from the middle as at 3:4

    def test_an_anchor_travels_to_anchor_to_with_its_window(self):
        for bad in (dict(fit='crop', anchor_to=[1, 2]), dict(fit='height', anchor=[28, 24], anchor_to=[1]),
                    dict(fit='height', anchor=[28, 24], anchor_to='left')):
            spec = self.spec2()
            spec['shots'][1].update(bad)
            with self.subTest(bad), self.assertRaises(ValueError):
                read_spec(json.dumps(spec).encode('utf-8'))
        at_3_4, at_9_16 = self.renderer((384, 512)), self.renderer((320, 320 * 16 / 9))
        climb = dict(image=BLUE, start=0, end=1000, fit='height', anchor=[28, 24], anchor_to=[10, 24],
                     **{'from': [10, 0, 36, 48], 'to': [0, 0, 36, 48]})
        self.assertEqual(at_3_4.window(climb, 500), (5, 0, 36, 48))              # 3:4: the window as stored
        self.assertEqual(at_9_16.window(climb, 0), (14.5, 0, 27, 48))            # about the shoes (28)...
        self.assertEqual(at_9_16.window(climb, 500), (8.5, 0, 27, 48))           # ...halfway (19)...
        self.assertEqual(at_9_16.window(climb, 1000), (2.5, 0, 27, 48))          # ...about the face (10)

    def test_a_following_overlay_keeps_on_the_canvas_unless_it_starts_off_it(self):
        at_9_16 = self.renderer((320, 320 * 16 / 9))
        near = dict(image=STAMP, start=1000, end=1000, follow=1, **{'from': [32, 24, 4, 4], 'to': [32, 24, 4, 4]})
        outside = dict(near, **{'from': [40, 24, 4, 4], 'to': [40, 24, 4, 4]})
        self.assertEqual(at_9_16._placed(near, 1000), (34, 32, 4, 4))       # would be 36.7: its right edge at the canvas's
        self.assertEqual(at_9_16._placed(outside, 1000), (40, 32, 4, 4))    # 47.3: no further out than at 3:4
