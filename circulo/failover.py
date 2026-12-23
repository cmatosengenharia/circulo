"""Failover da LLM por candidatos: a chamada do `claude -p` que falha por causa da conta ou do serviço passa ao
próximo candidato (outra conta, outro modelo) em vez de derrubar a rodada.

- candidatos em ordem de prioridade: a conta principal e as reservas de `CIRCULO_LLM_RESERVAS` (vírgula). Cada reserva
  é `VARIAVEL` (nome da variável com o token de outra conta), `@modelo` (a mesma conta, outro modelo) ou
  `VARIAVEL@modelo`;
- o erro 'trocavel' (autenticação, limite de uso, 5xx, timeout) passa ao próximo, no máximo MAX_TENTATIVAS candidatos
  por chamada; o 'definitivo' (entrada inválida) sobe na hora: outro candidato responderia o mesmo;
- quem falhou fica em quarentena por QUARENTENA_S, com o contador de falhas seguidas no kv do loop; o sucesso zera.
  Com todos em quarentena a chamada sai assim mesmo, na ordem de prioridade;
- cada troca vira uma linha de saúde no painel, com o nome do candidato (nunca o token).
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Callable

from .conta import erro_de_login
from .llm import AssinaturaLLM, causa_da_falha, conferir_saida

KV = "failover_llm"
RESERVAS = "CIRCULO_LLM_RESERVAS"
MAX_TENTATIVAS = 3
QUARENTENA_S = 600
LIMITE_DE_USO = re.compile(r"usage limit|limit reached", re.I)


@dataclass(frozen=True)
class Candidato:
    nome: str
    llm: Any
    modelo: str | None = None       # None: o modelo que a chamada pediu


def classificar(exc: BaseException) -> str:
    """'trocavel' (outro candidato pode responder) ou 'definitivo' (a entrada é que não serve)."""
    texto = f"{type(exc).__name__}: {exc}"
    trocavel = erro_de_login(texto) or LIMITE_DE_USO.search(texto) or causa_da_falha(exc) in ("externa", "transitoria")
    return "trocavel" if trocavel else "definitivo"


class LLMComReservas:
    """A LLM do loop com failover: fora generate/complete, responde como o candidato principal."""

    def __init__(self, candidatos: list[Candidato], store: Any, agora: Callable[[], float] = time.time):
        self._candidatos, self._store, self._agora = candidatos, store, agora

    def __getattr__(self, nome):
        if nome.startswith("_"):
            raise AttributeError(nome)
        atributo = getattr(self._candidatos[0].llm, nome)
        return functools.partial(self._chamar, nome) if nome in ("generate", "complete") else atributo

    def _chamar(self, metodo: str, *a, **kw):
        agora = self._agora()
        estado = dict(self._store.get(KV) or {})
        livres = [c for c in self._candidatos if (estado.get(c.nome) or {}).get("ate", 0) <= agora]
        fila = (livres or self._candidatos)[:MAX_TENTATIVAS]
        for i, c in enumerate(fila):
            try:
                r = conferir_saida(getattr(c.llm, metodo)(*a, **({**kw, "model": c.modelo} if c.modelo and "model" in kw else kw)))
            except (RuntimeError, OSError, subprocess.SubprocessError) as exc:      # o que a conta ou o serviço levantam
                if classificar(exc) == "definitivo":
                    raise
                falhas = int((estado.get(c.nome) or {}).get("falhas", 0)) + 1
                estado[c.nome] = {"falhas": falhas, "ate": agora + QUARENTENA_S}
                self._store.set(KV, estado)
                proximo = fila[i + 1].nome if i + 1 < len(fila) else None
                self._store.x("INSERT INTO alerts(kind,message,created_at,delivered) VALUES('saude',?,?,0)",
                              (f"LLM: o candidato {c.nome} falhou ({str(exc)[-120:]}) e fica em quarentena por "
                               f"{QUARENTENA_S // 60} min ({falhas} falha(s) seguida(s)); "
                               + (f"troquei para {proximo}." if proximo else "não há outro candidato para esta chamada."), agora))
                if proximo is None:
                    raise
                continue
            if estado.pop(c.nome, None) is not None:
                self._store.set(KV, estado)
            return r


def com_reservas(llm: Any, store: Any) -> Any:
    """A LLM da assinatura com as reservas de CIRCULO_LLM_RESERVAS como candidatos; sem reserva, a própria LLM."""
    if not isinstance(llm, AssinaturaLLM):
        return llm
    candidatos = [Candidato("principal", llm)]
    for entrada in filter(None, (e.strip() for e in os.environ.get(RESERVAS, "").split(","))):
        variavel, _, modelo = entrada.partition("@")
        token = os.environ.get(variavel, "") if variavel else ""
        if variavel and not token:
            continue
        reserva = AssinaturaLLM(llm.cmd, llm.timeout, env={"CLAUDE_CODE_OAUTH_TOKEN": token} if token else None)
        reserva.default_model = modelo or reserva.default_model
        candidatos.append(Candidato(entrada, reserva, modelo or None))
    return LLMComReservas(candidatos, store) if len(candidatos) > 1 else llm
