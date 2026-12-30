"""Carregamento mínimo de contexto por etapa (hallmark, Nutlope/hallmark `skills/hallmark/SKILL.md`): cada passo
lista as referências que carrega, e carregar mais do que isso é o maior custo evitável.

`ETAPAS` diz quais SKILL.md de `.claude/skills` entram no prompt do Developer em cada etapa: a primeira sessão do
item planeja e edita (`planejar` + `editar`), as rodadas de correção são `validar`. `planejar` leva também o índice
(nome e uma linha de cada skill instalada, gravado em `.claude/skills/indice.json`) para o agente abrir só a skill que
precisa (`carregar_skill` lê o corpo sob demanda; `economia` mede o que o índice poupou, registrado no log). O
Developer pede o corpo com `[[skill:nome]]` na resposta e `ativar` o põe no prompt da rodada seguinte, até 1/3 do
orçamento, gravando as ativadas em `KV_ATIVADAS` (agentskills.io/specification). Arquivo acima de `TETO_BYTES` não entra: vira aviso no log e no prompt. `medir` dá a métrica do item: tokens
do Developer por PR mergeado e merge_sem_conserto, as 10 últimas execuções antes da mudança contra as de depois.

Por tipo de pedido (diagram-design, cathrynlavery/diagram-design `skills/diagram-design/SKILL.md`: o roteador escolhe o tipo
e carrega só o type-*.md dele): `tipo_do_pedido` escolhe entre bug, feature, doc e console; feature leva a referência de
`editar` e os outros só o arquivo de `TIPOS` (`referencia`, que registra no log o que entrou). As regras comuns ficam
num arquivo só, o de `planejar`, e os arquivos de tipo o citam pelo nome, sem cópia.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import sys
from pathlib import Path

from .condensador import _grupo, limitar_saida
from .developer import so_docs
from .skills import NOME_SKILL, PASTA, instaladas

TETO_BYTES = 8 * 1024                 # o teto de um tema no hallmark
LIMITE_RESUMO = 100
ETAPAS = {"planejar": ("karpathy-guidelines",), "editar": ("pytest-skill",), "validar": ("verification-before-completion",)}
TIPOS = {"bug": "circulo/referencias/tipo-bug.md", "doc": "circulo/referencias/tipo-doc.md", "console": "circulo/DESIGN.md"}
TELA = re.compile(r"\.html$|(?:^|/)(?:tema|painel)\.py$")
BUG = re.compile(r"lição #\d+|\b(?:bug|erro|falha|corrig|consert|regress)", re.I)
INDICE = PASTA / "indice.json"
BASE_EXECUCOES = 10
QUEDA_ALVO = 0.2
MARCA = re.compile(rf"\[\[skill:({NOME_SKILL.pattern})\]\]")
KV_ATIVADAS = "skills_ativadas"       # {título do item: [nomes das skills cujo corpo entrou no prompt]}

log = logging.getLogger(__name__)


def indice(repo_dir: Path | str) -> list[dict]:
    """Nome e a primeira frase da descrição de cada skill instalada."""
    return [{"nome": s["nome"], "resumo": re.split(r"(?<=\.)\s", s["descricao"], maxsplit=1)[0][:LIMITE_RESUMO]}
            for s in instaladas(repo_dir)]


def carregar_skill(repo_dir: Path | str, nome: str) -> str:
    """O corpo do SKILL.md (sem o frontmatter) da skill `nome`, lido só quando o Developer a pede; "" se não existe."""
    try:
        bruto = (Path(repo_dir) / PASTA / nome / "SKILL.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    return re.sub(r"\A---\r?\n.*?\n---\r?\n", "", bruto, count=1, flags=re.S)


def ativar(store, repo_dir: Path | str, titulo: str, resposta: str, orcamento: int, log: Path) -> str:
    """Os corpos das skills que `resposta` pede com `[[skill:nome]]`, para o prompt da rodada seguinte: juntos ocupam
    até 1/3 de `orcamento` (`limitar_saida`); as ativadas do item ficam em KV_ATIVADAS. "" sem pedido de skill instalada."""
    corpos = {n: c for n in dict.fromkeys(MARCA.findall(resposta)) if (c := carregar_skill(repo_dir, n))}
    if not corpos:
        return ""
    ativadas = store.get(KV_ATIVADAS) or {}
    store.set(KV_ATIVADAS, {**ativadas, titulo[:120]: sorted({*ativadas.get(titulo[:120], ()), *corpos})})
    return "\n" + limitar_saida("\n\n".join(f"Skill {n} (pedida com [[skill:{n}]]):\n{c.strip()}" for n, c in corpos.items()),
                                orcamento, log) + "\n"


def economia(repo_dir: Path | str) -> dict:
    """Tokens (≈ caracteres/4) do índice que vai no prompt contra os de todos os corpos das skills juntos."""
    linhas = indice(repo_dir)
    return {"skills": len(linhas), "tokens_indice": sum(len(f"- {s['nome']}: {s['resumo']}\n") for s in linhas) // 4,
            "tokens_corpos": sum(len(carregar_skill(repo_dir, s["nome"])) for s in linhas) // 4}


def carregar(repo_dir: Path | str, etapa: str, teto: int = TETO_BYTES) -> tuple[list[tuple[str, str]], list[str]]:
    """Os arquivos da etapa (ou do tipo de pedido, se `etapa` é um de TIPOS) até o teto, como (caminho, texto), e um
    aviso por arquivo que passou do teto."""
    arquivos, avisos = [], []
    for caminho in [TIPOS[etapa]] if etapa in TIPOS else [f"{PASTA}/{nome}/SKILL.md" for nome in ETAPAS[etapa]]:
        try:
            bruto = (Path(repo_dir) / caminho).read_bytes()
        except OSError:
            continue
        if len(bruto) > teto:
            avisos.append(f"{caminho} tem {len(bruto)} bytes, acima do teto de {teto}: não carregado")
            log.warning("contexto da etapa %s: %s", etapa, avisos[-1])
            continue
        arquivos.append((caminho, bruto.decode("utf-8", errors="replace")))
    return arquivos, avisos


def texto(repo_dir: Path | str, etapa: str) -> str:
    """O contexto da etapa para o prompt: o índice (só em `planejar`, regravando o indice.json se mudou), os arquivos dela e os avisos de teto."""
    partes = []
    if etapa == "planejar" and (linhas := indice(repo_dir)):
        arq, conteudo = Path(repo_dir) / INDICE, json.dumps(linhas, ensure_ascii=False, indent=1) + "\n"
        if not arq.is_file() or arq.read_text(encoding="utf-8") != conteudo:
            arq.write_text(conteudo, encoding="utf-8")
        partes.append(f"Índice das skills em {PASTA} (abra só o SKILL.md que a tarefa pedir, ou escreva [[skill:nome]] na resposta e o corpo vem na rodada seguinte):\n"
                      + "\n".join(f"- {s['nome']}: {s['resumo']}" for s in linhas))
        e = economia(repo_dir)
        log.info("índice de %d skills: %d tokens no prompt; economizou %d tokens frente aos corpos",
                 e["skills"], e["tokens_indice"], e["tokens_corpos"] - e["tokens_indice"])
    arquivos, avisos = carregar(repo_dir, etapa)
    partes += [f"Referência da etapa {etapa} ({caminho}):\n{conteudo.strip()}" for caminho, conteudo in arquivos]
    partes += [f"Aviso: {a}" for a in avisos]
    return "".join(f"\n{p}\n" for p in partes)


def tipo_do_pedido(contexto: dict) -> str:
    """bug, feature, doc ou console: os arquivos que o pedido cita decidem doc e console; o título, bug."""
    if so_docs(contexto):
        return "doc"
    if any(TELA.search(a) for a in contexto.get("arquivos") or []):
        return "console"
    return "bug" if BUG.search(contexto.get("titulo") or "") else "feature"


def referencia(repo_dir: Path | str, tipo: str) -> str:
    """Só o arquivo de instrução do tipo do pedido (TIPOS) para o prompt, e os avisos de teto; o log diz qual entrou."""
    arquivos, avisos = carregar(repo_dir, tipo)
    log.info("referências do tipo %s no prompt: %s", tipo, ", ".join(c for c, _ in arquivos) or "nenhuma")
    partes = [f"Referência do tipo {tipo} ({caminho}):\n{conteudo.strip()}" for caminho, conteudo in arquivos]
    return "".join(f"\n{p}\n" for p in partes + [f"Aviso: {a}" for a in avisos])


def medir(conn, desde: float, n: int = BASE_EXECUCOES) -> dict:
    """As `n` últimas execuções (PRs) antes de `desde` contra as de depois: tokens do Developer por PR mergeado e
    merge_sem_conserto; `ok` se os tokens caem ao menos QUEDA_ALVO sem queda em merge_sem_conserto."""
    sql = ("SELECT p.status, p.consertos, (SELECT COALESCE(SUM(l.tokens),0) FROM llm_calls l WHERE l.papel='developer' "
           "AND l.entrada=p.titulo) FROM prs p WHERE ")
    base = _grupo(conn.execute(sql + "p.created_at<? ORDER BY p.created_at DESC LIMIT ?", (desde, n)).fetchall())
    depois = _grupo(conn.execute(sql + "p.created_at>=?", (desde,)).fetchall())
    ok = None
    if base["tokens_por_pr"] and depois["tokens_por_pr"] is not None:
        ok = (depois["tokens_por_pr"] <= base["tokens_por_pr"] * (1 - QUEDA_ALVO)
              and depois["merge_sem_conserto"] >= base["merge_sem_conserto"])
    return {"base": base, "depois": depois, "ok": ok}


if __name__ == "__main__":                       # python -m circulo.contexto_por_etapa <banco> <desde (epoch)>
    print(json.dumps(medir(sqlite3.connect(sys.argv[1]), float(sys.argv[2])), ensure_ascii=False))
