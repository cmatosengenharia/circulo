"""Portão de saída das skills (técnica do quick_validate de ComposioHQ/awesome-claude-skills, reimplementada): uma skill
instalada ou criada em `.claude/skills` só conta como pronta se o frontmatter do SKILL.md passar em `validar_skill`."""

from pathlib import Path

from test_reparo import dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import skills
from circulo.neuronios import portoes_natos_pr

RAIZ = Path(__file__).resolve().parent.parent


def _skill(raiz, pasta, cabecalho):
    p = raiz / ".claude" / "skills" / pasta
    p.mkdir(parents=True)
    (p / "SKILL.md").write_text(f"---\n{cabecalho}---\n# {pasta}\n", encoding="utf-8")
    return p


def test_so_a_skill_valida_devolve_lista_vazia(tmp_path):
    valida = _skill(tmp_path, "boa-skill", "name: boa-skill\ndescription: Gera relatórios de teste.\n")
    sem_name = _skill(tmp_path, "sem-name", "description: Gera relatórios.\n")
    sem_desc = _skill(tmp_path, "sem-desc", "name: sem-desc\n")
    maiuscula = _skill(tmp_path, "maiuscula", "name: Boa-Skill\ndescription: Gera relatórios.\n")
    assert skills.validar_skill(valida) == []
    assert any("name" in e for e in skills.validar_skill(sem_name))
    assert any("description" in e for e in skills.validar_skill(sem_desc))
    assert any("name" in e for e in skills.validar_skill(maiuscula))


def test_pasta_sem_skill_md_frontmatter_ausente_e_descricao_longa_falham(tmp_path):
    vazia = tmp_path / "vazia"
    vazia.mkdir()
    assert any("SKILL.md" in e for e in skills.validar_skill(vazia))
    sem_yaml = tmp_path / "sem-yaml"
    sem_yaml.mkdir()
    (sem_yaml / "SKILL.md").write_text("# só texto\n", encoding="utf-8")
    assert skills.validar_skill(sem_yaml)
    longa = _skill(tmp_path, "longa", f"name: longa\ndescription: {'x' * (skills.MAX_DESCRICAO + 1)}\n")
    assert any("description" in e for e in skills.validar_skill(longa))
    dobrada = _skill(tmp_path, "dobrada", "name: dobrada\ndescription: >\n  Gera testes\n  em pytest.\n")
    assert skills.validar_skill(dobrada) == []


def test_skill_invalida_nao_conta_como_instalada(tmp_path):
    _skill(tmp_path, "boa", "name: boa\ndescription: Gera relatórios.\n")
    _skill(tmp_path, "ruim", "name: Ruim\ndescription: Gera relatórios.\n")
    assert [s["nome"] for s in skills.instaladas(tmp_path)] == ["boa"]


def _portao(raiz, nomes):
    arquivos = [{"filename": n, "additions": 3, "deletions": 0} for n in [*nomes, "tests/test_a.py"]]
    return {r.portao: r for r in portoes_natos_pr(arquivos, {}, wt=raiz)}["skill válida"]


def test_portao_do_pr_barra_skill_instalada_ou_criada_com_frontmatter_invalido(tmp_path):
    _skill(tmp_path, "ruim", "name: Ruim\ndescription: Gera relatórios.\n")
    _skill(tmp_path, "boa", "name: boa\ndescription: Gera relatórios.\n")
    (tmp_path / ".claude" / "skills" / "em-partes" / "scripts").mkdir(parents=True)    # instalação em partes: SKILL.md vem por último
    r = _portao(tmp_path, [".claude/skills/ruim/SKILL.md", ".claude/skills/boa/SKILL.md"])
    assert not r.ok and "ruim" in r.motivo and "boa" not in r.motivo
    assert _portao(tmp_path, [".claude/skills/boa/SKILL.md", ".claude/skills/em-partes/scripts/a.py", ".claude/skills/ORIGEM.md"]).ok
    assert _portao(tmp_path, ["circulo/a.py"]).ok


class AgenteDeSkill:
    """Instala (ou cria) uma skill com `name` em maiúscula, a cada rodada."""

    def __init__(self):
        self.tasks = []

    def run(self, task, workdir):
        self.tasks.append(task)
        if not (Path(workdir) / ".claude" / "skills" / "ruim").exists():
            _skill(Path(workdir), "ruim", "name: Ruim\ndescription: Gera relatórios.\n")
        (Path(workdir) / "test_skill.py").write_text("def test_ok():\n    assert True\n")
        return {"ok": True, "tokens": 10, "log": "ok", "resposta": "Não verificado / pulado: nada: agente de teste."}


def test_developer_do_loop_nao_abre_pr_de_skill_com_frontmatter_invalido(circle, repo, tmp_path):  # noqa: F811
    erro_recorrente(circle)
    dev, gh = dev_de(circle, repo, tmp_path, AgenteDeSkill())
    r = dev.run_once()
    assert gh.prs == [] and r.status != "proposto"
    assert "skill válida" in r.detalhe and "Ruim" in r.detalhe


def test_skills_do_repositorio_passam_no_portao():
    nomes = [str(p.relative_to(RAIZ)) for p in (RAIZ / skills.PASTA).glob("*/SKILL.md")]
    assert skills.erros_no_diff(RAIZ, nomes) == []
