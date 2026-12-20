"""Teto relativo da saída que entra no contexto (AutoGPT, Agent.execute): acima de 1/3 do orçamento, aviso + cabeça + cauda."""
from pathlib import Path

from test_reparo import ZipAgent, dev_de, verificacoes
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import reparo
from circulo.condensador import limitar_saida


def test_saida_acima_de_um_terco_do_orcamento_vira_aviso_com_cabeca_e_cauda_e_o_log_guarda_tudo(tmp_path):
    texto = "\n".join(f"linha {n}: " + "x" * 40 for n in range(400))
    log = tmp_path / "saidas" / "wt.log"
    curto = limitar_saida(texto, 3000, log)
    assert len(curto) <= 3000 // 3 * 4                     # tokens ≈ caracteres/4, como no resto do condensador
    linhas = curto.splitlines()
    assert "saída grande demais" in linhas[0] and str(log) in linhas[0] and str(len(texto)) in linhas[0]
    assert linhas[1] == texto.splitlines()[0] and linhas[-1] == texto.splitlines()[-1]
    assert all(linha in texto.splitlines() for linha in linhas[1:])          # só linhas inteiras
    assert log.read_text(encoding="utf-8") == texto


def test_saida_pequena_passa_intacta_e_nao_grava_log(tmp_path):
    log = tmp_path / "wt.log"
    assert limitar_saida("FAILED tests/test_x.py::test_y", 3000, log) == "FAILED tests/test_x.py::test_y"
    assert not log.exists()


def test_orcamento_menor_que_o_aviso_ainda_respeita_o_teto(tmp_path):
    assert len(limitar_saida("x" * 500, 30, tmp_path / "wt.log")) <= 30 // 3 * 4


class MuitosZips(ZipAgent):
    """Na 1ª rodada deixa 60 `zip` sem strict: 60 linhas de B905 na saída do lint."""

    def run(self, task, workdir):
        out = super().run(task, workdir)
        if len(self.tasks) < self.conserta_na:
            app = Path(workdir) / "app.py"
            app.write_text(app.read_text() + "".join(f'P{n} = list(zip("ab", "cd"))\n' for n in range(60)))
        return out


def test_reparo_recebe_o_aviso_no_lugar_da_saida_gigante_e_o_corte_fica_registrado(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(reparo, "ORCAMENTO_REPARO", 1500)
    erro_recorrente(circle)
    agent = MuitosZips(conserta_na=2)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once()
    assert r.status == "proposto" and gh.prs, r.detalhe
    prompt = agent.tasks[1]
    assert "saída grande demais" in prompt and prompt.count("B905") < 60
    [log] = (Path(circle.ctx.data_dir) / "saidas").glob("*.log")
    assert str(log) in prompt and log.read_text(encoding="utf-8").count("B905") == 60
    [corte] = verificacoes(circle, "developer:saida_cortada")
    assert corte["ok"] == 1 and str(log) in corte["motivo"]
