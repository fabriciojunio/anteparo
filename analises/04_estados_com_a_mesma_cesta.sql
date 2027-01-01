-- Pergunta: quais estados mudam de lugar quando todos têm a mesma cesta de
-- produtos? A taxa bruta mistura quem paga pior com quem tem mais crédito rural.
with posicoes as (
    select estado, regiao, inadimplencia, inadimplencia_ajustada,
           rank() over (order by inadimplencia desc) as posicao_bruta,
           rank() over (order by inadimplencia_ajustada desc) as posicao_ajustada
    from marts.mart_uf_mes
    where cliente = 'PF' and mes = (select max(mes) from marts.mart_uf_mes)
)

select estado, regiao, round(100 * inadimplencia, 2) as bruta_pct,
       round(100 * inadimplencia_ajustada, 2) as ajustada_pct,
       posicao_bruta, posicao_ajustada, posicao_bruta - posicao_ajustada as subiu
from posicoes
order by abs(posicao_bruta - posicao_ajustada) desc, estado
limit 10;
