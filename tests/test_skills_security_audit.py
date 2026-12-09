"""security-audit-skill: vive em cloudflare/security-audit-skill (MIT), não em cloudflare/skills (404). SKILL.md e LICENSE;
os arquivos que ele cita (~150 KB, > MAX_LINES) ficam na origem, nomeados no ORIGEM.md."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills" / "security-audit-skill"


def test_security_audit_instalada_com_descricao_e_licenca():
    inst = {s["nome"]: s["descricao"] for s in skills.instaladas(RAIZ)}
    assert inst["security-audit-skill"].startswith("Security guidance and vulnerability review for codebases")
    assert "MIT License" in (PASTA / "LICENSE").read_text(encoding="utf-8")
    assert "cloudflare/security-audit-skill/tree/c1c8a8c1471069fb0e188eeaff69b8e8db6564a8/" in (PASTA / "ORIGEM.md").read_text(encoding="utf-8")


def test_catalogo_aponta_para_o_repo_que_existe():
    item = next(c for c in skills.CATALOGO if c[0] == "security-audit-skill")
    assert item[1:3] == ("https://github.com/cloudflare/security-audit-skill", "skills/security-audit") and item[5] == "MIT"
