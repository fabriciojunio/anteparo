"""Cenários da economia tirados do que já aconteceu no Brasil.

A norma pede informação sobre o futuro. O jeito fácil é escolher um número
redondo para o cenário ruim. Aqui os três saem da história: para cada mês desde
2011, quanto a inadimplência oficial das famílias mudou nos 12 meses seguintes.

    favorável   média do quarto de meses com a melhor mudança
    base        média da metade do meio
    adverso     média do quarto com a pior mudança

Os pesos são o tamanho de cada grupo, então a média ponderada é a média
histórica: ninguém escolheu o resultado.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .ancora import logito, sigmoide


@dataclass(frozen=True)
class Cenario:
    nome: str
    peso: float
    razao: float
    """Inadimplência 12 meses depois dividida pela de hoje."""


def da_historia(taxa: np.ndarray, meses: int = 12, corte: float = 0.25) -> tuple[Cenario, ...]:
    taxa = np.asarray(taxa, dtype=float)
    if len(taxa) < meses + 12 or not np.isfinite(taxa).all() or (taxa <= 0).any():
        raise ValueError("a série precisa ser positiva, completa e ter dois anos ou mais")
    razoes = np.sort(taxa[meses:] / taxa[:-meses])
    n = round(corte * len(razoes))
    grupos = {
        "favorável": razoes[:n],
        "base": razoes[n : len(razoes) - n],
        "adverso": razoes[len(razoes) - n :],
    }
    return tuple(
        Cenario(nome, len(g) / len(razoes), float(g.mean())) for nome, g in grupos.items()
    )


def aplicar(p: np.ndarray, cenario: Cenario) -> np.ndarray:
    """Leva a chance ao cenário mudando a razão de chances, sem passar de 1."""
    return sigmoide(logito(p) + np.log(cenario.razao))
