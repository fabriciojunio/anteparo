"""Testes das metricas de risco, de equidade e da transformacao WOE.

O teste mais importante do arquivo e `test_psi_usa_as_faixas_da_referencia`:
recalcular as faixas na populacao atual faz o PSI dar quase zero sempre, e e
o erro que transforma monitoramento em teatro. Ele nao da erro nenhum, so
esconde o problema que deveria detectar.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from anteparo.aplicacao.modelo_pd import (
    CENARIOS_PADRAO,
    CenarioMacro,
    RegraDeAtraso,
    TransformacaoWOE,
    aplicar_cenarios,
)
from anteparo.dominio.discriminacao import (
    auc_mann_whitney,
    calibracao,
    discriminacao,
    ks_estatistica,
    leitura_do_psi,
    psi,
    tabela_de_faixas_de_risco,
)
from anteparo.dominio.justica import avaliar_por_grupo, resumo_de_justica


@pytest.fixture
def amostra():
    rng = np.random.default_rng(7)
    n = 4000
    escore = rng.beta(2, 6, n)
    y = (rng.random(n) < escore).astype(int)
    return y, escore


# ------------------------------------------------------------ discriminacao


def test_auc_de_modelo_perfeito_e_um():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.2, 0.8, 0.9])
    assert auc_mann_whitney(y, p) == pytest.approx(1.0)


def test_auc_de_modelo_aleatorio_fica_perto_de_meio():
    rng = np.random.default_rng(1)
    y = rng.integers(0, 2, 5000)
    p = rng.random(5000)
    assert abs(auc_mann_whitney(y, p) - 0.5) < 0.03


def test_auc_trata_empate_com_meio_ponto():
    """Escore de arvore tem muitos empates; ignora-los infla a AUC."""
    y = np.array([0, 1])
    p = np.array([0.5, 0.5])
    assert auc_mann_whitney(y, p) == pytest.approx(0.5)


def test_auc_invertida_e_o_complemento():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.9, 0.8, 0.2, 0.1])
    assert auc_mann_whitney(y, p) == pytest.approx(0.0)


def test_ks_entre_zero_e_um(amostra):
    y, p = amostra
    k = ks_estatistica(y, p)
    assert 0.0 <= k <= 1.0


def test_gini_e_duas_vezes_auc_menos_um(amostra):
    y, p = amostra
    d = discriminacao(y, p)
    assert d.gini == pytest.approx(2 * d.auc - 1)


def test_metricas_com_uma_classe_so_devolvem_nan():
    y = np.zeros(100, dtype=int)
    p = np.random.default_rng(0).random(100)
    d = discriminacao(y, p)
    assert np.isnan(d.auc)


# -------------------------------------------------------------- calibracao


def test_modelo_bem_calibrado_tem_razao_proxima_de_um(amostra):
    y, p = amostra
    c = calibracao(y, p)
    assert abs(c.razao_esperado_observado - 1.0) < 0.10
    assert c.ece < 0.05


def test_modelo_otimista_tem_razao_abaixo_de_um(amostra):
    y, p = amostra
    c = calibracao(y, p * 0.5)
    assert c.razao_esperado_observado < 1.0


def test_brier_piora_com_previsao_pior(amostra):
    y, p = amostra
    bom = calibracao(y, p).brier
    ruim = calibracao(y, np.full_like(p, 0.5)).brier
    assert ruim > bom


def test_faixas_de_calibracao_somam_a_amostra(amostra):
    y, p = amostra
    c = calibracao(y, p, n_faixas=10)
    assert sum(f["n"] for f in c.faixas) == len(y)


# ------------------------------------------------------------- estabilidade


def test_psi_de_populacao_igual_e_quase_zero():
    rng = np.random.default_rng(3)
    a = rng.normal(0, 1, 5000)
    b = rng.normal(0, 1, 5000)
    v, _ = psi(a, b)
    assert v < 0.05
    assert leitura_do_psi(v) == "estavel"


def test_psi_detecta_deslocamento():
    rng = np.random.default_rng(4)
    a = rng.normal(0, 1, 5000)
    b = rng.normal(1.5, 1, 5000)
    v, _ = psi(a, b)
    assert v > 0.25
    assert leitura_do_psi(v) == "populacao mudou"


def test_psi_usa_as_faixas_da_referencia():
    """Se as faixas viessem da populacao atual, o PSI daria ~0 sempre.

    Este e o erro que transforma monitoramento em teatro: nao da erro, so
    esconde exatamente o que deveria detectar.
    """
    rng = np.random.default_rng(5)
    ref = rng.normal(0, 1, 5000)
    atual = rng.normal(3.0, 1, 5000)
    v, detalhe = psi(ref, atual)
    assert v > 1.0
    # as proporcoes da referencia sao aproximadamente uniformes por quantil
    props = [d["proporcao_referencia"] for d in detalhe]
    assert max(props) - min(props) < 0.05
    # e as atuais, nao
    props_atual = [d["proporcao_atual"] for d in detalhe]
    assert max(props_atual) - min(props_atual) > 0.3


def test_psi_tolera_faixa_vazia():
    v, _ = psi(np.arange(100.0), np.full(100, 500.0))
    assert np.isfinite(v)


def test_faixas_de_risco_sao_monotonas_em_modelo_bom(amostra):
    y, p = amostra
    t = tabela_de_faixas_de_risco(y, p, n_faixas=5)
    taxas = [f["taxa_observada"] for f in t]
    assert taxas == sorted(taxas), "faixa de risco maior deve ter mais evento"


# --------------------------------------------------------------------- WOE


def test_woe_ajusta_so_no_treino_e_aplica_no_teste():
    rng = np.random.default_rng(6)
    x = pd.DataFrame({"a": rng.normal(0, 1, 2000), "b": rng.normal(0, 1, 2000)})
    y = (x["a"] + rng.normal(0, 0.5, 2000) > 0).astype(int).to_numpy()
    w = TransformacaoWOE().ajustar(x.iloc[:1500], y[:1500])
    saida = w.transformar(x.iloc[1500:])
    assert list(saida.columns) == ["a", "b"]
    assert len(saida) == 500
    assert np.isfinite(saida.to_numpy()).all()


def test_iv_identifica_a_variavel_que_preve():
    rng = np.random.default_rng(8)
    x = pd.DataFrame({"util": rng.normal(0, 1, 3000), "ruido": rng.normal(0, 1, 3000)})
    y = (x["util"] + rng.normal(0, 0.3, 3000) > 0).astype(int).to_numpy()
    w = TransformacaoWOE().ajustar(x, y)
    assert w.iv_["util"] > w.iv_["ruido"] * 5


def test_woe_tolera_variavel_constante():
    x = pd.DataFrame({"const": np.ones(500), "v": np.arange(500.0)})
    y = (np.arange(500) % 2).astype(int)
    w = TransformacaoWOE().ajustar(x, y)
    s = w.transformar(x)
    assert np.isfinite(s.to_numpy()).all()


# ---------------------------------------------------------------- baseline


def test_regra_de_atraso_e_monotona():
    rng = np.random.default_rng(9)
    atraso = rng.integers(0, 8, 5000).astype(float)
    y = (rng.random(5000) < 0.05 + 0.1 * atraso).astype(int)
    r = RegraDeAtraso().ajustar(atraso, y)
    p = r.prever(np.array([0.0, 2.0, 6.0]))
    assert p[0] < p[1] < p[2]


def test_regra_usa_a_media_global_em_faixa_pequena():
    r = RegraDeAtraso().ajustar(np.zeros(10), np.array([1] * 5 + [0] * 5))
    assert r.prever(np.array([7.0]))[0] == pytest.approx(r.pd_global_)


# ------------------------------------------------------- cenarios macro


def test_cenarios_precisam_somar_um():
    with pytest.raises(ValueError, match="somam"):
        aplicar_cenarios(
            np.array([0.1]),
            (CenarioMacro("a", 0.5, 1.0), CenarioMacro("b", 0.2, 1.0)),
        )


def test_cenario_adverso_aumenta_a_pd_media():
    p = np.full(100, 0.10)
    saida, det = aplicar_cenarios(p, CENARIOS_PADRAO)
    assert saida.mean() > p.mean()
    assert det["efeito_da_sobreposicao"] > 1.0


def test_cenarios_nao_passam_de_um():
    p = np.full(10, 0.95)
    saida, _ = aplicar_cenarios(p, CENARIOS_PADRAO)
    assert saida.max() <= 1.0


# ------------------------------------------------------------------ justica


def test_equidade_detecta_grupo_desfavorecido():
    rng = np.random.default_rng(11)
    n = 4000
    grupo = rng.integers(0, 2, n)
    # o grupo 1 recebe escore sistematicamente maior sem ter mais evento
    escore = rng.beta(2, 8, n) + 0.20 * grupo
    y = (rng.random(n) < rng.beta(2, 8, n)).astype(int)
    ms = avaliar_por_grupo(y, np.clip(escore, 0, 1), grupo, limiar=0.25)
    r = resumo_de_justica(ms)
    assert r["paridade_demografica"]["diferenca"] > 0.05
    assert not r["paridade_demografica"]["passa_regra_dos_quatro_quintos"]


def test_resumo_declara_a_incompatibilidade():
    rng = np.random.default_rng(12)
    n = 2000
    grupo = rng.integers(0, 2, n)
    p = rng.random(n)
    y = (rng.random(n) < 0.2).astype(int)
    r = resumo_de_justica(avaliar_por_grupo(y, p, grupo, 0.5))
    assert "incompatibilidade" in r
    assert "criterio_adotado" in r
    assert "calibracao" in r["criterio_adotado"].lower()


def test_grupo_pequeno_e_descartado():
    y = np.array([0, 1] * 60)
    p = np.linspace(0, 1, 120)
    grupo = np.array(["grande"] * 110 + ["minusculo"] * 10)
    ms = avaliar_por_grupo(y, p, grupo, 0.5)
    assert [m.grupo for m in ms] == ["grande"]
