"""Catálogo de vícios de texto de IA com a marca 'fraco sozinho' (técnica do github.com/blader/humanizer, reescrita
em PT-BR): regras por regex em 6 grupos, cada uma forte ou fraca. A fraca só soma quando o mesmo parágrafo tem pelo
menos 2 regras distintas. Não se lê bloco de código, comando, YAML, link nem citação direta.

`developer.corrigir_fecho` devolve ao Developer a resposta acima do LIMITE com a lista de achados (1 turno; estilo
não barra o PR). `developer.GitHubComConvencoes.create_pr` grava o score do corpo por PR em REGISTRO.

Métrica (`ler`, `python -m circulo.texto_vicios`): fração dos PRs de 7 dias com score acima do LIMITE, alvo < 10%.
"""
from __future__ import annotations

import re
import time
from typing import NamedTuple

LIMITE = 1                      # score acima disto volta ao redator: 1 regra forte, ou 2 fracas no mesmo parágrafo
PESO = {"forte": 2, "fraco": 1}
REGISTRO = "texto_vicios_pr"    # kv: pr -> {score, regras, em}
JANELA = 7 * 86400
MAX_REGISTROS = 200
_F = re.I | re.M


class Regra(NamedTuple):
    id: str
    grupo: str
    peso: str
    padrao: re.Pattern
    excecao: re.Pattern | None = None       # trecho do parágrafo que a regra não lê


REGRAS = (
    Regra("abertura_elogio", "residuo_chat", "forte", re.compile(
        r"^\W*(?:(?:[óo]tim[ao]|excelente|boa|bela) (?:pergunta|observa[çc][ãa]o|ideia|coloca[çc][ãa]o)"
        r"|(?:claro|com certeza|certamente|perfeito|entendido)[ \t]*[!,])", _F)),
    Regra("despedida_servical", "residuo_chat", "forte", re.compile(
        r"\b(?:espero (?:ter ajudado|que (?:isso |isto )?(?:ajude|tenha ajudado))|fico [àa] disposi[çc][ãa]o"
        r"|qualquer d[úu]vida,? (?:[ée] s[óo]|estou|me )|se precisar de (?:mais )?(?:algo|ajuda|alguma coisa))", _F)),
    Regra("oferta_de_continuar", "residuo_chat", "forte", re.compile(
        r"\b(?:quer|gostaria) que eu\b|\bme avise se\b"
        r"|\bposso (?:tamb[ée]m )?(?:ajudar|detalhar|explicar|gerar|criar)\b[^.?!\n]{0,80}\?", _F)),
    Regra("identidade_de_ia", "residuo_chat", "forte", re.compile(
        r"\bcomo (?:um |uma )?(?:modelo de linguagem|assistente(?: de ia| virtual)?|ia|intelig[êe]ncia artificial),", _F)),
    Regra("anuncio_de_entrega", "residuo_chat", "fraco", re.compile(
        r"\baqui est[áa]o?\b|\bseguem? (?:abaixo )?(?:o|a|os|as|um|uma) (?:resumo|lista|explica[çc][ãa]o|an[áa]lise)\b", _F)),
    Regra("nao_e_x_e_y", "encenar", "fraco", re.compile(
        r"\bn[ãa]o (?:é|s[ãa]o|se trata)\b[^.;:?!\n]{2,60}?(?:,|\s[—–-])\s*(?:é|s[ãa]o|mas|e sim|trata-se)\b", _F)),
    Regra("fechamento_de_uma_linha", "encenar", "forte", re.compile(
        r"^[ \t]*(?:simples assim|e [ée] isso(?: que importa)?|[ée] isso que (?:importa|faz a diferen[çc]a)"
        r"|e isso (?:muda|faz) (?:tudo|toda a diferen[çc]a)|sem mist[ée]rio|nada mais, nada menos)[.!]?[ \t]*$", _F)),
    Regra("pergunta_retorica", "ritmo", "fraco", re.compile(
        r"\b(?:o resultado|a resposta|o motivo|a solu[çc][ãa]o|(?:e )?o melhor(?: de tudo)?|por qu[êe])\?\s+\S", _F)),
    Regra("conclusao_anunciada", "ritmo", "fraco", re.compile(
        r"\b(?:em resumo|em suma|em conclus[ãa]o|concluindo|no fim das contas|ao fim e ao cabo),", _F)),
    Regra("papel_crucial", "inflacao", "forte", re.compile(
        r"\b(?:desempenham?|exercem?|cumprem?|t[eê]m)\s+(?:um\s+)?papel\s+"
        r"(?:crucial|fundamental|vital|essencial|central|chave|importante|decisivo)\b", _F)),
    Regra("vale_destacar", "inflacao", "fraco", re.compile(
        r"\b(?:vale(?: a pena)?|cabe|conv[ée]m|[ée] importante) "
        r"(?:destacar|ressaltar|notar|mencionar|lembrar|salientar|frisar)\b", _F)),
    Regra("vocabulario_inflado", "inflacao", "fraco", re.compile(
        r"\b(?:robust[oa]s?|abrangentes?|inovador(?:a|es|as)?|revolucion[áa]ri[oa]s?|poderos[oa]s?|de ponta"
        r"|sem precedentes|transformador(?:a|es|as)?|impec[áa]ve(?:l|is)|perfeitamente|incr[íi]ve(?:l|is))\b", _F)),
    Regra("panorama", "inflacao", "fraco", re.compile(
        r"\b(?:no cen[áa]rio atual|no mundo (?:atual|de hoje)|em constante evolu[çc][ãa]o|um testemunho d[eoa])\b", _F)),
    Regra("negrito_decorativo", "formatacao", "fraco", re.compile(r"\*\*[^*\n]{2,80}\*\*"),
          excecao=re.compile(r"^[ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?\*\*[^*\n]+\*\*:?", re.M)),     # rótulo no início da linha
    Regra("emoji_marcador", "formatacao", "fraco", re.compile(
        r"^[ \t]*(?:#+[ \t]+|(?:[-*+]|\d+\.)[ \t]+)?[\U0001F300-\U0001FAFF☀-➿]", re.M)),
    Regra("roteiro_anunciado", "leitor_errado", "fraco", re.compile(
        r"\b(?:vamos (?:explorar|entender|analisar|mergulhar|dar uma olhada)"
        r"|neste (?:texto|documento|relat[óo]rio|resumo|pr),? (?:vamos|vou|irei|veremos|apresento))\b", _F)),
    Regra("didatismo", "leitor_errado", "fraco", re.compile(
        r"\b(?:em outras palavras|de forma simples|para quem n[ãa]o sabe|como (?:voc[êe] )?(?:j[áa] )?(?:sabe|deve saber))\b", _F)),
)

_BLOCOS = re.compile(r"^[ \t]*(```|~~~).*?(?:^[ \t]*\1[ \t]*$|\Z)|\A---[ \t]*\n.*?\n---[ \t]*$", re.S | re.M)
_LINHAS = re.compile(                   # citação (>), comando ($), código indentado e linha `chave: valor` de YAML
    r"^(?:[ \t]*>|[ \t]*\$ |(?: {4}|\t)(?![ \t]*(?:[-*+]|\d+\.)[ \t])|[ \t]*(?:-[ \t]+)?[a-z_][a-z0-9_.-]*:(?:[ \t]|$)).*$", re.M)
_TRECHOS = re.compile(                  # código entre crases, link, URL e citação direta entre aspas
    r"`[^`\n]+`|!?\[[^\]\n]*\]\([^)\n]*\)|https?://\S+|\"[^\"\n]+\"|“[^”\n]+”|«[^»\n]+»|(?<!\w)'[^'\n]+'(?!\w)")


def prosa(texto: str) -> str:
    """O texto sem o que o pontuador não lê."""
    return _TRECHOS.sub(" ", _LINHAS.sub("", _BLOCOS.sub("", texto or "")))


def pontuar(texto: str) -> dict:
    """{score, achados}: um achado por regra e parágrafo; a regra fraca sozinha no parágrafo não entra."""
    achados = []
    for paragrafo in re.split(r"\n[ \t]*\n", prosa(texto)):
        vistos = [(r, m) for r in REGRAS if (m := r.padrao.search(r.excecao.sub(" ", paragrafo) if r.excecao else paragrafo))]
        achados += [{"regra": r.id, "grupo": r.grupo, "peso": r.peso, "trecho": m.group(0).strip()}
                    for r, m in vistos if r.peso == "forte" or len(vistos) >= 2]
    return {"score": sum(PESO[a["peso"]] for a in achados), "achados": achados}


def devolucao(texto: str) -> str:
    """O que volta ao redator quando o texto passa do LIMITE ("" se não passa)."""
    r = pontuar(texto)
    if r["score"] <= LIMITE:
        return ""
    return (f"vícios de texto de IA (score {r['score']}, limite {LIMITE}); reescreva sem eles, "
            "com os mesmos números, datas, citações, links e nomes de arquivo: "
            + "; ".join(f"{a['regra']} «{a['trecho']}»" for a in r["achados"]))


def gravar(store, pr: int, corpo: str) -> None:
    r = pontuar(corpo)
    reg = {**(store.get(REGISTRO) or {}),
           str(pr): {"score": r["score"], "regras": sorted({a["regra"] for a in r["achados"]}), "em": time.time()}}
    store.set(REGISTRO, dict(sorted(reg.items(), key=lambda kv: kv[1]["em"])[-MAX_REGISTROS:]))


def ler(store, agora: float | None = None) -> dict:
    """A métrica: PRs da janela e a fração com score acima do LIMITE."""
    desde = (agora or time.time()) - JANELA
    scores = [v["score"] for v in (store.get(REGISTRO) or {}).values() if v["em"] >= desde]
    acima = sum(s > LIMITE for s in scores)
    return {"prs": len(scores), "acima": acima, "fracao": round(acima / len(scores), 4) if scores else None, "limite": LIMITE}


def main(argv: list[str] | None = None) -> None:
    """python -m circulo.texto_vicios: a fração de PRs de 7 dias acima do limite, em JSON."""
    import argparse
    import json
    import os

    from .state import Store
    ap = argparse.ArgumentParser(prog="python -m circulo.texto_vicios", description=main.__doc__)
    ap.add_argument("--data", default=os.environ.get("CIRCULO_DATA", "data"))
    print(json.dumps(ler(Store(os.path.join(ap.parse_args(argv).data, "circulo.db"))), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
