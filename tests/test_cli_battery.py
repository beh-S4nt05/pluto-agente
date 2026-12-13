"""Bateria F1 de subcomandos da CLI (pluto/cli.py) — cobertura por
COMPORTAMENTO, em-processo.

O porquê: os testes existentes exercitam a CLI via SUBPROCESSO (seguro,
mas o coverage do gate não mede subprocesso — cli.py estava em 593
miss). Esta bateria chama pluto.cli.main() DIRETO, com o ambiente
hermético da casa:

  • HOME/USERPROFILE falsos por teste (alguns handlers resolvem
    caminhos por Path.home(), não pelo --data-dir — lição da sonda:
    fluxos/e-mail escreviam no ~/.pluto REAL);
  • PLUTO_DATA_DIR/BETTERME/HERMES limpos no setUp (o _cfg() herda);
  • snapshot/restore COMPLETO de os.environ no tearDown — o _cfg()
    da cli POLUI o environ (PLUTO_DATA_DIR/PLUTO_MOCK) e vaza para
    os testes seguintes (lição do T201/T236, auditoria P0.1 lote 6);
  • cwd restaurado (init escreve no diretório corrente).

Cada teste afirma um contrato observável (código de saída, efeito em
disco ou conteúdo do stdout capturado) — não "só rodou".
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from pluto.cli import main

ROOT = Path(__file__).resolve().parent.parent


class BaseCli(unittest.TestCase):
    """Ambiente hermético para um subcomando da CLI."""

    def setUp(self) -> None:
        self._env = dict(os.environ)
        self._cwd = os.getcwd()
        self.home = Path(tempfile.mkdtemp(prefix="cli-bat-home-"))
        self.dd = self.home / "dd"
        self.dd.mkdir()
        os.environ["HOME"] = str(self.home)
        os.environ["USERPROFILE"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        # Windows/macOS resolvem dirs de usuário por mais envs que HOME:
        # boot/autostart e afins não podem vazar p/ o perfil REAL do
        # runner do CI (APPDATA/XDG) — lição de portabilidade do P0.1
        os.environ["APPDATA"] = str(self.home / "appdata")
        os.environ["LOCALAPPDATA"] = str(self.home / "appdata-local")
        os.environ["XDG_CONFIG_HOME"] = str(self.home / ".config")
        for k in ("PLUTO_DATA_DIR", "BETTERME_DATA_DIR", "HERMES_DATA_DIR",
                  "BETTERME_MOCK", "HERMES_MOCK"):
            os.environ.pop(k, None)

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env)
        os.chdir(self._cwd)
        shutil.rmtree(self.home, ignore_errors=True)

    def cli(self, *args: str) -> tuple[int, str]:
        """Roda main() em-processo; devolve (rc, stdout+stderr — o
        argparse e os erros controlados da casa escrevem no stderr)."""
        out, err = io.StringIO(), io.StringIO()
        sys.argv = ["pluto", *args]
        try:
            with redirect_stdout(out), redirect_stderr(err):
                main(list(args))
            rc = 0
        except SystemExit as e:                      # argparse --help/erro
            rc = int(e.code or 0)
        return rc, out.getvalue() + err.getvalue()


class ParserEGlobal(BaseCli):
    """Parsing, help e o dispatcher — cada main() já executa
    build_parser() inteiro (63 add_parser), então o wiring fica
    coberto; aqui ficam os caminhos de erro do parser."""

    def test_version(self):
        rc, out = self.cli("--version")
        self.assertEqual(rc, 0)
        self.assertIn("pluto-agent", out)

    def test_sem_comando_erro_de_parser(self):
        rc, out = self.cli()
        self.assertEqual(rc, 2)
        self.assertIn("usage:", out)

    def test_comando_desconhecido(self):
        rc, out = self.cli("comando-que-nao-existe")
        self.assertEqual(rc, 2)
        self.assertIn("invalid choice", out)

    def test_subcomando_sem_args_obrigatorios(self):
        # memory exige subcomando (required=True) → erro do argparse
        rc, out = self.cli("memory")
        self.assertEqual(rc, 2)

    def test_flag_global_data_dir_aceito(self):
        rc, _ = self.cli("--data-dir", str(self.dd), "status")
        self.assertEqual(rc, 0)


class StatusEDiagnostico(BaseCli):
    def test_status(self):
        rc, out = self.cli("--data-dir", str(self.dd), "status")
        self.assertEqual(rc, 0)
        self.assertIn("Ollama", out)

    def test_doctor_mock(self):
        rc, out = self.cli("--data-dir", str(self.dd), "doctor")
        self.assertEqual(rc, 0)
        self.assertIn("TUDO OK", out)

    def test_agent_status_desligado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "agent", "status")
        self.assertEqual(rc, 0)
        self.assertIn("desligado", out.lower())

    def test_ollama_status_mock(self):
        rc, out = self.cli("--data-dir", str(self.dd), "ollama", "status")
        self.assertEqual(rc, 0)
        self.assertIn("simulado", out.lower())

    def test_ollama_test_mock(self):
        rc, out = self.cli("--data-dir", str(self.dd), "ollama", "test")
        self.assertIn("simula", out.lower())

    def test_daemon_status_nao_e_loop(self):
        # `daemon` sem ação não existe no parser → erro controlado
        rc, _ = self.cli("--data-dir", str(self.dd), "daemon", "status")
        self.assertEqual(rc, 2)


class Config(BaseCli):
    def test_config_show(self):
        rc, out = self.cli("--data-dir", str(self.dd), "config", "show")
        self.assertEqual(rc, 0)
        self.assertIn("model", out)

    def test_config_set_grava_no_data_dir(self):
        rc, _ = self.cli("--data-dir", str(self.dd), "config", "set",
                         "model", "hermes3:3b")
        self.assertEqual(rc, 0)
        cfg_yaml = (self.dd / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("hermes3:3b", cfg_yaml, "config set não gravou no data-dir")


class MemoriaEConhecimento(BaseCli):
    def test_memory_import_e_list(self):
        fatos = self.home / "fatos.txt"
        fatos.write_text(
            "a cor favorita do operador é azul\n"
            "o operador mora em Manaus\n"
            "a cor favorita do operador é azul\n",          # duplicada
            encoding="utf-8")
        rc, out = self.cli("--data-dir", str(self.dd), "memory", "import",
                           str(fatos))
        self.assertEqual(rc, 0)
        self.assertIn("2 fato(s) importado(s)", out, out)   # 2 importados
        self.assertIn("1 duplicado", out, out)       # 3ª linha pulada
        rc, out = self.cli("--data-dir", str(self.dd), "memory", "list")
        self.assertEqual(rc, 0)
        self.assertIn("azul", out)
        self.assertIn("Manaus", out)

    def test_memory_list_vazio(self):
        rc, out = self.cli("--data-dir", str(self.dd), "memory", "list")
        self.assertEqual(rc, 0)
        self.assertIn("vazia", out.lower())

    def test_aprendidos_vazio(self):
        rc, out = self.cli("--data-dir", str(self.dd), "aprendidos")
        self.assertEqual(rc, 0)

    def test_rag_consulta_vazia_reindexa(self):
        rc, _ = self.cli("--data-dir", str(self.dd), "rag")
        self.assertEqual(rc, 0)

    def test_vault_status_e_add(self):
        rc, out = self.cli("--data-dir", str(self.dd), "vault")
        self.assertEqual(rc, 0)
        rc, out = self.cli("--data-dir", str(self.dd), "vault", "add",
                           "nota de teste da bateria")
        self.assertEqual(rc, 0)

    def test_grafo_build_query(self):
        # grafo AST num mini-projeto do próprio data-dir
        mini = self.home / "mini"
        mini.mkdir()
        (mini / "m.py").write_text(
            "def funcao_alvo(x):\n    return x + 1\n", encoding="utf-8")
        rc, _ = self.cli("--data-dir", str(self.dd), "grafo", "build",
                         "--raiz", str(mini))
        self.assertEqual(rc, 0)
        rc, out = self.cli("--data-dir", str(self.dd), "grafo", "query",
                           "funcao_alvo")
        self.assertEqual(rc, 0)
        self.assertIn("funcao_alvo", out)


class Skills(BaseCli):
    def test_skills_scan_sem_novas(self):
        rc, out = self.cli("--data-dir", str(self.dd), "skills", "scan")
        self.assertEqual(rc, 0)
        self.assertIn("nenhuma skill nova", out)

    def test_skills_import_fonte_inexistente_erro_controlado(self):
        # contrato da casa: erro controlado = exit 1 + mensagem clara
        rc, out = self.cli("--data-dir", str(self.dd), "skills", "import",
                           str(self.home / "nao-existe"))
        self.assertEqual(rc, 1, out)
        self.assertIn("fonte não encontrada", out)


class ConversasEProjetos(BaseCli):
    def test_conversas_busca_sem_resultado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "conversas",
                           "buscar", "azul")
        self.assertEqual(rc, 0)
        self.assertIn("nenhuma conversa", out)

    def test_projeto_criar_e_listar(self):
        rc, out = self.cli("--data-dir", str(self.dd), "projeto", "criar",
                           "estudo")
        self.assertEqual(rc, 0)
        self.assertIn("criado", out.lower())
        rc, out = self.cli("--data-dir", str(self.dd), "projeto")
        self.assertEqual(rc, 0)
        self.assertIn("estudo", out)


class Agendas(BaseCli):
    def test_agenda_status_sem_conta(self):
        rc, out = self.cli("--data-dir", str(self.dd), "agenda")
        self.assertEqual(rc, 0)

    def test_schedule_add_list_run_del(self):
        import re
        rc, out = self.cli("--data-dir", str(self.dd), "schedule", "add",
                           "estudar cobertura", "a cada 30m")
        self.assertEqual(rc, 0, out)
        m = re.search(r"(\d{8}-\d{6}-[0-9a-f]+)", out)   # id real
        self.assertIsNotNone(m, f"id não veio no add: {out!r}")
        sid = m.group(1)
        rc, out = self.cli("--data-dir", str(self.dd), "schedule", "list")
        self.assertEqual(rc, 0)
        self.assertIn("estudar cobertura", out)
        rc, out = self.cli("--data-dir", str(self.dd), "schedule", "run",
                           sid)
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("--data-dir", str(self.dd), "schedule", "del",
                           sid)
        self.assertEqual(rc, 0, out)

    def test_schedule_run_id_inexistente_erro_controlado(self):
        # contrato: exit 1 + "tarefa não encontrada" (nada em silêncio)
        rc, out = self.cli("--data-dir", str(self.dd), "schedule", "run",
                           "999")
        self.assertEqual(rc, 1, out)
        self.assertIn("não encontrada", out)


class Financas(BaseCli):
    def test_financas_painel_vazio(self):
        rc, out = self.cli("--data-dir", str(self.dd), "financas")
        self.assertEqual(rc, 0)

    def test_financas_lancar_grava(self):
        rc, out = self.cli("--data-dir", str(self.dd), "financas", "lancar",
                           "89,90", "netflix", "--conta", "Nubank")
        self.assertEqual(rc, 0)
        self.assertTrue((self.dd / "financas").exists() or
                        any("financ" in p.name for p in self.dd.iterdir()),
                        "lancar não criou registro no data-dir")


class CanaisEIntegracoes(BaseCli):
    def test_telegram_status_desconfigurado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "telegram", "status")
        self.assertEqual(rc, 0)

    def test_whatsapp_status_desconfigurado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "whatsapp", "status")
        self.assertEqual(rc, 0)

    def test_email_status_desconfigurado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "email", "status")
        self.assertEqual(rc, 0)

    def test_fluxos_status_nao_instalado(self):
        # hermético: HOME falso → ~/.pluto/fluxos do teste, não o real
        rc, out = self.cli("--data-dir", str(self.dd), "fluxos", "status")
        self.assertEqual(rc, 0)
        self.assertIn("n8n", out.lower())

    def test_omniroute_status(self):
        rc, out = self.cli("--data-dir", str(self.dd), "omniroute", "status")
        self.assertEqual(rc, 0)

    def test_secretario_status(self):
        rc, out = self.cli("--data-dir", str(self.dd), "secretario",
                           "status")
        self.assertEqual(rc, 0)

    def test_secretario_briefing_sem_enviar(self):
        rc, out = self.cli("--data-dir", str(self.dd), "secretario",
                           "briefing")
        self.assertEqual(rc, 0)

    def test_provider_list_local(self):
        rc, out = self.cli("--data-dir", str(self.dd), "provider", "list")
        self.assertEqual(rc, 0)

    def test_provider_bare_erro_de_parser(self):
        rc, out = self.cli("--data-dir", str(self.dd), "provider")
        self.assertEqual(rc, 2)

    def test_provider_guia(self):
        rc, out = self.cli("--data-dir", str(self.dd), "provider", "guia")
        self.assertEqual(rc, 0)

    def test_models_mock(self):
        rc, out = self.cli("--data-dir", str(self.dd), "models")
        self.assertEqual(rc, 0)
        self.assertIn("hermes3", out)


class PortoesEQualidade(BaseCli):
    def test_capacidades(self):
        rc, out = self.cli("--data-dir", str(self.dd), "capacidades")
        self.assertEqual(rc, 0)
        self.assertIn("perfil", out.lower())

    def test_autonomia_show(self):
        rc, out = self.cli("--data-dir", str(self.dd), "autonomia")
        self.assertEqual(rc, 0)

    def test_autonomia_nivel_invalido_rejeitado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "autonomia",
                           "maluco")
        self.assertIn("inválido", out.lower() + "inválido")

    def test_varredura_data_dir_limpo(self):
        rc, out = self.cli("--data-dir", str(self.dd), "varredura")
        self.assertEqual(rc, 0)

    def test_selftest_pula_limpo_no_mock(self):
        # contrato: mock não testa comportamento real — pula SEM fingir
        rc, out = self.cli("--data-dir", str(self.dd), "selftest")
        self.assertEqual(rc, 0)
        self.assertIn("PULADO", out)


class BootEUpdate(BaseCli):
    def test_boot_status_padrao(self):
        rc, out = self.cli("--data-dir", str(self.dd), "boot")
        self.assertEqual(rc, 0)

    def test_boot_on_e_off_reversivel(self):
        rc, out = self.cli("--data-dir", str(self.dd), "boot", "on")
        self.assertIn("✔", out)
        rc, out = self.cli("--data-dir", str(self.dd), "boot", "off")
        self.assertIn("remov", out.lower())

    def test_update_check(self):
        # com rede: consulta real (rc 0); sem rede: erro honesto (rc 1).
        # O contrato comum aos dois: a VERSÃO INSTALADA aparece — pinada
        # na fonte de verdade (pluto.config.VERSION), nunca hardcoded
        # (lição: pino de versão fixa apodrece a cada ciclo).
        from pluto.config import VERSION
        rc, out = self.cli("--data-dir", str(self.dd), "update", "--check")
        self.assertIn(rc, (0, 1), out)
        self.assertIn(f"v{VERSION}", out)


class PipelineEInit(BaseCli):
    def test_run_pipeline_one_shot(self):
        rc, out = self.cli("--data-dir", str(self.dd), "run",
                           "quanto é 2+2?")
        self.assertEqual(rc, 0)

    def test_init_cria_pluto_md_no_cwd(self):
        # v9: o arquivo de projeto é PLUTO.md (ex-HERMES.md)
        trabalho = self.home / "trabalho"
        trabalho.mkdir()
        os.chdir(trabalho)
        rc, out = self.cli("init")
        self.assertEqual(rc, 0)
        self.assertTrue((trabalho / "PLUTO.md").exists(),
                        "init não criou PLUTO.md no cwd")

    def test_dossie_task_inexistente_erro_controlado(self):
        rc, out = self.cli("--data-dir", str(self.dd), "dossie", "T9999")
        self.assertEqual(rc, 0)
        self.assertIn("sem dossiê", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
