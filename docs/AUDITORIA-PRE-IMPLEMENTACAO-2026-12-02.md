# Auditoria pré-implementação — 2026-12-02

Base main: 760269e14097763f224ea6de7bc2b2914169c840.
Escopo: retomada do secretariado cognitivo e motor Python/Rust. Evidência histórica de CI de 25/11, inspecionada em 02/12; não confundir com nova execução.

## Evidências
| Escopo | SHA | Run | Job Linux 3.13 | Resultado |
|---|---|---|---|---|
| main/RAG | 760269e | 45555578685 | 139006703417 | 262/262 + 2 regressões RAG, coverage 68% |
| PR21 memória | a34be70 | 45548498430 | 138983756266 | 262/262 + 2 regressões memória, coverage 68% |
| PR22 vault | b2b863d | 45549381428 | 138986619408 | 262/262 + 2 regressões vault, coverage 68% |

Cada run possui 4 jobs aprovados (Linux 3.11/3.13, macOS e Windows 3.13). PR19/20 mesclados; PR21/22 drafts. Os testes dos drafts não substituem teste de integração na main atual.

Benchmark smoke da main: 100 arquivos/conjunto, 3 repetições, cache filesystem não controlado. Mediana/P95 ms: rag_index 6.140/6.236; rag_hit 0.546/0.563; rag_miss 0.497/0.507; vault_hit 2.100/2.345; vault_miss 2.082/2.084; graph_build 10.150/20.315; graph_query 0.163/0.233. Não comprova aceleração comparativa; P95 com 3 amostras é descritivo.

## Debugging
Log main job 139006703417: 05:51:38Z, 05:51:44Z, 05:59:30Z e 05:59:37Z (25/11), exceções em threads de fixtures IMAP/SMTP, tests/run_all.py linhas 1105/1185: OSError Errno 9 Bad file descriptor em accept. Inspeção confirmou fechamento concorrente do socket pelos consumidores dos testes. Correção proposta: sinalizar Event, accept com timeout, thread proprietária fecha socket em finally e join com limite; erros inesperados não são suprimidos. Commit a9463ea. Validação posterior pendente; confirmar ausência dos tracebacks e suite aprovada.

## Gates obrigatórios por mudança
Antes: inspecionar requisito, código e dependências; verificar estado Git e CI; confirmar hipótese por logs/teste; registrar baseline e causa raiz; criar teste de regressão quando aplicável. Se baseline não disponível, declarar bloqueio e não alegar validação.
Depois: executar regressões pertinentes, comparar desempenho em ambiente equivalente, verificar logs, segurança, portabilidade, documentação e evidências por SHA. Registrar falhas, resultados e limitações sem dados pessoais/credenciais. CI verde isolado não é suficiente. Sem merge automático sem revisão e validação.
PR21/22: atualizar base e reconciliar workflow, revisar escopo e segurança; validar integração. Grafo: medir antes de otimizar. Rust: somente após ganho comprovado sobre Python otimizado. Núcleo de secretariado: seguir SEC-01..12 e preservar D2/ADR-001.

## Limites
Não houve nova execução local nem teste real de LLM nesta auditoria. Logs históricos inspecionados em três jobs Linux; os demais jobs verificados por status e passos. Não há benchmark comparativo controlado nem prova de segurança integral. Não mesclar novos PRs antes de confirmar os gates.
