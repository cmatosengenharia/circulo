# Evolução

Tudo o que entrou na main: as versões (CHANGELOG) e as entregas que **o próprio loop** fez por PR, com a linhagem
pergunta → item → PR quando ela existe. O tipo de cada entrega foi classificado pelo Jev.

## Versões

| Versão | Data | Destaque | Itens |
|---|---|---|---|
| 1.76.5 | 2026-11-02 | 371 s | 1 |
| 1.76.4 | 2026-11-02 | - Fabricante: pedido que depende do que o repositório ainda não tem (tela, endpoint, worker) pode ser respondido com | 2 |
| 1.76.3 | 2026-11-02 | - Loop: `fabricar` (pedido de repositório cliente — a esteira) vem antes do trabalho interno (estudar/corrigir item do | 1 |
| 1.76.2 | 2026-11-02 | - Painel: o card de uma missão de repositório cliente (kit `repo`, a esteira) media ciclos de missão e por isso ficava | 1 |
| 1.76.1 | 2026-11-02 | - Fábrica: o clone registrado do cliente acompanha o remoto antes de cada trabalho (`repo_cliente.atualizar`: fetch + | 1 |
| 1.76.0 | 2026-11-01 | Vender resultado, não ferramenta: o Norte mede o lado do cliente; taxa de promessa cumprida; classe Jev de cada item. | 7 |
| 1.75.0 | 2026-11-01 | Skills externas absorvidas como portões medidos; Fabricante entrega repositórios cliente (Esteira de Vídeo é o primeiro). | 8 |
| 1.74.0 | 2026-11-01 | Absorção de repositórios: ADR por fonte, técnicas com prova, prioridade para o MVP da esteira e para vender, escudo das skills e varredura diária do ranking. | 6 |
| 1.73.1 | 2026-11-01 | - CI da 1.73.0 vermelho por lint (F401, `time` sem uso em tests/test_skills.py): corrigido. Lição: rodar o ruff local com `--no-cache`. | 1 |
| 1.73.0 | 2026-10-31 | Skills reutilizadas: catálogo de 38 skills prontas, instalação por PR, o Jev escolhe a skill de cada tarefa. | 5 |
| 1.72.1 | 2026-10-31 | Garimpo: a camada que varre o GitHub pelo que o loop precisa agora. | 4 |
| 1.72.0 | 2026-10-31 | Autonomia: nada espera humano; repositórios de referência viram código no loop. | 4 |
| 1.71.0 | 2026-10-31 | O loop estava faminto, não lento: fila nunca vazia, Jev só veta produto, higiene da fila, lição esgotada. | 5 |
| 1.70.0 | 2026-10-30 | Regra: o loop nunca para de evoluir. Agentes de validação entre o Developer e o PR. Sem limite de tokens. | 6 |
| 1.69.2 | 2026-10-28 | Cobrança do prazo de 48 h do Norte: a cadeia girava em falso — o conselho para de insistir. | 4 |
| 1.69.1 | 2026-10-26 | - `CIRCULO_EXEMPLO=1` no arquivo de configuração: o SRE semeia o exemplo da tela Meu trabalho uma vez, na primeira | 2 |
| 1.69.0 | 2026-10-26 | Meu trabalho: a tela que junta o dia a dia do engenheiro, com dados de exemplo para o esqueleto nascer pronto. | 5 |
| 1.68.2 | 2026-10-26 | Caixa de entrada por arquivo — e a lição do banco corrompido. | 2 |
| 1.68.1 | 2026-10-25 | Prazo de 2 dias do Norte | 1 |
| 1.68.0 | 2026-10-25 | O Norte: o loop passa a evoluir em direção ao produto, medido, e não só a si mesmo. | 6 |
| 1.67.0 | 2026-10-24 | Giro preso 6 h e meia sem sinal de vida: prazo em tudo e um cão de guarda. | 5 |
| 1.66.0 | 2026-10-23 | Sentinela da entrega: o loop avisa quando para de entregar, mesmo sem erro nenhum. | 3 |
| 1.65.1 | 2026-10-23 | Fila parada 17 h atrás de um item que não podia mais andar. | 3 |
| 1.65.0 | 2026-10-22 | 15 h sem evolução: os testes usavam o Graft real no Mac. | 3 |
| 1.64.1 | 2026-10-22 | Graft instalado e invisível | 2 |
| 1.64.0 | 2026-10-21 | Evidência do Graft em tela (aba Autoevolução → "Graft · memória semântica"). | 4 |
| 1.63.0 | 2026-10-21 | Developer preso pedindo aprovação: 272 chamadas em 4 h (15:33–19:20) sem mudar nada. | 2 |
| 1.62.2 | 2026-10-21 | A main estava vermelha no CI desde a 1.61: a coleta do pytest quebrava. | 3 |
| 1.62.1 | 2026-10-21 | LLM pela assinatura | 2 |
| 1.62.0 | 2026-10-21 | Noite de 20→21/10: 31 PRs em círculo com o CI recusado. Dois freios. | 3 |
| 1.61.0 | 2026-10-21 | Auditoria de todo o código: 20 defeitos reais corrigidos (três revisões independentes, cada achado confirmado no código). | 15 |
| 1.60.0 | 2026-10-21 | Graft: memória semântica local do time ao lado do índice de texto. | 8 |
| 1.59.0 | 2026-10-21 | O loop roda na assinatura do Claude (Max), sem a API, e cuida sozinho da sessão. | 5 |
| 1.58.0 | 2026-10-21 | Falhas que não são do código deixam de reprovar código: CI bloqueado por cobrança e worktree órfão. | 4 |
| 1.57.0 | 2026-10-21 | Escala do aprendizado: decisor local destilado, itens por módulo e memória entre repositórios. | 4 |
| 1.56.0 | 2026-10-21 | Produtização: o motor cuidando de qualquer repositório, container, e a Equipe como porta de entrada. | 6 |
| 1.55.0 | 2026-10-21 | Plano de controle em processo próprio. | 0 |
| 1.54.0 | 2026-10-21 | Rollback de dados junto com o de código, e a constituição protegida fora do sistema. | 2 |
| 1.53.0 | 2026-10-21 | Higiene: as telas e a memória sem ruído. | 4 |
| 1.52.0 | 2026-10-21 | Desenvolvedor com sessão contínua e contexto do código. | 3 |

## Entregas do loop (200 PRs mergeados)

Por tipo: **funcionalidade** 92 · **documentacao** 37 · **correcao** 28 · **observabilidade** 20 · **seguranca** 18 · **velocidade** 5.

| PR | Data | Tipo | Visível | Entrega | Veio de |
|---|---|---|---|---|---|
| #429 | 10/12/2026 | correcao (72%) | sim | Exigir Origem em roadmap.adicionar: item sem pergunta_origem levanta ValueError | pergunta do arquiteto: “A lição #15 (rastro:cadeia, item planejado sem a pergunta do conselho que o orig” |
| #428 | 10/12/2026 | correcao (75%) | sim | Portar o ciclo de chamada de ferramenta com liga/desliga por servidor de NextChat: o loop executa… | item #450 (referencia) |
| #427 | 10/12/2026 | funcionalidade (95%) | sim | Portar mescla de estado por data de atualização de NextChat: a memória do loop (lições e configurações) é expo | item #449 (referencia) |
| #426 | 09/12/2026 | funcionalidade (87%) | sim | Portar compressão incremental de histórico por limiar de NextChat: o Developer resume só as mensagens novas qu | item #448 (referencia) |
| #425 | 09/12/2026 | velocidade (45%) | sim | Portar o carregamento mínimo de contexto por etapa de hallmark: o Developer lê só os arquivos de… | item #443 (referencia) |
| #424 | 09/12/2026 | funcionalidade (54%) | sim | Portar o 'piso' de regras que nunca podem falhar de hallmark (Floor/Reflex/Finish): o Validador… | item #442 (referencia) |
| #423 | 09/12/2026 | seguranca (39%) | sim | Portar o log de rotação anti-repetição de hallmark: o Fabricante não entrega duas vezes a mesma… | item #441 (referencia) |
| #422 | 09/12/2026 | funcionalidade (60%) | sim | Portar etiquetas de confiança EXTRAÍDO/INFERIDO/AMBÍGUO de graphify: toda relação do mapa carrega a… | item #436 (referencia) |
| #421 | 09/12/2026 | funcionalidade (83%) | sim | Portar mapa de repositório por AST com subgrafo sob demanda de graphify: o Developer lê o vizinho… | item #435 (referencia) |
| #420 | 09/12/2026 | funcionalidade (80%) | sim | Portar a escada de decisão 'não escreva o que já existe' de ponytail: o Developer mapeia o que… | item #416 (referencia) |
| #419 | 09/12/2026 | funcionalidade (82%) | sim | Instalar a skill skill-creator (meta) em .claude/skills a partir de anthropics/skills | item #413 (referencia) |
| #418 | 09/12/2026 | funcionalidade (89%) | — | Instalar a skill mcp-builder (MCP) em .claude/skills a partir de anthropics/skills | item #412 (referencia) |
| #417 | 09/12/2026 | funcionalidade (75%) | — | Instalar a skill slack-gif-creator (vídeo) em .claude/skills a partir de anthropics/skills | item #411 (referencia) |
| #416 | 09/12/2026 | funcionalidade (78%) | — | Instalar a skill remotion-render (vídeo) em .claude/skills a partir de remotion-dev/skills | item #410 (referencia) |
| #415 | 09/12/2026 | funcionalidade (84%) | — | Instalar a skill remotion-captions (vídeo) em .claude/skills a partir de remotion-dev/skills | item #409 (referencia) |
| #414 | 09/12/2026 | funcionalidade (77%) | sim | Instalar a skill remotion-create (vídeo) em .claude/skills a partir de remotion-dev/skills | item #408 (referencia) |
| #413 | 09/12/2026 | funcionalidade (80%) | — | Instalar a skill remotion-best-practices (vídeo) em .claude/skills a partir de remotion-dev/skills | item #407 (referencia) |
| #412 | 09/12/2026 | funcionalidade (42%) | — | Instalar a skill security-audit-skill (segurança) em .claude/skills a partir de cloudflare/skills | item #406 (referencia) |
| #411 | 08/12/2026 | correcao (28%) | sim | Lição #109: developer:abrir_pr: - revisão dupla (Validador + Jev): 2 rodadas sem acordo entre… | item #446 (erro) |
| #410 | 08/12/2026 | seguranca (40%) | — | Instalar a skill supply-chain-risk-auditor (segurança) em .claude/skills a partir de… | item #403 (referencia) |
| #409 | 08/12/2026 | seguranca (68%) | — | Instalar a skill semgrep (segurança) em .claude/skills a partir de trailofbits/skills | item #402 (referencia) |
| #408 | 08/12/2026 | seguranca (60%) | — | Instalar a skill differential-review (segurança) em .claude/skills a partir de trailofbits/skills | item #400 (referencia) |
| #407 | 08/12/2026 | seguranca (52%) | — | Instalar a skill next-best-practices (arquitetura) em .claude/skills a partir de vercel-labs/skills | item #398 (referencia) |
| #406 | 08/12/2026 | seguranca (33%) | — | Lição #107: gate:ci: checks falhando: Testes (Python 3.12) | item #445 (erro) |
| #405 | 08/12/2026 | funcionalidade (0%) | — | Lição #106: developer:abrir_pr: (reparo não repetido: a mesma falha já resistiu a uma rodada; lição… | item #444 (erro) |
| #404 | 08/12/2026 | funcionalidade (0%) | — | Instalar a skill cloud-solution-architect (arquitetura) em .claude/skills a partir de… | item #397 (referencia) |
| #403 | 08/12/2026 | funcionalidade (0%) | — | Portar memória com limite físico e Curator de hermes-agent: lições com teto de tamanho e estados… | item #433 (referencia) |
| #402 | 08/12/2026 | funcionalidade (0%) | — | Portar skills por 'patch' e gatilhos de criação de hermes-agent: lições do loop mudam só o trecho… | item #432 (referencia) |
| #401 | 08/12/2026 | funcionalidade (0%) | — | Lição #105: corpo:atualizar… | item #440 (erro) |
| #400 | 08/12/2026 | funcionalidade (0%) | — | Lição #104: Corrigir erro: RuntimeError em idle:corrigir_codigo | item #439 (erro) |
| #399 | 08/12/2026 | funcionalidade (0%) | — | Portar compressão de contexto com turnos protegidos de hermes-agent: o Developer resume o meio do… | item #431 (referencia) |
| #398 | 08/12/2026 | funcionalidade (0%) | — | Portar níveis de rigor (minimal/standard/full) de Claude-Code-Game-Studios: o loop escolhe quantas… | item #430 (referencia) |
| #397 | 08/12/2026 | funcionalidade (0%) | — | Instalar a skill expo-data-fetching (app móvel) em .claude/skills a partir de expo/skills | item #425 (referencia) |
| #396 | 08/12/2026 | funcionalidade (0%) | — | Portar o checkpoint de sessão com marcadores e teto de tamanho de Claude-Code-Game-Studios: o… | item #429 (referencia) |
| #395 | 08/12/2026 | funcionalidade (0%) | — | Instalar a skill expo-router (app móvel) em .claude/skills a partir de expo/skills | item #423 (referencia) |
| #394 | 08/12/2026 | funcionalidade (0%) | — | Lição #44: corpo:evidencia: erros nos primeiros giros do código novo: … | item #98 (erro) |
| #393 | 08/12/2026 | funcionalidade (0%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #392 | 08/12/2026 | funcionalidade (0%) | — | Portar o hook de contrato de artefato de Claude-Code-Game-Studios: o loop avisa quando um subagente… | item #428 (referencia) |
| #391 | 07/12/2026 | funcionalidade (0%) | — | Instalar a skill expo-web-to-native (app móvel) em .claude/skills a partir de expo/skills | item #426 (referencia) |
| #390 | 07/12/2026 | funcionalidade (78%) | — | Instalar a skill expo-ui (app móvel) em .claude/skills a partir de expo/skills | item #424 (referencia) |
| #389 | 07/12/2026 | funcionalidade (71%) | — | Instalar a skill expo-overview (app móvel) em .claude/skills a partir de expo/skills | item #422 (referencia) |
| #388 | 07/12/2026 | funcionalidade (56%) | — | Portar o teste de mutação do benchmark de ponytail: o Validador injeta bugs pequenos e confere se… | item #418 (referencia) |
| #387 | 07/12/2026 | funcionalidade (93%) | — | Portar o fecho obrigatório 'o que foi pulado/não verificado' de ponytail: todo PR do Developer… | item #417 (referencia) |
| #386 | 07/12/2026 | funcionalidade (56%) | — | Deixar determinístico o teste de 2 Developers em paralelo em test_capacidade.py | pergunta do cassio: “Flake em tests/test_capacidade.py (lição #63, evidenciada mas ainda falhando): t” |
| #385 | 07/12/2026 | correcao (84%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #384 | 07/12/2026 | documentacao (74%) | — | Confiança das lições (PR #340, item #371, circulo/licoes_confianca.py): corrigir a aritmética para… | pergunta do cassio: “Confiança das lições (PR #340, item #371, circulo/licoes_confianca.py): corrigir” |
| #383 | 07/12/2026 | correcao (100%) | — | Lição #103: validador:fora_do_worktree: o agente escreveu no repositório principal, fora do próprio… | item #438 (erro) |
| #382 | 07/12/2026 | correcao (74%) | sim | Lição #102: developer:agente: refused: depth limit: n concurrency limi — "refused": …}, "by_type"… | item #434 (erro) |
| #381 | 03/11/2026 | documentacao (42%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #380 | 03/11/2026 | seguranca (100%) | sim | Instalar a skill agentic-actions-auditor (segurança) em .claude/skills a partir de… | item #405 (referencia) |
| #379 | 03/11/2026 | seguranca (99%) | sim | Instalar a skill postgres-best-practices (arquitetura) em .claude/skills a partir de supabase/skills | item #399 (referencia) |
| #378 | 03/11/2026 | funcionalidade (81%) | sim | Instalar a skill subagent-driven-development (contexto) em .claude/skills a partir de… | item #396 (referencia) |
| #377 | 03/11/2026 | funcionalidade (86%) | sim | Instalar a skill using-git-worktrees (arquitetura) em .claude/skills a partir de obra/superpowers | item #395 (referencia) |
| #376 | 03/11/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #375 | 03/11/2026 | documentacao (100%) | — | Instalar a skill brainstorming (arquitetura) em .claude/skills a partir de obra/superpowers | item #394 (referencia) |
| #374 | 08/12/2026 | funcionalidade (0%) | — | Instalar a skill pytest-skill (testes) em .claude/skills a partir de testmu-ai/skills | item #392 (referencia) |
| #373 | 03/11/2026 | funcionalidade (87%) | sim | Instalar a skill webapp-testing (testes) em .claude/skills a partir de anthropics/skills | item #391 (referencia) |
| #372 | 03/11/2026 | funcionalidade (75%) | — | Instalar a skill frontend-design-review (frontend) em .claude/skills a partir de microsoft/skills | item #389 (referencia) |
| #371 | 03/11/2026 | funcionalidade (81%) | — | Instalar a skill web-perf (frontend) em .claude/skills a partir de cloudflare/skills | item #390 (referencia) |
| #370 | 03/11/2026 | funcionalidade (76%) | — | Instalar a skill shadcn-ui (frontend) em .claude/skills a partir de google-labs-code/skills | item #388 (referencia) |
| #369 | 03/11/2026 | funcionalidade (92%) | — | Instalar a skill theme-factory (frontend) em .claude/skills a partir de anthropics/skills | item #387 (referencia) |
| #368 | 03/11/2026 | funcionalidade (89%) | — | Instalar a skill canvas-design (frontend) em .claude/skills a partir de anthropics/skills | item #386 (referencia) |
| #367 | 03/11/2026 | funcionalidade (94%) | — | Instalar a skill frontend-design (frontend) em .claude/skills a partir de anthropics/skills | item #384 (referencia) |
| #366 | 03/11/2026 | correcao (60%) | — | Lição #50: gate:main: CI da main falhou no 93fe8ef: algo entrou quebrado | item #117 (erro) |
| #365 | 02/11/2026 | correcao (82%) | — | Instalar a skill web-artifacts-builder (frontend) em .claude/skills a partir de anthropics/skills | item #385 (referencia) |
| #362 | 02/11/2026 | funcionalidade (89%) | — | Experimento universal aplicado à oferta (missão Vender resultado, item F): toda mudança em… | pergunta do cassio: “Experimento universal aplicado à oferta (missão Vender resultado, item F): toda ” |
| #361 | 02/11/2026 | funcionalidade (96%) | sim | Catálogo de trabalhos candidatos (missão Vender resultado, item E): kv `catalogo_trabalhos` com os… | pergunta do cassio: “Catálogo de trabalhos candidatos (missão Vender resultado, item E): kv `catalogo” |
| #360 | 02/11/2026 | seguranca (26%) | sim | Regras de Postgres da Supabase no catálogo de skills do loop (substitui a entrada sem licença) | item #375 (referencia) |
| #359 | 02/11/2026 | seguranca (33%) | sim | Skills da Expo no catálogo do loop, instaladas só quando um produto pedir app móvel | item #374 (referencia) |
| #358 | 02/11/2026 | funcionalidade (81%) | sim | Equipe ao vivo (circulo/equipe.py, equipe.html): o Fabricante (chave `fabricar`) aparece com as… | pergunta do cassio: “Equipe ao vivo (circulo/equipe.py, equipe.html): o Fabricante (chave `fabricar`)” |
| #357 | 02/11/2026 | funcionalidade (75%) | sim | GateGuard no Developer: primeira edição só depois de listar fatos (quem importa, contrato, dado… | item #373 (referencia) |
| #356 | 02/11/2026 | funcionalidade (52%) | sim | Operador do loop: mesmo traceback 2× ou 2 checkpoints sem progresso troca a estratégia em vez de… | item #372 (referencia) |
| #355 | 02/11/2026 | correcao (35%) | sim | Lição #99: corpo:atualizar: tests/test_tecnicas.py:155: AssertionError | item #419 (erro) |
| #354 | 02/11/2026 | correcao (96%) | — | Lição #98: Promessa não cumprida: pedido 3 | item #415 (erro) |
| #353 | 02/11/2026 | correcao (92%) | sim | Confiabilidade de agência (missão Vender resultado, item C): nenhuma missão passou da verificação… | pergunta do cassio: “Confiabilidade de agência (missão Vender resultado, item C): nenhuma missão pass” |
| #352 | 02/11/2026 | funcionalidade (56%) | sim | Fabricante: auto-merge squash de PR de cliente com CI verde, Validador ok e sem tocar `protegidos` | pergunta do cassio: “Fabricante (circulo/fabricante.py): quando o PR de um pedido de repositório clie” |
| #351 | 02/11/2026 | funcionalidade (74%) | sim | Prova social no Norte: visualizações/seguidores como antecedente, cliques e leads da esteira como… | pergunta do cassio: “Métrica de prova social no Norte (missão Vender resultado, item G): visualizaçõe” |
| #350 | 02/11/2026 | observabilidade (56%) | sim | Painel (circulo/painel.py, painel.html): card “Técnicas” com o relatório de… | pergunta do cassio: “Painel (circulo/painel.py, painel.html): card “Técnicas” com o relatório de `cir” |
| #349 | 02/11/2026 | funcionalidade (28%) | sim | docs: documentação do loop atualizada pelo Redator técnico | — |
| #348 | 02/11/2026 | documentacao (45%) | — | PR #348 | — |
| #347 | 02/11/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #340 | 02/11/2026 | documentacao (99%) | sim | Confiança das lições como nos 'instintos': sobe com confirmação, cai com contradição, promove entre… | item #371 (referencia) |
| #339 | 01/11/2026 | funcionalidade (63%) | sim | Revisão dupla independente (Santa): Validador LLM e rubrica do Jev precisam aprovar, sem contexto… | item #370 (referencia) |
| #338 | 01/11/2026 | funcionalidade (70%) | sim | Entrevistas no formato Mom Test entram como pergunta do PM no conselho do loop | item #369 (referencia) |
| #337 | 01/11/2026 | funcionalidade (100%) | sim | Fábrica: o Developer trabalha os pedidos abertos dos repositórios cliente (esteira primeiro) | item #368 (referencia) |
| #336 | 01/11/2026 | funcionalidade (100%) | sim | Autofix determinístico de lint (ruff --fix com a config do CI) antes do commit do Developer | pergunta do arquiteto: “Os erros de lint F811, F401, F541, B905 e E501 reincidiram nas lições #36, #70, ” |
| #334 | 01/11/2026 | funcionalidade (47%) | sim | Listar PRs mergeados sem critério de sucesso e classificar se o critério é mensurável | pergunta do cientista: “Das mudanças entregues, quais têm prova medida de que melhoraram algo, e como me” |
| #333 | 01/11/2026 | funcionalidade (56%) | sim | Painel: 'incidentes_abertos=[]' só é verde se nenhuma lição de estrutura reincidente (≥3x) estiver… | pergunta do cetico: “Que indicador do painel diz 'tudo bem' e pode estar mentindo, e como cruzá-lo co” |
| #332 | 01/11/2026 | observabilidade (41%) | sim | Registrar os arquivos de cada PR devolvido por conflito para que arquivos_7d deixe de vir vazio | pergunta do operador: “Quais arquivos aparecem em mais PRs que voltaram por conflito nos últimos 7 dias” |
| #331 | 01/11/2026 | observabilidade (53%) | sim | Fatiador: registrar estimativa vs tokens reais por sub-item e recalibrar o limite de divisão | pergunta do economista: “O sub-item #60 do fatiador estourou o teto de tokens (94705 gastos). Dá para est” |
| #330 | 01/11/2026 | funcionalidade (42%) | — | Classificar saída do agente por regra (configuracao) e abrir disjuntor na 1ª ocorrência | pergunta do operador: “O padrão 'sdk_opt_in_required' (fast_mode off, subagent_stats com spawned=0) rei” |
| #329 | 01/11/2026 | seguranca (59%) | sim | Portar a política de confirmação por risco de OpenHands: classificar as ações do Developer em… | item #367 (referencia) |
| #328 | 01/11/2026 | seguranca (48%) | sim | Portar o condensador rolante de OpenHands: resumir o contexto do Developer mantendo keep_first e os… | item #366 (referencia) |
| #327 | 01/11/2026 | funcionalidade (74%) | sim | Portar o detector de travamento por padrões de OpenHands: o Vigia nomeia o padrão e o limiar em cada disparo d | item #365 (referencia) |
| #326 | 01/11/2026 | funcionalidade (72%) | sim | Tokens por papel e por PR mergeado + experimento de uma alavanca por vez, com guarda de qualidade | pergunta do cassio: “Economia de tokens medida: por papel (planejador, developer, validador, estudo) ” |
| #325 | 01/11/2026 | observabilidade (60%) | sim | Validador: gate determinístico de segredos no diff; differential-review opcional para achados médios | pergunta do cassio: “Segurança com skill: todo PR do Developer passa pela skill differential-review (” |
| #324 | 01/11/2026 | seguranca (86%) | sim | O loop como produto: multiusuário leve — cada pedido registra quem pediu (nome do remetente no… | pergunta do cassio: “O loop como produto: multiusuário leve — cada pedido registra quem pediu (nome d” |
| #323 | 01/11/2026 | funcionalidade (94%) | sim | O loop como produto: `pip install circulo` funciona a partir do repositório (pyproject com entry… | pergunta do cassio: “O loop como produto: `pip install circulo` funciona a partir do repositório (pyp” |
| #322 | 01/11/2026 | funcionalidade (86%) | sim | Demo de 30 s por produto: roteiro JSON versionado e mp4 renderizado fora do histórico do git | pergunta do cassio: “Produto que cria produtos: vídeo de demonstração de 30 s por produto (skill remo” |
| #321 | 01/11/2026 | funcionalidade (89%) | sim | Produto que cria produtos: cada produto criado ganha uma landing page gerada (skill… | pergunta do cassio: “Produto que cria produtos: cada produto criado ganha uma landing page gerada (sk” |
| #320 | 01/11/2026 | funcionalidade (98%) | sim | Developer em paralelo (2 worktrees) com partição por pegada de arquivos no Escalador | pergunta do cassio: “Developer em paralelo: quando há 3 ou mais itens de produto estudados na fila, o” |
| #319 | 01/11/2026 | funcionalidade (90%) | sim | Produto novo: gerar repositório a partir de modelos por tipo, com `circulo init` e primeiro pedido | pergunta do cassio: “Produto que cria produtos: missão do tipo "produto novo" gera um repositório nov” |
| #318 | 01/11/2026 | funcionalidade (100%) | sim | Garimpo: triagem por pontos (licença, atividade, estrelas) e Jev só para aderência, ordenando a fila | pergunta do cassio: “Garimpo com Jev: cada repositório achado no garimpo passa pelo Jev (pergunta gar” |
| #317 | 01/11/2026 | funcionalidade (71%) | sim | Validador com Playwright headless por tela: reprova PR com id quebrado ou erro de console | pergunta do cassio: “Frontend medido: instrumentar o painel (cliques por card, telas abertas, tempo a” |
| #316 | 01/11/2026 | correcao (63%) | sim | Lição #72: developer:abrir_pr: --> tests/test_vigia_drena.py:93:89 | item #182 (erro) |
| #315 | 01/11/2026 | correcao (87%) | — | Retrospectivo diário: até 3 práticas em docs/PRATICAS.md e kv praticas, com remoção por resultado | pergunta do cassio: “Autoevolução: retrospectivo diário → manual de práticas. Uma vez por dia o loop ” |
| #314 | 01/11/2026 | documentacao (81%) | — | Veredito de experimento: regra z-score local primeiro, Jev só na fronteira (corte 0,6) | pergunta do cassio: “Autoevolução: o Jev julga o experimento. Para cada experimento fechado, o Jev de” |
| #313 | 01/11/2026 | funcionalidade (63%) | sim | Fábrica: o digest semanal existente ganha uma versão 'para o time' em markdown copiável (o que… | pergunta do cassio: “Fábrica: o digest semanal existente ganha uma versão 'para o time' em markdown c” |
| #312 | 01/11/2026 | funcionalidade (81%) | sim | Experimento universal: item com hipótese, métrica, margem e janela; Vigia mede e grava veredito | pergunta do cassio: “Autoevolução: experimento universal. Todo item do loop carrega hipótese + métric” |
| #311 | 01/11/2026 | funcionalidade (75%) | sim | Fábrica: `[tool.circulo.etapas]` do repositório cliente roda em cada etapa (kit.checar) e o… | pergunta do cassio: “Fábrica: `[tool.circulo.etapas]` do repositório cliente roda em cada etapa (kit.” |
| #310 | 01/11/2026 | funcionalidade (96%) | sim | Fábrica: sincronizar AGENTS.md/.cursor/rules no repo cliente só com lições não inferíveis, via PR | pergunta do cassio: “Fábrica: para um projeto de kit 'repo', o loop gera AGENTS.md e .cursor/rules a ” |
| #309 | 01/11/2026 | funcionalidade (93%) | sim | Fábrica: na Equipe ao vivo, filtrar por pedido mostra a linha do tempo daquele pedido (caixa → item… | pergunta do cassio: “Fábrica: na Equipe ao vivo, filtrar por pedido mostra a linha do tempo daquele p” |
| #308 | 01/11/2026 | funcionalidade (84%) | sim | Critério de aceite verificável por pedido: Arquiteto define, Validador confere, PR mostra ✓/✗ | pergunta do cassio: “Fábrica: todo pedido em uma frase (circulo pedir / caixa) ganha um critério de a” |
| #307 | 01/11/2026 | funcionalidade (88%) | sim | Fábrica: `circulo init <pasta>` registra repo cliente (kit 'repo') e pedido `projeto: <id>` abre PR… | pergunta do cassio: “Fábrica: `circulo init <pasta>` num repositório Python de exemplo (tests/fixture” |
| #306 | 01/11/2026 | observabilidade (71%) | sim | Meu trabalho: no card do orçamento de IA, para cada tipo de tarefa mostrar o modelo mais usado e o… | pergunta do cassio: “Meu trabalho: no card do orçamento de IA, para cada tipo de tarefa mostrar o mod” |
| #305 | 01/11/2026 | observabilidade (74%) | sim | Meu trabalho: a pauta da daily tem botão 'Copiar' (texto puro de até 10 linhas) e mostra a hora em… | pergunta do cassio: “Meu trabalho: a pauta da daily tem botão 'Copiar' (texto puro de até 10 linhas) ” |
| #304 | 01/11/2026 | funcionalidade (100%) | sim | Meu trabalho: marcar uma pendência como feita pela tela (POST /api/trabalho/pendencia {id, feita})… | pergunta do cassio: “Meu trabalho: marcar uma pendência como feita pela tela (POST /api/trabalho/pend” |
| #303 | 01/11/2026 | funcionalidade (99%) | sim | Meu trabalho: página /trabalho/assunto/<nome> com a ficha completa (assuntos.ver): descrição… | pergunta do cassio: “Meu trabalho: página /trabalho/assunto/<nome> com a ficha completa (assuntos.ver” |
| #302 | 01/11/2026 | funcionalidade (95%) | sim | Meu trabalho: card de links agrupado por assunto (colapsável), com o total por assunto e busca… | pergunta do cassio: “Meu trabalho: card de links agrupado por assunto (colapsável), com o total por a” |
| #301 | 01/11/2026 | funcionalidade (95%) | sim | Meu trabalho: 'o que decidimos sobre X?' usa o Graft (assuntos.perguntar) e, quando a palavra não… | pergunta do cassio: “Meu trabalho: 'o que decidimos sobre X?' usa o Graft (assuntos.perguntar) e, qua” |
| #300 | 01/11/2026 | funcionalidade (98%) | sim | Arquivar nota sem assunto pela tela: 3 opções, 1 clique, e aprender a escolha | pergunta do cassio: “Meu trabalho: quando a regra local não sabe o assunto de uma nota (trabalho.anot” |
| #299 | 01/11/2026 | funcionalidade (98%) | sim | Meu trabalho: botão 'Importar CSV do Cursor' na tela /trabalho que envia o arquivo (POST… | pergunta do cassio: “Meu trabalho: botão 'Importar CSV do Cursor' na tela /trabalho que envia o arqui” |
| #298 | 31/10/2026 | funcionalidade (98%) | sim | Meu trabalho: a pauta da daily (circulo/daily.py) inclui as pendências abertas e as decisões de… | pergunta do cassio: “Meu trabalho: a pauta da daily (circulo/daily.py) inclui as pendências abertas e” |
| #297 | 31/10/2026 | funcionalidade (52%) | sim | docs: documentação do loop atualizada pelo Redator técnico | — |
| #296 | 31/10/2026 | correcao (81%) | sim | Lição com 'já corrigido' e checagem sem id caminho::nome vira sem_prevencao e pede teste | pergunta do curador_licoes: “A lição #47 (loop:estagnado, 'nada avançou em 10 giros') está marcada como reinc” |
| #295 | 31/10/2026 | correcao (82%) | sim | Fechar todo disparo de estagnação com desfecho (destravou/expirou) para medir os 13 sem resultado | pergunta do operador: “A lição #47 (loop:estagnado, 'sem recusa registrada') reincidiu mesmo com o PR #” |
| #294 | 31/10/2026 | documentacao (56%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #293 | 31/10/2026 | documentacao (100%) | — | Entrada manual em lote: colar várias linhas de uma vez, com resumo por linha e pergunta nas ambíguas | pergunta do financeiro: “Hoje há zero lançamentos reais. Dá para criar uma entrada manual de uma linha (p” |
| #292 | 31/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #291 | 31/10/2026 | documentacao (0%) | sim | Métrica 'lancamentos_reais' com mínimo exigido: faltam N lançamentos e M meses para a 1ª resposta | pergunta do financeiro: “A métrica 'lancamentos' é 1.0 (falta total de dados reais), mas não diz quanto f” |
| #290 | 31/10/2026 | observabilidade (80%) | — | Latência pedido→merge: etapa dominante dos 5 PRs mais lentos, derivada das decisões do gate já… | pergunta do tech_lead: “Nos pedidos do humano da última semana, quanto tempo passou entre o pedido e o P” |
| #289 | 31/10/2026 | observabilidade (78%) | sim | Estagnação: gravar item, estado e etapa parados no registro de cada disparo e usar como causa | pergunta do analista_reincidencia: “A lição #47 (loop:estagnado: trabalho pendente e nada avançou em 10 giros) reinc” |
| #288 | 31/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #287 | 31/10/2026 | documentacao (100%) | — | Simulação de estagnação: pendência sintética parada N giros prova limiar e recuperação, e registra… | pergunta do auditor: “A métrica 'estagnacao' já chegou a disparar algum alerta ou ação (escalar, pausa” |
| #286 | 31/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #285 | 31/10/2026 | documentacao (94%) | sim | Curador: lição com 'checagem:' vazia não fecha como corrigida e volta a sem_prevencao | pergunta do curador_licoes: “A lição #47 (loop:estagnado) consta como 'Já corrigido (PR #244 mergeado)' mas c” |
| #284 | 31/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #283 | 31/10/2026 | documentacao (93%) | sim | Planejador: pular a LLM em pergunta repetida (hash + evidência) e dividir item grande por regra | pergunta do economista: “O sub-item #60 do fatiador estourou o teto de tokens (94705 gastos). Dá para est” |
| #282 | 31/10/2026 | observabilidade (70%) | sim | Painel: 'incidentes_abertos=0' vira 'silêncio suspeito' quando há estagnações e lições de estrutura… | pergunta do cetico: “Que indicador do painel diz 'tudo bem' e pode estar mentindo, e como cruzá-lo co” |
| #281 | 30/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #280 | 30/10/2026 | funcionalidade (30%) | sim | Disjuntor de LLM: falha externa 'credit balance is too low' pausa chamadas com backoff e um único… | pergunta do operador: “A lição #54 (credit_balance_is_too_low) foi 'corrigida' no PR #91, mas esse erro” |
| #279 | 30/10/2026 | seguranca (33%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #278 | 30/10/2026 | documentacao (72%) | — | Planejador: A/B de 10% com modelo menor por hash salgado, variante gravada e reversão por limite | pergunta do economista: “Qual neurônio do loop tem a menor taxa de rejeição de saída e as tarefas mais si” |
| #277 | 30/10/2026 | documentacao (0%) | sim | Retry de neurônio limitado a 1, só para causa transitória por regra, com tokens de retry registrados | pergunta do operador: “Quando um neurônio falha (ex.: loop:progresso, 5 falhas em 9 chamadas), o retry ” |
| #276 | 30/10/2026 | funcionalidade (30%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #275 | 30/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #274 | 30/10/2026 | documentacao (99%) | sim | Developer: registrar passos usados por tarefa e expor % de tarefas acima de 80% do limite | pergunta do curador_licoes: “A lição #59 (developer:agente: maximo de passos) está em 'sem_prevencao': não há” |
| #273 | 30/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #272 | 30/10/2026 | documentacao (94%) | sim | Curador em sombra: contar lições abertas elegíveis a 'resolvida_por_silêncio' sem fechar nenhuma | pergunta do curador_licoes: “Das lições abertas, quantas não tiveram nenhuma reincidência (mesma assinatura n” |
| #271 | 30/10/2026 | velocidade (51%) | sim | Planejador: reaproveitar resultado de pergunta do conselho com evidência quase igual em 24 h | pergunta do economista: “Nas últimas 24 h, quais neurônios gastaram mais tokens em tarefas de baixa compl” |
| #270 | 30/10/2026 | velocidade (39%) | sim | Pedido do humano que parece lançamento de uma linha vai para lancamento_manual e responde… | pergunta do financeiro: “Dá para aceitar um lançamento manual de uma linha (por exemplo 'gastei 42,90 mer” |
| #269 | 30/10/2026 | correcao (32%) | sim | Lição #60: painel:frescor: painel atrasado: p99 5472 ms em 24 h (meta 3000 ms) | item #138 (erro) |
| #268 | 30/10/2026 | correcao (28%) | — | Lição #60: painel:frescor: painel atrasado: p99 5472 ms em 24 h (meta 3000 ms) | item #138 (erro) |
| #267 | 30/10/2026 | observabilidade (44%) | sim | Painel: candidatos a modelo menor, com saída curta, falha zero e n≥30 por papel LLM em 7 dias | pergunta do mercado: “Quais neurônios só classificam, roteiam ou geram saída estruturada curta e rodam” |
| #266 | 30/10/2026 | funcionalidade (45%) | sim | Status por regra: incluir a primeira causa de trava com idade e o próximo passo automático | pergunta do tech_lead: “Dos pedidos do humano da última semana, quantos eram só perguntas de status (por” |
| #265 | 30/10/2026 | funcionalidade (30%) | sim | docs: documentação do loop atualizada pelo Redator técnico | — |
| #264 | 30/10/2026 | documentacao (89%) | — | Lição #60: painel:frescor: painel atrasado: p99 5472 ms em 24 h (meta 3000 ms) | item #138 (erro) |
| #263 | 30/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #262 | 30/10/2026 | documentacao (98%) | sim | Varredura retroativa: fechar lições abertas cujo texto é JSON de estatística sem sinal de erro | pergunta do cetico: “A lição #83 guarda só um dump de subagent_stats com todos os contadores em 0 (co” |
| #261 | 30/10/2026 | correcao (87%) | sim | Reabrir lição evidenciada cujo teste de 'Fechada:' sumiu, foi renomeado ou está skip/xfail | pergunta do curador_licoes: “Lições como #12 e #7 estão 'evidenciada' com Prevenção 'Fechada: tests/...::test” |
| #260 | 30/10/2026 | correcao (87%) | sim | Prevenção: 'erro de ambiente' só com evidência; timeout em teste de resiliência fica aberto | pergunta do operador: “A lição #89 mostra test_jev_fora_do_ar_nao_para_o_circulo falhando com TimeoutEr” |
| #259 | 30/10/2026 | documentacao (94%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #258 | 30/10/2026 | funcionalidade (47%) | sim | Auditar regras mortas: reprocessar decisões de 7d com entrada normalizada e listar regras com 0… | pergunta do analista_reincidencia: “Das regras determinísticas que já existem, quantas não decidiram nada nos último” |
| #257 | 30/10/2026 | funcionalidade (51%) | sim | Regra promovida roda em sombra e só assume com limite inferior de concordância ≥90% | pergunta do analista_reincidencia: “Quando uma regra for promovida (por exemplo, as dos pares repetidos de entrada e” |
| #256 | 30/10/2026 | funcionalidade (77%) | sim | Regra de causa-raiz de CI: com ≥3 checks falhando juntos, agir só sobre o primeiro da ordem de… | pergunta do analista_reincidencia: “A lição #53 mostra 7 checks de CI falhando juntos (Constituição, Container, Test” |
| #255 | 30/10/2026 | funcionalidade (90%) | sim | Promover a regra determinística que cobre o par mais repetido do Jev (≥90% de consistência) antes… | pergunta do economista: “Só 1% das decisões é tomado por regra. Entre as decisões do Jev dos últimos 7 di” |
| #254 | 30/10/2026 | documentacao (84%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #253 | 30/10/2026 | documentacao (100%) | sim | Fechar lição 'evidenciada' sem reincidência: 30 giros viram obsoleta, reincidente escala | pergunta do curador_licoes: “Qual é a regra que leva uma lição de 'evidenciada' (como as #83, #85 e #86) para” |
| #252 | 30/10/2026 | correcao (99%) | sim | Rebaixar lição 'validada' cuja Checagem cita teste inexistente (arquivo ou função não resolve) | pergunta do cetico: “Quantas lições com status 'validada' citam na Prevenção um teste ou checagem (co” |
| #251 | 30/10/2026 | correcao (99%) | sim | docs: documentação do loop atualizada pelo Redator técnico | — |
| #250 | 30/10/2026 | correcao (86%) | — | Verificar que o teste citado na Prevenção de lição validada existe no repositório (arquivo e função) | pergunta do auditor: “Entre as lições com status 'validada' (como a #59, que cita tests/test_developer” |
| #249 | 30/10/2026 | correcao (68%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #248 | 30/10/2026 | velocidade (47%) | sim | Medir repetição de prompts (modo sombra) e só então ligar cache LLM com TTL curto | pergunta do economista: “Nas chamadas de LLM das últimas 24 h, quantos prompts têm entrada normalizada id” |
| #247 | 30/10/2026 | velocidade (53%) | sim | Curador fecha lições cujo node id de pytest citado não existe, e as reabre se reaparecer | pergunta do curador_licoes: “Entre as lições ainda abertas, quais compartilham a mesma causa raiz, e qual del” |
| #246 | 30/10/2026 | correcao (86%) | — | Lição #47: loop:progresso: havia trabalho pendente e nada avançou em 10 giros; causa provável: sem… | item #115 (erro) |
| #245 | 30/10/2026 | observabilidade (83%) | sim | Classificar por regra a causa das falhas do neurônio (transitória x determinística) e expô-la na… | pergunta do operador: “Entre as falhas do neurônio que mais falha nas últimas 24 h (ex.: loop:progresso” |
| #244 | 30/10/2026 | correcao (90%) | — | Lição #47: teste de regressão para loop:progresso: havia trabalho pendente e nada avançou em 10… | pergunta do licoes: “Lição #47: teste de regressão para loop:progresso: havia trabalho pendente e nad” |
| #243 | 29/10/2026 | correcao (83%) | — | PR #243 | — |
| #242 | 29/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #241 | 29/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #240 | 29/10/2026 | documentacao (100%) | — | Developer: registrar hash e seções do AGENTS.md por tarefa e comparar falha e custo com/sem | pergunta do mercado: “Como líder de equipe, posso registrar convenções e conhecimento do repositório (” |
| #239 | 29/10/2026 | seguranca (66%) | sim | Canário para o único portão aprendido que nunca barrou: caso sintético que ele deve barrar | pergunta do auditor: “Qual guardrail nunca barrou nada, e como provar com um teste que ele ainda funci” |
| #238 | 29/10/2026 | seguranca (42%) | sim | Reparo: alvo de teste inexistente vira causa própria 'alvo_inexistente' e cai para o arquivo… | pergunta do operador: “As lições #31 e #35 registram 'ERROR: file or directory not found' ao rodar test” |
| #237 | 29/10/2026 | documentacao (100%) | — | docs: documentação do loop atualizada pelo Redator técnico | — |
| #236 | 28/10/2026 | observabilidade (82%) | sim | Painel: estado único derivado de cada pedido do humano (recebido/andamento/bloqueado/entregue) e há… | pergunta do usuario: “Para cada pedido do humano, o painel mostra hoje um estado único e atual (recebi” |
| #235 | 28/10/2026 | observabilidade (75%) | sim | docs: documentação do loop atualizada pelo Redator técnico | — |
| #234 | 28/10/2026 | documentacao (98%) | — | Lição #59: teste de regressão para developer:agente: maximo de passos | pergunta do licoes: “Lição #59: teste de regressão para developer:agente: maximo de passos” |
| #233 | 28/10/2026 | correcao (77%) | sim | Lição #15: teste de regressão para rastro:cadeia: item planejado pelo loop sem a pergunta do… | pergunta do licoes: “Lição #15: teste de regressão para rastro:cadeia: item planejado pelo loop sem a” |
| #232 | 28/10/2026 | correcao (70%) | — | PR #232 | — |
| #231 | 28/10/2026 | documentacao (0%) | — | Lição sem_prevencao com reincidência ≥3 vira item de roteiro 'escrever teste de regressão' (uma vez… | pergunta do cetico: “As lições #70 e #71 estão 'validada', mas os mesmos erros voltaram nas lições #7” |
| #230 | 28/10/2026 | funcionalidade (84%) | sim | Entrada manual de uma linha ('mercado 45,90 ontem') → lançamento, com dedupe por hash e pergunta se… | pergunta do financeiro: “Hoje há zero lançamentos reais. Dá para criar uma entrada manual de uma linha (p” |
| #229 | 28/10/2026 | observabilidade (100%) | sim | Medir rodadas de comentário de revisão por PR até o merge e expor a mediana na evidência | pergunta do mercado: “Como revisor do time, posso comentar num PR do loop e ver o agente iterar naquel” |
| #228 | 28/10/2026 | observabilidade (100%) | sim | Registrar o canal de origem de cada pedido e contar os pedidos da semana por canal | pergunta do mercado: “Como engenheiro do time, posso abrir um pedido direto de um issue, de um comentá” |
| #227 | 28/10/2026 | observabilidade (99%) | sim | Painel: fração de pedidos com plano registrado e aprovado antes do primeiro commit | pergunta do mercado: “Como membro da equipe, consigo ver e aprovar (ou corrigir) um plano curto do loo” |
| #226 | 28/10/2026 | observabilidade (98%) | sim | Registrar cada disparo da ação de recuperação por estagnação e expor a contagem dos últimos 30 dias | pergunta do auditor: “A métrica 'estagnacao' já chegou a disparar algum alerta ou ação (escalar, pausa” |
| #225 | 28/10/2026 | observabilidade (90%) | sim | Painel: mostrar motivo e fontes de cada pedido contestado, com alerta se faltar fonte | pergunta do usuario: “Como usuário, o loop me explica bem por que contestou meus pedidos, com as fonte” |
| #224 | 28/10/2026 | observabilidade (89%) | sim | Veredito de eficácia por PR com banda de ruído da linha de base (circulo/eficacia.py) | pergunta do cientista: “Das mudanças entregues, quais têm prova medida de que melhoraram algo, e como me” |
| #223 | 28/10/2026 | observabilidade (86%) | sim | Lição #15: bloquear no ponto único de gravação do roteiro itens sem pergunta_origem, com teste… | pergunta do arquiteto: “A lição #15 (rastro:cadeia, item planejado sem a pergunta do conselho que o orig” |
| #222 | 28/10/2026 | seguranca (74%) | sim | Pausar o Planejador quando o roteiro já tem muitos itens pendentes (limite determinístico) | pergunta do economista: “O sub-item #60 do fatiador estourou o teto de tokens (94705 gastos). Dá para est” |
| #221 | 28/10/2026 | seguranca (28%) | sim | Podar o contexto do planejador: roteiro só com itens recentes/ativos e lições obsoletas fora | pergunta do economista: “Qual é o jeito mais barato de obter o mesmo resultado na etapa que mais gasta (p” |
