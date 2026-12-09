"""Skill remotion-best-practices vendorizada em .claude/skills: só o SKILL.md, porque remotion-dev/skills não tem licença
(sem LICENSE, sem campo license, package.json privado). Os REFERENCE.md que o roteador cita ficam na origem."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "remotion-best-practices"


def test_remotion_best_practices_instalada_com_a_descricao_do_cabecalho_e_so_o_skill_md():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["remotion-best-practices"] == "Router for all Remotion skills"
    assert sorted(p.name for p in PASTA.iterdir()) == ["SKILL.md"]


def test_catalogo_aponta_para_o_caminho_real_sem_licenca_e_origem_registra_a_atribuicao():
    e = next(c for c in skills.CATALOGO if c[0] == "remotion-best-practices")
    assert e[1] == "https://github.com/remotion-dev/skills" and e[2] == "skills/remotion-best-practices" and e[5] == "sem licença"
    origem = (RAIZ / ".claude" / "skills" / "ORIGEM.md").read_text(encoding="utf-8")
    assert "| remotion-best-practices (só SKILL.md" in origem and "remotion-dev/skills (skills/remotion-best-practices) | 95b307d" in origem
