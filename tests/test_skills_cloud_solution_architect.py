"""Skill cloud-solution-architect (microsoft/skills, MIT) vendorizada em .claude/skills: SKILL.md e licença.
As references/ (~113 KB) passam do portão de tamanho e ficam na origem; o cabeçalho usa `description: >-`."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "cloud-solution-architect"


def test_cloud_solution_architect_instalada_com_a_descricao_do_cabecalho_e_licenca():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["cloud-solution-architect"].startswith("Transform the agent into a Cloud Solution Architect")
    assert "Use when designing cloud architectures, reviewing system designs" in inst["cloud-solution-architect"]
    assert "MIT License" in (PASTA / "LICENSE.txt").read_text(encoding="utf-8")


def test_catalogo_aponta_para_o_caminho_real_na_microsoft_com_licenca_mit():
    e = next(c for c in skills.CATALOGO if c[0] == "cloud-solution-architect")
    assert e[1] == "https://github.com/microsoft/skills" and e[2] == ".github/skills/cloud-solution-architect" and e[5] == "MIT"
