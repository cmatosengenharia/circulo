"""Edição ancorada por hash (ideia do `edit` do oh-my-pi, reimplementada): o patch cita a âncora de cada linha lida
e só entra se o arquivo ainda for o que foi lido; senão nada é gravado e a resposta traz as âncoras de agora."""
from circulo import ancoras, lint_fix

FONTE = "a = 1\nb = 2\nb = 2\nc = 3\n"
PY311 = '[project]\nname = "x"\nrequires-python = ">=3.11"\n'


def test_ancora_e_hash_curto_do_conteudo_com_a_linha_como_desempate():
    lidas = ancoras.ancorar(FONTE)
    assert [linha for _, linha in lidas] == FONTE.splitlines(keepends=True)
    assert [a.split(":")[0] for a, _ in lidas] == ["1", "2", "3", "4"]
    assert all(len(a.split(":")[1]) == 6 for a, _ in lidas)
    assert lidas[1][0].split(":")[1] == lidas[2][0].split(":")[1] and lidas[1][0] != lidas[2][0]   # linhas iguais


def test_patch_sobre_arquivo_intacto_e_aplicado(tmp_path):
    arquivo = tmp_path / "m.py"
    arquivo.write_bytes(FONTE.encode())
    lidas = ancoras.ancorar(FONTE)
    r = ancoras.aplicar_patch_ancorado(arquivo, [(lidas[0][0], "a = 10\n"), (lidas[3][0], "")])
    assert r == {"ok": True, "ancoras": {}}
    assert arquivo.read_bytes() == b"a = 10\nb = 2\nb = 2\n"


def test_patch_sobre_arquivo_alterado_depois_da_leitura_e_rejeitado_inteiro_com_as_ancoras_corrigidas(tmp_path):
    arquivo = tmp_path / "m.py"
    lidas = ancoras.ancorar(FONTE)
    depois = b"# novo\r\na = 1\nb = 2\nb = 2\nc = 4\n"          # uma linha entrou no topo e a ultima mudou
    arquivo.write_bytes(depois)
    r = ancoras.aplicar_patch_ancorado(arquivo, [(lidas[0][0], "a = 10\n"), (lidas[3][0], "c = 30\n")])
    assert r["ok"] is False
    assert arquivo.read_bytes() == depois                         # tudo ou nada: byte a byte igual
    atuais = ancoras.ancorar(depois.decode())
    assert r["ancoras"] == {lidas[0][0]: [atuais[1]],             # a linha desceu: mesma hash, outro número
                            lidas[3][0]: [atuais[3]]}             # o conteúdo mudou: o que está naquela linha agora
    r2 = ancoras.aplicar_patch_ancorado(arquivo, [(r["ancoras"][lidas[0][0]][0][0], "a = 10\n")])   # sem reler
    assert r2["ok"] and arquivo.read_bytes() == b"# novo\r\na = 10\nb = 2\nb = 2\nc = 4\n"


def test_autofix_do_abrir_pr_nao_sobrescreve_o_arquivo_que_mudou_depois_da_leitura(tmp_path, monkeypatch):
    (tmp_path / "pyproject.toml").write_text(PY311)
    alvo = tmp_path / "tests" / "test_alvo.py"
    alvo.parent.mkdir()
    alvo.write_text("pares = zip([1], [2])\n")
    depois = "pares = zip([1], [2])\nextra = zip([3], [4])\nprint(pares, extra)\n"
    original = lint_fix.corrigir_b905

    def corrige_enquanto_o_agente_grava(fonte):
        alvo.write_text("print(0)\n" + depois)                    # o arquivo muda entre a leitura e a gravação
        return original(fonte)
    monkeypatch.setattr(lint_fix, "corrigir_b905", corrige_enquanto_o_agente_grava)
    pendentes = lint_fix.corrigir(["tests/test_alvo.py"], cwd=tmp_path)
    assert alvo.read_text() == "print(0)\n" + depois              # a edição feita sobre a leitura velha não entrou
    assert sum("B905" in d for d in pendentes) == 2               # e o que sobrou volta como diagnóstico

    monkeypatch.setattr(lint_fix, "corrigir_b905", original)
    assert lint_fix.corrigir(["tests/test_alvo.py"], cwd=tmp_path) == []          # intacto: o autofix entra
    assert alvo.read_text() == "print(0)\n" + depois.replace("])\n", "], strict=False)\n")
