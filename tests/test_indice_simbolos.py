from circulo.indice_simbolos import extrair_simbolos, verificar_perda

FONTE = (
    "def soma(a, b):\n    return a + b\n\n\n"
    "class Conta:\n    def saldo(self):\n        return 0\n\n"
    "    async def extrato(self):\n        def linha():\n            return ''\n        return linha()\n"
)


def test_extrair_simbolos_devolve_funcoes_classes_e_metodos(tmp_path):
    arquivo = tmp_path / "conta.py"
    arquivo.write_text(FONTE)
    assert extrair_simbolos(arquivo) == sorted([
        (str(arquivo), "funcao", "soma"), (str(arquivo), "classe", "Conta"), (str(arquivo), "metodo", "Conta.saldo"),
        (str(arquivo), "metodo", "Conta.extrato"), (str(arquivo), "funcao", "Conta.extrato.linha")])
    assert extrair_simbolos("pkg/conta.py", "def (:\n") == []          # o parser não classifica: nenhum símbolo


def test_funcao_que_sumiu_do_indice_e_continua_no_fonte_e_perda():
    antes = extrair_simbolos("pkg/conta.py", FONTE)
    depois = [s for s in antes if s[2] != "soma"]
    assert verificar_perda(antes, depois, {"pkg/conta.py": FONTE}) == [("pkg/conta.py", "funcao", "soma")]


def test_metodo_que_sumiu_do_indice_e_continua_no_fonte_e_perda():
    antes = extrair_simbolos("pkg/conta.py", FONTE)
    depois = [s for s in antes if s[2] != "Conta.saldo"]
    assert verificar_perda(antes, depois, {"pkg/conta.py": FONTE}) == [("pkg/conta.py", "metodo", "Conta.saldo")]


def test_funcao_realmente_removida_do_fonte_passa():
    antes = extrair_simbolos("pkg/conta.py", FONTE)
    novo = FONTE.replace("def soma(a, b):\n    return a + b\n\n\n", "")
    assert verificar_perda(antes, extrair_simbolos("pkg/conta.py", novo), {"pkg/conta.py": novo}) == []
    assert verificar_perda(antes, [], {}) == []                        # arquivo apagado: tudo removido de fato


def test_funcao_que_virou_metodo_ou_classe_renomeada_nao_e_perda():
    antes = extrair_simbolos("pkg/conta.py", FONTE)
    novo = ("class Caixa:\n    def saldo(self):\n        return 0\n\n    async def extrato(self):\n        return ''\n\n"
            "    def soma(self, a, b):\n        return a + b\n")
    assert verificar_perda(antes, extrair_simbolos("pkg/conta.py", novo), {"pkg/conta.py": novo}) == []


def test_arquivo_que_o_parser_nao_classifica_perde_tudo_o_que_o_fonte_ainda_define():
    antes = extrair_simbolos("pkg/conta.py", FONTE)
    quebrado = FONTE + "x = (\n"
    perdidos = verificar_perda(antes, extrair_simbolos("pkg/conta.py", quebrado), {"pkg/conta.py": quebrado})
    assert perdidos == sorted(antes)
