"""Versões de prompt guardadas em arquivo (técnica de asgeirtj/system_prompts_leaks e
Piebald-AI/claude-code-system-prompts: cada versão do prompt fica num arquivo e o diff entre versões mostra o que
mudou). `prompts_golden/<agente>.md` guarda o prompt de cada agente como estava no PR anterior; `comparar` reprova a
seção obrigatória que sumiu e o tamanho que variou mais de LIMITE sem o rótulo ROTULO no PR, e devolve o diff por
seção, em linhas. `python -m circulo.prompts_golden` imprime o diff; com `--gravar`, guarda a versão atual."""
from __future__ import annotations

import difflib
import json
import os
import re
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent / "prompts_golden"
ROTULO = "prompt-mudou"
LIMITE = 0.10                           # variação do tamanho total que passa sem o rótulo
OBRIGATORIAS = {"developer": ("Regras",), "planejador": ("Responda só com JSON numa",), "pesquisador": ("Responda só com JSON numa",)}
_TITULO = re.compile(r"[^\W\d][^:]{0,30}:$")


def renderizados() -> dict[str, str]:
    """O prompt de sistema de cada agente, como o código de agora o monta."""
    from . import duvidas, estudo, mercado, perguntas, planejador, prova_achado, revisao_dupla, self_dev, validador
    return {"developer": self_dev.TASK_TEMPLATE, "planejador": planejador.SYSTEM, "pesquisador": estudo.SYSTEM,
            "validador": validador.SYSTEM, "mercado": mercado.SYSTEM, "questionador": perguntas.QUESTIONADOR,
            "verificador": prova_achado.SYSTEM, "arquiteto": duvidas.SYSTEM, "confirmador": revisao_dupla.CONFIRMADOR}


def guardados() -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(PASTA.glob("*.md"))}


def secoes(texto: str) -> dict[str, list[str]]:
    """As linhas de cada seção: começa depois de linha em branco ou numa linha-título (`Regras:`); o nome são as
    primeiras palavras da primeira linha, até os dois-pontos."""
    saida: dict[str, list[str]] = {}
    atual = None
    for linha in texto.splitlines():
        if not linha.strip():
            atual = None
        else:
            if atual is None or _TITULO.match(linha):
                atual = saida.setdefault(" ".join(linha.split(":")[0].split()[:5]), [])
            atual.append(linha)
    return saida


def rotulos_do_pr() -> set[str] | None:
    """Rótulos do PR no evento do GitHub Actions; None no evento sem PR (push na main: não há o que rotular)."""
    caminho = os.environ.get("GITHUB_EVENT_PATH")
    if not caminho:
        return set()
    pr = json.loads(Path(caminho).read_text(encoding="utf-8")).get("pull_request")
    return None if pr is None else {r["name"] for r in pr.get("labels", [])}


def comparar(golden: dict[str, str], atual: dict[str, str], rotulos: set[str] | None) -> tuple[list[str], list[str]]:
    """(erros, diff por seção em linhas) entre a versão guardada e a de agora."""
    erros, diff = [], []
    for agente, texto in atual.items():
        novas, antes = secoes(texto), golden.get(agente, "")
        erros += [f"{agente}: seção obrigatória sumiu: {s}" for s in OBRIGATORIAS.get(agente, ()) if s not in novas]
        velhas = secoes(antes)
        for nome in dict.fromkeys([*velhas, *novas]):
            linhas = [x for x in list(difflib.unified_diff(velhas.get(nome, []), novas.get(nome, []), lineterm="", n=0))[2:]
                      if not x.startswith("@@")]
            if linhas:
                diff += [f"{agente} · {nome}", *linhas]
        variou = abs(len(texto) - len(antes)) / max(len(antes), 1)
        if variou > LIMITE and rotulos is not None and ROTULO not in rotulos:
            erros.append(f"{agente}: tamanho variou {variou:.0%} (limite {LIMITE:.0%}) sem o rótulo '{ROTULO}' no PR; "
                         "se a mudança é essa mesmo, guarde a versão nova com `python -m circulo.prompts_golden --gravar`")
    return erros, diff


if __name__ == "__main__":
    if "--gravar" in sys.argv:
        PASTA.mkdir(exist_ok=True)
        for agente, texto in renderizados().items():
            (PASTA / f"{agente}.md").write_text(texto, encoding="utf-8")
    else:
        erros, diff = comparar(guardados(), renderizados(), rotulos_do_pr())
        print("\n".join(diff + erros))
        sys.exit(1 if erros else 0)
