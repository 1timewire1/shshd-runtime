"""Skip Ahead (skip_ahead.py): where it stops, what it keeps, and that it never runs off the end of a story."""
import os
import tempfile
import unittest

from exp_runtime.skip_ahead import can_skip, skip_ahead

from test_tree_warp import answer_screen, dialogue_story


class SkipAheadOnAStory(unittest.TestCase):
    def setUp(self):
        from exp_runtime.runtime import Session
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.session = Session(dialogue_story(self.temporary.name), ephemeral=True)
        self.session.advance()

    def text(self):
        return self.session.pending.details['text']

    def lines_in_play(self):
        """Every line of the story by playing it normally: what the skip has to agree with."""
        from exp_runtime.runtime import Session
        session = Session(dialogue_story(tempfile.mkdtemp(dir=self.temporary.name)), ephemeral=True)
        session.advance()
        lines = []
        while session.pending is not None and session.pending.name == 'dialogue':
            lines.append(session.pending.details['text'])
            answer_screen(session)
        return lines, session.pending.name if session.pending else None

    def test_with_nothing_left_to_stop_at_it_holds_on_the_last_line(self):
        lines, end = self.lines_in_play()
        self.assertGreater(len(lines), 2)
        self.assertTrue(skip_ahead(self.session))
        self.assertEqual(self.session.pending.name, 'dialogue')
        self.assertEqual(self.text(), lines[-1])
        self.assertFalse(self.session.episode_exited)

    def test_on_the_last_line_there_is_nothing_to_skip(self):
        self.assertTrue(skip_ahead(self.session))
        line = self.text()
        self.assertFalse(skip_ahead(self.session))
        self.assertEqual(self.text(), line)

    def test_the_tree_still_fills_in(self):
        tree = self.session.engine.dt_view
        before = len(list(tree.nodes()))
        self.assertTrue(skip_ahead(self.session))
        self.assertGreater(len(list(tree.nodes())), before)

    def test_the_copy_it_looks_ahead_with_leaves_the_session_alone(self):
        steps = self.session.vm.steps_executed
        line = self.text()
        from exp_runtime import skip_ahead as module
        original = module._Walk.run
        calls = []

        def spy(walk, session, limit):
            calls.append(session is self.session)
            if session is not self.session:
                self.assertEqual((self.session.vm.steps_executed, self.text()), (steps, line))
            original(walk, session, limit)

        module._Walk.run = spy
        self.addCleanup(setattr, module._Walk, 'run', original)
        skip_ahead(self.session)
        self.assertEqual(calls, [False, True])


class StopsAndPasses(unittest.TestCase):
    """The stop list, on the walk itself: a stand-in session whose screens are a list."""

    class Action:
        def __init__(self, name):
            self.name, self.details = name, {}

    class Session:
        transitioning = False
        episode_exited = False

        def __init__(self, names):
            self.queue = [StopsAndPasses.Action(name) for name in names]
            self.vm = type('VM', (), dict(steps_executed=0))()
            self.engine = type('Engine', (), dict(dialogue_animation=None, scene_transition=None))()

        @property
        def pending(self):
            return self.queue[0] if self.queue else None

        def _next(self):
            self.vm.steps_executed += 1
            self.queue.pop(0)

        def answer(self):
            self._next()

        def tick(self, _ms):
            if self.pending.name in ('loading', 'download_poll'):
                self._next()

    def walked(self, *names):
        from exp_runtime.skip_ahead import _Walk
        session = self.Session(names)
        walk = _Walk()
        walk.run(session, 1000)
        return walk.stop, walk.passed

    def test_what_it_passes(self):
        for name in ('dialogue', 'vm_pause', 'message_panel', 'survey_confirmation', 'cutscene', 'loading', 'download_poll'):
            self.assertEqual(self.walked(name, 'choice'), ('choice', 1), name)

    def test_what_stops_it(self):
        for name in ('choice', 'text_input', 'character_picker', 'word_game', 'word_grid', 'football', 'shs11_memory',
                     'shs11_reflex', 'x360_slot', 'x360_leash', 'x360_puzzle', 'x360_diss', 'arena_skip', 'arena_entrance',
                     'arena_frame', 'arena_menu', 'arena_info', 'arena_exit', 'unhandled_yield', 'episode_exit', 'finished'):
            self.assertEqual(self.walked('dialogue', name), (name, 1), name)

    def test_the_next_title_card_stops_it_but_the_one_it_starts_on_does_not(self):
        self.assertEqual(self.walked('dialogue', 'presentation', 'dialogue'), ('presentation', 1))
        self.assertEqual(self.walked('presentation', 'dialogue', 'presentation'), ('presentation', 2))

    def test_a_screen_that_will_not_go_away_stops_it_rather_than_hanging(self):
        session = self.Session(['loading'])
        session.tick = lambda _ms: None
        from exp_runtime.skip_ahead import _Walk
        walk = _Walk()
        walk.run(session, 1000)
        self.assertEqual(walk.stop, 'stuck')

    def test_it_only_starts_on_something_it_can_pass(self):
        self.assertTrue(can_skip(self.Session(['dialogue'])))
        self.assertTrue(can_skip(self.Session(['presentation'])))
        self.assertFalse(can_skip(self.Session(['choice'])))
        self.assertFalse(can_skip(self.Session(['word_game'])))
        self.assertFalse(can_skip(self.Session([])))


class ReadLinesOnly(unittest.TestCase):
    """F4 (owner, 2026-11-29): a record of the lines read, and Skip Ahead's Read Lines Only stopping at the first unread."""
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

    @staticmethod
    def story(directory):
        """Five lines in a row (dialogue_story has three: too few to pass a read line and stop before the end)."""
        from pathlib import Path
        from test_runtime import Resources, host_call, text_words
        from test_vm import program
        words, refs = text_words('One', 'Two', 'Three', 'Four', 'Five')
        calls = [part for ref in refs for part in host_call(13, ref, 0)]
        resources = Resources(program(*calls, 0x33, words=words))
        resources.library.directory = Path(directory)
        return resources

    def session(self, read=None):
        from exp_runtime.runtime import Session
        session = Session(self.story(tempfile.mkdtemp(dir=self.temporary.name)), ephemeral=True)
        session.read_lines = read
        session.advance()
        return session

    def played(self):
        """Each line's text and key, by playing the story normally with a record."""
        session = self.session(set())
        lines = []
        while session.pending is not None and session.pending.name == 'dialogue':
            lines.append((session.pending.details['text'], session.line_key(session.pending)))
            answer_screen(session)
        return lines, session.read_lines

    def test_play_notes_each_line_shown_and_without_a_record_nothing_is_kept(self):
        lines, read = self.played()
        self.assertGreater(len(lines), 3)
        self.assertEqual(read, {key for _, key in lines})
        self.assertTrue(all(':' in key for key in read))
        self.assertIsNone(self.session().read_lines)

    def test_it_stops_at_the_first_line_not_read_before(self):
        lines, _ = self.played()
        read = {key for _, key in lines[:3]}
        session = self.session(read)
        self.assertTrue(skip_ahead(session, read_only=True))
        self.assertEqual(session.pending.details['text'], lines[3][0])
        self.assertIn(lines[3][1], read)                       # the line it stops on is read now
        self.assertEqual(len(read), 4)

    def test_on_an_unread_next_line_it_goes_one_line(self):
        lines, _ = self.played()
        session = self.session(set())
        self.assertTrue(skip_ahead(session, read_only=True))
        self.assertEqual(session.pending.details['text'], lines[1][0])

    def test_all_lines_passes_them_unread(self):
        lines, _ = self.played()
        read = set()
        session = self.session(read)
        self.assertTrue(skip_ahead(session))
        self.assertEqual(session.pending.details['text'], lines[-1][0])
        self.assertEqual(read, {lines[0][1], lines[-1][1]})     # where it started and where it stopped

    def test_everything_read_skips_as_far_as_all_lines(self):
        lines, read = self.played()
        session = self.session(set(read))
        self.assertTrue(skip_ahead(session, read_only=True))
        self.assertEqual(session.pending.details['text'], lines[-1][0])

    def test_a_line_is_marked_read_before_only_on_a_later_showing(self):
        # G2 (owner, 2026-11-29): Show Read Lines draws a line softer only where it was read before this showing
        lines, read = self.played()
        first = self.session(set())
        self.assertFalse(first.pending.details['read_before'])
        again = self.session(set(read))
        self.assertTrue(again.pending.details['read_before'])

    def test_the_line_on_screen_is_noted_when_the_record_arrives(self):
        # (an episode's first line shows as its session starts, before the app hands the record over: it was never kept)
        import os
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.addCleanup(pygame.quit)
        from exp_runtime.desktop import Desktop
        session = self.session(None)
        ui = Desktop(session, audio=False)
        read = set()
        ui.use_read_lines(read)
        self.assertEqual(read, {session.line_key(session.pending)})
        self.assertFalse(session.pending.details['read_before'])
        self.assertFalse(ui.show_read_lines)
        ui.show_read_lines = True
        self.assertTrue(ui.dialogue_renderer.read_softly)


class ReadLinesRecord(unittest.TestCase):
    def test_the_old_switch_carries_over_and_the_modes_are_checked(self):
        from exp_runtime.menu import accepted_preferences, shared_preference, skip_ahead_mode
        self.assertEqual((skip_ahead_mode(True), skip_ahead_mode(False), skip_ahead_mode('read'), skip_ahead_mode('x')),
                         ('all', 'off', 'read', None))
        self.assertEqual(accepted_preferences({'skip_ahead': True}), {'skip_ahead': 'all'})
        self.assertTrue(shared_preference('skip_ahead', 'read'))
        self.assertFalse(shared_preference('skip_ahead', True))

    def test_player_json_keeps_the_lines_by_script(self):
        import json
        from pathlib import Path
        from exp_runtime.menu import MenuState, read_lines, write_lines
        from test_shared_settings import library
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        shelf = library(Path(temporary.name), 'shs', music_volume=50)
        state = MenuState(shelf)
        self.assertEqual((state.skip_ahead, state.read_lines), ('off', {}))
        state.read_lines = {'e': {'25001:40', '25001:12', '25002:7'}, 'empty': set()}
        state.skip_ahead = 'read'
        state.persist()
        saved = json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['read_lines'], {'e': {'25001': [12, 40], '25002': [7]}})
        again = MenuState(shelf)
        self.assertEqual((again.skip_ahead, again.read_lines), ('read', {'e': {'25001:12', '25001:40', '25002:7'}}))
        self.assertEqual(read_lines({'read_lines': {'e': {'1': [2, 'x'], '3': 'y'}, 'f': []}}), {'e': {'1:2'}})
        self.assertEqual(write_lines({}), {'read_lines': {}})
        saved['skip_ahead'] = True                              # a player.json from before F4
        (shelf.directory / 'player.json').write_text(json.dumps(saved), encoding='utf-8')
        self.assertEqual(MenuState(shelf).skip_ahead, 'all')

    def test_back_up_restore_and_sync_carry_them(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from exp_runtime.application import Application
        from exp_runtime.progress_bundle import PLAYER_KEYS
        from exp_runtime.sync_flow import SyncFlow
        self.assertIn('read_lines', PLAYER_KEYS)
        live = {'1:2'}
        state = SimpleNamespace(names={}, name_sets={}, warp_unlocked=False, finished=set(), persist=Mock(),
                                trophies=set(), chapter_trophies={}, played={}, read_lines={'e': live},
                                settle_trophies=lambda: None)
        self.assertEqual(Application.player_data(SimpleNamespace(state=state))['read_lines'], {'e': {'1': [2]}})
        Application.restore_player(state, {'read_lines': {'e': {'3': [4]}, 'f': {'5': [6]}}})
        self.assertIs(state.read_lines['e'], live)              # (a paused episode keeps recording into its own set)
        self.assertEqual(state.read_lines, {'e': {'3:4'}, 'f': {'5:6'}})
        SyncFlow(SimpleNamespace(state=state)).apply({'read_lines': {'e': {'1': [2]}}}, None, state)
        self.assertEqual(state.read_lines['e'], {'1:2', '3:4'})


class SkipAheadInThePlayer(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.pygame = pygame
        self.addCleanup(pygame.quit)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        from exp_runtime.desktop import Desktop
        from exp_runtime.runtime import Session
        session = Session(dialogue_story(self.temporary.name), ephemeral=True)
        session.advance()
        self.ui = Desktop(session, audio=False)

    def press_n(self):
        self.ui.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=self.pygame.K_n, mod=0, unicode='n'))

    def test_the_key_does_nothing_unless_it_is_allowed(self):
        line = self.ui.session.pending.details['text']
        self.press_n()
        self.assertEqual(self.ui.session.pending.details['text'], line)

    def test_the_old_switch_values_are_modes_and_read_only_reaches_the_skip(self):
        self.ui.skip_ahead = True
        self.assertEqual((self.ui.skip_ahead, self.ui.skip_ahead_on), ('all', True))
        self.ui.skip_ahead = False
        self.assertEqual((self.ui.skip_ahead, self.ui.skip_ahead_on), ('off', False))
        read = set()
        self.ui.use_read_lines(read)
        from exp_runtime.runtime import Session
        restored = Session(dialogue_story(tempfile.mkdtemp(dir=self.temporary.name)), ephemeral=True)
        self.ui.session = restored                          # (a load, Undo or warp: the record goes with it)
        self.assertIs(restored.read_lines, read)
        restored.advance()
        self.ui.skip_ahead = 'read'
        line = restored.pending.details['text']
        self.press_n()
        self.assertNotEqual(self.ui.session.pending.details['text'], line)
        self.assertEqual(len(read), 2)                      # one line on: the next wasn't read

    def test_the_key_skips_and_the_screen_fades_in_silently(self):
        self.ui.skip_ahead = True
        line = self.ui.session.pending.details['text']
        self.ui.session.engine.request_sound(1)
        self.press_n()
        self.assertNotEqual(self.ui.session.pending.details['text'], line)
        self.assertEqual(self.ui.sound_serial, self.ui.session.engine.sound_serial)
        self.assertEqual(self.ui.fade['phase'], 'in')

    def test_the_pause_menu_offers_it_only_when_allowed_and_it_can_go(self):
        self.assertNotIn('skip_ahead_row', self.ui._pause_settings())
        self.ui.skip_ahead = True
        settings = self.ui._pause_settings()
        self.assertTrue(settings['skip_ahead'])
        self.assertTrue(settings['skip_ahead_row'])

    def test_on_the_last_line_it_says_so_and_stays(self):
        self.ui.skip_ahead = True
        self.press_n()
        self.ui.fade = None
        line = self.ui.session.pending.details['text']
        self.press_n()
        self.assertEqual(self.ui.session.pending.details['text'], line)
        self.assertEqual(self.ui.message, 'Nothing left to skip')


if __name__ == '__main__':
    unittest.main()
