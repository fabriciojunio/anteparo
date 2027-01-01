-- Um mês por linha, com as duas mudanças de regra do Banco Central marcadas.
select
    mes,
    year(mes)::smallint as ano,
    month(mes)::tinyint as mes_do_ano,
    quarter(mes)::tinyint as trimestre,
    -- Até maio de 2016 só entrava operação acima de R$ 1.000; depois, R$ 200.
    mes >= date '2016-06-01' as limite_de_200_reais,
    -- Em janeiro de 2025 a regra do ativo problemático passou a ser a marcação
    -- do próprio banco, no lugar da estimativa do Banco Central.
    mes >= date '2025-01-01' as ativo_problematico_regra_nova
from (select distinct mes from {{ ref('prata_carteira') }})
