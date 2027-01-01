-- Pessoa física por faixa de renda, ocupação e produto, uma foto por ano. A foto
-- é sempre no mesmo mês do ano que o dado mais recente: comparar dezembro com
-- outubro misturaria o décimo terceiro com a mudança que interessa.
select
    f.mes, t.porte_curto as renda, t.ordem_do_porte as ordem, t.ocupacao, p.produto,
    sum(f.carteira_ativa) as carteira,
    sum(f.carteira_inadimplente) as inadimplente
from {{ ref('fato_carteira') }} as f
inner join {{ ref('dim_tomador') }} as t using (id_tomador)
inner join {{ ref('dim_produto') }} as p using (id_produto)
where t.cliente = 'PF'
  and month(f.mes) = (select month(max(mes)) from {{ ref('dim_tempo') }})
group by all
