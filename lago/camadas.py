"""Da carteira bruta aos números do painel, só com transformações puras.

Cada função recebe e devolve tabelas do Spark, sem ler nem gravar nada. As
regras são as mesmas dos modelos em transformacao/models.
"""

from __future__ import annotations

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

MEDIDAS = (
    "carteira_ativa",
    "parcelas_vencidas_15_a_90",
    "carteira_inadimplente",
    "ativo_problematico",
)
CHAVE_DO_PRODUTO = ("modalidade", "submodalidade")
CHAVE_DO_TOMADOR = ("cliente", "porte", "ocupacao")


def identificador(*colunas: str) -> Column:
    """Chave calculada do próprio conteúdo.

    Numerar as linhas exigiria juntar tudo em uma máquina e mudaria os números
    quando entrasse um produto novo. O hash dá o mesmo resultado em qualquer
    máquina e em qualquer carga.
    """
    return F.xxhash64(*colunas)


def taxa(parte: Column, todo: Column) -> Column:
    """Parte da carteira, com nulo quando não há carteira. Zero seria mentira."""
    return F.round(F.when(todo != 0, parte / todo), 6)


def _limpo(coluna: str) -> Column:
    return F.trim(F.regexp_replace(coluna, r"\s+", " "))


def prata(bronze: DataFrame) -> DataFrame:
    sem_ex = F.regexp_replace("modalidade", r"\(ex-.*\)", "")
    return bronze.select(
        F.last_day(F.to_date("data_base")).alias("mes"),
        "uf",
        "segmento",
        "cliente",
        F.trim("cnae_ocupacao").alias("ocupacao"),
        F.trim("porte").alias("porte"),
        F.trim(F.regexp_replace(sem_ex, r"\s+", " ")).alias("modalidade"),
        _limpo("submodalidade").alias("submodalidade"),
        "carteira_ativa",
        F.col("vencido_de_15_ate_90_dias").alias("parcelas_vencidas_15_a_90"),
        F.col("carteira_inadimplencia").alias("carteira_inadimplente"),
        "ativo_problematico",
        "operacoes_abertas",
        "grupos_sob_sigilo",
    )


def dim_produto(carteira: DataFrame, regras: DataFrame) -> DataFrame:
    """Família de cada produto: vale a primeira regra que casa, na ordem da tabela."""
    pares = carteira.select(*CHAVE_DO_PRODUTO).distinct()
    r = regras.select(
        F.coalesce("modalidade_contem", F.lit("")).alias("m"),
        F.coalesce("submodalidade_contem", F.lit("")).alias("s"),
        F.col("ordem").cast("int").alias("ordem"),
        "produto",
        "grupo",
    )
    casa = F.lower("modalidade").contains(F.col("m")) & F.lower("submodalidade").contains(
        F.col("s")
    )
    primeira = Window.partitionBy(*CHAVE_DO_PRODUTO).orderBy("ordem")
    return (
        pares.join(F.broadcast(r), casa)
        .withColumn("posicao", F.row_number().over(primeira))
        .where("posicao = 1")
        .select(
            identificador(*CHAVE_DO_PRODUTO).alias("id_produto"),
            *CHAVE_DO_PRODUTO,
            "produto",
            "grupo",
        )
    )


def dim_tomador(carteira: DataFrame, portes: DataFrame) -> DataFrame:
    p = portes.select(
        "cliente", "porte", "porte_curto", F.col("ordem").cast("int").alias("ordem_do_porte")
    )
    return (
        carteira.select(*CHAVE_DO_TOMADOR)
        .distinct()
        .join(F.broadcast(p), ["cliente", "porte"], "left")
        .select(
            identificador(*CHAVE_DO_TOMADOR).alias("id_tomador"),
            *CHAVE_DO_TOMADOR,
            "porte_curto",
            "ordem_do_porte",
        )
    )


def fato_carteira(carteira: DataFrame) -> DataFrame:
    """Como a chave sai do conteúdo, o fato não precisa cruzar com as dimensões."""
    return carteira.groupBy(
        "mes",
        "uf",
        "segmento",
        identificador(*CHAVE_DO_PRODUTO).alias("id_produto"),
        identificador(*CHAVE_DO_TOMADOR).alias("id_tomador"),
    ).agg(*[F.sum(m).alias(m) for m in MEDIDAS])


def celulas(fato: DataFrame, produto: DataFrame, tomador: DataFrame) -> DataFrame:
    """Mês, estado, tipo de cliente e família de produto: a base dos três marts."""
    return (
        fato.join(F.broadcast(tomador.select("id_tomador", "cliente")), "id_tomador")
        .join(F.broadcast(produto.select("id_produto", "produto")), "id_produto")
        .groupBy("mes", "uf", "cliente", "produto")
        .agg(*[F.sum(m).alias(m) for m in MEDIDAS])
    )


def mart_panorama_mes(celula: DataFrame) -> DataFrame:
    soma = celula.groupingSets([("mes", "cliente"), ("mes",)], "mes", "cliente").agg(
        *[F.sum(m).alias(m) for m in MEDIDAS]
    )
    w = Window.partitionBy("cliente").orderBy("mes")
    inadimplencia = taxa(F.col("carteira_inadimplente"), F.col("carteira_ativa"))
    return (
        soma.withColumn("cliente", F.coalesce("cliente", F.lit("Total")))
        .withColumn("inadimplencia", inadimplencia)
        .select(
            "mes",
            "cliente",
            F.col("carteira_ativa").alias("carteira"),
            "inadimplencia",
            taxa(F.col("ativo_problematico"), F.col("carteira_ativa")).alias("ativo_problematico"),
            (F.col("carteira_ativa") / F.lag("carteira_ativa", 12).over(w) - 1).alias(
                "crescimento_12m"
            ),
            (F.col("inadimplencia") - F.lag("inadimplencia", 12).over(w)).alias("variacao_12m"),
        )
    )


def mart_produto_mes(celula: DataFrame) -> DataFrame:
    soma = celula.groupBy("mes", "cliente", "produto").agg(*[F.sum(m).alias(m) for m in MEDIDAS])
    do_mes = Window.partitionBy("mes", "cliente")
    total = F.col("carteira_ativa")
    return soma.select(
        "mes",
        "cliente",
        "produto",
        total.alias("carteira"),
        (total / F.sum("carteira_ativa").over(do_mes)).alias("parte"),
        taxa(F.col("carteira_inadimplente"), total).alias("inadimplencia"),
        taxa(F.col("parcelas_vencidas_15_a_90"), total).alias("parcelas_15_a_90"),
    )


def mart_uf_mes(celula: DataFrame, ufs: DataFrame) -> DataFrame:
    """Inadimplência por estado, bruta e com a mistura de produtos do país."""
    c = celula.select(
        "mes",
        "uf",
        "cliente",
        "produto",
        F.col("carteira_ativa").alias("carteira"),
        F.col("carteira_inadimplente").alias("inadimplente"),
    )
    do_mes = Window.partitionBy("mes", "cliente")
    pais = (
        c.groupBy("mes", "cliente", "produto")
        .agg(F.sum("carteira").alias("do_pais"), F.sum("inadimplente").alias("ruim"))
        .select(
            "mes",
            "cliente",
            "produto",
            (F.col("do_pais") / F.sum("do_pais").over(do_mes)).alias("peso"),
            F.when(F.col("do_pais") != 0, F.col("ruim") / F.col("do_pais")).alias("taxa_do_pais"),
        )
    )
    estados = c.select("mes", "uf", "cliente").distinct()
    no_estado = F.when(F.col("carteira") != 0, F.col("inadimplente") / F.col("carteira"))
    return (
        estados.join(pais, ["mes", "cliente"])
        .join(c, ["mes", "uf", "cliente", "produto"], "left")
        .groupBy("mes", "uf", "cliente")
        .agg(
            F.sum("carteira").alias("carteira"),
            taxa(F.sum("inadimplente"), F.sum("carteira")).alias("inadimplencia"),
            # Produto sem carteira no estado entra com a taxa do país.
            F.round(F.sum(F.col("peso") * F.coalesce(no_estado, F.col("taxa_do_pais"))), 6).alias(
                "inadimplencia_ajustada"
            ),
        )
        .join(F.broadcast(ufs.select("uf", "estado", "regiao")), "uf")
        .select(
            *("mes", "uf", "estado", "regiao", "cliente"),
            *("carteira", "inadimplencia", "inadimplencia_ajustada"),
        )
    )
