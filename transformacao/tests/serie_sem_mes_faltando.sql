-- O fato precisa ter todos os meses entre o primeiro e o último, e cada um com
-- os 27 estados. Mês faltando desloca toda comparação de 12 meses.
{{ config(enabled=var('serie_completa', true)) }}
with esperado as (
    select last_day(m::date) as mes
    from generate_series(
        (select date_trunc('month', min(mes)) from {{ ref('fato_carteira') }}),
        (select date_trunc('month', max(mes)) from {{ ref('fato_carteira') }}),
        interval 1 month
    ) as g(m)
),
visto as (select mes, count(distinct uf) as ufs from {{ ref('fato_carteira') }} group by mes)

select * from esperado left join visto using (mes) where coalesce(ufs, 0) <> 27
