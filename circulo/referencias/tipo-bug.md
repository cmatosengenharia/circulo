# Pedido do tipo bug

Regras comuns: `karpathy-guidelines` (já está no prompt; não repetidas aqui).

1. Reproduza antes de mexer: um teste em `tests/` que falha pelo mesmo motivo do relato. Se o pedido é uma lição
   (#N), o teste cita "lição #N".
2. Leia o erro inteiro (mensagem, pilha, linha) e ache a causa: o que mudou por último naquele caminho
   (`git log -p -- <arquivo>`), que valor chega errado e de onde ele vem. Sintoma não é causa.
3. Uma hipótese por vez: diga qual é, faça a menor mudança que a testa e rode o teste. Se não confirmou, desfaça
   antes de tentar a próxima.
4. Corrija na camada mais forte: primeiro tornar o erro impossível (estrutura, tipo, um só caminho), depois teste ou
   lint que o pegue. Não esconda a falha com `try/except`, valor padrão ou nova tentativa.
5. Procure o mesmo defeito nos vizinhos (quem chama a função corrigida, cópias do mesmo trecho) e cubra-os no teste.
6. Termine com o teste de reprodução verde e a suíte inteira verde. Três tentativas sem achar a causa: pare e
   descreva o que foi descartado, em vez de empilhar remendos.
