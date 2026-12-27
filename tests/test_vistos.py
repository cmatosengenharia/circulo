"""Deduplicação por chave canônica (técnica de ai-job-search: tools/job_key.py e tools/scrape_state.py): o título com
outra caixa, pontuação, acento ou número de versão/PR é o mesmo pedido, e o repetido sai antes de gastar LLM."""
import json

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
