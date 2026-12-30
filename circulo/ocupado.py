"""Resultado de negócio separado da quebra (regra do 'busy' de dsh-Go, reimplementada sem o código de lá).

Um pedido que chega para um repositório cliente enquanto o Fabricante executa outro pedido dele não entra na fila em
silêncio: volta `Resultado(ok=False, motivo='ocupado', retentavel=True)` e o arquivo fica na caixa para o próximo
giro. A recusa é um valor devolvido e nunca passa por `Licoes.verificar`, então não vira lição; só a exceção
('quebrou') passa, e a mesma quebra reforça a mesma lição.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

OCUPADO, QUEBROU = "ocupado", "quebrou"
PONTO = "caixa:repo"
KV = "caixa_ocupados"             # {arquivo: {"projeto", "detalhe", "em"}}: os pedidos que a caixa recusou no último giro


@dataclass(frozen=True)
class Resultado:
    ok: bool
    motivo: str = ""              # "" | OCUPADO | QUEBROU
    retentavel: bool = False
    detalhe: str = ""
    pedido: int | None = None


def em_curso(store, pid: int) -> int | None:
    """O pedido do repositório que o Fabricante já começou e não terminou: com tentativa gasta ou sessão aberta e ainda
    na fila dele, ou com PR à espera do merge. Pedido aberto que ninguém pegou é fila, não execução."""
    from .fabricante import KV_PRS, KV_WIP, MAX_TENTATIVAS
    wip = store.get(KV_WIP) or {}
    for r in store.q("SELECT id FROM pedidos_repo WHERE projeto_id=? AND status IN ('aberto','vermelho') ORDER BY id", (pid,)):
        w = wip.get(str(r["id"]))
        if w and int(w.get("tentativas", 0)) < MAX_TENTATIVAS:
            return r["id"]
    return next((int(n) for n, pr in sorted((store.get(KV_PRS) or {}).items()) if pr.get("projeto_id") == pid), None)


def receber(store, pid: int, texto: str, raiz: Path, arquivo: str) -> Resultado:
    """Entrega o pedido ao repositório cliente, a menos que ele já tenha um pedido em execução."""
    from . import repo_cliente
    if (n := em_curso(store, pid)) is not None:
        return Resultado(False, OCUPADO, True, f"o pedido {n} deste repositório ainda está em execução")
    try:
        return Resultado(True, pedido=repo_cliente.receber(store, pid, texto, raiz)["id"])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        from .licoes import Licoes
        detalhe = f"{type(exc).__name__}: {exc}"
        Licoes(store).verificar(PONTO, False, sujeito=arquivo, motivo=detalhe)
        return Resultado(False, QUEBROU, False, detalhe[:300])


def anotar(store, recusados: dict[str, dict]) -> None:
    """Guarda os recusados deste giro para o console; quem já estava recusado mantém a hora da primeira recusa."""
    antes = store.get(KV) or {}
    agora = {a: antes.get(a) or r for a, r in recusados.items()}
    if agora != antes:
        store.set(KV, agora)


def parados(store, desde: float) -> list[dict]:
    """Linhas do cartão 'Por que parou': o pedido recusado por ocupado (recusa: reenviar resolve) e o que quebrou
    (parado: virou lição), como estados distintos."""
    quebrados = store.q("SELECT sujeito, motivo, created_at FROM verificacoes WHERE ponto=? AND ok=0 AND created_at>=? ORDER BY id DESC",
                        (PONTO, desde))
    return ([{"alvo": a, "tipo": "recusa", "razao": f"{OCUPADO}: {r['detalhe']}"[:200], "em": r["em"], "resolvido": False}
             for a, r in (store.get(KV) or {}).items()]
            + [{"alvo": r["sujeito"], "tipo": "parado", "razao": f"{QUEBROU}: {r['motivo']}"[:200], "em": r["created_at"], "resolvido": False}
               for r in quebrados])
