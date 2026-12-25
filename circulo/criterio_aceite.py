"""Critério de aceite verificável por pedido: o Arquiteto define, o portão confere, o PR mostra ✓/✗.

O critério é a linha `Sucesso:` que o Estudo (Arquiteto) grava no detalhe. Ele congela na 1ª vez que o item entra no
Developer (o portão de pedido, `pedido_claro.registrar`): reescritas posteriores do detalhe não o mudam.

Conferência, antes do PR (portão `PORTAO`, dentro de `neuronios.avaliar_aprendidos`):
- check executável: o critério cita testes (`tests/x.py::test_y`): eles rodam no worktree; passar = ✓;
- frase: o Validador (LLM) julga contra o diff (`julgar`); o veredito vale para o diff que ele viu. ✗ no mesmo diff
  barra o PR; diff corrigido depois do ✗ segue como '?' (não reconferido), nunca como ✓.
O corpo do PR ganha `linha_pr` (em `developer.GitHubComConvencoes`): o critério e as emendas dele.

Emendas (ideia do Ralph, do oh-my-claudecode, reimplementada): o texto congelado só muda por `emendar_criterio`
(`circulo emendar`), que acrescenta ao ledger `criterios_emendas` o texto antigo, o novo, o motivo e a hora. Gatilhos do
SQLite recusam o UPDATE do texto sem a emenda e qualquer UPDATE ou DELETE no ledger. O critério emendado perde a
evidência (ela era do texto antigo). O critério sem evidência (nem teste rodado nem veredito do Validador) barra o PR
em `developer.GitHubComConvencoes.create_pr`, o único ponto depois do Validador: `conferir` roda antes dele."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .neuronios import Resultado
from .prova import criterio as linha_sucesso
from .state import Store

PORTAO = "critério de aceite"
SEM_EVIDENCIA = "sem evidência (nem teste citado nem veredito do Validador)"
_TESTE = r"(?<![\w/.-])((?:[\w.-]+/)*test_\w*\.py(?:::[\w\[\]-]+)*)"
ESQUEMA = """
CREATE TABLE IF NOT EXISTS criterios_aceite (
  item INTEGER PRIMARY KEY,
  texto TEXT NOT NULL,
  testes TEXT NOT NULL,
  ok INTEGER,
  evidencia TEXT,
  diff TEXT,
  created_at REAL NOT NULL,
  conferido_em REAL
)
"""
EMENDAS = ("""
CREATE TABLE IF NOT EXISTS criterios_emendas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item INTEGER NOT NULL,
  texto_antigo TEXT NOT NULL,
  texto_novo TEXT NOT NULL,
  motivo TEXT NOT NULL,
  em REAL NOT NULL
)
""", """
CREATE TRIGGER IF NOT EXISTS criterio_congelado BEFORE UPDATE OF texto ON criterios_aceite
WHEN NEW.texto IS NOT OLD.texto AND NOT EXISTS (
  SELECT 1 FROM criterios_emendas WHERE item=OLD.item AND texto_antigo=OLD.texto AND texto_novo=NEW.texto
  AND id=(SELECT MAX(id) FROM criterios_emendas WHERE item=OLD.item))
BEGIN SELECT RAISE(ABORT, 'critério congelado: o texto só muda por emendar_criterio'); END
""", """
CREATE TRIGGER IF NOT EXISTS emenda_nao_muda BEFORE UPDATE ON criterios_emendas
BEGIN SELECT RAISE(ABORT, 'ledger de emendas: só acrescenta'); END
""", """
CREATE TRIGGER IF NOT EXISTS emenda_nao_some BEFORE DELETE ON criterios_emendas
BEGIN SELECT RAISE(ABORT, 'ledger de emendas: só acrescenta'); END
""")


@dataclass(frozen=True)
class Criterio:
    texto: str
    testes: tuple[str, ...]          # vazio = frase, conferida pelo Validador


def extrair(detalhe: str | None) -> Criterio | None:
    """O critério da linha `Sucesso:` e os testes que ele cita (check executável). Pura."""
    texto = linha_sucesso(detalhe or "")
    if not texto:
        return None
    return Criterio(texto, tuple(dict.fromkeys(re.findall(_TESTE, texto))))


def _esquema(store: Store) -> None:
    for sql in (ESQUEMA, *EMENDAS):
        store.x(sql)


def congelar(store: Store, item: dict) -> dict | None:
    """Grava o critério do item na 1ª vez; depois disso ele não muda. Devolve o congelado (None sem `Sucesso:`)."""
    _esquema(store)
    c = extrair(item.get("detalhe"))
    if c:
        store.x("INSERT OR IGNORE INTO criterios_aceite(item, texto, testes, created_at) VALUES(?,?,?,?)",
                (item["id"], c.texto, json.dumps(c.testes), time.time()))
    return _ler(store, item["id"])


def _ler(store: Store, item_id: int) -> dict | None:
    r = store.one("SELECT * FROM criterios_aceite WHERE item=?", (item_id,))
    return {**dict(r), "testes": json.loads(r["testes"])} if r else None


def congelado(store: Store, item_id: int | None) -> dict | None:
    """O critério congelado do item; o item que chegou ao portão sem passar pelo pick congela aqui."""
    if item_id is None:
        return None
    _esquema(store)
    if (c := _ler(store, item_id)) is not None:
        return c
    item = store.one("SELECT id, detalhe FROM roadmap WHERE id=?", (item_id,))
    return congelar(store, dict(item)) if item else None


def emendar_criterio(store: Store, item_id: int, novo_texto: str, motivo: str) -> dict:
    """A única forma de mudar o critério congelado: a emenda entra no ledger (texto antigo, novo, motivo, hora) e o
    critério volta a ficar sem evidência. Devolve o critério emendado."""
    c = congelado(store, item_id)
    novo, motivo = " ".join(novo_texto.split()), " ".join(motivo.split())
    if not c:
        raise ValueError(f"item #{item_id} sem critério congelado")
    if not novo or not motivo or novo == c["texto"]:
        raise ValueError("a emenda precisa de um texto novo, diferente do atual, e de um motivo")
    with store.tx():
        store.x("INSERT INTO criterios_emendas(item, texto_antigo, texto_novo, motivo, em) VALUES(?,?,?,?,?)",
                (item_id, c["texto"], novo, motivo, time.time()))
        store.x("UPDATE criterios_aceite SET texto=?, testes=?, ok=NULL, evidencia=NULL, diff=NULL, conferido_em=NULL "
                "WHERE item=?", (novo, json.dumps(extrair(f"Sucesso: {novo}").testes), item_id))
    return _ler(store, item_id)


def emendas(store: Store, item_id: int) -> list[dict]:
    """O ledger do item, da emenda mais antiga à mais nova."""
    _esquema(store)
    return [dict(r) for r in store.q("SELECT * FROM criterios_emendas WHERE item=? ORDER BY id", (item_id,))]


def assinatura(adicionadas: dict[str, list[str]]) -> str:
    """O diff que o veredito viu (linhas adicionadas por arquivo)."""
    return hashlib.sha256(json.dumps(adicionadas, sort_keys=True).encode()).hexdigest()[:16]


def _gravar(store: Store, item_id: int, ok: bool | None, evidencia: str, diff: str | None) -> None:
    store.x("UPDATE criterios_aceite SET ok=?, evidencia=?, diff=?, conferido_em=? WHERE item=?",
            (None if ok is None else int(ok), evidencia[:500], diff, time.time(), item_id))


def julgar(store: Store, item_id: int | None, ok: bool, evidencia: str, adicionadas: dict[str, list[str]]) -> None:
    """O veredito do Validador sobre o critério de frase, preso ao diff que ele viu."""
    c = congelado(store, item_id)
    if c and not c["testes"]:
        _gravar(store, c["item"], ok, evidencia or ("atendido" if ok else "não atendido"), assinatura(adicionadas))


def conferir(store: Store, item_id: int | None, wt: Path, adicionadas: dict[str, list[str]], env: dict) -> Resultado | None:
    """O portão: None sem critério congelado. Executável roda os testes citados; frase usa o veredito do Validador."""
    c = congelado(store, item_id)
    if not c:
        return None
    if c["testes"]:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", *c["testes"]], cwd=wt, capture_output=True,
                           text=True, timeout=900, env=env)
        ok = p.returncode == 0
        fim = (p.stdout + p.stderr).strip().splitlines()
        evidencia = f"`{' '.join(c['testes'])}` " + ("passou" if ok else "falhou") + (f" ({fim[-1][:200]})" if fim else "")
        _gravar(store, c["item"], ok, evidencia, assinatura(adicionadas))
        return Resultado(PORTAO, ok, "" if ok else f"{c['texto']}: {evidencia}")
    if c["ok"] == 0 and c["diff"] == assinatura(adicionadas):
        return Resultado(PORTAO, False, f"{c['texto']}: Validador: {c['evidencia']}")
    if c["ok"] == 0:
        _gravar(store, c["item"], None, f"corrigido depois do ✗ do Validador ({c['evidencia']}); não reconferido", None)
    return Resultado(PORTAO, True)


def linha_pr(store: Store, item_id: int | None) -> str:
    """'Critério: ✓/✗/? <critério> — <evidência>' para o corpo do PR, com uma linha por emenda do ledger."""
    c = congelado(store, item_id)
    if not c:
        return "Critério: — o item não tem linha `Sucesso:`"
    marca = {1: "✓", 0: "✗"}.get(c["ok"], "?")
    linhas = [f"Critério: {marca} {c['texto']} — {c['evidencia'] or SEM_EVIDENCIA}"]
    linhas += [f"- Emenda {n} ({time.strftime('%Y-%m-%d %H:%M', time.gmtime(e['em']))} UTC): “{e['texto_antigo']}” → "
               f"“{e['texto_novo']}” — {e['motivo']}" for n, e in enumerate(emendas(store, c["item"]), 1)]
    return "\n".join(linhas)
