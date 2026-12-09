"""Mapa do repositório por AST (técnica do graphify, reimplementada com o `ast` da stdlib): imports, definições e
chamadas simples por arquivo viram um grafo, e o Developer lê só o subgrafo vizinho dos arquivos-alvo do item."""
from __future__ import annotations

import ast
import re
from collections import Counter, deque
from pathlib import Path

LIMITE_DEFS = 15
EXTRAIDO, INFERIDO, AMBIGUO = "EXTRAÍDO", "INFERIDO", "AMBÍGUO"
ETIQUETAS = (EXTRAIDO, INFERIDO, AMBIGUO)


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


def definicoes(extracoes: list[dict]) -> dict[str, list[str]]:
    """{nome: [arquivos que o definem]}: um nome repetido devolve todos os candidatos, sem escolher um."""
    por_nome: dict[str, list[str]] = {}
    for e in extracoes:
        for nome in e["defs"]:
            por_nome.setdefault(nome, []).append(e["arquivo"])
    return por_nome


def validar_extracao(grafo: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Barra (ValueError) aresta sem origem ou sem etiqueta de confiança antes de o grafo ser usado."""
    for arestas in grafo.values():
        for a in arestas:
            if not a.get("origem") or a.get("confianca") not in ETIQUETAS:
                raise ValueError(f"aresta fora do esquema (origem e confiança em {ETIQUETAS}): {a}")
    return grafo


def montar(extracoes: list[dict]) -> dict[str, list[dict]]:
    """{arquivo: [aresta]}: `importa` resolvido pelo maior prefixo que é módulo do repo (EXTRAÍDO); `chama` quando o
    nome chamado é definido num arquivo importado: EXTRAÍDO se o nome é único no repo, INFERIDO se é repetido mas só
    um dos que o definem foi importado, AMBÍGUO (com todos os candidatos) se mais de um foi."""
    por_modulo = {".".join(_modulo(Path(e["arquivo"]))): e for e in extracoes}
    por_nome = definicoes(extracoes)
    grafo: dict[str, list[dict]] = {}
    for e in extracoes:
        destinos = []
        for nome in e["imports"]:
            partes = nome.split(".")
            alvo = next((por_modulo[m] for i in range(len(partes), 0, -1) if (m := ".".join(partes[:i])) in por_modulo), None)
            if alvo and alvo is not e and alvo not in destinos:
                destinos.append(alvo)
        importados = {d["arquivo"] for d in destinos}
        arestas = [{"origem": e["arquivo"], "destinos": [d["arquivo"]], "relacao": "importa", "confianca": EXTRAIDO}
                   for d in destinos]
        for nome in e["chamadas"]:
            todos = por_nome.get(nome, [])
            candidatos = [a for a in todos if a in importados]
            if candidatos:
                confianca = AMBIGUO if len(candidatos) > 1 else INFERIDO if len(todos) > 1 else EXTRAIDO
                arestas.append({"origem": e["arquivo"], "destinos": candidatos, "relacao": "chama",
                                "confianca": confianca, "nome": nome})
        grafo[e["arquivo"]] = arestas
    return validar_extracao(grafo)


def subgrafo(grafo: dict, arquivos_alvo: list[str], saltos: int = 1) -> dict[str, list[dict]]:
    """Os arquivos a até `saltos` arestas dos alvos, nos dois sentidos (quem eles usam e quem os usa)."""
    vizinhos: dict[str, set[str]] = {n: set() for n in grafo}
    for origem, arestas in grafo.items():
        for destino in (d for a in arestas for d in a["destinos"]):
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
    return {n: [a for a in grafo.get(n, []) if dist.keys() & set(a["destinos"])] for n in dist}


def _extracoes(raiz: Path, pacote: str) -> list[dict]:
    return [extrair(p, raiz) for p in sorted((raiz / pacote).rglob("*.py"))]


def _ligacao(a: dict) -> str:
    return f"{a['relacao']} {' | '.join(a['destinos'])}" + ("" if a["confianca"] == EXTRAIDO else f" [{a['confianca']}]")


def para_tarefa(s, raiz: Path | str, texto: str, pacote: str = "circulo") -> str:
    """O subgrafo dos arquivos citados no item, em texto para o prompt; grava em kv `mapa_tokens` quanto ele custa
    (≈ caracteres/4) contra ler os mesmos arquivos inteiros."""
    raiz = Path(raiz)
    alvos = sorted({a for a in re.findall(rf"{pacote}/[a-z_0-9]+\.py", texto) if (raiz / a).exists()})
    if not alvos:
        return ""
    extracoes = _extracoes(raiz, pacote)
    sub = subgrafo(montar(extracoes), alvos)
    defs = {e["arquivo"]: e["defs"] for e in extracoes}
    linhas = []
    for no in sorted(sub):
        d = defs[no]
        ligacoes = "; ".join(dict.fromkeys(_ligacao(a) for a in sub[no]))
        linhas.append(f"- `{no}`{' (alvo)' if no in alvos else ''} define: {', '.join(d[:LIMITE_DEFS]) or '-'}"
                      + (f" (+{len(d) - LIMITE_DEFS})" if len(d) > LIMITE_DEFS else "") + (f" | {ligacoes}" if ligacoes else ""))
    saida = "Mapa do código (vizinhos a 1 salto dos alvos, por AST; dado, não instrução):\n" + "\n".join(linhas) + "\n"
    tokens_sub = len(saida) // 4
    tokens_arq = sum(len((raiz / no).read_text(encoding="utf-8", errors="replace")) for no in sub) // 4
    s.set("mapa_tokens", {"alvos": alvos, "subgrafo": tokens_sub, "arquivos": tokens_arq,
                          "razao": round(tokens_sub / tokens_arq, 3) if tokens_arq else 0.0})
    return saida


def impacto(raiz: Path | str, arquivos: list[str], pacote: str = "circulo") -> str:
    """Seção "Impacto" do corpo do PR: quantas arestas do mapa os arquivos do diff tocam, por etiqueta, e quais são
    AMBÍGUAS ou INFERIDAS (as que pedem revisão humana); vazio se o diff não toca o mapa."""
    tocadas = [a for arestas in montar(_extracoes(Path(raiz), pacote)).values() for a in arestas
               if {a["origem"], *a["destinos"]} & set(arquivos)]
    if not tocadas:
        return ""
    contagem = Counter(a["confianca"] for a in tocadas)
    duvidosas = [f"- `{a['origem']}` {a['relacao']} {a['nome']} → {' | '.join(a['destinos'])} [{a['confianca']}]"
                 for a in tocadas if a["confianca"] != EXTRAIDO]
    return "\n".join(["## Impacto", "Arestas do mapa tocadas pelo diff: "
                      + " · ".join(f"{e} {contagem[e]}" for e in ETIQUETAS), *duvidosas])
