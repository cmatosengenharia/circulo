"""Limitador de janela deslizante estrita (de free-claude-code, core/rate_limit.py): nunca mais de N chamadas ao modelo
por janela; relógio e sleep injetáveis, nenhum sleep real."""
import pytest
from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import limite
from circulo.limite import Limitador, Limites, ler


class Relogio:
    def __init__(self):
        self.t, self.esperas = 100.0, []

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.esperas.append(s)
        self.t += s


def test_quarta_aquisicao_espera_o_primeiro_registro_sair_da_janela(capsys):
    r = Relogio()
    lim = Limitador(Limites(chamadas=3, janela=10), relogio=r, dormir=r.dormir)
    for passo in (0, 2, 3):
        r.t += passo
        with lim:
            pass
    assert r.esperas == []
    with lim:
        assert r.t == 110.0
    assert r.esperas == [5.0]
    assert "esperando 5.0s" in capsys.readouterr().out


@pytest.mark.parametrize("chamadas,janela", [(0, 10), (-1, 10), (3, 0), (3, -1), (3, float("inf"))])
def test_parametros_invalidos_levantam_value_error(chamadas, janela):
    with pytest.raises(ValueError):
        Limites(chamadas=chamadas, janela=janela)


def test_limites_lidos_da_configuracao():
    assert ler({"CIRCULO_LIMITE_CHAMADAS": "5", "CIRCULO_LIMITE_JANELA_S": "30"}) == Limites(5, 30.0)
    assert ler({}) == limite.PADRAO


class Conta:
    def __init__(self):
        self.usos = 0

    def __enter__(self):
        self.usos += 1

    def __exit__(self, *a):
        return None


def test_chamada_do_developer_passa_pelo_limitador(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    conta = Conta()
    monkeypatch.setattr(limite, "MODELO", conta)
    erro_recorrente(circle)
    agent = ZipAgent()
    dev, _gh = dev_de(circle, repo, tmp_path, agent)
    dev.run_once()
    assert agent.tasks and conta.usos >= len(agent.tasks)


def test_chamada_dos_papeis_passa_pelo_limitador(monkeypatch):
    from circulo import llm_cache
    conta = Conta()
    monkeypatch.setattr(limite, "MODELO", conta)

    class Falha:
        def generate(self, **kw):
            raise RuntimeError("fora")

    monkeypatch.setattr(llm_cache, "pode_repetir", lambda exc, retry: False)
    monkeypatch.setattr(llm_cache, "registrar", lambda *a, **k: 0)
    monkeypatch.setattr(llm_cache, "_anotar", lambda *a, **k: None)
    monkeypatch.setattr(llm_cache, "_aceita", lambda *a, **k: None)
    with pytest.raises(RuntimeError):
        llm_cache.gerar(type("S", (), {"tick": 0})(), Falha(), papel="builder", project_id=None, system="s",
                        prompt="p", model="m", max_tokens=1)
    assert conta.usos == 1
