-- Pergunta: em que faixa de renda a inadimplência mais subiu em dois anos?
with fim as (select max(mes) as mes from marts.mart_perfil),

taxas as (
    select p.renda, p.ordem,
           sum(p.carteira) filter (where p.mes = fim.mes) / 1e9 as carteira_bi,
           100 * sum(p.inadimplente) filter (where p.mes = last_day(fim.mes - interval 24 month))
               / sum(p.carteira) filter (where p.mes = last_day(fim.mes - interval 24 month)) as antes,
           100 * sum(p.inadimplente) filter (where p.mes = fim.mes)
               / sum(p.carteira) filter (where p.mes = fim.mes) as agora
    from marts.mart_perfil as p
    cross join fim
    group by p.renda, p.ordem
)

select renda, round(carteira_bi) as carteira_bi, round(antes, 2) as antes_pct,
       round(agora, 2) as agora_pct, round(agora - antes, 2) as alta_em_pontos,
       rank() over (order by agora - antes desc) as posicao
from taxas
where renda <> 'Não informado'
order by ordem;
