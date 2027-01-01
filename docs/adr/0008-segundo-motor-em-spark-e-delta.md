# 8. Segundo motor, em Spark e Delta

**Data:** 01/01/2027 · **Situação:** aceita

## Contexto

O DuckDB resolve a base de hoje em uma máquina. Ele deixa de servir em dois casos: quando a carteira não cabe em um computador e quando vários processos precisam gravar na mesma tabela. Nos dois, a mesma regra de negócio teria que rodar em outro lugar, e reescrever a conta é o jeito mais comum de o número mudar sem ninguém notar.

## Decisão

Escrever a transformação também em PySpark, gravando em Delta Lake, e exigir que os dois motores cheguem ao mesmo número. O DuckDB continua sendo o caminho principal.

- **A chave sai do conteúdo** (`xxhash64`), e não de uma numeração. O fato não precisa cruzar com as dimensões, e carregar de novo não muda a chave.
- **Um mês revisado troca só aquele mês** (`replaceWhere`), em uma transação. Acrescentar duplicaria o mês, e regravar tudo custaria os 172.
- **O contrato da entrada é conferido antes de gravar,** e oito conferências de dados rodam depois.
- **As regras em CSV são as mesmas** que o dbt usa. Só a conta está escrita duas vezes.

## Medição

Os dois na mesma máquina do GitHub Actions, com 172 meses e 28.337.094 linhas:

| | Tempo | Em disco |
|---|---|---|
| dbt com DuckDB, tudo | 24 s | 686 MB |
| Spark com Delta, tudo | 181,6 s | 643 MB |
| Spark com Delta, só um mês | 56,6 s | |

Os três marts somam 15.618 linhas, e nenhuma ficou diferente, com folga só para o arredondamento na sexta casa. O registro está em [`resultados/dois-motores.json`](../../resultados/dois-motores.json).

## Consequências

- **Neste tamanho o Spark perde:** leva mais de sete vezes o tempo do DuckDB. Trocar mês a mês também não compensa, porque boa parte dos 56,6 segundos é o motor subindo.
- Mudança de regra passa a ter dois lugares. A comparação no CI reprova quem mudar só um.
- A medição é em uma máquina. Ela não diz nada sobre um cluster de verdade.
- O Spark precisa de Java e, no Windows, só os testes de conta rodam. A gravação em Delta é testada no CI, em Linux.
