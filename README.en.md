# Anteparo

Calculates the provision for expected credit losses the way the standard requires: PD, LGD and
EAD, with staging, a forward-looking overlay and monitoring. The formula is
`ECL = PD × LGD × EAD`; the work lies in deciding **which PD** goes into it.

**Live numbers:** [https://fabriciojunio.vercel.app/resultados/anteparo](https://fabriciojunio.vercel.app/resultados/anteparo) · how much the LGD assumption moves the provision, without running anything.

```
python experimentos/01_pipeline_completo.py           # from raw data to the provision
python experimentos/02_dimensionalidade_e_justica.py  # dimension, reduction and fairness
python -m pytest testes/ -q                           # 44 tests
```

## What the system answers

| Question | Where |
|---|---|
| How likely is this contract not to be paid? | PD model, with three candidates compared |
| Has the risk increased since origination? | classification into stages 1, 2 and 3 |
| How much to provision? | ECL discounted to present value |
| Is the model still valid? | KS, Gini, calibration and PSI |
| Is the model fair? | three fairness measures, with the chosen one declared |
| How much does the answer depend on my assumptions? | sensitivity table |

## The decision that organises everything: the stage

IFRS 9 and CMN Resolution 4,966 (its Brazilian counterpart) do not ask for a risk number. They
ask for the provision to depend on whether risk has **increased significantly since
origination**, not on its absolute level. A contract that started bad and stays equally bad
remains in stage 1; one that started well and got worse moves to stage 2, and the provision
jumps from 12 months to the whole lifetime.

```
stage 1   risk has not increased significantly              12-month ECL
stage 2   significant increase, no evidence of loss         lifetime ECL
stage 3   there is objective evidence of loss               lifetime ECL
```

The transfer criterion is explicit and tested in `credito/dominio/perda_esperada.py`, not hidden
in an SQL query. It requires **two conditions at once**: a relative increase in PD (a 2x ratio)
and an absolute increase (5 points). The ratio alone would trigger the whole portfolio when PD is
low, because going from 0.1% to 0.3% is triple and is not a significant increase in economic terms.

## Measured results

Dataset: 30,000 credit card customers, Yeh and Lien (2009), UCI. Split by customer into 60/20/20,
with the test set touched only once.

### How much the model beats having no model

| model | type | KS | Gini | ECE | expected/observed |
|---|---|---|---|---|---|
| late payment rule | no machine learning | 0.394 | 0.420 | 0.006 | 1.005 |
| logistic with WOE | linear and explainable | 0.435 | 0.562 | 0.010 | 1.014 |
| gradient boosting | black box | 0.453 | 0.579 | 0.010 | 1.014 |

On the test set, the chosen one reaches a **Gini of 0.542 and a KS of 0.401**, with an
expected/observed ratio of **0.991**. The gain over the rule without a model is **1.51x in Gini**.

The rule without a model is included because it is what a credit department would build in a
spreadsheet, and because the Central Bank's Banking Economy Report shows that fewer than half of
the institutions compare their model with a simple alternative. Without that number, nobody can
say the complexity pays off.

**The selection criterion is not the highest Gini.** It is the highest Gini **among candidates
whose calibration error is within twice the best one**. Discrimination tells whether the model
ranks well; the provision uses the probability as a number, not as a ranking.

### The assumption weighs more than the model

| LGD assumption | total provision |
|---|---|
| 0.45 | 41,662,789 |
| 0.55 | 48,339,933 |
| 0.65 (base) | 54,755,708 |
| 0.75 | 58,744,606 |
| 0.85 | 60,575,482 |

The provision varies by **1.45x** just by changing the LGD within the declared range. The
difference between the best and the worst PD model comes nowhere near that. It is the most
important result of the project: **arguing about which algorithm to use while the LGD is a guess
is arguing about the wrong part of the problem.**

### Sensitive variables go out, and the decision is measured

| | Gini | AUC |
|---|---|---|
| with sex, education and marital status | 0.5187 | 0.7593 |
| without them | 0.5211 | 0.7605 |

Removing them costs **−0.0024 of Gini**: the model is marginally **better** without them. At zero
cost, there is no technical argument for keeping them. Age stays, since it has a direct economic
relation with income and life cycle.

And the test that matters: the score of the model **without** sex still separates sex with an AUC
of 0.485, against 0.5 for independence. In this dataset, then, the information does not come back
by proxy. That had to be measured, not assumed: removing the variable in general does **not**
remove the bias, it only makes it harder to detect.

### The fairness finding

| education group | n | event rate | calibration | AUC |
|---|---|---|---|---|
| 1 | 2,120 | 0.186 | 1.042 | 0.758 |
| 2 | 2,837 | 0.244 | 0.937 | 0.759 |
| 3 | 952 | 0.232 | 0.978 | 0.754 |
| **4** | **91** | **0.033** | **4.596** | **0.417** |

Group 4 has 91 cases and the model **overestimates its risk by a factor of almost five**, with an
AUC worse than chance. A small group with poor calibration is the kind of problem an aggregate
metric never shows, and it is the model's most important fairness finding.

The three fairness measures are mutually incompatible **by theorem**, not by implementation
(Kleinberg, Mullainathan and Raghavan, 2016; Chouldechova, 2017). That is why the report shows all
three and declares which one was chosen as the criterion: **calibration by group**, because the
model is used for provisioning, not for granting credit, and in a provisioning decision what
matters is that the probability means the same thing in every group.

## Dimension and loss in reduction

**How many variables fit.** With 4,400 defaulters in training and the rule of ten events per
variable (Peduzzi et al., 1996), about 440 variables fit. With 14, there is room to spare. The
problem appears when a high-cardinality category comes in:

| categories | columns with dummies | columns with WOE |
|---|---|---|
| 27 (Brazilian states) | 26 | 1 |
| 5,570 (municipalities) | 5,569 | 1 |

With dummies, most municipalities have fewer than 30 cases and each becomes a parameter fitted to
noise. WOE groups by behaviour instead of creating one column per category, which is why it is the
standard in the field.

**How much is lost by cutting.** The curve of Gini by number of variables is in
`resultados/tabelas/curva_de_reducao.csv`, with the elbow at 95% of the full Gini **declared
before** looking at the curve. The redundancy table shows the pairs of variables with WOE
correlation above 0.70: information value **does not add up** across correlated variables, and
selecting by IV without looking at that picks five copies of the same information.

## Leakage: the check is on origin, not on IV

A high IV is not a sign of leakage. In behavioural credit, payment history has a high IV for a
legitimate reason: people who paid late tend to pay late. Leakage is something else, and it can
only be detected by looking at **where the variable comes from**. That is why every variable has
its origin declared in `experimentos/02_dimensionalidade_e_justica.py`, and the check is on the
time window of each one.

## What this project is not

- **it is not a credit granting or pricing model.** It is a provisioning model;
- **it allows no conclusion about Brazilian portfolios.** The dataset is from Taiwan, 2005. There
  is no public Brazilian contract-level dataset with labelled default: the Central Bank publishes
  aggregates, and the SCR is not open. Using a real foreign dataset is better than inventing a
  Brazilian one, because synthetic credit data tends to be too separable and makes any model look
  good;
- **the forward-looking factor is declared, not estimated.** The scenario mechanics are correct and
  the sensitivity is measured, but the multipliers do not come from a macro model;
- **the LGD is an assumption, not an estimate.** The dataset has no recoveries.

All of this is in the model card, in `resultados/cartao_do_modelo.json`, in the inventory format a
large bank requires, with the independent review section marked as pending.

## Structure

```
credito/dominio/        perda_esperada, discriminacao, justica
credito/aplicacao/      modelo_pd (WOE, baseline, cenarios), dimensionalidade
credito/adaptadores/    uci_credito
experimentos/           01 pipeline, 02 dimension and fairness
testes/                 44 tests
```

The domain knows no file, network or modelling library: it works on `numpy` and its own types.
Changing the data source means writing another adapter.

## Checked references

- IFRS 9, paragraphs 5.5.11 (30-day presumption) and B5.5.17 (reasonable and supportable
  information about the future)
- CMN Resolution 4,966/2021
- Yeh, I. C.; Lien, C. H. (2009). *The comparisons of data mining techniques
  for the predictive accuracy of probability of default of credit card
  clients*. Expert Systems with Applications
- Peduzzi, P. et al. (1996). *A simulation study of the number of events per
  variable in logistic regression analysis*. Journal of Clinical Epidemiology
- Kleinberg, J.; Mullainathan, S.; Raghavan, M. (2016). *Inherent trade-offs in
  the fair determination of risk scores*
- Chouldechova, A. (2017). *Fair prediction with disparate impact*
