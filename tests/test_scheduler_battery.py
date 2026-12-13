"""Bateria do pluto/scheduler.py — o tempo do agendador é LÓGICA PURA
determinística: parse de texto PT-BR → spec, next_run/is_due com `now`
INJETÁVEL (nada de depender do relógio de verdade — lição do T238) e o
ScheduleStore persistindo em disco.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from pluto.config import Config
from pluto import scheduler as S


class BaseEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="sched-home-"))
        os.environ["HOME"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.cfg = Config(data_dir=str(self.home / "dd"), mock=True)

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)


AGORA = datetime(2026, 12, 11, 10, 0)      # sexta-feira, 10:00


class ParseHumano(BaseEnv):
    def test_intervalo_minutos(self):
        self.assertEqual(S.parse_schedule("a cada 30m"),
                         {"type": "interval", "minutes": 30})

    def test_intervalo_horas(self):
        self.assertEqual(S.parse_schedule("a cada 2h"),
                         {"type": "interval", "minutes": 120})

    def test_intervalo_minimo_1(self):
        self.assertEqual(S.parse_schedule("a cada 0m")["minutes"], 1)

    def test_diario_com_horario(self):
        self.assertEqual(S.parse_schedule("diário 08:30"),
                         {"type": "daily", "time": "08:30"})

    def test_soh_horario_vira_diario(self):
        self.assertEqual(S.parse_schedule("às 8h30"),
                         {"type": "daily", "time": "08:30"})

    def test_semanal_dias(self):
        spec = S.parse_schedule("seg,qua 14:00")
        self.assertEqual(spec["type"], "weekly")
        self.assertEqual(spec["days"], [0, 2])
        self.assertEqual(spec["time"], "14:00")

    def test_data_absoluta_uma_vez(self):
        self.assertEqual(S.parse_schedule("2026-12-25 14:00"),
                         {"type": "once", "at": "2026-12-25T14:00"})

    def test_amanha_uma_vez(self):
        # REGRA DA CASA (lição do T238, aplicada a este próprio teste
        # que apodreceu entre 11/12 e 13/12): data de teste é RELATIVA.
        from datetime import date as _date, timedelta as _td
        amanha = (_date.today() + _td(days=1)).isoformat()
        spec = S.parse_schedule("amanhã 09:00")
        self.assertEqual(spec["type"], "once")
        self.assertEqual(spec["at"], f"{amanha}T09:00")

    def test_data_invalida_erro_claro(self):
        with self.assertRaises(ValueError) as ctx:
            S.parse_schedule("2026-02-31 10:00")
        self.assertIn("data inválida", str(ctx.exception))

    def test_vazio_erro_claro(self):
        with self.assertRaises(ValueError):
            S.parse_schedule("")

    def test_sem_horario_erro_com_exemplos(self):
        with self.assertRaises(ValueError) as ctx:
            S.parse_schedule("faça um relatório")
        self.assertIn("exemplos", str(ctx.exception))

    def test_humano_cada_tipo(self):
        self.assertEqual(S.human_schedule({"type": "daily", "time": "08:30"}),
                         "todos os dias às 08:30")
        self.assertIn("seg", S.human_schedule(
            {"type": "weekly", "days": [0], "time": "09:00"}))
        self.assertEqual(S.human_schedule({"type": "interval", "minutes": 90}),
                         "a cada 1h30m")
        self.assertEqual(S.human_schedule({"type": "interval", "minutes": 30}),
                         "a cada 30 min")
        self.assertIn("uma vez", S.human_schedule(
            {"type": "once", "at": "2026-12-25T14:00"}))


class ProximaDisparada(BaseEnv):
    """next_run/is_due com AGORA fixo — determinismo total."""

    def test_diario_antes_do_horario_hoje(self):
        r = S.next_run({"schedule": {"type": "daily", "time": "14:00"}},
                       now=AGORA)
        self.assertEqual(r, datetime(2026, 12, 11, 14, 0))

    def test_diario_depois_do_horario_amanha(self):
        r = S.next_run({"schedule": {"type": "daily", "time": "09:00"}},
                       now=AGORA)
        self.assertEqual(r, datetime(2026, 12, 12, 9, 0))

    def test_semanal_pula_para_o_dia_certo(self):
        # sexta 10:00 → segunda que vem (seg=0)
        r = S.next_run({"schedule": {"type": "weekly", "days": [0, 2],
                                     "time": "08:00"}}, now=AGORA)
        self.assertEqual(r, datetime(2026, 12, 14, 8, 0))

    def test_once_passado_nao_rodar_mais(self):
        r = S.next_run({"schedule": {"type": "once",
                                     "at": "2026-12-01T10:00"}}, now=AGORA)
        self.assertIsNone(r)

    def test_once_futuro(self):
        r = S.next_run({"schedule": {"type": "once",
                                     "at": "2026-12-25T14:00"}}, now=AGORA)
        self.assertEqual(r, datetime(2026, 12, 25, 14, 0))

    def test_intervalo_do_created_ts(self):
        e = {"schedule": {"type": "interval", "minutes": 30},
             "created_ts": AGORA.timestamp()}
        r = S.next_run(e, now=AGORA)
        self.assertEqual(r, AGORA.replace(second=0, microsecond=0)
                         + __import__("datetime").timedelta(minutes=30))

    def test_is_due_once_na_janela_de_10min(self):
        # tolerância REAL do produto: [at, at+10min] — depois disso a
        # tarefa "uma vez" é considerada perdida e NÃO dispara mais
        na_janela = {"schedule": {"type": "once", "at": "2026-12-11T09:55"}}
        self.assertTrue(S.is_due(na_janela, now=AGORA))
        perdida = {"schedule": {"type": "once", "at": "2026-12-11T09:00"}}
        self.assertFalse(S.is_due(perdida, now=AGORA))
        futura = {"schedule": {"type": "once", "at": "2026-12-11T23:00"}}
        self.assertFalse(S.is_due(futura, now=AGORA))

    def test_is_diario_rodou_hoje_nao_repete(self):
        base = {"schedule": {"type": "daily", "time": "09:00"}}
        sem_run = dict(base, created_ts=datetime(2026, 12, 10, 9).timestamp())
        self.assertTrue(S.is_due(sem_run, now=AGORA))
        ja_rodou = dict(base, last_run_ts=datetime(2026, 12, 11, 9).timestamp())
        self.assertFalse(S.is_due(ja_rodou, now=AGORA),
                         "rodou hoje às 09:00 — não pode repetir")

    def test_is_diario_criada_depois_do_horario_comeca_amanha(self):
        e = {"schedule": {"type": "daily", "time": "09:00"},
             "created_ts": datetime(2026, 12, 11, 9, 30).timestamp()}
        self.assertFalse(S.is_due(e, now=AGORA))

    def test_desabilitada_nunca_e_due(self):
        e = {"schedule": {"type": "once", "at": "2026-12-11T09:00"},
             "enabled": False}
        self.assertFalse(S.is_due(e, now=AGORA))


class Store(BaseEnv):
    def test_create_persiste_e_recupera(self):
        st = S.ScheduleStore(self.cfg)
        e = st.create("estudar cobertura", S.parse_schedule("a cada 30m"))
        self.assertTrue(e["enabled"])
        self.assertEqual(e["agent"], "pluto")
        # outra INSTÂNCIA lê do disco (persistência de verdade)
        st2 = S.ScheduleStore(self.cfg)
        self.assertEqual([x["id"] for x in st2.list_all()], [e["id"]])
        self.assertEqual(st2.load(e["id"])["input"], "estudar cobertura")

    def test_agente_invalido_cai_no_pluto(self):
        st = S.ScheduleStore(self.cfg)
        e = st.create("x", {"type": "interval", "minutes": 5}, agent="gpt")
        self.assertEqual(e["agent"], "pluto")

    def test_retries_limitado_a_3(self):
        st = S.ScheduleStore(self.cfg)
        e = st.create("x", {"type": "interval", "minutes": 5}, retries=99)
        self.assertEqual(e["retries"], 3)

    def test_delete_remove_e_retorna(self):
        st = S.ScheduleStore(self.cfg)
        e = st.create("x", {"type": "interval", "minutes": 5})
        self.assertTrue(st.delete(e["id"]))
        self.assertIsNone(st.load(e["id"]))
        self.assertFalse(st.delete("id-inexistente"))

    def test_public_list_e_formato_da_gui(self):
        st = S.ScheduleStore(self.cfg)
        st.create("relatório semanal", S.parse_schedule("seg 08:00"))
        pub = st.public_list()
        self.assertEqual(len(pub), 1)
        self.assertIn("next_run", pub[0])
        self.assertIn("enabled", pub[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
