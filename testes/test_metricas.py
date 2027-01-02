import numpy as np
import pytest
from sklearn.metrics import roc_auc_score, roc_curve

from anteparo.dominio.discriminacao import (
    calibracao,
    cortar_a_fila,
    discriminacao,
    distribuicao,
    leitura_do_psi,
    psi,
)


def test_modelo_perfeito_e_modelo_invertido():
    y = np.array([0, 0, 1, 1])
    assert discriminacao(y, np.array([0.1, 0.2, 0.8, 0.9])).gini == 1
    assert discriminacao(y, np.array([0.9, 0.8, 0.2, 0.1])).gini == -1


def test_escore_igual_para_todos_nao_ordena_nada():
    d = discriminacao(np.array([0, 1, 0, 1]), np.full(4, 0.5))
    assert (d.gini, d.ks) == (0, 0)


@pytest.mark.parametrize("casas", [1, 2, 6])
def test_bate_com_a_biblioteca_mesmo_com_empate(rng, casas):
    y = rng.integers(0, 2, 2000)
    p = np.clip(0.3 * y + rng.random(2000) * 0.7, 0, 1).round(casas)
    d = discriminacao(y, p)
    falso, verdadeiro, _ = roc_curve(y, p, drop_intermediate=False)
    assert d.auc == pytest.approx(roc_auc_score(y, p))
    assert d.ks == pytest.approx((verdadeiro - falso).max())


def test_um_desfecho_so_nao_tem_gini():
    assert np.isnan(discriminacao(np.zeros(5), np.arange(5) / 10).gini)


@pytest.mark.parametrize(
    ("y", "p"), [([0, 1], [0.1]), ([], []), ([0, 2], [0.1, 0.2]), ([0, 1], [0.1, np.nan])]
)
def test_entrada_invalida(y, p):
    with pytest.raises(ValueError):
        discriminacao(np.array(y), np.array(p))


def test_calibracao_de_quem_acerta_e_de_quem_dobra(rng):
    p = rng.random(50_000) * 0.4
    y = rng.random(50_000) < p
    certo, dobrado = calibracao(y, p), calibracao(y, p * 2)
    assert certo.erro < 0.01
    assert certo.previsto_sobre_observado == pytest.approx(1, abs=0.03)
    assert dobrado.previsto_sobre_observado == pytest.approx(2, abs=0.06)
    assert dobrado.brier > certo.brier


def test_faixas_de_calibracao_cobrem_todo_mundo(rng):
    y, p = rng.integers(0, 2, 999), rng.random(999).round(1)
    assert sum(f["clientes"] for f in calibracao(y, p).faixas) == 999


def test_corte_com_conta_feita_a_mao():
    y = np.array([0, 0, 0, 0, 0, 0, 1, 0, 1, 1])
    c = cortar_a_fila(y, np.arange(10) / 10, 0.30)
    assert c.recusados == pytest.approx(0.3)
    assert c.maus_evitados == pytest.approx(2 / 3)
    assert c.bons_recusados == pytest.approx(1 / 7)
    assert c.inadimplencia_dos_aceitos == pytest.approx(1 / 7)


def test_empatado_no_limite_e_recusado_junto():
    c = cortar_a_fila(np.array([0, 1, 0, 1]), np.array([0.1, 0.5, 0.5, 0.5]), 0.25)
    assert c.recusados == pytest.approx(0.75)
    assert c.inadimplencia_dos_aceitos == 0


def test_escore_sem_ordem_recusa_os_dois_lados_por_igual(rng):
    c = cortar_a_fila(rng.random(50_000) < 0.2, rng.random(50_000), 0.20)
    assert c.maus_evitados == pytest.approx(c.bons_recusados, abs=0.02)


def test_recusar_mais_evita_mais_e_custa_mais(rng):
    p = rng.random(20_000)
    y = rng.random(20_000) < p * 0.4
    a, b = cortar_a_fila(y, p, 0.10), cortar_a_fila(y, p, 0.30)
    assert a.maus_evitados < b.maus_evitados
    assert a.bons_recusados < b.bons_recusados
    assert a.inadimplencia_dos_aceitos > b.inadimplencia_dos_aceitos


@pytest.mark.parametrize("parte", [0, 1, -0.1])
def test_parte_recusada_fora_do_intervalo(parte):
    with pytest.raises(ValueError, match="entre 0 e 1"):
        cortar_a_fila(np.array([0, 1]), np.array([0.1, 0.2]), parte)


@pytest.mark.parametrize("y", [np.zeros(4), np.ones(4)])
def test_corte_precisa_dos_dois_desfechos(y):
    with pytest.raises(ValueError, match="dois desfechos"):
        cortar_a_fila(y, np.arange(4) / 4, 0.25)


def test_corte_que_nao_sobra_ninguem():
    with pytest.raises(ValueError, match="todo mundo"):
        cortar_a_fila(np.array([0, 1]), np.full(2, 0.5), 0.20)


def test_psi_zero_na_mesma_populacao_e_alto_quando_muda(rng):
    base = rng.normal(0, 1, 20_000)
    cortes = np.quantile(base, np.linspace(0, 1, 11)[1:-1])
    r = distribuicao(base, cortes)
    assert psi(r, distribuicao(rng.normal(0, 1, 20_000), cortes)) < 0.01
    assert psi(r, distribuicao(rng.normal(1, 1, 20_000), cortes)) > 0.25


def test_psi_aguenta_faixa_que_esvaziou():
    assert np.isfinite(psi(np.array([0.5, 0.5]), np.array([1.0, 0.0])))


def test_psi_recusa_faixas_diferentes():
    with pytest.raises(ValueError, match="mesmas faixas"):
        psi(np.array([0.5, 0.5]), np.array([0.2, 0.3, 0.5]))
    with pytest.raises(ValueError, match="não há valores"):
        distribuicao(np.array([]), np.array([1.0]))


@pytest.mark.parametrize(
    ("valor", "nome"), [(0.05, "estável"), (0.10, "atenção"), (0.25, "mudou"), (3, "mudou")]
)
def test_leitura_do_psi(valor, nome):
    assert leitura_do_psi(valor) == nome
