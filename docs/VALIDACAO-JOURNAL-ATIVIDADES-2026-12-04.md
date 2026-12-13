# Journal de atividades local — PL-03/04 (04/12/2026)

## Baseline e diagnóstico
Base PR #25: 00d2ad10b366e604531f317e0878ac1228b0e1f7. CI 47157179734, job 144434330868: 262/262 suíte principal, 71/71 regressões, 68,50% global, heartbeat 35/35; gate 89% falhou; macOS cancelado. PR24 CI 47156820457: 262/262, 68/68, cobertura 68,43%. Nenhuma exceção de teste identificada nesses logs selecionados. Main preservada. Inspeção de activity.py e daemon.py: log textual e heartbeat não representam histórico consultável de eventos estruturados.

## Entrega
ActivityEvent imutável, IDs hex opacos, origem e estado enumerados, sequência por origem/atividade e timestamp UTC em milissegundos. ActivityJournal usa SQLite stdlib em arquivo separado versionado. Inserção transacional serializada, deduplicação exata por ID, conflito de ID/sequência rejeitado, cursor incremental e projeção do maior número de sequência. Stale sinaliza idade/horário futuro; não implica conclusão. Sem payload livre, comandos, credenciais ou observação externa. Capacidade padrão 10.000 eventos; rejeição explícita ao atingir limite. Não é fila de execução, não altera permissões.

## Validação local
Ambiente Linux, Python 3.13.5, SQLite real com fixtures temporárias. Comando:
    python -m coverage run --source=pluto.activity_events -m unittest discover -s tests -p 'test_activity_events.py' -v
    python -m coverage report --show-missing
Resultado: 5/5 em 0,065 s, 78/78 instruções, 100% do módulo isolado. Git blob código 3890ae07841a93e744aa5f643da12239c09a7766; testes 5d0335a2f5937ca7060dd4ba3addf1a631652dac. Hashes remotos conferidos. A rede do ambiente local não resolve github.com; não houve clone ou execução da suíte integral local. CI integrado pendente.

## Limites e gates
Componente isolado, ainda não conectado ao daemon, scheduler, GUI ou núcleo. Sem captura externa, sem monitoramento real de dispositivo, sem garantia de latência. A projeção não valida transições de negócio e não comprova progresso ou conclusão; não deve autorizar ações. Antes de conectar produtores: política de retenção e rotação, limite global configurado de forma consistente, proteção do diretório/arquivo, testes de concorrência multiprocesso, recuperação e benchmark de escrita/leitura. O journal rejeita novas entradas ao atingir capacidade; não é adequado a coleta contínua sem retenção. Não declarar implementação completa de RF-INF-07/SEC-13/14. Gate global 89% permanece obrigatório, sem merge automático.
