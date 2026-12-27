"""Prova de achado por teste executado: o Validador só barra o PR pelo achado que um teste reproduz.

Ideia do `pr_review_crew` do claude-cookbooks (reimplementada, sem cópia): o revisor junta ao achado um teste pytest
e o código o roda `RODADAS` vezes na árvore do PR e na base. Rodadas que discordam = 'instável' (informativo, não
barra). 'regression' precisa falhar no PR e passar na base; 'new_code' precisa falhar no PR e trazer um teste de
controle que passa no PR (prova que o teste alcança o código novo). Só falha de teste conta: erro de coleta ou de
import não é falha (error2pass). O que não fecha é 'retirado', e o Verificador tem `MAX_CORRECOES` turnos para
corrigir o teste que o código rejeitou. No máximo `MAX_PROVAS` provas por PR; achado sem prova (sem teste ou além
do limite) não barra: vira informativo.
"""
from __future__ import annotations

import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

from .json_llm import objeto
from .reproducao import ambiente_isolado

PROVADO, INSTAVEL, RETIRADO = "provado", "instável", "retirado"
REGRESSAO, NOVO = "regression", "new_code"
MAX_PROVAS = 3
MAX_CORRECOES = 2
RODADAS = 2
PRAZO = 120                      # s por rodada: a prova é um teste pequeno, não a suíte
FORMATO = ('"provas": [{"achado": <índice em problemas, a partir de 0>, "tipo": "regression"|"new_code", "teste": "<arquivo '
           'pytest autocontido>", "controle": "<arquivo pytest>"}]. "regression": o teste falha no PR e passa na base. '
           '"new_code" (código que só existe no PR): o teste falha no PR e "controle" é um teste do mesmo código que passa '
           "no PR. O código roda cada teste 2 vezes no PR e 2 na base, a partir da raiz do repositório")
SYSTEM = ("Você é o Verificador do círculo autoevolutivo: prova achados de revisão com um teste pytest executado. "
          "O código rejeitou os testes abaixo. Responda SÓ com JSON: {" + FORMATO + ". Corrija o teste de cada achado, "
          "ou deixe fora da lista o achado que não se sustenta.")


class Prova(NamedTuple):
    estado: str                  # provado | instável | retirado
    motivo: str
    comando: str
    saida: str


def _rodar(arvore: Path, teste: Path) -> tuple[str, str, str]:
    """(passa|falha|erro, comando, fim da saída) do pytest sobre `teste`, com o código de `arvore`."""
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(teste.parent), str(teste)]
    try:
        p = subprocess.run(cmd, cwd=arvore, capture_output=True, text=True, timeout=PRAZO,
                           env={**ambiente_isolado(), "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return "erro", shlex.join(cmd), f"passou de {PRAZO} s"
    return {0: "passa", 1: "falha"}.get(p.returncode, "erro"), shlex.join(cmd), (p.stdout + p.stderr)[-1500:]


def provar_achado(achado: dict, repo: str | Path, base: str = "HEAD") -> Prova:
    """Roda o teste do achado `RODADAS` vezes na árvore do PR (`repo`, com o que ainda não foi commitado) e na `base`."""
    tipo, teste, controle = (str(achado.get(k) or "") for k in ("tipo", "teste", "controle"))
    if tipo not in (REGRESSAO, NOVO) or not teste.strip() or (tipo == NOVO and not controle.strip()):
        return Prova(RETIRADO, "achado sem teste, de tipo desconhecido ou new_code sem teste de controle", "", "")
    with tempfile.TemporaryDirectory(prefix="circulo-prova-") as tmp:
        antiga, arquivo = Path(tmp, "base"), Path(tmp, "teste", "test_prova_do_achado.py")
        antiga.mkdir()
        arquivo.parent.mkdir()
        tar = subprocess.run(["git", "archive", "--format=tar", base], cwd=repo, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-xf", "-", "-C", str(antiga)], input=tar, capture_output=True, check=True)
        etapas = [("teste no PR", Path(repo), teste, "falha"), ("teste na base", antiga, teste, "passa" if tipo == REGRESSAO else "")]
        if tipo == NOVO:
            etapas.append(("controle no PR", Path(repo), controle, "passa"))
        prova = None
        for onde, arvore, fonte, esperado in etapas:
            arquivo.write_text(fonte, encoding="utf-8")
            rodadas = [_rodar(arvore, arquivo) for _ in range(RODADAS)]
            resultados = sorted({r[0] for r in rodadas})
            prova = prova or rodadas[0][1:]                # a prova é a falha no PR: o comando e a saída dela
            if len(resultados) > 1:
                return Prova(INSTAVEL, f"{onde}: as {RODADAS} rodadas discordam ({' e '.join(resultados)})", *rodadas[0][1:])
            if esperado and resultados != [esperado]:
                return Prova(RETIRADO, f"{onde}: {resultados[0]} nas {RODADAS} rodadas, a prova pede {esperado}", *rodadas[0][1:])
        return Prova(PROVADO, f"{tipo}: o teste falha no PR nas {RODADAS} rodadas"
                              + (" e passa na base" if tipo == REGRESSAO else " e o controle passa"), *prova)


def sem_prova(problema: str, motivo: str) -> str:
    return f"{problema} (sem prova: {motivo})"


def provas_de(texto: str, problemas: list[str]) -> list[dict]:
    """Os pedidos de prova do JSON do revisor, um por achado, só com índice que existe em `problemas`."""
    def aceita(o: dict):
        desalinhado = "problemas" in o and len(o["problemas"] or []) != len(problemas)
        return None if desalinhado or not isinstance(o.get("provas"), list) else o["provas"]
    pedidos: dict[int, dict] = {}
    for p in objeto(texto or "", aceita) or []:
        if isinstance(p, dict) and type(p.get("achado")) is int and 0 <= p["achado"] < len(problemas):
            pedidos.setdefault(p["achado"], p)
    return list(pedidos.values())


def provar(problemas: list[str], texto: str, repo: str | Path, base: str, corrigir) -> dict:
    """{barram, informativos, provas} dos `problemas` do revisor, cujo JSON (`texto`) pode trazer as provas.
    `corrigir(prompt)` -> texto é o turno do Verificador sobre os testes rejeitados."""
    feitas: dict[int, tuple[dict, Prova]] = {}
    pedidos = provas_de(texto, problemas)[:MAX_PROVAS]
    for turno in range(MAX_CORRECOES + 1):
        for p in pedidos:
            feitas[p["achado"]] = (p, provar_achado(p, repo, base))
        rejeitadas = {i: f for i, f in feitas.items() if f[1].estado == RETIRADO}
        if not rejeitadas or turno == MAX_CORRECOES:
            break
        pedidos = [p for p in provas_de(corrigir("\n\n".join(
            f"Achado {i}: {problemas[i]}\nTipo: {p.get('tipo')}\nRejeitado: {r.motivo}\nTeste:\n{p.get('teste')}\nSaída:\n{r.saida[-600:]}"
            for i, (p, r) in rejeitadas.items())), problemas) if p["achado"] in rejeitadas]
        if not pedidos:
            break
    return {"barram": [p for i, p in enumerate(problemas) if i in feitas and feitas[i][1].estado == PROVADO],
            "informativos": [f"{problemas[i]} ({r.estado}: {r.motivo})" for i, (_, r) in feitas.items() if r.estado == INSTAVEL]
                            + [sem_prova(p, f"sem teste do revisor ou além do limite de {MAX_PROVAS} provas por PR")
                               for i, p in enumerate(problemas) if i not in feitas],
            "provas": [{"achado": problemas[i], **r._asdict()} for i, (_, r) in sorted(feitas.items())]}
