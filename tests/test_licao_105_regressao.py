"""Lição #105: test_painel_do_fluxo estourou o timeout de 5 s lendo a linha de status de /api/fluxo. A causa: cada
pedido ao painel (/api/fluxo, /api/jev) relia e reanalisava com ast todos os módulos do pacote para medir a
cobertura do Jev (~0,4 s parado; sob carga passava de 5 s). Arquivo que não mudou não é reanalisado."""
from circulo import jev_cobertura


def test_licao_105_cobertura_do_jev_nao_reanalisa_arquivo_que_nao_mudou(tmp_path, monkeypatch):
    mod = tmp_path / "m.py"
    mod.write_text('Question("noul", "Is the queue empty?", {"true": "nothing waits", "false": "items wait"})\n')
    assert len(jev_cobertura.perguntas(tmp_path)) == 1

    analisados = []
    parse = jev_cobertura.ast.parse
    monkeypatch.setattr(jev_cobertura.ast, "parse", lambda src, *a, **k: analisados.append(src) or parse(src, *a, **k))
    assert len(jev_cobertura.perguntas(tmp_path)) == 1
    assert analisados == []                                            # nada mudou: nenhuma reanálise

    mod.write_text(mod.read_text() + 'Question("score", "Which?", ("first situation here", "second situation here"))\n')
    assert len(jev_cobertura.perguntas(tmp_path)) == 2                 # o arquivo mudou: a cobertura acompanha
    assert len(analisados) == 1
