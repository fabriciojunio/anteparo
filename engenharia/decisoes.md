# Decisões de engenharia

Cada decisão aqui mudou um número do resultado. As que não mudariam nada não
estão escritas.

## 1. O critério de transferência exige duas condições, não uma

**Contexto.** A IFRS 9 pede transferência para o estágio 2 quando há aumento
significativo do risco desde a originação, mas não define "significativo".

**Decisão.** Exigir **razão de PD ≥ 2,0 e aumento absoluto ≥ 5 pontos** ao
mesmo tempo, mais a presunção de 30 dias de atraso como gatilho independente.

**Por quê.** Só a razão dispara a carteira inteira quando a PD é baixa: sair de
0,1% para 0,3% é o triplo e não é aumento significativo em termos econômicos.
Só o delta absoluto nunca dispara em carteira de PD alta. Juntos, o estágio 2
fica interpretável.

**Efeito medido.** Afrouxar a razão de 2,0 para 1,5 move 270 contratos para o
estágio 2 e aumenta a provisão em cerca de 1,1 milhão. O critério não é
detalhe: é uma alavanca de resultado contábil, e por isso fica explícito e
testado em vez de embutido numa consulta.

## 2. O prazo é 24 meses, não 12

**Contexto.** Cartão rotativo não tem prazo contratual.

**Decisão.** Horizonte comportamental de 24 meses, declarado como hipótese.

**Por quê.** A IFRS 9 (B5.5.39) manda usar o período em que a instituição fica
exposta ao risco. E há uma razão técnica que apareceu rodando: **com 12 meses a
PD vitalícia é igual à de 12 meses**, os estágios 1 e 2 passam a dar a mesma
provisão, e a classificação inteira fica sem efeito. O exercício se esvaziava
sem avisar.

## 3. A escolha do modelo não é pelo maior Gini

**Decisão.** Maior Gini **entre os candidatos com ECE dentro do dobro do
melhor**.

**Por quê.** Discriminação responde se o modelo ordena. A provisão usa a
probabilidade como número: um modelo que ordena perfeitamente e erra o nível
por um fator de dois produz provisão errada por um fator de dois. Calibração
desclassifica antes de discriminação decidir.

## 4. A LGD é hipótese declarada, e a sensibilidade é publicada

**Contexto.** A base não tem recuperação, então não há como estimar LGD.

**Decisão.** Faixa declarada de 0,30 a 0,90, centrada em 0,65, modulada pela
utilização do limite; e uma tabela de sensibilidade no resultado principal.

**Por quê.** A alternativa seria fixar um número e não falar sobre ele. A
sensibilidade mostra que **a provisão varia 1,45x dentro da faixa**, o que é
mais do que qualquer diferença entre modelos de PD. Esconder isso tornaria o
resultado principal enganoso.

## 5. As variáveis sensíveis saem, mas a decisão foi medida

**Decisão.** Remover sexo, escolaridade e estado civil; manter idade.

**Por quê.** A medição mostrou que remover custa **−0,0024 de Gini**, ou seja,
o modelo fica marginalmente melhor sem elas. Com custo zero não há argumento
técnico para manter.

**O que também foi medido.** O escore do modelo sem sexo ainda separa sexo com
AUC de 0,485, contra 0,5 de independência. Nesta base a informação não volta por
procuração. Isso precisava ser verificado: remover a variável em geral **não**
remove o viés, e a remoção sem medição é gesto, não engenharia.

## 6. Vazamento se confere pela origem, não pelo valor de informação

**Decisão.** Declarar a origem e a janela temporal de cada variável, e conferir
isso; rotular IV acima de 0,5 como "muito forte, conferir" em vez de
"vazamento".

**Por quê.** A primeira versão rotulava IV alto como suspeita de vazamento, e
marcava `meses_com_atraso_6m` (IV 0,82) e `atraso_maximo_6m` (0,75). As duas
são poder preditivo legítimo: quem atrasou tende a atrasar. Um vazamento sutil
pode ter IV modesto, e um IV alto pode ser legítimo. A magnitude não detecta
vazamento; a origem sim.

## 7. O WOE é ajustado só no treino

**Decisão.** Faixas e pesos da evidência estimados exclusivamente no conjunto
de treino, aplicados aos demais.

**Por quê.** Ajustar as faixas no conjunto inteiro é vazamento, e é um
vazamento que **não aparece na métrica de treino**: ele melhora a métrica de
teste e some. O teste `test_woe_ajusta_so_no_treino_e_aplica_no_teste` existe
para isso.

## 8. O PSI usa as faixas da referência

**Decisão.** As faixas do índice de estabilidade populacional vêm sempre da
população de referência, nunca da atual.

**Por quê.** Recalcular as faixas na população atual faz o PSI dar quase zero
sempre, por construção. É o erro que transforma monitoramento em teatro: não dá
erro nenhum, só esconde exatamente o que deveria detectar.

## 9. A divisão é por cliente, e o teste é tocado uma vez

**Contexto.** A base é um corte transversal com seis meses de histórico e alvo
no mês seguinte, então **não existe divisão temporal de verdade**.

**Decisão.** Divisão por cliente em 60/20/20. A validação escolhe modelo e
limiar; o teste só mede, uma vez.

**Limitação declarada.** O PSI compara treino contra teste, o que é
deslocamento entre amostras e **não** deriva no tempo. Serve para exercitar a
mecânica de monitoramento, não para afirmar que a população mudou. Em produção,
a comparação é entre safras.

## 10. O baseline sem aprendizado de máquina é obrigatório

**Decisão.** A regra de atraso entra como candidato de primeira classe, não
como enfeite.

**Por quê.** É o que uma área de crédito montaria numa planilha, e é
surpreendentemente difícil de bater: ela faz Gini de 0,42 contra 0,54 do modelo
escolhido. Sem esse número, "o modelo tem Gini de 0,54" não significa nada.
