"""Mescla da memória por data de atualização (NextChat `mergeWithUpdate`/`createPersistStore`): as lições se unem pelo
id estável, vence a de maior `atualizado_em` (desempate determinístico), e um JSON de versão antiga passa pela migração."""
import json

from circulo.memoria_sync import VERSAO, exportar, importar, mesclar_memoria


def _l(i, t, **kw):
    return {"id": i, "atualizado_em": t, "descricao": f"{i}@{t}", **kw}


def _doc(*licoes):
    return {"versao": VERSAO, "licoes": sorted(licoes, key=lambda x: x["id"])}


A = _doc(_l("a:x", 1.0), _l("a:y", 5.0), _l("c:empate", 3.0, descricao="lado a"))
B = _doc(_l("a:y", 9.0), _l("b:z", 2.0), _l("c:empate", 3.0, descricao="lado b"))


def test_mesclar_e_comutativa_e_idempotente():
    assert mesclar_memoria(A, B) == mesclar_memoria(B, A)
    assert mesclar_memoria(A, A) == A


def test_uniao_sem_duplicar_e_vence_a_mais_recente():
    m = {x["id"]: x for x in mesclar_memoria(A, B)["licoes"]}
    assert sorted(m) == ["a:x", "a:y", "b:z", "c:empate"]
    assert m["a:y"]["atualizado_em"] == 9.0


def _licao(circle, assinatura, descricao):
    lic = circle.licoes.verificar("planejador:saida", False, motivo=descricao, assinatura=assinatura)
    return lic["id"]


def test_exportar_importar_entre_dois_bancos_fica_com_a_edicao_mais_recente(circle, tmp_path):
    lid = _licao(circle, "planejador:x", "sem JSON")
    circle.store.x("UPDATE licoes SET prevencao='antiga', updated_at=100 WHERE id=?", (lid,))
    doc = exportar(circle.store)
    assert doc["versao"] == VERSAO and [x["id"] for x in doc["licoes"]] == ["planejador:x"]
    doc["licoes"][0].update(prevencao="nova", atualizado_em=200)
    doc["licoes"].append({**doc["licoes"][0], "id": "remoto:so_la", "prevencao": "do outro repo"})
    arq = tmp_path / "memoria.json"
    arq.write_text(json.dumps(doc))
    importar(circle.store, json.loads(arq.read_text()))
    importar(circle.store, json.loads(arq.read_text()))
    rows = {r["assinatura"]: r["prevencao"] for r in circle.store.q("SELECT assinatura, prevencao FROM licoes")}
    assert rows == {"planejador:x": "nova", "remoto:so_la": "do outro repo"}
    circle.store.x("UPDATE licoes SET prevencao='local mais nova', updated_at=300 WHERE assinatura='planejador:x'")
    importar(circle.store, doc)
    assert circle.store.one("SELECT prevencao FROM licoes WHERE assinatura='planejador:x'")["prevencao"] == "local mais nova"


def test_json_de_versao_antiga_passa_pela_migracao(circle):
    _licao(circle, "planejador:x", "sem JSON")
    atual = exportar(circle.store)["licoes"][0]
    v1 = {k: v for k, v in atual.items() if k not in ("id", "atualizado_em")}
    v1.update(assinatura="antigo:v1", updated_at=50.0, prevencao="veio da v1")
    importar(circle.store, {"versao": 1, "licoes": [v1]})
    r = circle.store.one("SELECT prevencao, updated_at FROM licoes WHERE assinatura='antigo:v1'")
    assert (r["prevencao"], r["updated_at"]) == ("veio da v1", 50.0)
