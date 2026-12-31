"""Junta o escore, que ordena bem, com a matriz de migração, que dá o nível.

O escore aprende quem atrasa no mês seguinte. A norma pede a chance de chegar a
90 dias em um ano. São perguntas diferentes, então a probabilidade do escore não
pode entrar na provisão. O que ela traz é a posição de cada cliente dentro da
própria faixa de atraso.

`Ancora` desloca as chances em log-odds até a média da faixa bater com a da
matriz. A ordem dos clientes não muda, só o nível.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .migracao import ABSORVENTE

_MENOR = 1e-9


def logito(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), _MENOR, 1 - _MENOR)
    return np.log(p) - np.log1p(-p)


def sigmoide(x: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.asarray(x, dtype=float)))


def deslocamento(p: np.ndarray, media: float) -> float:
    """Quanto somar ao log-odds para a média de `p` ser `media`."""
    if not 0 < media < 1:
        raise ValueError("a média alvo fica entre 0 e 1, sem os extremos")
    if np.size(p) == 0:
        raise ValueError("não há cliente para ancorar")
    x = logito(p)
    menor, maior = -60.0, 60.0
    for _ in range(200):
        meio = (menor + maior) / 2
        if sigmoide(x + meio).mean() < media:
            menor = meio
        else:
            maior = meio
    return (menor + maior) / 2


@dataclass(frozen=True)
class Ancora:
    """O deslocamento de cada faixa, para pontuar depois um cliente sozinho."""

    deslocamentos: dict[int, float]

    @classmethod
    def ajustar(cls, escore: np.ndarray, faixa: np.ndarray, media_da_faixa: np.ndarray) -> Ancora:
        escore, faixa = np.asarray(escore, dtype=float), np.asarray(faixa)
        return cls(
            {
                int(f): deslocamento(escore[faixa == f], float(media_da_faixa[f]))
                for f in np.unique(faixa)
                if f != ABSORVENTE
            }
        )

    def aplicar(self, escore: np.ndarray, faixa: np.ndarray) -> np.ndarray:
        """Chance de 12 meses por cliente. Quem já inadimpliu tem chance 1."""
        escore, faixa = np.asarray(escore, dtype=float), np.asarray(faixa)
        faltam = set(np.unique(faixa).tolist()) - {*self.deslocamentos, ABSORVENTE}
        if faltam:
            raise ValueError(f"faixa sem ancoragem: {sorted(faltam)}")
        soma = np.array([self.deslocamentos.get(int(f), 0.0) for f in faixa])
        return np.where(faixa == ABSORVENTE, 1.0, sigmoide(logito(escore) + soma))
