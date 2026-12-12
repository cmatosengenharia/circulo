"""Orçamento por etapa: estimar → reservar → reconciliar (de OpenMontage, tools/cost_tracker.py).

Toda chamada ao modelo passa por `with reserva.de(store).etapa(nome, tokens_previstos) as e:` e grava `e.real`.
Acima de CIRCULO_APROVACAO_TOKENS numa só ação, o modo 'cap' levanta ApprovalRequiredError antes de gastar e o modo
'warn' (CIRCULO_ORCAMENTO_MODO, padrão) só avisa. O log vai para orcamento_etapas.json ao lado do banco, gravado por
.tmp + os.replace; `circulo orcamento` mostra os tokens por etapa.
"""
from __future__ import annotations

import json
import os
import threading
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

ARQUIVO = "orcamento_etapas.json"
MAX_ENTRADAS = 1000
FECHADAS = ("completed", "failed")


class ApprovalRequiredError(RuntimeError):
    pass


@dataclass(frozen=True)
class Regras:
    limite_acao: int
    modo: str

    def __post_init__(self) -> None:
        if self.modo not in ("cap", "warn"):
            raise ValueError(f"modo do orçamento precisa ser 'cap' ou 'warn': {self.modo!r}")


def ler(env) -> Regras:
    return Regras(int(env.get("CIRCULO_APROVACAO_TOKENS", 200_000)), env.get("CIRCULO_ORCAMENTO_MODO", "warn"))


@dataclass
class Entrada:
    etapa: str
    estimado: int
    real: int = 0
    status: str = "estimated"


class Orcamento:
    def __init__(self, arquivo: Path | None, regras: Regras):
        self.arquivo, self.regras = arquivo, regras
        self._trava = threading.Lock()
        self.entradas = ([Entrada(**d) for d in json.loads(arquivo.read_text(encoding="utf-8"))]
                         if arquivo and arquivo.exists() else [])

    def estimate(self, etapa: str, tokens_previstos: int) -> Entrada:
        return Entrada(etapa, max(0, int(tokens_previstos)))

    def reserve(self, e: Entrada) -> Entrada:
        if e.estimado > self.regras.limite_acao:
            msg = f"{e.etapa}: ~{e.estimado} tokens passam do limite de {self.regras.limite_acao} por ação; precisa de aprovação"
            if self.regras.modo == "cap":
                raise ApprovalRequiredError(msg)
            print(msg)
        e.status = "reserved"
        with self._trava:
            self.entradas = [*self.entradas[-(MAX_ENTRADAS - 1):], e]
            self._gravar()
        return e

    def reconcile(self, e: Entrada, real: int, ok: bool = True) -> None:
        with self._trava:
            e.real, e.status = int(real), "completed" if ok else "failed"
            self._gravar()

    @contextmanager
    def etapa(self, nome: str, tokens_previstos: int):
        e = self.reserve(self.estimate(nome, tokens_previstos))
        try:
            yield e
        except BaseException:
            self.reconcile(e, e.real, ok=False)
            raise
        self.reconcile(e, e.real)

    def totais(self) -> dict:
        return {"gasto": sum(e.real for e in self.entradas if e.status in FECHADAS),
                "reservado": sum(e.estimado for e in self.entradas if e.status == "reserved")}

    def por_etapa(self) -> dict:
        soma: Counter = Counter()
        for e in self.entradas:
            if e.status in FECHADAS:
                soma[e.etapa] += e.real
        return dict(soma)

    def texto(self) -> str:
        t = self.totais()
        linhas = [f"{nome:<24} {n:>12}" for nome, n in sorted(self.por_etapa().items(), key=lambda x: -x[1])]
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
        return _POR_ARQUIVO[str(arquivo)]
