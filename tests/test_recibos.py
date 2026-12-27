"""Retomada por recibos de lote e publicação transacional (circulo/recibos.py), ligadas ao Redator técnico: a morte no
meio de um lote refaz só os lotes sem recibo válido, e os arquivos publicados nunca ficam meio escritos."""
import json
import os
import time

import pytest

from circulo import documentador, recibos

from test_documentador import _clone


def _entregas(s, n=24):
    agora = time.time()
    for numero in range(1, n + 1):
        s.x("INSERT INTO prs(number,project_id,titulo,branch,status,item_id,arquivos,created_at,updated_at) VALUES(?,2,?,?,'mergeado',NULL,?,?,?)",
            (numero, f"Entrega {numero}: painel mostra a fila", f"circulo/fix-{numero}", json.dumps(["circulo/painel.py"]), agora, agora))
    return documentador.entregas(s)


def _medir(circle, monkeypatch, morrer_na=None):
    """Troca o Jev por um contador: cada chamada soma o tamanho do que foi enviado; `morrer_na` mata o processo nela."""
    gasto, real = [], getattr(circle.ctx.dl.ask_many, "real", circle.ctx.dl.ask_many)

    def ask_many(estado, perguntas):
        if len(gasto) + 1 == morrer_na:
            raise KeyboardInterrupt
        gasto.append(len(json.dumps(estado)) + sum(len(q.instructions) for q in perguntas.values()))
        return real(estado, perguntas)

    ask_many.real = real
    monkeypatch.setattr(circle.ctx.dl, "ask_many", ask_many)
    return gasto


def _morre(chamada):
    """O processo morto no meio: KeyboardInterrupt não é capturado por nenhum `except Exception` do caminho."""
    with pytest.raises(KeyboardInterrupt):
        chamada()


def test_morte_no_lote_3_de_5_refaz_so_os_lotes_3_a_5_e_gasta_menos_de_60_por_cento(circle, monkeypatch):
    ents = _entregas(circle.store)
    gasto = _medir(circle, monkeypatch, morrer_na=3)
    _morre(lambda: documentador.classificar(circle.ctx, ents))
    assert len(gasto) == 2 and circle.store.get("documentador_tipos") is None      # morreu no lote 3; nada publicado
    pasta = circle.ctx.data_dir / documentador.KV / "recibos"
    assert sorted(p.name for p in pasta.glob("*.json")) == ["tipos-0.json", "tipos-1.json"]
    r = json.loads((pasta / "tipos-0.json").read_text(encoding="utf-8"))
    assert len(r["entrada"]) == 64 and len(r["saida"]) == 64                       # hash da entrada e hash da saída

    retomada = _medir(circle, monkeypatch)
    tipos = documentador.classificar(circle.ctx, ents)
    assert len(retomada) == 3                                                       # só os lotes 3 a 5
    assert len(tipos) == 24 and len(circle.store.get("documentador_tipos")) == 24
    assert all(t["fonte"] != "nenhuma" for t in tipos.values())

    circle.store.set("documentador_tipos", None)
    for p in pasta.glob("*.json"):
        p.unlink()
    completa = _medir(circle, monkeypatch)
    documentador.classificar(circle.ctx, ents)
    assert len(completa) == 5 and sum(retomada) < 0.6 * sum(completa)


def test_recibo_so_vale_para_a_entrada_atual_e_para_a_saida_inteira(tmp_path):
    feitos = []

    def fazer(entrada):
        feitos.append(entrada)
        return {"dobro": [x * 2 for x in entrada]}

    assert recibos.em_lotes(tmp_path, {"a": [1], "b": [2]}, fazer) == {"a": {"dobro": [2]}, "b": {"dobro": [4]}}
    assert recibos.em_lotes(tmp_path, {"a": [1], "b": [3]}, fazer)["b"] == {"dobro": [6]}
    assert feitos == [[1], [2], [3]]                                               # "a" reaproveitado; "b" mudou de entrada
    arquivo = tmp_path / "recibos" / "a.json"
    arquivo.write_text(arquivo.read_text(encoding="utf-8").replace("[2]", "[9]"), encoding="utf-8")
    assert recibos.em_lotes(tmp_path, {"a": [1]}, fazer) == {"a": {"dobro": [2]}} and feitos[-1] == [1]   # saída adulterada: refaz


def test_publicacao_interrompida_nunca_deixa_arquivo_meio_escrito_e_a_inicializacao_restaura(circle, tmp_path, monkeypatch):
    repo = _clone(tmp_path)
    monkeypatch.setenv("CIRCULO_REPO_DIR", str(repo))
    v1 = {"docs/a.md": "a1\n", "docs/b.md": "b1\n", "docs/c.md": "c1\n"}
    v2 = {"docs/a.md": "a2\n", "docs/b.md": "b2\n", "docs/c.md": "c2\n", "docs/d.md": "d2\n"}
    assert documentador.publicar(circle.ctx, repo, v1)["modo"] == "local"
    real, trocas = os.replace, []

    def replace(origem, destino):
        if len(trocas) == 2:
            raise KeyboardInterrupt
        trocas.append(destino)
        return real(origem, destino)

    monkeypatch.setattr(os, "replace", replace)
    _morre(lambda: documentador.publicar(circle.ctx, repo, v2))
    monkeypatch.setattr(os, "replace", real)
    lido = {c: (repo / c).read_text(encoding="utf-8") for c in v1}
    assert all(lido[c] in (v1[c], v2[c]) for c in v1) and set(lido.values()) & set(v2.values())   # cada arquivo inteiro: o novo ou o antigo
    assert list((repo / "docs").glob("*.tmp"))

    monkeypatch.setattr(documentador, "gerar", lambda ctx, repo: (_ for _ in ()).throw(KeyboardInterrupt))
    _morre(lambda: documentador.rodar(circle.ctx))                                        # a inicialização restaura antes de gerar
    assert {c: (repo / c).read_text(encoding="utf-8") for c in v1} == v1
    assert not (repo / "docs/d.md").exists() and not list((repo / "docs").glob("*.tmp"))

    documentador.publicar(circle.ctx, repo, v2)
    assert {c: (repo / c).read_text(encoding="utf-8") for c in v2} == v2 and not list((repo / "docs").glob("*.tmp"))
    assert not recibos.recuperar(circle.ctx.data_dir / documentador.KV, repo)      # com recibo final não há o que restaurar
