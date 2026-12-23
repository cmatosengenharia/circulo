"""Registro de uso por chamada ao modelo, com custo estimado, num banco separado do principal (`<dados>/uso.db`).

Técnica do new-api (usage logs com banco de logs à parte, LOG_SQL_DSN), reimplementada: `medir` envolve a chamada e
grava uma linha por chamada, inclusive a que falha; o custo sai de `precos.json` (US$ por milhão de tokens: entrada,
saída e leitura de cache, da tabela pública do provedor em 22/12/2026; `acima_de` troca o preço quando o prompt passa
do tamanho). Modelo fora da tabela fica sem custo (NULL), nunca zero. `por_pedido` agrega o 'Custo do pedido'
(`circulo uso`); o pedido é a missão (projects.id) que a chamada serve.

Técnica do sub2api (`responseModelBillingAdoptable`), reimplementada: quando o provedor responde com um modelo diferente
do pedido, o custo é recalculado pelo modelo reportado e só substitui o do modelo pedido se `custo_adotavel`; os dois
ficam na linha (`custo_base`, `custo_recalculado`), para auditoria. A terceira condição de lá (não trocar preço de canal
por preço global) não se aplica: aqui há uma tabela só.
"""
from __future__ import annotations

import functools
import json
import sqlite3
import threading
import time
from pathlib import Path

PRECOS: dict[str, dict] = json.loads(Path(__file__).with_name("precos.json").read_text(encoding="utf-8"))

TRAVA = threading.Lock()        # uma conexão por Store, escrita por várias threads do loop
SCHEMA = """CREATE TABLE IF NOT EXISTS uso (
  id INTEGER PRIMARY KEY, pedido_id INTEGER, papel TEXT NOT NULL, modelo TEXT NOT NULL,
  tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL, tokens_cache INTEGER NOT NULL,
  custo_estimado REAL, duracao_ms INTEGER NOT NULL, resultado TEXT NOT NULL, em REAL NOT NULL,
  custo_base REAL, custo_recalculado REAL
)"""


def do(store) -> sqlite3.Connection:
    """O banco de uso do Store: um arquivo ao lado do principal (em memória se o principal for)."""
    if not hasattr(store, "uso_db"):
        principal = getattr(store, "path", ":memory:")
        caminho = ":memory:" if principal == ":memory:" else str(Path(principal).with_name("uso.db"))
        store.uso_db = sqlite3.connect(caminho, isolation_level=None, check_same_thread=False, timeout=30.0)
        store.uso_db.row_factory = sqlite3.Row
        store.uso_db.execute(SCHEMA)
        tem = {c["name"] for c in store.uso_db.execute("PRAGMA table_info(uso)")}
        for coluna in ("custo_base", "custo_recalculado"):
            if coluna not in tem:
                store.uso_db.execute(f"ALTER TABLE uso ADD COLUMN {coluna} REAL")
    return store.uso_db


def custo(modelo: str, tokens_in: int, tokens_out: int, tokens_cache: int) -> float | None:
    p = PRECOS.get(modelo)
    if p is None:
        return None
    faixa = p.get("acima_de")
    if faixa and tokens_in + tokens_cache > faixa["tokens"]:
        p = faixa
    return (tokens_in * p["entrada"] + tokens_out * p["saida"] + tokens_cache * p["cache"]) / 1_000_000


def custo_adotavel(base: float | None, novo: float | None) -> bool:
    """O custo recalculado só troca o base se os dois existem, ele não é maior e não zera um valor positivo."""
    return base is not None and novo is not None and novo <= base and not (novo == 0 and base > 0)


def medir(store, pedido_id: int | None, papel: str, modelo: str):
    """Decorador da chamada ao modelo (devolve LLMResult): grava uma linha de uso por chamada; a falha grava e segue."""
    def decorar(chamar):
        @functools.wraps(chamar)
        def medida(*a, **k):
            t0 = time.time()
            tin = tout = cache = 0
            resultado, valor = "ok", 0.0
            base, novo = 0.0, None
            try:
                out = chamar(*a, **k)
                tin, tout, cache = out.entrada + out.cache_escrito, out.saida, out.cache_lido
                valor = base = custo(modelo, tin, tout, cache)
                if out.model != modelo:
                    novo = custo(out.model, tin, tout, cache)
                    if custo_adotavel(base, novo):
                        valor = novo
                return out
            except Exception as exc:
                resultado = f"falha: {type(exc).__name__}"
                raise
            finally:
                with TRAVA:
                    do(store).execute(
                        "INSERT INTO uso(pedido_id,papel,modelo,tokens_in,tokens_out,tokens_cache,custo_estimado,duracao_ms,"
                        "resultado,em,custo_base,custo_recalculado) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (pedido_id, papel, modelo, tin, tout, cache, valor, int((time.time() - t0) * 1000), resultado, time.time(),
                         base, novo))
        return medida
    return decorar


def por_pedido(db: sqlite3.Connection, limite: int = 10) -> list[dict]:
    """Uma linha por pedido, do uso mais recente ao mais antigo: chamadas, falhas, tokens, custo (None se nenhuma
    chamada tem preço), chamadas sem preço e o custo por papel."""
    pedidos: dict[int, dict] = {}
    for r in db.execute(
            "SELECT pedido_id, papel, COUNT(*) n, SUM(resultado!='ok') falhas, SUM(tokens_in) tin, SUM(tokens_out) tout, "
            "SUM(tokens_cache) cache, SUM(custo_estimado) custo, SUM(custo_estimado IS NULL) sem_preco, MAX(em) em "
            "FROM uso WHERE pedido_id IS NOT NULL GROUP BY pedido_id, papel ORDER BY papel"):
        p = pedidos.setdefault(r["pedido_id"], {"pedido_id": r["pedido_id"], "chamadas": 0, "falhas": 0, "tokens_in": 0,
                                                "tokens_out": 0, "tokens_cache": 0, "custo": None, "sem_preco": 0,
                                                "por_papel": {}, "em": 0.0})
        p["chamadas"] += r["n"]
        p["falhas"] += r["falhas"]
        p["tokens_in"] += r["tin"]
        p["tokens_out"] += r["tout"]
        p["tokens_cache"] += r["cache"]
        p["sem_preco"] += r["sem_preco"]
        p["em"] = max(p["em"], r["em"])
        if r["custo"] is not None:
            p["custo"] = (p["custo"] or 0.0) + r["custo"]
            p["por_papel"][r["papel"]] = r["custo"]
    return sorted(pedidos.values(), key=lambda p: -p["em"])[:limite]


def _usd(v: float | None) -> str:
    return "—" if v is None else f"US$ {v:.4f}".replace(".", ",")


def texto(ps: list[dict]) -> str:
    """O relatório do `circulo uso`: custo estimado por pedido, com o custo de cada papel; falha e falta de preço vêm escritas."""
    return "\n".join([f"Custo do pedido ({len(ps)} com uso registrado; estimado pela tabela de preços)"] + [
        f"- pedido #{p['pedido_id']}: {_usd(p['custo'])} · {p['chamadas']} chamada(s) · entrada {p['tokens_in']} · saída "
        f"{p['tokens_out']} · cache {p['tokens_cache']}" + "".join(f" · {papel} {_usd(v)}" for papel, v in p["por_papel"].items())
        + (f" · {p['falhas']} falha(s)" if p["falhas"] else "") + (f" · {p['sem_preco']} sem preço" if p["sem_preco"] else "")
        for p in ps])
