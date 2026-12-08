"""Memória com limite físico (Curator do hermes-agent): o bloco de lições injetado no Developer tem teto de caracteres;
acima dele, as de menor confiança e mais tempo sem uso ficam obsoletas, e a obsoleta 30 dias sem uso é arquivada e sai
do prompt."""
import time

from circulo.curador_licoes import ARQUIVAR_DIAS, CABECALHO, ORCAMENTO, podar


def licao(store, lid, confianca, status="validada", em=None, classe="trabalho"):
    em = time.time() - lid if em is None else em
    store.x("INSERT INTO licoes(id,assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,"
            "primeira_tick,ultima_tick,created_at,updated_at,camada,confianca) VALUES(?,?,?,?,?,?,?,1,0,0,0,?,?,'regra',?)",
            (lid, f"developer:abrir_pr:x{lid}", "developer:abrir_pr", classe, f"erro {lid}",
             f"Já corrigido; checagem: teste {lid}; não repetir: " + "x" * 250, status, em, em, confianca))


def bloco(circle) -> str:
    """O texto inteiro que vai ao prompt (cabeçalho incluído; sem práticas no banco, é só o bloco de lições)."""
    texto = circle.licoes.contexto(limite=50)
    assert texto.startswith(CABECALHO)
    return texto


def linhas_do_bloco(circle) -> list[str]:
    return [linha for linha in bloco(circle).splitlines() if linha.startswith("- #")]


def test_vinte_licoes_acima_do_orcamento_ficam_no_teto_e_as_de_menor_confianca_ficam_obsoletas(circle):
    s = circle.store
    for lid in range(1, 21):
        licao(s, lid, round(0.1 + lid * 0.04, 2))
    antes = len(CABECALHO) + sum(len(r["prevencao"]) + 40 for r in s.q("SELECT prevencao FROM licoes"))
    assert antes > ORCAMENTO                                                   # as 20 passam do orçamento

    podar(s, time.time())

    assert len(bloco(circle)) <= ORCAMENTO                                     # o texto injetado inteiro, com cabeçalho
    linhas = linhas_do_bloco(circle)
    ativas_txt = [linha for linha in linhas if "[validada" in linha]
    assert len(CABECALHO + "\n" + "\n".join(ativas_txt)) <= ORCAMENTO          # a poda (não só o corte) fez as ativas caberem
    status = {r["id"]: r["status"] for r in s.q("SELECT id, status FROM licoes")}
    ativas = sorted(i for i, st in status.items() if st == "validada")
    assert ativas and ativas == list(range(21 - len(ativas), 21))          # as de maior confiança permanecem
    assert all(status[i] == "obsoleta" for i in range(1, 21 - len(ativas)))  # as demais ficam obsoletas
    assert all(any(linha.startswith(f"- #{i} [validada") for linha in linhas) for i in ativas)
    assert len(ativas_txt) == len(ativas)                                      # nenhuma ativa ficou fora do prompt


def test_bloco_nunca_passa_do_teto_mesmo_sem_poda(circle):
    for lid in range(1, 21):
        licao(circle.store, lid, 0.5, status="aberta")
    assert len(bloco(circle)) <= ORCAMENTO


def test_obsoleta_sem_uso_por_30_dias_vira_arquivada_e_sai_do_prompt(circle):
    s, agora = circle.store, time.time()
    licao(s, 1, 0.5, status="obsoleta", em=agora - (ARQUIVAR_DIAS + 1) * 86400)
    licao(s, 2, 0.5, status="obsoleta", em=agora - (ARQUIVAR_DIAS - 1) * 86400)
    podar(s, agora)
    assert {r["id"]: r["status"] for r in s.q("SELECT id, status FROM licoes")} == {1: "arquivada", 2: "obsoleta"}
    texto = bloco(circle)
    assert "#1 " not in texto and "#2 [obsoleta" in texto


def test_arquivada_que_volta_reincide(circle):
    s = circle.store
    licao(s, 1, 0.5, status="arquivada", em=time.time() - 40 * 86400)
    circle.licoes.verificar("developer:abrir_pr", False, motivo="x", assinatura="developer:abrir_pr:x1")
    assert s.one("SELECT status FROM licoes WHERE id=1")["status"] == "reincidente"
