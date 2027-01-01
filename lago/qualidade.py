"""As conferências que seguram a carga. Uma falha e nada é publicado."""

from __future__ import annotations

from dataclasses import dataclass

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


class DadoRecusado(ValueError):
    pass


@dataclass(frozen=True)
class Resultado:
    regra: str
    linhas_ruins: int

    @property
    def passou(self) -> bool:
        return self.linhas_ruins == 0


def conferir_prata(carteira: DataFrame, estados: int = 27) -> list[Resultado]:
    """Uma passada só pela tabela: cada regra vira uma coluna da mesma soma."""
    regras = {
        "mês preenchido": F.col("mes").isNull(),
        "cliente é PF ou PJ": ~F.coalesce(F.col("cliente").isin("PF", "PJ"), F.lit(False)),
        "carteira não é negativa": F.coalesce(F.col("carteira_ativa") < 0, F.lit(True)),
        "inadimplente cabe na carteira": F.col("carteira_inadimplente")
        > F.col("carteira_ativa") + 1,
    }
    nomes = list(regras)
    contagem = carteira.agg(
        *[F.count_if(regras[n]).alias(f"r{i}") for i, n in enumerate(nomes)]
    ).first()
    assert contagem is not None
    meses_incompletos = (
        carteira.groupBy("mes")
        .agg(F.countDistinct("uf").alias("n"))
        .where(F.col("n") != estados)
        .count()
    )
    return [
        *(Resultado(n, contagem[f"r{i}"]) for i, n in enumerate(nomes)),
        Resultado(f"cada mês tem {estados} estado(s)", meses_incompletos),
    ]


def conferir_soma(carteira: DataFrame, fato: DataFrame, folga: float = 1.0) -> Resultado:
    """Nenhum real some entre o arquivo do Banco Central e o fato."""
    a = carteira.groupBy("mes").agg(F.sum("carteira_ativa").alias("a"))
    b = fato.groupBy("mes").agg(F.sum("carteira_ativa").alias("b"))
    diferenca = F.abs(F.coalesce("a", F.lit(0.0)) - F.coalesce("b", F.lit(0.0)))
    return Resultado(
        "a soma se mantém no fato", a.join(b, "mes", "full").where(diferenca > folga).count()
    )


def conferir_dimensao(tabela: DataFrame, chave: str) -> Resultado:
    """Chave repetida: duas linhas iguais ou, muito raro, colisão do hash."""
    return Resultado(
        f"{chave} não se repete", tabela.groupBy(chave).count().where("count > 1").count()
    )


def exigir(resultados: list[Resultado]) -> None:
    ruins = [f"{r.regra}: {r.linhas_ruins}" for r in resultados if not r.passou]
    if ruins:
        raise DadoRecusado("; ".join(ruins))
