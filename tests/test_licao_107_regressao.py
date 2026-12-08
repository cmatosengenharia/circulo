import ast
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent / "circulo"


def _joins_com_prazo(arvore):
    for no in ast.walk(arvore):
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr == "join":
            if any(k.arg == "timeout" for k in no.keywords) or any(
                    isinstance(a, ast.Constant) and isinstance(a.value, (int, float)) for a in no.args):
                yield no.lineno


def test_licao_107_nenhuma_thread_para_com_join_de_prazo():
    """Lição #107: Vigia.parar() dava join(timeout=2); o ciclo passou do prazo no CI e a thread seguiu viva gravando
    no banco depois de 'parada'. Parar uma thread é esperar ela terminar: join() sem prazo, em todo o pacote."""
    varridos = sorted(RAIZ.rglob("*.py"))
    achados = [f"{p.relative_to(RAIZ.parent)}:{n}" for p in varridos
               for n in _joins_com_prazo(ast.parse(p.read_text(encoding="utf-8")))]
    assert RAIZ / "vigia.py" in varridos and RAIZ / "loop.py" in varridos
    assert achados == []


def test_licao_107_giro_so_volta_com_o_pulso_terminado(circle):
    """Lição #107: o pulso do giro é a mesma forma do Vigia; com um batimento mais lento que o antigo prazo de 2 s,
    _tick_com_pulso voltava e o pulso seguia vivo gravando no banco. Ele sai do laço no parar.set() e termina."""
    circle.HEARTBEAT_EVERY = 0.01
    entrou = threading.Event()

    def batimento_lento(*_):
        entrou.set()
        time.sleep(2.3)
    circle.heartbeat = batimento_lento
    circle.tick = lambda: entrou.wait(3)
    circle._tick_com_pulso()
    assert not [t for t in threading.enumerate() if t.name == "pulso" and t.is_alive()]
