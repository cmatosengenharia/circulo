"""Failover da LLM por candidatos: o erro trocável (autenticação, limite de uso, 5xx, timeout) passa a chamada ao
próximo candidato, põe o que falhou em quarentena e registra a troca no painel; o erro definitivo não troca."""
import subprocess

import pytest

from circulo.disjuntor import LLMProtegida, protegida
from circulo.failover import KV, MAX_TENTATIVAS, QUARENTENA_S, RESERVAS, Candidato, LLMComReservas, classificar, com_reservas
from circulo.llm import AssinaturaLLM, ContaDeslogada

LOGIN = "claude -p: Failed to authenticate. API Error: 401"


class Falso:
    nome = "falso"

    def __init__(self, erro: Exception | None = None):
        self.erro, self.chamadas = erro, []

    def generate(self, **kw):
        self.chamadas.append(kw)
        if self.erro:
            raise self.erro
        return f"ok {kw.get('model')}"


class Kv(dict):
    def get(self, k, default=None):
        return super().get(k, default)

    def set(self, k, v):
        self[k] = v

    def x(self, sql, params):
        self.setdefault("alertas", []).append(params[0])


def montar(*llms, agora=lambda: 1000.0, modelos=()):
    store = Kv()
    nomes = ["principal", *(f"reserva{i}" for i in range(1, len(llms)))]
    cands = [Candidato(n, x, m) for n, x, m in zip(nomes, llms, [*modelos, *[None] * len(llms)], strict=False)]
    return LLMComReservas(cands, store, agora), store


def test_erro_de_autenticacao_troca_de_candidato_poe_em_quarentena_e_registra_no_painel():
    primeiro, segundo = Falso(ContaDeslogada(LOGIN)), Falso()
    llm, store = montar(primeiro, segundo)

    assert llm.generate(system="s", prompt="p", model="m", max_tokens=10) == "ok m"

    assert len(primeiro.chamadas) == 1 and len(segundo.chamadas) == 1
    assert store[KV]["principal"] == {"falhas": 1, "ate": 1000.0 + QUARENTENA_S}
    assert "reserva1" not in store[KV]
    (aviso,) = store["alertas"]
    assert "principal" in aviso and "reserva1" in aviso and "quarentena" in aviso


def test_candidato_em_quarentena_e_pulado_e_volta_quando_ela_vence():
    relogio = [1000.0]
    primeiro, segundo = Falso(ContaDeslogada(LOGIN)), Falso()
    llm, store = montar(primeiro, segundo, agora=lambda: relogio[0])
    llm.generate(model="m")

    relogio[0] += QUARENTENA_S - 1
    llm.generate(model="m")
    assert len(primeiro.chamadas) == 1 and len(segundo.chamadas) == 2 and len(store["alertas"]) == 1

    relogio[0] += 2
    llm.generate(model="m")
    assert len(primeiro.chamadas) == 2 and store[KV]["principal"]["falhas"] == 2      # falhas consecutivas

    primeiro.erro = None
    relogio[0] += QUARENTENA_S + 1
    assert llm.generate(model="m") == "ok m" and "principal" not in store[KV]      # o sucesso zera o contador


def test_erro_definitivo_nao_dispara_troca():
    primeiro, segundo = Falso(RuntimeError("claude -p: Prompt is too long")), Falso()
    llm, store = montar(primeiro, segundo)

    with pytest.raises(RuntimeError, match="too long"):
        llm.generate(model="m")

    assert segundo.chamadas == [] and KV not in store and "alertas" not in store


def test_no_maximo_n_tentativas_e_o_ultimo_erro_sobe():
    falsos = [Falso(RuntimeError(f"HTTP Error 503: conta {i}")) for i in range(MAX_TENTATIVAS + 1)]
    llm, store = montar(*falsos)

    with pytest.raises(RuntimeError, match=f"conta {MAX_TENTATIVAS - 1}"):
        llm.generate(model="m")

    assert [len(f.chamadas) for f in falsos] == [1] * MAX_TENTATIVAS + [0]
    assert "não há outro candidato" in store["alertas"][-1]


def test_todos_em_quarentena_a_chamada_ainda_sai():
    primeiro, segundo = Falso(ContaDeslogada(LOGIN)), Falso()
    llm, store = montar(primeiro, segundo)
    store[KV] = {n: {"falhas": 1, "ate": 1000.0 + QUARENTENA_S} for n in ("principal", "reserva1")}

    assert llm.generate(model="m") == "ok m"

    assert len(primeiro.chamadas) == 1 and store[KV] == {"principal": {"falhas": 2, "ate": 1000.0 + QUARENTENA_S}}


def test_candidato_com_modelo_proprio_troca_o_modelo_da_chamada():
    primeiro, segundo = Falso(RuntimeError("Claude AI usage limit reached|1760000000")), Falso()
    llm, _ = montar(primeiro, segundo, modelos=(None, "claude-haiku-5-5"))
    assert llm.generate(model="claude-sonnet-5-5") == "ok claude-haiku-5-5"


@pytest.mark.parametrize("exc,classe", [
    (ContaDeslogada(LOGIN), "trocavel"),
    (RuntimeError("claude -p: Credit balance is too low"), "trocavel"),
    (RuntimeError("Claude AI usage limit reached|1760000000"), "trocavel"),
    (RuntimeError("HTTP Error 429: Too Many Requests"), "trocavel"),
    (RuntimeError("HTTP Error 529: overloaded"), "trocavel"),
    (subprocess.TimeoutExpired("claude", 600), "trocavel"),
    (RuntimeError("claude -p: Prompt is too long"), "definitivo"),
    (RuntimeError("claude -p: invalid_request_error: messages: field required"), "definitivo"),
    (ValueError("entrada inválida"), "definitivo"),
])
def test_classificar(exc, classe):
    assert classificar(exc) == classe


def test_sem_reservas_configuradas_a_llm_fica_como_esta(monkeypatch):
    monkeypatch.delenv(RESERVAS, raising=False)
    llm = AssinaturaLLM()
    assert com_reservas(llm, Kv()) is llm
    monkeypatch.setenv(RESERVAS, "@claude-haiku-5-5")
    falso = Falso()
    assert com_reservas(falso, Kv()) is falso          # só quem chama o `claude -p` troca de conta/modelo


def test_reservas_do_ambiente_viram_candidatos_e_o_loop_chama_por_eles(monkeypatch):
    monkeypatch.setenv(RESERVAS, "CONTA_B, @claude-haiku-5-5, CONTA_SEM_TOKEN")
    monkeypatch.setenv("CONTA_B", "tok-b")
    monkeypatch.delenv("CONTA_SEM_TOKEN", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok-a")
    vistos = []

    def run(cmd, *, env, **kw):
        vistos.append((env.get("CLAUDE_CODE_OAUTH_TOKEN"), cmd[cmd.index("--model") + 1]))
        if env.get("CLAUDE_CODE_OAUTH_TOKEN") == "tok-a" and "haiku" not in cmd[cmd.index("--model") + 1]:
            return subprocess.CompletedProcess(cmd, 1, '{"is_error": true, "result": "Failed to authenticate"}', "")
        return subprocess.CompletedProcess(cmd, 0, '{"result": "oi", "usage": {"input_tokens": 1, "output_tokens": 1}}', "")

    monkeypatch.setattr(subprocess, "run", run)
    store = Kv()
    llm = protegida(store, AssinaturaLLM())

    assert isinstance(llm, LLMProtegida)
    r = llm.generate(system="s", prompt="p", model="claude-sonnet-5-5", max_tokens=10)

    assert r.text == "oi" and vistos == [("tok-a", "claude-sonnet-5-5"), ("tok-b", "claude-sonnet-5-5")]
    assert "principal" in store[KV] and "CONTA_B" in store["alertas"][0] and "tok-b" not in store["alertas"][0]
    assert llm.busca_web is True and llm.nome == "assinatura"
