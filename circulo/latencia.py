"""Latência até o merge (pergunta do conselho #695): só lê as decisões do gate (tabela `merges`).

O tempo entre duas decisões consecutivas do mesmo PR conta para a etapa da primeira, pelo motivo dela: 'checks em
andamento'/'checks ausentes' = CI, 'atrás da main' = rebase, 'todos os gates passaram' = merge; o resto é 'outra'.
`mais_lentos` devolve os 5 PRs mergeados nos últimos 7 dias que mais demoraram da primeira decisão ao merge, cada um
com a etapa dominante e o percentual dela; `texto` é o que o console (`circulo latencia`) mostra."""
from __future__ import annotations

import statistics
import time

from .caminho import CI_EM_CURSO, _dur
from .neuronios import ABRIR_PR, SEM_DEPENDENCIA

JANELA = 7 * 86400
QUANTOS = 5
NOMES = {"ci": "CI", "rebase": "rebase", "merge": "merge", "outra": "outra"}
ETAPAS_LEAD = {"fila": "fila", "developer": "developer", "ci_gate": "CI/gate"}


def etapa(motivo: str) -> str:
    motivo = motivo or ""
    if motivo.startswith(CI_EM_CURSO):
        return "ci"
    if "atrás da main" in motivo:
        return "rebase"
    return "merge" if motivo.startswith("todos os gates passaram") else "outra"


def _por_etapa(decisoes) -> dict[str, float]:
    soma: dict[str, float] = {}
    for a, b in zip(decisoes, decisoes[1:], strict=False):
        e = etapa(a["reason"])
        soma[e] = soma.get(e, 0.0) + b["created_at"] - a["created_at"]
    return soma


def mais_lentos(store, agora: float | None = None, n: int = QUANTOS) -> list[dict]:
    agora = time.time() if agora is None else agora
    prs = []
    for m in store.q("SELECT pr, MIN(id) id, MIN(created_at) em FROM merges WHERE merged=1 GROUP BY pr HAVING em>=?",
                     (agora - JANELA,)):
        decisoes = store.q("SELECT reason, created_at FROM merges WHERE pr=? AND id<=? ORDER BY id", (m["pr"], m["id"]))
        total = m["em"] - decisoes[0]["created_at"]
        soma = _por_etapa(decisoes)
        dominante = max(soma, key=soma.get) if soma else "merge"
        prs.append({"pr": m["pr"], "decisoes": len(decisoes), "total_s": total, "por_etapa": soma, "etapa": dominante,
                    "pct": round(100 * soma[dominante] / total) if total > 0 else 100})
    return sorted(prs, key=lambda p: -p["total_s"])[:n]


def etapas_lead_time(store, agora: float | None = None) -> dict:
    """Pergunta do conselho #1267: o lead time de norte.medir (item criado → merge) dos PRs mergeados em 7 dias, em etapas
    contíguas — a soma de cada PR é o total: fila (item → 1ª sessão do Developer), developer (→ PR aberto), ci_gate
    (→ merge). Sem sessão registrada no rastro, a sessão conta como a abertura do PR e `sem_sessao` conta esses PRs."""
    agora = time.time() if agora is None else agora
    prs, sem_sessao = [], 0
    for p in store.q("SELECT p.number, p.created_at aberto, p.updated_at mergeado, r.created_at criado, (SELECT MIN(em) FROM elos "
                     "WHERE de='item:'||r.id AND relacao='developer' AND para LIKE 'giro:%') sessao FROM prs p "
                     "JOIN roadmap r ON r.id=p.item_id WHERE p.status='mergeado' AND p.updated_at>=?", (agora - JANELA,)):
        sem_sessao += p["sessao"] is None
        sessao = min(max(p["sessao"] or p["aberto"], p["criado"]), p["aberto"])
        prs.append({"pr": p["number"], "fila_h": (sessao - p["criado"]) / 3600, "developer_h": (p["aberto"] - sessao) / 3600,
                    "ci_gate_h": (p["mergeado"] - p["aberto"]) / 3600, "total_h": (p["mergeado"] - p["criado"]) / 3600})
    mediana = {e: round(statistics.median(p[f"{e}_h"] for p in prs), 1) for e in ETAPAS_LEAD} if prs else {}
    # itens que não viraram PR porque um portão obrigatório não tinha a dependência (os outros são dispensados)
    parados = store.one("SELECT COUNT(DISTINCT sujeito) n FROM verificacoes WHERE ponto LIKE ? AND ok=0 AND motivo LIKE ? "
                        "AND created_at>=?", (f"{ABRIR_PR}:%", f"{SEM_DEPENDENCIA}%", agora - JANELA))["n"]
    return {"prs": prs, "mediana_h": mediana, "dominante": max(mediana, key=mediana.get) if mediana else None,
            "sem_sessao": sem_sessao, "parados_portao": parados}


def texto_lead_time(d: dict) -> str:
    parados = (f"\n  {d['parados_portao']} item parado em {SEM_DEPENDENCIA} (7 dias)" if d["parados_portao"] else "")
    if not d["prs"]:
        return "Lead time por etapa: nenhum PR mergeado nos últimos 7 dias." + parados
    partes = [f"{ETAPAS_LEAD[e]} {v:g} h" + (" ◀ dominante" if e == d["dominante"] else "") for e, v in d["mediana_h"].items()]
    aviso = (f"\n  {d['sem_sessao']} PR sem sessão do Developer no rastro: a espera dele conta como fila"
             if d["sem_sessao"] else "")
    return f"Lead time (pedido → merge) de {len(d['prs'])} PRs, mediana por etapa: " + " · ".join(partes) + aviso + parados


def texto(lentos: list[dict]) -> str:
    if not lentos:
        return "Nenhum PR mergeado nos últimos 7 dias."
    linhas = [f"Os {len(lentos)} PRs mais lentos dos últimos 7 dias (primeira decisão do gate → merge):"]
    for p in lentos:
        linhas.append(f"  PR #{p['pr']}: {_dur(p['total_s'])}, {p['decisoes']} decisões — {NOMES[p['etapa']]} {p['pct']}%")
    return "\n".join(linhas)
