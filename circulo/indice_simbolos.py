"""Índice de símbolos por arquivo e o portão de perda na reanálise incremental (técnica do Understand-Anything,
reimplementada com o `ast` da stdlib): símbolo que some do índice novo só é deleção se também saiu do fonte."""
from __future__ import annotations

import ast
import re
from pathlib import Path

Simbolo = tuple[str, str, str]          # (arquivo, tipo, nome): tipo em funcao/classe/metodo, nome qualificado


def extrair_simbolos(arquivo: Path | str, texto: str | None = None) -> list[Simbolo]:
    """Funções, classes e métodos de um arquivo (do disco, ou de `texto` quando dado), aninhados inclusive, com o
    nome qualificado (`Classe.metodo`); arquivo que o parser não lê devolve lista vazia."""
    try:
        arvore = ast.parse(Path(arquivo).read_text(encoding="utf-8") if texto is None else texto)
    except (SyntaxError, ValueError, OSError):
        return []
    simbolos, pilha = [], [(arvore, "", False)]
    while pilha:
        no, prefixo, em_classe = pilha.pop()
        for filho in ast.iter_child_nodes(no):
            if isinstance(filho, ast.ClassDef):
                tipo = "classe"
            elif isinstance(filho, (ast.FunctionDef, ast.AsyncFunctionDef)):
                tipo = "metodo" if em_classe else "funcao"
            else:
                pilha.append((filho, prefixo, em_classe))
                continue
            simbolos.append((str(arquivo), tipo, prefixo + filho.name))
            pilha.append((filho, f"{prefixo}{filho.name}.", tipo == "classe"))
    return sorted(simbolos)


def verificar_perda(antes: list[Simbolo], depois: list[Simbolo], fonte: dict[str, str]) -> list[Simbolo]:
    """Os símbolos de `antes` ausentes em `depois` cujo nome o `fonte` ({arquivo: texto novo}) ainda define mais
    vezes do que o índice novo registra naquele arquivo: perda falsa. Removido do fonte, renomeado ou movido para
    dentro de outra classe (o nome simples continua contado no índice) não é perda."""
    perdidos = []
    for arquivo, tipo, nome in sorted(set(antes) - set(depois)):
        simples = nome.rpartition(".")[2]
        no_fonte = len(re.findall(rf"^[ \t]*(?:async def|def|class) {re.escape(simples)}\b", fonte.get(arquivo, ""), re.M))
        if no_fonte > sum(1 for a, _, n in depois if a == arquivo and n.rpartition(".")[2] == simples):
            perdidos.append((arquivo, tipo, nome))
    return perdidos
