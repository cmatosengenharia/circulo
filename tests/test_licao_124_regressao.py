"""Lição #124: `RuntimeError: PR não aberto: Critério: ? … — sem evidência` em idle:corrigir_codigo.

No incidente #15 o Validador respondeu, mas o JSON veio cortado (`validador:revisao`: "revisão incompleta
(sem_veredito)"): ninguém julgou o critério de frase, a revisão seguiu como aprovada e o PR só caiu em `create_pr`,
depois do push, como erro de execução. O Validador que respondeu sem dizer se o critério foi atendido é perguntado de
novo, só sobre o critério."""
from test_criterio_emendas import ATENDIDO, _pedido
from test_reparo import ZipAgent, dev_de
from test_self_dev import repo  # noqa: F401 — fixture do repositório

from circulo import criterio_aceite as ca
from circulo import validador

CORTADO = '{"aprovado": true, "problemas": ["Em rodada > 0 a ordem do prompt mudou: `skill_pedida` agora vem antes de'
SO_CRITERIO = '{"criterio_ok": true, "criterio_evidencia": "app.py soma e o giro registra"}'


def _validador_que(respostas: dict, perguntas: list):
    def chamar(system, prompt):
        perguntas.append(system)
        return respostas.get(system, SO_CRITERIO)
    return lambda ctx, item: chamar


def test_licao_124_validador_sem_veredito_sobre_o_criterio_e_perguntado_de_novo_e_o_pr_abre(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    item = _pedido(circle, "a soma aparece no log do giro")
    perguntas: list = []
    monkeypatch.setattr(validador, "_chamar_llm", _validador_que({validador.SYSTEM: CORTADO}, perguntas))
    dev, gh = dev_de(circle, repo, tmp_path, ZipAgent(conserta_na=1))
    r = dev.run_once()
    assert r.status == "proposto" and gh.prs, r.detalhe
    c = ca.congelado(circle.store, item["id"])
    assert (c["ok"], c["evidencia"]) == (1, "app.py soma e o giro registra")
    assert perguntas == [validador.SYSTEM, validador.SYSTEM_CRITERIO]


def test_licao_124_criterio_ja_julgado_na_revisao_nao_custa_outra_chamada(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    _pedido(circle, "a soma aparece no log do giro")
    perguntas: list = []
    monkeypatch.setattr(validador, "_chamar_llm", _validador_que({validador.SYSTEM: ATENDIDO}, perguntas))
    dev, gh = dev_de(circle, repo, tmp_path, ZipAgent(conserta_na=1))
    assert dev.run_once().status == "proposto" and perguntas == [validador.SYSTEM]


def test_licao_124_criterio_reprovado_na_segunda_pergunta_barra_no_validador(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    item = _pedido(circle, "a soma aparece no log do giro")
    nao = '{"criterio_ok": false, "criterio_evidencia": "nada no diff escreve no log"}'
    monkeypatch.setattr(validador, "_chamar_llm", _validador_que({validador.SYSTEM: CORTADO, validador.SYSTEM_CRITERIO: nao}, []))
    dev, gh = dev_de(circle, repo, tmp_path, ZipAgent(conserta_na=1))
    r = dev.run_once()                                       # reprovação do Validador, não erro de execução
    assert not gh.prs and ca.PORTAO in r.detalhe, r.detalhe
    assert ca.congelado(circle.store, item["id"])["ok"] == 0
