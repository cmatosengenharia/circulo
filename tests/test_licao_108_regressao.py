"""Lição #108 (developer:reparo: rodada 1/1 não resolveu; 10920 tokens), sem_prevencao e reincidente 3x. A reincidência
só conta com a lição fora de aberta, e `_ja_desistiu` não olhava sem_prevencao: a cada volta dela a essa situação, a
mesma falha pagava outra rodada de reparo, que não resolvia e somava mais uma reincidência.
Este arquivo na main, citando a lição, é a checagem que a tira de sem_prevencao (`prevencao.teste_de_regressao`); nos
dois testes do Developer o repositório de teste não o tem, e por isso lá a lição segue sem_prevencao."""
import subprocess
from pathlib import Path

from test_reparo import ZipAgent, dev_de, verificacoes
from test_self_dev import FixAgent, erro_recorrente, git, repo  # noqa: F401 — fixture do repositório

from circulo.licoes import Licoes, assinatura_de, registrar
from circulo.prevencao import cobrar_teste
from circulo.reparo import MAX_RODADAS_REPARO, ULTIMA_FALHA

TESTE = "tests/test_licao_108_regressao.py"

ASSINATURA = "developer:reparo:- revisão dupla validador jev : n rodadas sem acor"
SEM_ACORDO = "2 rodadas sem acordo entre Validador e Jev: Jev (rubrica, teste=0.2): o teste novo não prova o que o item pede"


def _licao(circle, assinatura):
    return dict(circle.store.one("SELECT status, reincidencias FROM licoes WHERE assinatura=?", (assinatura,)))


def test_licao_108_este_arquivo_na_main_tira_a_licao_de_sem_prevencao_e_o_item_do_teste_nao_volta(circle, tmp_path):
    s, raiz = circle.store, tmp_path / "main"
    (raiz / "tests").mkdir(parents=True)
    (raiz / TESTE).write_text(Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "teste"]):
        subprocess.run([*cmd, *args], cwd=raiz, check=True)
    s.x("INSERT INTO licoes(id,assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,primeira_tick,"
        "ultima_tick,created_at,updated_at,camada) VALUES(108,?,'developer:reparo','estrutural',"
        "'developer:reparo: rodada 1/1 não resolveu; 10920 tokens','Não repetir','sem_prevencao',4,3,0,0,0,0,'ci')", (ASSINATURA,))
    Licoes(s, repo=raiz).revisar()
    r = s.one("SELECT status, prevencao FROM licoes WHERE id=108")
    assert r["status"] == "validada" and TESTE in r["prevencao"]
    assert cobrar_teste(s) == []


def test_licao_108_falha_que_ja_resistiu_nao_paga_outra_rodada_com_a_licao_sem_prevencao(circle, repo, tmp_path):  # noqa: F811
    erro_recorrente(circle)
    agent = ZipAgent(conserta_na=99)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    assert dev.run_once().status == "testes_falharam"
    assert len(agent.tasks) == 1 + MAX_RODADAS_REPARO
    sig = "developer:reparo:lint:B905"
    circle.store.x("UPDATE licoes SET status='sem_prevencao' WHERE assinatura=?", (sig,))   # o que `prevencao.exigir` faz
    circle.store.set(ULTIMA_FALHA, {})        # outro giro, outro worktree: só a lição lembra da falha
    for b in git(repo, "branch", "--list", "circulo/*", "--format=%(refname:short)").splitlines():
        git(repo, "branch", "-D", b)
    r = dev.run_once()
    assert r.status == "testes_falharam" and gh.prs == []
    assert f"já resistiu a uma rodada; lição {sig}" in r.detalhe
    assert len(agent.tasks) == 1 + MAX_RODADAS_REPARO + 1                       # só a rodada do item, nenhum reparo
    assert len(verificacoes(circle, "developer:reparo")) == 1
    assert _licao(circle, sig) == {"status": "sem_prevencao", "reincidencias": 0}


def test_licao_108_revisao_dupla_sem_acordo_nao_chama_o_reparo_nem_soma_reincidencia(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    from circulo import revisao_dupla
    from circulo.neuronios import Resultado
    assert assinatura_de("developer:reparo", f"- {revisao_dupla.PORTAO}: {SEM_ACORDO}") == ASSINATURA
    registrar(circle.ctx, "developer:reparo", False, sujeito="item", assinatura=ASSINATURA,
              motivo="rodada 1/1 não resolveu; 10920 tokens")
    circle.store.x("UPDATE licoes SET status='sem_prevencao' WHERE assinatura=?", (ASSINATURA,))
    monkeypatch.setattr(revisao_dupla, "portao", lambda store, item_id, wt: Resultado(revisao_dupla.PORTAO, False, SEM_ACORDO))
    item = erro_recorrente(circle)
    agent = FixAgent()
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once(item_id=item["id"], autorizado=True)
    assert not gh.prs and "sem acordo entre Validador e Jev" in r.detalhe
    assert len(agent.tasks) == 1 and len(verificacoes(circle, "developer:reparo")) == 1     # só o registro semeado acima
    assert _licao(circle, ASSINATURA) == {"status": "sem_prevencao", "reincidencias": 0}
