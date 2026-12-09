"""Rotação anti-repetição (técnica de hallmark, reimplementada pela descrição): o Fabricante não entrega duas vezes
seguidas a mesma forma de página ao mesmo cliente. Log por cliente num kv; `sortear` exclui as últimas entregas
(todas menos uma das opções) e escolhe por semente, de forma determinística."""
from __future__ import annotations

import random

KV = "rotacao"            # {cliente: [{"tipo", "layout", "secoes"}, ...]} — mais recente por último
MAX_LOG = 20


def registrar(store, cliente: str, entrada: dict) -> None:
    todos = store.get(KV) or {}
    todos[cliente] = [*todos.get(cliente, []), entrada][-MAX_LOG:]
    store.set(KV, todos)


def sortear(store, cliente: str, opcoes: tuple[str, ...], semente: int) -> str:
    ultimas = (store.get(KV) or {}).get(cliente, [])[-(len(opcoes) - 1):] if len(opcoes) > 1 else []
    recentes = {v for e in ultimas for v in e.values()}
    livres = [o for o in opcoes if o not in recentes] or list(opcoes)
    return random.Random(semente).choice(livres)
