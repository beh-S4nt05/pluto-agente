# Auditoria dos PRs pendentes — 06/12/2026

## Evidências anteriores à alteração
Main d41052ba75e8e190ccff7bbde2c18438dcad55c9: CI 47667815733 aprovado 4/4, gate histórico 66%, ainda não equivale ao requisito de 89%. PRs 21, 22, 23 mesclados. PRs 24–30 drafts.
| PR | Run | Resultado |
|---|---|---|
|24|47156820457|262 + 68 aprovados; global 68,43%|
|25|47157179734|262 + 71 aprovados no Linux 3.13; global 68,50%; macOS cancelado|
|26|47340471040|262 + 76 aprovados; global 68,68%|
|27|47659881876|262 + 73 aprovados; global 68,98%; daemon 94,51%|
|28|47434373391|262 + 78 aprovados; global 68,72%|
|29|47434835889|262 + 77 aprovados; global 68,68%|
|30|47660248863|262 + 92 aprovados; global 69,54%; demais três jobs aprovados|
Os runs recentes reprovam o gate de cobertura; falhas de lint/indentação antigas do PR27 já corrigidas e revalidadas no CI. Histórico de checks por SHA não é apagado. Nenhum resultado de CI foi alterado artificialmente.

## Reconciliação
Comparação de árvores completas (base 760269e, main d41052b e PR30 75cacf5): seis arquivos alterados na main idênticos na consolidação; única divergência concorrente em ci.yml. Descoberta integral preserva as regressões e gate exato de 89%. Commit ad7b90e com dois pais e árvore reconciliada; atualização fast-forward da branch de integração, PR30 redirecionado para main. Nenhuma escrita na main; PRs originais preservados para rastreabilidade.

## Correções e testes
Supervisor: teste antes da correção reproduziu dois resultados contraditórios quando notify.push lançou OSError (7/8 aprovados). Separada notificação da tentativa de reinício, registrada classe do erro sem mensagem de exceção no aviso, expoente limitado ao teto do backoff. Novos testes de ciclo, backoff, liveness e STT. Commit 7d6b253. Metrics: reproduzido AttributeError com JSON válido não objeto (2/3 aprovados); rejeição de registro inválido e métricas não numéricas/não finitas/negativas, sem converter em zero; testes de poda e I/O. Commit 3ec0515.

Ambiente local Python 3.13.5/Linux; fonte original verificada por hash Git. Cópias integrais de supervisor.py, stt.py e metrics.py conferidas; módulo local pluto/__init__ e dependências MCP/notify/activity substituídos por stubs no harness; testes usam mocks e arquivos temporários. Sem serviços externos reais, sem clone integral (DNS github.com indisponível), Ruff local indisponível. Compilação py_compile dos arquivos alterados aprovada. Comando:
    python -m coverage run --source=pluto.metrics,pluto.supervisor,pluto.stt -m unittest discover -s tests -v
    python -m coverage report --precision=2 --show-missing
12/12 em 0,018s; métricas 62/62, STT 33/33, supervisor 73/73; total isolado 168/168. Blobs remotos conferidos contra os locais: supervisor d699d7d588e7e0b9bc4ba2b54402f47e6dedbcd9; teste 3ed6959e0ad1a223f155c594a3170c1d4956cbc8; métricas c7f02505c4d62809805ca4f205d65cb3cf45d565; teste 166a118694936f4efb67cd04f424451676a52746. Cobertura global nova não medida; CI completo pendente.

## Bloqueio de cobertura
PR30 anterior: 14.720 instruções, 4.484 descobertas, 10.236 cobertas. Para 89% seriam necessárias 13.101 cobertas (+2.865 se denominador invariável). Priorizar testes de comportamento e falhas, não execução artificial de linhas. Maiores déficits absolutos: cli 593; server/app 480; manager 184; emailcfg 181; tools 155; mcp_client 146; scheduler 146; orchestrator 127; skills 124; tui 120; ollama_client 113; selftest 107; agendacfg 105; omniroute 101. Medir novamente após CI. Não diminuir threshold, excluir módulos, ignorar falhas ou usar continue-on-error. PR30 é candidato único de integração; não fechar os PRs predecessores nem mesclar antes da revisão e gates. Sem validação real de MCP/Whisper nesta rodada.
