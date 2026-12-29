"""Comparação de fatos protegidos entre o original e a reescrita (porte do 'What to protect' de
github.com/blader/humanizer): número, data, URL, citação e identificador que somem ou mudam reprovam a reescrita."""
import pytest

from circulo import developer, fatos_protegidos

FECHO = "\nNão verificado / pulado: nada: a suíte cobre o caminho novo"
ORIGINAL = ("Em 12/03/2026 o item #123 fechou com 4 de 5 testes verdes e 87% de cobertura em 3,5 s. "
            "O revisor disse \"não mexa no cache\" sobre circulo/loop.py; a fonte é https://github.com/blader/humanizer "
            "e o prazo é 3 de abril de 2026, na versão 1.72.0.")


def test_extrair_devolve_numeros_datas_urls_aspas_e_identificadores():
    assert fatos_protegidos.extrair(ORIGINAL) == {
        "12/03/2026", "#123", "4 de 5", "87%", "3,5s", "não mexa no cache", "circulo/loop.py",
        "https://github.com/blader/humanizer", "3 de abril de 2026", "1.72.0"}


@pytest.mark.parametrize("antes,depois", [
    ("4 de 5", "5 de 5"),
    ("Em 12/03/2026 o item", "O item"),
    ("não mexa no cache", "não mexa mais no cache"),
    ("87%", "78%"),
    ("3,5 s", "3,5 ms"),
    ("#123", "#124"),
    ("circulo/loop.py", "circulo/painel.py"),
    ("blader/humanizer", "blader/humanize"),
    ("3 de abril de 2026", "3 de maio de 2026"),
    ("1.72.0", "1.73.0"),
    (" e o prazo é 3 de abril de 2026, na versão 1.72.0", ""),
])
def test_reescrita_sintetica_que_altera_ou_apaga_um_fato_e_detectada(antes, depois):
    assert antes in ORIGINAL
    r = fatos_protegidos.comparar(ORIGINAL, ORIGINAL.replace(antes, depois))
    assert r["sumidos"], r


def test_reescrita_que_so_muda_as_palavras_passa():
    reescrita = ("O item #123 fechou em 12/03/2026: 4 de 5 testes verdes, cobertura de 87 %, 3,5s de suíte. "
                 "Sobre circulo/loop.py o revisor disse “não mexa no cache”. Fonte: https://github.com/blader/humanizer. "
                 "Prazo: 3 de abril de 2026 (versão 1.72.0).")
    assert fatos_protegidos.comparar(ORIGINAL, reescrita) == {"sumidos": [], "novos": []}


def test_item_novo_so_passa_se_estiver_na_evidencia():
    reescrita = ORIGINAL + " O limite agora é 12, em circulo/painel.py."
    assert fatos_protegidos.comparar(ORIGINAL, reescrita) == {"sumidos": [], "novos": ["12", "circulo/painel.py"]}
    diff = "+++ b/circulo/painel.py\n+LIMITE = 12\n"
    assert fatos_protegidos.comparar(ORIGINAL, reescrita, diff) == {"sumidos": [], "novos": []}
    assert fatos_protegidos.comparar(ORIGINAL, reescrita, "12 passed in 3.1s")["novos"] == ["circulo/painel.py"]


def test_reescrita_de_estilo_do_corpo_do_pr_que_muda_um_numero_e_descartada_e_vale_o_original():
    original = "Ótima pergunta! 4 de 5 testes passaram em app.py. Espero ter ajudado!" + FECHO
    assert developer.corrigir_fecho(original, lambda p: "5 de 5 testes passaram em app.py." + FECHO)[2] == original
    assert developer.corrigir_fecho(original, lambda p: "Os testes passaram em app.py." + FECHO)[2] == original

    fiel = "4 de 5 testes passaram em app.py." + FECHO
    assert developer.corrigir_fecho(original, lambda p: fiel)[2] == fiel

    com_novo = "4 de 5 testes passaram em app.py; o limite é 12." + FECHO
    assert developer.corrigir_fecho(original, lambda p: com_novo)[2] == original
    assert developer.corrigir_fecho(original, lambda p: com_novo, "+++ b/app.py\n+LIMITE = 12\n")[2] == com_novo


def test_correcao_da_resposta_barrada_que_muda_um_fato_nao_e_aceita_e_o_pr_nao_abre():
    """Sem o fecho (ou com afirmação sem evidência) o original não vale: a correção que muda um fato deixa a barra."""
    original = "4 de 5 testes passaram em app.py."
    ok, motivo, resposta = developer.corrigir_fecho(original, lambda p: "5 de 5 testes passaram em app.py." + FECHO)
    assert not ok and resposta == original and "não tem a seção" in motivo and "5 de 5" in motivo
    assert not developer.corrigir_fecho(original, lambda p: "Os testes passaram em app.py." + FECHO)[0]

    com_fecho = original + "\nNão verificado / pulado: nada: coberto por tests/test_app.py"
    assert developer.corrigir_fecho(original, lambda p: com_fecho) == (True, "nada: coberto por tests/test_app.py", com_fecho)

    diff = "--- a/app.py\n+++ b/app.py\n+x = 1\n"
    afirma = "Criado `circulo/painel.py`; 4 de 5 testes passaram." + FECHO
    ok, motivo, resposta = developer.corrigir_fecho(afirma, lambda p: "5 de 5 testes passaram." + FECHO, diff)
    assert not ok and resposta == afirma and motivo.startswith("afirmações sem evidência") and "5 de 5" in motivo
    sem_afirmar = "4 de 5 testes passaram." + FECHO
    assert developer.corrigir_fecho(afirma, lambda p: sem_afirmar, diff)[::2] == (True, sem_afirmar)
