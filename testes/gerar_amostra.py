"""Recorta a base real para os testes, sem inventar nenhuma linha.

Do Banco Central fica Roraima, o estado de menor carteira, nos últimos 26 meses:
o bastante para comparar dois anos. Dos contratos ficam 3 mil clientes sorteados. As séries
oficiais vêm inteiras.

    python testes/gerar_amostra.py
"""

import shutil
from pathlib import Path

import duckdb

from anteparo.adaptadores.contratos import ARQUIVO, ler

ORIGEM, DESTINO = Path("dados/bronze"), Path("testes/dados")
MESES = 26

if __name__ == "__main__":
    (DESTINO / "bronze").mkdir(parents=True, exist_ok=True)
    for arquivo in sorted(ORIGEM.glob("scrdata_*.parquet"))[-MESES:]:
        alvo = DESTINO / "bronze" / arquivo.name
        duckdb.sql(
            f"copy (select * from '{arquivo.as_posix()}' where uf = 'RR') "
            f"to '{alvo.as_posix()}' (format parquet, compression zstd)"
        )
    shutil.copy(ORIGEM / "series.csv", DESTINO / "bronze" / "series.csv")
    contratos = ler(ORIGEM / ARQUIVO).bruto.sample(3000, random_state=7)
    contratos.sort_index().to_csv(DESTINO / "contratos.csv", index=False, lineterminator="\n")
