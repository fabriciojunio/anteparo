"""Leitura da base analítica, sempre em modo de consulta."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd


class BaseAusente(RuntimeError):
    pass


class Base:
    def __init__(self, arquivo: Path) -> None:
        self.arquivo = Path(arquivo)

    def consultar(self, sql: str, parametros: Sequence = ()) -> pd.DataFrame:
        import duckdb

        if not self.arquivo.exists():
            raise BaseAusente(
                f"{self.arquivo} não existe. Rode: anteparo carregar && anteparo transformar"
            )
        with duckdb.connect(str(self.arquivo), read_only=True) as conexao:
            return conexao.execute(sql, list(parametros)).df()

    def economia(self) -> pd.DataFrame:
        """Inadimplência oficial das famílias com juros e peso das dívidas, por mês."""
        return self.consultar(
            """
            select mes, inadimplencia_pf_livres as taxa, selic_ano as juros,
                   comprometimento_de_renda as renda
            from marts.mart_economia_mes
            where inadimplencia_pf_livres is not null and selic_ano is not null
            order by mes
            """
        )
