import json
import subprocess
from pathlib import Path

import pytest

from circulo import mapa, painel
from circulo.developer import GitHubComConvencoes
from circulo.state import Store


def _repo(tmp_path: Path) -> Path:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "base.py").write_text("def soma(a, b):\n    return a + b\n")
    (pkg / "meio.py").write_text("from .base import soma\n\n\ndef dobro(x):\n    return soma(x, x)\n")
    (pkg / "topo.py").write_text("from pkg import meio\n\n\ndef quatro(x):\n    return meio.dobro(meio.dobro(x))\n")
    (pkg / "irma.py").write_text("import pkg.base\n\n\ndef um():\n    return pkg.base.soma(0, 1)\n")
    (pkg / "solta.py").write_text("import json\n\n\ndef nada():\n    return json.dumps({})\n")
    return tmp_path


def test_extrair_le_imports_definicoes_e_chamadas(tmp_path):
    raiz = _repo(tmp_path)
    e = mapa.extrair(raiz / "pkg" / "meio.py", raiz)
    assert e["arquivo"] == "pkg/meio.py"
    assert e["imports"] == ["pkg.base.soma"]
    assert e["defs"] == ["dobro"]
    assert "soma" in e["chamadas"]


def test_subgrafo_de_um_salto_traz_exatamente_os_vizinhos_diretos(tmp_path):
    raiz = _repo(tmp_path)
    grafo = mapa.montar([mapa.extrair(p, raiz) for p in sorted((raiz / "pkg").glob("*.py"))])
    assert {"origem": "pkg/meio.py", "destinos": ["pkg/base.py"], "relacao": "importa",
            "confianca": mapa.EXTRAIDO} in grafo["pkg/meio.py"]
    assert {"origem": "pkg/meio.py", "destinos": ["pkg/base.py"], "relacao": "chama", "confianca": mapa.EXTRAIDO,
            "nome": "soma"} in grafo["pkg/meio.py"]

    sub = mapa.subgrafo(grafo, ["pkg/base.py"])
    assert set(sub) == {"pkg/base.py", "pkg/meio.py", "pkg/irma.py"}       # topo e solta ficam de fora
    assert set(mapa.subgrafo(grafo, ["pkg/meio.py"])) == {"pkg/meio.py", "pkg/base.py", "pkg/topo.py"}
    assert set(mapa.subgrafo(grafo, ["pkg/base.py"], saltos=2)) == {"pkg/base.py", "pkg/meio.py", "pkg/irma.py", "pkg/topo.py"}


def test_para_tarefa_injeta_o_subgrafo_e_grava_a_razao_de_tokens(tmp_path):
    raiz = _repo(tmp_path)
    s = Store(":memory:")
    texto = mapa.para_tarefa(s, raiz, "mudar pkg/meio.py para triplicar", pacote="pkg")
    assert "pkg/meio.py" in texto and "pkg/topo.py" in texto and "pkg/solta.py" not in texto
    medida = s.get("mapa_tokens")
    assert medida["subgrafo"] > 0 and medida["arquivos"] > 0
    assert medida["razao"] == round(medida["subgrafo"] / medida["arquivos"], 3)
    assert mapa.para_tarefa(s, raiz, "sem arquivo-alvo", pacote="pkg") == ""


def test_arquivo_quebrado_no_pacote_nao_derruba_o_prompt(tmp_path):
    raiz = _repo(tmp_path)
    (raiz / "pkg" / "sintaxe.py").write_text("from .meio import dobro\ndef (:\n")
    (raiz / "pkg" / "latin.py").write_bytes("from .meio import dobro\n# ação\n".encode("latin-1"))
    s = Store(":memory:")
    texto = mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")
    assert "pkg/topo.py" in texto and s.get("mapa_tokens")["arquivos"] > 0
    assert mapa.extrair(raiz / "pkg" / "sintaxe.py", raiz)["imports"] == []


def test_no_proprio_repositorio_o_subgrafo_custa_menos_da_metade_dos_arquivos(circle):
    raiz = Path(__file__).resolve().parents[1]
    s = circle.store
    assert mapa.para_tarefa(s, raiz, "mexer em circulo/reparo.py")
    assert s.get("mapa_tokens")["razao"] < 0.5
    assert painel.estado(s)["mapa_tokens"] == s.get("mapa_tokens")
    assert "MT.razao" in (raiz / "circulo" / "painel.html").read_text(encoding="utf-8")


def _ambiguo(tmp_path: Path) -> list[dict]:
    raiz = _repo(tmp_path)
    (raiz / "pkg" / "outra.py").write_text("def soma(a, b):\n    return b + a\n")
    (raiz / "pkg" / "usa.py").write_text("from . import base, outra\n\n\ndef f():\n    return soma(1, 2)\n")
    return [mapa.extrair(p, raiz) for p in sorted((raiz / "pkg").glob("*.py"))]


def test_nome_definido_em_dois_modulos_vira_aresta_ambigua_com_os_dois_candidatos(tmp_path):
    extracoes = _ambiguo(tmp_path)
    assert mapa.definicoes(extracoes)["soma"] == ["pkg/base.py", "pkg/outra.py"]      # a consulta não escolhe um
    grafo = mapa.montar(extracoes)
    assert {"origem": "pkg/usa.py", "destinos": ["pkg/base.py", "pkg/outra.py"], "relacao": "chama",
            "confianca": mapa.AMBIGUO, "nome": "soma"} in grafo["pkg/usa.py"]
    # meio.py importa só base: o nome repetido é resolvido pelo import, por heurística
    assert {"origem": "pkg/meio.py", "destinos": ["pkg/base.py"], "relacao": "chama", "confianca": mapa.INFERIDO,
            "nome": "soma"} in grafo["pkg/meio.py"]


@pytest.mark.parametrize("aresta", [
    {"origem": "pkg/a.py", "destinos": ["pkg/b.py"], "relacao": "chama"},
    {"origem": "pkg/a.py", "destinos": ["pkg/b.py"], "relacao": "chama", "confianca": "talvez"},
    {"origem": "", "destinos": ["pkg/b.py"], "relacao": "chama", "confianca": "EXTRAÍDO"},
])
def test_validar_extracao_barra_aresta_sem_etiqueta_ou_sem_origem(aresta):
    with pytest.raises(ValueError):
        mapa.validar_extracao({"pkg/a.py": [aresta]})


def test_impacto_conta_as_arestas_tocadas_por_etiqueta_e_lista_as_duvidosas(tmp_path):
    _ambiguo(tmp_path)
    texto = mapa.impacto(tmp_path, ["pkg/outra.py"], pacote="pkg")
    assert texto.startswith("## Impacto\n")
    assert "EXTRAÍDO 1 · INFERIDO 0 · AMBÍGUO 1" in texto          # usa importa outra; usa chama soma (ambígua)
    assert "`pkg/usa.py` chama soma → pkg/base.py | pkg/outra.py [AMBÍGUO]" in texto
    assert mapa.impacto(tmp_path, ["pkg/nenhum.py"], pacote="pkg") == ""


class _GH:
    def __init__(self):
        self.corpos = []

    def create_pr(self, head, base, title, body):
        self.corpos.append(body)
        return 9


def test_pr_do_developer_traz_a_secao_impacto(circle):
    raiz = Path(__file__).resolve().parents[1]
    corpo = "Correção (roteiro #3).\n\nArquivos: circulo/mapa.py\n\n## Não verificado / pulado\n\nnada: teste."
    gh = _GH()
    GitHubComConvencoes(gh, circle.store, raiz).create_pr("circulo/fix-3-x", "main", "T", corpo)
    assert "## Impacto\nArestas do mapa tocadas pelo diff: EXTRAÍDO " in gh.corpos[0]


def _git(raiz: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=raiz, check=True,
                          capture_output=True, text=True).stdout.strip()


def _commit(raiz: Path) -> str:
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-qm", "x")
    return _git(raiz, "rev-parse", "HEAD")


@pytest.fixture
def repo_git(tmp_path):
    raiz = _repo(tmp_path)
    _git(raiz, "init", "-q")
    _commit(raiz)
    s = Store(":memory:")
    texto = mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")     # 1ª vez: FULL, grava o mapa
    salvo = Path(raiz, _git(raiz, "rev-parse", "--git-path", mapa.ARQUIVO))
    return raiz, s, texto, salvo


def test_so_comentario_ou_espaco_da_skip_e_reaproveita_o_mapa_sem_reanalisar(repo_git, monkeypatch):
    raiz, s, texto, salvo = repo_git
    antes = salvo.read_text()
    (raiz / "pkg" / "base.py").write_text("# soma dois números\ndef soma(a,  b):\n\n    return a + b  # ok\n")
    atual = _commit(raiz)
    salvo_antes = json.loads(antes)
    assert mapa.classificar_mudanca(raiz, salvo_antes["commit"], atual, salvo_antes["impressoes"], "pkg") == (mapa.SKIP, {})
    monkeypatch.setattr(mapa, "_extracoes", lambda *a: pytest.fail("SKIP não reanalisa o pacote"))
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto
    assert salvo.read_text() == antes
    assert s.get("mapa_tokens")["reanalisado"] == 0          # nada do pacote foi lido de novo


def test_renomear_funcao_da_partial_so_com_aquele_arquivo(repo_git, monkeypatch):
    raiz, s, _, salvo = repo_git
    salvo_antes = json.loads(salvo.read_text())
    solta = raiz / "pkg" / "solta.py"
    solta.write_text(solta.read_text().replace("def nada(", "def vazio("))      # renomeia a função, nada mais
    atual = _commit(raiz)
    classe, mudados = mapa.classificar_mudanca(raiz, salvo_antes["commit"], atual, salvo_antes["impressoes"], "pkg")
    assert (classe, list(mudados)) == (mapa.PARTIAL, ["pkg/solta.py"])
    monkeypatch.setattr(mapa, "_extracoes", lambda *a: pytest.fail("PARTIAL não reanalisa o pacote"))
    assert "vazio" in mapa.para_tarefa(s, raiz, "mudar pkg/solta.py", pacote="pkg")
    assert json.loads(salvo.read_text())["commit"] == atual
    medida = s.get("mapa_tokens")
    assert 0 < medida["reanalisado"] < 0.5 * medida["pacote"]   # só solta.py foi reanalisado


def test_edicao_nao_commitada_entra_no_mapa_sem_mover_o_commit_base(repo_git):
    raiz, s, _, salvo = repo_git
    antes = salvo.read_text()
    (raiz / "pkg" / "meio.py").write_text("from .base import soma\n\n\ndef triplo(x):\n    return soma(x, soma(x, x))\n")
    (raiz / "pkg" / "nova.py").write_text("from .meio import triplo\n\n\ndef seis(x):\n    return triplo(x) * 2\n")
    texto = mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")
    assert "triplo" in texto and "pkg/nova.py" in texto and "dobro" not in texto
    assert salvo.read_text() == antes                          # o salvo continua sendo o do commit


def test_mudar_so_docs_nao_move_o_commit_base(repo_git):
    raiz, s, texto, salvo = repo_git
    base = json.loads(salvo.read_text())["commit"]
    (raiz / "docs").mkdir()
    (raiz / "docs" / "agentes.md").write_text("# Agentes\n")
    (raiz / "uv.lock").write_text("x\n")
    atual = _commit(raiz)
    assert mapa.classificar_mudanca(raiz, base, atual, {}, "pkg") == (mapa.SKIP, {})
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto
    assert json.loads(salvo.read_text())["commit"] == base


def test_full_com_arquivo_sujo_salva_a_versao_do_commit(repo_git):
    raiz, s, _, salvo = repo_git
    salvo.unlink()                                             # sem mapa salvo: FULL
    (raiz / "pkg" / "meio.py").write_text("def triplo(x):\n    return 3 * x\n")
    assert "triplo" in mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")
    gravado = {e["arquivo"]: e for e in json.loads(salvo.read_text())["extracoes"]}
    assert gravado["pkg/meio.py"]["defs"] == ["dobro"]


def test_remover_funcao_com_a_remocao_no_diff_publica_o_mapa(repo_git):
    raiz, s, _, salvo = repo_git
    (raiz / "pkg" / "solta.py").write_text("import json\n")                  # `def nada` sai como linha removida
    atual = _commit(raiz)
    assert "nada" not in mapa.para_tarefa(s, raiz, "mudar pkg/solta.py", pacote="pkg")
    assert json.loads(salvo.read_text())["commit"] == atual
    assert s.one("SELECT COUNT(*) n FROM licoes WHERE ponto='mapa:simbolos'")["n"] == 0


def test_simbolo_perdido_sem_remocao_no_diff_bloqueia_com_uma_so_nova_tentativa(repo_git, monkeypatch):
    raiz, s, texto, salvo = repo_git
    antes = salvo.read_text()
    (raiz / "pkg" / "base.py").write_text("def soma(a, b):\n    return a + b\nx = (\n")   # `def soma` fica no diff
    _commit(raiz)
    chamadas = []
    original = mapa.simbolos_perdidos
    monkeypatch.setattr(mapa, "simbolos_perdidos", lambda *a: chamadas.append(1) or original(*a))
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto   # o mapa publicado continua o anterior
    assert len(chamadas) == 2                                  # a 2ª falha não gera 3ª tentativa
    assert salvo.read_text() == antes                          # baseline não avança
    lic = s.one("SELECT descricao FROM licoes WHERE ponto='mapa:simbolos'")
    assert lic and "pkg/base.py:soma" in lic["descricao"]


def test_simbolo_com_def_removido_no_diff_mas_vivo_no_fonte_bloqueia_grava_o_relatorio_e_aceita_nova_tentativa(repo_git):
    raiz, s, texto, salvo = repo_git
    antes = salvo.read_text()
    solta, relatorio = raiz / "pkg" / "solta.py", salvo.with_name(mapa.RELATORIO)
    corpo = "import json\n\n\ndef nada(x):\n    return json.dumps({})\n"       # assinatura mudou: `-def nada():` no diff
    solta.write_text(corpo + "y = (\n")
    atual = _commit(raiz)
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto
    assert salvo.read_text() == antes                          # o índice com a perda falsa não é publicado
    assert json.loads(relatorio.read_text()) == {"base": json.loads(antes)["commit"], "commit": atual,
                                                 "perdidos": [["pkg/solta.py", "funcao", "nada"]]}
    solta.write_text(corpo)
    atual = _commit(raiz)
    mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")                 # fonte legível, assinatura nova: PARTIAL
    assert json.loads(salvo.read_text())["commit"] == atual and not relatorio.exists()
    solta.write_text(corpo + "y = (\n")
    _commit(raiz)
    mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")
    assert relatorio.exists()
    solta.write_text(corpo + "\n\ndef outra():\n    return nada(1)\n")
    atual = _commit(raiz)
    assert "outra" in mapa.para_tarefa(s, raiz, "mudar pkg/solta.py", pacote="pkg")   # nova tentativa publica
    assert json.loads(salvo.read_text())["commit"] == atual and not relatorio.exists()


def test_mapa_salvo_sem_simbolos_e_refeito_inteiro(repo_git):
    raiz, s, _, salvo = repo_git
    velho = json.loads(salvo.read_text())
    salvo.write_text(json.dumps(velho | {"extracoes": [{k: v for k, v in e.items() if k != "simbolos"}
                                                       for e in velho["extracoes"]]}))
    solta = raiz / "pkg" / "solta.py"
    solta.write_text(solta.read_text().replace("def nada(", "def vazio("))
    _commit(raiz)
    assert "vazio" in mapa.para_tarefa(s, raiz, "mudar pkg/solta.py", pacote="pkg")
    gravado = {e["arquivo"]: e["simbolos"] for e in json.loads(salvo.read_text())["extracoes"]}
    assert gravado["pkg/base.py"] == [["pkg/base.py", "funcao", "soma"]]


def test_pr_de_tres_arquivos_so_reanalisa_o_de_assinatura_mudada_e_gasta_menos_da_metade_dos_tokens(repo_git, monkeypatch):
    raiz, s, texto, salvo = repo_git
    monkeypatch.setattr(mapa, "_extracoes", lambda *a: pytest.fail("PR de até 3 arquivos não reanalisa o pacote"))
    pkg = raiz / "pkg"
    (pkg / "base.py").write_text('# soma\ndef soma(\n    a,\n    b,\n):\n    """Soma."""\n\n    return (a + b)  # ok\n')
    (pkg / "meio.py").write_text("from .base import soma  # usa a base\n\n\ndef dobro( x ):\n    return soma(x,x)\n")
    (pkg / "solta.py").write_text((pkg / "solta.py").read_text() + "\n# fim\n")
    _commit(raiz)                                            # 3 arquivos, só comentário, docstring e formatação
    (relatorio := salvo.with_name(mapa.RELATORIO)).write_text("{}")
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto
    assert s.get("mapa_tokens")["reanalisado"] == 0          # nenhum token de arquivo relido
    assert not relatorio.exists()                            # SKIP com o fonte legível apaga o relatório de perda
    (pkg / "base.py").write_text("# soma dois\ndef soma(a, b):\n    return a + b\n")
    (pkg / "meio.py").write_text("from .base import soma\n\n\ndef dobro(x):\n    return soma(x, x)  # dobra\n")
    (pkg / "solta.py").write_text("import json\n\n\ndef nada(padrao=None):\n    return json.dumps({})\n")
    atual = _commit(raiz)                                    # 3 arquivos de novo; só solta.py muda a assinatura
    base = json.loads(salvo.read_text())
    classe, mudados = mapa.classificar_mudanca(raiz, base["commit"], atual, base["impressoes"], "pkg")
    assert (classe, list(mudados)) == (mapa.PARTIAL, ["pkg/solta.py"])
    mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")
    medida = s.get("mapa_tokens")
    assert 0 < medida["reanalisado"] <= 0.5 * medida["pacote"]      # queda de pelo menos 50% nos tokens relidos
    assert json.loads(salvo.read_text())["commit"] == atual


def test_politica_de_impressao_mudada_refaz_o_mapa_inteiro_e_a_mesma_politica_reaproveita(repo_git, monkeypatch):
    raiz, s, texto, salvo = repo_git
    assert json.loads(salvo.read_text())["politica"] == mapa.POLITICA
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto
    assert s.get("mapa_tokens")["reanalisado"] == 0          # mesma política, mesmo commit: nada é lido de novo
    monkeypatch.setattr(mapa, "POLITICA", mapa.POLITICA + 1)
    assert mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg") == texto
    medida = s.get("mapa_tokens")
    assert medida["reanalisado"] == medida["pacote"] > 0     # impressões da política antiga não valem: FULL
    assert json.loads(salvo.read_text())["politica"] == mapa.POLITICA


def test_mapa_tres_commits_atras_do_head(repo_git):
    raiz, *_ = repo_git
    solta = raiz / "pkg" / "solta.py"
    for n in range(3):
        solta.write_text(solta.read_text() + f"\n\ndef f{n}():\n    return {n}\n")
        _commit(raiz)
    assert mapa.mapa_defasado(raiz, "pkg") == 3


def test_head_igual_ao_mapa_ou_commit_so_de_docs_nao_avisa(repo_git):
    raiz, s, texto, _ = repo_git
    assert mapa.mapa_defasado(raiz, "pkg") == 0 and "commits atrás" not in texto
    (raiz / "docs").mkdir()
    (raiz / "docs" / "agentes.md").write_text("# Agentes\n")
    _commit(raiz)
    (raiz / "pkg" / "base.py").write_text("# só comentário\ndef soma(a, b):\n    return a + b\n")
    _commit(raiz)
    assert mapa.mapa_defasado(raiz, "pkg") == 0
    assert "commits atrás" not in mapa.para_tarefa(s, raiz, "mudar pkg/meio.py", pacote="pkg")


def test_prompt_do_developer_avisa_quando_o_mapa_lido_ficou_atras_do_head(circle, tmp_path):
    from circulo.reparo import DeveloperComReparo
    pkg = tmp_path / "circulo"
    pkg.mkdir()
    (pkg / "base.py").write_text("def soma(a, b):\n    return a + b\n")
    (pkg / "vigia.py").write_text("from .base import soma\n\n\ndef dobro(x):\n    return soma(x, x)\n")
    _git(tmp_path, "init", "-q")
    _commit(tmp_path)
    iid = circle.store.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
                         "VALUES('mudar circulo/vigia.py','d','loop','pendente','',1,0,0)")
    dev = DeveloperComReparo(circle.ctx, tmp_path, None, None, lint_cmd=[], fix_cmds=[])
    assert "commits atrás" not in dev._licoes_txt(iid)               # 1ª tarefa grava o mapa no HEAD
    for n in range(2):
        (pkg / "vigia.py").write_text((pkg / "vigia.py").read_text() + f"\n\ndef f{n}():\n    return {n}\n")
        _commit(tmp_path)
    (pkg / "base.py").write_text("def soma(a, b):\n    return a + b\nx = (\n")   # símbolo órfão: o mapa não avança
    _commit(tmp_path)
    assert "mapa 3 commits atrás do HEAD: rode classificar_mudanca" in dev._licoes_txt(iid)
    sem_alvo = circle.store.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
                              "VALUES('sem arquivo-alvo','d','loop','pendente','',2,0,0)")
    assert "mapa 3 commits atrás do HEAD" in dev._licoes_txt(sem_alvo)  # sem subgrafo, o aviso continua
    from circulo.equipe import retrato
    assert retrato(circle.store)["mapa_atras"] == 3                     # a Equipe ao vivo mostra o estado do mapa


@pytest.mark.parametrize("conteudo", ["{corrompido", '{"impressoes": {}}', "[]"])
def test_mapa_salvo_corrompido_nao_derruba_o_prompt(repo_git, conteudo):
    raiz, _, _, salvo = repo_git
    salvo.write_text(conteudo)
    assert mapa.mapa_defasado(raiz, "pkg") == 0
