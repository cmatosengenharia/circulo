"""Confirmação de cada achado por uma chamada de verificação (ideia do code-review do claude-plugins-official, reimplementada).

O relatório da revisão só publica o achado que o Verificador confirma no diff: o negado sai, e sai também o que cai
numa categoria de exclusão (pré-existente, nitpick, o que o linter pega). A contagem de descartados vai para o console."""
import json
import subprocess

from circulo import revisao_dupla, validador

ACHADOS = ["soma() passou a subtrair", "o nome da variável é ruim", "falta teste do caso negativo"]


def _wt(tmp_path):
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=wt, check=True)
    (wt / "app.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=wt, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base"], cwd=wt, check=True)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True).stdout.strip()
    (wt / "app.py").write_text("x = 2\n")
    return wt, base


def _llm(respostas: dict[str, str], chamadas: list):
    """LLM falso: o revisor devolve os 3 achados; o Verificador responde por achado, pelo texto dele no prompt."""
    def chamar(system, prompt):
        chamadas.append((system, prompt))
        if system != revisao_dupla.CONFIRMADOR:
            return json.dumps({"aprovado": False, "problemas": ACHADOS, "risco": "medio"})
        return next(r for achado, r in respostas.items() if achado in prompt)
    return chamar


def test_uma_chamada_por_achado_e_o_nao_confirmado_sai():
    chamadas = []
    chamar = _llm({ACHADOS[0]: '{"real": true, "categoria": "bug"}', ACHADOS[1]: '{"real": false}',
                   ACHADOS[2]: '{"real": true, "categoria": "bug"}'}, chamadas)
    r = revisao_dupla.confirmar_achados(ACHADOS, "+x = 2", chamar)
    assert r == {"confirmados": [ACHADOS[0], ACHADOS[2]], "descartados": [ACHADOS[1]]}
    assert len(chamadas) == 3 and all("+x = 2" in p for _, p in chamadas)          # o Verificador vê o diff a cada achado


def test_categoria_de_exclusao_descarta_mesmo_o_achado_real():
    for categoria in ("pre_existente", "nitpick", "lint"):
        r = revisao_dupla.confirmar_achados(ACHADOS[:1], "d", lambda s, p, c=categoria: json.dumps({"real": True, "categoria": c}))
        assert r == {"confirmados": [], "descartados": ACHADOS[:1]}


def test_verificador_sem_resposta_legivel_nao_descarta():
    def fora_do_ar(system, prompt):
        raise TimeoutError("sem rede")
    assert revisao_dupla.confirmar_achados(ACHADOS, "d", lambda s, p: "não sei")["confirmados"] == ACHADOS
    assert revisao_dupla.confirmar_achados(ACHADOS, "d", fora_do_ar)["confirmados"] == ACHADOS


def test_revisar_pr_publica_2_dos_3_achados_e_o_console_conta_1_descartado(circle, tmp_path):
    wt, base = _wt(tmp_path)
    chamar = _llm({ACHADOS[0]: '{"real": true, "categoria": "bug"}', ACHADOS[1]: '{"real": false}',
                   ACHADOS[2]: '{"real": true, "categoria": "bug"}'}, [])
    v = validador.revisar_pr(circle.ctx, wt, base, {"id": 7, "titulo": "x"}, chamar=chamar, externo=lambda s, p: None)
    assert len(v["acabamento"]) == 2 and v["descartados"] == 1
    assert ACHADOS[0] in v["acabamento"][0] and ACHADOS[2] in v["acabamento"][1]
    r = circle.store.one("SELECT ok, sujeito, motivo FROM verificacoes WHERE ponto=? ORDER BY id DESC", (validador.PONTO_CONFIRMACAO,))
    assert r["ok"] == 1 and r["sujeito"] == "roteiro #7"
    assert r["motivo"].startswith("1 descartado") and ACHADOS[1] in r["motivo"]
