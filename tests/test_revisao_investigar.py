"""Crítico sem correção proposta vira 'investigar' e teto de rodadas que passa com avisos (técnica do reviewer do
OpenMontage, reimplementada): o achado do revisor só barra com a correção proposta; sem ela é rebaixado e contado no
console. Depois de `TETO` rodadas sem acordo no item, a revisão dupla para de barrar: o PR abre com os avisos no corpo."""
import json

from test_revisao_dupla import APROVA, ITEM, JevFalso, _wt

from circulo import revisao_dupla, validador
from circulo.developer import GitHubComConvencoes

CORPO = ("Correção automática (roteiro #7).\n\nArquivos: circulo/a.py, tests/test_a.py\n\nO gate decide.\n\n"
         "## Não verificado / pulado\n\nnada: só mudou um teste")


def _reprova(correcao: str) -> str:
    """Veredito com um achado que o teste prova (x = 2 no PR, x = 1 na base) e a correção proposta dada."""
    return json.dumps({"aprovado": False, "problemas": [{"problema": "regressão em app.py", "correcao": correcao}], "risco": "alto",
                       "provas": [{"achado": 0, "tipo": "regression", "teste": "from app import x\n\n\ndef test_x():\n    assert x == 1\n"}]})


class GH:
    def __init__(self):
        self.corpos = []

    def create_pr(self, head, base, title, body):
        self.corpos.append(body)
        return 9


def test_critico_sem_correcao_proposta_vira_investigar_nao_barra_e_e_contado_no_console(circle, tmp_path):
    wt, base = _wt(tmp_path)
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: _reprova("  "), externo=lambda s, p: None)
    assert v["aprovado"] and v["revisao_dupla"] == "acordo"
    assert v["investigar"] == ["regressão em app.py"] and v["problemas"] == []
    r = circle.store.one("SELECT motivo FROM verificacoes WHERE ponto=? ORDER BY id DESC", (validador.PONTO_INVESTIGAR,))
    assert r["motivo"].startswith("1 rebaixado(s) a investigar") and "regressão em app.py" in r["motivo"]


def test_critico_com_correcao_proposta_barra(circle, tmp_path):
    wt, base = _wt(tmp_path)
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: _reprova("volte x para 1"), externo=lambda s, p: None)
    assert not v["aprovado"] and v["revisao_dupla"] == "corrigir"
    assert v["problemas"] == ["regressão em app.py → correção: volte x para 1"] and v["investigar"] == []


def test_critico_provado_e_com_correcao_segue_devolvendo_o_item_depois_do_teto(circle, tmp_path):
    wt, base = _wt(tmp_path)
    rodadas = [validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: _reprova("volte x para 1"),
                                    externo=lambda s, p: None) for _ in range(3)]
    assert [r["revisao_dupla"] for r in rodadas] == ["corrigir", "devolver", "devolver"] and not rodadas[2]["aprovado"]


def test_achado_do_revisor_externo_sem_correcao_tambem_e_rebaixado(circle, tmp_path):
    wt, base = _wt(tmp_path)
    externo = {**validador.veredito_de(_reprova("")), "comando": "codex"}
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=lambda s, p: APROVA, externo=lambda s, p: externo)
    assert v["aprovado"] and v["investigar"] == ["revisor externo (codex): regressão em app.py"]


def test_depois_do_teto_de_rodadas_sem_acordo_o_pr_segue_com_os_avisos_no_corpo(circle, tmp_path):
    wt, base = _wt(tmp_path)
    circle.ctx.dl.jev = JevFalso({"escopo": 0.0})
    rodadas = [validador.revisar_pr(circle.ctx, wt, base, ITEM, chamar=lambda s, p: APROVA, externo=lambda s, p: None) for _ in range(4)]
    assert [r["revisao_dupla"] for r in rodadas] == ["corrigir", "devolver", "avisos", "avisos"]
    assert not rodadas[1]["aprovado"] and rodadas[2]["aprovado"]
    assert any("escopo" in a for a in rodadas[2]["avisos"])
    assert revisao_dupla.portao(circle.store, 7, wt) is None                      # o mesmo worktree da rodada devolvida não barra mais
    gh = GH()
    GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-7-x", "main", "T", CORPO)
    assert "Avisos da revisão dupla" in gh.corpos[0] and "mudança fora do escopo do item" in gh.corpos[0]
    GitHubComConvencoes(gh, circle.store).create_pr("circulo/fix-8-x", "main", "T", CORPO)
    assert "Avisos da revisão dupla" not in gh.corpos[1]                          # outro item, sem rodada: corpo sem avisos
