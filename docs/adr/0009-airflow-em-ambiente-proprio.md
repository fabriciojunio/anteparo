# 9. Airflow em ambiente próprio

**Data:** 01/01/2027 · **Situação:** aceita

## Contexto

A carga do mês tem ordem: baixar, transformar nos dois motores, comparar e só então gerar o painel. O Airflow fixa dezenas de versões, e várias brigam com as do dbt e do Spark.

## Decisão

O Airflow vive em um ambiente e o projeto em outro. A DAG só chama a linha de comando do projeto, sem importar nada dele. Os dois motores rodam ao mesmo tempo, e o painel depende da comparação.

- Repete três vezes, com espera crescente, porque a origem é um site público.
- Uma execução por vez, porque o DuckDB aceita um processo de escrita.
- Parâmetros com formato fechado, já que entram em um comando.

## Consequências

- O mesmo comando roda na mão, no CI e no Airflow.
- O CI executa a DAG inteira com a amostra real e confere o painel que saiu dela.
- Não há servidor de Airflow no ar. A conferência mensal é feita pelo GitHub Actions, que é de graça.
