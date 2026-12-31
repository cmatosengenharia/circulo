"""Failover da LLM por candidatos: a chamada do `claude -p` que falha por causa da conta ou do serviço passa ao
próximo candidato (outra conta, outro modelo) em vez de derrubar a rodada.

- candidatos: a conta principal e as reservas de `CIRCULO_LLM_RESERVAS` (vírgula). Cada reserva é `VARIAVEL` (nome da
  variável com o token de outra conta), `@modelo` (a mesma conta, outro modelo) ou `VARIAVEL@modelo`;
- quem atende cada chamada sai de `escolher_candidato`, por camadas (a ideia é do sub2api, reescrita aqui): fica a
  melhor prioridade (número menor; a principal é 0 e cada reserva vale a posição na lista); no empate, quem sai
  antes da quarentena; depois quem tem menos chamadas em curso; por fim quem foi usado há mais tempo;
- o erro 'trocavel' (autenticação, limite de uso, 5xx, timeout) passa ao próximo, no máximo MAX_TENTATIVAS candidatos
  por chamada; o 'definitivo' (entrada inválida) sobe na hora: outro candidato responderia o mesmo;
- quem falhou fica em quarentena por QUARENTENA_S, com o contador de falhas seguidas no kv do loop; o sucesso zera.
  Com todos em quarentena a chamada sai assim mesmo, pelas mesmas camadas;
- cada troca vira uma linha de saúde no painel, com o nome do candidato (nunca o token).

Cadeia de modelos (retry.fallbackChains do oh-my-pi), em qualquer provedor: o limite de taxa (429) ou a falta de
capacidade do modelo pedido passa a chamada, depois de BACKOFF_S, ao próximo modelo de `llm.cadeia_de_modelos`. O painel
recebe por que trocou e qual modelo respondeu; com a cadeia esgotada o erro diz a causa de cada modelo. O modelo sem
cota diária (`cota_modelo`) sai da cadeia antes da chamada.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from . import cota_modelo
from .conta import erro_de_login
from .cota import CotaEsgotada
from .falhas import SOBRECARGA, TAXA
from .falhas import classificar as veredito
from .llm import AssinaturaLLM, cadeia_de_modelos, causa_da_falha, conferir_saida

KV = "failover_llm"
RESERVAS = "CIRCULO_LLM_RESERVAS"
MAX_TENTATIVAS = 3
QUARENTENA_S = 600
BACKOFF_S = 2.0             # espera antes de pedir ao próximo modelo da cadeia
LIMITE_DE_USO = re.compile(r"usage limit|limit reached", re.I)


@dataclass(eq=False)
class Candidato:
    nome: str
    llm: Any
    modelo: str | None = None       # None: o modelo que a chamada pediu
    prioridade: int = 0             # o número menor atende primeiro
    carga_atual: int = 0            # chamadas em curso neste candidato
    ultimo_uso: float = 0.0
    livre_em: float = 0.0           # fim da quarentena


def escolher_candidato(candidatos: list[Candidato], agora: float) -> Candidato:
    """Quem atende a chamada: cada camada mantém só os empatados no menor valor, e o primeiro que sobra vence."""
    for camada in (lambda c: c.prioridade, lambda c: max(c.livre_em, agora), lambda c: c.carga_atual, lambda c: c.ultimo_uso):
        menor = min(map(camada, candidatos))
        candidatos = [c for c in candidatos if camada(c) == menor]
    return candidatos[0]


def classificar(exc: BaseException) -> str:
    """'trocavel' (outro candidato pode responder) ou 'definitivo' (a entrada é que não serve)."""
    texto = f"{type(exc).__name__}: {exc}"
    trocavel = erro_de_login(texto) or LIMITE_DE_USO.search(texto) or causa_da_falha(exc) in ("externa", "transitoria")
    return "trocavel" if trocavel else "definitivo"


class LLMComReservas:
    """A LLM do loop com failover: fora generate/complete, responde como o candidato principal."""

    def __init__(self, candidatos: list[Candidato], store: Any, agora: Callable[[], float] = time.time):
        self._candidatos, self._store, self._agora, self._trava = candidatos, store, agora, threading.Lock()

    def __getattr__(self, nome):
        if nome.startswith("_"):
            raise AttributeError(nome)
        atributo = getattr(self._candidatos[0].llm, nome)
        return functools.partial(self._chamar, nome) if nome in ("generate", "complete") else atributo

    def _chamar(self, metodo: str, *a, **kw):
        agora = self._agora()
        estado = dict(self._store.get(KV) or {})
        with self._trava:
            for c in self._candidatos:
                c.livre_em = (estado.get(c.nome) or {}).get("ate", 0)
            restantes = [c for c in self._candidatos if c.livre_em <= agora] or list(self._candidatos)
        c = self._pegar(restantes, agora)
        for tentativa in range(1, MAX_TENTATIVAS + 1):
            try:
                r = self._atender(c, metodo, a, kw)
            except (RuntimeError, OSError, subprocess.SubprocessError) as exc:      # o que a conta ou o serviço levantam
                if classificar(exc) == "definitivo":
                    raise
                falhas = int((estado.get(c.nome) or {}).get("falhas", 0)) + 1
                estado[c.nome] = {"falhas": falhas, "ate": agora + QUARENTENA_S}
                self._store.set(KV, estado)
                proximo = self._pegar(restantes, agora) if tentativa < MAX_TENTATIVAS else None
                self._store.x("INSERT INTO alerts(kind,message,created_at,delivered) VALUES('saude',?,?,0)",
                              (f"LLM: o candidato {c.nome} falhou ({str(exc)[-120:]}) e fica em quarentena por "
                               f"{QUARENTENA_S // 60} min ({falhas} falha(s) seguida(s)); "
                               + (f"troquei para {proximo.nome}." if proximo else "não há outro candidato para esta chamada."), agora))
                if proximo is None:
                    raise
                c = proximo
                continue
            if estado.pop(c.nome, None) is not None:
                self._store.set(KV, estado)
            return r

    def _pegar(self, restantes: list[Candidato], agora: float) -> Candidato | None:
        """Tira de `restantes` o próximo candidato da chamada, já contando a carga dela; None quando acabaram."""
        with self._trava:
            if not restantes:
                return None
            c = escolher_candidato(restantes, agora)
            restantes.remove(c)
            c.carga_atual, c.ultimo_uso = c.carga_atual + 1, agora
            return c

    def _atender(self, c: Candidato, metodo: str, a: tuple, kw: dict):
        try:
            return conferir_saida(getattr(c.llm, metodo)(*a, **({**kw, "model": c.modelo} if c.modelo and "model" in kw else kw)))
        finally:
            with self._trava:
                c.carga_atual -= 1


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
        candidatos.append(Candidato(entrada, reserva, modelo or None, len(candidatos)))
    return LLMComReservas(candidatos, store) if len(candidatos) > 1 else llm


class LLMComCadeia:
    """A LLM com a cadeia de modelos: fora generate, responde como a LLM que embrulha."""

    def __init__(self, llm: Any, store: Any, dormir: Callable[[float], None] | None = None):
        self._llm, self._store, self._dormir = llm, store, dormir or time.sleep

    def __getattr__(self, nome):
        if nome.startswith("_"):
            raise AttributeError(nome)
        return getattr(self._llm, nome)

    def generate(self, *, model, **kw):
        inteira, falharam = cadeia_de_modelos(model), []
        cadeia = [m for m in inteira if cota_modelo.restante(self._store, m) != 0]
        if not cadeia:
            raise CotaEsgotada(f"cota diária esgotada em {', '.join(inteira)}: nenhuma chamada saiu; renova à meia-noite UTC")
        for modelo, proximo in zip(cadeia, [*cadeia[1:], None], strict=True):
            cota_modelo.registrar(self._store, modelo)
            if cota_modelo.restante(self._store, modelo) == 0:
                self._avisar(f"LLM: o modelo {modelo} chegou ao limite diário de {cota_modelo.limites()[modelo]} chamada(s); até a "
                             "meia-noite UTC as chamadas pedidas a ele "
                             + (f"vão para {proximo}." if proximo else "não saem: não há outro modelo na cadeia."))
            try:
                r = self._llm.generate(model=modelo, **kw)
            except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                categoria = veredito(exc).categoria
                if len(cadeia) == 1 or categoria not in (TAXA, SOBRECARGA):
                    raise
                falharam.append(f"{modelo} ({categoria})")
                if proximo is None:
                    causa = f"cadeia de modelos esgotada, nenhum atendeu: {', '.join(falharam)}"
                    self._avisar(f"LLM: {causa}.")
                    raise RuntimeError(f"{causa}; último erro: {str(exc)[-200:]}") from exc
                self._avisar(f"LLM: o modelo {modelo} falhou por {categoria} ({str(exc)[-120:]}); "
                             f"troquei para {proximo} depois de {BACKOFF_S:g} s.")
                self._dormir(BACKOFF_S)
                continue
            if falharam:
                self._avisar(f"LLM: o modelo {modelo} respondeu a chamada pedida a {model}.")
            return r

    def _avisar(self, mensagem: str) -> None:
        self._store.x("INSERT INTO alerts(kind,message,created_at,delivered) VALUES('saude',?,?,0)", (mensagem, time.time()))
