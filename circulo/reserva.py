"""Orçamento por etapa: estimar → reservar → reconciliar (de OpenMontage, tools/cost_tracker.py).

Toda chamada ao modelo passa por `with reserva.de(store).etapa(nome, tokens_previstos) as e:` e grava `e.real`.
Acima de CIRCULO_APROVACAO_TOKENS numa só ação, o modo 'cap' levanta ApprovalRequiredError antes de gastar e o modo
'warn' (CIRCULO_ORCAMENTO_MODO, padrão) só avisa; o modo 'observe' só mede. No 'cap' a estimativa fica no log como
'estimated' (aguardando aprovação) e o pedido só roda depois de `aprovar`, uma vez. O log vai para
orcamento_etapas.json ao lado do banco, gravado por .tmp + os.replace; `circulo orcamento` mostra os tokens por etapa,
o que espera aprovação e as ações que passaram da estimativa em mais de ESTOURO.
"""
from __future__ import annotations

import json
import os
import threading
import weakref
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

ARQUIVO = "orcamento_etapas.json"
MAX_ENTRADAS = 1000
FECHADAS = ("completed", "failed")
MODOS = ("cap", "warn", "observe")
ESTOURO = 1.3
APROVADOS = "orcamento_aprovados"       # kv: pedidos com o gasto aprovado no console, ainda não usados
AGUARDANDO = "aguardando_aprovacao"     # status do item do roteiro que espera essa aprovação: fora da fila


class ApprovalRequiredError(RuntimeError):
    pass


@dataclass(frozen=True)
class Regras:
    limite_acao: int
    modo: str

    def __post_init__(self) -> None:
        if self.modo not in MODOS:
            raise ValueError(f"modo do orçamento precisa ser um de {MODOS}: {self.modo!r}")


def ler(env) -> Regras:
    return Regras(int(env.get("CIRCULO_APROVACAO_TOKENS", 200_000)), env.get("CIRCULO_ORCAMENTO_MODO", "warn"))


@dataclass
class Entrada:
    etapa: str
    estimado: int
    real: int = 0
    status: str = "estimated"
    pedido: str = ""


def aprovar(store, pedido: str) -> None:
    """A sua aprovação no console: a próxima reserva desse pedido acima do limite passa, uma vez."""
    store.set(APROVADOS, [*(store.get(APROVADOS) or []), pedido])


class Orcamento:
    def __init__(self, arquivo: Path | None, regras: Regras):
        self.arquivo, self.regras = arquivo, regras
        self._store = None      # referência fraca: este objeto vive no cache do processo e não pode segurar o banco aberto
        self._trava = threading.Lock()
        self.entradas = ([Entrada(**d) for d in json.loads(arquivo.read_text(encoding="utf-8"))]
                         if arquivo and arquivo.exists() else [])

    @property
    def store(self):
        return self._store() if self._store is not None else None

    @store.setter
    def store(self, store) -> None:
        self._store = weakref.ref(store) if store is not None else None

    def estimate(self, etapa: str, tokens_previstos: int, pedido: str = "") -> Entrada:
        return Entrada(etapa, max(0, int(tokens_previstos)), pedido=pedido)

    def reserve(self, e: Entrada) -> Entrada:
        with self._trava:
            if e.estimado > self.regras.limite_acao and self.regras.modo != "observe":
                msg = f"{e.pedido or e.etapa}: ~{e.estimado} tokens passam do limite de {self.regras.limite_acao} por ação; precisa de aprovação"
                if self.regras.modo == "warn":
                    print(msg)
                else:
                    e = next((x for x in self._esperando() if (x.pedido, x.etapa) == (e.pedido, e.etapa)), e)
                    if not self._aprovado(e.pedido):
                        self._por(e)
                        raise ApprovalRequiredError(msg)
            e.status = "reserved"
            self._por(e)
        return e

    def _esperando(self) -> list[Entrada]:
        return [e for e in self.entradas if e.status == "estimated"]

    def _aprovado(self, pedido: str) -> bool:
        store = self.store
        aprovados = (store.get(APROVADOS) or []) if store is not None else []
        if pedido in aprovados:
            store.set(APROVADOS, [p for p in aprovados if p != pedido])
        return pedido in aprovados

    def _por(self, e: Entrada) -> None:
        if not any(x is e for x in self.entradas):
            self.entradas = [*self.entradas[-(MAX_ENTRADAS - 1):], e]
        self._gravar()

    def reconcile(self, e: Entrada, real: int, ok: bool = True) -> None:
        with self._trava:
            e.real, e.status = int(real), "completed" if ok else "failed"
            self._gravar()

    @contextmanager
    def etapa(self, nome: str, tokens_previstos: int, pedido: str = ""):
        e = self.reserve(self.estimate(nome, tokens_previstos, pedido))
        try:
            yield e
        except BaseException:
            self.reconcile(e, e.real, ok=False)
            raise
        self.reconcile(e, e.real)

    def totais(self, pedido: str | None = None) -> dict:
        entradas = [e for e in self.entradas if pedido in (None, e.pedido)]
        return {"gasto": sum(e.real for e in entradas if e.status in FECHADAS),
                "reservado": sum(e.estimado for e in entradas if e.status == "reserved")}

    def saldo(self, total: int, pedido: str) -> int:
        t = self.totais(pedido)
        return total - t["gasto"] - t["reservado"]

    def por_etapa(self) -> dict:
        soma: Counter = Counter()
        for e in self.entradas:
            if e.status in FECHADAS:
                soma[e.etapa] += e.real
        return dict(soma)

    def texto(self) -> str:
        t = self.totais()
        linhas = [f"{nome:<24} {n:>12}" for nome, n in sorted(self.por_etapa().items(), key=lambda x: -x[1])]
        linhas += [f"aguardando aprovação: {e.pedido or e.etapa} · {e.etapa}: ~{e.estimado}" for e in self._esperando()]
        linhas += [f"estouro de mais de {ESTOURO - 1:.0%}: {e.pedido or e.etapa} · {e.etapa}: {e.real} de ~{e.estimado}"
                   for e in self.entradas if e.status in FECHADAS and e.estimado and e.real > ESTOURO * e.estimado]
        return "\n".join(["tokens por etapa:", *linhas, f"gasto {t['gasto']} · reservado {t['reservado']}"])

    def _gravar(self) -> None:
        if self.arquivo is None:
            return
        temp = self.arquivo.with_suffix(".tmp")
        temp.write_text(json.dumps([asdict(e) for e in self.entradas]), encoding="utf-8")
        os.replace(temp, self.arquivo)


_POR_ARQUIVO: dict[str, Orcamento] = {}
_TRAVA = threading.Lock()


def de(store) -> Orcamento:
    """O orçamento do banco do `store` (um por arquivo; banco em memória não persiste)."""
    caminho = getattr(store, "path", ":memory:")
    arquivo = None if caminho == ":memory:" else Path(caminho).parent / ARQUIVO
    with _TRAVA:
        if str(arquivo) not in _POR_ARQUIVO:
            _POR_ARQUIVO[str(arquivo)] = Orcamento(arquivo, ler(os.environ))
        _POR_ARQUIVO[str(arquivo)].store = store            # as aprovações do console vêm do banco de quem chama
        return _POR_ARQUIVO[str(arquivo)]
