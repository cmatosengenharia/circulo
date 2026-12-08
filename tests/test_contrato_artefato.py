"""Contrato de artefato: o prompt pede um arquivo ("Write your full output to `path`"); o agente termina sem gravá-lo
e a fase não pode contar como feita. Prompt sem contrato ou com placeholder não é verificável: silêncio."""
from __future__ import annotations

from pathlib import Path

import pytest

from circulo import fabrica_developer, repo_cliente
from circulo.artefato import contrato_artefato, faltando
from circulo.fabricante import proximo
from test_fabricante import CODIGO, TESTE, fabrica  # noqa: F401  (fixture)


@pytest.mark.parametrize("prompt, esperado", [
    ("Faça o estudo. Write your full output to `docs/estudo.md`.", Path("docs/estudo.md")),
    ("Grave a saída completa em `saida/relatorio.md`", Path("saida/relatorio.md")),
    ("Write your full output to `[path]`", None),
    ("Write your full output to `<path>`", None),
    ("Write your full output to `{path}`", None),
    ("Crie a função subtrair em calc.py", None),
    ("", None),
])
def test_contrato_artefato_le_o_caminho_e_ignora_placeholder(prompt, esperado):
    assert contrato_artefato(prompt) == esperado


def test_aviso_so_quando_o_arquivo_pedido_nao_existe(tmp_path):
    prompt = "Write your full output to `docs/estudo.md`"
    assert faltando(prompt, tmp_path) == Path("docs/estudo.md")          # caminho real, arquivo ausente: aviso
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "estudo.md").write_text("ok", encoding="utf-8")
    assert faltando(prompt, tmp_path) is None                            # presente: nada
    assert faltando("Write your full output to `[path]`", tmp_path) is None
    assert faltando("sem contrato", tmp_path) is None


def test_fabricante_sem_o_artefato_pedido_marca_fase_nao_feita_e_reenfileira(fabrica):  # noqa: F811
    store, fab = fabrica["store"], fabrica["fab"]
    pedido = repo_cliente.receber(store, fabrica["reg"]["id"], "Criar subtrair em calc.py. Write your full output to `docs/notas.md`",
                                  Path(fabrica["pedido"]["pasta"]).parent)
    store.x("UPDATE pedidos_repo SET status='entregue' WHERE id=?", (fabrica["pedido"]["id"],))
    res = fab.run_once()
    assert res["status"] == "vermelho" and "docs/notas.md" in res["motivo"] and res["tentativas"] == 1
    [art] = [e for e in repo_cliente.evidencias(store, pedido["id"]) if e["etapa"] == "artefato"]
    assert not art["ok"] and "docs/notas.md" in art["saida"]
    assert proximo(store)["id"] == pedido["id"]                          # volta à fila, sem contar como entregue

    def implementar(wd, task):
        (wd / "tests" / "teste_sub.py").write_text(TESTE, encoding="utf-8")
        (wd / "calc.py").write_text((wd / "calc.py").read_text() + CODIGO, encoding="utf-8")
        (wd / "docs").mkdir(exist_ok=True)
        (wd / "docs" / "notas.md").write_text("notas\n", encoding="utf-8")
        return {"passos": ["Claude Code: escrevendo tests/teste_sub.py", "Claude Code: editando calc.py"], "resposta": "ok"}
    fab.agent.implementar = implementar
    assert fab.run_once()["status"] == "entregue"


def test_developer_da_fabrica_refaz_a_rodada_quando_o_artefato_falta(tmp_path, monkeypatch):
    pedido = {"id": 1, "branch": "circulo/1", "texto": "Write your full output to `docs/notas.md`", "pasta": str(tmp_path)}
    monkeypatch.setattr(fabrica_developer, "abertos", lambda store: [pedido])
    entregas = []
    monkeypatch.setattr(repo_cliente, "entregar", lambda store, pid, msg: entregas.append(pid) or {"ok": True, "commit": "abc"})
    monkeypatch.setattr(repo_cliente, "vermelho", lambda store, pid: None)
    tarefas = []

    class Agente:
        def run(self, task, workdir):
            tarefas.append(task)

    r = fabrica_developer.trabalhar(None, 1, Agente())
    assert r["status"] == "vermelho" and entregas == [] and len(tarefas) == 2
    assert "docs/notas.md" in tarefas[1] and "docs/notas.md" in r["retorno"]
