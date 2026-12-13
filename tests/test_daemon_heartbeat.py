"""Regression: long work must not freeze or overwrite the current heartbeat."""
import threading
import unittest

from pluto.heartbeat import Heartbeat


class HeartbeatTests(unittest.TestCase):
    def test_refresh_during_work_and_ordered_shutdown(self):
        events = []
        refreshed = threading.Event()

        def publish(status, task):
            events.append((status, task))
            if events.count(("running", "t1")) >= 2:
                refreshed.set()

        errors = []
        hb = Heartbeat(publish, errors.append, interval=.01)
        hb.start()
        try:
            hb.update("running", "t1")
            self.assertTrue(refreshed.wait(2))
            hb.update("idle", None)
        finally:
            hb.close()
        self.assertFalse(hb._thread.is_alive())
        self.assertEqual(events[-1], ("stopping", None))
        idle = events.index(("idle", None))
        self.assertNotIn(("running", "t1"), events[idle:])
        self.assertEqual(errors, [])

    def test_transient_write_failure_is_reported_and_retried(self):
        failed = threading.Event()
        recovered = threading.Event()
        errors = []
        calls = []

        def publish(status, task):
            calls.append((status, task))
            if len(calls) == 2:
                raise OSError("synthetic failure")
            if len(calls) >= 3:
                recovered.set()

        def report(name):
            errors.append(name)
            failed.set()

        hb = Heartbeat(publish, report, interval=.01)
        hb.start()
        try:
            self.assertTrue(failed.wait(2))
            self.assertTrue(recovered.wait(2))
        finally:
            hb.close()
        self.assertEqual(errors, ["OSError"])

    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            Heartbeat(lambda *_: None, lambda *_: None, interval=0)
