"""Retomada por recibos de lote e publicação transacional. Técnica de Understand-Anything (complete-batch.mjs,
finalize-full.mjs, recover-publication.mjs).

Lotes: cada lote concluído grava `<pasta>/recibos/<lote>.json` com o hash da entrada, o hash da saída e a saída; a
retomada reaproveita o lote cujo recibo bate com a entrada atual e refaz os outros.

Publicação: `<pasta>/publicacao.json` nasce incompleto, os arquivos atuais são copiados para `<pasta>/anterior/`, os
novos são escritos em `<destino>.tmp` e trocados com `os.replace`, e só então o recibo final fica completo. Um
temporário sem recibo final é uma publicação interrompida: `recuperar` devolve todos os arquivos à cópia anterior.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Callable


def _hash(dado: Any) -> str:
    return hashlib.sha256(json.dumps(dado, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def em_lotes(pasta: Path, lotes: dict[str, Any], fazer: Callable[[Any], Any]) -> dict[str, Any]:
    """{lote: saída}; `fazer(entrada)` só roda para o lote sem recibo válido. Entrada e saída são JSON."""
    (pasta / "recibos").mkdir(parents=True, exist_ok=True)
    saidas = {}
    for lote, entrada in lotes.items():
        arquivo = pasta / "recibos" / f"{lote}.json"
        try:
            r = json.loads(arquivo.read_text(encoding="utf-8"))
            valido = r["entrada"] == _hash(entrada) and r["saida"] == _hash(r["resultado"])
        except (OSError, ValueError, KeyError, TypeError):
            valido = False
        if not valido:
            r = {"entrada": _hash(entrada), "resultado": json.loads(json.dumps(fazer(entrada)))}
            arquivo.write_text(json.dumps(r | {"saida": _hash(r["resultado"])}, ensure_ascii=False), encoding="utf-8")
        saidas[lote] = r["resultado"]
    return saidas


def _temp(destino: Path) -> Path:
    return destino.with_name(destino.name + ".tmp")


def recuperar(pasta: Path, raiz: Path) -> bool:
    """Desfaz a publicação interrompida (temporário sem recibo final); True se restaurou a cópia anterior."""
    try:
        recibo = json.loads((pasta / "publicacao.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if recibo["completo"] or not any(_temp(raiz / c).exists() for c in recibo["arquivos"]):
        return False
    for caminho in recibo["arquivos"]:
        destino, anterior = raiz / caminho, pasta / "anterior" / caminho
        if anterior.exists():
            shutil.copy2(anterior, _temp(destino))
            os.replace(_temp(destino), destino)
        else:
            destino.unlink(missing_ok=True)
            _temp(destino).unlink(missing_ok=True)
    return True


def publicar(pasta: Path, raiz: Path, arquivos: dict[str, str]) -> None:
    """Troca `raiz/<caminho>` pelos textos novos; cada arquivo está sempre inteiro (o antigo ou o novo)."""
    recuperar(pasta, raiz)
    shutil.rmtree(pasta / "anterior", ignore_errors=True)
    pasta.mkdir(parents=True, exist_ok=True)
    recibo = {"completo": False, "arquivos": {c: _hash(t) for c, t in arquivos.items()}}
    (pasta / "publicacao.json").write_text(json.dumps(recibo), encoding="utf-8")
    for caminho in arquivos:
        if (raiz / caminho).exists():
            (pasta / "anterior" / caminho).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(raiz / caminho, pasta / "anterior" / caminho)
    for caminho, texto in arquivos.items():
        (raiz / caminho).parent.mkdir(parents=True, exist_ok=True)
        _temp(raiz / caminho).write_text(texto, encoding="utf-8")
    for caminho in arquivos:
        os.replace(_temp(raiz / caminho), raiz / caminho)
    _temp(pasta / "publicacao.json").write_text(json.dumps(recibo | {"completo": True}), encoding="utf-8")
    os.replace(_temp(pasta / "publicacao.json"), pasta / "publicacao.json")
