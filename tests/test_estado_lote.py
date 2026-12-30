"""Merge com checagem cruzada do estado do lote (circulo/recibos.py; técnica de career-ops, merge-tracker.mjs): o
resultado de um id `failed` em estado_lote.tsv não entra no estado central, mesmo com o recibo bem formado."""
import json
import os

import pytest

from circulo import documentador, recibos

from test_recibos import _entregas, _medir, _morre


def _dobro(entrada):
    return {"dobro": [x * 2 for x in entrada]}


def _falha(entrada):
    raise RuntimeError("worker caiu")


def _central(pasta):
    return json.loads((pasta / recibos.CENTRAL).read_text(encoding="utf-8"))


def test_resultado_bem_formado_de_id_failed_nao_entra_no_estado_central_e_o_done_entra(tmp_path):
    assert recibos.em_lotes(tmp_path, {"a": [1], "b": [2]}, _dobro) == {"a": {"dobro": [2]}, "b": {"dobro": [4]}}
    assert recibos.estado(tmp_path) == {"a": ("done", 1), "b": ("done", 1)}

    with pytest.raises(RuntimeError):
        recibos.em_lotes(tmp_path, {"a": [1], "b": [3]}, _falha)                               # "b" falhou na entrada nova
    assert recibos.estado(tmp_path) == {"a": ("done", 1), "b": ("failed", 2)}
    recibo = json.loads((tmp_path / "recibos" / "b.json").read_text(encoding="utf-8"))
    assert recibo["saida"] == recibos._hash(recibo["resultado"])                               # o recibo antigo segue bem formado
    assert recibos.mesclar(tmp_path, ["a", "b"]) == {"a": {"dobro": [2]}} == _central(tmp_path)
    feitos = []
    recibos.em_lotes(tmp_path, {"a": [1], "b": [2]}, lambda e: feitos.append(e) or _dobro(e))
    assert feitos == [[2]]                                                                     # nem na entrada antiga ele é reaproveitado
    recibos.marcar(tmp_path, "b", "failed")

    assert recibos.em_lotes(tmp_path, {"a": [1], "b": [3]}, _dobro)["b"] == {"dobro": [6]}      # a nova tentativa entra
    assert recibos.estado(tmp_path)["b"] == ("done", 5)


def test_id_marcado_failed_pelo_orquestrador_e_refeito_e_nao_reaproveitado(tmp_path):
    recibos.em_lotes(tmp_path, {"a": [1]}, _dobro)
    recibos.marcar(tmp_path, "a", "failed")
    assert recibos.mesclar(tmp_path, ["a"]) == {}
    feitos = []
    assert recibos.em_lotes(tmp_path, {"a": [1]}, lambda e: feitos.append(e) or _dobro(e)) == {"a": {"dobro": [2]}}
    assert feitos == [[1]]


def test_morte_no_meio_da_gravacao_deixa_o_estado_central_antigo_intacto(tmp_path, monkeypatch):
    recibos.em_lotes(tmp_path, {"a": [1]}, _dobro)
    antes = (tmp_path / recibos.CENTRAL).read_bytes()
    real = os.replace

    def replace(origem, destino):
        if os.fspath(destino).endswith(recibos.CENTRAL):
            raise KeyboardInterrupt
        return real(origem, destino)

    monkeypatch.setattr(os, "replace", replace)
    _morre(lambda: recibos.em_lotes(tmp_path, {"a": [1], "b": [2]}, _dobro))
    assert (tmp_path / recibos.CENTRAL).read_bytes() == antes


def test_verificacao_pos_merge_levanta_quando_o_central_tem_id_que_nao_esta_done(tmp_path):
    recibos.em_lotes(tmp_path, {"a": [1], "b": [2]}, _dobro)
    recibos.verificar(tmp_path)
    recibos.marcar(tmp_path, "b", "failed")
    with pytest.raises(recibos.MergeCorrompido, match="b: .*done"):
        recibos.verificar(tmp_path)
    recibos.mesclar(tmp_path, ["a", "b"])
    (tmp_path / recibos.CENTRAL).write_text(json.dumps({"a": {"dobro": [9]}}), encoding="utf-8")
    with pytest.raises(recibos.MergeCorrompido, match="a: .*recibo"):
        recibos.verificar(tmp_path)


def test_lote_que_falha_no_redator_fica_failed_no_estado_do_lote(circle, monkeypatch):
    ents = _entregas(circle.store)
    gasto, pasta = _medir(circle, monkeypatch), circle.ctx.data_dir / documentador.KV
    real = circle.ctx.dl.ask_many

    def ask_many(estado, perguntas):
        if len(gasto) == 2:
            raise RuntimeError("Jev fora do ar")
        return real(estado, perguntas)

    monkeypatch.setattr(circle.ctx.dl, "ask_many", ask_many)
    with pytest.raises(RuntimeError):
        documentador.classificar(circle.ctx, ents)
    assert recibos.estado(pasta) == {"tipos-0": ("done", 1), "tipos-1": ("done", 1), "tipos-2": ("failed", 1)}
    assert circle.store.get("documentador_tipos") is None and not (pasta / recibos.CENTRAL).exists()   # nada mesclado
