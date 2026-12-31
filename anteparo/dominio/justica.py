"""Avaliacao de equidade do modelo, por grupo protegido.

Existe porque o pilar de **IA justa** do dossie de IA confiavel exige medir, e
porque o inventario de modelos de banco grande pede a secao de justica
preenchida, nao em branco.

A base da UCI tem **sexo**, **idade**, **escolaridade** e **estado civil**. Em
uso real no Brasil, usar sexo ou estado civil em decisao de credito e no minimo
sensivel e pode ser vedado. O projeto mantem as variaveis no modelo **e mede o
efeito**, em vez de remove-las silenciosamente, por tres razoes:

1. remover a variavel **nao remove o vies**: ele volta por procuracao, atraves
   de variaveis correlacionadas, e fica mais dificil de detectar;
2. medir e condicao para decidir. Sem a medida, a afirmacao "o modelo e justo"
   e opiniao;
3. o experimento 03 roda o modelo **sem** as variaveis sensiveis e compara, o
   que mostra o custo real da remocao em vez de supo-lo.

As tres medidas sao incompativeis entre si por teorema, nao por implementacao
(Kleinberg, Mullainathan e Raghavan, 2016; Chouldechova, 2017): com taxas de
evento diferentes entre grupos, nao existe classificador que satisfaca
paridade demografica, igualdade de oportunidade e calibracao por grupo ao
mesmo tempo. Por isso o relatorio mostra as tres e declara qual foi escolhida
como criterio, em vez de fingir que da para otimizar todas.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MetricasPorGrupo:
    grupo: str
    n: int
    taxa_de_evento: float
    taxa_de_aprovacao: float
    verdadeiro_positivo: float
    falso_positivo: float
    escore_medio: float
    calibracao_observada: float
    auc: float

    def como_dict(self) -> dict:
        return {
            "grupo": self.grupo,
            "n": self.n,
            "taxa_de_evento": self.taxa_de_evento,
            "taxa_de_aprovacao": self.taxa_de_aprovacao,
            "revocacao": self.verdadeiro_positivo,
            "taxa_de_falso_positivo": self.falso_positivo,
            "escore_medio": self.escore_medio,
            "calibracao_observada": self.calibracao_observada,
            "auc": self.auc,
        }


def avaliar_por_grupo(
    y: np.ndarray, p: np.ndarray, grupo: np.ndarray, limiar: float
) -> list[MetricasPorGrupo]:
    from .discriminacao import auc_mann_whitney

    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    g = np.asarray(grupo)
    saida: list[MetricasPorGrupo] = []
    for valor in sorted(pd.unique(g)):
        m = g == valor
        if m.sum() < 30:
            continue
        yy, pp = y[m], p[m]
        pred = (pp >= limiar).astype(int)
        vp = int(((pred == 1) & (yy == 1)).sum())
        fn = int(((pred == 0) & (yy == 1)).sum())
        fp = int(((pred == 1) & (yy == 0)).sum())
        vn = int(((pred == 0) & (yy == 0)).sum())
        saida.append(
            MetricasPorGrupo(
                grupo=str(valor),
                n=int(m.sum()),
                taxa_de_evento=float(yy.mean()),
                # "aprovacao" aqui e NAO sinalizado como risco alto
                taxa_de_aprovacao=float((pred == 0).mean()),
                verdadeiro_positivo=vp / max(vp + fn, 1),
                falso_positivo=fp / max(fp + vn, 1),
                escore_medio=float(pp.mean()),
                calibracao_observada=float(pp.mean() / max(yy.mean(), 1e-12)),
                auc=auc_mann_whitney(yy, pp),
            )
        )
    return saida


def resumo_de_justica(metricas: list[MetricasPorGrupo]) -> dict:
    """As tres medidas classicas, com a leitura e a incompatibilidade declarada."""
    if len(metricas) < 2:
        return {"aviso": "menos de dois grupos com tamanho suficiente"}
    apro = np.array([m.taxa_de_aprovacao for m in metricas])
    rev = np.array([m.verdadeiro_positivo for m in metricas])
    cal = np.array([m.calibracao_observada for m in metricas])

    razao_impacto = float(apro.min() / max(apro.max(), 1e-12))
    return {
        "paridade_demografica": {
            "diferenca": float(apro.max() - apro.min()),
            "razao_de_impacto": razao_impacto,
            "leitura": (
                "abaixo de 0,80 e o limite da regra dos quatro quintos, usada "
                "como alerta e nao como prova"
            ),
            "passa_regra_dos_quatro_quintos": razao_impacto >= 0.80,
        },
        "igualdade_de_oportunidade": {
            "diferenca_de_revocacao": float(rev.max() - rev.min()),
            "leitura": (
                "mede se o modelo encontra o inadimplente com a mesma "
                "eficacia em cada grupo"
            ),
        },
        "calibracao_por_grupo": {
            "razao_maxima": float(cal.max()),
            "razao_minima": float(cal.min()),
            "amplitude": float(cal.max() - cal.min()),
            "leitura": (
                "1,0 significa que a probabilidade prevista vale o mesmo em "
                "cada grupo; e a medida que importa para provisao"
            ),
        },
        "criterio_adotado": (
            "calibracao por grupo. Justificativa: o modelo serve para PROVISAO, "
            "nao para concessao. Numa decisao de provisao, a exigencia e que a "
            "probabilidade signifique a mesma coisa em todos os grupos; "
            "paridade de aprovacao nao se aplica porque nao ha aprovacao."
        ),
        "incompatibilidade": (
            "Com taxas de evento diferentes entre grupos, nao existe "
            "classificador que satisfaca as tres ao mesmo tempo "
            "(Kleinberg, Mullainathan e Raghavan, 2016; Chouldechova, 2017). "
            "Escolher uma e obrigatorio; fingir que todas foram atendidas e "
            "que seria erro."
        ),
        "por_grupo": [m.como_dict() for m in metricas],
    }
