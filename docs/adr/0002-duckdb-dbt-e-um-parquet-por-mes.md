# 2. DuckDB, dbt e um Parquet por mês

**Data:** 31/12/2026 · **Situação:** aceita

## Contexto

São 172 arquivos CSV de uns 100 MB. Abertos, ocupam 17 GB, e o projeto precisa rodar em um notebook com 6 GB de memória.

## Decisão

Cada mês é lido de dentro do zip, somado sobre duas colunas que o projeto não usa e gravado em Parquet de 4 MB. O dbt monta as camadas em DuckDB, com memória limitada.

## Consequências

- A base bruta cabe em 710 MB, e a analítica em 683 MB.
- Origem do recurso e indexador se perdem na soma. Quem precisar deles muda a lista de chaves e baixa de novo.
- A soma da carteira antes e depois tem que bater, senão o mês é recusado.
- DuckDB aceita um processo de escrita por vez. Serve para análise, não para muitos usuários gravando.
