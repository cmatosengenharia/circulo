# Origem

https://github.com/cloudflare/security-audit-skill/tree/c1c8a8c1471069fb0e188eeaff69b8e8db6564a8/skills/security-audit
(08/12/2026), licença MIT (Cloudflare, Inc.), em `LICENSE` (cópia do `LICENSE` da raiz da origem). Só o `SKILL.md`,
sem alteração.

Por que não cloudflare/skills, como dizia o item: `skills/security-audit-skill` não existe lá (API contents: 404; o
histórico desse caminho é vazio). As 25 pastas de `cloudflare/skills/skills/` em a1a43d2 são de Workers, Wrangler, web-perf
etc.; nenhuma de segurança. A skill tem repositório próprio na mesma organização, o que o catálogo agora diz
(`circulo/skills.py`).

Por que os arquivos citados não vieram: somam 2.829 linhas e o merge_gate barra PR com mais de MAX_LINES=800
(conta também `.claude/`); `validate-coverage-ledger.cjs` sozinho passa do limite. Ficam na origem (URL acima):

| arquivo | linhas |
| --- | --- |
| `RECONNAISSANCE.md` | 156 |
| `HUNTING.md` | 251 |
| `ATTACK-CLASSES.md` | 130 |
| `VALIDATION-AND-REPORTING.md` | 186 |
| `report-schema.json` | 461 |
| `validate-findings.cjs` (e `.test.cjs`) | 773 |
| `validate-coverage-ledger.cjs` (e `.test.cjs`) | 872 |

Também na origem, sem citação direta no SKILL.md: `AI-AND-LLM.md`, `CLIENT-SIDE.md`, `CLOUD-AND-DEPLOYMENT.md`,
`DATA-ISOLATION-AND-LIFECYCLE.md`, `DESKTOP-MOBILE-AND-LOCAL-IPC.md`, `MEMORY-SAFETY-AND-BINARY.md`,
`PROTOCOLS-RPC-AND-MESSAGING.md`, `RESOURCE-EXHAUSTION-AND-AVAILABILITY.md`, `SUPPLY-CHAIN-AND-RELEASE.md`,
`WEB-PROTOCOL-AND-AUTH.md`. `architecture.md`, `findings.json`, `coverage-ledger.json`, `run-metadata.json`,
`REPORT.md`, `FINDINGS-DETAIL.md` e `NEEDS-VALIDATION.md` são saídas da auditoria, não arquivos da origem.
