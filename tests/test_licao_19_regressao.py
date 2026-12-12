"""lição #19 (developer:testes:timeout): o pytest centra o cabeçalho da falha em 80 colunas, então um teste de nome
longo sai com só `__` (ou `_`) de cada lado. O cabeçalho não era lido como o teste que falhou e o "timeout" do NOME do
teste virava a assinatura `:timeout` e a classe "ambiente": a falha de código passava por rede lenta e reincidia."""
import socket
import time
import urllib.request

import pytest

from circulo.licoes import assinatura_de, classificar
from circulo.rede_fechada import LOOPBACK, RedeExternaFechada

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


def test_licao_19_teste_nunca_sai_para_a_rede_externa():
    """lição #19 (validação passou de 900 s): um teste que chega à rede real espera DNS e timeouts de 15 s; a suíte
    inteira é fechada para fora da máquina, então qualquer chamada nova cai na hora, sem depender de quem lembra de
    trocar a função."""
    inicio = time.monotonic()
    with pytest.raises(OSError, match="lição #19"):   # o urllib embrulha num URLError, que também é OSError
        urllib.request.urlopen("https://api.github.com/search/repositories?q=x", timeout=15)
    with pytest.raises(RedeExternaFechada):
        socket.create_connection(("8.8.8.8", 53), timeout=15)
    assert time.monotonic() - inicio < 1


def test_licao_19_loopback_continua_livre():
    assert "127.0.0.1" in LOOPBACK
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        with socket.create_connection(srv.getsockname(), timeout=1):
            pass


def test_licao_19_uma_so_forma_de_fechar_a_rede_sem_troca_por_funcao():
    """lição #19: a listagem de skills no upstream não é mais trocada por fixture própria; a rede fechada da suíte é o
    único caminho, e a função real cai nela na hora."""
    from circulo import skills
    assert skills.arquivos_upstream.__module__ == "circulo.skills"
    with pytest.raises(OSError, match="lição #19"):
        skills.arquivos_upstream("https://github.com/trailofbits/skills", "skills/sharp-edges")
