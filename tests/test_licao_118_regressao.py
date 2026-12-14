"""Lição #118: o digest semanal (idle:resumo) quebrou com JSONDecodeError ao ler a evidência da pergunta de origem de um
PR mergeado. A causa: roadmap.gravar_medido gravava em perguntas.evidencia o texto livre do roadmap ("Vigia (medido):
licao_bloqueia"), numa coluna que todo outro escritor grava como JSON."""
import json
import time

from circulo import digest_semanal, roadmap


def _pr_do_item(s, rid, agora):
    s.x("INSERT INTO prs(number,titulo,branch,status,item_id,created_at,updated_at) VALUES(701,'PR 701','b701','mergeado',?,?,?)",
        (rid, agora - 600, agora - 600))


def test_licao_118_item_medido_grava_evidencia_json_e_o_digest_publica(circle):
    s, agora = circle.store, time.time()
    rid = roadmap.gravar_medido(s, "vigia", "licao_bloqueia", "Vigia: trava", "d", "Vigia (medido): licao_bloqueia")
    _pr_do_item(s, rid, agora)
    evid = s.one("SELECT evidencia FROM perguntas WHERE item_id=?", (rid,))["evidencia"]
    assert json.loads(evid)["evidencia"] == "Vigia (medido): licao_bloqueia"
    assert "de 1 PRs mergeados" in digest_semanal.publicar(s, lambda m, k="resposta": None, agora)


def test_licao_118_evidencia_em_texto_ja_gravada_vira_json_na_migracao(circle):
    s, agora = circle.store, time.time()
    pid = s.x("INSERT INTO perguntas(chave,persona,texto,evidencia,status,created_at,updated_at) "
              "VALUES('licao_bloqueia','vigia','Vigia: trava','Vigia (medido): licao_bloqueia','virou_item',?,?)", (agora, agora))
    rid = roadmap.gravar_item(s, roadmap.Origem(pid), "Vigia: trava", "d", "Vigia (medido): licao_bloqueia")
    _pr_do_item(s, rid, agora)
    roadmap.migrar(s.db)
    assert json.loads(s.one("SELECT evidencia FROM perguntas WHERE id=?", (pid,))["evidencia"]) == {
        "evidencia": "Vigia (medido): licao_bloqueia"}
    assert "de 1 PRs mergeados" in digest_semanal.publicar(s, lambda m, k="resposta": None, agora)
