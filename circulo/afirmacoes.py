"""Auditoria de afirmações contra o artefato (porte da auditoria de claims de academic-research-skills, PR #1014:
lá as afirmações do painel são conferidas contra o manuscrito; aqui, as da mensagem final do Developer contra o diff).

O fecho 'Não verificado / pulado' (lacunas.py) cobre o que o PR admite não ter feito; esta auditoria cobre o que ele
afirma ter feito. Afirmação verificável = linha com verbo de mudança (criado, alterado, removido…) que cita, entre
crases ou como caminho, um arquivo, um teste (`test_*`) ou uma função/classe nomeada como tal. A evidência:
- arquivo: o caminho está nos cabeçalhos `---`/`+++` do diff;
- teste ou função: o nome aparece nas linhas `+` (adicionado) ou `-` (removido); em linha só de "alterado" o nome
  não é conferido (a linha do `def` pode não ter mudado).
Linha com negação e a seção 'Não verificado / pulado' não são afirmação. Só regex, sem modelo.
`developer.corrigir_fecho` devolve ao Developer o que ficou sem evidência; persistindo, o PR não abre.
"""
from __future__ import annotations

import re

from . import lacunas

SEM_EVIDENCIA = "afirmações sem evidência no diff"
_CAMINHO = r"[\w./-]+\.(?:py|md|json|toml|ya?ml|html|txt|cfg|ini|sh|js|ts|css|sql)\b(?:::\w+)*"
_ALVO = re.compile(rf"`([^`\n]+)`|(?<![\w/.:~`-])({_CAMINHO})")
_NOME = re.compile(r"([A-Za-z_]\w*)(?:\(\))?")
_TIPO = re.compile(r"(?:fun[cç][aã]o|classe|m[eé]todo|constante)\s+$", re.I)
_NEGA = re.compile(r"\b(?:n[ãa]o|sem|nenhum\w*|nunca|nada)\b", re.I)
_VERBOS = {
    "-": re.compile(r"\b(?:remov\w*|apag\w*|delet\w*|exclu[ií]\w*)", re.I),
    "+": re.compile(r"\b(?:adicion\w*|cri(?:a|ei|ou|amos|ad[oa]s?)\b|nov[oa]s?\b|escrev\w*|escrit[oa]s?\b|inclu[ií]\w*)", re.I),
    "": re.compile(r"\b(?:alter\w*|mud(?:ei|ou|amos|ad[oa]s?)\b|modific\w*|edit\w*|toquei|toc(?:ou|ad[oa]s?)\b|corrig\w*|"
                   r"atualiz\w*|ajust\w*)", re.I),
}


def _ler_diff(diff: str) -> tuple[set[str], dict[str, str]]:
    """Os caminhos dos cabeçalhos e o texto das linhas adicionadas (`+`) e removidas (`-`)."""
    caminhos, linhas = set(), {"+": [], "-": []}
    for linha in diff.splitlines():
        if linha.startswith(("+++ ", "--- ")):
            if linha[4:6] in ("a/", "b/"):
                caminhos.add(linha[6:].strip())
        elif linha[:1] in linhas:
            linhas[linha[0]].append(linha[1:])
    return caminhos, {s: "\n".join(v) for s, v in linhas.items()}


def _tem(nome: str, textos: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(nome)}\b", texto) for texto in textos)


def auditar_afirmacoes(corpo_pr: str, diff: str) -> list[dict]:
    """Cada afirmação verificável do corpo, na ordem: {"alvo", "afirmacao" (a linha), "confirmada"}."""
    caminhos, linhas = _ler_diff(diff or "")
    corpo = corpo_pr or ""
    admitido = lacunas.extrair(corpo)
    if admitido:
        corpo = corpo.replace(admitido, "")
    out = []
    for linha in corpo.splitlines():
        sinais = [s for s, verbo in _VERBOS.items() if verbo.search(linha)]
        if not sinais or _NEGA.search(linha):
            continue
        onde = [linhas[s] for s in sinais if s]
        for m in _ALVO.finditer(linha):
            alvo = (m.group(1) or m.group(2)).strip()
            if alvo.startswith(("/", "~")):        # fora do repositório: não é mudança do PR
                continue
            if re.fullmatch(_CAMINHO, alvo):
                caminho, *nomes = alvo.removeprefix("./").split("::")
                ok = any(c == caminho or c.endswith("/" + caminho) for c in caminhos) and (not onde or all(_tem(n, onde) for n in nomes[-1:]))
            elif (nome := _NOME.fullmatch(alvo)) and onde and (alvo.startswith("test_") or _TIPO.search(linha[:m.start()])):
                ok = _tem(nome.group(1), onde)
            else:
                continue
            out.append({"alvo": alvo, "afirmacao": linha.strip(), "confirmada": ok})
    return out


def sem_evidencia(corpo_pr: str, diff: str) -> str:
    """O motivo da barra (SEM_EVIDENCIA + os alvos), ou "" se toda afirmação tem evidência."""
    alvos = list(dict.fromkeys(a["alvo"] for a in auditar_afirmacoes(corpo_pr, diff) if not a["confirmada"]))
    return f"{SEM_EVIDENCIA}: {', '.join(alvos)} (afirme só o que o diff mostra)" if alvos else ""
