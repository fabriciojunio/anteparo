"""Perda esperada de credito: o calculo que a norma manda fazer.

A conta em si e simples e cabe numa linha:

    ECL = PD x LGD x EAD

O que nao e simples, e o que este modulo trata, e **qual PD** entra na conta.
A IFRS 9 e a Resolucao CMN 4.966 nao pedem um numero so: pedem que a provisao
dependa de o risco do contrato ter **aumentado significativamente desde a
originacao**, e nao do nivel absoluto de risco. Um contrato que nasceu ruim e
continua igualmente ruim fica no estagio 1; um que nasceu bom e piorou vai para
o estagio 2, e a provisao salta de 12 meses para a vida inteira.

    estagio 1   risco nao aumentou de forma significativa   ECL de 12 meses
    estagio 2   aumento significativo, sem evidencia de perda   ECL vitalicia
    estagio 3   ha evidencia objetiva de perda (inadimplido)    ECL vitalicia

Esse salto e o que torna a provisao sensivel ao criterio de transferencia, e e
por isso que o criterio fica aqui, explicito e testado, em vez de escondido
dentro de uma consulta SQL.

Referencias usadas e conferidas: IFRS 9 (B5.5.17 para o conjunto de informacoes
razoaveis e sustentaveis; 5.5.11 para a presuncao de 30 dias de atraso) e a
Resolucao CMN 4.966/2021, que trouxe o modelo de perda esperada para o Brasil
com vigencia a partir de 2025.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

import numpy as np


class Estagio(IntEnum):
    UM = 1
    DOIS = 2
    TRES = 3


@dataclass(frozen=True)
class CriterioDeTransferencia:
    """Os limites que decidem o estagio. Ficam aqui para serem auditaveis.

    `razao_pd` e a regra relativa: a PD vitalicia atual dividida pela da
    originacao. A regra relativa e a que a norma privilegia, porque trata o
    contrato que ja nasceu arriscado de forma diferente do que piorou.

    `delta_pd_absoluto` existe como piso: em carteiras de PD muito baixa, uma
    razao de 2x pode significar sair de 0,1% para 0,2%, que nao e aumento
    significativo em termos economicos. Sem o piso, a carteira inteira migraria
    para o estagio 2 no primeiro solavanco.

    `dias_de_atraso_estagio_2` e a presuncao refutavel de 30 dias; 90 dias
    define inadimplencia e leva ao estagio 3.
    """

    razao_pd: float = 2.0
    delta_pd_absoluto: float = 0.05
    dias_de_atraso_estagio_2: int = 30
    dias_de_atraso_estagio_3: int = 90

    def como_dict(self) -> dict:
        return {
            "razao_pd": self.razao_pd,
            "delta_pd_absoluto": self.delta_pd_absoluto,
            "dias_de_atraso_estagio_2": self.dias_de_atraso_estagio_2,
            "dias_de_atraso_estagio_3": self.dias_de_atraso_estagio_3,
            "base_normativa": (
                "IFRS 9 5.5.11 (presuncao de 30 dias) e B5.5.17; "
                "Resolucao CMN 4.966/2021"
            ),
        }


def classificar_estagio(
    pd_atual: np.ndarray,
    pd_originacao: np.ndarray,
    dias_de_atraso: np.ndarray,
    criterio: CriterioDeTransferencia = CriterioDeTransferencia(),
    ja_inadimplido: np.ndarray | None = None,
) -> np.ndarray:
    """Devolve o estagio de cada contrato.

    A ordem de avaliacao importa: estagio 3 primeiro, porque evidencia de
    perda prevalece sobre qualquer regra de aumento relativo.
    """
    pd_atual = np.asarray(pd_atual, dtype=float)
    pd_orig = np.asarray(pd_originacao, dtype=float)
    atraso = np.asarray(dias_de_atraso, dtype=float)
    n = len(pd_atual)
    estagio = np.full(n, Estagio.UM, dtype=np.int8)

    aumento_relativo = pd_atual >= criterio.razao_pd * np.maximum(pd_orig, 1e-12)
    aumento_absoluto = (pd_atual - pd_orig) >= criterio.delta_pd_absoluto
    # os dois criterios juntos, nao alternativos: a razao sozinha dispara em
    # carteira de PD baixa, e o delta sozinho nunca dispara em carteira de PD
    # alta. Exigir os dois e o que mantem o estagio 2 interpretavel.
    sobe_para_2 = (aumento_relativo & aumento_absoluto) | (
        atraso >= criterio.dias_de_atraso_estagio_2
    )
    estagio[sobe_para_2] = Estagio.DOIS

    inadimplido = atraso >= criterio.dias_de_atraso_estagio_3
    if ja_inadimplido is not None:
        inadimplido = inadimplido | np.asarray(ja_inadimplido, dtype=bool)
    estagio[inadimplido] = Estagio.TRES
    return estagio


@dataclass(frozen=True)
class ParametrosDeDesconto:
    """A ECL vitalicia e trazida a valor presente pela taxa efetiva do contrato.

    Ignorar o desconto superestima a provisao de contratos longos, e e um erro
    comum em implementacao caseira.
    """

    taxa_efetiva_anual: float = 0.18
    horizonte_meses: int = 12


def perda_esperada(
    pd_12m: np.ndarray,
    pd_vitalicia: np.ndarray,
    lgd: np.ndarray,
    ead: np.ndarray,
    estagio: np.ndarray,
    prazo_meses: np.ndarray | None = None,
    taxa_efetiva_anual: float | np.ndarray = 0.18,
) -> dict[str, np.ndarray]:
    """ECL por contrato, com a PD escolhida pelo estagio.

    Estagio 1 usa PD de 12 meses; estagios 2 e 3 usam a vitalicia. O estagio 3
    nao e tratado como PD igual a 1 por decisao declarada: contrato inadimplido
    ainda tem recuperacao, e forcar PD = 1 jogaria toda a incerteza para a LGD.
    """
    pd12 = np.asarray(pd_12m, dtype=float)
    pdv = np.asarray(pd_vitalicia, dtype=float)
    # `l` sozinho e indistinguivel de `1` em varias fontes monoespacadas, e a
    # formula da perda esperada e exatamente onde trocar um pelo outro passa
    # despercebido na leitura.
    perda = np.asarray(lgd, dtype=float)
    exposicao = np.asarray(ead, dtype=float)
    est = np.asarray(estagio, dtype=int)

    pd_usada = np.where(est == Estagio.UM, pd12, pdv)
    bruta = pd_usada * perda * exposicao

    if prazo_meses is None:
        desconto = np.ones_like(bruta)
    else:
        anos = np.asarray(prazo_meses, dtype=float) / 12.0
        # desconto no ponto medio do horizonte: a perda nao acontece toda no
        # fim do prazo nem toda hoje
        desconto = 1.0 / np.power(1.0 + np.asarray(taxa_efetiva_anual), anos / 2.0)

    return {
        "pd_usada": pd_usada,
        "ecl_bruta": bruta,
        "ecl": bruta * desconto,
        "fator_desconto": desconto,
    }


def resumo_por_estagio(
    estagio: np.ndarray, ecl: np.ndarray, ead: np.ndarray
) -> dict[str, dict[str, float]]:
    """Tabela que a area de risco olha primeiro: carteira e cobertura por estagio."""
    saida: dict[str, dict[str, float]] = {}
    est = np.asarray(estagio, dtype=int)
    for s in (1, 2, 3):
        m = est == s
        exposicao = float(np.asarray(ead)[m].sum())
        provisao = float(np.asarray(ecl)[m].sum())
        saida[f"estagio_{s}"] = {
            "contratos": int(m.sum()),
            "participacao_contratos": float(m.mean()),
            "exposicao": exposicao,
            "provisao": provisao,
            "cobertura": provisao / exposicao if exposicao > 0 else 0.0,
        }
    total_ead = float(np.asarray(ead).sum())
    total_ecl = float(np.asarray(ecl).sum())
    saida["total"] = {
        "contratos": int(len(est)),
        "participacao_contratos": 1.0,
        "exposicao": total_ead,
        "provisao": total_ecl,
        "cobertura": total_ecl / total_ead if total_ead > 0 else 0.0,
    }
    return saida


def pd_vitalicia_de_12m(
    pd_12m: np.ndarray, prazo_meses: np.ndarray, sobrevivencia: bool = True
) -> np.ndarray:
    """Estende a PD de 12 meses para a vida do contrato.

    Com a hipotese de hazard constante, a probabilidade de sobreviver T meses e
    (1 - pd_mensal)^T, e a PD vitalicia e o complemento. Usar
    `pd_12m * prazo/12` seria errado e pode passar de 1.

    A hipotese de hazard constante esta declarada e e a limitacao principal
    deste calculo: na pratica o risco de um contrato nao e uniforme no tempo,
    e a curva de maturacao tem formato de corcova.
    """
    p = np.clip(np.asarray(pd_12m, dtype=float), 1e-12, 1 - 1e-12)
    t = np.asarray(prazo_meses, dtype=float)
    if not sobrevivencia:
        return np.clip(p * t / 12.0, 0.0, 1.0)
    hazard_mensal = 1.0 - np.power(1.0 - p, 1.0 / 12.0)
    return 1.0 - np.power(1.0 - hazard_mensal, t)
