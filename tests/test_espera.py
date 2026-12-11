"""Backoff exponencial com jitter e Retry-After (de free-claude-code, recovery_policy/timing.py): função pura,
`agora` e `ruido` entram por parâmetro; o Developer espera o tempo certo antes da nova tentativa de falha transitória."""
import math
from datetime import datetime, timezone

import pytest
from test_falhas import TRANSITORIA
from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import reparo
from circulo.espera import Timing, calcular_espera, ler_retry_after

AGORA = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc).timestamp()


def test_backoff_dobra_ate_o_teto_sem_ruido():
    t = Timing(base=2, maximo=60, jitter=0)
    assert [calcular_espera(n, None, t, 0.0) for n in (1, 2, 3)] == [2, 4, 8]
    assert calcular_espera(10, None, t, 0.0) == 60


def test_ruido_soma_ate_o_jitter_e_retry_after_maior_vence():
    t = Timing(base=2, maximo=60, jitter=3)
    assert calcular_espera(1, None, t, 0.5) == 3.5
    assert calcular_espera(1, 30, t, 1.0) == 30
    assert calcular_espera(3, 1, t, 0.0) == 8


@pytest.mark.parametrize("timing", [(0, 60, 0), (2, 1, 0), (2, 60, -1), (2, math.inf, 0)])
def test_timing_invalido_e_recusado(timing):
    with pytest.raises(ValueError):
        Timing(*timing)


def test_ler_retry_after_segundos_data_http_e_invalido():
    assert ler_retry_after("30", AGORA) == 30
    assert ler_retry_after(" 1.5 ", AGORA) == 1.5
    assert ler_retry_after("-5", AGORA) == 0
    assert ler_retry_after("Fri, 11 Dec 2026 12:00:20 GMT", AGORA) == 20
    assert ler_retry_after("Fri, 11 Dec 2026 12:00:20", AGORA) == 20     # sem fuso: UTC
    assert ler_retry_after("Thu, 10 Dec 2026 12:00:00 GMT", AGORA) == 0   # no passado
    for invalido in ("amanhã", "", None, "nan", "inf"):
        assert ler_retry_after(invalido, AGORA) is None


class TransitoriaUmaVez(ZipAgent):
    """A 1ª chamada cai com 529 e Retry-After; a 2ª segue o agente de sempre."""

    def run(self, task, workdir):
        if not self.tasks:
            self.tasks.append(task)
            return {"ok": False, "tokens": 0, "log": TRANSITORIA + "\nretry-after: 7"}
        return super().run(task, workdir)


def test_falha_transitoria_espera_o_retry_after_e_tenta_de_novo(circle, repo, tmp_path, monkeypatch, capsys):  # noqa: F811
    esperas = []
    monkeypatch.setattr(reparo, "dormir", esperas.append)       # Retry-After 7 > backoff da 1ª (2 + até 3 de jitter)
    erro_recorrente(circle)
    agent = TransitoriaUmaVez()
    dev, _gh = dev_de(circle, repo, tmp_path, agent)
    dev.run_once()
    assert len(agent.tasks) >= 2 and esperas[0] == 7
    assert "tentando de novo em 7s" in capsys.readouterr().out
