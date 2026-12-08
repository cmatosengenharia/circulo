"""Skill expo-ui (expo/skills, MIT) vendorizada em .claude/skills: SKILL.md, as references/ e o script que ele cita e a
licença, byte a byte iguais à origem plugins/expo/skills/expo-ui (sha256 do main de expo/skills)."""

import hashlib
import re
from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "expo-ui"
ORIGEM = {
    "SKILL.md": "c859c225a553ea16adb5d42146db405983adf01325c8164f03686679931d79ab",
    "scripts/list-components.js": "cbc16cdbb2b924a3d73898e1baa3f9c5c634f513383d1a531b2d9ff6f2171f4c",
    "references/drop-in-replacements.md": "0929fb52954dd0a359a2925a23c392f650d0976f25d93bca190e5b9ff200373f",
    "references/jetpack-compose.md": "7322bb663fa260b3521c092f425e5d27589bd87e6a6a653e8864bd6f5f9ad749",
    "references/swift-ui.md": "9b2727190bd49dd5ddd495ce702745f9490bd7ed9a42d9bd9c7cb75219084f8e",
    "references/universal.md": "9b015890560b41c535f44cf65528acee6bd1a98485e43e240aa4cd89da714d59",
    "LICENSE": "49c5f9c7097c9a940ff663a54c27a4c60e379df6cc2b3052df0d37a09a85df93",
}


def test_expo_ui_instalada_com_descricao():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["expo-ui"].startswith("Build native UI with the @expo/ui package")


def test_expo_ui_traz_tudo_que_o_skill_md_cita_sem_alterar_o_conteudo():
    citadas = set(re.findall(r"\./(references/[\w-]+\.md)", (PASTA / "SKILL.md").read_text(encoding="utf-8")))
    assert len(citadas) == 4 and citadas <= set(ORIGEM)
    for rel, sha in ORIGEM.items():
        assert hashlib.sha256((PASTA / rel).read_bytes()).hexdigest() == sha, rel
