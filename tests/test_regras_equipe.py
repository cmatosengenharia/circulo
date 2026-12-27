"""Regras de guarda da equipe: arquivos .md com frontmatter em `.claude/regras/`, relidos a cada chamada de ferramenta
do Developer (hook PreToolUse). `action: block` nega a ação; `enabled: false` libera na chamada seguinte."""
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from circulo import regras_equipe

RAIZ = Path(__file__).resolve().parents[1]

REGRA = """---
name: sem-rm-rf
enabled: {enabled}
event: bash
action: {action}
conditions:
  - field: command
    operator: regex_match
    pattern: rm\\s+-rf
---
Não apague em massa: mova para /tmp e avise.
"""


def _regra(pasta, nome="sem-rm-rf", texto=None, **campos):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{nome}.md").write_text(texto or REGRA.format(**{"enabled": "true", "action": "block", **campos}), encoding="utf-8")


def _hook(monkeypatch, capsys, raiz, tool, entrada):
    monkeypatch.chdir(raiz)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_name": tool, "tool_input": entrada})))
    regras_equipe.main()
    saida = capsys.readouterr().out
    return json.loads(saida)["hookSpecificOutput"] if saida else None


def test_regra_block_em_rm_rf_bloqueia_e_enabled_false_libera_na_chamada_seguinte(tmp_path):
    _regra(tmp_path)
    assert regras_equipe.avaliar("bash", {"command": "rm -rf build"}, regras_equipe.carregar_regras(tmp_path)) == \
        ("bloquear", "sem-rm-rf: Não apague em massa: mova para /tmp e avise.")
    assert regras_equipe.avaliar("bash", {"command": "ls build"}, regras_equipe.carregar_regras(tmp_path)) is None
    _regra(tmp_path, enabled="false")
    assert regras_equipe.avaliar("bash", {"command": "rm -rf build"}, regras_equipe.carregar_regras(tmp_path)) is None


def test_warn_avisa_e_block_vence_o_aviso(tmp_path):
    _regra(tmp_path, action="warn")
    assert regras_equipe.avaliar("bash", {"command": "rm -rf x"}, regras_equipe.carregar_regras(tmp_path))[0] == "avisar"
    _regra(tmp_path, nome="outra", texto=REGRA.format(enabled="true", action="block").replace("sem-rm-rf", "outra"))
    acao, mensagem = regras_equipe.avaliar("bash", {"command": "rm -rf x"}, regras_equipe.carregar_regras(tmp_path))
    assert acao == "bloquear" and "sem-rm-rf" in mensagem and "outra" in mensagem


def test_todas_as_condicoes_precisam_casar_e_o_evento_tambem(tmp_path):
    _regra(tmp_path, texto="""---
name: env-com-chave
enabled: true
event: file
action: block
conditions:
  - field: file_path
    operator: ends_with
    pattern: .env
  - field: new_text
    operator: contains
    pattern: API_KEY
---
Segredo não vai para arquivo.
""")
    regras = regras_equipe.carregar_regras(tmp_path)
    assert regras_equipe.avaliar("file", {"file_path": "a/.env", "new_text": "API_KEY=1"}, regras)[0] == "bloquear"
    assert regras_equipe.avaliar("file", {"file_path": "a/.env", "new_text": "PORTA=1"}, regras) is None
    assert regras_equipe.avaliar("file", {"file_path": "a.py", "new_text": "API_KEY=1"}, regras) is None
    assert regras_equipe.avaliar("bash", {"command": "echo API_KEY > .env"}, regras) is None


@pytest.mark.parametrize("operador,padrao,valor,casa", [
    ("regex_match", r"^git\s+push", "git  push -f", True), ("regex_match", r"^git\s+push", "echo git push", False),
    ("contains", "--force", "git push --force", True), ("contains", "--force", "git push", False),
    ("equals", "make", "make", True), ("equals", "make", "make all", False),
    ("not_contains", "pytest", "ruff check", True), ("not_contains", "pytest", "pytest -q", False),
    ("starts_with", "sudo", "sudo ls", True), ("starts_with", "sudo", "ls; sudo", False),
    ("ends_with", ".pem", "cat a.pem", True), ("ends_with", ".pem", "cat a.pem b", False),
])
def test_operadores(tmp_path, operador, padrao, valor, casa):
    _regra(tmp_path, texto=f"---\nname: r\nenabled: true\nevent: bash\naction: block\nconditions:\n  - field: command\n"
                           f"    operator: {operador}\n    pattern: {padrao}\n---\nmsg\n")
    assert (regras_equipe.avaliar("bash", {"command": valor}, regras_equipe.carregar_regras(tmp_path)) is not None) is casa


def test_regra_invalida_avisa_em_vez_de_sumir_calada(tmp_path):
    _regra(tmp_path, texto="---\nname: torta\nenabled: true\nevent: bash\naction: block\nconditions:\n  - field: command\n"
                           "    operator: parecido_com\n    pattern: rm\n---\nmsg\n")
    acao, mensagem = regras_equipe.avaliar("bash", {"command": "ls"}, regras_equipe.carregar_regras(tmp_path))
    assert acao == "avisar" and "torta" in mensagem and "parecido_com" in mensagem


def test_pasta_sem_regras_libera(tmp_path):
    assert regras_equipe.carregar_regras(tmp_path / "nao_existe") == []
    assert regras_equipe.avaliar("bash", {"command": "rm -rf /"}, []) is None


def test_hook_nega_o_bash_e_a_escrita_e_libera_depois_de_desligar_a_regra(tmp_path, monkeypatch, capsys):
    pasta = tmp_path / regras_equipe.PASTA
    _regra(pasta)
    saida = _hook(monkeypatch, capsys, tmp_path, "Bash", {"command": "rm -rf build"})
    assert saida["hookEventName"] == "PreToolUse" and saida["permissionDecision"] == "deny"
    assert "sem-rm-rf" in saida["permissionDecisionReason"]
    _regra(pasta, enabled="false")
    assert _hook(monkeypatch, capsys, tmp_path, "Bash", {"command": "rm -rf build"}) is None
    _regra(pasta, nome="sem-env", texto="---\nname: sem-env\nenabled: true\nevent: file\naction: warn\nconditions:\n"
                                        "  - field: file_path\n    operator: ends_with\n    pattern: .env\n---\nConfira o segredo.\n")
    saida = _hook(monkeypatch, capsys, tmp_path, "Write", {"file_path": "x/.env", "content": "A=1"})
    assert "permissionDecision" not in saida and "Confira o segredo." in saida["additionalContext"]
    assert _hook(monkeypatch, capsys, tmp_path, "Read", {"file_path": "x/.env"}) is None


def test_modulo_roda_como_hook_e_entrada_vazia_libera():
    r = subprocess.run([sys.executable, "-m", "circulo.regras_equipe"], cwd=RAIZ, input="{}", capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == ""
