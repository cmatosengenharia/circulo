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
