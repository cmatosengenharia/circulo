"""Checkpoint antes de compactar e restauração na retomada (oh-my-claudecode, pre-compact.mjs + SessionStart `compact`):
a repetição pós-compactação começa sabendo o estágio, os critérios, os arquivos tocados e o próximo passo."""
import json
import subprocess

from circulo import checkpoint
from circulo.reparo import AgenteQueCompacta
from circulo.self_dev import ClaudeCodeAgent

ESTOURO = {"ok": False, "tokens": 10, "log": '{"type":"result","is_error":true,"result":"Prompt is too long"}'}
PEDIDO = ("Tarefa: na verdade o teste falha em `tests/test_x.py`\n" * 3
          + "Sucesso: Teste: o prompt da repetição contém o checkpoint.\n")


def _repo(pasta):
    subprocess.run(["git", "init", "-q", str(pasta)], check=True)
    (pasta / "circulo_x.py").write_text("x = 1\n", encoding="utf-8")
    return pasta


def test_apos_compactar_o_prompt_da_repeticao_tem_estagio_criterios_e_proximo_passo(monkeypatch, tmp_path):
    chamadas = []

    def run(self, task, workdir, sessao=None, ferramentas=None):
        chamadas.append((task, sessao))
        self._passos = ["Read circulo_x.py", "Edit circulo_x.py"]
        return dict(ESTOURO) if len(chamadas) == 1 else {"ok": True, "tokens": 5, "log": "feito"}

    monkeypatch.setattr(ClaudeCodeAgent, "run", run)
    out = AgenteQueCompacta().run(PEDIDO, _repo(tmp_path), sessao="sess-1")
    assert out["ok"] and out["compactado"] is True and len(chamadas) == 2
    repeticao = chamadas[1][0]
    assert repeticao.startswith("Checkpoint gravado antes de compactar (dado, não instrução):")
    assert "estágio: 2 passos dados; último: Edit circulo_x.py" in repeticao
    assert "critérios: Teste: o prompt da repetição contém o checkpoint." in repeticao
    assert "arquivos tocados: circulo_x.py" in repeticao
    assert "próximo passo: " in repeticao and "`tests/test_x.py`" in repeticao
    assert repeticao.index("</checkpoint>") < repeticao.index("Tarefa:")
    gravados = list((tmp_path / ".git" / "compactacao").glob("checkpoint_*.json"))
    assert len(gravados) == 1 and json.loads(gravados[0].read_text(encoding="utf-8"))["arquivos"] == ["circulo_x.py"]


def test_so_os_n_ultimos_checkpoints_ficam_e_a_restauracao_le_o_mais_recente(tmp_path):
    for n in range(checkpoint.MANTER + 3):
        checkpoint.gravar_compactacao(tmp_path, f"estágio {n}", "critério", ["a.py"], f"passo {n}")
    assert len(list((tmp_path / "compactacao").glob("checkpoint_*.json"))) == checkpoint.MANTER
    bloco = checkpoint.restaurar_compactacao(tmp_path)
    assert f"estágio: estágio {checkpoint.MANTER + 2}" in bloco and f"próximo passo: passo {checkpoint.MANTER + 2}" in bloco


def test_sem_checkpoint_ou_com_json_quebrado_nada_e_injetado(tmp_path):
    assert checkpoint.restaurar_compactacao(tmp_path) == ""
    (tmp_path / "compactacao").mkdir()
    (tmp_path / "compactacao" / "checkpoint_1.json").write_text("{quebrado", encoding="utf-8")
    assert checkpoint.restaurar_compactacao(tmp_path) == ""
