"""Memória de sessão incremental pré-construída (claude-cookbooks, misc/session_memory_compaction.ipynb): o resumo vivo
é criado e atualizado em segundo plano e, ao estourar o contexto, a compactação usa o que já está pronto."""
import json
import subprocess
import threading
from types import SimpleNamespace

from circulo import sessao_memoria
from circulo.reparo import AgenteQueCompacta
from circulo.self_dev import ClaudeCodeAgent
from circulo.sessao_memoria import SECOES, SessaoMemoria

ESTOURO = {"ok": False, "tokens": 10, "log": '{"type":"result","is_error":true,"result":"Prompt is too long"}'}


class Falso:
    """Cliente falso: guarda (memória anterior, mensagens novas) de cada chamada e devolve a memória inteira numerada."""

    def __init__(self):
        self.chamadas, self.solto = [], threading.Event()
        self.solto.set()

    def __call__(self, memoria, novas):
        self.chamadas.append((memoria, novas))
        n = len(self.chamadas)
        self.solto.wait(5)
        return "\n".join(f"## {s}\nv{n}" for s in SECOES)


def _fala(m, texto, tokens):
    m.mensagens.append({"role": "assistant", "content": texto})
    t = m.apos_resposta(tokens)
    if t:
        t.join(5)
    return t


def test_resumo_nasce_ao_passar_de_7500_tokens_em_md_do_pedido_com_as_secoes_fixas(tmp_path):
    cliente, arquivo = Falso(), tmp_path / "sessao_memoria.md"
    m = SessaoMemoria(arquivo, cliente)
    assert _fala(m, "li o pedido", 7499) is None and not arquivo.exists() and m.compactar() is None
    assert _fala(m, "editei a.py", 7500) is not None
    assert cliente.chamadas == [("", "assistant: li o pedido\n\nassistant: editei a.py")]
    assert arquivo.read_text(encoding="utf-8") == m.resumo and all(f"## {s}" in m.resumo for s in SECOES)


def test_so_atualiza_apos_2000_tokens_novos_e_manda_so_as_mensagens_novas(tmp_path):
    cliente = Falso()
    m = SessaoMemoria(tmp_path / "sessao_memoria.md", cliente)
    _fala(m, "um", 7500)
    assert _fala(m, "dois", 9499) is None and len(cliente.chamadas) == 1
    assert _fala(m, "três", 9500) is not None
    assert cliente.chamadas[1] == ("\n".join(f"## {s}\nv1" for s in SECOES), "assistant: dois\n\nassistant: três")
    assert "v2" in m.resumo and "v1" not in m.resumo


def test_uma_thread_por_vez_e_atualizacao_com_geracao_velha_e_descartada(tmp_path):
    cliente, arquivo = Falso(), tmp_path / "sessao_memoria.md"
    m = SessaoMemoria(arquivo, cliente)
    _fala(m, "um", 7500)
    cliente.solto.clear()
    m.mensagens.append({"role": "assistant", "content": "dois"})
    lenta = m.apos_resposta(9500)
    m.mensagens.append({"role": "assistant", "content": "três"})
    assert lenta.daemon and m.apos_resposta(12000) is None
    compactado = m.compactar()
    cliente.solto.set()
    lenta.join(5)
    assert len(cliente.chamadas) == 2 and "v1" in m.resumo and "v2" not in arquivo.read_text(encoding="utf-8")
    assert [x["content"] for x in compactado[1:]] == ["dois", "três"] and m.mensagens == compactado


def test_compactar_usa_o_resumo_pronto_sem_chamar_o_cliente_e_mantem_as_mensagens_apos_o_indice(tmp_path):
    cliente = Falso()
    m = SessaoMemoria(tmp_path / "sessao_memoria.md", cliente)
    _fala(m, "um", 7500)
    _fala(m, "dois", 8000)
    m.mensagens.append({"role": "user", "content": [{"type": "tool_result", "content": "x" * 4 * sessao_memoria.CONTEXT_LIMIT}]})
    _fala(m, "três", 8100)
    curto = m.compactar()
    assert len(cliente.chamadas) == 1
    assert curto[0]["content"].endswith(m.resumo) and [x["content"] for x in curto[1:]] == ["três"]


def test_metrica_a_compactacao_com_resumo_pronto_e_mais_rapida_que_a_geracao_sincrona(monkeypatch, tmp_path):
    relogio = [0.0]
    monkeypatch.setattr(sessao_memoria, "time", SimpleNamespace(monotonic=lambda: relogio[0]))
    cliente = Falso()

    def modelo_lento(memoria, novas):
        relogio[0] += 3.0
        return cliente(memoria, novas)

    m = SessaoMemoria(tmp_path / "sessao_memoria.md", modelo_lento)
    assert m.latencia() is None
    _fala(m, "um", 7500)
    m.compactar()
    assert m.latencia() == {"compactacao_ms": 0, "geracao_sincrona_ms": 3000}
    assert m.latencia()["compactacao_ms"] < m.latencia()["geracao_sincrona_ms"]


def test_stream_do_claude_code_conta_entrada_cache_e_saida_e_alimenta_a_memoria(tmp_path):
    agente = AgenteQueCompacta()
    agente.memoria = m = SessaoMemoria(tmp_path / "sessao_memoria.md", Falso())
    uso = {"input_tokens": 500, "cache_read_input_tokens": 6000, "cache_creation_input_tokens": 900, "output_tokens": 100}
    linhas = ["não é json\n",
              json.dumps({"type": "user", "message": {"role": "user", "content": "saída da ferramenta"}}) + "\n",
              json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "feito"}], "usage": uso}}) + "\n",
              json.dumps({"type": "result", "result": "ok"}) + "\n"]
    data, _bruto = agente._acompanhar(SimpleNamespace(stdout=linhas, stderr=None, wait=lambda: 0, kill=lambda: None))
    m.thread.join(5)
    assert data["result"] == "ok" and [x["role"] for x in m.mensagens] == ["user", "assistant"] and "v1" in m.resumo


def test_no_estouro_a_repeticao_do_developer_comeca_com_a_memoria_pronta(monkeypatch, tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    cliente, chamadas = Falso(), []

    def run(self, task, workdir, sessao=None, ferramentas=None):
        chamadas.append(task)
        if len(chamadas) == 1:
            _fala(self.memoria, "editei circulo_x.py", 8000)
            self.memoria.mensagens.append({"role": "assistant", "content": "rodando os testes"})
            return dict(ESTOURO)
        return {"ok": True, "tokens": 5, "log": "feito"}

    monkeypatch.setattr(ClaudeCodeAgent, "run", run)
    out = AgenteQueCompacta(resumir=cliente).run("Tarefa: na verdade o teste falha em `tests/test_x.py`\n", tmp_path, sessao="sess-1")
    assert out["ok"] and out["compactado"] is True and len(cliente.chamadas) == 1
    assert "<memoria>" in chamadas[1] and "## Em andamento\nv1" in chamadas[1] and "assistant: rodando os testes" in chamadas[1]
    assert chamadas[1].index("</memoria>") < chamadas[1].index("Tarefa:")
    assert "v1" in (tmp_path / ".git" / "sessao_memoria.md").read_text(encoding="utf-8")
    assert out["latencia_compactacao"]["compactacao_ms"] <= out["latencia_compactacao"]["geracao_sincrona_ms"]
    assert "memória de sessão: compactação em " in out["log"] and "geração síncrona do resumo levou " in out["log"]
