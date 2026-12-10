"""Ciclo de chamada de ferramenta com liga/desliga por servidor, portado do MCP do NextChat (item #450).

Fonte: https://github.com/ChatGPTNextWeb/NextChat (app/mcp/actions.ts, mcp_config.json). O modelo pede uma ferramenta
com um bloco ```json:mcp:<servidor> contendo {"name", "arguments"}; `executar_chamada` só roda ferramentas de servidor
habilitado em `ferramentas.json` ({servidor: {habilitado, agentes_permitidos}}) e para agente permitido, e `ciclo`
devolve o resultado como nova mensagem até o modelo responder sem bloco ou passar do limite de voltas. Toda recusa e
execução vira intenção + resultado na trilha `intencoes`, que o console da Central de confiança mostra.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from . import intencoes
from .state import Store

BLOCO = re.compile(r"```json:mcp:([\w.-]+)\s*\n(.*?)\n```", re.S)


def ler(caminho: Path) -> dict:
    """Sem arquivo, nenhum servidor está habilitado."""
    return json.loads(caminho.read_text()) if caminho.exists() else {}


def executar_chamada(store: Store, bloco: str, config: dict, servidores: dict[str, dict[str, Callable]],
                     agente: str) -> dict:
    m = BLOCO.search(bloco)
    servidor, pedido = m.group(1), json.loads(m.group(2))
    nome, args = pedido["name"], pedido.get("arguments") or {}
    seq = intencoes.registrar(store, f"ferramenta:{servidor}/{nome}", "o modelo pediu a ferramenta", args, ator=agente)
    regra = config.get(servidor) or {}
    if not regra.get("habilitado"):
        motivo = f"servidor {servidor} desligado em ferramentas.json"
    elif agente not in regra.get("agentes_permitidos", []):
        motivo = f"agente {agente} fora de agentes_permitidos do servidor {servidor}"
    elif nome not in servidores.get(servidor, {}):
        motivo = f"ferramenta {nome} não existe no servidor {servidor}"
    else:
        resultado = servidores[servidor][nome](**args)
        intencoes.concluir(store, seq, True)
        return {"ok": True, "resultado": resultado}
    intencoes.concluir(store, seq, False, motivo)
    return {"ok": False, "motivo": motivo}


def ciclo(store: Store, agente: str, modelo: Callable[[list[dict]], str], pedido: str, config: dict,
          servidores: dict[str, dict[str, Callable]], limite: int = 5) -> str:
    """Resposta final do modelo; RuntimeError se ele ainda pedir ferramenta depois de `limite` voltas."""
    mensagens = [{"role": "user", "content": pedido}]
    for volta in range(limite + 1):
        resposta = modelo(mensagens)
        if not BLOCO.search(resposta):
            return resposta
        if volta == limite:
            break
        r =executar_chamada(store, resposta, config, servidores, agente)
        mensagens += [{"role": "assistant", "content": resposta},
                      {"role": "user", "content": json.dumps(r, ensure_ascii=False, default=str)}]
    motivo = f"limite de {limite} voltas de ferramenta por pedido"
    intencoes.concluir(store, intencoes.registrar(store, "ferramenta:limite", motivo, ator=agente), False, motivo)
    raise RuntimeError(motivo)
