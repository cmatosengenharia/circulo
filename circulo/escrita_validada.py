"""Escrita só após validação, com backup fora da árvore (caveman-compress, JuliusBrussee/caveman, reimplementado).

Reescrita automática de CLAUDE.md e das memórias passa por `gravar_validado`: o original vai para
`<data_dir>/backups/<pasta-pai>/`, longe do que o auto-loader lê; um validador determinístico (sem tokens) confere
regiões protegidas, cabeçalhos e tamanho; até `CORRECOES` correções pontuais; só então o arquivo é sobrescrito.
Se falhar, o original fica intacto e a falha vira lição (`memoria:reescrita`)."""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from pathlib import Path

from . import licoes

CORRECOES = 2
PROTEGIDO = re.compile(r"```.*?```|`[^`\n]+`|https?://[^\s)>\]]+", re.S)
CABECALHO = re.compile(r"^#+ .*$", re.M)


def _erros(original: str, novo: str) -> list[str]:
    erros = [f"região protegida perdida: {r}" for r in dict.fromkeys(PROTEGIDO.findall(original)) if r not in novo]
    if CABECALHO.findall(original) != CABECALHO.findall(novo):
        erros.append("cabeçalhos diferentes do original")
    if len(novo) >= len(original):
        erros.append(f"não ficou menor: {len(novo)} >= {len(original)} caracteres")
    return erros


def gravar_validado(ctx, arquivo: Path, novo: str, corrigir: Callable[[str, list[str]], str] | None = None) -> bool:
    """Backup fora da árvore, valida, até `CORRECOES` correções via `corrigir(texto, erros)`, e só então grava."""
    original = arquivo.read_text(encoding="utf-8")
    backup = Path(ctx.data_dir) / "backups" / arquivo.parent.name / f"{arquivo.name}.{int(time.time())}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(original, encoding="utf-8")
    erros = _erros(original, novo)
    for _ in range(CORRECOES if corrigir and erros else 0):
        novo = corrigir(novo, erros)
        if not (erros := _erros(original, novo)):
            break
    if erros:
        licoes.registrar(ctx, "memoria:reescrita", False, sujeito=str(arquivo), motivo=f"{arquivo.name}: " + "; ".join(erros))
        return False
    arquivo.write_text(novo, encoding="utf-8")
    return True
