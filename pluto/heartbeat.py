"""Refresh a daemon's last observed state without blocking on inference."""
from __future__ import annotations

import threading


class Heartbeat:
    def __init__(self, publish, report_error, interval=1.0):
        if interval <= 0:
            raise ValueError("interval must be positive")
        self._publish = publish
        self._report_error = report_error
        self._interval = interval
        self._state = ("starting", None)
        self._failed = False
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True,
                                        name="pluto-heartbeat")

    def start(self):
        # Do not accept work if the initial presence cannot be published.
        with self._lock:
            self._publish(*self._state)
        self._thread.start()

    def _publish_locked(self):
        try:
            self._publish(*self._state)
        except OSError as exc:
            if not self._failed:
                self._failed = True
                self._report_error(type(exc).__name__)
        else:
            self._failed = False

    def update(self, status, task):
        with self._lock:
            self._state = (status, task)
            self._publish_locked()

    def _loop(self):
        while not self._stop.wait(self._interval):
            with self._lock:
                self._publish_locked()

    def close(self):
        self._stop.set()
        self._thread.join()
        self.update("stopping", None)
