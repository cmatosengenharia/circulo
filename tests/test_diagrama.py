"""Verificador de geometria dos diagramas (SVG): nó sobreposto, seta diagonal e seta atravessando caixa, cada
achado com a correção em px; o portão de PR reprova o diff que traz um deles."""
from circulo import diagrama
from circulo.neuronios import portoes_natos_pr

SETA = '<defs><marker id="p"><path d="M0 0L6 3L0 6Z"/></marker></defs>'
RUIM = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 300">{SETA}'
        '<rect id="a" x="20" y="20" width="120" height="60"/>'
        '<rect id="b" x="100" y="50" width="120" height="60"/>'
        '<line id="s" x1="40" y1="80" x2="100" y2="100" marker-end="url(#p)"/></svg>')
BOM = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 300">{SETA}'
       '<rect id="a" x="20" y="20" width="120" height="60"/>'
       '<rect id="b" x="164" y="20" width="120" height="60"/>'
       '<line id="s" x1="140" y1="50" x2="164" y2="50" marker-end="url(#p)"/></svg>')


def test_duas_caixas_sobrepostas_e_seta_diagonal_dao_dois_achados_com_px_e_saida_1(tmp_path, capsys):
    assert diagrama.achados(RUIM) == [
        {"regra": "sobreposicao", "elementos": ["a", "b"], "correcao_px": 30 + diagrama.FOLGA_NOS},
        {"regra": "diagonal", "elementos": ["s"], "correcao_px": 20}]
    (tmp_path / "d.svg").write_text(RUIM, encoding="utf-8")
    assert diagrama.main([str(tmp_path / "d.svg")]) == 1
    saida = capsys.readouterr().out
    assert "d.svg: sobreposicao a, b: afaste 54 px" in saida and "d.svg: diagonal s: alinhe 20 px" in saida


def test_o_mesmo_svg_corrigido_da_zero_achados_e_saida_0(tmp_path):
    assert diagrama.achados(BOM) == []
    (tmp_path / "d.svg").write_text(BOM, encoding="utf-8")
    assert diagrama.main([str(tmp_path / "d.svg")]) == 0


def test_seta_que_atravessa_caixa_que_nao_e_origem_nem_destino_pede_o_desvio(tmp_path):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg">{SETA}'
           '<rect id="a" x="0" y="0" width="100" height="60"/>'
           '<rect id="meio" x="150" y="10" width="100" height="60"/>'
           '<rect id="b" x="300" y="0" width="100" height="60"/>'
           '<path id="s" d="M100 30 H300" marker-end="url(#p)"/></svg>')
    assert diagrama.achados(svg) == [
        {"regra": "atravessa", "elementos": ["s", "meio"], "correcao_px": 20 + diagrama.FOLGA_DESVIO}]


def test_caixa_dentro_de_grupo_traco_sem_ponta_e_svg_de_molde_nao_sao_achado():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">'
           '<rect id="grupo" x="0" y="0" width="400" height="200"/>'
           '<rect id="a" x="20" y="20" width="100" height="60"/>'
           '<line id="enfeite" x1="0" y1="0" x2="400" y2="200"/></svg>')
    assert diagrama.achados(svg) == []
    assert diagrama.achados('<svg viewBox="0 0 ${w} ${h}"><rect x="${x}" width=${bw}/></svg>') == []


def test_portao_do_pr_reprova_o_diagrama_ruim_com_o_px_e_passa_o_corrigido(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "fluxo.svg").write_text(RUIM, encoding="utf-8")
    (tmp_path / "painel.html").write_text(f"<html><body>{BOM}</body></html>", encoding="utf-8")
    arquivos = [{"filename": n, "additions": 1, "deletions": 0} for n in ("docs/fluxo.svg", "painel.html")]
    r = {x.portao: x for x in portoes_natos_pr(arquivos, {}, wt=tmp_path)}["diagrama sem colisão"]
    assert not r.ok and "docs/fluxo.svg: sobreposicao a, b: afaste 54 px" in r.motivo and "painel.html" not in r.motivo
    (tmp_path / "docs" / "fluxo.svg").write_text(BOM, encoding="utf-8")
    assert {x.portao: x for x in portoes_natos_pr(arquivos, {}, wt=tmp_path)}["diagrama sem colisão"].ok
    (tmp_path / "painel.html").write_text(f"<html><body>{RUIM}</body></html>", encoding="utf-8")
    assert not {x.portao: x for x in portoes_natos_pr(arquivos, {}, wt=tmp_path)}["diagrama sem colisão"].ok
