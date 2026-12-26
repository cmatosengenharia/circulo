"""Notas com validade (oh-my-claudecode, `<remember>` de 7 dias e `<remember priority>` permanente): a lição de falha
transitória vale 7 dias no prompt; a regra de código é permanente."""
import time

from circulo.curador_licoes import VALIDADE_DIAS, podar
from circulo.perguntas import METRICAS

JSON_PONTUAL = "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)"
DESLOGADO = "Failed to authenticate: OAuth session expired, please run /login"
LINT = "circulo/engine.py:9:1: B905 `zip()` without strict (ruff)"
DIA = 86400


def envelhecer(store, lid, dias):
    store.x("UPDATE licoes SET updated_at=? WHERE id=?", (time.time() - dias * DIA, lid))


def test_falha_transitoria_nasce_7d_e_regra_de_codigo_nasce_permanente(circle):
    L = circle.licoes
    ids = {nome: L.verificar("developer:abrir_pr", False, motivo=motivo)["id"]
           for nome, motivo in (("json", JSON_PONTUAL), ("deslogado", DESLOGADO), ("lint", LINT))}
    validade = {r["id"]: r["validade"] for r in circle.store.q("SELECT id, validade FROM licoes")}
    assert (validade[ids["json"]], validade[ids["deslogado"]], validade[ids["lint"]]) == ("7d", "7d", "permanente")


def test_licao_7d_com_8_dias_nao_entra_no_prompt_e_a_permanente_entra(circle):
    L, s = circle.licoes, circle.store
    velha = L.verificar("developer:abrir_pr", False, motivo=JSON_PONTUAL)["id"]
    nova = L.verificar("developer:reparo", False, motivo=JSON_PONTUAL)["id"]
    regra = L.verificar("developer:abrir_pr", False, motivo=LINT)["id"]
    antes = L.contexto()
    assert all(f"- #{i} " in antes for i in (velha, nova, regra))
    envelhecer(s, velha, VALIDADE_DIAS + 1)
    envelhecer(s, nova, VALIDADE_DIAS - 1)
    envelhecer(s, regra, VALIDADE_DIAS + 1)

    depois = L.contexto()

    assert f"- #{velha} " not in depois                          # temporária vencida: fora do prompt
    assert f"- #{nova} " in depois and f"- #{regra} " in depois   # temporária em dia e permanente velha: dentro
    assert len(depois) < len(antes)                              # o bloco injetado encolhe


def test_transitoria_que_volta_depois_de_corrigida_vira_permanente(circle):
    L, s = circle.licoes, circle.store
    lid = L.verificar("developer:abrir_pr", False, motivo=JSON_PONTUAL)["id"]
    s.x("UPDATE licoes SET status='validada' WHERE id=?", (lid,))
    L.verificar("developer:abrir_pr", False, motivo=JSON_PONTUAL)
    r = s.one("SELECT status, validade FROM licoes WHERE id=?", (lid,))
    assert (r["status"], r["validade"]) == ("reincidente", "permanente")
    envelhecer(s, lid, VALIDADE_DIAS + 1)
    assert f"- #{lid} " in L.contexto()


def test_licao_antiga_sem_validade_e_classificada_na_poda(circle):
    L, s = circle.licoes, circle.store
    ids = [L.verificar(ponto, False, motivo=motivo)["id"] for ponto, motivo in
           (("developer:abrir_pr", JSON_PONTUAL), ("developer:reparo", JSON_PONTUAL), ("developer:abrir_pr", LINT))]
    s.x("UPDATE licoes SET validade=NULL")
    s.x("UPDATE licoes SET reincidencias=2 WHERE id=?", (ids[1],))
    assert all(f"- #{i} " in L.contexto() for i in ids)           # sem o campo, vale como permanente

    podar(s, time.time())

    assert [r["validade"] for r in s.q("SELECT validade FROM licoes ORDER BY id")] == ["7d", "permanente", "permanente"]


def test_metrica_mede_o_tamanho_medio_do_bloco_injetado_e_a_repeticao_de_erros(circle):
    """O critério do item: o tamanho médio do bloco de lições injetado cai sem aumentar a repetição de erros."""
    L, s, agora = circle.licoes, circle.store, time.time()
    velha = L.verificar("developer:abrir_pr", False, motivo=JSON_PONTUAL)["id"]
    L.verificar("developer:reparo", False, motivo=DESLOGADO)
    L.verificar("developer:abrir_pr", False, motivo=LINT)

    podar(s, agora)
    cheio = s.get("validade_licoes")
    assert cheio == {"bloco_chars": len(L.contexto()), "bloco_medio": len(L.contexto()), "amostras": 1,
                     "vencidas": 0, "poupado_chars": 0, "reincidencias": 0}

    envelhecer(s, velha, VALIDADE_DIAS + 1)
    podar(s, agora)
    medida = s.get("validade_licoes")
    assert medida["bloco_chars"] == len(L.contexto()) < cheio["bloco_chars"]          # o bloco que vai ao prompt encolheu
    assert medida["poupado_chars"] == cheio["bloco_chars"] - medida["bloco_chars"] and medida["vencidas"] == 1
    assert medida["amostras"] == 2 and medida["bloco_medio"] == (cheio["bloco_chars"] + medida["bloco_chars"]) / 2
    assert medida["bloco_medio"] < cheio["bloco_medio"] and medida["reincidencias"] == 0   # caiu, e nenhum erro voltou

    s.x("UPDATE licoes SET status='validada' WHERE id=?", (velha,))
    L.verificar("developer:abrir_pr", False, motivo=JSON_PONTUAL)                    # o erro que tinha saído do prompt volta
    podar(s, agora)
    assert s.get("validade_licoes")["reincidencias"] == 1
    assert METRICAS["licoes_abertas"][1](s, agora)[1]["validade"] == s.get("validade_licoes")
