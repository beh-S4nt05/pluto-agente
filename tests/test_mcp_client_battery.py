"""Bateria do pluto/mcp_client.py — o cliente MCP falando o PROTOCOLO
de verdade: StdioServer contra um subprocesso Python que responde
JSON-RPC 2.0 linha a linha (initialize → tools/list → tools/call →
recursos/prompts), e HTTPServer contra um servidor HTTP local real
(JSON e SSE). Sem rede externa; tudo local e determinístico.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pluto.mcp_client import (
    HTTPServer,
    MCPError,
    StdioServer,
    _content_to_text,
    map_tool_name,
)

# ── servidor MCP stdio de verdade: JSON-RPC linha a linha ───────────
FAKE_STDIO = r'''
import json, sys
def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()
while True:
    line = sys.stdin.readline()
    if not line:
        break
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except Exception:
        continue
    sys.stderr.write("rpc: " + line[:70] + "\n")
    sys.stderr.flush()
    rid, method = req.get("id"), req.get("method")
    if rid is None:
        continue                          # notificação: sem resposta
    params = req.get("params") or {}
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": rid,
              "result": {"protocolVersion": "2024-11-05",
                         "serverInfo": {"name": "fake-stdio", "version": "9"}}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": rid,
              "result": {"tools": [
                  {"name": "eco", "description": "repete a mensagem"},
                  {"name": "soma", "description": "soma números"}]}})
    elif method == "tools/call":
        nome = params.get("name")
        if nome == "ruim":
            send({"jsonrpc": "2.0", "id": rid,
                  "result": {"isError": True,
                             "content": [{"type": "text", "text": "explodi"}]}})
        elif nome == "soma":
            send({"jsonrpc": "2.0", "id": rid,
                  "result": {"content": [{"type": "text",
                                          "text": str(sum(params["arguments"]["nums"]))}]}})
        else:
            send({"jsonrpc": "2.0", "id": rid,
                  "result": {"content": [{"type": "text",
                                          "text": params["arguments"].get("msg", "eco")}]}})
    elif method == "resources/list":
        send({"jsonrpc": "2.0", "id": rid,
              "result": {"resources": [{"uri": "fake://doc", "name": "Doc"}]}})
    elif method == "resources/read":
        uri = params.get("uri")
        if uri == "fake://bin":
            send({"jsonrpc": "2.0", "id": rid,
                  "result": {"contents": [{"uri": uri, "blob": "QUJD"}]}})
        else:
            send({"jsonrpc": "2.0", "id": rid,
                  "result": {"contents": [{"uri": uri, "text": "conteúdo do doc"}]}})
    elif method == "prompts/list":
        send({"jsonrpc": "2.0", "id": rid,
              "result": {"prompts": [{"name": "saudacao"}]}})
    elif method == "prompts/get":
        send({"jsonrpc": "2.0", "id": rid,
              "result": {"messages": [
                  {"role": "user", "content": {"type": "text", "text": "olá"}},
                  {"role": "assistant", "content": {"type": "image"}}]}})
    else:
        send({"jsonrpc": "2.0", "id": rid,
              "error": {"message": "desconhecido: " + str(method)}})
'''


class StdioProtocolo(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.srv = StdioServer("fake", sys.executable,
                               ["-c", FAKE_STDIO], timeout=10)

    def tearDown(self):
        self.srv.stop()
        os.environ.clear()
        os.environ.update(self._env)

    def test_handshake_e_ferramentas(self):
        r = self.srv.start()
        self.assertEqual(r["serverInfo"]["name"], "fake-stdio")
        self.assertTrue(self.srv.started)
        self.assertTrue(self.srv.alive())
        tools = self.srv.list_tools()
        self.assertEqual({t["name"] for t in tools}, {"eco", "soma"})

    def test_call_tool_texto_e_soma(self):
        self.srv.start()
        self.assertEqual(self.srv.call_tool("eco", {"msg": "pluto-mcp"}), "pluto-mcp")
        self.assertEqual(self.srv.call_tool("soma", {"nums": [1, 2, 3]}), "6")

    def test_call_tool_iserror_vira_mcperror(self):
        self.srv.start()
        with self.assertRaises(MCPError) as ctx:
            self.srv.call_tool("ruim", {})
        self.assertIn("explodi", str(ctx.exception))

    def test_recursos_texto_e_blob(self):
        self.srv.start()
        self.assertEqual(self.srv.list_resources()[0]["uri"], "fake://doc")
        self.assertEqual(self.srv.read_resource("fake://doc"), "conteúdo do doc")
        # blob → aviso honesto, não lixo binário
        self.assertEqual(self.srv.read_resource("fake://bin"),
                         "(conteúdo binário em base64)")

    def test_prompts_renderizados(self):
        self.srv.start()
        self.assertEqual(self.srv.list_prompts()[0]["name"], "saudacao")
        texto = self.srv.get_prompt("saudacao")
        self.assertIn("user: olá", texto)
        self.assertIn("(conteúdo não-texto)", texto)

    def test_stderr_tail_registra_diag(self):
        self.srv.start()
        self.srv.list_tools()
        self.assertTrue(self.srv.stderr_tail, "stderr vazio — sem diagnóstico")

    def test_metodo_desconhecido_vira_mcperror(self):
        self.srv.start()
        with self.assertRaises(MCPError):
            self.srv._rpc("metodo-x", {}, 5)

    def test_rpc_sem_processo_ativo(self):
        # nunca iniciado → erro claro, não silêncio
        with self.assertRaises(MCPError) as ctx:
            self.srv._rpc("tools/list", {}, 5)
        self.assertIn("não está ativo", str(ctx.exception))

    def test_timeout_aguardando_resposta(self):
        mudo = StdioServer("mudo", sys.executable,
                           ["-c", "import time; time.sleep(60)"], timeout=0.8)
        try:
            with self.assertRaises(MCPError) as ctx:
                mudo.start()
            self.assertIn("timeout", str(ctx.exception))
        finally:
            mudo.stop()

    def test_comando_inexistente_erro_claro(self):
        fantasma = StdioServer("fantasma", "comando-que-nao-existe-xyz")
        with self.assertRaises(MCPError) as ctx:
            fantasma.start()
        self.assertIn("comando não encontrado", str(ctx.exception))

    def test_stop_encerra_o_processo(self):
        import time as _t
        self.srv.start()
        proc = self.srv.proc                 # stop() solta a referência
        self.srv.stop()
        deadline = _t.monotonic() + 5
        while _t.monotonic() < deadline and proc.poll() is None:
            _t.sleep(0.1)
        self.assertIsNotNone(proc.poll(), "processo não encerrou")
        self.assertFalse(self.srv.alive())


# ── servidor HTTP MCP local (JSON e SSE) ────────────────────────────
class _Handler(BaseHTTPRequestHandler):
    def _send(self, body=None, status=200, ctype="application/json",
              sid=None, raw=None):
        data = raw if raw is not None else json.dumps(body or {}).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if sid:
            self.send_header("mcp-session-id", sid)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            self._send(status=400); return
        rid, method = req.get("id"), req.get("method")
        if method == "initialize":
            self._send({"jsonrpc": "2.0", "id": rid,
                        "result": {"serverInfo": {"name": "http-fake"}}},
                       sid="sess-42")
        elif rid is None:
            self._send(status=202)
        elif method == "tools/list":
            self._send({"jsonrpc": "2.0", "id": rid,
                        "result": {"tools": [{"name": "http_eco"}]}})
        elif method == "tools/call":
            self._send({"jsonrpc": "2.0", "id": rid,
                        "result": {"content": [{"type": "text", "text": "via-http"}]}})
        elif method == "boom":
            self._send({"jsonrpc": "2.0", "id": rid,
                        "error": {"message": "estourou no servidor"}})
        elif method == "http500":
            self._send(status=500, raw=b"erro interno")
        elif method == "sse":
            ev = ("event: message\ndata: " +
                  json.dumps({"jsonrpc": "2.0", "id": rid,
                              "result": {"content": [{"type": "text",
                                                      "text": "via-sse"}]}})
                  + "\n\n").encode()
            self._send(raw=ev, ctype="text/event-stream")
        else:
            self._send({"jsonrpc": "2.0", "id": rid, "result": {}})

    def log_message(self, *a):
        pass


class HTTPProtocolo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        self._env = dict(os.environ)
        os.environ["PLUTO_MOCK"] = "1"
        self.cli = HTTPServer("http-fake",
                              f"http://127.0.0.1:{self.port}/", timeout=10)

    def tearDown(self):
        self.cli.stop()
        os.environ.clear()
        os.environ.update(self._env)

    def test_handshake_captura_sessao(self):
        r = self.cli.start()
        self.assertEqual(r["serverInfo"]["name"], "http-fake")
        self.assertEqual(self.cli.session_id, "sess-42")
        self.assertTrue(self.cli.alive())

    def test_tools_por_http(self):
        self.cli.start()
        self.assertEqual(self.cli.list_tools()[0]["name"], "http_eco")
        self.assertEqual(self.cli.call_tool("http_eco", {}), "via-http")

    def test_erro_do_servidor_vira_mcperror(self):
        self.cli.start()
        with self.assertRaises(MCPError) as ctx:
            self.cli._rpc("boom", {}, 5)
        self.assertIn("estourou", str(ctx.exception))

    def test_http_500_vira_mcperror(self):
        self.cli.start()
        with self.assertRaises(MCPError) as ctx:
            self.cli._rpc("http500", {}, 5)
        self.assertIn("HTTP 500", str(ctx.exception))

    def test_resposta_sse_parseada(self):
        self.cli.start()
        self.assertEqual(self.cli._rpc("sse", {}, 5)
                         ["content"][0]["text"], "via-sse")

    def test_stop_derruba_alive(self):
        self.cli.start()
        self.cli.stop()
        self.assertFalse(self.cli.alive())


class Utilidades(unittest.TestCase):
    def test_map_tool_name(self):
        self.assertEqual(map_tool_name("figma-demo", "figma_create_design"),
                         "mcp_figma_demo_figma_create_design")
        self.assertEqual(map_tool_name("Svc", "Tool.X"),
                         "mcp_svc_tool_x")

    def test_content_to_text(self):
        r = {"content": [{"type": "text", "text": "a"},
                         {"type": "image"},
                         {"type": "text", "text": "b"}]}
        self.assertEqual(_content_to_text(r), "a\nb")
        self.assertEqual(_content_to_text({}), "")
        self.assertEqual(_content_to_text({"content": [{"type": "text"}]}), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
