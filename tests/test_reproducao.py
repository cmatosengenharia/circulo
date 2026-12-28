"""Reprodução primeiro: o teste novo precisa falhar no código antigo e passar no novo."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from circulo.reproducao import main, reproduz
from circulo.reproducao import testes_novos as novos_de


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    (r / "tests").mkdir(parents=True)
    git(r, "init", "-q", "-b", "main")
    (r / "app.py").write_text("def soma(a, b):\n    return a - b\n\ndef dobro(x):\n    return 2 * x\n")
    (r / "tests" / "test_app.py").write_text("from app import dobro\n\ndef test_dobro():\n    assert dobro(2) == 4\n")
    git(r, "add", "-A")
    git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    return r


def _commit(r, msg):
    git(r, "add", "-A")
    git(r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg)


def test_teste_que_reproduz_o_erro_passa_no_portao(repo):
    git(repo, "checkout", "-q", "-b", "fix")
    (repo / "app.py").write_text("def soma(a, b):\n    return a + b\n\ndef dobro(x):\n    return 2 * x\n")
    (repo / "tests" / "test_app.py").write_text((repo / "tests" / "test_app.py").read_text()
                                                + "\nfrom app import soma\n\ndef test_soma():\n    assert soma(2, 2) == 4\n")
    _commit(repo, "fix")
    assert novos_de(repo, "main", "HEAD") == ["tests/test_app.py::test_soma"]   # o teste antigo não conta
    ok, det, _ = reproduz(repo, "main", "HEAD")
    assert ok and "reproduzido" in det
    assert main(["--repo", str(repo), "--base", "main"]) == 0


def test_teste_que_ja_passa_no_codigo_antigo_e_barrado(repo):
    git(repo, "checkout", "-q", "-b", "falso")
    (repo / "app.py").write_text("def soma(a, b):\n    return a + b\n\ndef dobro(x):\n    return 2 * x\n")
    (repo / "tests" / "test_extra.py").write_text("from app import dobro\n\ndef test_dobro_zero():\n    assert dobro(0) == 0\n")
    _commit(repo, "teste que não prova nada")
    ok, det, novos = reproduz(repo, "main", "HEAD")
    assert not ok and "já passam no código antigo" in det and novos == ["tests/test_extra.py::test_dobro_zero"]
    assert main(["--repo", str(repo), "--base", "main"]) == 1


def test_arvore_de_trabalho_sem_commit_e_codigo_que_ainda_nao_existe(repo):
    (repo / "novo.py").write_text("def triplo(x):\n    return 3 * x\n")
    (repo / "tests" / "test_novo.py").write_text("from novo import triplo\n\ndef test_triplo():\n    assert triplo(2) == 6\n")
    ok, det, novos = reproduz(repo, "HEAD", None)          # como o Developer antes do commit
    assert ok and novos == ["tests/test_novo.py::test_triplo"]   # no código antigo nem importa: reproduz


@pytest.mark.parametrize("quebra", ["import dependencia_que_nao_existe\n", "QUEBRA = 1 / 0\n"],
                         ids=["import_fora_do_repo", "erro_na_coleta"])
def test_licao_65_66_erro_de_coleta_no_codigo_antigo_e_inconclusivo(repo, quebra):
    """Lições #65 e #66 (developer:reparo / developer:abrir_pr: testes novos não provam a mudança): só "falhar" no
    código antigo não basta. Erro de coleta ou import de algo fora do repositório (error2pass, SWE-Factory) falha igual
    com ou sem a correção; o portão exige que algum teste novo falhe no corpo (asserção) ou pelo código que a mudança cria."""
    (repo / "tests" / "test_quebra.py").write_text(quebra + "from app import dobro\n\ndef test_dobro_um():\n    assert dobro(1) == 2\n")
    ok, det, novos = reproduz(repo, "HEAD", None)
    assert novos == ["tests/test_quebra.py::test_dobro_um"]
    assert not ok and "inconclusivo" in det


def test_licao_65_66_teste_parametrizado_que_falha_por_assercao_reproduz(repo):
    """O resumo do pytest traz `node[id]`; o portão das lições #65/#66 precisa casar com o node id sem o parâmetro."""
    (repo / "tests" / "test_soma.py").write_text(
        "import pytest\nfrom app import soma\n\n@pytest.mark.parametrize('a', [1, 2])\n"
        "def test_soma(a):\n    assert soma(a, a) == 2 * a\n")
    ok, det, novos = reproduz(repo, "HEAD", None)
    assert ok and "reproduzido: 1 de 1" in det and novos == ["tests/test_soma.py::test_soma"]


def test_licao_2_teste_que_exige_o_erro_antigo_e_barrado_no_portao(repo):
    """Lição #2 (corpo:validacao_falhou): o teste do PR #4 exigia que `Corpo(...).run()` ainda levantasse o erro do
    incidente e depois que o mesmo `Corpo(...)` funcionasse pelo caminho livre. Quando outra correção tornou a troca
    direta segura, o erro sumiu, o teste ficou vermelho na main e o corpo reprovou o código novo. Exigir o erro antigo
    é trabalho do portão (teste novo roda no código antigo), não do teste: o portão barra o teste que faz isso."""
    git(repo, "checkout", "-q", "-b", "fix")
    (repo / "app.py").write_text((repo / "app.py").read_text()
                                 + "\ndef seguro(f):\n    try:\n        return f()\n    except TypeError:\n        return 0\n")
    (repo / "tests" / "test_seguro.py").write_text(
        "import pytest\nfrom app import dobro, seguro\n\n"
        "def test_seguro():\n    with pytest.raises(TypeError):\n        dobro(None) + 1\n"
        "    assert seguro(lambda: dobro(None) + 1) == 0\n"
        "\ndef test_validacao_com_outra_entrada_pode():\n    with pytest.raises(TypeError):\n        dobro(None) + 1\n"
        "    assert dobro(2) + 1 == 5 and seguro(lambda: 1) == 1\n")
    _commit(repo, "teste que exige o erro antigo")
    ok, det, novos = reproduz(repo, "main", "HEAD")
    assert not ok and "lição #2" in det and "test_seguro.py::test_seguro" in det
    assert "test_validacao_com_outra_entrada_pode" not in det
    assert main(["--repo", str(repo), "--base", "main"]) == 1


def test_licao_2_teste_que_prova_paralelismo_pelo_relogio_e_barrado_no_portao(repo):
    """Lição #2 (antes #62/#67): `time.time() - t0 < 0.55` provava que 3 estudos rodavam juntos e falhava sob carga no CI."""
    (repo / "tests" / "test_par.py").write_text(
        "import time\nfrom app import dobro\n\n"
        "def test_dobra_em_paralelo():\n    t0 = time.time()\n    assert dobro(1) == 2 and time.time() - t0 < 0.5\n")
    ok, det, novos = reproduz(repo, "HEAD", None)
    assert not ok and "lição #2" in det and "Barrier" in det and novos == ["tests/test_par.py::test_dobra_em_paralelo"]


def test_licao_123_teste_que_mede_duracao_pelo_relogio_de_parede_e_barrado_no_portao(repo):
    """Lição #123: a máquina dormiu no meio do teste e `time.time() - t0 < 20` falhou com o código certo."""
    (repo / "tests" / "test_prazo.py").write_text(
        "import time\nfrom app import dobro\n\n"
        "def test_dobra_no_prazo():\n    t0 = time.time()\n    assert dobro(1) == 2 and time.time() - t0 < 20\n")
    ok, det, novos = reproduz(repo, "HEAD", None)
    assert not ok and "lição #123" in det and "time.monotonic()" in det and novos == ["tests/test_prazo.py::test_dobra_no_prazo"]


def test_sem_teste_novo_nao_trava(repo):
    (repo / "app.py").write_text("def soma(a, b):\n    return a + b\n\ndef dobro(x):\n    return 2 * x\n")
    ok, det, novos = reproduz(repo, "HEAD", None)
    assert ok and novos == []


def test_developer_nao_abre_pr_com_teste_que_nao_reproduz(circle, tmp_path):
    """Integração com o portão do Developer: o agente "corrige", mas o teste dele já passava antes."""
    from pathlib import Path

    from circulo.self_dev import SelfDeveloper
    from test_self_dev import TEST_CMD, FakeGH, erro_recorrente

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    r = tmp_path / "dev"
    (r / "tests").mkdir(parents=True)
    git(r, "init", "-q", "-b", "main")
    (r / "app.py").write_text("def soma(a, b):\n    return a - b\n")
    _commit(r, "inicial")
    git(r, "remote", "add", "origin", str(origin))
    git(r, "push", "-q", "origin", "main")

    class AgenteSemReproducao:
        def run(self, task, workdir):
            (Path(workdir) / "app.py").write_text("def soma(a, b):\n    return a + b\n")
            (Path(workdir) / "tests").mkdir(exist_ok=True)
            (Path(workdir) / "tests" / "test_app.py").write_text("import app\n\ndef test_existe():\n    assert app.soma\n")
            return {"ok": True, "tokens": 1, "log": "ok"}
    erro_recorrente(circle)
    gh = FakeGH()
    res = SelfDeveloper(circle.ctx, r, AgenteSemReproducao(), gh, test_cmd=TEST_CMD).run_once()
    assert res.status == "testes_falharam" and "reprodução primeiro" in res.detalhe and not gh.prs


_FINDER_EDITAVEL = '''import sys
from importlib.machinery import PathFinder

MAPPING = {"pkg": %r}


class _EditableFinder:  # como o __editable___*_finder.py que o setuptools instala no `pip install -e`
    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        parent, _, _ = fullname.rpartition(".")
        if parent in MAPPING:
            return PathFinder.find_spec(fullname, path=[MAPPING[parent]])


def install():
    sys.meta_path.append(_EditableFinder)
'''


def test_instalacao_editavel_do_checkout_novo_nao_vaza_modulo_novo_para_o_codigo_antigo(tmp_path):
    """No CI, o `pip install -e .` resolvia `pkg.modulo_novo` pelo checkout do PR mesmo com o código antigo no
    PYTHONPATH: o teste novo passava no código antigo e o portão reprovava um PR que reproduzia (PR #39)."""
    r = tmp_path / "r"
    (r / "pkg").mkdir(parents=True)
    git(r, "init", "-q", "-b", "main")
    (r / "pkg" / "__init__.py").write_text("")
    _commit(r, "base")
    (r / "pkg" / "novo.py").write_text("def um():\n    return 1\n")
    (r / "tests").mkdir()
    (r / "tests" / "test_novo.py").write_text("from pkg.novo import um\n\ndef test_um():\n    assert um() == 1\n")
    _commit(r, "módulo novo")

    env = {**os.environ, "PYTHONUSERBASE": str(tmp_path / "userbase")}
    ativo, usersite = subprocess.run(
        [sys.executable, "-c", "import site; print(site.ENABLE_USER_SITE); print(site.getusersitepackages())"],
        env=env, capture_output=True, text=True, check=True).stdout.split("\n")[:2]
    if ativo != "True":
        pytest.skip("interpretador sem site de usuário (venv): não dá para simular a instalação editável")
    usersite = Path(usersite)
    usersite.mkdir(parents=True)
    (usersite / "__editable___pkg_finder.py").write_text(_FINDER_EDITAVEL % str(r / "pkg"))
    (usersite / "__editable__.pkg.pth").write_text("import __editable___pkg_finder; __editable___pkg_finder.install()\n")

    ok, det, novos = reproduz(r, "HEAD~1", "HEAD", env=env)
    assert novos == ["tests/test_novo.py::test_um"]
    assert ok and "reproduzido" in det


def test_liberar_worktree_espera_a_trava_do_repositorio(repo):
    """CI do PR #390: o `worktree prune` de um Developer, fora da trava, apagou no meio o `worktree add` do outro
    (fatal: could not open '.git/worktrees/-circulo-wt-28/gitdir'): liberar_worktree espera a mesma trava do add."""
    import threading

    from circulo.reproducao import liberar_worktree
    from circulo.self_dev import _REPO_LOCK

    git(repo, "worktree", "add", "-q", "-b", "outra", str(repo.parent / ".circulo-wt-1"))
    fim = threading.Event()
    with _REPO_LOCK:
        t = threading.Thread(target=lambda: (liberar_worktree(repo, repo.parent / ".circulo-wt-1"), fim.set()))
        t.start()
        assert not fim.wait(1.0)                       # com a trava tomada por um `worktree add`, não mexe no repositório
    t.join(30)
    assert fim.is_set() and not (repo.parent / ".circulo-wt-1").exists()
