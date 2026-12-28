"""Prompt do Developer por seções condicionais: cada tarefa recebe só as seções que valem para ela, e o orçamento
corta as menos prioritárias primeiro."""

import pytest

from circulo import contexto_por_etapa as cpe
from circulo.developer import Secao, montar_prompt, so_docs


def _toca(prefixo):
    return lambda ctx: any(a.startswith(prefixo) for a in ctx["arquivos"])


SECOES = [
    Secao("migracao", _toca("migrations/"), "MIGRACAO " * 10, 2),
    Secao("nucleo", lambda ctx: True, "NUCLEO " * 10, 0),
    Secao("testes", lambda ctx: not so_docs(ctx), "TESTES " * 10, 1),
    Secao("docs", so_docs, "DOCS " * 10, 3),
    Secao("vazia", lambda ctx: True, "", 4),
]


@pytest.mark.parametrize("arquivos,esperadas", [
    (["docs/guia.md", "README.md"], ["nucleo", "docs"]),
    (["circulo/state.py", "migrations/0003.sql"], ["nucleo", "testes", "migracao"]),
    (["tests/test_state.py"], ["nucleo", "testes"]),
])
def test_cada_contexto_recebe_exatamente_as_secoes_que_valem_para_ele(arquivos, esperadas):
    texto, incluidas, omitidas = montar_prompt(SECOES, {"arquivos": arquivos})
    assert incluidas == esperadas
    assert texto == "".join(s.texto for nome in esperadas for s in SECOES if s.nome == nome)
    assert sorted(incluidas + [nome for nome, _ in omitidas]) == sorted(s.nome for s in SECOES)
    assert dict(omitidas)["vazia"] == "vazia"
    assert all(motivo == "condição" for nome, motivo in omitidas if nome != "vazia")


def test_orcamento_reduzido_corta_primeiro_as_de_menor_prioridade():
    ctx = {"arquivos": ["circulo/state.py", "migrations/0003.sql"]}
    custo = {s.nome: len(s.texto) // 4 for s in SECOES}
    texto, incluidas, omitidas = montar_prompt(SECOES, ctx, orcamento=custo["nucleo"] + custo["testes"])
    assert incluidas == ["nucleo", "testes"] and "MIGRACAO" not in texto
    assert ("migracao", "orçamento") in omitidas
    _, incluidas, omitidas = montar_prompt(SECOES, ctx, orcamento=custo["nucleo"] + custo["testes"] - 1)
    assert incluidas == ["nucleo"]
    assert [nome for nome, motivo in omitidas if motivo == "orçamento"] == ["testes", "migracao"]


def test_a_secao_mais_prioritaria_entra_mesmo_acima_do_orcamento_e_a_menor_nao_fura_a_fila():
    secoes = [Secao("nucleo", lambda ctx: True, "N" * 400, 0), Secao("grande", lambda ctx: True, "G" * 400, 1),
              Secao("pequena", lambda ctx: True, "p" * 4, 2)]
    _, incluidas, omitidas = montar_prompt(secoes, {}, orcamento=101)
    assert incluidas == ["nucleo"] and omitidas == [("grande", "orçamento"), ("pequena", "orçamento")]


def test_texto_da_secao_so_e_calculado_quando_a_condicao_aceita():
    chamadas = []
    secoes = [Secao("cara", lambda ctx: ctx["rodada"] > 0, lambda ctx: chamadas.append(ctx["rodada"]) or "CARA", 0)]
    assert montar_prompt(secoes, {"rodada": 0}) == ("", [], [("cara", "condição")]) and not chamadas
    assert montar_prompt(secoes, {"rodada": 1}) == ("CARA", ["cara"], []) and chamadas == [1]


def test_developer_de_tarefa_so_de_docs_nao_recebe_a_referencia_de_editar(circle, repo, caplog):  # noqa: F811
    from circulo.reparo import DeveloperComReparo
    from test_contexto_por_etapa import _skill
    caplog.set_level("INFO")
    (repo / "circulo").mkdir()
    (repo / "circulo" / "vigia.py").write_text("def a():\n    pass\n")
    for etapa, nomes in cpe.ETAPAS.items():
        _skill(repo, nomes[0], f"skill {etapa}.", f"corpo-{etapa}")
    sql = ("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
           "VALUES(?,'d','loop','pendente','',1,0,0)")
    dev = DeveloperComReparo(circle.ctx, repo, None, None, lint_cmd=[], fix_cmds=[])
    docs = dev._licoes_txt(circle.store.x(sql, ("atualizar docs/guia.md e README.md",)))
    assert "corpo-planejar" in docs and "corpo-editar" not in docs
    assert "omitidas: " in caplog.text and "etapa:editar (condição)" in caplog.text
    caplog.clear()
    codigo = dev._licoes_txt(circle.store.x(sql, ("mudar circulo/vigia.py e docs/guia.md",)))
    assert "corpo-planejar" in codigo and "corpo-editar" in codigo
    assert "etapa:editar (condição)" not in caplog.text


from test_self_dev import repo  # noqa: E402,F401,F811 — fixture do repositório
