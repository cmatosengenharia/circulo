"""Skill next-best-practices vendorizada em .claude/skills: só o SKILL.md, porque a origem não tem licença.
Não existe em vercel-labs/skills (404); a última versão está em vercel-labs/next-skills@dc1de9c, que depois a
descontinuou (o conhecimento passou para os docs embutidos do Next.js 16.3+)."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "next-best-practices"


def test_next_best_practices_instalada_com_a_descricao_do_cabecalho_e_so_o_skill_md():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["next-best-practices"].startswith("Next.js best practices - file conventions, RSC boundaries")
    assert sorted(p.name for p in PASTA.iterdir()) == ["SKILL.md"]


def test_catalogo_aponta_para_a_origem_real_sem_licenca_e_origem_registra_a_atribuicao():
    e = next(c for c in skills.CATALOGO if c[0] == "next-best-practices")
    assert e[1] == "https://github.com/vercel-labs/next-skills" and e[2] == "skills/next-best-practices" and e[5] == "sem licença"
    origem = (RAIZ / ".claude" / "skills" / "ORIGEM.md").read_text(encoding="utf-8")
    assert "| next-best-practices (só SKILL.md" in origem and "https://github.com/vercel-labs/next-skills" in origem
