"""Rotação anti-repetição (técnica de hallmark): o Fabricante não entrega duas vezes seguidas a mesma forma de página
ao mesmo cliente. `sortear` exclui as últimas escolhas registradas e decide por semente; `registrar` grava a entrega
(tipo de página, layout e estrutura de seções)."""
from __future__ import annotations

from circulo import rotacao

OPCOES = ("a", "b", "c", "d")


def _cinco_entregas(store, cliente: str, semente: int) -> list[str]:
    escolhas = []
    for i in range(5):
        e = rotacao.sortear(store, cliente, OPCOES, semente + i)
        rotacao.registrar(store, cliente, {"tipo": "landing", "layout": e, "secoes": "s"})
        escolhas.append(e)
    return escolhas


def test_cinco_sorteios_sem_repetir_nas_tres_primeiras_e_mesma_semente_mesmo_resultado(circle):
    store = circle.store
    escolhas = _cinco_entregas(store, "cliente-1", 7)
    assert all(e in OPCOES for e in escolhas)
    assert len(set(escolhas[:3])) == 3
    assert escolhas[4] not in escolhas[1:4]                 # sempre fora das últimas entregas
    assert _cinco_entregas(circle.store, "cliente-2", 7) == escolhas   # outro cliente, log vazio, mesmas sementes: mesma sequência
    assert _cinco_entregas(store, "cliente-3", 8) != escolhas
    assert rotacao.sortear(store, "cliente-1", OPCOES, 3) == rotacao.sortear(store, "cliente-1", OPCOES, 3)


def test_log_e_por_cliente(circle):
    store = circle.store
    rotacao.registrar(store, "x", {"tipo": "página", "layout": "a", "secoes": "s"})
    rotacao.registrar(store, "x", {"tipo": "página", "layout": "b", "secoes": "s"})
    rotacao.registrar(store, "x", {"tipo": "página", "layout": "c", "secoes": "s"})
    assert rotacao.sortear(store, "x", OPCOES, 1) == "d"
    assert rotacao.sortear(store, "y", OPCOES, 1) in OPCOES
