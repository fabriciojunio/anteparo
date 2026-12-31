from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from anteparo.adaptadores.contratos import colunas
from anteparo.aplicacao.ajuste import conferir_no_tempo, monitorar
from anteparo.aplicacao.provisao import Carteira, Hipoteses, ponderar, sensibilidade
from anteparo.aplicacao.treino import (
    ajustar_escore,
    diferenca_de_gini,
    prever_regra,
    treinar,
)
from anteparo.dominio.cenarios import Cenario
from anteparo.dominio.perda_esperada import CriterioDeTransferencia

H, CRITERIO = Hipoteses(), CriterioDeTransferencia()


@pytest.fixture(scope="module")
def resultado(contratos):
    return treinar(contratos.variaveis, contratos.desfecho, contratos.variaveis_com_sensiveis, 3, 1)


@pytest.fixture(scope="module")
def carteira(contratos, modelo):
    return Carteira.montar(contratos, modelo.escore, modelo.ancora, modelo.curva, modelo.consumo)


def test_cliente_lacrado_nunca_esta_no_treino(resultado, contratos):
    assert not set(resultado.treino) & set(resultado.lacrado)
    assert len(resultado.treino) + len(resultado.lacrado) == len(contratos)


def test_treino_repete_o_mesmo_resultado(contratos, resultado):
    outro = treinar(
        contratos.variaveis, contratos.desfecho, contratos.variaveis_com_sensiveis, 3, 1
    )
    assert outro.previsto["escore"].tolist() == resultado.previsto["escore"].tolist()


def test_escore_ganha_da_regra_de_planilha(resultado, contratos):
    r = resultado.comparar(contratos.desfecho, 200)
    assert r["candidatos"]["escore"]["gini"] > r["candidatos"]["regra"]["gini"]
    assert r["candidatos"]["escore"]["previsto_sobre_observado"] == pytest.approx(1, abs=0.1)
    for d in r["diferencas"].values():
        assert d["menor"] <= d["gini"] <= d["maior"]


def test_regra_devolve_a_taxa_do_treino():
    p = prever_regra(np.array([0, 0, 1, 5]), np.array([0, 1, 1, 1]), np.array([0, 1, 2, 9]))
    assert p.tolist() == [0.5, 1, 0.75, 1]


def test_modelo_contra_ele_mesmo_nao_tem_diferenca(resultado, contratos):
    y, p = contratos.desfecho[resultado.lacrado], resultado.previsto["escore"]
    assert diferenca_de_gini(y, p, p, 50) == (0, 0, 0)


def test_sem_informacao_nao_ha_escore(rng):
    x = pd.DataFrame({"igual": np.ones(500)})
    with pytest.raises(ValueError, match="nenhuma variável"):
        ajustar_escore(x, rng.integers(0, 2, 500))


def test_media_de_cada_faixa_e_a_da_matriz(carteira, modelo):
    for f in (0, 1):
        assert carteira.chance_12m[carteira.faixa == f].mean() == pytest.approx(modelo.curva[11, f])
    assert (carteira.chance_12m[carteira.faixa == 2] == 1).all()


def test_provisao_cresce_com_o_estagio_e_cabe_na_exposicao(carteira):
    p = carteira.provisionar(H, CRITERIO)
    c1, c2, c3, _ = (linha["cobertura"] for linha in p.resumo())
    assert c1 < c2 < c3 == pytest.approx(H.lgd)
    assert (p.valor <= p.exposicao).all()


def test_cartao_bloqueado_nao_consome_mais_limite(carteira):
    p = carteira.provisionar(H, CRITERIO)
    m = carteira.faixa == 2
    assert p.exposicao[m] == pytest.approx(carteira.saldo[m])
    assert (p.exposicao[~m] >= carteira.saldo[~m]).all()


def test_cenarios_ponderados(carteira):
    cenarios = (Cenario("bom", 0.5, 0.8), Cenario("ruim", 0.5, 1.4))
    r = ponderar(carteira, cenarios, H, CRITERIO)
    bom, ruim = (c["provisao"] for c in r["cenarios"])
    assert bom < r["provisao_ponderada"] < ruim
    assert r["provisao_ponderada"] == pytest.approx((bom + ruim) / 2)
    with pytest.raises(ValueError, match="somar 1"):
        ponderar(carteira, cenarios[:1], H, CRITERIO)


def test_sensibilidade_anda_para_o_lado_certo(carteira):
    s = {(i["hipotese"], i["valor"]): i["variacao"] for i in sensibilidade(carteira, H, CRITERIO)}
    # A perda depois da cobrança multiplica tudo: a provisão anda na mesma proporção.
    assert s["perda depois da cobrança", "45%"] == pytest.approx(0.45 / 0.65 - 1)
    assert s["perda depois da cobrança", "85%"] == pytest.approx(0.85 / 0.65 - 1)
    assert s["juros ao ano", "30%"] < 0 < s["juros ao ano", "12%"]
    assert s["razão para o estágio 2", "3"] <= 0 <= s["razão para o estágio 2", "1,5"]
    assert s["meses de exposição", "12"] < 0
    assert s["consumo do limite livre", "zero"] < 0


def test_exposicao_menor_que_um_ano_ainda_conta_um_ano(carteira):
    curta = carteira.provisionar(replace(H, meses_de_exposicao=6), CRITERIO)
    ano = carteira.provisionar(replace(H, meses_de_exposicao=12), CRITERIO)
    assert curta.valor.sum() == ano.valor.sum()


def test_monitoramento_fica_quieto_e_avisa_quando_muda(modelo, contratos):
    x = colunas(contratos.variaveis)
    assert {i["leitura"] for i in monitorar(modelo, x)} == {"estável"}
    x["atraso_atual"] = x["atraso_atual"] + 2
    mudou = {i["medida"] for i in monitorar(modelo, x) if i["leitura"] == "mudou"}
    assert {"pontos", "atraso_atual"} <= mudou


def test_conferencia_no_tempo(contratos):
    linhas = conferir_no_tempo(contratos)
    assert [i["faixa"] for i in linhas] == ["em dia", "em atraso"]
    assert linhas[0]["previsto"] < linhas[1]["previsto"]
    with pytest.raises(ValueError, match="meses comparáveis"):
        conferir_no_tempo(contratos, 3, 3)
