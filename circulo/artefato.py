"""Contrato de artefato: quando o prompt pede um arquivo ("Write your full output to `path`" ou "Grave a saída completa
em `path`"), o agente que termina sem gravá-lo não fez a fase. Técnica de Claude-Code-Game-Studios (hook SubagentStop).

Placeholder (`[path]`, `<path>`, `{path}`) e prompt sem contrato não são verificáveis: silêncio.
"""
from __future__ import annotations

import re
from pathlib import Path

CONTRATO = re.compile(r"(?:write your full output to|grave a saída completa em)\s*`([^`\s]+)`", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\[.*\]|<.*>|\{.*\}")


def contrato_artefato(prompt: str) -> Path | None:
    m = CONTRATO.search(prompt or "")
    if m is None or PLACEHOLDER.fullmatch(m.group(1)):
        return None
    return Path(m.group(1))


def faltando(prompt: str, raiz: Path) -> Path | None:
    """O caminho pedido que o agente não gravou em `raiz` (None: gravou ou não há contrato)."""
    alvo = contrato_artefato(prompt)
    return alvo if alvo is not None and not (Path(raiz) / alvo).exists() else None
