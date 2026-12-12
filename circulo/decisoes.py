"""Log de decisões que só cresce, por pedido, em JSONL (OpenMontage, decision_log.json e skills/meta/reviewer.md).

`gravar` acrescenta uma linha e ignora id repetido; mudar de escolha é uma entrada nova com o mesmo (categoria,
assunto), e as antigas nunca são reescritas. `ler` devolve só a última por (categoria, assunto). Decisão com menos de
2 alternativas é recusada. O Developer grava o degrau da escada (tecnicas.PROMPT) ao abrir o PR.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

ESCADA = ("precisa existir?", "a base já tem?", "a stdlib tem?", "alguma dependência instalada tem?",
          "cabe em uma linha?", "o mínimo que resolve")
_DEGRAU = re.compile(r"^[ \t]*\**Degrau\**[ \t]*:[ \t]*(.+)$", re.I | re.M)


class DecisaoInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Decisao:
    id: str
    categoria: str
    assunto: str
    escolha: str
    alternativas: list[str]
    confianca: float | None
    motivo: str


def gravar(arquivo: Path, d: Decisao) -> None:
    if len(set(d.alternativas)) < 2:
        raise DecisaoInvalida(f"decisão {d.id}: {len(set(d.alternativas))} alternativa(s); o mínimo é 2")
    if any(x.id == d.id for x in _todas(arquivo)):
        return
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(d), ensure_ascii=False) + "\n")


def ler(arquivo: Path) -> list[Decisao]:
    """A última decisão de cada (categoria, assunto)."""
    return list({(d.categoria, d.assunto): d for d in _todas(arquivo)}.values())


def _todas(arquivo: Path) -> list[Decisao]:
    if not arquivo.is_file():
        return []
    return [Decisao(**json.loads(x)) for x in arquivo.read_text(encoding="utf-8").splitlines() if x.strip()]


def gravar_do_pr(pasta: Path, item, pr: int, titulo: str, corpo: str) -> None:
    """A decisão do Developer no PR: o degrau escolhido entre os da escada."""
    m = _DEGRAU.search(corpo or "")
    if item is None or not m:
        return
    escolha = m.group(1).strip(" \t*")
    gravar(pasta / "decisoes" / f"{item}.jsonl",
           Decisao(f"pr{pr}", "abordagem", titulo, escolha, list(ESCADA), None, f"PR #{pr}"))
