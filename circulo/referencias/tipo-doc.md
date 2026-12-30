# Pedido do tipo doc

Regras comuns: `karpathy-guidelines` (já está no prompt; não repetidas aqui).

1. Só documentação muda: código só entra no diff no caso do passo 2, com o teste dele.
2. Os `.md` na raiz de `docs/` são escritos pelo Redator técnico (`documentador.gerar`): correção ali vai na função
   que gera o arquivo, senão a próxima rodada a apaga. README.md, CHANGELOG.md e `docs/adr/` são editados à mão.
3. Cada afirmação sai do código: abra o módulo citado e confira nome, assinatura, constante e valor padrão antes de
   escrever. O que não deu para conferir não entra.
4. Comando e exemplo são executados antes de ir para o texto; a saída colada é a real.
5. Link relativo aponta para arquivo que existe; âncora, para título que existe.
6. Português direto: frase curta, uma ideia por frase, termo do código entre crases, sem adjetivo de venda.
