"""skill-creator (anthropics/skills c82f95b, Apache-2.0), parte 1: scripts/__init__.py, utils.py, quick_validate.py e
a licença, iguais à origem. O SKILL.md (33 KB) vem na última parte, quando todo arquivo que ele cita já estiver aqui."""

import hashlib
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "skill-creator"
ORIGEM = {
    "LICENSE.txt": "bc6b3af2f331cbc7fb0da1344efb2cbe5877a31498b4d70dbc7000f3405a1362",
    "scripts/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "scripts/utils.py": "3af8ae62c40c73ab712207436a0d9a981e845f25c5a7040229eb189cc8e45bb1",
    "scripts/quick_validate.py": "67cf5703402013936c8fb75ad6a1afecd8841d45cc5e606b634eb05825fde365",
}


def test_skill_creator_parte_1_igual_a_origem_e_sem_import_quebrado():
    for rel, sha in ORIGEM.items():
        assert hashlib.sha256((PASTA / rel).read_bytes()).hexdigest() == sha, rel
    for script in PASTA.glob("scripts/*.py"):                # todo `from scripts.x import` aponta para um arquivo presente
        for mod in re.findall(r"^from (scripts\.\w+) import", script.read_text(encoding="utf-8"), re.M):
            assert (PASTA / (mod.replace(".", "/") + ".py")).is_file(), f"{script.name}: {mod}"
    skill = PASTA / "SKILL.md"
    if skill.is_file():                                      # SKILL.md só entra com todo arquivo que ele cita
        for rel in re.findall(r"(?:agents|assets|eval-viewer|references)/[\w.-]+", skill.read_text(encoding="utf-8")):
            assert (PASTA / rel).is_file(), rel
