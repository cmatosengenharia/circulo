"""Lição #102: o limite de uso do modelo (429, "You've reached your Fable limit") já tinha a assinatura
`developer:agente:limite_de_uso`, mas a descrição da lição (`_descricao`, que nomeia a causa por `causa_de_json`) vinha
do dump de subagent_stats ("refused: depth limit…"), então o item pedia correção de um erro que não existe."""
from circulo.licoes import _descricao, causa_de_json

LIMITE = ('"refused": {"depth_limit": 0, "concurrency_limit": 0, "budget": 0}, "by_type": {}}, "safety_stops": 0, '
          '"is_error": true, "num_turns": 1, "subtype": "success", "api_error_status": 429, '
          '"api_error_origin": "first_party", "api_error": "model_requires_usage_credits", '
          '"result": "You\'ve reached your Fable limit. Switch to another model, or manage usage credits at '
          'https://claude.ai/settings/usage?from=cc_cli_limit_message, to continue.", "type": "result", '
          '"duration_ms": 485}')


def test_licao_102_limite_de_uso_descrito_pela_causa_e_nao_pelo_dump_de_subagentes(circle):
    lic = circle.licoes.verificar("developer:agente", False, sujeito="wt", motivo=LIMITE)
    gravada = circle.store.one("SELECT assinatura, classe, descricao FROM licoes WHERE id=?", (lic["id"],))
    assert (gravada["assinatura"], gravada["classe"]) == ("developer:agente:limite_de_uso", "ambiente")
    assert gravada["descricao"].startswith("developer:agente: limite de uso — "), gravada["descricao"]
    assert gravada["descricao"] == _descricao("developer:agente", LIMITE)


def test_licao_102_so_o_campo_429_do_json_e_limite_e_max_turns_continua_maximo_de_passos():
    """O texto solto ("rate limit" num log de max_turns) não vira limite de uso: só o campo estruturado da API."""
    turnos = ('{"type":"result","subtype":"error_max_turns","is_error":true,"result":"hit the rate limit once",'
              '"terminal_reason":"max_turns"}')
    assert causa_de_json(turnos) == "maximo_de_passos"
    api = '{"type":"result","is_error":true,"api_error_status":4290,"terminal_reason":"api_error"}'
    assert causa_de_json(api) == "erro_de_api"
    assert causa_de_json(LIMITE) == "limite_de_uso"
