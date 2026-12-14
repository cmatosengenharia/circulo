"""Reconciliação de contagem e bloco de procedência de uma coleta externa (database-lookup de K-Dense-AI/scientific-agent-skills).

Toda coleta declara quanto esperava, quanto recuperou e quanto filtrou de propósito; se esperado ≠ recuperado + filtrado
(a paginação parou cedo, a API cortou), o bloco sai 'incompleto' e `aceitar` recusa: "fail visible, not plausible".
"""
from __future__ import annotations

import time


def reconciliar(esperado: int, recuperado: int, filtrado: int, endpoint: str, parametros: dict, acesso: str | None = None) -> dict:
    """Bloco 'Retrieval Summary / Provenance': status 'completo' só quando esperado == recuperado + filtrado."""
    status = "completo" if esperado == recuperado + filtrado else "incompleto"
    procedencia = {"endpoint": endpoint, "parametros": parametros,
                   "acesso": acesso or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    texto = (f"Retrieval Summary: esperado {esperado}, recuperado {recuperado}, filtrado {filtrado} — {status}\n"
             f"Provenance: {endpoint} {parametros} (acesso {procedencia['acesso']})")
    return {"status": status, "esperado": esperado, "recuperado": recuperado, "filtrado": filtrado,
            "procedencia": procedencia, "texto": texto}


def paginar(ler_pagina, endpoint: str, parametros: dict, limite: int) -> dict:
    """Lê as páginas 1, 2, … (`ler_pagina(n) -> (total, itens)`) até juntar min(total, limite) itens. Erro de rede ou
    página vazia no meio param a coleta, e o bloco declara: {"itens", "reconciliacao"}. Erro já na 1ª página sobe."""
    itens, total, n = [], None, 0
    while total is None or len(itens) < min(total, limite):
        try:
            t, novos = ler_pagina(n + 1)
        except OSError:
            if total is None:
                raise
            break
        n += 1
        total = int(t) if total is None else total
        if not novos:
            break
        itens += novos
    itens = itens[:limite]
    return {"itens": itens, "reconciliacao": reconciliar(min(total, limite), len(itens), 0, endpoint, {**parametros, "paginas": n})}


def aceitar(resultado: dict) -> list:
    """Portão de saída do consumidor: devolve os itens só se a reconciliação da coleta saiu 'completo'."""
    bloco = resultado["reconciliacao"]
    if bloco["status"] != "completo":
        raise ValueError(bloco["texto"])
    return resultado["itens"]
