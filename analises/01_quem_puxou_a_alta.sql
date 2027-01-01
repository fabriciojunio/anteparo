-- Pergunta: a inadimplência das famílias subiu quanto em dois anos, e por causa
-- de quais produtos? Soma as duas decomposições anuais, que fecham com o total.
with fim as (select max(mes) as mes from marts.mart_panorama_mes),

partes as (
    select d.produto,
           100 * sum(d.efeito_taxa) as por_pagar_pior,
           100 * sum(d.efeito_mistura) as por_crescer_na_carteira
    from marts.mart_decomposicao as d
    cross join fim
    where d.cliente = 'PF'
      and d.mes in (fim.mes, last_day(fim.mes - interval 12 month))
    group by d.produto
)

select produto,
       round(por_pagar_pior, 2) as por_pagar_pior,
       round(por_crescer_na_carteira, 2) as por_crescer_na_carteira,
       round(por_pagar_pior + por_crescer_na_carteira, 2) as total_em_pontos,
       round(100 * (por_pagar_pior + por_crescer_na_carteira)
             / sum(por_pagar_pior + por_crescer_na_carteira) over (), 1) as parte_da_alta_pct
from partes
order by total_em_pontos desc, produto
limit 8;
