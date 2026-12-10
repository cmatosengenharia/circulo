"""Regressão da lição #22 (estudo:saida_invalida, neurônio estudo:pedido): a reincidência do tick 21807 foi a LLM
citar entre aspas sem escape dentro da justificativa (`opcional "depende de ambiente".`). O JSON quebrava ali, a
justificativa sumia e o estudo inteiro era descartado como "resposta sem JSON válido: falta_chave: justificativa"."""
import json

from circulo.estudo import _parse
from circulo.saida_json import Motivo

ACHADOS = [{"ideia": "Renderização por props", "fonte": "Remotion", "url": "https://remotion.dev/docs", "base": "inferido"}]


def _resposta_com_aspas_soltas() -> str:
    inteiro = json.dumps({"veredito": "adaptar",
                          "justificativa": "o render do mp4 é um passo opcional QUOTEdepende de ambienteQUOTE. Assim o teste segue.",
                          "achados": ACHADOS, "item": {"titulo": "t", "detalhe": "d", "sucesso": "s"}}, ensure_ascii=False)
    return inteiro.replace("QUOTE", '"')


def test_licao_22_aspas_sem_escape_na_justificativa_nao_descartam_o_estudo():
    saida = _parse(_resposta_com_aspas_soltas())
    assert saida.motivo is Motivo.OK, str(saida)
    assert saida.dados["veredito"] == "adaptar" and not saida.cortada
    assert saida.dados["justificativa"] == 'o render do mp4 é um passo opcional "depende de ambiente". Assim o teste segue.'
    assert saida.dados["achados"] == ACHADOS


def test_licao_22_aspas_sem_escape_e_corte_pelo_limite_aproveitam_o_que_chegou_inteiro():
    texto = _resposta_com_aspas_soltas()
    saida = _parse(texto[:texto.index('"item"')])
    assert saida.motivo is Motivo.OK and saida.cortada, str(saida)
    assert saida.dados["justificativa"].endswith("Assim o teste segue.")
