"""Lições por 'patch' e gatilhos de criação (hermes-agent `skill_manage`): o patch troca só o trecho que errou,
exige que o texto antigo apareça exatamente 1 vez e sobe a versão; uma lição nasce de tarefa com 5+ chamadas de
ferramenta, recuperação de erro, correção do usuário ou fluxo não óbvio."""
import pytest

from circulo.licoes_patch import deve_virar_licao, patch_licao


def _licao(circle, prevencao):
    lic = circle.licoes.verificar("planejador:saida", False, motivo="resposta sem JSON válido", assinatura="planejador:x")
    circle.store.x("UPDATE licoes SET prevencao=? WHERE id=?", (prevencao, lic["id"]))
    return lic["id"]


def _row(store, lid):
    return dict(store.one("SELECT prevencao, versao, patch_em FROM licoes WHERE id=?", (lid,)))


def test_patch_troca_so_o_trecho_e_sobe_a_versao(circle):
    lid = _licao(circle, "Rode o ruff. Depois rode o pytest -q. Não use shim.")
    antes = _row(circle.store, lid)
    assert antes["versao"] == 1 and antes["patch_em"] is None
    patch_licao(circle.store, lid, "pytest -q", "python -m pytest -q")
    depois = _row(circle.store, lid)
    assert depois["prevencao"] == "Rode o ruff. Depois rode o python -m pytest -q. Não use shim."
    assert depois["versao"] == 2 and depois["patch_em"] is not None


@pytest.mark.parametrize("antigo", ["inexistente", "rode"])
def test_patch_rejeita_zero_ou_mais_de_uma_ocorrencia(circle, antigo):
    lid = _licao(circle, "rode o ruff e rode o pytest")
    with pytest.raises(ValueError):
        patch_licao(circle.store, lid, antigo, "x")
    assert _row(circle.store, lid) == {"prevencao": "rode o ruff e rode o pytest", "versao": 1, "patch_em": None}


def test_deve_virar_licao_pelos_quatro_gatilhos():
    assert deve_virar_licao({"chamadas": 5})
    assert not deve_virar_licao({"chamadas": 2, "erro_recuperado": False})
    assert deve_virar_licao({"chamadas": 1, "erro_recuperado": True})
    assert deve_virar_licao({"chamadas": 1, "correcao_usuario": True})
    assert deve_virar_licao({"chamadas": 1, "fluxo_nao_obvio": True})
