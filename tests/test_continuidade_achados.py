"""Veredito com fallback seguro e continuidade de achados entre revisões (técnica do scheduled_repository_reviewer
do claude-cookbooks, reimplementada): só aprovação explícita vira 'ok'; os achados de cada rodada ficam em
`revisao_dupla` por item e a rodada seguinte diz o que foi resolvido, o que é novo e o que persiste."""
import pytest
from test_revisao_dupla import APROVA, ITEM, _wt

from circulo import revisao_dupla, validador


@pytest.mark.parametrize("valor, esperado", [(None, "concerns"), ("talvez", "concerns"), ("true", "concerns"), (1, "concerns"),
                                             (False, "concerns"), (True, "ok"), ("ok", "ok")])
def test_veredito_ausente_ou_desconhecido_vira_concerns(valor, esperado):
    assert revisao_dupla.veredito_seguro(valor) == esperado


def test_validador_nao_aprova_veredito_desconhecido_com_problema_listado():
    v = validador.veredito_de('{"aprovado": "talvez", "problemas": ["o teste não chama soma()"]}')
    assert v["aprovado"] is False and v["problemas"] == ["o teste não chama soma()"]
    assert validador.veredito_de('{"aprovado": null, "problemas": ["regressão em app.py"]}')["aprovado"] is False


@pytest.mark.parametrize("resposta", ['{"aprovado": null, "problemas": []}', '{"aprovado": "talvez"}', '{"aprovado": 1, "problemas": []}'])
def test_veredito_invalido_sem_problema_concreto_nao_e_veredito_e_a_revisao_nunca_sai_ok(circle, tmp_path, resposta):
    assert validador.veredito_de(resposta) is None
    wt, base = _wt(tmp_path)
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: resposta, externo=lambda s, p: None)
    assert v["fonte"] == "sem_veredito" and v["veredito"] == "concerns" and v["incompleta"] is True


@pytest.mark.parametrize("malformada", [None, "achado solto", {"id": "a"}, 7, [1, None, {"id": "a"}, "  "]])
def test_lista_de_achados_malformada_resulta_em_nenhum_id(malformada):
    assert revisao_dupla.ids_de(malformada) == []


def test_id_do_achado_nao_muda_com_a_nota_nem_com_a_caixa():
    assert revisao_dupla.ids_de(["Jev (rubrica, teste=0.2): o teste novo não prova o que o item pede"]) == \
        revisao_dupla.ids_de(["jev (rubrica, teste=0.0): O teste novo não prova o que o item pede."])


def _rodada(store, problemas):
    return revisao_dupla.combinar(store, 7, "wt", {"aprovado": not problemas, "problemas": problemas, "fonte": "llm"}, None)


def test_segunda_revisao_separa_resolvidos_novos_e_persistentes(circle):
    primeira = _rodada(circle.store, ["mudança fora do escopo em app.py", "o teste não chama soma()"])
    assert primeira["continuidade"] == {"resolvidos": [], "persistentes": [],
                                        "novos": ["mudança fora do escopo em app.py", "o teste não chama soma()"]}
    segunda = _rodada(circle.store, ["O teste não chama soma().", "segredo em config.py"])
    c = segunda["continuidade"]
    assert c == {"resolvidos": ["mudança fora do escopo em app.py"], "novos": ["segredo em config.py"],
                 "persistentes": ["O teste não chama soma()."]}
    assert len(c["resolvidos"]) == 1 and len(c["novos"]) == 1
    texto = validador.feedback_validador(segunda)
    for rotulo, achado in (("Resolvidos", "fora do escopo"), ("Novos", "segredo em config.py"), ("Persistentes", "soma()")):
        assert any(linha.startswith(rotulo) and achado in linha for linha in texto.splitlines())


def test_rodada_anterior_malformada_no_banco_conta_tudo_como_novo(circle):
    _rodada(circle.store, ["a"])
    circle.store.x("UPDATE revisao_dupla SET achados='{não é json'")
    assert _rodada(circle.store, ["b"])["continuidade"] == {"resolvidos": [], "novos": ["b"], "persistentes": []}


def test_revisao_sem_veredito_sai_marcada_incompleta_e_nunca_ok(circle, tmp_path):
    wt, base = _wt(tmp_path)
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: "sem json", externo=lambda s, p: None)
    assert v["veredito"] == "concerns" and v["incompleta"] is True
    r = circle.store.one("SELECT motivo FROM verificacoes WHERE ponto=? ORDER BY id DESC", (validador.PONTO_REVISAO,))
    assert r["motivo"].startswith(revisao_dupla.INCOMPLETA)
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: APROVA, externo=lambda s, p: None)
    assert v["veredito"] == "ok" and v["incompleta"] is False
