"""O desenho da carga. A execução inteira roda no CI, com a amostra real."""

from copy import deepcopy
from datetime import timedelta
from pathlib import Path

import pytest
from airflow.exceptions import ParamValidationError
from airflow.models import DagBag

PASTA = Path(__file__).parents[1] / "dags"


@pytest.fixture(scope="module")
def dag():
    bolsa = DagBag(dag_folder=str(PASTA), include_examples=False)
    assert bolsa.import_errors == {}
    return bolsa.dags["anteparo_mensal"]


def test_painel_so_sai_depois_da_conferencia(dag):
    assert dag.get_task("gerar_painel").upstream_task_ids == {"conferir_paridade"}
    assert dag.get_task("conferir_paridade").upstream_task_ids == {
        "transformar_com_dbt",
        "montar_com_spark",
    }
    assert [t.task_id for t in dag.roots] == ["carregar"]


def test_falha_de_rede_tenta_de_novo_e_diferenca_nao(dag):
    carregar = dag.get_task("carregar")
    assert (carregar.retries, carregar.retry_exponential_backoff) == (3, True)
    assert dag.get_task("conferir_paridade").retries == 0
    assert all(t.execution_timeout == timedelta(minutes=60) for t in dag.tasks)


def test_uma_carga_por_vez_e_sem_recuperar_o_passado(dag):
    assert dag.max_active_runs == 1
    assert dag.catchup is False


@pytest.mark.parametrize("ruim", ["dados; rm -rf /", "$(whoami)", "a b", "`id`"])
def test_pasta_nao_aceita_comando(dag, ruim):
    """Os parâmetros entram em um comando: só letra, número, ponto, traço e barra."""
    params = deepcopy(dag.params)
    with pytest.raises(ParamValidationError):
        params["bronze"] = ruim
