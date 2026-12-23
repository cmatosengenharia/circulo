"""Registro de uso por chamada ao modelo, com custo, num banco separado do principal (técnica do new-api)."""
import sqlite3

import pytest

from circulo import llm_cache, uso
from circulo.llm import PROVEDORES, LLMResult
from circulo.state import Store

PRECOS = {"m-a": {"entrada": 1.0, "saida": 2.0, "cache": 0.1}}
MI = 1_000_000


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(uso, "PRECOS", PRECOS)
    return Store(tmp_path / "circulo.db")


def chamada(entrada=0, saida=0, cache=0, modelo="m-a"):
    return lambda: LLMResult("ok", 0, modelo, entrada=entrada, saida=saida, cache_lido=cache)


def test_tres_chamadas_de_dois_papeis_geram_tres_linhas_e_a_soma_por_pedido_bate(store):
    uso.medir(store, 7, "planejador", "m-a")(chamada(entrada=MI, saida=MI // 2))()
    uso.medir(store, 7, "developer", "m-a")(chamada(entrada=2 * MI, cache=MI))()
    uso.medir(store, 8, "developer", "m-a")(chamada(entrada=MI))()

    linhas = uso.do(store).execute("SELECT pedido_id, papel, modelo, tokens_in, tokens_out, tokens_cache, custo_estimado, "
                                   "duracao_ms, resultado FROM uso ORDER BY id").fetchall()
    assert [(r["pedido_id"], r["papel"], r["resultado"]) for r in linhas] == [
        (7, "planejador", "ok"), (7, "developer", "ok"), (8, "developer", "ok")]
    assert [r["custo_estimado"] for r in linhas] == pytest.approx([2.0, 2.1, 1.0])
    assert all(r["duracao_ms"] >= 0 for r in linhas)

    por_pedido = {p["pedido_id"]: p for p in uso.por_pedido(uso.do(store))}
    assert por_pedido[7]["custo"] == pytest.approx(4.1) and por_pedido[8]["custo"] == pytest.approx(1.0)
    assert por_pedido[7]["chamadas"] == 2 and por_pedido[7]["tokens_in"] == 3 * MI and por_pedido[7]["tokens_cache"] == MI
    assert por_pedido[7]["por_papel"] == pytest.approx({"planejador": 2.0, "developer": 2.1})


def test_a_chamada_que_falha_tambem_grava_uma_linha_e_o_erro_segue(store):
    def quebra():
        raise TimeoutError("provedor fora do ar")

    with pytest.raises(TimeoutError):
        uso.medir(store, 7, "developer", "m-a")(quebra)()

    r = uso.do(store).execute("SELECT pedido_id, papel, tokens_in, custo_estimado, resultado FROM uso").fetchall()
    assert [tuple(x) for x in r] == [(7, "developer", 0, 0.0, "falha: TimeoutError")]
    assert uso.por_pedido(uso.do(store))[0]["falhas"] == 1


def test_modelo_sem_preco_fica_sem_custo_e_o_relatorio_avisa(store):
    uso.medir(store, 7, "developer", "desconhecido")(chamada(entrada=MI, modelo="desconhecido"))()
    p = uso.por_pedido(uso.do(store))[0]
    assert p["custo"] is None and p["sem_preco"] == 1
    assert "pedido #7" in uso.texto([p]) and "1 sem preço" in uso.texto([p])


def test_preco_muda_acima_do_tamanho_de_prompt_da_tabela(monkeypatch):
    monkeypatch.setattr(uso, "PRECOS", {"m": {"entrada": 1.0, "saida": 2.0, "cache": 0.1,
                                              "acima_de": {"tokens": 100, "entrada": 5.0, "saida": 10.0, "cache": 0.5}}})
    assert uso.custo("m", 100, MI, 0) == pytest.approx(2.0001)
    assert uso.custo("m", 90, MI, 11) == pytest.approx(10.00045550)


def test_tabela_de_precos_cobre_os_modelos_padrao_do_provedor_padrao():
    assert {*PROVEDORES["anthropic"][2:]} <= uso.PRECOS.keys()
    assert all(p["entrada"] > 0 and p["saida"] > 0 and p["cache"] > 0 for p in uso.PRECOS.values())


def test_toda_chamada_do_loop_grava_o_uso_num_banco_separado_do_principal(store, tmp_path):
    class LLM:
        def generate(self, **k):
            return LLMResult("texto", 0, k["model"], entrada=MI, saida=MI)

    llm_cache.gerar(store, LLM(), papel="builder", project_id=3, system="s", prompt="p", model="m-a", max_tokens=10)

    sep = sqlite3.connect(tmp_path / "uso.db")
    assert sep.execute("SELECT pedido_id, papel, modelo, custo_estimado FROM uso").fetchall() == [(3, "builder", "m-a", 3.0)]
    assert store.one("SELECT COUNT(*) n FROM sqlite_master WHERE name='uso'")["n"] == 0


def test_comando_uso_mostra_o_custo_de_cada_pedido(store, tmp_path, capsys):
    from circulo.cli import main
    uso.medir(store, 7, "planejador", "m-a")(chamada(entrada=MI, saida=MI // 2))()
    main(["--data", str(tmp_path), "uso"])
    saida = capsys.readouterr().out
    assert "Custo do pedido" in saida and "pedido #7" in saida and "US$ 2,0000" in saida and "planejador" in saida


@pytest.mark.parametrize("base,novo,adota", [
    (2.0, 3.0, False),      # recalculado maior: recusado
    (2.0, 0.0, False),      # zeraria um valor positivo: recusado
    (2.0, 1.0, True),       # menor e positivo: aceito
    (2.0, 2.0, True),
    (0.0, 0.0, True),
    (2.0, None, False),     # modelo reportado sem preço: não há o que adotar
    (None, 1.0, False),     # sem base não dá para provar que não é maior
])
def test_custo_recalculado_so_e_adotado_se_nao_for_maior_nem_zerar_um_valor_positivo(base, novo, adota):
    assert uso.custo_adotavel(base, novo) is adota


def test_modelo_reportado_diferente_do_pedido_grava_os_dois_custos_e_cobra_o_adotavel(store, monkeypatch):
    monkeypatch.setattr(uso, "PRECOS", {**PRECOS, "barato": {"entrada": 0.5, "saida": 1.0, "cache": 0.05},
                                        "caro": {"entrada": 3.0, "saida": 6.0, "cache": 0.3},
                                        "gratis": {"entrada": 0.0, "saida": 0.0, "cache": 0.0}})
    for reportado in ("barato", "caro", "gratis", "sem-preco", "m-a"):
        uso.medir(store, 7, "developer", "m-a")(chamada(entrada=MI, modelo=reportado))()

    linhas = uso.do(store).execute("SELECT modelo, custo_estimado, custo_base, custo_recalculado FROM uso ORDER BY id").fetchall()
    assert [tuple(r) for r in linhas] == [
        ("m-a", 0.5, 1.0, 0.5), ("m-a", 1.0, 1.0, 3.0), ("m-a", 1.0, 1.0, 0.0), ("m-a", 1.0, 1.0, None), ("m-a", 1.0, 1.0, None)]


def test_banco_de_uso_criado_antes_dos_dois_custos_ganha_as_colunas_sem_perder_linhas(tmp_path):
    antigo = sqlite3.connect(tmp_path / "uso.db")
    antigo.execute("CREATE TABLE uso (id INTEGER PRIMARY KEY, pedido_id INTEGER, papel TEXT NOT NULL, modelo TEXT NOT NULL, "
                   "tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL, tokens_cache INTEGER NOT NULL, "
                   "custo_estimado REAL, duracao_ms INTEGER NOT NULL, resultado TEXT NOT NULL, em REAL NOT NULL)")
    antigo.execute("INSERT INTO uso VALUES(1, 7, 'developer', 'm-a', 1, 1, 0, 2.0, 5, 'ok', 1.0)")
    antigo.commit()
    antigo.close()

    r = uso.do(Store(tmp_path / "circulo.db")).execute("SELECT custo_estimado, custo_base, custo_recalculado FROM uso").fetchall()
    assert [tuple(x) for x in r] == [(2.0, None, None)]
