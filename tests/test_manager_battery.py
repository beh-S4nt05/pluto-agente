"""Bateria do pluto/manager.py — os gerentes de processo do produto.

Sem spawn real: os testes exercitam os GUARDS e os caminhos de mock
(o contrato "modo demonstração"), a detecção de PID (pidfile vivo/morto/
lixo — com o PID DO PRÓPRIO TESTE como processo vivo) e o diagnóstico
de ambiente. O spawn de verdade é campo da suíte E2E/de integração.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

from pluto.config import Config
from pluto.manager import DaemonManager, OllamaManager, _pid_alive, python_env_check


class BaseMgr(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="mgr-home-"))
        os.environ["HOME"] = str(self.home)
        os.environ["USERPROFILE"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.cfg = Config(data_dir=str(self.home / "dd"), mock=True)
        self.cfg.ensure_dirs()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)

    def _hb(self, pid, status="trabalhando"):
        self.cfg.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        agora = time.time()
        self.cfg.heartbeat_path.write_text(json.dumps(
            {"pid": pid, "ts": agora, "started_at": agora,
             "status": status}), encoding="utf-8")


class Utilidades(BaseMgr):
    def test_pid_alive_none_e_negativo(self):
        self.assertFalse(_pid_alive(None))
        self.assertFalse(_pid_alive(-1))

    def test_pid_alive_do_proprio_processo(self):
        self.assertTrue(_pid_alive(os.getpid()))

    def test_python_env_check_deps_inteiras(self):
        r = python_env_check()
        self.assertTrue(r["ok"], r)
        self.assertIn("flask", r["detail"])


class DaemonEstado(BaseMgr):
    def test_status_sem_heartbeat_desligado(self):
        st = DaemonManager(self.cfg).status()
        self.assertFalse(st["running"])
        self.assertIsNone(st["pid"])
        self.assertEqual(st["status"], "desligado")
        self.assertFalse(st["stale"])

    def test_status_com_pid_vivo_rodando(self):
        self._hb(os.getpid(), status="trabalhando na tarefa X")
        st = DaemonManager(self.cfg).status()
        self.assertTrue(st["running"])
        self.assertEqual(st["pid"], os.getpid())
        self.assertEqual(st["status"], "trabalhando na tarefa X")
        self.assertGreaterEqual(st["uptime_s"], 0)

    def test_status_heartbeat_ilegivel_desconhecido(self):
        # arquivo existe mas não é JSON válido → "desconhecido" (não
        # "desligado"): o gerente NÃO Decide sozinho que está tudo bem
        self.cfg.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.heartbeat_path.write_text("{pid: lixo", encoding="utf-8")
        st = DaemonManager(self.cfg).status()
        self.assertEqual(st["status"], "desconhecido")
        self.assertTrue(st["stale"])
        self.assertFalse(st["running"])

    def test_status_heartbeat_stale(self):
        # PID vivo mas ts antigo (> HEARTBEAT_STALE_S) → stale
        self.cfg.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.heartbeat_path.write_text(json.dumps(
            {"pid": os.getpid(), "ts": time.time() - 99999,
             "started_at": time.time() - 99999}), encoding="utf-8")
        st = DaemonManager(self.cfg).status()
        self.assertTrue(st["running"])
        self.assertTrue(st["stale"])

    def test_start_recusa_estado_desconhecido(self):
        self.cfg.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.heartbeat_path.write_text("{pid: lixo", encoding="utf-8")
        r = DaemonManager(self.cfg).start()
        self.assertFalse(r["ok"])
        self.assertIn("heartbeat", r["msg"])

    def test_start_recusa_quando_ja_ligado(self):
        self._hb(os.getpid())
        r = DaemonManager(self.cfg).start()
        self.assertFalse(r["ok"])
        self.assertIn("já está ligado", r["msg"])

    def test_stop_sem_agente_idempotente(self):
        # parar o que já está parado é ok (idempotente) — e o msg diz
        r = DaemonManager(self.cfg).stop()
        self.assertTrue(r["ok"])
        self.assertIn("já estava desligado", r["msg"])

    def test_stop_recusa_estado_desconhecido(self):
        # heartbeat ilegível → NUNCA sinaliza um pid às cegas
        self.cfg.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.heartbeat_path.write_text("{pid: lixo", encoding="utf-8")
        r = DaemonManager(self.cfg).stop()
        self.assertFalse(r["ok"])
        self.assertIn("heartbeat inválido", r["msg"])


class OllamaEstado(BaseMgr):
    def test_status_mock_simulado(self):
        st = OllamaManager(self.cfg).status()
        self.assertTrue(st["installed"])
        self.assertTrue(st["running"])
        self.assertEqual(st["version"], "simulado")
        self.assertIn("hermes3:8b", st["models"])
        self.assertEqual(st["managed_by"], "simulação (demonstração)")

    def test_start_stop_restart_mock(self):
        m = OllamaManager(self.cfg)
        r = m.start()
        self.assertTrue(r["ok"])
        self.assertIn("modo demonstração", r["msg"])
        r = m.stop()
        self.assertTrue(r["ok"])
        r = m.restart()
        self.assertTrue(r["ok"])

    def test_set_boot_mock(self):
        r = OllamaManager(self.cfg).set_boot(True)
        self.assertTrue(r["ok"])
        self.assertIn("modo demonstração", r["msg"])

    def test_diagnose_mock_passos(self):
        d = OllamaManager(self.cfg).diagnose(deep=True)
        nomes = [s["name"] for s in d.get("steps", [])]
        self.assertIn("instalação", nomes)
        self.assertIn("serviço / API", nomes)
        self.assertTrue(all(s["ok"] for s in d.get("steps", [])))

    def test_spawned_pid_do_pidfile(self):
        # pidfile com o PID DO PRÓPRIO TESTE: vivo e detectável
        pf = self.cfg.ollama_pidfile
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(str(os.getpid()), encoding="utf-8")
        m = OllamaManager(self.cfg)
        self.assertEqual(m._spawned_pid(), os.getpid())
        self.assertEqual(m._find_pid(), os.getpid())

    def test_spawned_pid_lixo_none(self):
        pf = self.cfg.ollama_pidfile
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text("não-é-número", encoding="utf-8")
        self.assertIsNone(OllamaManager(self.cfg)._spawned_pid())

    def test_proc_info_pid_do_teste(self):
        pf = self.cfg.ollama_pidfile
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(str(os.getpid()), encoding="utf-8")
        info = OllamaManager(self.cfg)._proc_info()
        self.assertEqual(info["pid"], os.getpid())
        # uptime/mem vêm de /proc (POSIX); fora dele seguem None — ok
        if sys.platform.startswith("linux"):
            self.assertIsNotNone(info["mem_mb"])
            self.assertIsNotNone(info["uptime_s"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
