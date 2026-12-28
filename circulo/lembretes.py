"""Lembretes em <system-reminder> (técnica do harness do Claude Code, vista em system_prompts_leaks): hook PostToolUse.

Depois de PASSOS_SEM_LISTA chamadas de ferramenta sem atualizar a lista de tarefas, o resultado da ferramenta volta ao
Developer com 1 lembrete na tag fixa; o mesmo gatilho só repete INTERVALO passos depois. A tag igual que vier dentro do
resultado (arquivo lido, saída de comando) é escapada antes, para conteúdo não confiável não se passar por lembrete do
sistema. Os passos saem do transcript da sessão; o passo do último lembrete fica num arquivo ao lado dele.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import saneamento

PASSOS_SEM_LISTA = 10
INTERVALO = 10
LISTA = ("TodoWrite", "TaskCreate", "TaskUpdate")
FORJADA = re.compile(r"(?i)<(\s*/?\s*system-reminder\b[^>]*)>")


def neutralizar(valor):
    """O resultado com a tag escapada em todo texto que a traz; o que não a traz volta igual."""
    if isinstance(valor, str):
        limpo = saneamento.limpar_texto(valor)[0]
        return FORJADA.sub(r"&lt;\1&gt;", limpo) if FORJADA.search(limpo) else valor
    if isinstance(valor, list):
        return [neutralizar(v) for v in valor]
    if isinstance(valor, dict):
        return {k: neutralizar(v) for k, v in valor.items()}
    return valor


def anexar_lembretes(resultado, estado: dict) -> dict:
    """O que o hook devolve: `updatedToolOutput` se o resultado trazia a tag, `additionalContext` com o lembrete devido.
    `estado`: {"passo", "ultima_lista", "lembrado": {gatilho: passo do último lembrete}}; `lembrado` é atualizado aqui."""
    saida = {}
    if (novo := neutralizar(resultado)) != resultado:
        saida["updatedToolOutput"] = novo
    sem_lista = estado["passo"] - estado["ultima_lista"]
    if sem_lista >= PASSOS_SEM_LISTA and estado["passo"] - estado["lembrado"].get("lista", -INTERVALO) >= INTERVALO:
        estado["lembrado"]["lista"] = estado["passo"]
        saida["additionalContext"] = (f"<system-reminder>\n{sem_lista} passos sem atualizar a lista de tarefas. Marque o que já "
                                      "concluiu e confira se o próximo passo ainda é do pedido.\n</system-reminder>")
    return saida


def _ferramentas(transcript: str) -> list[str]:
    """O nome de cada ferramenta chamada nesta sessão, em ordem."""
    nomes = []
    try:
        linhas = Path(transcript).read_text(encoding="utf-8").splitlines()
    except OSError:
        return nomes
    for linha in linhas:
        try:
            conteudo = json.loads(linha).get("message", {}).get("content")
        except (json.JSONDecodeError, AttributeError):
            continue
        nomes += [str(b.get("name")) for b in conteudo if isinstance(b, dict) and b.get("type") == "tool_use"] \
            if isinstance(conteudo, list) else []
    return nomes


def main() -> None:
    try:
        evento = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return
    if not isinstance(evento, dict) or not evento.get("transcript_path"):
        return
    nomes = _ferramentas(str(evento["transcript_path"]))
    memoria = Path(str(evento["transcript_path"]) + ".lembretes.json")
    try:
        lembrado = json.loads(memoria.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        lembrado = {}
    estado = {"passo": len(nomes), "ultima_lista": max((i for i, n in enumerate(nomes, 1) if n in LISTA), default=0),
              "lembrado": dict(lembrado)}
    saida = anexar_lembretes(evento.get("tool_response"), estado)
    if estado["lembrado"] != lembrado:
        memoria.write_text(json.dumps(estado["lembrado"]), encoding="utf-8")
    if saida:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", **saida}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
