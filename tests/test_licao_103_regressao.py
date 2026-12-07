"""Lição #103 (validador:fora_do_worktree: "o agente escreveu no repositório principal, fora do próprio worktree:
docs/PRATICAS.md"): quem gravava o arquivo era o próprio loop — o retrospectivo diário do Vigia escrevia direto no
clone principal (CIRCULO_REPO_DIR), e o validador culpava o Developer que estava rodando ao mesmo tempo. O
retrospectivo agora só grava o kv `praticas`; docs/PRATICAS.md sai pelo Redator técnico, num worktree e PR próprios."""
import subprocess
import time

from circulo import documentador, praticas, vigia
from test_documentador import _clone
from test_praticas import _item_fechado


def test_licao_103_giro_do_vigia_nao_escreve_no_clone_principal(circle, tmp_path, monkeypatch):
    principal = tmp_path / "principal"
    principal.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=principal, check=True)
    monkeypatch.setenv("CIRCULO_REPO_DIR", str(principal))
    s, agora = circle.store, time.time()
    _item_fechado(s, "dividir o item em PRs de até 200 linhas", 0.7, agora)
    vigia.Vigia(circle.ctx).rodar(agora)
    assert len(s.get(praticas.KV)["ativas"]) == 1
    st = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=principal, capture_output=True, text=True).stdout
    assert st == ""                                   # nada na árvore principal para o validador atribuir ao agente


def test_licao_103_praticas_md_sai_pelo_redator(circle, tmp_path):
    s, agora = circle.store, time.time()
    _item_fechado(s, "dividir o item em PRs de até 200 linhas", 0.7, agora)
    praticas.retrospectivo(s, agora)
    docs = documentador.gerar(circle.ctx, _clone(tmp_path))
    assert docs["docs/PRATICAS.md"] == praticas.markdown(s.get(praticas.KV))
    assert "dividir o item em PRs de até 200 linhas" in docs["docs/PRATICAS.md"]
