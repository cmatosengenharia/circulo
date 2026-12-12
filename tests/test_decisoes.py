"""Log de decisões que só cresce, com alternativas obrigatórias (OpenMontage, decision_log.json)."""
from pathlib import Path

import pytest

from circulo import decisoes
from circulo.decisoes import Decisao, DecisaoInvalida
from circulo.developer import GitHubComConvencoes


def _d(id_, escolha, alternativas=("a", "b"), confianca=0.7):
    return Decisao(id_, "abordagem", "item 7", escolha, list(alternativas), confianca, "motivo")


def test_decisao_com_uma_alternativa_e_recusada(tmp_path):
    arq = tmp_path / "7.jsonl"
    with pytest.raises(DecisaoInvalida):
        decisoes.gravar(arq, _d("d1", "a", alternativas=("a",)))
    assert not arq.exists()


def test_mesma_categoria_e_assunto_devolve_so_a_mais_nova_e_o_antigo_fica_intacto(tmp_path):
    arq = tmp_path / "7.jsonl"
    decisoes.gravar(arq, _d("d1", "a"))
    antigo = arq.read_bytes()
    decisoes.gravar(arq, _d("d2", "b"))
    decisoes.gravar(arq, _d("d1", "b"))       # id repetido: não entra de novo
    assert arq.read_bytes().startswith(antigo)
    assert len(arq.read_text(encoding="utf-8").splitlines()) == 2
    assert [d.id for d in decisoes.ler(arq)] == ["d2"]
    assert decisoes.ler(tmp_path / "nenhum.jsonl") == []


class _GH:
    def create_pr(self, head, base, title, body):
        return 9


def test_developer_grava_a_decisao_do_degrau_ao_abrir_o_pr(circle):
    corpo = "Correção.\n\nDegrau: 3 — json da stdlib\n\n## Não verificado / pulado\n\nnada: teste."
    GitHubComConvencoes(_GH(), circle.store).create_pr("circulo/fix-7-x", "main", "T", corpo)
    [d] = decisoes.ler(Path(circle.store.path).parent / "decisoes" / "7.jsonl")
    assert (d.categoria, d.assunto) == ("abordagem", "T")
    assert d.escolha == "3 — json da stdlib" and d.alternativas == list(decisoes.ESCADA)
