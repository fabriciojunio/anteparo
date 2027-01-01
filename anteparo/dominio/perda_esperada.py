"""Provisão por perda esperada, no formato da IFRS 9 e da Resolução CMN 4.966.

A provisão é o dinheiro separado hoje para o que não vai ser pago amanhã. A
norma manda separar o contrato em três estágios:

    estágio 1   risco igual ao da contratação   perda dos próximos 12 meses
    estágio 2   risco subiu de forma relevante  perda até o fim da exposição
    estágio 3   90 dias de atraso ou mais       a perda já aconteceu

Três escolhas fazem diferença e ficam visíveis aqui:

- a chance de perda é de **12 meses**, vinda da matriz de migração. Usar a
  chance do próximo mês no lugar dela é erro comum e muda o resultado inteiro;
- a perda é somada **mês a mês** e trazida a valor presente no mês em que
  ocorre, em vez de um desconto único no meio do prazo;
- o estágio 3 usa chance 1. Quem já inadimpliu não tem mais chance de
  inadimplir; o que resta incerto é quanto se recupera.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import IntEnum

import numpy as np

from .migracao import ABSORVENTE

MESES_DO_ANO = 12


class Estagio(IntEnum):
    UM = 1
    DOIS = 2
    TRES = 3


@dataclass(frozen=True)
class CriterioDeTransferencia:
    """Limites que levam um contrato ao estágio 2.

    A razão mede piora relativa e a diferença mede piora absoluta. As duas são
    exigidas juntas: dobrar de 0,1% para 0,2% não é piora relevante, e subir de
    30% para 36% não é mudança de risco.
    """

    razao: float = 2.0
    diferenca: float = 0.03

    def __post_init__(self) -> None:
        if self.razao < 1 or not 0 <= self.diferenca < 1:
            raise ValueError("a razão começa em 1 e a diferença fica entre 0 e 1")

    def como_dict(self) -> dict[str, float]:
        return asdict(self)


def _chance(valor, nome: str) -> np.ndarray:
    v = np.asarray(valor, dtype=float)
    if not np.isfinite(v).all() or (v < 0).any() or (v > 1).any():
        raise ValueError(f"{nome} precisa ficar entre 0 e 1")
    return v


def classificar(
    faixa: np.ndarray,
    pd_agora: np.ndarray,
    pd_antes: np.ndarray,
    criterio: CriterioDeTransferencia = CriterioDeTransferencia(),
) -> np.ndarray:
    """Estágio de cada contrato. Atraso prevalece sobre a comparação de risco."""
    agora, antes = _chance(pd_agora, "pd_agora"), _chance(pd_antes, "pd_antes")
    faixa = np.asarray(faixa)
    piorou = (agora >= criterio.razao * antes) & (agora - antes >= criterio.diferenca)
    estagio = np.where(piorou | (faixa > 0), Estagio.DOIS, Estagio.UM)
    return np.where(faixa == ABSORVENTE, Estagio.TRES, estagio).astype(np.int8)


def curva_individual(pd_12m: np.ndarray, curva: np.ndarray) -> np.ndarray:
    """Chance de inadimplir em cada mês, por contrato.

    `curva` é a chance acumulada da faixa do contrato, uma linha por contrato e
    uma coluna por mês. Cada contrato segue o formato da sua faixa, acelerado ou
    freado para passar exatamente pela própria chance de 12 meses:

        sobrevive(t) = sobrevive_da_faixa(t) ^ k
    """
    curva = _chance(curva, "curva")
    if curva.ndim != 2 or curva.shape[1] < MESES_DO_ANO:
        raise ValueError("a curva precisa cobrir ao menos 12 meses")
    if (np.diff(curva, axis=1) < -1e-12).any():
        raise ValueError("chance acumulada não pode diminuir")
    limite = 1 - 1e-9
    alvo = np.clip(_chance(pd_12m, "pd_12m"), 0, limite)
    base = np.clip(curva[:, MESES_DO_ANO - 1], 1e-12, limite)
    k = np.log1p(-alvo) / np.log1p(-base)
    acumulada = 1 - np.power(1 - np.clip(curva, 0, limite), k[:, None])
    return np.diff(acumulada, axis=1, prepend=0.0)


@dataclass(frozen=True)
class Provisao:
    estagio: np.ndarray
    exposicao: np.ndarray
    chance: np.ndarray
    valor: np.ndarray

    def resumo(self) -> list[dict]:
        """Carteira, provisão e cobertura por estágio, com o total no fim."""
        linhas = []
        for nome, m in [
            *((f"estágio {int(e)}", self.estagio == e) for e in Estagio),
            ("total", np.ones(len(self.estagio), dtype=bool)),
        ]:
            exposicao, valor = float(self.exposicao[m].sum()), float(self.valor[m].sum())
            linhas.append(
                {
                    "estagio": nome,
                    "contratos": int(m.sum()),
                    "exposicao": exposicao,
                    "provisao": valor,
                    "cobertura": valor / exposicao if exposicao else 0.0,
                }
            )
        return linhas


def provisionar(
    estagio: np.ndarray,
    chance_no_mes: np.ndarray,
    lgd: np.ndarray | float,
    exposicao: np.ndarray,
    juros_ao_ano: float,
) -> Provisao:
    """Soma a perda de cada mês já trazida a valor presente."""
    estagio = np.asarray(estagio)
    por_mes = _chance(chance_no_mes, "chance_no_mes")
    perda = np.broadcast_to(_chance(lgd, "lgd"), estagio.shape)
    exposicao = np.asarray(exposicao, dtype=float)
    if (exposicao < 0).any() or not np.isfinite(exposicao).all():
        raise ValueError("exposição não pode ser negativa nem ausente")
    if juros_ao_ano < 0:
        raise ValueError("juros não podem ser negativos")

    meses = np.arange(1, por_mes.shape[1] + 1)
    desconto = (1 + juros_ao_ano) ** (-meses / MESES_DO_ANO)
    no_horizonte = (estagio[:, None] == Estagio.DOIS) | (meses <= MESES_DO_ANO)
    usada = np.where(no_horizonte, por_mes, 0.0)

    inadimplente = estagio == Estagio.TRES
    chance = np.where(inadimplente, 1.0, usada.sum(axis=1))
    descontada = np.where(inadimplente, 1.0, usada @ desconto)
    return Provisao(estagio, exposicao, chance, descontada * perda * exposicao)
