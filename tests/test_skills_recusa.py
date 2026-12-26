"""Validação de SKILL.md pela spec Agent Skills (agentskills.io/specification, lista VoltAgent/awesome-agent-skills,
reimplementada): `validar_skill` acusa nome fora do padrão ou diferente da pasta, descrição vazia ou longa e SKILL.md
acima do teto de linhas; a skill malformada não é gravada no repositório e o console conta as recusas."""

import subprocess
from pathlib import Path

import pytest
from test_reparo import dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import skills


def _skill(raiz, pasta, cabecalho, corpo="# uso\n"):
    p = raiz / ".claude" / "skills" / pasta
    p.mkdir(parents=True)
    (p / "SKILL.md").write_text(f"---\n{cabecalho}---\n{corpo}", encoding="utf-8")
    return p


@pytest.mark.parametrize("cabecalho,corpo,esperado", [
    ("name: Minha-skill\ndescription: Gera relatórios.\n", "# uso\n", "fora do padrão"),
    ("name: outra-skill\ndescription: Gera relatórios.\n", "# uso\n", "diferente da pasta"),
    ("name: minha-skill\ndescription:\n", "# uso\n", "sem description"),
    (f"name: minha-skill\ndescription: {'x' * (skills.MAX_DESCRICAO + 1)}\n", "# uso\n", "description com"),
    ("name: minha-skill\ndescription: Gera relatórios.\n", "linha\n" * (skills.MAX_LINHAS_SKILL + 1), "SKILL.md com"),
    ("name: minha-skill\ndescription: Gera relatórios.\n", "# uso\n", None),
], ids=["nome-maiuscula", "nome-diferente-da-pasta", "descricao-vazia", "descricao-longa", "corpo-longo", "valida"])
def test_validar_skill_devolve_a_violacao_esperada(tmp_path, cabecalho, corpo, esperado):
    erros = skills.validar_skill(_skill(tmp_path, "minha-skill", cabecalho, corpo))
    if esperado is None:
        assert erros == []
    else:
        assert len(erros) == 1 and esperado in erros[0], erros
    assert skills.erros_no_diff(tmp_path, [".claude/skills/minha-skill/SKILL.md"]) == [f"minha-skill: {e}" for e in erros]


def test_limites_sao_os_da_spec(tmp_path):
    assert (skills.MAX_NOME, skills.MAX_DESCRICAO, skills.MAX_LINHAS_SKILL) == (64, 1024, 500)
    nome = "a" * (skills.MAX_NOME + 1)
    erros = skills.validar_skill(_skill(tmp_path, nome, f"name: {nome}\ndescription: Gera relatórios.\n"))
    assert len(erros) == 1 and "name com 65 caracteres" in erros[0]
    no_teto = _skill(tmp_path, "no-teto", "name: no-teto\ndescription: Gera relatórios.\n", "linha\n" * (skills.MAX_LINHAS_SKILL - 5))
    assert skills.validar_skill(no_teto) == []


class AgenteDeSkillComNomeTrocado:
    """Cria uma skill cujo `name` não é o nome da pasta, a cada rodada."""

    def run(self, task, workdir):
        if not (Path(workdir) / ".claude" / "skills" / "minha-skill").exists():
            _skill(Path(workdir), "minha-skill", "name: outra-skill\ndescription: Gera relatórios.\n")
        (Path(workdir) / "test_skill.py").write_text("def test_ok():\n    assert True\n")
        return {"ok": True, "tokens": 10, "log": "ok", "resposta": "Não verificado / pulado: nada: agente de teste."}


def test_skill_malformada_nao_e_gravada_nem_vira_pr_e_a_recusa_e_contada_no_console(circle, repo, tmp_path):  # noqa: F811
    erro_recorrente(circle)
    assert skills.recusas(circle.store) == 0
    dev, gh = dev_de(circle, repo, tmp_path, AgenteDeSkillComNomeTrocado())
    r = dev.run_once()
    assert gh.prs == [] and r.status != "proposto"
    assert "skill válida" in r.detalhe and "diferente da pasta" in r.detalhe
    assert not (repo / ".claude" / "skills" / "minha-skill").exists()                 # não gravada no repositório
    gravada = subprocess.run(["git", "log", "--all", "--oneline", "--", ".claude/skills/minha-skill"], cwd=repo,
                             capture_output=True, text=True, check=True).stdout
    assert gravada == ""                                                              # nem em commit de nenhuma branch
    assert skills.recusas(circle.store) >= 1
