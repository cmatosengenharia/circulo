"""remotion-render (remotion-dev/skills, sem licença no repositório): só o SKILL.md, com atribuição e URL no ORIGEM.md."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent


def test_remotion_render_instalada():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["remotion-render"] == "Export a Remotion video, still image, or editable OpenTimelineIO timeline"
    origem = (RAIZ / ".claude/skills/remotion-render/ORIGEM.md").read_text(encoding="utf-8")
    assert "remotion-dev/skills/tree/95b307d6c8b2de01548b5c8f8a1e396c18c83bbd/" in origem and "sem licença" in origem
