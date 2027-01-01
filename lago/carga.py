"""Uma carga, do arquivo do Banco Central até os marts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession

from . import camadas, contrato, qualidade
from .tabelas import Lago

REFERENCIAS = Path(__file__).resolve().parents[1] / "transformacao" / "seeds"


@dataclass(frozen=True)
class Resumo:
    meses: int
    linhas: int
    conferencias: int


def referencia(sessao: SparkSession, nome: str) -> DataFrame:
    """As mesmas tabelas que o dbt usa: uma regra de produto em um lugar só."""
    arquivo = (REFERENCIAS / f"{nome}.csv").as_posix()
    return sessao.read.csv(arquivo, header=True, encoding="UTF-8")


def arquivos(bronze: Path, meses: list[str] | None = None) -> list[str]:
    """Um Parquet por mês. Sem mês pedido, todos."""
    nomes = [f"scrdata_{m}.parquet" for m in meses] if meses else None
    achados = sorted(p for p in Path(bronze).glob("scrdata_*.parquet"))
    if nomes is not None:
        faltando = set(nomes) - {p.name for p in achados}
        if faltando:
            raise FileNotFoundError(f"sem arquivo para {sorted(faltando)} em {bronze}")
        achados = [p for p in achados if p.name in nomes]
    if not achados:
        raise FileNotFoundError(f"nenhum scrdata_*.parquet em {bronze}")
    return [p.as_posix() for p in achados]


def montar(
    sessao: SparkSession,
    bronze: Path,
    lago: Lago,
    meses: list[str] | None = None,
    estados: int = 27,
) -> Resumo:
    bruto = contrato.conferir(sessao.read.parquet(*arquivos(bronze, meses)))
    carteira = camadas.prata(bruto).cache()
    try:
        produto = camadas.dim_produto(carteira, referencia(sessao, "produtos"))
        tomador = camadas.dim_tomador(carteira, referencia(sessao, "portes"))
        fato = camadas.fato_carteira(carteira)
        resultados = [
            *qualidade.conferir_prata(carteira, estados),
            qualidade.conferir_soma(carteira, fato),
            qualidade.conferir_dimensao(produto, "id_produto"),
            qualidade.conferir_dimensao(tomador, "id_tomador"),
        ]
        # Antes de qualquer gravação: dado ruim não chega a ser publicado.
        qualidade.exigir(resultados)
        lago.juntar("ouro.dim_produto", produto, "id_produto")
        lago.juntar("ouro.dim_tomador", tomador, "id_tomador")
        lago.trocar_meses("ouro.fato_carteira", fato)
        resumo = Resumo(
            meses=carteira.select("mes").distinct().count(),
            linhas=carteira.count(),
            conferencias=len(resultados),
        )
    finally:
        carteira.unpersist()
    publicar(sessao, lago)
    return resumo


def publicar(sessao: SparkSession, lago: Lago) -> None:
    """Os marts saem do fato inteiro, porque a variação olha 12 meses para trás."""
    celula = camadas.celulas(
        lago.ler("ouro.fato_carteira"), lago.ler("ouro.dim_produto"), lago.ler("ouro.dim_tomador")
    ).cache()
    try:
        lago.regravar("marts.panorama_mes", camadas.mart_panorama_mes(celula))
        lago.regravar("marts.produto_mes", camadas.mart_produto_mes(celula))
        lago.regravar("marts.uf_mes", camadas.mart_uf_mes(celula, referencia(sessao, "ufs")))
    finally:
        celula.unpersist()
