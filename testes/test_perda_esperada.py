import numpy as np
import pytest

from anteparo.dominio.perda_esperada import (
    CriterioDeTransferencia,
    Estagio,
    classificar,
    curva_individual,
    provisionar,
)

CRITERIO = CriterioDeTransferencia(razao=2, diferenca=0.03)


@pytest.mark.parametrize(
    ("faixa", "agora", "antes", "esperado"),
    [
        (0, 0.05, 0.05, Estagio.UM),
        (0, 0.10, 0.05, Estagio.DOIS),
        (0, 0.002, 0.001, Estagio.UM),  # dobrou, mas segue irrelevante
        (0, 0.36, 0.30, Estagio.UM),  # subiu 6 pontos, mas longe de dobrar
        (1, 0.05, 0.05, Estagio.DOIS),  # atraso basta
        (2, 1.00, 0.05, Estagio.TRES),
        (2, 0.01, 0.01, Estagio.TRES),  # 90 dias prevalece sobre qualquer escore
    ],
)
def test_estagio(faixa, agora, antes, esperado):
    e = classificar(np.array([faixa]), np.array([agora]), np.array([antes]), CRITERIO)
    assert e[0] == esperado


def test_criterio_mais_frouxo_nunca_tira_do_estagio_2(rng):
    faixa, agora, antes = np.zeros(500, dtype=int), rng.random(500), rng.random(500) / 3
    apertado = classificar(faixa, agora, antes, CriterioDeTransferencia(3, 0.03))
    frouxo = classificar(faixa, agora, antes, CriterioDeTransferencia(1.5, 0.03))
    assert (frouxo >= apertado).all()


@pytest.mark.parametrize("ruim", [{"razao": 0.5}, {"diferenca": -0.1}, {"diferenca": 1}])
def test_criterio_sem_sentido(ruim):
    with pytest.raises(ValueError, match="razão começa em 1"):
        CriterioDeTransferencia(**ruim)


def _curva(mensal, meses=24):
    return (1 - (1 - mensal) ** np.arange(1, meses + 1))[None, :]


def test_curva_passa_pela_chance_de_doze_meses():
    por_mes = curva_individual(np.array([0.3]), _curva(0.01))
    assert por_mes[0, :12].sum() == pytest.approx(0.3)
    assert (por_mes >= 0).all() and por_mes.sum() < 1


def test_mesma_chance_da_faixa_devolve_a_curva_da_faixa():
    curva = _curva(0.02)
    por_mes = curva_individual(curva[:, 11], curva)
    assert np.cumsum(por_mes, axis=1) == pytest.approx(curva)


@pytest.mark.parametrize(
    ("curva", "erro"),
    [(_curva(0.01, 11), "12 meses"), (_curva(0.01)[:, ::-1], "não pode diminuir")],
)
def test_curva_invalida(curva, erro):
    with pytest.raises(ValueError, match=erro):
        curva_individual(np.array([0.1]), curva)


def _provisionar(estagio, juros=0.0, lgd=0.5, exposicao=1000.0):
    por_mes = np.full((1, 24), 0.01)
    return provisionar(np.array([estagio]), por_mes, lgd, np.array([exposicao]), juros)


def test_estagio_1_conta_doze_meses_e_o_2_conta_todos():
    assert _provisionar(1).valor[0] == pytest.approx(0.12 * 0.5 * 1000)
    assert _provisionar(2).valor[0] == pytest.approx(0.24 * 0.5 * 1000)


def test_estagio_3_perde_tudo_que_nao_recupera():
    p = _provisionar(3, juros=0.2)
    assert p.valor[0] == pytest.approx(500)
    assert p.chance[0] == 1


def test_desconto_mes_a_mes_na_mao():
    p = _provisionar(1, juros=0.12)
    esperado = sum(0.01 * 1.12 ** (-m / 12) for m in range(1, 13)) * 0.5 * 1000
    assert p.valor[0] == pytest.approx(esperado)


@pytest.mark.parametrize(
    "ruim", [{"lgd": 1.2}, {"exposicao": -1.0}, {"exposicao": np.nan}, {"juros": -0.1}]
)
def test_entrada_impossivel_e_recusada(ruim):
    with pytest.raises(ValueError):
        _provisionar(1, **ruim)


def test_resumo_fecha_com_os_contratos():
    n = 6
    p = provisionar(
        np.array([1, 1, 1, 2, 2, 3]), np.full((n, 12), 0.01), 0.6, np.arange(1.0, n + 1), 0.1
    )
    linhas = p.resumo()
    total = linhas.pop()
    for campo in ("contratos", "exposicao", "provisao"):
        assert sum(linha[campo] for linha in linhas) == pytest.approx(total[campo])
    assert total["cobertura"] == pytest.approx(p.valor.sum() / p.exposicao.sum())


def test_estagio_vazio_nao_divide_por_zero():
    assert _provisionar(1).resumo()[2] == {
        "estagio": "estágio 3",
        "contratos": 0,
        "exposicao": 0.0,
        "provisao": 0.0,
        "cobertura": 0.0,
    }
