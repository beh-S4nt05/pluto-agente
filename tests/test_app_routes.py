"""Caminhada de rotas da API/GUI (pluto/server/app.py) — cobertura F2.

O T262 (suíte) já INVENTARIA o url_map (toda API é @protected). Aqui a
rede estende isso para EXECUÇÃO: cada rota é de fato chamada —

  • sem token  → 401 exato (a fronteira de autenticação fechada por
    rota, não só no inventário);
  • com token  → o handler RODEU (status != 401; e != 500 — erro
    estourado seria achado real do walk, não falha de teste).

Rotas dinâmicas recebem valores-chave dummy (<sid>, <tid>…): o handler
roda até seu caminho de "não encontrado" controlado — que também é
contrato (nada responde 500 com path inválido).

Excluídas da caminhada: /static (arquivo), /api/logs/stream (SSE
longa-viva) e POSTs que SPAWNAM processos reais (/api/agent/<action>,
/api/mcp/start|restart) — o agente/Ollama de pé é exercitado pela
suíte, não por smoke.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from pluto.config import Config
from pluto.server.app import create_app

TOKEN = "token-walk"
# substituição de parâmetros dinâmicos → valor dummy por rota
DUMMY = {
    "<vinculo>": "belvo",
    "<sid>": "sess-walk",
    "<tid>": "T0001",
    "<pid>": "p1",
    "<action>": "test",
    "<int:size>": "16",
    "<path:_rest>": "x",
    "<path:filename>": "x",
}
# regras CRUAS do url_map (antes da substituição de parâmetros)
PUBLICAS = {"/", "/contas", "/financas", "/fluxos",
            "/icon-<int:size>.png", "/manifest.webmanifest", "/sw.js"}
PULADAS = {"/static/<path:filename>", "/api/logs/stream",
           "/api/agent/<action>", "/api/mcp/start", "/api/mcp/restart",
           "/api/hooks/<sid>", "/api/<path:_rest>"}
# Estado dos especialistas agora é passivo e participa da caminhada.
PULADAS_COM_TOKEN = PULADAS


def _regra_getavel(rule: str) -> str:
    out = rule
    for k, v in DUMMY.items():
        out = out.replace(k, v)
    return out


class BaseWalk(unittest.TestCase):
    def setUp(self) -> None:
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="walk-home-"))
        self.dd = self.home / "dd"
        self.dd.mkdir()
        os.environ["HOME"] = str(self.home)
        os.environ["USERPROFILE"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        cfg = Config(data_dir=str(self.dd), mock=True)
        cfg.update({"auth_token": TOKEN})      # padrão fresh() da suíte
        self.cfg = cfg
        self.app = create_app(cfg)
        self.c = self.app.test_client()

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)

    @staticmethod
    def _corpo(r) -> str:
        """Trecho do corpo p/ diagnóstico — binário (ícone PNG) não
        explode o decode."""
        return r.get_data()[:120].decode("utf-8", "replace")

    def _rotas(self, metodo: str, com_token: bool = True) -> list[str]:
        puladas = PULADAS_COM_TOKEN if com_token else PULADAS
        rotas = []
        for r in self.app.url_map.iter_rules():
            if r.rule in puladas:
                continue
            if metodo == "GET" and "GET" in r.methods:
                rotas.append(r.rule)
        return sorted(set(rotas))


class WalkGet(BaseWalk):
    def test_especialistas_get_nao_executa_exames(self):
        from unittest.mock import patch
        from pluto import specialists
        arq = specialists._arquivo_exames(self.cfg)
        with patch.object(specialists, "exame", side_effect=AssertionError("exame indevido")):
            r = self.c.get("/api/especialistas", headers={"X-Pluto-Token": TOKEN})
        self.assertEqual(r.status_code, 200)
        itens = r.get_json()["especialistas"]
        self.assertEqual({i["nome"] for i in itens}, set(specialists.ESPECIALISTAS))
        self.assertTrue(all(i["exame"]["aprovado"] is None for i in itens))
        self.assertFalse(arq.exists())

    def test_get_sem_token_bloqueia_toda_api(self):
        # 401 EXATO em toda rota protegida — fronteira fechada por rota
        for rule in self._rotas("GET", com_token=False):
            if rule in PUBLICAS:
                continue
            r = self.c.get(_regra_getavel(rule))
            self.assertEqual(
                r.status_code, 401,
                f"{rule}: esperado 401 sem token, veio {r.status_code} "
                f"({self._corpo(r)!r})")

    def test_get_com_token_handler_executa(self):
        for rule in self._rotas("GET"):
            r = self.c.get(_regra_getavel(rule),
                           headers={"X-Pluto-Token": TOKEN})
            self.assertNotEqual(
                r.status_code, 401,
                f"{rule}: 401 mesmo COM token (auth quebrou)")
            self.assertLess(
                r.status_code, 500,
                f"{rule}: 500 com token — handler estourou "
                f"({self._corpo(r)!r})")

    def test_shell_publico_carrega(self):
        for page in ("/", "/contas", "/financas", "/fluxos", "/sw.js",
                     "/manifest.webmanifest", "/icon-16.png"):
            r = self.c.get(page)
            self.assertEqual(r.status_code, 200, page)


class WalkPost(BaseWalk):
    """Smoke POST das mutações principais — cada uma afirma o contrato
    de saída (ok/erro controlado), nunca só 'não morreu'."""

    H = {"X-Pluto-Token": TOKEN, "Content-Type": "application/json"}

    def _post(self, rota: str, corpo: dict | None = None):
        return self.c.post(rota, json=corpo or {}, headers=self.H)

    def test_financas_ciclo_completo(self):
        r = self._post("/api/financas/contas",
                       {"nome": "Bradesco PF", "tipo": "corrente",
                        "saldo_inicial": "1000"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = self._post("/api/financas/lancamentos",
                       {"valor": "89,90", "descricao": "netflix",
                        "conta": "Nubank"})
        self.assertEqual(r.status_code, 200)
        r = self._post("/api/financas/orcamentos",
                       {"categoria": "lazer", "limite": "100"})
        self.assertEqual(r.status_code, 200)
        r = self._post("/api/financas/regras",
                       {"padrao": "ifood", "categoria": "delivery"})
        self.assertEqual(r.status_code, 200)
        from datetime import date, timedelta
        r = self._post("/api/financas/faturas",
                       {"valor": "120",
                        "vencimento": (date.today()
                                       + timedelta(days=10)).isoformat(),
                        "conta": "Nubank"})
        self.assertEqual(r.status_code, 200)
        r = self._post("/api/financas/transferir",
                       {"de": "Bradesco PF", "para": "Nubank",
                        "valor": "150"})
        self.assertEqual(r.status_code, 200)

    def test_memory_add_update_delete(self):
        r = self._post("/api/memory", {"text": "teste walk azul"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        mid = ((r.get_json() or {}).get("fact") or {}).get("id")
        if mid:
            r = self._post("/api/memory/update", {"id": mid,
                                                  "fato": "editado"})
            self.assertIn(r.status_code, (200, 400))
            r = self._post("/api/memory/delete", {"id": mid})
            self.assertEqual(r.status_code, 200)

    def test_schedules_ciclo(self):
        r = self._post("/api/schedules",
                       {"input": "estudar walk", "when": "a cada 30m"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        # id inexistente: erro controlado (400/404/409 — nunca 500)
        r = self._post("/api/schedules/toggle", {"id": "999"})
        self.assertIn(r.status_code, (200, 400, 404, 409))
        r = self._post("/api/schedules/run", {"id": "999"})
        self.assertIn(r.status_code, (200, 400, 404, 409))
        r = self._post("/api/schedules/delete", {"id": "999"})
        self.assertIn(r.status_code, (200, 400, 404, 409))

    def test_settings_e_autonomia(self):
        r = self._post("/api/settings", {"max_steps": 6})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = self._post("/api/autonomia", {"nivel": "padrao"})
        self.assertIn(r.status_code, (200, 400))

    def test_conversations_current_e_delete(self):
        r = self._post("/api/conversations/current", {"id": "nova-sessao"})
        self.assertIn(r.status_code, (200, 400, 404))
        r = self._post("/api/conversations/delete", {"id": "inexistente"})
        self.assertIn(r.status_code, (200, 400, 404))

    def test_tools_arquivos_locais(self):
        alvo = self.home / "alvo.txt"
        alvo.write_text("conteúdo do walk", encoding="utf-8")
        r = self._post("/api/tools/read_file", {"path": str(alvo)})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        r = self._post("/api/tools/list_dir", {"path": str(self.home)})
        self.assertEqual(r.status_code, 200)
        # escrita dentro do workspace do data-dir (a tool restringe
        # escrita fora do escopo permitido — sandbox D2)
        ws = self.dd / "workspace"
        ws.mkdir(exist_ok=True)
        alvo_ws = ws / "novo.txt"
        r = self._post("/api/tools/write_file",
                       {"path": str(alvo_ws),
                        "content": "gravado pelo walk"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertTrue(alvo_ws.exists(), "write_file não gravou no workspace")
        r = self._post("/api/tools/sys_info", {})
        self.assertEqual(r.status_code, 200)

    def test_tools_web_fetch_porta_fechada_erro_controlado(self):
        # porta fechada local: o handler tem que responder ERRO
        # controlado (contrato), não estourar 500
        r = self._post("/api/tools/web_fetch",
                       {"url": "http://127.0.0.1:9/x"})
        self.assertLess(r.status_code, 500, r.get_data(as_text=True))

    def test_mcp_sem_servidores_erro_controlado(self):
        # provider/test ficou DE FORA: chama endpoint externo de verdade
        # (~41 s e flaky na rede) — não é contrato de smoke local
        r = self._post("/api/mcp/test", {"nome": "inexistente"})
        self.assertLess(r.status_code, 500, r.get_data(as_text=True))

    def test_notifications_e_logs(self):
        r = self._post("/api/notifications/read", {"id": "n1"})
        self.assertIn(r.status_code, (200, 400, 404))
        r = self._post("/api/logs/clear", {})
        self.assertIn(r.status_code, (200, 400))

    def test_aprendidos_registra(self):
        r = self._post("/api/aprendidos", {"texto": "aprendizado walk"})
        self.assertIn(r.status_code, (200, 400, 201))

    def test_chat_mock_one_shot(self):
        r = self._post("/api/chat",
                       {"message": "teste walk — está funcionando?"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))

    def test_pergunta_inexistente_erro_controlado(self):
        r = self._post("/api/pergunta/px", {})
        self.assertLess(r.status_code, 500, r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)

class MutacoesProfundas(BaseWalk):
    """Ciclos de vida COMPLETOS com ids reais — os POST handlers que a
    caminhada rasa não alcança (criar → operar → remover, sempre
    verificando o efeito em disco/estado, nunca só status code)."""

    H = {"X-Pluto-Token": TOKEN, "Content-Type": "application/json"}

    def _post(self, rota, corpo=None):
        return self.c.post(rota, json=corpo or {}, headers=self.H)

    def test_tasks_enfileira_avisa_desligado_e_limpa(self):
        r = self._post("/api/tasks", {"input": "relatório de teste"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertIn("task", j)
        # agente desligado (sem heartbeat): o AVISO honesto é contrato
        self.assertFalse(j["agent_running"])
        self.assertIn("DESLIGADO", j["msg"])
        # fila visível no GET (parseado — o jsonify escapa acentos)
        fila = self.c.get("/api/tasks", headers=self.H).get_json()
        pendentes = [t2["input"] for t2 in fila.get("pending", [])]
        self.assertIn("relatório de teste", pendentes)
        # vazio → 400
        r = self._post("/api/tasks", {"input": "  "})
        self.assertEqual(r.status_code, 400)
        # clear → resultado controlado
        r = self._post("/api/tasks/clear")
        self.assertEqual(r.status_code, 200)

    def test_schedules_ciclo_com_id_real(self):
        r = self._post("/api/schedules",
                       {"input": "tarefa do walk", "when": "a cada 45m"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        j = r.get_json()
        # contrato real: o id vem no campo "schedule" (msg legível à parte)
        sid = j.get("schedule") or j.get("id")
        self.assertTrue(sid and "-" in str(sid), f"id não veio: {j}")
        # toggle com id REAL
        r = self._post("/api/schedules/toggle", {"id": sid})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        # run com id REAL: fora do `pluto server` o agendador não está
        # ativo → recusa HONESTA 409 (contrato: nada roda em silêncio)
        r = self._post("/api/schedules/run", {"id": sid})
        self.assertIn(r.status_code, (200, 409), r.get_data(as_text=True))
        if r.status_code == 409:
            self.assertIn("não está ativo", r.get_json()["msg"])
        # delete com id REAL e some da lista
        r = self._post("/api/schedules/delete", {"id": sid})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        lista = self.c.get("/api/schedules", headers=self.H).get_data(as_text=True)
        self.assertNotIn(sid, lista)

    def test_skills_toggle_habilita_e_restaura(self):
        skills = self.c.get("/api/skills", headers=self.H).get_json()["skills"]
        nome = skills[0]["name"]
        r = self._post("/api/skills/toggle", {"name": nome, "enabled": False})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIn("desabilitada", r.get_json()["msg"])
        # restaura o estado (não deixa efeito colateral no catálogo)
        r = self._post("/api/skills/toggle", {"name": nome, "enabled": True})
        self.assertIn("habilitada", r.get_json()["msg"])
        r = self._post("/api/skills/toggle", {"name": ""})
        self.assertEqual(r.status_code, 400)

    def test_ollama_acoes_mock_simuladas(self):
        # start/stop no mock: contrato "modo demonstração", ok=True
        for acao in ("start", "stop"):
            r = self._post(f"/api/ollama/{acao}")
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
            self.assertTrue(r.get_json()["ok"])
        # ação inválida → 400 (guarda do dispatcher)
        r = self._post("/api/ollama/hacker")
        self.assertEqual(r.status_code, 400)
        # delete simulado + validação de campo
        r = self._post("/api/ollama/delete", {"model": "hermes3:3b"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("simulado", r.get_json()["msg"])
        r = self._post("/api/ollama/delete", {})
        self.assertEqual(r.status_code, 400)
        # boot no mock: ok simulado
        r = self._post("/api/ollama/boot", {"enable": True})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        # teste completo (diagnose deep simulado)
        r = self._post("/api/ollama/test")
        self.assertEqual(r.status_code, 200)
        # auto-assign com modelos simulados
        r = self._post("/api/ollama/auto-assign")
        self.assertIn(r.status_code, (200, 400), r.get_data(as_text=True))

    def test_agent_acao_invalida_e_stop_sem_agente(self):
        r = self._post("/api/agent/voar")
        self.assertEqual(r.status_code, 400)
        # stop sem agente de pé: recusa HONESTA (409), sem spawn
        r = self._post("/api/agent/stop")
        self.assertIn(r.status_code, (200, 409), r.get_data(as_text=True))
        j = r.get_json()
        self.assertIn("msg", j)

    def test_stt_sem_audio_400(self):
        r = self._post("/api/stt")
        self.assertEqual(r.status_code, 400)
        self.assertIn("audio", r.get_json()["msg"])

    def test_mcp_add_duplicado_e_validacao(self):
        r = self._post("/api/mcp/add",
                       {"name": "walk-svc", "command": "echo"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        # aparece no status
        stt = self.c.get("/api/mcp", headers=self.H).get_data(as_text=True)
        self.assertIn("walk-svc", stt)
        # duplicado → 400
        r = self._post("/api/mcp/add",
                       {"name": "walk-svc", "command": "echo"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("já existe", r.get_json()["msg"])
        # sem nome → 400
        r = self._post("/api/mcp/add", {"command": "echo"})
        self.assertEqual(r.status_code, 400)

    def test_backup_restore_inexistente_erro_controlado(self):
        r = self._post("/api/backups/restore", {"id": "backup-fantasma"})
        self.assertEqual(r.status_code, 400, r.get_data(as_text=True))
        self.assertFalse(r.get_json()["ok"])

    def test_chat_approve_sem_pendente_nao_estoura(self):
        r = self._post("/api/chat/approve", {"id": "aprov-fantasma"})
        self.assertLess(r.status_code, 500, r.get_data(as_text=True))

    def test_hooks_sid_invalido_controlado(self):
        r = self._post("/api/hooks/sessao-fantasma")
        self.assertLess(r.status_code, 500, r.get_data(as_text=True))

    def test_conversa_cria_exporta_e_apaga(self):
        # chat real (mock) → pega o id da sessão da 1ª linha do SSE
        r = self._post("/api/chat", {"message": "sessão para o walk"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        sid = None
        for ln in r.get_data(as_text=True).splitlines():
            if '"type": "session"' in ln or '"type":"session"' in ln:
                import json as _j
                sid = _j.loads(ln).get("id")
                break
        self.assertTrue(sid, "sessão não veio no stream")
        # conversa visível e exportável
        r = self.c.get(f"/api/conversations/{sid}", headers=self.H)
        self.assertEqual(r.status_code, 200, sid)
        r = self.c.get(f"/api/conversations/{sid}/export", headers=self.H)
        self.assertEqual(r.status_code, 200)
        # apagar a própria conversa → controlado
        r = self._post("/api/conversations/delete", {"id": sid})
        self.assertLess(r.status_code, 500)
