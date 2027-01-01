-- Nenhum real some entre o arquivo do Banco Central e o fato.
with origem as (select mes, sum(carteira_ativa) as v from {{ ref('prata_carteira') }} group by mes),
fato as (select mes, sum(carteira_ativa) as v from {{ ref('fato_carteira') }} group by mes)

select * from origem full join fato using (mes)
where abs(coalesce(origem.v, 0) - coalesce(fato.v, 0)) > 1
