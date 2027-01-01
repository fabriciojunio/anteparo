import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parents[1]
AMOSTRA = RAIZ / "testes" / "dados" / "bronze"

os.environ.setdefault("PYSPARK_PYTHON", sys.executable)

# O Hadoop só grava no Windows com um binário de terceiros. Não vale o risco:
# aqui as contas rodam em qualquer sistema, e a gravação é testada no Linux.
grava = pytest.mark.skipif(os.name == "nt", reason="gravar com Spark pede Linux")


@pytest.fixture(scope="session")
def spark():
    from lago.sessao import abrir

    sessao = abrir("testes", delta=os.name != "nt", memoria="1g")
    sessao.conf.set("spark.sql.shuffle.partitions", "2")
    yield sessao
    sessao.stop()


@pytest.fixture(scope="session")
def base_do_dbt(tmp_path_factory):
    """A referência: a mesma amostra, montada pelo dbt em DuckDB."""
    from anteparo.interface import linha_de_comando as cli

    base = tmp_path_factory.mktemp("dbt") / "b.duckdb"
    comando = ["transformar", "--base", str(base), "--bronze", str(AMOSTRA), "--estados", "1"]
    assert cli.main(comando) == 0
    return base


@pytest.fixture(scope="session")
def bruto(spark):
    from lago.carga import arquivos

    return spark.read.parquet(*arquivos(AMOSTRA))


@pytest.fixture(scope="session")
def carteira(bruto):
    from lago import camadas, contrato

    return camadas.prata(contrato.conferir(bruto)).cache()


LINHA = {
    "data_base": "2026-10-31",
    "uf": "SP",
    "segmento": "Bancário",
    "cliente": "PF",
    "cnae_ocupacao": " Aposentado ",
    "porte": "Até 1 salário mínimo",
    "modalidade": "Empréstimos  (ex-Crédito)  pessoais",
    "submodalidade": "Crédito pessoal  com consignação",
    "carteira_a_vencer": 90.0,
    "vencido_de_15_ate_90_dias": 6.0,
    "vencido_acima_de_90_dias": 4.0,
    "carteira_ativa": 100.0,
    "carteira_inadimplencia": 4.0,
    "ativo_problematico": 7.0,
    "operacoes_abertas": 10,
    "grupos_sob_sigilo": 0,
}


@pytest.fixture
def linhas(spark):
    """Monta tabela bruta a partir do que muda em cada linha."""
    from lago.contrato import BRONZE

    def montar(*mudancas):
        dados = [{**LINHA, **m} for m in mudancas or ({},)]
        return spark.createDataFrame([tuple(d[c] for c in BRONZE.names) for d in dados], BRONZE)

    return montar
