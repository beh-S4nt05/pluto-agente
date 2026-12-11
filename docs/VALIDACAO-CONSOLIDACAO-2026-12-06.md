# Consolidação operacional — 06/12/2026

## Auditoria prévia
Main 760269e14097763f224ea6de7bc2b2914169c840 preservada.
PR26 CI 47340471040: 262/262 + 76 regressões; global 68,68%.
PR28 CI 47434373391, job 145395646920: 262/262 + 78 regressões, journal 110/110, global 68,72%; demais três jobs aprovados.
PR29 CI 47434835889, job 145397142831: 262/262 + 77 regressões, manager 91/294 (30,95%), global 68,68%; demais três jobs aprovados.
PR27 CI 47433982193: quatro jobs falharam no Ruff devido à indentação de tests/test_daemon_lifecycle.py, linha 47, introduzida na correção B023. Reproduzido localmente com py_compile sobre blob 3c6a61e7dbaa23eca5904285676b592461fa7281; corrigido e compilado com sucesso, novo blob db184068ca03854a8c8de582fc3de69f6cd1f975 (commit 96621e8). Ruff não disponível localmente; regressões integradas ainda pendentes.

## Integração candidata
Base PR28 af450987d5c6e042386edbb7daefa0e97fe5b352 (inclui PR26/25/24). Importação de arquivos do PR27 corrigido e PR29 com hashes verificados; manager original do PR29 f28a5526ea2afa5dbd474dadc7789f6d3af72367. Nenhum merge/fechamento de PRs. As coberturas de branches distintas não podem ser somadas; executar CI consolidado antes de alegar novo percentual.

## Correção PL-04/17 — OllamaManager
Inspeção de stop/restart: retorno de sinal não conferido, ausência de confirmação após encerramento forçado, systemd com sucesso sem verificar API e restart ignora falha de stop. Reproduzido em métodos extraídos manualmente com mocks: 5 casos, 4 falhas, 1 aprovado. Correção: espera monotônica limitada, verificação dos retornos de sinal e morte do PID, confirmação adicional de API não respondendo, impedir restart quando stop falhar. Sexta regressão confirmou que o PID já morto precisa ser retirado mesmo se outra API responder. Resultado final local 6/6 em 0,010 s; Python 3.13.5 Linux. Arquivos temporários, nenhuma API ou sinal real. Métodos locais transcritos e comparados com trechos remotos; teste publicado tem o mesmo git blob local 63213307b32dfe292dcbf1456e53593415324f49. Código remoto final b399948b86d7e1379eb5e9936322514fb36bab81.
Comandos: python -m unittest discover -s tests -p test_ollama_manager_stop.py -v; python -m py_compile pluto/manager.py tests/test_ollama_manager_stop.py (harness isolado).
Limites: falta identidade de processo além do PID, exclusão mútua de gerenciadores, verificação de estado de serviço quando API já não responde, configuração remota, integração real do Ollama e recuperação de PIDfile. Confirmação de indisponibilidade da API não prova sozinha morte do serviço. Não declarar segurança integral. Sem clone completo: DNS github.com indisponível no ambiente local.

## Próximo gate do journal
Antes de produtores contínuos, definir e testar retenção de atividades encerradas, preservação limitada de marcadores antirreplay, identificação de época do produtor, política de quotas e comportamento com banco ocupado/disco cheio. Compactação explícita do PR28 não é TTL automático. Não conectar observação externa ou habilitar captura nesta entrega. Não introduzir perda silenciosa nem confundir observação com autorização. CI, testes multiprocesso, segurança e cobertura global >=89% obrigatórios.
