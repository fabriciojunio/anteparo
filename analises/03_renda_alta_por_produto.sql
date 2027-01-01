-- Pergunta: por que quem ganha mais de 20 salários também piorou? Abre a faixa
-- mais alta por produto e mede quanto cada um pesa na inadimplência dela.
with fim as (select max(mes) as mes from marts.mart_perfil),

produto as (
    select p.produto, p.mes, sum(p.carteira) as carteira, sum(p.inadimplente) as inadimplente
    from marts.mart_perfil as p
    cross join fim
    where p.renda = 'Mais de 20'
      and p.mes in (fim.mes, last_day(fim.mes - interval 24 month))
    group by all
),

pontos as (
    select *, 100 * inadimplente / sum(carteira) over (partition by mes) as pontos,
           100 * inadimplente / nullif(carteira, 0) as taxa
    from produto
)

select a.produto, round(a.carteira / 1e9) as carteira_bi,
       round(b.taxa, 2) as antes_pct, round(a.taxa, 2) as agora_pct,
       round(a.pontos - coalesce(b.pontos, 0), 2) as contribuicao_em_pontos
from pontos as a
cross join fim
left join pontos as b
    on b.produto = a.produto and b.mes = last_day(fim.mes - interval 24 month)
where a.mes = fim.mes
order by contribuicao_em_pontos desc, a.produto
limit 6;
