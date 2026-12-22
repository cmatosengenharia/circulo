"""Prova visual (QA visual do ai-website-cloner-template): o PR que toca tela leva, em `artefatos/<item>/`, a captura
de cada tela tocada em 3 larguras fixas. O Validador grava as capturas antes do commit; o gate do merge recusa o PR de
tela que chega sem elas com a razão 'sem prova visual'."""
from circulo import validador_telas
from circulo.merge_gate import REQUIRED_CHECKS, MergeGate

from test_validador_telas import TELA, _repo

PR = {"number": 7, "head_sha": "abc", "head_ref": "circulo/fix-7-1", "draft": False, "title": "painel"}
CAPTURAS = [f"artefatos/7/painel-{w}.png" for w in (375, 768, 1280)]


class GH:
    def __init__(self, arquivos):
        self.arquivos = arquivos

    def pr_files(self, n):
        return [{"filename": f, "additions": 1, "deletions": 0} for f in self.arquivos]

    def check_runs(self, sha):
        return [{"id": i, "name": nm, "status": "completed", "conclusion": "success"} for i, nm in enumerate(REQUIRED_CHECKS)]


def _avaliar(circle, arquivos):
    return MergeGate(circle.ctx, GH(arquivos), "humano").evaluate(PR)


def test_pr_que_altera_o_painel_sem_capturas_e_recusado_pelo_gate_com_sem_prova_visual(circle):
    v = _avaliar(circle, ["circulo/painel.html", "tests/test_painel.py"])
    assert not v.merge and "sem prova visual" in v.reason and "painel-375.png" in v.reason
    v = _avaliar(circle, ["circulo/painel.html", "tests/test_painel.py", *CAPTURAS[:2]])       # 2 de 3 não é prova
    assert not v.merge and "sem prova visual" in v.reason and "painel-1280.png" in v.reason
    v = _avaliar(circle, ["circulo/tema.py", "tests/test_tema.py"])                           # o tema muda todas as telas
    assert not v.merge and "sem prova visual" in v.reason


def test_pr_de_tela_com_as_3_capturas_e_pr_sem_tela_passam_pelo_gate(circle):
    v = _avaliar(circle, ["circulo/painel.html", "tests/test_painel.py", *CAPTURAS])
    assert v.merge, v.reason
    v = _avaliar(circle, ["circulo/roadmap.py", "tests/test_roadmap.py"])
    assert v.merge, v.reason


def test_validador_grava_as_3_capturas_de_cada_tela_tocada_na_pasta_do_item(tmp_path):
    wt, base = _repo(tmp_path)
    (wt / "circulo" / "painel.html").write_text(TELA.replace("x</h1>", "y</h1>"))
    abertas = []

    def capturar(url, larguras):
        abertas.append(url)
        return {w: b"\x89PNG%d" % w for w in larguras}
    assert validador_telas.provar(wt, base, 7, capturar=capturar) == []
    assert abertas == [(wt / "circulo" / "painel.html").resolve().as_uri()]
    gravadas = sorted(str(p.relative_to(wt)) for p in (wt / "artefatos").rglob("*.png"))
    assert gravadas == sorted(CAPTURAS) and validador_telas.sem_prova_visual(["circulo/painel.html", *gravadas]) == []
    assert (wt / CAPTURAS[0]).read_bytes() == b"\x89PNG375"


def test_sem_navegador_o_validador_reprova_e_sem_tela_tocada_nada_e_capturado(tmp_path):
    wt, base = _repo(tmp_path)
    (wt / "circulo" / "app.py").write_text("x = 2\n")
    assert validador_telas.provar(wt, base, 7, capturar=lambda url, larguras: 1 / 0) == []     # sem tela: nem abre
    (wt / "circulo" / "painel.html").write_text(TELA.replace("x</h1>", "y</h1>"))
    problemas = validador_telas.provar(wt, base, 7, capturar=lambda url, larguras: None)
    assert len(problemas) == 1 and problemas[0].startswith("painel.html: sem prova visual")
    assert not (wt / "artefatos").exists()
