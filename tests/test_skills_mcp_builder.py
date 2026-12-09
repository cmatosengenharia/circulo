"""mcp-builder (anthropics/skills c82f95b, Apache-2.0), parte 1 de 4: reference/mcp_best_practices.md e a licença,
iguais à origem. O SKILL.md vem por último, quando as referências que cabem no portão de tamanho já estiverem aqui."""

import hashlib
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "mcp-builder"
ORIGEM = {
    "reference/mcp_best_practices.md": "80fb4369a349447cf18ecdd7494fe7938b6065377e9f08c077cec411093a3007",
    "LICENSE.txt": "bc6b3af2f331cbc7fb0da1344efb2cbe5877a31498b4d70dbc7000f3405a1362",
}


def test_mcp_builder_parte_1_igual_a_origem_e_referencias_presentes_ou_registradas():
    for rel, sha in ORIGEM.items():
        assert hashlib.sha256((PASTA / rel).read_bytes()).hexdigest() == sha, rel
    skill = PASTA / "SKILL.md"
    if skill.is_file():                                     # SKILL.md só entra com cada referência aqui ou registrada na origem
        origem = (RAIZ / ".claude" / "skills" / "ORIGEM.md").read_text(encoding="utf-8")
        for ref in set(re.findall(r"\./(reference/[\w.-]+\.md)", skill.read_text(encoding="utf-8"))):
            assert (PASTA / ref).is_file() or ref in origem, ref
