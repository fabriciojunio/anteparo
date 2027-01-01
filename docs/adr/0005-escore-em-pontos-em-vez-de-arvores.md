# 5. Escore em pontos, mesmo perdendo para as árvores

**Data:** 31/12/2026 · **Situação:** aceita

## Contexto

As árvores de decisão fazem 0,586 de Gini, e o escore faz 0,553. A diferença passa no teste, então não é acaso.

## Decisão

Ficar com o escore. O modelo inteiro são 44 linhas de pontos, a explicação de cada cliente é a própria soma, e cada variável anda em um sentido só: melhorar nunca tira ponto.

## Consequências

- Perde-se 0,033 de Gini, e isso fica escrito na página.
- A página calcula o escore no navegador com a mesma tabela da API.
- Se a tarefa fosse só ordenar uma fila de cobrança, sem explicar nada a ninguém, a escolha deveria ser a outra.
