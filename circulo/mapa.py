"""Mapa do repositório por AST (técnica do graphify, reimplementada com o `ast` da stdlib): imports, definições e
chamadas simples por arquivo viram um grafo, e o Developer lê só o subgrafo vizinho dos arquivos-alvo do item."""
from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import re
import subprocess
from collections import Counter, deque
from pathlib import Path

from .indice_simbolos import Simbolo, extrair_simbolos, verificar_perda

LIMITE_DEFS = 15
EXTRAIDO, INFERIDO, AMBIGUO = "EXTRAÍDO", "INFERIDO", "AMBÍGUO"
ETIQUETAS = (EXTRAIDO, INFERIDO, AMBIGUO)
ARQUIVO = "mapa_fingerprints.json"      # dentro do .git (git rev-parse --git-path): nunca vai para um commit
RELATORIO = "mapa_simbolos_perdidos.json"   # ao lado do ARQUIVO: a última publicação barrada; some quando o mapa avança
POLITICA = 1                            # versão do que `extrair` e `impressao` guardam: mudou, o mapa salvo é refeito
SKIP, PARTIAL, FULL = "SKIP", "PARTIAL", "FULL"
LIMITE_PARCIAL = 0.3                    # fração dos arquivos do mapa acima da qual PARTIAL vira FULL


def _modulo(rel: Path) -> list[str]:
    partes = list(rel.with_suffix("").parts)
    return partes[:-1] if partes[-1] == "__init__" else partes


def extrair(path: Path | str, raiz: Path | str, texto: str | None = None) -> dict:
    """Imports (nomes absolutos; `from X import a` vira `X.a`), definições de topo e nomes chamados de um arquivo
    (do disco, ou de `texto` quando dado)."""
    path, raiz = Path(path), Path(raiz)
    rel = path.relative_to(raiz)
    try:
        texto = path.read_text(encoding="utf-8") if texto is None else texto
        arvore = ast.parse(texto)
    except (SyntaxError, ValueError, OSError):      # arquivo quebrado vira nó sem arestas, não derruba o prompt
        return {"arquivo": rel.as_posix(), "imports": [], "defs": [], "chamadas": [], "simbolos": [], "assinaturas": []}
    pacote = _modulo(rel) if rel.name == "__init__.py" else _modulo(rel)[:-1]
    imports, chamadas, assinaturas = [], set(), []
    for no in ast.walk(arvore):
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assinaturas.append(f"{no.name}({ast.unparse(no.args)})")
        elif isinstance(no, ast.Import):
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
    return {"arquivo": rel.as_posix(), "imports": imports, "defs": defs, "chamadas": sorted(chamadas),
            "simbolos": extrair_simbolos(rel.as_posix(), texto), "assinaturas": sorted(assinaturas)}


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


def impressao(e: dict) -> str:
    """Hash da assinatura estrutural do arquivo (imports, definições, nomes chamados e a assinatura de cada função e
    método): comentário, docstring, espaço e corpo que não mudam nada disso dão o mesmo hash."""
    return hashlib.sha1(json.dumps([e["imports"], e["defs"], e["chamadas"], e["assinaturas"]]).encode()).hexdigest()


def _git(raiz: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True, check=True).stdout


def _no_commit(raiz: Path, commit: str, rel: str) -> dict | None:
    """A extração de `rel` como está em `commit` (None se o arquivo não existe lá)."""
    try:
        return extrair(raiz / rel, raiz, _git(raiz, "show", f"{commit}:{rel}"))
    except subprocess.CalledProcessError:
        return None


def classificar_mudanca(raiz: Path | str, commit_base: str, commit_atual: str, impressoes: dict[str, str],
                        pacote: str = "circulo") -> tuple[str, dict[str, dict | None]]:
    """SKIP, PARTIAL ou FULL de `commit_base` a `commit_atual` (`git diff --name-status -z` só no pacote: docs/,
    .lock e as saídas do Redator técnico não contam), com a extração nova de cada arquivo cuja impressão mudou
    (None = apagado). Mudança em mais de LIMITE_PARCIAL dos arquivos vira FULL."""
    raiz = Path(raiz)
    campos = _git(raiz, "diff", "--name-status", "-z", commit_base, commit_atual, "--", pacote).split("\0")
    tocados, i = set(), 0
    while i < len(campos) - 1:
        n = 3 if campos[i][0] in "RC" else 2       # renomeado/copiado traz origem e destino
        tocados.update(campos[i + 1:i + n])
        i += n
    mudados: dict[str, dict | None] = {}
    for rel in sorted(t for t in tocados if t.endswith(".py")):
        e = _no_commit(raiz, commit_atual, rel)
        if e is None or impressao(e) != impressoes.get(rel):
            mudados[rel] = e
    if not mudados:
        return SKIP, {}
    return (FULL if len(mudados) > LIMITE_PARCIAL * len(impressoes) else PARTIAL), mudados


def mapa_defasado(raiz: Path | str, pacote: str = "circulo") -> int:
    """Commits do pacote entre o commit do mapa salvo e o HEAD (técnica do Understand-Anything: o aviso de mapa
    velho na abertura da sessão); 0 se o mapa está no HEAD, se a mudança é SKIP (docs, comentário) ou sem mapa salvo."""
    raiz = Path(raiz)
    try:
        salvo = json.loads((raiz / _git(raiz, "rev-parse", "--git-path", ARQUIVO).strip()).read_text(encoding="utf-8"))
        if classificar_mudanca(raiz, salvo["commit"], "HEAD", salvo["impressoes"], pacote)[0] == SKIP:
            return 0
        return int(_git(raiz, "rev-list", "--count", f"{salvo['commit']}..HEAD", "--", pacote))
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):   # salvo corrompido: o próximo FULL refaz
        return 0


def simbolos_perdidos(raiz: Path, commit_atual: str, antes: list[dict], depois: dict[str, dict | None]) -> list[Simbolo]:
    """Funções, classes e métodos do baseline que sumiram do mapa novo e que o fonte em `commit_atual` ainda define
    (técnica do Understand-Anything: só deleção confirmada no fonte passa; símbolo órfão barra a publicação)."""
    velhos = [tuple(x) for e in antes for x in e["simbolos"]]
    novos = [tuple(x) for e in depois.values() if e for x in e["simbolos"]]
    fonte = {}
    for arquivo in {a for a, _, _ in set(velhos) - set(novos)}:
        with contextlib.suppress(subprocess.CalledProcessError):      # arquivo apagado: nada no fonte
            fonte[arquivo] = _git(raiz, "show", f"{commit_atual}:{arquivo}")
    return verificar_perda(velhos, novos, fonte)


def _extracoes_incrementais(raiz: Path, pacote: str, s) -> tuple[list[dict], list[str]]:
    """As extrações do mapa (e os arquivos reanalisados) a partir das salvas no commit-base: SKIP reaproveita tudo sem
    gravar, PARTIAL reextrai só os arquivos mudados, FULL (sem mapa salvo, POLITICA mudada ou base sumida) reextrai o
    pacote. O commit-base só avança junto com o mapa, numa troca atômica do arquivo; edições ainda não commitadas são lidas do
    disco por cima, sem entrar no salvo. Antes de gravar, símbolo do baseline sumido que o fonte ainda define ganha uma
    única reextração do commit; se continuar órfão, o mapa salvo não avança, o RELATORIO é gravado e o motivo vira
    lição (a chamada seguinte tenta de novo). Fora de um repositório git, extrai tudo."""
    try:
        atual = _git(raiz, "rev-parse", "HEAD").strip()
        arquivo = raiz / _git(raiz, "rev-parse", "--git-path", ARQUIVO).strip()
    except (OSError, subprocess.CalledProcessError):
        extracoes = _extracoes(raiz, pacote)
        return extracoes, [e["arquivo"] for e in extracoes]
    salvo = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None
    if salvo and (salvo.get("politica") != POLITICA or not all("simbolos" in e for e in salvo["extracoes"])):
        salvo = None                        # mapa de outra política ou de antes do índice de símbolos: refaz inteiro
    base = salvo["commit"] if salvo else None
    try:
        classe, mudados = (classificar_mudanca(raiz, base, atual, salvo["impressoes"], pacote)
                           if salvo else (FULL, {}))
    except subprocess.CalledProcessError:
        classe, mudados, base = FULL, {}, None     # base sumida: não há diff contra o que conferir perdas
    sujos = {a for a in _git(raiz, "diff", "--name-only", "-z", "HEAD", "--", pacote).split("\0")
             + _git(raiz, "ls-files", "-o", "--exclude-standard", "-z", "--", pacote).split("\0") if a.endswith(".py")}
    relatorio = arquivo.with_name(RELATORIO)
    if classe == SKIP:
        relatorio.unlink(missing_ok=True)
        return _no_disco(raiz, salvo["extracoes"], sujos, [])
    if classe == PARTIAL:
        por_arquivo = {e["arquivo"]: e for e in salvo["extracoes"]} | mudados
    else:                                   # o disco, menos o que ainda não foi commitado: o salvo é o do commit
        por_arquivo = {e["arquivo"]: e for e in _extracoes(raiz, pacote)} | {a: _no_commit(raiz, atual, a) for a in sujos}
    if base and (orfaos := simbolos_perdidos(raiz, atual, salvo["extracoes"], por_arquivo)):
        por_arquivo |= {a: _no_commit(raiz, atual, a) for a in {o[0] for o in orfaos}}
        if orfaos := simbolos_perdidos(raiz, atual, salvo["extracoes"], por_arquivo):
            from .licoes import Licoes
            relatorio.write_text(json.dumps({"base": base, "commit": atual, "perdidos": orfaos}), encoding="utf-8")
            Licoes(s).verificar("mapa:simbolos", False, sujeito=f"mapa {base[:7]}..{atual[:7]}",
                                motivo="símbolo sumiu do mapa e continua no fonte: "
                                + ", ".join(f"{a}:{n}" for a, _, n in orfaos[:10]),
                                assinatura="mapa:simbolo_orfao")
            return _no_disco(raiz, salvo["extracoes"], sujos, [])
    relatorio.unlink(missing_ok=True)
    extracoes = [por_arquivo[a] for a in sorted(por_arquivo) if por_arquivo[a] is not None]
    temp = arquivo.with_suffix(".tmp")
    temp.write_text(json.dumps({"politica": POLITICA, "commit": atual, "impressoes": {e["arquivo"]: impressao(e) for e in extracoes},
                                "extracoes": extracoes}), encoding="utf-8")
    os.replace(temp, arquivo)
    return _no_disco(raiz, extracoes, sujos, list(mudados) if classe == PARTIAL else [e["arquivo"] for e in extracoes])


def _no_disco(raiz: Path, extracoes: list[dict], sujos: set[str], lidos: list[str]) -> tuple[list[dict], list[str]]:
    """Sobrepõe às extrações do commit os .py do pacote mudados no disco (rastreados ou novos) e ainda não
    commitados; apagado no disco sai do mapa."""
    if not sujos:
        return extracoes, lidos
    por_arquivo = {e["arquivo"]: e for e in extracoes} | {a: extrair(raiz / a, raiz) for a in sujos if (raiz / a).exists()}
    return [por_arquivo[a] for a in sorted(por_arquivo) if a not in sujos or (raiz / a).exists()], [*lidos, *sorted(sujos)]


def _ligacao(a: dict) -> str:
    return f"{a['relacao']} {' | '.join(a['destinos'])}" + ("" if a["confianca"] == EXTRAIDO else f" [{a['confianca']}]")


def para_tarefa(s, raiz: Path | str, texto: str, pacote: str = "circulo") -> str:
    """O subgrafo dos arquivos citados no item, em texto para o prompt; grava em kv `mapa_tokens` quanto ele custa
    (≈ caracteres/4) contra ler os mesmos arquivos inteiros, e quanto do pacote foi reanalisado (`reanalisado` contra
    `pacote`: 0 em SKIP)."""
    raiz = Path(raiz)
    alvos = sorted({a for a in re.findall(rf"{pacote}/[a-z_0-9]+\.py", texto) if (raiz / a).exists()})
    if not alvos:
        return ""
    extracoes, reanalisados = _extracoes_incrementais(raiz, pacote, s)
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
    tamanho = {e["arquivo"]: (raiz / e["arquivo"]).stat().st_size // 4 for e in extracoes}
    s.set("mapa_tokens", {"alvos": alvos, "subgrafo": tokens_sub, "arquivos": tokens_arq,
                          "reanalisado": sum(tamanho.get(a, 0) for a in reanalisados), "pacote": sum(tamanho.values()),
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
