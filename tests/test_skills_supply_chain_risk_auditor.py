"""supply-chain-risk-auditor (trailofbits/skills, CC-BY-SA-4.0): só o SKILL.md; scripts/ (2.377 linhas > MAX_LINES) na origem."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent


def test_supply_chain_risk_auditor_instalada():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert "Audits a project's dependencies for supply-chain risk" in inst["supply-chain-risk-auditor"]
    origem = (RAIZ / ".claude/skills/supply-chain-risk-auditor/ORIGEM.md").read_text(encoding="utf-8")
    assert "trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4/" in origem and "CC-BY-SA-4.0" in origem
