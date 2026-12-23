"""Etapas nomeadas de cada pedido: planejar, construir, checar, e o fim (concluído ou travado). Técnica das etapas
nomeadas do ToolJet AI (Build e Check depois do plano), reimplementada a partir da documentação pública.

Cada ponto do loop que termina uma etapa chama `registrar_etapa` com o item do roteiro: o item gravado pelo Planejador
(`roadmap.gravar_item`) entra em planejar; entregue ao Developer (`fatiador.proximo`), em construir; na revisão antes
do PR (`revisor.antes_do_pr`), em checar; o veredito do gate (`revisor.revisar`) o conclui ou o trava. O evento
'travado' guarda a etapa em que o pedido parou e a razão. O quadro da Equipe ao vivo lê `atual`: a etapa de agora e o
tempo em cada uma.
"""
from __future__ import annotations

import time
from enum import Enum

from .caminho import _dur
from .state import Store


class Etapa(str, Enum):
    PLANEJAR = "planejar"
    CONSTRUIR = "construir"
    CHECAR = "checar"
    CONCLUIDO = "concluido"
    TRAVADO = "travado"


ESQUEMA = f"""CREATE TABLE IF NOT EXISTS etapas_pedido (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pedido_id INTEGER NOT NULL,
  etapa TEXT NOT NULL CHECK (etapa IN ({",".join(repr(e.value) for e in Etapa)})),
  parou_em TEXT,
  motivo TEXT NOT NULL DEFAULT '',
  em REAL NOT NULL
)"""


def registrar_etapa(store: Store, pedido_id: int, etapa: Etapa, motivo: str = "") -> None:
    """O pedido entrou em `etapa` agora. Repetir a etapa em que ele já está não grava nada (o gate devolve o mesmo
    veredito a cada giro); 'travado' guarda a etapa em que o pedido estava."""
    etapa = Etapa(etapa)
    store.x(ESQUEMA)
    ultimo = store.one("SELECT etapa FROM etapas_pedido WHERE pedido_id=? ORDER BY id DESC LIMIT 1", (pedido_id,))
    if ultimo and ultimo["etapa"] == etapa.value:
        return
    store.x("INSERT INTO etapas_pedido(pedido_id,etapa,parou_em,motivo,em) VALUES(?,?,?,?,?)",
            (pedido_id, etapa.value, ultimo["etapa"] if ultimo and etapa is Etapa.TRAVADO else None, str(motivo)[:300], time.time()))


def atual(store: Store, pedidos: list[int]) -> dict[int, dict]:
    """Por pedido com evento: a etapa de agora ('rotulo': 'checar', 'travado em checar'), a razão, os eventos em ordem,
    os segundos somados em cada etapa de trabalho e a linha pronta para o cartão ('resumo')."""
    store.x(ESQUEMA)
    agora, out = time.time(), {}
    for r in store.q(f"SELECT pedido_id, etapa, parou_em, motivo, em FROM etapas_pedido WHERE pedido_id IN ({','.join('?' * len(pedidos))}) ORDER BY id",
                     pedidos):
        out.setdefault(r["pedido_id"], []).append(dict(r))
    for pedido, eventos in out.items():
        duracao: dict[str, int] = {}
        for e, seguinte in zip(eventos, [*eventos[1:], {"em": agora}], strict=True):
            if e["etapa"] not in (Etapa.CONCLUIDO.value, Etapa.TRAVADO.value):
                duracao[e["etapa"]] = duracao.get(e["etapa"], 0) + int(seguinte["em"] - e["em"])
        u = eventos[-1]
        rotulo = f"travado em {u['parou_em']}" if u["parou_em"] else u["etapa"]
        resumo = " · ".join([f"{rotulo} há {_dur(agora - u['em'])}" + (f": {u['motivo']}" if u["etapa"] == Etapa.TRAVADO.value and u["motivo"] else ""),
                             *(f"{etapa} {_dur(s)}" for etapa, s in duracao.items())])
        out[pedido] = {"etapa": u["etapa"], "rotulo": rotulo, "motivo": u["motivo"], "desde": u["em"], "eventos": eventos,
                       "duracao_s": duracao, "resumo": resumo}
    return out
