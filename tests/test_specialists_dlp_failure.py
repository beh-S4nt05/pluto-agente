"""Failure of the DLP boundary must not pass raw input to a provider."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pluto import specialists, varredura


class SpecialistDlpTests(unittest.TestCase):
    def test_mask_failure_is_blocked_without_raw_data_in_audit(self):
        pool = Mock()
        private = "synthetic-private-case"
        with patch.object(varredura, "mascarar", side_effect=RuntimeError(private)), \
             patch.object(specialists, "_auditar") as audit:
            result = specialists.invocar(SimpleNamespace(), "revisor", private, _pool=pool, pular_exame=True)
        self.assertFalse(result["ok"])
        self.assertIsNone(result["provedor"])
        self.assertIn("DLP", result["motivo"])
        self.assertNotIn(private, str(result))
        self.assertNotIn(private, str(audit.call_args))
        pool.invocar.assert_not_called()
        audit.assert_called_once()

    def test_invalid_mask_result_is_blocked(self):
        for invalid in (None, [], 123):
            with self.subTest(invalid=invalid), patch.object(varredura, "mascarar", return_value=invalid), \
                 patch.object(specialists, "_auditar"):
                pool = Mock()
                result = specialists.invocar(SimpleNamespace(), "revisor", "private", _pool=pool, pular_exame=True)
                self.assertFalse(result["ok"])
                pool.invocar.assert_not_called()

    def test_successful_mask_passes_only_filtered_case(self):
        pool = Mock()
        pool.invocar.return_value = ("test", "not-json")
        with patch.object(varredura, "mascarar", return_value="filtered"), \
             patch.object(specialists, "_auditar"):
            result = specialists.invocar(SimpleNamespace(), "revisor", "private", _pool=pool, pular_exame=True)
        self.assertFalse(result["ok"])
        self.assertEqual(pool.invocar.call_args.args[0][-1]["content"], "CASO:\nfiltered")
