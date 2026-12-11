# Regressão D2 — especialistas, 11/12/2026

Base 738ba4b. Inspeção de invocar(): except do mascaramento atribuía caso_ext = caso, enviando o caso original ao pool, contrariando D2. Em harness isolado, reproduzidos quatro erros nos três testes/subcasos antes da correção, inclusive tentativa de chamada ao pool com filtro em exceção. Nenhuma chamada externa real.

Correção fail-closed: se mascarar lança exceção ou não devolve str, bloquear invocação e auditar motivo genérico, sem incluir conteúdo do caso ou mensagem da exceção. Caminho válido mantém payload filtrado. Não implica prova de eficácia integral do DLP ou das demais fronteiras de egress; outros chamadores precisam ser auditados separadamente.

Validação local Linux Python 3.13.5, 3/3 em 0,003 s e py_compile aprovado; função original e corrigida conferidas por hash de blob (9cc040833eeee0e4d1fef6b1ca81f0c0333ae06f / 78cee30ebb4c9b96b006e8e23cd50415d4618031). Teste 247d4ec1406dc17f677d3459a3eb769ef7606761. Harness com dependências simuladas; clone integral indisponível por DNS; CI e cobertura global pendentes. Gate 89% intacto.
