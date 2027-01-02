# Anteparo

*[Leia em português](README.md)*

Brazil's credit portfolio, month by month since 2012, and an engine that calculates how much to set aside for loans that will not be paid. "Anteparo" means a barrier that holds something back.

**[Open the dashboard](https://fabriciojunio.github.io/anteparo/)** (in Portuguese) · Central Bank portfolio up to October 2026

![Anteparo dashboard](docs/imagens/painel.png)

## What the data shows

- **Of every R$ 100 lent to households, R$ 6.34 is more than 90 days late.** It is the highest point since the series began, in July 2012.
- **Rural credit explains 36% of the rise over two years,** with only 14% of household credit.
- **People earning over 20 minimum wages are no longer an exception:** from 2.0% to 6.2%. Without rural credit, the rise would stop at 4.6%.
- **Comparing states by the raw rate is misleading.** With the same mix of products for all, Amapá moves from 14th to 1st place, and Rondônia from 9th to 21st.
- **The rise follows interest rates, not unemployment.** Changes in the policy rate ran about six months ahead of changes in late payments. This is association, not proof of cause.

## How it works

| Part | What it has | Where |
|---|---|---|
| Ingestion | 172 months and 28.3 million rows, with totals checked every month | [`anteparo/adaptadores/banco_central.py`](anteparo/adaptadores/banco_central.py) |
| Transformation | star schema with dbt and DuckDB, and 40 data tests | [`transformacao/`](transformacao) |
| Second engine | the same transformation in PySpark and Delta Lake, compared with the dbt one | [`lago/`](lago) |
| Orchestration | the monthly load as an Airflow DAG, run end to end in CI | [`orquestracao/`](orquestracao) |
| SQL analysis | six questions, with decomposition, standardisation and lags | [`analises/`](analises) |
| Risk | points scorecard, roll rates, stages, scenarios and expected loss, in NumPy | [`anteparo/dominio/`](anteparo/dominio) |
| API | points, reasons and provision per customer, in an unprivileged container | [`anteparo/interface/api.py`](anteparo/interface/api.py) |
| Dashboard | 13 charts with data tables, keyboard, mobile and dark theme | [`painel/`](painel) |

## Scorecard and provision

The Central Bank publishes the portfolio in totals, with no individual loans. The scorecard therefore uses a public dataset with each customer's outcome: 29,965 credit cards from Taiwan, 2005. It proves the method. Its risk level does not apply to Brazil.

| Model | Gini on 7,492 unseen customers | KS |
|---|---|---|
| Rule: today's late payments only | 0.413 | 0.386 |
| **Points scorecard** | **0.553** | **0.422** |
| Gradient-boosted trees | 0.586 | 0.447 |

- **The trees win by 0.033** (interval 0.021 to 0.045). The scorecard stays because the whole table fits on one page and the explanation is the sum itself.
- **Refusing the riskiest 20% avoids 51.3% of the bad payers and costs 11.2% of the good ones.** The default rate of those accepted drops from 22.1% to 13.5%.
- **Sex, age, education and marital status are left out.** Added to the trees, they would give 0.001 of Gini, with an interval that includes zero.
- **The score's probability does not go into the provision.** It covers the next month, and the standard asks for twelve. The one-year probability comes from roll rates: 6.9% for customers up to date and 21.0% for those already late. Swapping one for the other multiplies the provision by 1.9.
- **Provision of 6.1% of the amount lent:** 3.4% in stage 1, 15.3% in stage 2 and 65% in stage 3, following IFRS 9 and Brazil's CMN Resolution 4,966.
- **What matters most is not in the data.** Moving the loss after collection from 65% to 85% raises the provision by 31%.

For the whole country, the six-month forecast is off by 0.33 points on average, against 0.47 for repeating the last value. The interval of the gain runs from zero to 57%, so it may be close to nothing.

## Two engines, the same numbers

The transformation exists in dbt with DuckDB and in PySpark with Delta Lake. On the full dataset, both reach the same values in all 15,618 rows behind the dashboard.

| 28.3 million rows, same machine | Time |
|---|---|
| **dbt with DuckDB** | **24 s** |
| Spark with Delta, full dataset | 181.6 s |
| Spark with Delta, one revised month | 56.6 s |

At this size Spark loses, so DuckDB is the main path. Spark is there for when the data no longer fits on one machine.

## Running it

You need Python 3.11 or newer and 2 GB of free disk space.

```bash
pip install --require-hashes -r requisitos/dev.txt && pip install --no-deps -e .
anteparo carregar        # download the portfolio, the series and the card data
anteparo transformar     # build the database and run the data tests
anteparo treinar         # compare the models and save the chosen one
anteparo provisionar     # provision by stage
```

To try it without downloading anything, use the bundled sample: `anteparo transformar --bronze testes/dados/bronze --estados 1`.

The trained model is included. Start the API with `anteparo servir` or `docker compose up`.

## Tests

```bash
pytest testes --cov          # unit, integration and end to end
pytest testes_lago           # Spark and Delta (needs Java and Linux)
(cd painel && node --test)   # charts and the score calculation in the browser
bash testes/pentest.sh http://127.0.0.1:8000
```

One test builds the database from a real sample and follows it to the API response. Another checks that the figures in the Portuguese README match the generated report.

## Limitations

- The card data comes from another country and from 2005. No figure from the scorecard or the provision describes Brazil.
- The data does not say how much is recovered in collection. The 65% loss is an assumption, which is why the sensitivity is published.
- The portfolio only counts people who owe more than R$ 200 to an institution, and that rule changed in 2016.
- The dashboard is updated by hand. The monthly job only checks whether the source changed.
- This is a study project and must not be used to decide anyone's credit.

## Author

Fabrício Júnio · [GitHub](https://github.com/fabriciojunio) · [LinkedIn](https://www.linkedin.com/in/fabricio-junio-dias)

Code under the [MIT](LICENSE) license. The data has its own licenses: see [DADOS.md](DADOS.md).
