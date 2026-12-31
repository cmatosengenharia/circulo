"""Cota diária por modelo (a ideia é do GPT_API_free: limite diário diferente por modelo): o loop conta as chamadas de
cada modelo no dia, sabe quanto resta antes de chamar e passa ao próximo da cadeia reserva quem já esgotou."""
import calendar

import pytest

from circulo import cota_modelo
from circulo.cota import CotaEsgotada
from circulo.disjuntor import protegida
from circulo.state import Store

GRANDE, PEQUENA = "claude-sonnet-5-5", "claude-haiku-5-5"
DIA_1 = calendar.timegm((2026, 12, 30, 23, 59, 0))       # um minuto antes da meia-noite UTC
DIA_2 = DIA_1 + 120


class Falso:
    nome = "falso"

    def __init__(self):
        self.chamadas = []

    def generate(self, *, model, **kw):
        self.chamadas.append(model)
        return f"ok {model}"


@pytest.fixture
def relogio(monkeypatch):
    agora = [DIA_1]
    monkeypatch.setattr(cota_modelo.time, "time", lambda: agora[0])
    return agora


def chamar(llm, modelo=GRANDE):
    return llm.generate(system="s", prompt="p", model=modelo, max_tokens=10)


def test_com_limite_3_a_quarta_chamada_vai_ao_modelo_reserva_e_a_virada_do_dia_zera_o_contador(monkeypatch, relogio, tmp_path):
    monkeypatch.setenv(cota_modelo.LIMITES, f"{GRANDE}=3")
    store, falso = Store(tmp_path / "c.db"), Falso()
    llm = protegida(store, falso)
    assert cota_modelo.restante(store, GRANDE) == 3 and cota_modelo.restante(store, PEQUENA) is None

    respostas = [chamar(llm) for _ in range(4)]

    assert falso.chamadas == [GRANDE, GRANDE, GRANDE, PEQUENA] and respostas[-1] == f"ok {PEQUENA}"
    assert cota_modelo.restante(store, GRANDE) == 0
    avisos = [r[0] for r in store.q("SELECT message FROM alerts WHERE kind='saude'")]
    assert len(avisos) == 1 and GRANDE in avisos[0] and "limite diário de 3" in avisos[0] and PEQUENA in avisos[0]

    relogio[0] = DIA_2
    assert cota_modelo.restante(store, GRANDE) == 3
    assert chamar(llm) == f"ok {GRANDE}" and cota_modelo.restante(store, GRANDE) == 2


def test_cadeia_inteira_sem_cota_para_antes_de_chamar_e_diz_a_causa(monkeypatch, relogio, tmp_path):
    monkeypatch.setenv(cota_modelo.LIMITES, f"{GRANDE}=1, {PEQUENA}=1")
    store, falso = Store(tmp_path / "c.db"), Falso()
    llm = protegida(store, falso)
    chamar(llm), chamar(llm)

    with pytest.raises(CotaEsgotada, match="cota diária esgotada") as e:
        chamar(llm)

    assert falso.chamadas == [GRANDE, PEQUENA] and GRANDE in str(e.value) and PEQUENA in str(e.value)


def test_sem_a_tabela_de_limites_nada_e_contado_e_a_chamada_sai_como_antes(monkeypatch, relogio, tmp_path):
    monkeypatch.delenv(cota_modelo.LIMITES, raising=False)
    store, falso = Store(tmp_path / "c.db"), Falso()

    assert chamar(protegida(store, falso)) == f"ok {GRANDE}"
    assert cota_modelo.restante(store, GRANDE) is None and store.get(cota_modelo.KV) is None


def test_tabela_de_limites_ignora_a_entrada_malformada(monkeypatch):
    monkeypatch.setenv(cota_modelo.LIMITES, f"{GRANDE}=3, {PEQUENA}=muitas, =7, solto")
    assert cota_modelo.limites() == {GRANDE: 3}
