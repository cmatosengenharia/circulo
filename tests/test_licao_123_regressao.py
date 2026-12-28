"""Lição #123: test_validacao_com_neto_segurando_a_saida_respeita_o_prazo media a duração com `time.time()`; a máquina
dormiu 903 s no meio do teste, o relógio de parede saltou e `time.time() - t0 < 20` falhou com o código certo (o prazo
do subprocesso conta em relógio monotônico). Duração em teste se mede com `time.monotonic()`, que não conta o sono: a
reprodução (portão do PR) recusa teste novo com cronômetro de parede e este lint varre os que já existem."""
from pathlib import Path

from circulo.reproducao import cronometram_pelo_relogio_de_parede

TESTES = Path(__file__).parent

CRONOMETRO_DE_PAREDE = '''
import time
def test_respeita_o_prazo():
    t0 = time.time()
    rodar()
    assert time.time() - t0 < 20
def test_registro_recente():
    assert time.time() - reg["em"] < 60
def test_monotonico():
    t0 = time.monotonic()
    assert time.monotonic() - t0 < 20
'''


def test_licao_123_lint_pega_so_o_cronometro_de_parede():
    assert cronometram_pelo_relogio_de_parede(CRONOMETRO_DE_PAREDE) == ["test_respeita_o_prazo"]


def test_licao_123_nenhum_teste_mede_duracao_com_relogio_de_parede():
    culpados = [f"{arq.name}::{nome}" for arq in sorted(TESTES.glob("test_*.py"))
                for nome in cronometram_pelo_relogio_de_parede(arq.read_text())]
    assert not culpados, f"duração medida com time.time() (salta quando a máquina dorme): use time.monotonic(): {culpados}"
