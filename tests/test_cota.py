"""Cota de tokens por pedido: cada chamada reserva a estimativa (prompt + teto de saída), acerta com o consumo real,
avisa uma vez em 80% e, quando a reserva não cabe mais, recusa com a razão 'orçamento esgotado'."""
import pytest

from circulo.cota import KV, TOKENS_PEDIDO, CotaEsgotada, LLMComCota, com_cota
from circulo.disjuntor import protegida
from circulo.llm import LLMResult


class Falso:
    nome = "falso"

    def __init__(self, tokens: int = 400, erro: Exception | None = None):
        self.tokens, self.erro, self.chamadas = tokens, erro, 0

    def generate(self, **kw):
        self.chamadas += 1
        if self.erro:
            raise self.erro
        return LLMResult("ok", self.tokens, kw["model"])

    def complete(self, system, prompt, max_tokens):
        self.chamadas += 1
        return "ok", self.tokens


class Kv(dict):
    def get(self, k, default=None):
        return super().get(k, default)

    def set(self, k, v):
        self[k] = v

    def x(self, sql, params):
        self.setdefault("alertas", []).append(params[0])


def chamar(llm):
    return llm.generate(system="s" * 200, prompt="p" * 200, model="m", max_tokens=300)      # estimativa: 100 + 300


def test_terceira_chamada_de_400_num_orcamento_de_1000_e_recusada_com_um_aviso_e_o_saldo_real():
    falso, store = Falso(400), Kv(run_id="pedido-1")
    llm = LLMComCota(falso, store, 1000)

    assert chamar(llm).tokens == 400 and "alertas" not in store
    assert chamar(llm).tokens == 400
    with pytest.raises(CotaEsgotada, match="orçamento esgotado"):
        chamar(llm)

    assert falso.chamadas == 2                                  # a recusada não chegou à LLM
    (aviso,) = store["alertas"]
    assert "80%" in aviso and "800 de 1000" in aviso
    assert store[KV] == {"pedido": "pedido-1", "gasto": 800, "reservado": 0, "avisado": True}
    assert llm.saldo() == 200


def test_o_acerto_usa_o_consumo_real_e_o_aviso_de_80_nao_repete():
    falso, store = Falso(450), Kv(run_id="pedido-1")
    llm = LLMComCota(falso, store, 1000)

    for _ in range(3):
        llm.complete("s" * 100, "p" * 100, 50)                  # estimativa de 100, consumo real de 450: a 3ª ainda cabe

    assert falso.chamadas == 3 and store[KV]["gasto"] == 1350 and llm.saldo() == -350
    assert len(store["alertas"]) == 1
    with pytest.raises(CotaEsgotada):
        llm.complete("s", "p", 1)


def test_chamada_que_falha_devolve_a_reserva_inteira():
    store = Kv(run_id="pedido-1")
    llm = LLMComCota(Falso(erro=RuntimeError("HTTP Error 500")), store, 1000)

    with pytest.raises(RuntimeError, match="500"):
        chamar(llm)

    assert store[KV]["gasto"] == 0 and store[KV]["reservado"] == 0 and llm.saldo() == 1000


def test_pedido_novo_comeca_com_o_orcamento_cheio():
    falso, store = Falso(400), Kv(run_id="pedido-1")
    llm = LLMComCota(falso, store, 1000)
    chamar(llm)
    chamar(llm)

    store.set("run_id", "pedido-2")

    assert chamar(llm).tokens == 400 and store[KV] == {"pedido": "pedido-2", "gasto": 400, "reservado": 0, "avisado": False}


def test_sem_orcamento_configurado_nao_ha_cota_e_com_ele_o_loop_chama_por_ela(monkeypatch):
    monkeypatch.delenv(TOKENS_PEDIDO, raising=False)
    falso = Falso(400)
    assert com_cota(falso, Kv()) is falso

    monkeypatch.setenv(TOKENS_PEDIDO, "1000")
    store = Kv(run_id="pedido-1")
    llm = protegida(store, falso)
    chamar(llm)
    chamar(llm)
    with pytest.raises(CotaEsgotada, match="orçamento esgotado"):
        chamar(llm)

    assert store[KV]["gasto"] == 800 and llm.nome == "falso"
    assert "disjuntor_llm" not in store or store["disjuntor_llm"]["estado"] == "fechado"    # cota esgotada não abre o circuito
