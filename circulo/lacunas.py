"""Fecho 'Não verificado / pulado' (porte da regra de encerramento do ponytail, github.com/DietrichGebert/ponytail).

O Developer termina a resposta final com `Não verificado / pulado: <o que ficou sem checar e o risco>` (técnica no
prompt). `registrar_resposta` guarda a declaração por item; `developer.GitHubComConvencoes.create_pr` põe a seção no
corpo e passa o corpo por `checar`: sem a seção, ou com ela vazia sem justificativa ("nada", "-"), o PR não abre.
"nada: <por quê>" é justificativa. O texto aberto fica em REGISTRO, por PR.

Métrica (`ler`, cartão no painel e linha do tempo do pedido no rastro): 100% dos PRs mergeados em 7 dias com o bloco,
e a taxa de lacunas declaradas que viraram bug (a main ficou vermelha no merge do PR).
"""
from __future__ import annotations

import json
import re
import time
from html import escape

SECAO = "Não verificado / pulado"
DECLARADAS = "lacunas_item"     # kv: lacunas_item:<item> -> texto declarado na resposta final do agente
REGISTRO = "lacunas_pr"         # kv: pr -> {item, texto, em}
DEGRAU = "degrau_item"          # kv: degrau_item:<item> -> linha "Degrau: <n> — ..." da escada (tecnicas.PROMPT)
JANELA = 7 * 86400
MAX_RISCOS = 10
VAZIOS = {"", "nada", "nenhum", "nenhuma", "n/a", "na", "ok", "não informado"}
_TITULO = re.compile(r"^[ \t]*(?:#+[ \t]*)?\**N[ãa]o verificado[ \t]*/[ \t]*pulado\**[ \t]*:?", re.I | re.M)
_DEGRAU = re.compile(r"^[ \t]*\**Degrau\**[ \t]*:.*$", re.I | re.M)
_FIM = re.compile(r"^[ \t]*(?:#{1,6}[ \t]|<details>)", re.M)


def extrair(texto: str) -> str | None:
    """O texto da seção (até o próximo título); None se a seção não existe."""
    m = _TITULO.search(texto or "")
    if not m:
        return None
    resto = texto[m.end():]
    fim = _FIM.search(resto)
    return (resto[:fim.start()] if fim else resto).strip()


def checar(corpo: str) -> tuple[bool, str]:
    """(True, texto da seção) ou (False, motivo)."""
    texto = extrair(corpo)
    if texto is None:
        return False, f"o corpo não tem a seção '{SECAO}'"
    if texto.strip(" \t\n.:-—*").lower() in VAZIOS:
        return False, f"a seção '{SECAO}' está vazia, sem justificativa"
    return True, texto


def registrar_resposta(store, item_id, resposta: str) -> None:
    """A declaração da última resposta do agente; resposta sem a seção apaga a anterior (não vale a de outra rodada).
    Uma chave por item: itens em paralelo (run_paralelo) não se apagam (lição #104)."""
    if item_id is None:
        return
    store.set(f"{DECLARADAS}:{item_id}", extrair(resposta))
    degrau = _DEGRAU.search(resposta or "")
    store.set(f"{DEGRAU}:{item_id}", degrau.group(0).strip(" \t*") if degrau else None)


def completar(store, item_id, corpo: str) -> str:
    """O corpo com o degrau da escada e a seção declarada pelo agente, se o corpo ainda não os tem."""
    degrau = store.get(f"{DEGRAU}:{item_id}")
    if degrau and not _DEGRAU.search(corpo):
        corpo = f"{corpo}\n\n{degrau}"
    if extrair(corpo) is not None:
        return corpo
    texto = store.get(f"{DECLARADAS}:{item_id}")
    return corpo if texto is None else f"{corpo}\n\n## {SECAO}\n\n{texto}"


def gravar(store, pr: int, item_id, texto: str) -> None:
    store.set(REGISTRO, {**(store.get(REGISTRO) or {}), str(pr): {"item": item_id, "texto": texto, "em": time.time()}})


def texto_do_pr(store, pr: int) -> str:
    """A lacuna declarada no PR, para a linha do tempo do pedido ("" se não há)."""
    return ((store.get(REGISTRO) or {}).get(str(pr)) or {}).get("texto", "")


def _quebrou_main(conn, pr: int) -> bool:
    """O merge do PR (elo pr -> versao:<sha12>) deixou a main vermelha (gate:main falhou nesse sha depois do merge)."""
    return conn.execute("SELECT 1 FROM elos e JOIN verificacoes v ON v.sujeito = substr(e.para, 8) WHERE e.de=? "
                        "AND e.relacao='entrou_em' AND v.ponto='gate:main' AND v.ok=0 AND v.created_at >= e.em LIMIT 1",
                        (f"pr:{pr}",)).fetchone() is not None


def ler(conn, agora: float | None = None) -> dict:
    """PRs do Developer mergeados em JANELA: quais vieram sem o bloco (alvo: nenhum), quantos declararam lacuna de
    verdade (não "nada: ...") e quantas dessas viraram bug (a main quebrou no merge), mais os riscos declarados."""
    agora = time.time() if agora is None else agora
    linha = conn.execute("SELECT value FROM kv WHERE key=?", (REGISTRO,)).fetchone()
    reg = json.loads(linha[0]) if linha else {}
    prs = [n for (n,) in conn.execute("SELECT number FROM prs WHERE item_id IS NOT NULL AND status='mergeado' "
                                      "AND updated_at >= ? ORDER BY number", (agora - JANELA,))]
    com = [n for n in prs if str(n) in reg]
    declaradas = [n for n in com if not reg[str(n)]["texto"].lower().startswith("nada")]
    bug = [n for n in declaradas if _quebrou_main(conn, n)]
    riscos = sorted(({"pr": int(n), **v} for n, v in reg.items() if v["em"] >= agora - JANELA), key=lambda r: -r["em"])
    return {"mergeados": len(prs), "sem_bloco": [n for n in prs if str(n) not in reg],
            "com_bloco_pct": round(100 * len(com) / len(prs)) if prs else None, "declaradas": len(declaradas),
            "viraram_bug": bug, "taxa_bug": round(len(bug) / len(declaradas), 4) if declaradas else None,
            "riscos": riscos[:MAX_RISCOS]}


def card(d: dict) -> str:
    pct = "—" if d["com_bloco_pct"] is None else f'{d["com_bloco_pct"]}%'
    taxa = "—" if d["taxa_bug"] is None else f'{d["taxa_bug"]:.0%}'
    return ('<section class="card falhas" aria-label="Não verificado / pulado"><span>PRs mergeados com o bloco "Não '
            f'verificado / pulado" (7 d)</span><b>{pct}</b><small>de {d["mergeados"]} PR(s) · lacunas que viraram bug: '
            f'<b>{taxa}</b> ({len(d["viraram_bug"])} de {d["declaradas"]})</small><ol>'
            + "".join(f'<li>PR #{n} <em class="delta ruim">⚠ sem o bloco</em></li>' for n in d["sem_bloco"])
            + "".join(f'<li>PR #{r["pr"]} <small>{escape(r["texto"])}</small>'
                      + (' <em class="delta ruim">⚠ virou bug</em>' if r["pr"] in d["viraram_bug"] else "") + "</li>"
                      for r in d["riscos"]) + "</ol></section>")
