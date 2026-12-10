"""Exportar/importar a memória do loop (lições) entre repositórios, com a mescla por data de atualização do NextChat.

Cada lição tem id estável (`assinatura`) e `atualizado_em` (`updated_at`). `mesclar_memoria` une por id e fica com a
de maior `atualizado_em`; no empate vence o maior JSON canônico, então mesclar(a, b) == mesclar(b, a). O JSON leva
`versao` e um arquivo antigo passa por `migrar` antes da mescla, como o `createPersistStore` (versão + migração)."""
from __future__ import annotations

import json

VERSAO = 2


def _chave(licao: dict) -> tuple:
    return licao["atualizado_em"], json.dumps(licao, sort_keys=True, ensure_ascii=False, default=str)


def migrar(doc: dict) -> dict:
    """Versão 1 trazia as linhas cruas do banco (`assinatura`, `updated_at`); a 2 usa `id` e `atualizado_em`."""
    if int(doc.get("versao") or 1) < 2:
        licoes = [{**{k: v for k, v in x.items() if k not in ("assinatura", "updated_at")},
                   "id": x["assinatura"], "atualizado_em": x["updated_at"]} for x in doc.get("licoes", [])]
        doc = {**doc, "versao": 2, "licoes": licoes}
    return doc


def mesclar_memoria(local: dict, remoto: dict) -> dict:
    por_id: dict = {}
    for x in migrar(local)["licoes"] + migrar(remoto)["licoes"]:
        atual = por_id.get(x["id"])
        if atual is None or _chave(x) > _chave(atual):
            por_id[x["id"]] = x
    return {"versao": VERSAO, "licoes": [por_id[i] for i in sorted(por_id)]}


def exportar(store) -> dict:
    licoes = [{**{k: r[k] for k in r.keys() if k not in ("id", "assinatura", "updated_at")},
               "id": r["assinatura"], "atualizado_em": r["updated_at"]}
              for r in store.q("SELECT * FROM licoes ORDER BY assinatura")]
    return {"versao": VERSAO, "licoes": licoes}


def importar(store, doc: dict) -> int:
    """Mescla `doc` na memória local e grava só as lições em que o lado remoto venceu; devolve quantas mudaram."""
    local = exportar(store)
    antes = {x["id"]: x for x in local["licoes"]}
    colunas = {r["name"] for r in store.q("PRAGMA table_info(licoes)")} - {"id"}
    mudou = 0
    for x in mesclar_memoria(local, doc)["licoes"]:
        if antes.get(x["id"]) == x:
            continue
        linha = {k: v for k, v in x.items() if k in colunas} | {"assinatura": x["id"], "updated_at": x["atualizado_em"]}
        nomes = sorted(linha)
        store.x(f"INSERT INTO licoes({','.join(nomes)}) VALUES({','.join('?' * len(nomes))}) "
                f"ON CONFLICT(assinatura) DO UPDATE SET {','.join(f'{n}=excluded.{n}' for n in nomes)}",
                [linha[n] for n in nomes])
        mudou += 1
    return mudou
