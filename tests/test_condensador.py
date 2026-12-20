import json
import sqlite3

from circulo.condensador import (comparar, comprimir_historico, condensar, gravar, montar_historico,
                                 resumir_incremental, veredito)
from circulo.llm import LLMResult
from circulo.state import Store


def _eventos(n: int) -> list[dict]:
    evs = [{"id": i, "tipo": "passo", "texto": f"passo {i}"} for i in range(n)]
    evs[5].update(tipo="arquivo", arquivo="circulo/a.py")
    evs[9].update(tipo="erro", texto="AssertionError em test_a")
    evs[12].update(tipo="gate", texto="ruff: B905")
    evs[20].update(tipo="erro", texto="ImportError em b")
    evs[25].update(tipo="arquivo", arquivo="circulo/b.py")
    return evs


def test_cinquenta_eventos_cabem_em_vinte_com_os_primeiros_e_os_recentes_intactos():
    evs = _eventos(50)
    c = condensar(evs, max_size=20, keep_first=2)
    assert len(c.eventos) <= 20
    assert c.eventos[:2] == evs[:2]
    assert c.eventos[-10:] == evs[-10:]
    mantidos = {e["id"] for e in c.eventos if e["tipo"] != "condensacao"}
    assert set(c.esquecidos) == {e["id"] for e in evs} - mantidos
    assert c.esquecidos and 2 not in mantidos


def test_resumo_deterministico_guarda_ultimo_erro_arquivos_e_decisoes_do_gate():
    c = condensar(_eventos(50), max_size=20, keep_first=2)
    resumo = next(e for e in c.eventos if e["tipo"] == "condensacao")
    assert "ImportError em b" in resumo["texto"] and "AssertionError" not in resumo["texto"]
    assert "circulo/a.py" in resumo["texto"] and "circulo/b.py" in resumo["texto"]
    assert "ruff: B905" in resumo["texto"]
    assert resumo["esquecidos"] == c.esquecidos


def test_recondensar_nao_perde_o_que_o_resumo_anterior_guardava():
    c1 = condensar(_eventos(50), max_size=20, keep_first=2)
    mais = c1.eventos + [{"id": 100 + i, "tipo": "passo", "texto": "x"} for i in range(20)]
    c2 = condensar(mais, max_size=20, keep_first=2)
    resumo = next(e for e in c2.eventos if e["tipo"] == "condensacao")
    assert "circulo/a.py" in resumo["texto"] and "ImportError em b" in resumo["texto"]
    assert set(c1.esquecidos) <= set(resumo["esquecidos"])


def test_abaixo_do_limite_nada_muda_e_o_llm_e_opcional():
    evs = _eventos(50)[:15]
    c = condensar(evs, max_size=20, keep_first=2)
    assert c.eventos == evs and c.esquecidos == []
    c = condensar(_eventos(50), max_size=20, keep_first=2, resumir=lambda meio: f"LLM: {len(meio)} eventos")
    assert any(e["texto"] == "LLM: 31 eventos" for e in c.eventos)


def test_gravar_registra_a_condensacao_com_os_ids_esquecidos():
    conn = sqlite3.connect(":memory:")
    c = condensar(_eventos(50), max_size=20, keep_first=2)
    gravar(conn, 7, c, antes=50)
    item, esquecidos, antes, depois = conn.execute("SELECT item_id, esquecidos, antes, depois FROM condensacoes").fetchone()
    assert (item, antes, depois) == (7, 50, len(c.eventos))
    assert json.loads(esquecidos) == c.esquecidos


def _base_medida(com_conserto_condensado: int) -> sqlite3.Connection:
    """10 PRs mergeados por grupo; o Developer gasta 1000 tokens por PR sem condensação e 600 com."""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE prs (number INTEGER PRIMARY KEY, titulo TEXT, status TEXT, item_id INTEGER, "
                 "consertos INTEGER, created_at REAL)")
    conn.execute("CREATE TABLE llm_calls (papel TEXT, tokens INTEGER, entrada TEXT, created_at REAL)")
    c = condensar(_eventos(50), max_size=20, keep_first=2)
    for n in range(20):
        condensado = n >= 10
        conserto = int(condensado and n - 10 < com_conserto_condensado)
        conn.execute("INSERT INTO prs VALUES(?,?,?,?,?,?)", (n, f"item {n}", "mergeado", n, conserto, 100.0 + n))
        conn.execute("INSERT INTO llm_calls VALUES('developer',?,?,?)", (600 if condensado else 1000, f"item {n}", 100.0 + n))
        conn.execute("INSERT INTO llm_calls VALUES('planejador',5000,?,?)", (f"item {n}", 100.0 + n))
        if condensado:
            gravar(conn, n, c, antes=50, em=100.0 + n)
    return conn


def test_tokens_do_developer_por_pr_mergeado_com_e_sem_condensacao():
    m = comparar(_base_medida(com_conserto_condensado=2), desde=0, ate=1000)
    assert m["sem"] == {"prs": 10, "mergeados": 10, "tokens_por_pr": 1000, "merge_sem_conserto": 1.0}
    assert m["com"] == {"prs": 10, "mergeados": 10, "tokens_por_pr": 600, "merge_sem_conserto": 0.8}
    assert veredito(m)["ok"] is True


def test_economia_que_derruba_o_merge_sem_conserto_abaixo_de_0_7_nao_vale():
    v = veredito(comparar(_base_medida(com_conserto_condensado=4), desde=0, ate=1000))
    assert v["ok"] is False and "0.7" in v["motivo"]
    sem_dados = veredito(comparar(sqlite3.connect(":memory:"), desde=0, ate=1000))
    assert sem_dados["ok"] is None


class _Barato:
    def __init__(self, falha: bool = False):
        self.falha, self.modelos = falha, []

    def generate(self, *, system, prompt, model, max_tokens, web_search=0):
        self.modelos.append(model)
        if self.falha:
            raise RuntimeError("provedor fora do ar")
        return LLMResult(text="resumo: editou a.py, teste falhou e passou", tokens=10, model=model)


def _msgs(n: int) -> list[dict]:
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": f"mensagem {i} " + "x" * 400} for i in range(n)]


def _tokens(msgs: list[dict]) -> int:
    return sum(len(m["content"]) for m in msgs) // 4


def test_historico_acima_do_limiar_mantem_3_primeiras_e_3_ultimas_e_resume_o_meio_com_o_modelo_barato():
    msgs, llm, store = _msgs(40), _Barato(), Store()
    saida = comprimir_historico(msgs, limite=8000, llm=llm, store=store)
    assert saida[:3] == msgs[:3] and saida[-3:] == msgs[-3:] and len(saida) == 7
    assert "resumo: editou a.py" in saida[3]["content"]
    assert _tokens(saida) < _tokens(msgs)
    assert llm.modelos == ["claude-haiku-5-5"]
    assert store.get("compressao_historico") == {"original": msgs, "resumo": "resumo: editou a.py, teste falhou e passou"}


def test_resumo_falho_devolve_o_historico_intacto():
    msgs = _msgs(40)
    assert comprimir_historico(msgs, limite=8000, llm=_Barato(falha=True), store=Store()) == msgs


def test_abaixo_de_metade_da_janela_nao_resume():
    msgs, llm = _msgs(40), _Barato()
    assert comprimir_historico(msgs, limite=_tokens(msgs) * 2 + 4, llm=llm, store=Store()) == msgs
    assert llm.modelos == []


def test_resumo_incremental_cobre_so_turnos_novos_avanca_o_indice_e_corta_40_por_cento():
    turnos, estado, chamadas = _msgs(30), {}, []

    def resumidor(trecho):
        chamadas.append([t["content"] for t in trecho])
        return f"resumo de {len(trecho)}"

    p1 = resumir_incremental(turnos[:20], estado, limiar=1000, resumir=resumidor)
    assert len(chamadas) == 1 and estado["ultimo_indice_resumido"] > 3
    corte = estado["ultimo_indice_resumido"]
    p2 = resumir_incremental(turnos, estado, limiar=1000, resumir=resumidor)
    assert len(chamadas) == 2 and estado["ultimo_indice_resumido"] > corte
    assert chamadas[1] == [t["content"] for t in turnos[corte:estado["ultimo_indice_resumido"]]]
    assert estado["resumo"].count("resumo de") == 2
    assert p1[:3] == turnos[:3] and p2[:3] == turnos[:3]
    assert p2[-4:] == turnos[-4:] and estado["resumo"] in p2[3]["content"]
    assert _tokens(p2) <= _tokens(turnos) * 0.6
    assert resumir_incremental(turnos, estado, limiar=1000, resumir=resumidor) == p2 and len(chamadas) == 2


def _episodios(n: int) -> list[dict]:
    return [{"texto": f"completo-{i}-" + "x" * 200 + "-fim", "resumo": f"resumo-{i}-" + "y" * 40 + "-fim"} for i in range(n)]


def test_historico_em_janela_traz_os_4_ultimos_completos_e_os_antigos_resumidos_ate_o_orcamento():
    eps, orcamento = _episodios(10), 280
    saida = montar_historico(eps, orcamento_tokens=orcamento)
    assert saida.startswith("## Histórico das tentativas")
    assert all(e["texto"] in saida for e in eps[6:])
    assert not any(e["texto"] in saida for e in eps[:6])
    resumidos = [i for i in range(6) if eps[i]["resumo"] in saida]
    assert resumidos and resumidos == list(range(6 - len(resumidos), 6)) and len(resumidos) < 6
    assert not any(f"resumo-{i}-" in saida for i in range(6) if i not in resumidos)   # nenhum episódio pela metade
    assert len(saida) // 4 <= orcamento
    posicoes = [saida.index(eps[i]["resumo"]) for i in resumidos] + [saida.index(e["texto"]) for e in eps[6:]]
    assert posicoes == sorted(posicoes)


def test_historico_em_janela_com_folga_traz_todos_e_sem_folga_so_os_recentes_inteiros():
    eps = _episodios(10)
    tudo = montar_historico(eps, orcamento_tokens=10_000)
    assert all(e["resumo"] in tudo for e in eps[:6]) and all(e["texto"] in tudo for e in eps[6:])
    curto = montar_historico(eps, orcamento_tokens=130)
    assert eps[9]["texto"] in curto and eps[8]["texto"] in curto and "completo-7-" not in curto and "resumo-" not in curto
    assert len(curto) // 4 <= 130
    assert montar_historico([], orcamento_tokens=100) == "" and montar_historico(eps, orcamento_tokens=5) == ""
