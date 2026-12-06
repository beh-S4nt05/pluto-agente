"""Local metrics must tolerate malformed records without inventing values."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import metrics


class MetricsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cfg = SimpleNamespace(data_dir=Path(temp.name))
        self.path = self.cfg.data_dir / "metrics.jsonl"

    def test_malformed_records_do_not_break_dashboard(self):
        metrics.record(self.cfg, "agent", "model", 2, 10, 5, 1)
        with self.path.open("a", encoding="utf-8") as stream:
            for bad in (None, [], 3, {"agent": "agent", "duration_s": 1, "tok_s": "bad"},
                        {"agent": "agent", "duration_s": float("nan")},
                        {"agent": "agent", "duration_s": 1, "tok_s": True},
                        {"agent": "agent", "duration_s": 10**400},
                        {"agent": "agent", "duration_s": -1}):
                stream.write(json.dumps(bad) + "\n")
            stream.write("{broken\n")
        self.assertEqual(len(metrics.recent(self.cfg, agent="agent")), 1)
        self.assertEqual(metrics.summary(self.cfg), {"n": 1, "avg_tok_s": 5.0,
                                                    "avg_duration_s": 2.0, "spark": [5.0]})

    def test_limits_pruning_and_missing_data(self):
        self.assertEqual(metrics.summary(self.cfg), {"n": 0})
        with patch.object(metrics, "MAX_LINES", 3):
            for i in range(54):
                metrics.record(self.cfg, "agent", "model", i, 0, None, 0)
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 3)
        self.assertEqual(metrics.recent(self.cfg, limit=1)[0]["duration_s"], 53.0)
        self.assertEqual(metrics.recent(self.cfg, agent="other"), [])
        self.assertIsNone(metrics.summary(self.cfg)["avg_tok_s"])

    def test_read_and_write_io_errors(self):
        metrics.record(self.cfg, "agent", "model", 1, 1, 1, 1)
        with patch.object(Path, "read_text", side_effect=OSError("synthetic")):
            self.assertEqual(metrics.recent(self.cfg), [])
            metrics.record(self.cfg, "agent", "model", 1, 1, 1, 1)
        with patch.object(Path, "open", side_effect=OSError("synthetic")):
            metrics.record(self.cfg, "agent", "model", 1, 1, 1, 1)
        self.assertEqual(len(metrics.recent(self.cfg)), 2)
