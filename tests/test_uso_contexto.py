"""Indicador de uso de contexto (LibreChat): janela usada, tokens e custo por agente e por PR na Equipe ao vivo."""
import json
import time
import urllib.request

import pytest

from circulo import uso_contexto
from circulo.llm import LLMResult
from circulo.registro import registrar

from test_painel import painel  # noqa: F401 — fixture do servidor do painel

TITULO = "Indicador de contexto"
MODELO = "claude-sonnet-5-5"


def _pr_com_tres_chamadas(s):
    agora = time.time()
    i = s.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,estudo,created_at,updated_at) VALUES(?,?,'loop','feito','PR #31',900,'ok',?,?)",
            (TITULO, "d", agora - 100, agora))
    s.x("INSERT INTO prs(number,project_id,titulo,branch,status,item_id,arquivos,created_at,updated_at) VALUES(31,1,'t','b','mergeado',?,'[]',?,?)", (i, agora - 50, agora))
    for entrada, saida in ((100_000, 2_000), (120_000, 3_000), (180_000, 5_000)):
        registrar(s, tick=1, project_id=None, papel="planejador", modelo=MODELO, entrada=TITULO,
                  uso=LLMResult("", 0, MODELO, entrada=entrada, saida=saida))


def test_endpoint_soma_tokens_e_custo_do_pr_e_da_a_cor_da_barra(circle, painel):  # noqa: F811
    _pr_com_tres_chamadas(circle.store)
    with urllib.request.urlopen(painel + "/api/equipe", timeout=5) as r:
        d = json.loads(r.read())
    custo = (400_000 * uso_contexto.PRECOS["sonnet"][0] + 10_000 * uso_contexto.PRECOS["sonnet"][1]) / 1e6
    assert d["custo_prs"] == {"prs": [{"pr": 31, "tokens_entrada": 400_000, "tokens_saida": 10_000, "custo_usd": round(custo, 4)}],
                              "custo_por_pr": round(custo, 4)}
    ctx = next(m for m in d["membros"] if m["id"] == "planejar_roteiro")["contexto"]
    assert (ctx["usado"], ctx["orcamento"], ctx["pct"], ctx["cor"]) == (180_000, uso_contexto.JANELA, 90, "vermelho")   # a janela é a da última chamada
    assert (ctx["tokens_entrada"], ctx["tokens_saida"], ctx["custo_usd"]) == (400_000, 10_000, round(custo, 4))
    assert next(m for m in d["membros"] if m["id"] == "vigia")["contexto"] is None   # sem chamada, sem barra inventada


def test_console_semana_do_norte_mostra_o_custo_por_pr_mergeado(circle, painel):  # noqa: F811
    _pr_com_tres_chamadas(circle.store)
    with urllib.request.urlopen(painel + "/api/norte", timeout=5) as r:
        console = next(x for x in json.loads(r.read())["resultados"] if x["chave"] == "console_semana")
    custo = (400_000 * uso_contexto.PRECOS["sonnet"][0] + 10_000 * uso_contexto.PRECOS["sonnet"][1]) / 1e6
    assert console["custo_por_pr"] == round(custo, 4)                              # a métrica carrega o custo por PR mergeado em 7 dias
    from pathlib import Path
    assert "r.custo_por_pr" in (Path(uso_contexto.__file__).parent / "painel.html").read_text(encoding="utf-8")   # e o cartão do Norte o escreve


@pytest.mark.parametrize("usado,cor", [(100_000, "verde"), (100_001, "amarelo"), (170_000, "amarelo"), (170_001, "vermelho")])
def test_barra_amarela_acima_de_50_e_vermelha_acima_de_85(usado, cor):
    assert uso_contexto.cor(usado, 200_000) == cor


def test_registro_guarda_o_orcamento_e_a_tabela_de_precos_e_configuravel(circle):
    s = circle.store
    _pr_com_tres_chamadas(s)
    assert {r["orcamento_contexto"] for r in s.q("SELECT orcamento_contexto FROM llm_calls")} == {uso_contexto.JANELA}
    s.set("precos_tokens", {"sonnet": [10.0, 100.0]})
    assert uso_contexto.uso_contexto(s, "planejador")["custo_usd"] == 5.0          # 0,4 M × 10 + 0,01 M × 100
    assert uso_contexto.uso_contexto(s, "validador") is None


def test_tela_desenha_a_barra_com_texto_alem_da_cor():
    from pathlib import Path
    html = (Path(uso_contexto.__file__).parent / "equipe.html").read_text(encoding="utf-8")
    assert "ctx-bar" in html and "custo_prs" in html
    assert '[data-cor=amarelo]' in html and '[data-cor=vermelho]' in html
    assert "% da janela" in html                                                   # DESIGN.md: cor nunca é a única pista
