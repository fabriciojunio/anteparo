"""Mesma amostra real, dois motores, um número."""

import pytest
from pyspark.sql import functions as F

from lago import camadas, paridade
from lago.carga import referencia


@pytest.fixture(scope="module")
def marts(spark, carteira):
    celula = camadas.celulas(
        camadas.fato_carteira(carteira),
        camadas.dim_produto(carteira, referencia(spark, "produtos")),
        camadas.dim_tomador(carteira, referencia(spark, "portes")),
    ).cache()
    return {
        "panorama_mes": camadas.mart_panorama_mes(celula),
        "produto_mes": camadas.mart_produto_mes(celula),
        "uf_mes": camadas.mart_uf_mes(celula, referencia(spark, "ufs")),
    }


@pytest.mark.parametrize("mart", paridade.MARTS)
def test_spark_e_dbt_dao_o_mesmo_numero(marts, base_do_dbt, mart):
    d = paridade.comparar(mart, marts[mart], base_do_dbt)
    assert d.linhas > 0
    assert d.igual, d


def test_a_comparacao_percebe_diferenca(marts, base_do_dbt):
    torto = marts["uf_mes"].withColumn("inadimplencia", F.col("inadimplencia") + 1e-4)
    assert paridade.comparar("uf_mes", torto, base_do_dbt).valores_diferentes > 0
    menos = marts["uf_mes"].where("cliente = 'PF'")
    assert paridade.comparar("uf_mes", menos, base_do_dbt).so_no_dbt > 0
