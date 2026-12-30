"""Orçamento de layout do diagrama: acima do teto de nós ou de setas, o grafo vira visão geral + detalhe."""
import html
import re

import pytest

from circulo import orcamento_diagrama, telemetria


def _cadeia(n):
    nos = [f"n{i:02d}" for i in range(n)]
    return nos, list(zip(nos, nos[1:], strict=False))


def _setas_dentro(parte, arestas):
    return sum(a in parte and b in parte for a, b in set(arestas))


@pytest.mark.parametrize("tipo,n,veredito", [
    ("fluxo", 7, "ok"), ("fluxo", 9, "ok"), ("fluxo", 10, "dividir"), ("fluxo", 12, "dividir"),
    ("raias", 5, "ok"), ("raias", 6, "dividir"),
    ("entidades", 8, "ok"), ("entidades", 9, "dividir"),
])
def test_tabela_de_limites_por_tipo(tipo, n, veredito):
    nos, arestas = _cadeia(n)
    r = orcamento_diagrama.orcar(nos, arestas, tipo)
    assert r["veredito"] == veredito
    assert sorted(x for p in r["partes"] for x in p) == nos            # nenhum nó some nem se repete
    assert all(len(p) <= orcamento_diagrama.LIMITES[tipo]["nos"] for p in r["partes"])
    assert len(r["partes"]) == (1 if veredito == "ok" else 2)


def test_grafo_de_12_nos_divide_em_duas_partes_de_ate_9_e_o_de_7_fica_inteiro():
    nos, arestas = _cadeia(12)
    r = orcamento_diagrama.orcar(nos, arestas)
    assert r["veredito"] == "dividir" and len(r["partes"]) == 2 and all(len(p) <= 9 for p in r["partes"])
    assert orcamento_diagrama.orcar(*_cadeia(7)) == {"veredito": "ok", "partes": [_cadeia(7)[0]]}


def test_visao_geral_fica_com_os_nos_de_maior_grau():
    nos = [f"n{i:02d}" for i in range(12)]
    arestas = [("n11", n) for n in nos[:11]]                           # n11 é o centro: grau 11, o resto grau 1
    geral = orcamento_diagrama.orcar(nos, arestas)["partes"][0]
    assert geral[0] == "n11" and len(geral) == 9


def test_setas_demais_tambem_dividem_mesmo_com_poucos_nos():
    nos = [f"n{i}" for i in range(7)]
    arestas = [(a, b) for a in nos for b in nos if a < b]              # 7 nós, 21 setas
    r = orcamento_diagrama.orcar(nos, arestas)
    assert r["veredito"] == "dividir" and sorted(x for p in r["partes"] for x in p) == nos
    assert all(_setas_dentro(p, arestas) <= 12 for p in r["partes"])


def _span(trace, nome, t):
    return {"trace_id": trace, "span_id": f"{t:04d}", "name": nome, "start_time_unix_nano": t, "end_time_unix_nano": t + 1,
            "status": {"code": "OK", "message": ""},
            "attributes": {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": nome, "circulo.tick": 1, "circulo.run_id": "r1"}}


def _diagramas(pag):
    return [html.unescape(d) for d in re.findall(r'<pre class="mermaid">(.*?)</pre>', pag, re.S)]


def _conta(m):
    return len(re.findall(r'^\s+a_\w+\[', m, re.M)), len(re.findall(r"--?>\|", m))


def test_painel_nao_desenha_diagrama_acima_do_teto():
    spans = [_span("t1", f"agente{i:02d}", i) for i in range(12)]      # um giro com 12 agentes em sequência
    ds = _diagramas(telemetria.pagina(spans))
    assert len(ds) == 2 and "Visão geral" in telemetria.pagina(spans)
    assert sum(_conta(d)[0] for d in ds) == 12
    for d in ds:
        nos, setas = _conta(d)
        assert 0 < nos <= 9 and setas <= 12


def test_painel_com_grafo_pequeno_continua_com_um_diagrama_so():
    pag = telemetria.pagina([_span("t1", f"agente{i}", i) for i in range(7)])
    ds = _diagramas(pag)
    assert len(ds) == 1 and _conta(ds[0]) == (7, 6) and "Visão geral" not in pag


def _giros(pares):
    return [_span(f"t{k:03d}", nome, 10 * k + j) for k, par in enumerate(pares) for j, nome in enumerate(par)]


_ETAPAS = ["analisar_padroes", "atualizar_corpo", "checar_licoes", "conectar_missoes", "developer", "documentar", "evoluir_harness",
           "evoluir_projeto", "indagar", "jardinagem", "pesquisar_mercado", "planejar_roteiro", "propor_feature", "resumo",
           "revisar_baixa_confianca", "revisar_prs", "rodar_regressao"]
PIOR_PEDIDO_REAL = [("orquestrador", "idle"), ("meta_learner", "shadow"), ("shadow", "licoes"), ("licoes", "saude"),
                    *(("idle", x) for x in _ETAPAS), *((x, "meta_learner") for x in _ETAPAS)]


def test_pior_pedido_real_dos_ultimos_7_dias_nao_gera_diagrama_acima_do_teto():
    """O grafo dos agentes dos 317 giros reais de 23 a 30/12/2026: 23 nós e 38 setas, antes num desenho só."""
    spans = _giros(PIOR_PEDIDO_REAL)
    g = telemetria.grafo(spans)
    assert (len(g["nos"]), len(g["arestas"])) == (23, 38)
    ds = _diagramas(telemetria.pagina(spans))
    assert len(ds) > 1 and sum(_conta(d)[0] for d in ds) == 23
    assert all(_conta(d)[0] <= 9 and _conta(d)[1] <= 12 for d in ds)
    assert {"a_idle", "a_meta_learner"} <= set(re.findall(r"a_\w+", ds[0]))     # os dois centros ficam na visão geral


def test_seta_de_retry_conta_no_teto_junto_com_a_seta_do_agente_para_ele_mesmo():
    ida = [("a", "b"), ("b", "c"), ("c", "d")]
    spans = _giros([(n, n) for n in "abcd"] + ida + [(y, x) for x, y in ida])   # 4 nós: 6 setas + 4 laços + 4 retries = 14
    ds = _diagramas(telemetria.pagina(spans))
    assert sum(_conta(d)[0] for d in ds) == 4 and all(_conta(d)[1] <= 12 for d in ds)
