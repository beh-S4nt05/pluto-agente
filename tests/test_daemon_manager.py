"""Regressions for truthful daemon state and safe restart; no real signals."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import manager


class DaemonManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "heartbeat.json"
        self.mgr = manager.DaemonManager(SimpleNamespace(heartbeat_path=self.path))

    def write(self, payload):
        self.path.write_text(json.dumps(payload), encoding="utf-8")

    def test_malformed_heartbeat(self):
        for payload in ([], None, "bad", {"pid": True}, {"pid": -1}, {"pid": "123"}):
            with self.subTest(payload=payload), patch.object(manager, "_pid_alive", return_value=True) as alive:
                self.write(payload)
                self.assertFalse(self.mgr.status()["running"])
                self.assertEqual(self.mgr.status()["status"], "desconhecido")
                self.assertTrue(self.mgr.status()["stale"])
                alive.assert_not_called()
                self.assertFalse(self.mgr.stop()["ok"])
                with patch.object(manager.subprocess, "Popen") as spawn:
                    self.assertFalse(self.mgr.start()["ok"])
                    spawn.assert_not_called()
                self.assertTrue(self.path.exists())

    def test_staleness_and_invalid_timestamps(self):
        for stamp, expected in ((95, False), (60, True), (110, True), ("bad", True), (None, True)):
            with self.subTest(stamp=stamp), patch.object(manager, "_pid_alive", return_value=True), \
                 patch.object(manager.time, "time", return_value=100):
                self.write({"pid": 123, "status": "running", "task": "t1", "started_at": 80, "ts": stamp})
                st = self.mgr.status()
                self.assertEqual(st["task"], "t1")
                self.assertEqual(st["uptime_s"], 20)
                self.assertEqual(st["stale"], expected)
        self.write({"pid": 123, "started_at": "bad", "ts": 95})
        with patch.object(manager, "_pid_alive", return_value=True), patch.object(manager.time, "time", return_value=100):
            self.assertIsNone(self.mgr.status()["uptime_s"])

    def test_restart_does_not_start_when_stop_fails(self):
        failure = {"ok": False, "msg": "synthetic failure"}
        with patch.object(self.mgr, "stop", return_value=failure), patch.object(self.mgr, "start") as start, \
             patch.object(manager.time, "sleep"):
            self.assertEqual(self.mgr.restart(), failure)
            start.assert_not_called()
        with patch.object(self.mgr, "stop", return_value={"ok": True}), \
             patch.object(self.mgr, "start", return_value={"ok": True}) as start, patch.object(manager.time, "sleep"):
            self.assertTrue(self.mgr.restart()["ok"])
            start.assert_called_once()

    def test_stop_keeps_evidence_if_force_fails(self):
        self.write({"pid": 123})
        with patch.object(self.mgr, "status", return_value={"running": True, "pid": 123}), \
             patch.object(manager.plataforma, "matar", side_effect=[True, False]) as kill, \
             patch.object(manager, "_pid_alive", return_value=True), \
             patch.object(manager.time, "time", side_effect=[0, 13]), \
             patch.object(manager.time, "monotonic", side_effect=[0, 13]), patch.object(manager.time, "sleep"):
            self.assertFalse(self.mgr.stop()["ok"])
            kill.assert_called_with(123, forcado=True)
        self.assertTrue(self.path.exists())

    def test_stop_confirms_death_after_force(self):
        self.write({"pid": 123})
        with patch.object(self.mgr, "status", return_value={"running": True, "pid": 123}), \
             patch.object(manager.plataforma, "matar", return_value=True) as kill, \
             patch.object(manager, "_pid_alive", side_effect=[True, True, False]), \
             patch.object(manager.time, "monotonic", side_effect=[0, 13, 13, 13]), \
             patch.object(manager.time, "sleep"):
            self.assertTrue(self.mgr.stop()["ok"])
            kill.assert_called_with(123, forcado=True)
        self.assertFalse(self.path.exists())

    def test_force_signal_without_death_is_not_success(self):
        self.write({"pid": 123})
        with patch.object(self.mgr, "status", return_value={"running": True, "pid": 123}), \
             patch.object(manager.plataforma, "matar", return_value=True), \
             patch.object(manager, "_pid_alive", return_value=True), \
             patch.object(manager.time, "monotonic", side_effect=[0, 13, 13, 19]), patch.object(manager.time, "sleep"):
            self.assertFalse(self.mgr.stop()["ok"])
        self.assertTrue(self.path.exists())
