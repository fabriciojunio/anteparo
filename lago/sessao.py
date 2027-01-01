"""Cria a sessão do Spark. Fora daqui ninguém configura nada."""

from __future__ import annotations

from pyspark.sql import SparkSession


def abrir(nome: str = "anteparo", delta: bool = True, memoria: str = "2g") -> SparkSession:
    """Sessão local. No Databricks a sessão já existe e este módulo não é usado."""
    construtor = (
        SparkSession.builder.appName(nome)
        .master("local[*]")
        .config("spark.driver.memory", memoria)
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "8")
        # Data inválida vira erro em vez de nulo silencioso.
        .config("spark.sql.ansi.enabled", "true")
        .config("spark.sql.session.timeZone", "UTC")
    )
    if delta:
        from delta import configure_spark_with_delta_pip

        construtor = configure_spark_with_delta_pip(
            construtor.config(
                "spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension"
            ).config(
                "spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog",
            )
        )
    sessao = construtor.getOrCreate()
    sessao.sparkContext.setLogLevel("ERROR")
    return sessao
