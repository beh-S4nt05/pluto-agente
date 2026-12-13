# Levantamento de requisitos — Pluto Agente
Data: 03/12/2026. Base de análise: main 760269e; consolidação PR #24 cccdafac. Complementa SPEC.md, POLITICAS.md e SPEC-SECRETARIADO-COGNITIVO.md; não substitui requisitos existentes. P0 bloqueador; P1 alta; P2 evolução. "Base" indica implementação identificada, não aceitação comprovada.

## Requisitos funcionais e rastreabilidade
| ID | Requisito | Base atual | Aceitação verificável | Prioridade |
|---|---|---|---|---|
| PL-01 | Identidade única, domínios multifacetados e contexto por tarefa | secretario, skills, specialists, projetos | Dois domínios simultâneos sem vazamento de contexto | P1 |
| PL-02 | Gestão de responsabilidades, prioridade, dependências, prazo | mission, scheduler, daemon | Retomar responsabilidade após reinício; conclusão com evidência | P0 |
| PL-03 | Ingestão de eventos com origem, timestamps, ID, classificação e sequência | activity, audit | Deduplicação, replay, atraso explícito, sem payload sensível | P0 |
| PL-04 | Visão operacional atualizada e heartbeat independente | daemon, manager, procs, server | Heartbeat avança durante inferência longa; estado não retrocede | P0 |
| PL-05 | Observação autorizada de processos, arquivos, terminal, IDE, apps e agentes externos | procs, tools, MCP | Fonte real, escopo/pausa/revogação, dados obsoletos e desconhecidos explícitos | P0 |
| PL-06 | Execução concorrente com limites e isolamento | daemon sequencial, scheduler, orchestrator | Duas tarefas independentes e chat responsivo; limites e cancelamento | P0 |
| PL-07 | Planejamento, delegação, revisão, replanejamento | orchestrator, mission, verificacao | Falha reproduzível e recuperação sob autorização, sem retry cego | P0 |
| PL-08 | Persistência de estados, checkpoints e reconciliação | arquivos JSON, SQLite grafo | Crash/restart sem perda silenciosa ou duplicação de efeito externo | P0 |
| PL-09 | Autonomia granular e proatividade | autonomy, secretario | Revogação, quiet hours, aprovação expirada, default deny | P0 |
| PL-10 | Conhecimento persistente, contexto seletivo e fontes | memory, vault, knowledge, grafo | Edição/exclusão/reindexação, conflito e origem preservados | P1 |
| PL-11 | Automação nativa e integração n8n opcional | fluxo, fluxos, recipes | DAG, dependência, timeout, cancelamento, retomada sem n8n | P1 |
| PL-12 | Roteamento multi-LLM, quotas, custo e fallback local | llm_providers, autoselect, metrics | Rate limit, timeout, reserva concorrente, D2, custo mensal configurável | P1 |
| PL-13 | Interfaces CLI, GUI, canais e API protegida | server, cli, telegram, whatsapp | Snapshot e streaming autorizados; estado consistente entre interfaces | P1 |
| PL-14 | Integrações, multimodalidade, finanças, agenda e comunicação | MCP, notebook, OCR, contas, financas | Cenários autorizados com serviços reais, sem efeito não aprovado | P1 |
| PL-15 | Aprendizado verificável e gestão de recursos | learning, arena, manager | Evidências antes/depois, aprovação de mudanças e limites computacionais | P1 |
| PL-16 | Motor nativo opcional Python/Rust | ADR-MOTOR-NATIVO | Benchmark controlado, paridade, fallback, distribuição | P2 |
| PL-17 | Operação contínua opcional e recuperação | daemon, boot, supervisor | Reinício, backup/restauração, offline, autenticação | P0 |

## Requisitos não funcionais
| ID | Requisito | Aceitação |
|---|---|---|
| PN-01 | Segurança e privacidade local-first | D2, sandbox e autorização por efeito; nenhuma observação externa sem consentimento; redigir logs |
| PN-02 | Cobertura global de linhas >=89% | Gate exato CI/release, todas as suítes pertinentes, sem exclusões artificiais |
| PN-03 | Observabilidade | Logs correlacionados por atividade e SHA, métricas e erros sem segredos; ausência de evento não prova sucesso |
| PN-04 | Latência | Medir P50/P95/P99; objetivos propostos 250 ms publicação interna e 1 s painel, não hard real-time |
| PN-05 | Robustez | Escritas seguras, backpressure, concorrência limitada, idempotência e reconciliação |
| PN-06 | Portabilidade | Linux/Windows/macOS, versões Python e arquiteturas declaradas verificadas; não extrapolar CI |
| PN-07 | Manutenibilidade | Monólito modular, Python núcleo, Rust somente com evidência, contratos versionados |
| PN-08 | Processo | Inspeção, baseline, reprodução, testes, logs, debugging, revalidação e revisão por PR |

## Ordem de implementação
1. PR24: consolidar #21/#22/#23, corrigir T261, medir cobertura completa; 89% é gate de integração.
2. Primeiro PR dependente: heartbeat independente e teste de regressão PL-04; não altera autorização, não implementa multitarefa completa.
3. Contrato de evento e projeção local (PL-03/04); observabilidade interna em modo sombra.
4. Persistência, filas, leases, isolamento, cancelamento, recuperação (PL-02/06/08/17).
5. Adaptadores de observação autorizada e snapshot/streaming para núcleo e interfaces (PL-05/13).
6. Proatividade, políticas, ferramentas, memória, inteligência, workflows e Rust seletivo conforme dependências.

## Gates e limitações
CI PR24 run 47105279688: quatro jobs falharam no T261 (README exige texto histórico "262 testes"); Linux 3.13 261/262. Corrigido no commit cccdafac; revalidação pendente. Main anterior aprovada, cobertura histórica 67,60%; não há nova cobertura consolidada. O PR de heartbeat deve permanecer draft dependente de PR24 e não ser integrado antes de gates, revisão e validação. Nenhum teste real de LLM ou observação de dispositivo do operador foi realizado nesta análise.

## Evidência inicial PL-04
Testes isolados do módulo Heartbeat em Linux Python 3.13.5: 3/3 aprovados, 35 instruções cobertas de 35 (100% do módulo isolado). Atualização concorrente, encerramento ordenado e recuperação de falha transitória verificados com callbacks sintéticos. Não é cobertura global, nem teste do daemon integrado. Integração e CI completos pendentes; a thread não resolve bloqueio de I/O do próprio heartbeat, nem comprova progresso da tarefa. Snapshot indica presença/estado, não conclusão. Não altera autoridade de execução.
