"""Os números do painel, em um arquivo só. A página não faz conta nenhuma."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..adaptadores.base import Base

MENORES_FORA = 8
"""Produtos mostrados. O resto tem carteira pequena demais para um gráfico."""


def _linhas(tabela: pd.DataFrame) -> list[dict]:
    """Registros com número arredondado e nulo de verdade, não NaN."""
    return json.loads(tabela.round(4).to_json(orient="records", force_ascii=False))


def montar(base: Base, relatorio: dict) -> dict:
    panorama = base.consultar(
        """
        select strftime(mes, '%Y-%m') as mes, cliente, round(carteira / 1e9, 1) as carteira_bi,
               100 * inadimplencia as inadimplencia, 100 * variacao_12m as variacao_12m
        from marts.mart_panorama_mes order by cliente, mes
        """
    )
    produtos = base.consultar(
        """
        with maiores as (
            select produto from marts.mart_produto_mes
            where cliente = 'PF' and mes = (select max(mes) from marts.mart_produto_mes)
            order by carteira desc limit ?
        )
        select strftime(mes, '%Y-%m') as mes, produto, round(carteira / 1e9, 1) as carteira_bi,
               100 * parte as parte, 100 * inadimplencia as inadimplencia
        from marts.mart_produto_mes
        where cliente = 'PF' and produto in (select produto from maiores)
        order by produto, mes
        """,
        [MENORES_FORA],
    )
    causas = base.consultar(
        """
        with fim as (select max(mes) as mes from marts.mart_panorama_mes)
        select d.produto, 100 * sum(d.efeito_taxa) as por_pagar_pior,
               100 * sum(d.efeito_mistura) as por_crescer
        from marts.mart_decomposicao as d cross join fim
        where d.cliente = 'PF' and d.mes in (fim.mes, last_day(fim.mes - interval 12 month))
        group by d.produto
        order by sum(d.efeito_taxa) + sum(d.efeito_mistura) desc, d.produto
        """
    )
    renda = base.consultar(
        """
        select strftime(mes, '%Y') as ano, renda, ordem,
               round(sum(carteira) / 1e9, 1) as carteira_bi,
               100 * sum(inadimplente) / sum(carteira) as inadimplencia,
               100 * sum(inadimplente) filter (where produto <> 'Rural')
                   / sum(carteira) filter (where produto <> 'Rural') as sem_rural
        from marts.mart_perfil
        where ordem between 1 and 7
        group by all order by ano, ordem
        """
    )
    estados = base.consultar(
        """
        select uf, estado, regiao, round(carteira / 1e9, 1) as carteira_bi,
               100 * inadimplencia as bruta, 100 * inadimplencia_ajustada as ajustada
        from marts.mart_uf_mes
        where cliente = 'PF' and mes = (select max(mes) from marts.mart_uf_mes)
        order by inadimplencia_ajustada desc
        """
    )
    economia = base.consultar(
        """
        select strftime(mes, '%Y-%m') as mes, inadimplencia_pf_livres as inadimplencia,
               selic_ano as juros, desemprego, comprometimento_de_renda as renda_em_dividas
        from marts.mart_economia_mes
        where inadimplencia_pf_livres is not null order by mes
        """
    )
    linhas = base.consultar(
        "select count(*) as n, count(distinct mes) as meses, max(mes) as ultimo from ouro.fato_carteira"
    ).iloc[0]
    return {
        "atualizado_ate": linhas["ultimo"].strftime("%Y-%m"),
        "linhas_na_base": int(linhas["n"]),
        "meses": int(linhas["meses"]),
        "panorama": _linhas(panorama),
        "produtos": _linhas(produtos),
        "causas": _linhas(causas),
        "renda": _linhas(renda),
        "estados": _linhas(estados),
        "economia": _linhas(economia),
        "modelo": {k: v for k, v in relatorio.items() if k != "projecao"},
        "projecao": relatorio["projecao"],
    }


def gravar(dados: dict, destino: Path) -> Path:
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        json.dumps(dados, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return destino
