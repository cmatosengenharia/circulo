"""Skill expo-web-to-native (expo/skills, MIT) vendorizada em .claude/skills: SKILL.md, referências que ele cita e licença."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "expo-web-to-native"


def test_expo_web_to_native_instalada_com_descricao_referencias_e_licenca():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert "expo-web-to-native" in inst
    assert "Migrate an existing web React app to a native iOS/Android app with Expo" in inst["expo-web-to-native"]
    texto = (PASTA / "SKILL.md").read_text(encoding="utf-8")
    for ref in ("false-friends.md", "native-patterns.md", "run-as-goal.md", "verify-on-device.md"):
        assert f"./references/{ref}" in texto
        assert (PASTA / "references" / ref).is_file()
    assert "MIT License" in (PASTA / "LICENSE").read_text(encoding="utf-8")
