"""Níveis de rigor (minimal/standard/full, portado de Claude-Code-Game-Studios): o item recebe quantas revisões o
risco pede. Docs-only = minimal = só o Validador; código = standard e o que toca `produto` ou segurança = full, as duas
revisões (Validador + Jev)."""
import subprocess

from circulo import rigor, validador
from test_revisao_dupla import APROVA, ITEM, JevFalso


def _wt(tmp_path, arquivo: str):
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=wt, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base"],
                   cwd=wt, check=True)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True).stdout.strip()
    (wt / arquivo).parent.mkdir(parents=True, exist_ok=True)
    (wt / arquivo).write_text("x = 2\n")
    return wt, base


def test_rigor_vem_dos_arquivos_tocados():
    assert rigor.de(["docs/adr/0014.md", "README.md"]) == rigor.MINIMAL
    assert rigor.de(["circulo/loop.py", "docs/x.md"]) == rigor.STANDARD
    assert rigor.de(["circulo/produto_novo.py"]) == rigor.FULL
    assert rigor.de(["circulo/segredos.py"]) == rigor.FULL
    assert rigor.de([]) == rigor.STANDARD
    assert rigor.de(["docs/produto/guia.md"]) == rigor.MINIMAL        # docs-only vence o nome "produto" no caminho


def test_item_de_lint_e_minimal_salvo_se_toca_area_sensivel():
    assert rigor.de(["circulo/loop.py"], "Lição #84: lint B905 em loop.py") == rigor.MINIMAL
    assert rigor.de(["circulo/loop.py"], "Corrigir o ruff no loop") == rigor.MINIMAL
    assert rigor.de(["circulo/segredos.py"], "lint B905 em segredos.py") == rigor.FULL
    assert rigor.de(["circulo/loop.py"], "Somar certo") == rigor.STANDARD


def test_full_exige_evidencia_executavel():
    assert rigor.evidencia(rigor.FULL, {"circulo/produto_novo.py": ["x = 2"]})
    assert rigor.evidencia(rigor.FULL, {"circulo/produto_novo.py": ["x = 2"], "tests/test_p.py": ["def test_x(): ..."]}) is None
    assert rigor.evidencia(rigor.STANDARD, {"circulo/loop.py": ["x = 2"]}) is None


def test_item_docs_only_recebe_uma_revisao(circle, tmp_path):
    wt, base = _wt(tmp_path, "docs/guia.md")
    jev = circle.ctx.dl.jev = JevFalso({"teste": 0.0})
    v = validador.revisar_pr(circle.ctx, wt, base, ITEM, chamar=lambda s, p: APROVA)
    assert v["rigor"] == rigor.MINIMAL and v["revisoes"] == 1
    assert not jev.estados and v["aprovado"]                      # o Jev nem foi chamado: sem tokens da 2ª revisão


def test_item_que_toca_produto_recebe_duas_revisoes(circle, tmp_path):
    wt, base = _wt(tmp_path, "circulo/produto_novo.py")
    jev = circle.ctx.dl.jev = JevFalso({"teste": 0.0})
    v = validador.revisar_pr(circle.ctx, wt, base, ITEM, chamar=lambda s, p: APROVA)
    assert v["rigor"] == rigor.FULL and v["revisoes"] == 2
    assert jev.estados and not v["aprovado"]


def test_full_sem_teste_novo_e_reprovado_e_com_teste_passa(circle, tmp_path):
    wt, base = _wt(tmp_path, "circulo/produto_novo.py")
    v = validador.revisar_pr(circle.ctx, wt, base, ITEM, chamar=lambda s, p: APROVA)
    assert not v["aprovado"] and any("evidência executável" in p for p in v["problemas"])
    (wt / "tests").mkdir()
    (wt / "tests" / "test_produto_novo.py").write_text("def test_x():\n    assert True\n")
    v = validador.revisar_pr(circle.ctx, wt, base, ITEM, chamar=lambda s, p: APROVA)
    assert v["aprovado"] and v["rigor"] == rigor.FULL
