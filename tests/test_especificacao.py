"""Especificação por parte antes da construção (porte do ai-website-cloner-template): o item grande que o fatiador
divide só vira sub-itens se cada parte tem a especificação de campos fixos, gravada em `specs/<item>/<parte>.md`.

Parte sem critério de aceite volta ao Planejador com o motivo, sem chamar o Developer; o PR lista a especificação."""
from pathlib import Path

import pytest

from circulo import especificacao, fatiador
from circulo.developer import GitHubComConvencoes

from test_fatiador import falhar, preparar, preparar_60, subs
from test_self_dev import repo  # noqa: F401 — fixture do repositório

CORPO = "Correção automática.\n\nArquivos: circulo/a.py\n\n## Não verificado / pulado\n\nnada: só um teste."


class PlanejadorSemCriterio:
    """Divide sempre em partes sem o teste que prova: nenhuma dá uma especificação válida."""

    def __init__(self):
        self.erros = []

    def dividir(self, item, erro):
        self.erros.append(erro)
        return [{"titulo": "Parte A", "detalhe": "em circulo/a.py, contar as falhas", "teste": ""},
                {"titulo": "Parte B", "detalhe": "em circulo/b.py, criar os sub-itens", "teste": "tests/test_b.py"}]


class GH:
    def __init__(self):
        self.corpos = []

    def create_pr(self, head, base, title, body):
        self.corpos.append(body)
        return 9


def test_validador_rejeita_especificacao_sem_criterio_de_aceite():
    parte = {"titulo": "Parte A", "detalhe": "em circulo/a.py, contar as falhas", "teste": "tests/test_a.py"}
    texto = especificacao.montar(parte)
    assert especificacao.validar(texto) == ""
    assert [linha.split(":")[0] for linha in texto.splitlines()] == list(especificacao.CAMPOS)
    assert "Arquivos permitidos: circulo/a.py, tests/test_a.py" in texto
    assert "critério de aceite" in especificacao.validar(texto.replace("Critério de aceite: tests/test_a.py", "Critério de aceite:"))
    with pytest.raises(ValueError, match="critério de aceite"):
        especificacao.montar({**parte, "teste": " "})


def test_item_grande_sem_especificacao_valida_volta_ao_planejador_sem_chamar_o_developer(circle, repo):  # noqa: F811
    item, dev, agent, _ = preparar(circle, repo)
    falhar(circle, item, n=3)
    plan = PlanejadorSemCriterio()
    assert fatiador.proximo(circle.ctx, dev, plan) is None                    # o Developer não recebe nada
    assert len(plan.erros) == 2 and "critério de aceite" in plan.erros[1]     # voltou ao Planejador, com o motivo
    assert subs(circle, item) == [] and agent.tasks == []
    assert circle.store.one("SELECT status FROM roadmap WHERE id=?", (item,))["status"] == "pendente"
    assert not (Path(circle.store.path).parent / "specs").exists()


def test_cada_parte_ganha_o_arquivo_e_o_developer_recebe_so_a_especificacao_da_sua(circle, repo):  # noqa: F811
    item, dev, agent, _ = preparar_60(circle, repo)
    alvo = fatiador.proximo(circle.ctx, dev, circle.planejador)
    partes = subs(circle, item)
    pasta = Path(circle.store.path).parent
    for p in partes:
        texto = (pasta / "specs" / str(item) / f"{p['id']}.md").read_text(encoding="utf-8")
        assert especificacao.validar(texto) == "" and p["detalhe"].startswith(texto)
    assert alvo == partes[0]["id"]
    assert "Arquivos permitidos: circulo/planejador.py, tests/test_planejador.py" in partes[0]["detalhe"]
    assert "circulo/features.py" not in partes[0]["detalhe"]
    circle._run_idle_task("corrigir_codigo")
    assert "Critério de aceite: tests/test_planejador.py" in agent.tasks[0] and "circulo/features.py" not in agent.tasks[0].split("Memória do time")[0]


def test_metrica_merge_sem_conserto_dos_itens_grandes_antes_e_depois_da_especificacao(circle, repo):  # noqa: F811
    """Métrica do item: merge_sem_conserto não cai nos itens grandes (PRs mergeados de sub-itens), antes x depois."""
    item, dev, _, _ = preparar_60(circle, repo)
    fatiador.proximo(circle.ctx, dev, circle.planejador)
    a, b = (p["id"] for p in subs(circle, item)[:2])
    s = circle.store

    def pr(numero, item_id, consertos, quando, status="mergeado"):
        s.x("INSERT INTO prs(number,project_id,titulo,branch,status,item_id,consertos,created_at,updated_at) "
            "VALUES(?,2,'T',?,?,?,?,?,?)", (numero, f"circulo/fix-{numero}", status, item_id, consertos, quando, quando))
    assert especificacao.medir(s, 100.0)["ok"] is None                       # sem PRs dos dois lados não há veredito
    pr(1, a, 1, 50.0)
    pr(2, b, 0, 60.0)
    pr(3, a, 0, 150.0)
    pr(4, item, 3, 160.0)                                                    # o pai não é sub-item: fora da conta
    pr(5, b, 2, 170.0, status="fechado")                                     # não mergeado: fora da conta
    m = especificacao.medir(s, 100.0)
    assert m == {"antes": {"prs": 2, "merge_sem_conserto": 0.5}, "depois": {"prs": 1, "merge_sem_conserto": 1.0}, "ok": True}
    pr(6, b, 2, 180.0)
    pr(7, b, 1, 190.0)
    assert especificacao.medir(s, 100.0)["depois"]["merge_sem_conserto"] == 0.33 and not especificacao.medir(s, 100.0)["ok"]


def test_pr_do_sub_item_lista_a_especificacao_usada(circle, repo):  # noqa: F811
    item, dev, _, _ = preparar_60(circle, repo)
    sub = fatiador.proximo(circle.ctx, dev, circle.planejador)
    gh = GH()
    GitHubComConvencoes(gh, circle.store).create_pr(f"circulo/fix-{sub}-x", "main", "T", CORPO)
    assert f"Especificação usada: specs/{item}/{sub}.md" in gh.corpos[0]
    GitHubComConvencoes(gh, circle.store).create_pr(f"circulo/fix-{item}-x", "main", "T", CORPO)
    assert "Especificação usada" not in gh.corpos[1]
