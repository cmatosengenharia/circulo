"""Skill expo-overview (expo/skills, MIT) vendorizada em .claude/skills: SKILL.md, a referência que ele cita e licença."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "expo-overview"


def test_expo_overview_instalada_com_descricao_referencia_e_licenca():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert "expo-overview" in inst
    assert "Entry point for Expo and EAS tasks" in inst["expo-overview"]
    assert (PASTA / "references" / "launch-without-dev-menu.md").is_file()
    assert "MIT License" in (PASTA / "LICENSE").read_text(encoding="utf-8")
