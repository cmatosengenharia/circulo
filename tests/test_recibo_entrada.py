"""Recibo de entrada idempotente (técnica de dsh-Go, reimplementada): o pedido da caixa com `id:` no cabeçalho é
confirmado na primeira entrega; reenviado com o mesmo ID, só recebe de novo a confirmação com o resultado do primeiro —
sem segundo evento, segundo clone, segunda execução do Developer nem segundo PR."""
from __future__ import annotations

from circulo import caixa, repo_cliente
from test_fabricante import fabrica  # noqa: F401 — fixture do repositório cliente com o Fabricante e o PR falso


def _enviar(dados, nome: str, cabecalho: str, texto: str) -> None:
    (dados / "caixa").mkdir(parents=True, exist_ok=True)
    (dados / "caixa" / nome).write_text(f"---\n{cabecalho}\n---\n{texto}\n", encoding="utf-8")


def _respostas(store) -> list[str]:
    return [r["message"] for r in store.q("SELECT message FROM alerts WHERE kind='resposta' AND message LIKE 'Pedido %' ORDER BY id")]


def test_mesmo_id_enviado_duas_vezes_gera_uma_execucao_e_um_pr_e_a_segunda_resposta_traz_o_resultado(fabrica, tmp_path):  # noqa: F811
    store, fab, reg, dados = fabrica["store"], fabrica["fab"], fabrica["reg"], tmp_path / "dados"
    store.x("UPDATE pedidos_repo SET status='entregue' WHERE id=?", (fabrica["pedido"]["id"],))      # o pedido da fixture sai da fila
    cabecalho = f"projeto: {reg['id']}\nid: ped-2026-0042"

    _enviar(dados, "a.md", cabecalho, "Criar a função subtrair em calc.py")
    caixa.ler(store, dados)
    [pedido] = [p for p in repo_cliente.pedidos(store, reg["id"]) if p["status"] == "aberto"]
    assert caixa.recibo(store, "ped-2026-0042") == {"chave": "ped-2026-0042", "destino": f"repo:{pedido['id']}", "estado": "aberto", "pr": None}

    _enviar(dados, "b.md", cabecalho, "Criar a função subtrair em calc.py")                         # reenviado antes de terminar
    caixa.ler(store, dados)
    assert [p["id"] for p in repo_cliente.pedidos(store, reg["id"]) if p["status"] == "aberto"] == [pedido["id"]]
    assert "aberto" in _respostas(store)[-1] and "ped-2026-0042" in _respostas(store)[-1]

    while fab.run_once()["status"] != "nada":
        pass
    _enviar(dados, "c.md", cabecalho, "Criar a função subtrair em calc.py")                         # reenviado depois de entregue
    caixa.ler(store, dados)
    while fab.run_once()["status"] != "nada":
        pass

    assert len(repo_cliente.pedidos(store, reg["id"])) == 2                                         # o da fixture + 1: nenhum pedido novo
    assert len(fab.agent.chamadas) == 2                                                             # 1 execução: plano + implementação
    assert [branch for branch, _, _ in fabrica["prs"]] == [f"circulo/{pedido['id']}"]               # 1 PR
    pr = f"pr://circulo/{pedido['id']}"
    assert caixa.recibo(store, "ped-2026-0042") == {"chave": "ped-2026-0042", "destino": f"repo:{pedido['id']}", "estado": "entregue", "pr": pr}
    assert "entregue" in _respostas(store)[-1] and pr in _respostas(store)[-1]                      # a 2ª resposta traz o resultado da 1ª
    assert len(_respostas(store)) == 2
    assert not [p for p in (dados / "caixa").iterdir() if p.is_file()]                              # os reenvios foram arquivados
    assert len(list((dados / "caixa" / "lidos").iterdir())) == 3


def test_pedido_do_loop_reenviado_com_o_mesmo_id_nao_vira_segundo_evento_e_ids_diferentes_sim(circle, tmp_path):
    s = circle.store
    _enviar(tmp_path, "a.md", "id: daily-1", "Quero a pauta da daily às 8h, por assunto.")
    [eid] = caixa.ler(s, tmp_path)
    _enviar(tmp_path, "b.md", "id: daily-1", "Quero a pauta da daily às 8h, por assunto.")
    _enviar(tmp_path, "c.md", "id: daily-2", "Quero a pauta da daily às 8h, por assunto.")
    _enviar(tmp_path, "d.md", "de: Ana", "Quero a pauta da daily às 8h, por assunto.")              # sem ID: segue como sempre
    assert len(caixa.ler(s, tmp_path)) == 2
    assert s.one("SELECT COUNT(*) n FROM events WHERE kind='mensagem'")["n"] == 3
    assert caixa.recibo(s, "daily-1") == {"chave": "daily-1", "destino": f"ev:{eid}", "estado": "pending", "pr": None}
    assert caixa.recibo(s, "nunca-enviado") is None
    assert _respostas(s) == [f"Pedido daily-1 já recebido (ev:{eid}): pending."]
