# Anteparo

*[Read this in English](README.en.md)*

Calcula a provisão para perda esperada de crédito do jeito que a norma manda:
PD, LGD e EAD, com classificação em estágios, sobreposição prospectiva e
monitoramento. A conta é `ECL = PD × LGD × EAD`; o trabalho está em decidir
**qual PD** entra nela.

**Os números no ar:** [https://fabriciojunio.vercel.app/resultados/anteparo](https://fabriciojunio.vercel.app/resultados/anteparo) · quanto a hipótese de LGD move a provisão, sem precisar rodar nada.

```
python experimentos/01_pipeline_completo.py           # do dado bruto à provisão
python experimentos/02_dimensionalidade_e_justica.py  # dimensão, redução e equidade
python -m pytest testes/ -q                           # 44 testes
```

## O que o sistema responde

| Pergunta | Onde |
|---|---|
| Qual a chance de este contrato não ser pago? | modelo de PD, com três candidatos comparados |
| O risco aumentou desde a originação? | classificação em estágios 1, 2 e 3 |
| Quanto provisionar? | ECL com desconto a valor presente |
| O modelo ainda vale? | KS, Gini, calibração e PSI |
| O modelo é justo? | três medidas de equidade, com a escolhida declarada |
| De quanto a resposta depende das minhas hipóteses? | tabela de sensibilidade |

## A decisão que organiza tudo: o estágio

A IFRS 9 e a Resolução CMN 4.966 não pedem um número de risco. Pedem que a
provisão dependa de o risco ter **aumentado significativamente desde a
originação**, não do nível absoluto. Um contrato que nasceu ruim e continua
igualmente ruim fica no estágio 1; um que nasceu bom e piorou vai para o 2, e a
provisão salta de 12 meses para a vida inteira.

```
estágio 1   risco não aumentou de forma significativa      ECL de 12 meses
estágio 2   aumento significativo, sem evidência de perda   ECL vitalícia
estágio 3   há evidência objetiva de perda                  ECL vitalícia
```

O critério de transferência fica explícito e testado em
`credito/dominio/perda_esperada.py`, e não escondido numa consulta SQL. Ele
exige **duas condições ao mesmo tempo**: aumento relativo da PD (razão de 2x) e
aumento absoluto (5 pontos). Só a razão dispararia a carteira inteira quando a
PD é baixa, porque sair de 0,1% para 0,3% é o triplo e não é aumento
significativo em termos econômicos.

## Resultados medidos

Base: 30.000 clientes de cartão de crédito, Yeh e Lien (2009), UCI. Divisão por
cliente em 60/20/20, com o teste tocado uma única vez.

### O modelo ganha de quanto não ter modelo

| modelo | tipo | KS | Gini | ECE | esperado/observado |
|---|---|---|---|---|---|
| regra de atraso | sem aprendizado de máquina | 0,394 | 0,420 | 0,006 | 1,005 |
| logística com WOE | linear e explicável | 0,435 | 0,562 | 0,010 | 1,014 |
| gradiente impulsionado | caixa-preta | 0,453 | 0,579 | 0,010 | 1,014 |

No teste, o escolhido faz **Gini de 0,542 e KS de 0,401**, com
esperado/observado de **0,991**. O ganho sobre a regra sem modelo é de
**1,51x em Gini**.

A regra sem modelo entra porque é o que uma área de crédito montaria numa
planilha, e porque o Relatório de Economia Bancária do Banco Central mostra que
menos da metade das instituições compara o modelo com uma alternativa simples.
Sem esse número, não dá para dizer que a complexidade se paga.

**O critério de escolha não é o maior Gini.** É o maior Gini **entre os
candidatos com erro de calibração dentro do dobro do melhor**. Discriminação
responde se o modelo ordena; a provisão usa a probabilidade como número, não
como ordem.

### A hipótese pesa mais que o modelo

| hipótese de LGD | provisão total |
|---|---|
| 0,45 | 41.662.789 |
| 0,55 | 48.339.933 |
| 0,65 (base) | 54.755.708 |
| 0,75 | 58.744.606 |
| 0,85 | 60.575.482 |

A provisão varia **1,45x** só mudando a LGD dentro da faixa declarada. A
diferença entre o melhor e o pior modelo de PD não chega perto disso. É o
resultado mais importante do projeto: **discutir qual algoritmo usar enquanto a
LGD é um chute é discutir a parte errada do problema.**

### As variáveis sensíveis saem, e a decisão é medida

| | Gini | AUC |
|---|---|---|
| com sexo, escolaridade e estado civil | 0,5187 | 0,7593 |
| sem elas | 0,5211 | 0,7605 |

Remover custa **−0,0024 de Gini**: o modelo fica marginalmente **melhor** sem
elas. Com custo zero, não existe argumento técnico para manter. Idade fica, por
ter relação econômica direta com renda e ciclo de vida.

E o teste que importa: o escore do modelo **sem** sexo ainda separa sexo com
AUC de 0,485, contra 0,5 que seria independência. Ou seja, nesta base a
informação não volta por procuração. Isso precisava ser medido, não suposto:
remover a variável em geral **não** remove o viés, só o torna mais difícil de
detectar.

### O achado de equidade

| grupo de escolaridade | n | taxa de evento | calibração | AUC |
|---|---|---|---|---|
| 1 | 2.120 | 0,186 | 1,042 | 0,758 |
| 2 | 2.837 | 0,244 | 0,937 | 0,759 |
| 3 | 952 | 0,232 | 0,978 | 0,754 |
| **4** | **91** | **0,033** | **4,596** | **0,417** |

O grupo 4 tem 91 casos e o modelo **superestima o risco dele por um fator de
quase cinco**, com AUC pior que o acaso. Grupo pequeno com calibração ruim é o
tipo de problema que a métrica agregada nunca mostra, e é o achado de equidade
mais importante do modelo.

As três medidas de equidade são incompatíveis entre si **por teorema**, não por
implementação (Kleinberg, Mullainathan e Raghavan, 2016; Chouldechova, 2017).
Por isso o relatório mostra as três e declara qual foi escolhida como critério:
**calibração por grupo**, porque o modelo serve para provisão e não para
concessão, e numa decisão de provisão o que importa é a probabilidade
significar a mesma coisa em todos os grupos.

## Dimensão e perda na redução

**Quantas variáveis cabem.** Com 4.400 inadimplentes no treino e a regra de dez
eventos por variável (Peduzzi et al., 1996), cabem cerca de 440 variáveis. Com
14, há folga. O problema aparece quando entra categoria de alta cardinalidade:

| categorias | colunas com indicadoras | colunas com WOE |
|---|---|---|
| 27 (unidades da federação) | 26 | 1 |
| 5.570 (municípios) | 5.569 | 1 |

Com indicadoras, a maioria dos municípios fica com menos de 30 casos e cada um
vira um parâmetro ajustado a ruído. O WOE agrupa por comportamento em vez de
criar uma coluna por categoria, e é por isso que ele é o padrão da área.

**Quanto se perde ao cortar.** A curva de Gini por número de variáveis está em
`resultados/tabelas/curva_de_reducao.csv`, com o cotovelo a 95% do Gini
completo **declarado antes** de olhar a curva. A tabela de redundância mostra os
pares de variáveis com WOE correlacionado acima de 0,70: valor de informação
**não soma** entre variáveis correlacionadas, e selecionar por IV sem olhar
isso escolhe cinco cópias da mesma informação.

## Vazamento: a conferência é pela origem, não pelo IV

Um IV alto não é sinal de vazamento. Em crédito comportamental, histórico de
atraso tem IV alto por um motivo legítimo: quem atrasou tende a atrasar.
Vazamento é outra coisa, e só se detecta olhando **de onde a variável vem**. Por
isso cada variável tem a origem declarada em
`experimentos/02_dimensionalidade_e_justica.py`, e a conferência é sobre a
janela temporal de cada uma.

## O que este projeto não é

- **não é modelo de concessão nem de precificação.** É de provisão;
- **não permite conclusão sobre carteira brasileira.** A base é de Taiwan, de
  2005. Não existe base pública brasileira de contrato a contrato com
  inadimplência rotulada: o Banco Central publica agregado, e o SCR não é
  aberto. Usar uma base real estrangeira é melhor do que inventar uma
  brasileira, porque dado sintético de crédito tende a ser separável demais e
  faz qualquer modelo parecer bom;
- **o fator prospectivo é declarado, não estimado.** A mecânica de cenários
  está correta e a sensibilidade está medida, mas os multiplicadores não vêm de
  um modelo macro;
- **a LGD é hipótese, não estimativa.** A base não tem recuperação.

Tudo isso está no cartão do modelo, em `resultados/cartao_do_modelo.json`, no
formato de inventário que um banco grande pede, com a seção de revisão
independente marcada como pendente.

## Estrutura

```
credito/dominio/        perda_esperada, discriminacao, justica
credito/aplicacao/      modelo_pd (WOE, baseline, cenarios), dimensionalidade
credito/adaptadores/    uci_credito
experimentos/           01 pipeline, 02 dimensao e justica
testes/                 44 testes
```

O domínio não conhece arquivo, rede nem biblioteca de modelo: ele opera sobre
`numpy` e tipos próprios. Trocar a fonte de dados é escrever outro adaptador.

## Referências conferidas

- IFRS 9, parágrafos 5.5.11 (presunção de 30 dias) e B5.5.17 (informação
  razoável e sustentável sobre o futuro)
- Resolução CMN 4.966/2021
- Yeh, I. C.; Lien, C. H. (2009). *The comparisons of data mining techniques
  for the predictive accuracy of probability of default of credit card
  clients*. Expert Systems with Applications
- Peduzzi, P. et al. (1996). *A simulation study of the number of events per
  variable in logistic regression analysis*. Journal of Clinical Epidemiology
- Kleinberg, J.; Mullainathan, S.; Raghavan, M. (2016). *Inherent trade-offs in
  the fair determination of risk scores*
- Chouldechova, A. (2017). *Fair prediction with disparate impact*
