"""Lição #3: o aviso do Claude Code no stderr (`[claude-code:<código>]`) vem colado ao fim do evento `result` e empurra
subtype/terminal_reason para fora da cauda de 600 que o self_dev guarda. Sobrava só metadado do SDK, e a falha do
developer:agente virava `saida_ilegivel` em vez de uma causa nomeada."""
import pytest

from circulo.licoes import _descricao, assinatura_de, causa_de_json

USO = ('dex": 1, "model_usage_since_last_result": {"claude-fable-5-2": {"inputTokens": 8, "outputTokens": 920, '
       '"cacheReadInputTokens": 249931, "cacheCreationInputTokens": 1789, "webSearchRequests": 0, "costUSD": 0.1154742, '
       '"contextWindow": 1000000, "maxOutputTokens": 128000, "thinkingTokens": 258, "canonicalModel": "claude-fable-5-2", '
       '"provider": "firstParty", "costBasis": "list"}}, "credential_expires_at": "2027-01-16T15:03:24.582Z"}')
AVISO = '[claude-code:unrecognized_model] {"model":"claude-fable-5-2","query_source":"sdk"}'


def _sig(saida: str) -> str:
    return assinatura_de("developer:agente", saida)


@pytest.mark.parametrize("corte", [600, 300, 120])
def test_licao_3_aviso_do_claude_code_e_a_causa_seja_onde_for_o_corte(corte):
    cauda = (USO + AVISO)[-corte:]
    assert causa_de_json(cauda) == "unrecognized_model"
    assert _sig(cauda) == "developer:agente:unrecognized_model"


def test_licao_3_a_causa_especifica_do_result_vence_o_aviso():
    turnos = '{"type": "result", "subtype": "error_max_turns", "is_error": true, "terminal_reason": "max_turns"}' + AVISO
    assert _sig(turnos) == "developer:agente:maximo_de_passos"


def test_licao_3_a_descricao_da_licao_diz_a_causa():
    assert _descricao("developer:agente", USO + AVISO) == "developer:agente: unrecognized model"
