"""lição #19 (developer:testes:timeout): o pytest centra o cabeçalho da falha em 80 colunas, então um teste de nome
longo sai com só `__` (ou `_`) de cada lado. O cabeçalho não era lido como o teste que falhou e o "timeout" do NOME do
teste virava a assinatura `:timeout` e a classe "ambiente": a falha de código passava por rede lenta e reincidia."""
import pytest

from circulo.licoes import assinatura_de, classificar

NOME = "test_5xx_e_timeout_sao_repetidos_uma_vez_com_espera_curta_e_jitter[falha0]"


def _cabecalho(nome: str) -> str:
    n = max((80 - len(nome) - 2) // 2, 1)          # a largura do `sep("_", nome)` do pytest num terminal de 80 colunas
    return f"{'_' * n} {nome} {'_' * n}"


@pytest.mark.parametrize("nome", [NOME, "test_um_timeout_de_nome_tao_comprido_que_o_pytest_so_poe_um_sublinhado_x[a]"])
def test_licao_19_cabecalho_estreito_do_pytest_e_o_teste_que_falhou(nome):
    saida = f"=================================== FAILURES ===================================\n" \
            f"{_cabecalho(nome)}\n\n>       assert item and llm.chamadas == 2\nE       assert 1 == 2\n"
    assert assinatura_de("developer:testes", saida) == f"developer:testes:teste:{nome}"
    assert classificar("developer:testes", saida) == "trabalho"


def test_licao_19_assinatura_registrada_nao_e_timeout():
    motivo = f"__ {NOME} __"                         # o texto exato da lição #19
    assert assinatura_de("developer:testes", motivo) == f"developer:testes:teste:{NOME}"
    assert classificar("developer:testes", motivo) == "trabalho"
