-- Inadimplência por estado. A comparação bruta mistura duas coisas: o estado e o
-- que se toma emprestado nele. A coluna ajustada responde qual seria a taxa do
-- estado se ele tivesse a mesma mistura de produtos do país.
with celula as (
    select
        f.mes, f.uf, t.cliente, p.produto,
        sum(f.carteira_ativa) as carteira,
        sum(f.carteira_inadimplente) as inadimplente
    from {{ ref('fato_carteira') }} as f
    inner join {{ ref('dim_tomador') }} as t using (id_tomador)
    inner join {{ ref('dim_produto') }} as p using (id_produto)
    group by all
),

pais as (
    select
        mes, cliente, produto,
        sum(carteira) / sum(sum(carteira)) over (partition by mes, cliente) as peso,
        sum(inadimplente) / nullif(sum(carteira), 0) as taxa_do_pais
    from celula
    group by mes, cliente, produto
),

estados as (select distinct mes, uf, cliente from celula)

select
    e.mes, e.uf, u.estado, u.regiao, e.cliente,
    sum(c.carteira) as carteira,
    {{ taxa('sum(c.inadimplente)', 'sum(c.carteira)') }} as inadimplencia,
    -- Produto sem carteira no estado entra com a taxa do país.
    round(sum(p.peso * coalesce(c.inadimplente / nullif(c.carteira, 0), p.taxa_do_pais)), 6)
        as inadimplencia_ajustada
from estados as e
inner join pais as p on p.mes = e.mes and p.cliente = e.cliente
left join celula as c
    on c.mes = e.mes and c.uf = e.uf and c.cliente = e.cliente and c.produto = p.produto
inner join {{ ref('ufs') }} as u on u.uf = e.uf
group by e.mes, e.uf, u.estado, u.regiao, e.cliente
