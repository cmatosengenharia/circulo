"""Cadeia de modelos reserva (retry.fallbackChains do oh-my-pi): o limite de taxa ou a falta de capacidade do modelo
pedido passa a chamada ao próximo modelo da cadeia, com a troca registrada; a cadeia esgotada falha com a causa."""
import urllib.error

import pytest

from circulo import llm_cache
from circulo.disjuntor import protegida
from circulo.failover import BACKOFF_S, LLMComCadeia
from circulo.llm import CADEIAS, LLMResult, cadeia_de_modelos
from circulo.state import Store

GRANDE, PEQUENA = "claude-sonnet-5-5", "claude-haiku-5-5"


class Falso:
    nome = "falso"

    def __init__(self, erros: dict | None = None):
        self.erros, self.chamadas = erros or {}, []

    def generate(self, *, model, **kw):
        self.chamadas.append(model)
        if model in self.erros:
            raise self.erros[model]
        return f"ok {model}"

    def complete(self, system, prompt, max_tokens):
        return "ok", 1


class Kv(dict):
    def get(self, k, default=None):
        return super().get(k, default)

    def set(self, k, v):
        self[k] = v

    def x(self, sql, params):
        self.setdefault("alertas", []).append(params[0])


def montar(erros=None):
    falso, store, esperas = Falso(erros), Kv(), []
    return LLMComCadeia(falso, store, esperas.append), falso, store, esperas


def test_tabela_da_cadeia_por_porte_so_tem_modelos_que_o_loop_ja_usa():
    assert CADEIAS == {"pequena": ("pequena", "grande"), "grande": ("grande", "pequena")}
    assert cadeia_de_modelos(GRANDE) == [GRANDE, PEQUENA] and cadeia_de_modelos(PEQUENA) == [PEQUENA, GRANDE]
    assert cadeia_de_modelos("modelo-de-fora") == ["modelo-de-fora"]


def test_429_no_primeiro_modelo_e_atendido_pelo_segundo_e_a_troca_fica_registrada():
    llm, falso, store, esperas = montar({GRANDE: RuntimeError("claude -p: API Error: 429 rate_limit_error")})

    assert llm.generate(system="s", prompt="p", model=GRANDE, max_tokens=10) == f"ok {PEQUENA}"

    assert falso.chamadas == [GRANDE, PEQUENA] and esperas == [BACKOFF_S]
    troca, respondeu = store["alertas"]
    assert GRANDE in troca and "limite_de_taxa" in troca and PEQUENA in troca
    assert PEQUENA in respondeu and "respondeu" in respondeu


def test_erro_de_capacidade_tambem_troca_de_modelo():
    sobrecarga = urllib.error.HTTPError("http://x", 529, "Overloaded", None, None)
    llm, falso, store, _ = montar({PEQUENA: sobrecarga})

    assert llm.generate(system="s", prompt="p", model=PEQUENA, max_tokens=10) == f"ok {GRANDE}"
    assert "sobrecarga" in store["alertas"][0]


def test_todos_em_429_o_erro_diz_a_causa_e_os_modelos_tentados():
    erro = RuntimeError("HTTP Error 429: Too Many Requests")
    llm, falso, store, _ = montar({GRANDE: erro, PEQUENA: erro})

    with pytest.raises(RuntimeError, match="cadeia de modelos esgotada") as e:
        llm.generate(system="s", prompt="p", model=GRANDE, max_tokens=10)

    assert falso.chamadas == [GRANDE, PEQUENA]
    assert GRANDE in str(e.value) and PEQUENA in str(e.value) and "limite_de_taxa" in str(e.value) and "429" in str(e.value)
    assert e.value.__cause__ is erro and "esgotada" in store["alertas"][-1]


def test_erro_que_nao_e_de_taxa_nem_de_capacidade_sobe_sem_trocar():
    llm, falso, store, esperas = montar({GRANDE: RuntimeError("claude -p: Prompt is too long")})

    with pytest.raises(RuntimeError, match="too long"):
        llm.generate(system="s", prompt="p", model=GRANDE, max_tokens=10)

    assert falso.chamadas == [GRANDE] and esperas == [] and "alertas" not in store


def test_modelo_fora_da_tabela_nao_tem_cadeia_e_o_erro_sobe_como_veio():
    erro = RuntimeError("HTTP Error 429: Too Many Requests")
    llm, falso, store, _ = montar({"modelo-de-fora": erro})

    with pytest.raises(RuntimeError) as e:
        llm.generate(system="s", prompt="p", model="modelo-de-fora", max_tokens=10)

    assert e.value is erro and falso.chamadas == ["modelo-de-fora"] and "alertas" not in store


def test_a_llm_do_loop_ja_sai_com_a_cadeia(monkeypatch):
    monkeypatch.setattr("circulo.failover.time.sleep", lambda s: None)
    falso, store = Falso({GRANDE: RuntimeError("HTTP Error 429: Too Many Requests")}), Kv()
    llm = protegida(store, falso)

    assert llm.generate(system="s", prompt="p", model=GRANDE, max_tokens=10) == f"ok {PEQUENA}"
    assert llm.nome == "falso" and llm.complete("s", "p", 5) == ("ok", 1)


def test_no_caminho_do_loop_o_429_nao_vira_chamada_falha_e_a_troca_fica_no_banco(monkeypatch):
    """A métrica do item: com o principal em 429, nenhuma chamada do loop fica registrada como falha (llm_calls.ok=0)
    e ninguém precisa intervir; a troca e quem respondeu ficam nos alertas de saúde do banco real."""
    monkeypatch.setattr("circulo.failover.time.sleep", lambda s: None)

    class Limitada(Falso):
        def generate(self, *, model, **kw):
            return LLMResult(super().generate(model=model, **kw), 0, model, entrada=10, saida=5)

    store, falso = Store(), Limitada({GRANDE: RuntimeError("claude -p: API Error: 429 rate_limit_error")})
    out = llm_cache.gerar(store, protegida(store, falso), papel="builder", project_id=1, system="s", prompt="p",
                          model=GRANDE, max_tokens=100)

    assert out.model == PEQUENA and falso.chamadas == [GRANDE, PEQUENA]
    assert [tuple(r) for r in store.q("SELECT ok, COUNT(*) FROM llm_calls GROUP BY ok")] == [(1, 1)]
    troca, respondeu = (r[0] for r in store.q("SELECT message FROM alerts WHERE kind='saude' ORDER BY id"))
    assert "limite_de_taxa" in troca and GRANDE in troca and f"o modelo {PEQUENA} respondeu" in respondeu
