"""Checkpoint de sessão (técnica de Claude-Code-Game-Studios): o Developer retoma de um bloco curto entre marcadores,
com teto de 25 linhas ou 3000 caracteres, aviso de branch divergente e os avisos antes do bloco."""
from __future__ import annotations

from circulo import checkpoint, fabrica_developer, repo_cliente


def _arquivo(tmp_path, corpo: str):
    f = tmp_path / "pedido-1.sessao.md"
    f.write_text(corpo, encoding="utf-8")
    return f


def test_checkpoint_de_40_linhas_sai_truncado_em_25_com_aviso_antes_do_bloco(tmp_path):
    linhas = ["branch: circulo/1"] + [f"linha {i}" for i in range(2, 41)]
    f = _arquivo(tmp_path, "histórico\n" + checkpoint.INICIO + "\n" + "\n".join(linhas) + "\n" + checkpoint.FIM + "\n")
    t = checkpoint.trecho(f, "circulo/1")
    assert "linha 25" in t and "linha 26" not in t and "histórico" not in t
    assert t.index("truncado") < t.index("branch: circulo/1")


def test_teto_de_3000_caracteres(tmp_path):
    f = _arquivo(tmp_path, checkpoint.INICIO + "\n" + "x" * 5000 + "\n" + checkpoint.FIM)
    t = checkpoint.trecho(f, "")
    assert "truncado" in t and t.count("x") == 3000


def test_marcador_sem_fechamento_nao_injeta_nada(tmp_path):
    f = _arquivo(tmp_path, checkpoint.INICIO + "\nbranch: circulo/1\npróximo: algo\n")
    assert checkpoint.trecho(f, "circulo/1") == ""
    assert checkpoint.trecho(tmp_path / "nao-existe.md", "circulo/1") == ""


def test_sem_marcador_mostra_as_20_primeiras_linhas(tmp_path):
    f = _arquivo(tmp_path, "\n".join(f"l{i}" for i in range(1, 31)))
    t = checkpoint.trecho(f, "")
    assert "l20" in t and "l21" not in t


def test_branch_diferente_emite_aviso(tmp_path):
    f = tmp_path / "s.md"
    checkpoint.gravar(f, "pedido 1", "circulo/1", "rodar os testes", ["calc.py"])
    assert "diverge" not in checkpoint.trecho(f, "circulo/1")
    t = checkpoint.trecho(f, "main")
    assert "diverge" in t and t.index("diverge") < t.index("próximo: rodar os testes")


def test_gravar_substitui_o_bloco_e_sugere_rotacionar_acima_de_200_linhas(tmp_path):
    f = tmp_path / "s.md"
    for i in range(40):
        checkpoint.gravar(f, "pedido 1", "circulo/1", f"passo {i}", ["calc.py"])
    texto = f.read_text(encoding="utf-8")
    assert texto.count(checkpoint.INICIO) == 1 and texto.count(checkpoint.FIM) == 1
    t = checkpoint.trecho(f, "circulo/1")
    assert "passo 39" in t and "passo 38" not in t
    assert len(texto.splitlines()) > 200 and "rotacione" in t


def test_tokens_medios_de_retomada_antes_e_depois(tmp_path):
    """Métrica do item: antes a retomada leria o estado inteiro; depois, só o bloco. Tokens estimados em caracteres/4."""
    f, antes, depois = tmp_path / "s.md", [], []
    for i in range(40):
        checkpoint.gravar(f, "pedido 7", "circulo/7", f"testes do cliente falham no passo {i}", ["calc.py", "tests/t.py"])
        antes.append(len(f.read_text(encoding="utf-8")) / 4)
        depois.append(len(checkpoint.trecho(f, "circulo/7")) / 4)
    media_antes, media_depois = sum(antes) / len(antes), sum(depois) / len(depois)
    print(f"tokens médios de retomada: antes {media_antes:.0f}, depois {media_depois:.0f}")
    assert max(depois) <= (checkpoint.MAX_CHARS + 300) / 4                # o teto vale em qualquer tamanho do estado
    assert media_depois < media_antes / 5


def test_developer_da_fabrica_grava_o_checkpoint_e_retoma_dele(tmp_path, monkeypatch):
    clone = tmp_path / "pedido-1"
    clone.mkdir()
    pedido = {"id": 1, "branch": "circulo/1", "texto": "Criar subtrair em calc.py", "pasta": str(clone)}
    monkeypatch.setattr(fabrica_developer, "abertos", lambda store: [pedido])
    monkeypatch.setattr(repo_cliente, "entregar", lambda store, pid, msg: (_ for _ in ()).throw(ValueError("nada mudou")))
    monkeypatch.setattr(repo_cliente, "vermelho", lambda store, pid: None)
    tarefas = []

    class Agente:
        def run(self, task, workdir):
            tarefas.append(task)

    fabrica_developer.trabalhar(None, 1, Agente())
    assert "item: pedido 1" not in tarefas[0]
    assert "próximo: nada mudou" in tarefas[1] and "item: pedido 1" in tarefas[1]
