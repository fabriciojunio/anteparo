# Dicionário de dados

Fonte principal: [SCR.data](https://dadosabertos.bcb.gov.br/dataset/scr_data) do Banco Central, de 07/2012 a 10/2026. Valores em reais da época, sem correção.

## Modelo estrela

```mermaid
erDiagram
  fato_carteira }o--|| dim_tempo : "no mês"
  fato_carteira }o--|| dim_produto : ""
  fato_carteira }o--|| dim_tomador : ""
  fato_carteira }o--|| dim_segmento : "emprestado por"
```

| Tabela | Uma linha é | Linhas |
|---|---|---|
| `ouro.fato_carteira` | um mês, estado, tipo de instituição, subproduto e perfil | 28.337.068 |
| `ouro.dim_produto` | um subproduto, com a família de crédito | 72 |
| `ouro.dim_tomador` | cliente, porte ou renda, e ocupação ou setor | 181 |
| `ouro.dim_segmento` | um tipo de instituição | 8 |
| `ouro.dim_tempo` | um mês | 172 |
| `marts.mart_panorama_mes` | mês e tipo de cliente | 516 |
| `marts.mart_produto_mes` | mês, tipo de cliente e família de produto | 5.814 |
| `marts.mart_uf_mes` | mês, estado e tipo de cliente | 9.288 |
| `marts.mart_perfil` | outubro de cada ano, renda, ocupação e família de produto | 16.490 |
| `marts.mart_decomposicao` | mês, tipo de cliente e família de produto | 5.429 |
| `marts.mart_economia_mes` | mês, com as séries oficiais lado a lado | 180 |

## Campos que costumam ser lidos errado

| Campo | Cuidado |
|---|---|
| `inadimplencia` | o saldo inteiro das operações com parcela vencida há mais de 90 dias, dividido pela carteira. Não é a parte de pessoas que atrasam |
| `parcelas_vencidas_15_a_90` | só as parcelas vencidas, não o saldo da operação. Não some com `carteira_inadimplente` |
| `ativo_problematico` | a regra mudou em 01/2025. Antes era estimativa do Banco Central, depois é a marcação de cada banco. Não compare os dois lados |
| `carteira_ativa` | até 05/2016 só entrava quem devia mais de R$ 1.000 na instituição. Depois, R$ 200. O salto daquele mês é regra, não crédito novo |
| `renda` | declarada à instituição, em salários mínimos da época. Quem não tem renda informada fica fora das comparações |
| `inadimplencia_ajustada` | taxa que o estado teria com a mesma mistura de produtos do país. Produto que não existe no estado entra com a taxa nacional |
| `efeito_taxa`, `efeito_mistura` | somam a variação de 12 meses. O primeiro é o produto pagar pior, o segundo é a carteira mudar de produto |
| `produto` | agrupamento do projeto, em `transformacao/seeds/produtos.csv`. O Banco Central publica só modalidade e submodalidade |

A inadimplência calculada aqui difere um pouco da divulgada pelo Banco Central, que usa outro documento contábil. Um teste avisa se a distância passar de 1,5 ponto.

## Séries oficiais

| Código | Nome |
|---|---|
| 21082, 21084, 21083 | inadimplência total, das famílias e das empresas |
| 21112 | inadimplência das famílias, só com juros livres |
| 4189 | Selic acumulada no mês, ao ano |
| 24369 | desemprego |
| 433 | IPCA do mês |
| 29037, 29034 | endividamento e comprometimento de renda das famílias |

## Contratos de cartão

Base da UCI, com nomes trocados em `anteparo/adaptadores/contratos.py`. Dois cuidados: `PAY_0` é o mês mais recente e `PAY_6` o mais antigo, e o código de um mês de atraso quase não aparece antes do último mês.
