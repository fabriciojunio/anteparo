"""Gravação em Delta Lake. Rodar o mesmo mês duas vezes dá o mesmo resultado."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


class Lago:
    def __init__(self, sessao: SparkSession, raiz: Path | str) -> None:
        self.sessao = sessao
        self.raiz = str(raiz).rstrip("/")

    def caminho(self, tabela: str) -> str:
        return f"{self.raiz}/{tabela.replace('.', '/')}"

    def existe(self, tabela: str) -> bool:
        from delta.tables import DeltaTable

        return DeltaTable.isDeltaTable(self.sessao, self.caminho(tabela))

    def ler(self, tabela: str) -> DataFrame:
        return self.sessao.read.format("delta").load(self.caminho(tabela))

    def trocar_meses(self, tabela: str, dados: DataFrame) -> None:
        """Troca só os meses que vieram, em uma transação.

        O Banco Central revisa meses já publicados. Acrescentar duplicaria o mês
        revisado; regravar tudo custaria 172 meses para corrigir um.
        """
        escrita = dados.write.format("delta").partitionBy("mes").mode("overwrite")
        if self.existe(tabela):
            meses = [r.mes.isoformat() for r in dados.select("mes").distinct().collect()]
            if not meses:
                return
            lista = ", ".join(f"date'{m}'" for m in sorted(meses))
            escrita = escrita.option("replaceWhere", f"mes in ({lista})")
        escrita.save(self.caminho(tabela))

    def juntar(self, tabela: str, dados: DataFrame, chave: str) -> None:
        """Atualiza quem já existe e acrescenta quem é novo. Nada é apagado."""
        from delta.tables import DeltaTable

        if not self.existe(tabela):
            dados.write.format("delta").save(self.caminho(tabela))
            return
        (
            DeltaTable.forPath(self.sessao, self.caminho(tabela))
            .alias("velho")
            .merge(dados.alias("novo"), F.expr(f"velho.{chave} = novo.{chave}"))
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )

    def regravar(self, tabela: str, dados: DataFrame) -> None:
        """Os marts são pequenos e dependem de meses vizinhos: saem inteiros."""
        dados.coalesce(1).write.format("delta").mode("overwrite").save(self.caminho(tabela))

    def versoes(self, tabela: str) -> list[dict]:
        from delta.tables import DeltaTable

        historico = DeltaTable.forPath(self.sessao, self.caminho(tabela)).history()
        return [
            {"versao": r.version, "operacao": r.operation}
            for r in historico.select("version", "operation").orderBy("version").collect()
        ]
