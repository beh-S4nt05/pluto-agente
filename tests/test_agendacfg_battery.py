"""Bateria do pluto/agendacfg.py — formatação de eventos, guardas de
escrita (contas readonly da era pré-v8.5.0 recusadas com erro honesto),
persistência 600 e status — sem rede: os caminhos que precisam da API
do Google são cobertos pela suíte com contas falsas.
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

from pluto import agendacfg as A                                        # noqa: E402

IS_POSIX = os.name == "posix"


class FmtEvento(unittest.TestCase):
    """fmt_event: o formato que o operador LÊ no chat/Telegram."""

    def test_evento_com_horario(self):
        s = A.fmt_event({"summary": "Reunião", "start": {
            "dateTime": "2026-12-18T14:00:00-04:00"},
            "end": {"dateTime": "2026-12-18T15:00:00-04:00"}})
        self.assertEqual(s, "📅 18/12 14:00–15:00 · Reunião")

    def test_evento_dias_diferentes(self):
        s = A.fmt_event({"summary": "Viagem", "start": {
            "dateTime": "2026-12-18T14:00:00-04:00"},
            "end": {"dateTime": "2026-12-20T10:00:00-04:00"}})
        self.assertIn("14:00–20/12 10:00", s)

    def test_dia_inteiro(self):
        s = A.fmt_event({"summary": "Feriado", "start": {"date": "2026-12-25"}})
        self.assertIn("(dia inteiro)", s)

    def test_sem_titulo(self):
        s = A.fmt_event({"start": {"date": "2026-12-25"}})
        self.assertIn("(sem título)", s)

    def test_local_participantes_e_reuniao_online(self):
        s = A.fmt_event({
            "summary": "Sprint", "start": {"date": "2026-12-25"},
            "location": "Sala 3",
            "hangoutLink": "https://meet.google.com/x",
            "attendees": [{"email": "a@x"}, {"email": "b@x"}]})
        self.assertIn("📍 Sala 3", s)
        self.assertIn("🎥 reunião online", s)
        self.assertIn("2 participante(s)", s)

    def test_horario_ilegivel_degradacao_honesta(self):
        s = A.fmt_event({"summary": "X", "start": {"dateTime": "lixo"}})
        self.assertIn("(horário?)", s)


class GuardasDeEscrita(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="agenda-home-"))
        os.environ["HOME"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.cfg = fresh()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)

    def test_pode_escrever_exige_escopo(self):
        self.assertTrue(A._pode_escrever(
            {"oauth_scopes": "openid calendar.events"}))
        self.assertFalse(A._pode_escrever({"oauth_scopes": "openid"}))
        self.assertFalse(A._pode_escrever({}))       # conta antiga readonly

    def test_criar_evento_conta_inexistente_erro_honsto(self):
        r = A.criar_evento(self.cfg, "nao-existe", "T", "2026-12-25 14:00")
        self.assertIn("não encontrada", r["erro"])

    def test_criar_evento_conta_readonly_recusada(self):
        A.save(self.cfg, {"accounts": [
            {"id": "breno_gcal", "user": "breno@gmail.com",
             "oauth_scopes": "openid readonly"}], "default": "breno_gcal"})
        r = A.criar_evento(self.cfg, "breno_gcal", "T", "2026-12-25 14:00")
        self.assertIn("somente leitura", r["erro"])

    def test_load_save_roundtrip_600(self):
        A.save(self.cfg, {"accounts": [{"id": "x", "user": "u@x.com"}],
                          "default": "x"})
        d = A.load(self.cfg)
        self.assertEqual(d["default"], "x")
        if IS_POSIX:
            modo = oct(os.stat(A.secrets_path(self.cfg)).st_mode & 0o777)
            self.assertEqual(modo, "0o600", f"secrets da agenda: {modo}")

    def test_status_sem_conta(self):
        s = A.status(self.cfg)
        self.assertFalse(s["exists"])
        self.assertIsNone(s["mode"])
        self.assertEqual(s["accounts"], [])

    def test_status_com_conta(self):
        A.save(self.cfg, {"accounts": [
            {"id": "b_gcal", "user": "b@gmail.com",
             "oauth_scopes": A.CAL_SCOPE_RW}], "default": "b_gcal"})
        s = A.status(self.cfg)
        self.assertTrue(s["exists"])
        self.assertEqual(s["accounts"][0]["user"], "b@gmail.com")
        self.assertEqual(s["default"], "b_gcal")

    def test_eventos_estruturados_sem_conta_vazio(self):
        self.assertEqual(A.eventos_estruturados(self.cfg), [])

    def test_list_events_sem_conta_erro_honesto(self):
        # contrato: nada configurado → RuntimeError com o comando certo
        with self.assertRaises(RuntimeError) as ctx:
            A.list_events(self.cfg)
        self.assertIn("pluto agenda oauth", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
