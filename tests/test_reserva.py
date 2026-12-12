"""Ciclo estimar → reservar → reconciliar (de OpenMontage, tools/cost_tracker.py): nenhuma etapa gasta tokens sem passar
pelo orçamento; acima do limite por ação, o modo 'cap' pede aprovação e o 'warn' só avisa."""
import json

import pytest
from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import cli, reserva
from circulo.llm import LLMResult
from circulo.reserva import ApprovalRequiredError, Orcamento, Regras
from circulo.state import Store


def test_reserva_acima_do_limite_levanta_no_modo_cap(tmp_path):
    orc = Orcamento(tmp_path / "r.json", Regras(limite_acao=100, modo="cap"))
    with pytest.raises(ApprovalRequiredError):
        orc.reserve(orc.estimate("developer", 101))
    assert orc.totais() == {"gasto": 0, "reservado": 0}


def test_modo_warn_so_avisa_e_reserva(tmp_path, capsys):
    orc = Orcamento(tmp_path / "r.json", Regras(limite_acao=100, modo="warn"))
    e = orc.reserve(orc.estimate("developer", 150))
    assert e.status == "reserved" and "aprovação" in capsys.readouterr().out


def test_modo_invalido_levanta():
    with pytest.raises(ValueError):
        Regras(limite_acao=100, modo="talvez")


def test_gasto_mais_reservado_bate_com_o_log_persistido(tmp_path):
    arq = tmp_path / "r.json"
    orc = Orcamento(arq, Regras(limite_acao=1000, modo="cap"))
    feita = orc.reserve(orc.estimate("developer", 300))
    orc.reconcile(feita, 280)
    aberta = orc.reserve(orc.estimate("planejar", 50))
    assert (feita.status, aberta.status) == ("completed", "reserved")
    log = json.loads(arq.read_text())
    gasto = sum(e["real"] for e in log if e["status"] in ("completed", "failed"))
    reservado = sum(e["estimado"] for e in log if e["status"] == "reserved")
    assert orc.totais() == {"gasto": gasto, "reservado": reservado} == {"gasto": 280, "reservado": 50}
    assert not arq.with_suffix(".tmp").exists()
    assert Orcamento(arq, orc.regras).totais() == orc.totais()


def test_etapa_que_falha_fica_failed_e_libera_a_reserva(tmp_path):
    orc = Orcamento(tmp_path / "r.json", Regras(limite_acao=1000, modo="cap"))
    with pytest.raises(RuntimeError):
        with orc.etapa("builder", 10):
            raise RuntimeError("fora")
    assert orc.totais() == {"gasto": 0, "reservado": 0}
    assert orc.entradas[0].status == "failed"


def test_chamada_dos_papeis_passa_pelo_orcamento(tmp_path):
    from circulo import llm_cache

    class Fixo:
        def generate(self, **kw):
            return LLMResult("ok", 42, "m")

    store = Store(tmp_path / "circulo.db")
    llm_cache.gerar(store, Fixo(), papel="planejar", project_id=None, system="s", prompt="p", model="m", max_tokens=10)
    assert reserva.de(store).por_etapa() == {"planejar": 42}


def test_chamada_do_developer_passa_pelo_orcamento(circle, repo, tmp_path):  # noqa: F811
    erro_recorrente(circle)
    dev, _gh = dev_de(circle, repo, tmp_path, ZipAgent())
    dev.run_once()
    assert reserva.de(circle.store).por_etapa()["developer"] >= 1000


def test_console_mostra_tokens_por_etapa(tmp_path, capsys):
    store = Store(tmp_path / "circulo.db")
    orc = reserva.de(store)
    orc.reconcile(orc.reserve(orc.estimate("developer", 10)), 1234)
    cli.main(["--data", str(tmp_path), "orcamento"])
    out = capsys.readouterr().out
    assert "developer" in out and "1234" in out
