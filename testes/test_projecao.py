import numpy as np
import pytest

from anteparo.dominio.projecao import andar_para_frente, prever_adiante, sinais


@pytest.fixture
def serie(rng):
    """Inadimplência que responde aos juros seis meses depois."""
    n = 180
    juros = 10 + np.cumsum(rng.normal(0, 0.3, n))
    defasado = np.concatenate([np.full(6, juros[0]), juros[:-6]])
    taxa = 5 + 0.3 * (defasado - 10) + rng.normal(0, 0.05, n)
    return taxa, juros, np.full(n, 25.0)


def test_ganha_do_palpite_quando_ha_relacao(serie):
    p = andar_para_frente(serie[0], sinais(*serie))
    assert p.ganho > 0.3
    menor, maior = p.intervalo_do_ganho()
    assert menor < p.ganho < maior


def test_nao_inventa_ganho_em_ruido(rng):
    taxa = 5 + np.cumsum(rng.normal(0, 0.1, 180))
    outra = 10 + np.cumsum(rng.normal(0, 0.1, 180))
    p = andar_para_frente(taxa, sinais(taxa, outra, np.full(180, 25.0)))
    assert p.ganho < 0.15


@pytest.mark.parametrize("horizonte", [3, 6, 12])
def test_mudar_o_futuro_nao_muda_a_previsao(serie, horizonte):
    """Se trocar os meses seguintes altera uma previsão, ela olhou o futuro."""
    x = sinais(*serie)[:, [0]]
    corte = 130
    trocada = serie[0].copy()
    trocada[corte + 1 :] += 50
    x_trocado = sinais(trocada, *serie[1:])[:, [0]]
    a = andar_para_frente(serie[0], x, horizonte)
    b = andar_para_frente(trocada, x_trocado, horizonte)
    antes = a.posicao <= corte
    assert antes.sum() > 20
    assert a.modelo[antes].tolist() == b.modelo[b.posicao <= corte].tolist()


def test_renda_entra_com_um_mes_de_defasagem():
    n = 30
    renda = np.arange(n, dtype=float) ** 2
    x = sinais(np.zeros(n), np.zeros(n), renda)
    assert x[20, 2] == renda[19] - renda[7]


def test_serie_curta_e_avisada():
    taxa = np.linspace(4, 5, 40)
    with pytest.raises(ValueError, match="curta demais"):
        andar_para_frente(taxa, sinais(taxa, taxa, taxa))


def test_intervalo_precisa_de_dois_blocos(serie):
    p = andar_para_frente(serie[0], sinais(*serie))
    with pytest.raises(ValueError, match="dois blocos"):
        p.intervalo_do_ganho(bloco=100)


def test_previsao_adiante_precisa_do_ultimo_mes(serie):
    x = sinais(*serie)
    assert np.isfinite(prever_adiante(serie[0], x))
    x[-1] = np.nan
    with pytest.raises(ValueError, match="falta dado"):
        prever_adiante(serie[0], x)
