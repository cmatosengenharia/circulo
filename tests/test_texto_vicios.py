"""Catálogo de vícios de texto de IA (porte de github.com/blader/humanizer): o pontuador separa 20 textos rotulados,
não lê código, comando, YAML, link nem citação, e a regra fraca só soma acompanhada no mesmo parágrafo."""
import pytest

from circulo import developer, texto_vicios
from circulo.state import Store

FECHO = "\nNão verificado / pulado: nada: a suíte cobre o caminho novo"

COM_VICIOS = [
    "Ótima pergunta! O teste falhava porque o cache não era limpo entre os giros.",
    "Corrigi o timeout em loop.py.\n\nEspero ter ajudado! Qualquer dúvida, é só chamar.",
    "O cache não é um detalhe, é o coração do sistema. Vale destacar que ele agora expira em 60 s.",
    "O módulo de cache desempenha um papel crucial na latência do giro.",
    "Mudei o prazo do validador para 90 s e o teste cobre o caso lento.\n\nSimples assim.",
    "Vale destacar que a solução é **robusta** e cobre **cada caso** de borda.",
    "Claro! Aqui está o resumo das mudanças:\n- loop.py: prazo novo",
    "Como um modelo de linguagem, não tenho acesso ao CI, mas o teste local passou.",
    "No cenário atual, o loop precisa de uma solução robusta e abrangente para lidar com falhas.",
    "O resultado? Um pipeline **muito mais rápido** para o time inteiro.",
]

LIMPOS = [
    "Corrige o timeout do validador: `subprocess.run` recebe `timeout=90`.\n\nVerificado: `python -m pytest -q` → 1033 passed.",
    "Exemplo de saída barrada:\n\n```\nÓtima pergunta! Espero ter ajudado.\n```\n\nO portão devolve esse texto ao Developer.",
    'O cliente escreveu "espero ter ajudado" no fim do pedido; o texto entra como dado.',
    "> Ótima pergunta! Vale destacar que isso desempenha um papel crucial.\n\nA mensagem acima veio da issue, sem alteração.",
    "Vale destacar que o teste de regressão roda só em Linux.",
    "O retry é robusto a quedas de rede.\n\nVale notar que o limite é de 3 tentativas.",
    "**Nota:** o prazo mudou de 60 para 90 s.\n\n- **Arquivos:** circulo/loop.py, tests/test_loop.py",
    "Config nova:\n\n```yaml\ndescricao: uma solução robusta e abrangente\n```\n\n    $ circulo doctor --robusto --abrangente\n\n"
    "descricao: vale destacar o papel crucial\nmodo: robusto",
    "Fonte: [Ótima pergunta! Um guia robusto](https://exemplo.com/vale-destacar) e https://exemplo.com/espero-ter-ajudado.",
    "A falha não é do código, é do ambiente: o runner ficou sem disco.\n\nDegrau: 6 — módulo novo, só `re` da stdlib." + FECHO,
]


def test_pontuador_acerta_pelo_menos_18_dos_20_textos_rotulados():
    acertos = sum(texto_vicios.pontuar(t)["score"] > texto_vicios.LIMITE for t in COM_VICIOS) \
        + sum(texto_vicios.pontuar(t)["score"] <= texto_vicios.LIMITE for t in LIMPOS)
    assert acertos >= 18, [(t[:40], texto_vicios.pontuar(t)) for t in COM_VICIOS + LIMPOS]


@pytest.mark.parametrize("texto", [
    "```\nÓtima pergunta! Vale destacar que isso desempenha um papel crucial. Espero ter ajudado!\n```",
    "```python\n# não é um detalhe, é o coração **robusto** do sistema\nprint('Espero ter ajudado')\n```",
    "Rode `echo 'Ótima pergunta! Espero ter ajudado'` antes do push.",
    "    $ git commit -m 'Espero ter ajudado! Vale destacar o papel crucial'",
])
def test_zero_achado_em_bloco_de_codigo_e_comando(texto):
    assert texto_vicios.pontuar(texto) == {"score": 0, "achados": []}


def test_regra_fraca_so_soma_com_outra_regra_no_mesmo_paragrafo():
    assert texto_vicios.pontuar("Vale destacar que o limite é 3.") == {"score": 0, "achados": []}
    assert texto_vicios.pontuar("Vale destacar que o limite é 3.\n\nA saída é robusta.")["score"] == 0
    juntos = texto_vicios.pontuar("Vale destacar que o limite é 3 e a saída é robusta.")
    assert juntos["score"] == 2 and {a["regra"] for a in juntos["achados"]} == {"vale_destacar", "vocabulario_inflado"}
    forte = texto_vicios.pontuar("Espero ter ajudado!")
    assert forte["score"] > texto_vicios.LIMITE
    assert forte["achados"] == [{"regra": "despedida_servical", "grupo": "residuo_chat", "peso": "forte",
                                 "trecho": "Espero ter ajudado"}]


def test_catalogo_tem_os_seis_grupos_e_cada_regra_tem_peso():
    assert {r.grupo for r in texto_vicios.REGRAS} == {"encenar", "ritmo", "inflacao", "formatacao", "residuo_chat",
                                                      "leitor_errado"}
    assert {r.peso for r in texto_vicios.REGRAS} == {"forte", "fraco"}
    assert len({r.id for r in texto_vicios.REGRAS}) == len(texto_vicios.REGRAS)


def test_resposta_com_vicios_volta_ao_developer_com_a_lista_de_achados():
    """Acima do limite a resposta ganha 1 turno com os achados; a limpa passa direto; a reescrita que perde o fecho é
    descartada (estilo não barra o PR)."""
    pedidos = []

    def pedir(prompt):
        pedidos.append(prompt)
        return "Mudou app.py." + FECHO

    ok, _, corrigida = developer.corrigir_fecho("Ótima pergunta! Mudou app.py. Espero ter ajudado!" + FECHO, pedir)
    assert ok and corrigida == "Mudou app.py." + FECHO and len(pedidos) == 1
    assert "abertura_elogio" in pedidos[0] and "despedida_servical" in pedidos[0] and "Espero ter ajudado" in pedidos[0]

    assert developer.corrigir_fecho("Mudou app.py." + FECHO, pedir)[2] == "Mudou app.py." + FECHO and len(pedidos) == 1

    viciada = "Mudou app.py. Espero ter ajudado!" + FECHO
    assert developer.corrigir_fecho(viciada, lambda p: "Mudou app.py.") == (True, "nada: a suíte cobre o caminho novo", viciada)


class GH:
    def create_pr(self, head, base, title, body):
        return 7 if "ajudado" in body else 8


def test_abrir_pr_grava_o_score_do_corpo_e_a_fracao_acima_do_limite():
    store = Store(":memory:")
    gh = developer.GitHubComConvencoes(GH(), store)
    gh.create_pr("circulo/fix-1-a", "main", "A", "Mudou app.py.\n\nEspero ter ajudado!" + FECHO)
    gh.create_pr("circulo/fix-2-b", "main", "B", "Mudou app.py." + FECHO)
    reg = store.get(texto_vicios.REGISTRO)
    assert reg["7"]["score"] > texto_vicios.LIMITE and reg["7"]["regras"] == ["despedida_servical"]
    assert reg["8"]["score"] == 0
    assert texto_vicios.ler(store) == {"prs": 2, "acima": 1, "fracao": 0.5, "limite": texto_vicios.LIMITE}
