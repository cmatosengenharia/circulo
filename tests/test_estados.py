"""Vocabulário único de status de PR (circulo/estados.py; técnica de career-ops, templates/states.yml + STATUS_RANK
de dedup-tracker.mjs): todo texto de estado resolve por um mapa só e o desconhecido tem rank 0, nunca avançado."""
import re
from pathlib import Path

import pytest

import test_pedidos_abertos
from test_self_dev import repo  # noqa: F401 — fixture do repositório

from circulo import condensador, estados, impressao_pr

TROCADOS = ("pedidos_abertos.py", "impressao_pr.py", "planejador.py", "condensador.py")


@pytest.mark.parametrize("texto,canonico", [
    ("aberto", "aberto"), ("open", "aberto"), ("OPEN", "aberto"), (" Closed ", "fechado"), ("MERGED", "mergeado"),
])
def test_alias_resolve_para_o_id_canonico(texto, canonico):
    assert estados.resolver(texto) == canonico


@pytest.mark.parametrize("texto", ["draft", "", None])
def test_texto_desconhecido_da_rank_zero_e_nunca_conta_como_avancado(texto):
    assert estados.resolver(texto) is None
    assert estados.rank(texto) == 0
    assert estados.avancado(texto) is False


def test_ranking_poe_fechado_abaixo_de_aberto_e_mergeado_no_topo():
    assert 0 < estados.rank("closed") < estados.rank("open") < estados.rank("merged")
    assert [estados.avancado(t) for t in ("closed", "open", "merged")] == [False, False, True]


def test_ranking_com_id_inexistente_falha_a_carga():
    with pytest.raises(ValueError, match="arquivado"):
        estados.validar_vocabulario(rank={**estados.RANK, "arquivado": 4})


def test_modulos_trocados_nao_comparam_status_por_literal():
    textos = "|".join(sorted(estados.validar_vocabulario()))
    for nome in TROCADOS:
        fonte = (Path(estados.__file__).parent / nome).read_text(encoding="utf-8")
        assert not re.findall(rf"""['"]({textos})['"]""", fonte), nome


def test_pr_aberto_com_estado_em_maiusculas_e_reaproveitado_sem_abrir_outro(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(test_pedidos_abertos.GH, "pr_state", lambda self, number: {"state": "OPEN", "merged": False})
    _item, gh, _branch = test_pedidos_abertos._duas_execucoes(circle, repo, tmp_path, monkeypatch)
    assert len(gh.prs) == 1


def test_fechado_e_mergeado_por_alias_contam_no_disjuntor_e_na_medicao():
    historico = [{"titulo": "Portar X", "checks_falhos": ["test"], "estado": "closed"}] * impressao_pr.LIMITE
    assert impressao_pr.veredito_abertura("Portar X", ["test"], historico) == "bloquear"
    assert condensador._grupo([("merged", 0, 100), ("fechado", 1, 900)])["mergeados"] == 1
