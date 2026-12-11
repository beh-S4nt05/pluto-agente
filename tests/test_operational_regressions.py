"""Operational regressions: no real MCP service or Whisper download."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pluto import activity, mcp_client, notify, stt, supervisor


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.s = supervisor.McpSupervisor(SimpleNamespace())
        self.mgr = Mock()
        self.mgr.status.return_value = [{"name": "example", "state": "ativo"}]
        self.mgr._servers = {}
        for target, name, kwargs in (
            (mcp_client, "get_manager", {"return_value": self.mgr}),
            (notify, "push", {}), (activity, "log", {}),
        ):
            p = patch.object(target, name, **kwargs)
            p.start()
            self.addCleanup(p.stop)

    def test_notification_failure_does_not_change_restart_outcome(self):
        notify.push.side_effect = OSError("synthetic notification error")
        result = self.s.check_once()
        self.assertEqual(result, [{"name": "example", "restarted": True, "error": None}])
        self.assertNotIn("example", self.s._next_try)
        activity.log.assert_called_once()
        self.assertIn("falha de notificação (OSError)", activity.log.call_args.args[2])

    def test_retry_backoff_and_recovery(self):
        self.mgr.restart_server.side_effect = RuntimeError("synthetic failure")
        with patch.object(supervisor.time, "time", return_value=100):
            self.assertFalse(self.s.check_once()[0]["restarted"])
            self.assertEqual(self.s._next_try["example"], 160)
            self.assertEqual(self.s.check_once(), [])
        self.mgr.restart_server.assert_called_once_with("example")
        self.mgr.restart_server.side_effect = None
        with patch.object(supervisor.time, "time", return_value=160):
            self.assertTrue(self.s.check_once()[0]["restarted"])
        self.assertNotIn("example", self.s._next_try)
        self.assertEqual(self.s._fails["example"], 0)

    def test_backoff_is_bounded_after_many_failures(self):
        self.s._fails["example"] = 1000000
        self.mgr.restart_server.side_effect = RuntimeError("synthetic failure")
        with patch.object(supervisor.time, "time", return_value=100):
            self.assertFalse(self.s.check_once()[0]["restarted"])
        self.assertEqual(self.s._next_try["example"], 100 + supervisor.BACKOFF_CAP_S)

    def test_inactive_and_live_services_not_restarted(self):
        self.mgr.status.return_value.append({"name": "disabled", "state": "inativo"})
        self.mgr._servers["example"] = SimpleNamespace(alive=lambda: True)
        self.assertEqual(self.s.check_once(), [])
        self.mgr.restart_server.assert_not_called()

    def test_lifecycle_is_idempotent(self):
        with patch.object(supervisor.threading, "Thread") as thread:
            self.s.cfg.mcp_autorestart = False
            self.s.start()
            thread.assert_not_called()
            self.s.cfg.mcp_autorestart = True
            self.s.start()
            self.s.start()
            thread.assert_called_once()
            thread.return_value.start.assert_called_once()
            self.s.stop()
            self.assertTrue(self.s._stop.is_set())

    def test_loop_continues_after_exception(self):
        with patch.object(self.s._stop, "wait", side_effect=[False, False, True]), \
             patch.object(self.s, "check_once", side_effect=[RuntimeError("synthetic"), []]) as check:
            self.s._loop()
            self.assertEqual(check.call_count, 2)

    def test_manager_failure_and_liveness_failure(self):
        mcp_client.get_manager.side_effect = RuntimeError("synthetic")
        self.assertEqual(self.s.check_once(), [])
        mcp_client.get_manager.side_effect = None
        self.mgr._servers["example"] = Mock()
        self.mgr._servers["example"].alive.side_effect = RuntimeError("synthetic")
        activity.log.side_effect = OSError("synthetic")
        self.assertTrue(self.s.check_once()[0]["restarted"])


class SpeechTests(unittest.TestCase):
    def test_empty_and_missing_dependency(self):
        with patch.dict(sys.modules, {"faster_whisper": None}):
            self.assertFalse(stt.stt_available())
            self.assertFalse(stt.transcribe(SimpleNamespace(), b"")["ok"])
            result = stt.transcribe(SimpleNamespace(), b"synthetic")
            self.assertFalse(result["ok"])
            self.assertEqual(result["msg"], stt.STT_INSTALL_HINT)

    def test_transcription_cache_language_and_fallback(self):
        model = Mock()
        model.transcribe.return_value = ([SimpleNamespace(text=" um "), SimpleNamespace(text="dois ")],
                                         SimpleNamespace(language="pt"))
        factory = Mock(return_value=model)
        fake = SimpleNamespace(WhisperModel=factory)
        with patch.dict(sys.modules, {"faster_whisper": fake}), patch.object(stt, "_MODELS", {}):
            self.assertTrue(stt.stt_available())
            cfg = SimpleNamespace(stt_model="unknown", stt_language=" ")
            result = stt.transcribe(cfg, b"synthetic")
            self.assertEqual(result, {"ok": True, "text": "um dois", "language": "pt", "model": "base"})
            self.assertEqual(model.transcribe.call_args.args[0].getvalue(), b"synthetic")
            self.assertEqual(model.transcribe.call_args.kwargs, {"language": None, "beam_size": 5, "vad_filter": True})
            model.transcribe.return_value = ([], SimpleNamespace())
            self.assertEqual(stt.transcribe(SimpleNamespace(stt_language="en"), b"synthetic")["language"], "en")
            factory.assert_called_once_with("base", device="cpu", compute_type="int8")
            self.assertEqual(stt.transcribe(SimpleNamespace(stt_model="tiny"), b"synthetic")["model"], "tiny")
            self.assertEqual(factory.call_count, 2)
