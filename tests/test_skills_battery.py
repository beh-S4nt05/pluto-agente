"""Bateria do pluto/skills.py — importação de skills de PASTA e ZIP
reais, parse de frontmatter, inventário × catálogo (o filtro por
nível do Princípio 0), toggle persistente e as guardas de caminho do
read_skill_md (fora dos diretórios = PermissionError).
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_all import fresh                                               # noqa: E402

from pluto import skills as SK                                          # noqa: E402


SKILL_MD = """---
name: skill-teste-walk
description: Skill de teste da bateria — analisa coberturas e gera
  relatórios honestos com gatilhos claros para casamento correto.
nivel: leve
---
# Skill teste

Instruções do corpo da skill — marca WALK-CORPO.
"""


class BaseSkills(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.home = Path(tempfile.mkdtemp(prefix="skills-home-"))
        os.environ["HOME"] = str(self.home)
        os.environ["PLUTO_MOCK"] = "1"
        os.environ.pop("PLUTO_DATA_DIR", None)
        self.cfg = fresh()
        SK._CACHE.clear()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        SK._CACHE.clear()
        shutil.rmtree(self.home, ignore_errors=True)

    def _skill_dir(self, nome="skill-teste-walk", nivel="leve") -> Path:
        d = self.home / nome
        d.mkdir()
        (d / "SKILL.md").write_text(
            SKILL_MD.replace("skill-teste-walk", nome).replace(
                "nivel: leve", f"nivel: {nivel}"),
            encoding="utf-8")
        return d


class ParseFrontmatter(unittest.TestCase):
    def test_frontmatter_e_corpo(self):
        meta, corpo = SK.parse_skill_md(SKILL_MD)
        self.assertEqual(meta["name"], "skill-teste-walk")
        self.assertIn("nivel", meta)
        self.assertIn("WALK-CORPO", corpo)

    def test_sem_frontmatter(self):
        meta, corpo = SK.parse_skill_md("só texto corrido")
        self.assertEqual(meta, {})
        self.assertEqual(corpo, "só texto corrido")

    def test_yaml_invalido_meta_vazia(self):
        meta, corpo = SK.parse_skill_md("---\n: : :\n---\ncorpo")
        self.assertEqual(meta, {})
        self.assertIn("corpo", corpo)


class Importacao(BaseSkills):
    def test_import_from_pasta(self):
        d = self._skill_dir()
        r = SK.import_from(str(d), self.cfg)
        self.assertTrue(r["ok"], r)
        nomes = {s["name"] for s in SK.SkillLoader(self.cfg).scan()}
        self.assertIn("skill-teste-walk", nomes)
        # fonte "usuario" e caminho do SKILL.md exposto
        entrada = next(s for s in SK.SkillLoader(self.cfg).scan()
                       if s["name"] == "skill-teste-walk")
        self.assertEqual(entrada["source"], "usuario")
        self.assertTrue(entrada["skill_md"].endswith("SKILL.md"))

    def test_import_from_zip(self):
        zpath = self.home / "skills.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("skill-zip/SKILL.md", SKILL_MD.replace(
                "skill-teste-walk", "skill-zip"))
        r = SK.import_from(str(zpath), self.cfg)
        self.assertTrue(r["ok"], r)
        self.assertIn("skill-zip",
                      {s["name"] for s in SK.SkillLoader(self.cfg).scan()})

    def test_import_zip_traversal_recusado(self):
        zpath = self.home / "malicioso.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("../evil/SKILL.md", "lixo")
        r = SK.import_from(str(zpath), self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("zip inválido", r["msg"])

    def test_import_zip_corrompido(self):
        zpath = self.home / "quebrado.zip"
        zpath.write_bytes(b"isto nao e um zip (corrompido)")
        r = SK.import_from(str(zpath), self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("zip inválido", r["msg"])

    def test_import_fonte_vazia_e_inexistente(self):
        r = SK.import_from("", self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("informe a fonte", r["msg"])
        r = SK.import_from(str(self.home / "nao-existe"), self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("fonte não encontrada", r["msg"])

    def test_import_github_repo_invalido_sem_rede(self):
        # validação ANTES de qualquer download — sem rede envolvida
        r = SK.import_from("https://github.com/so-um-pedaco", self.cfg)
        self.assertFalse(r["ok"])
        self.assertIn("repositório inválido", r["msg"])

    def test_find_skill_dirs_acha_aninhadas(self):
        base = self.home / "fonte"
        for nome in ("alfa", "beta/gama"):
            d = base / nome
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(SKILL_MD, encoding="utf-8")
        (base / "sem-skill").mkdir()
        achadas = {p.name for p in SK.find_skill_dirs(base)}
        self.assertIn("alfa", achadas)
        self.assertIn("gama", achadas)
        self.assertNotIn("sem-skill", achadas)

    def test_autoscan_sem_novas(self):
        # contrato: {"ok", "importadas"} — vazio é o honesto "nenhuma nova"
        r = SK.autoscan(self.cfg)
        self.assertTrue(r["ok"])
        self.assertEqual(r["importadas"], [])


class CatalogoEFiltros(BaseSkills):
    def test_catalogo_so_habilitadas(self):
        d = self._skill_dir()
        SK.import_from(str(d), self.cfg)
        loader = SK.SkillLoader(self.cfg)
        # o catálogo é ORÇADO (18 linhas priorizadas pela query) — a
        # skill entra quando o pedido a torna RELEVANTE (ranking real)
        consulta = "relatórios honestos de coberturas"
        self.assertIn("skill-teste-walk", loader.catalog(consulta))
        # desabilitada: sai do catálogo mas CONTINUA no inventário (scan)
        loader.toggle("skill-teste-walk", False)
        SK._CACHE.clear()
        self.assertNotIn("skill-teste-walk", loader.catalog(consulta))
        self.assertIn("skill-teste-walk",
                      [s["name"] for s in loader.scan()])
        # re-habilita (sem efeito colateral para os outros testes)
        loader.toggle("skill-teste-walk", True)
        SK._CACHE.clear()

    def test_skill_forte_oculta_do_catalogo_do_perfil_leve(self):
        # Princípio 0 (P7): avançada não entra no prompt de cérebro
        # leve — mas segue instalada e inventariada (gestão)
        d = self._skill_dir(nome="skill-forte-walk", nivel="forte")
        SK.import_from(str(d), self.cfg)
        loader = SK.SkillLoader(self.cfg)
        self.assertIn("skill-forte-walk",
                      [s["name"] for s in loader.scan()])
        cat = loader.catalog()
        self.assertNotIn("skill-forte-walk", cat,
                         "skill 'forte' vazou no catálogo do perfil leve")


class ReadSkillMd(BaseSkills):
    def setUp(self):
        super().setUp()
        d = self._skill_dir()
        SK.import_from(str(d), self.cfg)
        self.loader = SK.SkillLoader(self.cfg)
        self.md = Path(self.loader.user_dir / "skill-teste-walk" / "SKILL.md")

    def test_le_o_corpo(self):
        texto = self.loader.read_skill_md(str(self.md))
        self.assertIn("WALK-CORPO", texto)

    def test_caminho_fora_dos_dirs_recusado(self):
        fora = self.home / "fora" / "SKILL.md"
        fora.parent.mkdir()
        fora.write_text("segredo", encoding="utf-8")
        with self.assertRaises(PermissionError):
            self.loader.read_skill_md(str(fora))

    def test_arquivo_errado_recusado(self):
        outro = self.loader.user_dir / "skill-teste-walk" / "OUTRO.md"
        outro.write_text("x", encoding="utf-8")
        with self.assertRaises(FileNotFoundError):
            self.loader.read_skill_md(str(outro))


class Utilidades(unittest.TestCase):
    def test_slug_normaliza(self):
        self.assertEqual(SK._slug("Skill Teste 2"), "skill-teste-2")
        # comportamento real: acento vira separador (não é transliterado)
        self.assertEqual(SK._slug("ação café"), "a-o-caf")
        self.assertEqual(SK._slug("///", fallback="fb"), "fb")


if __name__ == "__main__":
    unittest.main(verbosity=2)
