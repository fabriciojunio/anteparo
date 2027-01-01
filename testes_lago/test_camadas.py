from datetime import date

import pytest
from pyspark.errors import PySparkException

from lago import camadas
from lago.carga import referencia


def _uma(tabela):
    (linha,) = tabela.collect()
    return linha


def test_prata_limpa_nomes_e_fecha_o_mes(linhas):
    r = _uma(camadas.prata(linhas({"data_base": "2026-10-01"})))
    assert r.mes == date(2026, 10, 31)
    assert r.ocupacao == "Aposentado"
    assert r.modalidade == "Empréstimos pessoais"
    assert r.submodalidade == "Crédito pessoal com consignação"


def test_data_invalida_e_erro_e_nao_nulo(linhas):
    with pytest.raises(PySparkException):
        camadas.prata(linhas({"data_base": "2026-13-45"})).collect()


def test_vale_a_primeira_regra_de_produto(spark, linhas):
    """Capital de giro com garantia de imóvel casa com duas; vence a de menor ordem."""
    sub = {"submodalidade": "Capital de giro com home equity"}
    tabela = camadas.dim_produto(camadas.prata(linhas(sub)), referencia(spark, "produtos"))
    assert _uma(tabela).produto == "Capital de giro"


def test_produto_desconhecido_cai_em_sem_familia(spark, linhas):
    novo = {"modalidade": "Criada ontem", "submodalidade": "Nunca vista"}
    tabela = camadas.dim_produto(camadas.prata(linhas(novo)), referencia(spark, "produtos"))
    assert _uma(tabela).produto == "Sem família"


def test_chave_nao_muda_quando_entra_produto_novo(spark, linhas):
    regras = referencia(spark, "produtos")
    antes = _uma(camadas.dim_produto(camadas.prata(linhas()), regras))
    novo = {"modalidade": "A primeira da lista", "submodalidade": "AAA"}
    depois = camadas.dim_produto(camadas.prata(linhas({}, novo)), regras).collect()
    assert antes.id_produto in {r.id_produto for r in depois if r.produto == antes.produto}


def test_fato_soma_linhas_do_mesmo_grupo(linhas):
    fato = _uma(camadas.fato_carteira(camadas.prata(linhas({}, {}))))
    assert (fato.carteira_ativa, fato.carteira_inadimplente) == (200.0, 8.0)


def test_carteira_zerada_nao_vira_taxa_zero(spark, linhas):
    zerada = {"carteira_ativa": 0.0, "carteira_inadimplencia": 0.0}
    c = camadas.prata(linhas(zerada))
    celula = camadas.celulas(
        camadas.fato_carteira(c),
        camadas.dim_produto(c, referencia(spark, "produtos")),
        camadas.dim_tomador(c, referencia(spark, "portes")),
    )
    assert {r.inadimplencia for r in camadas.mart_panorama_mes(celula).collect()} == {None}


def test_taxa_ajustada_usa_a_mistura_do_pais(spark):
    """Conta feita à mão.

    SP: 100 em consignado (taxa 2%) e 100 em rotativo (taxa 10%). RR: só 100 em
    rotativo, taxa 20%. No país o consignado pesa 1/3 com taxa 2%; o rotativo,
    2/3 com taxa 15%. RR não tem consignado, então entra com os 2% do país:
    1/3 x 2% + 2/3 x 20% = 14%.
    """
    mes = date(2026, 10, 31)
    celula = spark.createDataFrame(
        [
            (mes, "SP", "PF", "Consignado", 100.0, 2.0),
            (mes, "SP", "PF", "Rotativo", 100.0, 10.0),
            (mes, "RR", "PF", "Rotativo", 100.0, 20.0),
        ],
        "mes date, uf string, cliente string, produto string, "
        "carteira_ativa double, carteira_inadimplente double",
    )
    r = {x.uf: x for x in camadas.mart_uf_mes(celula, referencia(spark, "ufs")).collect()}
    assert r["RR"].inadimplencia == pytest.approx(0.20)
    assert r["RR"].inadimplencia_ajustada == pytest.approx(0.14)
    assert r["RR"].regiao == "Norte"
