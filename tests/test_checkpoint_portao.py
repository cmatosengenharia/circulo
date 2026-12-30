"""Portão de checkpoint que falha fechado (técnica de OpenMontage, lib/checkpoint.py): etapa que o manifesto marca com
aprovação humana só vira 'completo' com quem aprovou; etapa fora do manifesto não grava; a gravação é atômica."""
from __future__ import annotations

import json
import os

import pytest

from circulo import checkpoint

# literal, e não derivado de checkpoint.MANIFESTO: no código antigo o arquivo precisa ser coletado para os testes
# falharem no corpo (portão de reprodução), e não por erro de coleta
GATE_HUMANO = {"fila": False, "developer": False, "ci": False, "gate": True}


def _ate_o_ci(pasta):
    for etapa, artefato in (("fila", "pedido 1"), ("developer", "calc.py"), ("ci", "abc123")):
        checkpoint.gravar_etapa(pasta, etapa, "completo", artefato, manifesto=GATE_HUMANO)


def test_completo_sem_artefato_levanta_erro(tmp_path):
    with pytest.raises(checkpoint.CheckpointInvalido, match="artefato"):
        checkpoint.gravar_etapa(tmp_path, "fila", "completo", " ", manifesto=GATE_HUMANO)
    assert list(tmp_path.iterdir()) == []


def test_etapa_com_aprovacao_humana_sem_ela_e_gate_violation(tmp_path):
    _ate_o_ci(tmp_path)
    with pytest.raises(checkpoint.CheckpointInvalido, match="GATE VIOLATION"):
        checkpoint.gravar_etapa(tmp_path, "gate", "completo", "abc123", manifesto=GATE_HUMANO)
    assert not (tmp_path / "checkpoint_gate.json").exists()

    checkpoint.gravar_etapa(tmp_path, "gate", "aguardando_humano", "abc123", manifesto=GATE_HUMANO)
    assert checkpoint.proxima_etapa(tmp_path) == "gate"                  # esperar o humano não conclui a etapa

    checkpoint.gravar_etapa(tmp_path, "gate", "completo", "abc123", aprovado_por="cassio", manifesto=GATE_HUMANO)
    assert json.loads((tmp_path / "checkpoint_gate.json").read_text())["aprovado_por"] == "cassio"
    assert checkpoint.proxima_etapa(tmp_path) is None


def test_o_manifesto_padrao_cobre_todas_as_etapas_e_as_que_nao_pedem_aprovacao_gravam_sem_ela(tmp_path):
    assert tuple(checkpoint.MANIFESTO) == checkpoint.ETAPAS
    checkpoint.gravar_etapa(tmp_path, "fila", "completo", "pedido 1", manifesto=GATE_HUMANO)
    assert json.loads((tmp_path / "checkpoint_fila.json").read_text())["status"] == "completo"


def test_etapa_fora_do_manifesto_falha_fechado(tmp_path):
    with pytest.raises(checkpoint.CheckpointInvalido, match="manifesto"):
        checkpoint.gravar_etapa(tmp_path, "fila", "completo", "pedido 1", manifesto={"gate": True})
    with pytest.raises(checkpoint.CheckpointInvalido, match="desconhecida"):
        checkpoint.gravar_etapa(tmp_path, "deploy", "completo", "x", aprovado_por="cassio", manifesto={"deploy": True})
    assert list(tmp_path.iterdir()) == []


def test_queda_no_meio_da_gravacao_deixa_o_arquivo_antigo_legivel(tmp_path, monkeypatch):
    checkpoint.gravar_etapa(tmp_path, "fila", "em_curso", "pedido 1", agora=100.0)

    def queda(origem, destino):
        raise OSError("queda no meio da gravação")

    monkeypatch.setattr(os, "replace", queda)
    with pytest.raises(OSError, match="queda"):
        checkpoint.gravar_etapa(tmp_path, "fila", "completo", "pedido 1", agora=200.0)
    antigo = json.loads((tmp_path / "checkpoint_fila.json").read_text())
    assert antigo == {"etapa": "fila", "status": "em_curso", "artefato": "pedido 1", "timestamp": 100.0, "aprovado_por": ""}
    assert checkpoint.proxima_etapa(tmp_path) == "fila"
