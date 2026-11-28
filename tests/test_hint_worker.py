"""Choice Hints' worker (desktop_choice): it waits while a frame is being made, and holds off the cycle collector while it
works (the g54 round, 2026-11-27: a 3.3 s frozen frame, choice screens at ~24 fps)."""
import gc
import sys
import threading
import time
import unittest

from exp_runtime import desktop_choice as dc


class HintWorkerTests(unittest.TestCase):
    def tearDown(self):
        while dc._frame_state['depth']:
            dc.frame_end()
        dc._frame_state['seen'] = -1e9

    def test_the_worker_waits_while_a_frame_is_made(self):
        pause = dc._stepping_aside()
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
        self.assertLess(time.perf_counter() - started, 0.01)

    def test_a_wait_never_outlasts_frame_wait_s(self):
        pause = dc._stepping_aside()
        dc.frame_begin()                            # a frame that never ends (a host gone quiet)
        started = time.perf_counter()
        pause()
        self.assertLess(time.perf_counter() - started, dc.FRAME_WAIT_S + 0.05)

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
        self.assertLessEqual(seen['switch'], dc.SWITCH_S + 1e-9)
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
