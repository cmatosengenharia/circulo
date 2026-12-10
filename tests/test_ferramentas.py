"""Ciclo de chamada de ferramenta com liga/desliga por servidor, portado do MCP do NextChat (app/mcp/actions.ts).

O modelo responde com um bloco ```json:mcp:<servidor>; o ciclo executa só ferramentas de servidores habilitados e
para agentes permitidos, devolve o resultado como nova mensagem e para no limite de voltas. Recusa e execução viram
linhas da trilha `intencoes` (o console da Central de confiança)."""
import json

import pytest

from circulo import ferramentas
from circulo.state import Store

CONFIG = {"arquivos": {"habilitado": True, "agentes_permitidos": ["developer"]},
          "web": {"habilitado": False, "agentes_permitidos": ["developer"]}}
SERVIDORES = {"arquivos": {"ler": lambda caminho: f"conteúdo de {caminho}"}, "web": {"buscar": lambda q: "nunca"}}


def bloco(servidor: str, nome: str, **args) -> str:
    return f"vou usar\n```json:mcp:{servidor}\n{json.dumps({'name': nome, 'arguments': args})}\n```"


def trilha(store):
    return [dict(r) for r in store.q("SELECT tipo, ator, acao, motivo, entradas FROM intencoes ORDER BY seq")]


def test_servidor_desligado_e_recusado_e_registrado():
    store = Store()
    r = ferramentas.executar_chamada(store, bloco("web", "buscar", q="x"), CONFIG, SERVIDORES, agente="developer")
    assert r["ok"] is False and "desligado" in r["motivo"]
    t = trilha(store)
    assert [x["tipo"] for x in t] == ["intencao", "resultado"]
    assert t[0]["acao"] == "ferramenta:web/buscar" and t[1]["motivo"] == "falhou"
    assert "desligado" in json.loads(t[1]["entradas"])["detalhe"]


def test_agente_fora_da_lista_e_recusado():
    store = Store()
    r = ferramentas.executar_chamada(store, bloco("arquivos", "ler", caminho="a.py"), CONFIG, SERVIDORES, agente="estudo")
    assert r["ok"] is False and "estudo" in r["motivo"]
    assert trilha(store)[-1]["motivo"] == "falhou"


def test_chamada_valida_devolve_o_resultado_ao_agente():
    store = Store()
    vistas = []

    def modelo(mensagens):
        vistas.append(list(mensagens))
        return bloco("arquivos", "ler", caminho="a.py") if len(mensagens) == 1 else "pronto"

    assert ferramentas.ciclo(store, "developer", modelo, "leia a.py", CONFIG, SERVIDORES) == "pronto"
    assert "conteúdo de a.py" in vistas[1][-1]["content"]
    assert [x["motivo"] for x in trilha(store) if x["tipo"] == "resultado"] == ["ok"]


def test_mais_voltas_que_o_limite_encerra_com_erro_explicito():
    store = Store()
    with pytest.raises(RuntimeError, match="limite de 3 voltas"):
        ferramentas.ciclo(store, "developer", lambda m: bloco("arquivos", "ler", caminho="a.py"), "loop", CONFIG,
                          SERVIDORES, limite=3)
    assert trilha(store)[-1]["acao"] == "ferramenta:limite"


def test_config_ausente_desliga_tudo(tmp_path):
    assert ferramentas.ler(tmp_path / "ferramentas.json") == {}
    (tmp_path / "ferramentas.json").write_text(json.dumps(CONFIG))
    assert ferramentas.ler(tmp_path / "ferramentas.json") == CONFIG
