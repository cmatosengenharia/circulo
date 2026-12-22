"""Pedido de clone com fases fixas (técnica de ai-website-cloner-template): um checkpoint por fase, a fase N só roda
com a N-1 'ok', a fase em curso aparece na Equipe ao vivo e a falha vira razão em 'Por que parou'."""
from __future__ import annotations

import time

import pytest

from circulo import equipe, motivo, pedido_clone
from circulo.state import Store

URL = "https://exemplo.com"


def _checkpoints(store, pedido):
    return [(c["fase"], c["estado"]) for c in pedido_clone.checkpoints(store, pedido)]


def test_fase_2_falha_a_fase_3_nao_executa_e_o_painel_expoe_a_razao():
    store = Store(":memory:")
    rodou = []

    def quebra(entrada):
        rodou.append("fundacao")
        raise RuntimeError("fontes do site não baixaram")

    executores = {f: (lambda entrada, f=f: rodou.append(f) or f"saída de {f}") for f in pedido_clone.FASES}
    executores["fundacao"] = quebra

    with pytest.raises(RuntimeError, match="fontes do site"):
        pedido_clone.rodar(store, URL, executores)
    pedido = 1

    assert rodou == ["reconhecimento", "fundacao"]                       # a fase 3 não executou
    assert _checkpoints(store, pedido) == [("reconhecimento", "ok"), ("fundacao", "falha"), ("especificacao", "pendente"),
                                           ("construcao", "pendente"), ("qa_visual", "pendente")]
    linha = next(x for x in motivo.por_que_parou(store)["linhas"] if x["alvo"] == f"clone #{pedido}")
    assert linha["tipo"] == "parado" and "fundacao" in linha["razao"] and "fontes do site não baixaram" in linha["razao"]


def test_todo_pedido_tem_um_checkpoint_por_fase_e_a_saida_de_uma_fase_e_a_entrada_da_seguinte():
    store = Store(":memory:")
    entradas = {}
    ok = pedido_clone.rodar(store, URL, {f: (lambda e, f=f: entradas.setdefault(f, e) and f"saída de {f}") for f in pedido_clone.FASES})
    with pytest.raises(LookupError, match="sem executor"):
        pedido_clone.rodar(store, URL, {})
    sem_executor = ok + 1

    for pedido in (ok, sem_executor):
        assert [c["fase"] for c in pedido_clone.checkpoints(store, pedido)] == list(pedido_clone.FASES)
    assert {c["estado"] for c in pedido_clone.checkpoints(store, ok)} == {"ok"}
    assert entradas["reconhecimento"] == URL and entradas["fundacao"] == "saída de reconhecimento"
    assert _checkpoints(store, sem_executor)[0] == ("reconhecimento", "falha")
    assert not [x for x in motivo.por_que_parou(store)["linhas"] if x["alvo"] == f"clone #{ok}"]


def test_a_fase_em_curso_aparece_na_equipe_ao_vivo():
    store = Store(":memory:")
    store.set("batimento", {"em": time.time()})
    visto = {}

    def espia(entrada):
        fabricar = next(m for m in equipe.retrato(store)["membros"] if m["id"] == "fabricar")
        visto.update(estado=fabricar["estado"], agora=fabricar["agora"])
        return "ok"

    pedido_clone.rodar(store, URL, {**dict.fromkeys(pedido_clone.FASES, lambda e: "ok"), "especificacao": espia})

    assert visto["estado"] == "trabalhando"
    assert URL in visto["agora"] and "fase 3/5: especificacao" in visto["agora"]
