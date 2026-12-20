"""Auditoria de afirmações (circulo/afirmacoes.py): o que a mensagem final do Developer diz ter mudado é conferido
no diff antes de o PR abrir. Sem evidência, 1 turno barato na mesma sessão; se persistir, o PR não abre."""
from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import developer
from circulo.afirmacoes import SEM_EVIDENCIA, auditar_afirmacoes

DIFF = '''diff --git a/circulo/app.py b/circulo/app.py
--- a/circulo/app.py
+++ b/circulo/app.py
@@ -1,4 +1,3 @@
-def antiga(a):
-    return a
+def soma(a, b):
+    return a + b
diff --git a/tests/test_app.py b/tests/test_app.py
new file mode 100644
--- /dev/null
+++ b/tests/test_app.py
@@ -0,0 +1,2 @@
+def test_soma_dois_numeros():
+    assert soma(2, 2) == 4
'''
FECHO = "\nNão verificado / pulado: nada: a suíte cobre o caminho novo"


def _sem_evidencia(corpo):
    return [a["alvo"] for a in auditar_afirmacoes(corpo, DIFF) if not a["confirmada"]]


def test_arquivo_afirmado_que_nao_esta_no_diff_e_reprovado():
    corpo = "- Alterado `circulo/app.py`\n- Criado `circulo/painel.py` com o cartão novo" + FECHO
    assert _sem_evidencia(corpo) == ["circulo/painel.py"]
    assert [a["alvo"] for a in auditar_afirmacoes(corpo, DIFF) if a["confirmada"]] == ["circulo/app.py"]


def test_teste_afirmado_que_esta_no_diff_e_aprovado():
    corpo = "- Teste `test_soma_dois_numeros` adicionado em `tests/test_app.py`\n- Mudou app.py" + FECHO
    afirmacoes = auditar_afirmacoes(corpo, DIFF)
    assert [a["alvo"] for a in afirmacoes] == ["test_soma_dois_numeros", "tests/test_app.py", "app.py"]
    assert all(a["confirmada"] for a in afirmacoes)
    assert _sem_evidencia("Adicionei o teste `tests/test_app.py::test_que_nao_existe`") == ["tests/test_app.py::test_que_nao_existe"]


def test_corpo_sem_afirmacao_verificavel_passa_sem_erro(tmp_path):
    assert auditar_afirmacoes("Correção automática (roteiro #7).\n\nRodei `python -m pytest -q`: 12 passed." + FECHO, DIFF) == []
    assert auditar_afirmacoes(f"Criei {tmp_path}/roda.py e ~/roda.py para rodar a suíte.", DIFF) == []
    assert auditar_afirmacoes("", "") == []


def test_funcao_removida_e_procurada_nas_linhas_de_menos():
    assert _sem_evidencia("Removida a função `antiga` de `circulo/app.py`") == []
    assert _sem_evidencia("Removida a função `soma`") == ["soma"]
    assert _sem_evidencia("Adicionada a função `soma`; removido o teste `test_soma_dois_numeros`") == []


def test_o_que_o_pr_admite_nao_ter_feito_nao_e_afirmacao():
    corpo = ("Não alterei `circulo/self_dev.py`.\nNão verificado / pulado: o `circulo/painel.py` não foi alterado; "
             "risco: o cartão novo `test_cartao` fica sem tela.")
    assert auditar_afirmacoes(corpo, DIFF) == []


def test_afirmacao_sem_evidencia_ganha_um_turno_de_correcao_com_os_alvos():
    pedidos = []

    def pedir(prompt):
        pedidos.append(prompt)
        return "Alterado `circulo/app.py`." + FECHO

    ok, texto, corrigida = developer.corrigir_fecho("Criado `circulo/painel.py`." + FECHO, pedir, DIFF)
    assert len(pedidos) == 1 and SEM_EVIDENCIA in pedidos[0] and "circulo/painel.py" in pedidos[0]
    assert ok and corrigida.startswith("Alterado `circulo/app.py`.")

    ok, motivo, _ = developer.corrigir_fecho("Criado `circulo/painel.py`." + FECHO, lambda p: "Criado `circulo/painel.py`." + FECHO, DIFF)
    assert not ok and motivo.startswith(SEM_EVIDENCIA) and "circulo/painel.py" in motivo


class AfirmaDemaisAgent(ZipAgent):
    """Código certo de primeira, mas a mensagem final afirma um arquivo que o diff não tem até `corrige_na`."""

    def __init__(self, corrige_na=2):
        super().__init__(conserta_na=1)
        self.corrige_na = corrige_na

    def run(self, task, workdir):
        out = super().run(task, workdir)
        arquivo = "painel.py" if len(self.tasks) < self.corrige_na else "app.py"
        out["resposta"] = f"- Alterado `{arquivo}`{FECHO}"
        return out


def test_pr_abre_depois_que_o_developer_corrige_a_afirmacao_na_mesma_sessao(circle, repo, tmp_path):  # noqa: F811
    erro_recorrente(circle)
    agent = AfirmaDemaisAgent(corrige_na=2)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once()
    assert r.status == "proposto" and gh.prs, r.detalhe
    assert len(agent.tasks) == 2 and SEM_EVIDENCIA in agent.tasks[1] and "painel.py" in agent.tasks[1]


def test_pr_nao_abre_com_afirmacao_sem_evidencia(circle, repo, tmp_path):  # noqa: F811
    erro_recorrente(circle)
    dev, gh = dev_de(circle, repo, tmp_path, AfirmaDemaisAgent(corrige_na=99))
    r = dev.run_once()
    assert r.status != "proposto" and not gh.prs
    assert SEM_EVIDENCIA in r.detalhe and "painel.py" in r.detalhe
