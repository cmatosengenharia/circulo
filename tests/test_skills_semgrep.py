"""semgrep (trailofbits/skills, CC-BY-SA-4.0): só o SKILL.md; scripts e apoio (> MAX_LINES) na origem."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent


def test_semgrep_instalada():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["semgrep"].startswith("Runs a Semgrep security scan over a codebase")
    origem = (RAIZ / ".claude/skills/semgrep/ORIGEM.md").read_text(encoding="utf-8")
    assert "trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4/" in origem and "CC-BY-SA-4.0" in origem
