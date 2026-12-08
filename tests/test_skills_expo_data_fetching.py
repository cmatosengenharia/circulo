"""Skill expo-data-fetching (expo/skills 7305212, MIT), parte 1 de 2: as duas references/ que o SKILL.md cita e a
licença, byte a byte iguais à origem (sha256 de plugins/expo/skills/expo-data-fetching). O SKILL.md (473 linhas) vem
na parte 2: junto com expo-router-loaders.md (341) passaria das 800 linhas do portão de tamanho, e sem ela entraria
com link quebrado."""

import hashlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "expo-data-fetching"
ORIGEM = {
    "references/expo-router-loaders.md": "3e07880ea5c97a7260c8cdf63cf6160ec46704e17a43a217cf5ef5c02a8d846b",
    "references/offline-and-cancellation.md": "750f7f25acc4e6143a6ff4daacffbcd5daf64370540a75e7b3a4f3b4b1aa462c",
    "LICENSE": "49c5f9c7097c9a940ff663a54c27a4c60e379df6cc2b3052df0d37a09a85df93",
}


def test_expo_data_fetching_referencias_e_licenca_iguais_a_origem():
    for rel, sha in ORIGEM.items():
        assert hashlib.sha256((PASTA / rel).read_bytes()).hexdigest() == sha, rel
    assert "expo-data-fetching" in (RAIZ / ".claude" / "skills" / "ORIGEM.md").read_text(encoding="utf-8")
