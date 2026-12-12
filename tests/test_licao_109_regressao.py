"""Lição #109: Validador e Jev passaram 2 rodadas sem acordo sobre a skill sharp-edges. O item mandava copiar o SKILL.md
"e o que ele cita" e só abria exceção para licença desconhecida; o PR deixou 16 references/ na origem por causa do portão
de tamanho, e cada revisor leu a regra de um jeito. Agora há uma forma só, que o CI confere: arquivo citado que não veio
fica nomeado no ORIGEM.md da skill (ou na linha dela em .claude/skills/ORIGEM.md), e o item diz isso."""
import re
from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / ".claude" / "skills"
CITADO = re.compile(r"(?<![\w/.:-])((?:references?|scripts|workflows|themes|examples)/[\w./-]*\w\.\w+)"
                    r"|\]\((?!https?:|#|/)([\w./-]+\.\w+)\)")


def _nota_de_origem(pasta: Path) -> str:
    propria = pasta / "ORIGEM.md"
    texto = propria.read_text(encoding="utf-8") if propria.is_file() else ""
    raiz = (PASTA / "ORIGEM.md").read_text(encoding="utf-8")
    return texto + "\n".join(lin for lin in raiz.splitlines() if re.search(rf"(?<![\w-]){re.escape(pasta.name)}(?![\w-])", lin))


def test_licao_109_arquivo_citado_que_nao_veio_esta_declarado_no_origem():
    sem_nota = {}
    for arq in sorted(PASTA.glob("*/SKILL.md")):
        pasta = arq.parent
        citados = {(a or b).removeprefix("./") for a, b in CITADO.findall(arq.read_text(encoding="utf-8"))}
        ausentes = [c for c in sorted(citados) if not (pasta / c).exists()]
        nota = _nota_de_origem(pasta)
        falta = [c for c in ausentes if not re.search(rf"(?<![\w.-]){re.escape(c.rsplit('/', 1)[-1])}(?![\w.-])", nota)]
        if falta:
            sem_nota[pasta.name] = falta
    assert sem_nota == {}, f"lição #109: arquivos citados no SKILL.md, ausentes e não declarados no ORIGEM.md: {sem_nota}"


def test_licao_109_arquivo_citado_e_ausente_so_passa_nomeado_um_a_um(tmp_path, monkeypatch):
    pasta = tmp_path / ".claude" / "skills" / "x"
    (pasta / "references").mkdir(parents=True)
    (pasta / "SKILL.md").write_text("Leia [a](references/a.md), [b](./references/b.md) e `scripts/run.sh`.\n", encoding="utf-8")
    (pasta / "ORIGEM.md").write_text("`references/a.md`, citado no SKILL.md, fica na origem; references/ e scripts/ também.\n", encoding="utf-8")
    (pasta.parent / "ORIGEM.md").write_text("", encoding="utf-8")
    monkeypatch.setitem(globals(), "PASTA", pasta.parent)
    try:
        test_licao_109_arquivo_citado_que_nao_veio_esta_declarado_no_origem()
    except AssertionError as e:
        assert "'x': ['references/b.md', 'scripts/run.sh']" in str(e)
    else:
        raise AssertionError("lição #109: 'citado' ou 'references/' genéricos isentaram arquivos não nomeados")


def test_licao_109_item_de_instalacao_exige_nomear_no_origem_o_que_nao_veio(circle, tmp_path):
    s = circle.store
    s.x("UPDATE roadmap SET status='feito'")
    s.set("skills_catalogo", [{"nome": "sharp-edges", "repo": "https://github.com/trailofbits/skills",
                               "caminho": "plugins/sharp-edges/skills/sharp-edges", "area": "seguranca", "para": "x",
                               "licenca": "CC-BY-SA-4.0"}])
    (iid,) = skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: ["LICENSE.txt", "SKILL.md"])
    detalhe = s.one("SELECT detalhe FROM roadmap WHERE id=?", (iid,))["detalhe"]
    assert "nomeado no `ORIGEM.md`" in detalhe and "test_licao_109_regressao" in detalhe
    assert "Com qualquer licença" not in detalhe                    # a regra de licença do item não muda
