"""Carregamento progressivo de referências por tipo de pedido (diagram-design): o prompt do Developer leva só o arquivo
de instrução do tipo escolhido (bug, feature, doc, console); as regras comuns ficam num arquivo só, citado pelo nome."""

import shutil
from pathlib import Path

import pytest

from circulo import contexto_por_etapa as cpe

RAIZ = Path(__file__).resolve().parents[1]
SQL = ("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
       "VALUES(?,'d','loop','pendente','',1,0,0)")
PEDIDOS = {"doc": "atualizar docs/guia.md e README.md", "bug": "corrigir a falha em circulo/vigia.py",
           "console": "mudar o cartão em circulo/painel.html", "feature": "mudar circulo/vigia.py e docs/guia.md"}


def _arquivos_de_instrucao():
    comum = f"{cpe.PASTA}/{cpe.ETAPAS['planejar'][0]}/SKILL.md"
    return comum, {"feature": f"{cpe.PASTA}/{cpe.ETAPAS['editar'][0]}/SKILL.md", **cpe.TIPOS}


@pytest.mark.parametrize("titulo,arquivos,tipo", [
    ("atualizar o guia", ["docs/guia.md", "README.md"], "doc"),
    ("corrigir erro de digitação", ["README.md"], "doc"),
    ("mudar o cartão de custo", ["circulo/painel.html"], "console"),
    ("trocar a cor do aviso", ["circulo/tema.py", "tests/test_tema.py"], "console"),
    ("lição #19: timeout no teste do Vigia", ["tests/test_vigia.py"], "bug"),
    ("Corrigir a falha do giro", [], "bug"),
    ("Portar o dedup conservador", ["circulo/dedup.py", "docs/guia.md"], "feature"),
    ("", [], "feature"),
])
def test_tipo_do_pedido_sai_dos_arquivos_e_do_titulo(titulo, arquivos, tipo):
    assert cpe.tipo_do_pedido({"titulo": titulo, "arquivos": arquivos}) == tipo


def test_cada_tipo_tem_um_arquivo_de_instrucao_no_repositorio_abaixo_do_teto():
    _, por_tipo = _arquivos_de_instrucao()
    assert set(por_tipo) == {"bug", "feature", "doc", "console"}
    assert len(set(por_tipo.values())) == 4
    for caminho in por_tipo.values():
        assert 0 < len((RAIZ / caminho).read_bytes()) <= cpe.TETO_BYTES, caminho


def test_regras_comuns_ficam_num_arquivo_so_citado_pelo_nome_sem_copia():
    comum, por_tipo = _arquivos_de_instrucao()
    nome = cpe.ETAPAS["planejar"][0]
    linhas = {c: {ln.strip() for ln in (RAIZ / c).read_text(encoding="utf-8").splitlines() if len(ln.strip()) >= 30 and nome not in ln}
              for c in (comum, *por_tipo.values())}
    caminhos = list(linhas)
    for i, a in enumerate(caminhos):
        for b in caminhos[i + 1:]:
            assert not linhas[a] & linhas[b], f"{a} e {b} repetem: {linhas[a] & linhas[b]}"
    for tipo in ("bug", "doc"):
        assert nome in (RAIZ / por_tipo[tipo]).read_text(encoding="utf-8")


def test_referencia_carrega_so_o_arquivo_do_tipo_e_registra_no_log(tmp_path, caplog):
    caplog.set_level("INFO")
    for tipo, caminho in cpe.TIPOS.items():
        (tmp_path / caminho).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / caminho).write_text(f"corpo-{tipo}", encoding="utf-8")
    for tipo, caminho in cpe.TIPOS.items():
        caplog.clear()
        texto = cpe.referencia(tmp_path, tipo)
        assert [t for t in cpe.TIPOS if f"corpo-{t}" in texto] == [tipo]
        assert [c for c in cpe.TIPOS.values() if c in caplog.text] == [caminho]
    (tmp_path / cpe.TIPOS["doc"]).write_text("a" * (cpe.TETO_BYTES + 1), encoding="utf-8")
    assert "a" * 100 not in cpe.referencia(tmp_path, "doc") and "teto" in cpe.referencia(tmp_path, "doc")


def test_prompt_de_documentacao_e_30_por_cento_menor_que_o_com_todas_as_referencias(circle, repo, caplog, monkeypatch):  # noqa: F811
    from circulo.reparo import DeveloperComReparo
    caplog.set_level("INFO")
    comum, por_tipo = _arquivos_de_instrucao()
    (repo / "circulo").mkdir()
    (repo / "circulo" / "vigia.py").write_text("def a():\n    pass\n")
    for caminho in (comum, *por_tipo.values()):
        (repo / caminho).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RAIZ / caminho, repo / caminho)
    corpos = {t: (RAIZ / c).read_text(encoding="utf-8").strip() for t, c in por_tipo.items()}
    dev = DeveloperComReparo(circle.ctx, repo, None, None, lint_cmd=[], fix_cmds=[])
    prompts = {}
    for tipo, titulo in PEDIDOS.items():
        caplog.clear()
        prompts[tipo] = dev._licoes_txt(circle.store.x(SQL, (titulo,)))
        assert [t for t in corpos if corpos[t] in prompts[tipo]] == [tipo]
        assert [c for t, c in cpe.TIPOS.items() if c in caplog.text] == [c for t, c in cpe.TIPOS.items() if t == tipo]
        assert ("etapa:editar (condição)" in caplog.text) == (tipo != "feature")
    so_a_do_tipo = cpe.referencia                    # o mesmo pedido de doc, montado pelo Developer com todas as referências
    monkeypatch.setattr(cpe, "referencia", lambda raiz, tipo: cpe.texto(raiz, "editar") + "".join(so_a_do_tipo(raiz, t) for t in cpe.TIPOS))
    todas = dev._licoes_txt(circle.store.x(SQL, (PEDIDOS["doc"],)))
    monkeypatch.undo()
    assert all(c in todas for c in corpos.values())
    assert len(prompts["doc"]) <= 0.7 * len(todas), (len(prompts["doc"]), len(todas))
    dev._rodada = 1
    assert not any(c in dev._licoes_txt(circle.store.x(SQL, (PEDIDOS["bug"],))) for c in corpos.values())


from test_self_dev import repo  # noqa: E402,F401,F811 — fixture do repositório
