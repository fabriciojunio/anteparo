from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from anteparo.adaptadores.contratos import Contratos
from anteparo.aplicacao.ajuste import montar_modelo
from anteparo.aplicacao.treino import ajustar_escore

DADOS = Path(__file__).parent / "dados"


@pytest.fixture(scope="session")
def contratos():
    """Três mil clientes reais, sorteados da base da UCI."""
    return Contratos(pd.read_csv(DADOS / "contratos.csv"))


@pytest.fixture(scope="session")
def escore(contratos):
    return ajustar_escore(contratos.variaveis, contratos.desfecho)


@pytest.fixture(scope="session")
def modelo(contratos, escore):
    return montar_modelo(contratos, escore, {"versao": "9.9.9"})


@pytest.fixture
def rng():
    return np.random.default_rng(7)


@pytest.fixture
def cliente_bom():
    return {
        "limite": 200_000,
        "atrasos": [-1] * 6,
        "faturas": [10_000] * 6,
        "pagamentos": [10_000] * 6,
    }


@pytest.fixture
def cliente_ruim():
    return {
        "limite": 20_000,
        "atrasos": [0, 0, 0, 2, 2, 2],
        "faturas": [18_000, 19_000, 20_000, 20_500, 21_000, 21_500],
        "pagamentos": [1_000, 1_000, 0, 0, 0, 0],
    }
