"""Poda progressiva de saídas antigas de ferramenta (contextPruning da LibreChat): corte suave, depois limpeza total."""
from circulo.condensador import MIN_PODAVEL, comprimir_historico, podar_saidas_antigas
from circulo.llm import LLMResult
from circulo.state import Store

GRANDE = 60_000


def _historico(rodadas: int, pequenas: tuple = ()) -> list[dict]:
    """Pedido + `rodadas` pares (assistente pede a ferramenta, a saída volta como mensagem do usuário)."""
    msgs = [{"role": "user", "content": "pedido"}]
    for n in range(rodadas):
        saida = f"ok {n}" if n in pequenas else f"inicio {n}\n" + "x" * GRANDE + f"\nfim {n}"
        msgs += [{"role": "assistant", "content": f"chamada {n}"}, {"role": "user", "content": saida}]
    return msgs


def _tokens(msgs: list[dict]) -> int:
    return sum(len(m["content"]) for m in msgs) // 4


def test_20_rodadas_de_60k_caem_abaixo_do_orcamento_sem_tocar_nas_3_ultimas_nem_nas_pequenas():
    msgs, orcamento = _historico(20, pequenas=(2, 9)), 100_000
    copia = [dict(m) for m in msgs]
    saida = podar_saidas_antigas(msgs, orcamento)
    assert _tokens(msgs) > orcamento > _tokens(saida)
    assert msgs == copia                                             # pura: a entrada não muda
    assert saida[-6:] == msgs[-6:]                                   # as 3 últimas rodadas do assistente e suas saídas
    assert [m for m in saida if m["role"] == "assistant"] == [m for m in msgs if m["role"] == "assistant"]
    assert saida[0] == msgs[0] and saida[6] == msgs[6] and saida[20] == msgs[20]   # pedido e saídas pequenas
    assert saida[2]["content"] == f"[saída removida: {len(msgs[2]['content'])} chars]"


def test_entre_30_e_50_por_cento_do_orcamento_a_saida_antiga_fica_com_cabeca_e_cauda():
    msgs = _historico(8)
    orcamento = _tokens(msgs) * 100 // 40
    saida = podar_saidas_antigas(msgs, orcamento)
    assert saida[-6:] == msgs[-6:]
    for antes, depois in zip(msgs[2:-6:2], saida[2:-6:2], strict=True):
        texto = depois["content"]
        assert len(texto) < MIN_PODAVEL // 2 and "removida" not in texto
        assert texto.startswith(antes["content"][:9]) and texto.endswith(antes["content"][-6:])


def test_abaixo_de_30_por_cento_do_orcamento_nada_e_podado():
    msgs = _historico(8)
    assert podar_saidas_antigas(msgs, _tokens(msgs) * 4) == msgs


class _Barato:
    def __init__(self, falha: bool = False):
        self.falha, self.prompts = falha, []

    def generate(self, *, system, prompt, model, max_tokens):
        self.prompts.append(prompt)
        if self.falha:
            raise RuntimeError("provedor fora do ar")
        return LLMResult(text="resumo: rodou os testes", tokens=10, model=model)


def test_o_historico_e_podado_antes_do_resumo_das_mensagens_antigas():
    msgs, llm, store = _historico(20), _Barato(), Store()
    saida = comprimir_historico(msgs, limite=60_000, llm=llm, store=store)
    assert len(llm.prompts) == 1 and len(llm.prompts[0]) < 2 * GRANDE     # o resumidor já recebe as saídas podadas
    assert "[saída removida: " in llm.prompts[0]
    assert saida[:2] == msgs[:2] and saida[2]["content"].startswith("[saída removida: ")
    assert saida[-3:] == msgs[-3:] and len(saida) == 7
    assert store.get("compressao_historico")["original"] == msgs         # o kv guarda o histórico sem poda


def test_resumo_falho_devolve_o_historico_intacto_sem_a_poda():
    msgs, llm = _historico(20), _Barato(falha=True)
    assert comprimir_historico(msgs, limite=60_000, llm=llm, store=Store()) == msgs and len(llm.prompts) == 1
