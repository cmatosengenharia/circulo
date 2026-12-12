"""Compressão que preserva regiões de código (técnica do caveman-compress, https://github.com/JuliusBrussee/caveman):
só a prosa das memórias e lições é cortada; bloco cercado, código inline, URL, caminho, cabeçalho e versão ficam
byte a byte iguais."""
import re
from pathlib import Path

import pytest

from circulo import condensador, curador_licoes
from circulo.condensador import comprimir_prosa, protegidas
from circulo.memoria import Memoria
from circulo.state import Store

RAIZ = Path(__file__).resolve().parent.parent
# a memória escrita do loop (documentador.py gera estes arquivos a partir do banco de lições, práticas e entregas)
MEMORIAS = ["docs/licoes.md", "docs/PRATICAS.md", "docs/decisoes.md", "docs/evolucao.md", "docs/agentes.md"]


def _tokens(s: str) -> int:
    """Contagem aproximada (tiktoken não é dependência): cada palavra e cada pontuação é um token."""
    return len(re.findall(r"\w+|[^\w\s]", s))


@pytest.mark.parametrize("arquivo", MEMORIAS)
def test_memoria_real_do_loop_comprime_e_regioes_ficam_byte_a_byte_iguais(arquivo):
    texto = (RAIZ / arquivo).read_text(encoding="utf-8")
    saida = comprimir_prosa(texto)
    assert saida != texto                          # comprimiu de fato: a conferência das regiões não caiu no original
    assert protegidas(saida) == protegidas(texto) and protegidas(texto)
    assert _tokens(saida) < _tokens(texto), f"{arquivo}: economia {1 - _tokens(saida) / _tokens(texto):.1%}"


def test_regioes_divergentes_devolvem_o_original(monkeypatch):
    monkeypatch.setattr(condensador, "CORTE", re.compile("\0\\d+\0"))   # um corte que apaga uma região protegida
    texto = "O arquivo circulo/a.py e o `pytest -q`."
    assert comprimir_prosa(texto) == texto


def test_prosa_perde_artigos_e_enchimento_e_mantem_sujeito_e_verbo():
    assert (comprimir_prosa("Na verdade o teste basicamente falha porque a função `a.b` não existe. Ela falhou.")
            == "teste falha porque função `a.b` não existe. Ela falhou.")
    assert comprimir_prosa("A execução bem-sucedida é a última.") == "execução bem-sucedida é última."


def test_bloco_cercado_nao_e_tocado_nem_por_dentro():
    bloco = "```python\n# o comentário fica\nx = a if o else um\n```"
    assert bloco in comprimir_prosa(f"O código é basicamente este:\n{bloco}\nE o resto é prosa.")


def test_licao_no_prompt_comprime_a_prevencao_e_mantem_a_assinatura():
    r = {"id": 7, "status": "aberta", "reincidencias": 0, "resolvida": 0,
         "assinatura": "developer:reparo: o teste falhou em tests/test_a.py",
         "prevencao": "Na verdade basicamente rode o `pytest -q` antes de abrir o PR"}
    linha = curador_licoes.linha_licao(r)
    assert linha == "- #7 [aberta] developer:reparo: o teste falhou em tests/test_a.py: rode `pytest -q` antes de abrir PR"


def test_memoria_lida_na_sessao_sai_comprimida():
    s = Store(":memory:")
    s.x("INSERT INTO licoes(assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,created_at,updated_at) "
        "VALUES('developer:lint','developer','trabalho','o ruff basicamente reclamou de um import em circulo/a.py',"
        "'rode o `ruff check` antes','validada',1,0,1,1)")
    bloco = Memoria(s).contexto("ruff lint import", "corrigir_codigo")
    assert "circulo/a.py" in bloco and "`ruff check`" in bloco and "basicamente" not in bloco
