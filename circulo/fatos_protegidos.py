"""Fatos protegidos de uma reescrita (porte de 'What to protect' e do passo 4 de 'How to edit' do
github.com/blader/humanizer: lá o modelo compara o texto final com o original; aqui a comparação é determinística).

`extrair` devolve os fatos de um texto: citação entre aspas, URL, caminho de arquivo, data, `#123` e número (com
unidade ou proporção, "4 de 5"). `comparar` diz o que sumiu e o que é novo na reescrita; mudar um fato conta como
um sumido e um novo. O novo que aparece na `evidencia` (diff, saída dos testes) não conta.
`developer.corrigir_fecho` descarta a reescrita de estilo com qualquer divergência: vale o original.
"""
from __future__ import annotations

import re

from .afirmacoes import _CAMINHO

_MES = "(?:janeiro|fevereiro|mar[çc]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)"
_PADROES = (                # na ordem: o trecho lido por um padrão sai do texto antes do seguinte
    re.compile(r"\"([^\"\n]+)\"|“([^”\n]+)”|«([^»\n]+)»"),
    re.compile(r"https?://[^\s)>\]`]+"),
    re.compile(rf"(?<![\w/.:~-]){_CAMINHO}"),
    re.compile(rf"\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?\b|\b\d{{1,2}}º? de {_MES}(?: de \d{{4}})?\b", re.I),
    re.compile(r"#\d+"),
    re.compile(r"(?<![\w#.,])\d+(?:[.,]\d+)*(?:\s?%|\s?(?:ms|s|min|h|kb|mb|gb|k|x)\b|\s+de\s+\d+\b)?", re.I),
)


def extrair(texto: str) -> set[str]:
    """Os fatos do texto, normalizados: sem as aspas, sem pontuação final na URL e "87 %" igual a "87%"."""
    fatos, resto = set(), texto or ""
    for padrao in _PADROES:
        for m in padrao.finditer(resto):
            item = " ".join((next(filter(None, m.groups()), None) or m.group(0)).split()).rstrip(".,;:")
            fatos.add(re.sub(r"(?<=\d) (?=(?:%|[A-Za-z]+)$)", "", item))
        resto = padrao.sub(" ", resto)
    return fatos


def comparar(original: str, reescrito: str, evidencia: str = "") -> dict[str, list[str]]:
    """{"sumidos", "novos"}: os fatos do original que a reescrita perdeu e os que ela trouxe sem estarem na evidência."""
    antes, depois = extrair(original), extrair(reescrito)
    return {"sumidos": sorted(antes - depois),
            "novos": sorted(f for f in depois - antes
                            if not re.search(rf"(?<![\w.,]){re.escape(f)}(?!\w|[.,]\d)", evidencia or ""))}
