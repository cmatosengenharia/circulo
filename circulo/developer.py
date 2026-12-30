"""O id pytest conferido por `ast` antes de rodar (lição #26): o reparo copiava ou inventava um id, e o pytest só
avisava depois de iniciar ('ERROR: file or directory not found', saída 4).

O id é `arquivo::Classe::...::funcao[parametros]`. O sufixo `[...]` sai do último trecho, as classes podem ser
aninhadas. Classe com base (herança) pode ter testes que o `ast` não vê: o que fica abaixo dela não é recusado.

Passos (lição #59): o agente parava no máximo de passos (38 em 709 execuções). `estimar_passos` prevê por regra a
fração do limite que a tarefa usa; acima do limiar o fatiador divide antes de rodar. A fração prevista de cada tarefa
fica em PASSOS e o limiar sai do p20 das previsões das que ainda pararam no máximo (trajetórias que falham são mais
longas que as bem-sucedidas): 80% delas teriam sido divididas. Cada execução grava também os passos usados (o
`num_turns` do Claude Code), e `relatorio_passos` dá a fração das tarefas acima de 80% do limite (alvo: menos de 5%).

Convenções: o AGENTS.md da raiz entra no prompt e cada tarefa grava o hash, os títulos das seções injetadas e
`com_convencoes`, listados no corpo do PR. O efeito medido de arquivos de contexto é pequeno (~+4% com arquivo humano)
e o custo sobe mais de 20% (Gloaguen et al., arXiv 2602.11988): ~20% das tarefas, sorteadas pelo título, ficam sem o
arquivo como controle, e `relatorio_convencoes` (`python -m circulo.developer --dias 7`) compara falha e tokens por
tarefa nos dois grupos.

Seções: o contexto do prompt é uma lista de `Secao` (nome, condição, texto, prioridade) e `montar_prompt` põe só as
que a condição aceita, corta as menos prioritárias ao estourar o orçamento e registra no log as incluídas e as omitidas.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import logging
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, NamedTuple

log = logging.getLogger(__name__)

DEF = (ast.FunctionDef, ast.AsyncFunctionDef)
REPARO = "developer:reparo"
CAUSA_ALVO = "alvo_inexistente"
ALVO_INEXISTENTE = f"{REPARO}:{CAUSA_ALVO}"   # uma lição, seja qual for o teste citado (lições #31 e #35)
NAO_COLETADO = (4, 5)                       # pytest: id não achado (erro de uso) e nenhum teste coletado

LIMITE_PASSOS = 80                          # o --max-turns padrão do ClaudeCodeAgent (1.70: 40 → 80)
PASSOS_BASE, PASSOS_POR_ARQUIVO, PASSOS_POR_FUNCAO = 8, 6, 3   # ler/testar/lint/commit; ler e editar; editar e testar
LIMIAR_INICIAL, PERCENTIL, MIN_AMOSTRAS = 0.8, 0.2, 5
PASSOS = "developer_passos"                 # kv: título da tarefa -> {"fracao", "usados", "limite", "em"}
MAX_REGISTROS = 300
ALVO_ACIMA = 0.05                           # menos de 5% das tarefas acima de 80% do limite
NUM_TURNS = re.compile(r'"num_turns":\s*(\d+)')

ARQUIVO_CONVENCOES = "AGENTS.md"
CONVENCOES = "developer_convencoes"         # kv: título da tarefa -> {"hash", "secoes", "com_convencoes", "linhas", "bytes", "em"}
FRACAO_CONTROLE = 0.2                       # tarefas sem o arquivo, para comparar
CUSTO_ACEITO = 1.2                          # o grupo com convenções pode custar até 20% a mais por tarefa
TITULO_MD = re.compile(r"#{1,6}\s+(.+?)[\s#]*$")

TENTATIVAS_REVISAO, ESPERA_REVISAO = 3, 2.0     # a espera dobra a cada queda: 2 s, 4 s
REVISAO_INDISPONIVEL = "revisao_indisponivel"   # o revisor não respondeu: não é reprovação nem barra o PR


def estimar_passos(arquivos, funcoes, limite: int = LIMITE_PASSOS) -> float:
    """A fração do limite de passos que a tarefa deve usar, pelos arquivos e funções citados."""
    return (PASSOS_BASE + PASSOS_POR_ARQUIVO * len(arquivos) + PASSOS_POR_FUNCAO * len(funcoes)) / limite


def limiar_de_passos(fracoes_que_estouraram: list[float]) -> float:
    """O p20 das frações previstas das tarefas que pararam no máximo de passos; LIMIAR_INICIAL com poucas amostras."""
    if len(fracoes_que_estouraram) < MIN_AMOSTRAS:
        return LIMIAR_INICIAL
    ordem = sorted(fracoes_que_estouraram)
    return ordem[max(0, math.ceil(PERCENTIL * len(ordem)) - 1)]


def _gravar_passos(s, titulo: str, **campos) -> None:
    reg, chave = s.get(PASSOS) or {}, titulo[:120]
    if all(reg.get(chave, {}).get(k) == v for k, v in campos.items()):
        return
    reg[chave] = {**reg.get(chave, {}), **campos, "em": time.time()}
    s.set(PASSOS, dict(sorted(reg.items(), key=lambda kv: kv[1]["em"])[-MAX_REGISTROS:]))


def registrar_passos(s, titulo: str, fracao: float, limite: int) -> None:
    _gravar_passos(s, titulo, fracao=round(fracao, 4), limite=limite)


def passos_usados(out: dict) -> int | None:
    """Os passos de uma execução do agente: o `num_turns` do evento `result`, senão os passos vistos no streaming."""
    achados = NUM_TURNS.findall(str(out.get("log") or ""))
    if achados:
        return int(achados[-1])
    return len(out["passos"]) if out.get("passos") else None


def registrar_passos_usados(s, titulo: str, usados: int, limite: int) -> None:
    """O maior uso entre as execuções da tarefa, com o limite do agente em uso."""
    anterior = (s.get(PASSOS) or {}).get(titulo[:120], {})
    if anterior.get("usados") is not None and anterior.get("limite") == limite and anterior["usados"] >= usados:
        return
    _gravar_passos(s, titulo, usados=usados, limite=limite)


def relatorio_passos(s, desde: float = 0.0) -> dict:
    """A fração das tarefas com uso registrado que passaram de LIMIAR_INICIAL do limite de passos (alvo: ALVO_ACIMA)."""
    usos = [ev for ev in (s.get(PASSOS) or {}).values() if ev.get("usados") is not None and ev.get("em", 0) >= desde]
    acima = sum(ev["usados"] > LIMIAR_INICIAL * ev["limite"] for ev in usos)
    fracao = round(acima / len(usos), 4) if usos else None
    return {"tarefas": len(usos), "acima_de_80": acima, "fracao_acima_de_80": fracao, "alvo": ALVO_ACIMA,
            "dentro_do_alvo": fracao < ALVO_ACIMA if usos else None}


def parou_no_maximo(motivo: str | None) -> bool:
    from .licoes import causa_de_json
    return causa_de_json(motivo or "") == "maximo_de_passos"


def limiar_calibrado(s) -> float:
    """O limiar pelas tarefas registradas cuja execução do agente parou no máximo de passos."""
    reg = s.get(PASSOS) or {}
    if not reg:
        return LIMIAR_INICIAL
    rows = s.q("SELECT DISTINCT sujeito, motivo FROM verificacoes WHERE ponto='developer:agente' AND ok=0 "
               f"AND sujeito IN ({','.join('?' * len(reg))})", tuple(reg))
    estouradas = {r["sujeito"] for r in rows if parou_no_maximo(r["motivo"]) and "fracao" in reg[r["sujeito"]]}
    return limiar_de_passos([reg[t]["fracao"] for t in estouradas])


def ultima_parou_no_maximo(s, titulo: str) -> bool:
    """A última execução do agente nesta tarefa parou no máximo de passos: ela volta ao fatiador, não inteira."""
    r = s.one("SELECT ok, motivo FROM verificacoes WHERE ponto='developer:agente' AND sujeito=? ORDER BY id DESC LIMIT 1",
              (titulo[:120],))
    return bool(r) and not r["ok"] and parou_no_maximo(r["motivo"])


def _arvore(raiz: Path | str, arquivo: str) -> ast.Module | None:
    caminho = Path(raiz) / arquivo
    if not caminho.is_file():
        return None
    try:
        return ast.parse(caminho.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError, UnicodeDecodeError):
        return None


def alvo_pytest_existe(raiz: Path | str, node_id: str) -> bool:
    """O arquivo existe e cada trecho depois de `::` é uma classe (aninhada) ou a função final, definidos no arquivo."""
    arquivo, *nomes = node_id.split("[", 1)[0].split("::")     # os parâmetros podem ter `::`: saem antes
    if not (Path(raiz) / arquivo).is_file():
        return False
    if not nomes:
        return True
    arvore = _arvore(raiz, arquivo)
    if arvore is None:
        return True                 # o pytest relata o erro de sintaxe melhor que esta checagem
    corpo = arvore.body
    for i, nome in enumerate(nomes):
        no = next((n for n in corpo if isinstance(n, (ast.ClassDef, *DEF)) and n.name == nome), None)
        if no is None:
            return False
        if i == len(nomes) - 1 or (isinstance(no, ast.ClassDef) and no.bases):
            return True
        if not isinstance(no, ast.ClassDef):
            return False
        corpo = no.body
    return True


def alvo_coletado(raiz: Path | str, node_id: str, env: dict | None = None) -> bool:
    """O pytest coleta o id (`--collect-only`): o `ast` não vê o que o pytest descarta (classe com `__init__`, conftest).
    Só a saída 4 ou 5 recusa; sem pytest ou com erro de coleta, quem relata é a execução."""
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", node_id],
                           cwd=raiz, capture_output=True, text=True, timeout=300, env=env)
    except subprocess.TimeoutExpired:
        return True
    return p.returncode not in NAO_COLETADO


def listar_testes(raiz: Path | str, arquivo: str) -> list[str]:
    """Os `test_*` definidos no arquivo, com as classes no id (`Classe::test_x`), na ordem do arquivo."""
    arvore = _arvore(raiz, arquivo)

    def varrer(corpo, prefixo: str) -> list[str]:
        out = []
        for n in corpo:
            if isinstance(n, DEF) and n.name.startswith("test"):
                out.append(prefixo + n.name)
            elif isinstance(n, ast.ClassDef) and n.name.startswith("Test"):
                out += varrer(n.body, f"{prefixo}{n.name}::")
        return out
    return varrer(arvore.body, "") if arvore else []


def no_controle(titulo: str, fracao: float = FRACAO_CONTROLE) -> bool:
    """O sorteio determinístico do grupo de controle: o mesmo título cai sempre no mesmo grupo."""
    return int(hashlib.sha256(titulo.encode("utf-8")).hexdigest()[:8], 16) < fracao * 0x100000000


def secoes_md(texto: str) -> list[str]:
    """Os títulos `#` do markdown, fora dos blocos de código."""
    out, codigo = [], False
    for linha in texto.splitlines():
        if linha.lstrip().startswith("```"):
            codigo = not codigo
        elif not codigo and (m := TITULO_MD.match(linha)):
            out.append(m.group(1))
    return out


class Secao(NamedTuple):
    """Um bloco do prompt: entra se `condicao(contexto)` aceita; `texto` pode ser uma função do contexto, chamada só então."""
    nome: str
    condicao: Callable[[dict], bool]
    texto: str | Callable[[dict], str]
    prioridade: int                         # menor = mais importante: é a ordem no prompt e a última a ser cortada


def so_docs(contexto: dict) -> bool:
    """A tarefa cita arquivos e todos são documentação."""
    arquivos = contexto.get("arquivos") or []
    return bool(arquivos) and all(a.endswith(".md") or a.startswith("docs/") for a in arquivos)


def montar_prompt(secoes, contexto: dict, orcamento: int | None = None) -> tuple[str, list[str], list[tuple[str, str]]]:
    """O prompt só com as seções que valem para a tarefa, em ordem de prioridade: (texto, incluídas, omitidas com o
    motivo: "condição", "vazia" ou "orçamento"). Ao estourar `orcamento` (tokens ≈ caracteres/4) a seção e todas as
    menos prioritárias saem; a mais prioritária entra sempre."""
    partes, incluidas, omitidas, gasto, cortou = [], [], [], 0, False
    for s in sorted(secoes, key=lambda s: s.prioridade):
        if not s.condicao(contexto):
            omitidas.append((s.nome, "condição"))
            continue
        texto = s.texto(contexto) if callable(s.texto) else s.texto
        cortou = cortou or bool(orcamento is not None and incluidas and gasto + len(texto) // 4 > orcamento)
        if not texto:
            omitidas.append((s.nome, "vazia"))
        elif cortou:
            omitidas.append((s.nome, "orçamento"))
        else:
            partes.append(texto)
            incluidas.append(s.nome)
            gasto += len(texto) // 4
    log.info("seções do prompt (%d tokens): incluídas: %s; omitidas: %s", gasto, ", ".join(incluidas) or "nenhuma",
             ", ".join(f"{n} ({m})" for n, m in omitidas) or "nenhuma")
    return "".join(partes), incluidas, omitidas


def convencoes(raiz: Path | str, titulo: str, fracao_controle: float = FRACAO_CONTROLE) -> dict:
    """O que do AGENTS.md entra no prompt desta tarefa (`texto`) e o evento dela: hash, seções, grupo e tamanho."""
    try:
        bruto = (Path(raiz) / ARQUIVO_CONVENCOES).read_bytes()
        conteudo = bruto.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return {"hash": None, "secoes": [], "com_convencoes": False, "linhas": 0, "bytes": 0, "texto": ""}
    com = not no_controle(titulo, fracao_controle)
    return {"hash": hashlib.sha256(bruto).hexdigest()[:12], "secoes": secoes_md(conteudo) if com else [],
            "com_convencoes": com, "linhas": len(conteudo.splitlines()), "bytes": len(bruto),
            "texto": f"\nConvenções do repositório ({ARQUIVO_CONVENCOES}):\n{conteudo.strip()}\n" if com else ""}


def registrar_convencoes(s, titulo: str, conv: dict) -> None:
    reg = s.get(CONVENCOES) or {}
    ev = {k: v for k, v in conv.items() if k != "texto"}
    if {k: v for k, v in reg.get(titulo, {}).items() if k != "em"} == ev:
        return
    reg[titulo] = {**ev, "em": time.time()}
    s.set(CONVENCOES, dict(sorted(reg.items(), key=lambda kv: kv[1]["em"])[-MAX_REGISTROS:]))


def linha_pr(ev: dict | None) -> str:
    """O evento da tarefa no corpo do PR."""
    if not ev:
        return f"Convenções ({ARQUIVO_CONVENCOES}): sem registro nesta tarefa."
    if not ev.get("hash"):
        return f"Convenções ({ARQUIVO_CONVENCOES}): arquivo ausente, nada injetado (com_convencoes=0)."
    grupo = ("seções injetadas: " + (", ".join(ev["secoes"]) or "nenhuma")) if ev["com_convencoes"] else \
        "grupo de controle, nada injetado"
    return (f"Convenções ({ARQUIVO_CONVENCOES} `{ev['hash']}`, {ev['linhas']} linhas, {ev['bytes']} bytes): {grupo} "
            f"(com_convencoes={int(ev['com_convencoes'])}).")


def revisar_com_retry(chamar, esperar=time.sleep):
    """Pergunta #1913: a revisão do diff refeita só no erro de transporte (`falhas.classificar`: rede, timeout, 5xx,
    limite de taxa), até TENTATIVAS_REVISAO vezes com a espera dobrando. O resto, e a última queda, sobem para quem chamou."""
    from .falhas import classificar
    for n in range(TENTATIVAS_REVISAO):
        try:
            return chamar()
        except Exception as exc:
            if n < TENTATIVAS_REVISAO - 1 and classificar(exc).retentavel:
                esperar(ESPERA_REVISAO * 2 ** n)
                continue
            raise


FECHO_CORRECAO = """Sua resposta final foi barrada antes de abrir o PR: {motivo}. Não mude código. Responda só com a
mensagem final completa, terminando com a linha "{secao}: <o que ficou sem checar e o risco>" (ou "nada: <por quê>")."""


def corrigir_fecho(resposta: str, pedir, diff: str = "") -> tuple[bool, str, str]:
    """Lição #112: a resposta sem o fecho 'Não verificado / pulado' só caía no portão de abrir PR, e a rodada de reparo
    nem era tentada com a lição reincidente. Aqui ela ganha 1 turno barato (`pedir`, na mesma sessão) com o motivo exato;
    um turno só, como o stop_hook_active do Claude Code. Com o `diff`, a resposta que afirma uma mudança sem evidência
    nele (afirmacoes.py) é barrada do mesmo jeito. A resposta em ordem com vícios de texto de IA (texto_vicios.py) usa o
    mesmo turno com a lista de achados; a reescrita só vale se mantiver o fecho e os fatos (fatos_protegidos.py: número,
    data, citação, URL e caminho iguais aos do original; o novo só com evidência no `diff`). A correção da resposta
    barrada passa pela mesma comparação e, se mudar um fato, a barra fica: nela o fecho que faltava pode trazer fato
    novo e a afirmação sem evidência pode sair.
    Devolve (ok, texto da seção ou motivo, resposta)."""
    from . import afirmacoes, fatos_protegidos, lacunas, texto_vicios

    def checar(texto: str) -> tuple[bool, str]:
        ok, motivo = lacunas.checar(texto)
        sem = afirmacoes.sem_evidencia(texto, diff) if ok and diff else ""
        return (False, sem) if sem else (ok, motivo)
    ok, motivo = checar(resposta)
    vicios = texto_vicios.devolucao(resposta) if ok else ""
    if not ok or vicios:
        nova = pedir(FECHO_CORRECAO.format(motivo=vicios or motivo, secao=lacunas.SECAO))
        fatos = fatos_protegidos.comparar(resposta, nova, diff if lacunas.checar(resposta)[0] else f"{diff}\n{lacunas.extrair(nova) or ''}")
        if motivo.startswith(afirmacoes.SEM_EVIDENCIA):
            fatos["sumidos"] = []
        if mudou := "; ".join(f"{k}: {', '.join(v)}" for k, v in fatos.items() if v):
            if not ok:
                motivo = f"{motivo}; a correção mudou fatos da resposta ({mudou})"
        elif not ok or checar(nova)[0]:
            resposta = nova
            ok, motivo = checar(resposta)
    return ok, motivo, resposta


def barra_do_fecho(motivo: str) -> tuple[str, bool, str]:
    """O portão que barrou a resposta final (nome, False, motivo): a afirmação sem evidência ou o fecho."""
    from . import afirmacoes, lacunas
    if motivo.startswith(afirmacoes.SEM_EVIDENCIA):
        return afirmacoes.SEM_EVIDENCIA, False, motivo
    return (f"fecho '{lacunas.SECAO}'", False,
            f"{motivo}: a resposta final termina com '{lacunas.SECAO}: <o que ficou sem checar e o risco>'")


class GitHubComConvencoes:
    """O GitHub do Developer: cada PR aberto leva no corpo o evento de convenções da tarefa."""

    def __init__(self, gh, store, repo=None):
        self._gh, self._s, self._repo = gh, store, repo

    def __getattr__(self, nome):
        return getattr(self._gh, nome)

    def create_pr(self, head: str, base: str, title: str, body: str) -> int:
        from . import criterio_aceite, lacunas, texto_vicios
        from .rastro import PREFIXO_BRANCH
        ev = (self._s.get(CONVENCOES) or {}).get(title)
        m = re.match(rf"{re.escape(PREFIXO_BRANCH)}(\d+)-", head)
        criterio = criterio_aceite.linha_pr(self._s, int(m.group(1)) if m else None)
        congelado = criterio_aceite.congelado(self._s, int(m.group(1)) if m else None)
        if congelado and (congelado["ok"] == 0 or not congelado["evidencia"]):
            raise RuntimeError(f"PR não aberto: {criterio}")
        body = lacunas.completar(self._s, int(m.group(1)) if m else None, body)
        ok, texto = lacunas.checar(body)
        if not ok:
            raise RuntimeError(f"PR não aberto: {texto}")
        from . import mapa, risco
        acoes = risco.acoes_do_pr(head, body)
        linha_risco = risco.portao(self._s, title, head, acoes, int(m.group(1)) if m else None)
        if self._repo is not None and (secao := mapa.impacto(self._repo, [a.removeprefix("editar ") for a in acoes[1:]])):
            body = f"{body}\n\n{secao}"
        from . import especificacao
        if spec := especificacao.linha_pr(self._s, int(m.group(1)) if m else None):
            body = f"{body}\n\n{spec}"
        from . import pedidos_abertos, revisao_dupla
        if avisos := revisao_dupla.linha_pr(self._s, int(m.group(1)) if m else None):
            body = f"{body}\n\n{avisos}"
        pr = pedidos_abertos.abrir(self._s, self._gh, self._repo, int(m.group(1)) if m else None, head, lambda: self._gh.create_pr(
            head, base, title, f"{body}\n\n{linha_pr(ev)}\n\n{criterio}\n\n{linha_risco}"))
        lacunas.gravar(self._s, pr, int(m.group(1)) if m else None, texto)
        texto_vicios.gravar(self._s, pr, body)
        if self._s.path != ":memory:":
            from . import decisoes
            decisoes.gravar_do_pr(Path(self._s.path).parent, int(m.group(1)) if m else None, pr, title, body)
        return pr


def relatorio_convencoes(s, desde: float = 0.0) -> dict:
    """Taxa de falha e tokens por tarefa com e sem convenções (só tarefas em que o arquivo existia e já com desfecho).
    `aceito`: o grupo com convenções não falha mais que o controle nem custa mais de CUSTO_ACEITO vezes."""
    from .neuronios import ABRIR_PR
    from .reparo import tokens_do_item
    grupos: dict[str, list[tuple[bool, int, int]]] = {"com": [], "controle": []}
    for titulo, ev in (s.get(CONVENCOES) or {}).items():
        if not ev.get("hash") or ev.get("em", 0) < desde:
            continue
        r = s.one("SELECT ok FROM verificacoes WHERE ponto IN ('developer:agente', ?) AND sujeito IN (?, ?) "
                  "ORDER BY id DESC LIMIT 1", (ABRIR_PR, titulo, titulo[:120]))
        if r is not None:
            grupos["com" if ev["com_convencoes"] else "controle"].append(
                (not r["ok"], tokens_do_item(s, titulo)[0], ev["bytes"] if ev["com_convencoes"] else 0))
    out: dict = {g: {"tarefas": len(v), "taxa_falha": round(sum(f for f, _, _ in v) / len(v), 4) if v else None,
                     "tokens_por_tarefa": round(sum(t for _, t, _ in v) / len(v)) if v else None,
                     "bytes_injetados": round(sum(b for _, _, b in v) / len(v)) if v else None}
                 for g, v in grupos.items()}
    com, ctrl = out["com"], out["controle"]
    medido = com["tarefas"] and ctrl["tarefas"] and ctrl["tokens_por_tarefa"]
    out["custo_relativo"] = round(com["tokens_por_tarefa"] / ctrl["tokens_por_tarefa"], 4) if medido else None
    out["aceito"] = (com["taxa_falha"] <= ctrl["taxa_falha"] and out["custo_relativo"] <= CUSTO_ACEITO) if medido else None
    return out


def main(argv: list[str] | None = None) -> None:
    """python -m circulo.developer [--dias 7]: falha e tokens por tarefa com e sem convenções e, em `passos`, a fração
    das tarefas acima de 80% do limite de passos, em JSON."""
    ap = argparse.ArgumentParser(prog="python -m circulo.developer",
                                 description="compara falha e custo das tarefas com e sem o AGENTS.md no prompt")
    ap.add_argument("--data", default=os.environ.get("CIRCULO_DATA", "data"))
    ap.add_argument("--dias", type=float, default=7.0)
    args = ap.parse_args(argv)
    from .state import Store
    store = Store(os.path.join(args.data, "circulo.db"))
    desde = time.time() - args.dias * 86400
    print(json.dumps({**relatorio_convencoes(store, desde=desde), "passos": relatorio_passos(store, desde=desde)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
