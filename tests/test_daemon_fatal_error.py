"""Fatal daemon errors must propagate instead of reporting successful shutdown."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import daemon


class DaemonFatalErrorTests(unittest.TestCase):
    def test_storage_error_propagates_and_pending_task_remains(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = SimpleNamespace(mock=True, model="fake", ollama_url="local",
                                  heartbeat_path=root / "heartbeat.json",
                                  spool_dir=root / "tasks", done_dir=root / "tasks" / "done")
            cfg.ensure_dirs = lambda: cfg.done_dir.mkdir(parents=True, exist_ok=True)
            task = daemon.enqueue(cfg, "synthetic request")
            write = Path.write_text

            def fail_result(path, *args, **kwargs):
                if path.parent == cfg.done_dir:
                    raise OSError("synthetic storage error")
                return write(path, *args, **kwargs)

            brain = SimpleNamespace(run=lambda *args, **kwargs: "finished")
            with patch.object(daemon, "Agent", return_value=brain), \
                 patch.object(daemon.signal, "signal"), \
                 patch.object(Path, "write_text", fail_result), \
                 self.assertRaisesRegex(OSError, "synthetic storage error"):
                daemon.run_daemon(cfg)
            self.assertTrue((cfg.spool_dir / (task["id"] + ".json")).exists())
            self.assertFalse(cfg.heartbeat_path.exists())
