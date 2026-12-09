from pathlib import Path

from circulo import mapa, painel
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
    assert ("pkg/base.py", "importa", 1.0) in grafo["pkg/meio.py"]
    assert ("pkg/base.py", "chama", 0.7) in grafo["pkg/meio.py"]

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
