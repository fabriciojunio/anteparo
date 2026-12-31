"""O modelo trata os grupos do mesmo jeito?

Sexo, idade e escolaridade não entram no modelo. Isso não basta: outra variável
pode carregar a mesma informação. Então o efeito é medido por grupo.

Três medidas conhecidas não podem ser atendidas juntas quando a inadimplência
dos grupos é diferente (Chouldechova, 2017; Kleinberg e outros, 2016):

- mesma parte de clientes sinalizados em cada grupo;
- mesma chance de o inadimplente ser encontrado em cada grupo;
- a chance prevista valer o mesmo em cada grupo.

Aqui o uso é provisão, não aprovação de crédito. O critério é o terceiro: se a
chance vale menos para um grupo, a reserva dele sai errada.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .discriminacao import discriminacao

MENOR_GRUPO = 100
QUATRO_QUINTOS = 0.80


@dataclass(frozen=True)
class Grupo:
    grupo: str
    clientes: int
    inadimplencia: float
    sinalizados: float
    encontrados: float
    alarmes_falsos: float
    previsto_sobre_observado: float
    gini: float


def por_grupo(y: np.ndarray, p: np.ndarray, grupo: np.ndarray, limiar: float) -> list[Grupo]:
    """Medidas de cada grupo com ao menos 100 clientes e os dois desfechos."""
    y, p, grupo = np.asarray(y).astype(bool), np.asarray(p, dtype=float), np.asarray(grupo)
    saida = []
    for nome in sorted(np.unique(grupo)):
        m = grupo == nome
        if m.sum() < MENOR_GRUPO or y[m].all() or not y[m].any():
            continue
        real, sinal = y[m], p[m] >= limiar
        saida.append(
            Grupo(
                grupo=str(nome),
                clientes=int(m.sum()),
                inadimplencia=float(real.mean()),
                sinalizados=float(sinal.mean()),
                encontrados=float(sinal[real].mean()),
                alarmes_falsos=float(sinal[~real].mean()),
                previsto_sobre_observado=float(p[m].mean() / real.mean()),
                gini=discriminacao(real, p[m]).gini,
            )
        )
    return saida


def resumir(grupos: list[Grupo]) -> dict:
    """As três medidas lado a lado, com a maior distância entre grupos."""
    if len(grupos) < 2:
        raise ValueError("é preciso ao menos dois grupos com clientes suficientes")
    livres = [1 - g.sinalizados for g in grupos]
    razao = min(livres) / max(livres)
    razoes = [g.previsto_sobre_observado for g in grupos]
    encontrados = [g.encontrados for g in grupos]
    return {
        "razao_de_nao_sinalizados": razao,
        "passa_quatro_quintos": razao >= QUATRO_QUINTOS,
        "distancia_nos_encontrados": max(encontrados) - min(encontrados),
        "distancia_na_calibracao": max(razoes) - min(razoes),
        "grupos": [asdict(g) for g in grupos],
    }
