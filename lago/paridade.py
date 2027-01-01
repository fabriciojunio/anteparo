"""O Spark e o dbt precisam chegar ao mesmo número, célula por célula."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pyspark.sql import DataFrame

MARTS = {
    "panorama_mes": (
        ("mes", "cliente"),
        ("carteira", "inadimplencia", "ativo_problematico", "crescimento_12m", "variacao_12m"),
    ),
    "produto_mes": (
        ("mes", "cliente", "produto"),
        ("carteira", "parte", "inadimplencia", "parcelas_15_a_90"),
    ),
    "uf_mes": (
        ("mes", "uf", "cliente"),
        ("carteira", "inadimplencia", "inadimplencia_ajustada"),
    ),
}


@dataclass(frozen=True)
class Diferenca:
    mart: str
    linhas: int
    so_no_spark: int
    so_no_dbt: int
    valores_diferentes: int

    @property
    def igual(self) -> bool:
        return not (self.so_no_spark or self.so_no_dbt or self.valores_diferentes)


def _perto(a: float | None, b: float | None, folga: float) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= max(folga, folga * abs(b))


def comparar(mart: str, do_spark: DataFrame, base: Path, folga: float = 2e-6) -> Diferenca:
    """A folga cobre o arredondamento na sexta casa, e mais nada."""
    import duckdb

    chave, valores = MARTS[mart]
    colunas = ", ".join((*chave, *valores))
    with duckdb.connect(str(base), read_only=True) as conexao:
        linhas = conexao.execute(f"select {colunas} from marts.mart_{mart}").fetchall()
    n = len(chave)
    dbt = {linha[:n]: linha[n:] for linha in linhas}
    spark = {tuple(r)[:n]: tuple(r)[n:] for r in do_spark.select(*chave, *valores).collect()}
    em_comum = dbt.keys() & spark.keys()
    diferentes = sum(
        not all(_perto(a, b, folga) for a, b in zip(spark[k], dbt[k], strict=True))
        for k in em_comum
    )
    return Diferenca(
        mart, len(spark), len(spark.keys() - dbt.keys()), len(dbt.keys() - spark.keys()), diferentes
    )
