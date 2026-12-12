"""Latência pedido→merge (pergunta do conselho #695): a etapa dominante de cada um dos 5 PRs mais lentos da semana,
derivada só das decisões do gate (tabela merges), sem gravar nada novo."""
import statistics
import time

import pytest

from circulo import latencia, norte
from circulo.cli import main as cli
from circulo.state import Store

# a sequência do PR 287 no gate_recente: 4 'checks em andamento', 1 'atrás da main' e o merge
PR_287 = [(0, 0, "checks em andamento: test, lint"),
          (420, 0, "checks em andamento: test"),
          (900, 0, "branch 2 commit(s) atrás da main: atualizada, o CI roda de novo"),
          (960, 0, "checks em andamento: test, lint"),
          (1500, 0, "checks em andamento: test"),
          (1800, 1, "todos os gates passaram")]


def _gate(s, pr, decisoes, t0):
    for dt, merged, motivo in decisoes:
        s.x("INSERT INTO merges(pr,sha,merged,reason,details,created_at) VALUES(?,?,?,?,?,?)",
            (pr, "a", merged, motivo, "{}", t0 + dt))


def test_pr_287_sai_com_ci_como_etapa_dominante(tmp_path):
    s = Store(str(tmp_path / "circulo.db"))
    agora = time.time()
    _gate(s, 287, PR_287, agora - 3600)
    [pr] = latencia.mais_lentos(s, agora=agora)
    assert pr["pr"] == 287 and pr["decisoes"] == 6 and pr["total_s"] == 1800
    assert pr["etapa"] == "ci" and pr["pct"] == 97          # 1740 s esperando o CI, 60 s no rebase
    assert pr["por_etapa"] == {"ci": 1740.0, "rebase": 60.0}


def test_so_os_5_mais_lentos_mergeados_na_semana_e_todos_com_etapa(tmp_path):
    s = Store(str(tmp_path / "circulo.db"))
    agora = time.time()
    for n in range(7):                                       # PR 100+n leva (n+1) h, quase todo atrás da main
        _gate(s, 100 + n, [(0, 0, "branch 1 commit(s) atrás da main: atualizada, o CI roda de novo"),
                           ((n + 1) * 3600 - 60, 0, "checks em andamento: test"),
                           ((n + 1) * 3600, 1, "todos os gates passaram")], agora - 86400)
    _gate(s, 50, [(0, 0, "checks em andamento: test"), (24 * 3600, 1, "todos os gates passaram")], agora - 9 * 86400)
    _gate(s, 60, [(0, 0, "checks em andamento: test")], agora - 600)               # aberto: não mergeou
    lentos = latencia.mais_lentos(s, agora=agora)
    assert [p["pr"] for p in lentos] == [106, 105, 104, 103, 102]
    assert all(p["etapa"] == "rebase" and p["pct"] >= 97 for p in lentos)


def test_console_mostra_a_etapa_dominante(tmp_path, capsys):
    s = Store(str(tmp_path / "circulo.db"))
    _gate(s, 287, PR_287, time.time() - 3600)
    cli(["--data", str(tmp_path), "latencia"])
    saida = capsys.readouterr().out
    assert "PR #287" in saida and "CI 97%" in saida


def _pedido_ate_merge(s, n, criado, missao, aberto, mergeado):
    iid = s.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
              (f"item {n}", "d", "loop", "feito", "", 10, criado, mergeado))
    if missao is not None:
        s.x("INSERT INTO elos(de,para,relacao,em) VALUES(?,?,?,?)", (f"item:{iid}", f"giro:r{n}", "developer", missao))
    s.x("INSERT INTO prs(number,titulo,branch,status,item_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
        (n, "t", "b", "mergeado", iid, aberto, mergeado))


def test_lead_time_decomposto_em_fila_developer_e_ci_gate_soma_o_total(tmp_path, capsys):
    """Pergunta do conselho #1267: em que etapa o lead time (pedido → merge) some. 3 PRs sintéticos; a soma das etapas
    de cada um fecha o total, e a mediana dessas somas é o lead_time_h que norte.medir mostra."""
    s = Store(str(tmp_path / "circulo.db"))
    agora = time.time()
    h = 3600
    t0 = agora - 5 * 86400
    _pedido_ate_merge(s, 1, t0, t0 + 100 * h, t0 + 102 * h, t0 + 110 * h)     # fila 100, dev 2, ci/gate 8
    _pedido_ate_merge(s, 2, t0, t0 + 50 * h, t0 + 51 * h, t0 + 60 * h)        # fila 50, dev 1, ci/gate 9
    _pedido_ate_merge(s, 3, t0, None, t0 + 30 * h, t0 + 33 * h)               # sem sessão registrada: dev 0, fila 30, ci/gate 3
    _pedido_ate_merge(s, 9, agora - 20 * 86400, None, agora - 19 * 86400, agora - 8 * 86400)   # fora dos 7 dias
    d = latencia.etapas_lead_time(s, agora=agora)
    assert sorted(p["pr"] for p in d["prs"]) == [1, 2, 3]
    for p in d["prs"]:
        assert p["fila_h"] + p["developer_h"] + p["ci_gate_h"] == pytest.approx(p["total_h"])
    somas = [p["fila_h"] + p["developer_h"] + p["ci_gate_h"] for p in d["prs"]]
    assert statistics.median_high(somas) == pytest.approx(norte.medir(s, agora)["lead_time_h"]["valor"], rel=0.01)
    assert d["mediana_h"] == {"fila": 50.0, "developer": 1.0, "ci_gate": 8.0}
    assert d["dominante"] == "fila" and d["sem_sessao"] == 1
    cli(["--data", str(tmp_path), "latencia"])
    saida = capsys.readouterr().out
    assert "fila 50 h ◀ dominante" in saida and "developer 1 h" in saida and "CI/gate 8 h" in saida
    assert "1 PR sem sessão do Developer no rastro: a espera dele conta como fila" in saida


def test_console_mostra_as_etapas_de_68_prs_em_ate_10_s_dentro_de_1_por_cento_do_norte(tmp_path, capsys):
    """Critério do item da pergunta #1267: 68 PRs de 7 dias, mediana por etapa no console em até 10 s, e a soma das
    etapas de cada PR dentro de 1% do lead time; a mediana das somas é o lead_time_h do Norte."""
    s = Store(str(tmp_path / "circulo.db"))
    agora = time.time()
    for n in range(1, 69):
        t0 = agora - 6 * 86400 + n * 600
        _pedido_ate_merge(s, n, t0, t0 + n * 3600, t0 + n * 3600 + 1800, t0 + n * 3600 + 5400)
    inicio = time.perf_counter()
    cli(["--data", str(tmp_path), "latencia"])
    assert time.perf_counter() - inicio <= 10
    assert "de 68 PRs, mediana por etapa: fila " in capsys.readouterr().out
    d = latencia.etapas_lead_time(s, agora=agora)
    for p in d["prs"]:
        assert p["fila_h"] + p["developer_h"] + p["ci_gate_h"] == pytest.approx(p["total_h"], rel=0.01)
    somas = [p["fila_h"] + p["developer_h"] + p["ci_gate_h"] for p in d["prs"]]
    assert statistics.median_high(somas) == pytest.approx(norte.medir(s, agora)["lead_time_h"]["valor"], rel=0.01)
