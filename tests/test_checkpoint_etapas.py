"""Portão de pré-requisito de etapas com checkpoint validado (técnica de OpenMontage, lib/checkpoint.py): um JSON por
etapa do pedido, validado antes de gravar; uma etapa só grava com as anteriores completas; o antigo vai para history/."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from circulo import checkpoint, fabrica_developer, repo_cliente


def test_gate_sem_ci_completo_levanta_erro_e_nao_grava(tmp_path):
    checkpoint.gravar_etapa(tmp_path, "fila", "completo", "pedido 1")
    checkpoint.gravar_etapa(tmp_path, "developer", "completo", "calc.py")
    with pytest.raises(checkpoint.CheckpointInvalido, match="ci"):
        checkpoint.gravar_etapa(tmp_path, "gate", "completo", "abc123")
    checkpoint.gravar_etapa(tmp_path, "ci", "falhou", "testes")
    with pytest.raises(checkpoint.CheckpointInvalido, match="ci"):
        checkpoint.gravar_etapa(tmp_path, "gate", "completo", "abc123")
    assert not (tmp_path / "checkpoint_gate.json").exists()


@pytest.mark.parametrize("etapa,status,artefato", [("deploy", "completo", "x"), ("fila", "pronto", "x"),
                                                   ("fila", "completo", "")])
def test_checkpoint_invalido_nao_cria_arquivo(tmp_path, etapa, status, artefato):
    with pytest.raises(checkpoint.CheckpointInvalido):
        checkpoint.gravar_etapa(tmp_path, etapa, status, artefato)
    assert list(tmp_path.iterdir()) == []


def test_outro_processo_le_a_primeira_etapa_incompleta(tmp_path):
    assert checkpoint.proxima_etapa(tmp_path) == "fila"
    checkpoint.gravar_etapa(tmp_path, "fila", "completo", "pedido 1")
    checkpoint.gravar_etapa(tmp_path, "developer", "completo", "calc.py")
    checkpoint.gravar_etapa(tmp_path, "ci", "falhou", "testes")
    raiz = Path(checkpoint.__file__).resolve().parents[1]
    codigo = (f"import sys; sys.path.insert(0, {str(raiz)!r}); from pathlib import Path; from circulo import checkpoint; "
              f"print(checkpoint.proxima_etapa(Path({str(tmp_path)!r})))")
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True).stdout
    assert saida.strip() == "ci"


def _pedido(tmp_path, monkeypatch):
    clone = tmp_path / "pedido-1"
    clone.mkdir()
    pedido = {"id": 1, "branch": "circulo/1", "texto": "Criar subtrair em calc.py", "pasta": str(clone)}
    monkeypatch.setattr(fabrica_developer, "abertos", lambda store: [pedido])
    monkeypatch.setattr(repo_cliente, "vermelho", lambda store, pid: None)
    return clone


class _Agente:
    def __init__(self):
        self.rodadas = 0

    def run(self, task, workdir):
        self.rodadas += 1


QUEDA = """import os, sys
sys.path.insert(0, {raiz!r})
from circulo import fabrica_developer, repo_cliente
pedido = {{"id": 1, "branch": "circulo/1", "texto": "Criar subtrair em calc.py", "pasta": {clone!r}}}
fabrica_developer.abertos = lambda store: [pedido]
repo_cliente.entregar = lambda store, pid, msg: os._exit(9)
class Agente:
    def run(self, task, workdir):
        pass
fabrica_developer.trabalhar(None, 1, Agente())
"""


def test_reinicio_apos_queda_retoma_na_primeira_etapa_incompleta(tmp_path, monkeypatch):
    clone = _pedido(tmp_path, monkeypatch)
    raiz = str(Path(checkpoint.__file__).resolve().parents[1])
    queda = subprocess.run([sys.executable, "-c", QUEDA.format(raiz=raiz, clone=str(clone))], capture_output=True)
    assert queda.returncode == 9 and checkpoint.proxima_etapa(fabrica_developer.estado(clone)) == "ci"

    monkeypatch.setattr(repo_cliente, "entregar", lambda store, pid, msg: {"ok": True, "testes_ok": True, "commit": "abc"})
    agente = _Agente()
    r = fabrica_developer.trabalhar(None, 1, agente)                    # reinício: não refaz fila nem developer
    assert r["status"] == "entregue" and agente.rodadas == 0
    assert not (fabrica_developer.estado(clone) / "history").exists()


def test_entrega_vermelha_com_testes_ok_nao_marca_ci_completo(tmp_path, monkeypatch):
    clone = _pedido(tmp_path, monkeypatch)
    monkeypatch.setattr(repo_cliente, "entregar", lambda store, pid, msg: {
        "ok": False, "testes_ok": True, "commit": "abc", "vermelhas": [], "testes_saida": ""})
    fabrica_developer.trabalhar(None, 1, _Agente(), rodadas=1)
    estado = fabrica_developer.estado(clone)
    assert json.loads((estado / "checkpoint_ci.json").read_text())["status"] == "falhou"
    assert checkpoint.proxima_etapa(estado) == "developer"               # a rodada do developer precisa ser refeita


def test_sobrescrever_arquiva_o_antigo_em_history(tmp_path):
    checkpoint.gravar_etapa(tmp_path, "fila", "em_curso", "pedido 1", agora=100.0)
    checkpoint.gravar_etapa(tmp_path, "fila", "completo", "pedido 1", agora=200.0)
    antigos = list((tmp_path / "history").iterdir())
    assert len(antigos) == 1 and json.loads(antigos[0].read_text())["status"] == "em_curso"
    assert json.loads((tmp_path / "checkpoint_fila.json").read_text())["timestamp"] == 200.0


def test_developer_da_fabrica_grava_as_etapas_do_pedido(tmp_path, monkeypatch):
    clone = tmp_path / "pedido-1"
    clone.mkdir()
    pedido = {"id": 1, "branch": "circulo/1", "texto": "Criar subtrair em calc.py", "pasta": str(clone)}
    monkeypatch.setattr(fabrica_developer, "abertos", lambda store: [pedido])
    monkeypatch.setattr(repo_cliente, "entregar", lambda store, pid, msg: {"ok": True, "testes_ok": True, "commit": "abc"})

    class Agente:
        def run(self, task, workdir):
            pass

    fabrica_developer.trabalhar(None, 1, Agente())
    estado = fabrica_developer.estado(clone)
    assert checkpoint.proxima_etapa(estado) is None
    assert json.loads((estado / "checkpoint_gate.json").read_text())["artefato"] == "abc"
