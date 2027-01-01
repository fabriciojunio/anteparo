# Fontes e licenças dos dados

| Fonte | O que é | Licença | Acesso |
|---|---|---|---|
| [SCR.data](https://dadosabertos.bcb.gov.br/dataset/scr_data), Banco Central do Brasil | carteira de crédito agregada, 07/2012 a 10/2026 | [ODbL](https://opendatacommons.org/licenses/odbl/1-0/) | 31/12/2026 |
| [Séries temporais (SGS)](https://dadosabertos.bcb.gov.br/), Banco Central do Brasil | inadimplência oficial, Selic, desemprego, IPCA e dívida das famílias | [ODbL](https://opendatacommons.org/licenses/odbl/1-0/) | 31/12/2026 |
| [Default of Credit Card Clients](https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients), UCI, de I-Cheng Yeh | 30 mil contratos de cartão, Taiwan, 2005 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 31/12/2026 |

## O que está neste repositório

- `testes/dados/bronze/`: recorte de Roraima, 26 meses, derivado do SCR.data, mais as séries. Fica sob ODbL.
- `testes/dados/contratos.csv`: três mil contratos sorteados da base da UCI, sem as linhas duplicadas. Fica sob CC BY 4.0.
- `painel/dados.json`: somas e taxas calculadas das três fontes. A parte do Banco Central fica sob ODbL.

Nenhuma fonte identifica pessoa ou empresa.

Yeh, I. C.; Lien, C. H. (2009). The comparisons of data mining techniques for the predictive accuracy of probability of default of credit card clients. *Expert Systems with Applications*, 36(2), 2473-2480.
