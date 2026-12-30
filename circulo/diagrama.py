"""Verificador de geometria dos diagramas em SVG (scripts/verify_geometry.py de diagram-design, reimplementado do
zero). Nó é o `<rect>` com medidas em número; seta é o `<line>`, `<polyline>` ou `<path>` de trechos retos (M, L, H, V)
com `marker-end`. Três regras, cada achado com a correção em px:
- sobreposicao: duas caixas se cobrem sem uma conter a outra; afaste o tanto coberto mais FOLGA_NOS.
- diagonal: trecho de seta que não é horizontal nem vertical; alinhe as pontas pelo menor dos dois desvios.
- atravessa: seta passa por dentro de caixa que não é origem nem destino; desvie até a borda mais FOLGA_DESVIO.
Só lê; `transform` não é aplicado e o SVG que não é XML (molde montado em JS) fica de fora.
`python -m circulo.diagrama <arquivo>...` imprime os achados e sai com 1 se houver algum."""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from itertools import combinations, pairwise
from pathlib import Path

FOLGA_NOS = 24      # px livres entre duas caixas depois de afastadas
FOLGA_DESVIO = 12   # px entre a seta desviada e a caixa que ela contornou
ENCOSTO = 1         # px de tolerância: seta que só encosta na borda está ligada à caixa, não a atravessa
ALVOS = (".svg", ".html")
DICA = {"sobreposicao": "afaste", "diagonal": "alinhe", "atravessa": "desvie"}
_SVG = re.compile(r"<svg\b.*?</svg>", re.S)
_NUMERO = re.compile(r"-?\d*\.?\d+(?:[eE]-?\d+)?")
_FORA_DO_DESENHO = ("defs", "marker", "clipPath", "mask", "symbol", "pattern")


def _tag(el) -> str:
    return el.tag.rsplit("}", 1)[-1]


def _visiveis(el):
    for filho in el:
        if _tag(filho) not in _FORA_DO_DESENHO:
            yield filho
            yield from _visiveis(filho)


def _numeros(el, *attrs) -> list[float] | None:
    try:
        return [float(el.get(a, 0)) for a in attrs]
    except ValueError:
        return None


def _pontos(el) -> list[tuple[float, float]]:
    """Os vértices da seta; vazio no que não é feito só de trechos retos em coordenada absoluta."""
    tag = _tag(el)
    if tag == "line":
        n = _numeros(el, "x1", "y1", "x2", "y2")
        return [(n[0], n[1]), (n[2], n[3])] if n else []
    if tag == "polyline":
        n = [float(x) for x in _NUMERO.findall(el.get("points", ""))]
        return list(zip(n[::2], n[1::2], strict=False))
    d = el.get("d", "")
    if tag != "path" or re.search(r"[A-DF-GI-KN-UW-Za-df-z]", d):
        return []
    pontos: list[tuple[float, float]] = []
    for cmd, args in re.findall(r"([MLHV])([^MLHV]*)", d):
        n = [float(x) for x in _NUMERO.findall(args)]
        if cmd in "ML":
            pontos += zip(n[::2], n[1::2], strict=False)
        elif pontos:
            pontos += [(x, pontos[-1][1]) if cmd == "H" else (pontos[-1][0], x) for x in n]
    return pontos


def _corte(p, q, x0, y0, x1, y1) -> tuple[float, float] | None:
    """O ponto médio do trecho de p→q que fica dentro da caixa, ou None se não entra nela."""
    t0, t1 = 0.0, 1.0
    for d, a, lo, hi in ((q[0] - p[0], p[0], x0, x1), (q[1] - p[1], p[1], y0, y1)):
        if d == 0:
            if not lo < a < hi:
                return None
        else:
            ta, tb = sorted(((lo - a) / d, (hi - a) / d))
            t0, t1 = max(t0, ta), min(t1, tb)
    if t0 >= t1:
        return None
    t = (t0 + t1) / 2
    return p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])


def _contem(a, b) -> bool:
    return a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]


def achados(svg: str) -> list[dict]:
    """[{regra, elementos, correcao_px}] do SVG: sobreposições, depois diagonais, depois travessias."""
    try:
        raiz = ET.fromstring(svg)
    except ET.ParseError:
        return []
    nos, setas = [], []
    for i, el in enumerate(_visiveis(raiz)):
        nome = el.get("id") or f"{_tag(el)}[{i}]"
        if _tag(el) == "rect":
            n = _numeros(el, "x", "y", "width", "height")
            if n and n[2] > 0 and n[3] > 0:
                nos.append((nome, (n[0], n[1], n[0] + n[2], n[1] + n[3])))
        elif (el.get("marker-end") or "marker-end" in el.get("style", "")) and len(p := _pontos(el)) > 1:
            setas.append((nome, p))
    sobre, diagonal, atravessa = [], [], []
    for (na, a), (nb, b) in combinations(nos, 2):
        dx, dy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        if dx > 0 and dy > 0 and not _contem(a, b) and not _contem(b, a):
            sobre.append({"regra": "sobreposicao", "elementos": [na, nb], "correcao_px": round(min(dx, dy) + FOLGA_NOS, 1)})
    for nome, p in setas:
        tortos = [min(abs(q[0] - o[0]), abs(q[1] - o[1])) for o, q in pairwise(p)
                  if abs(q[0] - o[0]) > ENCOSTO and abs(q[1] - o[1]) > ENCOSTO]
        if tortos:
            diagonal.append({"regra": "diagonal", "elementos": [nome], "correcao_px": round(max(tortos), 1)})
        for no, (x0, y0, x1, y1) in nos:
            if any(x0 - ENCOSTO <= x <= x1 + ENCOSTO and y0 - ENCOSTO <= y <= y1 + ENCOSTO for x, y in (p[0], p[-1])):
                continue
            meio = next((m for o, q in pairwise(p)
                         if (m := _corte(o, q, x0 + ENCOSTO, y0 + ENCOSTO, x1 - ENCOSTO, y1 - ENCOSTO))), None)
            if meio:
                sair = min(meio[0] - x0, x1 - meio[0], meio[1] - y0, y1 - meio[1])
                atravessa.append({"regra": "atravessa", "elementos": [nome, no], "correcao_px": round(sair + FOLGA_DESVIO, 1)})
    return sobre + diagonal + atravessa


def no_diff(raiz: Path | str, nomes: list[str]) -> list[str]:
    """`arquivo: regra elementos: <dica> N px` de cada achado nos SVGs (arquivo .svg ou embutido em tela) de `nomes`."""
    erros = []
    for nome in nomes:
        arq = Path(raiz) / nome
        if nome.endswith(ALVOS) and arq.is_file():
            erros += [f"{nome}: {a['regra']} {', '.join(a['elementos'])}: {DICA[a['regra']]} {a['correcao_px']:g} px"
                      for svg in _SVG.findall(arq.read_text(encoding="utf-8", errors="replace")) for a in achados(svg)]
    return erros


def main(argv: list[str]) -> int:
    erros = no_diff(Path.cwd(), argv)
    print("\n".join(erros) or "nenhum achado")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
