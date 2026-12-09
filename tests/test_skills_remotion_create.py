"""remotion-create (remotion-dev/skills, sem licença no repositório): só o SKILL.md, com atribuição e URL no ORIGEM.md."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent


def test_remotion_create_instalada():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["remotion-create"] == "Create a new Remotion video"
    origem = (RAIZ / ".claude/skills/remotion-create/ORIGEM.md").read_text(encoding="utf-8")
    assert "remotion-dev/skills/tree/95b307d6c8b2de01548b5c8f8a1e396c18c83bbd/" in origem and "sem licença" in origem
