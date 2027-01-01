"""Migração entre faixas de atraso, a chamada matriz de roll rate.

A base de contratos tem seis meses de situação por cliente. Isso permite contar
quantos passaram de em dia para em atraso e de em atraso para 90 dias. Repetir
essa passagem doze vezes dá a chance de chegar a 90 dias em um ano, que é a
definição de inadimplência da norma.

    faixa 0   em dia
    faixa 1   em atraso, um ou dois meses
    faixa 2   três meses ou mais, tratada como absorvente: inadimplente

Um e dois meses ficam juntos porque a base quase não usa o código de um mês
fora do último mês do histórico. Separados, a chance de "um mês" virar "dois"
sairia de 34 casos. Pelo mesmo motivo o último mês não entra na estimativa: ver
`PASSAGENS_COMPARAVEIS` no adaptador da base.

Limite conhecido: a conta supõe que o próximo mês depende só da faixa de hoje.
`teste_de_memoria` mede quanto isso é falso na base.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FAIXAS = ("em dia", "em atraso", "inadimplente")
MESES_ATE_INADIMPLIR = 3
ABSORVENTE = len(FAIXAS) - 1


def faixas_de_atraso(meses: np.ndarray) -> np.ndarray:
    """Meses de atraso em faixa: 0, de 1 a 2, e 3 ou mais."""
    meses = np.asarray(meses)
    if meses.size and (not np.isfinite(meses).all() or meses.min() < 0):
        raise ValueError("meses de atraso não pode ser negativo nem ausente")
    return np.digitize(meses, [1, MESES_ATE_INADIMPLIR]).astype(np.int64)


def contar_passagens(historico: np.ndarray, pesos: np.ndarray | None = None) -> np.ndarray:
    """Passagens de um mês para o seguinte. Colunas do mais antigo ao mais novo."""
    h = np.asarray(historico, dtype=np.int64)
    if h.ndim != 2 or h.shape[1] < 2:
        raise ValueError("o histórico precisa de ao menos dois meses por cliente")
    n = len(FAIXAS)
    codigo = (h[:, :-1] * n + h[:, 1:]).ravel()
    p = None if pesos is None else np.repeat(np.asarray(pesos, dtype=float), h.shape[1] - 1)
    return np.bincount(codigo, weights=p, minlength=n * n).reshape(n, n).astype(float)


@dataclass(frozen=True)
class Migracao:
    matriz: np.ndarray

    @classmethod
    def de_contagens(cls, contagens: np.ndarray) -> Migracao:
        c = np.array(contagens, dtype=float)
        # Quem chegou a 90 dias conta como inadimplente e fica: a pergunta é a
        # chance de chegar lá, não a de voltar depois.
        c[ABSORVENTE] = 0.0
        c[ABSORVENTE, ABSORVENTE] = 1.0
        vazias = c.sum(axis=1) == 0
        if vazias.any():
            nomes = ", ".join(FAIXAS[i] for i in np.flatnonzero(vazias))
            raise ValueError(f"nenhuma passagem saindo de: {nomes}")
        return cls(c / c.sum(axis=1, keepdims=True))

    @classmethod
    def de_historico(cls, historico: np.ndarray) -> Migracao:
        return cls.de_contagens(contar_passagens(historico))

    def chance_acumulada(self, meses: int) -> np.ndarray:
        """Chance de cada faixa inicial já ter inadimplido, do mês 1 ao pedido."""
        if meses < 1:
            raise ValueError("o horizonte precisa ser de ao menos um mês")
        saida, atual = [], np.eye(len(FAIXAS))
        for _ in range(meses):
            atual = atual @ self.matriz
            saida.append(atual[:, ABSORVENTE])
        return np.array(saida)

    def chance_no_mes(self, meses: int) -> np.ndarray:
        """Chance de inadimplir exatamente em cada mês. Base do desconto por mês."""
        acumulada = self.chance_acumulada(meses)
        return np.diff(acumulada, axis=0, prepend=np.zeros((1, acumulada.shape[1])))


def intervalo_da_chance(
    historico: np.ndarray, meses: int, rodadas: int = 1000, semente: int = 7
) -> tuple[np.ndarray, np.ndarray]:
    """Intervalo de 95% por faixa, sorteando clientes com reposição.

    O sorteio é por cliente, não por passagem: os cinco meses da mesma pessoa
    andam juntos, e tratá-los como independentes estreitaria o intervalo.
    """
    h = np.asarray(historico, dtype=np.int64)
    rng = np.random.default_rng(semente)
    amostras = []
    for _ in range(rodadas):
        pesos = rng.multinomial(len(h), np.full(len(h), 1 / len(h)))
        m = Migracao.de_contagens(contar_passagens(h, pesos))
        amostras.append(m.chance_acumulada(meses)[-1])
    inferior, superior = np.percentile(amostras, [2.5, 97.5], axis=0)
    return inferior, superior


def teste_de_memoria(historico: np.ndarray) -> list[dict]:
    """Chance de piorar conforme a faixa do mês anterior, para a mesma faixa atual.

    Se a matriz bastasse, as chances de cada faixa seriam iguais. A diferença diz
    quanto a história do cliente ainda importa.
    """
    h = np.asarray(historico, dtype=np.int64)
    antes, agora, depois = h[:, :-2].ravel(), h[:, 1:-1].ravel(), h[:, 2:].ravel()
    saida = []
    for faixa in range(ABSORVENTE):
        for anterior in range(ABSORVENTE):
            m = (agora == faixa) & (antes == anterior)
            if m.sum() >= 100:
                saida.append(
                    {
                        "agora": FAIXAS[faixa],
                        "mes_anterior": FAIXAS[anterior],
                        "n": int(m.sum()),
                        "chance_de_piorar": float((depois[m] > faixa).mean()),
                    }
                )
    return saida
