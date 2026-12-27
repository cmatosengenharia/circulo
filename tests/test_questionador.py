"""Pergunta #1863: a pergunta sobre a falha de um neurônio é a mesma enquanto métrica, neurônio e causa dominante
forem os mesmos; o 'ponto' com sufixo e o texto com os números do giro não fazem dela uma pergunta nova."""
import json
import time

from circulo import planejador_cache, questionador

from test_planejador import PlanLLM, preparar
from test_self_dev import repo  # noqa: F401 — fixture do repositório


def falha(ponto, deterministica=4, transitoria=1, metrica="falha_neuronio"):
    f = deterministica + transitoria
    return {"metrica": metrica, "o_que_mede": "taxa de falha do neurônio que mais falha nas últimas 24 h",
            "ponto": ponto, "falhas": f, "total": f + 4,
            "causas": {"transitoria": transitoria, "deterministica": deterministica, "desconhecida": 0}}


def pergunta(circle, texto, ponto, status, ha_dias=0.0):
    t = time.time() - ha_dias * 86400
    return circle.store.x("INSERT INTO perguntas(chave,persona,texto,evidencia,status,cerebro,score,created_at,updated_at) "
                          "VALUES(?,'cetico',?,?,?,'loop',0.5,?,?)",
                          (f"gerada:{ponto}", texto, json.dumps(falha(ponto)), status, t, t))


def test_mesma_falha_neuronio_com_ponto_e_texto_diferentes_tem_a_mesma_chave():
    k = questionador.chave(falha("loop:progresso:giro_812"))
    assert k == "falha_neuronio:loop:progresso:deterministica"
    assert questionador.chave(falha("loop:progresso:giro_955", deterministica=5)) == k
    assert questionador.chave(falha("loop:progresso:giro_812", deterministica=1, transitoria=4)) != k   # outra causa
    assert questionador.chave(falha("developer:abrir_pr")) != k                                         # outro neurônio
    a = planejador_cache.chave("O loop:progresso falhou 5 de 9 vezes: qual é a causa?", falha("loop:progresso:giro_812"))
    assert planejador_cache.chave("Por que o progresso do loop foi barrado 6 de 10 vezes?", falha("loop:progresso:giro_955")) == a


def test_outra_metrica_com_ponto_continua_separada_pelo_texto():
    assert questionador.chave(falha("loop:progresso:giro_812", metrica="tokens_por_pr")) is None
    assert questionador.chave({"ponto": "loop:progresso", "falhas_24h": 5}) is None
    a = planejador_cache.chave("Quanto custa o progresso do loop?", falha("loop:progresso:a", metrica="tokens_por_pr"))
    assert planejador_cache.chave("Onde o progresso do loop trava?", falha("loop:progresso:b", metrica="tokens_por_pr")) != a


def test_falha_neuronio_ja_descartada_na_janela_nao_chama_a_llm_do_planejador(circle, repo):  # noqa: F811
    llm = PlanLLM(titulo="Progresso do loop sem falha determinística")
    _, plan = preparar(circle, repo, llm)
    circle.store.set("conselho_gerado", {"em": time.time()})
    velha = pergunta(circle, "O loop:progresso falhou 5 de 9 vezes: qual é a causa?", "loop:progresso:giro_812", "descartada", ha_dias=8)
    pid = pergunta(circle, "Por que o progresso do loop foi barrado 6 de 10 vezes em 24 h?", "loop:progresso:giro_955", "valida")
    plan.run(pergunta_id=pid)
    assert len(llm.prompts) == 1                                       # a anterior saiu da janela: pergunta de novo
    circle.store.x("UPDATE perguntas SET status='descartada', updated_at=? WHERE id IN (?,?)", (time.time() - 86400, velha, pid))
    circle.store.x("DELETE FROM planejador_cache")
    circle.store.set("planejador", {"em": 0})
    pid = pergunta(circle, "O neurônio loop:progresso segue falhando (7 de 12): o que evita a falha?", "loop:progresso:giro_990", "valida")
    plan.run(pergunta_id=pid)
    assert len(llm.prompts) == 1                                       # mesma chave, descartada ontem: sem LLM
    assert circle.store.one("SELECT status FROM perguntas WHERE id=?", (pid,))["status"] == "repetida"   # aponta o item da anterior


class Questionador:
    def __init__(self):
        self.prompts = []

    def complete(self, system, prompt, max_tokens):
        self.prompts.append(prompt)
        return json.dumps({"perguntas": [{"persona": "cetico", "metrica": "falha_neuronio",
                                          "texto": "O loop:progresso falhou 7 de 12 vezes: o que evita a falha?"}]}), 500


def test_questionador_nao_gera_de_novo_a_pergunta_da_chave_ja_respondida_e_mede_as_repetidas(circle):
    from circulo.perguntas import _m_falha_neuronio, gerar
    s, agora = circle.store, time.time()
    for i in range(5):
        s.x("INSERT INTO verificacoes(tick,ponto,sujeito,ok,motivo,created_at) VALUES(?,'loop:progresso:giro_990','x',0,"
            "'AssertionError: esperado 1',?)", (i, agora))
    medida = _m_falha_neuronio(s, agora)[1]
    assert questionador.chave({"metrica": "falha_neuronio", **medida}) == "falha_neuronio:loop:progresso:deterministica"
    assert medida["perguntas_mesma_chave_7d"] == 0
    for giro, status in ((527, "descartada"), (999, "descartada"), (1116, "entregue")):
        pergunta(circle, f"O loop:progresso falhou no giro {giro}: qual é a causa?", f"loop:progresso:giro_{giro}", status, ha_dias=1)
    pergunta(circle, "O loop:progresso falhou há 8 dias?", "loop:progresso:giro_1", "descartada", ha_dias=8)
    assert _m_falha_neuronio(s, agora)[1]["perguntas_mesma_chave_7d"] == 3        # a medição do critério: de 4 para 1 ou menos
    llm = Questionador()
    circle.ctx.dl.llm = llm
    assert gerar(circle.ctx) == []                                     # a pergunta da mesma chave não vira modelo de novo
    assert len(llm.prompts) == 1 and '"falha_neuronio": {"mede"' not in llm.prompts[0] and '"tokens_por_pr": {"mede"' in llm.prompts[0]
    s.x("UPDATE perguntas SET updated_at=?", (agora - 8 * 86400,))     # fora da janela: a métrica volta ao catálogo
    s.set("conselho_gerado", {"em": 0})
    assert len(gerar(circle.ctx)) == 1 and '"falha_neuronio": {"mede"' in llm.prompts[1]


def test_evidencias_que_diferem_so_no_ponto_fazem_uma_unica_chamada_ao_questionador(circle, monkeypatch):
    """Pergunta #1925: com as perguntas esgotadas, o Questionador voltava à LLM a cada 3 h com a mesma entrada (8 chamadas
    e 307534 tokens em 24 h, sem PR). A chave da entrada sai antes da chamada, sem o 'ponto' nem os números."""
    from circulo import perguntas
    monkeypatch.setattr(perguntas, "ESGOTADO", float("inf"))           # nenhuma candidata pega dor: gera antes de 1 dia
    s, llm, relogio = circle.store, Questionador(), [time.time()]
    circle.ctx.dl.llm = llm
    monkeypatch.setattr(time, "time", lambda: relogio[0])

    def giro(ponto, falhas, horas):
        relogio[0] += horas * 3600
        s.x("DELETE FROM verificacoes")
        for i in range(falhas):
            s.x("INSERT INTO verificacoes(tick,ponto,sujeito,ok,motivo,created_at) VALUES(?,?,'x',0,'AssertionError: esperado 1',?)",
                (i, ponto, relogio[0]))
        perguntas.gerar(circle.ctx)
        return len(llm.prompts)

    assert giro("loop:progresso:giro_990", 5, 0) == 1
    assert giro("loop:progresso:giro_991", 6, 3.1) == 1                # só o 'ponto' e os números mudaram: sem LLM
    assert giro("developer:abrir_pr:fecho", 6, 3.1) == 2               # outro neurônio: entrada nova, pergunta de novo
    assert giro("loop:progresso:giro_992", 7, 3.1) == 2                # a entrada alternou de volta: já perguntada hoje
    assert giro("developer:abrir_pr:fecho", 6, 24.1) == 3              # a geração de 1 vez por dia continua


def test_metrica_com_pergunta_descartada_sai_do_catalogo_e_sem_metrica_nova_nao_ha_chamada(circle):
    """Pergunta #1925: a chave (métrica + causa) vale para todas as métricas e é comparada com as perguntas descartadas
    ou entregues antes da chamada: a LLM não recebe a métrica de novo e, sem nenhuma sobrando, não é chamada."""
    from circulo.perguntas import METRICAS, gerar
    s, agora, llm = circle.store, time.time(), Questionador()
    circle.ctx.dl.llm = llm

    def respondida(metrica, status):
        s.x("INSERT INTO perguntas(chave,persona,texto,evidencia,status,cerebro,score,created_at,updated_at) "
            "VALUES('gerada:9','cetico',?,?,?,'loop',0.5,?,?)",
            (f"Pergunta sobre {metrica}?", json.dumps({"metrica": metrica, "tokens_24h": 1073624}), status, agora - 86400, agora - 86400))

    respondida("tokens_por_pr", "descartada")
    gerar(circle.ctx)
    assert len(llm.prompts) == 1 and '"tokens_por_pr": {"mede"' not in llm.prompts[0] and '"licoes_abertas": {"mede"' in llm.prompts[0]
    for m in METRICAS:
        respondida(m, "entregue")
    s.set("conselho_gerado", {"em": 0})                                # mais de 1 dia depois: a chave descartada não volta
    assert gerar(circle.ctx) == [] and len(llm.prompts) == 1
    s.x("UPDATE perguntas SET updated_at=?", (agora - 8 * 86400,))     # fora da janela: as métricas voltam ao catálogo
    gerar(circle.ctx)
    assert len(llm.prompts) == 2 and '"tokens_por_pr": {"mede"' in llm.prompts[1]
