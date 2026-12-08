"""Lição #106: o portão de tamanho (diff > MAX_LINES) ia ao agente de reparo, que não encolhe um diff de 1895 linhas;
a falha resistia, virava lição de reparo e a próxima vez saía como "reparo não repetido". PR grande demais não se
conserta numa rodada: vai direto ao fatiador, sem chamada paga e sem lição de reparo."""
from pathlib import Path

from test_reparo import dev_de, verificacoes
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import fatiador
from circulo.merge_gate import MAX_LINES


class AgenteGrande:
    def __init__(self):
        self.tasks = []

    def run(self, task, workdir):
        self.tasks.append(task)
        corpo = "".join(f"X{i} = {i}\n" for i in range(MAX_LINES + 50))
        (Path(workdir) / "app.py").write_text(f"def soma(a, b):\n    return a + b\n\n\n{corpo}")
        (Path(workdir) / "test_app.py").write_text("from app import soma\n\n\ndef test_soma():\n"
                                                   "    # lição #106\n    assert soma(2, 2) == 4\n")
        return {"ok": True, "tokens": 1000, "log": "ok", "resposta": "Não verificado / pulado: nada: teste."}


def test_licao_106_pr_grande_demais_vai_ao_fatiador_sem_rodada_de_reparo(circle, repo, tmp_path):  # noqa: F811
    item = erro_recorrente(circle)
    agent = AgenteGrande()
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once(item_id=item["id"], autorizado=True)
    assert r.status == "testes_falharam" and gh.prs == [] and "quebre em partes" in r.detalhe
    assert len(agent.tasks) == 1                                   # nenhuma rodada de reparo paga
    assert verificacoes(circle, "developer:reparo") == []          # nem lição de reparo que "resiste"
    assert "reparo não repetido" not in r.detalhe
    assert "quebre em partes" in fatiador.motivo_de_dividir(circle.store, item["id"])
