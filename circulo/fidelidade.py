"""Eval de fidelidade dos checks de saída (porte de evals/score_fidelity.py do caveman, github.com/JuliusBrussee/caveman).

fidelidade.json tem, por caso, o check e uma saída aprovada e uma reprovada conhecidas. `falhas` roda cada check sobre
as duas, sem LLM: check que rejeita a aprovada é estrito demais, check que aceita a reprovada é frouxo demais.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import lacunas, tecnicas, validador

ARQUIVO = Path(__file__).with_name("fidelidade.json")
CHECKS = {                                                  # texto -> o check aceita
    "lacunas": lambda t: lacunas.checar(t)[0],
    "resposta_direta": lambda t: tecnicas.resposta_direta(t)[0],
    "veredito": lambda t: bool((validador.veredito_de(t) or {}).get("aprovado")),
    "lixo": lambda t: not validador.PADRAO_LIXO.match(t),
    "dispensa": lambda t: validador.por_nivel({"revisao": ["problema do revisor"]}, t)["aprovado"],
}


def casos() -> list[dict]:
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))["casos"]


def falhas(lista: list[dict] | None = None) -> list[str]:
    out = []
    for i, caso in enumerate(casos() if lista is None else lista):
        nome = f"caso {i} ({caso.get('check')})"
        check = CHECKS.get(caso.get("check"))
        if check is None or "aprovada" not in caso or "reprovada" not in caso:
            out.append(f"{nome}: precisa de check conhecido, aprovada e reprovada")
            continue
        if not check(caso["aprovada"]):
            out.append(f"{nome}: rejeitou a aprovada")
        if check(caso["reprovada"]):
            out.append(f"{nome}: aceitou a reprovada")
    return out
