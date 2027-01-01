"""O formato que a origem prometeu. Mudou, a carga para antes de gravar."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql.types import DoubleType, LongType, StringType, StructField, StructType

_TEXTOS = [
    "data_base",
    "uf",
    "segmento",
    "cliente",
    "cnae_ocupacao",
    "porte",
    "modalidade",
    "submodalidade",
]
_VALORES = [
    "carteira_a_vencer",
    "vencido_de_15_ate_90_dias",
    "vencido_acima_de_90_dias",
    "carteira_ativa",
    "carteira_inadimplencia",
    "ativo_problematico",
]
_CONTAGENS = ["operacoes_abertas", "grupos_sob_sigilo"]

BRONZE = StructType(
    [StructField(c, StringType()) for c in _TEXTOS]
    + [StructField(c, DoubleType()) for c in _VALORES]
    + [StructField(c, LongType()) for c in _CONTAGENS]
)


class ContratoQuebrado(ValueError):
    pass


def conferir(quadro: DataFrame) -> DataFrame:
    """Coluna nova é aceita e ignorada; coluna que some ou muda de tipo, não."""
    recebido = {c.name: c.dataType for c in quadro.schema.fields}
    faltando = [c.name for c in BRONZE if c.name not in recebido]
    trocadas = [
        f"{c.name} ({recebido[c.name].simpleString()} no lugar de {c.dataType.simpleString()})"
        for c in BRONZE
        if c.name in recebido and recebido[c.name] != c.dataType
    ]
    if faltando or trocadas:
        raise ContratoQuebrado(f"faltam {faltando}; tipo trocado em {trocadas}")
    return quadro.select(*BRONZE.names)
