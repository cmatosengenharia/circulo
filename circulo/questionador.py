"""A chave de deduplicação da pergunta sobre a falha de um neurônio: métrica + neurônio + causa dominante.

O 'ponto' da métrica falha_neuronio carrega um sufixo que muda a cada giro, e o texto da pergunta muda junto: a mesma
pergunta sobre o loop:progresso foi gerada 4 vezes (#527, #999, #1116, #1625) e descartada 3 (pergunta #1863). A chave
não usa o texto: o neurônio são os dois primeiros trechos do ponto e a causa é a classe com mais falhas. Só a métrica
falha_neuronio tem chave; as outras perguntas continuam separadas pelo texto (planejador_cache.chave).
"""
from __future__ import annotations

import json
import time

METRICA = "falha_neuronio"
JANELA = 7 * 86400          # chave já entregue ou descartada há menos que isso: a pergunta não volta à LLM


def chave(evidencia) -> str | None:
    if not isinstance(evidencia, dict) or evidencia.get("metrica") != METRICA or not evidencia.get("ponto"):
        return None
    causas = evidencia.get("causas") or {}
    neuronio = ":".join(str(evidencia["ponto"]).split(":")[:2])
    return f"{METRICA}:{neuronio}:{max(causas, key=causas.get) if causas else 'desconhecida'}"


def da_entrada(evidencia) -> str | None:
    """A chave da evidência que entra no Questionador (pergunta #1925): métrica + causa, sem o 'ponto' nem os números.
    Na falha de neurônio é a chave acima; nas outras métricas não há causa, e a chave é o nome da métrica."""
    return chave(evidencia) or (evidencia.get("metrica") if isinstance(evidencia, dict) else None)


def entrada(evidencias: dict) -> str:
    """As chaves das métricas que sobraram no catálogo: o que o Questionador recebe, sem o que muda a cada giro."""
    return " ".join(sorted(da_entrada({"metrica": k, **ev}) for k, ev in evidencias.items()))


def _mesma_chave(store, evidencia, onde: str, args: tuple, de=chave) -> list[dict]:
    k = de(evidencia)
    if k is None:
        return []
    return [dict(r) for r in store.q("SELECT id, texto, evidencia, status, item_id FROM perguntas WHERE evidencia LIKE ? AND " + onde,
                                     (f"%{evidencia['metrica']}%", *args)) if de(json.loads(r["evidencia"] or "{}")) == k]


def respondidas(store, evidencia, pergunta_id: int = 0, agora: float | None = None, de=chave) -> list[dict]:
    """As perguntas com a mesma chave entregues ou descartadas na janela, a entregue primeiro."""
    return _mesma_chave(store, evidencia, "status IN ('entregue','descartada') AND id<>? AND updated_at>=? "
                        "ORDER BY status='entregue' DESC, id DESC", (pergunta_id, (agora or time.time()) - JANELA), de)


def repetidas(store, evidencia, agora: float) -> int:
    """Quantas perguntas com a mesma chave foram feitas na janela (o critério da pergunta #1863: 1 ou menos)."""
    return len(_mesma_chave(store, evidencia, "created_at>=?", (agora - JANELA,)))
