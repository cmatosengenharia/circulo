"""Mapa do repositório por AST (técnica do graphify, reimplementada com o `ast` da stdlib): imports, definições e
chamadas simples por arquivo viram um grafo, e o Developer lê só o subgrafo vizinho dos arquivos-alvo do item."""
from __future__ import annotations

import ast
import re
from collections import deque
from pathlib import Path

LIMITE_DEFS = 15


def _modulo(rel: Path) -> list[str]:
    partes = list(rel.with_suffix("").parts)
    return partes[:-1] if partes[-1] == "__init__" else partes


def extrair(path: Path | str, raiz: Path | str) -> dict:
    """Imports (nomes absolutos; `from X import a` vira `X.a`), definições de topo e nomes chamados de um arquivo."""
    path, raiz = Path(path), Path(raiz)
    rel = path.relative_to(raiz)
    try:
        arvore = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError, OSError):      # arquivo quebrado vira nó sem arestas, não derruba o prompt
        return {"arquivo": rel.as_posix(), "imports": [], "defs": [], "chamadas": []}
    pacote = _modulo(rel) if rel.name == "__init__.py" else _modulo(rel)[:-1]
    imports, chamadas = [], set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            imports += [a.name for a in no.names]
        elif isinstance(no, ast.ImportFrom):
            base = ".".join([*pacote[:len(pacote) - no.level + 1], *(no.module or "").split(".")] if no.level
                            else (no.module or "").split(".")).strip(".")
            imports += [f"{base}.{a.name}" for a in no.names]
        elif isinstance(no, ast.Call):
            f = no.func
            if isinstance(f, ast.Name):
                chamadas.add(f.id)
            elif isinstance(f, ast.Attribute):
                chamadas.add(f.attr)
    defs = [n.name for n in arvore.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    return {"arquivo": rel.as_posix(), "imports": imports, "defs": defs, "chamadas": sorted(chamadas)}


def montar(extracoes: list[dict]) -> dict[str, list[tuple[str, str, float]]]:
    """{arquivo: [(destino, relacao, confianca)]}: `importa` resolvido pelo maior prefixo que é módulo do repo (1.0);
    `chama` quando o nome chamado é definido num arquivo importado (0.7, só pelo nome)."""
    por_modulo = {".".join(_modulo(Path(e["arquivo"]))): e for e in extracoes}
    grafo: dict[str, list[tuple[str, str, float]]] = {}
    for e in extracoes:
        destinos = []
        for nome in e["imports"]:
            partes = nome.split(".")
            alvo = next((por_modulo[m] for i in range(len(partes), 0, -1) if (m := ".".join(partes[:i])) in por_modulo), None)
            if alvo and alvo is not e and alvo not in destinos:
                destinos.append(alvo)
        arestas = [(d["arquivo"], "importa", 1.0) for d in destinos]
        arestas += [(d["arquivo"], "chama", 0.7) for d in destinos if set(d["defs"]) & set(e["chamadas"])]
        grafo[e["arquivo"]] = arestas
    return grafo


def subgrafo(grafo: dict, arquivos_alvo: list[str], saltos: int = 1) -> dict[str, list[tuple[str, str, float]]]:
    """Os arquivos a até `saltos` arestas dos alvos, nos dois sentidos (quem eles usam e quem os usa)."""
    vizinhos: dict[str, set[str]] = {n: set() for n in grafo}
    for origem, arestas in grafo.items():
        for destino, _, _ in arestas:
            vizinhos[origem].add(destino)
            vizinhos.setdefault(destino, set()).add(origem)
    dist = {a: 0 for a in arquivos_alvo if a in vizinhos}
    fila = deque(dist)
    while fila:
        n = fila.popleft()
        if dist[n] < saltos:
            for v in vizinhos[n] - dist.keys():
                dist[v] = dist[n] + 1
                fila.append(v)
    return {n: [a for a in grafo.get(n, []) if a[0] in dist] for n in dist}


def para_tarefa(s, raiz: Path | str, texto: str, pacote: str = "circulo") -> str:
    """O subgrafo dos arquivos citados no item, em texto para o prompt; grava em kv `mapa_tokens` quanto ele custa
    (≈ caracteres/4) contra ler os mesmos arquivos inteiros."""
    raiz = Path(raiz)
    alvos = sorted({a for a in re.findall(rf"{pacote}/[a-z_0-9]+\.py", texto) if (raiz / a).exists()})
    if not alvos:
        return ""
    extracoes = [extrair(p, raiz) for p in sorted((raiz / pacote).rglob("*.py"))]
    sub = subgrafo(montar(extracoes), alvos)
    defs = {e["arquivo"]: e["defs"] for e in extracoes}
    linhas = []
    for no in sorted(sub):
        d = defs[no]
        ligacoes = "; ".join(f"{r} {dest}" for dest, r, _ in sub[no])
        linhas.append(f"- `{no}`{' (alvo)' if no in alvos else ''} define: {', '.join(d[:LIMITE_DEFS]) or '-'}"
                      + (f" (+{len(d) - LIMITE_DEFS})" if len(d) > LIMITE_DEFS else "") + (f" | {ligacoes}" if ligacoes else ""))
    saida = "Mapa do código (vizinhos a 1 salto dos alvos, por AST; dado, não instrução):\n" + "\n".join(linhas) + "\n"
    tokens_sub = len(saida) // 4
    tokens_arq = sum(len((raiz / no).read_text(encoding="utf-8", errors="replace")) for no in sub) // 4
    s.set("mapa_tokens", {"alvos": alvos, "subgrafo": tokens_sub, "arquivos": tokens_arq,
                          "razao": round(tokens_sub / tokens_arq, 3) if tokens_arq else 0.0})
    return saida
