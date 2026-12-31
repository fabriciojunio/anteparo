-- O Brasil em uma linha por mês e tipo de cliente, com a variação em 12 meses.
with por_mes as (
    select
        f.mes, t.cliente,
        sum(f.carteira_ativa) as carteira,
        sum(f.carteira_inadimplente) as inadimplente,
        sum(f.ativo_problematico) as problematico
    from {{ ref('fato_carteira') }} as f
    inner join {{ ref('dim_tomador') }} as t using (id_tomador)
    group by grouping sets ((f.mes, t.cliente), (f.mes))
)

select
    mes,
    coalesce(cliente, 'Total') as cliente,
    carteira,
    {{ taxa('inadimplente', 'carteira') }} as inadimplencia,
    {{ taxa('problematico', 'carteira') }} as ativo_problematico,
    carteira / lag(carteira, 12) over w - 1 as crescimento_12m,
    {{ taxa('inadimplente', 'carteira') }}
        - lag({{ taxa('inadimplente', 'carteira') }}, 12) over w as variacao_12m
from por_mes
window w as (partition by cliente order by mes)
