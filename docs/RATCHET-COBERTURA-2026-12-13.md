# Ratchet de cobertura — decisão do operador (13/12/2026)

> Encerra o bloqueio da fila #24–#30. Decisão registrada na issue #24:
> a meta de **89% segue mandatória**, mas é alcançada por **degraus
> públicos** em vez de bloquear toda entrega até o nível final.

## A regra

1. O gate do CI (e do release, que reusa o CI) exige o **floor atual**
   — medido no job canônico ubuntu 3.13, mesmo pipeline da suíte.
2. O floor **só sobe, nunca desce**. Subir é commit consciente com
   atualização deste documento — nunca acidente.
3. Na tag **v9.1.0** o floor chega a **89%** — a meta do operador de
   02/12/2026 permanece intacta, só o CAMINHO mudou.

## Escada

| Degrau | Floor | Quando | Estado |
|---|---|---|---|
| 1 | **77%** | 13/12/2026 — merge da fundação (PR #30) | ✅ medido 77,48% |
| 2 | 82% | incremento F1 concluído (cli+app+emailcfg) | ⏳ |
| 3 | 86% | incremento F2 concluído (orchestrator+mcp+tools) | ⏳ |
| 4 | **89%** | **tag v9.1.0** — obrigatório | ⏳ |

## Por que assim

- O gate a 89% com ~68% medido tornou a fila de 7 PRs empilhados um
  **processo infinito**: cada sincronização replicava por 7 branches
  sem nunca mesclar (12+ commits de "sincronizar" em 2 dias).
- Com floor real no gate, o main fica **protegido contra regressão de
  cobertura desde já** — 77% é verdade verificada, não promessa.
- A fundação operacional (heartbeat, journal, daemon, manager — issues
  #25–#29) deixa de ficar presa e começa a ser usada e validada no
  main; a cobertura continua subindo com o trabalho de cada incremento.

## Prova do degrau 1

CI run 48809957425 (branch de integração, commit 6f1d15d + fundação):
`TOTAL 14780 · 3328 miss · 77,48%` — suíte 262/262 + 349 regressões
nos 3 SOs (macos verde após rerun de infraestrutura).
