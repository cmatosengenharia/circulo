"""Trilha de decisões só de acréscimo: a retomada pós-reinício nunca reaplica o que já foi decidido.

Técnica de dsh-Go (docs/architecture.md), reimplementada: cada decisão (mesclar, descartar) entra com um `event_id`
único e um `seq` contíguo; o banco recusa reescrever ou apagar linha. Na retomada, `retomar` devolve os event_ids já
aplicados (quem decide pula esses); com buraco na sequência não adivinha: marca 'investigar' e devolve None.
"""
from __future__ import annotations

import time

KV = "trilha_decisoes"            # {"estado": "ok" | "investigar", "ultimo_contiguo", "faltam"}
ESQUEMA = (
    "CREATE TABLE IF NOT EXISTS trilha_decisoes (seq INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, "
    "decisao TEXT NOT NULL, detalhe TEXT NOT NULL, em REAL NOT NULL)",
    "CREATE TRIGGER IF NOT EXISTS trilha_decisoes_sem_update BEFORE UPDATE ON trilha_decisoes "
    "BEGIN SELECT RAISE(ABORT, 'trilha_decisoes é só de acréscimo'); END",
    "CREATE TRIGGER IF NOT EXISTS trilha_decisoes_sem_delete BEFORE DELETE ON trilha_decisoes "
    "BEGIN SELECT RAISE(ABORT, 'trilha_decisoes é só de acréscimo'); END",
)


def _esquema(store) -> None:
    for sql in ESQUEMA:
        store.x(sql)


def acrescentar(store, event_id: str, decisao: str, detalhe: str) -> bool:
    """Grava a decisão no próximo seq. False = esse event_id já estava na trilha (nada é gravado)."""
    _esquema(store)
    return store.run("INSERT OR IGNORE INTO trilha_decisoes(seq,event_id,decisao,detalhe,em) "
                     "SELECT COALESCE(MAX(seq),0)+1,?,?,?,? FROM trilha_decisoes", (event_id, decisao, detalhe[:600], time.time())) == 1


def retomar(store) -> set[str] | None:
    """Os event_ids já aplicados. None = falta seq no meio da trilha: fica 'investigar' no kv e ninguém decide."""
    _esquema(store)
    linhas = store.q("SELECT seq, event_id FROM trilha_decisoes ORDER BY seq")
    seqs = {r["seq"] for r in linhas}
    faltam = [n for n in range(1, max(seqs, default=0) + 1) if n not in seqs]
    store.set(KV, {"estado": "investigar" if faltam else "ok", "ultimo_contiguo": faltam[0] - 1 if faltam else len(linhas), "faltam": faltam[:20]})
    return None if faltam else {r["event_id"] for r in linhas}


__all__ = ["KV", "acrescentar", "retomar"]
