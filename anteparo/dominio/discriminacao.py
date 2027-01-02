"""Três perguntas sobre um modelo de crédito, que se confundem com facilidade.

- **Ordena bem?** (Gini, KS) Os piores clientes ficam no fim da fila? Um modelo
  pode ordenar com perfeição e errar o nível por dez vezes.
- **O número vale?** (Brier, erro de calibração) Entre os clientes com chance de
  5%, 5% inadimpliram? É essa que entra na provisão.
- **A população ainda é a mesma?** (PSI) Um modelo ótimo sobre um público que
  mudou erra sem avisar.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ESTAVEL, MUDOU = 0.10, 0.25


def _preparar(y: np.ndarray, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    if y.shape != p.shape or y.ndim != 1 or y.size == 0:
        raise ValueError("desfecho e previsão precisam do mesmo tamanho, sem ser vazios")
    if not np.isfinite(p).all() or not np.isin(y, (0, 1)).all():
        raise ValueError("desfecho é 0 ou 1, e a previsão não pode ter ausente")
    return y.astype(bool), p


@dataclass(frozen=True)
class Discriminacao:
    gini: float
    ks: float
    auc: float


def discriminacao(y: np.ndarray, p: np.ndarray) -> Discriminacao:
    """Gini, KS e AUC. Empate vale meio acerto.

    O escore em pontos tem muito empate. Contar empate como acerto daria Gini
    maior do que o modelo entrega.
    """
    y, p = _preparar(y, p)
    _, i = np.unique(p, return_inverse=True)
    maus = np.bincount(i, weights=y)
    bons = np.bincount(i) - maus
    if maus.sum() == 0 or bons.sum() == 0:
        return Discriminacao(float("nan"), float("nan"), float("nan"))
    bons_abaixo = np.cumsum(bons) - bons
    auc = float((maus * (bons_abaixo + bons / 2)).sum() / (maus.sum() * bons.sum()))
    ks = float(np.abs(np.cumsum(maus) / maus.sum() - np.cumsum(bons) / bons.sum()).max())
    return Discriminacao(2 * auc - 1, ks, auc)


@dataclass(frozen=True)
class Calibracao:
    brier: float
    erro: float
    previsto: float
    observado: float
    faixas: list[dict]

    @property
    def previsto_sobre_observado(self) -> float:
        return self.previsto / self.observado if self.observado else float("nan")


def calibracao(y: np.ndarray, p: np.ndarray, faixas: int = 10) -> Calibracao:
    """Compara previsto e observado por faixa de risco, com o mesmo tanto de gente."""
    y, p = _preparar(y, p)
    cortes = np.unique(np.quantile(p, np.linspace(0, 1, faixas + 1)[1:-1]))
    i = np.searchsorted(cortes, p, side="right")
    n = np.bincount(i, minlength=len(cortes) + 1)
    previsto = np.bincount(i, weights=p, minlength=len(n)) / np.maximum(n, 1)
    observado = np.bincount(i, weights=y, minlength=len(n)) / np.maximum(n, 1)
    linhas = [
        {"clientes": int(n[k]), "previsto": float(previsto[k]), "observado": float(observado[k])}
        for k in np.flatnonzero(n)
    ]
    erro = float((n * np.abs(previsto - observado)).sum() / n.sum())
    return Calibracao(float(((p - y) ** 2).mean()), erro, float(p.mean()), float(y.mean()), linhas)


@dataclass(frozen=True)
class Corte:
    """O que acontece quando se recusa a parte mais arriscada da fila."""

    recusados: float
    maus_evitados: float
    bons_recusados: float
    inadimplencia_dos_aceitos: float


def cortar_a_fila(y: np.ndarray, p: np.ndarray, parte: float) -> Corte:
    """Recusa a `parte` com maior chance de não pagar e mede os dois lados.

    Cliente empatado no limite é recusado junto: separar iguais seria sorteio.
    Por isso a parte recusada de verdade pode passar um pouco da pedida.
    """
    y, p = _preparar(y, p)
    if not 0 < parte < 1:
        raise ValueError("a parte recusada fica entre 0 e 1")
    if y.all() or not y.any():
        raise ValueError("o corte só se mede com os dois desfechos")
    recusado = p >= np.quantile(p, 1 - parte)
    if recusado.all():
        raise ValueError("o corte recusa todo mundo: o escore não separa estes clientes")
    return Corte(
        recusados=float(recusado.mean()),
        maus_evitados=float(recusado[y].mean()),
        bons_recusados=float(recusado[~y].mean()),
        inadimplencia_dos_aceitos=float(y[~recusado].mean()),
    )


def distribuicao(valores: np.ndarray, cortes: np.ndarray) -> np.ndarray:
    """Parte da população em cada faixa. Os cortes vêm sempre do treino."""
    v = np.asarray(valores, dtype=float)
    if v.size == 0:
        raise ValueError("não há valores para distribuir")
    n = np.bincount(np.searchsorted(cortes, v, side="right"), minlength=len(cortes) + 1)
    return n / n.sum()


def psi(referencia: np.ndarray, atual: np.ndarray) -> float:
    """Índice de estabilidade entre duas distribuições nas mesmas faixas.

    Refazer as faixas com o dado novo daria quase zero sempre, e o monitoramento
    viraria enfeite. Por isso a função recebe as proporções já cortadas.
    """
    r, a = np.asarray(referencia, dtype=float), np.asarray(atual, dtype=float)
    if r.shape != a.shape or not np.isclose(r.sum(), 1) or not np.isclose(a.sum(), 1):
        raise ValueError("as duas distribuições precisam das mesmas faixas e somar 1")
    r, a = np.maximum(r, 1e-4), np.maximum(a, 1e-4)
    return float(((a - r) * np.log(a / r)).sum())


def leitura_do_psi(valor: float) -> str:
    """Faixas de leitura usadas no mercado. São convenção, não teste estatístico."""
    if valor < ESTAVEL:
        return "estável"
    return "atenção" if valor < MUDOU else "mudou"
