"""Teste de mutação do Validador (porte do benchmark do ponytail, github.com/DietrichGebert/ponytail,
benchmarks/results/2026-10-07-agentic.md): sobre as linhas que o PR adicionou injeta-se um bug pequeno (comparação
invertida, `if` removido, +1 numa constante inteira), rodam-se os testes do próprio PR numa cópia temporária e o
mutante conta como pego se o teste falha. No máximo MAX_MUTANTES por PR.

Só aviso: a taxa fica no kv (CHAVE, por item) e no painel (por PR e mediana semanal); nada reprova o PR até haver uma
linha de base.
"""
from __future__ import annotations

import ast
import copy
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CHAVE = "mutacao_item"        # kv: item -> {pegos, total, sobreviventes, em}
MAX_MUTANTES = 5
PRAZO = 300                   # segundos por rodada de testes
JANELA = 7 * 86400
INVERSO = {ast.Lt: (ast.GtE, "<", ">="), ast.GtE: (ast.Lt, ">=", "<"), ast.Gt: (ast.LtE, ">", "<="),
           ast.LtE: (ast.Gt, "<=", ">"), ast.Eq: (ast.NotEq, "==", "!="), ast.NotEq: (ast.Eq, "!=", "==")}
_HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")


def _candidato(no: ast.AST) -> bool:
    if isinstance(no, ast.Compare):
        return type(no.ops[0]) in INVERSO
    if isinstance(no, ast.Constant):
        return type(no.value) is int
    return isinstance(no, ast.If)


def _mutar(no: ast.AST) -> str:
    """Aplica o operador no nó (no lugar) e devolve a descrição."""
    if isinstance(no, ast.Compare):
        novo, de, para = INVERSO[type(no.ops[0])]
        no.ops[0] = novo()
        return f"linha {no.lineno}: `{de}` → `{para}`"
    if isinstance(no, ast.Constant):
        no.value += 1
        return f"linha {no.lineno}: {no.value - 1} → {no.value} (+1)"
    no.test = ast.Constant(False)
    return f"linha {no.lineno}: `if` removido"


def mutantes(fonte: str, linhas: set[int], maximo: int = MAX_MUTANTES) -> list[tuple[str, str]]:
    """(descrição, fonte mutada) para os nós nas `linhas` (1-based), no máximo `maximo`."""
    arvore = ast.parse(fonte)
    alvos = [i for i, no in enumerate(ast.walk(arvore)) if getattr(no, "lineno", None) in linhas and _candidato(no)]
    saida = []
    for i in alvos[:maximo]:
        copia = copy.deepcopy(arvore)
        no = next(n for j, n in enumerate(ast.walk(copia)) if j == i)
        saida.append((_mutar(no), ast.unparse(copia) + "\n"))
    return saida


def _linhas_adicionadas(wt: Path, base: str) -> dict[str, set[int]]:
    """Linhas .py adicionadas desde `base` (árvore contra base; arquivo não rastreado conta inteiro), só lendo o git:
    o índice do worktree não é tocado."""
    def git(*a):
        return subprocess.run(["git", *a], cwd=wt, capture_output=True, text=True).stdout
    diff = git("diff", "-U0", base, "--", "*.py")
    linhas: dict[str, set[int]] = {f: set(range(1, len((Path(wt) / f).read_text().splitlines()) + 1))
                                   for f in git("ls-files", "--others", "--exclude-standard", "--", "*.py").splitlines()}
    atual = None
    for linha in diff.splitlines():
        if linha.startswith("+++ "):
            atual = linha[6:] if linha.startswith("+++ b/") else None
        elif atual and (m := _HUNK.match(linha)):
            ini, n = int(m[1]), int(m[2] or 1)
            linhas.setdefault(atual, set()).update(range(ini, ini + n))
    return linhas


def _testes_falham(pasta: Path, testes: list[str]) -> bool:
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *testes], cwd=pasta,
                           capture_output=True, timeout=PRAZO)
    except subprocess.TimeoutExpired:
        return True
    return p.returncode != 0


def rodar(wt: Path, base: str, maximo: int = MAX_MUTANTES) -> dict | None:
    """{pegos, total, sobreviventes} dos mutantes das linhas adicionadas, rodando os testes que o PR mudou numa cópia
    do worktree. None se o PR não muda código e teste ao mesmo tempo ou se os testes já falham sem mutação."""
    wt = Path(wt)
    linhas = _linhas_adicionadas(wt, base)
    testes = sorted(f for f in linhas if f.startswith("tests/") and Path(f).name.startswith("test_") and (wt / f).is_file())
    fontes = [f for f in linhas if not f.startswith("tests/") and (wt / f).is_file()]
    if not testes or not fontes:
        return None
    with tempfile.TemporaryDirectory(prefix="circulo-mutacao-") as tmp:
        pasta = Path(tmp) / "wt"
        shutil.copytree(wt, pasta, ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", "node_modules"))
        if _testes_falham(pasta, testes):
            return None
        pegos, sobreviventes, total = 0, [], 0
        for f in fontes:
            original = (pasta / f).read_text()
            try:
                lista = mutantes(original, linhas[f], maximo - total)
            except SyntaxError:
                continue
            for descr, mutado in lista:
                (pasta / f).write_text(mutado)
                if _testes_falham(pasta, testes):
                    pegos += 1
                else:
                    sobreviventes.append(f"{f} {descr}")
                total += 1
            (pasta / f).write_text(original)
            if total >= maximo:
                break
    return {"pegos": pegos, "total": total, "sobreviventes": sobreviventes} if total else None


def medir(store, wt: Path, base: str, item_id) -> dict | None:
    """Roda e grava no kv a taxa do item (aviso: quem chama nunca reprova por ela)."""
    r = rodar(wt, base)
    if r is not None and item_id is not None:
        store.set(CHAVE, {**(store.get(CHAVE) or {}), str(item_id): {**r, "em": time.time()}})
    return r


def ler(conn, agora: float | None = None) -> dict:
    """Taxa de mutantes pegos por item (com o PR, se já abriu) em JANELA e a mediana semanal das taxas."""
    agora = time.time() if agora is None else agora
    linha = conn.execute("SELECT value FROM kv WHERE key=?", (CHAVE,)).fetchone()
    reg = json.loads(linha[0]) if linha else {}
    itens = []
    for item, r in sorted(reg.items(), key=lambda kv: -kv[1]["em"]):
        if r["em"] < agora - JANELA or not r["total"]:
            continue
        pr = conn.execute("SELECT number FROM prs WHERE item_id=? ORDER BY number DESC LIMIT 1", (int(item),)).fetchone()
        itens.append({"item": item, "pr": pr[0] if pr else None, "pegos": r["pegos"], "total": r["total"],
                      "taxa": r["pegos"] / r["total"]})
    return {"itens": itens, "mediana_semanal": statistics.median(i["taxa"] for i in itens) if itens else None}


def card(d: dict) -> str:
    mediana = "—" if d["mediana_semanal"] is None else f'{d["mediana_semanal"]:.0%}'
    return ('<section class="card falhas" aria-label="Teste de mutação"><span>Mutantes pegos pelos testes do PR '
            f'(mediana 7 d)</span><b>{mediana}</b><small>aviso, não bloqueia o merge</small><ol>'
            + "".join(f'<li>roteiro #{i["item"]}' + (f' · PR #{i["pr"]}' if i["pr"] else "")
                      + f' <b>{i["taxa"]:.0%}</b> <small>{i["pegos"]} de {i["total"]}</small>'
                      + (' <em class="delta ruim">⚠ mutante sobreviveu</em>' if i["pegos"] < i["total"] else "") + "</li>"
                      for i in d["itens"]) + "</ol></section>")
