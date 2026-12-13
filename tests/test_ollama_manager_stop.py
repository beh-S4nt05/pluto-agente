"""Regression of truthful shutdown and restart; no real signals or API calls."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import manager


class OllamaStopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "ollama.pid"
        self.path.write_text("123", encoding="utf-8")
        cfg = SimpleNamespace(mock=False, ollama_pidfile=self.path,
                              ollama_url="http://127.0.0.1:11434")
        with patch.object(manager, "OllamaClient", create=True):
            self.mgr = manager.OllamaManager(cfg)
        self.mgr.client = SimpleNamespace(is_running=lambda: True)
        for name, value in (("_systemd", False), ("_spawned_pid", 123)):
            p = patch.object(self.mgr, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def test_initial_signal_failure_preserves_pid(self):
        with patch.object(manager, "_pid_alive", return_value=True), \
             patch.object(manager.plataforma, "matar", return_value=False) as kill:
            self.assertFalse(self.mgr.stop()["ok"])
            kill.assert_called_once_with(123)
        self.assertTrue(self.path.exists())

    def test_force_does_not_confirm_death(self):
        with patch.object(manager, "_pid_alive", return_value=True), \
             patch.object(manager.plataforma, "matar", return_value=True) as kill, \
             patch.object(manager.time, "monotonic", side_effect=[0, 11, 11, 17]), \
             patch.object(manager.time, "time", side_effect=[0, 11]), \
             patch.object(manager.time, "sleep"):
            self.assertFalse(self.mgr.stop()["ok"])
            kill.assert_called_with(123, forcado=True)
        self.assertTrue(self.path.exists())

    def test_graceful_death_and_api_down(self):
        with patch.object(manager, "_pid_alive", side_effect=[True, False, False]), \
             patch.object(manager.plataforma, "matar", return_value=True) as kill, \
             patch.object(self.mgr.client, "is_running", side_effect=[True, False]), \
             patch.object(manager.time, "sleep"):
            self.assertTrue(self.mgr.stop()["ok"])
            kill.assert_called_once_with(123)
        self.assertFalse(self.path.exists())

    def test_dead_pid_is_retired_even_if_api_still_responds(self):
        with patch.object(manager, "_pid_alive", side_effect=[True, False]), \
             patch.object(manager.plataforma, "matar", return_value=True):
            self.assertFalse(self.mgr.stop()["ok"])
        self.assertFalse(self.path.exists())

    def test_systemd_acknowledgement_is_not_api_shutdown(self):
        self.mgr._systemd.return_value = True
        with patch.object(manager, "_run", return_value=SimpleNamespace(returncode=0, stderr="")):
            self.assertFalse(self.mgr.stop()["ok"])

    def test_restart_does_not_start_on_failed_stop(self):
        failure = {"ok": False, "msg": "synthetic stop failure"}
        with patch.object(self.mgr, "stop", return_value=failure), \
             patch.object(self.mgr, "start") as start, patch.object(manager.time, "sleep"):
            self.assertEqual(self.mgr.restart(), failure)
            start.assert_not_called()
        with patch.object(self.mgr, "stop", return_value={"ok": True}), \
             patch.object(self.mgr, "start", return_value={"ok": True}) as start, \
             patch.object(manager.time, "sleep"):
            self.assertTrue(self.mgr.restart()["ok"])
            start.assert_called_once()
