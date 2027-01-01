import numpy as np
import pytest

from anteparo.dominio.ancora import Ancora, deslocamento, logito, sigmoide
from anteparo.dominio.cenarios import Cenario, aplicar, da_historia


def test_media_da_faixa_vira_a_da_matriz_sem_mudar_a_ordem(rng):
    p, faixa = rng.uniform(0.05, 0.9, 1000), rng.integers(0, 2, 1000)
    a = Ancora.ajustar(p, faixa, np.array([0.07, 0.21, 1.0]))
    novo = a.aplicar(p, faixa)
    for f, media in ((0, 0.07), (1, 0.21)):
        m = faixa == f
        assert novo[m].mean() == pytest.approx(media)
        assert (np.argsort(novo[m]) == np.argsort(p[m])).all()


def test_quem_ja_inadimpliu_tem_chance_um():
    a = Ancora.ajustar(np.array([0.2, 0.5]), np.array([0, 2]), np.array([0.1, 0.2, 1.0]))
    assert a.aplicar(np.array([0.2, 0.5]), np.array([0, 2])).tolist() == pytest.approx([0.1, 1.0])


def test_faixa_que_o_ajuste_nao_viu_e_recusada():
    a = Ancora.ajustar(np.array([0.2]), np.array([0]), np.array([0.1, 0.2, 1.0]))
    with pytest.raises(ValueError, match="sem ancoragem"):
        a.aplicar(np.array([0.2]), np.array([1]))


@pytest.mark.parametrize("media", [0, 1, 1.5])
def test_media_impossivel(media):
    with pytest.raises(ValueError, match="média alvo"):
        deslocamento(np.array([0.5]), media)


def test_ninguem_para_ancorar():
    with pytest.raises(ValueError, match="não há cliente"):
        deslocamento(np.array([]), 0.5)


def test_logito_e_sigmoide_se_desfazem(rng):
    p = rng.uniform(0.001, 0.999, 100)
    assert sigmoide(logito(p)) == pytest.approx(p)


def test_cenarios_saem_da_historia_em_ordem(rng):
    c = da_historia(5 + np.cumsum(rng.normal(0, 0.1, 150)))
    assert [x.nome for x in c] == ["favorável", "base", "adverso"]
    assert sum(x.peso for x in c) == pytest.approx(1)
    assert c[0].razao < c[1].razao < c[2].razao


def test_media_dos_cenarios_e_a_media_da_historia(rng):
    taxa = 5 + np.cumsum(rng.normal(0, 0.1, 150))
    media = (taxa[12:] / taxa[:-12]).mean()
    assert sum(c.peso * c.razao for c in da_historia(taxa)) == pytest.approx(media)


@pytest.mark.parametrize("taxa", [np.ones(20), np.zeros(60), np.full(60, np.nan)])
def test_historia_insuficiente(taxa):
    with pytest.raises(ValueError, match="a série precisa"):
        da_historia(taxa)


def test_cenario_adverso_nunca_passa_de_um():
    p = np.array([0.01, 0.5, 0.99])
    pior = aplicar(p, Cenario("adverso", 1, 3.0))
    assert (pior > p).all() and (pior < 1).all()
    assert aplicar(p, Cenario("base", 1, 1.0)) == pytest.approx(p)
