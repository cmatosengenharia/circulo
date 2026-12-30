"""Retomada por recibos de lote e publicação transacional. Técnica de Understand-Anything (complete-batch.mjs,
finalize-full.mjs, recover-publication.mjs).

Lotes: cada lote concluído grava `<pasta>/recibos/<lote>.json` com o hash da entrada, o hash da saída e a saída; a
retomada reaproveita o lote cujo recibo bate com a entrada atual e refaz os outros.

Publicação: `<pasta>/publicacao.json` nasce incompleto, os arquivos atuais são copiados para `<pasta>/anterior/`, os
novos são escritos em `<destino>.tmp` e trocados com `os.replace`, e só então o recibo final fica completo. Um
temporário sem recibo final é uma publicação interrompida: `recuperar` devolve todos os arquivos à cópia anterior.

Merge com checagem cruzada (career-ops, merge-tracker.mjs): `<pasta>/estado_lote.tsv` guarda id, status e tentativas
de cada lote; `mesclar` só leva a `<pasta>/central.json` o recibo íntegro de id `done`, troca o arquivo por .tmp +
`os.replace` e relê o que gravou: `verificar` levanta `MergeCorrompido` em vez de avisar.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Iterable

ESTADO, CENTRAL = "estado_lote.tsv", "central.json"


class MergeCorrompido(Exception):
    """O estado central tem resultado que o estado do lote ou o recibo não sustentam."""


def _hash(dado: Any) -> str:
    return hashlib.sha256(json.dumps(dado, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _temp(destino: Path) -> Path:
    return destino.with_name(destino.name + ".tmp")


def _trocar(destino: Path, texto: str) -> None:
    _temp(destino).write_text(texto, encoding="utf-8")
    os.replace(_temp(destino), destino)


def estado(pasta: Path) -> dict[str, tuple[str, int]]:
    """{id: (status, tentativas)} lido de estado_lote.tsv."""
    try:
        linhas = (pasta / ESTADO).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    return {i: (status, int(n)) for i, status, n in (linha.split("\t") for linha in linhas)}


def marcar(pasta: Path, lote: str, status: str) -> None:
    """Anota o desfecho de mais uma tentativa do lote (`done` ou `failed`)."""
    atual = estado(pasta)
    atual[lote] = (status, atual.get(lote, ("", 0))[1] + 1)
    _trocar(pasta / ESTADO, "".join(f"{i}\t{s}\t{n}\n" for i, (s, n) in atual.items()))


def _recibo(pasta: Path, lote: str) -> dict | None:
    """O recibo do lote se estiver `done` no estado e com a saída inteira; senão None."""
    try:
        r = json.loads((pasta / "recibos" / f"{lote}.json").read_text(encoding="utf-8"))
        integro = r["saida"] == _hash(r["resultado"]) and isinstance(r["entrada"], str)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return r if integro and estado(pasta).get(lote, ("", 0))[0] == "done" else None


def verificar(pasta: Path) -> None:
    """Levanta MergeCorrompido se o central tem id que não está `done` ou resultado diferente do recibo."""
    central = json.loads((pasta / CENTRAL).read_text(encoding="utf-8"))
    for lote, resultado in central.items():
        r = _recibo(pasta, lote)
        if r is None:
            raise MergeCorrompido(f"{lote}: está no estado central sem recibo íntegro de lote done")
        if r["resultado"] != resultado:
            raise MergeCorrompido(f"{lote}: o estado central difere do recibo")


def mesclar(pasta: Path, lotes: Iterable[str]) -> dict[str, Any]:
    """{lote: saída} só dos ids `done` com recibo íntegro, gravado em central.json por troca atômica e conferido."""
    central = {lote: r["resultado"] for lote in lotes if (r := _recibo(pasta, lote))}
    _trocar(pasta / CENTRAL, json.dumps(central, ensure_ascii=False))
    verificar(pasta)
    return central


def em_lotes(pasta: Path, lotes: dict[str, Any], fazer: Callable[[Any], Any]) -> dict[str, Any]:
    """{lote: saída}; `fazer(entrada)` só roda para o lote sem recibo válido, e o lote em que ele falha fica `failed`
    no estado: o recibo que já existia para esse id não é reaproveitado nem mesclado. Entrada e saída são JSON."""
    (pasta / "recibos").mkdir(parents=True, exist_ok=True)
    for lote, entrada in lotes.items():
        r = _recibo(pasta, lote)
        if r and r["entrada"] == _hash(entrada):
            continue
        try:
            r = {"entrada": _hash(entrada), "resultado": json.loads(json.dumps(fazer(entrada)))}
        except Exception:
            marcar(pasta, lote, "failed")
            raise
        _trocar(pasta / "recibos" / f"{lote}.json", json.dumps(r | {"saida": _hash(r["resultado"])}, ensure_ascii=False))
        marcar(pasta, lote, "done")
    return mesclar(pasta, lotes)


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
