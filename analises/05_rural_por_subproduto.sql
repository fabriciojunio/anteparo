-- Pergunta: a alta do crédito rural das famílias vem de que tipo de operação?
with fim as (select max(mes) as ultimo from ouro.dim_tempo),

rural as (
    select p.submodalidade, f.mes, sum(f.carteira_ativa) as carteira,
           sum(f.carteira_inadimplente) as inadimplente
    from ouro.fato_carteira as f
    inner join ouro.dim_produto as p using (id_produto)
    inner join ouro.dim_tomador as t using (id_tomador)
    cross join fim
    where t.cliente = 'PF' and p.produto = 'Rural'
      and f.mes in (fim.ultimo, last_day(fim.ultimo - interval 12 month), last_day(fim.ultimo - interval 24 month))
    group by all
)

select submodalidade,
       round(sum(carteira) filter (where mes = fim.ultimo) / 1e9, 1) as carteira_bi,
       round(100 * sum(inadimplente) filter (where mes = last_day(fim.ultimo - interval 24 month))
             / sum(carteira) filter (where mes = last_day(fim.ultimo - interval 24 month)), 2) as ha_dois_anos_pct,
       round(100 * sum(inadimplente) filter (where mes = last_day(fim.ultimo - interval 12 month))
             / sum(carteira) filter (where mes = last_day(fim.ultimo - interval 12 month)), 2) as ha_um_ano_pct,
       round(100 * sum(inadimplente) filter (where mes = fim.ultimo)
             / sum(carteira) filter (where mes = fim.ultimo), 2) as agora_pct
from rural
cross join fim
group by submodalidade
order by carteira_bi desc;
