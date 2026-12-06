"""Startup must confirm the child it actually launched, never another PID."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pluto import manager


class ManagerStartTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        cfg = SimpleNamespace(heartbeat_path=root / "heartbeat.json", logfile=root / "agent.log",
                              ensure_dirs=lambda: None)
        self.mgr = manager.DaemonManager(cfg)

    def test_other_pid_does_not_confirm_startup(self):
        proc = SimpleNamespace(pid=123, poll=lambda: None)
        with patch.object(self.mgr, "status", side_effect=[{"running": False}, {"running": True, "pid": 456}]), \
             patch.object(self.mgr, "_heartbeat", return_value={"pid": 456}), \
             patch.object(manager.subprocess, "Popen", return_value=proc), \
             patch.object(manager, "_pid_alive", return_value=True), \
             patch.object(manager.time, "monotonic", side_effect=[0, 1, 13]), \
             patch.object(manager.time, "time", side_effect=[0, 1, 13]), \
             patch.object(manager.time, "sleep"):
            self.assertFalse(self.mgr.start()["ok"])

    def test_matching_pid_confirms_startup(self):
        proc = SimpleNamespace(pid=123, poll=lambda: None)
        with patch.object(self.mgr, "status", return_value={"running": False}), \
             patch.object(self.mgr, "_heartbeat", return_value={"pid": 123}), \
             patch.object(manager.subprocess, "Popen", return_value=proc), \
             patch.object(manager, "_pid_alive", return_value=True):
            self.assertTrue(self.mgr.start()["ok"])

    def test_child_exit_does_not_confirm_startup(self):
        proc = SimpleNamespace(pid=123, poll=Mock(return_value=1))
        with patch.object(self.mgr, "status", return_value={"running": False}), \
             patch.object(manager.subprocess, "Popen", return_value=proc):
            self.assertFalse(self.mgr.start()["ok"])
            proc.poll.assert_called_once()
