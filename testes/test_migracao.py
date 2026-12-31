import numpy as np
import pytest

from anteparo.dominio.migracao import (
    Migracao,
    contar_passagens,
    faixas_de_atraso,
    intervalo_da_chance,
)
from anteparo.dominio.migracao import teste_de_memoria as memoria


def test_faixas_seguem_os_meses_de_atraso():
    assert faixas_de_atraso(np.array([0, 1, 2, 3, 8])).tolist() == [0, 1, 1, 2, 2]


@pytest.mark.parametrize("ruim", [[-1.0], [np.nan]])
def test_atraso_impossivel_e_recusado(ruim):
    with pytest.raises(ValueError, match="negativo nem ausente"):
        faixas_de_atraso(np.array(ruim))


def test_conta_cada_passagem_uma_vez():
    c = contar_passagens(np.array([[0, 0, 1], [1, 2, 2]]))
    assert c.tolist() == [[1, 1, 0], [0, 0, 1], [0, 0, 1]]


def test_peso_repete_o_cliente_inteiro():
    h = np.array([[0, 1, 1], [0, 0, 0]])
    assert (
        contar_passagens(h, np.array([3, 0])).tolist()
        == contar_passagens(np.repeat(h[:1], 3, axis=0)).tolist()
    )


def test_historico_de_um_mes_nao_tem_passagem():
    with pytest.raises(ValueError, match="dois meses"):
        contar_passagens(np.array([[0], [1]]))


def test_doze_meses_na_mao():
    """Com uma passagem só, a conta de juros compostos resolve sem matriz."""
    m = Migracao.de_contagens(np.array([[99, 0, 1], [0, 1, 1], [0, 0, 1]]))
    assert m.chance_acumulada(12)[-1, 0] == pytest.approx(1 - 0.99**12)


def test_inadimplente_nao_volta():
    m = Migracao.de_contagens(np.array([[9, 1, 0], [1, 8, 1], [50, 50, 0]]))
    assert m.matriz[2].tolist() == [0, 0, 1]
    assert (m.chance_acumulada(12)[:, 2] == 1).all()


def test_linhas_somam_um_e_a_chance_so_cresce(contratos):
    m = Migracao.de_historico(contratos.faixas_comparaveis)
    assert m.matriz.sum(axis=1) == pytest.approx(1)
    assert (np.diff(m.chance_acumulada(36), axis=0) >= 0).all()


def test_meses_somados_dao_o_acumulado(contratos):
    m = Migracao.de_historico(contratos.faixas_comparaveis)
    assert m.chance_no_mes(24).sum(axis=0)[:2] == pytest.approx(m.chance_acumulada(24)[-1][:2])


def test_faixa_sem_passagem_e_avisada():
    with pytest.raises(ValueError, match="em atraso"):
        Migracao.de_contagens(np.array([[1, 0, 0], [0, 0, 0], [0, 0, 1]]))


def test_horizonte_precisa_ser_positivo():
    m = Migracao.de_contagens(np.ones((3, 3)))
    with pytest.raises(ValueError, match="ao menos um mês"):
        m.chance_acumulada(0)


def test_intervalo_contem_a_estimativa_e_repete(contratos):
    h = contratos.faixas_comparaveis
    ponto = Migracao.de_historico(h).chance_acumulada(12)[-1]
    menor, maior = intervalo_da_chance(h, 12, 100)
    assert (menor[:2] < ponto[:2]).all() and (ponto[:2] < maior[:2]).all()
    assert intervalo_da_chance(h, 12, 100)[0].tolist() == menor.tolist()


def test_memoria_so_mostra_grupo_com_gente(contratos):
    linhas = memoria(contratos.faixas_comparaveis)
    assert linhas
    assert all(linha["n"] >= 100 for linha in linhas)
