import numpy as np
import pytest

from anteparo.adaptadores.contratos import colunas
from anteparo.dominio.escore import CHANCES_NA_BASE, PONTOS_BASE, Escore, Variavel, cortar


def test_corte_deixa_o_risco_andar_num_sentido_so(rng):
    v = rng.random(5000)
    y = rng.random(5000) < 0.1 + 0.4 * v
    w = np.diff(cortar("v", v, y).woe)
    assert len(w) >= 3
    assert (w <= 0).all()


def test_corte_respeita_o_tamanho_minimo(rng):
    v = np.concatenate([np.zeros(980), np.arange(1, 21)])
    y = rng.random(1000) < 0.2
    variavel = cortar("contagem", v, y, minimo=0.05)
    n = np.bincount(variavel.faixa(v))
    assert (n >= 50).all() or len(n) == 1


def test_variavel_sem_variacao_vira_uma_faixa_sem_informacao(rng):
    v = cortar("igual", np.ones(100), rng.integers(0, 2, 100))
    assert v.cortes == ()
    assert v.valor_de_informacao == pytest.approx(0, abs=1e-9)
    assert v.descrever(0) == "qualquer valor"


def test_valor_ausente_e_recusado():
    with pytest.raises(ValueError, match="renda tem valor ausente"):
        cortar("renda", np.array([1.0, np.nan]), np.array([0, 1]))


def test_limite_da_faixa_pertence_a_faixa_de_cima():
    v = Variavel("v", (10.0, 20.0), (0.1, 0.0, -0.1), 0.2)
    assert v.faixa(np.array([9.9, 10, 19.9, 20])).tolist() == [0, 1, 1, 2]
    assert [v.descrever(i) for i in range(3)] == ["menos de 10", "de 10 até 20", "20 ou mais"]


def test_escore_sem_variavel_nao_existe():
    with pytest.raises(ValueError, match="precisa de um peso"):
        Escore((), (), 0.0)


def test_pontos_base_significam_o_que_a_tabela_diz():
    """600 pontos valem 20 bons para cada mau, e 40 pontos a mais dobram isso."""
    neutra = Variavel("v", (0.0,), (0.0, 0.0), 0.0)
    e = Escore((neutra,), (-1.0,), -np.log(CHANCES_NA_BASE))
    x = {"v": np.array([1.0])}
    assert e.pontuar(x)[0] == PONTOS_BASE
    assert e.chance(x)[0] == pytest.approx(1 / (1 + CHANCES_NA_BASE))


def test_soma_da_tabela_e_o_escore(escore, contratos):
    x = colunas(contratos.variaveis.head(50))
    tabela = {(t["variavel"], t["faixa"]): t["pontos"] for t in escore.tabela()}
    for i, pontos in enumerate(escore.pontuar(x)):
        soma = sum(
            tabela[v.nome, v.descrever(int(v.faixa(x[v.nome][[i]])[0]))] for v in escore.variaveis
        )
        assert soma == pontos


def test_mais_pontos_sempre_menos_risco(escore, contratos):
    x = colunas(contratos.variaveis)
    ordem = np.argsort(escore.pontuar(x), kind="stable")
    assert (np.diff(escore.chance(x)[ordem]) <= 0).all()


def test_melhor_faixa_nunca_perde_ponto(escore):
    """Peso com sinal trocado explicaria o risco ao contrário para o cliente."""
    assert all(p < 0 for p in escore.pesos)


def test_motivos_vem_do_maior_para_o_menor(escore, contratos):
    motivos = escore.motivos(colunas(contratos.variaveis.head(200)), 3)
    assert len(motivos) == 200
    for m in motivos:
        perdas = [i["pontos_perdidos"] for i in m]
        assert perdas == sorted(perdas, reverse=True)
        assert all(p > 0 for p in perdas)
