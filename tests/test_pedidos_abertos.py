"""Um PR aberto por pedido (porte do rascunho único por app do Git Sync do ToolJet): a segunda execução do mesmo pedido
empurra o commit novo na branch do PR que já está aberto e comenta nele; a entrada sai da tabela quando o PR sai."""
import time

from test_reparo import ZipAgent, dev_de
from test_self_dev import FakeGH, erro_recorrente, git, repo  # noqa: F401 — fixture do repositório

from circulo.merge_gate import MergeGate


class GH(FakeGH):
    def __init__(self):
        super().__init__()
        self.comentarios = []

    def pr_state(self, number):
        return {"state": "open", "merged": False}

    def _req(self, metodo, rota, corpo=None):
        self.comentarios.append((metodo, rota, corpo["body"]))


def _duas_execucoes(circle, repo, tmp_path, monkeypatch, entre=lambda branch: None):  # noqa: F811
    item = erro_recorrente(circle)
    dev, _ = dev_de(circle, repo, tmp_path, ZipAgent(conserta_na=1))
    gh = dev.gh._gh = GH()
    r1 = dev.run_once()
    assert r1.status == "proposto" and r1.pr == 42, r1.detalhe
    branch = gh.prs[0][0]
    entre(branch)
    agora = time.time
    monkeypatch.setattr(time, "time", lambda: agora() + 5)      # a branch da 2ª execução leva o relógio no nome
    dev.agent = ZipAgent(conserta_na=1, prefixo='"""Segunda execução."""\n')
    r2 = dev.run_once(item_id=item["id"])
    assert r2.status == "proposto" and r2.pr == 42, r2.detalhe
    return item, gh, branch


def test_duas_execucoes_do_mesmo_pedido_dao_um_pr_com_dois_commits_e_o_merge_tira_a_entrada(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    item, gh, branch = _duas_execucoes(circle, repo, tmp_path, monkeypatch)
    from circulo import pedidos_abertos
    origin, s = repo.parent / "origin.git", circle.store
    assert len(gh.prs) == 1                                              # um único PR aberto
    assert git(origin, "rev-list", "--count", f"main..{branch}") == "2"  # com dois commits, na mesma branch
    assert "Segunda execução" in git(origin, "show", f"{branch}:app.py")
    assert git(origin, "branch", "--list", "circulo/fix-*").split() == [branch]
    assert [(m, rota) for m, rota, _ in gh.comentarios] == [("POST", "/issues/42/comments")]
    assert pedidos_abertos.tabela(s)[str(item["id"])]["branch"] == branch
    assert s.one("SELECT branch FROM prs WHERE number=42")["branch"] == branch     # o conserto segue na branch do PR
    MergeGate(circle.ctx, gh, "humano")._fechar(42, True)
    assert pedidos_abertos.tabela(s) == {}


def test_branch_do_pr_aberto_que_sumiu_e_recriada_com_o_motivo(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    item, gh, branch = _duas_execucoes(circle, repo, tmp_path, monkeypatch,
                                       entre=lambda b: git(repo, "push", "-q", "origin", "--delete", b))
    from circulo import pedidos_abertos
    assert len(gh.prs) == 1
    assert "Segunda execução" in git(repo.parent / "origin.git", "show", f"{branch}:app.py")
    assert "sumiu" in pedidos_abertos.tabela(circle.store)[str(item["id"])]["motivo"]
    assert "sumiu" in gh.comentarios[0][2]
