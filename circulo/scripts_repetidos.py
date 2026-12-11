"""'Congelar código repetido em script' (awesome-claude-skills, skill-creator Step 2): o trecho que o Developer
reescreve em tarefas repetidas vai para scripts/ e passa a ser chamado pelo caminho, sem entrar no contexto.

Bloco = sequência de linhas adicionadas (+) seguidas num diff, normalizada sem espaços nem comentários '#' e sem
linhas vazias; com MIN_LINHAS ou mais, o hash dela é comparado entre PRs. O mesmo hash em 2 ou mais PRs é candidato.
"""
from __future__ import annotations

import hashlib
import re

from .roadmap import gravar_medido

MIN_LINHAS = 3
_COMENTARIO = re.compile(r"\s+#.*$|^#.*$")


def _normal(linha: str) -> str:
    return "".join(_COMENTARIO.sub("", linha.strip()).split())


def _hashes(diff: str) -> set[str]:
    out, bloco = set(), []
    for linha in diff.splitlines() + [""]:
        if linha.startswith("+") and not linha.startswith("+++"):
            if n := _normal(linha[1:]):
                bloco.append(n)
            continue
        if len(bloco) >= MIN_LINHAS:
            out.add(hashlib.sha1("\n".join(bloco).encode()).hexdigest())
        bloco = []
    return out


def candidatos(diffs: dict[str, str]) -> list[dict]:
    """{hash, prs} de cada bloco que aparece em 2 ou mais PRs; `diffs` é {caminho do PR: diff}."""
    prs: dict[str, list[str]] = {}
    for pr, diff in diffs.items():
        for h in _hashes(diff):
            prs.setdefault(h, []).append(pr)
    return [{"hash": h, "prs": sorted(p)} for h, p in sorted(prs.items()) if len(p) >= 2]


def abrir_itens(store, diffs: dict[str, str]) -> list[int]:
    """Um item 'extrair para scripts/' por candidato ainda não aberto; devolve os ids criados."""
    ids = []
    for c in candidatos(diffs):
        chave = f"scripts:{c['hash'][:12]}"
        if store.one("SELECT 1 FROM perguntas WHERE chave=?", (chave,)):
            continue
        prs = ", ".join(c["prs"])
        ids.append(gravar_medido(
            store, "developer", chave, f"Extrair para scripts/ o bloco repetido em {len(c['prs'])} PRs",
            f"O mesmo bloco foi reescrito em {prs}. Salve-o em scripts/ e chame o script pelo caminho, sem reescrevê-lo.",
            f"hash {c['hash']} em {prs}"))
    return ids
