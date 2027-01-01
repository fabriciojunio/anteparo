-- Pergunta: quantos meses depois da alta dos juros a inadimplência das famílias
-- responde? Correlaciona a variação de 12 meses das duas, de 0 a 24 meses de
-- atraso. As janelas se sobrepõem: serve para achar a defasagem, não para prever.
with variacao as (
    select row_number() over (order by mes) as posicao,
           selic_ano - lag(selic_ano, 12) over (order by mes) as selic,
           inadimplencia_pf_livres - lag(inadimplencia_pf_livres, 12) over (order by mes) as inadimplencia
    from marts.mart_economia_mes
    where selic_ano is not null and inadimplencia_pf_livres is not null
)

select d.defasagem as meses_depois, count(*) as meses_comparados,
       round(corr(i.inadimplencia, s.selic), 2) as correlacao
from generate_series(0, 24, 3) as d(defasagem)
inner join variacao as i on true
inner join variacao as s on s.posicao = i.posicao - d.defasagem
where i.inadimplencia is not null and s.selic is not null
group by d.defasagem
order by d.defasagem;
