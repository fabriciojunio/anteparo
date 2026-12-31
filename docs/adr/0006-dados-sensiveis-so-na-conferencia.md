# 6. Sexo, idade e escolaridade só na conferência

**Data:** 31/12/2026 · **Situação:** aceita

## Contexto

A base traz sexo, idade, escolaridade e estado civil. Usar esses dados para dar ou negar crédito é discriminação, e tirar a coluna não garante resultado igual entre os grupos.

## Decisão

Deixar as quatro fora do modelo e da API, e usar três delas para comparar os grupos depois: quem é sinalizado, quantos maus são encontrados e se a chance prevista bate.

## Consequências

- O custo foi medido: 0,001 de Gini, com intervalo que inclui zero.
- As três medidas não podem ser iguais ao mesmo tempo quando os grupos têm taxas diferentes. O relatório mostra todas.
- Grupo com 125 clientes e 6 maus não tem conclusão possível, e a ficha diz isso.
