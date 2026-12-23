"""Etapas nomeadas do pedido (técnica do ToolJet AI: planejar, construir, checar): cada ponto do loop que termina uma
etapa grava o evento, e o quadro da Equipe ao vivo mostra a etapa atual e o tempo em cada uma."""
from __future__ import annotations

import time
from pathlib import Path

from circulo import equipe, etapas_pedido, fatiador, revisor, roadmap
from circulo.etapas_pedido import Etapa
from circulo.merge_gate import REQUIRED_CHECKS, MergeGate
from circulo.self_dev import SelfDeveloper
from circulo.state import Store

from test_revisor import OK_CMD, AgenteDeArquivo, GHVarios
from test_self_dev import repo  # noqa: F401 — fixture do repositório


def _pedido_com_pr(circle, repo):  # noqa: F811
    """Um pedido simulado pelos pontos reais do loop: o item nasce no ponto único do roteiro, o Fatiador o entrega ao
    Developer e o Developer abre o PR. Devolve (item, GitHub falso)."""
    s, agora = circle.store, time.time()
    s.x("UPDATE roadmap SET status='feito'")
    pid = s.x("INSERT INTO perguntas(chave,persona,texto,status,created_at,updated_at) VALUES('k','pm','?','valida',?,?)", (agora, agora))
    item = roadmap.gravar_item(s, roadmap.Origem(pid), "Pedido simulado", "d", "e")
    s.x("UPDATE roadmap SET estudo='ok' WHERE id=?", (item,))
    gh = GHVarios(repo.parent / "origin.git")
    dev = SelfDeveloper(circle.ctx, repo, AgenteDeArquivo("mod_pedido.py"), gh, test_cmd=OK_CMD)
    assert fatiador.proximo(circle.ctx, dev, None) == item
    r = dev.run_once(item_id=item)
    assert r.status == "proposto", r.detalhe
    return item, gh


def _card(store, item):
    return next(k for col in equipe.quadro(store) for k in col["cards"] if k["id"] == item)


def test_pedido_simulado_gera_planejar_construir_checar_concluido_em_ordem(circle, repo):  # noqa: F811
    s = circle.store
    item, gh = _pedido_com_pr(circle, repo)
    assert _card(s, item)["etapa"]["rotulo"] == "checar"                 # PR aberto: o quadro mostra a etapa em curso
    assert revisor.revisar(s, MergeGate(circle.ctx, gh, "cmatosengenharia")) == "executar"
    atual = etapas_pedido.atual(s, [item])[item]
    assert [e["etapa"] for e in atual["eventos"]] == ["planejar", "construir", "checar", "concluido"]
    assert [e["em"] for e in atual["eventos"]] == sorted(e["em"] for e in atual["eventos"])
    etapa = _card(s, item)["etapa"]                                      # item feito há pouco: coluna 'Em produção'
    assert etapa["rotulo"] == "concluido" and list(etapa["duracao_s"]) == ["planejar", "construir", "checar"]


def test_pedido_que_falha_no_gate_aparece_travado_em_checar_com_a_razao(circle, repo):  # noqa: F811
    s = circle.store
    item, gh = _pedido_com_pr(circle, repo)
    gh.check_runs = lambda sha: [{"id": i, "name": nome, "status": "completed", "conclusion": "failure"} for i, nome in enumerate(REQUIRED_CHECKS)]
    revisor.revisar(s, MergeGate(circle.ctx, gh, "cmatosengenharia"))
    etapa = _card(s, item)["etapa"]
    assert etapa["etapa"] == "travado" and etapa["rotulo"] == "travado em checar"
    assert "checks falhando" in etapa["motivo"] and etapa["motivo"] in etapa["resumo"]
    revisor.revisar(s, MergeGate(circle.ctx, gh, "cmatosengenharia"))    # o gate repete o veredito a cada giro: um evento só
    assert [e["etapa"] for e in etapas_pedido.atual(s, [item])[item]["eventos"]].count("travado") == 1


def test_pr_so_esperando_o_ci_continua_em_checar(circle, repo):  # noqa: F811
    s = circle.store
    item, gh = _pedido_com_pr(circle, repo)
    gh.pendentes = set(gh.prs)
    revisor.revisar(s, MergeGate(circle.ctx, gh, "cmatosengenharia"))
    assert etapas_pedido.atual(s, [item])[item]["rotulo"] == "checar"


def test_painel_lista_a_etapa_atual_e_a_duracao_de_cada_uma(monkeypatch):
    store, relogio = Store(":memory:"), [1000.0]
    monkeypatch.setattr(etapas_pedido.time, "time", lambda: relogio[0])
    for espera, etapa in ((0, Etapa.PLANEJAR), (60, Etapa.CONSTRUIR), (120, Etapa.CONSTRUIR), (0, Etapa.CHECAR)):
        relogio[0] += espera
        etapas_pedido.registrar_etapa(store, 7, etapa)
    relogio[0] += 20
    atual = etapas_pedido.atual(store, [7, 8])
    assert list(atual) == [7]                                            # pedido sem evento não aparece
    assert atual[7]["rotulo"] == "checar" and atual[7]["duracao_s"] == {"planejar": 60, "construir": 120, "checar": 20}
    assert atual[7]["resumo"] == "checar há 20 s · planejar 1 min · construir 2 min · checar 20 s"
    etapas_pedido.registrar_etapa(store, 7, Etapa.TRAVADO, "checks falhando: Testes")
    relogio[0] += 300
    atual = etapas_pedido.atual(store, [7])[7]
    assert atual["resumo"].startswith("travado em checar há 5 min: checks falhando: Testes · planejar 1 min")
    assert atual["duracao_s"]["checar"] == 20                            # o tempo travado não conta como checagem


def test_a_tela_da_equipe_desenha_a_etapa_na_linha_que_o_cartao_ja_mostra(circle):
    """O cartão do quadro desenha `evidencia` (linha e dica): a etapa vai na frente dela, sem mudar a tela."""
    s, agora = circle.store, time.time()
    item = s.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
               "VALUES('Item','d','loop','em_andamento','branch x',999,?,?)", (agora, agora))
    etapas_pedido.registrar_etapa(s, item, Etapa.CONSTRUIR)
    card = _card(s, item)
    assert card["evidencia"] == f"etapa: {card['etapa']['resumo']} · branch x" and card["evidencia"].startswith("etapa: construir há ")
    assert "k.evidencia" in Path(equipe.__file__).with_suffix(".html").read_text(encoding="utf-8")
