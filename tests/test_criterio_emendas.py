"""Critério de aceite congelado com ledger de emendas (ideia do Ralph, oh-my-claudecode, reimplementada): o texto só
muda por `emendar_criterio`, o original fica no ledger, e o portão do Developer recusa o PR com critério sem evidência."""
import sqlite3

import pytest

from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import criterio_aceite as ca
from circulo import validador
from circulo.cli import main
from circulo.developer import GitHubComConvencoes
from circulo.state import Store

ITEM = {"id": 7, "detalhe": "faz x\nSucesso: o painel mostra a linha nova"}


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "circulo.db"))
    ca.congelar(s, ITEM)
    return s


def test_editar_o_criterio_sem_emendar_criterio_falha(store):
    with pytest.raises(sqlite3.IntegrityError, match="emendar_criterio"):
        store.x("UPDATE criterios_aceite SET texto=? WHERE item=?", ("qualquer coisa mais fácil", 7))
    assert ca.congelado(store, 7)["texto"] == "o painel mostra a linha nova"


def test_emenda_deixa_o_texto_original_no_ledger_e_zera_a_evidencia(store):
    ca.julgar(store, 7, True, "o diff acrescenta a linha", {"painel.py": ["x"]})
    c = ca.emendar_criterio(store, 7, "`tests/test_painel.py::test_linha` passa", "o critério virou teste executável")
    assert c["texto"] == "`tests/test_painel.py::test_linha` passa" and c["testes"] == ["tests/test_painel.py::test_linha"]
    assert c["ok"] is None and c["evidencia"] is None        # a evidência era do texto antigo
    ca.emendar_criterio(store, 7, "o painel mostra a linha nova em até 1 s", "voltou a ser frase")
    ledger = ca.emendas(store, 7)
    assert [(e["texto_antigo"], e["texto_novo"], e["motivo"]) for e in ledger] == [
        ("o painel mostra a linha nova", "`tests/test_painel.py::test_linha` passa", "o critério virou teste executável"),
        ("`tests/test_painel.py::test_linha` passa", "o painel mostra a linha nova em até 1 s", "voltou a ser frase")]
    assert all(e["em"] > 0 for e in ledger)


def test_ledger_so_cresce(store):
    ca.emendar_criterio(store, 7, "o painel mostra duas linhas", "o pedido mudou")
    for sql in ("UPDATE criterios_emendas SET texto_antigo='outro'", "DELETE FROM criterios_emendas"):
        with pytest.raises(sqlite3.IntegrityError, match="ledger"):
            store.x(sql)
    assert ca.emendas(store, 7)[0]["texto_antigo"] == "o painel mostra a linha nova"


@pytest.mark.parametrize("texto, motivo", [("", "motivo"), ("texto novo", " "), ("o painel mostra a linha nova", "igual")])
def test_emenda_sem_texto_novo_ou_sem_motivo_e_recusada(store, texto, motivo):
    with pytest.raises(ValueError):
        ca.emendar_criterio(store, 7, texto, motivo)
    assert ca.emendas(store, 7) == []


def test_emenda_de_item_sem_criterio_e_recusada(store):
    with pytest.raises(ValueError, match="sem critério"):
        ca.emendar_criterio(store, 99, "texto", "motivo")


def test_pr_com_criterio_sem_evidencia_nao_abre(store):
    class GH:
        prs: list = []

        def create_pr(self, head, base, title, body):
            self.prs.append(head)
            return 1
    with pytest.raises(RuntimeError, match="sem evidência"):
        GitHubComConvencoes(GH(), store).create_pr("circulo/fix-7-123", "main", "t", "corpo")
    assert not GH.prs


CORPO = "corpo\n\nNão verificado / pulado: nada: teste do portão."
SEM_VEREDITO = '{"aprovado": true, "problemas": []}'
ATENDIDO = '{"aprovado": true, "problemas": [], "criterio_ok": true, "criterio_evidencia": "app.py soma e o giro registra"}'


class GHQueAbre:
    def create_pr(self, head, base, title, body):
        return 1


def test_gate_do_pr_decide_pelo_estado_gravado_e_nao_pelo_texto_da_linha(store):
    ca.julgar(store, 7, True, ca.SEM_EVIDENCIA, {"painel.py": ["x"]})       # evidência gravada, com o texto da recusa
    assert GitHubComConvencoes(GHQueAbre(), store).create_pr("circulo/fix-7-123", "main", "t", CORPO) == 1
    ca.julgar(store, 7, False, "nada no diff mostra a linha", {"painel.py": ["x"]})
    with pytest.raises(RuntimeError, match="Critério: ✗"):
        GitHubComConvencoes(GHQueAbre(), store).create_pr("circulo/fix-7-123", "main", "t", CORPO)


def _pedido(circle, sucesso: str) -> dict:
    item = erro_recorrente(circle)
    circle.store.x("UPDATE roadmap SET detalhe=detalhe || ? WHERE id=?", (f"\nSucesso: {sucesso}", item["id"]))
    return dict(item)


def test_developer_nao_abre_pr_de_criterio_que_ninguem_conferiu(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    """O ponto de falha do pedido: o gate do Developer (`run_once`), com o Validador sem veredito sobre o critério."""
    item = _pedido(circle, "a soma aparece no log do giro")
    monkeypatch.setattr(validador, "_chamar_llm", lambda ctx, it: lambda system, prompt: SEM_VEREDITO)
    dev, gh = dev_de(circle, repo, tmp_path, ZipAgent(conserta_na=1))
    with pytest.raises(RuntimeError, match="sem evidência"):
        dev.run_once()
    assert not gh.prs and ca.congelado(circle.store, item["id"])["evidencia"] is None


@pytest.mark.parametrize("sucesso, resposta", [("`test_app.py::test_soma` passa", SEM_VEREDITO),
                                               ("a soma aparece no log do giro", ATENDIDO)])
def test_com_o_gate_ligado_o_pr_com_evidencia_sai_na_1a_rodada_sem_conserto(circle, repo, tmp_path, monkeypatch,  # noqa: F811
                                                                             sucesso, resposta):
    """merge_sem_conserto (norte.py: PRs sem conserto): o gate novo não custa rodada de reparo a quem tem evidência."""
    item = _pedido(circle, sucesso)
    monkeypatch.setattr(validador, "_chamar_llm", lambda ctx, it: lambda system, prompt: resposta)
    agent = ZipAgent(conserta_na=1)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once()
    assert r.status == "proposto" and gh.prs and len(agent.tasks) == 1, r.detalhe
    assert ca.congelado(circle.store, item["id"])["ok"] == 1
    assert not circle.store.q("SELECT 1 FROM verificacoes WHERE ponto='developer:reparo'")


def test_banco_antigo_ganha_os_gatilhos_e_segue_congelando_e_conferindo(tmp_path):
    """Migração: a base criada antes das emendas (só `criterios_aceite`, com critério já conferido) continua valendo."""
    s = Store(str(tmp_path / "circulo.db"))
    s.x(ca.ESQUEMA)
    s.x("INSERT INTO criterios_aceite(item, texto, testes, ok, evidencia, diff, created_at, conferido_em) "
        "VALUES(7, 'o painel mostra a linha nova', '[]', 1, 'o diff acrescenta a linha', 'abc', 1.0, 2.0)")
    assert not s.q("SELECT 1 FROM sqlite_master WHERE name='criterios_emendas'")
    antigo = ca.congelado(s, 7)
    assert (antigo["texto"], antigo["ok"], antigo["evidencia"]) == ("o painel mostra a linha nova", 1, "o diff acrescenta a linha")
    assert ca.congelar(s, {"id": 7, "detalhe": "Sucesso: qualquer coisa mais fácil"})["texto"] == "o painel mostra a linha nova"
    ca.julgar(s, 7, False, "a linha sumiu", {"painel.py": ["y"]})          # conferir de novo não toca o texto
    s.x("UPDATE criterios_aceite SET texto=texto, conferido_em=3.0 WHERE item=7")   # regravar o mesmo texto não é edição
    assert ca.linha_pr(s, 7) == "Critério: ✗ o painel mostra a linha nova — a linha sumiu"
    assert ca.congelar(s, {"id": 8, "detalhe": "Sucesso: outro critério"})["texto"] == "outro critério"
    assert ca.emendas(s, 7) == []


def test_corpo_do_pr_lista_o_criterio_e_as_emendas(store):
    ca.emendar_criterio(store, 7, "o painel mostra duas linhas", "o pedido mudou")
    ca.julgar(store, 7, True, "o diff acrescenta as duas", {"painel.py": ["x"]})
    linhas = ca.linha_pr(store, 7).splitlines()
    assert linhas[0] == "Critério: ✓ o painel mostra duas linhas — o diff acrescenta as duas"
    assert linhas[1].startswith("- Emenda 1 (") and linhas[1].endswith(
        "“o painel mostra a linha nova” → “o painel mostra duas linhas” — o pedido mudou")


def test_cli_emenda_o_criterio(store, tmp_path, capsys):
    main(["--data", str(tmp_path), "emendar", "--item", "7", "--texto", "o painel mostra duas linhas", "--motivo", "o pedido mudou"])
    assert "o painel mostra duas linhas" in capsys.readouterr().out
    assert [e["motivo"] for e in ca.emendas(store, 7)] == ["o pedido mudou"]
