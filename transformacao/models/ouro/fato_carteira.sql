-- Carteira por mês, estado, segmento, produto e perfil de quem tomou. Os
-- valores estão em reais correntes, como na origem.
select
    c.mes,
    c.uf,
    s.id_segmento,
    d.id_produto,
    t.id_tomador,
    sum(c.carteira_ativa) as carteira_ativa,
    sum(c.parcelas_vencidas_15_a_90) as parcelas_vencidas_15_a_90,
    sum(c.carteira_inadimplente) as carteira_inadimplente,
    sum(c.ativo_problematico) as ativo_problematico
from {{ ref('prata_carteira') }} as c
inner join {{ ref('dim_segmento') }} as s using (segmento)
inner join {{ ref('dim_produto') }} as d using (modalidade, submodalidade)
inner join {{ ref('dim_tomador') }} as t using (cliente, porte, ocupacao)
group by all
