"""Choice Hints' worker (desktop_choice): while the player touches or scrolls it waits while a frame is being made,
otherwise it takes slices; and it holds off the cycle collector while it works (the g54 rounds, 2026-11-27: a 3.3 s frozen
frame, choice screens at ~24 fps, then previews 2.2 times slower with frames first all the time)."""
import gc
import sys
import threading
import time
import unittest

from exp_runtime import desktop_choice as dc


class HintWorkerTests(unittest.TestCase):
    # The worker's real windows are tens of milliseconds, which a busy CI runner's sleeps overran (macOS, 2026-12-02):
    # here they are seconds, so a wait and no wait differ by far more than any runner's slowness.
    WINDOWS_S = 2.0

    def setUp(self):
        self.switch = sys.getswitchinterval()
        self.windows = dc.FRAME_MARKS_S, dc.FRAME_WAIT_S, dc.INPUT_GRACE_S
        dc.FRAME_MARKS_S = dc.FRAME_WAIT_S = dc.INPUT_GRACE_S = self.WINDOWS_S

    def tearDown(self):
        dc.FRAME_MARKS_S, dc.FRAME_WAIT_S, dc.INPUT_GRACE_S = self.windows
        while dc._frame_state['depth']:
            dc.frame_end()
        dc._frame_state['seen'] = -1e9
        dc._input_state.update(held=0, at=-1e9)
        sys.setswitchinterval(self.switch)

    def test_while_the_player_scrolls_the_worker_waits_for_each_frame(self):
        pause = dc._stepping_aside()
        dc.note_scroll()
        dc.frame_begin()
        dc.frame_begin()                            # (nested: render within a tick)
        done = threading.Event()
        worker = threading.Thread(target=lambda: (pause(), done.set()))
        worker.start()
        time.sleep(0.02)
        self.assertFalse(done.is_set())             # waiting for the frame
        dc.frame_end()
        time.sleep(0.01)
        self.assertFalse(done.is_set())             # the outer part still runs
        dc.frame_end()
        self.assertTrue(done.wait(1))               # the frame is done: on it goes
        worker.join()
        started = time.perf_counter()
        pause()                                     # between frames: no wait at all
        self.assertLess(time.perf_counter() - started, 0.5)
        self.assertAlmostEqual(sys.getswitchinterval(), dc.SWITCH_S)

    def test_while_a_frame_is_presented_the_worker_may_run(self):
        pause = dc._stepping_aside()
        dc.note_scroll()
        dc.frame_begin()
        dc.frame_begin()
        with dc.frame_gap():                        # pygame.display.flip: no lock held while it waits
            started = time.perf_counter()
            pause()
            self.assertLess(time.perf_counter() - started, 0.5)
        self.assertEqual(dc._frame_state['depth'], 2)
        self.assertFalse(dc._frame_idle.is_set())   # the frame's work again: the worker waits
        dc.frame_end(); dc.frame_end()
        self.assertTrue(dc._frame_idle.is_set())

    def test_otherwise_it_takes_slices_through_the_frames(self):
        pause = dc._stepping_aside()
        dc.frame_begin()                            # a frame being made, the player idle
        started = time.perf_counter()
        pause()
        self.assertLess(time.perf_counter() - started, 0.5)        # no waiting for the frame
        self.assertAlmostEqual(sys.getswitchinterval(), self.switch)
        time.sleep(dc.HINT_SLICE_S * 2)
        started = time.perf_counter()
        pause()                                     # its slice spent: a rest
        self.assertGreaterEqual(time.perf_counter() - started, dc.HINT_REST_S * 0.5)

    def test_frames_mode_puts_frames_first_all_the_time(self):
        dc.WORKER_MODE = 'frames'
        try:
            pause = dc._stepping_aside()
            dc.frame_begin()                        # the player idle, yet the worker waits for the frame
            done = threading.Event()
            worker = threading.Thread(target=lambda: (pause(), done.set()))
            worker.start()
            time.sleep(0.02)
            self.assertFalse(done.is_set())
            dc.frame_end()
            self.assertTrue(done.wait(1))
            worker.join()
        finally:
            dc.WORKER_MODE = 'touch'

    def test_the_hidden_setting_picks_the_mode_and_is_kept(self):
        import json, tempfile
        from pathlib import Path
        from exp_runtime.settings import AppSettings
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            path.write_text(json.dumps({'version': 1, 'check_for_updates': False, 'hint_worker': 'frames'}), encoding='utf-8')
            settings = AppSettings(path)
            self.assertEqual(settings.hint_worker, 'frames')
            settings.set_update_check(False)        # any write keeps it
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['hint_worker'], 'frames')
            path.write_text(json.dumps({'version': 1, 'check_for_updates': False, 'mini_games': True}), encoding='utf-8')
            settings = AppSettings(path)                    # (the hidden Mini-Games switch, kept the same way)
            settings.set_start_in('games')
            self.assertEqual((settings.mini_games, json.loads(path.read_text(encoding='utf-8'))['mini_games']), (True, True))
            path.write_text(json.dumps({'version': 1, 'check_for_updates': False}), encoding='utf-8')
            settings = AppSettings(path)                    # (not there: on, with no log, and nothing is written)
            settings.set_start_in('games')
            self.assertIsNone(settings.mini_games)
            self.assertNotIn('mini_games', json.loads(path.read_text(encoding='utf-8')))
            path.write_text(json.dumps({'version': 1, 'check_for_updates': False, 'hint_worker': 'fast'}), encoding='utf-8')
            self.assertIsNone(AppSettings(path).hint_worker)

    def test_touches_hold_frames_first_until_let_go_and_a_moment_after(self):
        from types import SimpleNamespace
        from exp_runtime import graphics as pygame
        dc.note_input(SimpleNamespace(type=pygame.MOUSEBUTTONDOWN))
        self.assertTrue(dc.interacting(time.perf_counter() + 10))       # held, however long
        dc.note_input(SimpleNamespace(type=pygame.MOUSEBUTTONUP))
        self.assertTrue(dc.interacting())                               # just let go: the glide
        self.assertFalse(dc.interacting(time.perf_counter() + dc.INPUT_GRACE_S + 0.01))
        dc.note_input(SimpleNamespace(type=pygame.WINDOWFOCUSLOST))     # not the player's doing
        self.assertFalse(dc.interacting(time.perf_counter() + dc.INPUT_GRACE_S + 0.01))

    def test_a_wait_never_outlasts_frame_wait_s(self):
        pause = dc._stepping_aside()
        dc.note_scroll()
        dc.frame_begin()                            # a frame that never ends (a host gone quiet)
        dc.FRAME_WAIT_S = 0.3
        started = time.perf_counter()
        pause()
        self.assertLess(time.perf_counter() - started, dc.FRAME_WAIT_S + 1.0)       # (not the long window)

    def test_unmarked_frames_get_the_old_slices(self):
        dc._frame_state['seen'] = -1e9
        pause = dc._stepping_aside()
        time.sleep(dc.HINT_SLICE_S * 2)
        started = time.perf_counter()
        pause()                                     # its slice is spent: a rest
        self.assertGreaterEqual(time.perf_counter() - started, dc.HINT_REST_S * 0.5)

    def test_the_collector_and_switch_interval_while_a_preview_works(self):
        before = sys.getswitchinterval()
        self.assertTrue(gc.isenabled())
        seen = {}

        def work(pause=None):
            seen['gc'], seen['switch'], seen['pause'] = gc.isenabled(), sys.getswitchinterval(), pause
            return 7
        self.assertEqual(dc.submit_hint(work).result(timeout=10), 7)
        self.assertFalse(seen['gc'])
        self.assertTrue(callable(seen['pause']))
        self.assertTrue(gc.isenabled())
        self.assertAlmostEqual(sys.getswitchinterval(), before)

        def fails(pause=None):
            raise ValueError('no')
        with self.assertRaises(ValueError):
            dc.submit_hint(fails).result(timeout=10)
        self.assertTrue(gc.isenabled())             # restored after a failing preview too
        self.assertAlmostEqual(sys.getswitchinterval(), before)
        gc.disable()                                # the app had it off: it stays off
        try:
            dc.submit_hint(work).result(timeout=10)
            self.assertFalse(gc.isenabled())
        finally:
            gc.enable()


if __name__ == '__main__':
    unittest.main()
