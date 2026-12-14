"""Isolamento por processo das suítes de skill (técnica do `tests/run_all.py --isolated` de
K-Dense-AI/scientific-agent-skills, reimplementada a partir da descrição): duas skills com `scripts/_common.py`
diferentes colidem no mesmo interpretador; `skills.rodar_suites_isoladas` roda cada suíte num processo próprio."""

import subprocess
import sys
from pathlib import Path

from circulo import skills

RAIZ = Path(__file__).resolve().parent.parent

TESTE = """import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from _common import VALOR


def test_valor_da_propria_skill():
    assert VALOR == {valor!r}
"""


def _skills_que_colidem(raiz):
    for nome in ("alfa", "beta"):
        (raiz / nome / "scripts").mkdir(parents=True)
        (raiz / nome / "tests").mkdir()
        (raiz / nome / "scripts" / "_common.py").write_text(f"VALOR = {nome!r}\n", encoding="utf-8")
        (raiz / nome / "tests" / f"test_{nome}.py").write_text(TESTE.format(valor=nome), encoding="utf-8")
    return raiz


def test_suites_com_common_diferente_colidem_no_mesmo_processo(tmp_path):
    raiz = _skills_que_colidem(tmp_path)
    junto = subprocess.run([sys.executable, "-I", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            str(raiz / "alfa" / "tests"), str(raiz / "beta" / "tests")],
                           cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert junto.returncode == 1, junto.stdout
    assert "1 failed, 1 passed" in junto.stdout


def test_suites_com_common_diferente_passam_isoladas(tmp_path, capsys):
    assert skills.rodar_suites_isoladas(_skills_que_colidem(tmp_path)) == {"alfa": 0, "beta": 0}
    assert "falhou" not in capsys.readouterr().out


def test_suite_que_falha_e_listada_no_console(tmp_path, capsys):
    raiz = _skills_que_colidem(tmp_path)
    (raiz / "beta" / "scripts" / "_common.py").write_text("VALOR = 'outro'\n", encoding="utf-8")
    codigos = skills.rodar_suites_isoladas(raiz)
    assert codigos["alfa"] == 0 and codigos["beta"] == 1
    saida = capsys.readouterr().out
    assert "beta" in saida and "alfa" not in saida


def test_suites_das_skills_reais_passam_isoladas():
    falhas = {n: c for n, c in skills.rodar_suites_isoladas(RAIZ / skills.PASTA).items() if c}
    assert falhas == {}, f"suítes de skill falhando: {falhas}"
