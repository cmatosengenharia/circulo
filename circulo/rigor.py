"""Níveis de rigor por item (portado de `modes.rigor` do Claude-Code-Game-Studios): quantas revisões o diff exige.

Derivado dos arquivos tocados e do título: só documentação, ou item de lint que não toca área sensível = MINIMAL
(1 revisão, o Validador); toca `produto` ou segurança = FULL; o resto = STANDARD. STANDARD e FULL passam pela revisão
dupla (Validador + Jev, `revisao_dupla`); FULL ainda exige evidência executável (teste novo em tests/, `evidencia`).
O Validador grava o nível e o número de revisões no veredito (`rigor`, `revisoes`).
"""
from __future__ import annotations

import re

MINIMAL, STANDARD, FULL = "minimal", "standard", "full"
REVISOES = {MINIMAL: 1, STANDARD: 2, FULL: 2}
DOCS = re.compile(r"(?i)^docs/|\.(?:md|rst|txt)$")
LINT = re.compile(r"(?i)\blint\b|\bruff\b|\b[BEFW]\d{3}\b")
SENSIVEL = re.compile(r"(?i)produto|segredos|seguranca|risco\.py$|escudo|gateguard|cofre|(?:^|/)\.env")


def de(arquivos: list[str], titulo: str = "") -> str:
    """O rigor do diff a partir dos caminhos mudados e do título do item (vazio = STANDARD: sem saber, não se corta
    revisão)."""
    if arquivos and all(DOCS.search(a) for a in arquivos):
        return MINIMAL
    if any(SENSIVEL.search(a) for a in arquivos):
        return FULL
    return MINIMAL if arquivos and LINT.search(titulo or "") else STANDARD


def evidencia(nivel: str, adicionadas: dict[str, list[str]]) -> str | None:
    """O problema se o nível FULL veio sem teste novo em tests/; senão None."""
    if nivel == FULL and not any(a.startswith("tests/") for a in adicionadas or {}):
        return "rigor full (toca produto ou segurança) exige evidência executável: nenhum teste novo em tests/"
    return None
