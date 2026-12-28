"""Lição #66 (developer:abrir_pr: reprodução primeiro, os testes novos já passam no código antigo): o teste que cita a
lição é o que garante que o erro não volta, então é ele que precisa falhar no código antigo (fail-to-pass)."""
import subprocess
import sys
from pathlib import Path

import pytest

from circulo.prevencao import checagem_de
from circulo.reproducao import reproduz

BUG = "def soma(a, b):\n    return a - b\n"
CORRECAO = "def soma(a, b):\n    return a + b\n"
REPRODUZ = "def test_soma():\n    assert soma(2, 2) == 4\n"


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    (r / "tests").mkdir(parents=True)
    (r / "app.py").write_text(BUG)
    for args in (["init", "-q", "-b", "main"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base"]):
        subprocess.run(["git", *args], cwd=r, check=True, capture_output=True)
    (r / "app.py").write_text(CORRECAO)
    return r


def test_licao_66_teste_que_cita_a_licao_e_ja_passa_no_codigo_antigo_e_rejeitado(repo):
    """Lição #66: o teste novo que cita a lição #9 já passa no código antigo; outro teste falhando lá não o salva."""
    (repo / "tests" / "test_app.py").write_text(
        "from app import soma\n\n\ndef test_licao_9_soma_existe():\n    assert callable(soma)\n\n\n" + REPRODUZ)
    ok, det, novos = reproduz(repo, "HEAD", None)
    assert novos == ["tests/test_app.py::test_licao_9_soma_existe", "tests/test_app.py::test_soma"]
    assert not ok and "lição #9" in det and "test_licao_9_soma_existe" in det, det


def test_licao_66_teste_que_falha_no_base_e_passa_com_a_correcao_e_aceito(repo):
    """Lição #66: o teste que cita a lição #9 na docstring falha por asserção no código antigo e passa com a correção."""
    (repo / "tests" / "test_app.py").write_text(
        "from app import soma\n\n\n" + REPRODUZ.replace(":\n", ':\n    """lição #9"""\n', 1))
    ok, det, _ = reproduz(repo, "HEAD", None)
    assert ok and "reproduzido: 1 de 1" in det, det
    com_a_correcao = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
                                    cwd=repo, capture_output=True, text=True)
    assert com_a_correcao.returncode == 0, com_a_correcao.stdout


def test_licao_66_com_este_arquivo_na_main_a_prevencao_aponta_para_o_portao(circle, repo):
    """Lição #66 (sem_prevencao, reincidiu 3x): com este arquivo na main, a checagem da lição deixa de ser o texto do
    erro e passa a ser este teste do portão; é ela que a tira de sem_prevencao e contra a qual a reincidência é medida."""
    (repo / "tests" / "test_licao_66_regressao.py").write_text(Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")
    for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "regressao"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
    s = circle.store
    s.x("INSERT INTO licoes(id,assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,"
        "primeira_tick,ultima_tick,created_at,updated_at,camada) VALUES(66,'developer:abrir_pr:reproducao_primeiro',"
        "'developer:abrir_pr','trabalho','os testes novos já passam no código antigo','','sem_prevencao',7,3,0,0,0,0,'arquitetura')")
    assert checagem_de(s, dict(s.one("SELECT * FROM licoes WHERE id=66")), repo) == "teste tests/test_licao_66_regressao.py"
