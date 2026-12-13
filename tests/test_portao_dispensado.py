"""Portão com saída declarada (academic-research-skills, issue #925): cada portão diz o que `exige`; sem a dependência,
o portão é dispensado com o motivo no log de decisões e o PR segue. Portão de segurança (lista OBRIGATORIOS) sem a
dependência barra com mensagem clara, nunca é dispensado."""
import json
from pathlib import Path

from test_reparo import ZipAgent, dev_de
from test_self_dev import erro_recorrente, repo  # noqa: F401 — fixture do repositório

from circulo import latencia
from circulo.neuronios import OBRIGATORIOS, Portao, Resultado, executar_portoes


def test_reproducao_sem_pasta_tests_e_dispensada_no_log_e_o_pr_abre(circle, repo, tmp_path):  # noqa: F811
    item = erro_recorrente(circle)
    assert not (repo / "tests").exists()                 # o fail-to-pass exige tests/: aqui não há
    dev, gh = dev_de(circle, repo, tmp_path, ZipAgent(conserta_na=1))
    assert dev.run_once().status == "proposto" and gh.prs
    log = Path(circle.store.path).parent / "decisoes" / f"{item['id']}.jsonl"
    linhas = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    dispensa = [d for d in linhas if d["categoria"] == "portao"]
    assert [d["assunto"] for d in dispensa] == ["reprodução primeiro"]
    assert dispensa[0]["escolha"] == "dispensado: arquivo 'tests' ausente"
    assert latencia.etapas_lead_time(circle.store)["parados_portao"] == 0


def test_portao_obrigatorio_sem_dependencia_barra_com_mensagem_clara(circle, tmp_path):
    assert "constituição intacta" in OBRIGATORIOS
    rodou = []
    falhas = executar_portoes(circle.ctx, "developer:abrir_pr", [
        Portao("constituição intacta", lambda: rodou.append(1) or [Resultado("constituição intacta", True)],
               exige=(("arquivo", "circulo/merge_gate.py"),))], "item x", tmp_path, None)
    assert rodou == []
    assert [(f.portao, f.ok) for f in falhas] == [("constituição intacta", False)]
    assert falhas[0].motivo == ("portão obrigatório sem a dependência (arquivo 'circulo/merge_gate.py' ausente): "
                                "não pode ser dispensado; providencie a dependência")
    d = latencia.etapas_lead_time(circle.store)
    assert d["parados_portao"] == 1
    assert "1 item parado em portão obrigatório sem a dependência" in latencia.texto_lead_time(d)


def test_portao_com_dependencia_roda_normalmente(circle, tmp_path):
    (tmp_path / "tests").mkdir()
    falhas = executar_portoes(circle.ctx, "developer:abrir_pr", [
        Portao("reprodução primeiro", lambda: [Resultado("reprodução primeiro", False, "já passam")],
               exige=(("arquivo", "tests"),))], "item x", tmp_path, 7)
    assert [(f.portao, f.motivo) for f in falhas] == [("reprodução primeiro", "já passam")]
    assert not (Path(circle.store.path).parent / "decisoes" / "7.jsonl").exists()
