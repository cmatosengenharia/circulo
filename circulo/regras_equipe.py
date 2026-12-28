"""Regras de guarda da equipe (método do hookify, claude-plugins-official): hook PreToolUse do Claude Code.

Cada arquivo `.claude/regras/<nome>.md` é uma regra versionada: frontmatter com `name`, `enabled`, `event`
(bash | file | all), `action` (warn | block) e `conditions` (lista de `field`/`operator`/`pattern`); o corpo é a
mensagem que o agente lê. A regra vale quando TODAS as condições casam. A pasta é relida a cada chamada de ferramenta:
editar a regra (ou `enabled: false`) vale na chamada seguinte, sem reiniciar. Campos: `command` no bash; `file_path`,
`new_text` e `old_text` na escrita de arquivo. Regra mal escrita vira aviso com o motivo, não some calada.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PASTA = ".claude/regras"
EVENTOS, ACOES = ("bash", "file", "all"), ("warn", "block")
OPERADORES = {
    "regex_match": lambda padrao, valor: re.search(padrao, valor) is not None,
    "contains": lambda padrao, valor: padrao in valor,
    "equals": lambda padrao, valor: padrao == valor,
    "not_contains": lambda padrao, valor: padrao not in valor,
    "starts_with": lambda padrao, valor: valor.startswith(padrao),
    "ends_with": lambda padrao, valor: valor.endswith(padrao),
}
FRONTMATTER = re.compile(r"---\n(.*?)\n---\n?(.*)", re.S)
LINHA = re.compile(r"(\s*)(-\s*)?(\w+):\s*(.*?)\s*$")


def _erro(regra: dict) -> str:
    if regra.get("event") not in EVENTOS:
        return f"event {regra.get('event')!r} fora de {EVENTOS}"
    if regra.get("action") not in ACOES:
        return f"action {regra.get('action')!r} fora de {ACOES}"
    if not regra["conditions"]:
        return "sem conditions"
    for c in regra["conditions"]:
        if c.get("operator") not in OPERADORES:
            return f"operator {c.get('operator')!r} fora de {tuple(OPERADORES)}"
        if not c.get("field") or "pattern" not in c:
            return "condition sem field ou pattern"
        if c["operator"] == "regex_match":
            try:
                re.compile(c["pattern"])
            except re.error as e:
                return f"regex {c['pattern']!r} inválida: {e}"
    return ""


def _ler(arq: Path) -> dict:
    regra = {"name": arq.stem, "enabled": "true", "conditions": [], "mensagem": ""}
    m = FRONTMATTER.match(arq.read_text(encoding="utf-8"))
    if not m:
        return {**regra, "erro": "sem frontmatter entre linhas ---"}
    for linha in m.group(1).splitlines():
        campo = LINHA.match(linha)
        if not campo:
            continue
        recuo, item, chave, valor = campo.groups()
        if len(valor) > 1 and valor[0] == valor[-1] and valor[0] in "'\"":
            valor = valor[1:-1]
        if item:
            regra["conditions"].append({chave: valor})
        elif recuo and regra["conditions"]:
            regra["conditions"][-1][chave] = valor
        elif chave != "conditions":
            regra[chave] = valor
    return {**regra, "mensagem": m.group(2).strip(), "erro": _erro(regra)}


def carregar_regras(pasta: Path | str) -> list[dict]:
    """As regras ligadas de `pasta`, lidas do disco nesta chamada (sem cache)."""
    regras = [_ler(arq) for arq in sorted(Path(pasta).glob("*.md"))]
    return [r for r in regras if r["enabled"].lower() != "false"]


def avaliar(evento: str, campos: dict, regras: list[dict]) -> tuple[str, str] | None:
    """None libera; senão ("bloquear" | "avisar", mensagem das regras que casaram). Um block vence os avisos."""
    bloqueia, mensagens = False, []
    for r in regras:
        if r["erro"]:
            mensagens.append(f"{r['name']}: regra inválida, não está valendo: {r['erro']}")
        elif r["event"] in (evento, "all") and all(
                c["field"] in campos and OPERADORES[c["operator"]](c["pattern"], str(campos[c["field"]]))
                for c in r["conditions"]):
            mensagens.append(f"{r['name']}: {r['mensagem']}")
            bloqueia = bloqueia or r["action"] == "block"
    return ("bloquear" if bloqueia else "avisar", "\n".join(mensagens)) if mensagens else None


def main() -> None:
    try:
        chamada = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return
    if not isinstance(chamada, dict):
        return
    entrada = chamada.get("tool_input") or {}
    if chamada.get("tool_name") == "Bash":
        evento, campos = "bash", {"command": entrada.get("command", "")}
    elif chamada.get("tool_name") in ("Edit", "Write"):
        evento, campos = "file", {"file_path": entrada.get("file_path", ""), "old_text": entrada.get("old_string", ""),
                                  "new_text": entrada.get("new_string", entrada.get("content", ""))}
    else:
        return
    veredito = avaliar(evento, campos, carregar_regras(PASTA))
    if veredito:
        saida = {"permissionDecision": "deny", "permissionDecisionReason": veredito[1]} if veredito[0] == "bloquear" \
            else {"additionalContext": veredito[1]}
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **saida}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
