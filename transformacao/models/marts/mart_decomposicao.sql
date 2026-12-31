-- Por que a inadimplência mudou em 12 meses? Parte vem de cada produto ficar
-- pior, parte vem de o país trocar de produto. As duas parcelas somam exatamente
-- a variação total, usando a média dos dois períodos como peso.
with atual as (
    select mes, cliente, produto, parte, coalesce(inadimplencia, 0) as taxa
    from {{ ref('mart_produto_mes') }}
),

par as (
    select
        coalesce(a.mes, last_day(b.mes + interval 12 month)) as mes,
        coalesce(a.cliente, b.cliente) as cliente,
        coalesce(a.produto, b.produto) as produto,
        coalesce(a.parte, 0) as parte_1, coalesce(b.parte, 0) as parte_0,
        coalesce(a.taxa, b.taxa) as taxa_1, coalesce(b.taxa, a.taxa) as taxa_0
    from atual as a
    full join atual as b
        on a.cliente = b.cliente and a.produto = b.produto
        and b.mes = last_day(a.mes - interval 12 month)
),

limites as (select min(mes) as primeiro, max(mes) as ultimo from atual)

select
    mes, cliente, produto,
    (taxa_1 - taxa_0) * (parte_1 + parte_0) / 2 as efeito_taxa,
    (parte_1 - parte_0) * (taxa_1 + taxa_0) / 2 as efeito_mistura
from par, limites
where mes between last_day(limites.primeiro + interval 12 month) and limites.ultimo
