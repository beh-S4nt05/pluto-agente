# Reconstrução coordenada dos PRs 24–30 — 06/12/2026

## Diagnóstico
Main d41052b preservada. Últimos sete CIs: 262/262 casos principais em cada execução; análise estática, regressões e varredura aprovadas; apenas gate global de 89% reprovado no Linux Python 3.13. Demais três jobs aprovados em cada matriz.
| PR | Run | Regressões | Cobertura |
|---|---|---:|---:|
|24|47678529852|68/68|68,43%|
|25|47678800638|75/75|68,83%|
|26|47678998446|82/82|69,01%|
|27|47679310882|77/77|69,00%|
|28|47679103601|85/85|69,06%|
|29|47679245884|84/84|69,10%|
|30|47679383305|114/114|70,17%|

PR30: 14.742 instruções, 4.398 descobertas, 10.344 cobertas; faltavam 2.777 para ceil(14.742 * 0,89)=13.121, mantendo denominador constante. Não reduzir gate nem escopo.

## Correções e validação
Ollama: fechamento de streams de chat em todos os caminhos de finalização do gerador, erro quando EOF sem done, validação de tipo do chunk/done, fechamento de pull inclusive em erro HTTP, confirmação de status success, rejeição de download truncado/malformado, cancelamento pré-requisição. Preservada tolerância anterior a linhas vazias e JSON sintaticamente inválido do chat. Cliente simulado e autorização inalterados.
TUI: regressões de confirmação, despacho, reset, histórico, streaming, interrupção e Rich. Sem executar comandos reais.
Linux Python 3.13.5, requests 2.32.5, coverage 7.13.3. DNS github.com indisponível, sem clone integral. Prefixo integral da classe HTTP e imports: original 87c8fa108da222811047f9d6701fa31bdd20278a; corrigido 489bed3b97d010580a948f2abcd1454fd9b77c88. Sufixo simulado preservado. TUI completo idêntico ao remoto 1e40e579eac2c6328589418e65322145757052f1. Dependências internas do TUI simuladas; HTTP simulado.
Baseline 12 casos HTTP: 11 falhas e 4 erros incluindo subcasos. Depois 12/12; conjunto TUI + HTTP: 15/15 em 0,026s, classe HTTP 134/136 (98,53%), TUI 120/120 (100%), total 254/256 (99,22%). Não é cobertura global ou do módulo Ollama completo. py_compile aprovado; Ruff local indisponível. Comando: python -m coverage run --source=pluto.ollama_client,pluto.tui -m unittest discover -s tests -v (harness isolado); coverage report --show-missing --precision=2.
Blobs: Ollama completo d0e96dae308574353ca3ce2bbecf256b602f1df5; testes HTTP a5529fc8136e6b7c71d2bfdc09bb4a7119c1392f; TUI e30f5acda7871b4ac43021e489f48b9a6cc19be1.

## Reconstrução e gates
Atualizar os sete heads sobre suas bases revisadas com os mesmos blobs validados; preservar todos os commits anteriores. Sem force push, novos PRs redundantes ou merge na main. PR30 candidato consolidado. CI global >=89% obrigatório. Checks históricos permanecem. Priorizar CLI, Flask, manager, scheduler, emailcfg e MCP. Cancelamento HTTP entre chunks, não interrupção imediata de I/O bloqueado. Testes de campo Ollama e CI integral pendentes.
