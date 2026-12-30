"""Deduplicação por chave canônica antes de gastar LLM. Técnica de ai-job-search (tools/job_key.py: make_key;
tools/scrape_state.py: select e store).

O mesmo pedido volta com outra caixa, pontuação, acento ou número de versão/PR e passava por novo: a técnica do
Pesquisador virava um segundo item e a pergunta do Questionador, um segundo modelo. `chave_canonica` tira o que varia;
`select` devolve só os candidatos cuja chave não está no histórico `<dados>/vistos.json` ({chave: {titulo, status}});
`store` grava os aceitos. O histórico guarda os itens do backlog e as perguntas já vistos.

Segunda etapa, de career-ops (dedup-tracker.mjs: roleMatch): mesma chave não basta para fundir. `pode_fundir` veta par
com ID de pedido diferente, título diferente depois de só minúsculas e espaços, ou estado avançado; `fundir` mantém os
dois quando há veto (aviso no log com o motivo) e, sem veto, fica o de maior prioridade com as notas do outro.
"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

from .decision import norm

log = logging.getLogger(__name__)

ARQUIVO = "vistos.json"
AVANCADOS = frozenset({"em_andamento", "parcial", "feito", "mergeado"})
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
    _gravar(pasta, historico)


def _gravar(pasta: Path, historico: dict) -> None:
    arquivo = Path(pasta) / ARQUIVO
    temp = arquivo.with_name(ARQUIVO + ".tmp")
    temp.write_text(json.dumps(historico, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, arquivo)


def pode_fundir(a: dict, b: dict) -> tuple[bool, str]:
    """(True, "") quando nenhum veto dispara; senão (False, motivo). Comparação só com minúsculas e espaços."""
    for campo, nome in (("pedido_id", "IDs de pedido diferentes"), ("titulo", "títulos diferentes")):
        va, vb = (" ".join(str(c.get(campo) or "").lower().split()) for c in (a, b))
        if va and vb and va != vb:
            return False, f"{nome}: {va!r} e {vb!r}"
    for c in (a, b):
        if c.get("status") in AVANCADOS:
            return False, f"estado avançado ({c['status']}): os dois ficam"
    return True, ""


def fundir(pasta: Path, itens: list[dict], dry_run: bool = False) -> dict:
    """Plano de fusão dos itens ({id, titulo, status, pedido_id, prioridade, notas}) de mesma chave: `itens` (os que
    ficam), `fundidos` ({mantido, descartado}, por id) e `avisos` ({ids, motivo}, um por veto). Grava o histórico, com o
    item em estado avançado (senão o de maior prioridade) em cada chave; com `dry_run` só devolve o plano."""
    grupos: dict[str, list[dict]] = {}
    fundidos, avisos = [], []
    for c in itens:
        mantidos = grupos.setdefault(_chave(c), [])
        for i, m in enumerate(mantidos):
            ok, motivo = pode_fundir(m, c)
            if ok:
                fica, sai = (c, m) if (c.get("prioridade") or 0) > (m.get("prioridade") or 0) else (m, c)
                nota = f"fundido com #{sai.get('id')}" + (f": {sai['notas']}" if sai.get("notas") else "")
                mantidos[i] = {**fica, "notas": "; ".join(n for n in (fica.get("notas"), nota) if n)}
                fundidos.append({"mantido": fica.get("id"), "descartado": sai.get("id")})
                break
            avisos.append({"ids": [m.get("id"), c.get("id")], "motivo": motivo})
            log.warning("vistos: #%s e #%s têm a mesma chave e não foram fundidos: %s", m.get("id"), c.get("id"), motivo)
        else:
            mantidos.append(c)
    if not dry_run:
        historico = _ler(pasta)
        for k, mantidos in grupos.items():
            m = max(mantidos, key=lambda m: (m.get("status") in AVANCADOS, m.get("prioridade") or 0))
            historico[k] = {"titulo": m.get("titulo", ""), "status": m.get("status") or "pendente",
                            **({"notas": m["notas"]} if m.get("notas") else {})}
        _gravar(pasta, historico)
    return {"itens": [m for mantidos in grupos.values() for m in mantidos], "fundidos": fundidos, "avisos": avisos}
