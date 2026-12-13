# Validação de ciclo de vida do daemon — 04/12/2026

Base PR25: 00d2ad10b366e604531f317e0878ac1228b0e1f7. CI 47157179734/job 144434330868: daemon 91 instruções, 74 não cobertas, 18,68%; cobertura global 68,50%. Gate global 89% permanece bloqueador.

Objetivo PL-04/17: verificar fila real, leitura/escrita do heartbeat, atividade longa simulada, resultado de sucesso e erro, truncamento de evidência, encerramento coordenado e histórico limitado. Sem alteração de produção neste PR.

Validação isolada em Linux/Python 3.13.5:
- 2 casos (incluindo subcasos de sucesso e erro) aprovados em 0,061 s.
- daemon.py: 86/91 instruções (94,51%; relatório arredondado 95%); heartbeat.py: 30/35; total 116/126. Os testes específicos de heartbeat do PR25 são separados.
- Código daemon blob 040ac278d98323784e38117dc623c9d5b91a5e37 e heartbeat 6d7885a4e38cb925274aacbe8c7269d581e5246e, idênticos aos arquivos remotos; teste blob 2b57edfec5824e4847c0879a29a41c79d0048ac0 confirmado.
- Agent/Config substituídos por stand-ins exclusivamente no ambiente local sem rede; execução do daemon, thread, arquivos e fila reais com tarefa e sinais simulados. Sem LLM real, sem clone integral, sem alegação de cobertura global nova.

Comando: python -m coverage run --source=pluto.daemon,pluto.heartbeat -m unittest discover -s tests -p 'test_daemon_lifecycle.py' -v
Relatório: python -m coverage report --show-missing

Pendente: CI integral com imports reais, portabilidade, falhas de I/O e atomicidade, recuperação sem duplicar efeito externo, gestão multiprocesso e cancelamento. Não aprovar merge antes de gates e revisão. 
