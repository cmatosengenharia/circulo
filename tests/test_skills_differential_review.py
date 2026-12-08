"""differential-review (trailofbits/skills, CC-BY-SA-4.0): só o SKILL.md; os 4 .md de apoio (1.106 linhas > MAX_LINES) na origem."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent


def test_differential_review_instalada():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert "Performs security-focused differential review" in inst["differential-review"]
    origem = (RAIZ / ".claude/skills/differential-review/ORIGEM.md").read_text(encoding="utf-8")
    assert "trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4/" in origem and "CC-BY-SA-4.0" in origem
