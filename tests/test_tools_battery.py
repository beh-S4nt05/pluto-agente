"""Bateria de pluto/tools.py — execute_tool direto (o mesmo caminho que
o agente e a API usam), com asserção de CONTRATO por ferramenta:
ok/output corretos, erros honestos (nunca exceção estourada), arquivos
só dentro do workspace e auditoria registrada.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_all import fresh                                               # noqa: E402

from pluto.tools import execute_tool                                    # noqa: E402


class BaseTool(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="tools-home-"))
        os.environ["HOME"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.cfg = fresh()
        self.ws = Path(self.cfg.data_dir) / "workspace"
        self.ws.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)

    def _run(self, nome, args):
        return execute_tool(nome, args, self.cfg)


class Arquivos(BaseTool):
    def test_desconhecida_erro_honesto(self):
        r = self._run("ferramenta_inexistente", {})
        self.assertFalse(r["ok"])
        self.assertIn("desconhecida", r["output"])

    def test_write_read_roundtrip(self):
        alvo = self.ws / "nota.txt"
        r = self._run("write_file", {"path": str(alvo), "content": "oi"})
        self.assertTrue(r["ok"], r["output"])
        r = self._run("read_file", {"path": str(alvo)})
        self.assertTrue(r["ok"])
        self.assertIn("oi", r["output"])

    def test_read_inexistente_erro_honesto(self):
        r = self._run("read_file", {"path": str(self.ws / "nada.txt")})
        self.assertFalse(r["ok"])

    def test_edit_file_substitui(self):
        alvo = self.ws / "cod.py"
        alvo.write_text("valor = 1\n", encoding="utf-8")
        r = self._run("edit_file", {"path": str(alvo), "old_text": "1",
                                    "new_text": "2"})
        self.assertTrue(r["ok"], r["output"])
        self.assertIn("valor = 2", alvo.read_text(encoding="utf-8"))

    def test_list_dir_lista_o_alvo(self):
        (self.ws / "arq.txt").write_text("x", encoding="utf-8")
        r = self._run("list_dir", {"path": str(self.ws)})
        self.assertTrue(r["ok"])
        self.assertIn("arq.txt", r["output"])

    def test_escrita_fora_do_workspace_recusada(self):
        fora = self.home / "fora.txt"
        r = self._run("write_file", {"path": str(fora), "content": "x"})
        self.assertFalse(r["ok"], "escreveu fora do workspace (D2)")


class Sistema(BaseTool):
    def test_sys_info(self):
        r = self._run("sys_info", {})
        self.assertTrue(r["ok"])
        # campos presentes nos 3 SOs (memória/carga vêm de /proc —
        # só Linux; lição do CI 48701218124: verde local ≠ verde CI)
        self.assertIn("sistema", r["output"])
        self.assertIn("python", r["output"])
        self.assertIn("arquitetura", r["output"])

    def test_run_command_echo(self):
        r = self._run("run_command", {"command": "echo pluto-ok"})
        self.assertTrue(r["ok"], r["output"])
        self.assertIn("pluto-ok", r["output"])

    def test_run_command_bloqueado_pela_denylist(self):
        r = self._run("run_command", {"command": "rm -rf /"})
        self.assertFalse(r["ok"], "denylist não pegou comando destrutivo")

    def test_auditoria_registra_execucao(self):
        alvo = self.ws / "a.txt"
        self._run("write_file", {"path": str(alvo), "content": "x"})
        audit_dir = Path(self.cfg.data_dir) / "audit"
        self.assertTrue(audit_dir.exists() and any(audit_dir.iterdir()),
                        "execução não deixou trilha de auditoria")


class Conhecimento(BaseTool):
    def test_lembrar_esquecer_por_id(self):
        r = self._run("lembrar", {"texto": "cor favorita azul"})
        self.assertTrue(r["ok"], r["output"])
        from pluto.memory import MemoryStore
        fid = MemoryStore(self.cfg).list_all()[0]["id"]
        r = self._run("esquecer", {"id": fid})
        self.assertTrue(r["ok"], r["output"])
        self.assertEqual(MemoryStore(self.cfg).list_all(), [])

    def test_knowledge_search_vazio(self):
        r = self._run("knowledge_search", {"query": "pluto"})
        self.assertTrue(r["ok"])          # vazio é resposta válida

    def test_grafo_query_sem_grafo_erro_honesto(self):
        r = self._run("grafo_query", {"nome": "main"})
        self.assertFalse(r["ok"])

    def test_vault_salvar_buscar(self):
        # vault precisa estar LIGADO (pluto vault usar <caminho>) —
        # o diretório tem que EXISTIR
        vdir = self.home / "vault"
        vdir.mkdir()
        self.cfg.update({"vault_dir": str(vdir)})
        r = self._run("vault_salvar", {"escopo": "memoria",
                                       "titulo": "nota da bateria",
                                       "conteudo": "conteúdo da nota"})
        self.assertTrue(r["ok"], r["output"])
        r = self._run("vault_buscar", {"termo": "bateria"})
        self.assertTrue(r["ok"], r["output"])

    def test_conversas_buscar_vazio(self):
        r = self._run("conversas_buscar", {"termo": "nada-aqui"})
        self.assertTrue(r["ok"])

    def test_financas_painel(self):
        r = self._run("financas_painel", {})
        self.assertTrue(r["ok"], r["output"])

    def test_notebook_buscar_vazio(self):
        r = self._run("notebook_buscar", {"query": "x"})
        self.assertTrue(r["ok"])

    def test_mcp_recurso_sem_servidor_lista_vazia(self):
        # contrato: sem uri LISTA recursos; sem servidores → vazio ok
        r = self._run("mcp_recurso", {})
        self.assertTrue(r["ok"], r["output"])

    def test_especialista_inexistente_erro_honesto(self):
        r = self._run("especialista", {"nome": "nao-existe", "tarefa": "x"})
        self.assertFalse(r["ok"])

    def test_backups_lista(self):
        r = self._run("backups", {})
        self.assertTrue(r["ok"], r["output"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
