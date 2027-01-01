import numpy as np
import pytest

from anteparo.dominio.justica import por_grupo, resumir


def _dois_grupos(rng, exagero=1.0):
    p = rng.uniform(0.05, 0.6, 20_000)
    y = rng.random(20_000) < p
    grupo = np.where(np.arange(20_000) % 2, "a", "b")
    return y, np.where(grupo == "a", np.minimum(p * exagero, 1), p), grupo


def test_grupos_iguais_tem_medidas_parecidas(rng):
    r = resumir(por_grupo(*_dois_grupos(rng), 0.4))
    assert r["passa_quatro_quintos"]
    assert r["distancia_na_calibracao"] < 0.05


def test_grupo_tratado_como_mais_arriscado_aparece(rng):
    r = resumir(por_grupo(*_dois_grupos(rng, 1.6), 0.4))
    assert not r["passa_quatro_quintos"]
    assert r["distancia_na_calibracao"] > 0.4
    razoes = {g["grupo"]: g["previsto_sobre_observado"] for g in r["grupos"]}
    assert razoes["a"] > razoes["b"]


def test_grupo_pequeno_nao_vira_estatistica():
    y = np.array([0, 1] * 100 + [1] * 5)
    grupos = por_grupo(y, np.full(205, 0.3), np.array(["a"] * 200 + ["b"] * 5), 0.5)
    assert [g.grupo for g in grupos] == ["a"]
    with pytest.raises(ValueError, match="dois grupos"):
        resumir(grupos)
