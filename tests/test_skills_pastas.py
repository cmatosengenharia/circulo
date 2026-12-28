"""Estrutura de cada pasta de extensão (validate-plugins.yml de anthropics/claude-plugins-official, reimplementado):
`skills.validar_pastas` percorre toda pasta de skill, agente e comando em `.claude/`, esteja ou não no diff, exige o
manifesto (SKILL.md) e valida o frontmatter de cada arquivo; o portão do PR recusa com o caminho de cada violação."""

from pathlib import Path

from circulo import skills
from circulo.neuronios import portoes_natos_pr

RAIZ = Path(__file__).resolve().parent.parent
SEM_MANIFESTO = ".claude/skills/sem-manifesto: sem SKILL.md (manifesto) nem parte pendente declarada no ORIGEM.md"


def _arquivo(raiz, rel, texto):
    arq = raiz / ".claude" / rel
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(texto, encoding="utf-8")


def _valido(raiz):
    _arquivo(raiz, "skills/boa/SKILL.md", "---\nname: boa\ndescription: Gera relatórios de teste.\n---\n# boa\n")
    _arquivo(raiz, "agents/revisor.md", "---\nname: revisor\ndescription: Revisa o diff.\n---\nVocê revisa.\n")
    _arquivo(raiz, "commands/status.md", "---\ndescription: Mostra o estado.\n---\nMostre o estado.\n")
    return raiz


def _portao(raiz, nomes):
    arquivos = [{"filename": n, "additions": 3, "deletions": 0} for n in [*nomes, "tests/test_a.py"]]
    return {r.portao: r for r in portoes_natos_pr(arquivos, {}, wt=raiz)}["pastas válidas"]


def test_pasta_sem_manifesto_e_frontmatter_invalido_saem_com_o_caminho(tmp_path):
    raiz = _valido(tmp_path)
    assert skills.validar_pastas(raiz) == []
    _arquivo(raiz, "skills/sem-manifesto/scripts/a.py", "x = 1\n")
    _arquivo(raiz, "skills/ruim/SKILL.md", "---\nname: Ruim\ndescription: Gera relatórios.\n---\n")
    assert skills.validar_pastas(raiz) == [
        ".claude/skills/ruim/SKILL.md: name 'Ruim' fora do padrão: só minúsculas, dígitos e hífens", SEM_MANIFESTO]


def test_agente_e_comando_sem_o_frontmatter_minimo_sao_violacao(tmp_path):
    raiz = _valido(tmp_path)
    _arquivo(raiz, "agents/mudo.md", "---\nname: mudo\n---\nSem descrição.\n")
    _arquivo(raiz, "commands/solto.md", "Só texto, sem frontmatter.\n")
    _arquivo(raiz, "skills/solta/SKILL.md", "# só texto\n")
    assert skills.validar_pastas(raiz) == [
        ".claude/skills/solta/SKILL.md: sem frontmatter YAML entre linhas ---",
        ".claude/agents/mudo.md: sem description no frontmatter",
        ".claude/commands/solto.md: sem description no frontmatter"]


def test_parte_pendente_declarada_no_origem_nao_e_pasta_sem_manifesto(tmp_path):
    raiz = _valido(tmp_path)
    _arquivo(raiz, "skills/em-partes/scripts/a.py", "x = 1\n")
    _arquivo(raiz, "skills/ORIGEM.md", "| em-partes (parte 1: scripts; o SKILL.md vem na parte 2) | url |\n")
    assert skills.validar_pastas(raiz) == []


def test_portao_do_pr_reprova_com_as_duas_violacoes_e_passa_a_pasta_valida(tmp_path):
    raiz = _valido(tmp_path)
    assert _portao(raiz, [".claude/skills/boa/SKILL.md"]).ok
    _arquivo(raiz, "skills/sem-manifesto/scripts/a.py", "x = 1\n")
    _arquivo(raiz, "skills/ruim/SKILL.md", "---\nname: Ruim\ndescription: Gera relatórios.\n---\n")
    r = _portao(raiz, [".claude/skills/sem-manifesto/scripts/a.py"])                 # a pasta 'ruim' está fora do diff e conta
    assert not r.ok and SEM_MANIFESTO in r.motivo and ".claude/skills/ruim/SKILL.md: name 'Ruim'" in r.motivo
    assert _portao(raiz, ["circulo/a.py"]).ok                                         # diff que não toca .claude/ não paga pela árvore


def test_pastas_do_repositorio_passam():
    assert skills.validar_pastas(RAIZ) == []
