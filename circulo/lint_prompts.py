"""Lint dos prompts e comandos do próprio loop (tools/lint_skills.py de ai-job-search, reimplementado; lá o alvo
são .claude/commands e .claude/skills, aqui o prompt é a string de várias linhas, em aspas triplas, de circulo/ e
fabrica/). Cada violação sai como `arquivo:linha: motivo`: prompt que cita arquivo do repositório ou comando
`circulo <nome>` que não existe, placeholder sem preencher e comando da CLI sem `help`. Só lê (tokenize e ast);
docstring e string de uma linha (dado, fixture) ficam de fora."""
from __future__ import annotations

import ast
import re
import tokenize
from pathlib import Path

PACOTES = ("circulo", "fabrica")
ARQUIVO = re.compile(r"(?<![\w/.{}*-])((?:circulo|fabrica|tests|docs|ops|\.claude)/[\w/.-]*\w\.(?:py|md|html|json))(?![\w*{])")
COMANDO = re.compile(r"`circulo ([a-z_]+)")
PLACEHOLDER = re.compile(r"\b(?:TODO|FIXME|TBD)[:(]|<(?:preencher|placeholder)>|[Ll]orem ipsum")
_TRIPLA = re.compile(r"""[A-Za-z]*(?:'{3}|"{3})""")
_FSTRING = tuple(getattr(tokenize, n, -1) for n in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END"))   # tokens do 3.12+
_INICIO = (None, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)


def _comandos(cli: Path) -> list[tuple[str, int, bool]]:
    """(nome, linha, tem help) de cada `add_parser` da CLI."""
    return [(n.args[0].value, n.lineno, any(k.arg == "help" for k in n.keywords))
            for n in ast.walk(ast.parse(cli.read_text(encoding="utf-8")))
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "add_parser" and n.args and isinstance(n.args[0], ast.Constant)]


def _linhas(arq: Path):
    """(linha, texto) de cada linha dos prompts do arquivo: as strings em aspas triplas, sem as docstrings."""
    anterior, abertas = None, []
    with arq.open(encoding="utf-8") as f:
        for t in tokenize.generate_tokens(f.readline):
            if t.type == _FSTRING[0]:
                abertas.append(bool(_TRIPLA.match(t.string)))
            elif t.type == _FSTRING[2]:
                abertas.pop()
            elif (t.type == _FSTRING[1] and abertas[-1]) or (t.type == tokenize.STRING and _TRIPLA.match(t.string) and anterior not in _INICIO):
                yield from enumerate(t.string.split("\n"), t.start[0])
            if t.type not in (tokenize.NL, tokenize.COMMENT):
                anterior = t.type


def violacoes(raiz: Path | str, nomes: list[str] | None = None) -> list[str]:
    """Violações do contrato dos prompts e comandos em `raiz`; com `nomes` (os arquivos de um diff), só neles."""
    raiz = Path(raiz)
    arquivos = sorted(a for p in PACOTES for a in (raiz / p).glob("*.py") if nomes is None or a.relative_to(raiz).as_posix() in nomes)
    cli = raiz / "circulo" / "cli.py"
    existentes = {nome for nome, _l, _h in _comandos(cli)} if cli.is_file() else None
    erros = []
    for arq in arquivos:
        rel = arq.relative_to(raiz).as_posix()
        if arq.name == "cli.py":
            erros += [f"{rel}:{linha}: comando `{nome}` sem help" for nome, linha, tem_help in _comandos(arq) if not tem_help]
        for linha, texto in _linhas(arq):
            erros += [f"{rel}:{linha}: cita {c}, que não existe" for c in ARQUIVO.findall(texto) if not (raiz / c).exists()]
            erros += [f"{rel}:{linha}: cita o comando `circulo {c}`, que não existe" for c in COMANDO.findall(texto)
                      if existentes is not None and c not in existentes]
            erros += [f"{rel}:{linha}: placeholder sem preencher: {m}" for m in PLACEHOLDER.findall(texto)]
    return erros
