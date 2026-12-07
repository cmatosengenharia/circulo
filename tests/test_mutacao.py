"""Teste de mutação (porte do benchmark do ponytail, github.com/DietrichGebert/ponytail): o Validador injeta bugs
pequenos nas linhas que o PR adicionou e confere se os testes do próprio PR os pegam. Só aviso: nunca reprova o PR."""
import subprocess
import time

from circulo import mutacao, validador

MODULO = "def adulto(idade):\n    if idade < 18:\n        return False\n    return True\n"
FRACO = "from mod import adulto\n\n\ndef test_adulto():\n    assert adulto(30) in (True, False)\n"
FORTE = ("from mod import adulto\n\n\ndef test_adulto():\n    assert not adulto(17)\n    assert adulto(18)\n"
         "    assert adulto(30)\n")


def _git(wt, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=wt, capture_output=True,
                          text=True, check=True).stdout.strip()


def _pr(tmp_path, teste):
    wt = tmp_path / "wt"
    wt.mkdir()
    _git(wt, "init", "-q")
    (wt / "leia.md").write_text("x\n")
    _git(wt, "add", "-A")
    _git(wt, "commit", "-qm", "base")
    base = _git(wt, "rev-parse", "HEAD")
    (wt / "mod.py").write_text(MODULO)
    (wt / "tests").mkdir()
    (wt / "tests" / "test_mod.py").write_text(teste)
    return wt, base


def test_mutantes_so_nas_linhas_adicionadas_e_no_maximo_cinco():
    fonte = "def f(a, b):\n    if a < b:\n        return a + 1\n    return b\n"
    todos = mutacao.mutantes(fonte, {1, 2, 3, 4})
    descr = [d for d, _ in todos]
    assert any("<" in d and ">=" in d for d in descr) and any("if" in d for d in descr) and any("+1" in d for d in descr)
    assert all(m != fonte for _, m in todos)
    assert mutacao.mutantes(fonte, {4}) == []                    # linha 4 não tem operador: nada a mutar
    longo = "\n".join(f"def f{i}(a):\n    if a < {i}:\n        return 1\n    return 0" for i in range(5))
    assert len(mutacao.mutantes(longo, set(range(1, 30)))) == mutacao.MAX_MUTANTES


def test_teste_fraco_deixa_o_mutante_sobreviver(tmp_path):
    wt, base = _pr(tmp_path, FRACO)
    r = mutacao.rodar(wt, base)
    assert r["total"] == 3 and r["pegos"] == 0 and len(r["sobreviventes"]) == 3


def test_teste_forte_mata_todos(tmp_path):
    wt, base = _pr(tmp_path, FORTE)
    r = mutacao.rodar(wt, base)
    assert r["total"] == 3 and r["pegos"] == 3 and r["sobreviventes"] == []
    assert (wt / "mod.py").read_text() == MODULO                 # a mutação roda numa cópia, nunca no worktree
    assert _git(wt, "diff", "--cached", "--name-only") == ""     # nem o índice do worktree é tocado


def test_linhas_de_arquivo_rastreado_mudado_contam_sem_git_add(tmp_path):
    wt, base = _pr(tmp_path, FORTE)
    _git(wt, "add", "-A")
    _git(wt, "commit", "-qm", "pr")
    (wt / "mod.py").write_text(MODULO.replace("18", "21"))       # mudança não commitada num arquivo rastreado
    assert mutacao._linhas_adicionadas(wt, base)["mod.py"] == {1, 2, 3, 4}
    assert mutacao._linhas_adicionadas(wt, _git(wt, "rev-parse", "HEAD")) == {"mod.py": {2}}
    assert _git(wt, "diff", "--cached", "--name-only") == ""


def test_validador_registra_a_taxa_sem_reprovar_e_o_painel_mostra_mediana(circle, tmp_path):
    wt, base = _pr(tmp_path, FRACO)
    circle.ctx.dl.llm = None
    v = validador.revisar_pr(circle.ctx, wt, base, {"id": 7, "titulo": "adulto", "detalhe": "d"}, externo=lambda s, p: None)
    assert v["aprovado"] and v["mutacao"]["pegos"] == 0          # só aviso, até haver linha de base
    circle.store.set(mutacao.CHAVE, {**circle.store.get(mutacao.CHAVE), "8": {"pegos": 3, "total": 3, "em": time.time()},
                                     "9": {"pegos": 1, "total": 2, "em": time.time()}})
    d = mutacao.ler(circle.store.db)
    assert len(d["itens"]) == 3
    assert d["mediana_semanal"] == 0.5
    html = mutacao.card(d)
    assert "50%" in html and "roteiro #7" in html and "0 de 3" in html
