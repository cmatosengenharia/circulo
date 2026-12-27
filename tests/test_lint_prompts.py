"""Lint dos prompts e comandos do próprio loop (tools/lint_skills.py de ai-job-search, reimplementado): texto que
cita arquivo ou comando que não existe, placeholder sem preencher e comando sem `help` saem como arquivo:linha."""

from pathlib import Path

from circulo import lint_prompts
from circulo.neuronios import portoes_natos_pr

RAIZ = Path(__file__).resolve().parent.parent
CLI = 'sub.add_parser("status", help="o estado do loop")\n'


def _repo(tmp_path, prompt: str, cli: str = CLI) -> Path:
    (tmp_path / "circulo").mkdir()
    (tmp_path / "circulo" / "cli.py").write_text(cli, encoding="utf-8")
    (tmp_path / "circulo" / "agente.py").write_text(prompt, encoding="utf-8")
    return tmp_path


def test_prompt_que_cita_arquivo_inexistente_falha_apontando_arquivo_e_linha(tmp_path):
    raiz = _repo(tmp_path, "PROMPT = '''Você é o revisor.\nSiga circulo/cli.py.\nLeia circulo/sumiu.md antes.'''\n")
    assert lint_prompts.violacoes(raiz) == ["circulo/agente.py:3: cita circulo/sumiu.md, que não existe"]


def test_placeholder_sem_preencher_e_comando_inexistente_saem_com_a_linha(tmp_path):
    raiz = _repo(tmp_path, "A = '''rode `circulo status`\ne `circulo sumiu`\n'''\nB = f'''ok {A}\n{A} TODO: escrever a regra'''\n")
    assert lint_prompts.violacoes(raiz) == ["circulo/agente.py:2: cita o comando `circulo sumiu`, que não existe",
                                           "circulo/agente.py:5: placeholder sem preencher: TODO:"]


def test_comando_sem_help_quebra_o_contrato(tmp_path):
    raiz = _repo(tmp_path, 'A = "nada"\n', CLI + 'sub.add_parser("resumo")\n')
    assert lint_prompts.violacoes(raiz) == ["circulo/cli.py:2: comando `resumo` sem help"]


def test_docstring_dado_de_uma_linha_molde_e_glob_nao_sao_prompt_quebrado(tmp_path):
    raiz = _repo(tmp_path, '"""Lê circulo/sumiu.py."""\nFIXTURE = {"filename": "circulo/a.py"}\n'
                           "A = '''Molde tests/test_{nome}.py,\nglob circulo/*.html e exemplo circulo/<arquivo>.py'''\n"
                           "def f():\n    '''TODO: nada.'''\n    return f'''em\ntests/{A}.py'''\n")
    assert lint_prompts.violacoes(raiz) == []


def test_portao_previo_recusa_o_pr_que_quebra_um_prompt(tmp_path):
    raiz = _repo(tmp_path, "P = '''Leia\ndocs/sumiu.md'''\n")
    por_nome = {r.portao: r for r in portoes_natos_pr([{"filename": "circulo/agente.py", "additions": 1, "deletions": 0}], {}, wt=raiz)}
    assert not por_nome["prompts válidos"].ok and "circulo/agente.py:2" in por_nome["prompts válidos"].motivo
    limpo = portoes_natos_pr([{"filename": "circulo/cli.py", "additions": 1, "deletions": 0}], {}, wt=raiz)
    assert {r.portao: r for r in limpo}["prompts válidos"].ok


def test_o_repositorio_atual_nao_tem_prompt_nem_comando_quebrado():
    assert lint_prompts.violacoes(RAIZ) == []
