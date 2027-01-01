-- Quem tomou o crédito: tipo, porte ou renda, e ocupação ou setor.
select
    row_number() over (order by p.cliente, p.porte, p.ocupacao)::smallint as id_tomador,
    p.cliente, p.porte, r.porte_curto, r.ordem as ordem_do_porte, p.ocupacao
from (select distinct cliente, porte, ocupacao from {{ ref('prata_carteira') }}) as p
left join {{ ref('portes') }} as r using (cliente, porte)
