"""Provisão da carteira inteira, do escore ao dinheiro separado.

O que a base não traz fica em `Hipoteses`, com nome e valor, e `sensibilidade`
mostra quanto cada uma move o resultado. Nada disso é estimado escondido.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

import numpy as np

from ..adaptadores.contratos import Contratos, colunas
from ..dominio.ancora import Ancora
from ..dominio.cenarios import Cenario, aplicar
from ..dominio.escore import Escore
from ..dominio.migracao import ABSORVENTE
from ..dominio.perda_esperada import (
    CriterioDeTransferencia,
    Provisao,
    classificar,
    curva_individual,
    provisionar,
)


@dataclass(frozen=True)
class Hipoteses:
    """O que precisou ser suposto, porque a base não informa."""

    lgd: float = 0.65
    """Parte perdida depois da cobrança. Crédito sem garantia."""
    meses_de_exposicao: int = 24
    """Cartão não tem prazo. A norma manda usar o tempo de exposição ao risco."""
    juros_ao_ano: float = 0.18
    """Taxa que traz a perda futura a valor presente."""

    def como_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass(frozen=True)
class Carteira:
    """Tudo que a provisão precisa saber de cada contrato."""

    chance_12m: np.ndarray
    chance_antes: np.ndarray
    faixa: np.ndarray
    curva_da_faixa: np.ndarray
    saldo: np.ndarray
    livre: np.ndarray
    consumo: float

    @classmethod
    def montar(
        cls,
        contratos: Contratos,
        escore: Escore,
        ancora: Ancora,
        curva: np.ndarray,
        consumo: float,
    ) -> Carteira:
        chance = escore.chance(colunas(contratos.variaveis))
        return cls.de_partes(
            chance, contratos.faixas, contratos.limite, contratos.saldo, ancora, curva, consumo
        )

    @classmethod
    def de_partes(
        cls,
        chance_do_escore: np.ndarray,
        faixas: np.ndarray,
        limite: np.ndarray,
        saldo: np.ndarray,
        ancora: Ancora,
        curva: np.ndarray,
        consumo: float,
    ) -> Carteira:
        """`curva` tem a chance acumulada, uma linha por mês e uma coluna por faixa."""
        em_12, faixa = curva[11], faixas[:, -1]
        return cls(
            chance_12m=ancora.aplicar(chance_do_escore, faixa),
            # A base não diz quando o cartão foi contratado. A situação mais
            # antiga conhecida, cinco meses antes, faz o papel da origem.
            chance_antes=em_12[faixas[:, 0]],
            faixa=faixa,
            curva_da_faixa=curva.T[faixa],
            saldo=saldo,
            livre=np.maximum(limite - saldo, 0.0),
            consumo=consumo,
        )

    def provisionar(
        self, h: Hipoteses, criterio: CriterioDeTransferencia, cenario: Cenario | None = None
    ) -> Provisao:
        p = self.chance_12m if cenario is None else aplicar(self.chance_12m, cenario)
        p = np.where(self.chance_12m >= 1, 1.0, p)
        estagio = classificar(self.faixa, p, np.minimum(self.chance_antes, 1.0), criterio)
        # Quem já inadimpliu não consome mais limite: o cartão está bloqueado.
        a_consumir = np.where(self.faixa == ABSORVENTE, 0.0, self.consumo * self.livre)
        curva = self.curva_da_faixa[:, : max(h.meses_de_exposicao, 12)]
        return provisionar(
            estagio, curva_individual(p, curva), h.lgd, self.saldo + a_consumir, h.juros_ao_ano
        )


def ponderar(
    carteira: Carteira,
    cenarios: tuple[Cenario, ...],
    h: Hipoteses,
    criterio: CriterioDeTransferencia,
) -> dict:
    """Provisão em cada cenário e a média ponderada, que é a que vale."""
    if not np.isclose(sum(c.peso for c in cenarios), 1.0):
        raise ValueError("os pesos dos cenários precisam somar 1")
    linhas, total = [], 0.0
    for c in cenarios:
        p = carteira.provisionar(h, criterio, c)
        resumo = p.resumo()[-1]
        total += c.peso * resumo["provisao"]
        linhas.append(
            {
                "cenario": c.nome,
                "peso": c.peso,
                "razao": c.razao,
                "provisao": resumo["provisao"],
                "cobertura": resumo["cobertura"],
                "parte_no_estagio_2": float((p.estagio == 2).mean()),
            }
        )
    return {"cenarios": linhas, "provisao_ponderada": total}


def sensibilidade(
    carteira: Carteira, h: Hipoteses, criterio: CriterioDeTransferencia
) -> list[dict]:
    """Muda uma hipótese por vez e mede quanto a provisão anda."""

    def total(hip: Hipoteses = h, crit: CriterioDeTransferencia = criterio, c=carteira) -> float:
        return float(c.provisionar(hip, crit).valor.sum())

    base = total()
    testes = [
        ("perda depois da cobrança", "45%", total(replace(h, lgd=0.45))),
        ("perda depois da cobrança", "85%", total(replace(h, lgd=0.85))),
        ("meses de exposição", "12", total(replace(h, meses_de_exposicao=12))),
        ("juros ao ano", "12%", total(replace(h, juros_ao_ano=0.12))),
        ("juros ao ano", "30%", total(replace(h, juros_ao_ano=0.30))),
        ("razão para o estágio 2", "1,5", total(crit=replace(criterio, razao=1.5))),
        ("razão para o estágio 2", "3", total(crit=replace(criterio, razao=3.0))),
        ("consumo do limite livre", "zero", total(c=replace(carteira, consumo=0.0))),
    ]
    return [
        {"hipotese": n, "valor": v, "provisao": t, "variacao": t / base - 1} for n, v, t in testes
    ]
