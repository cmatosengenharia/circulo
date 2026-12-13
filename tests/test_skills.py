"""31/10: skills prontas de repositórios públicos entram no ecossistema por PR e o Jev escolhe a da tarefa."""

from circulo import skills
from circulo.decision import Question


def _skill(repo, nome, desc):
    p = repo / ".claude" / "skills" / nome
    p.mkdir(parents=True)
    (p / "SKILL.md").write_text(f"---\nname: {nome}\ndescription: {desc}\n---\n# {nome}\n", encoding="utf-8")


def test_catalogo_vira_itens_de_instalacao_sem_repetir(circle, tmp_path):
    s = circle.store
    s.x("UPDATE roadmap SET status='feito'")
    _skill(tmp_path, "pdf", "ler e criar PDF")
    ids = skills.pedir_instalacao(s, tmp_path, maximo=3, listar=lambda repo, caminho: ["LICENSE.txt", "SKILL.md"])
    assert len(ids) == 3
    itens = [dict(r) for r in s.q("SELECT * FROM roadmap WHERE id IN (?,?,?)", ids)]
    assert all(i["origem"] == "referencia" and i["estudo"] and i["titulo"].startswith("Instalar a skill") for i in itens)
    assert itens[0]["titulo"].startswith("Instalar a skill docx") and "pdf" not in {k for k in s.get(skills.KV_PEDIDOS)}   # instalada: não pede
    assert "licença" in itens[0]["detalhe"].lower() and ".claude/skills/docx/" in itens[0]["detalhe"]
    ids2 = skills.pedir_instalacao(s, tmp_path, maximo=3, listar=lambda repo, caminho: ["LICENSE.txt", "SKILL.md"])
    assert len(ids2) == 3 and not set(ids2) & set(ids) and len(s.get(skills.KV_PEDIDOS)) == 6     # as próximas 3, sem repetir
    s.set("skills_catalogo", [{"nome": "minha", "repo": "https://github.com/x/y", "caminho": "skills/minha", "area": "frontend", "para": "x", "licenca": "MIT"}])
    assert [c["nome"] for c in skills.catalogo(s)] == ["minha"] and len(skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: ["LICENSE.txt", "SKILL.md"])) == 1


def test_jev_escolhe_a_skill_da_tarefa_pela_regra_local(circle, tmp_path):
    _skill(tmp_path, "frontend-design", "interfaces com direção visual, tipografia e layout")
    _skill(tmp_path, "pytest-skill", "pytest: fixtures, parametrização, isolamento de testes")
    _skill(tmp_path, "semgrep", "varredura de segurança com Semgrep e triagem")
    inst = skills.instaladas(tmp_path)
    assert [s["nome"] for s in inst] == ["frontend-design", "pytest-skill", "semgrep"] and inst[0]["descricao"].startswith("interfaces")
    dl = circle.ctx.dl
    e = skills.para_tarefa(dl, {"titulo": "Painel: card de links por assunto na tela Meu trabalho", "detalhe": "trabalho.html"}, tmp_path)
    assert [s["nome"] for s in e] == ["frontend-design"]
    e = skills.para_tarefa(dl, {"titulo": "Isolar o fixture circle nos testes de orçamento", "detalhe": "pytest fixtures"}, tmp_path)
    assert [s["nome"] for s in e] == ["pytest-skill"]
    assert skills.para_tarefa(dl, {"titulo": "Registrar causa do adiamento", "detalhe": ""}, tmp_path) == []      # nada casa: nenhuma
    assert skills.para_tarefa(dl, {"titulo": "x"}, tmp_path / "vazio") == []
    txt = skills.texto_para_prompt(e)
    assert "/pytest-skill" in txt and "SKILL.md" in txt and skills.texto_para_prompt([]) == ""
    q = Question("choice", "?", {"a": "nada a ver", "nenhuma": "n"})
    assert skills.regra(circle.ctx.dl.jev, "skills_para_tarefa", q, {"tarefa": "zzz"}).value == "nenhuma"


def test_item_de_instalar_skill_lista_os_arquivos_do_upstream_e_rejeita_citacao_fora_dela(circle, tmp_path):
    """Lição #109, item 404 (sharp-edges): o texto pedia 'SKILL.md e os scripts que ele cita' e o diff trazia só
    SKILL.md e LICENSE.txt; 48 falhas locais. O item diz os arquivos exatos do diretório no upstream."""
    s = circle.store
    s.x("UPDATE roadmap SET status='feito'")
    s.set("skills_catalogo", [{"nome": "sharp-edges", "repo": "https://github.com/trailofbits/skills",
                               "caminho": "skills/sharp-edges", "area": "seguranca", "para": "x", "licenca": "MIT"}])
    (iid,) = skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: ["LICENSE.txt", "SKILL.md"])
    detalhe = s.one("SELECT detalhe FROM roadmap WHERE id=?", (iid,))["detalhe"]
    assert "`LICENSE.txt`, `SKILL.md`" in detalhe
    assert "scripts" not in detalhe and "referências" not in detalhe
    s.set(skills.KV_PEDIDOS, {})
    s.set("skills_catalogo", [{"nome": "y", "repo": "https://github.com/x/y", "caminho": "skills/y", "area": "seguranca",
                               "para": "roda os scripts/check.py da pasta", "licenca": "MIT"}])
    assert skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: ["SKILL.md"]) == []        # cita o que não existe
    assert skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: ["SKILL.md", "scripts/"]) != []
    s.set(skills.KV_PEDIDOS, {})
    assert skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: []) == []                   # sem a lista, não cria


def test_licao_109_item_aberto_com_o_texto_antigo_ganha_a_lista_exata_do_upstream(circle, tmp_path):
    """Lição #109: o item 404 (sharp-edges) já estava na fila com 'SKILL.md e os scripts que ele cita'; só itens novos
    não bastam. O item aberto com o texto antigo é reescrito com os arquivos do upstream."""
    s = circle.store
    s.x("UPDATE roadmap SET status='feito'")
    s.set("skills_catalogo", [{"nome": "sharp-edges", "repo": "https://github.com/trailofbits/skills",
                               "caminho": "skills/sharp-edges", "area": "seguranca", "para": "x", "licenca": "MIT"}])
    iid = s.x("INSERT INTO roadmap(titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
              ("Instalar a skill sharp-edges", "Copiar a pasta (SKILL.md e os scripts que ele cita), sem alterar.",
               "referencia", "bloqueado", "skill do catálogo", 1, 0, 0))
    s.set(skills.KV_PEDIDOS, {"sharp-edges": {"item": iid, "em": 0}})
    assert skills.pedir_instalacao(s, tmp_path, listar=lambda repo, caminho: ["LICENSE.txt", "SKILL.md"]) == []
    detalhe = s.one("SELECT detalhe FROM roadmap WHERE id=?", (iid,))["detalhe"]
    assert "scripts" not in detalhe and "`LICENSE.txt`, `SKILL.md`" in detalhe


def test_arquivos_upstream_le_o_diretorio_pela_api_do_github(monkeypatch):
    import io
    import json

    pedidos = []

    def abrir(req, timeout):
        pedidos.append(req.full_url)
        return io.BytesIO(json.dumps([{"name": "SKILL.md", "type": "file"}, {"name": "references", "type": "dir"}]).encode())

    monkeypatch.setattr(skills.urllib.request, "urlopen", abrir)
    assert skills.arquivos_upstream("https://github.com/trailofbits/skills", "skills/sharp-edges") == ["SKILL.md", "references/"]
    assert pedidos == ["https://api.github.com/repos/trailofbits/skills/contents/skills/sharp-edges"]
