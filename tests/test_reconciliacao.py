"""Reconciliação de contagem e bloco de procedência (database-lookup de scientific-agent-skills): coleta paginada que
parou cedo sai 'incompleto' e o portão de saída do consumidor recusa, em vez de passar por completa
("fail visible, not plausible")."""
import io
import json
import time

import pytest

from circulo import garimpo
from circulo.reconciliacao import aceitar, paginar


def _paginas(total, por_pagina, quebra_em=None):
    lidas = []

    def ler(n):
        lidas.append(n)
        if n == quebra_em:
            raise OSError("rate limit")
        return total, list(range((n - 1) * por_pagina, min(n * por_pagina, total)))
    return ler, lidas


def test_paginacao_que_para_na_pagina_2_de_5_sai_incompleta_e_o_portao_recusa():
    ler, lidas = _paginas(50, 10, quebra_em=3)
    r = paginar(ler, "https://api.exemplo/itens", {"per_page": 10}, limite=50)
    assert lidas == [1, 2, 3] and len(r["itens"]) == 20
    bloco = r["reconciliacao"]
    assert bloco["status"] == "incompleto" and (bloco["esperado"], bloco["recuperado"]) == (50, 20)
    assert "Retrieval Summary" in bloco["texto"] and "incompleto" in bloco["texto"]
    with pytest.raises(ValueError, match="incompleto"):
        aceitar(r)


def test_paginacao_inteira_sai_completa_com_a_procedencia():
    ler, lidas = _paginas(50, 10)
    r = paginar(ler, "https://api.exemplo/itens", {"q": "x", "per_page": 10}, limite=50)
    assert lidas == [1, 2, 3, 4, 5]
    bloco = r["reconciliacao"]
    assert bloco["status"] == "completo"
    p = bloco["procedencia"]
    assert p["endpoint"] == "https://api.exemplo/itens" and p["parametros"]["q"] == "x" and p["parametros"]["paginas"] == 5 and p["acesso"]
    assert "Provenance" in bloco["texto"] and "https://api.exemplo/itens" in bloco["texto"]
    assert aceitar(r) == list(range(50))


def test_consumidor_recusa_coleta_incompleta_ou_sem_reconciliacao(circle):
    s = circle.store
    recente = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 86400))
    bom = {"url": "https://github.com/a/bom", "estrelas": 900, "pushed_at": recente, "licenca": "MIT", "descricao": "x"}
    ler = lambda n: (5, [bom] if n == 1 else [])  # noqa: E731  a API anuncia 5 e para na página 1
    r = garimpo.garimpar(s, time.time(), buscar=lambda c: paginar(ler, "e", {}, limite=6))
    assert r["novos"] == [] and r["erros"] == len(r["consultas"])
    r = garimpo.garimpar(s, time.time() + 1, buscar=lambda c: [bom])
    assert r["novos"] == [] and r["erros"] == len(r["consultas"])


def _api(total, por_pagina):
    def urlopen(req, timeout):
        n = int(req.full_url.rsplit("&page=", 1)[1])
        itens = [{"html_url": f"https://github.com/o/r{i}", "stargazers_count": 100}
                 for i in range((n - 1) * por_pagina, min(n * por_pagina, total))]
        return io.BytesIO(json.dumps({"total_count": total, "items": itens}).encode())
    return urlopen


def test_busca_do_github_pagina_ate_o_limite_com_a_procedencia(monkeypatch):
    monkeypatch.setattr(garimpo.urllib.request, "urlopen", _api(total=500, por_pagina=6))
    r = garimpo.buscar_github("agent", por=2)
    assert len(r["itens"]) == 6 and r["reconciliacao"]["status"] == "completo"
    assert r["reconciliacao"]["procedencia"]["endpoint"] == "https://api.github.com/search/repositories"


def test_busca_do_github_que_para_cedo_sai_incompleta(monkeypatch):
    api = _api(total=500, por_pagina=2)                    # a API devolve 2 por página; o limite é 6

    def corta(req, timeout):
        if req.full_url.endswith("&page=2"):
            raise OSError("rate limit")
        return api(req, timeout)
    monkeypatch.setattr(garimpo.urllib.request, "urlopen", corta)
    r = garimpo.buscar_github("agent", por=2)
    assert len(r["itens"]) == 2 and r["reconciliacao"]["status"] == "incompleto"
