"""A carga do mês, do arquivo do Banco Central até os números do painel.

O dbt e o Spark montam a base cada um do seu jeito, ao mesmo tempo. O painel só
é gerado se os dois chegarem ao mesmo número.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

RAIZ = os.environ.get("ANTEPARO_RAIZ", os.getcwd())
# O projeto tem o próprio ambiente: as versões dele e as do Airflow não se misturam.
PYTHON = os.environ.get("ANTEPARO_PYTHON", "python")
ANTEPARO = f'"{PYTHON}" -m anteparo.interface.linha_de_comando'
LAGO = f'"{PYTHON}" -m lago'

with DAG(
    dag_id="anteparo_mensal",
    description=__doc__.splitlines()[0],
    # O Banco Central publica no fim do mês; no dia 3 o arquivo já está estável.
    schedule="41 6 3 * *",
    start_date=datetime(2027, 1, 1),
    catchup=False,
    # O DuckDB aceita um processo de escrita por vez.
    max_active_runs=1,
    default_args={
        "retries": 3,
        "retry_delay": timedelta(minutes=5),
        "retry_exponential_backoff": True,
        "max_retry_delay": timedelta(hours=1),
        "execution_timeout": timedelta(minutes=60),
    },
    params={
        "baixar": Param(True, type="boolean", description="Falso usa a pasta como está"),
        "bronze": Param("dados/bronze", type="string", pattern=r"^[\w./-]+$"),
        "trabalho": Param("dados", type="string", pattern=r"^[\w./-]+$"),
        "estados": Param(27, type="integer", minimum=1, maximum=27),
    },
    tags=["crédito", "banco central"],
) as dag:

    def passo(nome: str, comando: str, **extra) -> BashOperator:
        return BashOperator(task_id=nome, bash_command=comando, cwd=RAIZ, **extra)

    carregar = passo(
        "carregar",
        "{% if params.baixar %}"
        + ANTEPARO
        + " carregar --bronze {{ params.bronze }}"
        + "{% else %}echo 'sem baixar: usando {{ params.bronze }}'{% endif %}",
    )
    transformar = passo(
        "transformar_com_dbt",
        ANTEPARO
        + " transformar --bronze {{ params.bronze }}"
        + " --base {{ params.trabalho }}/anteparo.duckdb --estados {{ params.estados }}",
    )
    montar = passo(
        "montar_com_spark",
        LAGO
        + " montar --bronze {{ params.bronze }}"
        + " --lago {{ params.trabalho }}/lago --estados {{ params.estados }}",
    )
    # Diferença entre os dois não se resolve tentando de novo.
    conferir = passo(
        "conferir_paridade",
        LAGO
        + " conferir --lago {{ params.trabalho }}/lago"
        + " --base {{ params.trabalho }}/anteparo.duckdb",
        retries=0,
    )
    painel = passo(
        "gerar_painel",
        ANTEPARO
        + " painel --base {{ params.trabalho }}/anteparo.duckdb"
        + " --saida {{ params.trabalho }}/painel.json",
    )

    carregar >> [transformar, montar] >> conferir >> painel
