"""slack-gif-creator (anthropics/skills c82f95b, Apache-2.0), parte 1 de 3: core/validators.py e a licença, iguais
à origem. O SKILL.md vem por último, quando todo módulo que ele importa já estiver aqui."""

import ast
import hashlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "slack-gif-creator"
ORIGEM = {
    "core/validators.py": "56bd19e3aae05f8387d78ec8185d6098b3dc909d1fa041211753da37212528a3",
    "LICENSE.txt": "bc6b3af2f331cbc7fb0da1344efb2cbe5877a31498b4d70dbc7000f3405a1362",
}


def test_slack_gif_creator_parte_1_igual_a_origem_e_sem_import_quebrado():
    for rel, sha in ORIGEM.items():
        assert hashlib.sha256((PASTA / rel).read_bytes()).hexdigest() == sha, rel
    funcoes = {n.name for n in ast.walk(ast.parse((PASTA / "core/validators.py").read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)}
    assert {"validate_gif", "is_slack_ready"} <= funcoes  # o que o SKILL.md manda importar daqui
    skill = PASTA / "SKILL.md"
    if skill.is_file():                                     # SKILL.md só entra com todo módulo core.* que ele importa
        for mod in {lin.split()[1] for lin in skill.read_text(encoding="utf-8").splitlines() if lin.startswith("from core.")}:
            assert (PASTA / (mod.replace(".", "/") + ".py")).is_file(), mod
