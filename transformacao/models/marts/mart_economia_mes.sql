-- Uma linha por mês com a inadimplência medida aqui, a oficial e a economia.
with series as (
    pivot {{ ref('prata_series') }} on nome in (
        'inadimplencia_total', 'inadimplencia_pf', 'inadimplencia_pj', 'inadimplencia_pf_livres',
        'desemprego', 'selic_ano', 'ipca_mes', 'endividamento_das_familias', 'comprometimento_de_renda'
    ) using any_value(valor) group by mes
)

select
    s.*,
    100 * p.inadimplencia as inadimplencia_total_scr
from series as s
left join {{ ref('mart_panorama_mes') }} as p on p.mes = s.mes and p.cliente = 'Total'
