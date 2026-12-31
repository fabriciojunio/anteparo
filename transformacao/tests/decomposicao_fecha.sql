-- As duas parcelas somam a variação da inadimplência, sem sobra.
with soma as (
    select mes, cliente, sum(efeito_taxa + efeito_mistura) as explicado
    from {{ ref('mart_decomposicao') }} group by mes, cliente
)

select * from soma
inner join {{ ref('mart_panorama_mes') }} as p using (mes, cliente)
where p.variacao_12m is not null and abs(explicado - p.variacao_12m) > 1e-4
