"""Lição #26: o reparo rodava o pytest num id inventado ('ERROR: file or directory not found'). O id é conferido por
`ast` antes (arquivo, classes, função, sem o sufixo `[...]`), e a recusa devolve os `test_*` reais do arquivo."""
import io
import json
import re
import time
from contextlib import redirect_stdout
from pathlib import Path

from circulo import developer, fatiador
from circulo.developer import (ALVO_INEXISTENTE, CONVENCOES, alvo_coletado, alvo_pytest_existe, convencoes,
                               estimar_passos, limiar_calibrado, limiar_de_passos, listar_testes, no_controle,
                               relatorio_convencoes)
from circulo.licoes import assinatura_de
from circulo.neuronios import ABRIR_PR, avaliar_aprendidos, criar_portao
from circulo.registro import registrar as registrar_llm
from circulo.reparo import REPARO, DeveloperComReparo

from test_fatiador import preparar, subs
from test_reparo import SemFechoAgent, dev_de
from test_self_dev import TEST_CMD, FakeGH, FixAgent, erro_recorrente, repo  # noqa: F401 — fixture do repositório

RAIZ = Path(__file__).resolve().parent.parent
REAL = "test_200_decisoes_do_worth_spending_saem_da_duvida_concordando_com_a_regra"

MODULO = '''
import pytest


def test_solto():
    pass


@pytest.mark.parametrize("n", [1, 2])
def test_param(n):
    pass


class TestFora:
    def test_metodo(self):
        pass

    class TestDentro:
        async def test_fundo(self):
            pass


class TestHerda(Base):
    pass
'''


def _repo(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_m.py").write_text(MODULO)
    return tmp_path


def test_licao_26_id_inventado_nao_existe():
    assert not alvo_pytest_existe(RAIZ, f"tests/test_vigia_trava_estado.py::{REAL}")
    assert not alvo_pytest_existe(RAIZ, "tests/test_jev_replay.py::test_200_decisoes_...")


def test_id_valido_existe():
    assert alvo_pytest_existe(RAIZ, f"tests/test_jev_replay.py::{REAL}")
    assert alvo_pytest_existe(RAIZ, "tests/test_jev_replay.py")


def test_id_de_classe_e_de_classe_aninhada(tmp_path):
    raiz = _repo(tmp_path)
    assert alvo_pytest_existe(raiz, "tests/test_m.py::TestFora::test_metodo")
    assert alvo_pytest_existe(raiz, "tests/test_m.py::TestFora::TestDentro::test_fundo")
    assert alvo_pytest_existe(raiz, "tests/test_m.py::TestFora")
    assert alvo_pytest_existe(raiz, "tests/test_m.py::TestHerda::test_da_base")      # herdado: o ast não vê, não recusa
    assert not alvo_pytest_existe(raiz, "tests/test_m.py::TestFora::test_solto")
    assert not alvo_pytest_existe(raiz, "tests/test_m.py::test_metodo")
    assert not alvo_pytest_existe(raiz, "tests/test_m.py::TestSumida::test_metodo")


def test_id_parametrizado(tmp_path):
    raiz = _repo(tmp_path)
    assert alvo_pytest_existe(raiz, "tests/test_m.py::test_param[1]")
    assert alvo_pytest_existe(raiz, "tests/test_m.py::test_param[a::b-2]")
    assert not alvo_pytest_existe(raiz, "tests/test_m.py::test_outro[1]")
    assert listar_testes(raiz, "tests/test_m.py") == [
        "test_solto", "test_param", "TestFora::test_metodo", "TestFora::TestDentro::test_fundo"]


def test_licao_26_reparo_recusa_alvo_inexistente_sem_rodar_o_pytest(circle, tmp_path):
    s, agora = circle.store, time.time()
    lid = s.x("INSERT INTO licoes(assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,created_at,"
              "updated_at) VALUES('developer:reparo:x','developer','trabalho','d','p','aberta',1,0,?,?)", (agora, agora))
    criar_portao(s, ABRIR_PR, "comando", {"argv": ["-m", "pytest", "-q", "tests/test_m.py::test_inventado"]},
                 "teste tests/test_m.py::test_inventado", licao_id=lid)
    [r] = avaliar_aprendidos(s, ABRIR_PR, _repo(tmp_path), {}, {})
    assert r.ok and "alvo_inexistente" in r.motivo and "não existe mais" in r.motivo
    assert "test_solto" in r.motivo and "TestFora::test_metodo" in r.motivo
    assert s.one("SELECT status FROM licoes WHERE id=?", (lid,))["status"] == "obsoleta"


COM_INIT = '''
class TestComInit:
    def __init__(self):
        pass

    def test_a(self):
        pass


def test_existe():
    pass
'''


def test_licao_26_id_que_o_ast_ve_mas_o_pytest_nao_coleta(tmp_path):
    """lição #26 (pergunta #482): classe com `__init__` passa no `ast`, mas o pytest não a coleta."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_c.py").write_text(COM_INIT)
    assert alvo_pytest_existe(tmp_path, "tests/test_c.py::TestComInit::test_a")
    assert not alvo_coletado(tmp_path, "tests/test_c.py::TestComInit::test_a")
    assert alvo_coletado(tmp_path, "tests/test_c.py::test_existe")


def test_licao_26_reparo_nao_roda_o_pytest_no_id_nao_coletado_e_registra_uma_causa(circle, tmp_path):
    """lição #26: o id que a coleta não acha não roda; vira uma única lição developer:reparo:alvo_inexistente, seja
    qual for o nome do teste, e a recusa leva os testes reais do arquivo."""
    s = circle.store
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_c.py").write_text(COM_INIT)
    (tmp_path / "tests" / "test_vigia_trava_estado.py").write_text("def test_trava():\n    pass\n")
    for alvo in ("tests/test_c.py::TestComInit::test_a", "tests/test_vigia_trava_estado.py::test_200_decisoes_x"):
        criar_portao(s, ABRIR_PR, "comando", {"argv": ["-m", "pytest", "-q", alvo]}, f"teste {alvo}", None)
    r1, r2 = avaliar_aprendidos(s, ABRIR_PR, tmp_path, {}, {})
    assert r1.ok and "recusa alvo_inexistente" in r1.motivo and "pytest não rodou" in r1.motivo
    assert "test_existe" in r1.motivo and r2.ok and "test_trava" in r2.motivo
    lics = s.q("SELECT assinatura, ocorrencias FROM licoes")
    assert [(x["assinatura"], x["ocorrencias"]) for x in lics] == [(ALVO_INEXISTENTE, 2)]
    assert {v["causa"] for v in s.q("SELECT causa FROM verificacoes WHERE ponto=?", (REPARO,))} == {"alvo_inexistente"}


def test_licao_26_file_or_directory_not_found_tem_assinatura_unica():
    """lição #26: lições #31 e #35 eram a mesma causa com nomes de teste diferentes."""
    sigs = {assinatura_de(REPARO, f"- aprendido#{n}: teste {alvo}: ERROR: {erro}: {alvo}\n\nno tests ran in 0.01s")
            for n, alvo in ((3, "tests/test_vigia_trava_estado.py::test_200_decisoes_x"), (9, "tests/test_b.py::test_y"))
            for erro in ("file or directory not found", "not found")}
    assert sigs == {ALVO_INEXISTENTE}


MAX_TURNS = json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 41,
                        "terminal_reason": "max_turns"})


class Error2PassAgent:
    """Corrige app.py, mas o teste novo só 'falha' na base por importar uma dependência que não existe (error2pass)."""

    def __init__(self):
        self.tasks = []

    def run(self, task, workdir):
        self.tasks.append(task)
        (Path(workdir) / "app.py").write_text("def soma(a, b):\n    return a + b\n")
        (Path(workdir) / "tests").mkdir(exist_ok=True)
        m = re.search(r"lição #(\d+)", task)
        (Path(workdir) / "tests" / "test_app.py").write_text(
            "import dependencia_que_nao_existe  # noqa: F401\nfrom app import soma\n\n\n"
            f"def test_soma():\n    # lição #{m.group(1) if m else 0}\n    assert soma(2, 2) == 4\n")
        return {"ok": True, "tokens": 1000, "log": "ok", "resposta": "Não verificado / pulado: nada: agente de teste."}


def test_licao_65_66_developer_nao_abre_pr_com_teste_que_so_falha_por_erro_de_coleta(circle, repo, tmp_path):  # noqa: F811
    """Lições #65 e #66: antes do PR, o Developer roda os testes novos no código antigo. Erro de coleta ou de import de
    algo fora do repositório não reproduz nada: a tarefa volta ao Developer como 'inconclusivo' e nenhum PR (nem CI) sai."""
    erro_recorrente(circle)
    agent = Error2PassAgent()
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    r = dev.run_once()
    assert not gh.prs and "inconclusivo" in r.detalhe, r.detalhe
    assert len(agent.tasks) == 2 and "inconclusivo" in agent.tasks[1]


def test_licao_59_estimar_passos_com_entradas_conhecidas():
    """lição #59: o Developer parava no máximo de passos (38 em 709). A fração prevista sai por regra, antes de rodar."""
    assert estimar_passos([], [], 40) == 0.2                                         # ler, testar, lint, commit
    assert estimar_passos(["circulo/a.py", "circulo/b.py"], ["f", "g", "h", "i", "j"], 40) == 0.875
    assert estimar_passos(["circulo/a.py"], ["f"], 80) == 17 / 80
    assert limiar_de_passos([]) == limiar_de_passos([0.3, 0.4]) == 0.8                # poucas amostras: o palpite inicial
    assert limiar_de_passos([0.9, 0.5, 0.7, 1.0, 0.6]) == 0.5                         # p20 das que estouraram


def test_licao_59_risco_de_passos_acima_do_limiar_vai_ao_fatiador_antes(circle, repo):  # noqa: F811
    """lição #59: 2 módulos e 5 funções não passam dos limites do fatiador, mas preveem 87,5% dos passos: divide.
    (1.70: o limite padrão subiu para 80 passos; o agente aqui tem 40, a fração é do limite do agente em uso.)"""
    item, dev, agent, llm = preparar(circle, repo)
    agent.max_turns = 40
    circle.store.x("UPDATE roadmap SET detalhe=? WHERE id=?", (
        "Em circulo/alfa.py mudar contar() e somar() e medir(); em circulo/beta.py mudar ler() e gravar()", item))
    alvo = fatiador.proximo(circle.ctx, dev, circle.planejador)
    partes = subs(circle, item)
    assert len(partes) == 2 and alvo == partes[0]["id"] and llm.prompts == []
    assert (circle.store.get("developer_passos") or {})["Item grande demais"]["fracao"] == 0.875


def test_licao_59_parada_no_maximo_de_passos_devolve_a_tarefa_ao_fatiador(circle, repo):  # noqa: F811
    """lição #59, reserva: a tarefa que parou no máximo de passos não volta inteira; o fatiador a divide."""
    item, dev, agent, llm = preparar(circle, repo)
    circle.licoes.verificar("developer:agente", False, sujeito="Item grande demais", motivo=MAX_TURNS, licao=False)
    alvo = fatiador.proximo(circle.ctx, dev, circle.planejador)
    a, b = subs(circle, item)
    assert alvo == a["id"] and len(llm.prompts) == 1 and "máximo de passos" in llm.prompts[0]
    assert circle.store.one("SELECT status FROM roadmap WHERE id=?", (item,))["status"] == "dividido"


def test_licao_59_limiar_recalibrado_pelas_tarefas_que_estouraram(circle):
    s = circle.store
    assert limiar_calibrado(s) == 0.8
    s.set("developer_passos", {f"t{i}": {"fracao": f, "limite": 40} for i, f in enumerate([0.9, 0.5, 0.7, 1.0, 0.6, 0.2])})
    for i in range(5):
        circle.licoes.verificar("developer:agente", False, sujeito=f"t{i}", motivo=MAX_TURNS, licao=False)
    circle.licoes.verificar("developer:agente", False, sujeito="t5", motivo="AssertionError", licao=False)   # outra causa
    assert limiar_calibrado(s) == 0.5


def test_licao_59_passos_usados_por_tarefa_e_fracao_acima_de_80_do_limite(circle):
    """lição #59: os passos usados de fato ficam por tarefa (o maior das execuções) e o relatório mostra a fração das
    tarefas acima de 80% do limite (alvo: menos de 5%). Tarefa só com uso registrado não quebra o limiar calibrado."""
    s = circle.store
    assert developer.passos_usados({"log": "texto\n" + MAX_TURNS}) == 41                # o num_turns do evento `result`
    assert developer.passos_usados({"log": "ok", "passos": ["Read a.py", "Edit a.py"]}) == 2   # sem result: os passos vistos
    assert developer.passos_usados({"log": "ok"}) is None
    developer.registrar_passos(s, "grande", 0.875, 80)
    for titulo, usados in [("grande", 41), ("grande", 70), ("grande", 30), ("a", 10), ("b", 64), ("c", 12)]:
        developer.registrar_passos_usados(s, titulo, usados, 80)
    reg = s.get("developer_passos")
    assert reg["grande"]["usados"] == 70 and reg["grande"]["fracao"] == 0.875 and reg["c"] == {**reg["c"], "usados": 12}
    developer.registrar_passos(s, "grande", 0.5, 80)                                    # nova estimativa não apaga o uso
    assert s.get("developer_passos")["grande"] == {**s.get("developer_passos")["grande"], "fracao": 0.5, "usados": 70}
    assert limiar_calibrado(s) == 0.8
    r = developer.relatorio_passos(s)
    assert r == {"tarefas": 4, "acima_de_80": 1, "fracao_acima_de_80": 0.25, "alvo": 0.05, "dentro_do_alvo": False}
    assert developer.relatorio_passos(s, desde=time.time() + 60)["fracao_acima_de_80"] is None


class AgenteComTurnos(FixAgent):
    max_turns = 40

    def run(self, task, workdir):
        out = super().run(task, workdir)
        return {**out, "log": json.dumps({"type": "result", "subtype": "success", "num_turns": 33})}


def test_licao_59_developer_grava_os_passos_usados_de_cada_execucao(circle, repo):  # noqa: F811
    """lição #59: cada execução do agente grava os passos usados e o limite do agente em uso, antes do portão do PR."""
    item = erro_recorrente(circle)
    dev = DeveloperComReparo(circle.ctx, repo, AgenteComTurnos(), FakeGH(), test_cmd=TEST_CMD, lint_cmd=[], fix_cmds=[])
    dev.run_once()
    ev = circle.store.get("developer_passos")[item["titulo"][:120]]
    assert ev["usados"] == 33 and ev["limite"] == 40


AGENTS ="# Convenções\n\n## Testes\nrode `python -m pytest -q`\n\n```sh\n# não é seção\n```\n\n### Armadilhas\nnada\n"


def test_convencoes_hash_secoes_e_grupo_de_controle(tmp_path):
    """Sem AGENTS.md nada entra; com ele, hash e títulos das seções; o controle (~20%, por título) fica sem o texto."""
    assert convencoes(tmp_path, "t") == {"hash": None, "secoes": [], "com_convencoes": False, "linhas": 0, "bytes": 0,
                                         "texto": ""}
    (tmp_path / "AGENTS.md").write_text(AGENTS)
    com, ctrl = convencoes(tmp_path, "t", fracao_controle=0), convencoes(tmp_path, "t", fracao_controle=1)
    assert com["secoes"] == ["Convenções", "Testes", "Armadilhas"] and com["com_convencoes"]
    assert "rode `python -m pytest -q`" in com["texto"] and com["linhas"] == 11 and com["bytes"] == len(AGENTS.encode())
    assert ctrl["hash"] == com["hash"] and ctrl["secoes"] == [] and not ctrl["com_convencoes"] and ctrl["texto"] == ""
    sorteio = [no_controle(f"tarefa {i}") for i in range(2000)]
    assert sorteio == [no_controle(f"tarefa {i}") for i in range(2000)]          # determinístico
    assert 0.17 < sum(sorteio) / len(sorteio) < 0.23


class GHComCorpo(FakeGH):
    def create_pr(self, head, base, title, body):
        self.corpos = [*getattr(self, "corpos", []), body]
        return super().create_pr(head, base, title, body)


def _pr_com_agents_md(circle, repo, titulo):  # noqa: F811
    (repo / "AGENTS.md").write_text(AGENTS)
    item = erro_recorrente(circle)
    circle.store.x("UPDATE roadmap SET titulo=? WHERE id=?", (titulo, item["id"]))
    agent, gh = FixAgent(), GHComCorpo()
    dev = DeveloperComReparo(circle.ctx, repo, agent, gh, test_cmd=TEST_CMD, lint_cmd=[], fix_cmds=[])
    r = dev.run_once()
    assert r.status == "proposto", r.detalhe
    ev = circle.store.get(CONVENCOES)[titulo]
    assert ev["hash"] == convencoes(repo, titulo)["hash"] and f"`{ev['hash']}`" in gh.corpos[0]
    return ev, agent.tasks[0], gh.corpos[0]


def test_pr_do_developer_lista_hash_e_secoes_do_agents_md(circle, repo):  # noqa: F811
    """Todo PR do Developer leva o evento da tarefa: hash do AGENTS.md, seções injetadas e com_convencoes."""
    assert not no_controle("Corrigir soma")
    ev, prompt, corpo = _pr_com_agents_md(circle, repo, "Corrigir soma")
    assert ev["com_convencoes"] and ev["secoes"] == ["Convenções", "Testes", "Armadilhas"]
    assert "rode `python -m pytest -q`" in prompt
    assert "seções injetadas: Convenções, Testes, Armadilhas (com_convencoes=1)" in corpo


def test_pr_do_grupo_de_controle_registra_o_hash_sem_injetar(circle, repo):  # noqa: F811
    assert no_controle("Corrigir soma com convenções")
    ev, prompt, corpo = _pr_com_agents_md(circle, repo, "Corrigir soma com convenções")
    assert not ev["com_convencoes"] and ev["secoes"] == [] and "rode `python -m pytest -q`" not in prompt
    assert "grupo de controle, nada injetado (com_convencoes=0)" in corpo


def test_relatorio_compara_falha_e_tokens_com_e_sem_convencoes(circle):
    s = circle.store
    ev = {"hash": "abc", "linhas": 10, "bytes": 400, "em": time.time()}
    s.set(CONVENCOES, {"a": {**ev, "secoes": ["X"], "com_convencoes": True},
                       "b": {**ev, "secoes": ["X"], "com_convencoes": True},
                       "c": {**ev, "secoes": [], "com_convencoes": False},
                       "d": {**ev, "hash": None, "bytes": 0, "secoes": [], "com_convencoes": False}})   # sem arquivo: fora
    for titulo, ok, tokens in (("a", True, 1100), ("b", False, 1300), ("c", True, 1000), ("d", False, 5)):
        circle.licoes.verificar("developer:agente", ok, sujeito=titulo, motivo="" if ok else "x", licao=False)
        registrar_llm(s, tick=0, project_id=None, papel="developer", modelo="m", tokens=tokens, ok=ok, entrada=titulo)
    r = relatorio_convencoes(s)
    assert r["com"] == {"tarefas": 2, "taxa_falha": 0.5, "tokens_por_tarefa": 1200, "bytes_injetados": 400}
    assert r["controle"] == {"tarefas": 1, "taxa_falha": 0.0, "tokens_por_tarefa": 1000, "bytes_injetados": 0}
    assert r["custo_relativo"] == 1.2 and r["aceito"] is False                   # falha pior que o controle


def test_relatorio_de_convencoes_pela_linha_de_comando_so_da_janela(circle):
    """`python -m circulo.developer --dias 7` imprime o relatório só com as tarefas da janela."""
    s, agora = circle.store, time.time()
    ev = {"hash": "abc", "linhas": 10, "bytes": 400, "secoes": [], "com_convencoes": False}
    s.set(CONVENCOES, {"nova": {**ev, "em": agora}, "velha": {**ev, "em": agora - 8 * 86400}})
    for titulo in ("nova", "velha"):
        circle.licoes.verificar("developer:agente", True, sujeito=titulo, motivo="", licao=False)
    saida = io.StringIO()
    with redirect_stdout(saida):
        developer.main(["--data", str(Path(s.path).parent), "--dias", "7"])
    r = json.loads(saida.getvalue())
    assert r["controle"]["tarefas"] == 1 and r["com"]["tarefas"] == 0 and r["aceito"] is None
    assert r["passos"]["tarefas"] == 0 and r["passos"]["fracao_acima_de_80"] is None


def test_licao_112_resposta_sem_fecho_ganha_um_turno_de_correcao_com_o_diagnostico():
    """Lição #112: sem 'Não verificado / pulado' a falha só aparecia no portão de abrir PR (3 de 3 em 24 h). A resposta
    sem o fecho dispara 1 turno barato na mesma sessão, com o motivo exato; a resposta com o fecho passa direto."""
    pedidos = []

    def pedir(prompt):
        pedidos.append(prompt)
        return "Mudou app.py.\nNão verificado / pulado: nada: a suíte cobre o caminho novo"

    ok, texto, corrigida = developer.corrigir_fecho("Mudou app.py.", pedir)
    assert len(pedidos) == 1 and "Não verificado / pulado" in pedidos[0] and "não tem a seção" in pedidos[0]
    assert ok and texto == "nada: a suíte cobre o caminho novo" and corrigida.startswith("Mudou app.py.")

    pronta = "Mudou app.py.\nNão verificado / pulado: nada: coberto por tests/test_app.py"
    assert developer.corrigir_fecho(pronta, pedir) == (True, "nada: coberto por tests/test_app.py", pronta)
    assert len(pedidos) == 1


def test_licao_112_licao_reincidente_nao_impede_o_pr_o_turno_barato_poe_o_fecho(circle, repo, tmp_path):  # noqa: F811
    """Lição #112 (3 de 3 barradas em 24 h): com a lição do fecho reincidente, `_ja_desistiu` pulava a rodada de reparo e
    o PR nunca abria. O portão de abrir PR pede o fecho num turno barato, sem mudar código, e o PR abre."""
    erro_recorrente(circle)
    agent = SemFechoAgent(declara_na=2)
    dev, gh = dev_de(circle, repo, tmp_path, agent)
    dev._ja_desistiu = lambda sig: True
    r = dev.run_once()
    assert r.status == "proposto" and gh.prs, r.detalhe
    assert len(agent.tasks) == 2 and agent.tasks[1].startswith("Sua resposta final foi barrada antes de abrir o PR")


def test_reprovacao_da_revisao_dupla_que_cita_timeout_nao_vira_causa_rede(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    """Pergunta #1913: 17 barradas em 24 h com top_causa=rede, todas do item #505. Nenhuma foi erro de transporte: o
    Validador reprovou um diff sobre retry, e a causa saía do texto dele ('timeout', 'connection reset'). O portão
    declara a causa (reprovação) e ela vale em developer:abrir_pr:revisao_dupla_validador_jev e developer:falha_repetida."""
    from circulo import revisao_dupla
    achados = ["Regressão em classificar(): um erro transitório (transporte/timeout) com código 400 passa a 'definitivo'. "
               "O teste com 'API Error: connection reset' fixa esse comportamento"]
    item = erro_recorrente(circle)
    dev, gh = dev_de(circle, repo, tmp_path, FixAgent())
    real = revisao_dupla.portao

    def esgotada(store, item_id, wt):
        store.x(revisao_dupla.ESQUEMA)
        store.x("INSERT INTO revisao_dupla(item, wt, rodada, llm, jev, decisao, achados, created_at) "
                "VALUES(?,?,2,0,NULL,'devolver',?,?)", (item_id, str(Path(wt).resolve()), json.dumps(achados), time.time()))
        return real(store, item_id, wt)
    monkeypatch.setattr(revisao_dupla, "portao", esgotada)
    r = dev.run_once(item_id=item["id"], autorizado=True)
    assert not gh.prs and "sem acordo entre Validador e Jev" in r.detalhe
    dupla = f"{ABRIR_PR}:revisao_dupla_validador_jev"
    causas = {x["ponto"]: x["causa"] for x in circle.store.q(
        "SELECT ponto, causa FROM verificacoes WHERE ok=0 AND ponto IN (?, 'developer:falha_repetida')", (dupla,))}
    assert causas == {dupla: "reprovacao", "developer:falha_repetida": "reprovacao"}


class RevisorComRede:
    """O `chamar(system, prompt)` do Validador: cai por rede `quedas` vezes e depois aprova."""

    def __init__(self, quedas: int):
        self.quedas, self.chamadas = quedas, 0

    def __call__(self, system, prompt):
        self.chamadas += 1
        if self.chamadas <= self.quedas:
            raise ConnectionError("connection reset by peer")
        return '{"aprovado": true, "problemas": [], "risco": "baixo"}'


def test_revisor_que_cai_por_rede_2_vezes_e_depois_aprova_abre_o_pr(circle, repo, tmp_path, monkeypatch):  # noqa: F811
    """Pergunta #1913: o erro de transporte na revisão é refeito (3 tentativas, backoff) em vez de encerrar a revisão
    na 1ª queda; o PR abre com o diff revisado de verdade."""
    from circulo import validador
    revisor, esperas = RevisorComRede(quedas=2), []
    assert developer.revisar_com_retry(lambda: revisor("s", "p"), esperas.append).startswith('{"aprovado": true')
    assert revisor.chamadas == 3 and esperas == [developer.ESPERA_REVISAO, 2 * developer.ESPERA_REVISAO]

    revisor = RevisorComRede(quedas=2)
    monkeypatch.setattr(developer, "ESPERA_REVISAO", 0)
    monkeypatch.setattr(validador, "_chamar_llm", lambda ctx, item: revisor)
    item = erro_recorrente(circle)
    dev, gh = dev_de(circle, repo, tmp_path, FixAgent())
    r = dev.run_once(item_id=item["id"], autorizado=True)
    assert r.status == "proposto" and gh.prs, r.detalhe
    assert revisor.chamadas == 3
    assert not circle.store.q("SELECT 1 FROM verificacoes WHERE ponto LIKE ?", (f"%{developer.REVISAO_INDISPONIVEL}",))


def test_revisao_que_cai_por_rede_3_vezes_fica_indisponivel_e_nao_conta_como_barrada(circle, tmp_path, monkeypatch):
    """Pergunta #1913: esgotadas as 3 tentativas, a revisão fica registrada como 'revisao_indisponivel' (não é
    reprovação): nada em developer:falha_repetida nem na revisão dupla. Erro que não é de transporte não é refeito."""
    from test_revisao_dupla import ITEM, _wt

    from circulo import validador
    monkeypatch.setattr(developer, "ESPERA_REVISAO", 0)
    wt, base = _wt(tmp_path)
    revisor = RevisorComRede(quedas=99)
    v = validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=revisor, externo=lambda s, p: None)
    assert revisor.chamadas == developer.TENTATIVAS_REVISAO == 3 and v["aprovado"] and v["fonte"] == "indisponivel"
    r = circle.store.one("SELECT ok, causa, motivo FROM verificacoes WHERE ponto=?", (f"{ABRIR_PR}:{developer.REVISAO_INDISPONIVEL}",))
    assert r["ok"] == 1 and r["causa"] == "revisao_indisponivel" and "3 tentativas" in r["motivo"]
    assert not circle.store.q("SELECT 1 FROM verificacoes WHERE ok=0 AND ponto IN ('developer:falha_repetida', ?)",
                              (f"{ABRIR_PR}:revisao_dupla_validador_jev",))

    chamadas = []

    def quebrado(system, prompt):
        chamadas.append(1)
        raise ValueError("resposta sem JSON")
    validador.revisar_pr(circle.ctx, wt, base, dict(ITEM), chamar=quebrado, externo=lambda s, p: None)
    assert len(chamadas) == 1
