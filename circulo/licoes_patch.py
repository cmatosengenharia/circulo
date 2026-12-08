"""Lições por 'patch' e gatilhos de criação, trazidos do `skill_manage` do hermes-agent.

`patch_licao` troca só o trecho que errou na prevenção da lição (texto antigo → novo), em vez de reescrevê-la: falha
se o antigo não aparece exatamente 1 vez, e cada patch sobe `versao` e carimba `patch_em`. `deve_virar_licao` diz se
uma tarefa concluída merece virar lição: 5+ chamadas de ferramenta, recuperação de erro, correção do usuário ou
fluxo não óbvio."""
from __future__ import annotations

import time

CHAMADAS_PARA_LICAO = 5


def patch_licao(store, licao_id: int, antigo: str, novo: str) -> int:
    """Troca `antigo` por `novo` na prevenção da lição e devolve a versão nova."""
    row = store.one("SELECT prevencao, versao FROM licoes WHERE id=?", (licao_id,))
    if row is None:
        raise ValueError(f"lição #{licao_id} não existe")
    texto = row["prevencao"] or ""
    n = texto.count(antigo) if antigo else 0
    if n != 1:
        raise ValueError(f"o trecho antigo aparece {n} vezes na lição #{licao_id}; o patch exige exatamente 1")
    versao, agora = int(row["versao"]) + 1, time.time()
    store.x("UPDATE licoes SET prevencao=?, versao=?, patch_em=?, updated_at=? WHERE id=?",
            (texto.replace(antigo, novo), versao, agora, agora, licao_id))
    return versao


def deve_virar_licao(evento: dict) -> bool:
    return (int(evento.get("chamadas") or 0) >= CHAMADAS_PARA_LICAO or bool(evento.get("erro_recuperado"))
            or bool(evento.get("correcao_usuario")) or bool(evento.get("fluxo_nao_obvio")))
