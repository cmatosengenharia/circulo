"""Resultado de agente validado por schema e lido por ponteiro (ideia do `agent://<id>/findings.0.path` do oh-my-pi,
MIT, reimplementada).

`guardar` só aceita o dict que traz as chaves do schema; `ler("<agente>/caminho.com.pontos.0")` devolve um único campo
dele. O agente seguinte recebe o campo pedido, não a saída inteira do anterior.
"""
from __future__ import annotations

_GUARDADOS: dict[str, dict] = {}


class SaidaIlegivel(ValueError):
    """A saída do agente não passa no schema: não é guardada."""


class PonteiroInexistente(LookupError):
    """O ponteiro não leva a campo nenhum de um resultado guardado."""


def guardar(agente_id: str, dados, obrigatorias: tuple[str, ...]) -> None:
    faltam = [k for k in obrigatorias if not isinstance(dados, dict) or k not in dados]
    if faltam:
        raise SaidaIlegivel(f"saída de '{agente_id}' fora do schema: falta {', '.join(faltam)}")
    _GUARDADOS[agente_id] = dict(dados)


def ler(ponteiro: str):
    agente_id, _, caminho = ponteiro.partition("/")
    if agente_id not in _GUARDADOS:
        raise PonteiroInexistente(f"ponteiro '{ponteiro}': nenhum resultado guardado para '{agente_id}'")
    if not caminho:
        raise PonteiroInexistente(f"ponteiro '{ponteiro}': falta o campo depois de '{agente_id}/'")
    valor = _GUARDADOS[agente_id]
    for parte in caminho.split("."):
        try:
            valor = valor[int(parte)] if isinstance(valor, list) else valor[parte]
        except (KeyError, IndexError, ValueError, TypeError):
            raise PonteiroInexistente(f"ponteiro '{ponteiro}': '{parte}' não existe") from None
    return valor
