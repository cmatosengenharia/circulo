"""Escrita só após validação, com backup fora da árvore (caveman-compress, JuliusBrussee/caveman): a reescrita
automática de CLAUDE.md e das memórias só sobrescreve o arquivo se passar no validador determinístico."""
from types import SimpleNamespace

from circulo.escrita_validada import gravar_validado
from circulo.licoes import Licoes
from circulo.state import Store

ORIGINAL = """# Memória

## Fontes
Na verdade, o estudo veio de https://github.com/JuliusBrussee/caveman e é muito importante lembrar disso.
Rode `circulo tecnicas` para ver a taxa.
"""
SEM_URL = """# Memória

## Fontes
Estudo veio do caveman.
Rode `circulo tecnicas` para ver taxa.
"""
VALIDA = """# Memória

## Fontes
Estudo veio de https://github.com/JuliusBrussee/caveman.
Rode `circulo tecnicas` para ver taxa.
"""


def _ctx(tmp_path):
    s = Store(":memory:")
    return SimpleNamespace(store=s, licoes=Licoes(s), data_dir=tmp_path / "dados")


def test_saida_que_perde_url_nao_sobrescreve_guarda_backup_e_vira_licao(tmp_path):
    arvore = tmp_path / "repo"
    arvore.mkdir()
    alvo = arvore / "CLAUDE.md"
    alvo.write_text(ORIGINAL, encoding="utf-8")
    ctx = _ctx(tmp_path)
    tentativas = []

    def corrigir(texto, erros):
        tentativas.append(erros)
        return SEM_URL                                   # o corretor insiste no erro: esgota as 2 correções

    assert gravar_validado(ctx, alvo, SEM_URL, corrigir) is False
    assert alvo.read_text(encoding="utf-8") == ORIGINAL
    assert len(tentativas) == 2
    backups = list((ctx.data_dir / "backups").rglob("CLAUDE.md*"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == ORIGINAL
    assert arvore not in backups[0].parents
    r = ctx.store.one("SELECT ok, motivo FROM verificacoes WHERE ponto='memoria:reescrita'")
    assert r and not r["ok"] and "https://github.com/JuliusBrussee/caveman" in r["motivo"]
    assert ctx.store.one("SELECT 1 FROM licoes")


def test_saida_valida_sobrescreve(tmp_path):
    alvo = tmp_path / "MEMORY.md"
    alvo.write_text(ORIGINAL, encoding="utf-8")
    ctx = _ctx(tmp_path)
    assert gravar_validado(ctx, alvo, VALIDA) is True
    assert alvo.read_text(encoding="utf-8") == VALIDA
    assert not ctx.store.one("SELECT 1 FROM licoes")


def test_correcao_pontual_que_conserta_e_gravada(tmp_path):
    alvo = tmp_path / "MEMORY.md"
    alvo.write_text(ORIGINAL, encoding="utf-8")
    assert gravar_validado(_ctx(tmp_path), alvo, SEM_URL, lambda texto, erros: VALIDA) is True
    assert alvo.read_text(encoding="utf-8") == VALIDA


def test_cabecalho_mudado_ou_texto_maior_reprova(tmp_path):
    alvo = tmp_path / "MEMORY.md"
    alvo.write_text(ORIGINAL, encoding="utf-8")
    ctx = _ctx(tmp_path)
    assert gravar_validado(ctx, alvo, VALIDA.replace("## Fontes", "## Origem")) is False
    assert gravar_validado(ctx, alvo, ORIGINAL + "mais\n") is False
    assert alvo.read_text(encoding="utf-8") == ORIGINAL
