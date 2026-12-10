"""Carregamento mínimo de contexto por etapa (hallmark): o Developer lê só o índice das skills e os arquivos da etapa."""

import json
import sqlite3

from circulo import contexto_por_etapa as cpe


def _skill(raiz, nome, desc, corpo=""):
    p = raiz / ".claude" / "skills" / nome
    p.mkdir(parents=True)
    (p / "SKILL.md").write_text(f"---\nname: {nome}\ndescription: {desc}\n---\n# {nome}\n{corpo}", encoding="utf-8")


def test_mapa_tem_planejar_editar_e_validar():
    assert set(cpe.ETAPAS) == {"planejar", "editar", "validar"}


def test_mapa_da_etapa_nunca_devolve_arquivo_acima_do_teto(tmp_path, caplog):
    for etapa, nomes in cpe.ETAPAS.items():
        for i, nome in enumerate(nomes):
            _skill(tmp_path / etapa, nome, "x", "a" * (cpe.TETO_BYTES * 2 if i == 0 else 10))
        arquivos, avisos = cpe.carregar(tmp_path / etapa, etapa)
        assert all(len(texto.encode()) <= cpe.TETO_BYTES for _, texto in arquivos)
        assert nomes[0] not in " ".join(c for c, _ in arquivos) and nomes[0] in avisos[0] and "teto" in avisos[0]
    assert "teto" in caplog.text


def test_indice_tem_uma_linha_curta_por_skill_e_vai_para_o_indice_json(tmp_path):
    _skill(tmp_path, "tdd", "Use when implementing any feature. Write the test first, then the code.")
    _skill(tmp_path, "plans", "Planos em passos")
    esperado = [{"nome": "plans", "resumo": "Planos em passos"}, {"nome": "tdd", "resumo": "Use when implementing any feature."}]
    assert cpe.indice(tmp_path) == esperado
    cpe.texto(tmp_path, "planejar")
    assert json.loads((tmp_path / ".claude" / "skills" / "indice.json").read_text(encoding="utf-8")) == esperado


def test_texto_da_etapa_traz_o_indice_so_no_planejar_e_so_os_arquivos_dela(tmp_path):
    for nomes in cpe.ETAPAS.values():
        for nome in nomes:
            _skill(tmp_path, nome, f"skill {nome}.", f"corpo-{nome}")
    textos = {e: cpe.texto(tmp_path, e) for e in cpe.ETAPAS}
    assert "Índice das skills" in textos["planejar"]
    assert "Índice das skills" not in textos["editar"] + textos["validar"]
    for etapa, texto in textos.items():
        for outra, nomes in cpe.ETAPAS.items():
            assert all((f"corpo-{n}" in texto) == (outra == etapa) for n in nomes)


def test_com_20_skills_o_contexto_inicial_e_so_o_indice_e_o_corpo_vem_sob_demanda(tmp_path, caplog):
    caplog.set_level("INFO")
    for i in range(20):
        _skill(tmp_path, f"skill-{i:02d}", f"Faz a coisa {i}. Detalhe longo que não entra.", f"corpo-{i:02d} " + "passo do método. " * 150)
    inicial = cpe.texto(tmp_path, "planejar")
    assert "- skill-07: Faz a coisa 7." in inicial and "corpo-" not in inicial
    e = cpe.economia(tmp_path)
    assert e["skills"] == 20 and e["tokens_indice"] <= 0.2 * e["tokens_corpos"]
    assert f"economizou {e['tokens_corpos'] - e['tokens_indice']} tokens" in caplog.text
    corpo = cpe.carregar_skill(tmp_path, "skill-07")
    assert corpo.startswith("# skill-07\ncorpo-07 ") and "name:" not in corpo
    assert cpe.carregar_skill(tmp_path, "nao-existe") == ""


def test_correcao_do_developer_leva_o_contexto_de_validar_e_nao_o_de_planejar(circle, repo):  # noqa: F811
    from circulo.reparo import DeveloperComReparo
    (repo / "circulo").mkdir()
    (repo / "circulo" / "vigia.py").write_text("def a():\n    pass\n")
    for etapa, nomes in cpe.ETAPAS.items():
        _skill(repo, nomes[0], f"skill {etapa}.", f"corpo-{etapa}")
    iid = circle.store.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
                         "VALUES('mudar circulo/vigia.py','d','loop','pendente','',1,0,0)")
    dev = DeveloperComReparo(circle.ctx, repo, None, None, lint_cmd=[], fix_cmds=[])
    primeira = dev._licoes_txt(iid)
    assert all(t in primeira for t in ("Mapa do código", "Índice das skills", "corpo-planejar", "corpo-editar"))
    assert "corpo-validar" not in primeira
    dev._rodada = 1
    correcao = dev._licoes_txt(iid)
    assert "Mapa do código" in correcao and "corpo-validar" in correcao
    assert not any(t in correcao for t in ("Índice das skills", "corpo-planejar", "corpo-editar"))


def test_medir_compara_as_10_ultimas_execucoes_antes_com_as_de_depois():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE prs(titulo TEXT, status TEXT, consertos INTEGER, created_at REAL)")
    conn.execute("CREATE TABLE llm_calls(papel TEXT, entrada TEXT, tokens INTEGER)")
    for i in range(12):                                                  # 12 antes do corte: só as 10 últimas contam
        conn.execute("INSERT INTO prs VALUES(?,?,?,?)", (f"a{i}", "mergeado", 0, i))
        conn.execute("INSERT INTO llm_calls VALUES('developer',?,?)", (f"a{i}", 999_999 if i < 2 else 1000))
    for i in range(3):
        conn.execute("INSERT INTO prs VALUES(?,?,?,?)", (f"d{i}", "mergeado", 0, 100 + i))
        conn.execute("INSERT INTO llm_calls VALUES('developer',?,?)", (f"d{i}", 700))
    m = cpe.medir(conn, desde=100)
    assert m["base"]["tokens_por_pr"] == 1000 and m["depois"]["tokens_por_pr"] == 700 and m["ok"] is True
    conn.execute("UPDATE prs SET consertos=1 WHERE titulo='d0'")
    assert cpe.medir(conn, desde=100)["ok"] is False                     # tokens caem, mas merge_sem_conserto caiu


from test_self_dev import repo  # noqa: E402,F401,F811 — fixture do repositório
