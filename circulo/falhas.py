"""Classe da falha do agente, por regra, antes de tentar de novo (Retry pattern: só a transitória se repete).

`classificar_saida_agente(texto)` é pura e devolve:
- TRANSITORIA: sobrecarga, limite de taxa, 5xx, rede; volta sozinha e pode ser repetida;
- CONFIGURACAO: uma assinatura de NAO_REPETIVEIS e nenhuma causa nomeada no texto; repetir só gasta tentativa e PR
  (lições #18, #42 e #69: 3 PRs abandonados, #73, #75 e #85). O disjuntor abre na 1ª e fecha quando a configuração muda;
- FALHA: o resto, que segue o caminho de sempre (reparo, fatiador).
O metadado `sdk_opt_in_required` vem em toda linha `result` do Claude Code: quando o texto nomeia a causa (máximo de
passos, erro de API, deslogado, …) é ela que vale, e não a configuração.

`digital_configuracao(env)` é a impressão digital das chaves do `circulo configurar` (só o hash de cada valor) e do
comando do agente: é ela que fecha o disjuntor, não o relógio.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Mapping

from .configuracao import CHAVES
from .licoes import causa_de_json

CONFIGURACAO, TRANSITORIA, FALHA = "configuracao", "transitoria", "falha"
PAUSA = "pausa_configuracao"
SEM_CAUSA = (None, "log_cortado", "agente_falhou")

# `classificar(exc_ou_saida)`: o veredito de qualquer erro do Claude Code ou do gh. O status explícito decide; o texto
# só decide sem status, ou refina um 4xx para a causa definitiva (cota esgotada, contexto estourado, chave inválida).
SOBRECARGA, TAXA, SERVIDOR, REDE = "sobrecarga", "limite_de_taxa", "servidor", "rede"
AUTENTICACAO, PERMISSAO, COBRANCA = "autenticacao", "permissao", "cobranca"
REQUISICAO, CONTEXTO, DESCONHECIDA = "requisicao_invalida", "contexto_estourado", "desconhecida"
RETENTAVEIS = {SOBRECARGA, TAXA, SERVIDOR, REDE}
POR_STATUS = {400: REQUISICAO, 401: AUTENTICACAO, 402: COBRANCA, 403: PERMISSAO, 413: CONTEXTO, 429: TAXA, 529: SOBRECARGA}
STATUS = re.compile(r"(?:api_error_status|status_code|status|code|API Error|HTTP(?: Error)?)[\"':=\s]*([45]\d\d)(?!\d)", re.I)
MARCADORES = (   # (categoria, texto); a ordem importa: o definitivo antes do transitório
    (COBRANCA, re.compile(r"usage limit|session limit|reached your [\w ]{0,20}limit|usage_credits|credit balance|"
                          r"insufficient (?:credits|quota)|insufficient_quota|payment required", re.I)),
    (CONTEXTO, re.compile(r"prompt is too long|context (?:length|window)|maximum context|request_too_large", re.I)),
    (AUTENTICACAO, re.compile(r"invalid[ _-]?(?:x-)?api[ _-]?key|authentication_error|failed to authenticate|"
                              r"not logged in", re.I)),
    (SOBRECARGA, re.compile(r"overloaded", re.I)),
    (TAXA, re.compile(r"rate[ _]limit|too many requests", re.I)),
    (REDE, re.compile(r"timed? ?out|ECONNRESET|ECONNREFUSED|connection (?:reset|refused|error)|"
                      r"temporarily unavailable", re.I)),
)
DEFINITIVOS = {COBRANCA, CONTEXTO, AUTENTICACAO}


@dataclass(frozen=True)
class Veredito:
    categoria: str
    status: int | None
    retentavel: bool


def status_de(evidencia) -> int | None:
    for nome in ("status_code", "status", "code"):
        valor = getattr(evidencia, nome, None)
        if isinstance(valor, int) and 400 <= valor < 600:
            return valor
    m = STATUS.search(str(evidencia or ""))
    return int(m.group(1)) if m else None


def marcador_de(texto: str) -> str | None:
    return next((categoria for categoria, regra in MARCADORES if regra.search(texto or "")), None)


def classificar(evidencia) -> Veredito:
    status, marcador = status_de(evidencia), marcador_de(str(evidencia or ""))
    if status is None:
        rede = isinstance(evidencia, (TimeoutError, ConnectionError, subprocess.TimeoutExpired))
        categoria = marcador or (REDE if rede else DESCONHECIDA)
    elif status < 500:
        categoria = marcador if marcador in DEFINITIVOS else POR_STATUS.get(status, REQUISICAO)
    else:
        categoria = POR_STATUS.get(status, SERVIDOR)
    return Veredito(categoria, status, categoria in RETENTAVEIS)


def _estourou(out: dict) -> bool:
    return not out.get("ok") and classificar(str(out.get("resposta") or out.get("log") or "")).categoria == CONTEXTO


def compactar_e_repetir(chamar, historico, compactar) -> dict:
    """Compactar e repetir uma vez (LibreChat, PR #19853): se `chamar(historico)` cai por contexto estourado, a
    chamada se repete com `compactar(historico)`, nunca mais de uma vez. Compactação que cai, vem vazia ou devolve o
    mesmo histórico não repete: o histórico fica como estava e o motivo vai no fim do log (é ele que vira a lição).
    A saída ganha `compactado` (se a repetição aconteceu) e os tokens das duas chamadas."""
    out = chamar(historico)
    if not _estourou(out):
        return out
    try:
        curto, erro = compactar(historico), "veio vazia ou igual"
    except (RuntimeError, OSError, ValueError) as e:
        curto, erro = None, str(e)[:200]
    if not curto or curto == historico:
        return {**out, "compactado": False,
                "log": f"{out.get('log', '')}\ncontexto estourado e a compactação falhou ({erro}): histórico mantido, sem repetir"}
    de_novo = chamar(curto)
    nota = ("contexto estourou de novo depois de compactar: sem nova repetição" if _estourou(de_novo)
            else "contexto estourado na 1ª chamada: histórico compactado e chamada repetida uma vez")
    return {**de_novo, "compactado": True, "tokens": int(out.get("tokens") or 0) + int(de_novo.get("tokens") or 0),
            "log": f"{de_novo.get('log', '')}\n{nota}"}
# (nome, todas as assinaturas que precisam aparecer)
NAO_REPETIVEIS = (
    ("sdk_opt_in_required", (re.compile(r'fast_mode_disabled_reason"?:\s*"?sdk_opt_in_required|d_reason"?:\s*"sdk_opt_in_required'),
                             re.compile(r'"spawned"?:\s*0\b'))),
)


def assinatura_nao_repetivel(texto: str) -> str | None:
    return next((nome for nome, regras in NAO_REPETIVEIS if all(r.search(texto) for r in regras)), None)


def classificar_saida_agente(texto: str) -> str:
    texto = texto or ""
    if classificar(texto).retentavel:
        return TRANSITORIA
    if assinatura_nao_repetivel(texto) and causa_de_json(texto) in SEM_CAUSA:
        return CONFIGURACAO
    return FALHA


def digital_configuracao(env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    agente = env.get("CIRCULO_CODE_AGENT", "claude")
    partes = [f"{nome}={hashlib.sha256(env.get(nome, '').encode()).hexdigest()}" for nome, _ in CHAVES]
    partes.append(f"agente={agente}:{shutil.which(agente) or ''}")
    return hashlib.sha256("\n".join(partes).encode()).hexdigest()
