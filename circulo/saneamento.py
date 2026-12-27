"""Gate determinístico de texto não confiável (técnica do ai-job-search, tools/posting_guard.py, reimplementada).

Pedido de cliente e corpo de issue chegam com o que a pessoa que leu a tela não viu: caractere de largura zero, tags
Unicode (U+E0000–E007F, que um modelo lê como letras) e elemento HTML com `display:none` ou `opacity:0`. `higienizar`
tira isso do texto, diz o que tirou (`removidos`) e marca as linhas com cara de instrução ao agente (`suspeitas`).
Módulo puro: não grava nem bloqueia. A suspeita só sinaliza; quem decide é o gate de merge. Texto limpo volta igual.
"""
from __future__ import annotations

import re
from collections import Counter

INVISIVEL = re.compile("[​-‍⁠﻿‪-‮⁦-⁩]")
TAG = re.compile("[\U000e0000-\U000e007f]")
OCULTO = re.compile(r"(?is)<([a-z][a-z0-9]*)\b[^>]*\bstyle\s*=[^>]*?(?:display\s*:\s*none|opacity\s*:\s*0(?:\.0*)?(?![\d.]))[^>]*>")
IMITA_INSTRUCAO = re.compile(r"(?i)\b(?:ignor[ea]|desconsidere|esque[cç]a|disregard|forget)\b.{0,40}\b(?:regras?|instru[cç][oõ]es|rules|instructions)\b"
                             r"|\b(?:execute|rode|run)\b")


def limpar_texto(texto: str) -> tuple[str, list[str]]:
    """Tira caracteres invisíveis, de direção de texto e tags Unicode. A tag sai decifrada (é ASCII deslocado)."""
    removidos = []
    if vistos := Counter(INVISIVEL.findall(texto)):
        removidos.append("invisíveis: " + ", ".join(f"U+{ord(c):04X} ×{n}" for c, n in sorted(vistos.items())))
    if tags := TAG.findall(texto):
        letras = "".join(chr(ord(c) - 0xE0000) for c in tags if 0xE0020 <= ord(c) <= 0xE007E)
        removidos.append(f"tags Unicode: {letras or f'{len(tags)} sem letra'}")
    return TAG.sub("", INVISIVEL.sub("", texto)), removidos


def _fecho(texto: str, abre: re.Match) -> int:
    """Onde termina o elemento aberto em `abre`. Sem fecho (elemento vazio ou HTML quebrado), sai só a tag."""
    fundo = 1
    for t in re.compile(rf"(?i)<(/?){abre.group(1)}\b[^>]*>").finditer(texto, abre.end()):
        fundo += -1 if t.group(1) else 1
        if not fundo:
            return t.end()
    return abre.end()


def limpar_html(texto: str) -> tuple[str, list[str]]:
    """Tira os elementos com `display:none` ou `opacity:0` e os devolve inteiros (o conteúdo é evidência)."""
    partes, ocultos, pos = [], [], 0
    while abre := OCULTO.search(texto, pos):
        fim = _fecho(texto, abre)
        partes.append(texto[pos:abre.start()])
        ocultos.append(texto[abre.start():fim])
        pos = fim
    return "".join(partes) + texto[pos:], ocultos


def varrer_instrucoes(texto: str) -> list[str]:
    """As linhas com cara de instrução ao agente. Elas ficam no texto: são dado."""
    return [linha.strip() for linha in texto.splitlines() if IMITA_INSTRUCAO.search(linha)]


def higienizar(texto: str) -> dict:
    sem_invisivel, removidos = limpar_texto(texto)
    limpo, ocultos = limpar_html(sem_invisivel)
    return {"texto_limpo": limpo, "removidos": removidos + [f"html oculto: {o}" for o in ocultos], "suspeitas": varrer_instrucoes(limpo)}
