"""Lição #115 (developer:reparo:timeout, "rodada 1/1 não resolveu; 531 tokens"): o reparo consertou o lint/testes,
mas a resposta curta da rodada de reparo substituía a do Developer, que já trazia o fecho 'Não verificado / pulado'.
O portão do fecho então barrava a rodada que tinha resolvido. O fecho declarado antes do reparo continua valendo."""
from test_reparo import ZipAgent, dev_de, verificacoes
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import lacunas


class ReparoSemFechoAgent(ZipAgent):
    """1ª rodada: B905 e o fecho declarado; rodada de reparo: conserta o lint e responde só 'Corrigi o zip.'."""

    def run(self, task, workdir):
        out = super().run(task, workdir)
        if len(self.tasks) > 1:
            out["resposta"] = "Corrigi o zip."
        return out


def test_licao_115_resposta_do_reparo_sem_fecho_nao_apaga_o_fecho_do_developer(circle, repo, tmp_path):  # noqa: F811
    item = erro_recorrente(circle)
    agent = ReparoSemFechoAgent(conserta_na=2)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once()
    assert r.status == "proposto" and gh.prs, r.detalhe
    assert len(agent.tasks) == 2
    assert [v["ok"] for v in verificacoes(circle, "developer:reparo")] == [1]
    assert "o agente de teste só reescreve app.py" in circle.store.get(f"{lacunas.DECLARADAS}:{item['id']}")
