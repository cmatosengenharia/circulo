"""Cota diária por modelo (a ideia é do GPT_API_free, reescrita aqui: a chave tem um limite diário por modelo, poucas
chamadas do caro e muitas do barato): o loop sabe quanto resta de cada modelo antes de chamar.

- a tabela modelo→limite vem de `CIRCULO_COTA_MODELO` (`modelo=limite`, separados por vírgula); o modelo fora da tabela
  não tem cota nem é contado, e sem a variável nada muda;
- a contagem do dia fica em JSON no kv do loop e renova à meia-noite UTC: a contagem de outro dia vale zero;
- `failover.LLMComCadeia` tira da cadeia o modelo com `restante == 0` e registra cada chamada que despacha;
- o modelo que chega ao limite vira um aviso de saúde no painel, uma vez por dia.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any

KV = "cota_modelo"
LIMITES = "CIRCULO_COTA_MODELO"
_TRAVA = threading.Lock()


def limites() -> dict[str, int]:
    """A tabela modelo→limite diário; a entrada malformada é ignorada."""
    pares = (entrada.partition("=") for entrada in os.environ.get(LIMITES, "").split(","))
    return {modelo.strip(): int(n) for modelo, _, n in pares if modelo.strip() and n.strip().isdigit()}


def _usadas(estado: dict | None, agora: float) -> dict[str, int]:
    """As chamadas de hoje por modelo; a contagem gravada em outro dia (UTC) não vale mais."""
    return dict(estado["usadas"]) if estado and estado["dia"] == time.strftime("%Y-%m-%d", time.gmtime(agora)) else {}


def registrar(store: Any, modelo: str) -> None:
    """Conta uma chamada de hoje ao modelo que tem limite."""
    if modelo not in limites():
        return
    agora = time.time()
    with _TRAVA:
        usadas = _usadas(store.get(KV), agora)
        usadas[modelo] = usadas.get(modelo, 0) + 1
        store.set(KV, {"dia": time.strftime("%Y-%m-%d", time.gmtime(agora)), "usadas": usadas})


def restante(store: Any, modelo: str) -> int | None:
    """Quantas chamadas o modelo ainda tem hoje; None para o modelo sem limite."""
    limite = limites().get(modelo)
    return None if limite is None else max(0, limite - _usadas(store.get(KV), time.time()).get(modelo, 0))
