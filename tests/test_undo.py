"""Undo (undo.py): a save at each stop the story makes, and going back along them."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from exp_runtime.runtime import SaveError, Session
from exp_runtime.undo import UndoChain, clear, directory, is_stop
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program


def two_choices():
    words, (title, options, first, second, line, last) = text_words('Choose', 'Left|Right', 'A fork.', 'Another fork.',
                                                                    'On you go.', 'The end.')
    return program(*host_call(1, title, options, first, 0, 1, -1, -1, 0),
                   *host_call(13, line, 0),
                   *host_call(1, title, options, second, 0, 1, -1, -1, 0),
                   *host_call(13, last, 0), 0x33, words=words, gap=2)


class UndoTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.chain = UndoChain(Path(self.temporary.name) / 'saves' / 'x.shs-undo')
        self.session = Session(Resources(two_choices()))
        self.session.advance()

    def choose(self, session, value):
        answer_screen(session, value)
        while session.pending.name != 'choice' and not session.episode_ended:
            answer_screen(session)
            if session.pending is None:
                break

    def play(self, forks, lines, *, stop_at, picks=()):
        """A story of `forks` choices with `lines` lines after each, played to line `stop_at` (counting all) with the
        chain kept; `picks`: the answers other than 0, by fork. The session there."""
        words, (title, options, *spoken) = text_words('Choose', 'Left|Right', *(
            f'{fork}.{line}' for fork in range(forks) for line in range(lines + 1)))
        calls = [call for index, address in enumerate(spoken) for call in (
            host_call(13, address, 0) if index % (lines + 1) else host_call(1, title, options, address, 0, 1, -1, -1, 0))]
        session = Session(Resources(program(*calls, 0x33, words=words, gap=2)))
        session.advance()
        self.chain.record(session)
        for index in range(stop_at):
            answer_screen(session, dict(picks).get(index // (lines + 1), 0) if session.pending.name == 'choice' else None)
            self.chain.record(session)
        return session

    def test_a_long_read_since_the_last_stop_keeps_its_saves(self):
        # (2026-12-27: History keeps 100 lines; further on than that, every save but the first was taken for another
        # playthrough's as the story opened, and Undo went back to the first choice)
        session = self.play(2, 130, stop_at=131 + 125)
        self.assertEqual((len(session.history), self.chain.numbers()), (100, [1, 2]))
        self.chain.settle(session)
        self.assertEqual(self.chain.numbers(), [1, 2])
        self.assertEqual(self.chain.undo(session).pending.details['text'], '1.0')

    def test_the_last_answer_just_inside_history_keeps_its_save(self):
        for since in range(96, 103):                                    # (its question, then the answer, drop off the end)
            with self.subTest(since=since):
                clear(self.chain.folder.parent.parent, 'x')
                self.chain._known = self.chain._points = None
                session = self.play(2, 130, stop_at=131 + since)
                self.chain.settle(session)
                self.assertEqual(self.chain.numbers(), [1, 2])

    def test_a_long_story_opened_earlier_keeps_every_save_up_to_there(self):
        self.play(12, 30, stop_at=11 * 31)
        self.assertEqual(self.chain.numbers(), list(range(1, 13)))
        kept = self.chain.folder.rename(self.chain.folder.with_name('kept'))
        earlier = self.play(12, 30, stop_at=9 * 31 + 5)                 # five lines past the tenth choice
        clear(self.chain.folder.parent.parent, 'x')
        kept.rename(self.chain.folder)
        self.chain._known = self.chain._points = None
        self.chain.settle(earlier)
        self.assertEqual(self.chain.numbers(), list(range(1, 11)))

    def test_another_playthrough_far_along_keeps_none_of_this_ones_saves(self):
        self.play(12, 30, stop_at=11 * 31)
        kept = self.chain.folder.rename(self.chain.folder.with_name('kept'))
        other = self.play(12, 30, stop_at=11 * 31 + 5, picks={fork: 1 for fork in range(1, 12)})
        clear(self.chain.folder.parent.parent, 'x')
        kept.rename(self.chain.folder)
        self.chain._known = self.chain._points = None
        self.chain.settle(other)
        self.assertEqual(self.chain.numbers(), [])      # (the first, before any line, is anyone's, but it's far behind)

    def test_a_story_carried_on_elsewhere_past_history_keeps_nothing_to_undo_to(self):
        """Another device's save of this playthrough, over 100 lines on (Sync): this one's saves can't be told to be its past,
        and the first stop alone would have thrown the story back to the episode's start (2026-12-27)."""
        self.play(12, 30, stop_at=5 * 31 + 3)
        kept = self.chain.folder.rename(self.chain.folder.with_name('kept'))
        other = self.play(12, 30, stop_at=11 * 31 + 5)
        clear(self.chain.folder.parent.parent, 'x')
        kept.rename(self.chain.folder)
        self.chain._known = self.chain._points = None
        self.chain.settle(other)
        self.assertEqual(self.chain.numbers(), [])

    def test_a_script_run_inside_another_counts_as_further_on(self):
        from exp_runtime.undo import progress
        waiting, inside, after = progress(3, [500]), progress(3, [500, 40]), progress(3, [501])
        self.assertTrue(waiting < inside < after < progress(4, [2]))

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'needs the player extra')
    def test_a_session_brought_back_keeps_the_names_the_store_and_the_chapters_earned(self):
        # (2026-12-27: after an Undo or Load Progress a bundle's chapter menu had lost its trophy marks)
        from types import SimpleNamespace
        from exp_runtime.desktop import Desktop
        self.session.share_names({'$USR': 'Sam'})
        self.session.earned_chapters, self.session.trophies = frozenset({25004}), {25011}
        restored = Session.from_snapshot(self.session.resources, self.session.snapshot())
        Desktop._hand_over(SimpleNamespace(session=self.session), restored)
        self.assertIs(restored.engine.strings, self.session.engine.strings)
        self.assertIs(restored.engine.store, self.session.engine.store)
        self.assertEqual(restored.earned_chapters, {25004, 25011})

    def test_only_a_stop_is_saved_and_only_once(self):
        self.assertEqual(self.session.pending.name, 'choice')
        self.assertTrue(self.chain.record(self.session))
        self.assertFalse(self.chain.record(self.session))               # the same choice again
        answer_screen(self.session, 0)
        self.assertEqual(self.session.pending.name, 'dialogue')
        self.assertFalse(self.chain.record(self.session))               # a line isn't a stop
        self.assertEqual(self.chain.numbers(), [1])
        self.assertTrue(is_stop(type('A', (), {'name': 'presentation'})()))     # the title card is one

    def test_undo_after_a_choice_goes_back_to_it(self):
        self.chain.record(self.session)
        at_choice = (self.session.vm.pc, self.session.vm.steps_executed)
        answer_screen(self.session, 0)
        self.assertTrue(self.chain.can_undo(self.session))
        back = self.chain.undo(self.session)
        self.assertEqual((back.pending.name, back.vm.pc, back.vm.steps_executed), ('choice', *at_choice))
        self.assertEqual(self.chain.numbers(), [1])                     # it stays, as the chain's end
        self.assertFalse(self.chain.record(back))                       # and isn't saved twice

    def test_undo_at_a_stop_drops_it_and_goes_to_the_one_before(self):
        self.chain.record(self.session)
        first_steps = self.session.vm.steps_executed
        self.choose(self.session, 1)
        self.assertEqual(self.session.pending.name, 'choice')           # the second fork
        self.chain.record(self.session)
        self.assertEqual(self.chain.numbers(), [1, 2])
        back = self.chain.undo(self.session)                            # sitting at the second: to the first
        self.assertEqual((back.pending.name, back.vm.steps_executed), ('choice', first_steps))
        self.assertEqual(self.chain.numbers(), [1])
        self.assertFalse(self.chain.can_undo(back))                     # nothing before the first
        self.assertIsNone(self.chain.undo(back))

    def test_restart_reloads_the_latest_save_and_keeps_it(self):
        self.chain.record(self.session)
        self.choose(self.session, 0)
        self.chain.record(self.session)
        steps = self.session.vm.steps_executed
        self.assertTrue(self.chain.at_latest(self.session))
        again = self.chain.restart(self.session)
        self.assertEqual((again.pending.name, again.vm.steps_executed), ('choice', steps))
        self.assertEqual(self.chain.numbers(), [1, 2])                  # nothing dropped
        answer_screen(again, 0)
        self.assertIsNone(self.chain.restart(again))                     # moved on: not on it any more

    def test_a_new_path_after_undo_starts_from_where_it_landed(self):
        self.chain.record(self.session)
        self.choose(self.session, 0)
        self.chain.record(self.session)
        answer_screen(self.session, 0)
        back = self.chain.undo(self.session)                            # past the second: back to it
        self.assertEqual(self.chain.numbers(), [1, 2])
        back = self.chain.undo(back)                                    # at it: to the first, the second goes
        self.assertEqual(self.chain.numbers(), [1])
        self.choose(back, 1)
        self.chain.record(back)
        self.assertEqual(self.chain.numbers(), [1, 2])

    def test_the_chain_is_kept_on_disk_and_cleared_with_the_episode(self):
        self.chain.record(self.session)
        again = UndoChain(self.chain.folder)
        self.assertEqual(again.numbers(), [1])
        self.assertTrue(again.can_undo(type('S', (), {'pending': None})()))
        root = Path(self.temporary.name)
        self.assertEqual(directory(root, 'x'), self.chain.folder)
        clear(root, 'x')
        self.assertFalse(self.chain.folder.exists())

    def test_a_preview_never_saves(self):
        self.session.ephemeral = True
        self.assertFalse(self.chain.record(self.session))

    def test_chains_stay_out_of_synced_progress(self):
        from exp_runtime.progress_bundle import progress_files
        root = Path(self.temporary.name)
        self.chain.record(self.session)
        (root / 'saves' / 'x.shs-auto.json').write_text('{}', encoding='utf-8')
        self.assertEqual([name for name, _ in progress_files(root)], ['saves/x.shs-auto.json'])


    def test_a_damaged_save_is_passed_over(self):
        session = self.play(3, 0, stop_at=2)                            # (audit FXD-4)
        numbers = self.chain.numbers()
        self.assertEqual(len(numbers), 3)
        self.chain._path(numbers[1]).write_bytes(b'not a save')
        with self.assertLogs(level='WARNING'):
            back = self.chain.undo(session)
        self.assertEqual(len(back.history), 0)
        self.assertEqual(self.chain.numbers(), numbers[:1])
        session = self.play(3, 0, stop_at=2)
        for number in self.chain.numbers():
            self.chain._path(number).write_bytes(b'not a save')
        with self.assertLogs(level='WARNING'), self.assertRaises(SaveError):
            self.chain.undo(session)


class UndoInThePlayer(unittest.TestCase):
    def setUp(self):
        import os
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        self.pygame = pygame
        self.addCleanup(pygame.quit)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        from exp_runtime.desktop import Desktop
        resources = Resources(two_choices())
        resources.library.directory = Path(self.temporary.name)
        resources.record = dict(resources.record, id='x')
        session = Session(resources)
        session.advance()
        self.ui = Desktop(session, audio=False)

    def press_u(self):
        self.ui.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=self.pygame.K_u, mod=0, unicode='u'))

    def test_nothing_is_kept_or_offered_unless_it_is_allowed(self):
        self.ui.tick(0)
        self.assertFalse(directory(self.temporary.name, 'x').exists())
        self.assertNotIn('undo_row', self.ui._pause_settings())

    def test_a_choice_is_kept_and_undo_returns_to_it(self):
        self.ui.undo = True
        self.ui.tick(0)                                                 # the first fork comes up: kept
        self.assertEqual(UndoChain(directory(self.temporary.name, 'x')).numbers(), [1])
        self.assertNotIn('undo_row', self.ui._pause_settings())         # nothing before it
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)
        settings = self.ui._pause_settings()
        self.assertTrue(settings['undo'] and settings['undo_row'])
        self.press_u()
        self.assertEqual(self.ui.session.pending.name, 'choice')
        self.assertEqual(self.ui.fade['phase'], 'in')

    def numbers(self):
        return UndoChain(directory(self.temporary.name, 'x')).numbers()

    def test_saves_from_before_play_with_it_off_go_at_the_next_stop(self):
        # (a tester, 2026-12-06: Undo switched on in Volume One's chapter 3 went back to chapter 1, where it was last on)
        self.ui.undo = True
        self.ui.tick(0)                                                 # the first fork: kept
        self.ui.undo = False
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)                                                 # a line: not a stop, nothing goes yet
        self.assertEqual(self.numbers(), [1])
        answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # the second fork, reached with it off
        self.assertEqual(self.numbers(), [])
        self.ui.undo = True
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [1])                           # where it was switched on
        self.assertNotIn('undo_row', self.ui._pause_settings())         # (nothing before it: no going back past it)

    def reopen(self, session):
        """The same episode opened again on `session` (a load, a Sync, a crash), as a new player."""
        from exp_runtime.desktop import Desktop
        self.ui = Desktop(session, audio=False)

    def test_a_story_opened_earlier_than_its_saves_never_undoes_forward(self):
        # (2026-12-27: Load Save, or a crash before the next autosave, opens the story before the last stop kept)
        self.ui.undo = True
        self.ui.tick(0)                                                 # the first fork
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)
        earlier = self.ui.session.snapshot()                            # saved at "On you go."
        answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # the second fork
        self.assertEqual(self.numbers(), [1, 2])
        self.reopen(Session.from_snapshot(self.ui.session.resources, earlier))
        self.ui.undo = True
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [1])                           # the fork answered before that line stays
        self.press_u()
        self.assertEqual((self.ui.session.pending.name, self.ui.session.history), ('choice', []))

    def test_another_playthrough_opened_starts_with_no_saves(self):
        # (Sync brings another device's save of the episode: this one's Undo saves were another path's)
        fresh = self.ui.session.snapshot()
        self.ui.undo = True
        self.ui.tick(0)
        for value in (0, None):
            answer_screen(self.ui.session, *(() if value is None else (value,)))
            self.ui.tick(0)
        self.assertEqual(self.numbers(), [1, 2])
        other = Session.from_snapshot(self.ui.session.resources, fresh)
        answer_screen(other, 1)                                         # "On you go.", by the other answer
        self.reopen(other)
        self.ui.undo = True
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [1])                           # the first fork alone is this one's too
        self.press_u()
        self.assertEqual(self.ui.session.history, [])

    def test_load_progress_with_undo_off_forgets_the_saves(self):
        self.ui.undo = True
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)
        self.ui.command(('save',))                                      # at a line, which isn't a stop
        answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # the second fork kept, after the save
        self.ui.undo = False
        self.ui.command(('load',))
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [])
        self.ui.fade = None
        self.ui.undo = True
        self.ui.tick(0)
        self.assertNotIn('undo_row', self.ui._pause_settings())

    def test_history_that_has_dropped_its_oldest_lines_still_leads_on(self):
        from exp_runtime.runtime import HISTORY_SIZE
        from exp_runtime.undo import leads_to
        story = [['line', '', str(n)] for n in range(HISTORY_SIZE + 60)]
        before, now = story[20:HISTORY_SIZE + 20], story[60:]
        self.assertTrue(leads_to(before, now))
        self.assertFalse(leads_to(now, before))
        self.assertFalse(leads_to([['line', '', 'another']] + before, now[:50]))
        self.assertTrue(leads_to([], now) and leads_to(now, now))

    def test_switched_on_at_a_line_the_first_undo_comes_back_there(self):
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)
        self.ui.undo = True
        self.ui.tick(0)                                                 # switched on at "On you go."
        self.assertEqual(self.numbers(), [1])
        answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # the second fork: kept as well
        self.assertEqual(self.numbers(), [1, 2])
        self.press_u()                                                  # at the fork: back past it, to the line
        self.assertEqual(self.ui.session.pending.name, 'dialogue')

    def test_resumed_with_it_off_at_the_chains_last_save_the_saves_stay(self):
        self.ui.undo = True
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # [1, 2]: the story sits on save 2
        from exp_runtime.desktop import Desktop
        self.ui = Desktop(self.ui.session, audio=False)                 # (opened again, Allow Undo off)
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [1, 2])
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)                                                 # played on past it with Undo off
        answer_screen(self.ui.session)
        self.ui.tick(0)
        self.assertTrue(self.ui.session.episode_ended or self.numbers() == [])

    def test_switched_off_and_on_without_playing_on_the_saves_stay(self):
        self.ui.undo = True
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        answer_screen(self.ui.session)
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [1, 2])
        self.ui.undo = False
        self.ui.tick(0)
        self.ui.undo = True
        self.ui.tick(0)
        self.assertEqual(self.numbers(), [1, 2])
        self.press_u()
        self.assertEqual(self.numbers(), [1])                           # back to the first fork, as before

    def test_typing_a_u_into_a_name_types_it(self):
        # The `u` (Undo) and `n` (Skip Ahead) keys are letters while a name is entered (owner, 2026-11-07: M.A.S.H.).
        from exp_runtime.desktop import Desktop
        words, (title, options, first, name, prompt, default) = text_words('Choose', 'Left|Right', 'A fork.', 'Name',
                                                                          'Who are you?', '')
        resources = Resources(program(*host_call(1, title, options, first, 0, 1, -1, -1, 0),
                                      *host_call(17, name, prompt, default), 0x21, 0x33, words=words, gap=2))
        resources.library.directory = Path(self.temporary.name)
        resources.record = dict(resources.record, id='y')
        session = Session(resources)
        session.advance()
        ui = Desktop(session, audio=False)
        ui.undo = ui.skip_ahead = True
        ui.tick(0)
        answer_screen(session, 0)
        ui.tick(0)
        self.assertEqual(session.pending.name, 'text_input')
        self.assertTrue(ui._undo_ready())                               # Undo could go back, from the pause menu
        for key, letter in ((self.pygame.K_u, 'u'), (self.pygame.K_n, 'n')):
            ui.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=key, mod=0, unicode=letter))
            ui.handle_event(self.pygame.event.Event(self.pygame.TEXTINPUT, text=letter))
        self.assertEqual(session.pending.name, 'text_input')
        self.assertIsNone(ui.fade)
        self.assertEqual(session.pending.details['draft'][-2:], 'un')

    def test_undo_in_a_game_under_way_restarts_it(self):
        from unittest import mock
        self.ui.undo = True
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        while self.ui.session.pending.name != 'choice':
            answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # the second fork: kept, as a game would be
        chain = UndoChain(directory(self.temporary.name, 'x'))
        self.assertEqual(chain.numbers(), [1, 2])
        steps = self.ui.session.vm.steps_executed
        with mock.patch('exp_runtime.desktop.MINIGAMES', frozenset(('choice',))):     # (this fork plays the game)
            self.ui.host_prompt = dict(action=self.ui.session.pending, options=('Win', 'Lose', 'Play'))
            self.assertFalse(self.ui._undo_restarts())                  # at its skip prompt: back one, as before
            self.ui.host_prompt = None
            self.assertFalse(self.ui._undo_restarts())                  # no move yet: back one as well
            self.ui.session.answered += 1                               # (a move in the game)
            self.assertTrue(self.ui._undo_restarts())                   # under way: it starts over
            self.press_u()
        self.assertEqual((self.ui.session.pending.name, self.ui.session.vm.steps_executed), ('choice', steps))
        self.assertEqual(UndoChain(directory(self.temporary.name, 'x')).numbers(), [1, 2])

    def test_undo_again_on_a_game_it_just_landed_on_goes_back_past_it(self):
        # (found 2026-12-08 looking into a tester's report: with Skip Mini-games off, each Undo restarted the game Undo
        # had landed on, and nothing before it could be reached)
        from unittest import mock
        self.ui.undo = True
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        while self.ui.session.pending.name != 'choice':
            answer_screen(self.ui.session)
        self.ui.tick(0)                                                 # the second fork, as a game: [1, 2]
        with mock.patch('exp_runtime.desktop.MINIGAMES', frozenset(('choice',))):
            self.ui.session.answered += 1                               # played a little
            self.press_u()                                              # under way: it starts over, on save 2
            self.ui.fade = None
            self.assertEqual(UndoChain(directory(self.temporary.name, 'x')).numbers(), [1, 2])
            self.assertFalse(self.ui._undo_restarts())                  # landed, no move since
            self.press_u()                                              # back past it, to the first fork
        self.assertEqual(UndoChain(directory(self.temporary.name, 'x')).numbers(), [1])
        self.assertEqual(self.ui.session.pending.name, 'choice')

    def test_a_skip_prompt_does_not_hold_undo_up(self):
        self.ui.undo = True
        self.ui.tick(0)
        answer_screen(self.ui.session, 0)
        self.ui.tick(0)
        self.ui.host_prompt = dict(action=self.ui.session.pending, options=('Win', 'Lose', 'Play'))  # (as a mini-game's)
        self.assertTrue(self.ui._pause_settings()['undo_row'])
        self.press_u()
        self.assertIsNone(self.ui.host_prompt)
        self.assertEqual(self.ui.session.pending.name, 'choice')


if __name__ == '__main__':
    unittest.main()
