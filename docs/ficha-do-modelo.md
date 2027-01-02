# Ficha do modelo

| | |
|---|---|
| **Tarefa** | pontuar a chance de um cliente de cartão não pagar no mês seguinte |
| **Tipo** | escore em pontos: faixas com peso da evidência e regressão logística |
| **Variáveis** | 9, todas de comportamento do próprio cartão |
| **Dados** | 29.965 contratos de Taiwan, 2005, da UCI (30.000 menos 35 linhas repetidas) |
| **Treino e medição** | 22.473 clientes no treino, 7.492 lacrados e usados uma vez |
| **Escala** | 600 pontos valem 20 bons para 1 mau, e cada 40 pontos dobram essa razão |
| **Arquivo** | JSON com SHA-256, sem pickle |

## Uso indicado

Estudar e mostrar o método inteiro, do escore até a provisão, com cada conta aberta.

## Uso não indicado

- Decidir crédito, limite ou cobrança de qualquer pessoa.
- Estimar risco ou provisão no Brasil. O país, a época e o produto são outros.

## Desempenho nos clientes lacrados

| Modelo | Gini | KS | Brier | Previsto dividido pelo observado |
|---|---|---|---|---|
| Regra: só o atraso de hoje | 0,413 | 0,386 | 0,141 | 1,01 |
| **Escore em pontos** | **0,553** | **0,422** | **0,135** | **1,01** |
| Árvores de decisão | 0,586 | 0,447 | 0,132 | 1,01 |
| Árvores com sexo, idade, escolaridade e estado civil | 0,587 | 0,450 | 0,131 | 1,01 |

Diferenças medidas nos mesmos clientes, com mil reamostragens:

- Escore menos regra: 0,140 (0,123 a 0,158).
- Árvores menos escore: 0,033 (0,021 a 0,045). A diferença é real e é o preço de ter uma tabela que se lê.
- Dados sensíveis: 0,001 (−0,003 a 0,005). Não há ganho que justifique o uso.

## Quanto custa dizer não

O Gini diz se a fila está em ordem. Quem decide precisa saber o que acontece ao recusar o fim dela. Medido nos 7.492 clientes lacrados:

| Recusar | Maus pagadores evitados | Bons pagadores recusados | Inadimplência de quem entra |
|---|---|---|---|
| ninguém | 0% | 0% | 22,1% |
| os 10% piores | 32,5% | 3,8% | 16,6% |
| **os 20% piores** | **51,3%** | **11,2%** | **13,5%** |
| os 30% piores | 62,8% | 20,7% | 11,8% |

Passar de 20% para 30% evita mais 11,5 pontos dos maus e recusa mais 9,5 pontos dos bons. O ponto certo depende de quanto se perde com um e se ganha com o outro, e essa base não traz nenhum dos dois valores. Por isso a tabela para aqui e não aponta um corte ideal.

## Da chance de um mês para a de doze

A base traz um mês de desfecho. A norma pede doze meses e 90 dias de atraso. O nível vem da matriz de migração entre faixas de atraso, e o escore só ordena os clientes dentro de cada faixa.

| Situação hoje | Chance de chegar a 90 dias em um ano (intervalo de 95%) |
|---|---|
| Em dia | 6,9% (6,4% a 7,4%) |
| Em atraso | 21,0% (19,7% a 22,3%) |

**A matriz errou para baixo quando foi conferida.** Aplicada a dois meses que não entraram na conta, ela previu menos do que aconteceu:

| Situação | Previsto | Aconteceu |
|---|---|---|
| Em dia | 0,19% | 0,48% |
| Em atraso | 8,1% | 11,2% |

A causa é que a carteira piorou no meio do caminho. A cada mês, de quem estava em dia, passaram a atrasar 3,2%, 4,7%, 6,1% e 5,8%. A matriz foi estimada nas duas primeiras passagens e conferida nas duas seguintes. Ela supõe que o futuro repete a média do passado, então a provisão desta carteira tende a sair baixa.

O último mês fica fora da conta. Ali o código "um mês de atraso" aparece 3.667 vezes, contra 34 nos cinco meses anteriores, o que é mudança de anotação e não de risco.

**A migração tem memória.** De quem está em dia hoje, piora mais quem também estava em dia no mês passado (5,6%) do que quem acabou de regularizar (2,9%). A matriz supõe que só a faixa de hoje importa.

## Justiça entre grupos

O escore não recebe sexo, idade, escolaridade nem estado civil. A conferência compara os grupos mesmo assim, porque retirar a coluna não garante resultado igual.

| Medida | Sexo | Idade | Escolaridade |
|---|---|---|---|
| Menor razão entre os que passam (mínimo de 0,80) | 0,97 | 0,94 | 0,80 |
| Maior distância entre os maus encontrados | 2 pontos | 4 pontos | 55 pontos |

- **Escolaridade "outra" é caso sem solução aqui.** São 125 clientes e 6 maus. O modelo prevê três vezes o que aconteceu e não ordena o grupo. Com tão poucos casos, a resposta correta é não usar o escore nele.
- Quem tem 50 anos ou mais deixou de pagar 10% acima do previsto. Quem tem de 30 a 39, 8% abaixo.

## Provisão

- Três suposições não vêm da base: perda de 65% depois da cobrança, 24 meses de exposição e juros de 18% ao ano.
- Mudar a perda para 45% ou 85% move a provisão em 31% para cada lado. Supor que ninguém usa o limite livre antes de parar de pagar tira 32%.
- Os cenários saem da história da inadimplência oficial do Brasil, e não de opinião: favorável 0,85, base 0,99 e adverso 1,23 vezes o nível de hoje. Aplicar a oscilação brasileira a uma carteira de Taiwan demonstra o método e nada mais.

## Previsão para o país

Seis meses à frente, com dados só até a data de cada previsão, em 95 meses. Erro médio de 0,33 ponto, contra 0,47 de repetir o último valor. O ganho é de 28%, com intervalo de zero a 57%. Na alta de 2025 e 2026, a previsão ficou abaixo do real.

## Manutenção

`anteparo monitorar clientes.csv` compara clientes novos com o treino pelo PSI e sai com código 2 quando algo passa de 0,25. O modelo novo só entra se ganhar do atual nos mesmos clientes.
