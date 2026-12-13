"""Transport regressions with deterministic HTTP responses; no network."""
import json
import threading
import unittest
from unittest.mock import Mock, patch

import requests
from pluto.ollama_client import OllamaClient, OllamaError


def response(*chunks, status=200):
    r = Mock(status_code=status, text="synthetic response")
    r.iter_lines.return_value = iter(json.dumps(c).encode() for c in chunks)
    return r


class OllamaTransportTests(unittest.TestCase):
    def setUp(self):
        self.client = OllamaClient("http://localhost:11434/", timeout=9)

    def test_chat_complete_and_parameters(self):
        r = response({"message": {"content": "hello"}}, {"done": True})
        with patch("pluto.ollama_client.requests.post", return_value=r) as post:
            chunks = list(self.client.chat_stream("m", [], tools=[{}], options={"temperature": 0}, keep_alive=0))
        self.assertEqual(chunks[-1], {"done": True})
        post.assert_called_once_with("http://localhost:11434/api/chat", stream=True, timeout=(15, 9),
                                     json={"model": "m", "messages": [], "stream": True, "tools": [{}],
                                           "options": {"temperature": 0}, "keep_alive": 0})
        r.close.assert_called_once()

    def test_chat_truncated_stream_is_failure(self):
        r = response({"message": {"content": "partial"}})
        with patch("pluto.ollama_client.requests.post", return_value=r):
            it = self.client.chat_stream("m", [])
            self.assertEqual(next(it)["message"]["content"], "partial")
            with self.assertRaises(OllamaError):
                next(it)
        r.close.assert_called_once()

    def test_chat_http_and_payload_errors_close_response(self):
        for r in (response(status=503), response({"error": "synthetic"}), response([]), response({"done": "yes"})):
            with self.subTest(response=r), patch("pluto.ollama_client.requests.post", return_value=r):
                with self.assertRaises(OllamaError):
                    list(self.client.chat_stream("m", []))
                r.close.assert_called_once()

    def test_chat_cancel_and_explicit_generator_close(self):
        cancel = threading.Event()
        cancel.set()
        with patch("pluto.ollama_client.requests.post") as post:
            self.assertEqual(list(self.client.chat_stream("m", [], cancel=cancel)), [])
            post.assert_not_called()
        for explicit_close in (False, True):
            with self.subTest(explicit_close=explicit_close):
                cancel.clear()
                r = response({"message": {"content": "one"}}, {"done": True})
                with patch("pluto.ollama_client.requests.post", return_value=r):
                    it = self.client.chat_stream("m", [], cancel=cancel)
                    self.assertEqual(next(it)["message"]["content"], "one")
                    if explicit_close:
                        it.close()
                    else:
                        cancel.set()
                        self.assertEqual(list(it), [])
                r.close.assert_called_once()

    def test_chat_retries_connection_then_succeeds(self):
        r = response({"done": True})
        with patch("pluto.ollama_client.requests.post", side_effect=[requests.ConnectionError(), r]) as post, \
             patch.object(self.client, "is_running", return_value=True), \
             patch("pluto.ollama_client.time.sleep") as sleep:
            self.assertEqual(list(self.client.chat_stream("m", [])), [{"done": True}])
            self.assertEqual(post.call_count, 2)
            sleep.assert_called_once_with(1.5)
        r.close.assert_called_once()

    def test_chat_connection_errors(self):
        with patch("pluto.ollama_client.requests.post", side_effect=requests.ConnectionError()), \
             patch.object(self.client, "is_running", return_value=False):
            with self.assertRaises(OllamaError):
                list(self.client.chat_stream("m", []))
        r = response()
        r.iter_lines.side_effect = requests.ConnectionError()
        with patch("pluto.ollama_client.requests.post", return_value=r):
            with self.assertRaises(OllamaError):
                list(self.client.chat_stream("m", []))
        r.close.assert_called_once()

    def test_chat_blank_and_invalid_json_lines(self):
        r = response()
        r.iter_lines.return_value = iter([b"", b"bad", b'{"done":true}'])
        with patch("pluto.ollama_client.requests.post", return_value=r):
            self.assertEqual(list(self.client.chat_stream("m", [])), [{"done": True}])
        r.close.assert_called_once()

    def test_pull_success_and_progress(self):
        r = response({"status": "downloading", "completed": 10}, {"status": "success"})
        progress = Mock()
        with patch("pluto.ollama_client.requests.post", return_value=r):
            self.client.pull("m", progress)
        self.assertEqual(progress.call_count, 2)
        r.close.assert_called_once()

    def test_pull_incomplete_and_invalid_payloads(self):
        for r in (response({"status": "downloading"}), response([]), response({"error": "synthetic"})):
            with self.subTest(response=r), patch("pluto.ollama_client.requests.post", return_value=r):
                with self.assertRaises(OllamaError):
                    self.client.pull("m")
                r.close.assert_called_once()
        r = response()
        r.iter_lines.return_value = iter([b"", b"broken"])
        with patch("pluto.ollama_client.requests.post", return_value=r):
            with self.assertRaises(OllamaError):
                self.client.pull("m")
        r.close.assert_called_once()

    def test_pull_http_error_and_cancellation(self):
        r = response()
        r.raise_for_status.side_effect = requests.HTTPError()
        with patch("pluto.ollama_client.requests.post", return_value=r):
            with self.assertRaises(OllamaError):
                self.client.pull("m")
        r.close.assert_called_once()
        cancel = threading.Event()
        cancel.set()
        with patch("pluto.ollama_client.requests.post") as post:
            with self.assertRaises(OllamaError):
                self.client.pull("m", cancel=cancel)
            post.assert_not_called()
        cancel.clear()
        r = response({"status": "downloading"}, {"status": "success"})
        with patch("pluto.ollama_client.requests.post", return_value=r):
            with self.assertRaises(OllamaError):
                self.client.pull("m", lambda _: cancel.set(), cancel=cancel)
        r.close.assert_called_once()

    def test_status_and_model_metadata(self):
        r = response()
        r.json.return_value = {"version": "test", "models": [{"name": "m", "size": 2}, {}]}
        with patch("pluto.ollama_client.requests.get", return_value=r):
            self.assertTrue(self.client.is_running())
            self.assertEqual(self.client.version(), "test")
            self.assertEqual(self.client.list_models(), ["m", "?"])
            self.assertEqual(self.client.model_details(), r.json()["models"])
            self.assertEqual(self.client.ps(), r.json()["models"])
        with patch("pluto.ollama_client.requests.get", side_effect=requests.ConnectionError()):
            self.assertFalse(self.client.is_running())
            self.assertIsNone(self.client.version())
            self.assertEqual(self.client.list_models(), [])
            self.assertEqual(self.client.model_details(), [])
            self.assertEqual(self.client.ps(), [])

    def test_delete_and_generation(self):
        r = response()
        r.json.return_value = {"response": "ok"}
        with patch("pluto.ollama_client.requests.delete", return_value=r) as delete:
            self.client.delete_model("m")
            delete.assert_called_once_with("http://localhost:11434/api/delete", json={"model": "m"}, timeout=30)
            r.status_code = 500
            with self.assertRaises(OllamaError):
                self.client.delete_model("m")
        with patch("pluto.ollama_client.requests.post", return_value=r):
            with self.assertRaises(OllamaError):
                self.client.test_generation("m")
            r.status_code = 200
            self.assertEqual(self.client.test_generation("m")["response"], "ok")
