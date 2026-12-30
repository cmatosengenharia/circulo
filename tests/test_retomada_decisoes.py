"""Retomada pós-reinício que nunca repete decisões (dsh-Go): trilha só de acréscimo com event_id único e seq contíguo.

Teste de reinício: o processo do loop é morto de verdade (`os._exit`) no meio de um pedido, logo depois de mesclar o
PR; outro processo retoma sobre o mesmo banco e nenhuma decisão é aplicada 2 vezes. Buraco forçado na sequência:
ninguém decide e fica 'investigar'.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from circulo import fabricante, repo_cliente, trilha
from test_fabricante import VERDE, GitHubFalso, com_github, fabrica  # noqa: F401 — fixture do repositório cliente com um pedido e o Fabricante

RAIZ = Path(__file__).parent.parent
PROCESSO = """
import os, sys
from pathlib import Path
from circulo.decision import LocalJev
from circulo.fabricante import Fabricante
from circulo.loop import Circle

dados, merges, modo = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]


class GitHub:
    def check_runs(self, sha):
        return [{"id": 1, "name": "Testes", "status": "completed", "conclusion": "success"}]

    def pr_files(self, n):
        return [{"filename": "calc.py"}]

    def merge(self, n, sha, titulo):
        with merges.open("a") as f:
            f.write(f"{n} {sha}\\n")
        return True, "5qu45h"


c = Circle(dados, jev=LocalJev())
if modo == "morrer":
    c.ctx.reply = lambda *a, **k: os._exit(9)      # morte seca depois do merge: sem finally, sem tirar o PR da espera
print(Fabricante(c.ctx, None, github=lambda repo: GitHub()).run_once()["status"])
"""


def _processo(tmp_path, modo: str) -> subprocess.CompletedProcess:
    """Um processo novo do loop sobre o mesmo banco, com o GitHub falso gravando cada merge aplicado em `merges.txt`."""
    script = tmp_path / "processo_do_loop.py"
    script.write_text(PROCESSO, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(RAIZ), os.environ.get("PYTHONPATH", "")])}
    return subprocess.run([sys.executable, str(script), str(tmp_path), str(tmp_path / "merges.txt"), modo],
                          capture_output=True, text=True, env=env, timeout=120)


def _linhas(store):
    return [tuple(r) for r in store.q("SELECT seq, event_id, decisao FROM trilha_decisoes ORDER BY seq")]


def test_processo_morto_no_meio_do_pedido_retoma_com_zero_decisoes_duplicadas(fabrica, tmp_path):  # noqa: F811
    store, pedido = fabrica["store"], fabrica["pedido"]
    assert com_github(fabrica, GitHubFalso(VERDE)).run_once()["status"] == "entregue"      # pedido no meio: PR aberto, à espera do merge
    head = store.one("SELECT commit_sha FROM pedidos_repo WHERE id=?", (pedido["id"],))["commit_sha"]

    morto = _processo(tmp_path, "morrer")
    assert morto.returncode == 9, morto.stderr
    merges = (tmp_path / "merges.txt").read_text().splitlines()
    assert merges == [f"{pedido['id']} {head}"] and fabricante.precisa(store)              # mesclou e morreu: o PR ainda consta à espera

    retomada = _processo(tmp_path, "retomar")
    assert retomada.returncode == 0 and retomada.stdout.strip() == "nada", retomada.stderr
    assert (tmp_path / "merges.txt").read_text().splitlines() == merges                    # 0 decisões duplicadas
    assert _linhas(store) == [(1, f"pedido:{pedido['id']}:pr:{pedido['id']}:{head}", "mesclar")]
    assert len([e for e in repo_cliente.evidencias(store, pedido["id"]) if e["etapa"] == "merge"]) == 1
    assert not fabricante.precisa(store)                                                   # a retomada só tirou o PR da espera

    assert _processo(tmp_path, "retomar").stdout.strip() == "nada"                         # mais um reinício: continua 1 de cada
    assert (tmp_path / "merges.txt").read_text().splitlines() == merges and len(_linhas(store)) == 1


def test_buraco_forcado_na_sequencia_o_loop_nao_decide_e_marca_investigar(fabrica):  # noqa: F811
    store = fabrica["store"]
    gh = GitHubFalso(VERDE)
    fab = com_github(fabrica, gh)
    assert fab.run_once()["status"] == "entregue"
    trilha.acrescentar(store, "pedido:0:pr:0:velho", "mesclar", "")
    store.x("INSERT INTO trilha_decisoes(seq,event_id,decisao,detalhe,em) VALUES(3,'pedido:0:pr:9:outro','mesclar','',0)")   # a linha 2 nunca chegou ao disco
    assert fab.run_once() == {"status": "nada"}
    assert gh.merged == [] and fabricante.precisa(store)                                   # parado: nem mescla nem descarta
    assert store.get(trilha.KV) == {"estado": "investigar", "ultimo_contiguo": 1, "faltam": [2]}
    assert "investigar" in store.one("SELECT message FROM alerts WHERE kind='saude' ORDER BY id DESC")["message"]


def test_cada_decisao_ganha_seq_contiguo_e_event_id_repetido_nao_entra_de_novo(circle):
    s = circle.store
    assert trilha.retomar(s) == set()
    assert trilha.acrescentar(s, "pedido:1:pr:7:abc", "mesclar", "squash 5qu45h")
    assert trilha.acrescentar(s, "pedido:2:pr:8:def", "descartar", "toca a constituição")
    assert not trilha.acrescentar(s, "pedido:1:pr:7:abc", "descartar", "segunda vez")
    assert _linhas(s) == [(1, "pedido:1:pr:7:abc", "mesclar"), (2, "pedido:2:pr:8:def", "descartar")]
    assert trilha.retomar(s) == {"pedido:1:pr:7:abc", "pedido:2:pr:8:def"}
    assert s.get(trilha.KV) == {"estado": "ok", "ultimo_contiguo": 2, "faltam": []}


def test_trilha_e_so_de_acrescimo_o_banco_recusa_reescrever_e_apagar(circle):
    s = circle.store
    trilha.acrescentar(s, "pedido:1:pr:7:abc", "mesclar", "")
    with pytest.raises(sqlite3.DatabaseError, match="só de acréscimo"):
        s.x("UPDATE trilha_decisoes SET decisao='descartar'")
    with pytest.raises(sqlite3.DatabaseError, match="só de acréscimo"):
        s.x("DELETE FROM trilha_decisoes")
    assert _linhas(s) == [(1, "pedido:1:pr:7:abc", "mesclar")]
