"""Cota de tokens por pedido, com aviso e corte (de new-api: pré-consumo e acerto da cota).

- o orçamento vem de `CIRCULO_TOKENS_PEDIDO`; sem a variável não há cota. O pedido é a execução do giro (`run_id`
  no kv do loop): o loop atende um pedido por giro, e o giro seguinte começa com o orçamento cheio;
- antes de cada chamada a estimativa (tamanho do prompt mais o teto de saída) é reservada; se ela não cabe no saldo,
  a chamada não sai e levanta CotaEsgotada, com a razão 'orçamento esgotado';
- depois da chamada a reserva é trocada pelo consumo real (a chamada que falha devolve a reserva inteira);
- em 80% consumido sai um aviso no painel, uma vez por pedido.
"""
from __future__ import annotations

import functools
import os
import threading
import time
from typing import Any

KV = "cota_pedido"
TOKENS_PEDIDO = "CIRCULO_TOKENS_PEDIDO"
AVISO = 0.8


class CotaEsgotada(RuntimeError):
    """O pedido chegou ao teto de tokens; nenhuma chamada saiu."""


class LLMComCota:
    """A LLM do loop com a cota do pedido: fora generate/complete, responde como a LLM de dentro."""

    def __init__(self, llm: Any, store: Any, orcamento: int):
        self._llm, self._store, self._orcamento = llm, store, int(orcamento)
        self._trava = threading.Lock()

    def __getattr__(self, nome):
        if nome.startswith("_"):
            raise AttributeError(nome)
        atributo = getattr(self._llm, nome)
        return functools.partial(self._chamar, nome) if nome in ("generate", "complete") else atributo

    def _estado(self) -> dict:
        pedido = self._store.get("run_id")
        estado = self._store.get(KV) or {}
        return dict(estado) if estado.get("pedido") == pedido else {"pedido": pedido, "gasto": 0, "reservado": 0, "avisado": False}

    def saldo(self) -> int:
        estado = self._estado()
        return self._orcamento - estado["gasto"] - estado["reservado"]

    def _chamar(self, metodo: str, *a, **kw):
        pedido = {**dict(zip(("system", "prompt", "max_tokens"), a, strict=False)), **kw}
        estimativa = int(pedido.get("max_tokens") or 0) + (len(pedido.get("system") or "") + len(pedido.get("prompt") or "")) // 4
        with self._trava:
            estado = self._estado()
            if estado["gasto"] + estado["reservado"] + estimativa > self._orcamento:
                raise CotaEsgotada(f"orçamento esgotado: o pedido já consumiu {estado['gasto']} de {self._orcamento} tokens "
                                   f"e a próxima chamada reservaria ~{estimativa}")
            self._store.set(KV, {**estado, "reservado": estado["reservado"] + estimativa})
        real = 0
        try:
            r = getattr(self._llm, metodo)(*a, **kw)
            real = int(r[1] if isinstance(r, tuple) else r.tokens)
            return r
        finally:
            with self._trava:
                estado = self._estado()
                estado.update(gasto=estado["gasto"] + real, reservado=max(0, estado["reservado"] - estimativa))
                if not estado["avisado"] and estado["gasto"] >= AVISO * self._orcamento:
                    estado["avisado"] = True
                    self._store.x("INSERT INTO alerts(kind,message,created_at,delivered) VALUES('orcamento',?,?,0)",
                                  (f"Orçamento do pedido em {AVISO:.0%} ({estado['gasto']} de {self._orcamento} tokens). "
                                   "Quando a próxima chamada não couber no saldo, o pedido para com 'orçamento esgotado'.", time.time()))
                self._store.set(KV, estado)


def com_cota(llm: Any, store: Any) -> Any:
    """A LLM com a cota de CIRCULO_TOKENS_PEDIDO; sem a variável (ou com 0), a própria LLM."""
    try:
        orcamento = int(os.environ.get(TOKENS_PEDIDO) or 0)
    except ValueError:
        orcamento = 0
    return LLMComCota(llm, store, orcamento) if orcamento > 0 else llm
