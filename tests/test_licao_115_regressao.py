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


def test_licao_115_barra_nova_depois_da_rodada_nao_e_reparo_que_nao_resolveu(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    """Lição #115 (developer:reparo:timeout): a rodada consertou lint/testes e só então a revisão dupla esgotada barrou.
    A lição 'rodada 1/1 não resolveu' caía na assinatura de antes do reparo; a falha nova vai ao fatiador."""
    from circulo import fatiador, revisao_dupla
    from circulo.neuronios import Resultado
    motivo = "2 rodadas sem acordo entre Validador e Jev: Jev (rubrica, testes=0.2): teste sem timeout"
    monkeypatch.setattr(revisao_dupla, "portao", lambda store, item_id, wt: Resultado(revisao_dupla.PORTAO, False, motivo))
    item = erro_recorrente(circle)
    agent = ZipAgent(conserta_na=2)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once(item_id=item["id"], autorizado=True)
    assert not gh.prs and "sem acordo entre Validador e Jev" in r.detalhe
    assert len(agent.tasks) == 2
    assert [(v["ok"], v["assinatura"]) for v in verificacoes(circle, "developer:reparo")] == [(1, "developer:reparo:lint:B905")]
    assert circle.store.one("SELECT 1 FROM licoes WHERE assinatura LIKE 'developer:reparo:%'") is None
    assert "sem acordo entre Validador e Jev" in fatiador.motivo_de_dividir(circle.store, item["id"])
