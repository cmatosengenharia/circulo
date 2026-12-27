"""Prova de achado por teste executado 2x no PR e 2x na base (ideia do pr-review-crew do claude-cookbooks, reimplementada).

O Validador só barra o PR por um achado que um teste reproduz: 'provado' barra, 'instável' vira informativo e
'retirado' sai da lista. No máximo 3 provas por PR e 2 turnos para o Verificador corrigir o teste rejeitado."""
import json
import subprocess

import pytest

from circulo import prova_achado, revisao_dupla, validador
from circulo.prova_achado import INSTAVEL, PROVADO, RETIRADO, Prova, provar, provar_achado

CERTO = "def soma(a, b):\n    return a + b\n"
QUEBRADO = "def soma(a, b):\n    return a - b\n"
TESTE_SOMA = "from app import soma\n\n\ndef test_soma():\n    assert soma(2, 2) == 4\n"
TESTE_VERDE = "def test_verde():\n    assert True\n"
INTERMITENTE = ("from pathlib import Path\n\n\ndef test_intermitente():\n    marca = Path({marca!r})\n"
                "    primeira = not marca.exists()\n    marca.touch()\n    assert not primeira\n")


def _git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def pr(tmp_path):
    """(árvore do PR, base): a base soma certo; o PR, ainda sem commit, quebrou a soma e trouxe `novo.py`."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "app.py").write_text(CERTO)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "app.py").write_text(QUEBRADO)
    (repo / "novo.py").write_text("def dobro(x):\n    return x * 3\n\n\ndef nome():\n    return 'dobro'\n")
    return repo, base


def test_regressao_que_falha_no_pr_e_passa_na_base_e_provada_com_comando_e_saida(pr):
    repo, base = pr
    r = provar_achado({"tipo": "regression", "teste": TESTE_SOMA}, repo, base)
    assert r.estado == PROVADO
    assert "pytest" in r.comando and "assert" in r.saida                       # a prova: o comando e a saída da falha no PR
    assert _git(repo, "status", "--porcelain").split() == ["M", "app.py", "??", "novo.py"]   # nada sobra na árvore do PR
    assert len(_git(repo, "worktree", "list").splitlines()) == 1


def test_teste_intermitente_e_instavel(pr, tmp_path):
    repo, base = pr
    r = provar_achado({"tipo": "regression", "teste": INTERMITENTE.format(marca=str(tmp_path / "marca"))}, repo, base)
    assert r.estado == INSTAVEL and "falha" in r.motivo and "passa" in r.motivo


@pytest.mark.parametrize("achado", [
    {"tipo": "regression", "teste": TESTE_VERDE},                                             # não falha no PR
    {"tipo": "regression", "teste": "def test_sempre_vermelho():\n    assert False\n"},       # falha também na base
    {"tipo": "regression", "teste": "from app import nao_existe\n\n\ndef test_x():\n    assert True\n"},   # erro de coleta não é falha
    {"tipo": "new_code", "teste": "from novo import dobro\n\n\ndef test_dobro():\n    assert dobro(2) == 4\n"},   # sem controle
    {"tipo": "new_code", "teste": "from novo import dobro\n\n\ndef test_dobro():\n    assert dobro(2) == 4\n",
     "controle": "from novo import sumiu\n\n\ndef test_c():\n    assert sumiu() == 1\n"},     # o controle não passa no PR
    {"tipo": "palpite", "teste": TESTE_SOMA},
    {"tipo": "regression", "teste": ""},
])
def test_teste_que_nao_reproduz_o_achado_e_retirado(pr, achado):
    repo, base = pr
    assert provar_achado(achado, repo, base).estado == RETIRADO


def test_codigo_novo_e_provado_com_controle_que_passa_no_pr(pr):
    repo, base = pr
    achado = {"tipo": "new_code", "teste": "from novo import dobro\n\n\ndef test_dobro():\n    assert dobro(2) == 4\n",
              "controle": "from novo import nome\n\n\ndef test_nome():\n    assert nome() == 'dobro'\n"}
    assert provar_achado(achado, repo, base).estado == PROVADO


def _veredito(problemas, provas):
    return json.dumps({"aprovado": False, "problemas": problemas, "risco": "medio", "provas": provas})


def test_so_o_provado_barra_e_o_instavel_vira_informativo(pr, tmp_path):
    repo, base = pr
    problemas = ["soma() passou a subtrair", "soma() falha às vezes", "mudança fora do escopo"]
    texto = _veredito(problemas, [{"achado": 0, "tipo": "regression", "teste": TESTE_SOMA},
                                  {"achado": 1, "tipo": "regression", "teste": INTERMITENTE.format(marca=str(tmp_path / "m"))}])
    r = provar(problemas, texto, repo, base, corrigir=lambda prompt: "")
    assert r["barram"] == ["soma() passou a subtrair"]                                # só o provado barra
    assert len(r["informativos"]) == 2 and r["informativos"][0].startswith("soma() falha às vezes (instável")
    assert r["informativos"][1].startswith("mudança fora do escopo (sem prova")       # achado sem teste não barra
    assert [p["estado"] for p in r["provas"]] == [PROVADO, INSTAVEL] and all(p["comando"] for p in r["provas"])


def test_no_maximo_3_provas_por_pr(monkeypatch, tmp_path):
    rodadas = []
    monkeypatch.setattr(prova_achado, "provar_achado", lambda a, repo, base: rodadas.append(a) or Prova(PROVADO, "", "c", "s"))
    problemas = [f"achado {i}" for i in range(5)]
    texto = _veredito(problemas, [{"achado": i, "tipo": "regression", "teste": TESTE_SOMA} for i in range(5)])
    r = provar(problemas, texto, tmp_path, "HEAD", corrigir=lambda prompt: "")
    assert len(rodadas) == prova_achado.MAX_PROVAS == 3
    assert r["barram"] == problemas[:3]                                               # além do limite não há prova: não barra
    assert [i.split(" (")[0] for i in r["informativos"]] == problemas[3:]


def test_verificador_tem_2_turnos_para_corrigir_o_teste_rejeitado(monkeypatch, tmp_path):
    monkeypatch.setattr(prova_achado, "provar_achado", lambda a, repo, base: Prova(
        PROVADO if a["teste"] == "bom" else RETIRADO, "erro nas 2 rodadas", "c", "ImportError: x"))
    problemas = ["achado a", "achado b"]
    texto = _veredito(problemas, [{"achado": 0, "tipo": "regression", "teste": "ruim"}, {"achado": 1, "tipo": "regression", "teste": "ruim"}])
    pedidos = []

    def corrigir(prompt):
        pedidos.append(prompt)
        return json.dumps({"provas": [{"achado": 0, "tipo": "regression", "teste": "ruim" if len(pedidos) < 2 else "bom"},
                                      {"achado": 1, "tipo": "regression", "teste": "ruim"}]})
    r = provar(problemas, texto, tmp_path, "HEAD", corrigir)
    assert len(pedidos) == prova_achado.MAX_CORRECOES == 2
    assert "achado a" in pedidos[0] and "ImportError: x" in pedidos[0]                # o Verificador vê o achado e a saída
    assert r["barram"] == ["achado a"] and [p["estado"] for p in r["provas"]] == [PROVADO, RETIRADO]


def test_revisar_pr_barra_pelo_achado_provado_e_grava_a_prova_no_console(circle, pr):
    repo, base = pr
    texto = _veredito(["soma() passou a subtrair"], [{"achado": 0, "tipo": "regression", "teste": TESTE_SOMA}])
    v = validador.revisar_pr(circle.ctx, repo, base, {"id": 7, "titulo": "x"}, chamar=lambda s, p: texto, externo=lambda s, p: None)
    assert not v["aprovado"] and v["problemas"] == ["soma() passou a subtrair"]
    r = circle.store.one("SELECT ok, sujeito, motivo FROM verificacoes WHERE ponto=? ORDER BY id DESC", (validador.PONTO_PROVA,))
    assert r["ok"] == 1 and r["sujeito"] == "roteiro #7"
    assert "soma() passou a subtrair" in r["motivo"] and "pytest" in r["motivo"] and "assert" in r["motivo"]


def test_revisar_pr_nao_barra_por_achado_instavel_retirado_ou_sem_teste(circle, pr, tmp_path):
    repo, base = pr
    texto = _veredito(["soma() falha às vezes", "soma() quebrou", "mudança fora do escopo"],
                      [{"achado": 0, "tipo": "regression", "teste": INTERMITENTE.format(marca=str(tmp_path / "m"))},
                       {"achado": 1, "tipo": "regression", "teste": TESTE_VERDE}])
    chamadas = []

    def chamar(system, prompt):
        chamadas.append(system)
        return texto
    v = validador.revisar_pr(circle.ctx, repo, base, {"id": 8, "titulo": "x"}, chamar=chamar, externo=lambda s, p: None)
    assert v["aprovado"] and v["problemas"] == []
    assert len(v["acabamento"]) == 2 and "instável" in v["acabamento"][0] and "sem prova" in v["acabamento"][1]   # informativo: vai ao relatório
    assert chamadas == [validador.SYSTEM, prova_achado.SYSTEM, prova_achado.SYSTEM,   # a revisão e os 2 turnos de correção
                        *[revisao_dupla.CONFIRMADOR] * 2]                             # e a confirmação de cada informativo
    estados = [r["motivo"].split(":")[0] for r in circle.store.q("SELECT motivo FROM verificacoes WHERE ponto=? ORDER BY id",
                                                                 (validador.PONTO_PROVA,))]
    assert estados == [INSTAVEL, RETIRADO]


def test_prova_que_nao_roda_nao_barra(circle, pr):
    repo, _ = pr
    texto = _veredito(["soma() passou a subtrair"], [{"achado": 0, "tipo": "regression", "teste": TESTE_SOMA}])
    v = validador.revisar_pr(circle.ctx, repo, "base-que-nao-existe", {"id": 9, "titulo": "x"}, chamar=lambda s, p: texto, externo=lambda s, p: None)
    assert v["aprovado"] and "sem prova" in v["acabamento"][0]
