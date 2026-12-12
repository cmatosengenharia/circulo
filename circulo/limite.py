"""Limitador de janela deslizante estrita (de free-claude-code, core/rate_limit.py e providers/admission_policy.py).

`with limite.MODELO:` antes de cada chamada ao modelo: guarda o instante (relógio monotônico) de cada aquisição, descarta
as que saíram da janela e, se já há `chamadas` dentro dela, espera `mais_antiga + janela - agora` e imprime a espera.
`Limites` vem de CIRCULO_LIMITE_CHAMADAS e CIRCULO_LIMITE_JANELA_S; valores <= 0 ou não finitos levantam ValueError.
"""
from __future__ import annotations

import math
import os
import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Limites:
    chamadas: int
    janela: float

    def __post_init__(self) -> None:
        if self.chamadas <= 0 or not math.isfinite(self.janela) or self.janela <= 0:
            raise ValueError(f"precisa chamadas > 0 e 0 < janela finita: {self}")


PADRAO = Limites(chamadas=40, janela=60.0)


def ler(env) -> Limites:
    return Limites(int(env.get("CIRCULO_LIMITE_CHAMADAS", PADRAO.chamadas)),
                   float(env.get("CIRCULO_LIMITE_JANELA_S", PADRAO.janela)))


class Limitador:
    def __init__(self, limites: Limites, relogio=time.monotonic, dormir=time.sleep):
        self.limites, self._relogio, self._dormir = limites, relogio, dormir
        self._marcas: deque[float] = deque()
        self._trava = threading.Lock()

    def __enter__(self) -> Limitador:
        with self._trava:
            while True:
                agora = self._relogio()
                while self._marcas and self._marcas[0] <= agora - self.limites.janela:
                    self._marcas.popleft()
                if len(self._marcas) < self.limites.chamadas:
                    self._marcas.append(agora)
                    return self
                s = self._marcas[0] + self.limites.janela - agora
                print(f"limite de {self.limites.chamadas} chamadas por {self.limites.janela:.0f}s: esperando {s:.1f}s")
                self._dormir(s)

    def __exit__(self, *exc) -> None:
        return None


MODELO = Limitador(ler(os.environ))
