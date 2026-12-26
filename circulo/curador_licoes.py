"""Curador de lições (pergunta do conselho #190): a lição que cita um node id de pytest que não existe em tests/ não tem
o que corrigir. Ela fecha (`obsoleta`) com a causa e reabre se o teste citado aparecer.

As lições #26, #27 e #35 tinham a mesma causa raiz ('file or directory not found'): o node id citado nunca existiu.
`alvo_inexistente` (licoes.py) só olha a ocorrência nova; o curador varre as que já estavam abertas, a cada giro.
"""
from __future__ import annotations

import ast
import re
import subprocess
import time
from pathlib import Path
from typing import Callable

from .condensador import comprimir_prosa

NODE = re.compile(r"(tests/[\w./-]+?\.py)((?:::\w+)+)")
CAUSA = "Fechada: referência a teste inexistente"
FECHAVEIS = ("aberta", "em_correcao", "reincidente")
ARQUIVO = re.compile(r"\b((?:circulo|tests)/[\w/]+\.py)\b")
ABERTAS = ("aberta", "reincidente", "sem_prevencao")
SILENCIO_DIAS = 14
CHECAGEM = re.compile(r"(?i)\bchecagem:([^;]*)")
PORTAO = re.compile(r"portão #(\d+)")
JA_CORRIGIDO = re.compile(r"(?i)\s*j[áa] corrigido\b")
COM_CHECAGEM = ("aberta", "em_correcao", "reincidente", "validada", "evidenciada")
ORCAMENTO = 4000           # caracteres do bloco de lições no prompt (~1000 tokens; o hermes-agent usa 2200 no MEMORY.md)
ARQUIVAR_DIAS = 30         # obsoleta sem uso por tanto tempo é arquivada e sai do prompt
OBSOLETA_POR_ORCAMENTO = "Obsoleta por orçamento"   # reincide se a assinatura voltar
PODAVEIS = ("validada", "evidenciada")
CABECALHO = "Erros que o círculo já cometeu (lições). Não repita nenhum deles:"
VALIDADE_DIAS = 7          # a lição `7d` (falha transitória) parada há mais que isso não entra no prompt; a `permanente` fica
TRANSITORIA = re.compile(r"(?i)JSONDecodeError|deslogad|not logged in|failed to authenticate|OAuth session expired|/login\b")
VIGENTE = "(COALESCE(validade,'permanente')!='7d' OR updated_at>=?)"   # o parâmetro é agora - VALIDADE_DIAS dias


def validade_de(assinatura: str, motivo: str) -> str:
    """`7d` para a falha transitória (conta deslogada, JSON que veio quebrado uma vez); `permanente` para o resto."""
    return "7d" if TRANSITORIA.search(f"{assinatura} {motivo}") else "permanente"


def linha_licao(r) -> str:
    return (f"- #{r['id']} [{r['status']}{', reincidiu ' + str(r['reincidencias']) + 'x' if r['reincidencias'] else ''}] "
            f"{r['assinatura']}" +("" if r["resolvida"] else f": {comprimir_prosa(str(r['prevencao']))}"))


def no_orcamento(linhas: list[str]) -> list[str]:
    """As primeiras linhas que, com o CABECALHO, cabem no ORCAMENTO: o limite é físico, nenhuma ordem o estoura."""
    out, total = [], len(CABECALHO)
    for t in linhas:
        total += len(t) + 1
        if total > ORCAMENTO:
            break
        out.append(t)
    return out


def podar(store, agora: float) -> list[str]:
    """Curator do hermes-agent, a cada giro: a obsoleta sem uso há ARQUIVAR_DIAS é arquivada (sai do prompt); se as
    lições ativas do bloco passam do ORCAMENTO, as fechadas de menor confiança e mais tempo sem uso ficam obsoletas.
    Grava em `validade_licoes` a medida do giro: tamanho do bloco ativo e a média corrida dele, quantas `7d` venceram,
    os caracteres que elas poupam e quantas vezes uma falha transitória reincidiu (a métrica licoes_abertas mostra)."""
    velhas = [r["id"] for r in store.q("SELECT id FROM licoes WHERE status='obsoleta' AND updated_at < ?",
                                       (agora - ARQUIVAR_DIAS * 86400,))]
    for lid in velhas:
        store.x("UPDATE licoes SET status='arquivada', updated_at=? WHERE id=?", (agora, lid))
    for r in store.q("SELECT id, assinatura, descricao, reincidencias FROM licoes WHERE validade IS NULL"):
        store.x("UPDATE licoes SET validade=? WHERE id=?",
                ("permanente" if r["reincidencias"] else validade_de(r["assinatura"], r["descricao"]), r["id"]))
    do_bloco = ("SELECT id, status, assinatura, prevencao, reincidencias, confianca, 0 resolvida FROM licoes "
                "WHERE classe!='ambiente' AND status NOT IN ('unida','obsoleta','arquivada') AND ")
    corte = (agora - VALIDADE_DIAS * 86400,)
    ativas = store.q(f"{do_bloco}{VIGENTE} ORDER BY confianca, updated_at", corte)
    poupado = [len(linha_licao(r)) + 1 for r in store.q(f"{do_bloco}NOT {VIGENTE}", corte)]   # as `7d` vencidas: fora do prompt
    total = len(CABECALHO) + sum(len(linha_licao(r)) + 1 for r in ativas)
    log = [f"lição #{lid} arquivada" for lid in velhas]
    for r in (r for r in ativas if r["status"] in PODAVEIS):
        if total <= ORCAMENTO:
            break
        total -= len(linha_licao(r)) + 1
        store.x("UPDATE licoes SET status='obsoleta', prevencao=?, updated_at=? WHERE id=?",
                (f"{OBSOLETA_POR_ORCAMENTO}: {r['prevencao']}"[:500], agora, r["id"]))
        log.append(f"lição #{r['id']} obsoleta por orçamento")
    antes = store.get("validade_licoes") or {"bloco_medio": 0, "amostras": 0}
    n = antes["amostras"] + 1
    voltaram = sum(r["reincidencias"] for r in store.q("SELECT assinatura, descricao, reincidencias FROM licoes WHERE reincidencias>0")
                   if validade_de(r["assinatura"], r["descricao"]) == "7d")
    store.set("validade_licoes", {"bloco_chars": total, "bloco_medio": antes["bloco_medio"] + (total - antes["bloco_medio"]) / n,
                                  "amostras": n, "vencidas": len(poupado), "poupado_chars": sum(poupado), "reincidencias": voltaram})
    return log


def node_ids(texto: str) -> list[str]:
    return list(dict.fromkeys(m.group(1) + m.group(2) for m in NODE.finditer(texto or "")))


def existe(node: str, fonte: str | None) -> bool:
    """O node id está no código-fonte do arquivo (função ou classe::método). O último nome vale como prefixo: o texto
    da lição pode ter cortado o nome no meio."""
    if fonte is None:
        return False
    _, *nomes = node.split("::")
    try:
        corpos = [ast.parse(fonte)]
    except SyntaxError:
        return True                    # sem como provar que não existe: não fecha
    for i, nome in enumerate(nomes):
        ultimo = i == len(nomes) - 1
        corpos = [n for c in corpos for n in getattr(c, "body", [])
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  and (n.name.startswith(nome) if ultimo else n.name == nome)]
        if not corpos:
            return False
    return True


def inexistentes(texto: str, ler: Callable[[str], str | None]) -> list[str]:
    """Os node ids citados no texto que não existem; `ler(arquivo)` devolve o fonte do arquivo (None = não existe)."""
    return [n for n in node_ids(texto) if not existe(n, ler(n.split("::")[0]))]


def _texto(lic) -> str:
    return " ".join(lic[k] or "" for k in ("assinatura", "descricao", "node_id", "origens"))


def curar(store, ler: Callable[[str], str | None]) -> list[str]:
    """Fecha a lição aberta cujos node ids citados não existem todos; reabre a fechada por isso se um deles aparecer."""
    log, agora = [], time.time()
    for lic in store.q(f"SELECT * FROM licoes WHERE status IN ({','.join('?' * len(FECHAVEIS))}) "
                       "OR (status IN ('obsoleta','arquivada') AND prevencao LIKE ?)", (*FECHAVEIS, CAUSA + "%")):
        citados = node_ids(_texto(lic))
        if not citados:
            continue
        faltam = inexistentes(_texto(lic), ler)
        if lic["status"] in FECHAVEIS and len(faltam) == len(citados):
            store.x("UPDATE licoes SET status='obsoleta', prevencao=?, updated_at=? WHERE id=?",
                    (f"{CAUSA} ({', '.join(faltam)}); reabre se o teste aparecer", agora, lic["id"]))
            log.append(f"lição #{lic['id']} fechada: teste inexistente")
        elif lic["status"] in ("obsoleta", "arquivada") and len(faltam) < len(citados):
            store.x("UPDATE licoes SET status='aberta', prevencao=?, updated_at=? WHERE id=?",
                    (f"Não repetir: {lic['descricao']}", agora, lic["id"]))
            log.append(f"lição #{lic['id']} reaberta: o teste citado apareceu")
    return log


def checagem_resolvivel(store, repo, checagem: str, lic: dict) -> bool:
    """A checagem cita ao menos um teste ou portão e todo teste citado existe e roda. Um id tests/arq.py::nome citado
    basta. Sem ele, a lição 'Já corrigido' (pergunta #762) só fica com um portão ativo que roda contra o código
    (comando: pytest, lint) ou com o teste de regressão dela na main (lição #50: é o que `checagem_de` grava); as
    outras, com todo portão citado ativo e que a segura (`prevencao.segura`)."""
    from .prevencao import TESTE_CITADO, irresolviveis, segura, teste_de_regressao
    portoes = [store.one("SELECT tipo FROM portoes WHERE id=? AND ativo=1", (int(n),)) for n in PORTAO.findall(checagem)]
    citados = TESTE_CITADO.findall(checagem)
    if not (portoes or citados) or any(irresolviveis(repo, checagem)):
        return False
    if any("::" in t for t in citados):
        return True
    if JA_CORRIGIDO.match(lic.get("prevencao") or ""):
        return any(p and p["tipo"] == "comando" for p in portoes) or teste_de_regressao(repo, lic) in citados
    return all(p and segura(p, lic) for p in portoes)


def exigir_checagem(store, repo) -> list[str]:
    """Lição #47 (pergunta do conselho #645): 'Já corrigido (PR #244 mergeado); checagem: ' vazia, e reincidiu 8x. A lição
    fechada ou reincidente cuja Prevenção declara uma checagem vazia ou que não resolve cai para sem_prevencao, com um
    elo 'sem_checagem' (idempotente pela checagem)."""
    from .prevencao import sem_prevencao
    from .rastro import elo
    log, agora = [], time.time()
    for lic in map(dict, store.q(f"SELECT * FROM licoes WHERE status IN ({','.join('?' * len(COM_CHECAGEM))}) "
                                 "AND prevencao LIKE '%checagem:%'", COM_CHECAGEM)):
        checagem = CHECAGEM.search(lic["prevencao"]).group(1).strip()
        if checagem_resolvivel(store, repo, checagem, lic):
            continue
        store.x("UPDATE licoes SET status='sem_prevencao', prevencao=?, updated_at=? WHERE id=?",
                (sem_prevencao(lic), agora, lic["id"]))
        elo(store, f"licao:{lic['id']}", f"checagem:{checagem or 'vazia'}", "sem_checagem", {"status": lic["status"]})
        log.append(f"lição #{lic['id']} sem prevenção: checagem '{checagem}' não resolve")
    return log


def sem_checagem(store) -> list[int]:
    """As lições ainda sem_prevencao que o curador rebaixou por checagem vazia ou que não resolve."""
    return [r["id"] for r in store.q("SELECT DISTINCT l.id FROM licoes l JOIN elos e ON e.de='licao:' || l.id "
                                     "WHERE e.relacao='sem_checagem' AND l.status='sem_prevencao' ORDER BY l.id")]


def arquivos(texto: str) -> list[str]:
    return list(dict.fromkeys(ARQUIVO.findall(texto or "")))


def elegiveis_silencio(store, coberto: Callable[[str], bool], agora: float) -> dict:
    """Só leitura (pergunta do conselho #561): a lição aberta cuja assinatura (neurônio + arquivo + código) não ocorre há
    SILENCIO_DIAS e cujo arquivo citado algum teste da main cita seria fechada como 'resolvida_por_silêncio'. A hora da
    ocorrência é a do giro em `metrics` (sem ela, `updated_at`, que nunca é anterior a ela)."""
    elegiveis, com_reincidencia, sem_teste = {}, [], []
    for lic in store.q("SELECT l.id, l.assinatura, l.descricao, l.node_id, l.origens, COALESCE(m.created_at, l.updated_at) em "
                       "FROM licoes l LEFT JOIN metrics m ON m.tick=l.ultima_tick "
                       f"WHERE l.status IN ({','.join('?' * len(ABERTAS))}) ORDER BY l.id", ABERTAS):
        if lic["em"] > agora - SILENCIO_DIAS * 86400:
            com_reincidencia.append(lic["id"])
        elif not any(coberto(a) for a in arquivos(_texto(lic))):
            sem_teste.append(lic["id"])
        else:
            elegiveis[str(lic["id"])] = time.strftime("%Y-%m-%d", time.localtime(lic["em"]))
    return {"licoes_elegiveis_silencio": len(elegiveis), "elegiveis": elegiveis, "com_reincidencia": com_reincidencia,
            "sem_teste": sem_teste, "dias": SILENCIO_DIAS}


def _git(repo: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)


def curar_no_main(store, repo) -> list[str]:
    """`curar` lendo tests/ do main (origin/main ou main); sem o main não há como provar que o teste não existe.
    Grava em sombra, todo giro, as lições elegíveis a silêncio: o teste que está na main passou no CI para entrar."""
    repo = Path(repo) if repo else None
    ref = next((r for r in ("origin/main", "main") if repo and (repo / ".git").exists()
                and _git(repo, "rev-parse", "--verify", "-q", r).returncode == 0), None)

    def coberto(arquivo: str) -> bool:
        modulo = arquivo.removesuffix(".py").replace("/", ".")
        pai, _, nome = modulo.rpartition(".")
        if ref is not None and arquivo.startswith("tests/"):
            return _git(repo, "cat-file", "-e", f"{ref}:{arquivo}").returncode == 0
        return ref is not None and _git(repo, "grep", "-q", "-F", "-e", arquivo, "-e", modulo, "-e", f"from {pai} import {nome}",
                                        ref, "--", "tests").returncode == 0
    store.set("curador_silencio", elegiveis_silencio(store, coberto, time.time()))
    if ref is None:
        return []
    fontes: dict[str, str | None] = {}

    def ler(arquivo: str) -> str | None:
        if arquivo not in fontes:
            p = _git(repo, "show", f"{ref}:{arquivo}")
            fontes[arquivo] = p.stdout if p.returncode == 0 else None
        return fontes[arquivo]
    return curar(store, ler) + exigir_checagem(store, repo)
