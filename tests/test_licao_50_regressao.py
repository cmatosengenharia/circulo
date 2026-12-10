"""Regressão da lição #50 (gate:main_vermelha): com a main vermelha, todo PR aberto falha nos mesmos checks por causa
externa. O portão pré-PR só segurava o Developer; o Redator técnico abria o PR de docs direto pelo `gh.create_pr`
(PRs #241/#242). Agora `pre_pr.antes_de_abrir` é a única porta: quem chama `create_pr` passa por ela."""
import ast
import shutil
import subprocess
from pathlib import Path

from circulo import documentador
from circulo.pre_pr import ADIAR, MAIN_VERMELHA, antes_de_abrir

RAIZ = Path(__file__).resolve().parent.parent
# self_dev.py é constituição: o create_pr dele só roda depois de reparo.portao_pr (DeveloperComReparo._adiar)
ATRAS_DO_REPARO = {"self_dev.py"}
# fabricante.py abre o PR no repositório do CLIENTE (kit 'repo'): a main vermelha do círculo não diz nada sobre ele
REPOSITORIO_DO_CLIENTE = {"fabricante.py"}


class GHComMain:
    def __init__(self, conclusao):
        self.conclusao, self.prs = conclusao, []

    def main_ci(self):
        return "abc1234def", self.conclusao

    def check_runs(self, sha):
        return [{"id": 1, "name": "Testes (Python 3.12)", "status": "completed", "conclusion": self.conclusao}]

    def create_pr(self, head, base, title, body):
        self.prs.append(head)
        return 900 + len(self.prs)


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def _repo_com_remoto(tmp_path: Path) -> Path:
    remoto, repo = tmp_path / "remoto.git", tmp_path / "repo"
    _git(tmp_path, "init", "-q", "--bare", str(remoto))
    repo.mkdir()
    shutil.copy(RAIZ / "pyproject.toml", repo / "pyproject.toml")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "remote", "add", "origin", str(remoto))
    _git(repo, "push", "-q", "origin", "main")
    return repo


def test_licao_50_redator_nao_abre_pr_de_docs_com_a_main_vermelha(circle, tmp_path):
    repo, gh = _repo_com_remoto(tmp_path), GHComMain("failure")
    r = documentador.publicar(circle.ctx, repo, {"docs/README.md": "# docs\n"}, gh)
    assert gh.prs == [] and r == {"modo": "adiado", "causa": MAIN_VERMELHA}
    assert "circulo/docs" not in _git(repo, "ls-remote", "origin")              # nada foi enviado


def test_licao_50_redator_abre_pr_de_docs_com_a_main_verde(circle, tmp_path):
    repo, gh = _repo_com_remoto(tmp_path), GHComMain("success")
    r = documentador.publicar(circle.ctx, repo, {"docs/README.md": "# docs\n"}, gh)
    assert r["modo"] == "pr" and len(gh.prs) == 1


def test_licao_50_antes_de_abrir_e_a_mesma_decisao_para_todos(circle):
    assert antes_de_abrir(circle.store, GHComMain("failure")).acao == ADIAR
    assert antes_de_abrir(circle.store, GHComMain("success")).acao != ADIAR


def _chama(arvore: ast.AST, nome: str) -> bool:
    return any(isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", None)) == nome
               for n in ast.walk(arvore))


def _create_pr_sem_porta(arvore: ast.AST) -> list[int]:
    """Linhas de `.create_pr(...)` cuja função não tem `antes_de_abrir(...)` como passo direto (fora de if/try/loop)
    numa linha anterior. O wrapper `def create_pr` só repassa ao GitHub e fica de fora."""
    linhas = []
    for f in ast.walk(arvore):
        if not isinstance(f, ast.FunctionDef) or f.name == "create_pr":
            continue
        portas = [st.lineno for st in f.body if isinstance(st, (ast.Assign, ast.Expr))
                  and isinstance(st.value, ast.Call) and getattr(st.value.func, "id", None) == "antes_de_abrir"]
        linhas += [n.lineno for n in ast.walk(f) if isinstance(n, ast.Call) and getattr(n.func, "attr", None) == "create_pr"
                   and not any(p < n.lineno for p in portas)]
    return linhas


def test_licao_50_porta_depois_do_create_pr_ou_em_ramo_condicional_nao_conta():
    depois = "def f(gh, s):\n    pr = gh.create_pr('b', 'main', 't', 'c')\n    d = antes_de_abrir(s, gh)\n    return pr\n"
    em_ramo = "def f(gh, s):\n    if False:\n        d = antes_de_abrir(s, gh)\n    return gh.create_pr('b', 'main', 't', 'c')\n"
    antes = "def f(gh, s):\n    d = antes_de_abrir(s, gh)\n    if d.acao == 'adiar':\n        return None\n    return gh.create_pr('b', 'main', 't', 'c')\n"
    assert _create_pr_sem_porta(ast.parse(depois)) == [2]
    assert _create_pr_sem_porta(ast.parse(em_ramo)) == [4]
    assert _create_pr_sem_porta(ast.parse(antes)) == []


def test_licao_50_ja_corrigido_pelo_proprio_teste_de_regressao_nao_volta_a_sem_prevencao(circle, tmp_path):
    """Lição #50 (sem_prevencao, reincidiu 3x com este arquivo na main desde o PR #366): `checagem_de` acha o teste de
    regressão da lição e `revisar` grava 'Já corrigido (...); checagem: teste tests/test_licao_50_regressao.py', mas o
    curador só aceitava 'Já corrigido' com tests/arq.py::nome e rebaixava a lição de novo. O arquivo de outra lição
    continua sem segurar."""
    from circulo.curador_licoes import exigir_checagem
    from circulo.prevencao import checagem_de
    repo = _repo_com_remoto(tmp_path)
    (repo / "tests").mkdir()
    for n in (50, 49):
        (repo / "tests" / f"test_licao_{n}_regressao.py").write_text(f'"""lição #{n}"""\ndef test_x():\n    pass\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "regressao")
    _git(repo, "push", "-q", "origin", "main")
    s, desc = circle.store, "gate:main: CI da main falhou no 93fe8ef: algo entrou quebrado"
    for lid in (50, 51):
        s.x("INSERT INTO licoes(id,assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,"
            "primeira_tick,ultima_tick,created_at,updated_at,camada) VALUES(?,?,'gate:main','trabalho',?,'',"
            "'validada',16,3,0,0,0,0,'regra')", (lid, f"gate:main_vermelha:{lid}", desc))
    checagem = checagem_de(s, dict(s.one("SELECT * FROM licoes WHERE id=50")), repo)
    assert checagem == "teste tests/test_licao_50_regressao.py"
    s.x("UPDATE licoes SET prevencao=? WHERE id=50", (f"Já corrigido (PR #366 mergeado); checagem: {checagem}; não repetir: {desc}",))
    s.x("UPDATE licoes SET prevencao=? WHERE id=51",
        (f"Já corrigido (PR #366 mergeado); checagem: teste tests/test_licao_49_regressao.py; não repetir: {desc}",))
    assert exigir_checagem(s, repo) == ["lição #51 sem prevenção: checagem 'teste tests/test_licao_49_regressao.py' não resolve"]
    assert s.one("SELECT status FROM licoes WHERE id=50")["status"] == "validada"


def test_licao_50_corrigida_pelo_pr_366_fica_validada_giro_apos_giro(circle, tmp_path):
    """Lição #50 no fluxo real: o item feito (PR #366) valida a lição pelo teste de regressão dela; nos giros seguintes
    o curador não pode rebaixá-la a sem_prevencao (antes: 'checagem ... não resolve' e elo sem_checagem a cada item
    feito, e era nessa janela que `cobrar_teste` reabria o pedido do teste)."""
    from circulo.licoes import Licoes
    repo = _repo_com_remoto(tmp_path)
    (repo / "tests").mkdir()
    (repo / "tests" / "test_licao_50_regressao.py").write_text('"""lição #50"""\ndef test_x():\n    pass\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "regressao")
    _git(repo, "push", "-q", "origin", "main")
    s = circle.store
    s.x("INSERT INTO roadmap(id,titulo,detalhe,origem,status,evidencia,ordem,created_at,updated_at) "
        "VALUES(366,'lição #50','x','erro','feito','PR #366 mergeado',1,0,0)")
    s.x("INSERT INTO licoes(id,assinatura,ponto,classe,descricao,prevencao,status,ocorrencias,reincidencias,"
        "primeira_tick,ultima_tick,created_at,updated_at,camada,item_id) VALUES(50,'gate:main_vermelha','gate:main',"
        "'estrutural','gate:main: CI da main falhou no 93fe8ef: algo entrou quebrado','x','reincidente',16,3,0,0,0,0,"
        "'regra',366)")
    L = Licoes(s, repo=repo)
    logs = [x for _ in range(3) for x in L.revisar() if "#50" in x]
    assert logs == ["lição #50 validada"]
    assert s.one("SELECT status FROM licoes WHERE id=50")["status"] == "validada"
    assert not s.one("SELECT 1 FROM elos WHERE de='licao:50' AND relacao='sem_checagem'")


def test_licao_50_todo_create_pr_passa_pelo_portao_pre_pr():
    sem_portao = []
    for arq in sorted((RAIZ / "circulo").glob("*.py")):
        if arq.name in ATRAS_DO_REPARO | REPOSITORIO_DO_CLIENTE:
            continue
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
        sem_portao += [f"{arq.name}:{linha}" for linha in _create_pr_sem_porta(arvore)]
    assert sem_portao == [], f"abrem PR sem pre_pr.antes_de_abrir antes, na mesma função: {sem_portao}"
    assert _chama(ast.parse((RAIZ / "circulo" / "reparo.py").read_text(encoding="utf-8")), "antes_de_abrir")
