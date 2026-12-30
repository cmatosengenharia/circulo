"""Resultado de agente validado por schema e lido por ponteiro (ideia do `agent://<id>/campo` do oh-my-pi, reimplementada).

O veredito do Validador fica guardado por id; o Verificador recebe só o diff do arquivo que o achado aponta
(`validador:<item>/achados.<n>.arquivo`), em vez do diff inteiro a cada achado. A saída que não passa no schema não é
guardada e conta como falha de saída ilegível."""
import json
import subprocess

import pytest

from circulo import resultados, revisao_dupla, validador

ACHADO = "soma() passou a subtrair"
OUTRO = "".join(f"linha_{n} = {n}\n" for n in range(400))


def test_ler_devolve_so_o_campo_pedido():
    resultados.guardar("x", {"aprovado": False, "achados": [{"problema": "p", "arquivo": "a.py"}, {"problema": "q", "arquivo": "b.py"}]},
                       ("aprovado", "achados"))
    assert resultados.ler("x/achados.0.arquivo") == "a.py"
    assert resultados.ler("x/achados.1") == {"problema": "q", "arquivo": "b.py"}
    assert resultados.ler("x/aprovado") is False


@pytest.mark.parametrize("ponteiro, falta", [("x/achados.5.arquivo", "5"), ("x/achados.0.linha", "linha"),
                                             ("x/achados.zero", "zero"), ("ninguem/achados", "ninguem"), ("x", "campo")])
def test_ponteiro_inexistente_da_erro_claro(ponteiro, falta):
    resultados.guardar("x", {"achados": [{"arquivo": "a.py"}]}, ("achados",))
    with pytest.raises(resultados.PonteiroInexistente) as e:
        resultados.ler(ponteiro)
    assert ponteiro in str(e.value) and falta in str(e.value)


@pytest.mark.parametrize("saida", [None, "aprovado", ["aprovado"], {"problemas": []}])
def test_saida_fora_do_schema_e_rejeitada_e_nao_fica_guardada(saida):
    with pytest.raises(resultados.SaidaIlegivel, match="aprovado"):
        resultados.guardar("fora_do_schema", saida, ("aprovado",))
    with pytest.raises(resultados.PonteiroInexistente):
        resultados.ler("fora_do_schema/aprovado")


def _wt(tmp_path):
    wt = tmp_path / "wt"
    wt.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=wt, check=True)
    (wt / "app.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=wt, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base"], cwd=wt, check=True)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True).stdout.strip()
    (wt / "app.py").write_text("x = 2\n")
    (wt / "outro.py").write_text(OUTRO)
    return wt, base


def _revisar(circle, tmp_path, veredito: str, item_id: int):
    """Roda a revisão com um Validador que devolve `veredito`; devolve (v, prompts que o Verificador recebeu)."""
    wt, base = _wt(tmp_path)
    vistos = []

    def chamar(system, prompt):
        if system != revisao_dupla.CONFIRMADOR:
            return veredito
        vistos.append(prompt)
        return '{"real": true, "categoria": "bug"}'
    v = validador.revisar_pr(circle.ctx, wt, base, {"id": item_id, "titulo": "x"}, chamar=chamar, externo=lambda s, p: None)
    return v, vistos


def _reprova(arquivo: str | None) -> str:
    problema = {"problema": ACHADO, "correcao": "voltar a somar", **({"arquivo": arquivo} if arquivo else {})}
    return json.dumps({"aprovado": False, "problemas": [problema], "risco": "medio"})


def test_verificador_recebe_so_o_diff_do_arquivo_apontado_e_a_entrada_cai_30_por_cento(circle, tmp_path):
    _, sem_ponteiro = _revisar(circle, tmp_path / "antes", _reprova(None), 8)
    v, com_ponteiro = _revisar(circle, tmp_path / "depois", _reprova("app.py"), 9)
    assert resultados.ler("validador:9/achados.0.arquivo") == "app.py"
    assert len(com_ponteiro) == 1 and "+x = 2" in com_ponteiro[0] and "linha_399" not in com_ponteiro[0]
    assert "linha_399" in sem_ponteiro[0]                                   # sem o campo, o diff inteiro, como antes
    assert len(com_ponteiro[0]) <= 0.7 * len(sem_ponteiro[0])
    assert len(v["acabamento"]) == 1 and ACHADO in v["acabamento"][0]       # o mesmo veredito: o achado confirmado fica
    r = circle.store.one("SELECT motivo FROM verificacoes WHERE ponto=? AND sujeito='roteiro #9'", (validador.PONTO_CONFIRMACAO,))
    poupados = (len(sem_ponteiro[0]) - len(com_ponteiro[0])) // 4
    assert poupados > 0 and f"{poupados} token(s) de entrada poupado(s)" in r["motivo"]


def test_arquivo_que_nao_esta_no_diff_manda_o_diff_inteiro(circle, tmp_path):
    _, vistos = _revisar(circle, tmp_path, _reprova("nao_existe.py"), 10)
    assert "+x = 2" in vistos[0] and "linha_399" in vistos[0]


def test_veredito_fora_do_schema_conta_como_saida_ilegivel(circle, tmp_path):
    v, _ = _revisar(circle, tmp_path, "não sei", 11)
    assert v["fonte"] == "sem_veredito"
    r = circle.store.one("SELECT ok, motivo FROM verificacoes WHERE ponto=? AND sujeito='roteiro #11'", (validador.PONTO_RESULTADO,))
    assert r["ok"] == 0 and "aprovado" in r["motivo"]
    with pytest.raises(resultados.PonteiroInexistente):
        resultados.ler("validador:11/aprovado")


RESPOSTAS = ('{"real": true, "categoria": "bug"}', '{"real": false}', '{"real": true, "categoria": "nitpick"}',
             '{"real": true, "categoria": "pre_existente"}', '{"real": true, "categoria": "lint"}')
# 20 casos gravados: (arquivos no diff, índice do arquivo que o Validador apontou ou None, resposta do Verificador ao ver a evidência)
CASOS = [(2 + n % 5, None if n % 7 == 6 else n % (2 + n % 5), RESPOSTAS[n % len(RESPOSTAS)]) for n in range(20)]


def _diff_do_caso(n: int, arquivos: int) -> str:
    return "".join(f"diff --git a/m{n}_{k}.py b/m{n}_{k}.py\n--- a/m{n}_{k}.py\n+++ b/m{n}_{k}.py\n@@ -1,1 +1,30 @@\n"
                   + "".join(f"+valor_{n}_{k}_{j} = {j}\n" for j in range(30)) for k in range(arquivos))


def test_nos_20_casos_gravados_o_veredito_e_o_mesmo_e_a_entrada_do_verificador_cai_30_por_cento(circle):
    antes = depois = 0
    for n, (arquivos, apontado, resposta) in enumerate(CASOS):
        diff, problema = _diff_do_caso(n, arquivos), f"o módulo do caso {n} quebra a soma"
        evidencia = f"+valor_{n}_{apontado or 0}_29 = 29"
        entradas = []

        def verificador(system, prompt, evidencia=evidencia, resposta=resposta, entradas=entradas):
            entradas.append(len(system) + len(prompt))
            return resposta if evidencia in prompt else '{"real": false}'       # sem ver a evidência, nega o achado
        achado = {"problema": problema, **({} if apontado is None else {"arquivo": f"m{n}_{apontado}.py"})}
        v = validador.veredito_de(json.dumps({"aprovado": False, "problemas": [achado]}))
        informativos = [f"{problema} (sem prova: a prova não rodou)"]
        esperado = revisao_dupla.confirmar_achados(informativos, diff, verificador)             # o diff inteiro, como antes
        confirmados, descartados = validador._confirmados(circle.ctx, {"id": 100 + n}, informativos, diff, verificador,
                                                          validador._guardado(circle.ctx, {"id": 100 + n}, v))
        assert (confirmados, descartados) == (esperado["confirmados"], len(esperado["descartados"])), f"caso {n}"
        antes, depois = antes + entradas[0], depois + entradas[1]
    assert len(CASOS) == 20 and depois <= 0.7 * antes, f"{depois} de {antes} caracteres de entrada"
