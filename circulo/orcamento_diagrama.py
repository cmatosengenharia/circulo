"""Orçamento de layout do diagrama: teto de nós e de setas por tipo; acima dele o grafo é dividido em visão geral
(os nós de maior grau) e detalhe, em vez de virar um desenho ilegível."""
from collections import Counter

LIMITES = {"fluxo": {"nos": 9, "setas": 12}, "raias": {"nos": 5, "setas": 12}, "entidades": {"nos": 8, "setas": 12}}


def orcar(nos: list[str], arestas: list[tuple[str, str]], tipo: str = "fluxo") -> dict:
    """{'veredito': 'ok' | 'dividir', 'partes': [[nó, ...], ...]}: a primeira parte é a visão geral, as outras o
    detalhe. Cada parte cabe no teto do tipo, contando só as setas entre os nós dela. `arestas` traz um par por
    seta desenhada: duas setas entre os mesmos nós são dois pares."""
    teto, setas = LIMITES[tipo], arestas
    if len(nos) <= teto["nos"] and len(setas) <= teto["setas"]:
        return {"veredito": "ok", "partes": [list(nos)]}
    grau = Counter(n for par in setas for n in par)
    fila, partes = sorted(nos, key=lambda n: (-grau[n], n)), []
    while fila:
        parte: list[str] = []
        for n in fila:
            if len(parte) < teto["nos"] and sum(a in (*parte, n) and b in (*parte, n) for a, b in setas) <= teto["setas"]:
                parte.append(n)
        partes.append(parte)
        fila = [n for n in fila if n not in parte]
    return {"veredito": "dividir", "partes": partes}
