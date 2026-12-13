"""Vigia: travas da autoevolução medidas por sondas, classificadas pelo Jev e tratadas sozinhas."""
import json
import threading
import time
import urllib.request

from circulo import vigia
from circulo.decision import Decision

from test_painel import painel  # noqa: F401 — fixture do servidor do painel


def _trava_pergunta(circle, ha=vigia.ESPERA_PERGUNTA + 60):
    agora = time.time()
    circle.store.x("INSERT INTO perguntas(chave,persona,texto,status,cerebro,eixo,pertinencia,score,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   ("x", "arquiteto", "Qual parte do código mais faz o Developer errar?", "valida", "loop", "arquitetura", 0.86, 0.6, agora - ha, agora - ha))


def test_sondas_so_disparam_com_evidencia_medida(circle):
    assert vigia.sondar(circle.store) == []                                  # loop recém-criado: nada travado
    _trava_pergunta(circle)
    achados = {a["chave"]: a for a in vigia.sondar(circle.store)}
    assert "pergunta_valida_parada" in achados and achados["pergunta_valida_parada"]["evidencia"]["base"] == "medido"
    s = circle.store
    s.set("progresso", {"sem": 12, "recusas": {"planejar_roteiro": 4}})
    chaves = {a["chave"] for a in vigia.sondar(s)}
    assert {"estagnacao", "porteiro_recusa:planejar_roteiro"} <= chaves
    s.set("batimento", {"em": time.time()})
    s.set("etapa", {"nome": "developer", "tick": 9, "em": time.time() - vigia.GIRO_TRAVADO - 5})
    assert "giro_travado" in {a["chave"] for a in vigia.sondar(s)}            # pega o giro parado mesmo sem giro acontecer


def test_jev_classifica_e_o_vigia_age_conforme_a_confianca(circle):
    _trava_pergunta(circle)
    v = vigia.Vigia(circle.ctx)
    r = v.rodar()
    assert r["novos"] >= 1
    row = circle.store.one("SELECT * FROM vigia WHERE chave='pergunta_valida_parada'")
    assert row["status"] == "aberta" and row["veredito"] in ("trava", "em_duvida") and json.loads(row["classificacao"])["trava"]["fonte"]
    nomes = {x["question"] for x in circle.store.q("SELECT question FROM decisions WHERE question LIKE 'vigia_%'")}
    assert any(n.startswith("vigia_trava_") for n in nomes) and any(n.startswith("vigia_acao_") for n in nomes)
    if row["acao"] in ("abrir_item", "alertar"):
        assert circle.store.one("SELECT COUNT(*) n FROM alerts WHERE kind='saude' AND message LIKE 'Vigia:%'")["n"] >= 1
    r2 = v.rodar()
    assert r2["novos"] == 0 or row["veredito"] == "em_duvida"               # trava já aberta não é reclassificada nem realertada
    assert circle.store.one("SELECT vezes FROM vigia WHERE chave='pergunta_valida_parada'")["vezes"] >= 2
    circle.store.x("UPDATE perguntas SET status='feita'")                   # a trava sumiu
    r3 = v.rodar()
    assert "pergunta_valida_parada" in r3["resolvidas"]
    assert circle.store.one("SELECT status FROM vigia WHERE chave='pergunta_valida_parada'")["status"] == "resolvida"


def test_confianca_alta_abre_item_uma_vez_e_media_so_alerta(circle):
    class JevSeguro:
        source, ultimo_modelo = "jev", "jev-1.13.0"

        def __init__(self, conf):
            self.conf = conf

        def ask_many(self, state, qs):
            out = {}
            for qid, q in qs.items():
                out[qid] = Decision(qid, "noul", 0.9, self.conf, "jev") if q.kind == "noul" else Decision(qid, "choice", "abrir_item", self.conf, "jev")
            return out, 10
    s = circle.store
    s.set("progresso", {"sem": 15, "recusas": {}})
    circle.ctx.dl.jev = JevSeguro(0.9)
    vigia.Vigia(circle.ctx).rodar()
    item = s.one("SELECT id, origem, evidencia FROM roadmap WHERE titulo LIKE 'Vigia:%'")
    assert item and item["origem"] == "loop" and item["evidencia"].startswith("Vigia (medido)")
    assert s.one("SELECT item_id FROM vigia WHERE chave='estagnacao'")["item_id"] == item["id"]
    vigia.Vigia(circle.ctx).rodar()
    assert s.one("SELECT COUNT(*) n FROM roadmap WHERE titulo LIKE 'Vigia:%'")["n"] == 1      # não duplica
    s.x("DELETE FROM vigia")
    s.x("DELETE FROM roadmap WHERE titulo LIKE 'Vigia:%'")
    circle.ctx.dl.jev = JevSeguro(0.35)                                      # confiança média: no máximo alerta
    vigia.Vigia(circle.ctx).rodar()
    assert s.one("SELECT acao FROM vigia WHERE chave='estagnacao'")["acao"] == "alertar"
    assert s.one("SELECT COUNT(*) n FROM roadmap WHERE titulo LIKE 'Vigia:%'")["n"] == 0


def test_jev_em_duvida_observa_e_pergunta_de_novo(circle):
    class JevDuvida:
        source, ultimo_modelo = "jev", "jev-1.13.0"

        def ask_many(self, state, qs):
            return {qid: (Decision(qid, "noul", 0.5, 0.02, "jev") if q.kind == "noul" else Decision(qid, "choice", "observar", 0.5, "jev"))
                    for qid, q in qs.items()}, 10
    circle.ctx.dl.jev = JevDuvida()
    _trava_pergunta(circle)
    v = vigia.Vigia(circle.ctx)
    v.rodar()
    r = circle.store.one("SELECT veredito, acao FROM vigia WHERE chave='pergunta_valida_parada'")
    assert r["veredito"] == "em_duvida" and r["acao"] == "observar"
    assert circle.store.one("SELECT COUNT(*) n FROM alerts WHERE message LIKE 'Vigia:%'")["n"] == 0
    assert v.rodar()["novos"] == 1                                           # em dúvida: volta a perguntar


def test_thread_paralela_roda_sem_o_giro_e_para_limpa(circle):
    _trava_pergunta(circle)
    v = vigia.Vigia(circle.ctx, intervalo=0.05)
    v.iniciar()
    fim = time.time() + 3
    while time.time() < fim and not circle.store.get("vigia_ultima"):
        time.sleep(0.05)
    v.parar()
    assert circle.store.get("vigia_ultima") and not v._thread.is_alive()


def test_licao_107_parar_espera_o_ciclo_lento_terminar(circle):
    """Lição #107: no CI o ciclo passou dos 2 s do join depois de gravar vigia_ultima; parar() voltou com a thread viva."""
    v = vigia.Vigia(circle.ctx, intervalo=0.01)
    entrou = threading.Event()

    def medico_lento(now):
        entrou.set()
        time.sleep(2.3)
    v.medico.rodar = medico_lento
    v.iniciar()
    assert entrou.wait(3)
    v.parar()
    assert not v._thread.is_alive()


def test_painel_mostra_o_vigia(circle, painel):  # noqa: F811
    _trava_pergunta(circle)
    vigia.Vigia(circle.ctx).rodar()
    with urllib.request.urlopen(painel + "/api/vigia", timeout=5) as r:
        d = json.loads(r.read())
    assert d["estado"] in ("travado", "observando") and d["abertas"] and "pergunta_valida_parada" in d["sondas"]
    from circulo.projects import kit_project_id
    with urllib.request.urlopen(painel + f"/missao/{kit_project_id(circle.store, 'circulo')}", timeout=5) as r:
        assert 'id="saudeTravas"' in r.read().decode()
    with urllib.request.urlopen(painel + "/api/fluxo/obras", timeout=5) as r:
        assert any(o["agente"] == "vigia" for o in json.loads(r.read())["obras"])


class _PlanejadorParado:
    """Planejador que sempre precisa rodar e não faz nada: só o porteiro do gasto decide."""

    def precisa(self):
        return True

    def run(self, autorizado=False):
        return None


def _porteiro(circle, valor, limiar=0.4):
    from circulo.decision import Gate
    real = circle.ctx.dl.worth_spending

    def ws(action, contexto):
        if contexto.get("task") != "planejar_roteiro":
            return real(action, contexto)
        return Gate(valor >= limiar, Decision("worth_spending", "noul", valor, 0.8, "jev"), limiar)
    circle.ctx.dl.worth_spending = ws


def _pergunta_id(circle):
    return circle.store.one("SELECT id FROM perguntas WHERE status='valida' ORDER BY id LIMIT 1")["id"]


def _novo_ciclo(circle):
    circle.store.set("idle_last", {})                                         # sem espaçamento entre os ciclos do teste
    circle.store.set("progresso", {"sem": 0, "recusas": {}})


def test_porteiro_grava_a_decisao_sobre_a_pergunta_a_cada_ciclo(circle):
    """Lição #14: cada ciclo do porteiro worth_spending.idle_evolution sobre o planejador deixa registro medido."""
    from circulo.planejador import PORTEIRO
    _trava_pergunta(circle)
    pid = _pergunta_id(circle)
    circle.store.set("indagador", {"loop": __import__("time").time()})   # o Indagador não toma o giro deste teste
    circle.planejador = _PlanejadorParado()
    _porteiro(circle, 0.33)
    circle.idle()
    _novo_ciclo(circle)
    circle.idle()
    u = circle.store.get(PORTEIRO)["ultimo"]
    assert (u["pergunta_id"], u["decisao"], u["motivo"], u["limiar"], u["valor"], u["seguidas"]) == \
        (pid, "recusou", "abaixo_do_limiar", 0.4, 0.33, 2)
    _porteiro(circle, 0.7)
    _novo_ciclo(circle)
    circle.idle()
    u = circle.store.get(PORTEIRO)["ultimo"]
    assert (u["decisao"], u["motivo"], u["valor"], u["seguidas"]) == ("aceitou", "acima_do_limiar", 0.7, 1)
    assert len(circle.store.get(PORTEIRO)["historico"]) == 3


def _registro(circle, valor, vezes, em=None):
    from circulo.decision import Gate
    from circulo.planejador import registrar_porteiro
    for _ in range(vezes):
        registrar_porteiro(circle.store, _pergunta_id(circle), Gate(valor >= 0.4, Decision("worth_spending", "noul", valor, 0.8, "jev"), 0.4), now=em)


def test_alerta_de_trava_cita_o_motivo_medido_da_ultima_recusa(circle):
    _trava_pergunta(circle)
    a = {x["chave"]: x for x in vigia.sondar(circle.store)}["pergunta_valida_parada"]
    assert "não está rodando" not in a["sugestao"] and "sem registro" in a["sugestao"]     # sem registro: não adivinha a causa
    _registro(circle, 0.33, 2, em=time.time() - vigia.ESPERA_PERGUNTA - vigia.INTERVALO)   # recusa antiga: sem decisão recente
    a = {x["chave"]: x for x in vigia.sondar(circle.store)}["pergunta_valida_parada"]
    assert "abaixo_do_limiar" in a["sugestao"] and "0.33" in a["sugestao"] and "0.40" in a["sugestao"]
    assert "não está rodando" not in a["sugestao"]
    assert a["evidencia"]["porteiro"]["motivo"] == "abaixo_do_limiar" and a["evidencia"]["porteiro"]["seguidas"] == 2


def test_pergunta_parada_so_dispara_acima_do_limite_por_duas_verificacoes(circle):
    _trava_pergunta(circle, ha=vigia.ESPERA_PERGUNTA + 5)                    # passou do limite só nesta verificação
    assert "pergunta_valida_parada" not in {a["chave"] for a in vigia.sondar(circle.store)}
    circle.store.x("DELETE FROM perguntas")
    _trava_pergunta(circle, ha=vigia.ESPERA_PERGUNTA + vigia.INTERVALO)      # já estava acima na verificação anterior
    assert "pergunta_valida_parada" in {a["chave"] for a in vigia.sondar(circle.store)}


def test_recusada_n_vezes_pelo_mesmo_motivo_vira_recusada_pelo_porteiro_e_abre_revisao_do_limiar(circle):
    _trava_pergunta(circle)
    pid = _pergunta_id(circle)
    _registro(circle, 0.33, vigia.RECUSAS_PORTEIRO)
    v = vigia.Vigia(circle.ctx)
    v.rodar()
    s = circle.store
    assert s.one("SELECT status FROM perguntas WHERE id=?", (pid,))["status"] == "recusada_porteiro"
    item = s.one("SELECT titulo, origem, detalhe FROM roadmap WHERE titulo LIKE 'Vigia: revisar o limiar%'")
    assert item and item["origem"] == "loop" and "worth_spending.idle_evolution" in item["titulo"] and "abaixo_do_limiar" in item["detalhe"]
    assert s.one("SELECT COUNT(*) n FROM vigia WHERE chave='pergunta_valida_parada'")["n"] == 0   # não repete o alerta
    v.rodar()
    assert s.one("SELECT COUNT(*) n FROM roadmap WHERE titulo LIKE 'Vigia: revisar o limiar%'")["n"] == 1


def test_recusa_recente_do_porteiro_nao_e_trava_e_a_espera_conta_da_ultima_decisao(circle):
    """A pergunta #16: validada há 106 min, recusada de propósito (0.33 < 0.40, 1x). Isso é load shedding, não trava."""
    agora = time.time()
    _trava_pergunta(circle, ha=106 * 60)
    _registro(circle, 0.33, 1, em=agora - 5 * 60)
    assert "pergunta_valida_parada" not in {a["chave"] for a in vigia.sondar(circle.store, agora)}
    assert vigia.Vigia(circle.ctx).rodar(agora)["achados"] == 0
    assert circle.store.one("SELECT COUNT(*) n FROM vigia WHERE chave='pergunta_valida_parada'")["n"] == 0
    depois = agora - 5 * 60 + vigia.ESPERA_PERGUNTA + vigia.INTERVALO      # sem decisão do porteiro recente: aí sim é trava
    a = {x["chave"]: x for x in vigia.sondar(circle.store, depois)}["pergunta_valida_parada"]
    assert a["evidencia"]["esperando_min"] == int((vigia.ESPERA_PERGUNTA + vigia.INTERVALO) / 60)
    assert a["evidencia"]["recusa_porteiro"]["motivo"] == "abaixo_do_limiar" and "abaixo_do_limiar" in a["titulo"]


def test_pergunta_recusada_alem_do_prazo_recebe_descarte_explicito(circle):
    from circulo.planejador import PRAZO_PORTEIRO
    _trava_pergunta(circle, ha=PRAZO_PORTEIRO - 60)
    pid = _pergunta_id(circle)
    _registro(circle, 0.33, 1)
    assert circle.store.one("SELECT status FROM perguntas WHERE id=?", (pid,))["status"] == "valida"   # dentro do prazo: espera
    circle.store.x("UPDATE perguntas SET created_at=? WHERE id=?", (time.time() - PRAZO_PORTEIRO, pid))
    _registro(circle, 0.33, 1)
    r = circle.store.one("SELECT status, motivo FROM perguntas WHERE id=?", (pid,))
    assert r["status"] == "descartada_abaixo_do_limiar" and "0.33" in r["motivo"] and "0.40" in r["motivo"]
    assert PRAZO_PORTEIRO + vigia.ESPERA_PERGUNTA + vigia.INTERVALO <= 240 * 60   # destino explícito em até 240 min


def test_fila_cheia_e_contrapressao_e_nao_trava_de_pergunta_validada(circle):
    """Item #50: 6 perguntas validadas esperando 31 min com a fila cheia (2 itens). O planejador espera de propósito:
    o Developer tem trabalho. Alarmar abre mais um item do loop e enche ainda mais a fila."""
    from circulo import planejador as pl
    _trava_pergunta(circle)
    agora = time.time()
    circle.store.set(pl.GATE, {"em": agora, "motivo": "fila cheia (2 itens)"})   # o que Planejador.precisa gravou
    assert "pergunta_valida_parada" not in {a["chave"] for a in vigia.sondar(circle.store, agora)}
    assert vigia.Vigia(circle.ctx).rodar(agora)["achados"] == 0
    circle.store.set(pl.GATE, {"em": agora, "motivo": "teto diário: 24 itens em 24 h (teto 24)"})   # fila livre e parada: trava
    assert "pergunta_valida_parada" in {a["chave"] for a in vigia.sondar(circle.store, agora)}


def test_disparo_da_estagnacao_grava_um_evento_e_conta_nos_30_dias(circle):
    """Pergunta #434: a ação da estagnação fica gravada, e disparos_30d é lido do banco, sem duplicar nos giros seguintes."""
    from circulo.estagnacao import ESTAGNADO
    from circulo.perguntas import METRICAS

    class JevSeguro:
        source, ultimo_modelo = "jev", "jev-1.13.0"

        def ask_many(self, state, qs):
            return {qid: Decision(qid, "noul", 0.9, 0.9, "jev") if q.kind == "noul" else Decision(qid, "choice", "alertar", 0.9, "jev")
                    for qid, q in qs.items()}, 10
    s, agora = circle.store, time.time()
    circle.ctx.dl.jev = JevSeguro()
    v = vigia.Vigia(circle.ctx)
    s.set("progresso", {"sem": 3, "recusas": {}})                             # a pendência sintética parada, abaixo do limiar
    v.rodar(agora)
    assert vigia.disparos_30d(s, "estagnacao", agora) == 0 and vigia.resumo(s)["disparos_30d"]["estagnacao"] == 0
    for i, sem in enumerate((ESTAGNADO, ESTAGNADO + 1, ESTAGNADO + 2)):      # passa do limiar e segue parada
        s.set("progresso", {"sem": sem, "recusas": {}})
        v.rodar(agora + 60 * (i + 1))
    ev = [dict(r) for r in s.q("SELECT * FROM vigia_disparos WHERE chave='estagnacao'")]
    assert len(ev) == 1 and ev[0]["acao"] == "alertar"
    assert json.loads(ev[0]["evidencia"])["giros_sem_avanco"] == ESTAGNADO and json.loads(ev[0]["evidencia"])["limiar"] == ESTAGNADO
    s.x("INSERT INTO vigia_disparos(chave,acao,evidencia,em) VALUES('estagnacao','alertar','{}',?)", (agora - 31 * 86400,))
    assert vigia.disparos_30d(s, "estagnacao", agora + 300) == 1               # o de 31 dias atrás fica fora da janela
    assert vigia.resumo(s)["disparos_30d"]["estagnacao"] == 1
    assert METRICAS["estagnacao"][1](s, agora + 300)[1]["disparos_30d"] == 1   # o auditor lê o número, não "desconhecido"


CAUSAS_REAIS = [                       # mensagens de erro como chegam em verificacoes.motivo
    ("TimeoutError: timed out", "transitoria"),
    ("The read operation timed out", "transitoria"),
    ("subprocess.TimeoutExpired: Command '['claude', '-p']' timed out after 900 seconds", "transitoria"),
    ("HTTP Error 429: Too Many Requests", "transitoria"),
    ("Error code: 429 - {'type': 'error', 'error': {'type': 'rate_limit_error'}}", "transitoria"),
    ("HTTP Error 502: Bad Gateway", "transitoria"),
    ("Error code: 529 - {'type': 'error', 'error': {'type': 'overloaded_error', 'message': 'Overloaded'}}", "transitoria"),
    ("json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)", "transitoria"),
    ("saída da LLM sem_json", "transitoria"),
    ("schema inválido: falta_chave titulo", "deterministica"),
    ("jsonschema.exceptions.ValidationError: 'titulo' is a required property", "deterministica"),
    ("entrada vazia: nenhum lançamento para classificar", "deterministica"),
    ("CircuitoAberto: a LLM está em pausa pelo disjuntor (conta sem crédito)", "deterministica"),
    ("Your credit balance is too low to access the Anthropic API", "deterministica"),
    ("bloqueado em 2026-10-28 14:02: 3 falhas locais iguais (developer:testes:AssertionError); reteste em 6 h", "deterministica"),
    ("havia trabalho pendente e nada avançou em 10 giros; causa provável: sem recusa registrada", "deterministica"),
    ("FAILED tests/test_vigia.py::test_x - AssertionError: assert 1 == 2", "deterministica"),
    ("", "desconhecida"),
    ("algo estranho aconteceu", "desconhecida"),
    ("roteiro #503 tem 500 linhas", "desconhecida"),            # número solto não é status HTTP
]


def test_causa_da_falha_do_neuronio_e_classificada_por_regra_e_so_a_transitoria_repete():
    """Pergunta #511: tabela de mensagens reais de cada classe; só a transitória pode acionar retry com backoff."""
    for texto, classe in CAUSAS_REAIS:
        assert vigia.classificar_causa(texto) == classe, texto
        assert vigia.pode_repetir(texto) is (classe == "transitoria"), texto
    assert vigia.classificar_causa(None) == "desconhecida"


def test_revisao_dupla_esgotada_e_deterministica_e_nao_repete(tmp_path):
    """Pergunta #1325: developer:abrir_pr:revisao_dupla_validador_jev teve 31 falhas, todas 'desconhecida'. O portão só
    falha depois das rodadas esgotadas; os achados são texto livre e não podem virar 'transitoria' por citar timeout."""
    from circulo import revisao_dupla
    from circulo.state import Store
    s = Store(tmp_path / "c.db")
    s.x(revisao_dupla.ESQUEMA)
    s.x("INSERT INTO revisao_dupla(item, wt, rodada, llm, jev, decisao, achados, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (7, str(tmp_path.resolve()), 2, 1, 0, "devolver", '["Jev (rubrica, testes=0.2): teste sem timeout"]', 0.0))
    motivo = revisao_dupla.portao(s, 7, tmp_path).motivo
    assert "sem acordo entre Validador e Jev" in motivo
    assert vigia.classificar_causa(motivo) == "deterministica"
    assert vigia.pode_repetir(motivo) is False
    assert vigia.causas_por_classe([motivo] * 31)["desconhecida"] == 0


def test_so_a_causa_transitoria_aciona_o_retry_com_backoff_do_planejador(circle, monkeypatch):
    """Pergunta #511: o timeout repete uma vez com espera; o mesmo timeout vindo do disjuntor aberto (determinística) não."""
    from circulo import planejador as pl
    from test_planejador_mesmo_giro import LLMSeq, _pergunta, _plan
    esperas = []
    monkeypatch.setattr(pl, "dormir", esperas.append)
    _pergunta(circle)
    llm = LLMSeq(TimeoutError("The read operation timed out"))
    assert _plan(circle, llm).run() and llm.chamadas == 2 and len(esperas) == 1
    circle.store.x("UPDATE perguntas SET status='descartada'")
    _pergunta(circle, "outra pergunta?")     # a mesma pergunta já respondida seria reaproveitada sem LLM (planejador_cache)
    llm = LLMSeq(TimeoutError("disjuntor aberto: a LLM está em pausa"))
    try:
        _plan(circle, llm).run()
    except TimeoutError:
        pass
    assert llm.chamadas == 1 and len(esperas) == 1                       # nenhuma nova tentativa nem espera


def test_leitura_de_falha_neuronio_expoe_a_fracao_por_classe_do_lider(circle):
    """Pergunta #511: a métrica falha_neuronio conta por classe as falhas do neurônio que mais falha em 24 h."""
    from circulo.perguntas import METRICAS
    s, agora = circle.store, time.time()
    linhas = [("loop:progresso", 0, "TimeoutError: timed out"), ("loop:progresso", 0, "HTTP Error 429: Too Many Requests"),
              ("loop:progresso", 0, "schema inválido: falta_chave titulo"), ("loop:progresso", 0, "algo estranho"),
              ("loop:progresso", 1, ""), ("developer", 0, "HTTP Error 502: Bad Gateway"), ("developer", 1, ""),
              ("developer", 1, ""), ("loop:progresso", 0, "TimeoutError: timed out")]
    for i, (ponto, ok, motivo) in enumerate(linhas):
        ts = agora - 2 * 86400 if i == len(linhas) - 1 else agora - 60           # a última fica fora das 24 h
        s.x("INSERT INTO verificacoes(tick,ponto,ok,motivo,created_at) VALUES(0,?,?,?,?)", (ponto, ok, motivo, ts))
    _, ctx = METRICAS["falha_neuronio"][1](s, agora)
    assert ctx["ponto"] == "loop:progresso" and ctx["falhas"] == 4 and ctx["total"] == 5
    assert ctx["causas"] == {"transitoria": 2, "deterministica": 1, "desconhecida": 1}
    assert ctx["fracao_transitoria"] == 0.5 and ctx["fracao_deterministica"] == 0.25
