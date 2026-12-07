"""Skill expo-router (expo/skills 7305212, MIT) vendorizada em .claude/skills: SKILL.md e as referências que ele cita,
byte a byte iguais à origem (sha256 de plugins/expo/skills/expo-router), e a licença.
Parte 1 (portão de tamanho): route-structure e zoom-transitions; tabs, toolbar-and-headers, form-sheet e search
vêm nas partes seguintes."""

import hashlib
from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "expo-router"
ORIGEM = {
    "SKILL.md": "876ce36e44c6d8d63faf8ffe20eca460339f0157a78479afdcf8fae1b24dd678",
    "references/route-structure.md": "4c3d70edeb7e36d965c4d96fa150f23ee57e01be5f6c57dd3e34c6309aab7e87",
    "references/zoom-transitions.md": "cacc1665e9f3044762765d2cd55fd1ead9627f06478f12dfa2280c6f9ae88ede",
}


def test_expo_router_instalada_com_descricao_e_licenca():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert "expo-router" in inst
    assert inst["expo-router"].startswith("Navigation and routing for Expo Router.")
    assert "MIT License" in (PASTA / "LICENSE").read_text(encoding="utf-8")
    assert "expo-router" in (RAIZ / ".claude" / "skills" / "ORIGEM.md").read_text(encoding="utf-8")


def test_expo_router_skill_e_referencias_citadas_iguais_a_origem():
    skill = (PASTA / "SKILL.md").read_text(encoding="utf-8")
    for rel, sha in ORIGEM.items():
        if rel.startswith("references/"):
            assert Path(rel).name in skill
        assert hashlib.sha256((PASTA / rel).read_bytes()).hexdigest() == sha, rel
