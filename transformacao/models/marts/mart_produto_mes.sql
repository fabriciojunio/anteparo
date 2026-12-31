-- Carteira e inadimplência por família de produto.
select
    f.mes, t.cliente, p.produto, any_value(p.grupo) as grupo,
    sum(f.carteira_ativa) as carteira,
    sum(f.carteira_ativa) / sum(sum(f.carteira_ativa)) over (partition by f.mes, t.cliente) as parte,
    {{ taxa('sum(f.carteira_inadimplente)', 'sum(f.carteira_ativa)') }} as inadimplencia,
    {{ taxa('sum(f.parcelas_vencidas_15_a_90)', 'sum(f.carteira_ativa)') }} as parcelas_15_a_90
from {{ ref('fato_carteira') }} as f
inner join {{ ref('dim_tomador') }} as t using (id_tomador)
inner join {{ ref('dim_produto') }} as p using (id_produto)
group by f.mes, t.cliente, p.produto
