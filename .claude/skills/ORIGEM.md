# Skills vendorizadas (1.75)

Copiadas sem alteração de conteúdo, com a licença conferida (MIT, salvo onde a tabela diz). O Claude Code do Developer carrega as que
estão aqui; o Jev escolhe por tarefa (`circulo/skills.py`). O que cada uma virou em código medido: `docs/adr/0010`–`0013`.

| pasta | origem | commit | licença |
| --- | --- | --- | --- |
| test-driven-development, writing-plans, verification-before-completion, systematic-debugging, requesting-code-review | https://github.com/obra/superpowers (skills/) | 2ce8aa1 | MIT (Jesse Vincent) |
| karpathy-guidelines | https://github.com/forrestchang/andrej-karpathy-skills | 2c60614 | MIT |
| i-have-adhd | https://github.com/ayghri/i-have-adhd | 1ecea19 | MIT (Ayoub Ghriss) |
| expo-router (SKILL.md e references/route-structure.md; as demais referências do índice ficam na origem) | https://github.com/expo/skills (plugins/expo/skills/) | 7305212 | MIT (650 Industries) |
| expo-data-fetching (parte 1: references/ e LICENSE; o SKILL.md vem na parte 2, portão de tamanho) | https://github.com/expo/skills (plugins/expo/skills/) | 7305212 | MIT (650 Industries) |
| cloud-solution-architect (SKILL.md e LICENSE; as references/ citadas, ~113 KB, ficam na origem: portão de tamanho) | https://github.com/microsoft/skills (.github/skills/) | 47eb388 | MIT (Microsoft) |
| next-best-practices (só SKILL.md: a origem não tem licença; os 18 .md citados ficam lá; descontinuada depois, hoje nos docs embutidos do Next.js 16.3+) | https://github.com/vercel-labs/next-skills (skills/next-best-practices) | dc1de9c | sem licença (Vercel Labs) |
| remotion-best-practices (só SKILL.md: a origem não tem licença — sem LICENSE, package.json privado; os REFERENCE.md citados ficam lá) | https://github.com/remotion-dev/skills (skills/remotion-best-practices) | 95b307d | sem licença (Remotion) |
| remotion-captions (só SKILL.md: a origem não tem licença — sem LICENSE, package.json privado; os .md citados, agents/ e assets/ ficam lá) | https://github.com/remotion-dev/skills (skills/remotion-captions) | 95b307d | sem licença (Remotion) |
| slack-gif-creator (parte 1 de 3: `core/validators.py` e LICENSE.txt; parte 2: `core/easing.py` e `core/frame_composer.py`; parte 3: `core/gif_builder.py`, `SKILL.md` e `requirements.txt`, por último para não importar módulo ausente; portão de tamanho) | https://github.com/anthropics/skills (skills/slack-gif-creator) | c82f95b | Apache-2.0 (Anthropic) |
| mcp-builder (parte 1 de 4: `reference/mcp_best_practices.md` e LICENSE.txt; parte 2: `reference/evaluation.md`; parte 3: `reference/python_mcp_server.md`; parte 4: `SKILL.md`, por último; `reference/node_mcp_server.md` (971 linhas) e `reference/node_mcp_server_v2.md` (35 KB) ficam na origem: cada um sozinho passa do portão de tamanho) | https://github.com/anthropics/skills (skills/mcp-builder) | c82f95b | Apache-2.0 (Anthropic) |
| skill-creator (parte 1: LICENSE.txt, `scripts/__init__.py`, `scripts/utils.py` e `scripts/quick_validate.py`; pendentes na origem: `scripts/package_skill.py`, `scripts/run_eval.py`, `scripts/improve_description.py`, `scripts/generate_report.py`, `scripts/run_loop.py`, `scripts/aggregate_benchmark.py`, `agents/grader.md`, `agents/comparator.md`, `agents/analyzer.md`, `references/schemas.md`, `assets/eval_review.html`, `eval-viewer/generate_review.py`, `eval-viewer/viewer.html` e, por último, `SKILL.md` (33 KB); portão de tamanho) | https://github.com/anthropics/skills (skills/skill-creator) | c82f95b | Apache-2.0 (Anthropic) |

next-best-practices: citados no SKILL.md e na origem (origem sem licença): `async-patterns.md`, `bundling.md`, `data-patterns.md`, `debug-tricks.md`, `directives.md`, `error-handling.md`, `file-conventions.md`, `font.md`, `functions.md`, `hydration-error.md`, `image.md`, `metadata.md`, `parallel-routes.md`, `route-handlers.md`, `rsc-boundaries.md`, `runtime-selection.md`, `scripts.md`, `self-hosting.md`, `suspense-boundaries.md`.

remotion-best-practices: citados no SKILL.md e na origem (origem sem licença): `remotion-captions/REFERENCE.md`, `remotion-create/REFERENCE.md`, `remotion-docs/REFERENCE.md`, `remotion-elements/REFERENCE.md`, `remotion-interactivity/REFERENCE.md`, `remotion-license/REFERENCE.md`, `remotion-maps/REFERENCE.md`, `remotion-markup/REFERENCE.md`, `remotion-multimedia/REFERENCE.md`, `remotion-render/REFERENCE.md`, `remotion-saas/REFERENCE.md`, `remotion-studio/REFERENCE.md`, `remotion-upgrade/REFERENCE.md`.

remotion-captions: citados no SKILL.md e na origem (origem sem licença): `display-captions.md`, `import-srt-captions.md`, `transcribe-captions.md`.

Não vendorizado: nyldn/claude-octopus (MIT) — 63 skills e 12 fornecedores; só a ideia do revisor cruzado de outro
fornecedor foi trazida (`validador.revisor_externo`, ativa apenas se `codex` ou `gemini` existir no PATH).
Cabeçalho ajustado ao guard estrutural (`skills.estrutura`, tests/test_skills_meta.py), corpo intacto: `name:` igual à pasta em
postgres-best-practices (era `supabase-postgres-best-practices`) e security-audit-skill (era `security-audit`); campos fora
da lista fechada movidos para `metadata:` — `version` (remotion-*), `languages`/`category` (pytest-skill),
`acknowledgments` (frontend-design-review).
Referências de arquivos irmãos (`superpowers:...`) dentro dos SKILL.md apontam para o repositório de origem.
