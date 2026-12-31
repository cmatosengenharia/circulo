"""Lista de endereços do mesmo provedor (CIRCULO_LLM_BASE_URL com vírgula): a chamada troca de host no erro de
transporte (timeout, conexão recusada, 5xx), nunca no erro de negócio (4xx, cota), e lembra o host que atendeu."""
import json
import logging
import socket
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from circulo import llm as mod


@pytest.fixture
def subir():
    """Sobe hosts falsos no contrato OpenAI: 'ok' responde, 'lento' segura a resposta além do prazo do cliente e um
    número devolve esse status HTTP. Cada host devolve o endereço e a lista dos pedidos que recebeu."""
    servidores, solta = [], threading.Event()

    def _subir(modo):
        visto = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                visto.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                if modo == "lento":
                    solta.wait(10)
                    return
                out = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode() if modo == "ok" else b""
                self.send_response(200 if modo == "ok" else modo)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True).start()
        servidores.append(srv)
        return f"http://127.0.0.1:{srv.server_port}/v1", visto

    yield _subir
    solta.set()
    for srv in servidores:
        srv.shutdown()
        srv.server_close()


def _pedir(llm):
    return llm.generate(system="s", prompt="p", model="m", max_tokens=5)


def test_timeout_no_host_1_troca_para_o_host_2_e_registra_quem_atendeu(subir, monkeypatch, caplog):
    (lento, visto_lento), (bom, visto_bom) = subir("lento"), subir("ok")
    monkeypatch.setenv("CIRCULO_LLM_PROVEDOR", "compat")
    monkeypatch.setenv("CIRCULO_LLM_BASE_URL", f"{lento}, {bom}")
    llm = mod.build_llm()
    llm.timeout = 0.2
    assert llm.base_urls == [lento, bom] and llm.base_url == lento
    with caplog.at_level(logging.INFO, logger="circulo.llm"):
        assert _pedir(llm).text == "ok"
    assert len(visto_lento) == 1 and len(visto_bom) == 1
    assert f"o host {bom} atendeu" in caplog.text and f"o host {lento} falhou" in caplog.text


def test_host_que_atendeu_e_lembrado_por_alguns_minutos_e_depois_o_principal_volta(subir, monkeypatch):
    (lento, visto_lento), (bom, visto_bom) = subir("lento"), subir("ok")
    llm = mod.CompatLLM("compat", base_url=f"{lento},{bom}", timeout=0.2)
    _pedir(llm)
    _pedir(llm)
    assert len(visto_lento) == 1 and len(visto_bom) == 2            # a segunda chamada foi direto ao host lembrado
    monkeypatch.setattr(mod, "HOST_BOM_S", 0)                       # a lembrança vence: o principal é tentado de novo
    llm = mod.CompatLLM("compat", base_url=f"{lento},{bom}", timeout=0.2)
    _pedir(llm)
    _pedir(llm)
    assert len(visto_lento) == 3 and len(visto_bom) == 4


def test_conexao_recusada_e_5xx_trocam_de_host(subir, monkeypatch):
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    (fora, visto_fora), (bom, visto_bom) = subir(503), subir("ok")
    with socket.socket() as s:                                       # porta livre e fechada: conexão recusada
        s.bind(("127.0.0.1", 0))
        recusado = f"http://127.0.0.1:{s.getsockname()[1]}/v1"
    assert _pedir(mod.CompatLLM("compat", base_url=f"{recusado},{fora},{bom}", timeout=5)).text == "ok"
    assert len(visto_fora) == 1 and len(visto_bom) == 1                # com outro host na lista, o 5xx não repete no mesmo


def test_429_nao_troca_de_host(subir, monkeypatch):
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    (cota, visto_cota), (bom, visto_bom) = subir(429), subir("ok")
    with pytest.raises(urllib.error.HTTPError) as erro:
        _pedir(mod.CompatLLM("compat", base_url=f"{cota},{bom}", timeout=5))
    assert erro.value.code == 429 and visto_cota and visto_bom == []


def test_todos_os_hosts_fora_param_em_uma_volta_completa(subir):
    (a, visto_a), (b, visto_b) = subir("lento"), subir("lento")
    with pytest.raises(OSError):
        _pedir(mod.CompatLLM("compat", base_url=f"{a},{b}", timeout=0.2))
    assert len(visto_a) == 1 and len(visto_b) == 1
