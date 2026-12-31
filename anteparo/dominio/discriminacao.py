"""Metricas de discriminacao, calibracao e estabilidade de modelo de credito.

As tres respondem perguntas diferentes, e confundi-las e o erro mais caro da
area:

- **discriminacao** (KS, Gini, AUC) pergunta se o modelo **ordena** bem: os
  piores clientes ficam no fim da fila? Um modelo pode ordenar perfeitamente e
  errar o nivel por um fator de dez;
- **calibracao** (Brier, ECE, razao esperado/observado) pergunta se a
  probabilidade **vale como numero**: entre os clientes a quem o modelo deu 5%,
  5% de fato inadimpliram? E ela, nao a discriminacao, que entra direto no
  calculo da provisao;
- **estabilidade** (PSI) pergunta se a populacao de hoje parece a de ontem. Um
  modelo com AUC excelente sobre uma populacao que mudou e um modelo que vai
  falhar sem avisar.

Um modelo de provisao precisa das tres. A vaga de Cientista de Dados do
Bradesco pede nominalmente monitoramento, e monitoramento sem calibracao e so
metade do trabalho.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Discriminacao:
    ks: float
    gini: float
    auc: float
    n: int
    taxa_de_evento: float

    def como_dict(self) -> dict[str, float]:
        return {
            "ks": self.ks,
            "gini": self.gini,
            "auc": self.auc,
            "n": float(self.n),
            "taxa_de_evento": self.taxa_de_evento,
        }


def auc_mann_whitney(y: np.ndarray, p: np.ndarray) -> float:
    """AUC pela estatistica U, com meio ponto para empate.

    Implementado aqui em vez de importado para que o empate seja tratado de
    forma explicita: escore de modelo de credito tem muitos empates quando a
    arvore devolve a mesma folha, e ignorar isso infla a AUC.
    """
    y = np.asarray(y).astype(bool)
    p = np.asarray(p, dtype=float)
    pos, neg = p[y], p[~y]
    if pos.size == 0 or neg.size == 0:
        return float("nan")
    ordem = np.argsort(p, kind="mergesort")
    postos = np.empty(len(p), dtype=float)
    postos[ordem] = np.arange(1, len(p) + 1)
    # corrige empates pela media dos postos
    valores, inicio, contagem = np.unique(p, return_index=True, return_counts=True)
    for v, c in zip(valores, contagem, strict=True):
        if c > 1:
            m = p == v
            postos[m] = postos[m].mean()
    soma_pos = postos[y].sum()
    n1, n0 = pos.size, neg.size
    u = soma_pos - n1 * (n1 + 1) / 2.0
    return float(u / (n1 * n0))


def ks_estatistica(y: np.ndarray, p: np.ndarray) -> float:
    """Maior distancia entre as acumuladas de bons e maus."""
    y = np.asarray(y).astype(bool)
    p = np.asarray(p, dtype=float)
    if y.sum() == 0 or (~y).sum() == 0:
        return float("nan")
    ordem = np.argsort(-p, kind="mergesort")
    ys = y[ordem]
    acum_mau = np.cumsum(ys) / max(ys.sum(), 1)
    acum_bom = np.cumsum(~ys) / max((~ys).sum(), 1)
    return float(np.max(np.abs(acum_mau - acum_bom)))


def discriminacao(y: np.ndarray, p: np.ndarray) -> Discriminacao:
    auc = auc_mann_whitney(y, p)
    return Discriminacao(
        ks=ks_estatistica(y, p),
        gini=2.0 * auc - 1.0 if np.isfinite(auc) else float("nan"),
        auc=auc,
        n=int(len(y)),
        taxa_de_evento=float(np.asarray(y).mean()),
    )


# ------------------------------------------------------------------ calibracao


@dataclass(frozen=True)
class Calibracao:
    brier: float
    ece: float
    razao_esperado_observado: float
    esperado: float
    observado: float
    faixas: list[dict]

    def como_dict(self) -> dict:
        return {
            "brier": self.brier,
            "ece": self.ece,
            "razao_esperado_observado": self.razao_esperado_observado,
            "esperado": self.esperado,
            "observado": self.observado,
            "faixas": self.faixas,
        }


def calibracao(y: np.ndarray, p: np.ndarray, n_faixas: int = 10) -> Calibracao:
    """Erro de calibracao esperado e razao entre previsto e realizado.

    A razao esperado sobre observado e a metrica que a area de risco olha: 1,0
    significa que a provisao agregada bate com a perda que de fato ocorreu.
    Acima de 1 o modelo e conservador, abaixo e otimista, e otimista e o lado
    perigoso.
    """
    y = np.asarray(y, dtype=float)
    p = np.clip(np.asarray(p, dtype=float), 0.0, 1.0)
    brier = float(np.mean((p - y) ** 2))

    bordas = np.quantile(p, np.linspace(0, 1, n_faixas + 1))
    bordas = np.unique(bordas)
    faixas: list[dict] = []
    ece = 0.0
    for i in range(len(bordas) - 1):
        lo, hi = bordas[i], bordas[i + 1]
        m = (p >= lo) & (p <= hi if i == len(bordas) - 2 else p < hi)
        if m.sum() == 0:
            continue
        prev, real = float(p[m].mean()), float(y[m].mean())
        ece += (m.sum() / len(p)) * abs(prev - real)
        faixas.append(
            {
                "faixa": i + 1,
                "limite_inferior": float(lo),
                "limite_superior": float(hi),
                "n": int(m.sum()),
                "previsto": prev,
                "observado": real,
                "diferenca": prev - real,
            }
        )
    esperado, observado = float(p.mean()), float(y.mean())
    return Calibracao(
        brier=brier,
        ece=float(ece),
        razao_esperado_observado=esperado / observado if observado > 0 else float("nan"),
        esperado=esperado,
        observado=observado,
        faixas=faixas,
    )


# ----------------------------------------------------------------- estabilidade


def psi(
    referencia: np.ndarray, atual: np.ndarray, n_faixas: int = 10
) -> tuple[float, list[dict]]:
    """Indice de estabilidade populacional.

    Convencao da area: abaixo de 0,10 estavel; de 0,10 a 0,25 merece atencao;
    acima de 0,25 a populacao mudou e o modelo precisa ser revisto.

    As faixas vem **da referencia**, nunca da populacao atual. Recalcular as
    faixas no periodo atual faz o PSI dar quase zero sempre, que e o erro que
    transforma monitoramento em teatro.
    """
    ref = np.asarray(referencia, dtype=float)
    atu = np.asarray(atual, dtype=float)
    bordas = np.quantile(ref, np.linspace(0, 1, n_faixas + 1))
    bordas[0], bordas[-1] = -np.inf, np.inf
    bordas = np.unique(bordas)

    total = 0.0
    detalhe: list[dict] = []
    for i in range(len(bordas) - 1):
        lo, hi = bordas[i], bordas[i + 1]
        pr = float(((ref >= lo) & (ref < hi)).mean())
        pa = float(((atu >= lo) & (atu < hi)).mean())
        # piso para nao dividir por zero quando uma faixa esvazia
        pr_s, pa_s = max(pr, 1e-6), max(pa, 1e-6)
        parcela = (pa_s - pr_s) * np.log(pa_s / pr_s)
        total += parcela
        detalhe.append(
            {
                "faixa": i + 1,
                "limite_inferior": float(lo),
                "limite_superior": float(hi),
                "proporcao_referencia": pr,
                "proporcao_atual": pa,
                "contribuicao": float(parcela),
            }
        )
    return float(total), detalhe


def leitura_do_psi(valor: float) -> str:
    if not np.isfinite(valor):
        return "indefinido"
    if valor < 0.10:
        return "estavel"
    if valor < 0.25:
        return "atencao"
    return "populacao mudou"


def tabela_de_faixas_de_risco(
    y: np.ndarray, p: np.ndarray, n_faixas: int = 10
) -> list[dict]:
    """A tabela que vai para o comite: taxa de inadimplencia por decil de escore.

    Serve de conferencia visual da monotonicidade. Faixa de risco maior com
    inadimplencia menor que a anterior e sinal de modelo instavel naquela
    regiao, e aparece aqui antes de aparecer em producao.
    """
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    bordas = np.unique(np.quantile(p, np.linspace(0, 1, n_faixas + 1)))
    saida = []
    for i in range(len(bordas) - 1):
        lo, hi = bordas[i], bordas[i + 1]
        m = (p >= lo) & (p <= hi if i == len(bordas) - 2 else p < hi)
        if m.sum() == 0:
            continue
        saida.append(
            {
                "faixa": i + 1,
                "escore_medio": float(p[m].mean()),
                "n": int(m.sum()),
                "eventos": int(y[m].sum()),
                "taxa_observada": float(y[m].mean()),
            }
        )
    return saida
