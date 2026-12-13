"""Omniroute lifecycle: never signal invalid PIDs or claim unconfirmed stops."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import omniroute as om, plataforma


class OmnirouteLifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cfg = SimpleNamespace(data_dir=Path(temp.name))
        self.pid = om._pid_file(self.cfg)
        self.pid.parent.mkdir()

    def test_invalid_pid_is_never_signalled(self):
        for value in ("0", "-1", "1", "bad", "2147483648"):
            with self.subTest(value=value), patch.object(plataforma, "matar") as kill, \
                 patch.object(plataforma, "liveness") as live, patch("os.kill") as signal:
                self.pid.write_text(value, encoding="utf-8")
                self.assertFalse(om.rodando(self.cfg))
                self.assertFalse(om.stop(self.cfg)["ok"])
                self.assertTrue(self.pid.exists())
                kill.assert_not_called()
                live.assert_not_called()
                signal.assert_not_called()

    def test_failed_signal_preserves_pid_and_installation(self):
        self.pid.write_text("123", encoding="utf-8")
        with patch.object(plataforma, "liveness", return_value=True), \
             patch.object(plataforma, "matar", return_value=False):
            self.assertFalse(om.stop(self.cfg)["ok"])
            self.assertFalse(om.remover(self.cfg)["ok"])
        self.assertTrue(self.pid.exists())

    def test_accepted_signal_not_confirmed_dead(self):
        self.pid.write_text("123", encoding="utf-8")
        with patch.object(plataforma, "liveness", return_value=True), \
             patch.object(plataforma, "matar", return_value=True), \
             patch("time.monotonic", side_effect=[0, 6]), patch("time.sleep"):
            self.assertFalse(om.stop(self.cfg)["ok"])
        self.assertTrue(self.pid.exists())

    def test_confirmed_exit_clears_pid(self):
        self.pid.write_text("123", encoding="utf-8")
        with patch.object(plataforma, "liveness", side_effect=[True, False]), \
             patch.object(plataforma, "matar", return_value=True) as kill:
            self.assertTrue(om.stop(self.cfg)["ok"])
        kill.assert_called_once_with(123)
        self.assertFalse(self.pid.exists())

    def test_dead_process_does_not_receive_signal(self):
        self.pid.write_text("123", encoding="utf-8")
        with patch.object(plataforma, "liveness", return_value=False), \
             patch.object(plataforma, "matar") as kill:
            self.assertTrue(om.stop(self.cfg)["ok"])
        kill.assert_not_called()
        self.assertFalse(self.pid.exists())

    def test_removal_io_failure_is_reported(self):
        with patch("shutil.rmtree", side_effect=OSError("synthetic")):
            self.assertFalse(om.remover(self.cfg)["ok"])
        self.assertTrue(self.pid.parent.exists())
