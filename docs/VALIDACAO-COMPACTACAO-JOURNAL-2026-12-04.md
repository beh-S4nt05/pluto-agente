# Validação da compactação do journal — 04/12/2026

Base PR26 f2300ac60ac9dbfdec01ce58e3162aa07d33ca25. CI 47340471040/job 145066683142: suíte 262/262, regressões 76/76, activity_events 78/78, cobertura global 68,68%, gate 89% reprovado. Inspeção: capacidade de 10.000 linhas rejeita eventos novos e não tinha mecanismo de recuperação de espaço. Reprodução local: capacidade 3, quarta inserção gera JournalFull. A compactação permite nova inserção preservando cada última observação.

## Contrato
compact(through_cursor) é operação explícita de manutenção por consumidor autorizado, não automática. Remove somente eventos até o cursor indicado com sequência inferior a outra já persistida para a mesma origem/atividade; preserva o estado mais recente. Cursor de lacuna persistido; replay anterior ao cursor descartado lança ReplayGap. checkpoint() retorna estado e cursor consistente na mesma transação de leitura. Sequências descartadas não são reinseridas; repetição de eventos mantidos continua idempotente. Sem alterações em produtores ou autoridade. Não registrar payload livre. Não expor API de compactação nesta entrega.

## Evidência
Linux, Python 3.13.5, SQLite local real com arquivos temporários, testes antigos e novos juntos:
python -m coverage run --source=pluto.activity_events -m unittest discover -s tests -v
python -m coverage report --precision=2 --show-missing
7/7 em 0,062 s, 110/110 instruções (100,00% isolado). Cópias locais verificadas por git hash-object: módulo a0434cd594fce7006ede719de9dc0bfaf96ee7c5; novos testes d09bde8d53cc13eb16af33218fd54bcdc7817de6; regressões anteriores 5d0335a2f5937ca7060dd4ba3addf1a631652dac. Sem clone integral (DNS github.com indisponível), sem execução de CI local ou LLM real.

## Limitações e gates
Não há política automática de TTL ou remoção de atividades concluídas: uma linha por atividade e marcador de sequência podem ocupar capacidade; é necessária política de ciclo de vida, arquivamento/tombstones e quotas antes de coleta contínua. Deduplicação global por event_id só vale para registros retidos; produtores confiáveis devem usar IDs opacos únicos, e nunca reutilizar IDs entre atividades. Compactação não garante redução física imediata do arquivo SQLite. Falhas de disco, permissão, migração, backup e concorrência multiprocesso precisam de testes antes da integração. Cursor é confirmação de leitura do consumidor, não confirmação de execução. Gate 89% e CI multiplataforma permanecem obrigatórios; não mesclar automaticamente.
