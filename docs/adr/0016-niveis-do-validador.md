# ADR 0016 — Níveis das regras do Validador: piso, reflexo, acabamento

- **Status**: aceito · **Data**: 2026-12-09
- **Fonte**: [Nutlope/hallmark](https://github.com/Nutlope/hallmark) (`skills/hallmark/references/gates.md`: Floor/Reflex/Finish;
  `scripts/refcheck.mjs` quebra o CI se a tabela de níveis divergir do código).

## Decisão
Cada regra que `validador.revisar_pr` aplica tem um nível em `validador.NIVEIS`:

- **piso**: sempre barra o PR. Uma regra que não esteja na tabela é tratada como piso.
- **reflexo**: barra, a não ser que o corpo do PR tenha uma linha `dispensa: <regra> — <motivo>` (o motivo é obrigatório).
- **acabamento**: nunca barra; aparece só no relatório (`acabamento` no veredito).

O corpo é lido de `item["corpo"]`.

## Níveis

| regra | nível | o que confere |
| --- | --- | --- |
| `segredos` | piso | segredo em claro nas linhas adicionadas |
| `telas` | piso | tela do painel com id quebrado ou erro de JS |
| `criterio` | piso | critério de aceite congelado não cumprido |
| `revisao` | reflexo | achado da revisão LLM que um teste reproduz (`prova_achado`) |
| `externo` | reflexo | revisor externo de outro fornecedor |
| `duplicadas` | reflexo | função nova quase igual a uma existente |
| `evidencia` | reflexo | rigor full sem teste novo |
| `discurso` | reflexo | oferta que vende "IA/plataforma" antes do resultado |
| `mutacao` | acabamento | mutantes que os testes do PR não pegam |
| `prova` | acabamento | achado do revisor sem prova: sem teste, além do limite de 3 ou com teste instável em 2 rodadas |

`tests/test_validador.py::test_tabela_de_niveis_bate_com_a_documentacao` quebra se esta tabela e `NIVEIS` divergirem.
