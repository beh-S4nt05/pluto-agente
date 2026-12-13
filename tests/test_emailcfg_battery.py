"""Bateria do pluto/emailcfg.py — contratos puros + probe real de
protocolo contra os mini-servidores da suíte (reuso do padrão da casa:
_FakeImap/_FakeSmto de run_all.py falam IMAP/SMTP de verdade por socket
local; a credencial nunca sai da máquina de teste).

Cobre o que a suíte de integração não pinta sozinha: palpites de
hosts, diagnóstico de erro (auth_hint), persistência 600, ciclo
completo de add_account (probe → save → registro MCP) e set_modo.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # run_all (fakes)
from run_all import _FakeImap, _FakeSmtp                    # noqa: E402

from pluto.config import Config                             # noqa: E402
from pluto import emailcfg as E                             # noqa: E402

IS_POSIX = os.name == "posix"


class BaseEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="emailcfg-home-"))
        os.environ["HOME"] = str(self.home)
        os.environ["USERPROFILE"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.cfg = Config(data_dir=str(self.home / "dd"), mock=True)

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)


class DicasEhosts(BaseEnv):
    def test_auth_hint_gmail_pede_senha_de_aplicativo(self):
        d = E.auth_hint("breno@gmail.com",
                        "Please log in via your web browser: "
                        "https://support.google.com/mail/accounts")
        self.assertIn("SENHA DE APLICATIVO", d)

    def test_auth_hint_microsoft_manda_pro_oauth(self):
        d = E.auth_hint("breno@outlook.com",
                        "AUTHENTICATIONFAILED")
        self.assertIn("pluto email oauth", d)

    def test_auth_hint_imap_desabilitado(self):
        d = E.auth_hint("breno@gmail.com", "IMAP is disabled")
        self.assertIn("IMAP desabilitado", d)

    def test_auth_hint_desconhecido_vazio(self):
        self.assertEqual(E.auth_hint("breno@dom.com", "timeout"), "")

    def test_guess_hosts_gmail_uma_entrada_presets(self):
        hs = E._guess_hosts("breno@gmail.com")
        self.assertEqual(len(hs), 1)
        self.assertEqual(hs[0]["imap_host"], "imap.gmail.com")
        self.assertEqual(hs[0]["smtp_tls"], "ssl")        # 465

    def test_guess_hosts_dominio_comum_dois_palpites(self):
        hs = E._guess_hosts("breno@empresa.com.br")
        self.assertEqual(len(hs), 2)
        hosts = {h["imap_host"] for h in hs}
        self.assertEqual(hosts, {"imap.empresa.com.br", "mail.empresa.com.br"})

    def test_guess_hosts_sem_arroba_vazio(self):
        self.assertEqual(E._guess_hosts("nao-e-email"), [])

    def test_xoauth2_string_formato_sasl(self):
        b = E.xoauth2_string("u@x.com", "TOK")
        self.assertEqual(b, b"user=u@x.com\x01auth=Bearer TOK\x01\x01")


class Persistencia(BaseEnv):
    def test_load_sem_arquivo_conta_vazia(self):
        d = E.load(self.cfg)
        self.assertEqual(d.get("accounts", []), [])

    def test_save_load_roundtrip_e_modo_600(self):
        E.save(self.cfg, {"accounts": [{"id": "a1", "user": "u@x.com"}],
                          "default": "a1"})
        d = E.load(self.cfg)
        self.assertEqual(d["default"], "a1")
        self.assertEqual(d["accounts"][0]["id"], "a1")
        if IS_POSIX:
            modo = oct(os.stat(E.secrets_path(self.cfg)).st_mode & 0o777)
            self.assertEqual(modo, "0o600",
                             f"secrets de e-mail não é 600: {modo}")
            modo_dir = oct(os.stat(E.secrets_path(self.cfg).parent).st_mode
                           & 0o777)
            self.assertEqual(modo_dir, "0o700")


class CicloComServidoresDeProtocolo(BaseEnv):
    """add_account ponta a ponta contra os servidores IMAP/SMTP da
    suíte (sockets REAIS locais, protocolo real, credenciais de teste).

    O _guess_hosts é apontado para o localhost — o mesmo papel que o
    DNS faria; o caminho de código (probe → login → save → MCP) é o
    de produção."""

    def setUp(self):
        super().setUp()
        self.imap = _FakeImap(); self.imap.start()
        self.smtp = _FakeSmtp(); self.smtp.start()
        self._hosts_orig = E._guess_hosts
        E._guess_hosts = lambda user: [{
            "imap_host": "127.0.0.1", "imap_port": self.imap.port,
            "imap_tls": "none",
            "smtp_host": "127.0.0.1", "smtp_port": self.smtp.port,
            "smtp_tls": "none"}]

    def tearDown(self):
        E._guess_hosts = self._hosts_orig
        self.imap.stop(); self.smtp.stop()
        super().tearDown()

    def test_add_account_ciclo_completo(self):
        acc, report = E.add_account(self.cfg, "t@x.com", "pw")
        self.assertIn("IMAP OK", report, report)
        self.assertEqual(acc["id"], "t_x")
        self.assertTrue(acc["readonly"], "padrão tem que ser somente leitura")
        # persistiu
        d = E.load(self.cfg)
        self.assertEqual([a["id"] for a in d["accounts"]], ["t_x"])
        self.assertEqual(d["default"], "t_x")
        # MCP registrado com env, NUNCA senha no config
        servers = [s for s in (self.cfg.mcp_servers or [])
                   if isinstance(s, dict) and s.get("name") == "email"]
        self.assertEqual(len(servers), 1)
        self.assertNotIn("password", str(servers[0]))
        self.assertIn("PLUTO_EMAIL_SECRETS", str(servers[0]["env"]))

    def test_add_login_falha_levanta_valueerror_com_detalhe(self):
        with self.assertRaises(ValueError) as ctx:
            E.add_account(self.cfg, "t@x.com", "senha-errada")
        self.assertIn("Falha", str(ctx.exception))

    def test_set_modo_libera_envio(self):
        E.save(self.cfg, {"accounts": [
            {"id": "t_x", "user": "t@x.com", "readonly": True}],
            "default": "t_x"})
        r = E.set_modo(self.cfg, "t@x.com", envio=True)
        # contrato: devolve a conta ATUALIZADA (readonly=False)
        self.assertFalse(r["readonly"], "set_modo não liberou o envio")
        d = E.load(self.cfg)
        acc = next(a for a in d["accounts"] if a["id"] == "t_x")
        self.assertFalse(acc["readonly"], "não persistiu o modo")

    def test_status_com_conta(self):
        E.save(self.cfg, {"accounts": [
            {"id": "t_x", "user": "t@x.com", "smtp_ok": True}],
            "default": "t_x"})
        s = E.status(self.cfg)
        self.assertTrue(s["exists"])
        self.assertEqual(s["accounts"][0]["user"], "t@x.com")
        self.assertEqual(s["default"], "t_x")

    def test_register_mcp_idempotente(self):
        E.register_mcp(self.cfg)
        E.register_mcp(self.cfg)
        n = sum(1 for s in (self.cfg.mcp_servers or [])
                if isinstance(s, dict) and s.get("name") == "email")
        self.assertEqual(n, 1, "register duplicou o servidor MCP email")


if __name__ == "__main__":
    unittest.main(verbosity=2)
