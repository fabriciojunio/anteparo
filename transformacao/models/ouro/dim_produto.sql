-- Família de produto de cada par modalidade e submodalidade. Vale a primeira
-- regra que casa, na ordem da tabela de referência.
with pares as (
    select distinct modalidade, submodalidade from {{ ref('prata_carteira') }}
),

casadas as (
    select p.*, r.produto, r.grupo, r.ordem
    from pares as p
    inner join {{ ref('produtos') }} as r
        on contains(lower(p.modalidade), coalesce(r.modalidade_contem, ''))
        and contains(lower(p.submodalidade), coalesce(r.submodalidade_contem, ''))
    qualify row_number() over (partition by p.modalidade, p.submodalidade order by r.ordem) = 1
)

select
    row_number() over (order by modalidade, submodalidade)::smallint as id_produto,
    modalidade, submodalidade, produto, grupo
from casadas
