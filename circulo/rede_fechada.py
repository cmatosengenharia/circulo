"""Rede externa fechada nos testes (lição #19).

Um teste que chegava à rede real (garimpo.buscar_github no teste do Vigia) esperava DNS e timeouts de 15 s e a validação
passou de 900 s. Trocar a função em cada teste depende de quem lembra; aqui a suíte inteira fica sem saída para fora
da máquina: resolver nome ou conectar em endereço que não é loopback cai na hora com `RedeExternaFechada`.
O `tests/conftest.py` chama `fechar` em todo teste (fixture autouse)."""
from __future__ import annotations

import socket

LOOPBACK = frozenset({None, "", "localhost", "127.0.0.1", "::1", b"localhost", b"127.0.0.1", b"::1"})


class RedeExternaFechada(OSError):
    """Um teste tentou sair da máquina. É OSError para cair nos mesmos `except` da rede de verdade."""

    def __init__(self, host):
        super().__init__(f"rede externa fechada nos testes (lição #19): {host!r}")


def fechar(monkeypatch) -> None:
    """Troca `socket.getaddrinfo` e `socket.socket.connect` (via `monkeypatch.setattr`, desfeito no fim do teste)."""
    resolver, conectar = socket.getaddrinfo, socket.socket.connect

    def getaddrinfo(host, *a, **k):
        if host not in LOOPBACK:
            raise RedeExternaFechada(host)
        return resolver(host, *a, **k)

    def connect(self, endereco):
        if self.family in (socket.AF_INET, socket.AF_INET6) and endereco[0] not in LOOPBACK:
            raise RedeExternaFechada(endereco[0])
        return conectar(self, endereco)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
