"""A failed DLP filter never permits an unfiltered external request."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pluto import arena, llm_providers, varredura
from pluto.ollama_client import OllamaError


class EgressFailureTests(unittest.TestCase):
    def test_transport_blocks_mask_failure_and_invalid_result(self):
        messages = [{"role": "user", "content": "synthetic private case"}]
        for value in (RuntimeError("private failure"), None, []):
            with self.subTest(value=value), patch.object(varredura, "mascarar") as mask:
                if isinstance(value, Exception):
                    mask.side_effect = value
                else:
                    mask.return_value = value
                with self.assertRaisesRegex(OllamaError, "DLP"):
                    llm_providers.dlp_messages(messages)
                self.assertTrue(llm_providers.payload_sensivel(messages))
        self.assertEqual(messages[0]["content"], "synthetic private case")

    def test_transport_preserves_valid_contract_and_input(self):
        messages = [{"role": "user", "content": "private"}]
        with patch.object(varredura, "mascarar", return_value="filtered"):
            self.assertEqual(llm_providers.dlp_messages(messages),
                             [{"role": "user", "content": "filtered"}])
            self.assertTrue(llm_providers.payload_sensivel(messages))
        self.assertEqual(messages[0]["content"], "private")
        with patch.object(varredura, "mascarar", side_effect=lambda s: s):
            self.assertEqual(llm_providers.dlp_messages(messages), messages)
            self.assertFalse(llm_providers.payload_sensivel(messages))

    def test_malformed_message_cannot_leave_transport(self):
        for messages in ([None], [{"content": ["private"]}]):
            with self.subTest(messages=messages):
                with self.assertRaisesRegex(OllamaError, "DLP"):
                    llm_providers.dlp_messages(messages)
                self.assertTrue(llm_providers.payload_sensivel(messages))

    def test_arena_blocks_before_provider_or_judge(self):
        for value in (RuntimeError("private failure"), None, []):
            with self.subTest(value=value), patch.object(varredura, "mascarar") as mask, \
                 patch.object(arena, "_auditar") as audit:
                if isinstance(value, Exception):
                    mask.side_effect = value
                else:
                    mask.return_value = value
                client, judge = Mock(), Mock()
                result = arena.rodar(SimpleNamespace(), "synthetic private case",
                                     _pool=[("test", client)], _local=judge)
                self.assertFalse(result["ok"])
                self.assertIn("DLP", result["msg"])
                self.assertNotIn("private failure", str(result))
                client.chat_stream.assert_not_called()
                judge.assert_not_called()
                audit.assert_called_once()

    def test_direct_client_never_calls_transport_on_filter_failure(self):
        client = object.__new__(llm_providers.ExternalClient)
        client.model = "synthetic"
        messages = [{"role": "user", "content": "private"}]
        with patch.object(varredura, "mascarar", side_effect=RuntimeError("private")), \
             patch.object(client, "_stream") as transport:
            with self.assertRaisesRegex(OllamaError, "DLP"):
                list(client.chat_stream("m", messages))
            transport.assert_not_called()

    def test_router_uses_local_when_classification_fails(self):
        external, local = Mock(), Mock()
        local.chat_stream.return_value = iter([{"message": {"content": "local"}}])
        client = llm_providers.FallbackClient(external, local)
        messages = [{"role": "user", "content": "private"}]
        with patch.object(varredura, "mascarar", side_effect=RuntimeError("private")), \
             patch.object(client, "_nota"):
            self.assertEqual(list(client.chat_stream("m", messages)),
                             [{"message": {"content": "local"}}])
        self.assertTrue(client.usou_fallback)
        external.chat_stream.assert_not_called()
        local.chat_stream.assert_called_once_with("m", messages, tools=None, options=None,
                                                  cancel=None, keep_alive=None)
