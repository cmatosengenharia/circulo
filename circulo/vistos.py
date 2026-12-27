"""Deduplicação por chave canônica antes de gastar LLM. Técnica de ai-job-search (tools/job_key.py: make_key;
tools/scrape_state.py: select e store).

O mesmo pedido volta com outra caixa, pontuação, acento ou número de versão/PR e passava por novo: a técnica do
Pesquisador virava um segundo item e a pergunta do Questionador, um segundo modelo. `chave_canonica` tira o que varia;
`select` devolve só os candidatos cuja chave não está no histórico `<dados>/vistos.json` ({chave: {titulo, status}});
`store` grava os aceitos. O histórico guarda os itens do backlog e as perguntas já vistos.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .decision import norm

ARQUIVO = "vistos.json"
_VERSAO_OU_PR = re.compile(r"(?:\bpr\s*)?#\d+|\bv\d+(?:\.\d+)*\b")


def chave_canonica(titulo: str, repo: str = "", url: str = "") -> str:
    """Minúsculas sem acento (NFKD), sem versão (v1.2.0) nem PR (#523) e sem pontuação; os outros números ficam.
    Repo e url entram quando existem."""
    partes = (re.sub(r"[\W_]+", " ", _VERSAO_OU_PR.sub(" ", norm(p or ""))).strip() for p in (titulo, repo, url))
    return "|".join(p for p in partes if p)


def _chave(c: dict) -> str:
    return chave_canonica(c.get("titulo", ""), c.get("repo", ""), c.get("url", ""))


def _ler(pasta: Path) -> dict:
    try:
        return json.loads((Path(pasta) / ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def select(pasta: Path, candidatos: list[dict]) -> list[dict]:
    """Os candidatos ({titulo, repo, url}) que ainda não estão no histórico, sem repetição dentro da própria lista."""
    vistas, novos = set(_ler(pasta)), []
    for c in candidatos:
        if (k := _chave(c)) not in vistas:
            vistas.add(k)
            novos.append(c)
    return novos


def store(pasta: Path, itens: list[dict], status: str = "pendente") -> None:
    """Grava os itens no histórico; o status do próprio item (o do backlog) vale mais que o padrão."""
    historico = _ler(pasta)
    for c in itens:
        historico[_chave(c)] = {"titulo": c.get("titulo", ""), "status": c.get("status") or status}
    arquivo = Path(pasta) / ARQUIVO
    temp = arquivo.with_name(ARQUIVO + ".tmp")
    temp.write_text(json.dumps(historico, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, arquivo)
