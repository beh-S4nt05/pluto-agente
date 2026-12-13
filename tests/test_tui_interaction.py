"""Terminal UI: dispatch, confirmation, history, events and interruption."""
import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pluto import autonomy, comandos, mencoes, tui


class TuiTests(unittest.TestCase):
    def setUp(self):
        self.cfg = SimpleNamespace(model="synthetic", mock=True, ollama_url="local", data_dir="temporary")

    def test_command_confirmation(self):
        with patch.object(tui, "is_dangerous", return_value=False), \
             patch.object(autonomy, "confirma_todo_comando", return_value=False), \
             patch("builtins.input") as ask:
            self.assertTrue(tui._confirm_dangerous("list_dir", {}, self.cfg))
            self.assertTrue(tui._confirm_dangerous("run_command", {"command": "synthetic"}, self.cfg))
            ask.assert_not_called()
        with patch.object(tui, "is_dangerous", return_value=False), \
             patch.object(autonomy, "confirma_todo_comando", return_value=True), \
             patch.object(tui, "_emit"), \
             patch("builtins.input", side_effect=["sim", "n", EOFError(), KeyboardInterrupt()]):
            self.assertTrue(tui._confirm_dangerous("run_command", {}, self.cfg))
            for _ in range(3):
                self.assertFalse(tui._confirm_dangerous("run_command", {}, self.cfg))
        with patch.object(tui, "is_dangerous", return_value=True), \
             patch.object(autonomy, "confirma_todo_comando", side_effect=RuntimeError("synthetic")), \
             patch.object(tui, "_emit"), patch("builtins.input", return_value="n"):
            self.assertFalse(tui._confirm_dangerous("run_command", {}, self.cfg))

    def test_plain_chat_dispatch_events_reset_and_interrupt(self):
        histories = []
        def run(history, on_event, allow_tool):
            histories.append([dict(m) for m in history])
            if len(histories) == 3:
                raise KeyboardInterrupt()
            self.assertTrue(allow_tool("list_dir", {}))
            on_event({"type": "tool_start", "name": "one", "args": {"path": "."}})
            on_event({"type": "tool_start", "name": "two"})
            on_event({"type": "token", "content": "streamed"})
            on_event({"type": "tool_start", "name": "three"})
            on_event({"type": "error", "message": "synthetic event"})
            return "answer"
        out = io.StringIO()
        with redirect_stdout(out), patch.object(tui, "HAS_RICH", False), \
             patch.object(tui, "Agent", return_value=SimpleNamespace(run=run)), \
             patch.object(tui, "tool_summary", return_value="available"), \
             patch.object(comandos, "executar", side_effect=["help text", RuntimeError("synthetic")]) as dispatch, \
             patch.object(mencoes, "expandir", side_effect=[" attachment", RuntimeError("synthetic"), None]), \
             patch("builtins.input", side_effect=["", "/tools", "/help arg", "first", "/reset", "/unknown", "interrupt", "/sai"]):
            tui.run_chat(self.cfg)
        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual(dispatch.call_args_list[0].args, (self.cfg, "/help", "arg", "cli"))
        self.assertEqual(histories[0], [{"role": "user", "content": "first attachment"}])
        self.assertEqual(histories[1], [{"role": "user", "content": "/unknown"}])
        self.assertEqual(histories[2][-2:], [{"role": "assistant", "content": "answer"}, {"role": "user", "content": "interrupt"}])
        for fragment in ("available", "help text", "streamed", "synthetic event", "interrompido", "até logo"):
            self.assertIn(fragment, out.getvalue())

    def test_rich_output_and_eof(self):
        console = Mock()
        panel = Mock(return_value="rendered")
        def run(history, on_event, allow_tool):
            on_event({"type": "tool_start", "name": "inspect"})
            on_event({"type": "token", "content": "text"})
            return "rich answer"
        self.cfg.mock = False
        with redirect_stdout(io.StringIO()), patch.object(tui, "HAS_RICH", True), \
             patch.object(tui, "console", console), patch.object(tui, "Panel", panel, create=True), \
             patch.object(tui, "Markdown", Mock(), create=True), \
             patch.object(tui, "tool_summary", return_value="available"), \
             patch.object(tui, "Agent", return_value=SimpleNamespace(run=run)), \
             patch.object(mencoes, "expandir", return_value=None), \
             patch("builtins.input", side_effect=["request", EOFError()]):
            tui.run_chat(self.cfg)
        console.print.assert_any_call("rendered")
        self.assertTrue(any("inspect" in str(call) for call in console.print.call_args_list))
        panel.assert_called_once()
