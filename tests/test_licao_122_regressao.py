"""Lição #122: o Developer pôs uma gravação (tabela licoes_no_prompt) dentro de `Licoes.contexto()`, a função que só
monta o bloco de lições do prompt; Validador e Jev reprovaram o efeito colateral numa leitura, 12 vezes. Agora o bloco é
montado com a conexão em modo só leitura: a escrita ali dentro falha na hora, em qualquer teste que monte o prompt.

O critério citado no motivo da lição (promoção com 3 usos, arquivamento em 30 dias) é o aceite do item #514, que foi o
que errou; este item entrega só a trava contra o erro. O arquivamento que já existe está em tests/test_curador_orcamento.py."""
import sqlite3
import threading

import pytest


def _licao(store):
    store.x("INSERT INTO licoes(assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,created_at,"
            "updated_at) VALUES('developer:abrir_pr:x','developer:abrir_pr','trabalho','erro','não repetir','aberta',1,0,0,0)")


def test_licao_122_escrita_dentro_do_contexto_das_licoes_falha(circle, monkeypatch):
    s = circle.store
    _licao(s)
    monkeypatch.setattr("circulo.praticas.bloco", lambda store: store.set("licoes_no_prompt", [1]) or "")
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        circle.licoes.contexto()
    assert s.get("licoes_no_prompt") is None
    s.set("depois", 1)                                    # fora do bloco a conexão volta a gravar, mesmo após o erro
    assert s.get("depois") == 1


def test_licao_122_montar_o_contexto_nao_muda_o_banco(circle):
    s = circle.store
    _licao(s)
    antes = s.db.total_changes
    assert "developer:abrir_pr:x" in circle.licoes.contexto()
    assert "developer:abrir_pr:x" in circle.licoes.contexto(resolvidas_so_titulo=True)
    assert s.db.total_changes == antes


def test_licao_122_so_leitura_e_reentrante_e_a_escrita_de_outra_thread_espera_o_bloco(circle):
    """`Store.lock` é RLock: `q()` dentro do bloco não trava; a outra thread só grava depois que o bloco fecha, sem
    receber o erro de só leitura."""
    s, erros = circle.store, []

    def grava():
        try:
            s.set("de_outra_thread", 1)
        except sqlite3.Error as exc:
            erros.append(exc)
    t = threading.Thread(target=grava)
    with s.so_leitura():
        assert s.q("SELECT 1 n")[0]["n"] == 1             # mesmo lock, mesma thread
        t.start()
        t.join(0.2)
        assert t.is_alive() and s.get("de_outra_thread") is None
    t.join(5)
    assert not t.is_alive() and not erros and s.get("de_outra_thread") == 1
