"""Pedido de clone: uma URL de entrada e fases fixas, com um checkpoint por fase (técnica do skill de comando único de
ai-website-cloner-template, reimplementada sem o texto de lá).

`rodar` grava os checkpoints de todas as fases como 'pendente' antes de executar qualquer uma: todo pedido tem um
checkpoint por fase por construção. A fase N só roda com a N-1 'ok' e recebe a saída dela como entrada (a primeira
recebe a URL). A fase em curso aparece na Equipe ao vivo (`fazendo`); a que falha para o pedido e a razão vai para o
cartão 'Por que parou' (`parados`). Quem chama entrega o executor de cada fase: este módulo só ordena e registra.
"""
from __future__ import annotations

import time
from typing import Callable

from . import fazendo
from .state import Store

FASES = ("reconhecimento", "fundacao", "especificacao", "construcao", "qa_visual")
AGENTE = "pedido_clone"
ESQUEMA = """CREATE TABLE IF NOT EXISTS clone_checkpoints (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pedido INTEGER NOT NULL,
  url TEXT NOT NULL,
  fase TEXT NOT NULL,
  entrada TEXT NOT NULL DEFAULT '',
  saida TEXT NOT NULL DEFAULT '',
  estado TEXT NOT NULL DEFAULT 'pendente' CHECK (estado IN ('pendente','ok','falha')),
  em REAL NOT NULL,
  UNIQUE (pedido, fase)
)"""


def checkpoints(store: Store, pedido: int) -> list[dict]:
    """Os checkpoints do pedido na ordem das fases."""
    return [dict(r) for r in store.q("SELECT fase, entrada, saida, estado, em FROM clone_checkpoints WHERE pedido=? ORDER BY id", (pedido,))]


def _sem_executor(entrada: str) -> str:
    raise LookupError("sem executor para a fase")


def rodar(store: Store, url: str, executores: dict[str, Callable[[str], str]]) -> int:
    """Abre o pedido de clone da URL e roda as fases em ordem; devolve o número do pedido. A fase que levanta erro
    grava o checkpoint 'falha' com a razão e o erro segue para quem chamou: as fases seguintes ficam 'pendente'."""
    store.x(ESQUEMA)
    with store.tx():
        pedido = store.one("SELECT COALESCE(MAX(pedido),0)+1 n FROM clone_checkpoints")["n"]
        for fase in FASES:
            store.x("INSERT INTO clone_checkpoints(pedido,url,fase,em) VALUES(?,?,?,?)", (pedido, url, fase, time.time()))

    def gravar(fase: str, entrada: str, saida: str, estado: str) -> None:
        store.x("UPDATE clone_checkpoints SET entrada=?, saida=?, estado=?, em=? WHERE pedido=? AND fase=?",
                (entrada[:2000], saida[:2000], estado, time.time(), pedido, fase))
    entrada = url
    for n, fase in enumerate(FASES, 1):
        fazendo.marcar(store, AGENTE, f"clone de {url}", passo=f"fase {n}/{len(FASES)}: {fase}")
        try:
            saida = str(executores.get(fase, _sem_executor)(entrada))
        except Exception as exc:
            gravar(fase, entrada, f"{type(exc).__name__}: {exc}", "falha")
            fazendo.terminar(store, AGENTE, f"falhou na fase {fase}")
            raise
        gravar(fase, entrada, saida, "ok")
        entrada = saida
    fazendo.terminar(store, AGENTE, "ok")
    return pedido


def parados(store: Store, desde: float) -> list[dict]:
    """Uma linha do cartão 'Por que parou' por pedido de clone que falhou desde `desde`: a fase e a razão."""
    store.x(ESQUEMA)
    return [{"alvo": f"clone #{r['pedido']}", "tipo": "parado", "razao": f"fase {r['fase']}: {r['saida']}"[:200], "em": r["em"], "resolvido": False}
            for r in store.q("SELECT pedido, fase, saida, em FROM clone_checkpoints WHERE estado='falha' AND em>=? ORDER BY id DESC", (desde,))]
