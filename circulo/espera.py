"""Quanto esperar antes da nova tentativa (de free-claude-code, providers/recovery_policy/timing.py, reescrito).

`calcular_espera` = max(min(base·2^(n-1), maximo) + jitter·ruido, retry_after): o backoff exponencial com teto e
jitter, e o Retry-After do servidor vence quando pede mais. `ler_retry_after` aceita segundos ou data HTTP (sem fuso
vale UTC); negativo ou no passado vira 0, inválido ou não finito vira None. Funções puras: `agora` e `ruido` (em
[0, 1]) entram por parâmetro.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime

RETRY_AFTER = re.compile(r"retry-after\W+([^\"\n\\]+)", re.I)


@dataclass(frozen=True)
class Timing:
    base: float
    maximo: float
    jitter: float

    def __post_init__(self) -> None:
        if not all(math.isfinite(x) for x in (self.base, self.maximo, self.jitter)):
            raise ValueError("base, maximo e jitter precisam ser finitos")
        if self.base <= 0 or self.maximo < self.base or self.jitter < 0:
            raise ValueError(f"precisa 0 < base <= maximo e jitter >= 0: {self}")


def calcular_espera(tentativa: int, retry_after: float | None, timing: Timing, ruido: float) -> float:
    atraso = min(timing.base * 2 ** (max(1, tentativa) - 1), timing.maximo) + timing.jitter * ruido
    return max(atraso, retry_after or 0.0)


def ler_retry_after(valor: str | None, agora: float) -> float | None:
    if valor is None:
        return None
    try:
        segundos = float(valor.strip())
    except ValueError:
        try:
            data = parsedate_to_datetime(valor.strip())
        except (TypeError, ValueError, IndexError):
            return None
        if data.tzinfo is None:
            data = data.replace(tzinfo=timezone.utc)
        segundos = data.timestamp() - agora
    return max(0.0, segundos) if math.isfinite(segundos) else None
