"""Heartbeat transition failures must not abort active work."""
import threading
import unittest

from pluto.heartbeat import Heartbeat


class HeartbeatTransitionTests(unittest.TestCase):
    def test_transition_failure_retries_latest_state(self):
        recovered = threading.Event()
        errors = []
        attempts = []

        def publish(status, task):
            if status == "running":
                attempts.append(task)
                if len(attempts) == 1:
                    raise OSError("synthetic transition error")
                recovered.set()

        hb = Heartbeat(publish, errors.append, interval=.01)
        hb.start()
        try:
            hb.update("running", "task")
            self.assertTrue(recovered.wait(2))
        finally:
            hb.close()
        self.assertEqual(errors, ["OSError"])
        self.assertEqual(set(attempts), {"task"})

    def test_shutdown_publication_failure_is_reported(self):
        errors = []

        def publish(status, task):
            if status == "stopping":
                raise OSError("synthetic shutdown error")

        hb = Heartbeat(publish, errors.append)
        hb.start()
        hb.close()
        self.assertFalse(hb._thread.is_alive())
        self.assertEqual(errors, ["OSError"])

    def test_startup_publication_failure_prevents_start(self):
        def publish(status, task):
            raise OSError("synthetic startup error")

        hb = Heartbeat(publish, lambda _: None)
        with self.assertRaises(OSError):
            hb.start()
        self.assertFalse(hb._thread.is_alive())
