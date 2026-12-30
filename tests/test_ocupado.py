"""'Ocupado' é resultado de negócio, 'quebrou' é erro: o 2º pedido no mesmo repositório durante uma execução volta com
ok:false e motivo 'ocupado' (sem lição, e não some: fica na caixa); só a exceção real vira lição, exatamente uma."""
import shutil

from circulo import caixa, ocupado, repo_cliente
from circulo.fabricante import KV_WIP
from circulo.motivo import por_que_parou
from circulo.state import Store
from test_repo_cliente import cliente  # noqa: F401 — fixture: clone do cliente com remoto bare local


def _n(store, tabela, onde="1=1"):
    return store.one(f"SELECT COUNT(*) n FROM {tabela} WHERE {onde}")["n"]


def _pedir(dados, nome, pid, texto):
    (dados / "caixa").mkdir(parents=True, exist_ok=True)
    (dados / "caixa" / nome).write_text(f"---\nprojeto: {pid}\n---\n{texto}\n", encoding="utf-8")


def _parou(store):
    return [(x["alvo"], x["tipo"], x["razao"].split(":")[0]) for x in por_que_parou(store)["linhas"]]


def test_segundo_pedido_no_mesmo_repositorio_durante_a_execucao_volta_ocupado_sem_licao(tmp_path, cliente):  # noqa: F811
    store, dados = Store(tmp_path / "circulo.db"), tmp_path / "dados"
    pid = repo_cliente.registrar(store, cliente[0])["id"]
    _pedir(dados, "a.md", pid, "Criar a função subtrair em calc.py")
    caixa.ler(store, dados)
    [primeiro] = repo_cliente.pedidos(store, pid)
    store.set(KV_WIP, {str(primeiro["id"]): {"tentativas": 1, "sessao": "s1", "motivo": "testes vermelhos"}})   # o Fabricante já começou

    _pedir(dados, "b.md", pid, "Criar a função multiplicar em calc.py")
    assert caixa.ler(store, dados) == []
    assert len(repo_cliente.pedidos(store, pid)) == 1                  # não entrou na fila em silêncio
    assert (dados / "caixa" / "b.md").exists()                         # nem foi jogado fora: retentável, volta no próximo giro
    r = ocupado.receber(store, pid, "Criar a função dividir em calc.py", dados / "fabrica", "c.md")
    assert (r.ok, r.motivo, r.retentavel) == (False, "ocupado", True) and f"pedido {primeiro['id']}" in r.detalhe
    assert _n(store, "licoes") == 0 and _n(store, "verificacoes", "ok=0") == 0
    assert _parou(store) == [("b.md", "recusa", "ocupado")]

    store.x("UPDATE pedidos_repo SET status='entregue' WHERE id=?", (primeiro["id"],))
    caixa.ler(store, dados)
    assert len(repo_cliente.pedidos(store, pid)) == 2 and not (dados / "caixa" / "b.md").exists()
    assert _parou(store) == [] and _n(store, "licoes") == 0


def test_excecao_real_volta_quebrou_e_gera_exatamente_uma_licao(tmp_path, cliente):  # noqa: F811
    store, dados = Store(tmp_path / "circulo.db"), tmp_path / "dados"
    pid = repo_cliente.registrar(store, cliente[0])["id"]
    shutil.rmtree(cliente[1])                                          # o remoto sumiu: o clone do pedido quebra de verdade
    for nome, texto in (("a.md", "Criar a função subtrair em calc.py"), ("b.md", "Criar a função multiplicar em calc.py")):
        _pedir(dados, nome, pid, texto)
        caixa.ler(store, dados)
        assert (dados / "caixa" / "invalidos" / nome).exists()
    r = ocupado.receber(store, pid, "Criar a função dividir em calc.py", dados / "fabrica", "c.md")
    assert (r.ok, r.motivo, r.retentavel) == (False, "quebrou", False) and "CalledProcessError" in r.detalhe
    assert repo_cliente.pedidos(store, pid) == []
    assert _n(store, "licoes") == 1                                    # a mesma quebra reforça a lição, não abre outra
    assert _parou(store) == [("c.md", "parado", "quebrou"), ("b.md", "parado", "quebrou"), ("a.md", "parado", "quebrou")]
