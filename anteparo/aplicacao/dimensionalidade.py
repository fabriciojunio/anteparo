"""Dimensionalidade e perda de informacao na reducao.

A maldicao da dimensionalidade em credito aparece de duas formas que se
confundem, e as duas custam caro:

1. **muitas variaveis** para o numero de eventos. A regra pratica em modelagem
   de risco e de **dez a vinte eventos por variavel** (Peduzzi et al., 1996):
   abaixo disso o coeficiente fica instavel e o modelo decora. Com 6.600
   inadimplentes no treino e 20 variaveis, ha folga; com 200 variaveis, nao
   haveria, e o modelo pareceria otimo no treino;
2. **categoria de alta cardinalidade**. Codificar CEP, CNAE ou municipio em
   variaveis indicadoras explode a dimensao e cria categorias com dois ou tres
   casos, cada uma virando um parametro ajustado a ruido. O WOE resolve isso
   agrupando por comportamento em vez de criar uma coluna por categoria, e e
   por isso que ele e o padrao da area e nao so um costume.

Sobre reducao, a pergunta util nao e se da para reduzir, e sim **quanto se
perde** ao reduzir. Cortar variavel sem medir a perda e tao arbitrario quanto
manter todas. Aqui isso e medido de tres formas:

- **curva de perda por numero de variaveis**: Gini e KS do modelo com as k
  variaveis de maior valor de informacao, para k de 1 ao total;
- **cotovelo declarado**: o menor k que mantem uma fracao fixada do Gini
  completo, escolhido antes de olhar o resultado;
- **redundancia**: quanto do valor de informacao das k variaveis e repetido,
  medido pela correlacao entre os WOE. Valor de informacao alto em duas
  variaveis correlacionadas nao soma, e somar e o erro que faz a lista de
  variaveis parecer mais rica do que e.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class RegraDeEventosPorVariavel:
    """Quantos eventos sao necessarios por variavel para o ajuste ser estavel."""

    minimo: int = 10
    confortavel: int = 20

    def avaliar(self, n_eventos: int, n_variaveis: int) -> dict:
        epv = n_eventos / max(n_variaveis, 1)
        if epv >= self.confortavel:
            leitura = "confortavel"
        elif epv >= self.minimo:
            leitura = "aceitavel"
        else:
            leitura = "insuficiente: o coeficiente fica instavel"
        return {
            "n_eventos": int(n_eventos),
            "n_variaveis": int(n_variaveis),
            "eventos_por_variavel": float(epv),
            "leitura": leitura,
            "variaveis_maximas_no_minimo": int(n_eventos / self.minimo),
            "referencia": "Peduzzi et al. (1996), J Clin Epidemiol",
        }


def curva_de_reducao(
    x: pd.DataFrame,
    y: np.ndarray,
    x_teste: pd.DataFrame,
    y_teste: np.ndarray,
    ordem_das_variaveis: list[str],
    ajustar_e_prever,
) -> pd.DataFrame:
    """Gini e KS com as k primeiras variaveis, para k de 1 ao total.

    `ajustar_e_prever(x_tr, y_tr, x_te) -> p_te` e injetado, para que a curva
    sirva a qualquer modelo sem este modulo conhecer nenhum.
    """
    from anteparo.dominio.discriminacao import discriminacao

    linhas = []
    for k in range(1, len(ordem_das_variaveis) + 1):
        cols = ordem_das_variaveis[:k]
        p = ajustar_e_prever(x[cols], y, x_teste[cols])
        d = discriminacao(y_teste, p)
        linhas.append(
            {
                "n_variaveis": k,
                "variavel_acrescentada": cols[-1],
                "gini": d.gini,
                "ks": d.ks,
                "auc": d.auc,
            }
        )
    df = pd.DataFrame(linhas)
    completo = df["gini"].iloc[-1]
    df["fracao_do_gini_completo"] = df["gini"] / completo
    df["perda_relativa"] = 1.0 - df["fracao_do_gini_completo"]
    # ganho marginal: o que cada variavel nova acrescenta de fato
    df["ganho_marginal_gini"] = df["gini"].diff().fillna(df["gini"])
    return df


def cotovelo(curva: pd.DataFrame, fracao_minima: float = 0.95) -> dict:
    """Menor numero de variaveis que mantem a fracao fixada do Gini completo.

    A fracao e escolhida ANTES de olhar a curva. Escolher depois e desenhar o
    alvo em volta da flecha.
    """
    ok = curva[curva["fracao_do_gini_completo"] >= fracao_minima]
    # Sem nenhum ponto atingindo a fracao exigida, vale o ultimo da curva, que
    # e o modelo completo: e o unico que nao perde nada por reducao.
    linha = curva.iloc[-1] if ok.empty else ok.iloc[0]
    return {
        "fracao_minima_exigida": fracao_minima,
        "n_variaveis": int(linha["n_variaveis"]),
        "gini": float(linha["gini"]),
        "fracao_do_gini_completo": float(linha["fracao_do_gini_completo"]),
        "perda_relativa": float(linha["perda_relativa"]),
        "variaveis_descartadas": int(curva["n_variaveis"].max() - linha["n_variaveis"]),
    }


def redundancia(x_woe: pd.DataFrame, iv: dict[str, float]) -> pd.DataFrame:
    """Pares de variaveis com WOE muito correlacionado.

    Valor de informacao nao soma entre variaveis correlacionadas. Uma lista com
    cinco variaveis de IV 0,3 que medem a mesma coisa nao vale 1,5 de IV: vale
    pouco mais que 0,3. Sem esta tabela, a selecao por IV escolhe cinco copias
    da mesma informacao e descarta a variavel que traria algo novo.
    """
    corr = x_woe.corr().abs()
    pares = []
    cols = list(x_woe.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            r = float(corr.iloc[i, j])
            if r >= 0.70:
                a, b = cols[i], cols[j]
                pares.append(
                    {
                        "variavel_a": a,
                        "variavel_b": b,
                        "correlacao_absoluta": r,
                        "iv_a": iv.get(a, float("nan")),
                        "iv_b": iv.get(b, float("nan")),
                        "sugestao": a if iv.get(a, 0) >= iv.get(b, 0) else b,
                    }
                )
    return pd.DataFrame(pares).sort_values(
        "correlacao_absoluta", ascending=False
    ) if pares else pd.DataFrame(
        columns=["variavel_a", "variavel_b", "correlacao_absoluta",
                 "iv_a", "iv_b", "sugestao"]
    )


def custo_da_cardinalidade(
    n_categorias: list[int], n_amostras: int
) -> pd.DataFrame:
    """O que acontece com a dimensao ao codificar categoria em indicadoras.

    Tabela didatica que entra no relatorio para mostrar, com numero, por que o
    WOE substitui a codificacao um-contra-todos em credito.
    """
    linhas = []
    for c in n_categorias:
        colunas_indicadoras = c - 1
        linhas.append(
            {
                "categorias": c,
                "colunas_com_indicadoras": colunas_indicadoras,
                "colunas_com_woe": 1,
                "amostras_por_coluna_indicadora": n_amostras / max(colunas_indicadoras, 1),
                "categorias_com_menos_de_30_casos_esperadas": max(
                    0, int(c - n_amostras / 30)
                ),
            }
        )
    return pd.DataFrame(linhas)
