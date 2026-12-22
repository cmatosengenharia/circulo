"""Lição #121: o Developer propôs um `em_dia_com_a_main` que dava `push --force-with-lease` a cada volta, sem conferir
se a branch remota ainda era a esperada; Validador e Jev reprovaram na revisão dupla, 6 vezes. Push forçado reescreve o
que já está no remoto: o loop só empurra commit novo por cima. O jardineiro conta o padrão e o CI segura o teto em zero."""
from pathlib import Path

from circulo.jardineiro import medir

from test_arquitetura import TETO_JARDIM

PACOTE = Path(__file__).resolve().parents[1] / "circulo"


def test_licao_121_push_forcado_e_contado_em_qualquer_forma(tmp_path):
    (tmp_path / "a.py").write_text(
        '"""menciona push --force-with-lease só no texto"""\n'
        "def lease(wt, branch):\n    _git(['push', '--force-with-lease', 'origin', branch], wt)\n"
        "def forca(wt, branch):\n    _git(wt, 'push', '-q', '--force', 'origin', branch)\n"
        "def curto(wt, branch):\n    _git(('push', '-f', 'origin', branch), wt)\n"
        "def refspec(wt, branch):\n    _git(['push', 'origin', f'+HEAD:{branch}'], wt)\n"
        "def normal(wt, branch):\n    _git(['push', '-u', 'origin', branch], wt)\n"
        "def outro(wt):\n    _git(['fetch', '--force', 'origin'], wt)\n")
    m = medir(tmp_path)
    assert m["total"]["push_forcado"] == 4 and m["arquivos"]["a.py"]["push_forcado"] == 4


def test_licao_121_o_pacote_nao_tem_push_forcado_e_o_teto_e_zero():
    assert TETO_JARDIM["push_forcado"] == 0
    onde = {a: d["push_forcado"] for a, d in medir(PACOTE)["arquivos"].items() if d["push_forcado"]}
    assert not onde, f"lição #121: push forçado reescreve a branch remota; empurre commit novo por cima: {onde}"
