"""Especificação por parte antes da construção (porte do ai-website-cloner-template, que gera um blueprint por
componente antes dos construtores).

O item grande é o que o fatiador divide. Cada parte só vira sub-item com a especificação de campos fixos (CAMPOS):
`montar` recusa a parte em que falta um deles, o fatiador devolve a divisão ao Planejador com o motivo, e o texto
fica em `<dados>/specs/<item>/<parte>.md` e no detalhe do sub-item (o que o Developer recebe). O PR cita o arquivo."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CAMPOS = ("Objetivo", "Entradas", "Critério de aceite", "Arquivos permitidos")
PASTA = "specs"
_CAMPO = re.compile(rf"^({'|'.join(CAMPOS)}):[ \t]*\S", re.M)


def validar(texto: str) -> str:
    """'' = os campos fixos estão preenchidos; senão o motivo, com o primeiro que falta."""
    achados = set(_CAMPO.findall(texto))
    falta = next((c for c in CAMPOS if c not in achados), None)
    return f"especificação sem {falta.lower()}" if falta else ""


def montar(parte: dict) -> str:
    """A especificação da parte (título, detalhe e teste do fatiador); ValueError com o motivo se falta um campo."""
    from .fatiador import estimar_tamanho
    est = estimar_tamanho(parte["titulo"], f"{parte['detalhe']} {parte['teste']}")
    valores = (parte["titulo"], parte["detalhe"], parte["teste"], ", ".join(est["modulos"] + est["testes"]))
    texto = "\n".join(f"{c}: {' '.join(v.split())}".rstrip() for c, v in zip(CAMPOS, valores, strict=True))
    if motivo := validar(texto):
        raise ValueError(f"{motivo} na parte “{parte['titulo'][:80]}”")
    return texto


def caminho(s, item_id: int, parte: int) -> Path | None:
    return None if s.path == ":memory:" else Path(s.path).parent / PASTA / str(item_id) / f"{parte}.md"


def gravar(s, item_id: int, parte: int, texto: str) -> None:
    if arquivo := caminho(s, item_id, parte):
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto + "\n", encoding="utf-8")


def linha_pr(s, item_id: int | None) -> str:
    """A especificação do sub-item no corpo do PR; '' se o item não nasceu de uma divisão especificada."""
    r = s.one("SELECT pai FROM roadmap WHERE id=?", (item_id,)) if item_id is not None else None
    arquivo = caminho(s, r["pai"], item_id) if r and r["pai"] else None
    return f"Especificação usada: {PASTA}/{r['pai']}/{item_id}.md" if arquivo and arquivo.is_file() else ""


def medir(s, desde: float) -> dict:
    """A métrica do porte: merge_sem_conserto dos PRs mergeados de itens grandes (sub-itens de uma divisão), antes e
    depois de `desde` (a hora em que a especificação entrou). `ok` = não caiu; None sem PRs nos dois lados."""
    def taxa(sinal: str) -> dict:
        prs = s.q("SELECT p.consertos FROM prs p JOIN roadmap r ON r.id = p.item_id WHERE r.origem='sub_item' "
                  f"AND p.status='mergeado' AND p.created_at {sinal} ?", (desde,))
        return {"prs": len(prs),
                "merge_sem_conserto": round(sum(1 for p in prs if not int(p["consertos"] or 0)) / len(prs), 2) if prs else None}
    antes, depois = taxa("<"), taxa(">=")
    ok = depois["merge_sem_conserto"] >= antes["merge_sem_conserto"] if antes["prs"] and depois["prs"] else None
    return {"antes": antes, "depois": depois, "ok": ok}


if __name__ == "__main__":                       # python -m circulo.especificacao <banco> <desde (epoch)>
    from .state import Store
    print(json.dumps(medir(Store(sys.argv[1]), float(sys.argv[2])), ensure_ascii=False))
