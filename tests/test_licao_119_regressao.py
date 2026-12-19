"""Lição #119: a pesquisa de mercado registrou como erro do loop (mercado:pesquisa) um `claude -p` com a conta deslogada
("Failed to authenticate: this login reached its time limit"). Sessão caída é estado da conta, não defeito da pesquisa:
ela acusa ao guardião (conta.vigiar) e a tarefa só volta a ser trabalho quando o login voltar.

Os testes passam pelo `llm.AssinaturaLLM` de verdade, com um `claude` de mentira que responde a mensagem real: é a
conversão dessa mensagem em `ContaDeslogada` que a pesquisa precisa reconhecer."""
import json
import stat
import time

import pytest

from circulo import conta, llm, mercado

MENSAGEM = ("Failed to authenticate: this login reached its time limit and cannot be renewed. Run `claude auth login` to "
            "sign in again, or use `claude setup-token` and set CLAUDE_CODE_OAUTH_TOKEN for unattended jobs")


@pytest.fixture
def deslogado(circle, tmp_path):
    """Liga na pesquisa um `claude` que conta as chamadas e responde como a conta deslogada respondeu."""
    chamadas = tmp_path / "chamadas"
    roteiro = tmp_path / "claude"
    roteiro.write_text(f"""#!/usr/bin/env python3
import sys
sys.stdin.read()
open({str(chamadas)!r}, "a").write("x")
print({json.dumps(json.dumps({"type": "result", "is_error": True, "result": MENSAGEM}))})
sys.exit(1)
""")
    roteiro.chmod(roteiro.stat().st_mode | stat.S_IEXEC)
    circle.ctx.dl.llm = llm.AssinaturaLLM(cmd=str(roteiro))
    return chamadas


def test_licao_119_a_mensagem_real_do_claude_vira_conta_deslogada(circle, deslogado):
    with pytest.raises(llm.ContaDeslogada, match="this login reached its time limit"):
        circle.ctx.dl.llm.generate(system="s", prompt="p", model="claude-haiku-5-5", max_tokens=mercado.MAX_TOKENS)


def test_licao_119_conta_deslogada_nao_vira_licao_e_acusa_ao_guardiao(circle, deslogado):
    s = circle.store
    assert mercado.pesquisar(circle.ctx) is None
    assert deslogado.read_text() == "x"                             # o `claude` foi chamado e respondeu deslogado
    assert s.one("SELECT COUNT(*) n FROM licoes WHERE ponto='mercado:pesquisa'")["n"] == 0
    espera = s.get("self_dev_espera")
    assert espera["motivo"].startswith(conta.DESLOGADO) and espera["ate"] > time.time() and espera["precisa_de_voce"]
    assert mercado.devida(s)                                        # a pesquisa da semana continua devida


def test_licao_119_pesquisa_nao_e_trabalho_enquanto_a_conta_esta_deslogada(circle, deslogado):
    s = circle.store
    assert circle._tem_trabalho("pesquisar_mercado")
    mercado.pesquisar(circle.ctx)
    assert not circle._tem_trabalho("pesquisar_mercado")
    s.set("self_dev_espera", None)                                  # o guardião viu o login de volta e liberou
    assert circle._tem_trabalho("pesquisar_mercado")
    assert deslogado.read_text() == "x"
