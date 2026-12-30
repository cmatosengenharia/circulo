"""Um PR aberto por pedido (porte do rascunho único por app do Git Sync do ToolJet; lida só a documentação:
https://docs.tooljet.com/docs/gitsync e https://docs.tooljet.com/docs/beta/branching-and-pr/).

O kv `pedidos_abertos` guarda pedido (item do roteiro) → branch e PR aberto. `abrir` é a porta de
`developer.GitHubComConvencoes.create_pr`: com um PR aberto para o pedido, o commit novo entra na branch dele e o PR
ganha um comentário, sem abrir outro; a branch que sumiu do remoto é recriada e o motivo fica na entrada. A entrada
sai quando a tabela prs (gravada pelo gate de merge) dá o PR como mergeado ou fechado."""
from __future__ import annotations

import time
from pathlib import Path

from . import estados

KV = "pedidos_abertos"


def tabela(s) -> dict:
    """pedido → {branch, pr, motivo, em}, sem as entradas cujo PR já foi mergeado ou fechado."""
    todos = s.get(KV) or {}
    vivos = {k: v for k, v in todos.items() if not s.one("SELECT 1 FROM prs WHERE number=? AND status!=?", (v["pr"], estados.ABERTO))}
    if len(vivos) != len(todos):
        s.set(KV, vivos)
    return vivos


def acertar_prs(s) -> None:
    """A linha do PR reaproveitado volta a apontar para a branch dele (o Developer grava a branch da execução)."""
    for e in tabela(s).values():
        s.x("UPDATE prs SET branch=? WHERE number=? AND status=? AND branch!=?", (e["branch"], e["pr"], estados.ABERTO, e["branch"]))


def _reaproveitar(s, gh, repo: Path, pedido: int, head: str) -> int | None:
    from .self_dev import _git
    e = tabela(s).get(str(pedido))
    if not e or head == e["branch"]:
        return e["pr"] if e else None
    if estados.resolver(gh.pr_state(e["pr"]).get("state")) != estados.ABERTO:
        s.set(KV, {k: v for k, v in tabela(s).items() if k != str(pedido)})
        return None
    branch, novo, motivo = e["branch"], head, ""
    if _git(["ls-remote", "--heads", "origin", branch], repo, check=False):
        _git(["fetch", "origin", branch], repo)
        nome, email, msg = _git(["log", "-1", "--format=%an%n%ae%n%B", head], repo).split("\n", 2)
        novo = _git(["-c", f"user.name={nome}", "-c", f"user.email={email}", "commit-tree", f"{head}^{{tree}}",
                     "-p", f"origin/{branch}", "-p", f"{head}^", "-m", msg], repo)
    else:
        motivo = f"a branch {branch} sumiu do remoto e foi recriada a partir de {head}"
    _git(["push", "origin", f"{novo}:refs/heads/{branch}"], repo)
    _git(["push", "origin", "--delete", head], repo, check=False)
    gh._req("POST", f"/issues/{e['pr']}/comments",
            {"body": f"Nova execução do pedido #{pedido}: o commit entrou nesta branch, sem abrir outro PR."
                     + (f" Motivo registrado: {motivo}." if motivo else "")})
    s.set(KV, {**tabela(s), str(pedido): {**e, "motivo": motivo, "em": time.time()}})
    return e["pr"]


def abrir(s, gh, repo: Path | None, pedido: int | None, head: str, criar) -> int:
    """O PR do pedido: o que já está aberto, com o commit de `head` na branch dele, ou o que `criar()` abre agora."""
    if repo is None or pedido is None:
        return criar()
    pr = _reaproveitar(s, gh, repo, pedido, head)
    if pr is None:
        pr = criar()
        s.set(KV, {**tabela(s), str(pedido): {"branch": head, "pr": pr, "motivo": "", "em": time.time()}})
    return pr
