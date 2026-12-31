select
    row_number() over (order by segmento)::tinyint as id_segmento,
    segmento
from (select distinct segmento from {{ ref('prata_carteira') }})
