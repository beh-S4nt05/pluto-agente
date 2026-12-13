"""Passive specialist status must not start a competence exam."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pluto import specialists


class SpecialistSnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cfg = SimpleNamespace(data_dir=Path(temp.name))
        self.path = specialists._arquivo_exames(self.cfg)

    def snapshot(self):
        with patch.object(specialists, "exame", side_effect=AssertionError("unexpected exam")), \
             patch.object(specialists, "invocar", side_effect=AssertionError("unexpected inference")):
            return {item["nome"]: item["exame"] for item in specialists.estado_especialistas(self.cfg)}

    def test_missing_cache_is_unknown_and_read_only(self):
        data = self.snapshot()
        self.assertEqual(set(data), set(specialists.ESPECIALISTAS))
        self.assertTrue(all(v["aprovado"] is None for v in data.values()))
        self.assertFalse(self.path.exists())

    def test_cached_results_are_distinct_and_not_modified(self):
        raw = json.dumps({"revisor": {"aprovado": True, "ts": 1},
                          "debugger": {"aprovado": False, "motivo": "reprovado"},
                          "pesquisador": {"aprovado": "true"}, "seguranca": []})
        self.path.write_text(raw, encoding="utf-8")
        data = self.snapshot()
        self.assertIs(data["revisor"]["aprovado"], True)
        self.assertIs(data["debugger"]["aprovado"], False)
        self.assertIsNone(data["pesquisador"]["aprovado"])
        self.assertIsNone(data["seguranca"]["aprovado"])
        self.assertEqual(self.path.read_text(encoding="utf-8"), raw)

    def test_malformed_cache_remains_unknown(self):
        for raw in (b"[1]", b"{bad", b"\xff"):
            with self.subTest(raw=raw):
                self.path.write_bytes(raw)
                self.assertTrue(all(v["aprovado"] is None for v in self.snapshot().values()))
                self.assertEqual(self.path.read_bytes(), raw)

    def test_active_exam_rebuilds_invalid_cache(self):
        self.path.write_text('{"revisor": []}', encoding="utf-8")
        with patch.object(specialists, "invocar", return_value={"ok": True, "veredito": {"texto": "soma"}}) as invoke:
            self.assertTrue(specialists.exame(self.cfg, "revisor")["aprovado"])
            self.assertTrue(specialists.exame(self.cfg, "revisor")["aprovado"])
            invoke.assert_called_once()
        self.assertIs(self.snapshot()["revisor"]["aprovado"], True)
