"""Eval de fidelidade dos checks de saída (porte de evals/score_fidelity.py do caveman, github.com/JuliusBrussee/caveman).

Cada caso de circulo/fidelidade.json traz uma saída aprovada e uma reprovada conhecidas: todo check aceita a primeira e
rejeita a segunda, sem chamar o LLM. Regex frouxo demais deixa a reprovada passar; estrito demais barra a aprovada.
"""
import re

import pytest

from circulo import fidelidade, lacunas, validador


def test_os_checks_aceitam_os_aprovados_e_rejeitam_os_reprovados():
    casos = fidelidade.casos()
    assert len(casos) >= 5
    assert {c["check"] for c in casos} <= set(fidelidade.CHECKS)
    assert fidelidade.falhas(casos) == []


def test_os_checks_rodam_sem_chamar_o_llm(monkeypatch):
    monkeypatch.setattr(validador, "_chamar_llm", lambda *a, **k: pytest.fail("chamou o LLM"))
    assert fidelidade.falhas() == []


def test_regex_frouxo_deixa_o_reprovado_passar_e_o_eval_acusa(monkeypatch):
    monkeypatch.setattr(lacunas, "VAZIOS", set())
    assert any("aceitou a reprovada" in f for f in fidelidade.falhas())


def test_regex_estrito_barra_o_aprovado_e_o_eval_acusa(monkeypatch):
    monkeypatch.setattr(lacunas, "_TITULO", re.compile(r"^NAO VERIFICADO:", re.M))
    assert any("rejeitou a aprovada" in f for f in fidelidade.falhas())


def test_caso_sem_par_de_exemplos_e_falha_do_eval():
    assert fidelidade.falhas([{"check": "lacunas", "aprovada": "Não verificado / pulado: nada: coberto"}])
