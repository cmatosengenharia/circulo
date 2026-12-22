"""Compactar e repetir uma vez ao estourar o contexto (LibreChat PR #19853): a rejeição do provedor não derruba a rodada."""
import pytest

from circulo import falhas
from circulo.reparo import AgenteQueCompacta
from circulo.self_dev import ClaudeCodeAgent

ESTOURO = {"ok": False, "tokens": 10, "log": '{"type":"result","is_error":true,"result":"Prompt is too long"}'}
HISTORICO = "pedido original\n" + "na verdade o teste falha em `tests/test_x.py`\n" * 3


class Falso:
    """Cliente falso: devolve as saídas na ordem e guarda o histórico que recebeu em cada chamada."""

    def __init__(self, *saidas):
        self.saidas, self.recebidos = list(saidas), []

    def __call__(self, historico):
        self.recebidos.append(historico)
        return dict(self.saidas[len(self.recebidos) - 1])


def test_estouro_na_1a_chamada_compacta_e_a_2a_devolve_sucesso():
    cliente = Falso(ESTOURO, {"ok": True, "tokens": 5, "log": "feito"})
    out = falhas.compactar_e_repetir(cliente, HISTORICO, lambda h: "resumo")
    assert out["ok"] and out["compactado"] is True and out["tokens"] == 15
    assert cliente.recebidos == [HISTORICO, "resumo"]


def test_dois_estouros_falham_com_a_razao_em_2_chamadas_e_nao_3():
    cliente = Falso(ESTOURO, ESTOURO, {"ok": True, "tokens": 5, "log": "feito"})
    out = falhas.compactar_e_repetir(cliente, HISTORICO, lambda h: "resumo")
    assert not out["ok"] and out["compactado"] is True and len(cliente.recebidos) == 2
    assert "estourou de novo depois de compactar" in out["log"]
    assert falhas.classificar(out["log"]).categoria == falhas.CONTEXTO


def _resumo_cai(_h):
    raise RuntimeError("claude -p: overloaded")


@pytest.mark.parametrize("resumo", [_resumo_cai, lambda h: "", lambda h: h])
def test_resumo_que_falha_ou_nao_muda_nada_mantem_o_historico_byte_a_byte_e_nao_repete(resumo):
    original = HISTORICO.encode()
    cliente = Falso(ESTOURO, {"ok": True, "tokens": 5, "log": "feito"})
    out = falhas.compactar_e_repetir(cliente, HISTORICO, resumo)
    assert not out["ok"] and out["compactado"] is False
    assert [h.encode() for h in cliente.recebidos] == [original] and HISTORICO.encode() == original
    assert "compactação falhou" in out["log"] and "histórico mantido" in out["log"]


def test_falha_que_nao_e_de_contexto_nao_compacta_nem_repete():
    cliente = Falso({"ok": False, "tokens": 1, "log": "error_max_turns"}, ESTOURO)
    out = falhas.compactar_e_repetir(cliente, HISTORICO, _resumo_cai)
    assert out == {"ok": False, "tokens": 1, "log": "error_max_turns"} and len(cliente.recebidos) == 1


def test_agente_do_developer_repete_uma_vez_sem_a_sessao_e_com_o_pedido_compactado(monkeypatch, tmp_path):
    chamadas = []

    def run(self, task, workdir, sessao=None, ferramentas=None):
        chamadas.append((task, sessao))
        return dict(ESTOURO) if len(chamadas) == 1 else {"ok": True, "tokens": 5, "log": "feito"}

    monkeypatch.setattr(ClaudeCodeAgent, "run", run)
    out = AgenteQueCompacta().run(HISTORICO, tmp_path, sessao="sess-1")
    assert out["ok"] and out["compactado"] is True and len(chamadas) == 2
    assert chamadas[0] == (HISTORICO, "sess-1") and chamadas[1][1] is None
    assert len(chamadas[1][0]) < len(HISTORICO) and "`tests/test_x.py`" in chamadas[1][0]
