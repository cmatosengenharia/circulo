"""Guard estrutural das skills (técnica do tests/_meta de K-Dense-AI/scientific-agent-skills, reimplementada a partir
da descrição): `skills.estrutura` varre cada pasta de `.claude/skills` sem importar nada — frontmatter com lista
fechada de campos, `name` igual à pasta, links locais que resolvem, scripts que passam no `ast.parse` e sem
eval/exec/os.system — e a suíte falha com a lista agregada de violações."""

from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent


def _skill(raiz, pasta, cabecalho, corpo="# x\n"):
    p = raiz / pasta
    p.mkdir(parents=True)
    (p / "SKILL.md").write_text(f"---\n{cabecalho}---\n{corpo}", encoding="utf-8")
    return p


def test_fixture_com_os_system_link_quebrado_e_name_trocado_acusa_as_tres(tmp_path):
    p = _skill(tmp_path, "minha-skill", "name: outra-skill\ndescription: Faz relatórios.\n",
               "Veja [guia](references/guia.md), [site](https://x.org) e [topo](#uso).\n")
    (p / "scripts").mkdir()
    (p / "scripts" / "roda.py").write_text("import os\nos.system('ls')\n", encoding="utf-8")
    erros = skills.estrutura(p)
    assert len(erros) == 3, erros
    assert any("name" in e and "minha-skill" in e for e in erros)
    assert any("references/guia.md" in e for e in erros)
    assert any("os.system" in e and "roda.py" in e for e in erros)


def test_campo_fora_da_lista_script_invalido_eval_e_skill_longa(tmp_path):
    p = _skill(tmp_path, "boa", "name: boa\ndescription: Faz.\nlicense: MIT\nmetadata:\n  version: '1'\nversion: 2\n",
               "linha\n" * 500)
    (p / "a.py").write_text("eval('1')\nexec('x=1')\n", encoding="utf-8")
    (p / "b.py").write_text("def (:\n", encoding="utf-8")
    erros = skills.estrutura(p)
    assert any("version" in e and "campo" in e for e in erros)
    assert not any("metadata" in e or "license" in e for e in erros)
    assert any("eval" in e for e in erros) and any("exec" in e for e in erros)
    assert any("b.py" in e for e in erros)
    assert any("SKILL.md com" in e for e in erros)
    assert len(erros) == 5, erros


def test_reaproveita_o_validador_do_frontmatter(tmp_path):
    p = _skill(tmp_path, "sem-desc", "name: sem-desc\n")
    assert skills.estrutura(p) == skills.validar_skill(p)


def test_link_para_arquivo_que_o_origem_declara_na_origem_nao_e_violacao(tmp_path):
    """Cópia parcial (portão de tamanho): o ORIGEM.md da skill, ou a linha dela no ORIGEM.md geral, diz o que ficou
    na origem; só o link quebrado que ninguém declarou é violação."""
    p = _skill(tmp_path, "parcial", "name: parcial\ndescription: Faz.\n",
               "[a](./references/a.md) [b]({baseDir}/guia/b.md) [c](c.md) [d](nao-declarado.md)\n")
    (p / "ORIGEM.md").write_text("Ficam na origem: as references/ citadas e `guia/b.md`.\n", encoding="utf-8")
    (tmp_path / "ORIGEM.md").write_text("| parcial (só SKILL.md; `c.md` fica lá) | url |\n| outra | `d.md` |\n",
                                         encoding="utf-8")
    assert skills.estrutura(p) == ["SKILL.md: link local quebrado nao-declarado.md"]


def test_skills_reais_passam_sem_violacoes():
    pasta = RAIZ / skills.PASTA
    achadas = [f"{p.name}: {e}" for p in sorted(pasta.iterdir()) if (p / "SKILL.md").exists() for e in skills.estrutura(p)]
    assert achadas == [], "violações estruturais nas skills:\n" + "\n".join(achadas)
