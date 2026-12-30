"""Deduplicação por chave canônica (técnica de ai-job-search: tools/job_key.py e tools/scrape_state.py): o título com
outra caixa, pontuação, acento ou número de versão/PR é o mesmo pedido, e o repetido sai antes de gastar LLM."""
import json

import pytest

from circulo import mercado, vistos

from test_insistencia import _LLM


def test_variantes_do_mesmo_titulo_geram_a_mesma_chave():
    k = vistos.chave_canonica("Portar cache de prompt")
    assert k == "portar cache de prompt"
    for variante in ("Portar Cache de Prompt!", "Portár cachê de prompt", "  portar   cache de prompt. ",
                     "Portar cache de prompt v1.2.0 (#523)", "PR #519: Portar cache de prompt"):
        assert vistos.chave_canonica(variante) == k
    assert vistos.chave_canonica("Portar cache de resposta") != k
    assert vistos.chave_canonica("Custo de 1.200 tokens") != vistos.chave_canonica("Custo de 3.400 tokens")   # número não é versão
    assert vistos.chave_canonica("Meta de 2.5 PRs por dia") == "meta de 2 5 prs por dia"
    assert vistos.chave_canonica("Portar cache de prompt", repo="x/y") != k              # o mesmo título noutro repositório
    assert vistos.chave_canonica("", url="https://github.com/X/Y") == vistos.chave_canonica("", url="https://github.com/x/y/")


def test_select_devolve_so_o_novo_e_store_guarda_o_aceito_com_status(tmp_path):
    lista = [{"titulo": "Portar cache de prompt"}, {"titulo": "Portar Cache de Prompt!"}]
    assert vistos.select(tmp_path, lista) == lista[:1]                                   # o repetido dentro da própria lista
    vistos.store(tmp_path, lista[:1], "pendente")
    assert vistos.select(tmp_path, lista) == []
    novo = {"titulo": "Portar fila de retentativa", "url": "https://github.com/x/y"}
    assert vistos.select(tmp_path, [*lista, novo]) == [novo]
    chamadas = []                                                                        # a LLM (mock) só recebe o que o select devolve
    for c in vistos.select(tmp_path, lista):
        chamadas.append(c)
    assert chamadas == []
    historico = json.loads((tmp_path / vistos.ARQUIVO).read_text(encoding="utf-8"))
    assert historico == {"portar cache de prompt": {"titulo": "Portar cache de prompt", "status": "pendente"}}


def test_tecnica_repetida_do_pesquisador_nao_vira_segundo_item(circle):
    s = circle.store
    s.x("UPDATE roadmap SET status='feito'")
    s.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) VALUES('Portar fila de retentativa (#12)','d','loop','feito','e',99,0,0)")

    def estudo(*titulos):
        circle.ctx.dl.llm = _LLM(json.dumps({"perguntas": [], "itens": [{"titulo": t, "detalhe": "lá: a.py; aqui: b.py"} for t in titulos]}))
        return mercado.estudar_repositorio(circle.ctx)["itens"]

    assert len(estudo("Portar cache de prompt", "Portar Fila de Retentativa!")) == 1     # o segundo já está no backlog
    assert estudo("Portar Cache de Prompt!", "Portár cache de prompt v2.1") == []
    assert s.one("SELECT COUNT(*) n FROM roadmap WHERE origem='referencia'")["n"] == 1
    historico = json.loads((circle.ctx.data_dir / vistos.ARQUIVO).read_text(encoding="utf-8"))
    assert historico["portar cache de prompt"]["status"] == "pendente" and historico["portar fila de retentativa"]["status"] == "feito"


def test_pergunta_repetida_do_questionador_nao_vira_modelo_de_novo(circle):
    from circulo.perguntas import gerar
    s = circle.store
    s.x("INSERT INTO perguntas_modelo(persona,texto,metrica,origem,ativo,created_at) VALUES('cetico','Quanto custa cada PR do loop?','tokens_por_pr','gerada',1,0)")

    class Questionador:
        def complete(self, system, prompt, max_tokens):
            return json.dumps({"perguntas": [{"persona": "cetico", "metrica": "tokens_por_pr", "texto": t}
                                             for t in ("Quanto custa cada PR do loop", "QUANTO CUSTA CADA PR DO LOOP?!", "Onde o loop gasta sem PR?")]}), 500

    circle.ctx.dl.llm = Questionador()
    ids = gerar(circle.ctx)
    assert [s.one("SELECT texto FROM perguntas_modelo WHERE id=?", (i,))["texto"] for i in ids] == ["Onde o loop gasta sem PR?"]


_BASE = {"titulo": "Portar cache de prompt", "status": "pendente", "prioridade": 1}


@pytest.mark.parametrize("a, b, motivo", [
    ({"pedido_id": 7}, {"pedido_id": 9}, "IDs de pedido diferentes"),
    ({"status": "em_andamento"}, {}, "estado avançado (em_andamento)"),
    ({}, {"status": "mergeado"}, "estado avançado (mergeado)"),
    ({}, {"titulo": "Portar cache de prompt v2 (#523)"}, "títulos diferentes"),
])
def test_veto_mantem_os_dois_itens_de_mesma_chave_e_avisa_o_motivo(tmp_path, caplog, a, b, motivo):
    """Técnica de career-ops (dedup-tracker.mjs, roleMatch): mesma chave canônica só funde se nenhum veto disparar."""
    a, b = {**_BASE, "id": 1, **a}, {**_BASE, "id": 2, **b}
    assert vistos.chave_canonica(a["titulo"]) == vistos.chave_canonica(b["titulo"])
    ok, por_que = vistos.pode_fundir(a, b)
    assert not ok and por_que.startswith(motivo)
    with caplog.at_level("WARNING", logger="circulo.vistos"):
        plano = vistos.fundir(tmp_path, [a, b])
    assert plano["itens"] == [a, b] and plano["fundidos"] == []
    assert [v["motivo"] for v in plano["avisos"]] == [por_que] and motivo in caplog.text


def test_identicos_sao_fundidos_e_fica_o_de_maior_prioridade_com_as_notas_do_outro(tmp_path):
    menor, maior = {**_BASE, "id": 1, "notas": "veio do estudo"}, {**_BASE, "id": 2, "titulo": "  portar CACHE de   prompt", "prioridade": 5}
    assert vistos.pode_fundir(menor, maior) == (True, "")
    plano = vistos.fundir(tmp_path, [menor, maior, {"titulo": "Portar fila de retentativa"}])
    assert [i.get("id") for i in plano["itens"]] == [2, None] and plano["avisos"] == []
    assert plano["fundidos"] == [{"mantido": 2, "descartado": 1}]
    assert plano["itens"][0]["notas"] == "fundido com #1: veio do estudo"
    historico = json.loads((tmp_path / vistos.ARQUIVO).read_text(encoding="utf-8"))
    assert historico["portar cache de prompt"] == {"titulo": maior["titulo"], "status": "pendente", "notas": "fundido com #1: veio do estudo"}
    assert historico["portar fila de retentativa"] == {"titulo": "Portar fila de retentativa", "status": "pendente"}


def test_dry_run_devolve_o_plano_e_nao_altera_o_arquivo(tmp_path):
    itens = [{**_BASE, "id": 1}, {**_BASE, "id": 2, "prioridade": 5}]
    assert vistos.fundir(tmp_path, itens, dry_run=True)["fundidos"] == [{"mantido": 2, "descartado": 1}]
    assert not (tmp_path / vistos.ARQUIVO).exists()
    vistos.store(tmp_path, [{"titulo": "Outro item"}])
    antes = (tmp_path / vistos.ARQUIVO).read_bytes()
    assert vistos.fundir(tmp_path, itens, dry_run=True) == vistos.fundir(tmp_path, itens)
    assert (tmp_path / vistos.ARQUIVO).read_bytes() != antes
    antes = (tmp_path / vistos.ARQUIVO).read_bytes()
    vistos.fundir(tmp_path, [{**_BASE, "id": 3, "status": "feito"}], dry_run=True)
    assert (tmp_path / vistos.ARQUIVO).read_bytes() == antes


def test_item_em_andamento_nao_perde_o_lugar_no_historico_para_o_repetido_pendente(circle, caplog):
    s = circle.store
    for status in ("em_andamento", "pendente"):
        s.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) VALUES('Portar cache de prompt','d','loop',?,'e',99,0,0)", (status,))
    circle.ctx.dl.llm = _LLM(json.dumps({"perguntas": [], "itens": [{"titulo": "Portar Cache de Prompt!", "detalhe": "lá: a.py; aqui: b.py"}]}))
    with caplog.at_level("WARNING", logger="circulo.vistos"):
        assert mercado.estudar_repositorio(circle.ctx)["itens"] == []
    assert json.loads((circle.ctx.data_dir / vistos.ARQUIVO).read_text(encoding="utf-8"))["portar cache de prompt"]["status"] == "em_andamento"
    assert "estado avançado (em_andamento)" in caplog.text
