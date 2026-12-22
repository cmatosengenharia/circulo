"""Indicador de uso de contexto (LibreChat, token usage): janela usada, tokens e custo estimado por agente e por PR.

Só lê llm_calls. A janela usada é a da última chamada com o uso separado (entrada + cache); os tokens e o custo somam
a sessão do agente (a última hora) ou as chamadas do item do PR (ligadas pelo título, como em custo.py). A chamada sem
o uso separado (o Claude Code do Developer grava só o total) entra no custo como entrada e fica fora da janela.
O custo é estimado pela tabela PRECOS; `precos_tokens` no kv troca ou acrescenta linhas.
"""
from __future__ import annotations

import time

JANELA = 200_000                    # orçamento de contexto gravado em cada chamada quando quem chama não informa outro
PRECOS = {"opus": (5.0, 25.0), "sonnet": (3.0, 15.0), "haiku": (1.0, 5.0)}   # US$ por milhão de tokens (entrada, saída), pelo trecho do nome do modelo
SESSAO_S = 3600
SEMANA_S = 7 * 86400
COLUNAS = "modelo, tokens, tokens_entrada, tokens_saida, cache_lido, cache_escrito, orcamento_contexto, entrada"


def cor(usado: int, orcamento: int) -> str:
    fracao = usado / orcamento
    return "vermelho" if fracao > 0.85 else "amarelo" if fracao > 0.5 else "verde"


def _soma(store, chamadas) -> dict:
    precos = PRECOS | (store.get("precos_tokens") or {})
    entrada = saida = 0
    custo = 0.0
    for c in chamadas:
        e = int(c["tokens"] or 0) if c["tokens_entrada"] is None else int(c["tokens_entrada"])
        s = int(c["tokens_saida"] or 0)
        pe, ps = next((p for trecho, p in precos.items() if trecho in c["modelo"]), precos["sonnet"])
        entrada, saida, custo = entrada + e, saida + s, custo + (e * pe + s * ps) / 1e6
    return {"tokens_entrada": entrada, "tokens_saida": saida, "custo_usd": round(custo, 4)}


def uso_contexto(store, agente: str) -> dict | None:
    """{usado, orcamento, pct, cor, tokens_entrada, tokens_saida, custo_usd} do papel na última hora; None sem chamada."""
    chamadas = store.q(f"SELECT {COLUNAS} FROM llm_calls WHERE papel=? AND created_at>=? ORDER BY id", (agente, time.time() - SESSAO_S))
    if not chamadas:
        return None
    janela = {"usado": None, "orcamento": None, "pct": None, "cor": None}
    medida = next((c for c in reversed(chamadas) if c["tokens_entrada"] is not None), None)
    if medida:
        usado = int(medida["tokens_entrada"]) + int(medida["cache_lido"] or 0) + int(medida["cache_escrito"] or 0)
        orcamento = int(medida["orcamento_contexto"] or JANELA)
        janela = {"usado": usado, "orcamento": orcamento, "pct": round(100 * usado / orcamento), "cor": cor(usado, orcamento)}
    return janela | _soma(store, chamadas)


def custo_prs(store, agora: float | None = None) -> dict:
    """{prs: [{pr, tokens_entrada, tokens_saida, custo_usd}], custo_por_pr}: os PRs mergeados em 7 dias e a média deles."""
    from .custo import PREFIXO_ESTUDO, PREFIXO_TITULO
    prs = store.q("SELECT p.number, r.titulo, r.created_at FROM prs p JOIN roadmap r ON r.id=p.item_id "
                  "WHERE p.status='mergeado' AND p.updated_at>=? ORDER BY p.number", ((agora or time.time()) - SEMANA_S,))
    por_titulo: dict[str, list] = {}
    for c in store.q(f"SELECT {COLUNAS} FROM llm_calls WHERE created_at>=?", (min((p["created_at"] for p in prs), default=0),)) if prs else ():
        por_titulo.setdefault(PREFIXO_ESTUDO.sub("", PREFIXO_TITULO.sub("", c["entrada"] or "")), []).append(c)
    linhas = [{"pr": p["number"]} | _soma(store, por_titulo.get(p["titulo"], ())) for p in prs]
    return {"prs": linhas, "custo_por_pr": round(sum(x["custo_usd"] for x in linhas) / len(linhas), 4) if linhas else None}
