"""'Congelar código repetido em script' (awesome-claude-skills, skill-creator Step 2): o bloco que o Developer
reescreve em 2 ou mais PRs mergeados vira um item 'extrair para scripts/' com os PRs que o repetem."""
from circulo.scripts_repetidos import abrir_itens, candidatos

_BLOCO = """\
+    env = dict(os.environ)
+    env["PYTHONPATH"] = alvo  # roda com o pytest de /tmp
+    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
+    return r.returncode
"""

_BLOCO_REFORMATADO = """\
+env = dict( os.environ )
+    env["PYTHONPATH"]=alvo
+
+    r = subprocess.run(cmd, env=env, capture_output=True, text=True)   # outro comentário
+    return r.returncode
"""

_OUTRO = """\
+    total = sum(v for v in valores if v > 0)
+    media = total / max(1, len(valores))
+    return round(media, 2)
"""


def _diff(arquivo, corpo):
    return f"diff --git a/{arquivo} b/{arquivo}\n--- a/{arquivo}\n+++ b/{arquivo}\n@@ -1,2 +1,6 @@\n def f():\n{corpo}"


def test_mesmo_bloco_em_dois_de_tres_prs_da_exatamente_um_candidato():
    diffs = {"PR #10": _diff("circulo/a.py", _BLOCO), "PR #11": _diff("circulo/b.py", _OUTRO),
             "PR #12": _diff("circulo/c.py", _BLOCO_REFORMATADO)}
    achados = candidatos(diffs)
    assert len(achados) == 1
    assert achados[0]["prs"] == ["PR #10", "PR #12"]


def test_blocos_diferentes_nao_dao_candidato():
    diffs = {"PR #10": _diff("circulo/a.py", _BLOCO), "PR #11": _diff("circulo/b.py", _OUTRO),
             "PR #12": _diff("circulo/c.py", "+    x = 1\n+    y = 2\n+    return x + y\n")}
    assert candidatos(diffs) == []


def test_repetido_no_mesmo_pr_nao_conta():
    assert candidatos({"PR #10": _diff("circulo/a.py", _BLOCO) + _diff("circulo/b.py", _BLOCO)}) == []


def test_candidato_vira_um_item_extrair_para_scripts_so_uma_vez(circle):
    diffs = {"PR #10": _diff("circulo/a.py", _BLOCO), "PR #12": _diff("circulo/c.py", _BLOCO_REFORMATADO)}
    assert len(abrir_itens(circle.store, diffs)) == 1
    assert abrir_itens(circle.store, diffs) == []
    item = circle.store.one("SELECT titulo, detalhe FROM roadmap WHERE titulo LIKE 'Extrair para scripts/%'")
    assert "PR #10" in item["detalhe"] and "PR #12" in item["detalhe"]
