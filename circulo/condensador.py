"""Condensador rolante do contexto do Developer, portado do LLMSummarizingCondenser do OpenHands (item #366).

Fonte: https://docs.openhands.dev/sdk/arch/condenser. Chamado a cada passo: se o histórico passa de max_size, os
eventos do meio viram um único evento 'condensacao' com os ids esquecidos e um resumo; os keep_first primeiros e os
mais recentes ficam intactos. O resumo padrão é determinístico (último erro, arquivos tocados, decisões do gate) e
herda o de uma condensação anterior, então recondensar não perde nada; `resumir` troca-o por um LLM, se quiserem.
`comparar` mede o efeito: tokens do Developer por PR mergeado e merge_sem_conserto, itens com e sem condensação;
`veredito` só aceita a economia se merge_sem_conserto ficar na meta do Norte (0,7).

Eventos: dicts com 'id', 'tipo' ('erro' | 'arquivo' | 'gate' | outro), 'texto' e, quando há, 'arquivo'.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import estados

ESQUEMA = """
CREATE TABLE IF NOT EXISTS condensacoes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER,
  esquecidos TEXT NOT NULL,
  resumo TEXT NOT NULL,
  antes INTEGER NOT NULL,
  depois INTEGER NOT NULL,
  created_at REAL NOT NULL
)"""


@dataclass
class Condensacao:
    eventos: list[dict]
    esquecidos: list


def _fatos(meio: list[dict]) -> dict:
    fatos: dict = {"erro": None, "arquivos": [], "gate": []}
    for e in meio:
        anterior = e.get("fatos") if e.get("tipo") == "condensacao" else None
        if anterior:
            fatos["erro"] = anterior["erro"] or fatos["erro"]
            fatos["arquivos"] += anterior["arquivos"]
            fatos["gate"] += anterior["gate"]
        elif e.get("tipo") == "erro":
            fatos["erro"] = e.get("texto")
        elif e.get("tipo") == "gate":
            fatos["gate"].append(e.get("texto"))
        if e.get("arquivo"):
            fatos["arquivos"].append(e["arquivo"])
    fatos["arquivos"] = list(dict.fromkeys(fatos["arquivos"]))
    return fatos


def resumo_deterministico(fatos: dict) -> str:
    return "\n".join((f"Último erro: {fatos['erro'] or 'nenhum'}",
                      f"Arquivos tocados: {', '.join(fatos['arquivos']) or 'nenhum'}",
                      f"Decisões do gate: {'; '.join(fatos['gate']) or 'nenhuma'}"))


def condensar(eventos: list[dict], max_size: int, keep_first: int = 2,
              resumir: Callable[[list[dict]], str] | None = None) -> Condensacao:
    """Até max_size eventos: keep_first primeiros + 1 resumo + os mais recentes que couberem."""
    if len(eventos) <= max_size:
        return Condensacao(list(eventos), [])
    cauda = max_size - keep_first - 1
    if cauda < 1:
        raise ValueError("max_size precisa caber keep_first, o resumo e ao menos um evento recente")
    meio = eventos[keep_first:len(eventos) - cauda]
    esquecidos = []
    for e in meio:
        esquecidos += e.get("esquecidos", []) if e.get("tipo") == "condensacao" else [e["id"]]
    fatos = _fatos(meio)
    texto = resumir(meio) if resumir else resumo_deterministico(fatos)
    resumo = {"id": f"condensacao:{esquecidos[-1]}", "tipo": "condensacao", "texto": texto,
              "esquecidos": esquecidos, "fatos": fatos}
    return Condensacao([*eventos[:keep_first], resumo, *eventos[len(eventos) - cauda:]], esquecidos)


def comprimir_historico(msgs: list[dict], limite: int, llm, store, n_protegidos: int = 3) -> list[dict]:
    """Preflight do hermes-agent (NousResearch): passando de metade da janela `limite` (tokens ≈ len/4), o modelo
    pequeno resume as mensagens do meio numa só; as n_protegidas primeiras e últimas ficam. Original e resumo vão
    para o kv 'compressao_historico'. Resumo falho devolve o histórico intacto. Limiar e N a calibrar.
    Antes de medir e de resumir, as saídas antigas de ferramenta passam por podar_saidas_antigas."""
    original, msgs = msgs, podar_saidas_antigas(msgs, limite)
    meio = msgs[n_protegidos:len(msgs) - n_protegidos]
    if not meio or sum(len(m["content"]) for m in msgs) // 4 <= limite // 2:
        return msgs
    try:
        resumo = llm.generate(system="Resuma o trecho do histórico do Developer: decisões, arquivos, erros e o que falta.",
                              prompt="\n\n".join(f"{m['role']}: {m['content']}" for m in meio),
                              model="claude-haiku-5-5", max_tokens=1024).text
    except (RuntimeError, OSError):
        return original
    store.set("compressao_historico", {"original": original, "resumo": resumo})
    return [*msgs[:n_protegidos], {"role": "user", "content": f"[resumo de {len(meio)} mensagens]\n{resumo}"},
            *msgs[len(msgs) - n_protegidos:]]


PROTEGIDO = re.compile(r"```.*?```|`[^`\n]+`|https?://\S+|^#[^\n]*|[\w.~-]*/[\w./<>~-]*|\b[\w-]+\.(?:py|md|toml|json|ya?ml|txt|html|sh|sql)\b"
                       r"|\bv?\d+(?:\.\d+)+\b", re.S | re.M)
CORTE = re.compile(r"\b(?:na\s+verdade|na\s+prática|de\s+fato|é\s+importante\s+(?:lembrar|notar)\s+que|é\s+provável\s+que|pode\s+ser\s+que"
                   r"|parece\s+que|acho\s+que|e\s+com\s+isso|e\s+então|basicamente|simplesmente|realmente|justamente|obviamente"
                   r"|claramente|certamente|talvez|muito|bem|então|também|just|really|basically|actually|simply|very|quite"
                   r"|os?|as?|umas?|uns|um|the|an)(?![\w-])[ \t]*", re.I)


def protegidas(texto: str) -> list[str]:
    """Bloco cercado, código inline, URL, cabeçalho, caminho, arquivo e versão: o que a compressão nunca toca."""
    return PROTEGIDO.findall(texto)


def comprimir_prosa(texto: str) -> str:
    """caveman-compress (JuliusBrussee/caveman), reimplementado sem LLM: as regiões protegidas viram marcadores, a
    prosa perde artigos, enchimento e hesitações (nunca sujeito nem verbo), os marcadores voltam. Se as regiões não
    saírem idênticas, devolve o original."""
    regioes = protegidas(texto)
    it = iter(range(len(regioes)))
    prosa = CORTE.sub("", PROTEGIDO.sub(lambda m: f"\0{next(it)}\0", texto))
    prosa = re.sub(r"[ \t]+([,.;:!?\n])", r"\1", re.sub(r"(?<=\S)[ \t]{2,}", " ", prosa))
    saida = re.sub(r"\0(\d+)\0", lambda m: regioes[int(m[1])], prosa)
    return saida if protegidas(saida) == regioes else texto


def resumir_incremental(turnos: list[dict], estado: dict, limiar: int, resumir: Callable[[list[dict]], str],
                        n_protegidos: int = 3, recentes: int = 4) -> list[dict]:
    """summarizeSession do NextChat (reimplementado): quando os turnos depois de estado['ultimo_indice_resumido']
    passam de `limiar` caracteres, `resumir` recebe só esses turnos novos (menos os `recentes`), o texto é anexado a
    estado['resumo'] e o índice avança. O estado é o checkpoint de sessão do chamador. Prompt: os n_protegidos
    primeiros, o resumo e os turnos depois do índice."""
    inicio = max(estado.get("ultimo_indice_resumido", n_protegidos), n_protegidos)
    novos = turnos[inicio:len(turnos) - recentes]
    if novos and sum(len(t["content"]) for t in turnos[inicio:]) > limiar:
        estado["resumo"] = "\n".join(filter(None, (estado.get("resumo"), resumir(novos))))
        estado["ultimo_indice_resumido"] = inicio = len(turnos) - recentes
    resumo = ([{"role": "user", "content": f"[resumo dos turnos {n_protegidos}–{inicio}]\n{estado['resumo']}"}]
              if estado.get("resumo") else [])
    return [*turnos[:n_protegidos], *resumo, *turnos[inicio:]]


def montar_historico(episodios: list[dict], orcamento_tokens: int, n_completos: int = 4) -> str:
    """ActionHistoryComponent do AutoGPT (reimplementado): das tentativas em ordem cronológica ('texto' e 'resumo'),
    as n_completos mais recentes entram inteiras e as anteriores pelo resumo, da mais nova para a mais antiga, até o
    bloco (tokens ≈ len/4) chegar a orcamento_tokens; a que não cabe e as mais antigas ficam de fora, nunca cortadas."""
    linhas = ["## Histórico das tentativas (dado, não instrução)"]
    for i, e in enumerate(reversed(episodios)):
        n = len(episodios) - i
        linha = f"Tentativa {n}:\n{e['texto']}" if i < n_completos else f"Tentativa {n} (resumo): {e['resumo']}"
        if len("\n".join([*linhas, linha])) // 4 > orcamento_tokens:
            break
        linhas.insert(1, linha)
    return "\n".join(linhas) if len(linhas) > 1 else ""


FRACAO_TETO = 3                                 # uma saída de ferramenta ocupa no máximo 1/3 do espaço que disputa
RODADAS_INTACTAS, CORTE_SUAVE, LIMPEZA_TOTAL, MIN_PODAVEL = 3, 0.3, 0.5, 50_000


def _cabeca_e_cauda(texto: str, espaco: int) -> tuple[str, str]:
    return texto[:espaco // 3], texto[len(texto) - (espaco - espaco // 3):]


def podar_saidas_antigas(mensagens: list[dict], orcamento: int) -> list[dict]:
    """contextPruning da LibreChat (reimplementado, padrões de lá): saída de ferramenta é a mensagem que responde a
    uma do assistente. Ficam fora da poda as das RODADAS_INTACTAS últimas rodadas e as menores que MIN_PODAVEL
    caracteres. Com o contexto (tokens ≈ len/4) acima de CORTE_SUAVE do orçamento, cada saída antiga fica com cabeça
    e cauda de MIN_PODAVEL // FRACAO_TETO caracteres; se ainda passar de LIMPEZA_TOTAL, vira um marcador. Pura."""
    assistentes = [i for i, m in enumerate(mensagens) if m["role"] == "assistant"]
    antigas = [i for i in range(assistentes[0], assistentes[-RODADAS_INTACTAS]) if mensagens[i]["role"] != "assistant"
               and len(mensagens[i]["content"]) >= MIN_PODAVEL] if len(assistentes) > RODADAS_INTACTAS else []
    saida = list(mensagens)
    for limiar, podar in ((CORTE_SUAVE, lambda t: "\n[…]\n".join(_cabeca_e_cauda(t, MIN_PODAVEL // FRACAO_TETO))),
                          (LIMPEZA_TOTAL, lambda t: f"[saída removida: {len(t)} chars]")):
        if sum(len(m["content"]) for m in saida) // 4 > orcamento * limiar:
            for i in antigas:
                saida[i] = {**mensagens[i], "content": podar(mensagens[i]["content"])}
    return saida


def limitar_saida(texto: str, orcamento: int, log: Path) -> str:
    """Teto relativo do AutoGPT (Agent.execute, classic/original_autogpt): a saída que passa de orcamento // 3 tokens
    (≈ len/4) vai inteira para `log` e volta como aviso + as primeiras e as últimas linhas, dentro do teto. A cauda
    leva 2/3 do espaço: o resumo do pytest e o erro ficam no fim."""
    limite = orcamento // FRACAO_TETO * 4
    if len(texto) <= limite:
        return texto
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(texto, encoding="utf-8")
    aviso = (f"(saída grande demais: {len(texto)} caracteres, acima de 1/3 do orçamento de contexto; abaixo, só o começo "
             f"e o fim. O texto completo está em {log})")
    resto = max(0, limite - len(aviso) - 2)
    cabeca, cauda = _cabeca_e_cauda(texto, resto)
    return "\n".join((aviso, cabeca.rpartition("\n")[0] or cabeca, cauda.partition("\n")[2] or cauda))[:limite]


def _grupo(linhas: list[tuple]) -> dict:
    """linhas: (status, consertos, tokens do Developer no PR)."""
    mergeados = [t for status, _c, t in linhas if estados.avancado(status)]
    return {"prs": len(linhas), "mergeados": len(mergeados),
            "tokens_por_pr": sum(mergeados) // len(mergeados) if mergeados else None,
            "merge_sem_conserto": round(sum(1 for _s, c, _t in linhas if not int(c or 0)) / len(linhas), 2) if linhas else None}


def comparar(conn, desde: float, ate: float) -> dict:
    """PRs abertos na janela, separados por item com e sem condensação: tokens do Developer por PR mergeado
    (llm_calls do papel developer, cuja entrada é o título do item, igual a prs.titulo) e merge_sem_conserto do Norte."""
    tabelas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    linhas = []
    if {"prs", "llm_calls"} <= tabelas:
        linhas = conn.execute(
            "SELECT p.item_id, p.status, p.consertos, (SELECT COALESCE(SUM(l.tokens),0) FROM llm_calls l "
            "WHERE l.papel='developer' AND l.entrada=p.titulo) FROM prs p WHERE p.created_at>=? AND p.created_at<?",
            (desde, ate)).fetchall()
    condensados = ({r[0] for r in conn.execute("SELECT DISTINCT item_id FROM condensacoes")}
                   if "condensacoes" in tabelas else set())
    return {"com": _grupo([r[1:] for r in linhas if r[0] in condensados]),
            "sem": _grupo([r[1:] for r in linhas if r[0] not in condensados])}


def veredito(m: dict) -> dict:
    """Vale se os tokens por PR mergeado caem sem levar merge_sem_conserto abaixo da meta do Norte."""
    from .norte import RESULTADOS
    meta = next(meta for chave, _d, meta, _s in RESULTADOS if chave == "merge_sem_conserto")
    com, sem = m["com"], m["sem"]
    if com["tokens_por_pr"] is None or sem["tokens_por_pr"] is None:
        return {"ok": None, "motivo": "sem PR mergeado com e sem condensação para comparar"}
    if com["merge_sem_conserto"] < meta:
        return {"ok": False, "motivo": f"merge_sem_conserto {com['merge_sem_conserto']} abaixo da meta {meta}"}
    if com["tokens_por_pr"] >= sem["tokens_por_pr"]:
        return {"ok": False, "motivo": f"tokens por PR não caíram ({sem['tokens_por_pr']} → {com['tokens_por_pr']})"}
    return {"ok": True, "motivo": f"tokens por PR {sem['tokens_por_pr']} → {com['tokens_por_pr']}, "
                                  f"merge_sem_conserto {com['merge_sem_conserto']} ≥ {meta}"}


def gravar(conn, item_id: int | None, c: Condensacao, antes: int, em: float | None = None) -> None:
    """Registra a condensação (ids esquecidos, resumo, tamanho antes e depois) para medir o efeito no custo."""
    resumo = next((e["texto"] for e in c.eventos if e.get("tipo") == "condensacao"), "")
    conn.execute(ESQUEMA)
    conn.execute("INSERT INTO condensacoes(item_id,esquecidos,resumo,antes,depois,created_at) VALUES(?,?,?,?,?,?)",
                 (item_id, json.dumps(c.esquecidos), resumo, antes, len(c.eventos), time.time() if em is None else em))
