"""Fecho 'Não verificado / pulado' (porte do ponytail): todo PR do Developer declara o que ficou sem checar e o risco.

Sem a seção, ou com ela vazia sem justificativa, o PR não abre; com ela, abre e o texto fica no kv do PR."""
import time

import pytest

from circulo import lacunas
from circulo.developer import GitHubComConvencoes
from circulo.licoes import registrar
from circulo.rastro import elo
from circulo.revisor import medir_tecnicas

CORPO = "Correção automática (roteiro #3).\n\nArquivos: circulo/a.py, tests/test_a.py\n\nO gate decide."


class GH:
    def __init__(self):
        self.corpos = []

    def create_pr(self, head, base, title, body):
        self.corpos.append(body)
        return 9


@pytest.mark.parametrize("corpo", [CORPO, f"{CORPO}\n\n## Não verificado / pulado\n\n", f"{CORPO}\n\n## Não verificado / pulado\n\n- nada\n"])
def test_pr_sem_a_secao_ou_com_ela_vazia_e_reprovado(corpo):
    ok, motivo = lacunas.checar(corpo)
    assert not ok and "Não verificado / pulado" in motivo


def test_pr_com_a_secao_passa_e_nada_com_justificativa_tambem():
    ok, texto = lacunas.checar(f"{CORPO}\n\n## Não verificado / pulado\n\nNão rodei o painel no navegador; risco: layout.\n\n## Outra")
    assert ok and texto == "Não rodei o painel no navegador; risco: layout."
    assert lacunas.checar(f"{CORPO}\n\n## Não verificado / pulado\n\nnada: só mudou um teste")[0]


def test_create_pr_sem_declaracao_nao_abre(circle):
    gh = GH()
    with pytest.raises(RuntimeError, match="Não verificado / pulado"):
        GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-3-x", "main", "T", CORPO)
    assert gh.corpos == []


def test_declaracao_da_resposta_do_agente_vai_ao_corpo_e_ao_kv_do_pr(circle, tmp_path):
    resposta = "Mudou circulo/a.py.\nVerificado: pytest -q ok.\nNão verificado / pulado: não testei com o banco real; risco: migração."
    medir_tecnicas(circle, 3, "T", {"resposta": resposta}, [], {}, tmp_path)
    gh = GH()
    assert GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-3-x", "main", "T", CORPO) == 9
    assert "## Não verificado / pulado\n\nnão testei com o banco real; risco: migração." in gh.corpos[0]
    assert circle.store.get(lacunas.REGISTRO)["9"]["texto"] == "não testei com o banco real; risco: migração."


def test_degrau_da_escada_declarado_na_resposta_vai_ao_corpo_do_pr(circle, tmp_path):
    resposta = "Mudou circulo/a.py.\nDegrau: 2 — reusei roadmap.gravar_item\nNão verificado / pulado: nada: só um teste."
    medir_tecnicas(circle, 3, "T", {"resposta": resposta}, [], {}, tmp_path)
    gh = GH()
    GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-3-x", "main", "T", CORPO)
    assert "Degrau: 2 — reusei roadmap.gravar_item" in gh.corpos[0]


def test_declaracao_antiga_do_item_nao_abre_pr_novo_sem_declaracao(circle, tmp_path):
    medir_tecnicas(circle, 3, "T", {"resposta": "Não verificado / pulado: o banco real; risco: migração."}, [], {}, tmp_path)
    medir_tecnicas(circle, 3, "T", {"resposta": "Mudou circulo/a.py."}, [], {}, tmp_path)      # rodada nova, sem a seção
    gh = GH()
    with pytest.raises(RuntimeError, match="Não verificado / pulado"):
        GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-3-x", "main", "T", CORPO)
    assert gh.corpos == []


def _pr(s, n, status="mergeado"):
    s.x("INSERT INTO prs(number,project_id,titulo,branch,status,item_id,arquivos,consertos,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,0,?,?)", (n, 1, f"PR {n}", f"circulo/fix-{n}-1", status, n, "[]", time.time(), time.time()))


def test_metrica_prs_mergeados_com_bloco_e_lacunas_que_viraram_bug(circle):
    s = circle.store
    for n in (1, 2, 3, 4):
        _pr(s, n)
    _pr(s, 5, "aberto")
    lacunas.gravar(s, 1, 1, "não testei no navegador; risco: layout")
    lacunas.gravar(s, 2, 2, "nada: só um teste")
    lacunas.gravar(s, 3, 3, "não rodei com o banco real; risco: migração")
    elo(s, "pr:3", "versao:abc123def456", "entrou_em")
    registrar(circle.ctx, "gate:main", False, sujeito="abc123def456", motivo="CI falhou")
    m = lacunas.ler(s.db)
    assert m["mergeados"] == 4 and m["sem_bloco"] == [4] and m["com_bloco_pct"] == 75
    assert m["declaradas"] == 2 and m["viraram_bug"] == [3] and m["taxa_bug"] == 0.5
    assert [r["pr"] for r in m["riscos"]] == [3, 2, 1]
    assert "PR #4" in lacunas.card(m) and "risco: migração" in lacunas.card(m)
    assert "risco: migração" in lacunas.texto_do_pr(s, 3) and lacunas.texto_do_pr(s, 4) == ""


class _LeituraAntiga:
    """O kv como dois trabalhadores do run_paralelo o leem: os dois leram antes de qualquer um gravar."""

    def __init__(self, store):
        self._s, self._foto = store, {}

    def get(self, key, default=None):
        return self._foto.get(key, default)

    def set(self, key, value):
        self._s.set(key, value)


def test_licao_104_itens_em_paralelo_nao_apagam_a_declaracao_um_do_outro(circle):
    """Lição #104: com 2 itens em paralelo, a declaração do primeiro sumia do kv (ler-modificar-gravar num dict comum)
    e o PR dele, já aprovado nos portões, caía em "PR não aberto: o corpo não tem a seção 'Não verificado / pulado'"."""
    antigo = _LeituraAntiga(circle.store)
    lacunas.registrar_resposta(antigo, 3, "Não verificado / pulado: o banco real; risco: migração.")
    lacunas.registrar_resposta(antigo, 4, "Não verificado / pulado: nada: só um teste.")
    gh = GH()
    GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-3-x", "main", "T3", CORPO)
    GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-4-x", "main", "T4", CORPO)
    assert "o banco real; risco: migração." in gh.corpos[0] and "nada: só um teste." in gh.corpos[1]
