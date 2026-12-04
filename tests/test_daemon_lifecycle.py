"""Exercise actual daemon queue, file heartbeat and shutdown with a fake brain."""
import json
import signal
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import daemon
from pluto.heartbeat import Heartbeat


def config(root):
    root = Path(root)
    cfg = SimpleNamespace(mock=True, model="fake", ollama_url="local",
                          heartbeat_path=root / "heartbeat.json",
                          spool_dir=root / "tasks", done_dir=root / "tasks" / "done")
    cfg.ensure_dirs = lambda: cfg.done_dir.mkdir(parents=True, exist_ok=True)
    return cfg


class DaemonLifecycleTests(unittest.TestCase):
    def test_queue_and_bounded_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config(tmp)
            task = daemon.enqueue(cfg, "  synthetic request  ")
            self.assertEqual(task["input"], "synthetic request")
            (cfg.spool_dir / "bad.json").write_text("!", encoding="utf-8")
            for i in range(55):
                (cfg.done_dir / f"{i:03d}.json").write_text(json.dumps({"i": i}), encoding="utf-8")
            (cfg.done_dir / "bad.json").write_text("!", encoding="utf-8")
            records = daemon.list_tasks(cfg)
            self.assertEqual(records["pending"], [task])
            self.assertEqual(len(records["done"]), 50)
            self.assertEqual(records["done"][0]["i"], 54)
            self.assertEqual(records["done"][-1]["i"], 5)

    def test_long_work_and_error_result(self):
        for should_fail in (False, True):
            with self.subTest(should_fail=should_fail), tempfile.TemporaryDirectory() as tmp:
                cfg = config(tmp)
                task = daemon.enqueue(cfg, "synthetic task")
                handlers = {}
                states = []
                refreshed = threading.Event()
                writer = daemon._write_heartbeat

                def publish(c, status, tid, started_at):
                    writer(c, status, tid, started_at)
                    states.append(json.loads(c.heartbeat_path.read_text(encoding="utf-8")))
                    if sum(x["status"] == "running" for x in states) >= 2:
                        refreshed.set()

                def run(messages, on_event):
                    try:
                        if not refreshed.wait(2):
                            raise RuntimeError("heartbeat did not refresh")
                        on_event({"type": "tool_end", "name": "test", "ok": True, "output": "x" * 1600})
                        if should_fail:
                            raise ValueError("synthetic error")
                        return "finished"
                    finally:
                        handlers[signal.SIGTERM](signal.SIGTERM, None)

                with patch.object(daemon, "Agent", return_value=SimpleNamespace(run=run)), \
                     patch.object(daemon.signal, "signal", side_effect=lambda sig, fn: handlers.update({sig: fn})), \
                     patch.object(daemon, "_write_heartbeat", side_effect=publish), \
                     patch.object(daemon, "Heartbeat", side_effect=lambda pub, err: Heartbeat(pub, err, .01)), \
                     patch.object(daemon.time, "sleep", return_value=None), \
                     self.assertRaises(SystemExit) as exit_info:
                    daemon.run_daemon(cfg)
                self.assertEqual(exit_info.exception.code, 0)
                self.assertTrue(refreshed.is_set())
                active = [x for x in states if x["status"] == "running"]
                self.assertGreaterEqual(len(active), 2)
                self.assertTrue(all(x["task"] == task["id"] for x in active))
                self.assertGreater(active[-1]["ts"], active[0]["ts"])
                self.assertEqual(states[-1]["status"], "stopping")
                self.assertFalse(cfg.heartbeat_path.exists())
                records = daemon.list_tasks(cfg)
                self.assertEqual(records["pending"], [])
                result = records["done"][0]
                self.assertEqual(result["status"], "error" if should_fail else "ok")
                self.assertEqual(result["output"], "[erro interno] ValueError: synthetic error" if should_fail else "finished")
                self.assertEqual(len(result["tools"][0]["output"]), 1500)
