import pytest
from pyspark.sql import functions as F

from lago.contrato import BRONZE, ContratoQuebrado, conferir


def test_amostra_real_cumpre_o_contrato(bruto):
    assert conferir(bruto).columns == BRONZE.names


def test_coluna_nova_nao_atrapalha(linhas):
    assert "novidade" not in conferir(linhas().withColumn("novidade", F.lit(1))).columns


def test_coluna_que_sumiu_para_a_carga(linhas):
    with pytest.raises(ContratoQuebrado, match="carteira_ativa"):
        conferir(linhas().drop("carteira_ativa"))


def test_numero_que_virou_texto_para_a_carga(linhas):
    trocado = linhas().withColumn("carteira_ativa", F.lit("100,00"))
    with pytest.raises(ContratoQuebrado, match="string no lugar de double"):
        conferir(trocado)
