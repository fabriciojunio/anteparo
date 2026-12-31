"""Ajuste do escore e comparação com o mais simples e com o mais complexo.

Três candidatos respondem à mesma pergunta, quem atrasa no mês seguinte:

    regra      a taxa histórica da faixa de atraso atual, o que cabe em planilha
    escore     regressão sobre evidência por faixa, em pontos
    árvores    gradient boosting, para saber quanto a leitura fácil custa

Um quarto dos clientes fica lacrado até o fim. Tudo que é escolha acontece nos
outros três quartos, por validação cruzada repetida.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold, train_test_split

from ..dominio.discriminacao import calibracao, discriminacao
from ..dominio.escore import Escore, cortar

SEMENTE = 7
INFORMACAO_MINIMA = 0.02


def colunas(x: pd.DataFrame, linhas: np.ndarray | slice = slice(None)) -> dict[str, np.ndarray]:
    return {n: x[n].to_numpy(dtype=float)[linhas] for n in x}


def ajustar_escore(x: pd.DataFrame, y: np.ndarray) -> Escore:
    """Ajusta e retira, uma a uma, as variáveis que entram com sinal trocado.

    Peso positivo sobre a evidência quer dizer que a faixa melhor perde pontos.
    Acontece quando duas variáveis contam a mesma história e uma corrige a outra.
    O modelo até acerta, mas a explicação ao cliente sairia ao contrário.
    """
    variaveis = [v for v in (cortar(n, x[n].to_numpy(), y) for n in x) if v.cortes]
    variaveis = [v for v in variaveis if v.valor_de_informacao >= INFORMACAO_MINIMA]
    if not variaveis:
        raise ValueError("nenhuma variável tem informação sobre o desfecho")
    while True:
        w = np.column_stack([v.evidencia(x[v.nome].to_numpy()) for v in variaveis])
        ajuste = LogisticRegression(C=1.0, max_iter=1000).fit(w, y)
        pesos = ajuste.coef_[0]
        if (pesos < 0).all() or len(variaveis) == 1:
            break
        variaveis.pop(int(np.argmax(pesos)))
    return Escore(tuple(variaveis), tuple(map(float, pesos)), float(ajuste.intercept_[0]))


def prever_regra(atraso: np.ndarray, y: np.ndarray, novo: np.ndarray) -> np.ndarray:
    """Taxa de cada nível de atraso no treino. Três meses ou mais ficam juntos."""
    a, b = np.minimum(atraso, 3), np.minimum(novo, 3)
    taxa = {v: y[a == v].mean() for v in np.unique(a)}
    return np.array([taxa.get(v, y.mean()) for v in b])


def ajustar_arvores(x: pd.DataFrame, y: np.ndarray) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        learning_rate=0.05,
        max_leaf_nodes=15,
        min_samples_leaf=100,
        l2_regularization=1.0,
        max_iter=200,
        random_state=SEMENTE,
    ).fit(x, y)


def prever_todos(
    x: pd.DataFrame, y: np.ndarray, com_sensiveis: pd.DataFrame, treino: np.ndarray, teste: np.ndarray
) -> dict[str, np.ndarray]:
    xt, yt, xs = x.iloc[treino], y[treino], x.iloc[teste]
    s = com_sensiveis
    return {
        "regra": prever_regra(xt["atraso_atual"].to_numpy(), yt, xs["atraso_atual"].to_numpy()),
        "escore": ajustar_escore(xt, yt).chance(colunas(xs)),
        "árvores": ajustar_arvores(xt, yt).predict_proba(xs)[:, 1],
        "árvores com dados sensíveis": ajustar_arvores(s.iloc[treino], yt).predict_proba(
            s.iloc[teste]
        )[:, 1],
    }


def validar(
    x: pd.DataFrame, y: np.ndarray, com_sensiveis: pd.DataFrame, dobras: int = 5, vezes: int = 4
) -> pd.DataFrame:
    """Gini de cada candidato em cada dobra, uma linha por dobra."""
    corte = RepeatedStratifiedKFold(n_splits=dobras, n_repeats=vezes, random_state=SEMENTE)
    linhas = []
    for treino, teste in corte.split(x, y):
        previsto = prever_todos(x, y, com_sensiveis, treino, teste)
        linhas.append({n: discriminacao(y[teste], p).gini for n, p in previsto.items()})
    return pd.DataFrame(linhas)


def diferenca_de_gini(
    y: np.ndarray, a: np.ndarray, b: np.ndarray, rodadas: int = 1000
) -> tuple[float, float, float]:
    """Gini de `a` menos o de `b`, com intervalo de 95% por sorteio de clientes."""
    rng = np.random.default_rng(SEMENTE)
    n = len(y)
    dif = []
    for _ in range(rodadas):
        i = rng.integers(0, n, n)
        dif.append(discriminacao(y[i], a[i]).gini - discriminacao(y[i], b[i]).gini)
    menor, maior = np.percentile(dif, [2.5, 97.5])
    ponto = discriminacao(y, a).gini - discriminacao(y, b).gini
    return float(ponto), float(menor), float(maior)


@dataclass(frozen=True)
class Resultado:
    escore: Escore
    treino: np.ndarray
    lacrado: np.ndarray
    previsto: dict[str, np.ndarray]
    dobras: pd.DataFrame

    def comparar(self, y: np.ndarray, rodadas: int = 1000) -> dict:
        real = y[self.lacrado]
        candidatos = {}
        for nome, p in self.previsto.items():
            d, c = discriminacao(real, p), calibracao(real, p)
            candidatos[nome] = {
                "gini": d.gini,
                "ks": d.ks,
                "gini_na_validacao": float(self.dobras[nome].mean()),
                "desvio_na_validacao": float(self.dobras[nome].std(ddof=1)),
                "brier": c.brier,
                "erro_de_calibracao": c.erro,
                "previsto_sobre_observado": c.previsto_sobre_observado,
            }
        pares = {
            "escore menos regra": ("escore", "regra"),
            "árvores menos escore": ("árvores", "escore"),
            "ganho dos dados sensíveis": ("árvores com dados sensíveis", "árvores"),
        }
        return {
            "clientes_no_treino": len(self.treino),
            "clientes_lacrados": len(self.lacrado),
            "candidatos": candidatos,
            "diferencas": {
                nome: dict(
                    zip(
                        ("gini", "menor", "maior"),
                        diferenca_de_gini(real, self.previsto[a], self.previsto[b], rodadas),
                        strict=True,
                    )
                )
                for nome, (a, b) in pares.items()
            },
        }


def treinar(
    x: pd.DataFrame, y: np.ndarray, com_sensiveis: pd.DataFrame, dobras: int = 5, vezes: int = 4
) -> Resultado:
    treino, lacrado = train_test_split(
        np.arange(len(y)), test_size=0.25, stratify=y, random_state=SEMENTE
    )
    s = com_sensiveis
    validacao = validar(x.iloc[treino], y[treino], s.iloc[treino], dobras, vezes)
    previsto = prever_todos(x, y, s, treino, lacrado)
    return Resultado(ajustar_escore(x.iloc[treino], y[treino]), treino, lacrado, previsto, validacao)
