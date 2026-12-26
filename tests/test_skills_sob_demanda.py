"""Divulgação progressiva (agentskills.io/specification): o prompt leva o índice; o corpo da skill só entra na rodada
seguinte àquela em que o Developer a pediu com `[[skill:nome]]`, até 1/3 do orçamento, e a ativação fica registrada."""

from circulo import contexto_por_etapa as cpe
from circulo.reparo import ORCAMENTO_REPARO, DeveloperComReparo

CORPO = "passo do método. " * 150


def _skill(raiz, nome, desc, corpo=""):
    p = raiz / ".claude" / "skills" / nome
    p.mkdir(parents=True)
    (p / "SKILL.md").write_text(f"---\nname: {nome}\ndescription: {desc}\n---\n# {nome}\n{corpo}", encoding="utf-8")


def _vinte(raiz):
    for i in range(20):
        _skill(raiz, f"skill-{i:02d}", f"Faz a coisa {i}. Detalhe longo que não entra.", f"corpo-{i:02d} {CORPO}")


def _developer(circle, raiz):
    """O Developer com 20 lições no banco e 20 skills instaladas, e o item que ele vai fazer."""
    (raiz / "circulo").mkdir()
    (raiz / "circulo" / "vigia.py").write_text("def a():\n    pass\n")
    _vinte(raiz)
    for i in range(20):
        circle.licoes.verificar("planejador:saida", False, motivo=f"erro {i}", assinatura=f"planejador:saida_invalida_{i:02d}")
    assert circle.store.one("SELECT COUNT(*) n FROM licoes")["n"] == 20
    iid = circle.store.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
                         "VALUES('mudar circulo/vigia.py','d','loop','pendente','',1,0,0)")
    return DeveloperComReparo(circle.ctx, raiz, None, None, lint_cmd=[], fix_cmds=[]), iid


def test_prompt_com_20_licoes_pesa_70_por_cento_menos_com_o_indice_e_o_corpo_so_aparece_depois_de_ativado(circle, repo):  # noqa: F811
    dev, iid = _developer(circle, repo)
    prompt = dev._licoes_txt(iid)
    assert "planejador:saida_invalida_" in prompt and "- skill-07: Faz a coisa 7." in prompt and "[[skill:" in prompt
    assert "corpo-" not in prompt
    completo = prompt + "".join(cpe.carregar_skill(repo, f"skill-{i:02d}") for i in range(20))
    assert len(prompt) // 4 <= 0.3 * (len(completo) // 4)
    dev._rodada = 1
    dev.ultima_saida = {"resposta": "sem pedido nenhum"}
    assert "corpo-" not in dev._licoes_txt(iid) and circle.store.get(cpe.KV_ATIVADAS) is None
    dev.ultima_saida = {"resposta": "Preciso de [[skill:skill-07]] e de [[skill:nao-existe]]."}
    seguinte = dev._licoes_txt(iid)
    assert "planejador:saida_invalida_" in seguinte and "corpo-07" in seguinte and "corpo-08" not in seguinte
    dev.ultima_saida = {"resposta": "[[skill:skill-03]] [[skill:skill-07]]"}
    dev._licoes_txt(iid)
    assert circle.store.get(cpe.KV_ATIVADAS) == {"mudar circulo/vigia.py": ["skill-03", "skill-07"]}


def test_corpos_ativados_ocupam_no_maximo_um_terco_do_orcamento_e_o_corte_vai_para_o_log(circle, tmp_path):
    _vinte(tmp_path)
    log = tmp_path / "saidas" / "skills.log"
    pedido = " ".join(f"[[skill:skill-{i:02d}]]" for i in range(20))
    texto = cpe.ativar(circle.store, tmp_path, "item B", pedido, 3_000, log)
    assert 0 < len(texto) // 4 <= 3_000 // 3 and "1/3 do orçamento" in texto
    assert "corpo-19" in log.read_text(encoding="utf-8")


def test_pedido_de_skill_do_item_anterior_nao_vale_na_primeira_rodada(circle, repo):  # noqa: F811
    dev, iid = _developer(circle, repo)
    dev.ultima_saida = {"resposta": "[[skill:skill-05]] ficou da resposta de outro item"}
    assert "corpo-" not in dev._licoes_txt(iid)
    dev._rodada = 1
    dev.ultima_saida = {"resposta": "Vou precisar de [[skill:skill-11]]."}
    seguinte = dev._licoes_txt(iid)
    assert "corpo-11" in seguinte and "corpo-05" not in seguinte
    assert len(seguinte) // 4 <= ORCAMENTO_REPARO


from test_self_dev import repo  # noqa: E402,F401,F811 — fixture do repositório
