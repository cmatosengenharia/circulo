"""Vocabulário único de status de PR, com aliases e ranking (porte de career-ops: `templates/states.yml` define os
estados canônicos e `dedup-tracker.mjs` o `STATUS_RANK`; https://github.com/career-ops-hq/career-ops).

Todo texto de estado (o da tabela prs e o que o GitHub devolve) resolve aqui para um id canônico. O ranking põe o PR
fechado sem merge abaixo do aberto e o mergeado no topo; texto desconhecido tem rank 0 e nunca conta como avançado.
A carga do módulo confere que todo id do ranking existe no vocabulário e falha antes de qualquer decisão se não existir."""
from __future__ import annotations

ABERTO, FECHADO, MERGEADO = "aberto", "fechado", "mergeado"

VOCABULARIO = (
    {"id": ABERTO, "rotulo": "Aberto", "aliases": ("open",)},
    {"id": FECHADO, "rotulo": "Fechado sem merge", "aliases": ("closed",)},
    {"id": MERGEADO, "rotulo": "Mergeado", "aliases": ("merged",)},
)
RANK = {FECHADO: 1, ABERTO: 2, MERGEADO: 3}


def validar_vocabulario(vocabulario=VOCABULARIO, rank=RANK) -> dict[str, str]:
    """Mapa texto → id canônico; ValueError se o ranking cita id que o vocabulário não tem."""
    fora = sorted(set(rank) - {e["id"] for e in vocabulario})
    if fora:
        raise ValueError(f"ranking cita status fora do vocabulário: {', '.join(fora)}")
    return {t: e["id"] for e in vocabulario for t in (e["id"], *e["aliases"])}


_MAPA = validar_vocabulario()


def resolver(texto) -> str | None:
    return _MAPA.get(str(texto or "").strip().casefold())


def rank(texto) -> int:
    return RANK.get(resolver(texto), 0)


def avancado(texto) -> bool:
    """Passou do PR aberto: só o mergeado."""
    return rank(texto) > RANK[ABERTO]
