"""Orçamento por pedido (de OpenMontage, tools/cost_tracker.py): acima do limite o pedido espera a sua aprovação no
console em vez de rodar, o modo observe desliga a checagem e o estouro de mais de 30% da estimativa aparece."""
import gc
import time
import weakref

import pytest
from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import aprovacoes, cli, reserva
from circulo.reserva import ApprovalRequiredError, Orcamento, Regras
from circulo.state import Store


def test_reserva_acima_do_limite_espera_no_log_e_reinicio_nao_perde(tmp_path):
    arq = tmp_path / "r.json"
    orc = Orcamento(arq, Regras(limite_acao=100, modo="cap"))
    aberta = orc.reserve(orc.estimate("developer", 60, "pedido B"))
    for _ in range(2):                                   # pedir de novo não empilha outra espera
        with pytest.raises(ApprovalRequiredError):
            orc.reserve(orc.estimate("developer", 101, "pedido A"))
    relido = Orcamento(arq, orc.regras)
    assert [(e.pedido, e.status) for e in relido.entradas] == [("pedido B", "reserved"), ("pedido A", "estimated")]
    assert relido.totais() == {"gasto": 0, "reservado": 60} and aberta.status == "reserved"
    assert "aguardando aprovação: pedido A" in relido.texto()


def test_reserve_e_reconcile_deixam_saldo_igual_ao_total_menos_o_gasto_real(tmp_path):
    orc = Orcamento(tmp_path / "r.json", Regras(limite_acao=1000, modo="cap"))
    e = orc.reserve(orc.estimate("developer", 300, "pedido A"))
    orc.reserve(orc.estimate("developer", 500, "pedido B"))
    assert orc.saldo(1000, "pedido A") == 700
    orc.reconcile(e, 280)
    assert orc.saldo(1000, "pedido A") == 1000 - 280


def test_modo_observe_desliga_a_checagem(tmp_path, capsys):
    orc = Orcamento(tmp_path / "r.json", Regras(limite_acao=100, modo="observe"))
    assert orc.reserve(orc.estimate("developer", 150, "pedido A")).status == "reserved"
    assert capsys.readouterr().out == ""


def test_estouro_de_mais_de_30_por_cento_aparece_no_console(tmp_path, capsys):
    orc = reserva.de(Store(tmp_path / "circulo.db"))
    orc.reconcile(orc.reserve(orc.estimate("developer", 1000, "pedido caro")), 1301)
    orc.reconcile(orc.reserve(orc.estimate("developer", 1000, "pedido no limite")), 1300)
    cli.main(["--data", str(tmp_path), "orcamento"])
    out = capsys.readouterr().out
    assert "estouro de mais de 30%: pedido caro · developer: 1301 de ~1000" in out and "pedido no limite" not in out


def test_pedido_caro_espera_aprovacao_no_console_em_vez_de_rodar(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    item = erro_recorrente(circle)
    agent = ZipAgent(conserta_na=1)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    monkeypatch.setattr(reserva.de(circle.store), "regras", Regras(limite_acao=0, modo="cap"))
    monkeypatch.setattr(dev, "_estimativa", lambda tokens, chamadas: 5000)
    r = dev.run_once()
    assert r.status == "aguardando_aprovacao" and agent.tasks == [] and not gh.prs
    assert dev.run_once().item_id != item["id"]          # fora da fila: não é pego de novo enquanto espera
    card = next(i for i in aprovacoes.pendentes(circle.store, diagnostico=False) if i["ref"] == item["id"])
    assert "aguardando aprovação" in card["detalhe"] and "5000" in card["detalhe"]
    assert card["acoes"][0]["acao"] == "aprovar_orcamento"
    assert aprovacoes.agir(circle.store, "aprovar_orcamento", item["id"])["ok"]
    agora = time.time()
    monkeypatch.setattr(time, "time", lambda: agora + 60)    # a aprovação chega depois: a branch nova leva outro segundo
    r = dev.run_once()
    assert r.status == "proposto" and agent.tasks and gh.prs, r.detalhe
    assert not circle.store.get(reserva.APROVADOS)       # a aprovação vale uma vez


def test_orcamento_em_cache_nao_segura_o_banco_aberto(tmp_path):
    # o Orcamento vive no cache do processo: se guardasse o Store, nenhum banco fechava e a suíte inteira
    # acabava em "OSError: [Errno 24] Too many open files" no fim da sessão do pytest
    store = Store(tmp_path / "circulo.db")
    orc, vivo = reserva.de(store), weakref.ref(store)
    assert orc.store is store
    del store
    gc.collect()
    assert vivo() is None and orc.store is None
