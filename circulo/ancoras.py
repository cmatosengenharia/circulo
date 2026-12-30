"""Edição ancorada por hash (ideia do `edit` do oh-my-pi, can1357/oh-my-pi, reimplementada; o formato é nosso).

Cada linha lida ganha uma âncora `<número>:<sha1 do conteúdo, 6 hex>`. O patch cita âncoras, não números de linha:
se o arquivo mudou depois da leitura, alguma âncora diverge e nada é gravado; a resposta traz as âncoras de agora
para a nova tentativa sair sem reler o arquivo."""
import hashlib
from pathlib import Path


def ancorar(texto: str) -> list[tuple[str, str]]:
    """Cada linha (com o fim de linha) e a âncora dela; o número desempata as linhas de conteúdo igual."""
    return [(f"{n}:{hashlib.sha1(linha.encode('utf-8')).hexdigest()[:6]}", linha)
            for n, linha in enumerate(texto.splitlines(keepends=True), 1)]


def aplicar_patch_ancorado(caminho: Path | str, edicoes: list[tuple[str, str]]) -> dict:
    """Troca cada linha ancorada pelo texto novo ("" apaga), tudo ou nada: `{"ok": True, "ancoras": {}}`. Se alguma
    âncora não bate com o arquivo de agora, ele fica intacto e `ancoras` leva, por âncora velha, para onde a linha foi
    (mesmo hash em outro número) ou, se o conteúdo mudou, o que está naquele número agora."""
    caminho = Path(caminho)
    atuais = ancorar(caminho.read_bytes().decode("utf-8"))
    validas = {a for a, _ in atuais}
    corrigidas = {}
    for velha in (a for a, _ in edicoes if a not in validas):
        numero, _, hash_ = velha.partition(":")
        corrigidas[velha] = ([par for par in atuais if par[0].endswith(f":{hash_}")]
                             or [par for par in atuais if par[0].startswith(f"{numero}:")])
    if corrigidas:
        return {"ok": False, "ancoras": corrigidas}
    novo = dict(edicoes)
    caminho.write_bytes("".join(novo.get(a, linha) for a, linha in atuais).encode("utf-8"))
    return {"ok": True, "ancoras": {}}
